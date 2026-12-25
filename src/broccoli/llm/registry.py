"""공급자 정의표 · 생성 · 모델 목록 캐시 · 연결 테스트 (§4.1, §4.3, §4.4).

공급자를 추가하는 일은 PROVIDERS 표에 한 줄을 넣는 것이다.
모델 이름은 코드에 하드코딩하지 않는다(항상 /models 에서 받거나 사용자가 직접 입력).
"""

from __future__ import annotations

import re
import sqlite3
import time
from dataclasses import dataclass
from typing import Any

from ..db import repo
from ..secrets.vault import Vault, VaultError
from .anthropic import AnthropicProvider
from .base import ModelInfo, Provider, ProviderError
from .http import shared_client
from .openai_compat import OpenAICompatProvider


@dataclass(frozen=True)
class ProviderDef:
    id: str
    name: str
    kind: str               # "anthropic" | "openai_compat"
    base_url: str = ""      # 기본 주소(빈 문자열이면 사용자가 입력)
    needs_key: bool = True
    needs_base_url: bool = False
    local: bool = False
    hint: str = ""


PROVIDERS: dict[str, ProviderDef] = {
    "anthropic": ProviderDef("anthropic", "Anthropic", "anthropic", "https://api.anthropic.com"),
    "openai": ProviderDef("openai", "OpenAI", "openai_compat", "https://api.openai.com/v1"),
    "gemini": ProviderDef("gemini", "Google Gemini", "openai_compat",
                          "https://generativelanguage.googleapis.com/v1beta/openai",
                          hint="호환 모드(OpenAI 형식)로 연결합니다"),
    "opengateway": ProviderDef("opengateway", "OpenGateway", "openai_compat", "https://apis.opengateway.ai/v1",
                               hint="모델 ID가 회사/모델 형식입니다"),
    "custom": ProviderDef("custom", "직접 입력(OpenAI 호환)", "openai_compat", "",
                          needs_key=False, needs_base_url=True, hint="사설 게이트웨이·회사 서버"),
    "local": ProviderDef("local", "내 PC (Ollama · LM Studio)", "openai_compat", "http://127.0.0.1:11434/v1",
                         needs_key=False, needs_base_url=True, local=True,
                         hint="Ollama 11434 · LM Studio 1234 주소"),
}

# v0.5.0: Google Gemini(무료 키 1분 시작)를 최상단에 둔다. 나머지 순서는 기존과 같다.
PROVIDER_ORDER = ("gemini", "anthropic", "openai", "opengateway", "custom", "local")

# ── v0.5.0 Gemini 1분 시작 마법사 ─────────────────────────────
GEMINI_KEY_URL = "https://aistudio.google.com/apikey"
# v0.5.8: AI Studio 가 2026년부터 표준 키(AIza…, 39자)와 함께 인증 키(AQ.…, 보통 45~55자)를 발급한다.
#  - AIza + 35자(총 39자)            : 예전 표준 키
#  - AQ. + 42~120자(총 45자 이상)     : 신형 인증 키 — 목록에 줄여 보인 짧은 문자열은 거른다
GEMINI_API_KEY_RE = re.compile(r"^(?:AIza[0-9A-Za-z_\-]{35}|AQ\.[0-9A-Za-z_\-]{42,120})$")
GEMINI_AQ_KEY_RE = re.compile(r"^AQ\.[0-9A-Za-z_\-]{42,120}$")
# 목록의 줄임 표시(…)나 길이가 모자란 키를 붙여넣었을 때 — 상세 창의 [Copy key] 로 전체 키를 복사하라고 안내
GEMINI_KEY_TRUNCATED_MSG = (
    "목록의 줄임 표시가 아닌 전체 키를 복사해 주세요. "
    "Google AI Studio에서 키를 클릭해 연 상세 창의 [Copy key]를 누르면 전체 키가 복사돼요."
)
# 발급 직후 인증 키는 활성화까지 최대 1분(구글 공식 안내) — 401 이면 1회 자동 재시도 + 이 안내
GEMINI_ACTIVATION_HINT = "방금 만든 키는 활성화까지 최대 1분 걸릴 수 있습니다. 잠시 후 다시 시도해 주세요."
GEMINI_ACTIVATION_RETRY_DELAY_S = 3.0
# AQ. 키가 Vertex AI(Agent Platform) 전용인지 판별할 때만 확인하는 엔드포인트(평소 연결에는 쓰지 않는다)
VERTEX_EXPRESS_BASE_URL = "https://aiplatform.googleapis.com"
VERTEX_PROBE_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-2.5-flash-lite")
GEMINI_VERTEX_ONLY_MSG = (
    "이 키는 Vertex AI(Agent Platform) 전용 키예요. 브로콜리의 Google Gemini 연결에는 "
    "Google AI Studio에서 발급한 Gemini API용 키가 필요해요. AI Studio에서 새 키를 만들어 주세요."
)
# 판별 결과를 남기는 내부 설정(비밀값 아님) — "standard" | "studio" | "vertex_express"
GEMINI_KEY_KIND_SETTING = "providers.gemini.key_kind"
# /models 가 비거나 규칙에 맞는 이름이 없을 때만 쓰는 최후 상수(평소에는 목록에서 동적으로 고른다).
GEMINI_FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")
# 무료 티어 한도(429) — 날것의 공급자 오류 대신 보여 주는 고정 문구
RATE_LIMIT_HINT = "무료 호출 한도에 잠시 도달했어요. 약 1분 뒤 다시 시도하거나 설정에서 다른 키를 연결할 수 있어요."
# 403 / 유료 전용 모델 거부 — 무료 키 사용자에게 무엇을 고를지 알려 주는 고정 문구(v0.6.1)
PAID_MODEL_HINT = (
    "이 모델은 유료 결제 연결이 필요하거나 무료 등급 한도를 초과했어요. "
    "무료 키에서는 gemini-3.5-flash-lite 등을 선택해 주세요."
)
_GEMINI_EXCLUDE = ("embedding", "aqa", "imagen", "veo", "tts", "audio", "live", "computer-use",
                   "robotics", "thinking", "preview", "exp", "learnlm", "gemma", "omni", "argon")
# 전 공급자 공통 비채팅 모델 키워드(소문자). 부분일치로 거르되 짧은 단어(image/audio/live)는 토큰 경계로 본다.
NON_CHAT_MODEL_KEYWORDS = (
    "dall-e", "imagen", "nano-banana", "-image", "lyria", "sora", "genie", "tts", "whisper",
    "transcribe", "live", "native-audio", "realtime", "embedding", "moderation", "robotics", "aqa",
    "decision", "antigravity", "deep-research", "audio", "computer-use", "image", "veo",
)
# 짧은 단어(image/audio/live)는 부분일치 대신 토큰 경계로만 본다(예: 'deliver' 같은 오탐 방지)
_NON_CHAT_TOKEN_KEYWORDS = ("image", "audio", "live")
_RETIRED_STATUSES = ("retired", "deprecated", "inactive")


def normalize_model_id(model_id) -> str:
    """선행 `models/` 접두사만 제거한다 — OpenGateway 의 `회사/모델` 접두사는 그대로 둔다."""
    text = str(model_id or "").strip()
    if text.startswith("models/"):
        return text[len("models/"):].strip()
    return text


def _model_item_parts(item) -> tuple[str, dict]:
    if isinstance(item, dict):
        extra = item.get("extra") if isinstance(item.get("extra"), dict) else {}
        return normalize_model_id(item.get("id")), extra
    if hasattr(item, "id"):
        extra = getattr(item, "extra", None)
        return normalize_model_id(getattr(item, "id")), (extra if isinstance(extra, dict) else {})
    return normalize_model_id(item), {}


def is_chat_model(provider_id: str, model_id) -> bool:
    """채팅에 쓸 수 있는 모델인지 — 퇴역·비채팅(이미지·음성·임베딩 등) 모델을 거른다(v0.6.0)."""
    mid, extra = _model_item_parts(model_id)
    if not mid:
        return False
    if str(extra.get("status") or "").lower() in _RETIRED_STATUSES:
        return False
    low = mid.lower()
    if any(bad in low for bad in NON_CHAT_MODEL_KEYWORDS if bad not in _NON_CHAT_TOKEN_KEYWORDS):
        return False
    tokens = [t for t in re.split(r"[-_./:\s]+", low) if t]
    if any(tok in NON_CHAT_MODEL_KEYWORDS for tok in tokens):
        return False
    if str(provider_id or "").lower() == "gemini":
        if not low.startswith("gemini-"):
            return False
        if any(bad in low for bad in _GEMINI_EXCLUDE):
            return False
    return True


def filter_chat_models(provider_id: str, models) -> list:
    """모델 목록에서 채팅용만 남기고 `models/` 접두사를 정규화한다.

    dict/{id,extra} 와 문자열을 모두 받아 입력과 같은 형태로 돌려준다(중복 ID 제거).
    """
    out: list = []
    seen: set[str] = set()
    for item in (models or []):
        mid, _extra = _model_item_parts(item)
        if not is_chat_model(provider_id, item):
            continue
        low = mid.lower()
        if low in seen:
            continue
        seen.add(low)
        if isinstance(item, dict):
            copy = dict(item)
            copy["id"] = mid
            out.append(copy)
        elif hasattr(item, "id"):
            out.append(type(item)(mid, getattr(item, "extra", None) or {}))
        else:
            out.append(mid)
    return out


def _gemini_chat_id(item) -> str:
    """모델 목록 항목에서 채팅용 Gemini 모델 ID 만 꺼낸다(퇴역·비채팅 모델 제외)."""
    if not is_chat_model("gemini", item):
        return ""
    return _model_item_parts(item)[0]


def _gemini_version(mid: str) -> tuple[int, int]:
    m = re.match(r"^gemini-(\d+)(?:\.(\d+))?", mid.lower())
    if not m:
        return (0, 0)
    return (int(m.group(1)), int(m.group(2) or 0))


def pick_gemini_models(models, mode: str = "full") -> dict:
    """Gemini 기본 모델 짝 — 모델 이름을 박지 않고 실제 /models 목록에서 규칙으로 고른다.

    - mode='full' : 메인은 최신 flash(비-lite), 보조는 최신 flash-lite (기본)
    - mode='free' : 무료 티어 한도가 큰 최신 flash-lite 를 메인·보조 모두로
    후보가 없으면 GEMINI_FALLBACK_MODELS(접두사 없이)를 쓴다.
    """
    mode = "free" if str(mode or "").lower() == "free" else "full"
    ids: list[str] = []
    seen: set[str] = set()
    for it in filter_chat_models("gemini", models):
        mid = _model_item_parts(it)[0]
        if mid and mid not in seen:
            seen.add(mid)
            ids.append(mid)
    if not ids:
        if mode == "free":
            return {"primary": GEMINI_FALLBACK_MODELS[1], "aux": GEMINI_FALLBACK_MODELS[1]}
        return {"primary": GEMINI_FALLBACK_MODELS[0], "aux": GEMINI_FALLBACK_MODELS[1]}

    def latest(pool: list[str]) -> list[str]:
        def key(mid: str):
            ver = _gemini_version(mid)
            return (-ver[0], -ver[1], len(mid), mid)
        return sorted(pool, key=key)

    def is_lite(mid: str) -> bool:
        low = mid.lower()
        return "lite" in low or "8b" in low

    flashes = [m for m in ids if "flash" in m.lower()]
    mains = latest([m for m in flashes if not is_lite(m)])
    lites = latest([m for m in flashes if is_lite(m)])
    others = latest(ids)
    if mode == "free":
        lite_primary = (lites or mains or others)[0]
        return {"primary": lite_primary, "aux": lite_primary}
    if flashes:
        primary = mains[0] if mains else (lites or flashes)[0]
        aux = lites[0] if lites else primary
    else:
        primary = aux = others[0]
    return {"primary": primary, "aux": aux}


_PAID_ONLY_TOKENS = ("carbon", "neon", "ultra")


def is_paid_only_model(model_id) -> bool:
    """무료 키로 쓸 수 없는 유료 전용 Gemini 모델인지(v0.6.1).

    - gemini-4-carbon / neon / pro / ultra, gemini-3.1-pro(-preview) 이상 Pro, gemini-pro-latest
    - gemini-2.5-pro 같은 구형 Pro 는 무료 한도 내 사용 이력이 있어 제외한다.
    """
    mid = normalize_model_id(model_id).lower()
    if not mid.startswith("gemini-"):
        return False
    rest = mid[len("gemini-"):]
    tokens = [t for t in re.split(r"[-_./:\s]+", rest) if t]
    if any(t in _PAID_ONLY_TOKENS for t in tokens):
        return True
    if "pro" in tokens:
        if "latest" in tokens:
            return True
        m = re.match(r"^(\d+)(?:\.(\d+))?", rest)
        if not m:
            return True
        if (int(m.group(1)), int(m.group(2) or 0)) >= (3, 1):
            return True
    return False


def is_paid_model_error(exc: ProviderError | None) -> bool:
    """403 또는 유료 전용 모델 거부 오류인지(429 한도와 구분)."""
    if exc is None:
        return False
    if exc.status == 403:
        return True
    low = str(exc.message or "").lower()
    return any(key in low for key in (
        "paid", "billing", "free tier", "free-tier", "requires billing",
        "not available on the free", "not available in the free", "upgrade your plan",
        "유료",
    ))


def friendly_provider_message(exc: ProviderError) -> str:
    """공급자 오류를 사용자 문구로 — 429 한도 · 403/유료 전용 모델 · 인증 오류를 친절하게."""
    if exc.kind == "rate_limit" or exc.status == 429:
        return RATE_LIMIT_HINT
    if is_paid_model_error(exc):
        return PAID_MODEL_HINT
    if exc.kind == "auth":
        return "API 키를 확인하지 못했어요 — 키가 올바른지, 만료·한도 초과는 아닌지 확인해 주세요. (" + str(exc.message).strip() + ")"
    return exc.message


def is_gemini_aq_key(key: str) -> bool:
    """신형 AQ. 인증 키인지(접두사 기준 — 판별·안내 분기용)."""
    return str(key or "").strip().startswith("AQ.")


def looks_like_truncated_gemini_key(text: str) -> bool:
    """AI Studio 목록에 줄여 보인 키(…)이거나 길이가 모자란 AIza/AQ. 문자열인지."""
    t = str(text or "").strip()
    if not t or GEMINI_API_KEY_RE.match(t):
        return False
    if t.startswith("AQ.") or t.startswith("AIza"):
        return True
    if ("…" in t or "..." in t) and ("AQ." in t or "AIza" in t):
        return True
    return False


def probe_vertex_express_key(key: str, *, timeout: float = 10.0) -> bool:
    """AQ. 키가 Vertex AI(Agent Platform) 전용인지 실호출로 판별한다(v0.5.8).

    aiplatform.googleapis.com 네이티브 :generateContent 에 x-goog-api-key 로 최소 호출 →
    HTTP 200 이면 Vertex Express/Agent Platform 용. 403 API_KEY_SERVICE_BLOCKED·401 등은 False.
    """
    base = str(VERTEX_EXPRESS_BASE_URL or "").rstrip("/")
    if not base:
        return False
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
    body = {"contents": [{"role": "user", "parts": [{"text": "ping"}]}],
            "generationConfig": {"maxOutputTokens": 1}}
    for model in VERTEX_PROBE_MODELS:
        url = f"{base}/v1/publishers/google/models/{model}:generateContent"
        try:
            resp = shared_client().post(url, json=body, headers=headers, timeout=timeout)
        except Exception:  # noqa: BLE001 — 판별 실패는 'Vertex 아님'으로 보고 원래 오류를 그대로 보여 준다
            return False
        status = resp.status_code
        try:
            resp.read()
        except Exception:  # noqa: BLE001
            pass
        finally:
            resp.close()
        if status == 200:
            return True
        if status != 404:      # 404 = 그 모델 이름이 없음 → 다음 후보
            return False
    return False


def gemini_quick_setup(conn: sqlite3.Connection, vault: Vault, api_key: str, mode: str = "full") -> dict:
    """Gemini 1분 시작 — 키 검증(실호출) → DPAPI 금고 저장 → 기본 모델(메인·보조) 자동 설정.

    v0.5.8: AI Studio 신형 AQ. 인증 키 지원.
      - 목록의 줄임 표시(…)나 잘린 키 → "전체 키를 복사해 주세요" 안내
      - 401/403 → aiplatform.googleapis.com 으로 Vertex Express 전용 키인지 판별(결과를 설정에 남김)
      - 401(방금 발급한 키가 아직 활성화 전) → 1회 자동 재시도 후 "최대 1분" 안내
    v0.6.0: mode='free' 면 최신 flash-lite 하나를 메인·보조로, 'full'(기본)이면 최신 비-lite flash + flash-lite.
    검증에 실패하면 금고·설정을 건드리지 않는다. 키 원문은 응답에 넣지 않는다(last4 만).
    """
    mode = "free" if str(mode or "").lower() == "free" else "full"

    def fail(kind: str, message: str) -> dict:
        return {"ok": False, "kind": kind, "message": message, "latency_ms": 0, "count": 0}

    key = str(api_key or "").strip()
    if looks_like_truncated_gemini_key(key):
        return fail("auth", GEMINI_KEY_TRUNCATED_MSG)
    if len(key) < 8:
        return fail("auth", "API 키가 너무 짧아요. 키를 다시 확인해 주세요.")
    aq = is_gemini_aq_key(key)
    d = PROVIDERS["gemini"]
    base = base_url_for(conn, "gemini") or d.base_url
    started = time.monotonic()

    def verify() -> list[dict]:
        provider = OpenAICompatProvider("gemini", d.name, base, key)
        found = filter_chat_models("gemini", _models_to_json(provider.list_models()))
        probe = _probe_model_for("gemini", found)
        if probe:
            provider.chat(probe, [{"role": "user", "content": "ping"}], max_tokens=1, timeout=15.0)
        return found

    try:
        try:
            models = verify()
        except ProviderError as exc:
            if not (aq and exc.kind == "auth"):
                raise
            # ① Vertex 전용 키 판별 — aiplatform 에서만 통하는 키인지 확인하고 결과를 남긴다
            if probe_vertex_express_key(key):
                repo.set_setting(conn, GEMINI_KEY_KIND_SETTING, "vertex_express")
                return fail("vertex_express", GEMINI_VERTEX_ONLY_MSG)
            # ② 방금 만든 인증 키는 활성화까지 최대 1분(401 UNAUTHENTICATED) — 1회만 자동 재시도
            if exc.status == 401:
                delay = float(GEMINI_ACTIVATION_RETRY_DELAY_S or 0)
                if delay > 0:
                    time.sleep(delay)
                try:
                    models = verify()
                except ProviderError as again:
                    if again.status == 401:
                        return fail("auth", "API 키를 확인하지 못했어요 — " + GEMINI_ACTIVATION_HINT)
                    raise
            else:
                raise
    except ProviderError as exc:
        return fail(exc.kind, friendly_provider_message(exc))
    except Exception as exc:  # noqa: BLE001 — 연결 확인 중 예상치 못한 오류도 친절하게
        return fail("unknown", f"연결을 확인하지 못했어요: {exc}")
    key_kind = "studio" if aq else "standard"
    try:
        vault.set(key_ref("gemini"), key)
    except VaultError as exc:
        return fail("vault", str(exc))
    repo.set_setting(conn, GEMINI_KEY_KIND_SETTING, key_kind)
    repo.set_setting(conn, cache_ref("gemini"), {"at": repo.now_iso(), "models": models})
    picked = pick_gemini_models(models, mode=mode)
    primary = {"provider": "gemini", "model": picked["primary"]}
    aux = {"provider": "gemini", "model": picked["aux"]}
    repo.set_setting(conn, "llm.provider", "gemini")
    repo.set_setting(conn, "llm.primary_model", primary)
    repo.set_setting(conn, "llm.aux_model", aux)
    return {
        "ok": True, "kind": "ok", "message": f"연결됐어요. 모델 {len(models)}개를 찾았어요.",
        "primary": primary, "aux": aux, "count": len(models),
        "has_key": True, "last4": key[-4:], "key_kind": key_kind,
        "latency_ms": int((time.monotonic() - started) * 1000),
    }


def key_ref(provider_id: str) -> str:
    return f"provider.{provider_id}.api_key"


def base_url_ref(provider_id: str) -> str:
    return f"providers.{provider_id}.base_url"


def cache_ref(provider_id: str) -> str:
    return f"providers.{provider_id}.models_cache"


def get_provider_def(provider_id: str) -> ProviderDef:
    if provider_id not in PROVIDERS:
        raise ProviderError("알 수 없는 AI 공급자예요.", "permanent")
    return PROVIDERS[provider_id]


def base_url_for(conn: sqlite3.Connection, provider_id: str) -> str | None:
    """사용자가 넣은 주소가 있으면 그것, 없으면 기본 주소."""
    d = get_provider_def(provider_id)
    custom = repo.get_setting(conn, base_url_ref(provider_id))
    url = (str(custom).strip() if isinstance(custom, str) else "") or d.base_url
    return url.strip().rstrip("/") or None


def _parse_target(value) -> dict | None:
    """{provider, model} 설정값을 검증해 dict 로. 잘못됐으면 None."""
    if isinstance(value, dict):
        provider = str(value.get("provider") or "").strip()
        model = str(value.get("model") or "").strip()
        if provider in PROVIDERS and model:
            return {"provider": provider, "model": model}
    return None


AUX_SLOTS = ("compression", "title", "reflection", "approval_judge")  # M3-4 + v0.4: 승인 판정 보조 슬롯
MAX_FALLBACK_MODELS = 3


def slot_target(conn: sqlite3.Connection, slot: str) -> dict | None:
    """작업별 보조 모델 `auxiliary.<slot>` = {provider, model}. 없거나 잘못됐으면 None."""
    if slot not in AUX_SLOTS:
        raise ValueError(f"알 수 없는 보조 모델 슬롯: {slot}")
    return _parse_target(repo.get_setting(conn, f"auxiliary.{slot}"))


def aux_target(conn: sqlite3.Connection, slot: str | None = None) -> dict | None:
    """보조 모델 — slot 을 주면 `auxiliary.<slot>` → (없으면) `llm.aux_model` → None.

    None 이면 부르는 쪽이 주 모델(+폴백)을 쓴다.
    """
    if slot:
        target = slot_target(conn, slot)
        if target:
            return target
    return _parse_target(repo.get_setting(conn, "llm.aux_model"))



def build_provider(conn: sqlite3.Connection, vault: Vault, provider_id: str) -> Provider:
    """설정·금고에서 공급자 어댑터를 만든다. 키가 없으면 auth 오류."""
    d = get_provider_def(provider_id)
    base = base_url_for(conn, provider_id)
    if not base:
        raise ProviderError(f"{d.name}: 서버 주소(base URL)를 먼저 입력해 주세요.", "permanent")
    stored = vault.get(key_ref(provider_id))
    if d.needs_key and not stored:
        raise ProviderError(f"{d.name}: API 키를 먼저 넣어 주세요.", "auth")
    key = stored or ("local" if d.local else "custom")
    if d.kind == "anthropic":
        return AnthropicProvider(d.id, d.name, base, key)
    return OpenAICompatProvider(d.id, d.name, base, key, local=d.local)


def _models_to_json(items: list[ModelInfo]) -> list[dict]:
    return [{"id": m.id, "extra": m.extra or {}} for m in items]


# ── 단가(pricing) — 모델 목록 캐시에 공급자가 준 단가를 보고 호출 비용을 계산한다 ──
def _price_float(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v or v < 0 or v == float("inf"):
        return None
    return v


def _pricing_from_extra(extra) -> dict | None:
    """extra 에서 1토큰당 USD 단가 추출 — OpenGateway/OpenRouter 형식({prompt, completion, ...})."""
    if not isinstance(extra, dict):
        return None
    pricing = extra.get("pricing")
    if not isinstance(pricing, dict):
        return None

    def pick(src, keys):
        for k in keys:
            if k in src:
                v = _price_float(src.get(k))
                if v is not None:
                    return v
        return None

    prompt = pick(pricing, ("prompt", "input", "input_cost_per_token", "prompt_per_token"))
    completion = pick(pricing, ("completion", "output", "output_cost_per_token", "completion_per_token"))
    lst = pricing.get("list")
    if isinstance(lst, dict):  # 할인 전 정가만 있는 경우에만 대체
        if prompt is None:
            prompt = pick(lst, ("prompt", "input", "input_cost_per_token"))
        if completion is None:
            completion = pick(lst, ("completion", "output", "output_cost_per_token"))
    if prompt is None or completion is None:
        return None
    # v0.6.4: 프롬프트 캐시 적중 토큰 할인 단가(예: OpenRouter `input_cache_read`)
    cache_read = pick(pricing, ("input_cache_read", "cache_read", "cached_input", "input_cache_hit",
                                "prompt_cache_read", "input_cached"))
    out = {"prompt": prompt, "completion": completion}
    if cache_read is not None:
        out["cache_read"] = cache_read
    return out


def model_pricing(conn: sqlite3.Connection, provider_id: str, model: str) -> dict | None:
    """모델 목록 캐시(models_cache)에 저장된 공급자 단가(1토큰당 USD). 없으면 None."""
    cache = repo.get_setting(conn, cache_ref(provider_id))
    models = cache.get("models") if isinstance(cache, dict) else None
    if not isinstance(models, list) or not model:
        return None
    want = str(model).strip()
    item = None
    for m in models:
        if isinstance(m, dict) and str(m.get("id") or "") == want:
            item = m
            break
    if item is None:
        low = want.lower()
        for m in models:
            if isinstance(m, dict) and str(m.get("id") or "").lower() == low:
                item = m
                break
    if item is None and "/" not in want:  # 캐시가 '회사/모델' 이고 요청이 '모델' 일 때 유일 매칭만 허용
        cands = [m for m in models if isinstance(m, dict) and str(m.get("id") or "").lower().endswith("/" + want.lower())]
        if len(cands) == 1:
            item = cands[0]
    if item is None:
        return None
    extra = item.get("extra")
    if not isinstance(extra, dict) or not extra:
        extra = item  # 옛 캐시 호환(단가가 최상위에 있는 경우)
    return _pricing_from_extra(extra)


def usage_cost(conn: sqlite3.Connection, provider, provider_id: str, model: str,
               prompt_tokens, completion_tokens, *, fallback_model: str | None = None,
               cache_read_tokens: int = 0) -> float | None:
    """이번 호출의 USD 비용 — 로컬은 0, 단가를 모르면 None(usage 는 토큰만 집계).

    v0.6.4: 단가표에 캐시 적중 할인 단가(input_cache_read)가 있으면,
    캐시에서 읽어 온 토큰(캐시 적중 토큰)에 그 할인 단가를 적용한다.
    (prompt_tokens 는 캐시 적중분을 포함한 총 입력 토큰으로 본다.)
    """
    if getattr(provider, "local", False):
        return 0.0
    price = model_pricing(conn, provider_id, model)
    if price is None and fallback_model and fallback_model != model:
        price = model_pricing(conn, provider_id, fallback_model)
    if price is None:
        return None
    pt = max(0, int(prompt_tokens or 0))
    ct = max(0, int(completion_tokens or 0))
    cr = max(0, int(cache_read_tokens or 0))
    if price.get("cache_read") is not None and cr > 0:
        cached = min(pt, cr) if pt > 0 else cr
        billed_full = max(0, pt - cached)
        return round(billed_full * price["prompt"] + cached * price["cache_read"]
                     + ct * price["completion"], 10)
    return round(pt * price["prompt"] + ct * price["completion"], 10)


def _chat_models_json(provider_id: str, models: list) -> list[dict]:
    """공급자 모델 목록을 채팅용 dict 목록으로 — 비채팅 제거 + `models/` 접두사 정리."""
    return filter_chat_models(provider_id, _models_to_json(models))


def fetch_models(conn: sqlite3.Connection, vault: Vault, provider_id: str, refresh: bool = False) -> dict:
    """모델 목록 — 캐시 우선. {models:[{id, extra}], cached, at} (v0.6.0: 채팅 모델만 필터·정규화)"""
    get_provider_def(provider_id)
    cache = repo.get_setting(conn, cache_ref(provider_id))
    if isinstance(cache, dict) and cache.get("models") and not refresh:
        cached = filter_chat_models(provider_id, cache["models"])
        return {"models": cached, "cached": True, "at": cache.get("at")}
    provider = build_provider(conn, vault, provider_id)
    models = _chat_models_json(provider_id, provider.list_models())
    at = repo.now_iso()
    repo.set_setting(conn, cache_ref(provider_id), {"at": at, "models": models})
    return {"models": models, "cached": False, "at": at}


def _local_hint(d: ProviderDef, base: str) -> str:
    return f" {d.name} 주소({base})의 로컬 서버가 켜져 있는지 확인해 주세요." if (d.local or "127.0.0.1" in base or "localhost" in base) else ""



def _pick_probe_model(models: list[dict]) -> str:
    """연결 테스트용 가벼운 채팅 프로브 모델 — 퇴역/폐기 제외, flash·eco·mini·haiku·nano 우선."""
    def score(item: dict):
        extra = item.get("extra") if isinstance(item.get("extra"), dict) else {}
        status = str(extra.get("status") or "").lower()
        retired = 1 if status in ("retired", "deprecated", "inactive") else 0
        mid = str(item.get("id") or "").lower()
        light = 0 if any(k in mid for k in ("flash", "eco", "mini", "haiku", "nano", "small")) else 1
        return (retired, light, len(mid))
    candidates = [m for m in models if isinstance(m, dict) and m.get("id")]
    if not candidates:
        return ""
    return str(min(candidates, key=score)["id"])


def _probe_model_for(provider_id: str, models: list[dict]) -> str:
    """연결 확인용 프로브 모델 — Gemini 는 채팅용 규칙으로 고른다(v0.5.8).

    `_pick_probe_model` 의 'mini' 키워드는 'geMINI' 에도 걸려 Live API 전용 모델(예: gemini-4-live)이
    프로브로 뽑힐 수 있다(→ /chat/completions 400). Gemini 는 pick_gemini_models 가 고른 안전한 채팅 모델을 쓴다.
    """
    if provider_id == "gemini":
        picked = pick_gemini_models(models)
        return str(picked.get("aux") or picked.get("primary") or "")
    return _pick_probe_model(models)


def test_connection(conn: sqlite3.Connection, vault: Vault, provider_id: str) -> dict:
    """연결 테스트(§4.3) — 키 확인 → GET /models → 캐시 저장. 실패해도 앱 사용은 막지 않는다."""
    d = get_provider_def(provider_id)
    started = time.monotonic()

    def elapsed() -> int:
        return int((time.monotonic() - started) * 1000)

    if d.needs_key and not vault.has(key_ref(provider_id)):
        return {"ok": False, "kind": "auth", "message": "키를 먼저 넣어 주세요.", "latency_ms": 0, "sample": [], "count": 0}
    try:
        provider = build_provider(conn, vault, provider_id)
        models = _chat_models_json(provider_id, provider.list_models())
        # /models 는 일부 공급자(OpenGateway 등)가 키 없이도 공개 응답한다 → 키가 필요한 공급자는
        # 아주 작은 실제 채팅 호출로 인증을 확인해야 잘못된 API 키를 친절하게 잡아낼 수 있다.
        if d.needs_key and models:
            probe_model = _probe_model_for(provider_id, models)
            if probe_model:
                provider.chat(probe_model, [{"role": "user", "content": "ping"}], max_tokens=1, timeout=15.0)
    except ProviderError as exc:
        message = friendly_provider_message(exc)
        if exc.kind == "transient":
            base = base_url_for(conn, provider_id) or ""
            message = message + _local_hint(d, base)
        return {"ok": False, "kind": exc.kind, "message": message, "latency_ms": elapsed(), "sample": [], "count": 0}
    except Exception as exc:  # noqa: BLE001 — 연결 확인 중 예상치 못한 오류도 친절하게
        return {"ok": False, "kind": "unknown", "message": f"연결을 확인하지 못했어요: {exc}", "latency_ms": elapsed(), "sample": [], "count": 0}
    repo.set_setting(conn, cache_ref(provider_id), {"at": repo.now_iso(), "models": models})
    check = "" if models else " 모델이 하나도 보이지 않아요. 모델을 먼저 받아 주세요."
    return {
        "ok": True,
        "kind": "ok",
        "message": f"연결됐어요. 모델 {len(models)}개를 찾았어요.{check}",
        "latency_ms": elapsed(),
        "sample": [m["id"] for m in models[:3]],
        "count": len(models),
    }


def providers_public(conn: sqlite3.Connection, vault: Vault) -> list[dict]:
    """화면용 공급자 목록(키 원문은 절대 넣지 않는다 — has_key·last4 만)."""
    out: list[dict[str, Any]] = []
    for pid in PROVIDER_ORDER:
        d = PROVIDERS[pid]
        custom_base = repo.get_setting(conn, base_url_ref(pid))
        out.append({
            "id": d.id,
            "name": d.name,
            "kind": d.kind,
            "hint": d.hint,
            "base_url": base_url_for(conn, pid) or "",
            "base_url_default": d.base_url,
            # v0.6.1: 사용자가 URL 을 저장해 연결을 완료한 공급자인지(모델 바꾸기 탭 노출 기준)
            "base_url_set": bool(isinstance(custom_base, str) and custom_base.strip()),
            "needs_key": d.needs_key,
            "needs_base_url": d.needs_base_url,
            "local": d.local,
            "has_key": vault.has(key_ref(pid)),
            "last4": vault.last4(key_ref(pid)),
        })
    return out


def default_target(conn: sqlite3.Connection) -> dict | None:
    """1순위 모델 설정 → {provider, model}. 없으면 None."""
    value = repo.get_setting(conn, "llm.primary_model")
    provider = repo.get_setting(conn, "llm.provider")
    if isinstance(value, dict) and value.get("model"):
        return {"provider": value.get("provider") or provider or "opengateway", "model": str(value["model"])}
    if isinstance(value, str) and value.strip():
        return {"provider": provider or "opengateway", "model": value.strip()}
    return None


def _target_from_value(value, provider: str | None) -> dict | None:
    if isinstance(value, dict) and value.get("model"):
        return {"provider": value.get("provider") or provider or "opengateway", "model": str(value["model"])}
    if isinstance(value, str) and value.strip():
        return {"provider": provider or "opengateway", "model": value.strip()}
    return None


def fallback_target(conn: sqlite3.Connection) -> dict | None:
    """(옛 단일 폴백) `llm.fallback_model` — 하위 호환용. 새 코드는 fallback_targets() 를 쓴다."""
    value = repo.get_setting(conn, "llm.fallback_model")
    provider = repo.get_setting(conn, "llm.provider")
    return _target_from_value(value, provider)


def fallback_targets(conn: sqlite3.Connection) -> list[dict]:
    """폴백 모델 목록 — `llm.fallback_models`(최대 3) → 없으면 옛 단일 `llm.fallback_model` 1개.

    M3-4 D2: 목록 키가 생기기 전 설정은 옛 키를 목록 1번째로 읽는다(자동 이관은 maintenance.startup).
    """
    provider = repo.get_setting(conn, "llm.provider")
    raw = repo.get_setting(conn, "llm.fallback_models")
    out: list[dict] = []
    if isinstance(raw, list):
        for item in raw:
            target = _parse_target(item)
            if target and target not in out:
                out.append(target)
        return out[:MAX_FALLBACK_MODELS]
    legacy = _target_from_value(repo.get_setting(conn, "llm.fallback_model"), provider)
    return [legacy] if legacy else []


def migrate_fallbacks(conn: sqlite3.Connection) -> bool:
    """옛 `llm.fallback_model` 만 있으면 `llm.fallback_models` 목록으로 옮긴다(1회, 앱 시작 때)."""
    if repo.get_setting(conn, "llm.fallback_models") is not None:
        return False
    legacy = fallback_target(conn)
    if not legacy:
        return False
    repo.set_setting(conn, "llm.fallback_models", [legacy])
    return True


# ── M3-7 모델 능력(비전·추론 강도) ────────────────────────────
def model_extra(conn: sqlite3.Connection, provider_id: str, model: str) -> dict | None:
    """모델 캐시에 저장된 모델 메타(extra). 없으면 None."""
    cache = repo.get_setting(conn, cache_ref(provider_id))
    items = (cache or {}).get("models") if isinstance(cache, dict) else None
    for item in items or []:
        if isinstance(item, dict) and item.get("id") == model:
            extra = item.get("extra")
            return extra if isinstance(extra, dict) else {}
    return None


def supports_vision(conn: sqlite3.Connection, provider_id: str | None, model: str | None) -> bool | None:
    """모델 메타(modalities.input)로 본 이미지 입력 지원 여부. True 지원 / False 텍스트만 명시 / None 모름."""
    if not provider_id or not model:
        return None
    extra = model_extra(conn, provider_id, model)
    if extra is None:
        return None
    mod = extra.get("modalities")
    inputs = None
    if isinstance(mod, dict) and isinstance(mod.get("input"), list):
        inputs = mod.get("input")
    elif isinstance(mod, list):
        inputs = mod
    if inputs is None:
        return None
    return "image" in [str(x).lower() for x in inputs]


# v0.8.4: Drive 스크린샷 WebP 지원 여부. 공개 API 가 WebP 입력을 공식 지원하는 곳만 True 로 본다.
# custom·local·opengateway 는 모델/서버별 보장이 없어 PNG 로 보수적 폴백한다.
WEBP_CAPABLE_PROVIDERS = ("openai", "gemini", "anthropic")


def supports_webp(provider_id: str | None, model: str | None = None) -> bool:
    """선택된 공급자/모델이 image/webp 입력을 지원하는지(모르면 False → PNG 폴백)."""
    pid = str(provider_id or "").strip().lower()
    return pid in WEBP_CAPABLE_PROVIDERS and bool(str(model or "").strip())


DRIVE_FAST_MODEL_KEY = "drive.fast_model"


def drive_fast_target(conn: sqlite3.Connection) -> dict | None:
    """음성·화면 조작 전용 초고속 모델 설정 `drive.fast_model` = {provider, model}. 없으면 None."""
    return _parse_target(repo.get_setting(conn, DRIVE_FAST_MODEL_KEY))


UNSUPPORTED_REASONING_KEY = "llm.reasoning_unsupported"  # 내부 캐시(사용자 설정 키 아님)


def reasoning_unsupported_models(conn: sqlite3.Connection) -> list[str]:
    raw = repo.get_setting(conn, UNSUPPORTED_REASONING_KEY, []) or []
    return [str(x) for x in raw if str(x).strip()] if isinstance(raw, list) else []


def mark_reasoning_unsupported(conn: sqlite3.Connection, provider_id: str, model: str) -> None:
    """'<provider>/<model>' 을 캐시에 기록 — 다음부터는 파라미터 없이 부른다(최대 100개)."""
    key = f"{provider_id}/{model}"
    items = reasoning_unsupported_models(conn)
    if key in items:
        return
    items.append(key)
    repo.set_setting(conn, UNSUPPORTED_REASONING_KEY, items[-100:])


def reasoning_support(conn: sqlite3.Connection, provider_id: str | None, model: str | None) -> dict:
    """화면·UI 용 — {support: supported|unsupported|unknown, note}."""
    if not provider_id or not model:
        return {"support": "unknown", "note": ""}
    from . import reasoning as reasoning_params
    if f"{provider_id}/{model}" in reasoning_unsupported_models(conn):
        return {"support": "unsupported",
                "note": "이 모델은 추론 강도 조절을 지원하지 않아 자동으로 생략돼요."}
    hint = reasoning_params.supports_hint(provider_id, model)
    if hint is False:
        return {"support": "unsupported",
                "note": "이 모델은 추론 강도 조절을 지원하지 않아 자동으로 생략돼요."}
    if hint is True:
        return {"support": "supported", "note": ""}
    return {"support": "unknown", "note": "이 모델이 추론 강도 조절을 지원하는지 아직 알 수 없어요 — 지원하지 않으면 자동으로 생략돼요."}


__all__ = [
    "PROVIDERS", "PROVIDER_ORDER", "ProviderDef", "key_ref", "base_url_ref", "cache_ref",
    "get_provider_def", "base_url_for", "build_provider", "fetch_models", "test_connection",
    "providers_public", "default_target", "fallback_target", "fallback_targets", "migrate_fallbacks",
    "slot_target", "aux_target", "AUX_SLOTS", "MAX_FALLBACK_MODELS",
    "GEMINI_KEY_URL", "GEMINI_API_KEY_RE", "GEMINI_AQ_KEY_RE", "GEMINI_FALLBACK_MODELS",
    "RATE_LIMIT_HINT", "PAID_MODEL_HINT",
    "NON_CHAT_MODEL_KEYWORDS", "normalize_model_id", "is_chat_model", "filter_chat_models",
    "is_paid_model_error", "is_paid_only_model",
    "GEMINI_KEY_TRUNCATED_MSG", "GEMINI_ACTIVATION_HINT", "GEMINI_KEY_KIND_SETTING",
    "VERTEX_EXPRESS_BASE_URL", "VERTEX_PROBE_MODELS", "GEMINI_VERTEX_ONLY_MSG",
    "is_gemini_aq_key", "looks_like_truncated_gemini_key", "probe_vertex_express_key",
    "pick_gemini_models", "friendly_provider_message", "gemini_quick_setup",
    "_probe_model_for",
    "model_extra", "supports_vision", "supports_webp", "WEBP_CAPABLE_PROVIDERS",
    "DRIVE_FAST_MODEL_KEY", "drive_fast_target", "reasoning_support", "mark_reasoning_unsupported",
    "reasoning_unsupported_models", "UNSUPPORTED_REASONING_KEY",
]
