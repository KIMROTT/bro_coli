# hermes-agent 기능 감사 → 브로콜리 이식 후보 (2026-12-16)

> 대상: `https://github.com/nousresearch/hermes-agent` — 클론 커밋 `8742d763` (2026-12-15)
> 설정 원본: `hermes_cli/config_defaults.py` 의 `DEFAULT_CONFIG` (102개 최상위 섹션 · **1,014개 키**) + `cli-config.yaml.example` + 해당 구현 파일
> 기준: 브로콜리(`hermes-kr`) v0.1.0, DB 스키마 v6, 도구 10종, 테스트 186개, 설정 키 17개
> 부록: 전체 1,014키 판정표 → [`hermes-agent-settings-full.md`](hermes-agent-settings-full.md) / [`hermes-agent-settings-full.tsv`](hermes-agent-settings-full.tsv)

---

## 0. 한눈에

| 판정 | 키 수 | 뜻 |
|---|---:|---|
| **이식** | 88 | 거의 그대로(또는 설정 키 하나로) 브로콜리에 넣을 만함 |
| **변형** | 325 | 아이디어는 좋지만 브로콜리 구조(1인·로컬·BYOK·웹UI)에 맞게 재설계 |
| **있음** | 29 | 브로콜리에 이미 같은 기능이 있음 |
| **제외** | 572 | 범위 밖 (게이트웨이·메신저·멀티에이전트·CLI/TUI·서버 운영) |
| 합계 | 1,014 | |

> `변형` 325개는 대부분 `auxiliary`(작업별 보조 모델 슬롯, 139키) · `tts`/`stt`(69키) · `cron`(20키) 처럼 **기능 하나가 30~140키를 차지하는 묶음**이다. 기능 단위로 세면 실제 후보는 아래 S/A/B 3등급 30여 개다.

**추천 1순위 (S급, 반나절~하루면 끝나는 것)**
1. `tool_loop_guardrails` — 같은 도구 반복 호출 감지·경고·중단
2. 프롬프트 실행 규율 블록 4종 (`task_completion_guidance` · `tool_use_enforcement` · `execution_guidance` · `verify_on_stop`)
3. `memory.nudge_interval` + 기억 글자 상한
4. `security.website_blocklist` · `protected_instruction_files` · `redact_phone_numbers`
5. `approvals.deny` + `command_allowlist`(영구 허용) + `agent.clarify_timeout`(질문 카드 만료)
6. `sessions` 자동 정리(90일) · `web` 결과 캐시(20분) · `compression` 보호 구간
7. `display` 웹 UI 표시 8종(비용·시각·턴 요약·친근한 도구 라벨 …)

---

## 1. 브로콜리가 이미 가진 것 (매핑)

| hermes-agent 설정/기능 | 브로콜리 대응 | 상태 |
|---|---|---|
| `model`, `providers` | `llm.provider`·`llm.primary_model`·`providers.<id>.base_url` + DPAPI `vault.dat` | 있음 (키 6종) |
| `fallback_providers` | `llm.fallback_model` (1개) | 부분 — 목록으로 확장 여지 |
| `approvals.mode` / `approvals.timeout` | `approval_mode`(approve/autonomy/readonly) / `approval_ttl_s` | 있음 |
| `memory.*` | `MEMORY.md` + `memory_items`(FTS5) + `memory_save_mode` + reflection | 있음 (넛지·상한 설정은 없음) |
| `skills.*` | `skills/*.md` + `skill_versions`(v4) + `skill_save_mode` + 실패 3회 보강 제안 | 있음 (큐레이터 없음) |
| `compression.*` | `core/compression.py` — 최근 12개 유지, 6개+3,000자 넘으면 요약 | 있음 (임계가 고정값) |
| `checkpoints.*` | `file_checkpoints`(v3) — run 단위 fs_write/fs_delete 백업 + 되돌리기 + 승인 diff | 있음 (보관 상한·정리 없음) |
| `web.*` | `web.py` 검색 체인(keenable→Bing→DDG) + 추출 체인(direct→keenable→Jina) | 있음 (캐시 없음) |
| `mcp.*` | `mcp_servers`/`mcp_tools`(v6), stdio+http, 도구 기본 꺼짐·읽기/쓰기 등급 | 있음 |
| `sessions` 검색·내보내기 | `messages_fts`(v5), Ctrl+K 검색, zip 내보내기·백업/복원 | 있음 (자동 정리 없음) |
| `onboarding` | 자체 5단계 마법사(언어·데이터 폴더·테마 포함) | 있음 |
| `file_read_max_chars`, `terminal.timeout` | `fs_read` MAX_READ=20,000 / `shell_exec` timeout | 있음 |
| `auxiliary.compression`·`title_generation` | `llm.aux_model` (reflection·압축·제목이 공유) | 있음 (작업별 분리는 없음) |
| `display.inline_diffs`, `memory_notifications` | 승인 카드 diff 미리보기, "기억에 저장했어요" 노트 | 있음 |
| `streaming.*` | SSE는 있으나 **최종 답변 토큰 스트리밍은 미연결** (PROGRESS 남은 일) | 없음 |
| `curator.*` | (PROGRESS "선택"으로 남긴 항목) | 없음 |

---

## 2. S급 — 거의 그대로 넣을 수 있음

### S1. `tool_loop_guardrails` — 반복 호출 감지·경고·중단 ★최우선
- **Hermes가 하는 일** (`agent/tool_guardrails.py`): 도구 호출을 관찰해 세 가지 반복을 센다 — ① 정확히 같은 호출 실패 ② 같은 도구 연속 실패 ③ 읽기 전용 도구가 같은 결과로 무진행. 임계를 넘으면 **도구 결과 안에 "너는 이 호출을 N번 했다. 방법을 바꾸거나 답하라"는 안내를 붙여**(steer) 모델이 스스로 벗어나게 하고, 더 넘으면 하드스톱(선택, 기본 꺼짐).
  - 경고: `warn_after.exact_failure 2` / `same_tool_failure 3` / `idempotent_no_progress 2`
  - 중단: `hard_stop_after.exact_failure 5` / `same_tool_failure 8` / `idempotent_no_progress 5`
  - 캡: `loop_caps.max_web_searches 50`
- **브로콜리 현황**: `prompts.HARD_RULES` 에 "같은 도구가 같은 인자로 두 번 실패하면 다른 방법을 쓰거나 묻는다"는 **문장만** 있고 강제가 없다. 모델이 무시하면 `run.max_steps`(12)까지 돈다. 실패 3회를 세는 코드는 reflection(스킬 수정안)에만 있다.
- **붙일 곳**: `core/runner.py` (스텝 루프에서 `(tool, args_hash, result_hash)` 집계 → 도구 결과 문자열 뒤에 경고 덧붙임), `core/policy.py` 는 무관, `api/routes_settings.py` 에 `tool_loop_guardrails.warn_*` 허용 키 추가(또는 상수로 시작).
- **작업량**: 0.5일 + 테스트 3~4개(같은 실패 2회 경고, 같은 도구 3회 경고, 읽기 무진행 경고, 하드스톱).

### S2. 프롬프트 실행 규율 블록 4종
Hermes는 모델 계열에 맞춰 시스템 프롬프트에 지침 블록을 자동으로 넣는다 (`agent/prompt_builder.py`, `agent/system_prompt.py`).

| 키 | 내용 | 브로콜리 적용 |
|---|---|---|
| `agent.task_completion_guidance` (기본 true, 모든 모델) | "스텁·계획·명령 한 줄에서 멈추지 말고 실제 실행 결과로 보고하라. 막히면 정직하게 말하라. 결과를 지어내지 말라" | 그대로 |
| `agent.tool_use_enforcement` (`auto`: gpt·codex·gemini·gemma·grok·glm·qwen·deepseek·muse) | "할 거면 말만 하지 말고 즉시 도구 호출. 약속만 하고 끝내지 말라" | 그대로 (한국어) |
| `agent.execution_guidance` (`auto`: gpt·codex·grok·deepseek·kimi·qwen·glm·minimax·mimo·mistral) | 계산·해시·현재 시각·파일 내용은 도구로, 외부 쓰기 후 재읽기, 수치 합계 재확인, 식별자 원문 보존, 검증 전 완료 선언 금지 | 그대로 (도구 이름만 치환) |
| `agent.verify_on_stop` (기본 false, `true`/`auto`) | 코드 파일을 고친 턴에서 **검증 증거 없이 최종 답을 내면** 한 번 더 검증하게 (문서·마크다운·스킬만 고쳤으면 발동 안 함, 최대 `agent.max_verify_nudges` 3회) | `fs_write`/`fs_delete` 로 코드 확장자 수정 시 |
| `agent.parallel_tool_call_guidance` | 독립적인 호출은 한 응답에 묶어라 | **변형** — 브로콜리 JSON은 "한 번에 한 행동"이라 그대로는 불가. "먼저 필요한 정보를 한 번에 모아라" 수준으로 |

- **브로콜리 현황**: `core/prompts.py` `HARD_RULES` 8줄 + `JSON_RULES` + `SKILL_RULES` + `KB_RULES` 뿐. 실행 규율·검증 블록이 없다.
- **붙일 곳**: `core/prompts.py` 에 상수 추가 → `build_system_prompt()` 뒤쪽에 붙임. 모델명 게이트(`auto` 목록)는 브로콜리 `llm.primary_model` 문자열로 판정. `verify_on_stop` 은 runner 가 추적하는 수정 파일 목록 + `shell_exec`/`fs_write` 결과로 판정.
- **작업량**: 0.5일.

### S3. `memory.nudge_interval` + 기억 상한
- **Hermes**: `memory.nudge_interval` 10 — 사용자 턴 10번마다 "저장할 기억이 있나 검토하라"는 내장 리뷰. `memory.memory_char_limit` 2,200자, `user_char_limit` 1,375자(상한 차면 통합·교체하게 지시).
- **브로콜리 현황**: 기억 추출은 **run 이 끝난 뒤** reflection 에서만 돈다. 긴 대화를 중간에 멈추거나 run 이 `max_steps` 로 끊기면 그 대화에서 배운 것이 저장되지 않는다. `MEMORY.md` 자동 패치는 1,500자 넘으면 건너뛰고, SOUL 은 2,000자 경고만.
- **붙일 곳**: `core/runner.py` 턴 카운터(세션별) → N턴마다 `notice` 또는 시스템 프롬프트에 한 줄("기억할 것이 있으면 memory_save/기억 도구로"). 상한을 `memory.memory_char_limit` 설정으로 빼고 `core/memory.py`·`reflection.py` 가 참조.
- **작업량**: 0.5일.

### S4. 보안 3종 — 웹사이트 차단 · 지침 파일 보호 · 전화번호 마스킹
| 키 | Hermes 동작 | 브로콜리 적용 |
|---|---|---|
| `security.website_blocklist` (`enabled`, `domains`, `shared_files`) | `fetch_url`/`web_search`/브라우저가 URL 을 열기 전에 도메인 fnmatch(서브도메인 포함)로 차단 (`tools/website_policy.py`) | `tools/web.py` 의 `fetch_url`·검색 결과 필터. 설정 화면에 도메인 칸 |
| `security.protected_instruction_files` + `_extra_patterns` | `AGENTS.md`·`CLAUDE.md`·`SOUL.md`·`.cursorrules` 쓰기는 **yolo(자율)에서도** 항상 사람 승인 (`tools/builtin/files/guards.py`) | `SOUL.md`·`MEMORY.md`·`skills/*.md`·`data/` 안 파일 대상. `core/policy.py` 에서 `fs_write/fs_delete` 를 무조건 `approve` 로 |
| `security.redact_phone_numbers` | 전화번호 패턴 마스킹 (기본 true) | `secrets/redact.py` 패턴 추가 (한국 번호 `010-…` 포함) |
| `privacy.redact_pii` | PII 마스킹 옵션 (기본 꺼짐) | 선택 옵션 |
| ~~`security.require_https_downloads`~~ | 패키지 매니저 http 미러 거부 | 제외 — 브로콜리 해당 없음 |

- **브로콜리 현황**: `secrets/redact.py` 가 키·토큰만 마스킹. `web_fetch_allow_local` 로 사설망만 차단. 도메인 차단 목록 없음. 자율 모드에서 `SOUL.md` 쓰기 차단 규칙 없음.
- **작업량**: 0.5~1일 (설정 UI 1칸 + 정책 분기 + 테스트).

### S5. 승인 강화 — `approvals.deny` · `command_allowlist` · `agent.clarify_timeout`
- `approvals.deny`: 터미널 명령에 대한 대소문자 무시 fnmatch 금지 규칙. **yolo/autonomy 에서도** 막는다 (예: `git push --force*`). 브로콜리 `core/policy.py` 에 없음.
- `command_allowlist`: 승인 카드에서 "항상 허용" 을 누르면 저장되는 **영구 허용 패턴** 목록. 브로콜리는 "이번 대화 동안 허용"(프로세스 메모리)만 있고 앱을 껐다 켜면 사라진다.
- `agent.clarify_timeout` 90초: 질문 카드(`ask_user`)에 답이 없으면 그 턴을 풀어준다. 브로콜리 `ask_user` 는 무응답이면 run 이 `waiting_question` 에서 영원히 머문다.
- `approvals.mode` 의 `smart` (LLM 판정관)는 **제외 권장** — 판정관 호출 비용·오판 리스크. 나중에 옵션으로.
- **붙일 곳**: `core/policy.py`(`check()` 앞에 deny 규칙), `api/routes_runs.py` 승인 처리(영구 허용), `core/runner.py` 질문 대기 타이머. 설정 화면 승인 섹션에 [금지 규칙]·[영구 허용 목록] 2개 목록.
- **작업량**: 1일.

### S6. `sessions` 자동 정리 · `web` 결과 캐시 · `compression` 보호 구간
- **sessions**: `auto_prune`(기본 꺼짐)·`retention_days 90`·`auto_archive`(soft-hide, 고정 세션 예외)·`auto_archive_days 3`·`min_interval_hours 24`·`vacuum_after_prune`·`min_vacuum_interval_days 30`. 브로콜리는 대화를 사용자가 지우지 않으면 무한히 쌓인다.
- **web**: `cache_enabled true`·`cache_ttl_minutes 20`·`cache_exempt_hosts` — 검색은 프로세스 메모(같은 쿼리 병합), 본문은 `cache/web` 디스크 캐시. `extract_char_limit 15,000`. 브로콜리는 같은 질문을 다시 하면 매번 엔진을 친다.
- **compression**: `protect_first_n 3`(첫 요청·첫 답 보호) · `min_tail_user_messages 1` · `max_attempts 3` · `abort_on_summary_failure` · `threshold`/`threshold_tokens`(토큰 기반). 브로콜리는 "최근 12개·오래된 6개·3,000자" 고정.
- **작업량**: 0.5~1일 (압축 임계를 토큰 기반으로 바꾸면 토큰 추정 함수 필요 — 간단히 글자/2.5 로 시작 가능).

### S7. `display` 웹 UI 표시 8종
| 키 | 기본 | 브로콜리 화면 |
|---|---|---|
| `display.show_cost` | false | 답변 아래 토큰·원화 비용 (usage 테이블에 데이터 있음) |
| `display.timestamps` / `timestamp_format` | false / `%H:%M` | 말풍선 시각 |
| `display.turn_summary` | true | 한 턴 요약 한 줄 — "12.4s · 파일 2개 수정 +18 -3 · 4개 읽기" (`agent/turn_summary.py`) |
| `display.friendly_tool_labels` | true | 칩 이름을 `파일 읽기` 처럼 (지금은 `fs_read` 원문) |
| `display.tool_progress_grouping` | `accumulate` | 단계 칩 묶어 표시 |
| `display.tool_preview_length` | 0 | 인자 미리보기 길이 |
| `display.bell_on_complete` | false | 완료 알림음(선택) |
| `paste_collapse_threshold` / `_fallback` / `_char_threshold` | — | 긴 붙여넣기 접기 ("N줄 붙여넣음 [펼치기]") |

- **작업량**: 0.5~1일 (UI 위주, `chat.js`·`style.css`).

### S8. `compression` · `quick_commands` (변형) — 보조
- `quick_commands`: Hermes 는 `/이름` 으로 에이전트를 거치지 않고 셸 스니펫(`type: exec`, 30초)·다른 명령 별칭(`type: alias`)을 실행. 브로콜리에는 슬래시 명령이 없으니 **"저장 프롬프트 단축어"** 로 변형하는 게 사용자에게 더 유용 ("/번역", "/요약" → 해당 문장을 채팅에 채움).
- `tool_output` 3키: 도구 결과 상한 50KB/2,000줄/줄 2,000자 — 브로콜리는 도구별 상한이 제각각(`fs_read` 20,000자, `fetch_url` 4,000자). 전역 상한 상수로 통일.
- `logging` 3키: 레벨·5MB 로테이션·백업 3개 — 브로콜리 `logs/` 무한 증가.

---

## 3. A급 — 반나절~2일 (가치 좋음)

| # | 기능 | Hermes 설정 키 | 브로콜리 작업 내용 | 작업량 |
|---|---|---|---|---|
| A1 | **스킬 큐레이터** (PROGRESS 남은 항목) | `curator.enabled`, `interval_hours 168`, `min_idle_hours 2`, `stale_after_days 14`, `archive_after_days 30`, `archive_ttl_days 0`, `backup.enabled`, `backup.keep 2`, `consolidate`(선택) | 앱 유휴 시 7일마다: 마지막 사용 14일↑ → `stale`, 30일↑ → `archived`(스킬 파일은 `.trash` 로 옮기고 목록에서 숨김). 고정(pinned) 스킬 예외. 정리 전 백업 2개. | 1일 |
| A2 | **최종 답변 스트리밍** (남은 항목) | `streaming.enabled`, `edit_interval 0.8`, `buffer_threshold 24`, `cursor "▉"` | 현재는 `respond` JSON 이 통째로 와야 답이 보인다. ① JSON 앞부분이 `{"action":"respond","text":"…` 로 확정되면 그 `text` 를 진행 중 SSE `token` 이벤트로 흘리고, ② `tool` 이면 기다리는 **부분 파싱** 방식이 프로토콜 변경 없이 가능. 실패하면 지금처럼 통째 전달. | 1일 |
| A3 | **작업별 보조 모델 슬롯** | `auxiliary.<작업>.{provider,model,base_url,timeout}` — `compression`, `title_generation`, `curator`, `memory_query_rewrite`, `background_review`, `vision`, `approval` … | 지금 `llm.aux_model` 하나를 reflection·압축·제목이 공유. 최소 3칸(압축/정리/제목)으로 분리. `auxiliary.approval`(판정관)은 제외. | 1일 |
| A4 | **폴백 목록** | `fallback_providers: []` (순서 있는 목록) | `llm.fallback_model` 1개 → 목록(최대 3개)으로. 실패 시 차례로 시도. | 0.5일 |
| A5 | **`tool_search`** (도구 지연 발견) | `tools.tool_search.{enabled,threshold_pct 5,search_default_limit 5,listing_max_tokens 4000,defer}` | MCP 도구가 20개를 넘으면 도구 설명이 프롬프트를 잡아먹는다. Hermes 원문 그대로 인용: "MCP 도구 설명이 컨텍스트의 5% 를 넘으면 도구 목록을 이름+한 줄로 줄이고, 상세 스키마는 `tool_describe` 로 필요할 때". 브로콜리 JSON 프로토콜에 `{"action":"tool_search","query":…}` 추가. | 1~1.5일 |
| A6 | **쉘 훅** | `hooks: {pre_tool_call: …, post_tool_call: …, pre_llm_call: …, pre_verify: …}`, `hooks_auto_accept` | Hermes 는 stdin 으로 JSON(`hook_event_name`, `tool_name`, `tool_input`)을 주고 stdout JSON `{"decision":"block"|"modify"}` 또는 종료코드 2 로 `pre_tool_call` 차단. 브로콜리는 `core/runner.py` 도구 실행 직전/직후에 프로세스 1개 호출. 첫 사용 동의 1회. | 1일 |
| A7 | **실행 안전 4종** | `agent.run_budget_seconds`, `agent.api_max_retries 3`, `agent.empty_response_guard.{enabled,cost_threshold_usd}`, `agent.budget_warning_ratio`(턴 상한 임박 경고) | run 최대 시간(80% 에서 마무리 안내), 공급자 호출 재시도 3회, 빈 응답 반복 시 비용 가드, `max_steps` 75% 에서 "곧 단계 상한" 통지. | 0.5일 |
| A8 | **프로젝트 지침 파일** | `context_file_max_chars`, `context_file_read_timeout` | 작업 폴더의 `AGENTS.md`·`.hermes.md` 류 파일을 읽어 시스템 프롬프트에 "이 폴더 규칙"으로 주입. 브로콜리 `allowed_folders` 안에서만. `security.protected_instruction_files` 와 짝. | 0.5일 |
| A9 | **로그·진단·시간대** | `logging.{level,max_size_mb 5,backup_count 3}`, `doctor.live_probe_timeout 10`, `timezone` | 로그 로테이션, 설정에 "상태 진단"(폴더 권한·DB·금고·공급자 연결), IANA 시간대 저장(요약·예약에 사용). | 0.5일 |
| A10 | **외부 스킬 폴더** | `skills.external_dirs` (읽기 전용), `skills.index_desc_limit 60` | 사용자가 고른 폴더의 스킬을 읽기 전용으로 목록에 추가. 인덱스 한 줄 설명 60자 제한. | 0.5일 |

---

## 4. B급 — 기능 단위 (큰 것, 가치 있음 · 별도 마일스톤)

| # | 기능 | Hermes 설정 키 | 브로콜리에 넣으면 | 작업량 |
|---|---|---|---|---|
| B1 | **예약 작업(cron)** ★추천 | `cron.*` 20키 — `catch_up_missed`, `allow_agent_scheduling`(기본 false), `preflight`, `max_parallel_jobs`, `output_retention 50`, `script_timeout_seconds 3600`, `delivery.notify`, `failure_repeat_alert_hours 6` | "매일 아침 9시에 어제 대화 요약", "내일 3시에 알려줘". 스케줄러 스레드 + `cron_jobs` 테이블 + `last_run`/`next_run` + desktop 알림. **에이전트가 스케줄을 만들지는 기본 금지**(`allow_agent_scheduling false`) — 사용자만. | 2~3일 |
| B2 | **음성(TTS/STT)** | `tts.*` 35키(`provider edge` 무료·키 없음, `edge.voice`, `openai.instructions`, `streaming.min_len`), `stt.*` 34키(`enabled`, `language`, `openai.model whisper-1`, `local.model base`) | 콜리 답변을 음성으로 읽어주기(edge TTS = 키 불필요, 한국어 음성 존재). 입력은 OpenAI/Groq whisper(키 필요) 또는 `stt.local`(faster-whisper). | 1~2일 |
| B3 | **이미지 입력** | `vision.{embed_target_bytes,max_calls_per_image,replay_recent_images}`, `agent.image_input_mode`, `attachments.storage` | 채팅에 스크린샷 붙여넣기 → 비전 지원 모델에 `image_url` 로 전달. OpenAI 호환·Anthropic 각각 형식 다름. | 1~2일 |
| B4 | **자율 목표 모드** | `goals.max_turns 250` | "알아서 조사해서 보고서 써줘" — 사용자 확인 없이 여러 run 을 이어가는 모드. 승인 정책은 autonomy 고정, 상한 250. | 1일 |
| B5 | **로컬 LLM 자동 감지** | `local_runtime.{enabled,backend,models_max 4,port,detect_ports}` | Ollama(11434)·LM Studio(1234) 포트를 찾으면 공급자 목록에 자동 추가. 이 PC 엔 없음. | 0.5일 |
| B6 | **코드 실행 커널** | `code_execution.{mode,kernel_idle_timeout 1800,max_session_kernels 4}` | 매번 새 프로세스인 `shell_exec` 와 달리 변수·상태가 유지되는 파이썬 커널. | 1~2일 |
| B7 | **업데이트 확인** | `updates.check`, `pre_update_backup`, `backup_keep 5` | GitHub 릴리스 최신 태그와 비교해 "새 버전 있음" 배지. 서버 없이. | 0.5일 |
| B8 | **타이핑 지연 연출** | `human_delay.{mode,min_ms 800,max_ms 2500}` | 답이 즉시 뜨지 않고 콜리가 "생각 중" 후 타이핑하는 느낌. | 0.5~1시간 |

---

## 5. 제외 — 왜 안 넣나

| 묶음 | 해당 섹션/키 | 이유 |
|---|---|---|
| **게이트웨이·메신저** | `gateway`(39), `slack`, `discord`(37), `telegram`, `whatsapp`, `mattermost`, `matrix`, `platform_hints`, `webapp`, `dashboard`(22), `hosted_rooms`, `bot_mode`, `bot_desktop` | 24시간 서버·봇 토큰·여러 사용자 전제. 브로콜리는 내 PC 안에서만 도는 1인용 앱이고 서버가 없다(`회원·서버 없음`). |
| **멀티에이전트** | `delegation`(28), `moa`(9), `kanban`(18), `toolsets`, `agent.agent_cache.*` | 서브에이전트·여러 프로필 전제. 1인·1모델·예산 상한 앱에는 과함. |
| **다른 표면** | `desktop`(16, Electron), `display` 의 CLI/TUI 키 50여 개(`cli_*`, `tui_*`, `vim_mode`, `skin`, `pet.*`, `bell_on_prompt`, `resume_*` …), `terminal`(36 — docker/modal/daytona 샌드박스) | 브로콜리는 pywebview + 웹 UI. `display.pet` 은 CLI 펫이라 콜리 캐릭터와 무관. |
| **별개 도구 영역** | `browser`(16), `computer_use`(10), `lsp`(11), `worktrees`, `x_search` | 브라우저 자동화·화면 제어·언어 서버·git worktree — 각각 독립 대형 기능, 위험도 큼. |
| **인증·비밀 저장** | `vault`(1Password/Bitwarden), `secrets`, `auth`, `credential_pool_strategies`, `openrouter`/`bedrock`/`vertex`/`nous`/`local_runtime` 전용 | 브로콜리는 DPAPI 금고 + BYOK 6종 구조. 충돌. (`key_rotation` 은 키 1개라 불필요) |
| **서버 운영** | `runtime`, `monitoring`, `telemetry`, `proxy`, `max_concurrent_sessions`, `max_live_sessions`, `database` 대부분(브로콜리 WAL 이미 있음) | 서버 프로세스 fd·메모리·텔레메트리. 브로콜리는 텔레메트리를 보내지 않는다. |
| **실시간 음성** | `wake_word`(13), `voice`(46 — 양방향 실시간 대화·barge-in) | 상시 청취·실시간 duplex 는 별도 제품 수준. (B2 의 TTS/STT 단발은 가능) |
| **확장 시스템** | `plugins`(8) | 호스트 플러그인 로더 없음. A6 훅으로 일부 대체. |
| **브로콜리에 이미 있음** | `onboarding.*`, `model`, `providers`, `file_read_max_chars`, `terminal.timeout` | 자체 구현이 더 맞음. |

---

## 6. 추천 진행 순서 (제안 — 승인 후 착수)

| 단계 | 내용 | 키 | 예상 |
|---|---|---|---|
| **M3-1 루프 안전·프롬프트** | S1 `tool_loop_guardrails`, S2 프롬프트 규율 4종 + `verify_on_stop`, A7 실행 안전 4종, S5 `clarify_timeout` | 약 25키 | 1.5일 |
| **M3-2 설정·보안 세분화** | S4 `security` 3종, S5 `approvals.deny` + 영구 허용(`command_allowlist`), S3 `memory.nudge_interval` + 상한, S6 `sessions` 정리 + `web` 캐시 + `compression` 보호 구간, S8 `tool_output`·`logging` | 약 30키 | 1.5일 |
| **M3-3 스킬 큐레이터 + 스트리밍** | A1 `curator`, A2 `streaming` | 약 14키 | 1.5일 |
| **M3-4 모델·도구 확장** | A3 작업별 보조 모델, A4 폴백 목록, A5 `tool_search`, A8 프로젝트 지침 파일, A9 진단·시간대, A10 외부 스킬 폴더 | 약 35키 | 1.5일 |
| **M3-5 예약 작업(cron)** | B1 — 데스크톱 비서 핵심 기능, 별도 설계 필요 | 20키 | 2~3일 |
| **M3-6 (선택)** | B2 음성, B3 이미지 입력, B5 로컬 LLM 감지, B7 업데이트 확인 | — | 각 0.5~2일 |

- 각 단계마다 기존 규칙대로 **가짜 공급자로 네트워크 없이 테스트 + 브라우저 실측** 후 커밋.
- 전체 키 판정 근거는 부록 TSV 의 `verdict`·`note` 열 참고.

---

## 부록 A. 설정 섹션별 판정 요약 (102개)

| 섹션 | 키 | 이식 | 변형 | 있음 | 제외 |
|---|---:|---:|---:|---:|---:|
| model | 1 | 0 | 0 | 1 | 0 |
| providers | 1 | 0 | 0 | 1 | 0 |
| fallback_providers | 1 | 0 | 1 | 0 | 0 |
| fallback | 1 | 0 | 0 | 0 | 1 |
| credential_pool_strategies | 1 | 0 | 0 | 0 | 1 |
| toolsets | 1 | 0 | 0 | 0 | 1 |
| database | 3 | 0 | 2 | 1 | 0 |
| runtime | 3 | 0 | 0 | 0 | 3 |
| max_concurrent_sessions | 1 | 0 | 0 | 0 | 1 |
| max_live_sessions | 1 | 0 | 0 | 0 | 1 |
| session | 1 | 0 | 0 | 0 | 1 |
| attachments | 1 | 0 | 1 | 0 | 0 |
| agent | 57 | 15 | 28 | 1 | 13 |
| terminal | 36 | 0 | 2 | 2 | 32 |
| web | 10 | 4 | 3 | 2 | 1 |
| browser | 16 | 0 | 0 | 0 | 16 |
| worktree_min_free_gb | 1 | 0 | 0 | 0 | 1 |
| worktrees | 5 | 0 | 0 | 0 | 5 |
| checkpoints | 7 | 3 | 0 | 2 | 2 |
| context_file_max_chars | 1 | 0 | 1 | 0 | 0 |
| context_file_read_timeout | 1 | 0 | 1 | 0 | 0 |
| file_read_max_chars | 1 | 0 | 0 | 1 | 0 |
| mcp_discovery_timeout | 1 | 1 | 0 | 0 | 0 |
| mcp_single_query_discovery_timeout | 1 | 0 | 0 | 0 | 1 |
| mcp | 2 | 0 | 1 | 1 | 0 |
| tool_output | 3 | 3 | 0 | 0 | 0 |
| tool_loop_guardrails | 11 | 9 | 0 | 0 | 2 |
| compression | 34 | 4 | 6 | 3 | 21 |
| prompt_caching | 2 | 0 | 1 | 0 | 1 |
| openrouter | 3 | 0 | 0 | 0 | 3 |
| bedrock | 8 | 0 | 0 | 0 | 8 |
| auxiliary | 139 | 3 | 130 | 3 | 3 |
| display | 73 | 9 | 8 | 3 | 53 |
| webapp | 4 | 0 | 0 | 0 | 4 |
| dashboard | 22 | 0 | 0 | 0 | 22 |
| privacy | 1 | 0 | 1 | 0 | 0 |
| tts | 35 | 0 | 35 | 0 | 0 |
| stt | 34 | 0 | 34 | 0 | 0 |
| voice | 46 | 0 | 0 | 0 | 46 |
| vision | 3 | 0 | 3 | 0 | 0 |
| wake_word | 13 | 0 | 0 | 0 | 13 |
| human_delay | 3 | 0 | 3 | 0 | 0 |
| context | 5 | 0 | 0 | 0 | 5 |
| memory | 8 | 2 | 1 | 3 | 2 |
| delegation | 28 | 0 | 0 | 0 | 28 |
| prefill_messages_file | 1 | 0 | 0 | 0 | 1 |
| goals | 1 | 0 | 1 | 0 | 0 |
| loops | 4 | 0 | 0 | 0 | 4 |
| moa | 9 | 0 | 0 | 0 | 9 |
| skills | 14 | 1 | 6 | 1 | 6 |
| curator | 10 | 8 | 1 | 0 | 1 |
| timezone | 1 | 1 | 0 | 0 | 0 |
| slack | 7 | 0 | 0 | 0 | 7 |
| discord | 37 | 0 | 0 | 0 | 37 |
| whatsapp | 1 | 0 | 0 | 0 | 1 |
| telegram | 8 | 0 | 0 | 0 | 8 |
| mattermost | 4 | 0 | 0 | 0 | 4 |
| matrix | 3 | 0 | 0 | 0 | 3 |
| approvals | 13 | 1 | 2 | 2 | 8 |
| command_allowlist | 1 | 1 | 0 | 0 | 0 |
| quick_commands | 1 | 0 | 1 | 0 | 0 |
| platform_hints | 1 | 0 | 0 | 0 | 1 |
| plugins | 8 | 0 | 0 | 0 | 8 |
| hooks | 1 | 0 | 1 | 0 | 0 |
| hooks_auto_accept | 1 | 0 | 1 | 0 | 0 |
| personalities | 1 | 0 | 1 | 0 | 0 |
| auth | 2 | 0 | 0 | 0 | 2 |
| security | 15 | 5 | 0 | 2 | 8 |
| cron | 20 | 0 | 20 | 0 | 0 |
| kanban | 18 | 0 | 0 | 0 | 18 |
| bot_mode | 2 | 0 | 0 | 0 | 2 |
| code_execution | 3 | 0 | 3 | 0 | 0 |
| tools | 8 | 0 | 6 | 0 | 2 |
| logging | 3 | 3 | 0 | 0 | 0 |
| model_catalog | 4 | 0 | 3 | 0 | 1 |
| model_overrides | 1 | 0 | 1 | 0 | 0 |
| models_dev | 1 | 0 | 0 | 0 | 1 |
| network | 1 | 0 | 1 | 0 | 0 |
| monitoring | 12 | 0 | 0 | 0 | 12 |
| hosted_rooms | 2 | 0 | 0 | 0 | 2 |
| gateway | 39 | 0 | 0 | 0 | 39 |
| streaming | 6 | 4 | 1 | 0 | 1 |
| sessions | 13 | 7 | 2 | 0 | 4 |
| onboarding | 4 | 0 | 0 | 0 | 4 |
| telemetry | 3 | 0 | 0 | 0 | 3 |
| doctor | 1 | 1 | 0 | 0 | 0 |
| updates | 7 | 0 | 7 | 0 | 0 |
| lsp | 11 | 0 | 0 | 0 | 11 |
| x_search | 5 | 0 | 0 | 0 | 5 |
| vault | 7 | 0 | 0 | 0 | 7 |
| secrets | 16 | 0 | 0 | 0 | 16 |
| paste_collapse_threshold | 1 | 1 | 0 | 0 | 0 |
| paste_collapse_threshold_fallback | 1 | 1 | 0 | 0 | 0 |
| paste_collapse_char_threshold | 1 | 1 | 0 | 0 | 0 |
| bot_desktop | 5 | 0 | 0 | 0 | 5 |
| computer_use | 10 | 0 | 0 | 0 | 10 |
| proxy | 8 | 0 | 0 | 0 | 8 |
| desktop | 16 | 0 | 0 | 0 | 16 |
| nous | 3 | 0 | 0 | 0 | 3 |
| vertex | 2 | 0 | 0 | 0 | 2 |
| local_runtime | 5 | 0 | 5 | 0 | 0 |
| _config_version | 1 | 0 | 0 | 0 | 1 |

## 부록 B. 전체 키 카탈로그

- [`hermes-agent-settings-full.md`](hermes-agent-settings-full.md) — 섹션별 표 (키 · 기본값 · 판정 · 메모)
- [`hermes-agent-settings-full.tsv`](hermes-agent-settings-full.tsv) — 같은 내용 TSV (엑셀·스프레드시트에서 필터용)

재현: `hermes-agent` 클론에서 `hermes_cli.config_defaults.DEFAULT_CONFIG` 를 dict 로 펼쳐 1,014 리프 키를 뽑고, 위 판정을 붙였다.
