"""마이크 녹음(Win32 waveIn, ctypes)과 WAV·무음 판정 도우미.

- 새 pip 의존성 없이 Windows 기본 winmm 으로 16kHz 모노 16비트 PCM 을 모은다.
- 실제 장치가 없는 테스트는 FakeRecorder 를 주입한다(이 모듈을 부르지 않는다).
"""

from __future__ import annotations

import io
import math
import struct
import sys
import threading
import time
import wave

IS_WINDOWS = sys.platform == "win32"
SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2
SILENCE_RMS = 420.0
SILENCE_SECONDS = 0.8
MIN_SPEECH_SECONDS = 0.25
MIC_LOW_RMS = 700.0
MAX_RECORD_SECONDS = 30.0
WAVE_MAPPER = 0xFFFFFFFF


class RecorderError(RuntimeError):
    """마이크 장치 없음·열기 실패·권한 오류."""


def pcm_to_wav(pcm: bytes, rate: int = SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH)
        wf.setframerate(int(rate))
        wf.writeframes(bytes(pcm or b""))
    return buf.getvalue()


def wav_to_pcm(wav: bytes) -> tuple[bytes, int]:
    """WAV 바이트 → (PCM, rate). 실패하면 RecorderError."""
    try:
        with wave.open(io.BytesIO(wav), "rb") as wf:
            return wf.readframes(wf.getnframes()), int(wf.getframerate())
    except Exception as exc:  # noqa: BLE001
        raise RecorderError("녹음 파일을 읽지 못했어요.") from exc


def wav_duration(wav: bytes) -> float:
    try:
        pcm, rate = wav_to_pcm(wav)
    except RecorderError:
        return 0.0
    return len(pcm) / float(SAMPLE_WIDTH * CHANNELS * max(1, rate))


def rms(pcm: bytes) -> float:
    """16비트 PCM 의 RMS(0~32768)."""
    n = len(pcm) // 2
    if n <= 0:
        return 0.0
    try:
        samples = struct.unpack("<" + "h" * n, pcm[: n * 2])
    except struct.error:
        return 0.0
    total = 0.0
    for s in samples:
        total += float(s) * float(s)
    return math.sqrt(total / n)


def is_silent(pcm: bytes, threshold: float = SILENCE_RMS) -> bool:
    return rms(pcm) < float(threshold)


def _enumerate_wavein_devices() -> list[dict]:
    """winmm waveIn 장치 목록. 테스트에서는 이 함수를 바꿔 끼운다."""
    if not IS_WINDOWS:
        return []
    import ctypes
    from ctypes import wintypes

    class WAVEINCAPSW(ctypes.Structure):
        _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                    ("szPname", wintypes.WCHAR * 32), ("dwFormats", wintypes.DWORD),
                    ("wChannels", wintypes.WORD), ("wReserved1", wintypes.WORD)]

    winmm = ctypes.windll.winmm
    n = int(winmm.waveInGetNumDevs())
    out: list[dict] = []
    for i in range(max(0, n)):
        caps = WAVEINCAPSW()
        try:
            res = int(winmm.waveInGetDevCapsW(ctypes.c_size_t(i), ctypes.byref(caps), ctypes.sizeof(caps)))
        except Exception:  # noqa: BLE001
            continue
        if res != 0:
            continue
        name = str(caps.szPname or "").strip() or f"마이크 {i + 1}"
        out.append({"index": i, "name": name})
    return out


def list_input_devices() -> list[dict]:
    """연결된 마이크(녹음 입력) 장치 목록 [{index, name}]."""
    try:
        return _enumerate_wavein_devices()
    except Exception:  # noqa: BLE001
        return []


def resolve_device_id(device_id) -> int:
    """설정값('' 또는 None → 기본 장치 WAVE_MAPPER). 잘못된 값도 기본 장치로 연다."""
    raw = str(device_id if device_id is not None else "").strip()
    if raw == "":
        return WAVE_MAPPER
    try:
        idx = int(raw)
    except (TypeError, ValueError):
        return WAVE_MAPPER
    return idx if 0 <= idx < 0xFFFF else WAVE_MAPPER


class WinRecorder:
    """winmm waveIn 16kHz 모노 16비트 녹음기."""

    BUFFER_BYTES = 8000  # 250ms
    BUFFER_COUNT = 8

    def __init__(self, device_id=None):
        self.device_id = device_id
        self._hwi = None
        self._chunks: list[bytes] = []

    def peek_pcm(self) -> bytes:
        """지금까지 모은 PCM 조각(실시간 미리보기용)."""
        try:
            return b"".join(list(self._chunks))
        except Exception:  # noqa: BLE001
            return b""

    def record(self, stop_event: threading.Event, max_seconds: float = MAX_RECORD_SECONDS) -> bytes:
        if not IS_WINDOWS:
            raise RecorderError("이 PC에서는 마이크 녹음을 쓸 수 없어요.")
        import ctypes
        from ctypes import wintypes

        winmm = ctypes.windll.winmm
        ULONG_PTR = ctypes.c_size_t

        class WAVEFORMATEX(ctypes.Structure):
            _fields_ = [("wFormatTag", wintypes.WORD), ("nChannels", wintypes.WORD),
                        ("nSamplesPerSec", wintypes.DWORD), ("nAvgBytesPerSec", wintypes.DWORD),
                        ("nBlockAlign", wintypes.WORD), ("wBitsPerSample", wintypes.WORD),
                        ("cbSize", wintypes.WORD)]

        class WAVEHDR(ctypes.Structure):
            _fields_ = [("lpData", ctypes.c_void_p), ("dwBufferLength", wintypes.DWORD),
                        ("dwBytesRecorded", wintypes.DWORD), ("dwUser", ULONG_PTR),
                        ("dwFlags", wintypes.DWORD), ("dwLoops", wintypes.DWORD),
                        ("lpNext", ctypes.c_void_p), ("reserved", ULONG_PTR)]

        MMRESULT = ctypes.c_uint
        winmm.waveInGetNumDevs.restype = wintypes.UINT
        if int(winmm.waveInGetNumDevs()) <= 0:
            raise RecorderError("마이크를 찾지 못했어요. 마이크를 연결한 뒤 다시 해 주세요.")
        winmm.waveInOpen.argtypes = [ctypes.POINTER(wintypes.HANDLE), wintypes.UINT, ctypes.c_void_p,
                                     ULONG_PTR, ULONG_PTR, wintypes.DWORD]
        winmm.waveInOpen.restype = MMRESULT
        winmm.waveInPrepareHeader.argtypes = [wintypes.HANDLE, ctypes.POINTER(WAVEHDR), wintypes.UINT]
        winmm.waveInUnprepareHeader.argtypes = [wintypes.HANDLE, ctypes.POINTER(WAVEHDR), wintypes.UINT]
        winmm.waveInAddBuffer.argtypes = [wintypes.HANDLE, ctypes.POINTER(WAVEHDR), wintypes.UINT]
        winmm.waveInStart.argtypes = [wintypes.HANDLE]
        winmm.waveInStop.argtypes = [wintypes.HANDLE]
        winmm.waveInReset.argtypes = [wintypes.HANDLE]
        winmm.waveInClose.argtypes = [wintypes.HANDLE]

        wfx = WAVEFORMATEX()
        wfx.wFormatTag = 1  # PCM
        wfx.nChannels = CHANNELS
        wfx.nSamplesPerSec = SAMPLE_RATE
        wfx.wBitsPerSample = SAMPLE_WIDTH * 8
        wfx.nBlockAlign = CHANNELS * SAMPLE_WIDTH
        wfx.nAvgBytesPerSec = SAMPLE_RATE * wfx.nBlockAlign
        wfx.cbSize = 0
        hwi = wintypes.HANDLE()
        u_device = resolve_device_id(getattr(self, "device_id", None))
        res = winmm.waveInOpen(ctypes.byref(hwi), u_device, ctypes.byref(wfx), 0, 0, 0)
        if int(res) != 0:
            raise RecorderError("마이크를 열지 못했어요. 다른 앱이 쓰고 있거나 권한이 막혀 있을 수 있어요.")
        self._hwi = hwi
        try:
            buffers = []
            hdrs = []
            for _ in range(self.BUFFER_COUNT):
                buf = ctypes.create_string_buffer(self.BUFFER_BYTES)
                hdr = WAVEHDR()
                hdr.lpData = ctypes.cast(buf, ctypes.c_void_p)
                hdr.dwBufferLength = self.BUFFER_BYTES
                r = winmm.waveInPrepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
                if int(r) != 0:
                    continue
                winmm.waveInAddBuffer(hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
                buffers.append(buf)
                hdrs.append(hdr)
            if not hdrs:
                raise RecorderError("마이크 버퍼를 준비하지 못했어요.")
            if int(winmm.waveInStart(hwi)) != 0:
                raise RecorderError("마이크 녹음을 시작하지 못했어요.")
            chunks: list[bytes] = []
            self._chunks = chunks
            started = time.monotonic()
            while True:
                if stop_event.is_set():
                    break
                if time.monotonic() - started > float(max_seconds):
                    break
                any_done = False
                for idx, hdr in enumerate(hdrs):
                    if int(hdr.dwFlags) & 0x0001:  # WHDR_DONE
                        any_done = True
                        n = int(hdr.dwBytesRecorded)
                        if n > 0:
                            chunks.append(ctypes.string_at(hdr.lpData, n))
                        winmm.waveInUnprepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
                        hdr = WAVEHDR()
                        hdr.lpData = ctypes.cast(buffers[idx], ctypes.c_void_p)
                        hdr.dwBufferLength = self.BUFFER_BYTES
                        winmm.waveInPrepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
                        winmm.waveInAddBuffer(hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
                        hdrs[idx] = hdr
                if not any_done:
                    time.sleep(0.02)
            # 남은 버퍼 거두기
            winmm.waveInStop(hwi)
            time.sleep(0.03)
            for hdr in hdrs:
                if int(hdr.dwFlags) & 0x0001:
                    n = int(hdr.dwBytesRecorded)
                    if n > 0:
                        chunks.append(ctypes.string_at(hdr.lpData, n))
            winmm.waveInReset(hwi)
            for hdr in hdrs:
                winmm.waveInUnprepareHeader(hwi, ctypes.byref(hdr), ctypes.sizeof(WAVEHDR))
            return b"".join(chunks)
        finally:
            self._chunks = []
            try:
                winmm.waveInClose(hwi)
            except Exception:  # noqa: BLE001
                pass
            self._hwi = None

    def cancel(self) -> None:
        """녹음 중이면 중단 신호(다음 stop_event 확인 때 정리된다)."""
        try:
            if self._hwi is not None and IS_WINDOWS:
                import ctypes
                ctypes.windll.winmm.waveInStop(self._hwi)
        except Exception:  # noqa: BLE001
            pass


__all__ = [
    "RecorderError", "SAMPLE_RATE", "SILENCE_RMS", "SILENCE_SECONDS", "MIN_SPEECH_SECONDS", "MIC_LOW_RMS",
    "MAX_RECORD_SECONDS", "WAVE_MAPPER",
    "pcm_to_wav", "wav_to_pcm", "wav_duration", "rms", "is_silent", "WinRecorder",
    "list_input_devices", "resolve_device_id", "_enumerate_wavein_devices",
]
