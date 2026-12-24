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
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
import zipfile
from pathlib import Path

from ..db import repo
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


def whisper_server_exe(settings) -> Path:
    return whisper_bin_dir(settings) / "whisper-server.exe"


def whisper_model_path(settings) -> Path:
    return whisper_model_dir(settings) / MODEL_NAME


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


def whisper_installed(settings) -> bool:
    exe, model, manifest = whisper_server_exe(settings), whisper_model_path(settings), whisper_manifest_path(settings)
    if not (exe.is_file() and model.is_file() and manifest.is_file()):
        return False
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        return (data.get("model_sha256") == MODEL_SHA256 and data.get("zip_sha256") == WHISPER_ZIP_SHA256
                and int(data.get("model_size") or 0) == MODEL_SIZE)
    except (OSError, ValueError, TypeError):
        return False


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


def scan_stt(settings) -> dict:
    """OpenAI 키와 로컬 whisper.cpp 설치 상태를 스캔해 화면에 보여 줄 선택지를 만든다."""
    has_key, last4 = openai_key_state(settings)
    installed = whisper_installed(settings)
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
            "options": options}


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


class LocalWhisperServer:
    """whisper-server.exe 를 127.0.0.1 임의 포트로 띄우고 재사용한다."""

    def __init__(self, settings, *, popen=None, request=None, port_picker=None):
        self.settings = settings
        self.exe = whisper_server_exe(settings)
        self.model = whisper_model_path(settings)
        self.port: int | None = None
        self.proc = None
        self._popen = popen or self._default_popen
        self._request = request or loopback_request
        self._port_picker = port_picker or self._free_port

    @staticmethod
    def _free_port() -> int:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])

    def _default_popen(self, args: list[str]):
        return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, shell=False, creationflags=CREATE_NO_WINDOW, cwd=str(self.exe.parent))

    def start(self) -> int:
        if self.proc is not None and self.proc.poll() is None and self.port:
            return self.port
        if not whisper_installed(self.settings):
            raise SttError("로컬 whisper.cpp 가 아직 설치되지 않았어요. 설정 › 음성에서 설치해 주세요.", "permanent")
        port = int(self._port_picker())
        self.port = port
        args = [str(self.exe), "--host", "127.0.0.1", "--port", str(port), "-m", str(self.model),
                "--no-speech-thold", str(NO_SPEECH_THOLD), "--suppress-nst"]
        if vad_model_ready(self.settings):
            args += ["--vad", "-vm", str(whisper_vad_model_path(self.settings))]
        self.proc = self._popen(args)
        deadline = time.monotonic() + LOCAL_START_TIMEOUT_S
        while time.monotonic() < deadline:
            if getattr(self.proc, "poll", lambda: None)() not in (None, 0):
                self.proc = None
                raise SttError("로컬 음성 인식 서버가 바로 꺼졌어요. 설치를 다시 해 주세요.", "permanent")
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    return port
            except OSError:
                time.sleep(0.15)
        self.stop()
        raise SttError("로컬 음성 인식 서버가 시간 안에 뜨지 않았어요.", "transient")

    def transcribe(self, wav: bytes) -> str:
        port = self.start()
        fields = {"response_format": "json", "language": "ko",
                  "no_speech_thold": str(NO_SPEECH_THOLD), "suppress_non_speech": "true"}
        if vad_model_ready(self.settings):
            fields["vad"] = "true"
        data, ctype = _multipart(fields, {"file": ("audio.wav", wav, "audio/wav")})
        status, body = self._request(port, "/inference", data, ctype)
        try:
            payload = json.loads(body or "{}")
            if isinstance(payload, dict) and _no_speech_prob_too_high(payload):
                return ""
            text = str(payload.get("text") or "").strip() if isinstance(payload, dict) else str(body or "").strip()
            return drop_hallucination(text)
        except ValueError:
            return drop_hallucination(str(body or "").strip())

    def stop(self) -> None:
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


_local_servers: dict[str, LocalWhisperServer] = {}
_local_lock = threading.Lock()


def local_server_for(settings) -> LocalWhisperServer:
    key = str(getattr(settings, "data_dir", "") or "default")
    with _local_lock:
        srv = _local_servers.get(key)
        if srv is None:
            srv = LocalWhisperServer(settings)
            _local_servers[key] = srv
        return srv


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
def transcribe(settings, conn, wav: bytes) -> str:
    """설정 voice.stt_backend 에 따라 OpenAI 또는 로컬로 인식한다."""
    backend = str(repo.get_setting(conn, "voice.stt_backend", "openai") or "openai").strip().lower()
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


def _default_fetch(url: str, dest: Path, known_size: int, progress_cb) -> None:
    host = re.sub(r"^https?://", "", url).split("/", 1)[0].lower()
    if not url.lower().startswith("https://") or host not in ALLOWED_DOWNLOAD_HOSTS:
        raise SttError("내려받을 수 없는 주소예요.", "permanent")
    req = urllib.request.Request(url, headers={"User-Agent": "Broccoli/0.8.3"})
    done = 0
    with urllib.request.urlopen(req, timeout=30) as res, open(dest, "wb") as f:  # noqa: S310 — https+허용 호스트만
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


def _install_worker(settings, state: dict) -> None:
    base = whisper_dir(settings)
    try:
        base.mkdir(parents=True, exist_ok=True)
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
        state.update({"stage": "model", "progress": 25, "message": "한국어 음성 모델을 내려받는 중… (약 466MB)"})
        _fetch_to_file(MODEL_URL, model_part, MODEL_SIZE, lambda p: state.update({"progress": round(25 + p * 0.75, 1)}))
        got_model = _sha256_file(model_part)
        if got_model != MODEL_SHA256:
            try:
                model_part.unlink()
            except OSError:
                pass
            raise SttError("내려받은 음성 모델 파일이 예상과 달라 설치를 멈췄어요.", "permanent")
        os.replace(model_part, model_path)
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
        whisper_manifest_path(settings).write_text(json.dumps({
            "version": WHISPER_VERSION, "zip_sha256": WHISPER_ZIP_SHA256,
            "model": MODEL_NAME, "model_sha256": MODEL_SHA256, "model_size": MODEL_SIZE,
            "vad": VAD_MODEL_NAME, "vad_sha256": VAD_MODEL_SHA256, "vad_size": VAD_MODEL_SIZE,
        }, ensure_ascii=False), encoding="utf-8")
        state.update({"status": "done", "stage": "done", "progress": 100, "message": "로컬 whisper.cpp 를 설치했어요."})
    except SttError as exc:
        state.update({"status": "error", "message": exc.message})
    except Exception:  # noqa: BLE001
        state.update({"status": "error", "message": "로컬 whisper.cpp 를 설치하지 못했어요. 인터넷 연결을 확인하고 다시 시도해 주세요."})


def start_install(settings, *, background: bool = True) -> dict:
    key = str(settings.data_dir)
    with _install_lock:
        cur = _install_jobs.get(key)
        if cur and cur.get("status") == "downloading":
            return dict(cur)
        state = {"status": "downloading", "stage": "start", "progress": 0, "message": "설치를 준비하는 중…"}
        _install_jobs[key] = state
    if background:
        threading.Thread(target=_install_worker, args=(settings, state), daemon=True, name="broccoli-whisper-install").start()
    else:
        _install_worker(settings, state)
    return dict(state)


def install_status(settings) -> dict:
    key = str(settings.data_dir)
    with _install_lock:
        state = dict(_install_jobs.get(key) or {})
    if not state:
        state = {"status": "idle", "stage": "", "progress": 0, "message": ""}
    state["installed"] = whisper_installed(settings)
    return state


__all__ = [
    "SttError", "WHISPER_VERSION", "WHISPER_ZIP_URL", "WHISPER_ZIP_SHA256", "MODEL_NAME", "MODEL_URL",
    "MODEL_SHA256", "MODEL_SIZE", "VAD_MODEL_NAME", "VAD_MODEL_URL", "VAD_MODEL_SHA256", "VAD_MODEL_SIZE", "NO_SPEECH_THOLD", "HALLUCINATION_RE", "drop_hallucination", "vad_model_ready", "whisper_vad_model_path", "scan_stt", "transcribe_openai", "transcribe", "LocalWhisperServer",
    "local_server_for", "stop_local_servers", "is_loopback_host", "loopback_request",
    "start_install", "install_status", "whisper_installed", "whisper_server_exe", "whisper_model_path",
]
