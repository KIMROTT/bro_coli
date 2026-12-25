# 00. 인터뷰 확정 사항 (2026-12-15)

> 4라운드 인터뷰에서 사용자가 확정한 결정을 기록한다. 설계 문서(01~05)와 M1 코드는 이 문서를 기준으로 한다.
> 기준 스펙: `Desktop/ai-agent-dev-prompt-v2.1.md` (이하 "v2.1"). 이번 제품은 v2.1의 **서버 전제**를 **각자 PC 설치형 앱**으로 조정한다(§3).

---

## 1. 한 줄 정의

**Hermes KR(가칭)** = Windows PC에 설치해서 쓰는 **한국어 AI 비서 데스크톱 앱**.
각 사용자가 **자기 AI API 키(BYOK)** 를 앱 설정 화면에 넣어 구동하고, 대화 기록·기억·설정은 **그 PC 안(SQLite)** 에만 저장된다. **운영자 서버·회원가입·구독료는 없다.**

---

## 2. 확정 결정

| # | 항목 | 결정 | 메모 |
|---|---|---|---|
| 1 | 제품 형태 | **Windows 설치형 데스크톱 앱(.exe)** | 헤르메스 데스크톱과 같은 형태. 창을 열면 채팅 화면 |
| 2 | 배포 대상 | **불특정 다수에게 배포** | 각 사용자가 자기 PC에 설치해 각자 동작. 우리 서버 불필요 |
| 3 | 운영체제 | **Windows 먼저** | macOS는 나중 |
| 4 | 백엔드 스택 | **Python + FastAPI** | 로컬(127.0.0.1)에서만 도는 내부 API + 화면 |
| 5 | AI 접근 | **오픈게이트웨이(OpenAI 호환), BYOK** | 사용자가 설정 화면에서 키 입력. 우리는 키를 보지 않음 |
| 6 | API 주소(base_url) | `https://apis.opengateway.ai/v1` | 공식 문서 `opengateway.ai/docs` 에서 확인 |
| 7 | 기본 모델 | `anthropic/claude-haiku-5-5` | 설정에서 목록 조회 후 변경 가능(`GET /v1/models`, 키 없이 공개, 127개) |
| 8 | API 키 저장 | **앱 설정 화면 입력 → 내 PC에 암호화 저장** | Windows DPAPI(현재 Windows 사용자 계정에 묶임). 서버 없음 |
| 9 | DB | **SQLite** (파일 1개) | v2.1의 PostgreSQL 전제를 이식성 있게 조정(§3) |
| 10 | 대기줄·워커 | **앱 안의 실행기 + SQLite 작업 테이블** | Redis/SQS 없음. 크래시 재개·멱등·승인 게이트는 유지 |
| 11 | 로그인/회원 | **없음** | 1인 로컬 앱. 다중 사용자 컬럼(`user_id`)만 미래용으로 유지 |
| 12 | 첫 목표(M1) | **한국어 대화 + 링크/본문 요약(브리핑)** | 도구 2개 이상 조합 → 최종 응답. M1 데모는 v2.1 기준(강제 종료 후 재개) |
| 13 | 검색 시작 방식 | **링크·본문 요약 도구 먼저(공짜·확실) + 게이트웨이 SEARCH 옵션은 키 등록 후 시험** | 게이트웨이 모델 목록에 `SEARCH /req $0.007~0.014` 가격이 보이나 켜는 법 문서는 미확인. 안 되면 네이버 검색 API(BYOK)를 후속으로 |
| 14 | M1 다음 1순위 | **매일 아침 자동 브리핑(예약 실행 + 앱 알림)** | 그다음: 카카오톡 '나에게 보내기' → 네이버 메일 → 국내 쇼핑 검색 |
| 15 | 브리핑 주제 | **뉴스 헤드라인** | 이후 주제 추가 가능(IT·테크, 경제, 날씨 등) |
| 16 | AI 사용료 상한 | **월 1만 원 이하** (하루 상한 자동 적용) | 기본값: 월 10,000원 / 일 1,000원 / 환율 1,400원·USD, 설정에서 변경 |
| 17 | 한국형 범위 (최종 목표) | 한국어 대화·답변 / 카카오톡·네이버 연동 / 국내 쇼핑·예약 대행 / 한국 개인정보보호법 고려 | **결제는 사용자가 직접** 누르는 형태로 설계(약관·법 위험 회피). 공개 배포 전 개인정보처리방침·삭제/내보내기 경로 필요 |
| 18 | 사용자 수준 | 프로그래밍 거의 처음 | 코드는 복사·실행 중심, 모든 명령에 "왜 하는지" 설명. 실행·검증은 에이전트가 직접 수행 |

---

## 3. v2.1 스펙 조정표 (서버 전제 → 각자 PC 앱)

| 영역 | v2.1 (서버) | Hermes KR (PC 앱) | 비고 |
|---|---|---|---|
| 배포·운영 | 24시간 서버, 회원·요금 | 설치 파일 배포, 서버 없음 | v2.1 2장의 "앱 꺼져도 실행"은 "PC가 켜져 있는 동안"으로 해석 |
| DB | PostgreSQL (jsonb, uuid, bigserial, vector, `FOR UPDATE SKIP LOCKED`) | **SQLite** (TEXT id, TEXT JSON + `json_valid`, ISO-8601 TEXT 시각, WAL) | 단일 프로세스라 SKIP LOCKED 불필요 → `BEGIN IMMEDIATE` 트랜잭션 + 조건부 UPDATE |
| 벡터 검색 | pgvector | 임베딩 BLOB 저장 + 파이썬 코사인 유사도(brute force) / 키워드는 FTS5 | M4에서 도입 |
| 큐·워커 | Redis Streams/SQS, 워커 N대, lease | **앱 내 asyncio 실행기 1개** + `runs` lease 컬럼, heartbeat, 스위퍼 | 다중 워커 전제는 사라지지만 상태·lease·attempt 규약은 유지(재개 정확성) |
| Vault | KMS/Secret Manager | **Windows DPAPI로 암호화한 로컬 파일**(`%LOCALAPPDATA%\HermesKR\vault.dat`) | 모델에는 `credential_ref`만 전달 |
| 인증 | 사용자 인증·승인자 검증 | 없음(로컬). 단 로컬 API는 **127.0.0.1 바인딩 + 실행마다 새로 만든 토큰** | 다른 프로그램이 로컬 API를 못 부르게 |
| 알림 | APNs/FCM/이메일/메신저 | 앱 내 알림(창/트레이) | 카카오톡 알림은 후속 |
| 관측성 | OpenTelemetry 서버 수집 | 구조화 로그(파일) + `run_events` 타임라인 + 화면의 진행 표시 | OTel은 후속 |
| LLM | 모델 폴백 2순위 | 동일(설정에서 1순위/2순위 모델) | 폴백 사용은 `run_events`에 기록 |
| 화면 | (별도 프론트 문서) | **로컬 채팅 웹 UI**(HTML/CSS/JS, 빌드 도구 없음) → 나중에 pywebview 창 + PyInstaller `.exe`로 포장 | M1은 브라우저 `localhost`, M2에서 데스크톱 창 |

**v2.1에서 그대로 유지하는 것**: 0장 설계 원칙 전부, 1장 실행 루프·`planner` 계약(`ask_user` 포함)·`verify` 계약·도구 계약(`reconcile`, `credential_ref` 포함)·상태 머신·`resume_kind`·`step_no` 규칙·멱등 키, 2장 스위퍼 잡 4종(앱 실행 중 주기 실행 + 시작 시 1회), 3장 권한 등급(L0/L1/L2)·승인 게이트·시크릿 격리·프롬프트 인젝션 원칙, 4장 3계층 메모리, 5장 오류 분류·대체 경로 사다리·인계·관측성.

---

## 4. 오픈게이트웨이 사실 확인 (공식 문서·공개 API에서 직접 확인)

| 항목 | 값 |
|---|---|
| Base URL | `https://apis.opengateway.ai/v1` |
| 인증 | `Authorization: Bearer <OpenGateway API key>` |
| 방식 | OpenAI 호환: `POST /v1/chat/completions`, `POST /v1/responses`, `POST /v1/messages`, `POST /v1/embeddings` 등 |
| 모델 목록 | `GET /v1/models` — **키 없이 공개**, 127개(2026-12-15 조회). `id`, `status`, `modalities`, `endpoints`, `context_window`, `pricing` 포함 |
| 모델 ID 형식 | `회사/모델` (예: `openai/gpt-5-mini`, `anthropic/claude-haiku-5-5`) |
| 기본 모델 가격 | `anthropic/claude-haiku-5-5`: 입력 $0.10 / 출력 $0.50 (백만 토큰당), 컨텍스트 1,000,000, active |
| 참고 후보 | `openai/gpt-5-mini`($0.25/$2.00), `google/gemini-3-flash-preview`($0.50/$3.00), `deepseek/deepseek-v4.1-flash-eco`($0.03/$0.12) |
| 사용 불가 확인 | `google/gemini-2.5-flash` → `retired` |
| 웹 검색 | 모델 목록 페이지에 `SEARCH /req $0.007~0.014` 가격 표기 존재. **켜는 방법 문서는 미발견** → 키 등록 후 실호출로 검증 |

---

## 5. 이 PC 환경 (확인 결과)

| 항목 | 결과 | 대응 |
|---|---|---|
| OS | Windows 11 | 대상 플랫폼 |
| Python | 3.14.9 (`python`), `py` 3.14.10 | 사용 |
| pip | 실행기 깨짐(pythoncore-3.15 경로 없음) | **uv 0.13.10** 사용(이미 설치됨) — `uv venv`, `uv pip`, `uv run` |
| git | 2.56.1 | 사용 |
| Node | v26.13.1 | 화면은 빌드 도구 없이 순수 HTML/JS (Node 불필요) |
| Docker/WSL | 없음 | 사용 안 함(SQLite라 불필요) |
| C: 여유 | 682GB | 충분 |
| 프로젝트 경로 | `C:\Users\...\hermes-kr` | 문서 `docs/`, 마이그레이션 `migrations/` |

---

## 6. 아직 확정하지 않은 것 (후속 라운드에서 결정)

- 앱 이름/브랜드 (가칭 `Hermes KR`)
- 배포 설치 파일 방식(Inno Setup vs 포터블 zip) — 포장 단계에서 결정
- 네이버 검색 API 도입 시점(게이트웨이 SEARCH 시험 결과에 따라)
- M1 이후 마일스톤 상세 일정 (M1 완료 후 확정)

---

## 7. 다음 단계

1. 설계 문서 01~05 작성: 아키텍처 / 폴더 구조 / DB 스키마+마이그레이션 / API 계약 / 상태 머신·정책표 → **사용자 확인**
2. **M1 코드**: 오케스트레이터 루프 + SQLite 영속화 + 재개 + 멱등 tool_call + 로컬 채팅 UI + 테스트
   - M1 데모: 한국어 대화 → `fetch_url`·`get_current_time` 등 도구 2회 이상 호출 → 최종 요약 응답 → 실행기 강제 종료 후 재기동 시 같은 지점에서 이어짐
