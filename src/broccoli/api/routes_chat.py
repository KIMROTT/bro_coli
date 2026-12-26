"""대화 API — 대화방·메시지·run 상태·승인·답변·SSE 이벤트 (§9.1, §9.4)."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timedelta

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse

from ..config import Settings
from ..core import attachments, checkpoints, goals, policy, runner, title, turn_summary
from ..db import repo
from ..db.connection import connect
from ..llm import reasoning as reasoning_params

SSE_TIMEOUT_S = 180.0
POST_RUN_GRACE_S = 15.0   # M3-8: 완료(done) 뒤에도 백그라운드 스킬·기억 정리 이벤트를 잠깐 기다린다(post_run=1 스트림만)


def _run_result_files(conn, run_id: str) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    try:
        calls = repo.list_tool_calls(conn, run_id)
    except Exception:  # noqa: BLE001
        return out
    for call in calls:
        if call.get("status") != "succeeded":
            continue
        try:
            output = json.loads(call.get("output_json") or "null") if isinstance(call.get("output_json"), str) else call.get("output")
        except Exception:  # noqa: BLE001
            output = call.get("output") if isinstance(call.get("output"), dict) else None
        if not isinstance(output, dict):
            continue
        import os as _os
        from pathlib import Path as _Path
        from ..core.runner import result_files_for
        args = {}
        try:
            args = json.loads(call.get("args_json") or "{}") if isinstance(call.get("args_json"), str) else (call.get("args") or {})
        except Exception:  # noqa: BLE001
            args = {}
        for f in result_files_for(str(call.get("tool") or ""), args, output):
            p = str(f.get("path") or "")
            if not p or p in seen:
                continue
            seen.add(p)
            out.append(f)
    return out


def register(app: FastAPI, settings: Settings) -> None:
    @app.post("/api/sessions")
    def create_session(payload: dict | None = None):
        conn = connect(settings.db_path)
        try:
            return repo.create_session(conn, str((payload or {}).get("title") or "새 대화"))
        finally:
            conn.close()

    @app.get("/api/sessions")
    def list_sessions(limit: int = 50):
        conn = connect(settings.db_path)
        try:
            return repo.list_sessions(conn, limit=limit)
        finally:
            conn.close()

    @app.get("/api/search")
    def search_conversations(q: str = "", limit: int = 20):
        """대화 검색 — 제목 + 메시지 내용(FTS5 접두 매칭, 실패 시 LIKE). Ctrl+K 팔레트가 쓴다."""
        conn = connect(settings.db_path)
        try:
            results = repo.search_conversations(conn, q, limit=limit)
        finally:
            conn.close()
        return {"query": q.strip(), "count": len(results), "results": results}

    @app.patch("/api/sessions/{session_id}")
    def patch_session(session_id: str, payload: dict):
        data = payload or {}
        title = data.get("title")
        if title is not None:
            title = str(title).strip()
            if not title:
                raise HTTPException(422, "대화 이름이 비어 있습니다.")
            if len(title) > 80:
                raise HTTPException(422, "대화 이름은 80자까지 쓸 수 있습니다.")
        conn = connect(settings.db_path)
        try:
            if repo.get_session(conn, session_id) is None:
                raise HTTPException(404, "대화방을 찾을 수 없습니다.")
            ok = repo.update_session(conn, session_id, title=title, archived=data.get("archived"))
            session = repo.get_session(conn, session_id)
            return {"ok": ok, "session": {"id": session["id"], "title": session["title"]}}
        finally:
            conn.close()

    @app.delete("/api/sessions/{session_id}")
    def delete_session(session_id: str):
        conn = connect(settings.db_path)
        try:
            files = repo.list_attachments(conn, session_id)  # M3-7: 세션의 첨부 파일도 함께 지운다
            ok = repo.delete_session(conn, session_id)
            if ok:
                attachments.delete_files(settings, files)
            return {"ok": ok}
        finally:
            conn.close()
            policy.clear_session_allow(session_id)

    @app.get("/api/sessions/{session_id}/notes")
    def session_notes(session_id: str):
        """다시 열었을 때 재생할 스킬 향상 노트 — 저장된 skill_updated 이벤트(M3-8 D4)."""
        conn = connect(settings.db_path)
        try:
            if repo.get_session(conn, session_id) is None:
                raise HTTPException(404, "대화방을 찾을 수 없습니다.")
            events = repo.list_session_events(conn, session_id, ("skill_updated",), limit=100)
            return {"events": events}
        finally:
            conn.close()

    @app.get("/api/sessions/{session_id}/tool-steps")
    def session_tool_steps(session_id: str):
        """M4-2 D7: 다시 열었을 때 도구 단계 칩 그룹을 재생할 이벤트(step·skill_used) — run 별로 묶어 돌려준다."""
        conn = connect(settings.db_path)
        try:
            if repo.get_session(conn, session_id) is None:
                raise HTTPException(404, "대화방을 찾을 수 없습니다.")
            events = repo.list_session_tool_events(conn, session_id, limit=500)
            runs: list[dict] = []
            by_run: dict[str, dict] = {}
            for ev in events:
                rid = ev["run_id"]
                bucket = by_run.get(rid)
                if bucket is None:
                    bucket = {"run_id": rid, "events": []}
                    by_run[rid] = bucket
                    runs.append(bucket)
                data = ev.get("data") or {}
                if ev["type"] == "step":
                    bucket["events"].append({"type": "step", "event_id": ev.get("id"), "step_no": data.get("step_no"), "tool": data.get("tool"),
                                             "ok": data.get("ok", True), "summary": data.get("summary", "")})
                elif ev["type"] == "skill_used":
                    bucket["events"].append({"type": "skill_used", "event_id": ev.get("id"), "slug": data.get("slug", ""),
                                             "name": data.get("name", ""), "use_count": data.get("use_count", 0),
                                             "step_no": data.get("step_no")})
                elif ev["type"] == "browser_shot":
                    bucket["events"].append({"type": "browser_shot", "event_id": ev.get("id"),
                                             "att_id": data.get("att_id", ""), "caption": data.get("caption", ""),
                                             "url": data.get("url", ""), "title": data.get("title", "")})
            return {"runs": runs}
        finally:
            conn.close()

    @app.get("/api/sessions/{session_id}/messages")
    def session_messages(session_id: str, limit: int = 200):
        conn = connect(settings.db_path)
        try:
            if repo.get_session(conn, session_id) is None:
                raise HTTPException(404, "대화방을 찾을 수 없습니다.")
            rows = repo.list_messages(conn, session_id, limit=limit)
            atts_map = repo.attachments_for_messages(conn, [m["id"] for m in rows])
            summaries = turn_summary.summaries_for_runs(
                conn, [m.get("run_id") if m.get("role") == "assistant" else None for m in rows])
            for m in rows:
                m["attachments"] = [attachments.public_meta(a) for a in atts_map.get(m["id"], [])]
                is_assistant = m.get("role") == "assistant" and bool(m.get("run_id"))
                m["usage"] = repo.usage_for_run(conn, m.get("run_id")) if is_assistant else None
                m["summary"] = summaries.get(m.get("run_id")) if is_assistant else None
            return rows
        finally:
            conn.close()

    def _attachment_summary(atts: list[dict]) -> str:
        """텍스트가 없는 첨부 전용 메시지의 제목·goal 대체 문구."""
        images = sum(1 for a in atts if a.get("kind") == "image")
        files = sum(1 for a in atts if a.get("kind") == "file")
        if images and not files:
            return f"이미지 {images}장"
        if files and not images:
            return f"파일 {files}개"
        return f"첨부 {images + files}개"

    @app.post("/api/sessions/{session_id}/messages")
    def post_message(session_id: str, payload: dict):
        data = payload or {}
        content = str(data.get("content") or "").strip()
        raw_ids = data.get("attachment_ids") or []
        if not isinstance(raw_ids, list):
            raise HTTPException(422, "attachment_ids 는 목록이어야 합니다.")
        attachment_ids: list[str] = []
        for item in raw_ids:
            key = str(item or "").strip()
            if key and key not in attachment_ids:
                attachment_ids.append(key)
        reasoning = data.get("reasoning")
        if reasoning is not None and (not isinstance(reasoning, str) or reasoning not in reasoning_params.LEVELS):
            raise HTTPException(422, "추론 강도는 auto / low / medium / high / ultra / max 중 하나여야 합니다.")
        goal_mode = bool(data.get("goal_mode"))
        if not content and not attachment_ids:
            raise HTTPException(422, "메시지가 비어 있습니다.")
        conn = connect(settings.db_path)
        try:
            session = repo.get_session(conn, session_id)
            if session is None:
                raise HTTPException(404, "대화방을 찾을 수 없습니다.")
            # ── 첨부 검증(업로드만 된 것 · 만료 · 개수) ──
            atts: list[dict] = []
            cutoff = (datetime.now(repo.KST) - timedelta(hours=attachments.PENDING_TTL_HOURS)).isoformat(timespec="seconds")
            for aid in attachment_ids:
                att = repo.get_attachment(conn, aid)
                if att is None or att.get("message_id") is not None:
                    raise HTTPException(422, "첨부를 찾을 수 없거나 이미 다른 메시지에 쓰였어요 — 다시 첨부해 주세요.")
                if str(att.get("created_at") or "") <= cutoff:
                    raise HTTPException(422, "첨부한 지 오래돼 만료됐어요 — 다시 첨부해 주세요.")
                atts.append(att)
            limits = attachments.limits(conn)
            images = sum(1 for a in atts if a.get("kind") == "image")
            files = sum(1 for a in atts if a.get("kind") == "file")
            if images > limits["max_images"]:
                raise HTTPException(422, f"이미지는 한 번에 최대 {limits['max_images']}장까지 첨부할 수 있어요.")
            if files > limits["max_files"]:
                raise HTTPException(422, f"파일은 한 번에 최대 {limits['max_files']}개까지 첨부할 수 있어요.")
            goal_limits = goals.config_from(lambda key, default: repo.get_setting(conn, key, default))
            if goal_mode:
                bstate = goals.budget_state(conn)
                if goals.over_budget(bstate):
                    raise HTTPException(422, goals.start_block_message(bstate))
            target = repo.get_setting(conn, "llm.provider")
            # v0.4.0: 기본 60단계(설정 agent.max_steps, 개발자 모드 1~100) · 자율 목표 모드는 goals.max_turns 가 턴 상한
            try:
                agent_max_steps = int(repo.get_setting(conn, "agent.max_steps", 60) or 60)
            except (TypeError, ValueError):
                agent_max_steps = 60
            agent_max_steps = max(1, min(100, agent_max_steps))
            max_steps = goal_limits["max_turns"] if goal_mode else agent_max_steps
            reason_level = reasoning if reasoning is not None else repo.get_setting(conn, "llm.reasoning_level", "auto")
            reason_level = reasoning_params.normalize(reason_level)
            fallback = _attachment_summary(atts) if atts else ""
            goal_text = content or fallback
            run = repo.create_run(conn, session_id, goal_text, max_steps=max_steps,
                                  reasoning_level=reason_level, goal_mode=goal_mode)
            message = repo.add_message(conn, session_id, "user", content, run_id=run["id"])
            if attachment_ids:
                repo.bind_attachments(conn, attachment_ids, session_id, message["id"])
            if session.get("title") in (None, "", "새 대화"):
                repo.update_session(conn, session_id, title=(content[:40] if content else fallback[:40]) or "첨부")
                title.mark_auto_title(conn, session_id)  # M3-4 D1: 완료 뒤 제목 슬롯으로 다시 짓는다
        finally:
            conn.close()
        runner.start_run_thread(settings, run["id"])
        return {"run_id": run["id"], "message_id": message["id"],
                "max_steps": int(run["max_steps"] or 0),
                "plan_total": int(run["max_steps"] or 0) if goal_mode else 0,
                "attachments": [attachments.public_meta(a) for a in atts]}

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str):
        conn = connect(settings.db_path)
        try:
            repo.expire_stale(conn)
            run = repo.get_run(conn, run_id)
            if run is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
            pending_card = repo.latest_input_card_event(conn, run_id) if run.get("status") == "waiting_input" else None
            return {
                "id": run["id"], "session_id": run["session_id"], "status": run["status"], "step_no": run["step_no"],
                "stop_reason": run["stop_reason"], "error": run["error"],
                "pending_question": run["pending_question"], "cancel_requested": bool(run["cancel_requested"]),
                "restorable": checkpoints.restorable_count(conn, run_id),
                "move_restorable": repo.move_restorable_count(conn, run_id),  # M5-1: 정리(이동) 되돌리기 가능 개수
                # M3-7: 자율 목표 상태 줄(턴·시간) 계산용
                "goal_mode": bool(run.get("goal_mode")), "max_steps": int(run["max_steps"] or 0),
                # v0.7.1: 진행률 바 분모 — 명시적 단계 계획(자율 목표의 턴 상한)이 있을 때만 0보다 크다.
                "plan_total": (int(run["max_steps"] or 0) if bool(run.get("goal_mode")) else 0),
                "reasoning_level": run.get("reasoning_level"), "created_at": run["created_at"],
                # v0.5.6: 경과 시간 표시는 화면 전환과 무관하게 백엔드 실행 시작 시각 기준으로 계산한다.
                "started_at": run.get("started_at") or run["created_at"],
                "usage": repo.usage_for_run(conn, run_id),  # M3-11 S7: 답변 아래 토큰·비용 표시용
                "summary": turn_summary.summarize_run(conn, run_id),  # M4-2: 턴 요약
                "approval_decisions": repo.approval_decisions_for_run(conn, run_id),  # v0.5.6: 재접속 replay 중복 카드 방지
                # v0.5.6: 지난 조작 요청 카드 replay 필터 — 마지막 이벤트 ID 와 현재 대기 중 입력 카드 이벤트 ID
                "last_event_id": repo.latest_event_id(conn, run_id),
                "pending_input_event_id": (int(pending_card["id"]) if pending_card else 0),
                "pending_input_kind": (str(pending_card["type"]) if pending_card else ""),
                "result_files": _run_result_files(conn, run_id),  # v0.4.0: 답변 하단 [파일 열기]/[폴더 열기]
            }
        finally:
            conn.close()

    @app.post("/api/runs/{run_id}/cancel")
    def cancel_run(run_id: str):
        conn = connect(settings.db_path)
        try:
            repo.expire_stale(conn)
            run = repo.get_run(conn, run_id)
            if run is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
            if run["status"] in repo.TERMINAL_RUN_STATUSES:
                return {"ok": False, "status": run["status"], "cancel_requested": False}
            if run["status"] in ("created", "queued", "waiting_approval", "waiting_input"):
                was_waiting_input = run["status"] == "waiting_input"
                card_type = ""
                if was_waiting_input:
                    card = repo.latest_input_card_event(conn, run_id)
                    card_type = str(card["type"]) if card else ""
                repo.update_run(conn, run_id, status="canceled", stop_reason="user_cancel",
                                pending_tool_call_id=None, pending_question=None, resume_kind=None,
                                cancel_requested=0)
                if was_waiting_input:
                    # v0.6.3: 대기 중 취소도 대화 이력에 턴 종료를 남긴다 — 다음 새 메시지에서 모델이
                    # 취소된 작업(브라우저 로그인 등)을 이어서 재개하지 않게 한다(_finish 와 같은 규칙).
                    has_reply = conn.execute(
                        "SELECT 1 FROM messages WHERE run_id = ? AND role = 'assistant' LIMIT 1", (run_id,)
                    ).fetchone()
                    if not has_reply:
                        closing = {"browser_takeover": "사용자가 브라우저 작업을 취소했어요.",
                                   "browser_login": "사용자가 로그인을 취소했어요."}.get(
                                       card_type, "사용자가 응답을 취소했어요.")
                        try:
                            repo.add_message(conn, run["session_id"], "assistant", closing, run_id=run_id)
                        except Exception:  # noqa: BLE001
                            pass
                    if card_type == "browser_takeover":
                        # 대기 중이던 브라우저 창·스냅샷·재개 상태를 완전히 비운다.
                        try:
                            from ..tools import browser as browser_tools
                            browser_tools.cancel_takeover(settings)
                        except Exception:  # noqa: BLE001
                            pass
                repo.add_event(conn, run_id, "done", {"status": "canceled"})
                try:
                    runner.request_cancel(run_id)
                except Exception:  # noqa: BLE001
                    pass
                return {"ok": True, "status": "canceled", "cancel_requested": False}
            repo.update_run(conn, run_id, cancel_requested=1)
            try:
                runner.request_cancel(run_id)  # 즉시 취소 신호 — LLM 스트림·도구·서브프로세스 중단
            except Exception:  # noqa: BLE001
                pass
            return {"ok": True, "status": run["status"], "cancel_requested": True}
        finally:
            conn.close()

    @app.post("/api/runs/{run_id}/rollback")
    def rollback_run(run_id: str):
        """이번 실행에서 바꾼 파일을 작업 전 상태로 되돌린다(체크포인트 복원)."""
        conn = connect(settings.db_path)
        try:
            run = repo.get_run(conn, run_id)
            if run is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
            if run["status"] not in repo.TERMINAL_RUN_STATUSES:
                raise HTTPException(409, "실행이 끝난 뒤에만 되돌릴 수 있어요.")
            result = checkpoints.restore_run(settings, conn, run_id)
            if result["restored"] or result["removed"]:
                repo.add_event(conn, run_id, "notice", {"text": (
                    f"파일을 되돌렸어요: 복원 {len(result['restored'])}개, 지운 파일 {len(result['removed'])}개"
                    + (f", 실패 {len(result['failed'])}개" if result["failed"] else ""))})
            return {"ok": not result["failed"], **result}
        finally:
            conn.close()

    @app.post("/api/runs/{run_id}/undo-moves")
    def undo_run_moves(run_id: str):
        """M5-1: 이번 실행에서 정리(이동)한 파일을 원래 자리로 되돌린다(원래 자리에 같은 이름이 있으면 덮어쓰지 않고 실패)."""
        conn = connect(settings.db_path)
        try:
            run = repo.get_run(conn, run_id)
            if run is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
            if run["status"] not in repo.TERMINAL_RUN_STATUSES:
                raise HTTPException(409, "실행이 끝난 뒤에만 되돌릴 수 있어요.")
            result = checkpoints.undo_moves(settings, conn, run_id)
            if result["restored"] or result["failed"]:
                text = f"정리한 파일을 되돌렸어요: 원위치 {len(result['restored'])}개"
                if result["failed"]:
                    text += f", 실패 {len(result['failed'])}개"
                repo.add_event(conn, run_id, "notice", {"text": text})
            return {"ok": not result["failed"], **result}
        finally:
            conn.close()

    @app.post("/api/runs/{run_id}/continue")
    def continue_run(run_id: str):
        """단계 상한(max_steps_exceeded)으로 멈춘 실행을 같은 run 으로 이어서 진행한다(다음 60단계 예산 추가)."""
        conn = connect(settings.db_path)
        try:
            repo.expire_stale(conn)
            run = repo.get_run(conn, run_id)
            if run is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
            if run["status"] != "failed" or run["stop_reason"] != "max_steps_exceeded":
                raise HTTPException(409, "단계 한도로 멈춘 실행만 이어서 진행할 수 있어요.")
            try:
                step = int(run["step_no"] or 0)
                old_limit = int(run["max_steps"] or 60)
            except (TypeError, ValueError):
                step, old_limit = 0, 60
            new_limit = min(2000, max(old_limit, step) + 60)
            if not repo.transition_run(conn, run_id, "failed", "queued", max_steps=new_limit,
                                       stop_reason=None, error=None, resume_kind=None):
                raise HTTPException(409, "이미 다시 시작한 실행이에요. 화면을 새로 고쳐 주세요.")
            repo.add_message(conn, run["session_id"], "user",
                             f"계속 진행해 주세요. 지금까지 {step}단계까지 진행한 작업을 이어서 마무리해 주세요.",
                             run_id=run_id)
        finally:
            conn.close()
        runner.start_run_thread(settings, run_id)
        return {"ok": True, "max_steps": new_limit, "step_no": step,
                "plan_total": int(new_limit) if run.get("goal_mode") else 0}

    @app.post("/api/runs/{run_id}/allow-folder")
    def allow_run_folder(run_id: str, payload: dict | None = None):
        """허용 폴더 밖 접근 카드에서 [이 폴더 허용하고 계속] — 폴더를 허용 목록에 넣고 같은 run 을 이어 간다."""
        import json as _json
        import os as _os
        from pathlib import Path as _Path
        data = payload or {}
        req_path = str(data.get("path") or "").strip()
        if not req_path:
            raise HTTPException(422, "허용할 폴더 경로가 비어 있어요.")
        try:
            folder = _Path(_os.path.expandvars(req_path)).expanduser().resolve()
        except OSError as exc:
            raise HTTPException(422, f"폴더 경로를 확인할 수 없어요: {exc}") from None
        if not folder.exists() or not folder.is_dir():
            raise HTTPException(422, "존재하는 폴더만 허용할 수 있어요.")
        conn = connect(settings.db_path)
        try:
            repo.expire_stale(conn)
            run = repo.get_run(conn, run_id)
            if run is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
            if run["status"] != "waiting_input":
                raise HTTPException(409, "지금 폴더 허용을 기다리는 실행이 아니에요.")
            try:
                pending = _json.loads(run.get("pending_question") or "{}")
            except Exception:  # noqa: BLE001
                pending = {}
            if not isinstance(pending, dict) or pending.get("kind") != "allow_folder":
                raise HTTPException(409, "지금 폴더 허용을 기다리는 실행이 아니에요.")
            asked = str(pending.get("path") or "")
            try:
                asked_p = _Path(_os.path.expandvars(asked)).expanduser().resolve()
            except OSError:
                asked_p = None
            if asked_p is not None and folder != asked_p:
                raise HTTPException(422, "요청한 폴더하고 달라요. 화면의 카드를 다시 눌러 주세요.")
            current = repo.get_setting(conn, "allowed_folders", []) or []
            if not isinstance(current, list):
                current = []
            if not any(str(x).strip().casefold() == str(folder).casefold() for x in current):
                current = list(current) + [str(folder)]
                repo.set_setting(conn, "allowed_folders", current)
            step = int(run["step_no"])
            if not repo.transition_run(conn, run_id, "waiting_input", "queued", step_no=step, resume_kind="input",
                                       pending_question=None):
                raise HTTPException(409, "이미 처리된 요청이에요. 화면을 새로 고쳐 주세요.")
            repo.add_message(conn, run["session_id"], "user",
                             f"이 폴더를 허용했어요: {folder}\n허용된 폴더 안에서 아까 하던 작업을 이어서 진행해 주세요.",
                             run_id=run_id)
        finally:
            conn.close()
        runner.start_run_thread(settings, run_id)
        return {"ok": True, "path": str(folder), "allowed_folders": current}

    @app.get("/api/sessions/{session_id}/session-allows")
    def list_session_allows(session_id: str):
        allows = policy.session_allow_for(session_id)
        return {"allows": [{"key": k, "label": policy.session_scope_label(k)} for k in sorted(allows)]}

    @app.delete("/api/sessions/{session_id}/session-allows")
    def clear_session_allows(session_id: str):
        policy.clear_session_allow(session_id)
        return {"ok": True}

    @app.post("/api/runs/{run_id}/approvals")
    def decide_run_approval(run_id: str, payload: dict):
        decision = str((payload or {}).get("decision") or "")
        approval_id = str((payload or {}).get("approval_id") or "")
        if decision not in ("approved", "rejected"):
            raise HTTPException(422, "decision 은 approved 또는 rejected 여야 합니다.")
        if not approval_id:
            raise HTTPException(422, "approval_id 가 필요합니다.")
        conn = connect(settings.db_path)
        try:
            repo.expire_stale(conn)
            run = repo.get_run(conn, run_id)
            if run is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
            approval = repo.get_approval(conn, approval_id)
            # v0.5.6: 이미 처리된 승인 ID의 재전송(중복 클릭·SSE 재접속 replay)은 성공으로 응답하고
            # 안내 이벤트도 다시 쌓지 않는다. 만료(expired)는 기존처럼 아래에서 409 로 처리한다.
            if approval is not None and approval["decision"] in ("approved", "rejected"):
                return {"ok": True, "already_handled": True, "decision": approval["decision"],
                        "run_status": run["status"]}
            if run["status"] in repo.TERMINAL_RUN_STATUSES:
                raise HTTPException(409, "이미 끝난 실행입니다.")
            if run["status"] != "waiting_approval" or run["pending_tool_call_id"] is None:
                raise HTTPException(409, "지금 승인을 기다리는 실행이 아닙니다.")
            if approval is None or approval["tool_call_id"] != run["pending_tool_call_id"]:
                raise HTTPException(409, "지금 기다리는 승인 요청이 아닙니다. 화면을 새로 고쳐 주세요.")
            if approval["decision"] != "pending":
                raise HTTPException(409, "이미 처리된 승인입니다.")
            if approval["expires_at"] <= repo.now_iso():
                repo.expire_stale(conn)
                return {"ok": False, "run_status": "canceled", "reason": "approval_expired"}
            if not repo.decide_approval(conn, approval["id"], decision):
                # 동시 클릭 경쟁에서 진 요청 — 상대가 이미 처리했으면 조용히 성공으로 돌려준다.
                fresh = repo.get_approval(conn, approval["id"])
                if fresh is not None and fresh["decision"] in ("approved", "rejected"):
                    return {"ok": True, "already_handled": True, "decision": fresh["decision"],
                            "run_status": (repo.get_run(conn, run_id) or {}).get("status")}
                raise HTTPException(409, "이미 처리된 승인입니다. 화면을 새로 고쳐 주세요.")
            call = repo.get_tool_call(conn, approval["tool_call_id"])
            if decision == "approved" and call:
                # v0.6.4: 저장된 계정 로그인은 최초 1회 승인으로 같은 사이트의 아이디 입력·비밀번호 입력·
                # 로그인 버튼 클릭까지 세션 동안 묶음 허용한다(다른 사이트로 넘어가면 키가 달라 자동 허용 없음).
                if call["tool"] == "browser_fill_secret":
                    try:
                        from ..core import browser_login as _browser_login
                        site_host = _browser_login.normalize_host(str((call.get("args") or {}).get("site") or ""))
                    except Exception:  # noqa: BLE001
                        site_host = ""
                    login_key = policy.login_scope(site_host) if site_host else None
                    if login_key:
                        policy.remember_session_allow(run["session_id"], login_key)
            if decision == "approved" and bool((payload or {}).get("allow_for_session")) and call:
                # '이번 대화 동안 허용' — 승인 모드에서 범위 키가 있는 도구(fs_write 같은 폴더 / http_request 같은 호스트·메서드)만
                mode = policy.normalize_mode(repo.get_setting(conn, "approval_mode", policy.DEFAULT_APPROVAL_MODE) or policy.DEFAULT_APPROVAL_MODE)
                browser_host = None
                if call["tool"] in policy.BROWSER_TOOLS:
                    from ..tools import browser as browser_tools
                    browser_host = browser_tools.current_host(settings)
                allowed_folders = repo.get_setting(conn, "allowed_folders", []) or []
                scope = policy.session_scope_broad(call["tool"], call["args"], allowed_folders=allowed_folders,
                                                  browser_host=browser_host)
                if not scope:
                    scope = policy.session_scope(call["tool"], call["args"], browser_host=browser_host)
                # v0.8.0: 위험 브라우저 클릭·입력은 사이트 전체가 아니라 그 범주(보내기·결제·삭제…)만 이 대화 동안 기억한다.
                if call["tool"] in policy.BROWSER_TOOLS:
                    from ..tools import browser as _browser_tools
                    binfo = _browser_tools.policy_context(call.get("args") or {}, settings) or {}
                    risky = bool(binfo.get("risky"))
                    if (str(call["tool"]) == "browser_type" and bool((call.get("args") or {}).get("submit"))
                            and bool(binfo.get("submit_risky", True))):
                        risky = True
                    if risky:
                        cat = str(binfo.get("risk_category") or "").strip()
                        if not cat:
                            cat = policy.risk_category(str((call.get("args") or {}).get("text") or binfo.get("target") or ""))
                        scope = f"browser:risky::{cat}" if cat else None
                protected = policy.protected_spec(settings)
                protected_hit = any(policy.is_protected(p, protected)
                                    for p in policy.protected_candidate_paths(call["tool"], call["args"] or {}))
                if mode in ("ask", "smart") and scope and not protected_hit:
                    policy.remember_session_allow(run["session_id"], scope)
            saved_always = False
            saved_prefix = None
            if decision == "approved" and call:
                # '앞으로 항상 허용'(M3-2) — fs_write(같은 폴더)·http_request 쓰기·shell_exec(그 명령 한 줄).
                # M3-6 B: always_allow_prefix — shell_exec 의 읽기 전용 명령(파이프 체인 포함)만 첫 단어 단위로 기억한다.
                # 지침·설정 파일 보호 대상과 fs_delete 는 저장하지 않는다(항상 사람이 승인).
                mode = policy.normalize_mode(repo.get_setting(conn, "approval_mode", policy.DEFAULT_APPROVAL_MODE) or policy.DEFAULT_APPROVAL_MODE)
                protected = policy.is_protected(str((call.get("args") or {}).get("path") or ""), policy.protected_spec(settings))
                if mode in ("ask", "smart") and not protected:
                    scopes: list[str] = []
                    if bool((payload or {}).get("always_allow")):
                        scope = policy.persistent_scope(call["tool"], call["args"])
                        if scope:
                            scopes.append(scope)
                    if bool((payload or {}).get("always_allow_prefix")):
                        pscope = policy.persistent_prefix_scope(call["tool"], call["args"])
                        if pscope:
                            scopes.append(pscope)
                            saved_prefix = pscope.split(":", 1)[1]
                    if scopes:
                        current = [str(s) for s in (repo.get_setting(conn, "command_allowlist", []) or []) if str(s).strip()]
                        added = [s for s in scopes if s not in current]
                        if added:
                            repo.set_setting(conn, "command_allowlist", current + added)
                        saved_always = True
            if decision == "rejected":
                repo.update_tool_call(conn, call["id"], status="denied", error="사용자가 거부했어요", finished_at=repo.now_iso())
                step = int(call["step_no"])
                row = repo.get_run_step(conn, run_id, step)
                plan_json = (row or {}).get("plan_json") or json.dumps({"action": "tool", "tool": call["tool"], "args": call["args"]}, ensure_ascii=False)
                repo.upsert_run_step(conn, run_id, step, plan_json,
                                     "사용자가 실행을 거부했습니다. 같은 도구를 그대로 다시 요청하지 말고, 다른 방법을 찾거나 사용자에게 왜 필요한지 설명하세요.")
                repo.update_run(conn, run_id, step_no=step + 1, status="queued", resume_kind=None, pending_tool_call_id=None)
            else:
                repo.update_run(conn, run_id, status="queued", resume_kind="approval", pending_tool_call_id=call["id"])
            if saved_prefix:
                notice = (f"승인됐어요. '{saved_prefix}' 로 시작하는 읽기 명령을 '앞으로 항상 허용'으로 저장했어요"
                          " — 설정 → 안전·정리에서 지울 수 있어요.")
            elif saved_always:
                notice = "승인됐어요. '앞으로 항상 허용'으로 저장했어요 — 설정 → 안전·정리에서 지울 수 있어요."
            else:
                notice = ("승인됐어요. 실행을 이어서 진행합니다." if decision == "approved" else "실행을 취소했어요. 다른 방법을 찾아볼게요.")
            repo.add_event(conn, run_id, "notice", {"text": notice})
        finally:
            conn.close()
        runner.start_run_thread(settings, run_id)
        return {"ok": True, "run_status": "queued"}

    @app.post("/api/runs/{run_id}/input")
    def answer_run_question(run_id: str, payload: dict):
        answer = str((payload or {}).get("answer") or "").strip()
        if not answer:
            raise HTTPException(422, "답변이 비어 있습니다.")
        conn = connect(settings.db_path)
        try:
            repo.expire_stale(conn)
            run = repo.get_run(conn, run_id)
            if run is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
            if run["status"] != "waiting_input":
                raise HTTPException(409, "지금 질문을 기다리는 실행이 아닙니다.")
            step = int(run["step_no"])
            # 동시 답변 요청 중 조건부 전이에 성공한 1명만 진행한다(중복 메시지·중복 러너 방지)
            if not repo.transition_run(conn, run_id, "waiting_input", "queued", step_no=step + 1,
                                       resume_kind="input", pending_question=None):
                raise HTTPException(409, "이미 답변을 보낸 질문입니다. 화면을 새로 고쳐 주세요.")
            row = repo.get_run_step(conn, run_id, step)
            plan_json = (row or {}).get("plan_json") or json.dumps({"action": "ask_user", "question": run["pending_question"]}, ensure_ascii=False)
            observation = f"사용자 답변: {answer}"
            try:
                pplan = json.loads(plan_json or "{}")
            except (TypeError, ValueError):
                pplan = {}
            if isinstance(pplan, dict) and pplan.get("tool") == "browser_takeover":
                # v0.5.6: 휴대폰(다른 기기) 2단계 인증 대기 카드 — 브라우저 세션은 그대로 유지해 이어서 진행한다.
                takeover_kind = ""
                try:
                    ev = conn.execute(
                        "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'browser_takeover' ORDER BY id DESC LIMIT 1",
                        (run_id,)).fetchone()
                    takeover_kind = str(json.loads(ev["payload_json"] or "{}").get("kind") or "") if ev else ""
                except Exception:  # noqa: BLE001
                    takeover_kind = ""
                if takeover_kind == "browser_takeover_2fa":
                    observation = (f"사용자 답변: {answer}\n사용자가 휴대폰(다른 기기)에서 2단계 인증 알림을 승인했다고 확인했어요. "
                                   "브라우저 세션은 닫거나 새로 열지 않고 그대로 유지되어 있으니, "
                                   "browser_read로 현재 페이지를 다시 확인해 로그인·작업을 이어서 진행하세요.")
            if isinstance(pplan, dict) and pplan.get("tool") == "browser_login_request":
                # v0.5.2 P1: 카드에서 입력한 값은 여기로 오지 않는다 — 금고 저장 사실만 알려 준다
                host = ""
                try:
                    ev = conn.execute(
                        "SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'browser_login' ORDER BY id DESC LIMIT 1",
                        (run_id,)).fetchone()
                    host = str(json.loads(ev["payload_json"] or "{}").get("site") or "") if ev else ""
                except Exception:  # noqa: BLE001
                    host = ""
                host = host or str((pplan.get("args") or {}).get("site") or "")
                observation = (
                    "사용자가 보안 로그인 카드에 아이디·비밀번호를 입력해 내 PC의 DPAPI 금고에 안전하게 저장했어요"
                    "(값은 AI에게 전달되지 않았고 볼 수 없음). 이제 "
                    f"browser_fill_secret(site=\"{host}\", field=\"username\") → "
                    f"browser_fill_secret(site=\"{host}\", field=\"password\") 로 입력하고, "
                    "반드시 browser_click으로 로그인 버튼까지 눌러 로그인을 진행하세요. "
                    "로그인 버튼을 누르기 전에는 2단계 인증 대기(browser_takeover)로 넘어가지 말고, "
                    "실제로 2단계 인증 화면이 나타났을 때만 browser_takeover를 불러 주세요. "
                    "비밀번호를 채팅으로 묻거나 다른 방법으로 읽으려고 하지 마세요.")
            repo.upsert_run_step(conn, run_id, step, plan_json, observation)
            repo.add_message(conn, run["session_id"], "user", answer, run_id=run_id)
        finally:
            conn.close()
        runner.start_run_thread(settings, run_id)
        return {"ok": True}

    @app.get("/api/runs/{run_id}/events")
    async def run_events(run_id: str, request: Request, last_event_id: int | None = None, post_run: int = 0):
        conn0 = connect(settings.db_path)
        try:
            if repo.get_run(conn0, run_id) is None:
                raise HTTPException(404, "실행을 찾을 수 없습니다.")
        finally:
            conn0.close()
        try:
            after = int(request.headers.get("last-event-id") or request.query_params.get("last_event_id") or last_event_id or 0)
        except (TypeError, ValueError):
            after = 0

        async def generate():
            # v0.9.0: SQLite 폴링은 전용 스레드 1개에서 한다(이벤트 루프를 막아 UI·다른 API 가 멈추는 것 방지).
            from concurrent.futures import ThreadPoolExecutor
            loop = asyncio.get_running_loop()
            executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sse-run")
            state: dict = {"conn": None}

            def poll(last_id: int, expire_at: float, terminal_at: float | None):
                conn = state.get("conn")
                if conn is None:
                    conn = connect(settings.db_path)
                    state["conn"] = conn
                now = time.monotonic()
                if now - expire_at >= 1.0:  # v0.5.5: 50ms 루프마다 expire_stale 를 돌리지 않는다
                    repo.expire_stale(conn)
                    expire_at = now
                events = repo.list_events(conn, run_id, after_id=last_id)
                run = repo.get_run(conn, run_id)
                more = bool(events)
                if run is not None and (run["status"] in repo.TERMINAL_RUN_STATUSES
                                        or run["status"] in ("waiting_approval", "waiting_input")):
                    if not more:
                        more = bool(repo.list_events(conn, run_id, after_id=last_id))
                return {"events": events, "run": dict(run) if run is not None else None,
                        "more": more, "expire_at": expire_at, "now": now}

            last = after
            deadline = time.monotonic() + SSE_TIMEOUT_S
            terminal_since = None
            last_expire = 0.0
            try:
                while True:
                    res = await loop.run_in_executor(executor, poll, last, last_expire, terminal_since)
                    last_expire = float(res["expire_at"])
                    now = float(res["now"])
                    for event in res["events"]:
                        last = event["id"]
                        payload = json.dumps(event["data"], ensure_ascii=False)
                        yield f"id: {event['id']}\nevent: {event['type']}\ndata: {payload}\n\n"
                    run = res["run"]
                    if run is None:
                        break
                    waiting = run["status"] in ("waiting_approval", "waiting_input")
                    if run["status"] in repo.TERMINAL_RUN_STATUSES or waiting:
                        if res["more"]:
                            continue  # 남은 이벤트를 다 보낸 뒤에 끝낸다
                        # M3-8 D4: 완료 뒤 백그라운드 정리(스킬 향상·기억) 이벤트를 최대 POST_RUN_GRACE_S 초까지 기다린다.
                        # 이 스트림은 화면을 막지 않는 관찰용(post_run=1)이라 사용자는 그동안 바로 다음 입력을 할 수 있다.
                        if post_run and run["status"] == "completed":
                            if terminal_since is None:
                                terminal_since = now
                            if now - terminal_since < POST_RUN_GRACE_S:
                                if await request.is_disconnected():
                                    break
                                await asyncio.sleep(0.05)
                                continue
                        break
                    if now > deadline or await request.is_disconnected():
                        break
                    # v0.5.6: 승인 카드·도구 이벤트를 SSE 로 최대한 빨리 내보낸다(20ms).
                    await asyncio.sleep(0.02)
            finally:
                def _close() -> None:
                    conn = state.get("conn")
                    if conn is not None:
                        try:
                            conn.close()
                        except Exception:  # noqa: BLE001
                            pass
                try:
                    await loop.run_in_executor(executor, _close)
                except Exception:  # noqa: BLE001
                    pass
                executor.shutdown(wait=False)

        return StreamingResponse(generate(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
