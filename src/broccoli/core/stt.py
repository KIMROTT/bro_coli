"""음성→텍스트(STT): OpenAI Whisper API + 로컬 whisper.cpp.

- OpenAI 키는 DPAPI 금고(provider.openai.api_key)에서만 읽고 헤더에만 붙인다.
- 로컬 whisper.cpp 는 공식 릴리스 zip 과 모델을 데이터 폴더에 내려받고 SHA256 을 확인한 뒤
  127.0.0.1 루프백 서버로만 호출한다(프록시 무시·리다이렉트 거부).
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
import wave
import zipfile
from pathlib import Path

from ..db import repo
from ..db.connection import connect
from ..llm import registry
from ..secrets.vault import Vault

# 구현 시 실제 릴리스 자산으로 확인해 고정한 값(2026-12-24)
WHISPER_VERSION = "b5907"
WHISPER_ZIP_URL = "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip"
WHISPER_ZIP_SHA256 = "ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b"
WHISPER_ZIP_SIZE = 9_168_428
MODEL_NAME = "ggml-small.bin"
MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin"
MODEL_SHA256 = "1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b"
MODEL_SIZE = 487_601_967
# v0.8.4: Large-v3-turbo-q5_0(GPU 전용) 모델과 CUDA whisper.cpp 공식 릴리스 자산.
# 공식 HuggingFace ggml-org/whisper.cpp 저장소와 GitHub b5907 릴리스에서 2026-12-25 실측 확인.
LARGE_MODEL_NAME = "ggml-large-v3-turbo-q5_0.bin"
LARGE_MODEL_URL = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin"
LARGE_MODEL_SHA256 = "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2"
LARGE_MODEL_SIZE = 574_041_195
WHISPER_CUDA_ZIP_URL = "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-win-cuda-12.4.0-x64.zip"
WHISPER_CUDA_ZIP_SHA256 = "34f872ce724ca1ff0a4afca481853e5ee74250f8cb22153e499f953562846039"
WHISPER_CUDA_ZIP_SIZE = 735_571_214
LOCAL_MODELS = ("small", "large")
DEFAULT_LOCAL_MODEL = "small"
MODEL_LABELS = {"small": "Small (CPU 전용)", "large": "Large-v3-turbo-q5_0 (GPU 전용)"}
MODEL_MESSAGES = {
    "small": "한국어 음성 모델을 내려받는 중… (약 466MB)",
    "large": "Large 음성 모델을 내려받는 중… (약 574MB)",
}
# v0.8.4: whisper.cpp 서버의 prompt 필드에 넣는 한영 혼합 힌트.
# language=ko 고정 대신 이 힌트로 한국어 기본 명령어와 영문 앱/기능 용어를 함께 인식한다.
KOREAN_INITIAL_PROMPT = (
    "한국어 음성 명령입니다. 크롬 열어줘, 엣지 열어줘, 유튜브 검색해줘, 네이버 열어줘, "
    "아래로 스크롤, 위로 스크롤, 화면 캡처, 클릭해줘, 더블클릭, 복사해줘, 붙여넣어, 취소해줘. "
    "자주 쓰는 영문 앱과 기능 용어: Chrome, Edge, YouTube, Google, Gmail, Notion, Slack, Discord, "
    "Spotify, VS Code, GitHub, ChatGPT, Ctrl+C, Ctrl+V, Ctrl+S, Ctrl+Z, Alt+Tab, Enter, Escape, "
    "Drive, screenshot, click, scroll, type, open tab, browser."
)
GPU_SCAN_TIMEOUT_S = 5.0
# v0.8.4: Large(GPU) 첫 추론 CUDA 로딩 지연을 미리 없애기 위한 백그라운드 예열
WARMUP_SILENCE_SECONDS = 0.5
logger = logging.getLogger("broccoli.stt")
# v0.8.2: Silero VAD 모델(HuggingFace ggml-org/whisper-vad, 2026-12-24 실제 다운로드로 확인)
VAD_MODEL_NAME = "ggml-silero-v6.2.0.bin"
VAD_MODEL_URL = "https://huggingface.co/ggml-org/whisper-vad/resolve/main/ggml-silero-v6.2.0.bin"
VAD_MODEL_SHA256 = "2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987"
VAD_MODEL_SIZE = 885_098
NO_SPEECH_THOLD = 0.6

OPENAI_STT_URL = "https://api.openai.com/v1/audio/transcriptions"
OPENAI_STT_MODEL = "gpt-4o-mini-transcribe"
OPENAI_STT_FALLBACK = "whisper-1"
OPENAI_STT_TIMEOUT_S = 45.0
LOCAL_START_TIMEOUT_S = 20.0
ALLOWED_DOWNLOAD_HOSTS = {"github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
                          "huggingface.co", "cdn-lfs.huggingface.co", "cdn-lfs-us-1.huggingface.co"}
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


class SttError(RuntimeError):
    def __init__(self, message: str, kind: str = "permanent"):
        super().__init__(message)
        self.message = message
        self.kind = kind


# ── 경로 ────────────────────────────────────────────────────
def whisper_dir(settings) -> Path:
    return Path(settings.data_dir) / "whisper"


def whisper_bin_dir(settings) -> Path:
    return whisper_dir(settings) / "bin"


def whisper_model_dir(settings) -> Path:
    return whisper_dir(settings) / "models"


def whisper_cuda_bin_dir(settings) -> Path:
    return whisper_dir(settings) / "bin-cuda"


def whisper_server_exe(settings, model: str = "small") -> Path:
    if str(model or "small").strip().lower() == "large":
        return whisper_cuda_bin_dir(settings) / "whisper-server.exe"
    return whisper_bin_dir(settings) / "whisper-server.exe"


def model_spec(model: str) -> dict:
    """모델별 파일·URL·해시·크기. small 은 기존 전역 상수를 동적으로 읽어 테스트 monkeypatch 와 호환한다."""
    if str(model or "small").strip().lower() == "large":
        return {"id": "large", "name": LARGE_MODEL_NAME, "url": LARGE_MODEL_URL,
                "sha256": LARGE_MODEL_SHA256, "size": LARGE_MODEL_SIZE, "device": "cuda",
                "label": MODEL_LABELS["large"]}
    return {"id": "small", "name": MODEL_NAME, "url": MODEL_URL,
            "sha256": MODEL_SHA256, "size": MODEL_SIZE, "device": "cpu",
            "label": MODEL_LABELS["small"]}


def whisper_models() -> dict:
    return {m: model_spec(m) for m in LOCAL_MODELS}


def selected_model(settings, conn=None) -> str:
    """설정 voice.local_model (기본 small). DB 를 못 읽으면 small.

    conn 을 주면 새 연결을 열지 않고 그 연결로 읽는다(v0.9.0: 상태 조회에서 연결 반복 열기 제거).
    """
    try:
        own = conn is None
        if own:
            conn = connect(settings.db_path)
        try:
            value = str(repo.get_setting(conn, "voice.local_model", DEFAULT_LOCAL_MODEL) or DEFAULT_LOCAL_MODEL).strip().lower()
        finally:
            if own:
                conn.close()
    except Exception:  # noqa: BLE001
        value = DEFAULT_LOCAL_MODEL
    return value if value in LOCAL_MODELS else DEFAULT_LOCAL_MODEL


def whisper_model_path(settings, model: str = "small") -> Path:
    return whisper_model_dir(settings) / model_spec(model)["name"]


def whisper_vad_model_path(settings) -> Path:
    return whisper_model_dir(settings) / VAD_MODEL_NAME


def whisper_manifest_path(settings) -> Path:
    return whisper_dir(settings) / "installed.json"


def vad_model_ready(settings) -> bool:
    """Silero VAD 모델이 있고 해시가 맞는지(없어도 no-speech-thold 로 동작한다)."""
    path = whisper_vad_model_path(settings)
    try:
        if not path.is_file() or path.stat().st_size != VAD_MODEL_SIZE:
            return False
        data = json.loads(whisper_manifest_path(settings).read_text(encoding="utf-8"))
        return data.get("vad_sha256") == VAD_MODEL_SHA256
    except (OSError, ValueError, TypeError):
        return False


def _manifest_entry(data: dict, model: str) -> dict:
    models = data.get("models") if isinstance(data, dict) else None
    if isinstance(models, dict) and isinstance(models.get(model), dict):
        return dict(models[model])
    if model == "small" and isinstance(data, dict) and (data.get("model_sha256") or data.get("model")):
        return {"file": data.get("model") or MODEL_NAME, "sha256": data.get("model_sha256"),
                "size": data.get("model_size"), "zip_sha256": data.get("zip_sha256")}
    return {}


def _model_files_present(settings, model: str, spec: dict) -> bool:
    """v0.8.6: 매니페스트가 없거나 오래됐어도 바이너리와 모델 파일이 유효(존재+크기)하면 설치된 것으로 본다."""
    try:
        exe = whisper_server_exe(settings, model)
        path = whisper_model_path(settings, model)
        if not (exe.is_file() and path.is_file()):
            return False
        if path.stat().st_size != int(spec["size"]):
            return False
        if model == "large":
            return (whisper_cuda_bin_dir(settings).is_dir()
                    and whisper_server_exe(settings, "large").is_file())
        return True
    except (OSError, ValueError, TypeError):
        return False


def whisper_model_installed(settings, model: str = "small") -> bool:
    model = str(model or "small").strip().lower()
    if model not in LOCAL_MODELS:
        return False
    spec = model_spec(model)
    exe = whisper_server_exe(settings, model)
    path = whisper_model_path(settings, model)
    manifest = whisper_manifest_path(settings)
    if not (exe.is_file() and path.is_file()):
        return False
    if manifest.is_file():
        try:
            if path.stat().st_size != int(spec["size"]):
                return False
            data = json.loads(manifest.read_text(encoding="utf-8"))
            entry = _manifest_entry(data, model)
            if entry and entry.get("sha256") == spec["sha256"] and int(entry.get("size") or 0) == int(spec["size"]):
                if model == "large":
                    ok = bool(entry.get("cuda_zip_sha256") == WHISPER_CUDA_ZIP_SHA256
                              and whisper_cuda_bin_dir(settings).is_dir())
                else:
                    ok = bool((entry.get("zip_sha256") == WHISPER_ZIP_SHA256)
                              or entry.get("sha256") == spec["sha256"])
                if ok:
                    return True
        except (OSError, ValueError, TypeError):
            pass
    # 매니페스트가 없거나 항목이 어긋났어도 실제 바이너리·모델 파일이 기대 크기와 같으면 이미 설치된 것으로 보고
    # 매니페스트를 고쳐 다시 내려받지 않게 한다(중복 설치 방지).
    if _model_files_present(settings, model, spec):
        try:
            _save_manifest(settings, model, spec,
                           cuda_zip_sha256=WHISPER_CUDA_ZIP_SHA256 if model == "large" else "")
        except Exception:  # noqa: BLE001 — 매니페스트 기록 실패가 설치 인식을 막지 않는다
            pass
        return True
    return False


def whisper_installed(settings, selected: str | None = None) -> bool:
    """지금 선택된 로컬 모델(voice.local_model)이 설치됐는지 확인한다."""
    return whisper_model_installed(settings, str(selected or selected_model(settings)))


# ── NVIDIA GPU(CUDA) 스캔 (v0.8.4) ──────────────────────────
def _nvidia_smi_exe() -> str:
    found = shutil.which("nvidia-smi")
    if found:
        return found
    if sys.platform == "win32":
        root = Path(os.environ.get("SystemRoot") or r"C:\Windows")
        candidate = root / "System32" / "nvidia-smi.exe"
        if candidate.is_file():
            return str(candidate)
    return ""


def _cuda_dll_present() -> bool:
    if sys.platform != "win32":
        return Path("/dev/nvidia0").exists()
    root = Path(os.environ.get("SystemRoot") or r"C:\Windows")
    if (root / "System32" / "nvcuda.dll").is_file():
        return True
    try:
        import ctypes.util
        return bool(ctypes.util.find_library("nvcuda"))
    except Exception:  # noqa: BLE001
        return False


def _run_nvidia_smi(args: list[str], timeout: float = GPU_SCAN_TIMEOUT_S) -> tuple[int, str, str]:
    try:
        res = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                             timeout=timeout, shell=False, creationflags=CREATE_NO_WINDOW)
        return int(res.returncode), str(res.stdout or ""), str(res.stderr or "")
    except Exception as exc:  # noqa: BLE001
        return -1, "", str(exc)


def _parse_gpu_line(line: str) -> dict:
    parts = [p.strip() for p in str(line or "").split(",")]
    if len(parts) < 2 or not parts[0]:
        return {}
    memory_mb = 0
    try:
        memory_mb = int(float(re.sub(r"[^0-9.]", "", parts[2] or "0")))
    except (IndexError, ValueError):
        memory_mb = 0
    return {"name": parts[0], "driver": parts[1], "memory_mb": memory_mb,
            "compute_cap": parts[3] if len(parts) > 3 else ""}


def scan_gpu(*, smi_exe: str | None = None, runner=None, cuda_checker=None) -> dict:
    """NVIDIA 그래픽 카드와 CUDA 사용 가능 여부를 확인한다. 실패 이유를 함께 돌려준다."""
    exe = str(smi_exe) if smi_exe is not None else _nvidia_smi_exe()
    if not exe:
        return {"ok": False, "gpus": [], "reason": "no_nvidia_smi",
                "message": "NVIDIA 그래픽 카드(CUDA)를 찾지 못했어요. Small 모델을 사용해 주세요."}
    run = runner or _run_nvidia_smi
    try:
        code, out, _err = run([exe, "--query-gpu=name,driver_version,memory.total,compute_cap",
                               "--format=csv,noheader"])
    except Exception:  # noqa: BLE001
        code, out = -1, ""
    if code != 0 or not str(out or "").strip():
        try:
            code, out, _err = run([exe, "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"])
        except Exception:  # noqa: BLE001
            code, out = -1, ""
    gpus = [g for g in (_parse_gpu_line(line) for line in str(out or "").splitlines()) if g]
    if code != 0 or not gpus:
        return {"ok": False, "gpus": [], "reason": "no_gpu",
                "message": "NVIDIA 그래픽 카드(CUDA)를 찾지 못했어요. Small 모델을 사용해 주세요."}
    check = cuda_checker or _cuda_dll_present
    try:
        cuda_ok = bool(check())
    except Exception:  # noqa: BLE001
        cuda_ok = False
    if not cuda_ok:
        return {"ok": False, "gpus": gpus, "reason": "cuda_missing",
                "message": "NVIDIA 그래픽 드라이버(CUDA)를 확인하지 못했어요. 드라이버를 업데이트하거나 Small 모델을 사용해 주세요."}
    names = ", ".join(g["name"] for g in gpus)
    return {"ok": True, "gpus": gpus, "reason": "ok",
            "message": f"NVIDIA 그래픽 카드(CUDA)를 찾았어요: {names}"}


# ── 금고 스캔 ────────────────────────────────────────────────
def openai_key_state(settings) -> tuple[bool, str]:
    """(키 있음, 마지막 4자리). 키 원문은 돌려주지 않는다."""
    try:
        vault = Vault(Path(settings.data_dir) / "vault.dat")
        name = registry.key_ref("openai")
        if not vault.has(name):
            return False, ""
        return True, str(vault.last4(name) or "")
    except Exception:  # noqa: BLE001
        return False, ""


def scan_stt(settings, *, selected: str | None = None) -> dict:
    """OpenAI 키와 로컬 whisper.cpp 설치 상태를 스캔해 화면에 보여 줄 선택지를 만든다."""
    has_key, last4 = openai_key_state(settings)
    selected = str(selected or selected_model(settings))
    small_installed = whisper_model_installed(settings, "small")
    large_installed = whisper_model_installed(settings, "large")
    installed = small_installed if selected == "small" else large_installed
    if has_key and installed:
        options = ["openai_existing", "local"]
        recommended, highlight = "both", "both"
    elif has_key:
        options = ["openai_existing", "local_install"]
        recommended, highlight = "openai", "openai"
    elif installed:
        options = ["openai_input", "local"]
        recommended, highlight = "local", "local"
    else:
        options = ["openai_input", "local_install"]
        recommended, highlight = "", ""
    return {"openai_key": has_key, "openai_last4": last4, "local_installed": installed,
            "local_ready": installed, "recommended": recommended, "highlight": highlight,
            "options": options, "local_model": selected,
            "small_installed": small_installed, "large_installed": large_installed}


# ── OpenAI STT ─────────────────────────────────────────────
def _multipart(fields: dict, files: dict) -> tuple[bytes, str]:
    boundary = "----Broccoli" + uuid.uuid4().hex
    out = io.BytesIO()
    for name, value in fields.items():
        out.write(("--" + boundary + "\r\n").encode("ascii"))
        out.write(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"))
        out.write(str(value).encode("utf-8"))
        out.write(b"\r\n")
    for name, (filename, data, ctype) in files.items():
        out.write(("--" + boundary + "\r\n").encode("ascii"))
        out.write(f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode("utf-8"))
        out.write(f"Content-Type: {ctype}\r\n\r\n".encode("ascii"))
        out.write(data)
        out.write(b"\r\n")
    out.write(("--" + boundary + "--\r\n").encode("ascii"))
    return out.getvalue(), "multipart/form-data; boundary=" + boundary


def transcribe_openai(wav: bytes, api_key: str, *, base_url: str = "",
                      model: str = OPENAI_STT_MODEL, timeout: float = OPENAI_STT_TIMEOUT_S,
                      post_json=None) -> str:
    """OpenAI 음성 인식. 실패 시 whisper-1 로 한 번만 다시 시도한다."""
    key = str(api_key or "").strip()
    if not key:
        raise SttError("OpenAI API 키가 없어요. 설정 › AI 연결에서 키를 먼저 저장해 주세요.", "auth")
    base = (str(base_url or "").strip() or "https://api.openai.com/v1").rstrip("/")
    url = base + "/audio/transcriptions"
    if post_json is None:
        def post_json(url_: str, headers: dict, body: bytes, content_type: str) -> tuple[int, str]:
            try:
                import httpx
            except Exception:  # noqa: BLE001
                raise SttError("음성 인식 연결 도구를 찾지 못했어요.", "permanent") from None
            try:
                with httpx.Client(timeout=timeout, trust_env=False, follow_redirects=False) as client:
                    res = client.post(url_, headers={**headers, "Content-Type": content_type}, content=body)
                    return int(res.status_code), res.text
            except Exception as exc:  # noqa: BLE001
                raise SttError("OpenAI 음성 인식 서버에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.", "transient") from exc
    data, ctype = _multipart({"model": model, "language": "ko", "response_format": "json"},
                             {"file": ("audio.wav", wav, "audio/wav")})
    headers = {"Authorization": "Bearer " + key}
    status, text = post_json(url, headers, data, ctype)
    if status in (400, 404) and model != OPENAI_STT_FALLBACK:
        data2, ctype2 = _multipart({"model": OPENAI_STT_FALLBACK, "language": "ko", "response_format": "json"},
                                   {"file": ("audio.wav", wav, "audio/wav")})
        status, text = post_json(url, headers, data2, ctype2)
    if status in (401, 403):
        raise SttError("OpenAI API 키가 올바르지 않거나 권한이 없어요. 키를 다시 확인해 주세요.", "auth")
    if status == 429:
        raise SttError("음성 인식 요청이 너무 잦아요. 잠시 뒤에 다시 말해 주세요.", "transient")
    if status in (301, 302, 303, 307, 308):
        raise SttError("음성 인식 주소가 다른 곳으로 바뀌어 거부했어요.", "permanent")
    if status >= 400:
        raise SttError("음성 인식을 하지 못했어요. 잠시 뒤에 다시 시도해 주세요.", "transient")
    try:
        payload = json.loads(text or "{}")
        if isinstance(payload, dict) and _no_speech_prob_too_high(payload):
            return ""
        transcript = str(payload.get("text") or "").strip() if isinstance(payload, dict) else str(text or "").strip()
    except ValueError:
        transcript = str(text or "").strip()
    return drop_hallucination(transcript)


# ── 로컬 whisper.cpp (루프백 전용) ────────────────────────────
def is_loopback_host(host: str) -> bool:
    return str(host or "").strip().lower() in ("127.0.0.1", "localhost", "::1")


def loopback_request(port: int, path: str, body: bytes, content_type: str, *, timeout: float = 60.0) -> tuple[int, str]:
    """127.0.0.1 직결 HTTP 요청. 프록시를 쓰지 않고 3xx 리다이렉트를 거부한다."""
    try:
        p = int(port)
    except (TypeError, ValueError):
        raise SttError("로컬 서버 포트가 올바르지 않아요.", "permanent") from None
    if not (1 <= p <= 65535):
        raise SttError("로컬 서버 포트가 올바르지 않아요.", "permanent")
    if not str(path or "").startswith("/"):
        raise SttError("로컬 서버 요청 경로가 올바르지 않아요.", "permanent")
    conn = http.client.HTTPConnection("127.0.0.1", p, timeout=timeout)
    try:
        conn.request("POST", path, body=body, headers={"Host": f"127.0.0.1:{p}", "Content-Type": content_type,
                                                       "Content-Length": str(len(body)), "Connection": "close"})
        res = conn.getresponse()
        raw = res.read()
        status = int(res.status)
        if status in (301, 302, 303, 307, 308):
            raise SttError("로컬 서버가 다른 곳으로 보내려 해서 거부했어요.", "permanent")
        if status >= 400:
            raise SttError("로컬 음성 인식이 실패했어요. 모델 파일을 확인해 주세요.", "transient")
        return status, raw.decode("utf-8", errors="replace")
    except SttError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise SttError("로컬 음성 인식 서버에 연결하지 못했어요.", "transient") from exc
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass


def _warmup_silence_wav(seconds: float = WARMUP_SILENCE_SECONDS) -> bytes:
    """v0.8.4: Large GPU 예열용 짧은 무음 WAV(16kHz 모노 16비트)."""
    frames = max(1, int(16000 * float(seconds)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * frames)
    return buf.getvalue()


class LocalWhisperServer:
    """whisper-server.exe 를 127.0.0.1 임의 포트로 띄우고 재사용한다."""

    def __init__(self, settings, *, popen=None, request=None, port_picker=None, model: str | None = None):
        self.settings = settings
        self.model_name = str(model or selected_model(settings)).strip().lower()
        if self.model_name not in LOCAL_MODELS:
            self.model_name = "small"
        self.exe = whisper_server_exe(settings, self.model_name)
        self.model = whisper_model_path(settings, self.model_name)
        self.port: int | None = None
        self.proc = None
        self._popen = popen or self._default_popen
        self._request = request or loopback_request
        self._port_picker = port_picker or self._free_port
        # v0.8.4: 시작 경합·예열과 실제 요청이 겹치지 않게 직렬화한다.
        self._start_lock = threading.RLock()
        self._infer_lock = threading.Lock()
        self._warm_lock = threading.Lock()
        self._warm_started = False
        self._warmed = False
        self._warm_finished = False
        self._warm_error = ""
        self._warm_seconds: float | None = None
        self._warm_gen = 0
        self._warm_thread: threading.Thread | None = None

    @staticmethod
    def _free_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])

    def _default_popen(self, args: list[str]):
        return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, shell=False, creationflags=CREATE_NO_WINDOW, cwd=str(self.exe.parent))

    def start(self) -> int:
        with self._start_lock:
            if self.proc is not None and self.proc.poll() is None and self.port:
                port = int(self.port)
            else:
                installed = (whisper_model_installed(self.settings, "large") if self.model_name == "large"
                             else whisper_installed(self.settings))
                if not installed:
                    if self.model_name == "large":
                        raise SttError("Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요. 먼저 Large 모델을 설치하거나 Small 모델을 사용해 주세요.", "permanent")
                    raise SttError("로컬 whisper.cpp 가 아직 설치되지 않았어요. 설정 › 음성에서 설치해 주세요.", "permanent")
                port = int(self._port_picker())
                self.port = port
                args = [str(self.exe), "--host", "127.0.0.1", "--port", str(port), "-m", str(self.model),
                        "--language", "auto",
                        "--no-speech-thold", str(NO_SPEECH_THOLD), "--suppress-nst"]
                if self.model_name == "large":
                    # CUDA 빌드는 GPU 사용이 기본값이다(끄는 옵션이 -ng). Large 는 GPU(CUDA) 전용.
                    args += ["--prompt", KOREAN_INITIAL_PROMPT]
                if vad_model_ready(self.settings):
                    args += ["--vad", "-vm", str(whisper_vad_model_path(self.settings))]
                self.proc = self._popen(args)
                deadline = time.monotonic() + LOCAL_START_TIMEOUT_S
                ready = False
                while time.monotonic() < deadline:
                    if getattr(self.proc, "poll", lambda: None)() not in (None, 0):
                        self.proc = None
                        if self.model_name == "large":
                            raise SttError("Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요. Small 모델을 사용해 주세요.", "permanent")
                        raise SttError("로컬 음성 인식 서버가 바로 꺼졌어요. 설치를 다시 해 주세요.", "permanent")
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                            ready = True
                            break
                    except OSError:
                        time.sleep(0.15)
                if not ready:
                    self._stop_proc()
                    if self.model_name == "large":
                        raise SttError("Large 모델 서버가 시간 안에 뜨지 않았어요. NVIDIA 그래픽 카드(CUDA)를 확인하거나 Small 모델을 사용해 주세요.", "transient")
                    raise SttError("로컬 음성 인식 서버가 시간 안에 뜨지 않았어요.", "transient")
        # 서버가 준비되면 Large(GPU)는 백그라운드에서 한 번 예열한다.
        self._schedule_warmup()
        return port

    def warm_up_async(self) -> bool:
        """Large(GPU) 서버를 백그라운드에서 시작하고 무음 0.5초로 한 번 예열한다."""
        if self.model_name != "large":
            return False
        with self._warm_lock:
            if self._warm_started or self._warmed:
                return False
            self._warm_started = True
            gen = self._warm_gen
            th = threading.Thread(target=self._warmup_worker, args=(gen,), daemon=True,
                                  name="broccoli-whisper-warmup")
            self._warm_thread = th
        th.start()
        return True

    def _schedule_warmup(self) -> None:
        if self.model_name != "large":
            return
        with self._warm_lock:
            if self._warm_started or self._warmed:
                return
            self._warm_started = True
            gen = self._warm_gen
            th = threading.Thread(target=self._warmup_worker, args=(gen,), daemon=True,
                                  name="broccoli-whisper-warmup")
            self._warm_thread = th
        th.start()

    def _warmup_worker(self, gen: int) -> None:
        started = time.monotonic()
        try:
            port = self.start()
            if gen != self._warm_gen:
                return
            # 예열은 CUDA 모델 로딩만 목표로 하므로 VAD 를 끄고 무음 0.5초를 그대로 추론시킨다.
            fields = {"response_format": "json", "no_speech_thold": str(NO_SPEECH_THOLD),
                      "suppress_non_speech": "true", "vad": "false"}
            data, ctype = _multipart(fields, {"file": ("warmup.wav", _warmup_silence_wav(), "audio/wav")})
            with self._infer_lock:
                self._request(port, "/inference", data, ctype)
            elapsed = time.monotonic() - started
            if gen == self._warm_gen:
                self._warm_seconds = round(elapsed, 3)
                self._warmed = True
                logger.info("Large 음성 모델 워밍업 완료: %.2f초", elapsed)
        except Exception as exc:  # noqa: BLE001 — 예열 실패는 앱을 멈추지 않고 로그만 남긴다
            if gen == self._warm_gen:
                self._warm_error = (str(exc) or type(exc).__name__)[:200]
                logger.warning("Large 음성 모델 워밍업 실패(다음 실제 요청에서 계속 진행): %s", self._warm_error)
        finally:
            if gen == self._warm_gen:
                self._warm_finished = True

    def warmup_status(self) -> dict:
        return {"model": self.model_name, "started": bool(self._warm_started),
                "finished": bool(self._warm_finished), "done": bool(self._warmed),
                "seconds": self._warm_seconds, "error": self._warm_error}

    def transcribe(self, wav: bytes) -> str:
        port = self.start()
        # v0.8.4: language=ko 고정 대신 한영 혼합 initial_prompt(prompt) 힌트를 싣는다.
        fields = {"response_format": "json", "prompt": KOREAN_INITIAL_PROMPT,
                  "no_speech_thold": str(NO_SPEECH_THOLD), "suppress_non_speech": "true"}
        if vad_model_ready(self.settings):
            fields["vad"] = "true"
        data, ctype = _multipart(fields, {"file": ("audio.wav", wav, "audio/wav")})
        # 워밍업이 진행 중이면 끝날 때까지 기다린 뒤 보낸다(동시 추론 충돌 방지).
        with self._infer_lock:
            status, body = self._request(port, "/inference", data, ctype)
        try:
            payload = json.loads(body or "{}")
            if isinstance(payload, dict) and _no_speech_prob_too_high(payload):
                return ""
            text = str(payload.get("text") or "").strip() if isinstance(payload, dict) else str(body or "").strip()
            return drop_hallucination(text)
        except ValueError:
            return drop_hallucination(str(body or "").strip())

    def _stop_proc(self) -> None:
        with self._start_lock:
            proc = self.proc
            self.proc = None
            self.port = None
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:  # noqa: BLE001
                    proc.kill()
        except Exception:  # noqa: BLE001
            pass

    def stop(self) -> None:
        with self._warm_lock:
            self._warm_gen += 1
            self._warm_started = False
            self._warmed = False
            self._warm_finished = False
            self._warm_error = ""
            self._warm_seconds = None
            self._warm_thread = None
        self._stop_proc()


_local_servers: dict[str, LocalWhisperServer] = {}
_local_lock = threading.Lock()


def local_server_for(settings) -> LocalWhisperServer:
    base = str(getattr(settings, "data_dir", "") or "default")
    model = selected_model(settings)
    key = f"{base}|{model}"
    with _local_lock:
        # 같은 데이터 폴더의 다른 모델 서버가 떠 있으면 내린다(모델 바꾸기 뒤 옛 모델 재사용 방지).
        stale = [k for k in _local_servers if k.startswith(base + "|") and k != key]
        for k in stale:
            try:
                _local_servers.pop(k).stop()
            except Exception:  # noqa: BLE001
                pass
        srv = _local_servers.get(key)
        if srv is None:
            srv = LocalWhisperServer(settings, model=model)
            _local_servers[key] = srv
        return srv


def warm_up_local_server(settings) -> bool:
    """v0.8.4: PTT 활성·앱 시작 시 Large(GPU) 로컬 서버를 백그라운드에서 준비·예열한다."""
    try:
        if selected_model(settings) != "large":
            return False
        if not whisper_model_installed(settings, "large"):
            return False
        srv = local_server_for(settings)
        return srv.warm_up_async()
    except Exception as exc:  # noqa: BLE001 — 예열 예약 실패는 앱 동작을 막지 않는다
        logger.warning("Large 음성 모델 워밍업 예약 실패: %s", (str(exc) or type(exc).__name__)[:200])
        return False


def stop_local_servers() -> None:
    with _local_lock:
        servers = list(_local_servers.values())
        _local_servers.clear()
    for srv in servers:
        try:
            srv.stop()
        except Exception:  # noqa: BLE001
            pass


# ── 통합 인식 ────────────────────────────────────────────────
def effective_stt_backend(settings, conn) -> str:
    """v0.8.6: 채팅 마이크와 전역 단축키(PTT)가 함께 쓰는 음성 엔진 하나를 정한다.

    voice.stt_backend 값이 있으면 그대로 따르고, 값이 없을 때만 로컬 Whisper 설치 여부로 정한다
    (Whisper 가 준비돼 있고 OpenAI 키가 없으면 local → 두 경로가 같은 엔진을 쓴다).
    """
    raw = str(repo.get_setting(conn, "voice.stt_backend", "") or "").strip().lower()
    if raw in ("local", "openai"):
        return raw
    try:
        if whisper_model_installed(settings, selected_model(settings, conn)):
            has_key, _ = openai_key_state(settings)
            if not has_key:
                return "local"
    except Exception:  # noqa: BLE001
        pass
    return "openai"


def transcribe(settings, conn, wav: bytes) -> str:
    """설정 voice.stt_backend 에 따라 OpenAI 또는 로컬로 인식한다."""
    backend = effective_stt_backend(settings, conn)
    if backend == "local":
        text = local_server_for(settings).transcribe(wav)
    else:
        vault = Vault(Path(settings.data_dir) / "vault.dat")
        key = vault.get(registry.key_ref("openai"))
        if not key:
            raise SttError("OpenAI API 키가 없어요. 설정 › AI 연결에서 키를 저장하거나 로컬 whisper.cpp 를 설치해 주세요.", "auth")
        base = registry.base_url_for(conn, "openai") or ""
        if base and not str(base).startswith("https://api.openai.com"):
            base = ""  # 사용자 지정 주소를 STT 에 쓰지 않는다
        text = transcribe_openai(wav, key, base_url=base)
    return _clean_text(text)


# 한국어 Whisper 가 무음/저음량에서 자주 뱉는 대표 환각 문구(v0.8.2)
HALLUCINATION_RE = re.compile(
    r"(?:^|\s)(?:mbc|kbs|sbs|mbc\s*뉴스|kbs\s*뉴스|sbs\s*뉴스)(?:\s*뉴스)?(?:입니다|데요|입니다\.?)?$"
    r"|시청해\s*주셔서\s*(?:감사합니다|고맙습니다)"
    r"|(?:구독과|좋아요와|좋아요\s*및|좋아요\s*구독|구독\s*좋아요)[^\n]{0,12}"
    r"|구독과\s*좋아요"
    r"|자막\s*(?:제공|by|:)"
    r"|다음\s*영상에서\s*(?:뵙겠습니다|만나요)"
    r"|(?:mbc|kbs|sbs)\s*뉴스\s*(?:입니다|였습니다)",
    re.I,
)


def drop_hallucination(text: str) -> str:
    """한국어 대표 환각 문구면 빈 문자열을 돌려준다(AI Drive 로 넘기기 전에 폐기)."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return ""
    low = t.lower()
    if low in ("mbc 뉴스", "kbs 뉴스", "sbs 뉴스", "시청해 주셔서 감사합니다", "구독과 좋아요", "자막 제공"):
        return ""
    if HALLUCINATION_RE.search(t):
        return ""
    return t


def _clean_text(text: str) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = drop_hallucination(t)
    return t[:1000]


def _no_speech_prob_too_high(payload: dict) -> bool:
    """응답에 no_speech_prob 가 있으면 0.6 이상인 조각만 있으면 무음으로 본다."""
    try:
        if "no_speech_prob" in payload and float(payload.get("no_speech_prob") or 0.0) >= NO_SPEECH_THOLD:
            return True
        segs = payload.get("segments") or []
        if isinstance(segs, list) and segs:
            probs = [float(s.get("no_speech_prob") or 0.0) for s in segs if isinstance(s, dict)]
            if probs and all(p >= NO_SPEECH_THOLD for p in probs):
                return True
    except (TypeError, ValueError):
        return False
    return False


# ── whisper.cpp 설치(다운로드 + 해시 확인) ─────────────────────
_install_jobs: dict[str, dict] = {}
_install_lock = threading.Lock()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _download_host(url: str) -> str:
    return re.sub(r"^https?://", "", str(url or "")).split("/", 1)[0].lower()


def _download_host_allowed(url: str) -> bool:
    """공식 릴리스 호스트와 HuggingFace CDN(*.hf.co / *.huggingface.co)만 https 로 허용한다."""
    if not str(url or "").lower().startswith("https://"):
        return False
    host = _download_host(url)
    if host in ALLOWED_DOWNLOAD_HOSTS:
        return True
    return host.endswith(".hf.co") or host.endswith(".huggingface.co")


def _default_fetch(url: str, dest: Path, known_size: int, progress_cb) -> None:
    host = _download_host(url)
    if not url.lower().startswith("https://") or host not in ALLOWED_DOWNLOAD_HOSTS:
        raise SttError("내려받을 수 없는 주소예요.", "permanent")
    req = urllib.request.Request(url, headers={"User-Agent": "Broccoli/0.8.4"})
    done = 0
    with urllib.request.urlopen(req, timeout=30) as res:  # noqa: S310 — https+허용 호스트만
        # 리다이렉트로 다른 호스트로 넘어갔으면 본문을 읽기 전에 거부한다.
        final_url = str(getattr(res, "geturl", lambda: url)() or url)
        if not _download_host_allowed(final_url):
            raise SttError("내려받을 수 없는 주소예요.", "permanent")
        with open(dest, "wb") as f:
            while True:
                chunk = res.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if known_size > 0:
                    progress_cb(min(100.0, done * 100.0 / known_size))
                if done > known_size * 1.5 + 10_000_000:
                    raise SttError("내려받는 파일이 예상보다 커요.", "permanent")


_fetch_to_file = _default_fetch


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            if not name.lower().startswith("release/"):
                continue
            base = name.split("/")[-1]
            if not base or base in (".", "..") or "/" in base or "\\" in base:
                continue
            target = dest_dir / base
            with zf.open(info) as src, open(target, "wb") as out:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)


def _save_manifest(settings, model: str, spec: dict, *, cuda_zip_sha256: str = "") -> None:
    """기존 설치 정보를 보존하면서 새 모델 항목을 매니페스트에 합친다."""
    manifest = whisper_manifest_path(settings)
    data: dict = {}
    try:
        if manifest.is_file():
            old = json.loads(manifest.read_text(encoding="utf-8"))
            if isinstance(old, dict):
                data = old
    except (OSError, ValueError, TypeError):
        data = {}
    models = data.get("models") if isinstance(data.get("models"), dict) else {}
    # 기존 최상위 small 정보가 있으면 models.small 로도 옮겨 둔다.
    if "small" not in models and (data.get("model_sha256") or data.get("model")):
        models["small"] = {"file": data.get("model") or MODEL_NAME, "sha256": data.get("model_sha256"),
                           "size": data.get("model_size"), "zip_sha256": data.get("zip_sha256")}
    entry = {"file": spec["name"], "sha256": spec["sha256"], "size": spec["size"]}
    if model == "small":
        entry["zip_sha256"] = WHISPER_ZIP_SHA256
        data.update({"version": WHISPER_VERSION, "zip_sha256": WHISPER_ZIP_SHA256,
                     "model": MODEL_NAME, "model_sha256": MODEL_SHA256, "model_size": MODEL_SIZE})
    else:
        entry["cuda_zip_sha256"] = cuda_zip_sha256 or WHISPER_CUDA_ZIP_SHA256
    models[model] = entry
    data["models"] = models
    data.update({"vad": VAD_MODEL_NAME, "vad_sha256": VAD_MODEL_SHA256, "vad_size": VAD_MODEL_SIZE})
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _ensure_vad_model(settings, state: dict) -> None:
    if vad_model_ready(settings):
        return
    model_dir = whisper_model_dir(settings)
    model_dir.mkdir(parents=True, exist_ok=True)
    vad_path = whisper_vad_model_path(settings)
    vad_part = model_dir / (VAD_MODEL_NAME + ".part")
    state.update({"stage": "vad", "progress": 99, "message": "무음 감지 모델을 준비하는 중…"})
    _fetch_to_file(VAD_MODEL_URL, vad_part, VAD_MODEL_SIZE, lambda p: None)
    if _sha256_file(vad_part) != VAD_MODEL_SHA256:
        try:
            vad_part.unlink()
        except OSError:
            pass
        raise SttError("내려받은 무음 감지 모델이 예상과 달라 설치를 멈췄어요.", "permanent")
    os.replace(vad_part, vad_path)


def _install_worker(settings, state: dict, model: str = "small") -> None:
    base = whisper_dir(settings)
    model = str(model or "small").strip().lower()
    if model not in LOCAL_MODELS:
        state.update({"status": "error", "message": "알 수 없는 음성 모델이에요."})
        return
    spec = model_spec(model)
    try:
        base.mkdir(parents=True, exist_ok=True)
        if model == "large":
            zip_path = base / "whisper-bin-win-cuda-12.4.0-x64.zip.part"
            state.update({"model": "large", "status": "downloading", "stage": "whisper.cpp",
                          "progress": 0, "message": "whisper.cpp CUDA 실행 파일을 내려받는 중… (약 736MB)"})
            _fetch_to_file(WHISPER_CUDA_ZIP_URL, zip_path, WHISPER_CUDA_ZIP_SIZE,
                           lambda p: state.update({"progress": round(p * 0.55, 1)}))
            got_zip = _sha256_file(zip_path)
            if got_zip != WHISPER_CUDA_ZIP_SHA256:
                try:
                    zip_path.unlink()
                except OSError:
                    pass
                raise SttError("내려받은 whisper.cpp CUDA 파일이 예상과 달라 설치를 멈췄어요.", "permanent")
            _safe_extract_zip(zip_path, whisper_cuda_bin_dir(settings))
            try:
                zip_path.unlink()
            except OSError:
                pass
            if not whisper_server_exe(settings, "large").is_file():
                raise SttError("whisper.cpp CUDA 실행 파일을 찾지 못했어요.", "permanent")
            model_dir = whisper_model_dir(settings)
            model_dir.mkdir(parents=True, exist_ok=True)
            model_path = whisper_model_path(settings, "large")
            model_part = model_dir / (LARGE_MODEL_NAME + ".part")
            state.update({"stage": "model", "progress": 55, "message": MODEL_MESSAGES["large"]})
            _fetch_to_file(LARGE_MODEL_URL, model_part, LARGE_MODEL_SIZE,
                           lambda p: state.update({"progress": round(55 + p * 0.44, 1)}))
            if _sha256_file(model_part) != LARGE_MODEL_SHA256:
                try:
                    model_part.unlink()
                except OSError:
                    pass
                raise SttError("내려받은 음성 모델 파일이 예상과 달라 설치를 멈췄어요.", "permanent")
            os.replace(model_part, model_path)
            _ensure_vad_model(settings, state)
            _save_manifest(settings, "large", spec, cuda_zip_sha256=WHISPER_CUDA_ZIP_SHA256)
            _select_local_if_unset(settings)
            state.update({"status": "done", "stage": "done", "progress": 100,
                          "message": "로컬 whisper.cpp Large 모델을 설치했어요."})
            return
        state.update({"model": "small"})
        zip_path = base / "whisper-bin-x64.zip.part"
        state.update({"status": "downloading", "stage": "whisper.cpp", "progress": 0, "message": "whisper.cpp 를 내려받는 중…"})
        _fetch_to_file(WHISPER_ZIP_URL, zip_path, WHISPER_ZIP_SIZE, lambda p: state.update({"progress": round(p * 0.25, 1)}))
        got = _sha256_file(zip_path)
        if got != WHISPER_ZIP_SHA256:
            try:
                zip_path.unlink()
            except OSError:
                pass
            raise SttError("내려받은 whisper.cpp 파일이 예상과 달라 설치를 멈췄어요.", "permanent")
        _safe_extract_zip(zip_path, whisper_bin_dir(settings))
        try:
            zip_path.unlink()
        except OSError:
            pass
        exe = whisper_server_exe(settings)
        if not exe.is_file():
            raise SttError("whisper.cpp 실행 파일을 찾지 못했어요.", "permanent")
        model_dir = whisper_model_dir(settings)
        model_dir.mkdir(parents=True, exist_ok=True)
        model_path = whisper_model_path(settings)
        model_part = model_dir / (MODEL_NAME + ".part")
        state.update({"stage": "model", "progress": 25, "message": MODEL_MESSAGES["small"]})
        _fetch_to_file(MODEL_URL, model_part, MODEL_SIZE, lambda p: state.update({"progress": round(25 + p * 0.75, 1)}))
        got_model = _sha256_file(model_part)
        if got_model != MODEL_SHA256:
            try:
                model_part.unlink()
            except OSError:
                pass
            raise SttError("내려받은 음성 모델 파일이 예상과 달라 설치를 멈췄어요.", "permanent")
        os.replace(model_part, model_path)
        _ensure_vad_model(settings, state)
        _save_manifest(settings, "small", spec)
        _select_local_if_unset(settings)
        state.update({"status": "done", "stage": "done", "progress": 100, "message": "로컬 whisper.cpp 를 설치했어요."})
    except SttError as exc:
        state.update({"status": "error", "message": exc.message})
    except Exception:  # noqa: BLE001
        state.update({"status": "error", "message": "로컬 whisper.cpp 를 설치하지 못했어요. 인터넷 연결을 확인하고 다시 시도해 주세요."})


def _select_local_if_unset(settings) -> None:
    """v0.8.6: 로컬 모델이 준비됐고 음성 엔진을 아직 정하지 않았으며 OpenAI 키도 없으면 로컬(Whisper)로 맞춘다."""
    try:
        conn = connect(settings.db_path)
        try:
            cur = str(repo.get_setting(conn, "voice.stt_backend", "") or "").strip().lower()
            if cur in ("local", "openai"):
                return
            has_key, _ = openai_key_state(settings)
            if not has_key:
                repo.set_setting(conn, "voice.stt_backend", "local")
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 — 설정 기록 실패가 설치는 그대로 진행
        pass


def start_install(settings, *, model: str | None = None, background: bool = True) -> dict:
    model = str(model or selected_model(settings)).strip().lower()
    if model not in LOCAL_MODELS:
        raise SttError("알 수 없는 음성 모델이에요.", "permanent")
    if whisper_model_installed(settings, model):
        _select_local_if_unset(settings)
        label = "Large 모델" if model == "large" else "로컬 whisper.cpp"
        return {"model": model, "status": "done", "stage": "done", "progress": 100,
                "message": f"{label}이 이미 준비됐어요. 다시 내려받지 않아요.", "installed": True}
    key = str(settings.data_dir)
    with _install_lock:
        cur = _install_jobs.get(key)
        if cur and cur.get("status") == "downloading" and str(cur.get("model") or "") == model:
            return dict(cur)
        state = {"model": model, "status": "downloading", "stage": "start", "progress": 0, "message": "설치를 준비하는 중…"}
        _install_jobs[key] = state
    if background:
        threading.Thread(target=_install_worker, args=(settings, state, model), daemon=True, name="broccoli-whisper-install").start()
    else:
        _install_worker(settings, state, model)
    return dict(state)


def install_status(settings, *, selected: str | None = None) -> dict:
    key = str(settings.data_dir)
    with _install_lock:
        state = dict(_install_jobs.get(key) or {})
    if not state:
        state = {"status": "idle", "stage": "", "progress": 0, "message": ""}
    sel = str(selected or selected_model(settings))
    state["installed"] = whisper_installed(settings, selected=sel)
    state.setdefault("model", sel)
    try:
        state["small_installed"] = whisper_model_installed(settings, "small")
        state["large_installed"] = whisper_model_installed(settings, "large")
    except Exception:  # noqa: BLE001
        pass
    return state


__all__ = [
    "SttError", "WHISPER_VERSION", "WHISPER_ZIP_URL", "WHISPER_ZIP_SHA256", "MODEL_NAME", "MODEL_URL",
    "MODEL_SHA256", "MODEL_SIZE", "LARGE_MODEL_NAME", "LARGE_MODEL_URL", "LARGE_MODEL_SHA256", "LARGE_MODEL_SIZE",
    "WHISPER_CUDA_ZIP_URL", "WHISPER_CUDA_ZIP_SHA256", "WHISPER_CUDA_ZIP_SIZE", "LOCAL_MODELS", "MODEL_LABELS",
    "KOREAN_INITIAL_PROMPT", "VAD_MODEL_NAME", "VAD_MODEL_URL", "VAD_MODEL_SHA256", "VAD_MODEL_SIZE", "NO_SPEECH_THOLD",
    "HALLUCINATION_RE", "drop_hallucination", "vad_model_ready", "whisper_vad_model_path", "scan_stt", "scan_gpu",
    "model_spec", "whisper_models", "selected_model", "whisper_model_installed", "whisper_model_path",
    "whisper_cuda_bin_dir", "transcribe_openai", "transcribe", "effective_stt_backend", "LocalWhisperServer",
    "local_server_for", "stop_local_servers", "is_loopback_host", "loopback_request",
    "start_install", "install_status", "whisper_installed", "whisper_server_exe",
    "WARMUP_SILENCE_SECONDS", "warm_up_local_server",
]
