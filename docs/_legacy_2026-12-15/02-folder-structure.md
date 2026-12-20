# 02. 프로젝트 폴더 구조 — Hermes KR

> 기준: v2.1 6장의 구조를 **PC 앱(단일 파이썬 패키지)** 에 맞게 단순화. 각 항목 한 줄 책임. `(M1)`은 M1에서 만드는 것, `(M2~)`는 후속.

```
C:\Users\...\hermes-kr\
├─ README.md                     # 프로젝트 소개·실행 방법·용어 사전(초보자용)
├─ pyproject.toml                # 프로젝트 메타·의존성(FastAPI, uvicorn, pydantic, httpx, pytest ...)
├─ uv.lock                       # 의존성 고정(uv)
├─ .gitignore                    # data/, .venv/, .env, vault.dat, __pycache__ 제외
├─ .env.example                  # 개발용 환경변수 예시(데이터 경로·포트) — 비밀키는 넣지 않음
├─ docs/
│  ├─ 00-interview-decisions.md  # 인터뷰 확정 사항(기준 문서)
│  ├─ 01-architecture.md         # 컴포넌트 경계·데이터 흐름·M1 범위
│  ├─ 02-folder-structure.md     # 이 문서
│  ├─ 03-db-schema.md            # DB 스키마 설명 + 테이블별 규칙
│  ├─ 04-api-contract.md         # 로컬 API 계약(엔드포인트·요청/응답·SSE)
│  ├─ 05-state-machine-and-policy.md # 상태 전이표·스위퍼·정책표·도구 계약
│  └─ runbook.md                 # (M1) 자주 하는 작업·문제 해결·테스트 실행법
├─ migrations/
│  └─ 0001_init.sql              # (M1) SQLite 초기 스키마(테이블·인덱스·트리거). db/migrate.py가 순번대로 적용
├─ src/
│  └─ hermes_kr/                 # 파이썬 패키지 하나(서버 시절 packages/* → 앱에서는 이 안의 하위 폴더)
│     ├─ __init__.py             # 버전 상수
│     ├─ __main__.py             # `python -m hermes_kr` 진입 → main.run()
│     ├─ main.py                 # (M1) 설정 로드 → DB 마이그레이션 → FastAPI/실행기/스위퍼 시작, 브라우저/창 열기
│     ├─ config.py               # (M1) 경로(%LOCALAPPDATA%\HermesKR), 포트, 기본 예산·환율, 상수(MAX_STEPS 기본 12 등)
│     ├─ db/
│     │  ├─ connection.py        # (M1) SQLite 연결(WAL, foreign_keys, busy_timeout), BEGIN IMMEDIATE 헬퍼
│     │  ├─ migrate.py           # (M1) migrations/*.sql 순서 적용, schema_migrations 기록
│     │  └─ repos/               # (M1) 테이블별 SQL 함수 모음(비즈니스 규칙 없음)
│     │     ├─ sessions.py       #   sessions·messages
│     │     ├─ runs.py           #   runs(생성·전이·lease·attempt·resume_kind·pending_*)
│     │     ├─ steps.py          #   run_steps(스텝 1행, step_no 증가는 여기서만)
│     │     ├─ tool_calls.py     #   tool_calls(idempotency_key 선점, 상태·출력)
│     │     ├─ approvals.py      #   approvals(최신 1건 조회, 결정·만료)
│     │     ├─ events.py         #   run_events(append-only, SSE 커서)
│     │     ├─ schedules.py      #   schedules·watches·watch_checks (M2 주로)
│     │     ├─ notifications.py  #   notifications (M2)
│     │     ├─ memories.py       #   memories·memories_fts·conversation_summaries (M4)
│     │     ├─ usage.py          #   llm_usage(일/월 합계)
│     │     └─ settings.py       #   app_settings(key/value)
│     ├─ orchestrator/
│     │  ├─ loop.py              # (M1) run_loop 의사코드 구현(ask_user·approval·denied·verify·persist)
│     │  ├─ states.py            # (M1) 상태 상수·전이표·InvalidTransition·transition() (run_events 기록)
│     │  ├─ runner.py            # (M1) queued run 소비, lease·heartbeat, run_loop 호출, 예외 시 재큐/실패
│     │  ├─ sweeper.py           # (M1) 잡 ①lease ②승인TTL ③deadline (④schedule은 M2), 시작 시 1회+주기
│     │  ├─ planner.py           # (M1) planner.next: 컨텍스트 조립 → llm 호출 → JSON Schema 검증 → 폴백 → 예산 차감
│     │  ├─ verify.py            # (M1) verify: verify_rules 우선, 필요 시 LLM 판정(실패 1회 재시도→verification_failed)
│     │  ├─ context.py           # (M1) 컨텍스트 조립 순서 고정(시스템→장기기억→회기요약→작업기억→run 이력)
│     │  └─ budget.py            # (M1) run/일/월 상한 검사, 예상 토큰 검사, 사용량 커밋
│     ├─ llm/
│     │  ├─ client.py            # (M1) OpenAI 호환 HTTP(chat/completions, models) — httpx, 타임아웃·오류 분류
│     │  ├─ schemas.py           # (M1) planner 출력 JSON Schema, verify LLM 출력 스키마
│     │  ├─ pricing.py           # (M1) /v1/models pricing(USD/token) → KRW 환산, 단가 캐시
│     │  └─ errors.py            # (M1) transient/rate_limit/auth/permanent 분류 + Retry-After 파싱
│     ├─ tools/
│     │  ├─ base.py              # (M1) Tool 계약(dataclass)·ToolRegistry·bind(input_schema 검증)·INVALID
│     │  ├─ fetch_url.py         # (M1) L0: URL → 본문 텍스트 추출(정적 HTML), 길이 제한·타임아웃·SSRF 차단
│     │  ├─ get_current_time.py  # (M1) L0: 현재 시각(Asia/Seoul, ISO)
│     │  ├─ web_search.py        # (후속) L0: 오픈게이트웨이 SEARCH 옵션 시험 / 네이버 검색 BYOK
│     │  ├─ kakao_send.py        # (후속) L2: 카카오톡 '나에게 보내기'
│     │  ├─ naver_mail.py        # (후속) L0/L2: 메일 읽기/초안/발송
│     │  └─ shopping_search.py   # (후속) L0: 국내 쇼핑 검색·가격 비교(결제는 사용자 인계)
│     ├─ policy/
│     │  ├─ permissions.yaml     # (M1) 도구별 등급표(L0/L1/L2/denied) — 코드가 읽는 정적 테이블
│     │  └─ gate.py              # (M1) policy.check(run, call) → allow/needs_approval/denied, args_hash, 반복 우회 탐지
│     ├─ secrets/
│     │  ├─ vault.py             # (M1) Windows DPAPI 암호화 저장/읽기(vault.dat), credential_ref 해석
│     │  └─ redact.py            # (M1) 로그·도구 출력 마스킹(카드·주민번호·전화·토큰·api key 패턴)
│     ├─ memory/                 # (M4)
│     │  ├─ writer.py            #   기억 쓰기(명시적 사실·승인 선호만, confidence·sensitivity·expires_at)
│     │  ├─ retrieve.py          #   하이브리드 검색(FTS5 + 임베딩 코사인), top_k 상한, 임계 미달 시 빈 결과
│     │  └─ summarize.py         #   회기 요약(70% 도달 시 오래된 구간, 프롬프트 버전, 실패 시 미압축)
│     ├─ notify/
│     │  └─ local.py             # (M2) 앱 내 알림·트레이, notifications 기록
│     ├─ observability/
│     │  ├─ logging.py           # (M1) 구조화 JSON 로그(파일 회전), run_id·step_no 필수, 리댁션 통과
│     │  └─ trace.py             # (M1) run_events → 단계별 타임라인 조회(화면 진행 표시용)
│     └─ api/
│        ├─ app.py               # (M1) FastAPI 생성, 토큰 미들웨어, 정적 web/ 서빙, /openapi.json
│        ├─ deps.py              # (M1) 토큰 검사·DB 핸들·공용 의존성
│        ├─ routes_sessions.py   # (M1) /api/sessions, /api/sessions/{id}/messages
│        ├─ routes_runs.py       # (M1) /api/runs, /api/runs/{id}, /events(SSE), /input, /cancel, /approvals
│        ├─ routes_settings.py   # (M1) /api/settings(GET/PUT), /api/settings/test-llm, /api/models, /api/usage
│        ├─ routes_schedules.py  # (M2) /api/schedules
│        ├─ routes_notifications.py # (M2) /api/notifications
│        └─ schemas.py           # (M1) 요청/응답 pydantic 모델(계약의 실행 가능한 형태)
├─ web/                          # (M1) 로컬 채팅 UI — 순수 HTML/CSS/JS, 빌드 도구 없음
│  ├─ index.html                 # 채팅 화면 + 설정 탭(한 파일에 탭으로)
│  ├─ app.js                     # API 호출, SSE 구독, 승인 카드, 진행 표시
│  └─ style.css                  # 스타일(한국어 UI)
├─ scripts/
│  ├─ dev.ps1                    # 개발 실행 도우미(uv venv 생성·의존성 설치·앱 실행)
│  ├─ test.ps1                   # 테스트 실행(uv run pytest)
│  └─ build_exe.ps1              # (포장 단계) PyInstaller 빌드 — M1에서는 비움/주석
├─ tests/
│  ├─ conftest.py                # (M1) 임시 SQLite DB·가짜 LLM·가짜 도구·fastapi TestClient 픽스처
│  ├─ fakes/
│  │  ├─ fake_llm.py             # (M1) 시나리오 스크립트로 planner/verify 응답을 돌려주는 가짜 두뇌
│  │  └─ fake_tools.py           # (M1) 성공/실패/지연 도구, 외부 상태 재확인(reconcile) 검증용
│  ├─ unit/
│  │  ├─ test_transitions.py     # (M1) 전이표 전수(허용/비허용)
│  │  ├─ test_args_hash.py       # (M1) 정규화 해시·재승인
│  │  ├─ test_policy.py          # (M1) allow/needs_approval/denied, 반복 우회
│  │  ├─ test_loop.py            # (M1) 루프 분기(ask_user·denied·verify 실패·예산·step_no 1회 증가)
│  │  ├─ test_budget.py          # (M1) 토큰·원화 상한, llm_usage 합계
│  │  └─ test_redact_vault.py    # (M1) 마스킹, DPAPI 저장/복원(Windows), 평문 부재
│  └─ integration/
│     ├─ test_api_flow.py        # (M1) 세션→메시지→run→SSE→완료
│     ├─ test_resume_after_kill.py # (M1) 실행기 강제 중단 후 재기동 → 같은 지점 재개·부작용 1회
│     └─ test_sweeper.py         # (M1) ①lease ②승인TTL ③deadline
└─ data/                         # (gitignore) 개발용 DB·로그·임시파일 (HERMES_KR_DATA_DIR=./data 일 때)
```

---

## v2.1 6장과의 대응

| v2.1 | Hermes KR | 이유 |
|---|---|---|
| `apps/api`, `apps/worker` | `src/hermes_kr/api`, `src/hermes_kr/orchestrator` | PC 앱은 프로세스 1개, 역할만 분리 |
| `packages/*` | `src/hermes_kr/*` | 배포가 단순한 단일 패키지 |
| `infra/` (docker-compose) | 없음 | 서버·컨테이너 없음 |
| `docs/api.md` | `docs/04-api-contract.md` + FastAPI 자동 `/openapi.json` | 코드가 계약을 강제 |
| `notify` (APNs/FCM) | `notify/local.py` + (후속) 카카오 | 서버 없음 |
| DB `packages/db` | `src/hermes_kr/db` + `migrations/` | SQLite |

## 만드는 순서(의존 관계)

1. `config.py` → `db/connection.py` → `migrations/0001_init.sql` → `db/migrate.py` → `db/repos/*`
2. `secrets/vault.py`, `redact.py` → `llm/*` → `orchestrator/states.py` → `planner.py`, `verify.py`, `budget.py`
3. `tools/base.py`, `fetch_url.py`, `get_current_time.py` → `policy/*` → `orchestrator/loop.py`
4. `orchestrator/runner.py`, `sweeper.py` → `api/*` → `web/*` → `main.py`
5. `tests/*` (가짜 LLM으로 먼저 통과) → 실제 키로 수동 확인
