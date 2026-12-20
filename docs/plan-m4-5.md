# M4-5 계획서 — 일반 사용자 모드 / 개발자 모드 분리 + API 입력 `?` 도움말 팝업

- **상태**: 승인 대기 (구현 전)
- **기준선**: 커밋 `e1dab2b` (M4-4) · 전체 테스트 **414 passed** · DB 스키마 **v10** · 사용자 설정 키 **118개** · 기본 스킬 번들 **v3**
- **요청 범위**:
  1. **일반 사용자 모드 / 개발자 모드 분리(최우선)** — 기본값은 일반 사용자 모드, 개발자 모드 토글을 켜면 118개 세부 설정이 전부 열림. 일반/개발자 분류표 포함.
  2. **API 입력 화면 `?` 도움말 팝업(온보딩 & 설정 공통)** — "API가 뭔가요?" 쉬운 설명 + 지원 업체별(OpenAI·Anthropic·Google Gemini·OpenGateway·로컬 Ollama/LM Studio 등) 키 발급 방법·공식 URL·충전/한도 주의사항.
- **이번 작업에서 하지 않는 것**: `hermes` → `broccoli` 파일명·DB·폴더·문구 정리(다음 작업, 라이선스 출처 표기만 예외), EXE 재포장·배포용 글꼴·설치 파일(사용자 지시로 계속 보류), 설정 키의 의미·기본값 변경.

---

## 0. 한눈에 보는 결론 (A안 권장)

- **모드 기본값**: `simple`(일반 사용자 모드). 설정 저장은 DB의 새 키 **`ui.mode`**(`simple` | `developer`) — 118개 세부 설정과 별개인 **모드 스위치 1개**라서 총 설정 키는 **119개**(118 + `ui.mode`)가 된다.
- **일반 모드 화면**: AI 연결 · 말투·성격 · 화면/알림음 · 자주 쓰는 프롬프트 · 사용량 요약/월 한도 · 기본 안전 · 백업·복원만 노출. 나머지 **107개 설정 키**는 UI에서 숨긴다(값은 그대로 보존, API 동작도 그대로).
- **개발자 모드**: 토글 한 번으로 기존 고급 섹션(외부 API 키·MCP·모델/도구·이미지/파일/자율 목표 세부·로컬 LLM/업데이트·안전 고급·진단/로그) + **기존 UI가 없던 42개 키의 자동 생성 입력 폼**이 전부 열린다. 예약 화면의 `직접 입력(고급)` cron 식과 `세부 설정`도 개발자 모드에서만 보인다.
- **API 도움말**: 온보딩 1단계(API 입력)와 설정의 AI 연결 영역에 `?` 버튼. 공통 모달(`api_help.js`)로 ① "API가 뭔가요?" ② 업체별 6개 카드(공식 URL·발급 절차·충전/한도 주의) ③ 공통 주의사항(키 보안·과금·한도)을 보여 준다. 팝업은 네트워크를 타지 않고(사용자가 공식 링크를 눌렀을 때만 외부로 나감), 키를 입력받거나 읽지 않는다.
- **분류 결과**: **일반 11개 / 개발자 107개 = 118개**(전수 분류표는 §1.5). 일반 모드에서도 값은 서버·DB에 전부 남고, 모드를 껐다 켜도 사라지지 않는다.

### 결정 요약 (D1~D10)

| 번호 | 결정 | A안 (권장) | B안 | 권장 |
|---|---|---|---|---|
| D1 | 모드 저장 위치 | DB 설정 `ui.mode` (기본 `simple`, 백업 포함) | 브라우저 `localStorage`만 | **A** |
| D2 | 일반 모드 범위 | 핵심 11키 + 핵심 섹션만(최소 노출) | 현재 동작·표시 토글 대부분 유지, 기술 섹션만 숨김 | **A** |
| D3 | UI 없던 42키 노출 | 라벨·타입·범위 메타로 자동 생성 폼 + 원본 JSON 보기 | 개발자용 JSON textarea 하나로 일괄 편집 | **A** |
| D4 | 예약 화면 고급 | 일반: 고급 cron·세부 설정 숨김 / 개발자: 펼쳐서 노출 | 일반에서도 접힌 `<details>` 유지 | **A** |
| D5 | 사이드바·다른 화면 | 기존 메뉴(내 자료·스킬·기억·성격·예약) 그대로, 설정/예약 고급만 숨김 | 스킬·내 자료까지 개발자 모드로 숨김 | **A** |
| D6 | API 도움말 구현 | `api_help.js` 정적 데이터 + 공통 모달(오프라인) | 백엔드 `/api/help/api` JSON API | **A** |
| D7 | 도움말 UI 형태 | `?` 버튼 → 모달(업체 탭 카드, 현재 공급자 탭 자동 선택) | AI 연결 화면 안 인라인 아코디언 | **A** |
| D8 | 도움말 내용 범위 | 6개 공급자별 상세 카드 + 공통 설명·주의 | 공통 설명 + 공식 사이트 링크만 | **A** |
| D9 | 공급자 누락 방지 | `api_help.js` 키를 `llm/registry.py` 공급자 목록과 테스트로 대조, 없으면 일반 안내 폴백 | 자유 문구만 유지 | **A** |
| D10 | 검증 수준 | 단위·API 테스트 + 브라우저 실측(온보딩/설정 팝업·스크린샷) + PROGRESS 갱신 | JS 문법 검사만 | **A** |

---

## 1. 일반 사용자 모드 / 개발자 모드 분리

### 1.1 요구와 원칙

- **기본은 일반 사용자 모드**: 처음 켠 사람이 "수치 상한·로컬 포트·MCP·외부 스킬·cron 식·로그 레벨"을 보지 않는다.
- **일반 모드에 남기는 것**: AI 연결(공급자·키·연결 테스트·모델 선택), 말투·성격(`soul_preset` + 기억·성격 화면), 쉬운 예약(매시/매일/매주/매월 선택기), 알림음, 화면 테마, 자주 쓰는 프롬프트, 사용량 요약과 월 한도, 기본 안전(승인 모드·허용 폴더·영구 허용 목록 정리·전화번호 가리기), 백업·복원.
- **개발자 모드에서 여는 것**: 118개 중 나머지 107개 전부. 특히 수치 상한(`tool_output.*`, `attachments.*`, `goals.*`, `agent.*`), 로컬 포트(`local_runtime.detect_ports`), 도구 인자 길이(`display.tool_preview_length`, `tool_output.max_line_chars`), 자율 목표 세부(`goals.max_turns`/`max_minutes`), MCP 서버, 외부 스킬(`skills.external_dirs`), cron 고급 식·예약 세부(`cron.*`), 진단/로그(`logging.*`, `doctor.live_probe_timeout`).
- **UI 단순화이지 보안 경계가 아니다**: 일반 모드에서 숨겨도 `/api/settings`는 기존처럼 118키를 받는다. 숨긴 값은 절대 삭제·초기화하지 않는다(모드를 껐다 켜도 유지). 이 점을 설정 화면 도움말과 문서에 명시한다.

### 1.2 모드 저장·토글 설계 (D1 A안)

- **저장**: `ui.mode` (`"simple"` 기본값 / `"developer"`).
  - `routes_settings.USER_SETTING_KEYS`에 추가하고 값 검증(`simple`·`developer` 외 거부)을 둔다. 없을 때는 `simple`로 해석.
  - 전체 백업에 설정 스냅샷으로 함께 저장·복원된다(백업 테스트 갱신).
  - 브라우저에 즉시 반영용 `localStorage` 캐시는 둘 수 있지만 **정본은 DB**. (B안은 localStorage뿐이라 브라우저/프로필마다 달라지고 백업에서 빠지므로 비권장.)
- **토글 위치**: 설정 화면 맨 위(제목 바로 아래)에 `개발자 모드` 스위치(`role="switch"`, `aria-checked`).
  - 설명 문구: "수치 상한·로컬 포트·MCP·외부 스킬·예약 고급 식·진단/로그 같은 세부 설정을 엽니다. 처음 쓰는 분은 꺼 두세요."
  - 켜면: `PUT /api/settings {"ui.mode":"developer"}` → 스냅샷 캐시 갱신 → 설정 화면을 다시 그려 개발자 섹션 표시 + 토스트 "개발자 모드를 켰어요 — 세부 설정 107개가 열렸어요."
  - 끄면: 즉시 숨김 + 토스트. **어떤 값도 변경·삭제하지 않음**을 문구로 안내.
  - 온보딩 중에는 토글을 노출하지 않고 항상 일반 모드(온보딩 단계는 원래 최소 입력만 받음).
- **프론트 적용 방식**:
  - `window.Hermes.uiMode()`(스냅샷의 `ui.mode` → 없으면 `"simple"`) 공용 접근자 추가. 설정 저장 응답·토글 응답 때 갱신.
  - 설정 화면: 코드 재배치 없이 **필드/섹션 래퍼에 `data-mode="dev"`** 를 붙이고 `applyUiMode(root, mode)`가 `hidden`/`aria-hidden`을 토글. 단, 화면 순서는 "일반 설정 → (개발자 모드일 때) 개발자 설정"이 되도록 일반 그룹을 먼저 배치한다.
  - 혼합 섹션 처리: `동작`(approval_mode·theme·allowed_folders·bell은 일반 / approval_ttl_s·저장 방식·표시 세부·human_delay는 개발자)처럼 한 섹션에 섞인 항목은 **필드 단위 래퍼**로 분리한다. ID는 기존 것을 그대로 재사용해 `paintBehavior` 등 기존 페인트 함수·테스트를 깨지 않는다.
  - `cron.js`: 예약 폼 렌더링 시 `Hermes.uiMode()==="developer"`일 때만 `#cron-f-advanced`(직접 cron 식)와 `#cron-f-details`(세부 설정)를 노출하거나, 만들어 두고 일반에서는 숨긴다. 모드 변경 후 예약 화면 재진입 시 반영.
  - 설정 화면 밖(채팅·스킬·기억 등)은 모드에 따른 변화 없음(D5 A안). 단, 개발자 모드에서만 보이는 설정 섹션 안의 버튼(상태 진단 등)은 그대로 개발자 영역에 둔다.
- **B안 요약**: `localStorage`만 사용 → 서버·백업 변화 없음(키 118 유지). 브라우저를 바꾸거나 백업 복원 시 모드가 초기화되고, 서버가 모드를 모르므로 테스트·문서 일관성이 약함.

### 1.3 일반 모드 / 개발자 모드 화면 구성 (A안)

**일반 모드 설정 화면(위에서 아래로)**

1. **개발자 모드 스위치** (기본 꺼짐)
2. **AI 연결** — 공급자 카드 선택, API 키 저장/삭제(기존 DPAPI 금고), 기본 주소(필요한 공급자만), 연결 테스트, 모델 목록·직접 입력(기존 `paintAi` 전체). `? API 도움말` 버튼 추가(§2).
3. **말투·성격** — 현재 `soul_preset` 표시 + 성격 프리셋을 고르는 버튼/카드(기존 `기억·성격` 화면의 성격 영역을 재사용하거나 그 화면으로 이동). `soul_preset` 외 SOUL 파일 편집은 기존처럼 기억·성격 화면에서.
4. **화면·알림음** — 화면 테마(시스템/라이트/다크), 완료 알림음 켜기 + 볼륨(기존 알림음 UI에서 최소/최대·지연 시간 등 세부는 개발자로 이동).
5. **자주 쓰는 프롬프트** — 기존 빠른 명령 CRUD 그대로(일반 사용자 편의 기능).
6. **사용량·한도** — 오늘/이번 달 요약(간단 카드) + 이번 달 사용 한도(`budget.monthly_cap_krw`). 모델별 상세 표·예상 비용 토글 등은 개발자 영역으로 이동.
7. **기본 안전** — 승인 모드(승인/자율/읽기 전용), 허용 폴더, 영구 허용 목록 보기·삭제(`command_allowlist`), 전화번호 가리기(`security.redact_phone_numbers`).
8. **백업·복원** — 기존 전체 백업/복원 카드 그대로.
9. **"지금 이 앱"** 중 데이터 폴더·버전 한 줄만(진단 정보·로그·스키마 상세는 개발자 영역).

**개발자 모드에서 추가로 열리는 영역(기존 UI + 신규)**

- **고급 동작**: 승인 카드 만료 시간(`approval_ttl_s`), 스킬/기억 저장 방식(`skill_save_mode`, `memory_save_mode`), 화면 표시 세부(시각·한국어 도구 이름·비용 표시·턴 요약·도구 단계 묶기·도구 인자 미리보기 글자 수·긴 붙여넣기 접기/줄·글자 기준·타이핑 지연 연출/최소·최대 ms), 알림음 볼륨(일반에도 있음 — 중복 표시하지 않음).
- **외부 API 키** — 기존 섹션 전체(도구·연동용 키 금고).
- **MCP 서버** — 기존 섹션 전체(추가/삭제/도구 확인).
- **모델·도구** — 기존 M34 전체: 보조 모델 슬롯(압축·성찰·제목), 폴백 목록, 제목 자동, 폴더 지침 파일(`context_file.*`), 외부 스킬 폴더(`skills.external_dirs`), 스킬 설명 길이, 시간대(`timezone`), 실측 타임아웃, 상태 진단(`상태 진단` 버튼·결과), 로컬 런타임/업데이트 M37b(자동 감지·포트 `local_runtime.detect_ports`, 업데이트 저장소/자동 확인).
- **이미지·파일 · 자율 목표** — 기존 M37 전체: 이미지 입력 모드·목표 용량·최근 이미지 수·첨부 최대 수/용량/글자 수, 자율 목표 최대 턴·제한 시간·경고.
- **안전·정리 고급** — 사이트 차단 목록(켜기·도메인), 명령 금지 규칙(`approvals.deny`), 자율 모드 명령 접두어(`shell_autonomy_prefixes`), 기억 상한/넛지 간격, 오래된 대화 자동 정리(보관 일수), 웹 검색 캐시(켜기·TTL), 로컬 주소 웹 읽기(`web_fetch_allow_local`), 환율(`budget.usd_krw_rate`).
- **진단·로그** — 로그 레벨/최대 크기/보관 개수, 데이터 폴더·서버 주소·DB 스키마·버전, 진단 버튼(기존 `/api/doctor` 계열), 개발자 고급 값 폼(§1.6).
- **예약 화면** — `직접 입력(고급)` cron 식 입력칸과 `세부 설정`(실행 모드·최대 단계·최대 실행 시간·놓친 실행 정책 등)을 **펼친 상태로** 노출.
- **사용량 상세** — 모델별/기간별 상세 표(기존 `usage-section` 상세 영역).

### 1.4 분류 원칙

- **일반 모드 11개**: 사용자가 처음에 반드시 만지는 것만 — 연결(2), 말투(1), 화면/알림(3), 안전/비용(5). `command_allowlist`는 삭제만 가능한 목록 관리라 일반에 둔다.
- **개발자 모드 107개**: 그 외 전부. 특히 숫자 상한·프로토콜/모델 슬롯·자동화/유지보수·외부 연동·진단/로그·내부 상태.
- **동작 기본값은 변화 없음**: 일반 모드에서 숨겨진 107개는 저장된 값(또는 기본값)으로 계속 동작한다. 모드를 켜면 그 값이 그대로 보인다.

### 1.5 118개 설정 전수 분류표 (일반 11 · 개발자 107)

| # | 영역 | 설정 키 | 모드 | 일반 모드에서의 위치·처리 |
|---:|---|---|---|---|
| 1 | 기본 설정 | `llm.provider` | **일반** | AI 연결 (공급자 선택) |
| 2 | 기본 설정 | `llm.primary_model` | **일반** | AI 연결 (기본 모델) |
| 3 | 기본 설정 | `soul_preset` | **일반** | 말투·성격 (기본 성격 프리셋) |
| 4 | 기본 설정 | `theme` | **일반** | 화면 테마 |
| 5 | 기본 설정 | `display.bell_on_complete` | **일반** | 완료 알림음 켜기 |
| 6 | 기본 설정 | `display.bell_volume` | **일반** | 완료 알림음 볼륨 |
| 7 | 기본 설정 | `approval_mode` | **일반** | 승인 모드(승인/자율/읽기 전용) |
| 8 | 기본 설정 | `allowed_folders` | **일반** | 허용 폴더 |
| 9 | 기본 설정 | `budget.monthly_cap_krw` | **일반** | 이번 달 사용 한도(원) |
| 10 | 기본 설정 | `security.redact_phone_numbers` | **일반** | 전화번호 가리기 |
| 11 | 기본 설정 | `command_allowlist` | **일반** | 영구 허용 목록 보기·삭제 |
| 12 | AI·모델 슬롯·응답 생성 | `llm.reasoning_level` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 13 | AI·모델 슬롯·응답 생성 | `llm.aux_model` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 14 | AI·모델 슬롯·응답 생성 | `llm.fallback_model` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 15 | AI·모델 슬롯·응답 생성 | `llm.fallback_models` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 16 | AI·모델 슬롯·응답 생성 | `auxiliary.compression` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 17 | AI·모델 슬롯·응답 생성 | `auxiliary.reflection` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 18 | AI·모델 슬롯·응답 생성 | `auxiliary.title` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 19 | AI·모델 슬롯·응답 생성 | `auxiliary.approval_judge` | 개발자 | 숨김 — 스마트 승인 1차 판정 보조 슬롯 |
| 20 | AI·모델 슬롯·응답 생성 | `title.auto` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 21 | AI·모델 슬롯·응답 생성 | `context_file.enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 22 | AI·모델 슬롯·응답 생성 | `context_file.max_chars` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 23 | AI·모델 슬롯·응답 생성 | `context_file.read_timeout` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 24 | AI·모델 슬롯·응답 생성 | `streaming.enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 25 | AI·모델 슬롯·응답 생성 | `streaming.buffer_threshold` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 26 | AI·모델 슬롯·응답 생성 | `streaming.edit_interval` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 27 | AI·모델 슬롯·응답 생성 | `streaming.cursor` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 28 | AI·모델 슬롯·응답 생성 | `compression.max_attempts` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 29 | AI·모델 슬롯·응답 생성 | `compression.min_tail_user_messages` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 30 | AI·모델 슬롯·응답 생성 | `compression.protect_first_n` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 31 | AI·모델 슬롯·응답 생성 | `kb.embedding_enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 32 | AI·모델 슬롯·응답 생성 | `kb.embedding_model` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 33 | 에이전트·루프 가드·도구 출력·웹 | `agent.api_max_retries` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 34 | 에이전트·루프 가드·도구 출력·웹 | `agent.budget_warning_ratio` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 35 | 에이전트·루프 가드·도구 출력·웹 | `agent.clarify_timeout` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 36 | 에이전트·루프 가드·도구 출력·웹 | `agent.empty_response_guard` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 37 | 에이전트·루프 가드·도구 출력·웹 | `agent.execution_guidance` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 38 | 에이전트·루프 가드·도구 출력·웹 | `agent.max_verify_nudges` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 39 | 에이전트·루프 가드·도구 출력·웹 | `agent.parallel_tool_call_guidance` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 40 | 에이전트·루프 가드·도구 출력·웹 | `agent.run_budget_seconds` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 41 | 에이전트·루프 가드·도구 출력·웹 | `agent.task_completion_guidance` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 42 | 에이전트·루프 가드·도구 출력·웹 | `agent.tool_use_enforcement` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 43 | 에이전트·루프 가드·도구 출력·웹 | `agent.verify_on_stop` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 44 | 에이전트·루프 가드·도구 출력·웹 | `agent.max_steps` | 개발자 | v0.4.0 — 턴당 최대 단계 수(기본 60·최대 100) |
| 45 | 에이전트·루프 가드·도구 출력·웹 | `tool_output.max_chars` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 46 | 에이전트·루프 가드·도구 출력·웹 | `tool_output.max_lines` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 47 | 에이전트·루프 가드·도구 출력·웹 | `tool_output.max_line_chars` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 48 | 에이전트·루프 가드·도구 출력·웹 | `tool_loop_guardrails.loop_caps.max_web_searches` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 49 | 에이전트·루프 가드·도구 출력·웹 | `tool_loop_guardrails.warn_after.exact_failure` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 50 | 에이전트·루프 가드·도구 출력·웹 | `tool_loop_guardrails.warn_after.idempotent_no_progress` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 51 | 에이전트·루프 가드·도구 출력·웹 | `tool_loop_guardrails.warn_after.same_tool_failure` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 52 | 에이전트·루프 가드·도구 출력·웹 | `tool_loop_guardrails.hard_stop_after.exact_failure` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 53 | 에이전트·루프 가드·도구 출력·웹 | `tool_loop_guardrails.hard_stop_after.idempotent_no_progress` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 54 | 에이전트·루프 가드·도구 출력·웹 | `tool_loop_guardrails.hard_stop_after.same_tool_failure` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 55 | 에이전트·루프 가드·도구 출력·웹 | `web.cache_enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 56 | 에이전트·루프 가드·도구 출력·웹 | `web.cache_ttl_minutes` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 57 | 에이전트·루프 가드·도구 출력·웹 | `web_fetch_allow_local` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 58 | 표시·알림·입력 세부 | `display.friendly_tool_labels` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 59 | 표시·알림·입력 세부 | `display.show_cost` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 60 | 표시·알림·입력 세부 | `display.timestamps` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 61 | 표시·알림·입력 세부 | `display.turn_summary` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 62 | 표시·알림·입력 세부 | `display.tool_progress_grouping` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 63 | 표시·알림·입력 세부 | `display.tool_preview_length` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 64 | 표시·알림·입력 세부 | `display.paste_collapse` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 65 | 표시·알림·입력 세부 | `display.paste_collapse_chars` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 66 | 표시·알림·입력 세부 | `display.paste_collapse_lines` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 67 | 표시·알림·입력 세부 | `human_delay.enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 68 | 표시·알림·입력 세부 | `human_delay.min_ms` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 69 | 표시·알림·입력 세부 | `human_delay.max_ms` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 70 | 안전·권한·프라이버시 고급 | `approval_ttl_s` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 71 | 안전·권한·프라이버시 고급 | `approvals.deny` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 72 | 안전·권한·프라이버시 고급 | `shell_autonomy_prefixes` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 73 | 안전·권한·프라이버시 고급 | `security.website_blocklist` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 74 | 안전·권한·프라이버시 고급 | `budget.usd_krw_rate` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 75 | 예약·세션·유지보수(큐레이터) | `cron.enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 76 | 예약·세션·유지보수(큐레이터) | `cron.default_mode` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 77 | 예약·세션·유지보수(큐레이터) | `cron.default_max_steps` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 78 | 예약·세션·유지보수(큐레이터) | `cron.default_max_budget_seconds` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 79 | 예약·세션·유지보수(큐레이터) | `cron.max_parallel_jobs` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 80 | 예약·세션·유지보수(큐레이터) | `cron.missed_policy` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 81 | 예약·세션·유지보수(큐레이터) | `cron.missed_grace_hours` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 82 | 예약·세션·유지보수(큐레이터) | `cron.failure_pause_after` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 83 | 예약·세션·유지보수(큐레이터) | `cron.output_retention` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 84 | 예약·세션·유지보수(큐레이터) | `cron.skip_when_over_budget` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 85 | 예약·세션·유지보수(큐레이터) | `sessions.auto_prune` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 86 | 예약·세션·유지보수(큐레이터) | `sessions.retention_days` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 87 | 예약·세션·유지보수(큐레이터) | `sessions.min_interval_hours` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 88 | 예약·세션·유지보수(큐레이터) | `curator.enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 89 | 예약·세션·유지보수(큐레이터) | `curator.interval_hours` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 90 | 예약·세션·유지보수(큐레이터) | `curator.min_idle_hours` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 91 | 예약·세션·유지보수(큐레이터) | `curator.stale_after_days` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 92 | 예약·세션·유지보수(큐레이터) | `curator.archive_after_days` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 93 | 예약·세션·유지보수(큐레이터) | `curator.archive_ttl_days` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 94 | 예약·세션·유지보수(큐레이터) | `curator.backup.enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 95 | 예약·세션·유지보수(큐레이터) | `curator.backup.keep` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 96 | 예약·세션·유지보수(큐레이터) | `memory.memory_char_limit` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 97 | 예약·세션·유지보수(큐레이터) | `memory.nudge_interval` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 98 | 예약·세션·유지보수(큐레이터) | `memory_save_mode` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 99 | 예약·세션·유지보수(큐레이터) | `skill_save_mode` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 100 | 이미지·첨부·자율 목표 | `agent.image_input_mode` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 101 | 이미지·첨부·자율 목표 | `goals.max_turns` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 102 | 이미지·첨부·자율 목표 | `goals.max_minutes` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 103 | 이미지·첨부·자율 목표 | `vision.embed_target_bytes` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 104 | 이미지·첨부·자율 목표 | `vision.replay_recent_images` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 105 | 이미지·첨부·자율 목표 | `attachments.max_images` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 106 | 이미지·첨부·자율 목표 | `attachments.max_files` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 107 | 이미지·첨부·자율 목표 | `attachments.max_file_mb` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 108 | 이미지·첨부·자율 목표 | `attachments.max_file_chars` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 109 | 로컬 런타임·외부 스킬·시간대 | `local_runtime.enabled` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 110 | 로컬 런타임·외부 스킬·시간대 | `local_runtime.detect_ports` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 111 | 로컬 런타임·외부 스킬·시간대 | `skills.external_dirs` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 112 | 로컬 런타임·외부 스킬·시간대 | `skills.index_desc_limit` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 113 | 로컬 런타임·외부 스킬·시간대 | `timezone` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 114 | 진단·로깅·업데이트·내부 상태 | `doctor.live_probe_timeout` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 115 | 진단·로깅·업데이트·내부 상태 | `logging.level` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 116 | 진단·로깅·업데이트·내부 상태 | `logging.max_size_mb` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 117 | 진단·로깅·업데이트·내부 상태 | `logging.backup_count` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 118 | 진단·로깅·업데이트·내부 상태 | `updates.check` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 119 | 진단·로깅·업데이트·내부 상태 | `updates.repo` | 개발자 | 숨김 — 개발자 모드에서 노출 |
| 120 | 진단·로깅·업데이트·내부 상태 | `onboarding_done` | 개발자 | 숨김 — 개발자 모드에서 노출 *(내부 상태 · 읽기 전용)* |
| 121 | 브라우저·자동화 | `browser.enabled` | **일반** | M5-2 PC 브라우저 도우미 토글(기본 켜짐) — 일반 모드 '브라우저' 카테고리 |

**합계 검증**: 일반 **12** + 개발자 **107** = **119** (기준선 `USER_SETTING_KEYS ∪ LIST_SETTING_KEYS ∪ NUMBER_SETTING_KEYS ∪ BOOL_SETTING_KEYS` 전수와 일치; 계획서 작성 시 자동 대조 완료). 새 `ui.mode`는 모드 스위치 자체라 이 표의 119개에 포함하지 않는다(총 120키 — M5-2에서 `browser.enabled` 1개 추가).

### 1.6 기존 UI가 없던 42개 키 — D3 A안

현재 `settings.js`·`cron.js` 등 프론트 JS가 한 번도 참조하지 않는 키가 **42개** 있다(대부분 `agent.*`, `streaming.*`, `compression.*`, `curator.*`, `logging.*`, `tool_output.*`, `tool_loop_guardrails.*`, `auxiliary.*`). 일반 모드에서는 당연히 숨기고, 개발자 모드에서는 **"개발자 고급 값"** 패널로 전부 노출한다.

- A안(권장): 키 메타 표(`settings_schema` 성격의 JS 상수)에 `key`, 한국어 라벨, 타입(bool/number/text/select/list/json), 최소·최대·단위, 한 줄 설명, `group`을 정의해 개발자 모드에서 타입에 맞는 입력 컨트롤을 **자동 생성**한다. 저장은 기존 `PUT /api/settings`를 키별 또는 일괄로 보내고, 서버 검증 오류는 필드 옆에 표시. 각 그룹 상단에 "원본 JSON 보기" 읽기 전용 `<details>`를 둬 현재 값을 확인 가능.
- `onboarding_done`은 내부 상태라 **읽기 전용**으로 표시(편집 불가). 온보딩 다시 열기는 기존 "온보딩 다시 열기" 버튼으로 유도.
- B안: 개발자 모드에 키 118개 전체를 JSON textarea 하나로 편집. 구현은 빠르지만 타입·범위 실수 위험이 크고 초보 개발자도 쓰기 어려워 비권장.
- 자동 생성 대상 42개(기준선 자동 추출): `agent.api_max_retries` · `agent.budget_warning_ratio` · `agent.clarify_timeout` · `agent.empty_response_guard` · `agent.execution_guidance` · `agent.max_verify_nudges` · `agent.parallel_tool_call_guidance` · `agent.run_budget_seconds` · `agent.task_completion_guidance` · `agent.tool_use_enforcement` · `agent.verify_on_stop` · `auxiliary.compression` · `auxiliary.reflection` · `auxiliary.title` · `compression.max_attempts` · `compression.min_tail_user_messages` · `compression.protect_first_n` · `curator.archive_after_days` · `curator.archive_ttl_days` · `curator.backup.enabled` · `curator.backup.keep` · `curator.enabled` · `curator.interval_hours` · `curator.min_idle_hours` · `curator.stale_after_days` · `logging.backup_count` · `logging.level` · `logging.max_size_mb` · `sessions.min_interval_hours` · `streaming.buffer_threshold` · `streaming.edit_interval` · `streaming.enabled` · `tool_loop_guardrails.hard_stop_after.exact_failure` · `tool_loop_guardrails.hard_stop_after.idempotent_no_progress` · `tool_loop_guardrails.hard_stop_after.same_tool_failure` · `tool_loop_guardrails.loop_caps.max_web_searches` · `tool_loop_guardrails.warn_after.exact_failure` · `tool_loop_guardrails.warn_after.idempotent_no_progress` · `tool_loop_guardrails.warn_after.same_tool_failure` · `tool_output.max_chars` · `tool_output.max_line_chars` · `tool_output.max_lines`

### 1.7 백엔드·테스트 영향

- `src/hermes_kr/api/routes_settings.py`: `ui.mode`를 `USER_SETTING_KEYS`에 추가 + enum 검증(`simple`/`developer`), 스냅샷/저장 응답에 그대로 포함. 기존 118키 유효성·기본값 로직은 변경 없음.
- 설정 키 수를 세는 테스트·문서 가드(예: PROGRESS 상단의 `118`)가 있으면 **119(118 상세 + 모드 스위치 1)** 로 갱신하고, "118개 세부 설정"이라는 표현은 유지.
- 백업/복원 테스트: `ui.mode`가 백업에 포함되고 복원되는지 확인.
- API 테스트: 기본값 `simple`, `developer` 저장·재조회, 잘못된 값 거부, 모드 전환 후 118키 값 보존.
- 기존 설정 UI 테스트/브라우저 실측: 일반 모드에서 개발자 섹션 미노출, 개발자 토글 후 전체 섹션·42키 폼 노출, 새로고침 후 모드 유지, 끄면 다시 숨김(값 보존).

---

## 2. API 입력 화면 `?` 도움말 팝업

### 2.1 진입점 (온보딩 & 설정 공통)

- **온보딩 1단계(공급자 선택 + API 키 입력)**: `API 키` 입력 줄 라벨 옆 또는 공급자 카드 그리드 위에 `? 도움말` 버튼(`aria-label="API 키 도움말"`). 온보딩 모달 위에 뜨는 **중첩 모달**이므로 z-index를 온보딩보다 높게, 닫으면 원래 `?` 버튼으로 포커스 복귀. 온보딩 모달의 바깥 클릭·Esc 핸들러가 도움말 닫기와 충돌하지 않게 도움말을 먼저 닫는다.
- **설정 > AI 연결**: 섹션 제목 "AI 연결" 옆에 같은 `? API 도움말` 버튼. 현재 선택 중인 공급자(`cache.provider` 또는 `llm.provider`)에 맞는 업체 탭이 자동으로 열린다.
- 두 곳 모두 `window.Hermes.openApiHelp(providerId)` 하나를 호출(D7 A안).

### 2.2 팝업 구성·동작

- **형태**: 공통 모달 다이얼로그(`role="dialog"` `aria-modal="true"`), 닫기 `×` 버튼 + Esc + 바깥 어두운 배경 클릭으로 닫힘, 열릴 때 제목으로 포커스, 내부 포커스 트랩, 배경 스크롤 잠금. 내용이 길면 모달 내부 스크롤. 데스크톱(Windows) 기준 폭 560~640px, 작은 창에서도 읽히게.
- **상단**: 제목 "API 키 도움말" + 한 줄 요약 "브로콜리는 무료 앱이에요. AI 회사에 쓴 만큼만 내는 방식이에요."
- **① API가 뭔가요?** (비개발자용 박스, 항상 펼침)
  - 이 앱은 내 PC에서 도는 무료 앱이고, AI 사용료는 각 AI 회사에 **쓴 만큼(token 사용량 기준)** 내는 방식임을 쉬운 말로 설명.
  - `API 키`는 "그 AI 회사 서비스에서 나를 확인하는 개인 열쇠(비밀번호 같은 것)"이며, 남에게 보여 주거나 채팅·스크린샷에 붙이면 안 됨.
  - 이 앱은 키를 Windows DPAPI로 암호화해 이 PC에만 저장하고 다시 표시하지 않음. 요금은 사용자가 공급자에게 직접 결제.
  - 이번 달 사용 한도(설정의 월 한도)가 있으면 예상 비용이 한도에 닿을 때 경고/중지된다는 점, 첫 사용은 소액부터 시작하라는 팁.
  - 로컬 모델(Ollama·LM Studio)은 API 키도 사용료도 필요 없고 내 PC 자원을 쓴다는 점.
- **② 업체별 안내 카드(탭/버튼)**: `llm/registry.py`의 6개 공급자와 1:1 대응. 각 카드:
  - 한 줄 성격(예: "OpenAI — ChatGPT 만드는 회사의 API")
  - **키 발급 절차**(3~4단계, 짧게)
  - **공식 URL**(키 발급 / 요금·사용량 / 공식 문서 — 링크는 `target="_blank" rel="noopener noreferrer"`, URL 텍스트를 함께 표시하고 `복사` 버튼 제공)
  - **충전·한도 주의사항**(선불/후불·크레딧 소진·구독과 API 요금 별도·무료 등급 한도·429 등)
  - 현재 온보딩/설정에서 선택된 공급자가 기본 탭. 공급자 정의가 늘어 도움말 항목이 없으면 "이 공급자의 공식 사이트에서 키를 발급받아 주소와 함께 입력하세요" 일반 안내로 폴백.
- **③ 공통 주의사항**: 키는 비밀번호처럼 관리·유출 시 폐기 후 재발급, 공용 PC에서 쓰지 않기, 앱은 키를 요청하지 않는 팝업을 띄우지 않음(피싱 주의), 요금은 공급자 콘솔에서 직접 확인, 모델마다 단가가 다름, 예상 비용은 참고용 추정치.

### 2.3 공급자별 도움말 내용(구현 시 채울 표)

| 공급자 ID | 표시 이름 | 키 발급 공식 URL | 요금/한도 공식 URL | 충전·한도·주의 (핵심) |
|---|---|---|---|---|
| `openai` | OpenAI | `https://platform.openai.com/api-keys` | `https://platform.openai.com/settings/organization/billing` | ChatGPT Plus/Pro 구독과 API 요금은 별도. API는 사용량 과금·보통 선불 크레딧 소진 시 호출 실패. 프로젝트/조직별 사용 한도·키 권한 확인, 유출 시 키 폐기·재발급. |
| `anthropic` | Anthropic | `https://console.anthropic.com/settings/keys` | `https://console.anthropic.com/settings/billing` | Claude 구독과 API 요금 별도. 선불 크레딧/월 지출 한도·rate limit 확인. 키는 콘솔에서 생성·폐기, 유출 시 즉시 재발급. |
| `gemini` | Google Gemini | `https://aistudio.google.com/app/apikey` | 공식 문서 `https://ai.google.dev/gemini-api/docs/api-key` 안내 확인 | Google AI Studio에서 키 발급. 무료 등급은 요청 한도·데이터 사용 정책이 유료와 다를 수 있고, 유료 사용은 Google Cloud 결제 연결이 필요할 수 있음. 한도 초과(429) 시 잠시 후 재시도. |
| `opengateway` | OpenGateway | 구현 시 공식 페이지에서 **키 발급/콘솔 URL 확인 후 상수 확정**(추정 URL을 넣지 않음) | 동일(공식 콘솔) | 모델 ID가 `회사/모델` 형식. 잔액/사용 한도는 OpenGateway 콘솔에서 확인, 키 유출 시 재발급. API 주소는 `https://apis.opengateway.ai/v1`. |
| `custom` | 직접 입력(OpenAI 호환) | 사용 중인 게이트웨이·회사 서버의 관리 화면 | 사용 중인 서버의 요금/한도 정책 | OpenAI 호환 서버 주소(`base_url`)와 키(필요한 경우)를 직접 입력. 신뢰하는 서버만 연결하고, 사내 정책·요금은 해당 서버 관리자에게 확인. |
| `local` | 내 PC (Ollama · LM Studio) | Ollama `https://ollama.com/download` · LM Studio `https://lmstudio.ai` | 없음(내 PC 자원 사용) | API 키 발급·사용료 없음. 앱을 설치하고 로컬 서버를 켠 뒤 주소 입력(Ollama 기본 `http://127.0.0.1:11434/v1`, LM Studio 기본 `http://127.0.0.1:1234/v1`). 모델 다운로드 용량·RAM/GPU·전력 사용, 모델 라이선스 주의. |

> 구현 시 모든 공식 URL은 실제 접속 가능 여부와 리다이렉트를 확인하고, 확인한 주소·확인 날짜를 `api_help.js` 상단 주석에 남긴다. 공급자 페이지 구조가 바뀌어도 앱은 링크만 제공하고 외부 페이지를 스크레이프하지 않는다.

### 2.4 구현 방식·안전 (D6·D7 A안)

- **파일**: `src/hermes_kr/web/api_help.js` 신규(정적 데이터 `API_HELP` + `window.Hermes.openApiHelp(providerId)` 모달 렌더러), `index.html`에 `<script src="/api_help.js"></script>` 추가(기존 스크립트 의존 순서를 고려해 `settings.js`/`onboarding.js` 앞에 두고 `window.Hermes.openApiHelp`를 할당).
- **온보딩**(`onboarding.js`) 1단계 렌더링에 `?` 버튼 추가 → 클릭 시 `Hermes.openApiHelp(ob.provider)`. 공급자 카드를 바꾸면 다음에 열 때 새 공급자 탭.
- **설정**(`settings.js`) `paintAi` 헤더에 `?` 버튼 추가 → 클릭 시 `Hermes.openApiHelp(cache.provider || activeId)`.
- **네트워크 없음**: 팝업 자체는 어떤 API도 호출하지 않는다. 공급자 목록은 기존 스냅샷의 `providers`를 쓰고, 도움말 데이터는 정적 JS. 공식 링크 클릭만 새 탭으로 외부 이동. 추적·요청 없음.
- **키 취급**: 팝업은 API 키 입력칸·현재 키 값을 읽거나 표시하지 않는다. "키를 여기에 붙여넣지 마세요" 안내만.
- **접근성**: 버튼 `aria-label`, 모달 `aria-labelledby`, Esc 닫기, 포커스 복귀, 키보드 탭 이동. `target="_blank"`에는 `rel="noopener noreferrer"`.
- **B안 요약**: 백엔드 `/api/help/api` JSON으로 내용을 내려주는 방식은 내용을 서버에서 버전 관리할 수 있지만, 새 엔드포인트·테스트·오프라인 의존이 늘고 이 기능은 정적 안내라 이점이 작음.

### 2.5 테스트·검증 계획

- **단위/정적 검증**(pytest, 네트워크 없음):
  - `api_help.js`가 `llm/registry.py`의 `PROVIDER_ORDER` 6개 ID를 모두 포함하고, 각 항목에 `name`·`key_url`(또는 로컬/커스텀 예외)·`steps`·`cautions`가 있는지. 새 공급자 추가 시 도움말 누락을 테스트가 잡음.
  - 공급자별 공식 URL이 `https://`로 시작하고, `AppData\Local\hermes` 같은 옛 외부 경로·로컬 파일 경로가 없는지.
  - 도움말 문구에 "API가 뭔가요?"·"앱은 무료"·"쓴 만큼"·"Windows DPAPI"·"로컬 모델은 키 불필요" 핵심 문구 포함.
  - `ui.mode` 기본 `simple`, 저장/검증/백업/118키 보존 테스트.
- **브라우저 실측**(가짜 공급자 스크래치 서버, 스크린샷):
  - 온보딩 1단계 `?` 클릭 → 팝업 열림, "API가 뭔가요?"와 업체 카드 노출, 현재 공급자 탭 활성, Esc/닫기 후 온보딩 복귀·포커스 복귀.
  - 설정 > AI 연결 `?` 클릭 → 같은 팝업, 현재 공급자 탭 자동 선택, 공식 URL 링크·복사 버튼 확인.
  - 일반 모드 기본: 개발자 섹션·고급 cron 미노출, 일반 항목 11키 관련 UI만 노출.
  - 개발자 토글 ON: 전체 고급 섹션·42키 자동 폼·예약 고급 식 노출, 새로고침 후 유지, OFF 시 다시 숨김(기존 값 보존).
  - 스크린샷: `docs/screenshots/m4-5-settings-simple.png`, `m4-5-settings-developer.png`, `m4-5-api-help-onboarding.png`, `m4-5-api-help-settings.png`.
- **예상 테스트 증가**: 기존 414 + 약 10~14개 → **424~428 passed** 목표. `docs/PROGRESS.md` 상단 표·기준선(설정 키 119) 갱신 및 `tests/test_m4_3_bundle.py`의 문서 가드 숫자 갱신.

---

## 3. 변경 파일 예상

| 파일 | 변경 |
|---|---|
| `src/hermes_kr/api/routes_settings.py` | `ui.mode` 키 추가·enum 검증 |
| `src/hermes_kr/web/settings.js` | 모드 스위치, 일반/개발자 래퍼·필드 분리, 42키 자동 폼, `?` 버튼, 사용량/진단 영역 분리 |
| `src/hermes_kr/web/cron.js` | 일반: 고급 cron·세부 설정 숨김 / 개발자: 노출 |
| `src/hermes_kr/web/api_help.js` (신규) | `API_HELP` 데이터·공통 도움말 모달 |
| `src/hermes_kr/web/onboarding.js` | 1단계 `?` 버튼 연결 |
| `src/hermes_kr/web/index.html` | `api_help.js` 스크립트 추가 |
| `src/hermes_kr/web/style.css` | 모드 토글·도움말 모달·탭 카드·링크/복사 버튼 스타일(기존 디자인 토큰 사용) |
| `src/hermes_kr/web/app.js` | `uiMode()` 접근자·스냅샷 갱신 연결(필요 시) |
| `tests/test_m4_5_*.py` (신규) | `ui.mode`·백업·도움말 정적 검증 + 필요 시 기존 테스트 갱신 |
| `tests/test_m4_3_bundle.py` / PROGRESS | 설정 키 수·최신 테스트 수 가드 갱신 |
| `docs/PROGRESS.md` | M4-5 절·상단 요약 갱신 |

## 4. 주요 위험·대응

- **혼합 섹션에서 필드 누락·중복**: `data-mode` 래퍼를 필드 단위로 넣고, 테스트로 118키 전체가 일반 11/개발자 107 중 하나에 정확히 매핑되는지 자동 대조(계획서 분류표와 동일 집합 검증).
- **일반 모드에서 값이 사라지는 오해**: 숨김은 표시만 제어하고 PUT·백업 시 기존 118키를 그대로 유지. 토글 OFF 후에도 값 보존을 테스트.
- **기존 UI 셀렉터·테스트 깨짐**: 기존 DOM ID와 페인트 함수를 유지한 채 래퍼만 추가해 최소 침습. `hidden` CSS 우선순위 확인.
- **cron 폼 충돌**: 모드 전환 후 예약 화면을 다시 열 때 모드 재평가. 기존 쉬운 예약 동작·문구는 변경하지 않음.
- **도움말 공식 URL 변경/오기**: 추정 URL을 쓰지 않고 구현 시 접속 확인. OpenGateway는 공식 페이지 확인 후 확정하고 확인 날짜를 주석에 남김. 링크는 텍스트 표시+복사 버튼을 함께 제공.
- **온보딩 중첩 모달**: 도움말을 온보딩 위 레이어로 분리하고 Esc 이벤트를 도움말이 먼저 처리한 뒤 전파 중지. 닫기 후 포커스 복귀.
- **모드의 보안 오해**: 일반 모드 숨김은 보안 기능이 아님을 문서·설정 도움말에 명시. 위험한 도구 승인·차단 정책은 모드와 무관하게 그대로 동작.

---

## 5. 승인 요청

- **D1~D10 전부 A안**으로 진행할지 승인 부탁드립니다.
  - A안 핵심: `ui.mode` DB 저장(기본 일반) · 일반 11키/개발자 107키 분리 · 42키 자동 폼 · 예약 고급은 개발자만 · `api_help.js` 공통 모달 + 6개 공급자별 공식 URL·주의 안내 · 단위/브라우저 실측·PROGRESS 갱신.
- 승인 후 **최소 단위로 얇게**: 먼저 `ui.mode` + 일반/개발자 설정 분리(모드 토글·분류·cron) → 다음 API 도움말 모달(온보딩/설정) → 테스트·브라우저 실측 → 커밋 순으로 진행하겠습니다.
- M4-5 완료 후 예정된 **`hermes` → `broccoli` 정리(파일명·DB·폴더·문구, 기존 데이터 안전 마이그레이션, 라이선스 출처 표기 제외)** 는 이 작업이 끝난 뒤 별도 계획으로 진행합니다.
