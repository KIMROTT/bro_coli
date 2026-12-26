"""v0.9.0 Phase 4 실기기 검증(사용자 발화 20건) — 전(부분 인식·확인음 없음) / 후(부분 인식·TTS 확인음) 비교표.

사용법(관리자 권한 필요 없음):
    python scripts/verify_v090_voice_live.py --takes 20
    (앱을 끈 상태에서 실행하는 것을 권장합니다. 마이크를 이 스크립트만 사용합니다.)

각 회차: Enter → 말하기 → Enter.
- 전(前): 중간 글자 미리 보기 끔, 확인음 없음 → '말 끝 → 전사 완료' 지연만 잽니다.
- 후(後): 부분 인식(설정된 모델 기준) + 짧은 확인음 → '첫 중간 글자' 와 'TTS 요청 접수' 지연을 잽니다.
  TTS '첫 소리'까지의 실제 재생 지연은 Windows 오디오 장치를 거치므로 여기서는 SAPI 접수 시간을 재고,
  소리 자체는 귀로 확인합니다(스피커가 켜져 있어야 함).
결과는 JSON 으로도 저장됩니다(--out). 음성 원본은 저장하지 않습니다.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from broccoli.config import Settings  # noqa: E402
from broccoli.core import overlay, stt, tts, voice, win_audio  # noqa: E402
from broccoli.db import repo  # noqa: E402
from broccoli.db.connection import connect  # noqa: E402

ACK = "네, 확인했어요."


class _NoExec:
    def execute(self, action):
        return "확인용 실행"


def _read_settings(settings, key, default):
    conn = connect(settings.db_path)
    try:
        return repo.get_setting(conn, key, default)
    finally:
        conn.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=str(Path(os.environ.get("LOCALAPPDATA", "")) / "Broccoli"))
    ap.add_argument("--takes", type=int, default=20)
    ap.add_argument("--out", default=str(Path(os.environ.get("TEMP", ".")) / "broccoli-v090-voice-live.json"))
    args = ap.parse_args()
    data_dir = Path(args.data_dir)
    if not (data_dir / "broccoli.db").is_file():
        print(f"앱 데이터(DB)를 찾지 못했어요: {data_dir}")
        return 2
    settings = Settings(data_dir=data_dir, token="live-verify", host="127.0.0.1", port=8765,
                        reflection_enabled=False, scheduler_enabled=False, seed_builtin_skills=False)
    backend = str(_read_settings(settings, "voice.stt_backend", "openai") or "openai")
    model = str(_read_settings(settings, "voice.local_model", "small") or "small")
    device = str(_read_settings(settings, "voice.input_device", "") or "")
    print(f"음성 인식: {backend} / 로컬 모델: {model} / 마이크 장치: {device or '기본'}")
    print("처음 한 번은 모델을 메모리에 올리느라 오래 걸릴 수 있어요(예열 중…).")

    preview_hits: list[float] = []
    hold_state = {"t0": 0.0}
    overlay.update_listening = lambda text: preview_hits.append(time.perf_counter() - hold_state["t0"])

    engine = voice.VoiceEngine(
        settings, recorder_factory=lambda: win_audio.WinRecorder(device_id=device),
        foreground_fn=lambda: "other", overlay_show=lambda t: None, overlay_hold=lambda t: None,
        overlay_hide=lambda: None, executor=_NoExec(), ai_starter=lambda t: "", auto_timers=True)
    engine._record_quick_turn = lambda *a, **k: None  # 실제 대화 기록(DB)은 건드리지 않는다

    # 예열: 짧은 무음으로 전사 서버·모델을 미리 올린다
    try:
        engine.transcribe_fn(win_audio.pcm_to_wav(b"\x00" * (16000 * 2 * 0.4)))
    except Exception as exc:  # noqa: BLE001
        print(f"예열 실패(첫 발화에서 다시 시도돼요): {exc}")

    takes = max(2, int(args.takes))
    rows: list[dict] = []
    original_plan = engine._preview_plan
    for i in range(1, takes + 1):
        mode = "before" if i <= takes // 2 else "after"
        if mode == "before":
            engine._preview_plan = lambda: None  # 중간 글자 미리 보기 끔
        else:
            engine._preview_plan = original_plan
        input(f"\n[{i}/{takes}] {mode} — Enter 를 누르고 말한 뒤, 말을 마치면 Enter: ")
        preview_hits.clear()
        t_start = time.perf_counter()
        hold_state["t0"] = t_start
        ok = engine.start_recording()
        if not ok:
            print("  녹음을 시작하지 못했어요. 건너뜁니다.")
            continue
        input("  … 말하는 중 (끝나면 Enter) …")
        t_release = time.perf_counter()
        res = engine.finish_recording()
        speak_s = None
        if mode == "after":
            t_s = time.perf_counter()
            tts.speak(settings, ACK)
            speak_s = time.perf_counter() - t_s
        row = {"take": i, "mode": mode, "ok": bool(res.get("ok")), "route": str(res.get("route") or ""),
               "text": str(res.get("text") or res.get("message") or "")[:60],
               "speak_s": round((t_release - t_start), 2),
               "transcribe_s": round(time.perf_counter() - t_release, 3),
               "first_partial_s": round(min(preview_hits), 2) if preview_hits else None,
               "tts_request_s": round(speak_s, 3) if speak_s is not None else None}
        rows.append(row)
        print(f"  → {row['text'] or res.get('message')} | 전사 {row['transcribe_s']}초"
              f" | 첫 중간 글자 {row['first_partial_s'] if row['first_partial_s'] is not None else '-'}초"
              f" | 확인음 요청 {row['tts_request_s'] if row['tts_request_s'] is not None else '-'}초")
        time.sleep(0.4)

    tts.stop(settings)
    try:
        stt.stop_local_servers()
    except Exception:
        pass

    ok_rows = [r for r in rows if r["ok"]]
    def _med(key, mode):
        vals = [r[key] for r in ok_rows if r["mode"] == mode and r.get(key) is not None]
        return round(statistics.median(vals), 3) if vals else None
    summary = {
        "takes": len(rows), "ok": len(ok_rows), "backend": backend, "local_model": model,
        "before": {"transcribe_s_median": _med("transcribe_s", "before")},
        "after": {"transcribe_s_median": _med("transcribe_s", "after"),
                  "first_partial_s_median": _med("first_partial_s", "after"),
                  "tts_request_s_median": _med("tts_request_s", "after")},
        "rows": rows,
    }
    try:
        Path(args.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass
    print("\n요약:", json.dumps({k: v for k, v in summary.items() if k != "rows"}, ensure_ascii=False))
    print(f"저장: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
