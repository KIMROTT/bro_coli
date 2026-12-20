"""run 이 끝난 뒤 백그라운드에서 기억·스킬 후보를 뽑는다 (§6.4, §7.4).

- SSE `done` 을 막지 않도록 별도 스레드에서 돈다. 실패는 로그만 남기고 무시한다(대화는 이미 완료).
- LLM 호출은 llm_usage 에 purpose='memory' / 'skill' 로 기록하고, 실패 시 최대 1회 재시도한다.
- 민감정보는 기억 후보 단계에서 redact/차단되고(§7.4), 스킬은 도구를 2회 이상 쓴 완료 run 에서만 만든다.
"""
from __future__ import annotations

import difflib
import json
import re
import threading
import traceback
from pathlib import Path

from ..config import Settings
from ..db import repo
from ..db.connection import connect
from ..llm import registry
from ..llm.base import ProviderError, estimate_messages_tokens
from ..secrets.redact import redact
from ..secrets.vault import Vault, VaultError
from . import memory, planner, skills, title
from .planner import PlannerError

MIN_TOOL_CALLS_FOR_SKILL = 3   # v0.6.1: 사소한 1~2회 도구 호출은 스킬로 만들지 않는다
MIN_MEMORY_CHARS = 12          # v0.5.5: 이보다 짧은 한마디(인사·감탄)는 기억 추출 LLM 을 부르지 않는다
# v0.6.2 T4: 도구 호출 0회 완료 실행은 제목만 생성하고 기억 추출을 건너뛴다(명시적 기억 요청만 예외).
EXPLICIT_MEMORY_REQUEST_RE = re.compile(
    r"(기억해(?:\s*(?:줘|주세요|주십시오|둬|두세요|달라))?|기억해\s*달라|잊지\s*마|"
    r"저장해\s*(?:줘|주세요|주십시오)|메모해\s*(?:줘|주세요)|기억에\s*(?:남겨|저장))",
    re.IGNORECASE)
GREETING_RE = re.compile(
    r"^\s*(안녕+|하이|헬로|hello|hi|반가워|반갑습니다|고마워|고맙습니다|감사|잘가|ㅎㅇ|ㅋㅋ+|네|예|응|아니|좋아)[\s!.,~?ㅋㅎ]*$",
    re.IGNORECASE)
# v0.6.1: 자동 스킬 저장 게이트 — 끝까지 성공(done)하고 검증까지 끝난 작업만 후보로 올린다.
AUTO_SKILL_BLOCK_STATUSES = ("failed", "denied", "canceled", "waiting_approval", "running")
HANDOVER_EVENT_TYPES = ("browser_takeover", "browser_login", "question")
SKILL_SAVE_REQUEST_RE = re.compile(
    r"(스킬|절차|방법|순서).{0,24}(저장|만들|등록|추가|기억)|(저장|만들|등록|추가).{0,12}스킬|스킬로\s*(저장|만들|등록|추가)",
    re.IGNORECASE)
SKILL_SAVE_REFUSAL_RE = re.compile(r"(저장|만들|등록)\s*(하지|말|금지)", re.IGNORECASE)
_CODE_EXTS = frozenset({
    ".py", ".js", ".ts", ".gd", ".ps1", ".sh", ".bat", ".cmd", ".html", ".css", ".sql",
    ".json", ".toml", ".yaml", ".yml", ".c", ".h", ".cpp", ".cs", ".java", ".go", ".rs",
})
MAX_SKILL_CANDIDATES = 10
FAILURE_THRESHOLD = 3          # 한 실행 안에서 같은 도구·같은 인자가 이만큼 실패하면 수정안을 낸다
SKILL_SAVE_MODES = ("auto", "ask")
IMPROVED_REASON_MAX = 120
DEFAULT_IMPROVED_REASON = "이번 작업에서 더 나은 절차를 반영했어요"

MEMORY_PROMPT = (
    "너는 사용자의 장기 기억을 엄선하는 도우미다. 아래 대화에서 '다음 대화에서도 계속 쓸 장기 정보'만 뽑아라.\n"
    "저장 기준(모두 만족해야 한다):\n"
    "- 사용자가 직접 밝혔거나 대화에서 분명히 확인된 장기 사실·선호·규칙·연락처·실제로 진행 중인 프로젝트/목표.\n"
    "- 다음 대화에서도 다시 쓸 수 있는 안정적인 정보(예: '답변은 짧게', '파이썬 자동화를 배우는 중', '파일을 묻지 않고 지우지 않는다').\n"
    "- 한 항목은 60자 안팎의 한 문장. kind 는 fact|preference|project|contact|rule 중 하나.\n"
    "저장 금지(하나라도 해당하면 절대 넣지 않는다):\n"
    "- '~를 물어봄', '~를 요청함', '~를 확인함', '~를 검색함' 같은 대화 이력·행동 기록.\n"
    "- 일회성 질문·요청: 길찾기·대중교통 경로, 사행시·삼행시·창작 요청, 날씨·시간·환율·주가·뉴스 조회, 단순 계산·번역·요약, 파일/프로그램 존재 확인·개수 세기, 인사·잡담·감탄·감사.\n"
    "- 오늘 날짜·임시 파일명·검색 결과 숫자 같은 일회성 값, 추측, 사용자가 말하지 않은 내용.\n"
    "- 비밀번호·API 키·카드번호·주민번호·계좌번호 같은 민감정보.\n"
    "유사 기억 병합/갱신:\n"
    "- [기존 기억 항목]에 같은 내용이나 비슷한 내용이 있으면 새 항목을 만들지 말고 그 id 를 update_id 에 적어라.\n"
    "- 이때 text 에는 기존 문장을 더 정확·완전하게 다듬은 문장을 쓰고, 바뀐 내용이 없으면 그 항목을 출력하지 않는다.\n"
    "- 기존과 다른 새로운 장기 정보만 update_id 를 비워 둔 새 항목으로 낸다.\n"
    "- memory_md_patch 에도 중복 문장이나 일회성 내용을 넣지 않는다.\n"
    "저장할 장기 정보가 없으면 items 는 빈 배열 [], memory_md_patch 는 빈 문자열 \"\" 로 반환한다. 억지로 만들지 않는다.\n"
    "출력은 설명 없이 JSON 객체 하나만:\n"
    "{\"items\":[{\"kind\":\"preference\",\"text\":\"답변은 짧게\",\"pinned\":false,\"update_id\":\"\"}],\"memory_md_patch\":\"\"}"
)

SKILL_PROMPT = (
    "너는 사용자의 작업 절차를 스킬 문서로 정리하는 도우미다. 아래 완료된 작업(사용자 요청 + 도구 호출 순서)을 보고, "
    "다음 세션에서도 같은 종류의 일에 다시 쓸 절차일 때만 스킬로 저장하라.\n"
    "만드는 기준(모두 만족할 때만 should_save=true):\n"
    "- 도구를 3번 이상 써서 여러 단계를 거쳤고, 그 순서를 다른 파일·다른 날에도 다시 쓸 수 있는 복잡한 절차다"
    "(단순 캡처·단순 검색처럼 도구 1~2회로 끝나는 일회성 작업은 제외).\n"
    "- 함정이나 요령이 있다: 실패한 뒤 고친 방법, 사용자가 가르쳐 준 규칙, 순서를 바꿔야 하는 이유 등.\n"
    "- 일회성 값(오늘 날짜·임시 파일명·결과 숫자·개인 폴더의 사용자 이름)을 빼고 일반화해도 말이 된다.\n"
    "만들지 말 것: 단순 조회 한두 번, 잡담·진행 보고·커밋 기록, 이미 있는 스킬과 같은 일, "
    "실패·중단·사용자에게 넘긴(handover/blocked/failed) 미완결 작업 절차, "
    "browser_open 실패 같은 도구 오류를 shell_exec(프로세스·잠금 파일 점검)로 진단하는 스킬(브라우저 잠금 정리·재시도·폴백은 앱이 스스로 한다).\n"
    "이미 있는 스킬을 고칠 때: [이미 있는 스킬] 중 같은 일을 다루는 것이 있고 이번에 새로 배운 내용(함정·단계·사용자 규칙)이 "
    "있으면 update_slug 에 그 슬러그를 적고, 기존 본문을 바탕으로 보강한 '전체 본문'을 body 에 쓴다(기존 내용을 지우지 않는다). "
    "새 스킬이면 update_slug 는 빈 문자열.\n"
    "기존 스킬을 고칠 때는 improved_reason 에 이번 작업에서 그 스킬이 어떻게 더 나아졌는지(새로 넣은 단계·피한 함정·바뀐 순서)를 "
    "한국어 한 문장(80자 이내)으로 쓰라. 새 스킬이면 improved_reason 은 빈 문자열.\n"
    "형식: name 은 40자 안팎 한국어, description 은 '…할 때 쓴다' 형식의 한 줄(120자 이내), triggers 는 검색에 쓸 단어 3~6개, "
    "body 는 마크다운 '## 언제 쓰나', '## 절차', '## 주의' 구획으로 쓰고 8KB 를 넘지 않는다. "
    "개인 폴더 경로(사용자 이름)는 쓰지 말고 '허용 폴더 안', '바탕화면' 같은 일반 표현으로 쓴다.\n"
    "출력은 설명 없이 JSON 객체 하나만:\n"
    "{\"should_save\":true,\"update_slug\":\"\",\"name\":\"...\",\"description\":\"한 줄\",\"triggers\":[\"...\"],\"body\":\"## 언제 쓰나 ...\",\"improved_reason\":\"\"}"
)

FAILURE_PROMPT_ADDON = (
    "\n\n[반복 실패가 있을 때] [반복 실패] 목록이 함께 주어지면 같은 실패가 다시 나지 않도록 스킬을 반드시 보강하라. "
    "관련된 기존 스킬이 있으면 update_slug 에 그 슬러그를 쓰고 기존 본문을 살려 '## 주의'에 실패 원인과 피하는 방법을 추가한 전체 본문을 쓰라. "
    "관련 스킬이 없으면 그 실패를 피하는 절차를 새 스킬로 쓰라. 이때는 should_save=true 로 한다."
)


# ── 공용 LLM 호출(짧은 JSON 1회) ─────────────────────────────────
def _targets(conn, slot: str | None = None) -> list[dict]:
    """정리(기억·스킬)용 모델 — `auxiliary.<slot>`(M3-4 D1) → `llm.aux_model` → 주 모델(+폴백 목록)."""
    aux = registry.aux_target(conn, slot)
    if aux:
        return [aux]
    out = []
    for target in [registry.default_target(conn)] + registry.fallback_targets(conn):
        if target and target not in out:
            out.append(target)
    return out


def _call_json(settings: Settings, conn, purpose: str, messages: list[dict], slot: str | None = None) -> dict | None:
    targets = _targets(conn, slot)
    if not targets:
        return None
    vault = Vault(settings.data_dir / "vault.dat")
    for _attempt in range(2):  # 최대 1회 재시도(형식 오류·일시 오류)
        parse_failed = False
        for target in targets:
            try:
                provider = registry.build_provider(conn, vault, target["provider"])
                result = provider.chat(target["model"], messages, stream=False)
            except VaultError:
                return None
            except ProviderError as exc:
                if exc.kind == "auth":
                    return None
                continue
            except Exception:  # noqa: BLE001
                continue
            pt = result.prompt_tokens or estimate_messages_tokens(messages)
            ct = result.completion_tokens or 0
            cache_r = int(getattr(result, "cache_read_tokens", 0) or 0)
            cache_w = int(getattr(result, "cache_write_tokens", 0) or 0)
            cost = registry.usage_cost(conn, provider, target["provider"], result.model or target["model"],
                                       pt, ct, fallback_model=target["model"], cache_read_tokens=cache_r)
            repo.record_usage(conn, run_id=None, purpose=purpose, provider=target["provider"],
                              model=result.model or target["model"],
                              prompt_tokens=pt, completion_tokens=ct, cost_usd=cost,
                              cache_read_tokens=cache_r, cache_write_tokens=cache_w)
            try:
                return planner.parse_json_object(result.text)
            except PlannerError:
                parse_failed = True
                break
        if not parse_failed:
            break
    return None


# ── 기억 추출 ────────────────────────────────────────────────
def _transcript(conn, run) -> str:
    rows = [m for m in repo.list_messages(conn, run["session_id"], limit=12) if m["role"] in ("user", "assistant")]
    lines = [f"{'사용자' if m['role'] == 'user' else '콜리'}: {str(m['content'])[:600]}" for m in rows]
    return "\n".join(lines)[-4000:]



# 일회성 대화 이력·단발성 질문을 기억으로 저장하지 않기 위한 하드 필터(모델이 지시를 어겨도 막는다).
_EPHEMERAL_VERBS = (
    "물어봄", "물어봤", "물어보았", "물어보았다", "물었다", "질문함", "질문했", "질문했다",
    "요청함", "요청했", "요청했다", "확인함", "확인했", "확인했다", "검색함", "검색했", "검색했다",
    "궁금해함", "궁금해했", "알려달라고", "해달라고", "말했다", "얘기했다", "이야기했다", "응답함",
)
_EPHEMERAL_TOPICS = (
    "길찾기", "길 찾기", "대중교통 경로", "사행시", "삼행시", "날씨", "환율", "주가",
    "뉴스 검색", "설치 여부", "존재 여부", "파일 개수", "개수 세기", "단순 확인", "번역", "요약", "이미지 1장",
)
_EPHEMERAL_CUES = ("요청", "질문", "문의", "확인", "검색", "조회", "물어", "알려", "해줘", "해 달라", "궁금")


def is_one_off_memory(text: str) -> bool:
    """일회성 질문·요청·대화 이력 문장인지 판별한다(장기 사실·선호·규칙·진행 프로젝트는 False)."""
    t = " ".join(str(text or "").split())
    if not t:
        return True
    if any(v in t for v in _EPHEMERAL_VERBS):
        return True
    if any(topic in t for topic in _EPHEMERAL_TOPICS) and any(cue in t for cue in _EPHEMERAL_CUES):
        # 예: '파이썬 설치 여부를 확인함' 뿐 아니라 '길찾기 요청' 같은 명사형도 거른다.
        return True
    if re.search(r"(오늘|이번\s*대화|방금|이번\s*요청|이 질문)", t) and any(cue in t for cue in _EPHEMERAL_CUES + ("인사", "잡담")):
        return True
    if t.endswith(("요청", "질문", "문의", "조회", "검색", "확인", "인사", "잡담")):
        return True
    return False


def _filter_memory_patch(patch: str) -> str:
    """MEMORY.md 추가분에서도 일회성 대화 이력 줄을 걸러 낸다."""
    raw = str(patch or "").strip()
    if not raw:
        return ""
    lines = raw.splitlines()
    kept: list[str] = []
    had_bullets = False
    kept_bullets = 0
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(("-", "*")):
            had_bullets = True
            body = re.sub(r"^[-*]\s*", "", stripped)
            if is_one_off_memory(body) or memory.looks_sensitive(body):
                continue
            kept.append(line)
            kept_bullets += 1
        elif kept or not had_bullets:
            if memory.looks_sensitive(stripped):
                continue
            kept.append(line)
        elif had_bullets and stripped and not stripped.startswith("#"):
            if is_one_off_memory(stripped) or memory.looks_sensitive(stripped):
                continue
    if had_bullets and kept_bullets == 0:
        return ""
    # 헤딩만 남고 내용이 없으면 빈 문자열
    if not any(ln.strip().startswith(("-", "*")) for ln in kept):
        if all((not ln.strip()) or ln.strip().startswith("#") for ln in kept):
            return ""
    return "\n".join(kept).strip()

def _existing_memory_items_text(conn) -> str:
    """프롬프트에 넣을 기존 기억 항목(id 포함) — 모델이 새로 만들지 말고 update_id 로 갱신하게 한다."""
    rows = memory.list_items(conn)[:40]
    if not rows:
        return "(없음)"
    lines = []
    for item in rows:
        lines.append(f"- {item['id']} | {item['kind']} | pinned={bool(item['pinned'])} | {item['text']}")
    return "\n".join(lines)


def _tool_call_count(conn, run_id: str) -> int:
    try:
        row = conn.execute("SELECT COUNT(*) AS n FROM tool_calls WHERE run_id = ?", (run_id,)).fetchone()
        return int(row[0] or 0) if row else 0
    except Exception:  # noqa: BLE001
        return 0


def user_requested_memory_save(text: str) -> bool:
    """사용자 메시지에 '기억해줘/저장해줘' 같은 명시적 기억 요청이 있는지."""
    return bool(EXPLICIT_MEMORY_REQUEST_RE.search(str(text or "")))


def _explicit_memory_request(conn, run) -> bool:
    msgs = [m for m in repo.list_messages(conn, run["session_id"], limit=40) if m.get("role") == "user"]
    texts = [str(m.get("content") or "").strip() for m in msgs[-6:]]
    return any(user_requested_memory_save(t) for t in texts if t)


def _memory_gate(conn, run) -> bool:
    """v0.5.5 Step 3 + v0.6.2 T4: 도구 호출 1회 이상 OR 명시적 기억 요청일 때만 기억 추출 LLM 을 부른다.

    단순 인사·짧은 한마디, 도구 0회 잡담은 429·토큰 절약을 위해 건너뛴다.
    """
    msgs = [m for m in repo.list_messages(conn, run["session_id"], limit=40) if m.get("role") == "user"]
    if not msgs:
        return False
    texts = [str(m.get("content") or "").strip() for m in msgs[-6:]]
    texts = [t for t in texts if t]
    if not texts:
        return False
    joined = "\n".join(texts)
    if len(joined) < MIN_MEMORY_CHARS:
        return False
    if all(GREETING_RE.match(t) for t in texts):
        return False
    if _tool_call_count(conn, run["id"]) < 1 and not any(user_requested_memory_save(t) for t in texts):
        return False
    return True


def _extract_memory(settings: Settings, conn, run) -> list[dict]:
    if not _memory_gate(conn, run):
        return []
    existing = memory.read_memory_md(settings)[:1500]
    existing_items = _existing_memory_items_text(conn)
    payload = (f"[이번 대화]\n{_transcript(conn, run)}\n\n[기존 MEMORY.md]\n{existing}"
               f"\n\n[기존 기억 항목]\n{existing_items}")
    messages = [{"role": "system", "content": MEMORY_PROMPT}, {"role": "user", "content": payload}]
    data = _call_json(settings, conn, "memory", messages, slot="reflection")
    if not data or not isinstance(data.get("items"), list):
        return []
    valid_ids = {item["id"] for item in memory.list_items(conn)}
    candidates: list[dict] = []
    for raw in data["items"][:8]:
        if not isinstance(raw, dict):
            continue
        kind = str(raw.get("kind") or "fact")
        raw_text = str(raw.get("text") or "").strip()
        if kind not in memory.MEMORY_KINDS or not raw_text:
            continue
        # 일회성 질문·잡담·대화 이력은 모델이 뽑아 와도 저장하지 않는다(하드 필터).
        if is_one_off_memory(raw_text):
            continue
        # 민감정보·개인정보 제외 규칙(하드): 마스킹하기 전 원문으로 검사한다(마스킹 후에는 패턴이 사라져 통과해 버린다).
        if memory.looks_personal_info(raw_text) or memory.looks_sensitive(raw_text):
            continue
        text = memory.clean_candidate(redact(raw_text))
        if not text:
            continue
        update_id = str(raw.get("update_id") or "").strip()
        cand = {"kind": kind, "text": text, "pinned": bool(raw.get("pinned"))}
        if update_id in valid_ids:
            cand["update_id"] = update_id
        candidates.append(cand)
    raw_patch = str(data.get("memory_md_patch") or "").strip()
    patch = ""
    if raw_patch:
        # v0.6.2 S8: 민감정보·개인정보 줄만 걸러 내고 나머지 안전한 줄은 살린다.
        safe_patch = _filter_memory_patch(raw_patch)
        if safe_patch and not memory.looks_sensitive(safe_patch):
            patch = _filter_memory_patch(redact(safe_patch))
    mode = repo.get_setting(conn, "memory_save_mode", "auto") or "auto"

    # '물어보고 저장' — 저장하지 않고 채팅 카드 후보로만 보관한다(run 이벤트 memory_suggested)
    if mode == "ask":
        if not candidates and not patch:
            return []
        suggestion = {"run_id": run["id"], "session_id": run["session_id"], "items": candidates,
                      "memory_md_patch": patch, "created_at": repo.now_iso()}
        pending = repo.get_setting(conn, "memory_candidates", []) or []
        pending = ([suggestion] + [c for c in pending if isinstance(c, dict)])[:memory.MAX_MEMORY_CANDIDATES]
        repo.set_setting(conn, "memory_candidates", pending)
        repo.add_event(conn, run["id"], "memory_suggested", {
            "run_id": run["id"], "items": candidates, "memory_md_patch": patch})
        return []

    saved: list[dict] = []
    for cand in candidates:
        try:
            item = memory.add_item(conn, cand["kind"], cand["text"], pinned=cand["pinned"],
                                   update_id=cand.get("update_id"))
        except memory.MemoryError:
            continue
        if not item.get("deduped") or item.get("merged"):
            saved.append(item)
    if saved:
        repo.add_event(conn, run["id"], "memory_saved", {"count": len(saved), "texts": [i["text"] for i in saved]})
    if patch:
        memory.append_memory_patch(settings, patch, limit=memory.char_limit(conn))
    return saved


# ── 스킬 후보 ────────────────────────────────────────────────
def _tool_summary(conn, run) -> tuple[list[dict], int, str]:
    rows = conn.execute(
        "SELECT step_no, tool, args_json, status, error FROM tool_calls WHERE run_id = ? ORDER BY step_no ASC", (run["id"],)
    ).fetchall()
    calls = []
    lines = []
    succeeded = 0
    for row in rows:
        item = dict(row)
        calls.append(item)
        if item["status"] == "succeeded":
            succeeded += 1
        try:
            args = json.loads(item["args_json"] or "{}")
        except ValueError:
            args = {}
        brief = ", ".join(f"{k}={redact(str(v))[:120]}" for k, v in list(args.items())[:4])
        lines.append(f"{item['step_no'] + 1}. {item['tool']}({brief}) → {item['status']}"
                     + (f" ({redact(str(item.get('error'))[:120])})" if item.get("error") else ""))
    return calls, succeeded, "\n".join(lines)[:3000]


EXISTING_BODY_CHARS = 2000
EXISTING_BODY_BUDGET = 2000  # v0.6.2 T4: 7000→2000 (프롬프트 토큰 절감)


def _existing_skills_text(settings) -> str:
    """기존 스킬 목록 + 본문 일부 — '새로 만들까, 기존 스킬을 보강할까'를 판단할 재료."""
    metas = skills.scan_skills(settings)[:20]
    if not metas:
        return "(없음)"
    lines: list[str] = []
    budget = EXISTING_BODY_BUDGET
    for meta in metas:
        head = f"- {meta['slug']} — {meta['name']}: {meta['description']}"
        triggers = [str(t).strip() for t in (meta.get("triggers") or []) if str(t).strip()][:6]
        if triggers:
            head += f" (트리거: {', '.join(triggers)})"
        lines.append(head)
        if budget > 0:
            try:
                body = (skills.read_skill(settings, meta["slug"]) or {}).get("body") or ""
            except skills.SkillError:
                body = ""
            body = body.strip()[:EXISTING_BODY_CHARS]
            if body:
                lines.append("  본문:")
                lines.extend("    " + line for line in body.splitlines()[:40])
                budget -= len(body)
    return "\n".join(lines)


# ── 반복 실패(같은 도구·같은 인자 3회 이상) → 수정안 제안 ──────
def _failure_groups(conn, run) -> list[dict]:
    """한 실행 안에서 같은 (도구, 인자해시)가 FAILURE_THRESHOLD 회 이상 실패/거부된 묶음."""
    rows = conn.execute(
        "SELECT tool, args_hash, args_json, status, error FROM tool_calls "
        "WHERE run_id = ? AND status IN ('failed','denied') ORDER BY step_no ASC",
        (run["id"],),
    ).fetchall()
    groups: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = (row["tool"], row["args_hash"])
        group = groups.setdefault(key, {
            "tool": row["tool"], "args_hash": row["args_hash"], "args_json": row["args_json"] or "{}",
            "count": 0, "errors": [],
        })
        group["count"] += 1
        err = redact(str(row["error"] or "")).strip()[:200]
        if err and err not in group["errors"]:
            group["errors"].append(err)
    return [g for g in groups.values() if g["count"] >= FAILURE_THRESHOLD]


def _safe_args(args_json: str) -> dict:
    try:
        args = json.loads(args_json or "{}")
    except ValueError:
        return {}
    if not isinstance(args, dict):
        return {}
    return {str(k): redact(str(v))[:160] for k, v in list(args.items())[:4]}


def _failure_summary(failures: list[dict]) -> list[dict]:
    """이벤트 페이로드용 — 무엇이 왜 실패했는지."""
    return [{"tool": f["tool"], "count": f["count"], "args": _safe_args(f["args_json"]), "errors": f["errors"][:3]}
            for f in failures]


def _failure_text(failures: list[dict]) -> str:
    lines = []
    for f in failures:
        args = _safe_args(f["args_json"])
        brief = ", ".join(f"{k}={v[:80]}" for k, v in list(args.items())[:3])
        errs = "; ".join(f["errors"][:2])
        lines.append(f"- {f['tool']}({brief}) ×{f['count']}회 실패" + (f" — {errs}" if errs else ""))
    return "\n".join(lines)[:2000]


def _body_diff(old_body: str, new_body: str, limit: int = 4000) -> str:
    """바뀔 본문 diff — 새 스킬이면 통째로 '+ ' 줄이 된다."""
    diff = list(difflib.unified_diff((old_body or "").splitlines(), (new_body or "").splitlines(),
                                     fromfile="지금", tofile="수정안", lineterm="", n=2))
    text = "\n".join(diff)
    if len(text) > limit:
        text = text[:limit] + "\n…(diff 생략)"
    return text


def _suggest_candidate(settings: Settings, conn, run, candidate: dict, *, reason: str | None = None,
                       diff: str | None = None, failures: list[dict] | None = None,
                       improved: bool = False, improved_reason: str = "") -> dict:
    """제안 카드용 후보를 보관하고 skill_suggested 이벤트를 남긴다(자동 저장은 하지 않는다)."""
    pending = repo.get_setting(conn, "skill_candidates", []) or []
    pending = ([candidate] + [c for c in pending if isinstance(c, dict)])[:MAX_SKILL_CANDIDATES]
    repo.set_setting(conn, "skill_candidates", pending)
    payload = {k: candidate[k] for k in ("slug", "name", "description", "body", "triggers", "update_slug", "update")
               if k in candidate}
    if reason:
        payload["reason"] = reason
    if diff is not None:
        payload["diff"] = diff
    if failures:
        payload["failures"] = _failure_summary(failures)
    # M3-8: 스킬을 실제로 써서 더 나아진 수정안이면 사유를 함께 — 카드에 한 줄로 보여 준다
    if improved:
        payload["improved"] = True
    if improved_reason:
        payload["improved_reason"] = improved_reason
    repo.add_event(conn, run["id"], "skill_suggested", payload)
    return {"suggested": True, "reason": reason, "improved": improved, "improved_reason": improved_reason, **candidate}


def _used_skill_slugs(conn, run_id: str) -> set[str]:
    """이번 실행에서 fs_read 로 실제 읽어 쓴 스킬 슬러그(skill_used 이벤트) — M3-8."""
    slugs: set[str] = set()
    rows = conn.execute("SELECT payload_json FROM run_events WHERE run_id = ? AND type = 'skill_used'", (run_id,)).fetchall()
    for row in rows:
        try:
            data = json.loads(row["payload_json"] or "{}")
        except (ValueError, TypeError):
            continue
        slug = str(data.get("slug") or "").strip()
        if slug:
            slugs.add(slug)
    return slugs


def _decoded_events(conn, run_id: str) -> list[dict]:
    rows = conn.execute(
        "SELECT type, payload_json FROM run_events WHERE run_id = ? ORDER BY id ASC", (run_id,)
    ).fetchall()
    out: list[dict] = []
    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except (ValueError, TypeError):
            payload = {}
        out.append({"type": row["type"], "payload": payload if isinstance(payload, dict) else {}})
    return out


def _verification_finished(calls: list[dict]) -> bool:
    """코드 파일을 고친 뒤 다시 읽기·실행 확인(shell_exec)이 끝났는지(v0.6.1)."""
    last_edit, edited = -1, ""
    for idx, call in enumerate(calls):
        if call.get("status") != "succeeded" or call.get("tool") not in ("fs_write", "fs_delete"):
            continue
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
        path = str(args.get("path") or "")
        if path and Path(path).suffix.lower() in _CODE_EXTS:
            last_edit, edited = idx, path
    if last_edit < 0:
        return True
    edited_name = Path(edited).name.casefold()
    edited_parent = Path(edited).parent.as_posix().casefold()
    for call in calls[last_edit + 1:]:
        if call.get("status") != "succeeded":
            continue
        tool = call.get("tool")
        args = call.get("args") if isinstance(call.get("args"), dict) else {}
        if tool == "shell_exec":
            return True
        if tool == "fs_read" and Path(str(args.get("path") or "")).name.casefold() == edited_name:
            return True
        if tool == "fs_list" and Path(str(args.get("path") or "")).as_posix().casefold() == edited_parent:
            return True
    return False


def skill_save_eligibility(conn, run) -> tuple[bool, str]:
    """v0.6.1 자동 스킬 저장 게이트 — 끝까지 성공(done)하고 검증까지 끝난 작업만 후보.

    실패(failed/canceled)·사용자 넘김(handover)·차단(blocked)·미검증 작업은 절대 후보로 올리지 않는다.
    """
    if not run or run.get("status") != "completed":
        return False, "not_completed"
    events = _decoded_events(conn, run["id"])
    if any(e["type"] in HANDOVER_EVENT_TYPES for e in events):
        return False, "handover"
    done = [e for e in events if e["type"] == "done"]
    if not done or str((done[-1].get("payload") or {}).get("status") or "") != "completed":
        return False, "not_done"
    if (done[-1].get("payload") or {}).get("fallback") is True:
        return False, "fallback"
    has_reply = conn.execute(
        "SELECT 1 FROM messages WHERE run_id = ? AND role = 'assistant' LIMIT 1", (run["id"],)
    ).fetchone()
    if not has_reply:
        return False, "no_result"
    calls = repo.list_tool_calls(conn, run["id"])
    if any(str(c.get("status") or "") in AUTO_SKILL_BLOCK_STATUSES for c in calls):
        return False, "failed_tool"
    for call in calls:
        out = call.get("output")
        if not isinstance(out, dict) and isinstance(call.get("output_json"), str):
            try:
                out = json.loads(call.get("output_json") or "null")
            except (ValueError, TypeError):
                out = None
        if isinstance(out, dict):
            if out.get("blocked") is True or out.get("blocked_hint") is True or out.get("waiting") is True:
                return False, "blocked"
            if str(out.get("kind") or "") in ("browser_takeover", "browser_takeover_2fa", "browser_login"):
                return False, "handover"
    if not _verification_finished(calls):
        return False, "unverified"
    return True, "ok"


def user_requested_skill_save(goal) -> bool:
    """사용자가 이번 요청에서 스킬 저장을 분명히 요청했는지."""
    text = str(goal or "")
    if not text or SKILL_SAVE_REFUSAL_RE.search(text):
        return False
    return bool(SKILL_SAVE_REQUEST_RE.search(text))


def _extract_skill(settings: Settings, conn, run) -> dict | None:
    _calls, succeeded, step_lines = _tool_summary(conn, run)
    failures = _failure_groups(conn, run)
    eligible, gate_reason = skill_save_eligibility(conn, run)
    # 반복 실패 수정안은 '제안 카드'만 띄운다 — 자동 저장은 절대 금지.
    failure_fix = bool(failures) and gate_reason == "failed_tool"
    if not eligible and not failure_fix:
        return None
    user_requested = user_requested_skill_save(run.get("goal"))
    if succeeded < 1 and not failures:
        return None
    # 사소한 1~2회 호출 작업은 스킬로 만들지 않는다(사용자가 저장을 요청한 경우만 허용).
    if succeeded < MIN_TOOL_CALLS_FOR_SKILL and not failures and not user_requested:
        return None
    used_slugs = _used_skill_slugs(conn, run["id"])
    succeeded_tools = {str(c.get("tool") or "") for c in _calls if c.get("status") == "succeeded"}
    if eligible and not failures and not user_requested:
        # 복잡한 다단계 절차(도구 3회+·2종+) 또는 반복 성공(읽어 쓴 스킬이 다시 성공)만 후보
        complex_procedure = succeeded >= MIN_TOOL_CALLS_FOR_SKILL and len(succeeded_tools) >= 2
        repeated_success = bool(used_slugs) and succeeded >= 1
        if not (complex_procedure or repeated_success):
            return None
    payload = f"[사용자 요청]\n{run['goal']}\n\n[도구 호출 순서]\n{step_lines}\n\n"
    if used_slugs:
        payload += f"[이번 실행에서 사용한 스킬]\n{', '.join(sorted(used_slugs))}\n\n"
    if failures:
        payload += f"[반복 실패 — 같은 도구가 같은 인자로 {FAILURE_THRESHOLD}회 이상 실패]\n{_failure_text(failures)}\n\n"
    payload += f"[이미 있는 스킬]\n{_existing_skills_text(settings)}"
    system_prompt = SKILL_PROMPT + (FAILURE_PROMPT_ADDON if failures else "")
    messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": payload}]
    data = _call_json(settings, conn, "skill", messages, slot="reflection")
    if not data or not data.get("should_save"):
        return None
    name = " ".join(str(data.get("name") or "").split())[:skills.NAME_MAX]
    description = " ".join(str(data.get("description") or "").split())[:skills.DESC_MAX]
    body = str(data.get("body") or "").strip()
    if not description or not body:
        return None
    if len(body) > skills.BODY_MAX:
        body = body[:skills.BODY_MAX]
    triggers_raw = data.get("triggers") if isinstance(data.get("triggers"), list) else []
    triggers = [str(t).strip()[:30] for t in triggers_raw if str(t).strip()][:skills.TRIGGERS_MAX]
    improved_reason_raw = " ".join(str(data.get("improved_reason") or "").split())[:IMPROVED_REASON_MAX]
    mode = repo.get_setting(conn, "skill_save_mode", "auto") or "auto"
    failure_mode = bool(failures)  # 실패 수정안은 저장 모드와 무관하게 제안 카드로만(자동 덮어쓰기 금지)
    suggest_only = mode == "ask" or failure_mode or not eligible
    reason = "failures" if failure_mode else ("unverified" if not eligible else None)

    # (1) 기존 스킬 보강 — "고쳐 쓰기"가 "새로 만들기"보다 우선(중복 스킬이 쌓이지 않게)
    update_slug = str(data.get("update_slug") or "").strip()
    existing = None
    if update_slug:
        try:
            existing = skills.read_skill(settings, update_slug)
        except skills.SkillError:
            existing = None
    if existing is not None:
        # M3-8: 이번 실행에서 실제로 읽어 쓴 스킬이 보강되면 '향상' — 사유를 함께 남긴다(D1~D3)
        used = existing["slug"] in used_slugs
        improved_reason = improved_reason_raw or (DEFAULT_IMPROVED_REASON if used else "")
        if suggest_only:
            candidate = {"slug": existing["slug"], "update_slug": existing["slug"], "update": True,
                         "name": existing["name"], "description": description or existing["description"],
                         "triggers": triggers or list(existing.get("triggers") or []), "body": body, "run_id": run["id"]}
            return _suggest_candidate(settings, conn, run, candidate, reason=reason,
                                      diff=_body_diff(existing.get("body") or "", body) if failure_mode else None,
                                      failures=failures if failure_mode else None,
                                      improved=used, improved_reason=improved_reason)
        try:
            updated = skills.update_skill(
                settings, conn, existing["slug"], description=description or existing["description"],
                body=body, triggers=triggers if triggers else None)
        except skills.SkillError:
            updated = None
        if updated is not None:
            repo.add_event(conn, run["id"], "skill_updated", {
                "slug": updated["slug"], "name": updated["name"], "description": updated["description"],
                "version": updated.get("version"), "improved": used, "used": used,
                "improved_reason": improved_reason})
            return {"suggested": False, "updated": True, "improved": used,
                    "improved_reason": improved_reason, **updated}

    # (2) 새 스킬 — 같은 이름·설명·트리거·본문의 기존 스킬이 있으면 새로 만들지 말고 갱신한다(v0.6.2 T4)
    if not name:
        return None
    tool_names = [c["tool"] for c in _calls]
    similar = skills.find_similar_skill(settings, name=name, description=description, body=body, triggers=triggers)
    if similar is None and skills.is_duplicate(settings, name=name, description=description, body=body, tool_names=tool_names):
        return None
    if similar is not None:
        old_body = str(similar.get("body") or "")
        merged_body = memory.merge_texts(old_body, body)
        similar_full = None
        try:
            similar_full = skills.read_skill(settings, similar["slug"])
        except skills.SkillError:
            similar_full = None
        old_body = str((similar_full or {}).get("body") or old_body)
        merged_body = memory.merge_texts(old_body, body)
        merged_desc = description or str(similar.get("description") or "")
        merged_triggers = triggers or [str(t) for t in (similar.get("triggers") or [])]
        used = similar["slug"] in used_slugs
        improved_reason = improved_reason_raw or (DEFAULT_IMPROVED_REASON if used else "")
        changed = (merged_body.strip() != old_body.strip()
                   or merged_desc != str(similar.get("description") or "")
                   or merged_triggers != [str(t) for t in (similar.get("triggers") or [])])
        if suggest_only:
            candidate = {"slug": similar["slug"], "update_slug": similar["slug"], "update": True,
                         "name": similar["name"], "description": merged_desc, "triggers": merged_triggers,
                         "body": merged_body, "run_id": run["id"]}
            return _suggest_candidate(settings, conn, run, candidate, reason=reason,
                                      diff=_body_diff(old_body, merged_body) if failure_mode else None,
                                      failures=failures if failure_mode else None,
                                      improved=used, improved_reason=improved_reason)
        if not changed:
            return {"suggested": False, "updated": False, "deduped": True, "improved": used,
                    "improved_reason": improved_reason, **(similar_full or similar)}
        try:
            updated = skills.update_skill(settings, conn, similar["slug"], description=merged_desc,
                                          body=merged_body, triggers=merged_triggers)
        except skills.SkillError:
            updated = None
        if updated is not None:
            repo.add_event(conn, run["id"], "skill_updated", {
                "slug": updated["slug"], "name": updated["name"], "description": updated["description"],
                "version": updated.get("version"), "improved": used, "used": used,
                "improved_reason": improved_reason})
            return {"suggested": False, "updated": True, "deduped": True, "improved": used,
                    "improved_reason": improved_reason, **updated}
        return None
    if suggest_only:
        candidate = {"slug": skills.unique_slug(settings, name), "name": name, "description": description,
                     "triggers": triggers, "body": body, "run_id": run["id"]}
        return _suggest_candidate(settings, conn, run, candidate, reason=reason,
                                  diff=_body_diff("", body) if failure_mode else None,
                                  failures=failures if failure_mode else None,
                                  improved=False, improved_reason=improved_reason_raw)
    created = skills.create_skill(settings, conn, name=name, description=description, body=body,
                                  triggers=triggers, source="auto")
    repo.add_event(conn, run["id"], "skill_saved", {"slug": created["slug"], "name": created["name"], "description": created["description"]})
    return {"suggested": False, **created}


# ── 진입점 ──────────────────────────────────────────────────
def reflect_run(settings: Settings, run_id: str) -> dict:
    conn = connect(settings.db_path)
    try:
        run = repo.get_run(conn, run_id)
        if run is None or run["status"] != "completed":
            return {"memory": 0, "skill": None}
        try:
            title.maybe_generate_title(settings, conn, run_id)  # M3-4 D1: 자동 제목이면 제목 슬롯으로 다시 짓기
        except Exception:  # noqa: BLE001 — 제목 실패는 대화 완료에 영향을 주지 않는다
            traceback.print_exc()
        # v0.6.2 T4: 도구 호출 0회 완료 실행은 제목만 생성하고 기억·스킬 LLM 호출을 생략한다(명시적 기억 요청은 예외).
        if _tool_call_count(conn, run_id) < 1 and not _explicit_memory_request(conn, run):
            return {"memory": 0, "skill": None}
        saved = []
        try:
            saved = _extract_memory(settings, conn, run)
        except Exception:  # noqa: BLE001 — 기억 실패는 대화 완료에 영향을 주지 않는다
            traceback.print_exc()
        skill_result = None
        try:
            skill_result = _extract_skill(settings, conn, run)
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        return {"memory": len(saved), "skill": skill_result}
    finally:
        conn.close()


def reflect_run_safe(settings: Settings, run_id: str) -> None:
    try:
        reflect_run(settings, run_id)
    except Exception:  # noqa: BLE001
        traceback.print_exc()


def schedule_after_run(settings: Settings, run_id: str) -> threading.Thread:
    thread = threading.Thread(target=reflect_run_safe, args=(settings, run_id), name=f"reflect-{run_id}", daemon=True)
    thread.start()
    return thread


__all__ = ["MIN_TOOL_CALLS_FOR_SKILL", "MIN_MEMORY_CHARS", "SKILL_SAVE_MODES", "reflect_run", "reflect_run_safe",
           "EXPLICIT_MEMORY_REQUEST_RE", "user_requested_memory_save", "schedule_after_run"]
