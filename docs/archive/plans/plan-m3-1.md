# 브로콜리 M3-1 계획서 (승인 요청) — 루프 안전·프롬프트

- 작성: 2026-12-16
- 기준선: 커밋 `34cf5f7` · 테스트 **187 passed** · DB 스키마 **v6** · 도구 10종 · 사용자 설정 키 17개
- 근거: `docs/HANDOFF-hermes-audit.md` · `docs/hermes-agent-feature-audit.md` (hermes-agent `8742d763` 감사, S1·S2·A7·S5 `clarify_timeout`)
- 이 문서는 **승인용 계획**이다. 승인 전에는 코드를 바꾸지 않는다. 아래 "결정" 번호(D1~D7)를 정해 주시면 그대로 진행한다.

---

## 한눈에

| 파트 | 내용 | 핵심 파일 | 자동 테스트 |
|---|---|---|---|
| A. 반복 호출 가드 | 같은 호출 반복 감지 → 관찰에 경고 → 하드스톱 (`tool_loop_guardrails`) | `core/guardrails.py`(신규) · `core/runner.py` | +4 |
| B. 프롬프트 실행 규율 | 지침 블록 3종(완수·도구 사용·실행 규율) + 병렬 호출 변형 1종 | `core/prompts.py` | +2 |
| C. 검증 강제 | 코드 파일을 고치고 검증 없이 답하려 하면 1회 되묻기(`verify_on_stop`) | `core/runner.py` · `core/prompts.py` | +2 |
| D. 실행 안전 4종 | 최대 실행 시간 · 공급자 재시도 · 빈 응답 가드 · 단계 상한 임박 경고 | `core/runner.py` | +3 |
| E. 질문 만료 | 답 없는 질문 카드 90초 뒤 정리(`clarify_timeout`) | `db/repo.py`(`expire_stale`) · `core/runner.py` | +2 |

예상 최종: 187 → **약 200 passed**, **스키마 v6 유지(마이그레이션 없음)**, 사용자 설정 키 17 → 약 25개, 화면(UI) 변경 없음(설정 화면 노출은 M3-2).

---

## A. 반복 호출 가드 — `tool_loop_guardrails`

- **지금**: `core/prompts.py` `HARD_RULES` 에 "같은 도구가 같은 인자로 두 번 실패하면 다른 방법을 쓰거나 묻는다"는 **문장만** 있고 강제가 없다. 모델이 무시하면 `run.max_steps`(12)까지 같은 호출을 반복한다. 실패 3회 카운트는 reflection(스킬 수정안, M2-4B)에만 따로 있다.
- **할 것**: 실행기(`core/runner.py`)가 도구 호출을 관찰해 세 가지 반복을 센다.
  1. `exact_failure` — 정확히 같은 (도구, 인자) 호출이 **실패**한 횟수 (경고 2 / 중단 5)
  2. `same_tool_failure` — 같은 도구가 **연속** 실패한 횟수 (경고 3 / 중단 8)
  3. `idempotent_no_progress` — 읽기 전용 도구(`fs_read`·`fs_list`·`fs_search`·`web_search`·`fetch_url`·`kb_search`)가 **같은 결과**로 무진행 (경고 2 / 중단 5)
  - 경고: 도구 결과 관찰 텍스트 끝에 `[반복 감지] 같은 호출을 N번 반복했어요. 방법을 바꾸거나 지금까지 알아낸 것으로 답하세요.` 를 덧붙여 모델이 스스로 벗어나게 한다(steer).
  - 하드스톱: 임계를 넘으면 `run` 을 `failed`(`stop_reason="loop_detected"`)로 끝낸다. (D2)
  - 캡: `web_search` 호출이 `max_web_searches`(50)를 넘으면 그 뒤 호출은 정책 거부 대신 관찰에 "웹 검색 상한에 도달했어요. 가진 정보로 답하세요." 를 주고 실행하지 않는다.
- **설계 메모(중요)**: 카운트 상태를 **메모리에만 두지 않는다.** 승인 대기·질문 대기로 멈췄다가 재개되면 실행 스레드가 새로 뜨므로, `tool_calls`(도구·인자해시·상태·결과)와 `run_steps` 기록에서 매 호출마다 다시 계산한다. → 재개 후에도 같은 반복을 이어서 센다.
- **변경**:
  - `core/guardrails.py`(신규): 순수 함수 `observe(history: list[dict], *, settings) -> GuardResult` — 판정(`warn`/`stop`/`cap`)과 안내 문구, 임계 기본값 상수. LLM·DB 없이 테스트 가능.
  - `core/runner.py`: 도구 실행 지점(재개 직후 실행 `pending_call` 경로와 일반 실행 경로 **둘 다**)에서 관찰 텍스트에 안내를 붙이고, `stop` 이면 `_finish(... "failed", "loop_detected")`.
  - `db/repo.py`: `list_tool_calls(conn, run_id)` 추가(가드 계산용 읽기 전용 조회).
  - `api/routes_settings.py`: `USER_SETTING_KEYS` 에 `tool_loop_guardrails.*` 7키 추가(D1).
- **테스트**(+4): ① 같은 (도구,인자) 실패 2회 → 관찰에 경고 문구 ② 같은 도구 3회 연속 실패 → 경고 ③ 읽기 도구가 같은 결과 2회 → 경고 ④ `exact_failure` 5회 → `failed`/`loop_detected` + 단계 상한 전에 멈춤. + 승인 대기로 재개해도 카운트가 이어지는지 1개 포함.

## B. 프롬프트 실행 규율 블록 — `prompts.py`

- **지금**: `HARD_RULES`(8줄)·`JSON_RULES`·`SKILL_RULES`·`KB_RULES` 뿐. 실행 규율·검증 지침 없음.
- **할 것**: `HARD_RULES` 앞(불변 구역)에 한국어 지침 블록을 추가한다. 모델에게 주는 문장은 짧게, 도구 이름은 브로콜리 것으로 치환.
  | 키 | 기본 | 내용(요지) | 적용 |
  |---|---|---|---|
  | `agent.task_completion_guidance` | true | 계획·한 줄 명령·스텁에서 멈추지 말고 실제 실행 결과로 보고. 막히면 정직하게. 결과를 지어내지 않는다 | 그대로 (한국어) |
  | `agent.tool_use_enforcement` | true | "하겠다"고 말만 하지 말고 지금 바로 도구를 호출해 실행한다 | 그대로 (한국어) |
  | `agent.execution_guidance` | true | 계산·현재 시각·파일 내용·해시는 도구로 확인. 외부로 쓰기(`http_request`·`fs_write`) 후에는 다시 읽어 확인. 수치 합계 재확인. 식별자·명령·경로 원문 보존. 검증 전 "완료" 선언 금지 | 그대로 (한국어, 도구 이름 치환) |
  | `agent.verify_on_stop` | (D3) | 코드 파일을 고친 턴에서 검증 증거 없이 답하려 하면 한 번 더 검증하게 | C 파트에서 코드로 강제 |
  | `parallel_tool_call_guidance` | true | **변형**: 브로콜리는 "한 번에 한 행동" JSON 이라 병렬 호출 불가 → "필요한 정보는 질문 하나에 모아서 요청하라" 수준으로 | 변형 |
- **변경**: `core/prompts.py` 상수 4개(`GUIDANCE_BLOCKS`) + `build_system_prompt(..., guidance: set[str] | None)` 인자. `core/runner.py` 가 `guidance`(기본 전부)를 넘김. 끄기용 설정 키 4개(불리언, 기본 true).
- **테스트**(+2): ① 기본 프롬프트에 4블록 모두 들어가고 `HARD_RULES` 위치·[2] 불변 규칙보다 앞, 기존 `JSON_RULES`·이름 규칙("저는 사용자님의 브로, 콜리에요!") 그대로 ② `guidance` 빈 집합이면 블록이 빠짐(토큰 절약 경로).

## C. 검증 강제 — `verify_on_stop`

- **지금**: 모델이 `fs_write` 로 코드를 쓰고 아무 확인 없이 "다 됐어요"라고 답해도 실행기가 그대로 통과시킨다.
- **할 것**: run 안에서 `fs_write`/`fs_delete` 로 **코드 확장자** 파일을 바꾼 뒤, 그 뒤에 검증 증거(`fs_read` 로 그 파일을 다시 읽음 · `shell_exec` 성공)가 없으면 `respond` 를 한 번 막고 관찰에 검증 요청을 넣는다.
  - 최대 2회(`agent.max_verify_nudges`), 2회 뒤에도 검증 없이 답하면 그대로 통과(무한 루프 금지).
  - 문서·마크다운(`.md`·`.txt`)·스킬 파일만 고쳤으면 발동하지 않는다(오탐 방지).
  - 코드 확장자 목록: `.py .js .ts .gd .ps1 .sh .bat .cmd .html .css .sql .json .toml .yaml .yml .c .h .cpp .cs .java .go .rs`
  - 넛지 기록은 `run_steps` 에 `plan_json={"action":"verify_nudge"}` 로 남긴다 → 재개 후에도 횟수를 다시 셀 수 있고 화면 단계 요약에서도 "verify_nudge" 로 보인다.
- **변경**: `core/runner.py`(`respond` 직전 검사 + 넛지 카운트), `core/prompts.py`(`VERIFY_GUIDANCE` 문구).
- **테스트**(+2): ① `.py` `fs_write` 후 `fs_read`/`shell_exec` 없이 `respond` → 첫 호출은 넛지로 막히고 `verify_nudge` 스텝 기록, 검증 도구 호출 후 `respond` 는 통과 ② `.md` 만 고쳤거나 `max_verify_nudges` 를 채우면 막지 않는다.

## D. 실행 안전 4종 (`agent.*`)

| 항목 | 지금 | 할 것 |
|---|---|---|
| `agent.run_budget_seconds` | 없음(단계 상한 12만) | run 시작 시각부터 기본 600초(D5). 80% 지나면 다음 계획 프롬프트의 `이번 작업` 줄에 "시간이 얼마 남지 않았어요. 지금까지 결과로 답하세요." 한 줄. 초과 시 `failed`(`stop_reason="run_budget_exceeded"`). 0이면 끔. 재개 시 `runs.created_at` 기준(우선) |
| `agent.api_max_retries` | 없음 — 1순위 공급자 호출이 일시 오류면 곧바로 2순위 모델로 넘어감(`runner.call_llm`) | 같은 모델에 `transient`/`rate_limit` 오류가 나면 최대 2회 더 시도(대기 1초→2초, `auth`·`permanent` 는 재시도·폴백 안 함). 다 실패하면 지금처럼 다음 후보 모델로. 대기는 테스트에서 0으로 주입 |
| `agent.empty_response_guard` | JSON 파싱 실패 시 교정 1회, 또 실패하면 `failed(planner_output_invalid)` | 그대로 두되, 한 run 안에서 **planner 출력이 비었거나 해석 불가였던 호출이 누적 3회**면 `failed(stop_reason="empty_response_guard")` 로 멈추고 오류 문구에 "모델이 빈 응답을 반복해서 멈췄어요" |
| `agent.budget_warning_ratio` | `남은 스텝: N` 이 프롬프트에 이미 있음 | 단계 상한의 75% 이상을 쓴 상태면 `이번 작업` 줄에 "단계 상한이 가까워요. 남은 일을 정리하고 답할 준비를 하세요." 를 덧붙임(비용 경고 아님 — 헤르메스와 동일 의미) |

- **변경**: `core/runner.py`(`call_llm` 재시도 루프, 루프 상단 시간·단계 검사, `build_system_prompt` 인자 `time_hint`·`step_hint`), `core/prompts.py`(힌트 줄 자리 2개), 설정 키 5개.
- **테스트**(+3): ① 일시 오류 2회 뒤 같은 모델 3번째에 성공(usage 1행, 폴백 없음) / `auth` 오류는 재시도 없이 폴백 ② `run_budget_seconds` 를 짧게 준 run 이 `run_budget_exceeded` 로 끝남 ③ 단계 9/12 에서 프롬프트에 상한 임박 힌트가 들어감.

## E. 질문 카드 만료 — `agent.clarify_timeout`

- **지금**: `ask_user` 로 멈춘 run 은 `waiting_input` 에서 답이 없으면 **영원히** 머문다(승인 카드는 TTL 300초 만료가 있음).
- **할 것**: 기본 90초(D6). 새 타이머 스레드 없이 **기존 지연 정리(`repo.expire_stale`)를 재사용**한다 — `runs.updated_at`(질문을 띄운 시각)이 `clarify_timeout` 을 넘긴 `waiting_input` run 을 `canceled`(`stop_reason="clarify_timeout"`, `pending_question=None`)로 닫고 `notice` 이벤트("질문에 답이 없어 이번 실행을 정리했어요.") + `done` 이벤트. `repo.expire_stale` 은 이미 라우트 5곳·runner 진입부에서 불리므로 화면 폴링(`/api/runs/{id}`) 때 자동 반영된다. 0이면 끔(무한 대기).
- **변경**: `db/repo.py`(`expire_stale` 확장), `api/routes_settings.py`(`agent.clarify_timeout` 키), `web/chat.js` 는 변경 없음(질문 카드는 `done` 이벤트에 이미 반응 — 확인 후 필요 시 1줄).
- **테스트**(+2): ① `updated_at` 을 과거로 돌린 `waiting_input` run 이 `expire_stale` 뒤 `canceled`/`clarify_timeout` + 이벤트 ② 타임아웃 전에는 그대로 `waiting_input` 유지, 0이면 만료 안 됨.

---

## 결정 (D1~D7) — 각 항목의 (A)가 추천 기본값

| # | 질문 | (A 추천) | (B) | (C) |
|---|---|---|---|---|
| D1 | 반복 가드 임계값을 어디에 두나 | `core/guardrails.py` 상수 = 헤르메스 기본값(경고 2/3/2, 중단 5/8/5, 검색 50) + 설정 키 `tool_loop_guardrails.*` 7개로 덮어쓰기(API만, 화면은 M3-2) | 상수만(설정 키 없음) | 키 + 설정 화면 UI 까지 이번에 |
| D2 | 하드스톱 기본값 | **켜짐** — 임계 넘으면 run `failed(loop_detected)` | 헤르메스처럼 기본 꺼짐(경고만), 설정으로 켬 | — |
| D3 | `verify_on_stop` 기본값 | **켜짐** — 코드 파일 수정 후 검증 없이 답하면 최대 2회 넛지 | 기본 꺼짐(설정 `agent.verify_on_stop` 으로 켬) | — |
| D4 | 프롬프트 규율 블록 적용 | **전 모델 항상 켬**(짧은 한국어 블록) + 설정 키 4개로 끄기 | 헤르메스처럼 모델명 `auto` 목록(deepseek 등)만 | — |
| D5 | `run_budget_seconds` 기본값 | **600초**, 80%에서 시간 안내, 0=끔 | 300초 | 1800초 |
| D6 | `clarify_timeout` 기본값 | **90초**, `expire_stale` 지연 정리 방식(타이머 스레드 없음), 0=끔 | 300초(승인 TTL 과 동일) | — |
| D7 | 반복 경고 표시 | **모델 관찰(`[도구 결과]`)에만** 덧붙임(화면 소음 없음), 하드스톱만 오류로 표시 | `notice` 이벤트로 채팅에도 한 줄("같은 호출을 반복하고 있어요") | — |

승인 문구 예: `승인, D1~D7 모두 A로`

---

## 이번에 하지 않는 것 (다음 단계)

- **M3-2** — `security` 3종(웹사이트 차단·지침 파일 보호·전화번호 마스킹), `approvals.deny` + 영구 허용(`command_allowlist`), `memory.nudge_interval` + 기억 상한, `sessions` 자동 정리, `web` 캐시, `compression` 보호 구간, `tool_output`·`logging` 로테이션, 설정 화면 '실행 안전' 섹션(이번에 만든 키 노출).
- **M3-3** — 스킬 큐레이터, 최종 답변 토큰 스트리밍.
- **M3-4~6** — 작업별 보조 모델, 폴백 목록, `tool_search`, 지침 파일, 진단·시간대, 외부 스킬 폴더, cron, 음성·이미지.
- 스키마 변경 없음. 화면(HTML/CSS/JS) 변경 없음.

## 위험 · 주의

- **프롬프트 문구를 고정하는 테스트**: `tests/test_compression.py`·`tests/test_kb.py` 가 `build_system_prompt` 결과에서 특정 구역을 검사한다. 블록을 `HARD_RULES` 에 이어 붙이는 방식이면 기존 검사는 유지되지만, 새 문구가 금지 부분문자열(옛 제품 이름 등)을 포함하지 않게 확인하고 같은 커밋에서 테스트로 고정한다.
- **재개 안전성**: 가드 카운트는 DB 기록에서만 다시 계산(메모리 상태 의존 금지). `verify_nudge` 도 `run_steps` 에 남겨 재개 후 중복 넛지 방지.
- **재시도 대기**: 테스트가 느려지지 않게 대기 함수를 주입(기본 1s/2s, 테스트 0).
- **기존 대화 흐름 회귀**: 기존 187 테스트가 프롬프트 블록 추가·`call_llm` 재시도 변경으로 깨질 수 있다 → 깨진 테스트는 원인을 확인해 같은 커밋에서 갱신(문구 고정 테스트는 새 문구로).
- **헤르메스 원본 소스 없음**: 감사 때 쓰던 `hermes-agent` 클론이 이 PC에 남아 있지 않다(다른 프로필의 임시 폴더). 구현은 감사 보고서에 적힌 동작을 기준으로 하고, 필요하면 `git clone --depth 1` 로 다시 받아 확인한다(코드는 복사하지 않고 한국어로 새로 구현).
