"""v0.8.1 PTT 음성 제어 · STT · 즉시 명령 API.

- 모두 실행 토큰 인증 뒤에 있다(기존 미들웨어).
- API 키 원문은 응답·로그 어디에도 넣지 않는다(있음/마지막 4자리만).
- 테스트에서 실제 키보드·마이크를 건드리지 않도록 dry_run 을 지원한다.
"""

from __future__ import annotations

import asyncio
import base64
import json
import threading

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..config import Settings
from ..core import alarm, drive, freefall, overlay, stt, voice, win_audio, win_hooks
from ..db import repo
from ..db.connection import connect

_CONFIG_KEYS = {
    "enabled": "voice.ptt_enabled",
    "mode": "voice.mode",
    "hotkey": "voice.hotkey",
    "stt_backend": "voice.stt_backend",
    "local_model": "voice.local_model",
    "live_preview": "voice.live_preview",
    "live_preview_partial": "voice.live_preview_partial",
    "alarm_enabled": "voice.alarm_enabled",
    "tts_ack_enabled": "voice.alarm_enabled",
    "confirm_danger": "voice.confirm_danger",
    "overlay_enabled": "voice.overlay_enabled",
    "ai_fallback": "voice.ai_fallback",
    "close_to_tray": "voice.close_to_tray",
    "drive_enabled": "drive.enabled",
    "input_device": "voice.input_device",
}
_BOOL_FIELDS = ("enabled", "live_preview", "alarm_enabled", "tts_ack_enabled", "confirm_danger",
                "overlay_enabled", "ai_fallback", "close_to_tray", "drive_enabled")


def register(app: FastAPI, settings: Settings) -> None:
    def _read(conn, key: str, default):
        return repo.get_setting(conn, key, default)

    @app.get("/api/voice/status")
    def get_voice_status():
        return voice.voice_status(settings)

    @app.get("/api/voice/alarm")
    @app.get("/api/voice/tts")
    def get_voice_alarm():
        # v0.9.3: 로컬 생성 알람음 상태(음성 합성 없음). 예전 /tts 경로도 호환 유지.
        return alarm.status(settings)

    @app.post("/api/voice/alarm/test")
    @app.post("/api/voice/tts/test")
    def post_voice_alarm_test():
        """작은 알람음 테스트 — 작업 완료 소리를 한 번 재생한다."""
        if not alarm.alarm_enabled(settings):
            return {"ok": False, "message": "설정에서 '작은 알람음'을 먼저 켜 주세요."}
        ok = alarm.play(settings, "done")
        if not ok:
            return {"ok": False, "message": "알람음을 재생하지 못했어요."}
        return {"ok": True, "message": "작은 알람음을 재생했어요."}

    @app.get("/api/voice/events")
    async def voice_events(request: Request):
        """v0.9.0: 음성 잡 단계(인식 중 / 실행 중 …) 실시간 스트림(SSE). 변경이 없으면 15초마다 ping."""
        bus = voice.bus_for(settings)
        q: "asyncio.Queue" = asyncio.Queue(maxsize=32)
        loop = asyncio.get_running_loop()

        def put(item) -> None:
            try:
                if q.full():
                    try:
                        q.get_nowait()
                    except Exception:  # noqa: BLE001
                        pass
                q.put_nowait(item)
            except Exception:  # noqa: BLE001
                pass

        def on_change(snap) -> None:
            try:
                loop.call_soon_threadsafe(put, snap)
            except Exception:  # noqa: BLE001 — 루프가 닫힌 뒤의 알림은 무시
                pass

        unsub = bus.subscribe(on_change)

        async def generate():
            try:
                snap = bus.snapshot()
                yield "event: job\ndata: " + json.dumps(snap, ensure_ascii=False) + "\n\n"
                while True:
                    try:
                        item = await asyncio.wait_for(q.get(), timeout=15.0)
                    except asyncio.TimeoutError:
                        if await request.is_disconnected():
                            break
                        yield ": ping\n\n"
                        continue
                    yield "event: job\ndata: " + json.dumps(item, ensure_ascii=False) + "\n\n"
                    if await request.is_disconnected():
                        break
            finally:
                unsub()

        return StreamingResponse(generate(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.put("/api/voice/config")
    def put_voice_config(payload: dict):
        if not isinstance(payload, dict):
            raise HTTPException(422, "설정 형식이 올바르지 않습니다.")
        updates: dict = {}
        conn = connect(settings.db_path)
        try:
            for field, key in _CONFIG_KEYS.items():
                if field not in payload:
                    continue
                value = payload.get(field)
                if field in _BOOL_FIELDS:
                    if not isinstance(value, bool):
                        raise HTTPException(422, f"{field} 는 true/false 여야 합니다.")
                    updates[key] = value
                elif field == "mode":
                    if value not in ("ptt", "always"):
                        raise HTTPException(422, "음성 모드는 ptt 또는 always 중 하나여야 합니다.")
                    updates[key] = value
                elif field == "stt_backend":
                    if value not in ("openai", "local"):
                        raise HTTPException(422, "음성 인식 방식은 openai 또는 local 중 하나여야 합니다.")
                    if value == "local":
                        target_model = str(payload.get("local_model") or _read(conn, "voice.local_model", "small") or "small").strip().lower()
                        if not stt.whisper_model_installed(settings, target_model):
                            if target_model == "large":
                                raise HTTPException(422, "Large 모델이 아직 설치되지 않았어요. 먼저 설치해 주세요.")
                            raise HTTPException(422, "로컬 whisper.cpp 가 아직 설치되지 않았어요. 먼저 설치해 주세요.")
                    if value == "openai" and not stt.openai_key_state(settings)[0]:
                        raise HTTPException(422, "OpenAI API 키가 아직 없어요. 설정 › AI 연결에서 먼저 저장해 주세요.")
                    updates[key] = value
                elif field == "local_model":
                    model_id = str(value or "").strip().lower()
                    if model_id not in stt.LOCAL_MODELS:
                        raise HTTPException(422, "로컬 음성 모델은 small 또는 large 중 하나여야 합니다.")
                    updates[key] = model_id
                elif field == "input_device":
                    raw = str(value if value is not None else "").strip()
                    if raw and (not raw.isdigit() or len(raw) > 5):
                        raise HTTPException(422, "마이크 장치 값이 올바르지 않습니다.")
                    updates[key] = raw
                elif field == "live_preview_partial":
                    mode_val = str(value or "auto").strip().lower()
                    if mode_val not in ("auto", "on", "off"):
                        raise HTTPException(422, "중간 글자 미리 보기는 auto, on, off 중 하나여야 합니다.")
                    updates[key] = mode_val
                elif field == "hotkey":
                    raw = str(value or "").strip().lower()
                    if raw:
                        check = win_hooks.validate_hotkey(raw)
                        if not check.get("ok"):
                            raise HTTPException(422, str(check.get("message") or "쓸 수 없는 단축키예요."))
                        raw = str(check.get("hotkey") or raw)
                    updates[key] = raw
            if updates.get("voice.ptt_enabled") is True:
                hk = updates.get("voice.hotkey", _read(conn, "voice.hotkey", ""))
                if not hk or not win_hooks.validate_hotkey(str(hk)).get("ok"):
                    raise HTTPException(422, "전역 단축키를 먼저 정해 주세요.")
            if updates.get("voice.mode") == "always" and payload.get("enabled") is True:
                # 상시 모드는 요금 경고를 화면에서 확인한 뒤에만 켠다(서버는 값만 저장)
                pass
            repo.set_settings_bulk(conn, updates) if updates else None
        finally:
            conn.close()
        if updates.get("voice.local_model") or updates.get("voice.stt_backend"):
            try:
                stt.stop_local_servers()
            except Exception:  # noqa: BLE001
                pass
        if settings.voice_enabled:
            rt = voice.runtime_for(settings)
            try:
                rt.reload()
            except Exception as exc:  # noqa: BLE001 — 설정 저장은 유지하되 조용히 넘기지 않는다(v0.9.1)
                rt.hook_error = f"단축키·음성 설정을 적용하지 못했어요: {type(exc).__name__}: {exc}"
                voice.log_voice(settings, f"단축키·음성 설정 적용 오류: {type(exc).__name__}: {exc}")
        if updates.get("voice.ptt_enabled") is False:
            # v0.8.3: PTT를 끄는 순간 진행 중 Drive/음성 작업과 '화면 보는 중' 배지를 확실히 지운다.
            try:
                voice.cancel_active_drive(settings)
            except Exception:  # noqa: BLE001
                pass
            try:
                drive.controller_for(settings).end_drive_run()
                overlay.clear_badge()
                overlay.set_hint("")
                overlay.hide()
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, "status": voice.voice_status(settings)}

    def _record_mic_pcm(device_id: str, seconds: float) -> bytes:
        """마이크에서 짧게 녹음한다(테스트에서는 이 함수를 바꿔 끼운다)."""
        rec = win_audio.WinRecorder(device_id=device_id)
        return rec.record(threading.Event(), max_seconds=max(0.05, float(seconds)))

    @app.get("/api/voice/mic/devices")
    def get_mic_devices():
        conn = connect(settings.db_path)
        try:
            selected = str(_read(conn, "voice.input_device", "") or "")
        finally:
            conn.close()
        return {"ok": True, "devices": win_audio.list_input_devices(), "selected": selected}

    @app.post("/api/voice/mic/level")
    def post_mic_level(payload: dict | None = None):
        data = payload or {}
        conn = connect(settings.db_path)
        try:
            device = str(data.get("device") if data.get("device") is not None
                         else _read(conn, "voice.input_device", "") or "")
        finally:
            conn.close()
        try:
            pcm = _record_mic_pcm(device, float(data.get("ms") or 200) / 1000.0)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, getattr(exc, "message", "") or "마이크를 열지 못했어요.") from None
        level_rms = win_audio.rms(pcm)
        return {"ok": True, "rms": round(level_rms, 1),
                "level": int(max(0, min(100, round(level_rms / 80.0)))),
                "too_quiet": bool(level_rms < win_audio.MIC_LOW_RMS),
                "message": ("조금만 더 크게 말씀해 주세요." if level_rms < win_audio.MIC_LOW_RMS
                            else "잘 들려요.")}

    @app.post("/api/voice/mic/record")
    def post_mic_record(payload: dict | None = None):
        data = payload or {}
        conn = connect(settings.db_path)
        try:
            device = str(data.get("device") if data.get("device") is not None
                         else _read(conn, "voice.input_device", "") or "")
        finally:
            conn.close()
        try:
            seconds = float(data.get("seconds") or 3.0)
        except (TypeError, ValueError):
            seconds = 3.0
        seconds = max(1.0, min(5.0, seconds))
        try:
            pcm = _record_mic_pcm(device, seconds)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, getattr(exc, "message", "") or "마이크를 열지 못했어요.") from None
        level_rms = win_audio.rms(pcm)
        wav = win_audio.pcm_to_wav(pcm)
        return {"ok": True, "seconds": seconds, "rms": round(level_rms, 1),
                "level": int(max(0, min(100, round(level_rms / 80.0)))),
                "too_quiet": bool(level_rms < win_audio.MIC_LOW_RMS),
                "wav_base64": base64.b64encode(wav).decode("ascii"),
                "message": ("소리가 작아요. 조금만 더 크게 말씀해 주세요." if level_rms < win_audio.MIC_LOW_RMS
                            else "녹음을 마쳤어요. 들어 보세요.")}

    @app.get("/api/voice/commands")
    def get_voice_commands():
        return {"ok": True, **freefall.command_catalog()}

    @app.post("/api/voice/hotkey/validate")
    def post_hotkey_validate(payload: dict):
        raw = str((payload or {}).get("hotkey") or "")
        return win_hooks.validate_hotkey(raw)

    @app.post("/api/voice/stt/test")
    def post_stt_test(_payload: dict | None = None):
        info = stt.scan_stt(settings)
        status = stt.install_status(settings)
        if info["openai_key"] and info["local_installed"]:
            message = "OpenAI API 키와 로컬 whisper.cpp 를 둘 다 쓸 수 있어요. 하나를 골라 주세요."
        elif info["openai_key"]:
            message = "OpenAI API 키가 있어요. 바로 쓸 수 있어요."
        elif info["local_installed"]:
            message = "로컬 whisper.cpp 가 설치돼 있어요. 바로 쓸 수 있어요."
        else:
            message = "OpenAI API 키도 없고 로컬 whisper.cpp 도 아직 없어요. 둘 중 하나를 준비해 주세요."
        return {"ok": True, **info, "install": status, "message": message,
                "highlight": info["highlight"]}

    @app.post("/api/voice/stt/gpu-scan")
    def post_stt_gpu_scan(_payload: dict | None = None):
        """Large 모델 설치 전 NVIDIA 그래픽 카드(CUDA) 사용 가능 여부를 확인한다."""
        return {"ok": True, **stt.scan_gpu()}

    @app.post("/api/voice/stt/install")
    def post_stt_install(payload: dict | None = None):
        data = payload if isinstance(payload, dict) else {}
        model = str(data.get("model") or stt.selected_model(settings) or "small").strip().lower()
        if model not in stt.LOCAL_MODELS:
            raise HTTPException(422, "로컬 음성 모델은 small 또는 large 중 하나여야 합니다.")
        if stt.whisper_model_installed(settings, model):
            stt._select_local_if_unset(settings)
            status = stt.install_status(settings)
            status.update({"status": "done", "stage": "done", "progress": 100, "model": model,
                           "installed": True,
                           "message": ("Large 모델이 이미 준비됐어요." if model == "large"
                                       else "로컬 whisper.cpp 가 이미 준비됐어요.")})
            return {"ok": True, **status}
        if model == "large":
            gpu = stt.scan_gpu()
            if not gpu.get("ok"):
                raise HTTPException(422, gpu.get("message") or "Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요.")
        try:
            status = stt.start_install(settings, model=model, background=True)
        except stt.SttError as exc:
            raise HTTPException(422, exc.message) from None
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(422, f"설치를 시작하지 못했어요: {exc}") from None
        return {"ok": True, **status}

    @app.get("/api/voice/stt/install/status")
    def get_stt_install_status():
        return {"ok": True, **stt.install_status(settings)}

    @app.post("/api/voice/dispatch")
    def post_voice_dispatch(payload: dict):
        data = payload or {}
        text = str(data.get("text") or "").strip()
        if not text:
            raise HTTPException(422, "명령 문장이 비어 있습니다.")
        dry_run = bool(data.get("dry_run"))
        foreground = str(data.get("foreground") or "").strip() or None
        if dry_run:
            fg = foreground or "other"
            out = freefall.dispatch(text, foreground=fg, confirm_danger=True)
            return {"ok": True, "dry_run": True, **out}
        rt = voice.runtime_for(settings)
        engine = rt.engine
        result = engine.dispatch_transcript(text, foreground=foreground)
        return {"ok": True, "dry_run": False, **result}

    @app.post("/api/voice/confirm")
    def post_voice_confirm(payload: dict):
        data = payload or {}
        rt = voice.runtime_for(settings)
        if bool(data.get("cancel")):
            return {"ok": True, "canceled": rt.engine.cancel_pending()}
        return {"ok": True, **rt.engine.confirm_pending(force=bool(data.get("force")))}

    @app.post("/api/voice/ptt")
    def post_voice_ptt(payload: dict):
        """테스트·자동화용 PTT 누름/떼기(실제 훅 대신)."""
        action = str((payload or {}).get("action") or "").lower()
        rt = voice.runtime_for(settings)
        engine = rt.engine
        if action == "down":
            started = engine.start_recording()
            return {"ok": True, "recording": started}
        if action == "up":
            res = engine.finish_recording()
            return {"ok": True, **res}
        if action == "cancel":
            engine.cancel_recording()
            return {"ok": True, "canceled": True}
        raise HTTPException(422, "action 은 down / up / cancel 중 하나여야 합니다.")


__all__ = ["register"]
