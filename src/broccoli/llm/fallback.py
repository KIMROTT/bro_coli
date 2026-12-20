"""동일 키 내 모델 자동 폴백 체인 (v0.5.0).

- 메인 호출이 rate_limit(429)·transient(503 등)로 실패하면 에러로 끝내지 않고 다음 후보로 넘어간다.
- 후보 순서(확정 D2): 1순위 → 사용자의 명시 폴백(llm.fallback_models) → 같은 공급자의 더 가벼운 모델 자동 체인.
- 자동 체인은 **같은 공급자**에서 금고에 키가 등록돼 있는 경우에만 만든다. 다른 공급자로는 절대 넘어가지 않는다.
- 명시 폴백도 그 공급자의 키가 금고에 실제로 있을 때만 시도한다(키 없는 후보는 조용히 건너뛴다).
"""

from __future__ import annotations

import re
import sqlite3

from ..db import repo
from . import registry

MAX_CHAIN_FALLBACKS = 3       # 메인 제외 폴백 후보 상한(명시 + 자동 합산)
MAX_AUTO_PER_PROVIDER = 2
FALLBACK_KINDS = ("rate_limit", "transient")

_LITE_TAGS = ("lite", "mini", "nano", "haiku", "small")
_LIGHT_TAGS = ("flash",) + _LITE_TAGS
_HEAVY_TAGS = ("pro", "opus", "ultra", "max", "large", "70b", "72b", "405b")
_RETIRED = ("retired", "deprecated", "inactive")
_UNSTABLE = ("preview", "exp", "experimental")   # 자동 폴백 후보로는 쓰지 않는다(이름이 바뀌거나 사라질 수 있음)


def is_fallback_kind(kind: str | None) -> bool:
    """이 오류 종류면 다음 모델로 자동 전환한다(auth·permanent·policy 는 제외)."""
    return kind in FALLBACK_KINDS


def _base_model(model: str) -> str:
    """'회사/모델' 형식이면 모델 부분만 소문자로."""
    text = str(model or "").strip().lower()
    return text.rsplit("/", 1)[-1] if "/" in text else text


def _tokens(model: str) -> list[str]:
    return [t for t in re.split(r"[-_./:\s]+", _base_model(model)) if t]


def family(model: str) -> str:
    """모델 계열(이름 첫 토큰). 자동 체인은 같은 계열 안에서만 내려간다."""
    toks = _tokens(model)
    if not toks:
        return ""
    first = toks[0]
    return first if re.search(r"[a-z]", first) else ""


def _version(model: str) -> tuple[int, ...]:
    return tuple(int(x) for x in re.findall(r"\d+", _base_model(model))[:3])


def model_tier(model: str) -> int:
    """가벼움 등급 — 0(가장 가벼움) … 3(가장 무거움). 표시가 없으면 2(중간)."""
    toks = _tokens(model)
    if any(t in _LITE_TAGS for t in toks) or any(re.fullmatch(r"\d+b", t) for t in toks):
        return 0
    if any(t in _LIGHT_TAGS for t in toks):
        return 1
    if any(t in _HEAVY_TAGS for t in toks) or any(re.fullmatch(r"o\d+", t) for t in toks):
        return 3
    return 2


def _cached_model_ids(conn: sqlite3.Connection, provider_id: str) -> list[str]:
    cache = repo.get_setting(conn, registry.cache_ref(provider_id))
    items = cache.get("models") if isinstance(cache, dict) else None
    out: list[str] = []
    if not isinstance(items, list):
        return out
    # v0.6.0: 비채팅 모델(이미지·음성·임베딩 등) 제거 + `models/` 접두사 정규화
    for item in registry.filter_chat_models(provider_id, items):
        mid, extra = registry._model_item_parts(item)
        if not mid:
            continue
        if set(_tokens(mid)) & set(_UNSTABLE):
            continue
        if mid not in out:
            out.append(mid)
    return out


def auto_ladder(conn: sqlite3.Connection, provider_id: str, primary_model: str,
                models: list[str] | None = None) -> list[str]:
    """같은 공급자·같은 계열의 '더 가벼운' 모델을 가까운 등급부터 최대 2개."""
    primary = str(primary_model or "").strip()
    if not primary:
        return []
    cand_ids = list(models) if models is not None else _cached_model_ids(conn, provider_id)
    # v0.6.0: 명시 목록이 와도 비채팅 모델(예: nano-banana-3)은 절대 후보로 쓰지 않는다
    cand_ids = registry.filter_chat_models(provider_id, cand_ids)
    p_tier = model_tier(primary)
    p_family = family(primary)
    seen = {primary.lower()}
    cands: list[tuple[int, tuple[int, ...], str]] = []
    for mid in cand_ids:
        mid = registry.normalize_model_id(str(mid or "").strip())
        low = mid.lower()
        if not low or low in seen:
            continue
        if p_family and family(mid) != p_family:
            continue
        if set(_tokens(mid)) & set(_UNSTABLE):
            continue
        tier = model_tier(mid)
        if tier >= p_tier:
            continue  # 더 가벼운 모델만 내려간다
        seen.add(low)
        cands.append((tier, _version(mid), mid))
    # 가까운 등급(내림차순) → 최신 버전 → 짧은 이름
    cands.sort(key=lambda c: (-c[0], tuple(-v for v in c[1]), len(_base_model(c[2])), c[2]))
    return [c[2] for c in cands[:MAX_AUTO_PER_PROVIDER]]


def target_registered(conn: sqlite3.Connection | None, vault, target: dict | None) -> bool:
    """명시 폴백 후보를 시도해도 되는가 — 키가 필요한 공급자는 금고에 키가 있을 때만."""
    if not isinstance(target, dict):
        return False
    pid = str(target.get("provider") or "")
    if not str(target.get("model") or "").strip():
        return False
    d = registry.PROVIDERS.get(pid)
    if d is None:
        return False
    if not d.needs_key:
        return True  # 로컬·직접 입력(키 개념 없음)은 사용자가 명시한 경우 그대로 허용
    if vault is None:
        return False
    try:
        return bool(vault.has(registry.key_ref(pid)))
    except Exception:  # noqa: BLE001
        return False


def auto_provider_usable(conn: sqlite3.Connection | None, vault, provider_id: str) -> bool:
    """자동 체인을 만들 수 있는 공급자인가 — 키가 필요한 공급자 + 금고에 키 등록됨."""
    d = registry.PROVIDERS.get(provider_id)
    if d is None or not d.needs_key:
        return False
    if vault is None:
        return False
    try:
        return bool(vault.has(registry.key_ref(provider_id)))
    except Exception:  # noqa: BLE001
        return False


def auto_fallback_enabled(conn: sqlite3.Connection) -> bool:
    value = repo.get_setting(conn, "llm.auto_fallback", True)
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() not in ("0", "false", "off", "no", "")
    return bool(value)


def auto_order(conn: sqlite3.Connection) -> dict[str, list[str]]:
    """개발자 모드에서 정한 공급자별 자동 체인 순서 `llm.auto_fallback_order`."""
    raw = repo.get_setting(conn, "llm.auto_fallback_order", None)
    out: dict[str, list[str]] = {}
    if not isinstance(raw, dict):
        return out
    for pid, items in raw.items():
        if pid not in registry.PROVIDERS or not isinstance(items, list):
            continue
        clean = [str(m).strip() for m in items if str(m or "").strip()]
        if clean:
            out[str(pid)] = clean
    return out


def resolve_chain(conn: sqlite3.Connection, vault, primary: dict | None = None, *,
                  explicit: list[dict] | None = None, auto_enabled: bool | None = None,
                  max_fallbacks: int = MAX_CHAIN_FALLBACKS) -> list[dict]:
    """실제로 시도할 후보 목록 `[{provider, model, source}]` (source: primary|explicit|auto)."""
    primary = primary or registry.default_target(conn)
    if not primary or not primary.get("provider") or not primary.get("model"):
        return []
    if explicit is None:
        explicit = registry.fallback_targets(conn)
    if auto_enabled is None:
        auto_enabled = auto_fallback_enabled(conn)

    out: list[dict] = [{"provider": primary["provider"], "model": primary["model"], "source": "primary"}]
    seen = {(primary["provider"], primary["model"])}

    def add(provider: str, model: str, source: str) -> None:
        if len(out) - 1 >= max_fallbacks:
            return
        key = (provider, model)
        if key in seen:
            return
        target = {"provider": provider, "model": model}
        if source == "explicit" and not target_registered(conn, vault, target):
            return
        if source == "auto" and not auto_provider_usable(conn, vault, provider):
            return
        seen.add(key)
        out.append({"provider": provider, "model": model, "source": source})

    # 1) 사용자가 지정한 명시 폴백 (키가 등록된 공급자만)
    for target in explicit or []:
        if isinstance(target, dict):
            add(str(target.get("provider") or ""), str(target.get("model") or ""), "explicit")

    # 2) 같은 공급자·같은 키의 더 가벼운 모델 자동 체인
    if auto_enabled:
        pid = str(primary["provider"])
        if auto_provider_usable(conn, vault, pid):
            order = auto_order(conn).get(pid) or []
            ladder = order if order else auto_ladder(conn, pid, str(primary["model"]))
            for model in ladder[:MAX_AUTO_PER_PROVIDER]:
                add(pid, model, "auto")
    return out


def filter_registered(conn: sqlite3.Connection | None, vault, targets: list[dict] | None) -> list[dict]:
    """명시 후보 목록에서 키가 등록되지 않은 공급자의 항목을 걸러 낸다."""
    return [t for t in (targets or []) if target_registered(conn, vault, t)]
