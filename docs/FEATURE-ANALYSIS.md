# 브로콜리 기능 전수 분석 — 지금 되는 것 · 더 만들 수 있는 것 · 오픈소스 연동

작성일: 2026-12-17
대상 코드: `<프로젝트 폴더>/src/broccoli` — **v0.4.0 + 미커밋 v0.5.0 작업 트리**(계획서 파트 1~5 구현·6 검증 통과, 7 릴리스만 남은 시점의 스냅샷)
방법: 모듈 전수 정적 분석(AST·grep) + 문서 대조(`README.md`, `docs/PROGRESS.md`, `docs/plan-v0.*`, `docs/plan-m*.md`, `docs/00-master-spec-v1.7.md`) + **실제 실행 검증**(전체 pytest, 로컬 서버 기동 스모크, 실제 HTTP 응답)

판정 기호

| 기호 | 뜻 |
|---|---|
| ✅ | 구현됐고 테스트·실행으로 동작을 확인함 |
| 🟡 | 구현됐지만 조건·제약·외부 의존이 붙음 |
| 🔜 | 코드가 없고 계획서·문서에만 있음 |
| ⛔ | 하지 않기로 했거나 구조적으로 불가능(현재 범위 밖) |

---

## 0. 30초 요약

브로콜리는 **"한국어 데스크톱 AI 에이전트 + 로컬 자동화 런타임"** 이다. 이미 갖춘 뼈대가 두껍다 — 에이전트 루프(계획→정책→실행→기록→재개), 승인 4단계 엔진, 도구 31종, 공급자 6종, 스킬 40종 번들, 예약(cron), MCP, 백업/복원, exe/설치 파일, 랜딩 페이지까지. **"무엇을 더 할 수 있나"의 답은 대부분 "기존 계층에 한 겹 얹기"** 로 끝나며, 새로 발명할 것은 거의 없다.

### 핵심 수치 (분석 시점 실측)

| 항목 | 값 | 비고 |
|---|---|---|
| 앱 버전 / DB 스키마 | 0.4.0 / v11 | `/api/health` 실응답으로 확인 |
| Python 소스 | 80파일 · 24,301줄 | `skills_bundled/` 제외 |
| 화면(JS/CSS/HTML) | 20파일 · 12,167줄 | vendor 포함 |
| 테스트 | 68파일 · 18,112줄 · **651개 통과(exit 0, 13:13 재실행)** | v0.5 테스트 3파일 28개 포함 |
| 내장 도구 | **31종** | `tools.all_tools()` 실제 열거 |
| 로컬 API 라우트 | **101개** | FastAPI 라우트 데코레이터 카운트 |
| 설정 키 | **124개**(중복 제거) | `routes_settings` 5개 집합 합집합 + `auxiliary.*` |
| DB 테이블 | 25개 + FTS5 가상 테이블 3개 | 스모크 DB `sqlite_master` 조회 |
| 기본 스킬 | 40개(번들 v6, 127파일 · md 116개) | `bundled_manifest.json` |
| 공급자 | 6종 + 보조 슬롯 4종 | Anthropic·OpenAI·Gemini·OpenGateway·직접 입력·로컬 |
| 배포물 | `Broccoli-Setup-0.4.0.exe`(약 52MB), portable zip(약 70MB), onedir | `dist/` |

### 한 줄 판정

- **이미 실사용 가능:** 파일 정리·검색·편집, PowerShell 실행(승인), 웹 검색·본문 읽기, PC 브라우저(Edge/Chrome) 자동화 + 로그인 인계, 한글 `.hwpx` 양식 채우기·공문 검수·문서 생성, 내 자료 RAG 검색, 예약 작업, 대화에서 기억·스킬 축적, MCP 도구, 백업/복원, 6개 공급자 BYOK.
- **가장 값싼 다음 확장:** ① 내 자료(RAG) 입력 형식 확대(docx·xlsx·pptx·hwp)와 로컬 임베딩 ② 스캔 PDF OCR ③ 외부 도구 의존 스킬(40개 중 설치 11·계정 인증 4·생략 2) 사전 점검·설치 안내 ④ 자동 업데이트(다운로드·설치) ⑤ PC 데이터 암호화(DB·첨부는 현재 평문).
- **오픈소스로 메울 수 있는 빈칸:** OCR(RapidOCR/Windows OCR), STT(faster-whisper/sherpa-onnx), TTS(Piper/Kokoro/Windows SAPI), 문서 변환(MarkItDown/Docling/python-docx 등), 로컬 임베딩(fastembed/sentence-transformers + sqlite-vec), 데스크톱 자동화(pywinauto), 자동 업데이트(Velopack), DB 암호화(SQLCipher).
- **앱 라이선스가 독점(All rights reserved)** 이라 **GPL/AGPL 코드를 프로세스 안에 링크·번들하면 안 된다**. 별도 프로세스(ffmpeg·SearXNG 등) 또는 허용적 라이선스(MIT/Apache/BSD)만 인프로세스/번들 대상으로 고른다.

---

## 1. 분석 방법과 검증 근거

| 검증 | 방법 | 결과 |
|---|---|---|
| 전체 테스트 | `.venv/Scripts/python.exe -m pytest -p no:warnings -q` (13:13, v0.5 테스트 추가분 포함 최종 상태) | **651개 실행 전부 통과, exit 0** (13:02 중간 실행에서는 623개 통과 — 그사이 추가된 v0.5 테스트 28개 반영) |
| 앱 실제 기동 | `BROCCOLI_DATA_DIR=<임시폴더> python -m broccoli --no-browser --port 8799` | "브로콜리 — 준비 완료", DB 스키마 v11, uvicorn 기동 확인 |
| 실제 HTTP | `GET /api/health`, `/api/settings`, `/api/skills`, `/api/doctor`, `/api/updates` | `{"ok":true,"name":"브로콜리","version":"0.4.0"}`, 스킬 40개, 업데이트 최신=0.4.0(`has_update:false`) |
| 인증 동작 | 토큰 없이 `/api/health` → 200, 토큰 없이 다른 `/api/*` → 차단(미들웨어) | `PUBLIC_API_PATHS = {"/api/health"}` 설계대로 |
| 도구 목록 | 파이썬으로 `broccoli.tools.all_tools()` 열거 | 31종, 각 `side_effect`·설명 확인 |
| 정적 분석 | 모듈 80개 AST 덤프(독스트링·공개 함수), `TODO/FIXME/NotImplementedError` 검색 | 스텁·미구현 표식은 `llm/base.py` 추상 메서드뿐 |
| 코드 규모 | 파일·줄 수 집계, `sqlite_master` 조회, 설정 키 집합 계산 | 표 0절 |

**이번 분석에서 하지 않은 것:** UI 클릭 실측(문서·스크린샷·기존 PROGRESS 기록에 의존), 실공급자 API 과금 호출, exe 패키지 재빌드. 또한 v0.5 작업이 동시 진행 중이어서 13:15 이후 코드는 달라질 수 있다.

---

## 2. 아키텍처 한 장 요약

```
┌─ 브로콜리.exe (PyInstaller onedir) ─────────────────────────────────────────┐
│  pywebview 창(Edge WebView2) ── 또는 ── 기본 브라우저  http://127.0.0.1:8765 │
│         │  정적 web/ (HTML/CSS/JS, 해시 라우터, SSE 관찰)                     │
│  FastAPI 로컬 API (101 라우트, 실행마다 새 Bearer 토큰, /api/health만 공개)         │
│         │                                                                    │
│  core/runner.py  에이전트 루프(스레드)                                        │
│    plan(JSON 1개) → policy.check → tool 실행 → 결과 관찰 → 반복 → 반영         │
│    ├─ llm/  Anthropic·OpenAI호환(OpenAI·Gemini·OpenGateway·custom·로컬)      │
│    ├─ tools/ 31종 (fs·shell·web·kb·session·http·browser·hwpx·system)         │
│    ├─ core/ memory·skills·reflection·compression·guardrails·checkpoints     │
│    ├─ core/cron.py 예약 스케줄러(15초 tick, croniter)                         │
│    ├─ core/mcp.py MCP 클라이언트(stdio / Streamable HTTP)                     │
│    ├─ core/browser.py + cdp.py  Edge/Chrome 전용 프로필 헤드리스 CDP          │
│    └─ core/hwpx_engine.py + kordoc_client.py  번들 Node 워커(kordoc 4.25.93)  │
│  SQLite(data/broccoli.db, WAL, FTS5 3종) · vault.dat(DPAPI) · skills/*.md   │
└─────────────────────────────────────────────────────────────────────────────┘
외부: LLM API / 검색·추출 API / MCP 서버 / Edge·Chrome / Node(kordoc) / PowerShell
```

**데이터 폴더** (기본 `%LOCALAPPDATA%\Broccoli`, `BROCCOLI_DATA_DIR` 또는 `location.txt` 포인터로 변경)

| 경로 | 내용 |
|---|---|
| `data/broccoli.db` | 대화·실행·도구호출·승인·이벤트·기억·스킬캐시·사용량·설정·KB·첨부메타·MCP·예약·체크포인트·이동기록 (25테이블 + FTS5 3) |
| `vault.dat` | DPAPI 암호화 키 금고(공급자 키 + 이름 있는 외부 API 키) |
| `skills/` | 스킬 원본 `.md`(+`skill_versions`로 이력) · `skills_trash/` |
| `MEMORY.md`, `SOUL.md` | 사람이 읽는 장기 기억·성격 |
| `attachments/` | 업로드 원본(이미지·PDF·오피스) |
| `checkpoints/<run_id>/` | 쓰기·삭제 직전 백업(≤5MB·파일만) |
| `trash/` | `fs_delete` 기본 휴지통 |
| `browser/profile/` | 브로콜리 전용 Edge/Chrome 프로필(로그인 세션 유지) |
| `logs/`, `backups/` | 로그(회전), 수동/자동 백업 |

---

## 3. 기능 전수 분석 (하나하나)

### 3.1 대화·에이전트 실행 루프 (`core/runner.py` 2,110줄)

| # | 기능 | 상태 | 근거·실제 동작 | 제약 |
|---|---|---|---|---|
| 1 | JSON 계획 루프 | ✅ | LLM이 `{"action":"tool" / "tool_batch" / "respond" / "ask_user", ...}` JSON 하나를 내면 파서(`planner.py`)가 검증·실행 | 자유 텍스트 응답은 부분 파싱으로 구제 |
| 2 | 병렬 도구 배치 | ✅ | `tool_batch` — 승인 불필요한 읽기·검색만 한 턴 최대 6개(프롬프트 규칙), runner가 ThreadPool 실행 | 승인 필요 도구는 배치 불가 |
| 3 | 되묻기 | ✅ | `ask_user` → `waiting_input` → `/api/runs/{id}/input` | `agent.clarify_timeout`(코드 기본 90초, 설정 화면 표시 기본 120초, 0=끄기) 만료 시 `canceled(clarify_timeout)`; 브라우저 takeover 대기는 600초 별도 |
| 4 | 승인 4모드 | ✅ | `smart`(기본)/`ask`/`yolo`/`readonly`, 옛 `approve→ask`·`autonomy→yolo` 별칭 마이그레이션 | 모드별 규칙은 `policy.py` 799줄 |
| 5 | smart 보조 판정 | ✅ | `NEEDS_APPROVAL`일 때만 보조 슬롯 `approval_judge`가 엄격 JSON `{decision,risk,reason}`; `allow+low`만 자동, 나머지 fail-closed | 삭제·보호파일·민감·외부전송은 판정 대상 제외(항상 카드) |
| 6 | 영구 차단(HARD_DENY) | ✅ | 디스크 포맷·셧다운·`reg delete`·`diskpart`·`bcdedit`·드라이브 루트 재귀 삭제·인코딩 실행 우회 등 — 모든 모드 공통 | 사용자 설정으로 해제 불가 |
| 7 | 세션 자동 허용 | ✅ | "이번 대화 동안 허용": 폴더 쓰기 `fs_write:<parent>`, 허용 폴더 편집 전체, HTTP `메서드:호스트`, 브라우저 `사이트`, 읽기전용 셸 전체 | 삭제·위험 셸·hwpx 쓰기·보호파일은 항상 카드 |
| 8 | 승인 카드·diff·만료 | ✅ | `waiting_approval` + `/api/runs/{id}/approvals`, TTL `approval_ttl_s`(기본 300초), 미리보기(`preview`)·diff | 바이너리 삭제 미리보기는 메타만 |
| 9 | 중단·재개 | ✅ | `waiting_*`에서 멈추고 같은 run 재시작 시 `run_steps`·`tool_calls`·`approvals`로 이어감; 도구 멱등키 `run_id:step_no:tool` | — |
| 10 | 즉시 취소 | ✅ | `POST /api/runs/{id}/cancel` → `threading.Event`; LLM·셸 폴링 취소, 취소 턴 경계 메시지 저장 | — |
| 11 | 단계·시간·비용 상한 | ✅ | `agent.max_steps`(기본 60), `agent.run_budget_seconds`, 예산 경고 비율, 월 한도(`budget.monthly_cap_krw`) | — |
| 12 | 일시 오류 재시도 | ✅ | `transient/rate_limit` 같은 모델 1회 재시도 후 다음 후보; `auth/permanent/policy` 폴백 금지 | 재시도 지연 1s·2s |
| 13 | 모델 폴백 체인 | ✅🔜 | 명시 폴백(최대 3)은 기존; **v0.5에서 같은 공급자 자동 체인**(`llm/fallback.py`: family·model_tier·auto_ladder) 추가, 작업 트리에 반영·테스트 13개 | 로컬·custom은 자동 체인 제외; 다른 공급자 키로는 절대 대체 안 함 |
| 14 | 최종 답변 스트리밍 | ✅ | `streaming.enabled`(기본) SSE `token` 이벤트; 보조 slurp 버퍼·편집 간격·커서 설정 | 도구 단계 진행은 스트리밍 아님(폴링 0.15s SSE) |
| 15 | 빈 응답 복구 | ✅ | `agent.empty_response_guard` 3단(도구 없는 재요청 → 보조 모델 → 완료 도구·파일 안내) | — |
| 16 | 중간 종료 방지·검증 강제 | ✅ | `agent.task_completion_guidance`·`verify_on_stop`(코드 파일 수정 후 검증 0회면 넛지, 최대 2회) | 코드 확장자 목록 기준 |
| 17 | 반복 호출 가드 | ✅ | `guardrails.py`: exact_failure·same_tool_failure·idempotent_no_progress 경고/중단 + `loop_caps.max_web_searches` | 임계 0이면 끔 |
| 18 | 검색·탐색 예산 | ✅ | `web_search`+`fetch_url` 합계 4회, `kb_search` 3회 런타임 강제(이후 호출 거부/안내) | — |
| 19 | 기억 넛지 | 🟡 | `memory.nudge_interval`(기본 10) 사용자 턴마다 "기억할 것:" 안내 | 예약 실행에서는 끔 |
| 20 | 긴 대화 압축 | ✅ | 최근 12개 유지, 앞부분 요약(보조 모델), `compression.protect_first_n` 등 보호 구간, 3회 재시도 | 요약은 `conv_summary.<session>`에 저장 |
| 21 | 자율 목표 모드 | ✅ | `goals.max_turns`(기본 60)·`max_minutes`, 월 예산 초과 시 시작 차단, 진행 중 예산 도달 시 중단, 자동 꺼짐 | 승인 카드 도구는 처리 규칙 따름 |
| 22 | 도구 호출 중복 차단·경로 재사용 | ✅ | 같은 (도구, 인자) 재호출 dedupe, 최근 찾은 경로 프롬프트 주입 | `DEDUPE_TOOLS` 7종 |
| 23 | 작업 되돌리기 | ✅ | `/api/runs/{id}/rollback`(체크포인트 복원), `/api/runs/{id}/undo-moves`(이동 되돌리기) | 폴더 삭제·5MB 초과 파일은 불가 |
| 24 | run 후 백그라운드 정리 | ✅ | 완료 후 별도 스레드로 기억·스킬 후보 추출(reflection), 제목 자동 생성, 사용량 기록 | SSE `done` 지연 안 함(관찰용 post_run 스트림만 최대 대기) |

### 3.2 내장 도구 31종 (실제 등록 목록 기준)

**파일·폴더 12종** — 모든 경로는 `allowed_folders`(비어 있으면 사용자 홈) 안이어야 함(밖은 승인 후)

| 도구 | 등급 | 상태 | 내용·제약 |
|---|---|---|---|
| `fs_list` | read | ✅ | 목록, 최대 200개 |
| `fs_read` | read | ✅ | 텍스트 20,000자 상한(요청 500~20,000) |
| `fs_search` | read | ✅ | 이름+내용 검색, 최대 50건·파일당 512KB, `re:` 정규식, 바이너리 확장자 건너뜀 |
| `fs_write` | write | ✅ | 생성/덮어쓰기(`mode=overwrite` 필요), 부모 폴더 자동 생성, 체크포인트 |
| `fs_mkdir` | write | ✅ | 폴더 생성(같은 이름 폴더면 성공) |
| `fs_move` | write | ✅ | 1건 이동, 같은 이름 덮어쓰기 금지·`on_conflict` |
| `fs_batch_move` | write | ✅ | 최대 300건, 승인 카드 1장, 되돌리기 기록(`move_batches`/`move_ops`) |
| `fs_plan_organize` | read | ✅ | 확장자/날짜별 정리 계획만(실행 안 함) |
| `fs_delete` | destructive | ✅ | 기본은 데이터 폴더 `trash/`로 이동, `permanent=true`면 완전 삭제, **항상 승인**, 모든 허용 루트 삭제 금지, 체크포인트(파일·≤5MB) |
| `fs_batch_delete` | destructive | ✅ | 최대 200건, 승인 1장, 부분 실패 반환 |
| `fs_disk_usage` | read | ✅ | 드라이브 전체/사용/남음(드라이브 루트 조회 허용) |
| `fs_large_files` | read | ✅ | 허용 폴더 아래 `min_size_mb`(기본 10)·최대 50건 |

**터미널 1종**

| 도구 | 등급 | 상태 | 내용·제약 |
|---|---|---|---|
| `shell_exec` | shell | 🟡 | PowerShell 명령 1줄, 30초 타임아웃, 출력 8,000자, 하드 블록(포맷·셧다운·레지스트리 삭제·재귀 루트 삭제·`-EncodedCommand` 등), 읽기 전용 prefix 화이트리스트(`cmd_readonly` 계열), 체인(`;`·`&&`·파이프 리다이렉트) 제한. 자율/smart에서도 human-only 명령은 승인 |

**웹 2종**

| 도구 | 등급 | 상태 | 내용·제약 |
|---|---|---|---|
| `web_search` | read | 🟡 | 키 없이 keenable 공개 API → Bing HTML → DuckDuckGo HTML 순 시도. 결과에 `provider` 표기. 엔진 측 차단·품질 변동 가능 |
| `fetch_url` | read | 🟡 | 직접 다운로드→HTML 텍스트화, 300자 미만이면 keenable 추출 → Jina Reader. **스킬 문서에 "Jina 익명 접근 종료(401)" 언급** — 대체 경로 신뢰도 낮음. localhost·사설망 차단, 최대 1.5MB·6,000자 |

**자료·기록·외부 연동 4종**

| 도구 | 등급 | 상태 | 내용·제약 |
|---|---|---|---|
| `kb_search` | read | ✅ | 내 자료 문단 검색(FTS5 bm25 + 선택 임베딩 RRF, top 4, 5초) |
| `session_search` | read | ✅ | 다른 대화방 FTS5 검색(현재 방 제외) |
| `http_request` | write성 | 🟡 | 스킬용 외부 API. GET/HEAD 무승인, POST/PUT/PATCH/DELETE 승인. 금고 이름 있는 키 `named:<이름>` 참조. SSRF 가드·리다이렉트 홉마다 재검사·타 호스트 헤더 제거 |
| `system_info` | read | ✅ | OS·CPU·RAM·GPU·디스크 사양(읽기 전용, 무승인) |

**PC 브라우저 7종** (`core/browser.py` 1,568줄 + `core/cdp.py` 303줄, Edge 없으면 Chrome)

| 도구 | 등급 | 상태 | 내용·제약 |
|---|---|---|---|
| `browser_open` | read | ✅ | 전용 프로필 헤드리스 CDP, 제목·주소·본문·요소 목록(ref e1…) 반환 |
| `browser_read` | read | ✅ | 다시 읽기(ref는 호출마다 갱신) |
| `browser_screenshot` | read | ✅ | 화면 캡처를 채팅 썸네일로(모델엔 메타만) |
| `browser_click` | write | ✅ | ref 또는 보이는 글자로 클릭. 결제·제출·삭제 등 위험 키워드면 승인 강제 |
| `browser_type` | write | ✅ | 입력(기본 기존 값 지움), `submit=true`는 항상 승인. 비밀번호·카드·OTP칸은 거부 |
| `browser_takeover` | read | ✅ | 로그인·2단계·캡차 때 같은 프로필의 실제 창을 띄우고 `[조작 완료 · 계속 진행]` 카드로 인계 |
| `browser_close` | read | ✅ | 프로세스 종료(프로필 유지), 유휴 10분·앱 종료 시 자동 종료 |

한계: 탭 관리·파일 업로드·다운로드 전용 도구는 없다. 페이지 안에서 실행하는 스크립트는 고정 주입 스크립트뿐(임의 JS 실행 도구 없음). 캡차 자동 우회는 없다(사람 인계).

**한글(.hwpx) 5종** (`core/hwpx_engine.py` 786줄 + 번들 `kordoc 4.25.93`(MIT) + Node 24.24.0, `kordoc_client.py` 252줄, 오프라인)

| 도구 | 등급 | 상태 | 내용·제약 |
|---|---|---|---|
| `hwpx_read` | read | ✅ | 문단·표(머리행·셀 요약·빈칸 좌표)·`{{마커}}`·본문 분석. `.hwp`는 임시 변환 후 읽기(디스크 잔존 안 함) |
| `hwpx_check` | read | ✅ | 8종 검사: `structure` `official` `hierarchy` `weekday` `amount` `residue` `pii` `blank` (행안부 공문 규약 □○-※·금액 한글 병기·날짜/요일 등) |
| `hwpx_fill` | write | ✅ | 서식 그대로 빈칸·표를 값으로 채워 **새 파일**로 저장(원본 불변, 이름 충돌 시 ` (1)`), 값 원문 결과 미포함(길이만), 승인 카드 diff |
| `hwpx_create` | write | ✅ | 4개 템플릿(`gongmun` `report` `plan` `minutes`) 또는 Markdown/계획으로 새 문서 |
| `hwpx_convert` | write | 🟡 | 구형 `.hwp` → `.hwpx` 사본(실험적, 원본 유지) |

한계: `.hwp` 직접 편집 불가(읽기·변환만). kordoc A안에서 PDF·OCR·수식·차트 등은 제외. 파일 30MB 상한. 원자적 저장(같은 폴더 `.tmp.hwpx`→검증→`os.replace`).

### 3.3 AI 연결 (BYOK) — `llm/`

| 기능 | 상태 | 내용·제약 |
|---|---|---|
| 공급자 6종 | ✅ | Anthropic(네이티브 `/v1/messages`), OpenAI·Google Gemini·OpenGateway·직접 입력(OpenAI 호환), 로컬(Ollama 11434·LM Studio 1234) |
| 키 저장 | ✅ | Windows DPAPI(`CryptProtectData`) → `vault.dat`, 화면·로그·DB·프롬프트 평문 노출 금지, `last4`만 표시 |
| 모델 목록·연결 테스트 | ✅ | `/models` 캐시 + 가벼운 채팅 프로브(키 필요한 공급자), 429/인증 오류 한국어 안내 |
| Gemini 1분 시작 마법사 | ✅(v0.5 작업 트리) | `gemini_wizard.js` + `POST /api/providers/gemini/quick-setup`: AI Studio 열기 → 클립보드 `AIza…` 감지(마스킹 확인) → 연결 테스트 후 금고 저장·기본 모델 2개 자동 설정 |
| 보조 슬롯 4종 | ✅ | `auxiliary.compression`(요약) · `title` · `reflection`(기억·스킬 정리) · `approval_judge`(smart 승인 판정). 없으면 `llm.aux_model` → 주 모델+폴백 |
| 폴백 | ✅ | 명시 최대 3 + v0.5 자동 체인(같은 공급자, family 유지, 경량 우선, 최대 2) |
| 추론 강도 | ✅ | 6단계 → 공급자별 파라미터 매핑(`llm/reasoning.py`), 미지원 모델 기억 |
| 이미지 입력(비전) | 🟡 | PNG/JPEG/WebP/GIF 10MB, 긴 변 1568px 리사이즈, `vision.replay_recent_images`·`agent.image_input_mode`, 모델 미지원 시 안내 — Anthropic·OpenAI·Gemini 등 비전 모델에 한함 |
| 최종 답변 스트리밍 | ✅ | OpenAI 호환 SSE·Anthropic SSE 파싱 |
| 사용량·비용 | ✅ | 호출마다 `llm_usage` 1행(purpose 포함), 모델 단가 매핑(`model_pricing`)·원화 환산(`budget.usd_krw_rate`), 오늘/월 집계, 사이드바 위젯·상세 화면 |
| 로컬 LLM 자동 감지 | ✅ | 루프백 지정 포트 0.6초 GET(외부 주소 미접촉), [이 서버 사용]으로 base_url·모델 캐시 채움 |
| 요청 캐시·오프라인 | ⛔ | 응답 캐시 없음(웹 검색 결과만 20분 캐시) |

### 3.4 기억·스킬·성격 — `core/memory.py`·`skills.py`·`reflection.py`·`soul.py`·`curator.py`

| 기능 | 상태 | 내용·제약 |
|---|---|---|
| 장기 기억 2층 | ✅ | `MEMORY.md`(사람이 읽는 문서) + `memory_items`(구조화·FTS5·고정/종류·출처). 상한 `memory.memory_char_limit`(기본 2200자) |
| 기억 저장 흐름 | ✅ | 자동(reflection) / 물어보고 저장(카드) / 수동 화면 편집. 민감정보 차단(`looks_sensitive`)·마스킹, 중복·병합 정리 |
| 컨텍스트 조립 | ✅ | 불변 규칙 → SOUL → 기억 → 스킬 인덱스 → 지침 파일(AGENTS.md·CLAUDE.md·.broccoli.md) → 검색 기억(KB) → 이전 대화 요약 → 현재 상황 |
| 스킬(파일 원본) | ✅ | `<데이터>/skills/<slug>.md` + `skill_versions` 이력·되돌리기·기본값 초기화. 목록 캐시는 DB |
| 기본 스킬 40종 | ✅🟡 | 번들 v6, 새 데이터 폴더에 시드. 38종은 Hermes Agent(MIT) 번역·각색, 4종 외부 MIT 각색, 2종 자체 제작(`folder-organizer`·`hwpx-docs`). **일부는 외부 CLI·패키지 필요(§3.13)** |
| 스킬 자동 저장·보강 | ✅ | 도구 2회 이상 쓴 완료 run에서 후보 추출, `skill_save_mode`(auto/ask), 같은 실패 3회 → 수정안 diff 카드, "스킬 향상됨" 알림 |
| 스킬 큐레이터 | ✅ | 오래 안 쓴 스킬 아카이브·만료·백업(`curator.*`), 수동 실행 API |
| 외부 스킬 폴더 | ✅ | `skills.external_dirs` 읽기 전용(`extra_read_roots`), 쓰기·삭제 불가 |
| 성격(SOUL) | ✅ | 프리셋 4종 + 직접 편집 + 기본값 복원, `SOUL.md` |
| 프로젝트 지침 파일 | ✅ | 허용 폴더 루트의 `AGENTS.md`·`CLAUDE.md`·`.broccoli.md`를 프롬프트에 주입(길이·타임아웃 설정) |
| 빠른 명령(단축어) | ✅ | `/` 입력으로 `quick_commands` CRUD, 사용 횟수 |

### 3.5 첨부·내 자료(RAG) — `core/attachments.py`·`core/kb.py`

| 기능 | 상태 | 내용·제약 |
|---|---|---|
| 이미지 첨부 | ✅ | PNG/JPEG/WebP/GIF, 장당 10MB, 메시지당 개수 제한, 모델에 실제 이미지 파트 |
| 문서 첨부 | ✅ | 텍스트/코드(UTF-8→CP949), PDF(pypdf 텍스트 레이어), DOCX/XLSX/PPTX(zip+XML 텍스트) — 파일당 기본 20MB·20,000자 |
| 첨부 저장·정리 | ✅ | `attachments/<att_id>.<ext>`, 메시지 전송 시 바인딩, 미전송 24시간 후 정리, 오피스 zip 폭탄 가드(5,000항목·XML 20MB·총 100MB) |
| OCR | ⛔ | 스캔 PDF·이미지 속 글자 추출 없음(이미지형 PDF는 텍스트가 비어 실패) |
| 내 자료 등록 | ✅ | 폴더 단위 등록, `.pdf/.md/.txt`만, 파일당 50MB, 증분 색인(size+mtime), FTS5 문단(800자) + 선택 임베딩 |
| 하이브리드 검색 | ✅ | FTS5 bm25 상위 20 + 임베딩 코사인 상위 20 → RRF → top 4(최대 8), 최소 유사도 0.25 |
| 임베딩 | 🟡 | `kb.embedding_enabled` + 현재 공급자 `/embeddings`만(Anthropic 불가). 실패 시 FTS5만으로 동작. **로컬 임베딩 없음** |
| 답변 출처·보완 | ✅ | `kb_search` 결과에 파일명·문단·`documents`(fs_read용 절대경로), 프롬프트에 출처 표기 규칙. KB 폴더는 파일 도구 허용 폴더와 별개(데이터 폴더만 등록 금지) |

### 3.6 예약(cron)·알림·유지보수

| 기능 | 상태 | 내용·제약 |
|---|---|---|
| 예약 작업 | ✅ | 앱 내 스레드 스케줄러(15초 tick), 표준 5필드 cron(croniter), 시간대 `timezone`(기본 Asia/Seoul), UTC 저장 |
| 실행 모드 | ✅ | job당 `readonly`/`autonomy`. 승인 필요 도구는 카드 없이 거부, `ask_user`는 즉시 `failed/needs_user` |
| 놓친 예약 | ✅ | `cron.missed_policy=once / skip` + 유예 시간, 앱이 꺼져 있으면 실행 안 됨(명시) |
| 안전·예산 | ✅ | 월 한도 초과 시 건너뜀, 동시 실행 상한, 겹침 건너뜀, 연속 실패 시 자동 일시정지, 실행 기록 보관 개수 |
| 예약 화면 | ✅ | 시간 선택기·한국어 미리보기·세부 설정 접기, 최근 실행·안 읽음 배지 |
| 알림 | ✅ | Windows 토스트(PowerShell WinRT, 아이콘 없음), 클릭 시 `broccoli://focus`로 창 앞으로·해당 화면 이동, 완료 알림음(WebAudio 변형) |
| 유지보수 | ✅ | 오래된 대화 자동 정리(`sessions.auto_prune`·기간), 로그 회전, 시작 시 설정 반영 |
| 상태 진단 | ✅ | `/api/doctor`(+`POST`), 로컬 점검 8종 내외 + 선택 라이브 프로브(별도 스레드, 타임아웃) |

### 3.7 MCP(Model Context Protocol) — `core/mcp.py` 447줄

| 기능 | 상태 | 내용·제약 |
|---|---|---|
| 서버 등록·전송 | ✅ | stdio(명령) 우선 + Streamable HTTP. 공식 `mcp` SDK, 호출마다 연결→initialize→호출→종료 |
| 도구 발견·동기화 | ✅ | 연결 테스트로 발견, DB `mcp_tools` 저장, 레지스트리에 `mcp_<별칭>_<도구>` 등록 |
| 안전 기본값 | ✅ | 발견된 도구는 **기본 꺼짐**, 켠 도구만 프롬프트에 노출, 등급 `read`(자동)/`write`(승인), 결과 redact·20,000자 |
| 제약 | 🟡 | 호출마다 프로세스 재기동(상태ful 서버엔 불리), 리소스/프롬프트/샘플링 등 MCP 다른 기능은 미사용, 별칭 `^[a-z][a-z0-9_]{1,19}$` |

### 3.8 데스크톱 창·OS 통합 — `app.py` 1,108줄

| 기능 | 상태 | 내용·제약 |
|---|---|---|
| 앱 창 | ✅ | pywebview(Edge WebView2), 다크/라이트 테마에 맞춘 DWM 제목표시줄·배경, 캡션 아이콘 숨김, 스플래시(타이핑 로딩 화면) |
| 창 브리지 | ✅ | `open_url`(허용 호스트만), `clipboard_watch_*`(Gemini 키 감지 전용, 10초 만료·원문 미보관), `set_window_theme`, `notify`, `app_ready`, `hide_caption_icon` |
| 파일 드래그&드롭 | ✅ | 네이티브 드롭 경로 → 첨부 |
| 결과 열기 | ✅ | `/api/system/open` — 결과 파일·폴더 열기, 알림 클릭 이동(`pending-nav`) |
| 브라우저 모드 | 🟡 | `--no-window` 또는 개발 실행 시 기본 브라우저로 열림(클립보드 자동 감지는 앱 창 전용) |
| 트레이 아이콘·전역 단축키·창 여러 개 | ⛔ | 없음(단일 창) |
| 자동 시작(로그온) | ⛔ | 없음 |

### 3.9 화면(UI) — `web/` 24파일

| 화면·기능 | 상태 | 내용 |
|---|---|---|
| 좌측 사이드바 | ✅ | 새 대화, 대화 목록(상대 시간·이름 변경·삭제), 사용량 미니 위젯, 내 자료·스킬·기억·예약·설정 |
| 대화 화면 | ✅ | 빈 화면 "바로 시켜보기" 추천 카드 4종(v0.5, 클릭 시 입력창 채움+포커스), 메시지·첨부 썸네일·도구 칩(묶기·미리보기)·승인 카드(diff·이번 대화 동안 허용)·질문 카드·토스트·추론 강도 슬라이더·모델 선택기·자율 목표 토글·`+` 첨부 |
| 대화 검색 | ✅ | `Ctrl+K` FTS5 검색, 이름 변경, Markdown zip 내보내기 |
| 스킬 화면 | ✅ | 목록·편집기·버전 이력·되돌리기·기본값·켜기/끄기·큐레이터 |
| 기억·성격 화면 | ✅ | 기억 항목·제안 적용·내보내기·초기화, SOUL 프리셋·편집·복원 |
| 내 자료 화면 | ✅ | 폴더 등록·재색인·삭제, 검색 테스트 |
| 예약 화면 | ✅ | 목록·생성/편집(시간 선택기·미리보기)·즉시 실행·기록 |
| 설정 화면 | ✅ | 일반/개발자 모드 이중화(일반 13개 내외 ↔ 개발자 120+), 홈 카테고리 + 항목별 팝업 편집, AI 연결·키·모델·보조 슬롯·폴백, 승인 모드, 허용 폴더, 사용량 상세, 진단, 백업/복원, 업데이트, API 도움말(`?` 팝업 6탭) |
| 온보딩 | ✅ | 6단계(모드 → AI+연결 → 모델 → 말투 → 언어·데이터 폴더·테마 → 저장 방식+고지), Gemini 1분 마법사(v0.5) |
| 모달·접근성 | ✅🟡 | 자체 모달로 `confirm/alert/prompt` 전면 교체, 포커스 트랩. aria 속성은 일부. 키보드 전용 탐색·스크린리더 점검 기록 없음 |
| 다국어 | 🟡 | 온보딩 언어 단계는 있으나 실질 한국어만(`ko`) |
| 모바일·좁은 화면 | ⛔ | Windows 데스크톱 전용(모바일 레이아웃 없음 — 테스트로 고정) |
| 디자인 | ✅ | `tokens.css` 단일 토큰, OFL 글꼴 4종(NemoBandeut·Paperlogy·PixelKkwakchan13), Phosphor 아이콘(MIT), liquid-glass(MIT), html2canvas(MIT) 벤더링 |

### 3.10 보안·개인정보

| 항목 | 상태 | 내용·제약 |
|---|---|---|
| 로컬 API 인증 | ✅ | `127.0.0.1` 바인딩, 앱 실행 때마다 새 토큰(`secrets.token_urlsafe(32)`), `Authorization: Bearer`, SSE만 `?token=`, uvicorn 로그 토큰 마스킹, CORS 단일 origin |
| 키 금고 | ✅ | DPAPI(현재 Windows 사용자 계정 바인딩) + RLock + 고유 임시 파일. `vault.dat` 안에 키 평문 없음(테스트) |
| 로그·오류 마스킹 | ✅ | `redact.py`: 키·토큰·전화번호(설정)·비밀번호 패턴 마스킹, 도구 출력·MCP 결과·오류 메시지에 적용 |
| 파일 보호 | ✅ | `SOUL.md`·`MEMORY.md`·`vault.dat`·`location.txt`·`data/broccoli.db*`·스킬 `.md` — 파일 도구로 변경·삭제 하드 거부 |
| 경로 샌드박스 | ✅ | `allowed_folders` 밖 읽기·쓰기 제한(밖은 승인), 상대경로·`~` 확장 제한, 셸 cwd 고정 |
| 네트워크 가드 | ✅ | 사설망·localhost SSRF 차단(`web_policy`), 리다이렉트 홉마다 재검사, 타 호스트로 인증 헤더 제거, 사이트 차단 목록, 브라우저 문서 이동마다 URL 검사 |
| 전송 승인 | ✅ | `http_request` 쓰기 메서드·금고 키/사용자 헤더 붙은 GET도 승인, 셸 업로드·전송 명령은 승인 |
| 명령 하드 차단 | ✅ | `shell_exec` 하드 블록 + `policy.hard_deny_reason`(정규화 후 매칭) |
| 삭제 안전 | ✅ | 휴지통 기본, 항상 승인, 루트·허용 루트 전체 삭제 금지, 보호 파일 DENY, 다중 삭제 카드 1장 |
| 백업 zip 가드 | ✅ | 항목 2,000·단일 512MB·총 1GB·manifest 1MB, ADS/`..`/중복/암호화/심링크 거부, 스테이징·원자적 교체·실패 롤백 |
| **저장 데이터 암호화** | 🟡 | `vault.dat`만 암호화. **DB·대화·기억·첨부·체크포인트·백업 zip은 평문** — PC를 함께 쓰는 다른 사용자나 디스크 유출 시 노출 |
| 코드 서명 | ⛔ | 없음 → SmartScreen 경고([추가 정보]→[실행]) |

### 3.11 백업·복원·내보내기 — `core/backup.py` 543줄

| 기능 | 상태 | 내용 |
|---|---|---|
| 대화 내보내기 | ✅ | Markdown 1개 / zip(Markdown + manifest.json, **첨부 파일은 미포함**) |
| 전체 백업 | ✅ | zip(대화·메시지·기억·스킬·단축어·예약·SOUL·vault·첨부·체크포인트… `logs`·`trash`·`backups`·`browser` 제외), 상한 가드 |
| 복원 | ✅ | API(앱 실행 중) + `broccoli --restore <zip>`(앱 꺼진 상태 CLI), 스테이징·원자적 교체 |
| 선택 백업 | ⛔ | 항목 선택 백업·클라우드 동기화 없음 |

### 3.12 패키징·배포·업데이트·라이선스

| 항목 | 상태 | 내용 |
|---|---|---|
| exe 패키징 | ✅ | PyInstaller onedir(`dist/Broccoli/Broccoli.exe`), 창 모드 기본, `--no-window` 브라우저 모드, PyInstaller 부트로더 GPL 예외로 전염 없음 |
| 설치 파일 | ✅ | Inno Setup 사용자 단위 설치(관리자 불필요), 제거 시 `%LOCALAPPDATA%\Broccoli` 데이터 보존, 바로가기, 코드 서명 없음 |
| 포터블 zip | ✅ | `Broccoli-portable-0.4.0.zip` |
| 번들 구성 | ✅ | `kordoc` 번들(Node 24.24.0·node_modules·워커 mjs), 라이선스 원문 73종+, `THIRD_PARTY_NOTICES.md`·`LICENSE`를 최상위와 `_internal` 양쪽에 배치 |
| 라이선스 고지 | 🟡 | 제3자 고지 대부분 정리. **`THIRD_PARTY_NOTICES.md`의 "한글(.hwpx) 문서 처리" 절이 비어 있음**(kordoc 절은 따로 있음), PyInstaller·Inno Setup 고지 보강 여지 |
| 업데이트 확인 | ✅ | 하루 1회 + 수동, GitHub Releases 최신(`KIMROTT/bro_coli`)과 시맨틱 비교, 릴리스 주소 표시·복사만 |
| 업데이트 설치 | ⛔ | 자동 다운로드·설치 없음 |
| 공개 배포 | ✅ | GitHub Pages 랜딩(`kimrott.github.io/bro_coli/`) + Releases, 30초 소개 영상(별도 `promo-video/`), 앱 소스는 비공개 |
| 개발 도우미 | ✅ | `scripts/`(dev.ps1, fake_openai.py, build.ps1, check_skills_bundle.py 등), 테스트 68파일 |

### 3.13 기본 스킬 40종 — "정말 지금 바로 되나?" 분류

분류 기준은 각 스킬 문서의 "사전 준비/설치/필요" 절과 참조 도구. 앱 venv에 **지금 설치된 것**: `pypdf`, `python-hwpx-automation`, 표준 라이브러리뿐. (`python-docx`·`openpyxl`·`python-pptx`·`reportlab`·`pdfplumber`·`pygount`·`manim`·`pygount` 등은 **없음**.)

**A. 내장 도구·LLM만으로 즉시** (18)

| 스킬 | 하는 일 |
|---|---|
| `architecture-diagram` | 인라인 SVG 아키텍처 다이어그램 → 단일 HTML |
| `baoyu-infographic` | 인포그래픽(레이아웃 21×스타일 21) HTML |
| `claude-design` | 랜딩·덱·프로토타입 HTML |
| `popular-web-designs` | 실존 디자인 시스템 54종 참고 HTML/CSS |
| `p5js` | p5.js 스케치 HTML(미리보기는 네트워크/CDN 필요) |
| `humanizer` | AI 문체 제거 |
| `grounded-citations` | 출처 기반 답변·문서 |
| `document-to-action-items` | 문서→의무·마감·작업 추출 |
| `meeting-action-items` | 회의록→결정·담당자·티켓 |
| `weekly-review-planning` | 주간 리뷰·다음 주 계획 |
| `songwriting-and-ai-music` | 작사·Suno 프롬프트(외부 서비스는 사용자 브라우저) |
| `systematic-debugging` | 4단계 근본 원인 디버깅 |
| `test-driven-development` | RED-GREEN-REFACTOR 규율 |
| `folder-organizer` | 정리 계획→승인 1장→되돌리기(내장 fs 도구) |
| `hwpx-docs` | hwpx 5종 도구 사용 안내(내장) |
| `simplify-code` / `requesting-code-review` / `spike` | 코드 리뷰·정리·스파이크 규율(리뷰어 병렬화는 모델이 도구로 흉내; `npx` 호출 언급 있음) |

→ 합계 18종(즉시 또는 내장 도구만으로). 단, HTML 생성물의 **미리보기·캡처**는 브라우저 도구나 `fs`+브라우저로 사용자가 열어야 함.
**B. 공개 네트워크 API만으로 동작** (4)

| 스킬 | 필요 | 비고 |
|---|---|---|
| `arxiv` | arXiv/Semantic Scholar API(`fetch_url`/`curl`), 키·패키지 없음 | |
| `maps` | OpenStreetMap/Nominatim·Overpass·OSRM, 표준 라이브러리 스크립트 | 약관·호출 제한 준수 |
| `blocked-page-recovery` | 대체 경로(캐시·아카이브 등) + `fetch_url` | **Jina 익명 접근 종료(401)** 로 일부 경로 약화 |
| `youtube-content` | `youtube_transcript_api` 있으면 정확, 없으면 `fetch_url` 대체(타임스탬프 부정확) | C로도 분류 가능 |

**C. 추가 패키지·외부 CLI 설치 필요** (11)

| 스킬 | 필요한 것 | 현재 앱 venv |
|---|---|---|
| `pdf` | `reportlab` `pdfplumber` `pypdfium2`(+pypdf 있음) | ❌ 미설치 |
| `microsoft-office` | `python-docx` `python-pptx` `openpyxl` | ❌ |
| `manim-video` | Manim CE + **LaTeX** + ffmpeg | ❌ |
| `ascii-video` | ffmpeg(+Pillow 있음) | ❌ ffmpeg |
| `codebase-inspection` | `pygount` | ❌ |
| `claude-code` | `npm i -g @anthropic-ai/claude-code`, Anthropic 계정, **대화형은 tmux 필수(Windows 부적합)** | ❌ |
| `codex` | `npm i -g @openai/codex`, OpenAI 인증, git 저장소 | ❌ |
| `computer-use` | `cua-driver`(미동봉), 외부 도구 설정 | ❌ |
| `dogfood` | 브라우저 도구(내장) 중심 + 선택 도구 | 부분 |
| `product-price-monitor` | 웹 검색·브라우저(내장) 중심, 사이트별 차단 | 부분 |
| `competitor-news-monitor` | 웹 검색·본문 읽기 중심 | 부분 |

**D. 외부 계정·CLI 인증 필요** (4) / **로컬 파일만으로 가능** (1) / **이 앱에서는 생략** (2)

| 스킬 | 상태 | 필요 |
|---|---|---|
| `github` | 🟡 | `gh` CLI + `gh auth login` |
| `google-workspace` | 🟡 | `gws` CLI 또는 `google-api-python-client`+`google-auth` + OAuth(5분 설정) |
| `himalaya` | 🟡 | `himalaya` CLI + IMAP/SMTP 자격증명 |
| `email-inbox-triage` | 🟡 | 위 himalaya 전제 |
| `obsidian` | ✅ | 로컬 보관함이 허용 폴더 안이면 내장 fs 도구로 가능(플러그인 불필요) |
| `sdlc-review` | ⛔ | Kanban 도구(`kanban_show` 등) 없음 — 문서에 "이 앱에서는 생략" |
| `teams-meeting-pipeline` | ⛔ | `broccoli teams-pipeline` CLI·Microsoft Graph 자격증명 없음 — 문서에 "이 앱에서는 생략" |

> 요지: **40개 = 즉시 18 + 공개 API 4 + 설치 조건부 11 + 계정 인증 4 + obsidian 1 + 생략 2**. "설치 없이 바로"는 약 22~23개다. 나머지는 콜리가 "이 프로그램이 필요해요"라고 안내하고 사용자가 설치해야 한다. 앱이 스킬별 필요 도구를 미리 점검(doctor)하거나 설치를 도와주는 기능은 없다 — §5의 P1 후보.

### 3.14 실제 사용자 시나리오 — 지금 되는 것 / 조건

| 시나리오 | 지금 되나 | 조건·경로 |
|---|---|---|
| "다운로드 폴더 정리해 줘" | ✅ | `fs_plan_organize`→계획 확인→`fs_batch_move` 승인 1장→되돌리기. 실제 파일 이동은 허용 폴더 안 |
| "이 한글 양식 채워 줘" | ✅ | `.hwpx` 파일 필요(구형 `.hwp`는 변환 후). 표/빈칸/마커 인식, 새 파일 저장, 원본 불변 |
| "공문서 만들어 줘" | ✅ | `hwpx_create` 템플릿 4종 + `hwpx_check` 8종 검수 |
| "이 페이지 열어서 로그인하고 신청해 줘" | 🟡 | `browser_open`→로그인 필요 시 `browser_takeover`(사람)→`[조작 완료]`→계속. 결제·제출은 승인, 캡차 자동 우회 없음 |
| "최신 뉴스 찾아서 정리해 줘" | 🟡 | `web_search`+`fetch_url`(무료 엔진 품질 변동, 페이지당 1회 검색 예산 4회) |
| "내 PC 사양 알려 줘" | ✅ | `system_info` 무승인 |
| "매주 월요일 9시에 보고서 초안 만들어 줘" | ✅ | cron(앱 켜져 있을 때), `readonly`/`autonomy`, 결과는 대화에 남음 |
| "지난 대화에서 말한 것 기억나?" | ✅ | 기억 + `session_search`(다른 방 검색) |
| "이 PDF 요약해 줘" | ✅ | 텍스트형 PDF만. 스캔 PDF는 ⛔ |
| "내 문서 폴더 전부 검색해서 답해 줘" | ✅🟡 | `.pdf/.md/.txt`만 색인, 50MB 이하 |
| "코드 짜서 고쳐 줘" | 🟡 | 파일 쓰기·셸·검증 넛지는 되지만 코드 실행 커널·IDE 통합·git 자동화는 없음. `claude-code`/`codex` 스킬은 CLI 설치 필요 |
| "엑셀/워드 파일 만들어 줘" | 🟡 | DOCX/XLSX/PPTX **읽기**(첨부)는 됨, **생성·편집**은 `microsoft-office` 스킬 + `pip install python-docx python-pptx openpyxl` 필요 |
| "목소리로 말하고 싶어" | ⛔ | 음성 입출력 없음 |
| "화면 보고 클릭해 줘" | ⛔ | 브라우저만 가능(PC 앱 UI 자동화는 없음) |

---

## 4. 지금 "안 되는 것" — 한계·제약 전수 목록

1. **Windows 전용** — DPAPI·PowerShell·WinRT 토스트·Edge/Chrome 경로·pywebview 등 전부 Windows 의존. macOS/Linux 이식 불가(현 구조).
2. **서버 없음·앱 꺼지면 예약 실행 안 됨** — cron은 앱 프로세스 스레드. 종료 중 놓친 예약은 최대 1회 보정.
3. **자동 업데이트 설치 없음** — 확인·링크만.
4. **코드 서명 없음** — SmartScreen 경고.
5. **DB·첨부·백업 평문** — `vault.dat`만 DPAPI.
6. **음성 없음** — TTS/STT/웨이크워드 전부 미구현(감사 문서에서 보류).
7. **PC UI 자동화 없음** — 브라우저만. `computer-use` 스킬은 드라이버 미동봉으로 비활성.
8. **OCR 없음** — 이미지·스캔 PDF 글자 추출 불가.
9. **KB 형식 제한** — `.pdf/.md/.txt`만. HWPX·DOCX·XLSX·PPTX·HTML·CSV는 KB에 못 넣음(첨부로 개별 읽기는 가능).
10. **로컬 임베딩 없음** — 임베딩은 현재 공급자 `/embeddings` 필요(Anthropic 메인 사용자는 사실상 FTS만).
11. **모델 폴백의 한계** — 자동 체인은 같은 공급자만. 다른 공급자로 넘어가려면 명시 폴백+키 등록 필요.
12. **멀티에이전트·위임·병렬 대화 없음** — 감사 문서에서 제외.
13. **코드 실행 커널·Jupyter·노트북 없음** — shell_exec 1줄씩.
14. **`tool_search`(도구 많아질 때 검색)·쉘 훅 없음** — 감사 문서 A급 중 보류.
15. **메신저·이메일·캘린더 네이티브 연동 없음** — 스킬+외부 CLI/계정에 위임.
16. **MCP 호출마다 프로세스 재기동**, 리소스·프롬프트 등 MCP 고급 기능 미사용.
17. **브라우저**: 탭/업로드/다운로드 도구 없음, 쿠키·세션은 전용 프로필 1개, 캡차 자동 우회 없음.
18. **웹 검색 무료 엔진 스크래핑** — 품질·차단 변동. Jina Reader 익명 경로 약화. 네이버 등 국내 검색 API 미연동.
19. **스킬 40개 중 11개는 외부 패키지·CLI, 4개는 계정 인증 필요, 2개는 문서상 생략** — 앱이 사전 점검하지 않음. `claude-code` 대화형은 tmux(Windows 부적합).
20. **첨부 텍스트만** — 스캔/이미지 PDF·차트·도형 안 글자·수식 없음. 파일당 20MB·20,000자.
21. **HWPX**: `.hwp` 직접 편집 불가, 30MB 상한, 수식·차트·OCR은 kordoc A안에서 제외.
22. **체크포인트 한계** — 5MB 초과 파일·폴더 삭제는 되돌리기 불가. 이동 되돌리기는 별도 기록.
23. **단일 창·트레이·전역 단축키·자동 시작 없음**.
24. **한국어만** (온보딩에 언어 단계만 존재). 모바일·좁은 화면 레이아웃 없음.
25. **UI 자동화 테스트 없음** — API·단위·정적 HTML 검증 중심(브라우저 실측은 수동 기록).
26. **v0.5 동시 편집 중** — 문서·테스트 수가 계속 변함. 이 문서의 수치는 2026-12-17 13:03 스냅샷.

---

## 5. 구현 가능한 것 — 우선순위 로드맵

기준: **기존 코드에 붙는 곳이 명확하고, 새 의존성이 적고, 사용자 가치가 큰 순서**. 예상 규모는 "계획·구현·테스트·문서" 포함 상대값(S ≤ 반나절, M ≈ 1~2일, L ≈ 3일+).

### P0 — 지금 진행 중 / 바로 마감할 것

| 항목 | 왜 | 붙는 곳 | 규모 |
|---|---|---|---|
| v0.5.0 파트 1~5 구현분 마무리·문서·버전·릴리스 | 작업 트리에 코드·테스트가 있으나 미커밋·미릴리스(파트 6 검증 통과, 파트 7 릴리스는 별도 승인) | `llm/fallback.py`, `gemini_wizard.js`, `chat.js`, `docs/landing`, `tests/test_v0_5_*` | S |
| `scripts/live_check.py`(실키 스모크) | PROGRESS "남은 일"에 미작성으로 기록 | `scripts/` | S |
| THIRD_PARTY_NOTICES 빈 절·kordoc/Node/PyInstaller 고지 정리 | 고지 누락 리스크 | `THIRD_PARTY_NOTICES.md` | S |

### P1 — 값싸고 체감 큰 확장

| # | 항목 | 내용 | 붙는 곳 | 오픈소스 | 규모 |
|---|---|---|---|---|---|
| 1 | **KB 형식 확장** | `.docx/.xlsx/.pptx/.html/.csv` + `.hwpx`(이미 번들된 kordoc으로 텍스트 추출) 색인 | `core/kb.py` `SUPPORTED_EXTS`·`extract_*`, `core/hwpx_engine.extract` | 기존 kordoc(MIT) / 선택 MarkItDown(MIT) | M |
| 2 | **외부 도구 점검(doctor 확장)** | 스킬 필요 패키지·CLI(`gh`, `himalaya`, `ffmpeg`, `pygount`, `python-docx`…) 설치 여부를 진단 화면·스킬 화면에 표시, 설치 명령 복사 버튼 | `core/doctor.py`, `web/skills.js`, `web/settings.js` | — | S~M |
| 3 | **OCR** | 이미지·스캔 PDF 글자 추출: 1순위 Windows 내장 OCR(WinRT, 무의존) 또는 RapidOCR(Apache-2.0) | `core/attachments.py` `extract_text`, `core/kb.py` `extract_pdf`, 신규 `core/ocr.py` | RapidOCR(Apache-2.0)·Windows OCR(OS 내장) | M |
| 4 | **로컬 임베딩 + sqlite-vec** | 공급자 없이 오프라인 임베딩·벡터 검색(현재는 파이썬 코사인 계산) | `core/kb.py` `Embedder`, `db/schema.sql` | fastembed(Apache-2.0)·sqlite-vec(Apache-2.0) | M~L |
| 5 | **검색 엔진 보강** | 네이버 검색 API(키 필요, 무료 한도) 어댑터 추가 + `SEARCH_PROVIDERS` 표 정리, Jina 대체 추출기 후보 | `tools/web.py` | (비OSS API) | S~M |
| 6 | **DB·첨부 암호화 선택지** | "내 데이터 잠그기" 옵션: SQLCipher 또는 데이터 폴더 전체를 DPAPI/age로 보호(백업 포함) | `db/connection.py`, `core/backup.py` | SQLCipher(BSD-3)·age(BSD-3) | L |
| 7 | **자동 업데이트(선택)** | 새 버전 발견 시 exe 다운로드→해시 확인→Inno Setup `/SILENT` 설치→재시작 | `core/updates.py`, `app.py`, `packaging/installer.iss` | Velopack(MIT) 또는 자체 구현 | M~L |
| 8 | **대화 내보내기 PDF·문서** | 대화·보고서를 PDF/DOCX로 내보내기 | `core/backup.py` | reportlab(BSD)·python-docx(MIT) | S~M |

### P2 — 새 능력(중간 규모, 제품 가치 큼)

| # | 항목 | 내용 | 붙는 곳 | 오픈소스 | 규모 |
|---|---|---|---|---|---|
| 9 | **로컬 STT** | 입력창 마이크 → 음성 인식(오프라인). 모델은 최초 1회 선택 다운로드 | `web/chat.js`, 신규 `core/stt.py`, API | faster-whisper(MIT)·sherpa-onnx(Apache-2.0)·whisper.cpp(MIT) | M~L |
| 10 | **TTS 읽어 주기** | 답변 "읽어 주기" 버튼. 1순위 Windows SAPI(무의존), 2순위 오프라인 신경망 TTS | 신규 `core/tts.py`, `web/chat.js`, `_WindowApi` | Windows SAPI(내장)·Piper(MIT)·Kokoro(Apache-2.0) | M |
| 11 | **최소 컴퓨터 유즈** | 활성 창 제목·스크린샷·클릭·입력(승인 카드 필수, 민감 입력 거부). 기존 브라우저 정책 패턴 재사용 | 신규 `tools/desktop.py`, `core/policy.py` | pywinauto(BSD-3)·mss(MIT) | L |
| 12 | **코드 실행 커널** | 파이썬 셀 실행·상태 유지(노트북형), 승인 카드 | 신규 `tools/kernel.py` | ipykernel(BSD-3) | M~L |
| 13 | **자동 시작·트레이** | 로그온 자동 시작 옵션, 트레이 아이콘·닫으면 트레이로 | `app.py`, `web/settings.js` | pywin32(PSF, 이미 번들) | S~M |
| 14 | **i18n 뼈대** | 문자열 테이블 분리(ko/en), 설정·온보딩 언어 적용 | `web/*.js`, `core/prompts.py` | — | L |

### P3 — 실험적 / 범위 재검토 필요

| # | 항목 | 코멘트 |
|---|---|---|
| 15 | 멀티에이전트·서브에이전트 위임 | 감사 문서에서 제외 유지 중. 비용·복잡도 큼 |
| 16 | 모바일 동반 앱/원격 접속 | "서버 없음" 원칙과 충돌. Tailscale 같은 사용자 VPN 전제로만 가능 |
| 17 | 메신저·이메일 네이티브 연동 | OAuth·개인정보 이슈. 우선은 스킬+CLI에 위임이 현실적 |
| 18 | 셸 훅·`tool_search`·플러그인 | 감사 문서 A급 보류. 도구 31→50+ 되면 `tool_search` 재검토 |
| 19 | 음성 웨이크워드·실시간 음성 대화 | 상시 마이크·오프라인 모델 크기 문제 |
| 20 | 코드 서명 | 기술이 아니라 비용·인증서(또는 SignPath OSS 무료 프로그램) 문제 |

### 후보 상세 카드 6개

**① KB 형식 확장** — `core/kb.py`의 `SUPPORTED_EXTS` 튜플과 `extract_text` 분기만 늘리고 `extract_pdf` 옆에 `extract_office`(zipfile+XML, `attachments.py`에 이미 구현된 파서 재사용), `extract_hwpx`(`hwpx_engine.extract`)를 붙인다. 프런트 `kb.js`의 파일 형식 안내·스킵 사유 문구, 테스트 `test_kb.py`에 샘플 hwpx/docx 고정 픽스처 추가. 기존 `MAX_FILE_BYTES` 50MB·`MAX_PARA_CHARS` 정책 유지.

**② OCR** — `attachments.extract_text`가 이미지/PDF에서 텍스트가 비면 호출하는 지점이 자연스럽다. 1단계는 Windows `Windows.Media.Ocr`(PowerShell WinRT, 추가 번들 없음)으로 이미지·PDF 페이지(이미지 변환 필요)를 읽고, 2단계로 RapidOCR(onnxruntime 포함) 선택 설치. KB 색인에서도 같은 함수를 재사용한다. 테스트는 네트워크·OCR 엔진 없이 가짜 엔진 주입으로.

**③ 로컬 임베딩** — `kb.Embedder`는 `call(texts)->vectors` 인터페이스만 요구하므로 공급자 `/embeddings` 대신 로컬 ONNX 임베더를 꽂는다. fastembed는 MIT/Apache 도구·모델 라이선스 확인 필요(모델별 라이선스 별도 표기). 1차는 `sqlite-vec` 없이 기존 파이썬 코사인(RRF) 유지가 변경 범위가 가장 작다. 배포 크기 +100~300MB를 피하려면 "선택 다운로드"로 분리.

**④ 자동 업데이트** — `core/updates.py`는 이미 최신 릴리스·자산 URL을 받는다. 신규: 자산 목록에서 `Broccoli-Setup-<ver>.exe` 선택→`%LOCALAPPDATA%\Broccoli\updates\`에 스트리밍 다운로드→GitHub 제공 `digest`(sha256) 검증→Inno Setup `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART` 실행→앱 종료. 실패 시 기존 "릴리스 페이지 열기" 유지. 설치기·updater 두 프로세스의 파일 잠금 순서를 설계해야 하므로 L 규모.

**⑤ 로컬 STT/TTS** — TTS는 Windows SAPI(`System.Speech`)로 즉시 가능(무번들), 음질 요구가 있으면 Piper/Kokoro. STT는 faster-whisper(small 이하) 또는 sherpa-onnx Korean; 마이크 캡처는 웹뷰2 `getUserMedia` 또는 네이티브. **모델 바이너리 라이선스·크기·오프라인 동작**을 먼저 검증하고 "선택 다운로드"로.

**⑥ 데이터 암호화** — DB는 SQLCipher(파일그대로 암호화, `PRAGMA key`)가 깔끔하지만 PyInstaller 번들·FTS5 호환 검증이 필요. 더 단순한 절충: 백업 zip과 첨부 폴더를 DPAPI 또는 age 공개키로 암호화하고, DB는 "민감 필드(메시지 본문)만" 암호화. 어느 쪽이든 **금고가 이미 DPAPI이므로 키 관리 경로는 재사용** 가능.

---

## 6. 오픈소스 연동 지도

### 6.1 이미 쓰고 있는 것 (앱 내 번들·의존성)

| 구성요소 | 라이선스 | 용도 | 위치 |
|---|---|---|---|
| FastAPI·Starlette·Uvicorn·pydantic | MIT / BSD-3 | 로컬 API | Python 의존성 |
| mcp SDK(Python) | MIT | MCP 클라이언트 | `core/mcp.py` |
| pywebview + pythonnet + bottle | BSD-3 / MIT | 데스크톱 창(WebView2) | `app.py` |
| pypdf | BSD-3 | PDF 텍스트 추출 | `attachments`·`kb` |
| croniter | MIT | cron 해석 | `core/cron.py` |
| tzdata | Apache-2.0 | 시간대 | `core/cron.py` |
| cryptography | Apache-2.0/BSD-3 | TLS·해시(전이 의존) | — |
| pywin32 | PSF-2.0 | Windows API(COM 등) | 전이 의존 |
| kordoc 4.25.93 + Node.js 24.24.0 | MIT | hwpx 읽기·검사·채우기·생성·변환 | `build/kordoc-bundle`, `core/kordoc_client.py` |
| python-hwpx-automation | (licenses/ 확인) | 이전 세대 hwpx 엔진(venv에 잔존, 현재는 kordoc A안) | `.venv` |
| Hermes Agent 기본 스킬 38종 번역·각색 | MIT | 스킬 번들 | `skills_bundled/` |
| architecture-diagram-generator·baoyu-skills·humanizer·get-shit-done | MIT | 각색 스킬 4종 | `skills_bundled/` |
| Phosphor Icons·liquid-glass-js·html2canvas | MIT | 아이콘·유리·캡처 | `web/vendor/`, `web/icons.js` |
| NemoBandeut·Paperlogy·PixelKkwakchan13 | SIL OFL 1.1 | 글꼴 | `web/fonts/` |
| PyInstaller(빌드만) | GPLv2+예외 | exe 포장 | `packaging/broccoli.spec` |
| Inno Setup(빌드만) | Inno Setup License | 설치 파일 | `packaging/installer.iss` |

### 6.2 추가로 붙일 수 있는 오픈소스 (후보)

> 라이선스는 2026-12-17 웹 검색으로 확인한 것과 "확인 필요"를 구분했다. **독점 앱이므로 GPL/AGPL은 인프로세스·번들 금지**, 허용적 라이선스만 인프로세스, 나머지는 별도 프로세스·선택 설치로.

| 영역 | 후보 | 라이선스 | 가능해지는 것 | 붙는 곳 | 비고 |
|---|---|---|---|---|---|
| OCR | **RapidOCR**(+onnxruntime) | Apache-2.0(코드·모델) | 이미지·스캔 PDF 글자 추출, KB 색인 | `attachments.extract_text`, `kb.extract_pdf` | 모델 동봉 ~수십MB, 오프라인 |
| OCR(무의존) | Windows.Media.Ocr | OS 내장 | 위와 같음(한국어 팩 필요) | PowerShell WinRT 호출 | 번들 크기 0, 품질은 중간 |
| OCR | Tesseract | Apache-2.0 | 위와 같음 | 외부 프로세스 | 별도 설치 필요 |
| 문서 변환 | **MarkItDown** | MIT | docx/xlsx/pptx/html/pdf → Markdown 통합 | 신규 `core/docs_extract.py` | 의존성 가벼움 |
| 문서 변환 | Docling | MIT(모델별 라이선스 별도) | PDF 표·레이아웃 구조화 | KB 색인 파이프라인 | 무겁고 모델 다운로드 |
| 오피스 | python-docx / openpyxl / python-pptx | MIT | 오피스 문서 읽기·생성·편집(스킬 C군 해소) | `skills_bundled/microsoft-office` | 번들 시 +수MB |
| PDF | reportlab / pdfplumber / pypdfium2 | BSD / MIT / BSD·Apache | PDF 생성·표 추출·렌더 | `pdf` 스킬, 대화 PDF 내보내기 | 일부 컴포넌트 라이선스 확인 필요 |
| 임베딩 | fastembed / sentence-transformers | Apache-2.0 | 로컬 오프라인 임베딩 | `kb.Embedder` | 모델 라이선스 별도 확인 |
| 벡터 | sqlite-vec | Apache-2.0 | SQLite 내 벡터 검색 | `db/schema.sql` | 확장 로딩(Windows dll) 검증 필요 |
| STT | faster-whisper / sherpa-onnx / whisper.cpp | MIT / Apache-2.0 / MIT | 로컬 음성 인식 | 신규 `core/stt.py` | 모델 크기·CUDA 선택 |
| TTS | Piper / Kokoro / Windows SAPI | MIT / Apache-2.0(확인 필요) / OS 내장 | 답변 읽어 주기 | 신규 `core/tts.py` | 한국어 음성 품질 비교 |
| TTS(온라인) | edge-tts | LGPL-3.0 | 고품질 신경망 음성 | 별도 프로세스 권장 | 약관·라이선스 검토 필요 |
| 데스크톱 자동화 | pywinauto / mss | BSD-3 / MIT | PC UI 자동화(스크린샷·클릭·입력) | 신규 `tools/desktop.py` | 승인·민감입력 정책 필수 |
| 브라우저 자동화 | Playwright / browser-use | Apache-2.0 / MIT | 고수준 자동화·접근성 트리 | 기존 CDP 위 대안 | 번들 크기 큼(브라우저 드라이버) |
| 코드 커널 | ipykernel / jupyter_client | BSD-3 | 상태 유지 파이썬 실행 | 신규 `tools/kernel.py` | 보안 경계 재사용 |
| 자동 업데이트 | Velopack | MIT(확인) | 다운로드·설치·델타 업데이트 | `core/updates.py`, 패키징 | Inno Setup 체계와 병행/대체 결정 |
| DB 암호화 | SQLCipher | BSD-3 | DB 파일 암호화 | `db/connection.py` | FTS5·PyInstaller 호환 검증 |
| 파일 암호화 | age | BSD-3 | 첨부·백업 암호화 | `core/backup.py` | 키 관리 UX 필요 |
| 미디어 | ffmpeg / yt-dlp | LGPL·GPL(빌드) / Unlicense | ascii-video·오디오 변환·자막 | C군 스킬 | **별도 프로세스, GPL 빌드 주의** |
| 그래픽 | Pillow | HPND(이미 설치) | 이미지 리사이즈·썸네일 | `attachments`·많은 스킬 | 이미 의존성 |
| 메신저·메일 | himalaya / google-api-python-client / gh CLI | MIT / Apache-2.0 / MIT | 메일·캘린더·GitHub 자동화 | D군 스킬 | 계정 인증 UX 필요 |
| 검색 | SearXNG | AGPL-3.0 | 자체 호스팅 메타 검색 | 별도 서비스로만 | AGPL — 번들 금지 |
| 검색 | ddgs / duckduckgo_search | MIT(확인 필요) | HTML 스크래핑 대체 | `tools/web.py` | 차단 빈번 |
| 오피스 변환 | LibreOffice headless | MPL-2.0 | 레거시 문서 변환(별도 프로세스) | 스킬 | 설치 무거움 |
| HWP | kordoc(이미 사용) / hwp5 계열 | MIT / 확인 필요 | hwp 읽기·변환 확장 | `hwpx_engine.py` | A안 제외 기능(수식·차트) 재검토 |
| i18n | Fluent / gettext | Apache-2.0 / (표준) | 다국어 UI | `web/` | — |
| 크래시 리포팅 | Crashpad | Apache-2.0 | 크래시 수집 | 패키징 | 개인정보·전송 고지 필요 |

### 6.3 라이선스 주의사항

- **앱 본체는 독점 라이선스(재배포·역설계 금지)**. MIT/Apache/BSD는 인프로세스·번들 가능(고지·라이선스 원문 동봉 필수), MPL은 파일 단위 의무, **LGPL은 동적 링크·재링크 가능성 제공 조건**(번들 exe에선 사실상 회피), **GPL/AGPL은 인프로세스 불가**(AGPL은 네트워크 제공도 조항).
- 이미 번들된 kordoc은 A안으로 **LGPL(sharp/@img, libheif-js)·AGPL(Pix2Text)·비상업(veraPDF)** 구성요소를 제외한 감사 기록이 있다(`licenses/kordoc/AUDIT.md`). 새 구성요소도 같은 "A안 감사" 방식을 따르는 게 안전하다.
- 스킬 중 `pdf`·`microsoft-office` 등은 사용자가 `pip install`로 설치 — **사용자 PC에 설치되는 라이브러리라 배포물 고지 의무는 없지만**, 자동 설치를 제공한다면 고지·동의가 필요하다.
- ffmpeg·SearXNG·Tesseract 같은 외부 프로그램은 **프로세스 경계 밖**에서 사용자 설치를 전제로 안내 문구만 제공하는 게 라이선스상 가장 단순하다.

### 6.4 연동하지 않는 게 나은 것

| 후보 | 이유 |
|---|---|
| PyMuPDF(fitz) | AGPL — 독점 앱 인프로세스 불가 |
| PaddleOCR 전체 파이프라인 | 무거운 프레임워크·모델 크기, RapidOCR로 충분 |
| Chromium 번들(Playwright 드라이버) | 수백 MB, 이미 PC Edge/Chrome CDP로 해결 |
| Electron/Tauri 재작성 | 현재 pywebview+FastAPI로 충분, 재작성 비용 큼 |
| 클라우드 동기화 SaaS SDK | "데이터는 PC 밖으로 안 나간다" 원칙 위배 |
| 텔레메트리(Sentry 등) | 개인정보·오프라인 원칙. 도입하려면 명시 옵트인 |
| 무거운 벡터 DB(Qdrant/Chroma 서버) | SQLite FTS5+sqlite-vec+로컬 임베딩으로 단일 파일 유지 |
| 자체 OAuth 대행 서버 | 서버 없음 원칙. 사용자 자기 OAuth 자격증명만 |

---

## 7. 결정이 필요한 것 (다음 인터뷰 질문)

1. **v0.5 마무리 이후 최우선은?** (추천: ①KB 형식 확장 + ③OCR → "한글 문서 비서" 서사 강화)
2. **외부 의존 스킬 정책**: 앱이 `pip install`·CLI 설치를 대신 실행할 것인가(승인 카드로), 아니면 지금처럼 안내만 할 것인가?
3. **번들 크기 허용선**: 로컬 임베딩·STT 모델을 기본 번들(+100~300MB)로 넣을지, "선택 다운로드"로 뺄지?
4. **데이터 암호화 수준**: DB 전체(SQLCipher) vs 민감 필드·백업만 vs 현행 유지?
5. **자동 업데이트**: Inno Setup 유지 + 자체 다운로더 vs Velopack 전환?

---

## 부록 A. 모듈–기능 매핑 (핵심 파일)

| 파일 | 줄 | 역할 | 대표 테스트 |
|---|---|---|---|
| `core/runner.py` | 2,110 | 에이전트 루프·폴백·승인 대기·스트리밍·목표모드 | `test_loop.py`, `test_audit_fixes.py`, `test_v0_5_fallback.py` |
| `core/browser.py` + `core/cdp.py` | 1,871 | Edge/Chrome 전용 프로필 CDP·헤드리스/헤드풀 전환 | `test_m5_2_browser.py`, `test_browser_process_recovery.py` |
| `app.py` | 1,108 | 진입점·창(pywebview)·스플래시·DWM·브리지 | `test_web.py`, `test_packaging.py` |
| `tools/fs.py` | 1,064 | 파일 12종·휴지통·배치 | `test_tools.py`, `test_m4_13_fs_tools.py`, `test_m5_1_organize.py` |
| `core/skills.py` | 880 | 스킬 CRUD·버전·번들 시드·외부 폴더 | `test_skills.py`, `test_m4_1_bundle.py` |
| `db/repo.py` + `schema.sql` + `migrate.py` | ~1,100 | SQLite 리포지토리·마이그레이션(v11) | `test_db.py` |
| `core/cron.py` | 804 | 예약 스케줄러 | `test_cron.py` |
| `core/policy.py` | 799 | 승인 3단 판정·보호파일·세션허용·하드차단 | `test_policy.py`, `test_session_allow.py`, `test_m3_safety.py` |
| `core/hwpx_engine.py` + `core/hwpx_rules.py` | 1,203 | hwpx 엔진 래퍼·공문 규칙 | `test_m5_3_hwpx.py`, `test_v0_2_features.py` |
| `core/kb.py` | 697 | 색인·하이브리드 검색 | `test_kb.py` |
| `api/routes_chat.py` | 615 | 대화·run·승인·SSE | `test_loop.py`, `test_m3_7_*` |
| `api/routes_settings.py` | 586 | 설정 검증·공급자/키·진단·모델 목록 | `test_api_llm.py`, `test_config.py`, `test_m4_5.py` |
| `core/attachments.py` | 576 | 첨부 검증·추출·주입 | `test_m3_7_attachments.py` |
| `llm/registry.py` | 562 | 공급자 정의·모델 캐시·단가·폴백 타깃 | `test_llm.py`, `test_m3_10_pricing.py` |
| `core/reflection.py` | 550 | 완료 후 기억·스킬 후보 | `test_reflection.py`, `test_m4_14_reflection_strict.py` |
| `core/backup.py` | 543 | 내보내기·백업·복원 | `test_backup.py` |
| `core/mcp.py` | 447 | MCP 서버·도구 동기화 | `test_mcp.py` |
| `core/hwpx_rules.py` | 417 | 공문 규칙 순수 함수 | `test_m5_3_hwpx.py` |
| `core/compression.py` | ~180 | 긴 대화 요약 | `test_compression.py` |
| `core/memory.py` | 344 | 기억 2층·민감 차단 | `test_memory.py` |
| `core/checkpoints.py` | ~230 | 파일 체크포인트·이동 되돌리기 | `test_checkpoints.py` |
| `tools/browser.py` | 537 | 브라우저 도구 7종·위험 키워드 | `test_m5_2_browser.py` |
| `tools/hwpx.py` | 551 | hwpx 도구 5종 | `test_m5_3_hwpx.py` |
| `tools/web.py` | 440 | 검색·본문 읽기 | `test_web.py` |
| `core/guardrails.py` | ~200 | 반복 호출 가드 | `test_guardrails.py` |
| `llm/fallback.py` | 218 | 자동 폴백 체인(v0.5) | `test_v0_5_fallback.py` |
| `web/chat.js`·`settings.js`·`app.js`·`style.css` | ~400KB 합 | 화면 | `test_web.py`, `test_v0_5_web.py` |

## 부록 B. 설정 키 124개 분류 요약

| 영역 | 대표 키 |
|---|---|
| AI 연결 | `llm.provider`, `llm.primary_model`, `llm.aux_model`, `llm.fallback_models`, `llm.auto_fallback`, `llm.auto_fallback_order`, `llm.reasoning_level`, `auxiliary.{compression,title,reflection,approval_judge}` |
| 승인·안전 | `approval_mode`, `approval_ttl_s`, `approvals.deny`, `command_allowlist`, `shell_autonomy_prefixes`, `security.website_blocklist`, `security.redact_phone_numbers`, `web_fetch_allow_local` |
| 실행 루프 | `agent.max_steps`, `agent.run_budget_seconds`, `agent.api_max_retries`, `agent.empty_response_guard`, `agent.verify_on_stop`, `agent.max_verify_nudges`, `agent.*_guidance`, `agent.clarify_timeout`, `tool_loop_guardrails.*` |
| 파일·브라우저 | `allowed_folders`, `browser.enabled` |
| 기억·스킬 | `memory.memory_char_limit`, `memory.nudge_interval`, `skill_save_mode`, `skills.external_dirs`, `skills.index_desc_limit`, `curator.*`, `soul_preset`, `context_file.*`, `title.auto` |
| 대화·표시 | `streaming.*`, `compression.*`, `human_delay.*`, `display.*`, `theme`, `ui.mode`, `timezone`, `tools_output.*` |
| 첨부·비전 | `attachments.max_images`·`max_files`·`max_file_mb`·`max_file_chars`, `agent.image_input_mode`, `vision.*` |
| KB | `kb.embedding_enabled`, `kb.embedding_model` |
| 예약·목표 | `cron.*`(11), `goals.max_turns`, `goals.max_minutes` |
| 운영·비용 | `budget.monthly_cap_krw`, `budget.usd_krw_rate`, `sessions.auto_prune`, `sessions.retention_days`, `logging.*`, `updates.check`, `updates.repo`, `local_runtime.*`, `doctor.live_probe_timeout` |
| 웹 캐시 | `web.cache_enabled`, `web.cache_ttl_minutes` |

## 부록 C. 로컬 API 101라우트 요약

| 그룹 | 수 | 대표 경로 |
|---|---|---|
| 대화·run | 22 | `POST /api/sessions/{id}/messages`, `GET /api/runs/{id}/events`(SSE), `POST /api/runs/{id}/approvals`·`input`·`cancel`·`continue`·`rollback`·`undo-moves`, `GET /api/search` |
| 스킬·기억·성격·온보딩 | 27 | `/api/skills*`, `/api/skills/{slug}/versions`·`rollback`·`reset`, `/api/memory*`, `/api/soul*`, `/api/onboarding*` |
| 설정·공급자·키·진단 | 12 | `/api/settings`, `/api/keys*`, `/api/providers/{id}/key`·`test`·`models`, `/api/providers/gemini/quick-setup`, `/api/llm/fallback-chain`, `/api/doctor` |
| 예약 | 10 | `/api/cron*`, `/api/cron/{id}/run`·`/runs` |
| MCP | 6 | `/api/mcp/servers*`, `.../test`, `.../tools/{tool}` |
| 내 자료 | 5 | `/api/kb/sources*`, `/api/kb/search` |
| 빠른 명령 | 5 | `/api/quick-commands*` |
| 백업 | 3 | `/api/sessions/{id}/export`, `/api/backup`, `/api/backup/restore` |
| 로컬 LLM | 3 | `/api/local/probe`(GET/POST), `/api/local/use` |
| 첨부 | 2 | `POST /api/attachments`, `GET /api/attachments/{id}` |
| 브라우저 | 2 | `/api/browser/status`, `/api/browser/reset` |
| 시스템·업데이트 | 4 | `/api/system/open`, `/api/system/pending-nav`, `/api/updates`, `/api/updates/check` |
| 기본 | 2 | `/api/health`(공개), `/api/usage` |

## 부록 D. 이 문서의 근거 재현 명령

```bash
# 0) 위치: <프로젝트 폴더> (예: C:\...\hermes-kr)
# 1) 전체 테스트 (exit 0 = 전부 통과)
.venv/Scripts/python.exe -m pytest -p no:warnings -q
# 2) 수집 개수
.venv/Scripts/python.exe -m pytest --collect-only -q | grep -E '^tests/.*: [0-9]+$' | awk -F': ' '{s+=$2} END {print s}'
# 3) 도구 31종 열거
PYTHONPATH=src .venv/Scripts/python.exe -c "import broccoli.tools as t; [print(s.name, s.side_effect) for s in t.all_tools()]"
# 4) 서버 스모크 (임시 데이터 폴더)
BROCCOLI_DATA_DIR=<임시폴더> .venv/Scripts/python.exe -m broccoli --no-browser --port 8799
#    → 출력된 화면 주소의 ?token=... 을 Bearer 로 사용
#    GET /api/health, /api/skills, /api/doctor, /api/updates
# 5) 설정 키 합집합 개수 / DB 테이블 수 / 줄 수 집계: 부록 A·0절 수치
```

---

### 이 문서에 대한 주의

- 수치·상태는 **2026-12-17 13:15 KST 스냅샷**이다. v0.5.0 작업 트리가 동시에 편집되고 있어 커밋 후 달라질 수 있다.
- "구현 가능한 것"은 제안이며, 착수 전 계획서(`docs/plan-*.md`)와 승인 절차를 거치는 것이 기존 프로젝트 관례다.
- 오픈소스 라이선스 표기 중 "확인 필요"는 이번에 1차 출처 확인을 하지 않은 항목이다. 도입 전 각 저장소의 LICENSE와 모델 라이선스를 확인할 것.
