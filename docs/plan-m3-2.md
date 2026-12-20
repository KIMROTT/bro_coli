# 브로콜리 M3-2 계획서 (승인 요청) — 설정·보안 세분화

- 작성: 2026-12-16
- 기준선: 커밋 `083ecb9` · 테스트 **209 passed** · DB 스키마 **v6** · 도구 10종 · 사용자 설정 키 35개
- 근거: `docs/hermes-agent-feature-audit.md` S4(보안 3종)·S5(`approvals.deny`·`command_allowlist`)·S3(`memory.*`)·S6(`sessions`·`web` 캐시·`compression`)·S8(`tool_output`·`logging`)
- 이 문서는 **승인용 계획서**다. 승인 전에는 코드를 바꾸지 않는다. "결정" 번호(D1~D8)를 정해 주시면 그대로 진행한다.

---

## 한눈에

| 파트 | 내용 | 핵심 파일 | 자동 테스트 |
|---|---|---|---|
| A. 웹사이트 차단 목록 | `fetch_url`·`web_search` 결과에서 차단 도메인 거르기 | `core/web_policy.py`(신규) · `tools/web.py` | +3 |
| B. 지침 파일 보호 | `SOUL.md`·`MEMORY.md`·`skills/*.md`·`vault.dat`·`hermes.db` 쓰기/삭제는 자율 모드에서도 승인 | `core/policy.py` · `core/runner.py` | +3 |
| C. 전화번호 마스킹 | 한국 전화번호 패턴 → `[PHONE]` (기본 켜짐) | `secrets/redact.py` | +2 |
| D. 승인 강화 | `approvals.deny` 금지 규칙(자율에서도 차단) · "앞으로 항상 허용"(영구 허용 + 설정에서 삭제) | `core/policy.py` · `api/routes_chat.py` · `web/chat.js` | +5 |
| E. 기억 넛지·상한 | 10턴마다 기억 정리 안내 한 줄 · `MEMORY.md` 상한 1,500 → 2,200자 | `core/runner.py` · `core/memory.py` · `core/reflection.py` | +2 |
| F. 자동 정리·캐시·압축 보호 | 세션 자동 정리(기본 꺼짐·90일) · 웹 검색 캐시 20분 · 압축 보호 구간(첫 3개·최근 사용자 1개·재시도 3회) | `core/maintenance.py`(신규) · `tools/web.py` · `core/compression.py` | +4 |
| G. 도구 출력 상한·로그 회전 | 관찰 상한 설정(기본 유지) · `logs/` 파일 5MB·3개 회전 | `core/runner.py` · `app.py` | +2 |
| H. 설정 화면 '안전·정리' 섹션 | 차단 도메인·금지 규칙·영구 허용 목록·기억 상한·세션 정리·웹 캐시 입력칸 | `web/settings.js` · `api/routes_settings.py` | +2 |

예상 최종: 209 → **약 230 passed**, **스키마 v6 유지(마이그레이션 없음 — 모두 `app_settings` JSON)**, 사용자 설정 키 35 → 약 52개, 설정 화면에 '안전·정리' 섹션 1개 추가.

---

## A. 웹사이트 차단 목록 — `security.website_blocklist`

- **지금**: `fetch_url` 은 사설망만 막고(`web_fetch_allow_local`), 도메인 차단 목록이 없다. `web_search` 결과도 그대로 준다.
- **할 것**: `{"enabled": true, "domains": []}` 설정. 도메인은 소문자·`fnmatch`(서브도메인 포함: `example.com` → `example.com`, `www.example.com`; `*.광고.com` 같은 패턴도 허용).
  - `fetch_url`: 차단 도메인이면 실행 전에 `ToolError(permanent)` → 관찰 "차단된 사이트예요(…)".
  - `web_search`: 결과 목록에서 차단 도메인 항목을 빼고 돌려준다(전부 빠지면 "차단 목록 때문에 쓸 수 있는 검색 결과가 없어요").
- **변경**: `core/web_policy.py`(신규: `is_blocked(url, cfg)`·`filter_results`), `tools/web.py`(두 핸들러에서 호출 — ctx 로 설정 전달), `api/routes_settings.py`(키 검증: enabled 불리언, domains 문자열 목록), 설정 화면(파트 H).
- **테스트**(+3): ① `fetch_url` 차단 도메인 → 오류 관찰·요청 안 나감(로컬 에코 서버로 확인) ② `web_search` 결과에서 차단 도메인 제외 ③ 서브도메인 일치·enabled=false 면 차단 안 함.

## B. 지침 파일 보호 — `security.protected_instruction_files`

- **지금**: 자율 모드(`autonomy`)에서 `fs_write` 를 허용하는데, 데이터 폴더 안 `SOUL.md`·`MEMORY.md`·`skills/*.md` 도 예외가 아니다(허용 폴더에 데이터 폴더를 넣은 경우 위험).
- **할 일**: 보호 대상 경로(정규화 후 접두 일치): `<데이터 폴더>/SOUL.md`·`MEMORY.md`·`skills/*.md`·`vault.dat`·`hermes.db*`·`location.txt`.
  - `fs_write`/`fs_delete` 가 보호 대상이면: 자율 모드에서도 **항상 승인**(거부가 아니라 승인 — 사용자가 보면 승인 가능), 읽기 전용 모드는 지금처럼 거부. 사유: "지침·설정 파일이라 승인이 필요해요."
- **변경**: `core/policy.py`(`check(..., protected=...)` 인자 추가 — 경로 목록은 runner 가 `cfg["protected_paths"]` 로 넘김), `core/runner.py`(`_config` 에서 데이터 폴더 기준 보호 경로 계산). 도구 단위 `fs_write` 인자 `path` 를 `Path.resolve()` 기준으로 비교(대소문자 무시).
- **테스트**(+3): ① 자율 모드에서 `SOUL.md` 쓰기 → 승인 대기(카드), 일반 파일은 카드 없음 ② `skills/x.md` 삭제 → 승인, `skills/x.txt` 는 자율 허용 ③ 읽기 전용 모드에서는 보호 대상도 거부.

## C. 전화번호 마스킹 — `security.redact_phone_numbers`

- **지금**: `secrets/redact.py` 는 키·카드번호·주민번호만 마스킹.
- **할 일**: 한국 전화번호 패턴 추가 → `[PHONE]`: `010-1234-5678`, `010 1234 5678`, `01012345678`, `+82 10-1234-5678`, `02-123-4567`, `031-1234-5678`. 설정 `security.redact_phone_numbers`(기본 true)로 끌 수 있다. 기존 카드·주민번호 패턴이 먼저 적용되게 순서 유지(중복 마스킹 방지).
- **변경**: `secrets/redact.py`(패턴 + `redact(text, phone=...)` 옵션 — 호출부 기본값 True), 설정 키.
- **테스트**(+2): ① 휴대전화·유선·`+82` 형식 → `[PHONE]` ② 카드·주민번호는 기존대로 `[CARD]`·`[RRN]`, 일반 숫자(금액·버전 `1.2.3`)는 건드리지 않음, 설정을 끄면 마스킹 안 함.

## D. 승인 강화 — `approvals.deny` · 영구 허용(Hermes `command_allowlist` 변형)

- **지금**: 승인 카드는 [실행]/[취소] + 승인 모드에서 [이번 대화 동안 허용]만 있고, 앱을 껐다 켜면 사라진다. 자율 모드에서도 절대 막는 명령 규칙은 없다.
- **할 일**:
  1. **금지 규칙** `approvals.deny`: 문자열 목록(대소문자 무시 `fnmatch`). `shell_exec` 명령이 걸리면 승인·자율 모드 모두에서 거부(관찰 "금지된 명령이에요: …"). 읽기 전용 모드는 이미 전부 거부.
  2. **영구 허용** `command_allowlist`(이름은 헤르메스와 같게): 승인 카드에 [앞으로 항상 허용] 체크박스 추가 → 승인하면 그 범위를 `app_settings` 에 저장(재시작해도 유지).
     - `fs_write` → `fs_write:<부모 폴더>` (기존 `policy.session_scope` 키 재사용)
     - `http_request` 쓰기 → `http_request:<메서드>:<호스트>` (같은 키)
     - `shell_exec` → `shell:<정확한 명령 문자열>` (그 명령 한 줄만, 접두어·와일드카드 없음)
     - 설정 '안전·정리' → '영구 허용 목록'에서 항목별 [삭제].
     - `fs_delete` 는 영구 허용 대상에서 제외(삭제는 항상 묻는다).
- **변경**: `core/policy.py`(`deny` 검사 추가, `check(..., deny=...)`, `persistent_scope(tool, args)` 헬퍼), `api/routes_chat.py`(승인 처리에서 `always_allow` 를 설정에 저장·이벤트 `allow_for_always` 안내), `core/runner.py`(`cfg["deny"]`·`cfg["persistent_allow"]` 를 policy 에 전달), `api/routes_settings.py`(목록 키 검증), `web/chat.js`(체크박스 2번째), `web/settings.js`(영구 허용 목록 + 금지 규칙 입력칸).
- **테스트**(+5): ① 금지 규칙에 걸린 명령이 자율 모드에서 거부(카드 없음) ② 승인 모드에서도 카드 없이 거부 ③ `shell_exec` "앞으로 항상 허용" → 같은 명령은 카드 없이 실행, 다른 명령은 카드 ④ `fs_write` 같은 폴더 영구 허용 → 새 세션에서도 카드 없음(재시작 시뮬레이션: 새 client) ⑤ 설정에서 삭제하면 다시 카드, `fs_delete` 는 영구 허용 불가.

## E. 기억 넛지·상한 — `memory.nudge_interval` · `memory.memory_char_limit`

- **지금**: 기억 추출은 run 이 끝난 뒤(reflection)에만 돈다. `MEMORY.md` 프롬프트 반영 상한은 `MEMORY_PROMPT_LIMIT = 1500` 고정, 자동 패치도 1,500자 넘으면 건너뛴다.
- **할 일**:
  - `memory.nudge_interval` 10: 세션의 사용자 메시지 수가 10·20·30… 번째일 때, 그 실행의 시스템 프롬프트 끝에 한 줄 — "긴 대화가 이어지고 있어요. 사용자가 알려 준 오래 남을 사실(이름·선호·환경·규칙)이 새로 생겼으면 답변 끝에 '기억할 것: …' 한 줄로 적어 주세요." (브로콜리에는 모델이 부르는 기억 도구가 없고 반영은 reflection 이 하므로, 대화록에 남겨 다음 정리에 잡히게 하는 방식)
  - `memory.memory_char_limit` 2200: `MEMORY_PROMPT_LIMIT` 를 설정값으로(기본 2,200, 0 = 상한 없음). `memory.py` 프롬프트 반영·자동 패치 상한, `reflection.py` 가 같은 값을 쓰게.
- **변경**: `core/runner.py`(턴 수 계산 → `build_system_prompt(nudge=...)` 또는 `[안내]` 메시지 한 줄), `core/memory.py`·`core/reflection.py`(상한을 설정에서 읽는 헬퍼), 설정 키 2개.
- **테스트**(+2): ① 사용자 메시지 10번째 실행의 프롬프트에 넛지 문구 포함, 9번째에는 없음 ② `memory_char_limit` 100 으로 두면 프롬프트 반영·자동 패치 모두 100자에서 끊김, 0 이면 상한 없음.

## F. 자동 정리 · 웹 캐시 · 압축 보호 구간

| 항목 | 지금 | 할 일 |
|---|---|---|
| `sessions.auto_prune` 외 | 대화는 사용자가 지우지 않으면 무한히 쌓임(`sessions.archived` 컬럼은 있고 목록에서 숨김) | **기본 꺼짐**(D5). 켜면 `sessions.retention_days` 90일 지난 대화 삭제 — 앱 시작 시 `sessions.min_interval_hours` 24 에 한 번만(`app_settings` 에 마지막 정리 시각 기록). 진행 중 run 이 있는 대화·최근 24시간 내 대화는 남김. 삭제 개수를 `notice` 가 아니라 로그·`GET /api/health` 에 `last_prune` 으로 노출 |
| `web.cache_enabled`·`cache_ttl_minutes` 20 | 같은 질문을 다시 하면 매번 엔진을 침 | `web_search` 결과만 디스크 캐시 `<데이터 폴더>/cache/web/<쿼리해시>.json` (TTL 20분, D6). 결과 없음·오류는 캐시 안 함. `fetch_url` 본문은 캐시 안 함 |
| `compression.protect_first_n` 3 · `min_tail_user_messages` 1 · `max_attempts` 3 | 최근 12개 유지·오래된 6개·3,000자 고정 | 첫 메시지 3개(첫 요청·첫 답)는 요약 대상에서 제외, 최근 사용자 메시지 1개는 항상 원문 유지, 요약 실패 시 최대 3회 시도(D7) |

- **변경**: `core/maintenance.py`(신규: `prune_sessions(conn, settings)`), `app.py`(시작 시 1회 호출), `tools/web.py`(캐시 조회·저장), `core/compression.py`(보호 구간·재시도), 설정 키 6개.
- **테스트**(+4): ① 91일 지난 대화만 삭제·진행 중 대화 보존·auto_prune 꺼짐이면 아무것도 안 함 ② 검색 캐시: 같은 쿼리 두 번째는 엔진 요청 0회·TTL 지나면 다시 요청 ③ 압축: 첫 3개 메시지가 요약문에 안 들어가고 최근 사용자 메시지 원문 유지 ④ 요약 콜백이 2번 실패 후 3번째 성공하면 요약 저장.

## G. 도구 출력 상한 · 로그 회전

- **도구 출력**: `tool_output.max_chars` 4000(현재 `MAX_OBSERVATION` 유지)·`max_lines` 200·`max_line_chars` 2000 — 모델에게 가는 `[도구 결과]` 관찰에만 적용(도구 원본 상한 `fs_read` 20,000 등은 유지).
- **로그**: `logging.level` info·`logging.max_size_mb` 5·`logging.backup_count` 3 — `logs/` 아래 앱이 쓰는 로그 파일(창 모드 진단 `window.log`, 서버 로그 있으면 함께)을 5MB 넘으면 `.1`, `.2`, `.3` 으로 회전.
- **테스트**(+2): ① 긴 관찰이 `max_lines`·`max_line_chars` 에서 잘리고 안내 문구가 붙음 ② 작은 파일 크기로 회전 옵션을 주면 `.1`·`.2` 백업이 생기고 3개를 넘지 않음.

## H. 설정 화면 '안전·정리' 섹션

- `web/settings.js` 에 카드 하나 추가(기존 `renderMcp`·`renderBackup` 옆):
  - 사이트 차단: 켜기 체크 + 도메인 텍스트영역(한 줄에 하나)
  - 명령 금지 규칙: 텍스트영역(한 줄에 하나)
  - 영구 허용 목록: 항목 목록 + [삭제]
  - 기억 상한(숫자, 2200), 기억 넛지 간격(숫자, 10)
  - 대화 자동 정리(체크, 기본 꺼짐) + 보관 일수(90)
  - 웹 검색 캐시(체크) + 유지 시간(분, 20)
- 정적 가드 테스트 갱신(새 UI 문자열·`window.Hermes` 규칙·`glass` 금지어), 브라우저 실측(1280×800, 가짜 서버) 후 스크린샷 `docs/screenshots/m3-2-settings-safety.png`.

---

## 결정 (D1~D8) — (A)가 추천 기본값

| # | 질문 | (A 추천) | (B) |
|---|---|---|---|
| D1 | 사이트 차단 기본값 | `enabled: true`, 도메인 목록 **빈 상태**로 시작(사용자가 추가) | 기본 차단 목록 내장(광고·추적 도메인 등) — 일반 웹 읽기를 방해하므로 추천 안 함 |
| D2 | 지침 파일 보호 범위 | 데이터 폴더의 `SOUL.md`·`MEMORY.md`·`skills/*.md`·`vault.dat`·`hermes.db*`·`location.txt` — 자율 모드에서도 승인 | `SOUL.md`·`MEMORY.md`·`skills/*.md` 만 |
| D3 | 금지 규칙 기본값 | 내장 5개(편집 가능): `rm -rf *`, `git push --force*`, `shutdown*`, `format *`, `reg delete *` — 대소문자 무시 fnmatch, 자율·승인 모드 모두 차단 | 빈 목록으로 시작(사용자가 추가) |
| D4 | 영구 허용 범위 | 승인 카드 [앞으로 항상 허용]: `fs_write`(같은 폴더)·`http_request` 쓰기(같은 호스트+메서드)·`shell_exec`(정확히 그 명령 한 줄). `fs_delete` 제외. 설정에서 삭제 가능 | `shell_exec` 만 영구 허용(파일 쓰기는 '이번 대화'만) |
| D5 | 세션 자동 정리 기본값 | **꺼짐**(사용자가 켜야 90일 지난 대화 삭제, 시작 시 24시간에 1회) | 켜짐(기본 90일) |
| D6 | 웹 캐시 범위 | `web_search` 결과만 캐시(TTL 20분), `fetch_url` 본문은 캐시 안 함 | 둘 다 캐시 |
| D7 | 압축 방식 | 기존 글자 기반 유지 + 보호 구간(첫 3개·최근 사용자 1개)·재시도 3회 | 토큰 추정(글자/2.5) 기반 임계로 전환 |
| D8 | 도구 출력 상한·로그 | 관찰 상한 기본 유지(4,000자) + 줄 200·줄 길이 2,000자, 로그 5MB·3개 회전 | 헤르메스 값 그대로(50KB·2,000줄·2,000자 — 토큰 사용량 증가) |

승인 문구 예: `승인, D1~D8 모두 A로`

---

## 이번에 하지 않는 것

- **M3-3**: 스킬 큐레이터, 최종 답변 토큰 스트리밍.
- **M3-4**: 작업별 보조 모델, 폴백 목록, `tool_search`, 프로젝트 지침 파일(`AGENTS.md` 류), 진단·시간대, 외부 스킬 폴더.
- **B급(추후)**: cron 예약 작업, TTS/STT, 이미지 입력, 자율 목표 모드, 로컬 LLM 감지, 코드 커널, 업데이트 확인, 타이핑 지연.
- `approvals.mode` 의 LLM 판정관(`smart`), `privacy.redact_pii` — 비용·오탐 리스크로 제외 유지.
- 스키마 변경 없음.

## 위험 · 주의

- **기존 테스트 영향**: `policy.check` 시그니처에 인자 추가(기본값 None 유지 → 기존 호출 호환). `redact()` 기본 동작이 바뀌므로(전화번호 마스킹 추가) 기존 테스트 픽스처에 전화번호 모양 숫자가 없는지 확인. 설정 키 수가 늘어 `test_web.py` 정적 가드(설정 화면 문자열) 갱신 필요.
- **자율 모드 회귀**: 금지 규칙·지침 파일 보호가 자율 모드 흐름 테스트(기존 `test_loop` 자율 시나리오)에 걸리지 않는지 확인 — 테스트는 `.txt`·`.md` 파일이라 B 보호 대상 밖.
- **영구 허용은 강력한 권한**: 설정 화면에서 목록이 항상 보이게 하고, 승인 카드에는 기본 체크 해제. `fs_delete`·지침 파일은 영구 허용 불가.
- **세션 자동 정리는 데이터 삭제**: 기본 꺼짐 + 시작 시 1회 + 진행 중 대화 보존. 삭제 전 자동 백업은 하지 않음(전체 백업 기능은 M2-5에 있음 — 필요하면 D5 변경으로 요청).
- **웹 캐시**: 검색 결과가 20분까지 오래될 수 있음 — TTL 설정으로 조절, 실패·0건은 캐시 안 함.
