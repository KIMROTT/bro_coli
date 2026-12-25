"""v0.8.4 로컬 Whisper 모델 선택(Small/Large) · GPU(CUDA) 스캔 · 모델별 설치/실행 테스트."""

from __future__ import annotations

import hashlib
import io
import json
import socket
import zipfile

import pytest

from broccoli.core import stt
from broccoli.db import repo
from broccoli.db.connection import connect


def _fake_large_install(settings, monkeypatch, *, cuda_ok=True):
    cbuf = io.BytesIO()
    with zipfile.ZipFile(cbuf, "w") as zf:
        zf.writestr("Release/whisper-server.exe", b"cuda-server-exe")
        zf.writestr("Release/ggml-cuda.dll", b"cuda-dll")
        zf.writestr("Other/skip.txt", b"skip")
    cuda_bytes = cbuf.getvalue()
    model_bytes = b"LARGE-MODEL-BYTES"
    vad_bytes = b"VAD-BYTES"
    monkeypatch.setattr(stt, "WHISPER_CUDA_ZIP_URL", "https://github.com/example/cuda.zip")
    monkeypatch.setattr(stt, "WHISPER_CUDA_ZIP_SHA256", hashlib.sha256(cuda_bytes).hexdigest())
    monkeypatch.setattr(stt, "WHISPER_CUDA_ZIP_SIZE", len(cuda_bytes))
    monkeypatch.setattr(stt, "LARGE_MODEL_URL", "https://huggingface.co/example/large.bin")
    monkeypatch.setattr(stt, "LARGE_MODEL_SHA256", hashlib.sha256(model_bytes).hexdigest())
    monkeypatch.setattr(stt, "LARGE_MODEL_SIZE", len(model_bytes))
    monkeypatch.setattr(stt, "VAD_MODEL_SHA256", hashlib.sha256(vad_bytes).hexdigest())
    monkeypatch.setattr(stt, "VAD_MODEL_SIZE", len(vad_bytes))
    seen = []

    def fetch(url, dest, known_size, progress_cb):
        seen.append(url)
        if url == stt.WHISPER_CUDA_ZIP_URL:
            dest.write_bytes(cuda_bytes)
        elif url == stt.VAD_MODEL_URL:
            dest.write_bytes(vad_bytes)
        else:
            dest.write_bytes(model_bytes)
        progress_cb(50.0)

    monkeypatch.setattr(stt, "_fetch_to_file", fetch)
    return {"seen": seen, "model": model_bytes, "vad": vad_bytes, "cuda": cuda_bytes}


def test_whisper_asset_constants_are_pinned():
    assert stt.LARGE_MODEL_NAME == "ggml-large-v3-turbo-q5_0.bin"
    assert stt.LARGE_MODEL_URL == "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin"
    assert stt.LARGE_MODEL_SHA256 == "394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2"
    assert stt.LARGE_MODEL_SIZE == 574_041_195
    assert stt.WHISPER_CUDA_ZIP_URL.endswith("whisper-bin-win-cuda-12.4.0-x64.zip")
    assert stt.WHISPER_CUDA_ZIP_SHA256 == "34f872ce724ca1ff0a4afca481853e5ee74250f8cb22153e499f953562846039"
    assert stt.WHISPER_CUDA_ZIP_SIZE == 735_571_214
    assert stt.model_spec("small")["sha256"] == stt.MODEL_SHA256
    assert stt.model_spec("large")["device"] == "cuda"
    assert stt.model_spec("small")["device"] == "cpu"
    assert "CPU" in stt.MODEL_LABELS["small"] and "GPU" in stt.MODEL_LABELS["large"]


def test_download_host_allowed_allows_hf_cdn_and_rejects_others():
    assert stt._download_host_allowed("https://us.aws.cdn.hf.co/xet-bridge-us/file")
    assert stt._download_host_allowed("https://cdn-lfs.huggingface.co/file")
    assert stt._download_host_allowed("https://github.com/org/repo/releases/download/x.zip")
    assert not stt._download_host_allowed("https://evil.example/file")
    assert not stt._download_host_allowed("http://huggingface.co/file")


def test_gpu_scan_ok_and_failure_reasons(monkeypatch):
    def runner_ok(args, timeout=5.0):
        assert "--query-gpu" in " ".join(args)
        return 0, "NVIDIA GeForce RTX 5060 Ti, 621.40, 16311 MiB, 12.0\n", ""

    out = stt.scan_gpu(smi_exe="nvidia-smi", runner=runner_ok, cuda_checker=lambda: True)
    assert out["ok"] is True and out["reason"] == "ok"
    assert out["gpus"][0]["name"] == "NVIDIA GeForce RTX 5060 Ti"
    assert out["gpus"][0]["memory_mb"] == 16311
    assert out["gpus"][0]["compute_cap"] == "12.0"
    assert "RTX 5060 Ti" in out["message"]

    missing = stt.scan_gpu(smi_exe="", runner=runner_ok, cuda_checker=lambda: True)
    assert missing["ok"] is False and missing["reason"] == "no_nvidia_smi"
    assert "Small 모델" in missing["message"]

    no_gpu = stt.scan_gpu(smi_exe="nvidia-smi", runner=lambda *a, **k: (0, "", ""), cuda_checker=lambda: True)
    assert no_gpu["ok"] is False and no_gpu["reason"] == "no_gpu"

    no_cuda = stt.scan_gpu(smi_exe="nvidia-smi", runner=runner_ok, cuda_checker=lambda: False)
    assert no_cuda["ok"] is False and no_cuda["reason"] == "cuda_missing"
    assert no_cuda["gpus"] and "드라이버" in no_cuda["message"]


def test_gpu_scan_real_machine_returns_shape():
    out = stt.scan_gpu()
    assert isinstance(out, dict) and "ok" in out and "gpus" in out and "message" in out
    if out["ok"]:
        assert out["gpus"] and out["gpus"][0]["name"]


def test_large_install_downloads_cuda_and_verifies_hash(settings, monkeypatch):
    fake = _fake_large_install(settings, monkeypatch)
    state = stt.start_install(settings, model="large", background=False)
    assert state["status"] == "done", state
    assert state["model"] == "large" and state["progress"] == 100
    assert fake["seen"] == [stt.WHISPER_CUDA_ZIP_URL, stt.LARGE_MODEL_URL, stt.VAD_MODEL_URL]
    assert stt.whisper_model_installed(settings, "large") is True
    assert stt.whisper_cuda_bin_dir(settings).joinpath("whisper-server.exe").read_bytes() == b"cuda-server-exe"
    assert stt.whisper_cuda_bin_dir(settings).joinpath("ggml-cuda.dll").read_bytes() == b"cuda-dll"
    assert not stt.whisper_cuda_bin_dir(settings).joinpath("skip.txt").exists()
    assert stt.whisper_model_path(settings, "large").read_bytes() == fake["model"]
    assert stt.whisper_vad_model_path(settings).read_bytes() == fake["vad"]
    data = json.loads(stt.whisper_manifest_path(settings).read_text(encoding="utf-8"))
    assert data["models"]["large"]["cuda_zip_sha256"] == stt.WHISPER_CUDA_ZIP_SHA256
    # small 은 설치 안 됨으로 남는다
    assert stt.whisper_model_installed(settings, "small") is False


def test_large_install_hash_mismatch_stops(settings, monkeypatch):
    def fetch(url, dest, known_size, progress_cb):
        dest.write_bytes(b"wrong-cuda-zip")

    monkeypatch.setattr(stt, "WHISPER_CUDA_ZIP_SHA256", "0" * 64)
    monkeypatch.setattr(stt, "WHISPER_CUDA_ZIP_SIZE", 10)
    monkeypatch.setattr(stt, "_fetch_to_file", fetch)
    state = stt.start_install(settings, model="large", background=False)
    assert state["status"] == "error" and "예상과 달라" in state["message"]
    assert stt.whisper_model_installed(settings, "large") is False


def test_install_unknown_model_rejected(settings):
    with pytest.raises(stt.SttError):
        stt.start_install(settings, model="medium")


def test_small_install_then_large_keeps_both(settings, monkeypatch):
    # small 먼저 설치(가짜 자산)
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("Release/whisper-server.exe", b"cpu-server")
    zip_bytes = zbuf.getvalue()
    model_bytes = b"SMALL-MODEL"
    vad_bytes = b"VAD-BYTES"
    monkeypatch.setattr(stt, "WHISPER_ZIP_SHA256", hashlib.sha256(zip_bytes).hexdigest())
    monkeypatch.setattr(stt, "WHISPER_ZIP_SIZE", len(zip_bytes))
    monkeypatch.setattr(stt, "MODEL_SHA256", hashlib.sha256(model_bytes).hexdigest())
    monkeypatch.setattr(stt, "MODEL_SIZE", len(model_bytes))
    monkeypatch.setattr(stt, "VAD_MODEL_SHA256", hashlib.sha256(vad_bytes).hexdigest())
    monkeypatch.setattr(stt, "VAD_MODEL_SIZE", len(vad_bytes))

    def fetch_small(url, dest, known_size, progress_cb):
        if url == stt.WHISPER_ZIP_URL:
            dest.write_bytes(zip_bytes)
        elif url == stt.VAD_MODEL_URL:
            dest.write_bytes(vad_bytes)
        else:
            dest.write_bytes(model_bytes)
        progress_cb(100.0)

    monkeypatch.setattr(stt, "_fetch_to_file", fetch_small)
    assert stt.start_install(settings, model="small", background=False)["status"] == "done"
    assert stt.whisper_model_installed(settings, "small") is True

    fake = _fake_large_install(settings, monkeypatch)
    state = stt.start_install(settings, model="large", background=False)
    assert state["status"] == "done", state
    assert fake["seen"] == [stt.WHISPER_CUDA_ZIP_URL, stt.LARGE_MODEL_URL]  # VAD 는 기존 것 재사용
    assert stt.whisper_model_installed(settings, "small") is True
    assert stt.whisper_model_installed(settings, "large") is True


def test_selected_model_reads_setting(settings):
    assert stt.selected_model(settings) == "small"
    conn = connect(settings.db_path)
    try:
        repo.set_setting(conn, "voice.local_model", "large")
    finally:
        conn.close()
    assert stt.selected_model(settings) == "large"


def test_large_local_server_uses_cuda_exe_and_prompt(settings, monkeypatch):
    monkeypatch.setattr(stt, "LARGE_MODEL_SHA256", "largehash")
    monkeypatch.setattr(stt, "LARGE_MODEL_SIZE", 3)
    stt.whisper_cuda_bin_dir(settings).mkdir(parents=True, exist_ok=True)
    stt.whisper_cuda_bin_dir(settings).joinpath("whisper-server.exe").write_bytes(b"exe")
    stt.whisper_model_dir(settings).mkdir(parents=True, exist_ok=True)
    stt.whisper_model_path(settings, "large").write_bytes(b"abc")
    stt.whisper_manifest_path(settings).write_text(json.dumps({
        "models": {"large": {"file": stt.LARGE_MODEL_NAME, "sha256": "largehash", "size": 3,
                             "cuda_zip_sha256": stt.WHISPER_CUDA_ZIP_SHA256}}}), encoding="utf-8")
    assert stt.whisper_model_installed(settings, "large") is True

    srv_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv_sock.bind(("127.0.0.1", 0))
    srv_sock.listen(1)
    port = srv_sock.getsockname()[1]

    class Proc:
        def __init__(self, args):
            self.args = args
            self.terminated = False

        def poll(self):
            return 0 if self.terminated else None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    procs = []
    sent = {}

    def popen(args):
        p = Proc(args)
        procs.append(p)
        return p

    def request(port_, path, body, ctype):
        sent["body"] = body
        return 200, '{"text": "크롬 열어줘"}'

    monkeypatch.setattr(stt, "vad_model_ready", lambda s: True)
    srv = stt.LocalWhisperServer(settings, popen=popen, request=request, port_picker=lambda: port, model="large")
    try:
        out = srv.transcribe(b"RIFF....WAVE")
    finally:
        srv.stop()
        srv_sock.close()
    assert out == "크롬 열어줘"
    args = procs[0].args
    assert args[0].endswith("bin-cuda\\whisper-server.exe") or args[0].endswith("bin-cuda/whisper-server.exe")
    assert "-m" in args and args[args.index("-m") + 1] == str(stt.whisper_model_path(settings, "large"))
    assert "--prompt" in args and stt.KOREAN_INITIAL_PROMPT in args
    assert "--language" in args and args[args.index("--language") + 1] == "auto"
    assert "-ng" not in args and "--no-gpu" not in args  # CUDA 빌드는 GPU 기본 사용
    assert b'name="prompt"' in sent["body"] and b'name="language"' not in sent["body"]
    assert b'name="vad"' in sent["body"] and b'name="no_speech_thold"' in sent["body"]


def test_large_install_progress_stays_in_range(settings, monkeypatch):
    _fake_large_install(settings, monkeypatch)
    orig = stt._fetch_to_file
    seen: list[float] = []
    state: dict = {}

    def wrapped(url, dest, known_size, progress_cb):
        def tracked(p):
            progress_cb(p)
            if isinstance(state.get("progress"), (int, float)):
                seen.append(float(state["progress"]))
        orig(url, dest, known_size, tracked)

    monkeypatch.setattr(stt, "_fetch_to_file", wrapped)
    stt._install_worker(settings, state, "large")
    assert state["status"] == "done"
    assert seen and all(0 <= p <= 100 for p in seen), seen
    assert 27.5 in seen and 77.0 in seen, seen


def test_gpu_scan_api_and_large_install_guard(client, auth, monkeypatch):
    monkeypatch.setattr(stt, "scan_gpu", lambda: {"ok": False, "gpus": [], "reason": "no_gpu",
                                                  "message": "NVIDIA 그래픽 카드(CUDA)를 찾지 못했어요. Small 모델을 사용해 주세요."})
    r = client.post("/api/voice/stt/gpu-scan", headers=auth, json={})
    assert r.status_code == 200 and r.json()["ok"] is False and "NVIDIA" in r.json()["message"]

    r2 = client.post("/api/voice/stt/install", headers=auth, json={"model": "large"})
    assert r2.status_code == 422 and "NVIDIA" in r2.json()["error"]["message"]

    started = {}

    def fake_start(settings, *, model=None, background=True):
        started["model"] = model
        return {"status": "downloading", "model": model, "progress": 0, "message": "start"}

    monkeypatch.setattr(stt, "scan_gpu", lambda: {"ok": True, "gpus": [{"name": "NVIDIA RTX"}], "reason": "ok", "message": "ok"})
    monkeypatch.setattr(stt, "start_install", fake_start)
    monkeypatch.setattr(stt, "whisper_model_installed", lambda s, m="small": False)
    r3 = client.post("/api/voice/stt/install", headers=auth, json={"model": "large"})
    assert r3.status_code == 200 and r3.json()["model"] == "large"
    assert started["model"] == "large"


def test_voice_config_local_model_validation_and_status(client, auth, monkeypatch):
    r = client.put("/api/voice/config", headers=auth, json={"local_model": "large"})
    assert r.status_code == 200 and r.json()["status"]["local_model"] == "large"
    bad = client.put("/api/voice/config", headers=auth, json={"local_model": "medium"})
    assert bad.status_code == 422

    # large 선택 상태에서 로컬 backend 켜기는 설치 전이라 거부
    monkeypatch.setattr(stt, "whisper_model_installed", lambda s, m="small": False)
    r2 = client.put("/api/voice/config", headers=auth, json={"stt_backend": "local"})
    assert r2.status_code == 422 and "Large 모델" in r2.json()["error"]["message"]

    st = client.get("/api/voice/status", headers=auth).json()
    for key in ("local_model", "small_installed", "large_installed", "fast_model", "fast_model_ready", "fast_model_note"):
        assert key in st, key
    assert st["local_model"] == "large"


def test_settings_snapshot_has_v084_keys(client, auth):
    from broccoli.api import routes_settings
    snap = client.get("/api/settings", headers=auth).json()
    assert snap["settings"]["voice.local_model"] == "small"
    assert snap["settings"]["drive.fast_model"] is None
    assert "voice.local_model" in routes_settings.USER_SETTING_KEYS
    assert "drive.fast_model" in routes_settings.USER_SETTING_KEYS
