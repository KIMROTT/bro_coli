"""스킬·기억·성격(SOUL)·온보딩 API (§9.3)."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse

from .. import config
from ..config import Settings
from ..core import backup, curator, memory, prompts, skills, soul
from ..db import repo
from ..db.connection import connect
from ..secrets.redact import redact


def _err(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def _bad(message: str) -> JSONResponse:
    return _err(422, "validation_error", message)


def register(app: FastAPI, settings: Settings) -> None:
    # ── 온보딩 ──────────────────────────────────────────────
    @app.get("/api/onboarding")
    async def onboarding_state():
        conn = connect(settings.db_path)
        try:
            return {
                "done": bool(repo.get_setting(conn, "onboarding_done", False)),
                "soul_presets": prompts.preset_list(),
                "default_preset": prompts.DEFAULT_PRESET,
                "skill_save_mode": repo.get_setting(conn, "skill_save_mode", "auto") or "auto",
                "memory_save_mode": repo.get_setting(conn, "memory_save_mode", "auto") or "auto",
                "theme": repo.get_setting(conn, "theme", "system") or "system",
                "language": "ko",
                "languages": [{"code": "ko", "label": "한국어 (기본)"}],
                "data_dir": config.data_dir_info(settings),
            }
        finally:
            conn.close()

    @app.post("/api/onboarding/data-dir")
    async def set_data_dir(payload: dict):
        """데이터 폴더 바꾸기 — location.txt 포인터를 바꾼다(다음 실행부터 적용). 지금 데이터는 새 폴더로 복사."""
        if config.data_dir_source() == "env":
            return _bad("환경변수 BROCCOLI_DATA_DIR 가 설정돼 있어 폴더를 바꿀 수 없어요. 환경변수를 지우고 다시 실행해 주세요.")
        raw = str((payload or {}).get("path") or "").strip().strip('"')
        if not raw:
            return _bad("새 데이터 폴더 경로를 입력해 주세요.")
        target = Path(os.path.expandvars(raw)).expanduser()
        try:
            target = target.resolve()
        except OSError as exc:
            return _bad(f"경로를 확인할 수 없어요: {exc}")
        current = Path(settings.data_dir).resolve()
        base = config.default_base_dir().resolve()
        if target == current:
            return {"ok": True, "changed": False, "path": str(target), "restart_required": False,
                    "message": "지금 쓰는 폴더예요."}
        if target.exists() and not target.is_dir():
            return _bad("그 경로는 폴더가 아니에요. 폴더 경로를 넣어 주세요.")
        if target.parent == target:
            return _bad("드라이브 맨 위(C:\\ 같은 곳)는 데이터 폴더로 쓸 수 없어요.")
        existing_data = config.has_existing_db(target)
        copied = 0
        try:
            if not existing_data:
                result = backup.copy_data_to(settings, target)
                copied = int(result.get("entries") or 0)
            base.mkdir(parents=True, exist_ok=True)
            pointer = config.pointer_file()
            if target == base:
                if pointer.exists():
                    pointer.unlink()          # 기본 폴더로 되돌리기 = 포인터 지움
            else:
                pointer.write_text(str(target), encoding="utf-8")
        except OSError as exc:
            return _bad(f"폴더를 만들거나 복사하지 못했어요: {exc}")
        if existing_data:
            message = "기존 데이터를 찾았어요. 다음 실행부터 이 폴더를 씁니다."
        else:
            message = "지금 데이터를 새 폴더로 복사했어요. 다음 실행부터 이 폴더를 씁니다."
        return {"ok": True, "changed": True, "path": str(target), "restart_required": True,
                "existing_data": existing_data, "copied": copied, "message": message}

    # ── 스킬 ────────────────────────────────────────────────
    @app.get("/api/skills")
    async def list_skills(sort: str = "recent"):
        if sort not in ("recent", "name", "use"):
            return _bad("정렬 기준(sort)은 recent · name · use 중 하나여야 합니다.")
        conn = connect(settings.db_path)
        try:
            items = skills.list_skills(settings, conn, sort=sort)
            status = curator.skill_status(conn)  # {'슬러그': 'stale'} — 오래 안 쓴 스킬 배지(M3-3)
            for item in items:
                item["builtin"] = item.get("source") == skills.BUILTIN_SOURCE
                item["status"] = "active" if item["builtin"] else status.get(item["slug"], "active")
            return {"skills": items, "count": len(items)}
        finally:
            conn.close()

    # ── 스킬 큐레이터(M3-3) — /api/skills/{slug} 보다 먼저 등록해야 'curator' 가 슬러그로 잡히지 않는다 ──
    @app.get("/api/skills/curator")
    async def curator_state():
        conn = connect(settings.db_path)
        try:
            return {"state": curator.load_state(conn), "status": curator.skill_status(conn)}
        finally:
            conn.close()

    @app.post("/api/skills/curator/run")
    async def curator_run():
        """지금 정리 실행(force) — 유휴·간격 조건을 무시한다."""
        conn = connect(settings.db_path)
        try:
            return curator.maybe_run(settings, conn, force=True)
        finally:
            conn.close()

    @app.post("/api/skills")
    async def create_skill(payload: dict):
        conn = connect(settings.db_path)
        try:
            body = payload or {}
            try:
                created = skills.create_skill(
                    settings, conn, name=str(body.get("name") or ""), description=str(body.get("description") or ""),
                    body=str(body.get("body") or ""), triggers=body.get("triggers") if isinstance(body.get("triggers"), list) else [],
                    source="user", slug=str(body.get("slug") or "").strip() or None,
                )
            except skills.SkillError as exc:
                return _bad(str(exc))
            return JSONResponse(status_code=201, content={"ok": True, "skill": created})
        finally:
            conn.close()

    @app.get("/api/skills/{slug}")
    async def get_skill(slug: str):
        conn = connect(settings.db_path)
        try:
            try:
                item = skills.read_skill(settings, slug, conn)
            except skills.SkillError as exc:
                return _bad(str(exc))
            if item is None:
                ext = skills.read_external_skill(settings, conn, slug)  # M3-4 D6: 외부 스킬 폴더(읽기 전용)
                if ext is not None:
                    return ext
                return _err(404, "not_found", "스킬을 찾을 수 없습니다.")
            item["read_only"] = False
            item["external"] = False
            return item
        finally:
            conn.close()

    @app.put("/api/skills/{slug}")
    async def put_skill(slug: str, payload: dict):
        conn = connect(settings.db_path)
        try:
            body = payload or {}
            try:
                item = skills.update_skill(
                    settings, conn, slug,
                    name=body.get("name") if "name" in body else None,
                    description=body.get("description") if "description" in body else None,
                    body=body.get("body") if "body" in body else None,
                    triggers=body.get("triggers") if isinstance(body.get("triggers"), list) else None,
                    enabled=body.get("enabled") if isinstance(body.get("enabled"), bool) else None,
                )
            except skills.SkillError as exc:
                return _bad(str(exc))
            if item is None:
                return _err(404, "not_found", "스킬을 찾을 수 없습니다.")
            return {"ok": True, "skill": item}
        finally:
            conn.close()

    @app.patch("/api/skills/{slug}")
    async def patch_skill(slug: str, payload: dict):
        conn = connect(settings.db_path)
        try:
            body = payload or {}
            if not isinstance(body.get("enabled"), bool):
                return _bad("enabled(true/false) 값이 필요합니다.")
            try:
                item = skills.set_enabled(settings, conn, slug, body["enabled"])
            except skills.SkillError as exc:
                return _bad(str(exc))
            if item is None:
                return _err(404, "not_found", "스킬을 찾을 수 없습니다.")
            return {"ok": True, "slug": slug, "enabled": item["enabled"], "skill": item}
        finally:
            conn.close()

    @app.get("/api/skills/{slug}/versions")
    async def list_skill_versions(slug: str):
        conn = connect(settings.db_path)
        try:
            try:
                current = skills.read_skill(settings, slug, conn)
            except skills.SkillError as exc:
                return _bad(str(exc))
            if current is None:
                return _err(404, "not_found", "스킬을 찾을 수 없습니다.")
            versions = skills.list_versions(settings, conn, slug)
            return {"slug": slug, "current_version": current["version"], "versions": versions, "count": len(versions)}
        finally:
            conn.close()

    @app.post("/api/skills/{slug}/rollback")
    async def rollback_skill(slug: str, payload: dict):
        body = payload or {}
        try:
            version = int(body.get("version"))
        except (TypeError, ValueError):
            return _bad("되돌릴 버전(version, 숫자)이 필요합니다.")
        conn = connect(settings.db_path)
        try:
            try:
                current = skills.read_skill(settings, slug, conn)
            except skills.SkillError as exc:
                return _bad(str(exc))
            if current is None:
                return _err(404, "not_found", "스킬을 찾을 수 없습니다.")
            updated = skills.rollback_skill(settings, conn, slug, version)
            if updated is None:
                return _err(404, "not_found", "그 버전 기록을 찾을 수 없어요. 기록은 다음 저장부터 쌓입니다.")
            return {"ok": True, "changed": updated["version"] != current["version"], "skill": updated}
        finally:
            conn.close()

    @app.post("/api/skills/{slug}/reset")
    async def reset_builtin_skill(slug: str):
        """기본 스킬을 번들 원본으로 되돌린다(M4-1 D5)."""
        conn = connect(settings.db_path)
        try:
            try:
                item = skills.reset_builtin(settings, conn, slug)
            except skills.SkillError as exc:
                return _bad(str(exc))
            if item is None:
                return _err(404, "not_found", "스킬을 찾을 수 없습니다.")
            return {"ok": True, "skill": item}
        finally:
            conn.close()

    @app.delete("/api/skills/{slug}")
    async def delete_skill(slug: str):
        conn = connect(settings.db_path)
        try:
            existing = None
            try:
                existing = skills.read_skill(settings, slug, None)
            except skills.SkillError:
                existing = None
            if existing is not None and existing.get("source") == skills.BUILTIN_SOURCE:
                return _bad("기본 스킬은 삭제할 수 없어요 — '기본값으로 되돌리기'를 써 주세요.")
            try:
                result = skills.delete_skill(settings, conn, slug)
            except skills.SkillError as exc:
                return _bad(str(exc))
            if result is None:
                return _err(404, "not_found", "스킬을 찾을 수 없습니다.")
            return {"ok": True, **result}
        finally:
            conn.close()

    # ── 기억(MEMORY.md + memory_items) ──────────────────────
    @app.get("/api/memory")
    async def get_memory():
        text = memory.read_memory_md(settings)
        conn = connect(settings.db_path)
        try:
            limit = memory.char_limit(conn)
        finally:
            conn.close()
        return {"content": text, "chars": len(text), "prompt_limit": limit,
                "over_limit": bool(limit > 0 and len(text) > limit)}

    @app.put("/api/memory")
    async def put_memory(payload: dict):
        conn = connect(settings.db_path)
        try:
            return memory.write_memory_md(settings, str((payload or {}).get("content") or ""), limit=memory.char_limit(conn))
        except memory.MemoryError as exc:
            return _bad(str(exc))
        finally:
            conn.close()

    @app.get("/api/memory/items")
    async def list_memory_items(query: str | None = None, kind: str | None = None):
        conn = connect(settings.db_path)
        try:
            if kind and kind not in memory.MEMORY_KINDS:
                return _bad(f"기억 종류(kind)는 {', '.join(memory.MEMORY_KINDS)} 중 하나여야 합니다.")
            if query:
                items = memory.search_items(conn, query, limit=30)
            else:
                items = memory.list_items(conn, kind=kind)
            return {"items": items, "count": len(items)}
        finally:
            conn.close()

    @app.post("/api/memory/items")
    async def add_memory_item(payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                item = memory.add_item(conn, str(body.get("kind") or "fact"), str(body.get("text") or ""),
                                       pinned=bool(body.get("pinned")))
            except memory.MemoryError as exc:
                return _bad(str(exc))
            return JSONResponse(status_code=201, content={"ok": True, "item": item, "deduped": item.get("deduped", False)})
        finally:
            conn.close()

    @app.patch("/api/memory/items/{item_id}")
    async def patch_memory_item(item_id: str, payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                item = memory.update_item(
                    conn, item_id,
                    text=body.get("text") if "text" in body else None,
                    kind=body.get("kind") if "kind" in body else None,
                    pinned=body.get("pinned") if isinstance(body.get("pinned"), bool) else None,
                )
            except memory.MemoryError as exc:
                return _bad(str(exc))
            if item is None:
                return _err(404, "not_found", "기억 항목을 찾을 수 없습니다.")
            return {"ok": True, "item": item}
        finally:
            conn.close()

    @app.delete("/api/memory/items/{item_id}")
    async def delete_memory_item(item_id: str):
        conn = connect(settings.db_path)
        try:
            if not memory.delete_item(conn, item_id):
                return _err(404, "not_found", "기억 항목을 찾을 수 없습니다.")
            return {"ok": True}
        finally:
            conn.close()

    @app.post("/api/memory/suggestions/apply")
    async def apply_memory_suggestions(payload: dict):
        """'물어보고 저장' 카드에서 고른 기억 항목·MEMORY.md 추가분만 저장한다."""
        body = payload or {}
        raw_items = body.get("items") if isinstance(body.get("items"), list) else []
        raw_patch = str(body.get("memory_md_patch") or "").strip()
        md_patch = redact(raw_patch) if raw_patch and not memory.looks_sensitive(raw_patch) else ""
        run_id = str(body.get("run_id") or "").strip()
        conn = connect(settings.db_path)
        try:
            result = memory.apply_candidates(conn, settings, raw_items, md_patch)
            # 보관해 둔 후보에서 이 실행의 것을 지운다(무시/저장 모두)
            pending = repo.get_setting(conn, "memory_candidates", []) or []
            if run_id and isinstance(pending, list):
                repo.set_setting(conn, "memory_candidates",
                                 [c for c in pending if not (isinstance(c, dict) and c.get("run_id") == run_id)])
            return {"ok": True, "count": len(result["saved"]), **result,
                    "texts": [i["text"] for i in result["saved"]]}
        finally:
            conn.close()

    @app.get("/api/memory/export")
    async def export_memory():
        conn = connect(settings.db_path)
        try:
            text = memory.export_md(conn, settings)
        finally:
            conn.close()
        return PlainTextResponse(text, media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": "attachment; filename=\"MEMORY.md\""})

    @app.post("/api/memory/clear")
    async def clear_memory():
        conn = connect(settings.db_path)
        try:
            memory.clear_all(conn, settings)
            return {"ok": True}
        finally:
            conn.close()

    # ── 성격(SOUL.md) ───────────────────────────────────────
    @app.get("/api/soul/presets")
    async def soul_presets():
        """프리셋 4종의 원문까지 — 온보딩·설정의 미리보기용(적용 전에 내용을 보여 준다)."""
        return {"presets": [{"id": key, "label": prompts.SOUL_PRESETS[key]["label"],
                             "description": prompts.SOUL_PRESETS[key]["description"],
                             "content": prompts.SOUL_PRESETS[key]["content"]} for key in prompts.PRESET_ORDER],
                "default_preset": prompts.DEFAULT_PRESET}

    @app.get("/api/soul")
    async def get_soul():
        conn = connect(settings.db_path)
        try:
            return soul.soul_state(settings, conn)
        finally:
            conn.close()

    @app.put("/api/soul")
    async def put_soul(payload: dict):
        try:
            result = soul.write_soul(settings, str((payload or {}).get("content") if "content" in (payload or {}) else ""))
        except soul.SoulError as exc:
            return _bad(str(exc))
        return result

    @app.post("/api/soul/preset")
    async def apply_soul_preset(payload: dict):
        body = payload or {}
        conn = connect(settings.db_path)
        try:
            try:
                result = soul.apply_preset(settings, conn, str(body.get("preset") or ""), overwrite=bool(body.get("overwrite")))
            except soul.SoulError as exc:
                return _bad(str(exc))
            return result
        finally:
            conn.close()

    @app.post("/api/soul/reset")
    async def reset_soul():
        conn = connect(settings.db_path)
        try:
            return soul.reset_to_current_preset(settings, conn)
        finally:
            conn.close()
