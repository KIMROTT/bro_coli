"""대화 제목 자동 짓기 — 제목 슬롯(`auxiliary.title` → `llm.aux_model` → 주 모델+폴백)으로 짧은 제목을 1회 요청한다(M3-4 D1).

- 트리거: `routes_chat.post_message` 가 첫 메시지로 제목을 자동 채운 세션에 표식
  `title_auto.<session_id>` = 시도 횟수(0) 를 남긴다.
- 실행: run 이 `completed` 로 끝난 뒤 백그라운드(`reflection.schedule_after_run` → `reflect_run`)에서 한 번.
  `settings.reflection_enabled` 게이트를 그대로 따르므로 테스트 기본값에서는 돌지 않는다(가짜 공급자 큐를 먹지 않음).
- 결과: `sessions.title` 을 바꾸고 표식을 지운 뒤 이벤트 `title`({session_id, title})을 남긴다.
  실패·빈 제목이면 표식 횟수를 올리고 3회째에 포기한다(처음 채운 제목 유지).
"""

from __future__ import annotations

import re

from ..config import Settings
from ..db import repo
from ..llm import registry
from ..llm.base import ProviderError, estimate_messages_tokens
from ..secrets.vault import Vault, VaultError

TITLE_MAX_CHARS = 24
MAX_ATTEMPTS = 3
TITLE_PROMPT = (
    "너는 사용자와 콜리가 나눈 대화의 제목을 짓는 도우미다. 아래 첫 사용자 요청을 보고 대화 목록에 보일 짧은 제목 하나만 써라.\n"
    "규칙: 한국어 24자 이내 한 줄, 따옴표·마침표·이모지 없이, 요청의 핵심만(예: 브로콜리 영양과 조리 팁).\n"
    "설명·머리말·번호 없이 제목만 출력하라."
)
_EDGE_CHARS = "`\"'“”‘’#*-•·: \t"
_PREFIX_RE = re.compile(r"^\s*(대화\s*)?제목\s*[:：]\s*")


def marker_key(session_id: str) -> str:
    return f"title_auto.{session_id}"


def mark_auto_title(conn, session_id: str) -> None:
    """첫 메시지 40자로 자동 채운 제목 — 백그라운드에서 제목 슬롯으로 다시 지어도 된다는 표식."""
    repo.set_setting(conn, marker_key(session_id), 0)


def is_auto_title(conn, session_id: str) -> bool:
    return repo.get_setting(conn, marker_key(session_id)) is not None


def clear_auto_title(conn, session_id: str) -> None:
    repo.set_setting(conn, marker_key(session_id), None)


def sanitize_title(raw: str, limit: int = TITLE_MAX_CHARS) -> str:
    """모델 응답 → 제목 한 줄. 따옴표·해시·불릿·'제목:' 머리말을 벗기고 공백을 합친다."""
    text = str(raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text)
    text = _PREFIX_RE.sub("", text)
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    for _ in range(2):  # "# 대화 제목: …" 처럼 장식 뒤에 머리말이 오는 경우까지 벗긴다
        first = _PREFIX_RE.sub("", first).strip(_EDGE_CHARS)
        first = re.sub(r"\s+", " ", first).strip(_EDGE_CHARS)
    if len(first) > limit:
        first = first[:limit].rstrip()
    return first


def _targets(conn) -> list[dict]:
    aux = registry.aux_target(conn, "title")
    if aux:
        return [aux]
    out: list[dict] = []
    for target in [registry.default_target(conn)] + registry.fallback_targets(conn):
        if target and target not in out:
            out.append(target)
    return out


def _bump_or_give_up(conn, session_id: str, attempts: int) -> None:
    if attempts + 1 >= MAX_ATTEMPTS:
        clear_auto_title(conn, session_id)  # 3번 실패하면 포기 — 처음 채운 제목 유지
    else:
        repo.set_setting(conn, marker_key(session_id), attempts + 1)


def maybe_generate_title(settings: Settings, conn, run_id: str) -> str | None:
    """완료된 run 의 세션이 자동 제목 표식을 갖고 있으면 제목 슬롯으로 제목을 짓는다. 성공 시 새 제목."""
    run = repo.get_run(conn, run_id)
    if run is None or run["status"] != "completed":
        return None
    session_id = str(run["session_id"])
    marker = repo.get_setting(conn, marker_key(session_id))
    if marker is None:
        return None
    attempts = int(marker) if isinstance(marker, (int, float)) and not isinstance(marker, bool) else 0
    auto = repo.get_setting(conn, "title.auto", True)
    if auto is False:  # 사용자가 제목 자동 짓기를 끄면 표식만 두고 건드리지 않는다
        return None
    session = repo.get_session(conn, session_id)
    goal = str(run.get("goal") or "").strip()
    targets = _targets(conn)
    if session is None or not goal or not targets:
        _bump_or_give_up(conn, session_id, attempts)
        return None
    vault = Vault(settings.data_dir / "vault.dat")
    messages = [{"role": "system", "content": TITLE_PROMPT}, {"role": "user", "content": goal[:500]}]
    title = ""
    for target in targets:
        try:
            provider = registry.build_provider(conn, vault, target["provider"])
            result = provider.chat(target["model"], messages, stream=False)
        except (VaultError, ProviderError):
            continue  # 다음 후보 모델
        except Exception:  # noqa: BLE001 — 제목은 실패해도 대화에 영향 없음
            continue
        pt = result.prompt_tokens or estimate_messages_tokens(messages)
        ct = result.completion_tokens or 0
        cache_r = int(getattr(result, "cache_read_tokens", 0) or 0)
        cache_w = int(getattr(result, "cache_write_tokens", 0) or 0)
        cost = registry.usage_cost(conn, provider, target["provider"], result.model or target["model"],
                                   pt, ct, fallback_model=target["model"], cache_read_tokens=cache_r)
        repo.record_usage(
            conn, run_id=run_id, purpose="title", provider=target["provider"],
            model=result.model or target["model"],
            prompt_tokens=pt, completion_tokens=ct, cost_usd=cost,
            cache_read_tokens=cache_r, cache_write_tokens=cache_w,
        )
        title = sanitize_title(result.text)
        if title:
            break
    if not title:
        _bump_or_give_up(conn, session_id, attempts)
        return None
    repo.update_session(conn, session_id, title=title)
    clear_auto_title(conn, session_id)
    repo.add_event(conn, run_id, "title", {"session_id": session_id, "title": title})
    return title


__all__ = ["TITLE_PROMPT", "TITLE_MAX_CHARS", "MAX_ATTEMPTS", "marker_key", "mark_auto_title", "is_auto_title",
           "clear_auto_title", "sanitize_title", "maybe_generate_title"]
