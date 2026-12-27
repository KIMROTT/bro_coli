"""설정 · 공급자 · API 키 금고 · 모델 목록 · 연결 테스트 API (§9.2).

키 원문은 어떤 응답에도 넣지 않는다(has_key·last4 만).
"""

from __future__ import annotations

import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse

from .. import __version__
from ..config import Settings
from ..core import attachments, cron, doctor, goals, local_runtime, policy, updates, web_policy
from ..db import repo
from ..db.connection import connect
from ..llm import fallback as llm_fallback
from ..llm import reasoning as reasoning_params
from ..llm import registry
from ..llm.base import ProviderError
from ..secrets.redact import set_phone_masking
from ..secrets.vault import Vault, VaultError

USER_SETTING_KEYS = frozenset({
    "llm.provider", "llm.primary_model", "llm.fallback_model", "llm.aux_model", "llm.fallback_models",
    "llm.auto_fallback", "llm.auto_fallback_order",   # v0.5.0 동일 키 자동 폴백 체인(개발자 모드)
    "ocr.enabled", "ocr.max_pages",                    # v0.5.0 확장 1차: 이미지·스캔 PDF OCR
    "approval_mode", "approval_ttl_s", "skill_save_mode", "memory_save_mode", "theme",
    "allowed_folders", "onboarding_done", "soul_preset",
    "budget.monthly_cap_krw", "budget.usd_krw_rate", "web_fetch_allow_local", "browser.enabled",
    "browser.default_browser",   # v0.5.4: 기본 브라우저 선택(edge|chrome, 기본 edge)
    "kb.embedding_enabled", "kb.embedding_model",
    # M3-4 모델·도구 확장 — 작업별 보조 모델 슬롯 · 폴더 지침 · 진단/시간대 · 외부 스킬
    "auxiliary.compression", "auxiliary.title", "auxiliary.reflection", "auxiliary.approval_judge",
    "title.auto",
    "context_file.enabled", "context_file.max_chars", "context_file.read_timeout",
    "doctor.live_probe_timeout", "timezone",
    "skills.external_dirs", "skills.index_desc_limit",
    # M3-5 예약 작업(cron)
    "cron.enabled", "cron.missed_policy", "cron.missed_grace_hours", "cron.max_parallel_jobs",
    "cron.default_mode", "cron.default_max_steps", "cron.default_max_budget_seconds",
    "cron.skip_when_over_budget", "cron.failure_pause_after", "cron.output_retention",
    # M3-1 반복 호출 가드(tool_loop_guardrails.*)
    "tool_loop_guardrails.warn_after.exact_failure", "tool_loop_guardrails.warn_after.same_tool_failure",
    "tool_loop_guardrails.warn_after.idempotent_no_progress",
    "tool_loop_guardrails.hard_stop_after.exact_failure", "tool_loop_guardrails.hard_stop_after.same_tool_failure",
    "tool_loop_guardrails.hard_stop_after.idempotent_no_progress",
    "tool_loop_guardrails.loop_caps.max_web_searches",
    # M3-1 실행 안전·프롬프트 규율(agent.*)
    "agent.task_completion_guidance", "agent.tool_use_enforcement", "agent.execution_guidance",
    "agent.verify_on_stop", "agent.parallel_tool_call_guidance", "agent.max_verify_nudges", "agent.max_steps",
    "agent.run_budget_seconds", "agent.api_max_retries", "agent.empty_response_guard",
    "agent.budget_warning_ratio", "agent.clarify_timeout",
    # M3-2 보안·승인·기억·정리·출력(M3-2 계획 D1~D8)
    "security.website_blocklist", "security.redact_phone_numbers",
    "approvals.deny", "command_allowlist", "shell_autonomy_prefixes",
    "memory.nudge_interval", "memory.memory_char_limit",
    "sessions.auto_prune", "sessions.retention_days", "sessions.min_interval_hours",
    "web.cache_enabled", "web.cache_ttl_minutes",
    "compression.protect_first_n", "compression.min_tail_user_messages", "compression.max_attempts",
    "tool_output.max_chars", "tool_output.max_lines", "tool_output.max_line_chars",
    "logging.level", "logging.max_size_mb", "logging.backup_count",
    # M3-3 최종 답변 스트리밍 · 스킬 큐레이터
    "streaming.enabled", "streaming.edit_interval", "streaming.buffer_threshold", "streaming.cursor",
    "curator.enabled", "curator.interval_hours", "curator.min_idle_hours",
    "curator.stale_after_days", "curator.archive_after_days", "curator.archive_ttl_days",
    "curator.backup.enabled", "curator.backup.keep",
    # M3-7 추론 강도 · 이미지·파일 첨부 · 로컬 LLM 감지 · 업데이트 확인 · 자율 목표 모드
    "llm.reasoning_level",
    "agent.image_input_mode", "vision.embed_target_bytes", "vision.replay_recent_images",
    "attachments.max_images", "attachments.max_files", "attachments.max_file_mb", "attachments.max_file_chars",
    "local_runtime.enabled", "local_runtime.detect_ports",
    "updates.check", "updates.repo",
    "goals.max_turns", "goals.max_minutes",
    # M3-11 표시 개선 · 타이핑 지연(B8·S7)
    "human_delay.enabled", "human_delay.min_ms", "human_delay.max_ms",
    "display.timestamps", "display.friendly_tool_labels", "display.show_cost",
    # M4-2 S급 잔여 6종 — 붙여넣기 접기 · 칩 묶기 · 턴 요약 · 인자 미리보기 · 완료 알림음
    "display.paste_collapse", "display.paste_collapse_lines", "display.paste_collapse_chars",
    "display.tool_progress_grouping", "display.turn_summary", "display.tool_preview_length",
    "display.bell_on_complete", "display.bell_volume",
    # M4-5 일반 사용자 모드 / 개발자 모드 — 118개 세부 설정과 별개인 모드 스위치(총 119키)
    "ui.mode",
    # v0.8.1: 사이드바 바로가기 · PTT 음성 제어 · Drive 화면 조작
    "ui.sidebar_shortcuts",
    "voice.ptt_enabled", "voice.mode", "voice.hotkey", "voice.stt_backend",
    "voice.live_preview", "voice.confirm_danger", "voice.overlay_enabled",
    "voice.ai_fallback", "voice.close_to_tray", "drive.enabled",
    # v0.8.2: PC 마이크 선택
    "voice.input_device",
    # v0.8.4: 로컬 Whisper 모델 선택(Small/Large) · Drive·음성 명령 전용 빠른 모델
    "voice.local_model", "drive.fast_model",
    # v0.9.0: 말하는 중간 글자 미리 보기(auto/on/off) · 짧은 확인음 TTS(기본 꺼짐)
    "voice.live_preview_partial", "voice.alarm_enabled", "voice.tts_ack_enabled",
})
# M3-2 목록 설정 — 문자열 목록(공백 정리, 빈 항목 제거)
LIST_SETTING_KEYS = frozenset({"approvals.deny", "command_allowlist", "skills.external_dirs", "shell_autonomy_prefixes",
                               "ui.sidebar_shortcuts"})  # v0.8.1: 사이드바 바로가기(최대 4개)
SIDEBAR_SHORTCUT_IDS = ("usage", "soul", "kb", "skills", "cron")
LOG_LEVELS = ("debug", "info", "warning", "error")
AUX_SETTING_KEYS = frozenset(f"auxiliary.{slot}" for slot in registry.AUX_SLOTS)
# M3-1 숫자 설정(음수 불가) — run_budget_seconds·budget_warning_ratio 는 소수 허용
NUMBER_SETTING_KEYS = frozenset({
    "ocr.max_pages",   # v0.5.0 확장 1차(1~100)
    "tool_loop_guardrails.warn_after.exact_failure", "tool_loop_guardrails.warn_after.same_tool_failure",
    "tool_loop_guardrails.warn_after.idempotent_no_progress",
    "tool_loop_guardrails.hard_stop_after.exact_failure", "tool_loop_guardrails.hard_stop_after.same_tool_failure",
    "tool_loop_guardrails.hard_stop_after.idempotent_no_progress",
    "tool_loop_guardrails.loop_caps.max_web_searches",
    "agent.max_verify_nudges", "agent.run_budget_seconds", "agent.api_max_retries",
    "agent.budget_warning_ratio", "agent.clarify_timeout", "agent.max_steps",
    "memory.nudge_interval", "memory.memory_char_limit",
    "sessions.retention_days", "sessions.min_interval_hours",
    "web.cache_ttl_minutes",
    "compression.protect_first_n", "compression.min_tail_user_messages", "compression.max_attempts",
    "tool_output.max_chars", "tool_output.max_lines", "tool_output.max_line_chars",
    "logging.max_size_mb", "logging.backup_count",
    "streaming.buffer_threshold", "streaming.edit_interval",
    "curator.interval_hours", "curator.min_idle_hours", "curator.stale_after_days",
    "curator.archive_after_days", "curator.archive_ttl_days", "curator.backup.keep",
    # M3-4
    "context_file.max_chars", "context_file.read_timeout", "doctor.live_probe_timeout", "skills.index_desc_limit",
    # M3-5 cron
    "cron.missed_grace_hours", "cron.max_parallel_jobs", "cron.default_max_steps",
    "cron.default_max_budget_seconds", "cron.failure_pause_after", "cron.output_retention",
    # M3-7 첨부·추론·자율 목표
    "vision.embed_target_bytes", "vision.replay_recent_images",
    "attachments.max_images", "attachments.max_files", "attachments.max_file_mb", "attachments.max_file_chars",
    "goals.max_turns", "goals.max_minutes",
    # M3-11
    "human_delay.min_ms", "human_delay.max_ms",
    # M4-2
    "display.paste_collapse_lines", "display.paste_collapse_chars",
    "display.tool_preview_length", "display.bell_volume",
})
FLOAT_SETTING_KEYS = frozenset({"agent.run_budget_seconds", "agent.budget_warning_ratio", "streaming.edit_interval",
                                "context_file.read_timeout"})
BOOL_SETTING_KEYS = frozenset({
    "llm.auto_fallback", "ocr.enabled",
    "agent.task_completion_guidance", "agent.tool_use_enforcement", "agent.execution_guidance",
    "agent.verify_on_stop", "agent.parallel_tool_call_guidance", "agent.empty_response_guard",
    "security.redact_phone_numbers", "sessions.auto_prune", "web.cache_enabled",
    "streaming.enabled", "curator.enabled", "curator.backup.enabled",
    "context_file.enabled", "title.auto",
    "cron.enabled", "cron.skip_when_over_budget",
    "local_runtime.enabled", "updates.check", "browser.enabled",
    "human_delay.enabled", "display.timestamps", "display.friendly_tool_labels", "display.show_cost",
    "display.paste_collapse", "display.tool_progress_grouping", "display.turn_summary",
    "display.bell_on_complete",
    # v0.8.1
    "voice.ptt_enabled", "voice.live_preview", "voice.confirm_danger", "voice.overlay_enabled",
    "voice.ai_fallback", "voice.close_to_tray", "drive.enabled",
    # v0.8.2: PC 마이크 선택
    "voice.input_device",
    # v0.9.0: 짧은 확인음 TTS(기본 꺼짐)
    "voice.alarm_enabled", "voice.tts_ack_enabled",
})
APPROVAL_MODES = ("smart", "ask", "yolo", "readonly", "approve", "autonomy")  # approve/autonomy=옛 별칭
UI_MODES = ("simple", "developer")
BROWSER_DEFAULT_CHOICES = ("edge", "chrome")


def _provider_error(exc: ProviderError, status: int = 502) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": "provider_error", "message": exc.message, "kind": exc.kind}})


def _allowed_key(key: str) -> bool:
    if key in USER_SETTING_KEYS:
        return True
    if key.startswith("providers.") and key.endswith(".base_url"):
        pid = key[len("providers."):-len(".base_url")]
        return pid in registry.PROVIDERS
    return False


def _ensure_provider(provider_id: str) -> None:
    if provider_id not in registry.PROVIDERS:
        raise HTTPException(404, "알 수 없는 AI 공급자입니다.")


def register(app: FastAPI, settings: Settings) -> None:
    def vault() -> Vault:
        return Vault(settings.data_dir / "vault.dat")

    def composer_state(conn) -> dict:
        """컴포저 도구 칩(추론·첨부·자율 목표)이 쓰는 계산 값(M3-7)."""
        target = registry.default_target(conn) or {}
        pid, model = target.get("provider"), target.get("model")
        lim = attachments.limits(conn)
        goal_lim = goals.config_from(lambda key, default: repo.get_setting(conn, key, default))
        bstate = goals.budget_state(conn)
        reasoning_state = registry.reasoning_support(conn, pid, model)
        return {
            "reasoning": {"level": reasoning_params.normalize(repo.get_setting(conn, "llm.reasoning_level", "auto")),
                          **reasoning_state},
            "image": {"mode": lim["image_mode"], "model_vision": registry.supports_vision(conn, pid, model)},
            "attach": {"max_images": lim["max_images"], "max_files": lim["max_files"],
                       "max_file_mb": lim["max_file_mb"], "max_file_chars": lim["max_file_chars"],
                       "embed_target_bytes": lim["embed_target_bytes"], "image_max_bytes": attachments.IMAGE_MAX_BYTES},
            "goal": {"max_turns": goal_lim["max_turns"], "max_minutes": goal_lim["max_minutes"],
                     "used_pct": bstate.get("used_pct"), "used_krw": bstate.get("used_krw"),
                     "cap_krw": bstate.get("cap_krw")},
        }

    def snapshot(conn) -> dict:
        values = repo.all_settings(conn)
        user = {k: v for k, v in values.items() if _allowed_key(k)}
        user.setdefault("ui.mode", "simple")  # M4-5: 기본값은 일반 사용자 모드
        user.setdefault("ui.sidebar_shortcuts", ["usage", "soul"])  # v0.8.1: 사이드바 기본 바로가기 2개
        user.setdefault("voice.ptt_enabled", False)
        user.setdefault("voice.mode", "ptt")
        user.setdefault("voice.hotkey", "")
        user.setdefault("voice.stt_backend", "openai")
        user.setdefault("voice.live_preview", True)
        user.setdefault("voice.confirm_danger", True)
        user.setdefault("voice.overlay_enabled", True)
        user.setdefault("voice.ai_fallback", True)
        user.setdefault("voice.close_to_tray", True)
        user.setdefault("drive.enabled", True)
        user.setdefault("voice.input_device", "")
        user.setdefault("voice.local_model", "small")  # v0.8.4: small | large
        user.setdefault("drive.fast_model", None)      # v0.8.4: null 또는 {provider, model}
        user.setdefault("voice.live_preview_partial", "auto")  # v0.9.0: auto | on | off
        if "voice.alarm_enabled" not in user and "voice.tts_ack_enabled" in user:
            # v0.9.3: 예전 '짧은 확인음' 설정값을 작은 알람음 설정으로 이어받는다
            legacy_val = user.get("voice.tts_ack_enabled")
            user["voice.alarm_enabled"] = (legacy_val.strip().lower() not in ("0", "false", "off", "no", "")
                                           if isinstance(legacy_val, str) else bool(legacy_val))
        user.setdefault("voice.alarm_enabled", True)           # v0.9.3: 작은 알람음(기본 켜짐)
        user.setdefault("voice.tts_ack_enabled", user["voice.alarm_enabled"])  # 예전 키 호환
        user.setdefault("browser.default_browser", "edge")  # v0.5.4: 기본 브라우저(Edge 1순위)
        if not str(user.get("updates.repo") or "").strip():
            user["updates.repo"] = updates.DEFAULT_REPO  # 빈 값 저장분도 기본 배포 저장소로 해석
        return {"settings": user, "providers": registry.providers_public(conn, vault()),
                "composer": composer_state(conn), "version": __version__}

    @app.get("/api/settings")
    async def get_settings():
        conn = connect(settings.db_path)
        try:
            if not repo.get_setting(conn, "theme"):
                pass
            return snapshot(conn)
        finally:
            conn.close()

    @app.put("/api/settings")
    async def put_settings(payload: dict):
        if not isinstance(payload, dict) or not payload:
            raise HTTPException(422, "바꿀 설정이 없습니다.")
        conn = connect(settings.db_path)
        try:
            pending_updates: dict = {}
            for key, value in payload.items():
                if not _allowed_key(key):
                    raise HTTPException(422, f"바꿀 수 없는 설정입니다: {key}")
                if key == "llm.provider" and value not in registry.PROVIDERS:
                    raise HTTPException(422, "알 수 없는 AI 공급자입니다.")
                if key == "llm.aux_model" and value is not None:
                    if not isinstance(value, dict) or value.get("provider") not in registry.PROVIDERS or not str(value.get("model") or "").strip():
                        raise HTTPException(422, "보조 모델은 {provider, model} 형식이어야 합니다.")
                if key in AUX_SETTING_KEYS and value is not None:
                    if not isinstance(value, dict) or value.get("provider") not in registry.PROVIDERS or not str(value.get("model") or "").strip():
                        raise HTTPException(422, f"{key} 는 null 이거나 {{provider, model}} 형식이어야 합니다.")
                    value = {"provider": str(value["provider"]), "model": str(value["model"]).strip()}
                if key == "drive.fast_model" and value is not None:
                    if not isinstance(value, dict) or value.get("provider") not in registry.PROVIDERS or not str(value.get("model") or "").strip():
                        raise HTTPException(422, "drive.fast_model 은 null 이거나 {provider, model} 형식이어야 합니다.")
                    value = {"provider": str(value["provider"]), "model": str(value["model"]).strip()}
                if key == "llm.fallback_models":
                    if value is None:
                        value = []
                    if not isinstance(value, list):
                        raise HTTPException(422, "폴백 모델 목록은 [{provider, model}, …] 목록이어야 합니다.")
                    cleaned: list[dict] = []
                    for item in value:
                        if (not isinstance(item, dict) or item.get("provider") not in registry.PROVIDERS
                                or not str(item.get("model") or "").strip()):
                            raise HTTPException(422, "폴백 모델은 {provider, model} 형식이어야 합니다.")
                        target = {"provider": str(item["provider"]), "model": str(item["model"]).strip()}
                        if target not in cleaned:
                            cleaned.append(target)
                    if len(cleaned) > registry.MAX_FALLBACK_MODELS:
                        raise HTTPException(422, f"폴백 모델은 최대 {registry.MAX_FALLBACK_MODELS}개까지 넣을 수 있어요.")
                    value = cleaned
                if key == "llm.auto_fallback_order":
                    # v0.5.0: 개발자 모드 자동 폴백 순서 — null 이거나 {공급자ID: [모델ID, …]}
                    if value is None:
                        pass
                    elif not isinstance(value, dict):
                        raise HTTPException(422, "자동 폴백 순서는 {공급자ID: [모델ID, …]} 형식이어야 합니다.")
                    else:
                        order_clean: dict[str, list[str]] = {}
                        for pid, items in value.items():
                            if pid not in registry.PROVIDERS or not isinstance(items, list):
                                raise HTTPException(422, "자동 폴백 순서에 알 수 없는 공급자가 있거나 목록이 아니에요.")
                            models: list[str] = []
                            for m in items:
                                if not isinstance(m, str) or not m.strip():
                                    raise HTTPException(422, "자동 폴백 순서의 모델은 문자열이어야 합니다.")
                                if m.strip() not in models:
                                    models.append(m.strip())
                            if len(models) > 5:
                                raise HTTPException(422, "자동 폴백 순서는 공급자당 5개까지 정할 수 있어요.")
                            if models:
                                order_clean[str(pid)] = models
                        value = order_clean or None
                if key == "timezone":
                    if not isinstance(value, str) or not value.strip():
                        raise HTTPException(422, "시간대는 IANA 이름(예: Asia/Seoul)이어야 합니다.")
                    try:
                        ZoneInfo(value.strip())
                    except (ZoneInfoNotFoundError, ValueError):
                        raise HTTPException(422, "알 수 없는 시간대예요. IANA 이름(예: Asia/Seoul)으로 적어 주세요.") from None
                    value = value.strip()
                if key == "approval_mode":
                    if value not in APPROVAL_MODES:
                        raise HTTPException(422, "승인 모드는 smart / ask / yolo / readonly 중 하나여야 합니다.")
                    value = policy.normalize_mode(value)
                if key == "ui.mode":
                    if not isinstance(value, str) or value not in UI_MODES:
                        raise HTTPException(422, "화면 모드는 simple(일반) 또는 developer(개발자) 중 하나여야 합니다.")
                if key == "browser.default_browser":
                    if not isinstance(value, str) or value.strip().lower() not in BROWSER_DEFAULT_CHOICES:
                        raise HTTPException(422, "기본 브라우저는 edge 또는 chrome 중 하나여야 합니다.")
                    value = value.strip().lower()
                if key == "cron.missed_policy" and value not in ("once", "skip"):
                    raise HTTPException(422, "놓친 예약 처리는 once(1회 보완) 또는 skip(건너뛰기) 중 하나여야 합니다.")
                if key == "cron.default_mode" and value not in ("readonly", "autonomy"):
                    raise HTTPException(422, "예약 기본 실행 모드는 readonly 또는 autonomy 중 하나여야 합니다.")
                if key == "skill_save_mode" and value not in ("auto", "ask"):
                    raise HTTPException(422, "스킬 저장 방식은 auto(자동) 또는 ask(물어보고 저장)여야 합니다.")
                if key == "memory_save_mode" and value not in ("auto", "ask"):
                    raise HTTPException(422, "기억 저장 방식은 auto(자동) 또는 ask(물어보고 저장)여야 합니다.")
                if key == "approval_ttl_s":
                    try:
                        ttl = int(value)
                    except (TypeError, ValueError):
                        raise HTTPException(422, "승인 만료 시간은 초 단위 숫자여야 합니다.") from None
                    if not (1 <= ttl <= 3600):
                        raise HTTPException(422, "승인 만료 시간은 1초~3600초 사이여야 합니다.")
                    value = ttl
                if key == "allowed_folders":
                    if not isinstance(value, list):
                        raise HTTPException(422, "허용 폴더는 목록이어야 합니다.")
                    value = [str(v) for v in value if str(v).strip()]
                if key == "security.website_blocklist":
                    if not isinstance(value, dict):
                        raise HTTPException(422, "사이트 차단 목록은 {enabled, domains} 객체여야 합니다.")
                    enabled = value.get("enabled", True)
                    if not isinstance(enabled, bool):
                        raise HTTPException(422, "차단 목록의 enabled 는 true/false 여야 합니다.")
                    domains = value.get("domains", [])
                    if not isinstance(domains, list):
                        raise HTTPException(422, "차단 도메인(domains)은 목록이어야 합니다.")
                    value = {"enabled": enabled, "domains": web_policy.clean_domains(domains)}
                if key in LIST_SETTING_KEYS:
                    if not isinstance(value, list):
                        raise HTTPException(422, f"{key} 는 목록이어야 합니다.")
                    value = [" ".join(str(v).split()) for v in value if str(v).strip()]
                    if key == "ui.sidebar_shortcuts":
                        cleaned_shortcuts: list[str] = []
                        for item in value:
                            if item not in SIDEBAR_SHORTCUT_IDS:
                                raise HTTPException(422, "사이드바에는 사용량·말투·성격·내 자료·스킬·예약만 넣을 수 있어요.")
                            if item not in cleaned_shortcuts:
                                cleaned_shortcuts.append(item)
                        if len(cleaned_shortcuts) > 4:
                            raise HTTPException(422, "사이드바 바로가기는 최대 4개까지 넣을 수 있어요.")
                        value = cleaned_shortcuts
                    if key == "skills.external_dirs":
                        deduped: list[str] = []
                        for item in value:
                            if item not in deduped:
                                deduped.append(item)
                        if len(deduped) > 5:
                            raise HTTPException(422, "외부 스킬 폴더는 최대 5개까지 넣을 수 있어요.")
                        value = deduped
                    if key == "shell_autonomy_prefixes":
                        # M3-6 A: 자율 모드에서 승인 없이 실행할 명령 접두어(첫 단어). 연결·리다이렉트 문자는 넣을 수 없다.
                        cleaned_prefixes: list[str] = []
                        for item in value:
                            prefix = item.lower()
                            if len(prefix) > 40 or not prefix or any(ch in prefix for ch in ("|", ";", "&", ">", "<", "`", "$")) or any(ord(ch) < 32 for ch in prefix):
                                raise HTTPException(422, "명령 접두어는 40자 이하의 첫 단어여야 하고 연결·리다이렉트 문자를 넣을 수 없어요.")
                            if prefix not in cleaned_prefixes:
                                cleaned_prefixes.append(prefix)
                        if len(cleaned_prefixes) > 50:
                            raise HTTPException(422, "명령 접두어는 최대 50개까지 넣을 수 있어요.")
                        value = cleaned_prefixes
                # ── M3-7 ──
                if key == "llm.reasoning_level" and value not in reasoning_params.LEVELS:
                    raise HTTPException(422, "추론 강도는 auto / low / medium / high / ultra / max 중 하나여야 합니다.")
                if key == "agent.image_input_mode" and value not in ("auto", "on", "off"):
                    raise HTTPException(422, "이미지 입력 모드는 auto / on / off 중 하나여야 합니다.")
                if key == "updates.repo":
                    value = str(value or "").strip()
                    if value and not updates.valid_repo(value):
                        raise HTTPException(422, "업데이트 저장소는 owner/repo 형식이어야 합니다(예: owner/broccoli).")
                if key == "local_runtime.detect_ports":
                    if not isinstance(value, str):
                        raise HTTPException(422, "감지 포트는 쉼표로 구분한 문자열이어야 합니다(예: 11434,1234).")
                    try:
                        value = ",".join(str(port) for port in local_runtime.parse_ports(value))
                    except ValueError as exc:
                        raise HTTPException(422, str(exc)) from None
                if key == "logging.level":
                    if str(value).lower() not in LOG_LEVELS:
                        raise HTTPException(422, "로그 수준은 debug / info / warning / error 중 하나여야 합니다.")
                    value = str(value).lower()
                if key == "streaming.cursor":
                    if not isinstance(value, str) or len(value) > 8:
                        raise HTTPException(422, "스트리밍 커서는 8글자 이하 문자열이어야 합니다.")
                    value = value or "▉"
                if key == "voice.mode" and value not in ("ptt", "always"):
                    raise HTTPException(422, "음성 모드는 ptt(누르고 말하기) 또는 always(상시 듣기) 중 하나여야 합니다.")
                if key == "voice.local_model" and value not in ("small", "large"):
                    raise HTTPException(422, "로컬 음성 모델은 small 또는 large 중 하나여야 합니다.")
                if key == "voice.stt_backend" and value not in ("openai", "local"):
                    raise HTTPException(422, "음성 인식 방식은 openai 또는 local 중 하나여야 합니다.")
                if key == "voice.hotkey":
                    raw_hotkey = str(value or "").strip().lower()
                    if raw_hotkey:
                        from ..core import win_hooks as _win_hooks
                        check = _win_hooks.validate_hotkey(raw_hotkey)
                        if not check.get("ok"):
                            raise HTTPException(422, str(check.get("message") or "쓸 수 없는 단축키예요."))
                        raw_hotkey = str(check.get("hotkey") or raw_hotkey)
                    value = raw_hotkey
                if key == "voice.ptt_enabled" and value is True:
                    from ..core import win_hooks as _win_hooks
                    hk = payload.get("voice.hotkey") if "voice.hotkey" in payload else pending_updates.get(
                        "voice.hotkey", repo.get_setting(conn, "voice.hotkey", ""))
                    if not hk or not _win_hooks.validate_hotkey(str(hk)).get("ok"):
                        raise HTTPException(422, "전역 단축키를 먼저 정해 주세요.")
                if key in BOOL_SETTING_KEYS and not isinstance(value, bool):
                    raise HTTPException(422, f"{key} 는 true/false 여야 합니다.")
                if key in NUMBER_SETTING_KEYS:
                    if isinstance(value, bool):
                        raise HTTPException(422, f"{key} 는 숫자여야 합니다.")
                    try:
                        number = float(value)
                    except (TypeError, ValueError):
                        raise HTTPException(422, f"{key} 는 숫자여야 합니다.") from None
                    if number < 0:
                        raise HTTPException(422, f"{key} 는 0 이상이어야 합니다.")
                    if key == "agent.budget_warning_ratio" and not (0 < number < 1):
                        raise HTTPException(422, "단계 경고 비율은 0과 1 사이여야 합니다.")
                    if key == "agent.max_steps":
                        if not float(number).is_integer() or not (1 <= number <= 100):
                            raise HTTPException(422, "최대 단계 수는 1~100 사이의 정수여야 합니다.")
                        value = int(number)
                    if key == "doctor.live_probe_timeout" and not (1 <= number <= 60):
                        raise HTTPException(422, "실측 타임아웃은 1초~60초 사이여야 합니다.")
                    if key == "skills.index_desc_limit" and not (10 <= number <= 200):
                        raise HTTPException(422, "스킬 설명 길이는 10~200자 사이여야 합니다.")
                    if key == "ocr.max_pages":
                        if not float(number).is_integer() or not (1 <= number <= 100):
                            raise HTTPException(422, "OCR 최대 페이지는 1~100 사이의 정수여야 합니다.")
                        value = int(number)
                    if key == "context_file.read_timeout" and number <= 0:
                        raise HTTPException(422, "지침 파일 읽기 타임아웃은 0보다 커야 합니다.")
                    if key == "cron.missed_grace_hours" and not (1 <= number <= 168):
                        raise HTTPException(422, "놓친 예약 유예 시간은 1~168시간 사이여야 합니다.")
                    if key == "cron.max_parallel_jobs" and not (1 <= number <= 5):
                        raise HTTPException(422, "동시 예약 실행 수는 1~5 사이여야 합니다.")
                    if key == "cron.default_max_steps" and not (1 <= number <= 20):
                        raise HTTPException(422, "예약 기본 최대 단계는 1~20 사이여야 합니다.")
                    if key == "cron.default_max_budget_seconds" and not (0 <= number <= 3600):
                        raise HTTPException(422, "예약 기본 최대 실행 시간은 0~3600초 사이여야 합니다.")
                    if key == "cron.failure_pause_after" and not (0 <= number <= 20):
                        raise HTTPException(422, "연속 실패 자동 일시정지 횟수는 0~20 사이여야 합니다.")
                    if key == "cron.output_retention" and not (5 <= number <= 200):
                        raise HTTPException(422, "예약 실행 기록 보관 수는 5~200 사이여야 합니다.")
                    # M3-7
                    if key == "vision.embed_target_bytes" and not (65536 <= number <= 1048576):
                        raise HTTPException(422, "이미지 첨부 목표 용량은 64KB~1024KB(65536~1048576바이트) 사이여야 합니다.")
                    if key == "vision.replay_recent_images" and not (1 <= number <= 10):
                        raise HTTPException(422, "다시 보낼 최근 이미지 수는 1~10 사이여야 합니다.")
                    if key == "attachments.max_images" and not (1 <= number <= 8):
                        raise HTTPException(422, "메시지당 최대 이미지 수는 1~8 사이여야 합니다.")
                    if key == "attachments.max_files" and not (0 <= number <= 10):
                        raise HTTPException(422, "메시지당 최대 파일 수는 0~10 사이여야 합니다.")
                    if key == "attachments.max_file_mb" and not (1 <= number <= 100):
                        raise HTTPException(422, "파일 최대 용량은 1~100MB 사이여야 합니다.")
                    if key == "attachments.max_file_chars" and not (2000 <= number <= 100000):
                        raise HTTPException(422, "파일당 글자 수 상한은 2,000~100,000자 사이여야 합니다.")
                    if key == "goals.max_turns" and not (3 <= number <= 50):
                        raise HTTPException(422, "자율 목표 최대 턴은 3~50 사이여야 합니다.")
                    if key == "goals.max_minutes" and not (1 <= number <= 120):
                        raise HTTPException(422, "자율 목표 최대 시간은 1~120분 사이여야 합니다.")
                    # M3-11 타이핑 지연(ms)
                    if key == "human_delay.min_ms" and not (0 <= number <= 5000):
                        raise HTTPException(422, "타이핑 지연 최소 시간은 0~5000ms 사이여야 합니다.")
                    if key == "human_delay.max_ms" and not (0 <= number <= 8000):
                        raise HTTPException(422, "타이핑 지연 최대 시간은 0~8000ms 사이여야 합니다.")
                    # M4-2 S급 잔여 6종
                    if key == "display.paste_collapse_lines" and not (4 <= number <= 60):
                        raise HTTPException(422, "긴 붙여넣기 접기 줄 수는 4~60줄 사이여야 합니다.")
                    if key == "display.paste_collapse_chars" and not (200 <= number <= 20000):
                        raise HTTPException(422, "긴 붙여넣기 접기 글자 수는 200~20,000자 사이여야 합니다.")
                    if key == "display.tool_preview_length" and number != 0 and not (20 <= number <= 300):
                        raise HTTPException(422, "도구 인자 미리보기 길이는 0(제한 없음) 또는 20~300자 사이여야 합니다.")
                    if key == "display.bell_volume" and not (0 <= number <= 100):
                        raise HTTPException(422, "완료 알림음 볼륨은 0~100 사이여야 합니다.")
                    if key in ("human_delay.min_ms", "human_delay.max_ms"):
                        other_key = "human_delay.max_ms" if key == "human_delay.min_ms" else "human_delay.min_ms"
                        other_default = 2500 if other_key == "human_delay.max_ms" else 800
                        other_raw = payload.get(other_key)
                        if other_raw is None:
                            other_raw = repo.get_setting(conn, other_key, other_default)
                        try:
                            other_num = float(other_raw)
                        except (TypeError, ValueError):
                            other_num = float(other_default)
                        lo, hi = (number, other_num) if key == "human_delay.min_ms" else (other_num, number)
                        if lo > hi:
                            raise HTTPException(422, "타이핑 지연 최소 시간(ms)은 최대 시간(ms)보다 클 수 없어요.")
                    value = number if key in FLOAT_SETTING_KEYS else int(number)
                pending_updates[key] = value
            # 모든 키 검증을 통과한 뒤에만 단일 트랜잭션으로 저장한다(중간 422 로 부분 저장되지 않게).
            repo.set_settings_bulk(conn, pending_updates)
            if "security.redact_phone_numbers" in pending_updates:
                set_phone_masking(bool(pending_updates["security.redact_phone_numbers"]))  # 켜고 끄는 즉시 적용
            if "timezone" in pending_updates:
                cron.recompute_next_runs(conn)  # M3-5: 시간대가 바뀌면 예약들의 다음 실행 시각을 다시 계산
            return snapshot(conn)
        finally:
            conn.close()

    @app.get("/api/doctor")
    def run_doctor(live: bool = False):
        """상태 진단(M3-4 D5) — 기본은 로컬 점검만. live=1 이면 주 공급자에 실제 연결 요청(타임아웃 doctor.live_probe_timeout)."""
        conn = connect(settings.db_path)
        try:
            return doctor.run(settings, conn, live=bool(live), vault=vault())
        finally:
            conn.close()

    # ── 외부 API 키(이름 있는 키) — 스킬의 http_request(key="이름")가 참조한다 (§6.6) ──
    NAMED_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,39}$")

    def _named_ref(name: str) -> str:
        return "named:" + name

    def _key_error(message: str, status: int = 422):
        return JSONResponse(status_code=status, content={"error": {
            "code": "validation_error" if status == 422 else "internal", "message": message}})

    @app.get("/api/keys")
    async def list_named_keys():
        v = vault()
        keys = []
        for full in v.names():
            if full.startswith("named:"):
                name = full[len("named:"):]
                keys.append({"name": name, "last4": v.last4(full) or ""})
        return {"keys": keys, "count": len(keys)}

    @app.post("/api/keys")
    async def save_named_key(payload: dict):
        body = payload or {}
        name = str(body.get("name") or "").strip()
        value = str(body.get("value") or "").strip()
        if not NAMED_KEY_RE.match(name):
            return _key_error("키 이름은 영문으로 시작하고 영문·숫자·_·- 만 쓸 수 있어요(최대 40자).")
        if not value:
            return _key_error("키 값을 입력해 주세요.")
        if len(value) > 4000:
            return _key_error("키 값이 너무 길어요(최대 4000자).")
        try:
            v = vault()
            v.set(_named_ref(name), value)
            last4 = v.last4(_named_ref(name)) or value[-4:]
        except (VaultError, ValueError) as exc:
            return _key_error(str(exc), 500)
        return JSONResponse(status_code=201, content={"ok": True, "key": {"name": name, "last4": last4}})

    @app.delete("/api/keys/{name}")
    async def delete_named_key(name: str):
        if not NAMED_KEY_RE.match(name):
            return _key_error("키 이름이 올바르지 않아요.")
        try:
            deleted = vault().delete(_named_ref(name))
        except VaultError as exc:
            return _key_error(str(exc), 500)
        if not deleted:
            return JSONResponse(status_code=404, content={"error": {"code": "not_found", "message": "그 이름의 외부 API 키가 없어요."}})
        return {"ok": True, "deleted": True, "name": name}

    @app.post("/api/providers/gemini/quick-setup")
    async def gemini_quick_setup_route(payload: dict):
        """v0.5.0: Google Gemini 1분 시작 — 키 검증 · 저장 · 기본 모델(메인·보조) 자동 설정.

        v0.6.0: body.mode = 'free' | 'full'(기본 full). free 는 최신 flash-lite 를 메인·보조로.
        """
        body = payload or {}
        mode = str(body.get("mode") or "full").strip().lower()
        if mode not in ("free", "full"):
            raise HTTPException(422, "mode 는 free 또는 full 중 하나여야 합니다.")
        conn = connect(settings.db_path)
        try:
            api_key = str(body.get("api_key") or "").strip()
            try:
                return registry.gemini_quick_setup(conn, vault(), api_key, mode=mode)
            except VaultError as exc:
                return {"ok": False, "kind": "vault", "message": str(exc), "latency_ms": 0, "count": 0}
        finally:
            conn.close()

    @app.post("/api/providers/{provider_id}/key")
    async def save_key(provider_id: str, payload: dict):
        _ensure_provider(provider_id)
        body = payload or {}
        api_key = str(body.get("api_key") or "").strip()
        # v0.5.8: AI Studio 목록의 줄임 표시(…)를 그대로 붙여넣은 키는 전체 키를 복사하도록 안내
        if provider_id == "gemini" and registry.looks_like_truncated_gemini_key(api_key):
            raise HTTPException(422, registry.GEMINI_KEY_TRUNCATED_MSG)
        if len(api_key) < 8:
            raise HTTPException(422, "API 키가 너무 짧아요. 키를 다시 확인해 주세요.")
        try:
            vault().set(registry.key_ref(provider_id), api_key)
        except VaultError as exc:
            raise HTTPException(409, str(exc)) from None
        result = {"ok": True, "has_key": True, "last4": api_key[-4:]}
        # v0.6.0: Gemini 키 저장과 동시에 기본 모델(최신 비-lite flash + flash-lite)을 맞춰 둘 수 있다
        if provider_id == "gemini" and body.get("set_default") is True:
            conn = connect(settings.db_path)
            try:
                try:
                    models = registry.fetch_models(conn, vault(), "gemini")["models"]
                except (ProviderError, VaultError):
                    raw = repo.get_setting(conn, registry.cache_ref("gemini"))
                    raw_models = raw.get("models") if isinstance(raw, dict) else []
                    models = registry.filter_chat_models("gemini", raw_models or [])
                picked = registry.pick_gemini_models(models, mode="full")
                primary = {"provider": "gemini", "model": picked["primary"]}
                aux = {"provider": "gemini", "model": picked["aux"]}
                repo.set_setting(conn, "llm.provider", "gemini")
                repo.set_setting(conn, "llm.primary_model", primary)
                repo.set_setting(conn, "llm.aux_model", aux)
                result.update({"default_model_set": True, "primary": primary, "aux": aux})
            finally:
                conn.close()
        return result

    @app.delete("/api/providers/{provider_id}/key")
    async def delete_key(provider_id: str):
        _ensure_provider(provider_id)
        vault().delete(registry.key_ref(provider_id))
        return {"ok": True, "has_key": False}

    @app.get("/api/providers/{provider_id}/models")
    async def provider_models(provider_id: str, refresh: bool = False):
        conn = connect(settings.db_path)
        try:
            try:
                return registry.fetch_models(conn, vault(), provider_id, refresh=refresh)
            except VaultError as exc:
                return JSONResponse(status_code=502, content={"error": {"code": "provider_error", "message": str(exc), "kind": "auth"}})
            except ProviderError as exc:
                return _provider_error(exc)
        finally:
            conn.close()

    @app.get("/api/llm/fallback-chain")
    async def llm_fallback_chain():
        """v0.5.0 개발자 모드 — 현재 메인 모델 기준으로 실제 시도할 폴백 체인과 후보 목록."""
        conn = connect(settings.db_path)
        try:
            v = vault()
            chain = llm_fallback.resolve_chain(conn, v)
            primary = registry.default_target(conn)
            candidates: dict[str, dict] = {}
            for pid in registry.PROVIDER_ORDER:
                d = registry.PROVIDERS[pid]
                if not d.needs_key:
                    continue
                raw = repo.get_setting(conn, registry.cache_ref(pid))
                models_raw = raw.get("models") if isinstance(raw, dict) else None
                models = ([str(m.get("id")) for m in models_raw if isinstance(m, dict) and m.get("id")]
                          if isinstance(models_raw, list) else [])
                models = registry.filter_chat_models(pid, models)
                candidates[pid] = {"name": d.name, "has_key": bool(v.has(registry.key_ref(pid))), "models": models}
            return {
                "chain": chain,
                "primary": primary,
                "auto_fallback": llm_fallback.auto_fallback_enabled(conn),
                "auto_order": llm_fallback.auto_order(conn),
                "auto_ladder": (llm_fallback.auto_ladder(conn, primary["provider"], primary["model"]) if primary else []),
                "candidates": candidates,
            }
        finally:
            conn.close()

    @app.post("/api/providers/{provider_id}/test")
    async def provider_test(provider_id: str):
        conn = connect(settings.db_path)
        try:
            try:
                return registry.test_connection(conn, vault(), provider_id)
            except VaultError as exc:
                return {"ok": False, "kind": "auth", "message": str(exc), "latency_ms": 0, "sample": [], "count": 0}
            except ProviderError as exc:
                return {"ok": False, "kind": exc.kind, "message": exc.message, "latency_ms": 0, "sample": [], "count": 0}
        finally:
            conn.close()
