# 브로, 콜리 v0.5.8 — Google AI Studio 신형 `AQ.` 키 긴급 패치 · 인앱 'API 발급 도우미' 이미지 가이드

AI Studio가 2026년부터 표준 키(`AIza…`)와 함께 **인증 키(`AQ.…`)** 를 발급하면서, 1분 시작 마법사가 새 키를 인식·검증하지 못하던 문제를 고친 긴급 패치입니다. 실제 발급한 `AQ.` 키로 온보딩 검증 → 실제 Gemini 채팅 응답까지 끝까지 실측했습니다.

## 1. 신형 `AQ.` Gemini 키 지원 (긴급 패치)
- **형식**: `AQ.` + 영문/숫자/`_`/`-` 42~120자(보통 전체 53자). 기존 `AIza` + 35자(총 39자)도 그대로 허용합니다. AI Studio 목록에 줄여 보인 키(`…` 포함)나 길이가 모자란 키는 키로 보지 않습니다.
- **적용 범위**: 클립보드 자동 감지(`app.py extract_gemini_key`), 마법사 입력 검증(`gemini_wizard.js KEY_RE`), ① 1분 시작 검증(`gemini_quick_setup`), ② 수동 키 저장(`POST /api/providers/gemini/key`).
- **잘린 키 안내**: "목록의 줄임 표시가 아닌 전체 키를 복사해 주세요. Google AI Studio에서 키를 클릭해 연 상세 창의 [Copy key]를 누르면 전체 키가 복사돼요." — 클라이언트(감지·연결 전)와 서버(검증·저장) 양쪽에서 같은 안내를 띄웁니다.
- **Vertex 전용 키 판별(폴백)**: `AQ.` 키 검증이 401/403(예: `API_KEY_SERVICE_BLOCKED`)으로 실패하면 `aiplatform.googleapis.com` 의 네이티브 `:generateContent` 에 `x-goog-api-key` 로 가벼운 프로브(모델 후보 최대 3개)를 보내, 200이면 **Vertex Express(Agent Platform) 전용 키**로 판별합니다.
  - 판별 결과는 설정 `providers.gemini.key_kind` 에 기록(`standard` | `studio` | `vertex_express`)하고, Vertex 전용 키는 **금고에 저장하지 않고** "이 키는 Vertex AI(Agent Platform) 전용 키예요. 브로콜리의 Google Gemini 연결에는 Google AI Studio에서 발급한 Gemini API용 키가 필요해요." 로 안내합니다.
- **활성화 지연 대응**: 구글 공식 안내대로 새 인증 키는 활성화까지 최대 1분 걸립니다. `AQ.` 키가 401(`UNAUTHENTICATED`)이면 **3초 뒤 1회 자동 재시도**하고, 계속 401이면 "API 키를 확인하지 못했어요 — 방금 만든 키는 활성화까지 최대 1분 걸릴 수 있습니다. 잠시 후 다시 시도해 주세요." 를 표시합니다(`GEMINI_ACTIVATION_RETRY_DELAY_S`).
- **안내 문구**: "AIza로 시작하는 키" → **"AIza 또는 AQ.로 시작하는 키"** (마법사 입력칸·1단계 안내·API 키 도움말).
- **마스킹 확장**: `AQ.` 키도 로그 마스킹(`secrets/redact.py`), 기억 저장 차단(`core/memory.py`), 의심 URL 반출 패턴(`core/policy.py`), `redact_obj` 에 포함합니다.
- 연결 경로는 기존 OpenAI 호환(`/v1beta/openai`, `Authorization: Bearer`) 그대로입니다. 실측에서 `AQ.` 키가 `Authorization: Bearer` 로 200을 반환함을 확인했습니다(구글 공식 포럼: 네이티브 `:generateContent` 는 `x-goog-api-key`, OpenAI 호환 경로는 `Bearer`).

## 2. E2E 실측에서 발견해 함께 고친 버그 — 연결 프로브 모델
- **증상**: 실제 `AQ.` 키로 1분 시작 검증을 하면 "API 키가 거부됐어요" 로 실패(모델 목록 조회는 성공).
- **원인**: 연결 확인용 프로브 모델을 고르는 `_pick_probe_model()` 의 `"mini"` 키워드가 `"geMINI"` 에도 걸려, 가장 짧은 모델 ID인 `models/gemini-4-live`(Live API 전용)가 프로브로 뽑혔고 `/chat/completions` 가 400을 반환했습니다. 400은 키 오류 문구와 함께면 `auth` 로 분류되므로 키 오류처럼 보였습니다.
- **수정**: `_probe_model_for(provider_id, models)` 를 추가해 **Gemini 는 `pick_gemini_models()` 이 고른 안전한 채팅 모델(보조 flash-lite 우선)** 로 프로브합니다. `gemini_quick_setup()`·`test_connection()` 모두 적용. 회귀 테스트 2개 추가.

## 3. 인앱 'API 발급 도우미' — 단계별 이미지 가이드
- **API 키 도움말**(`web/api_help.js`)의 Google Gemini 탭 맨 위에 **실제 AI Studio 화면 캡처 6단계** 이미지 가이드(단계 탭 + `← 이전 / 다음 →`)를 넣었습니다:
  1. Google 로그인 후 약관 동의 → **[계속]**
  2. API 키 목록에서 **[API 키 만들기]**
  3. '새 키 만들기' 창에서 프로젝트 선택 → **[+ 프로젝트 만들기]**
  4. 새 프로젝트 이름을 영문으로 입력(기본값 `Gemini 프로젝트` 는 한글이라 오류) → **[프로젝트 만들기]** → **[키 만들기]**
  5. 키 상세 창에서 **[키 복사]** — 목록의 `…` 표시가 아니라 전체 키 복사
  6. 브로콜리 키 입력칸에 붙여넣고 연결 성공(모델 이름 표시)
- 개인정보(테스트 계정 이메일, 프로젝트 이름/번호, API 키 문자열)는 블러 없이 **불투명 검은 박스**로 완전히 가렸고, 각 컷에 빨간 번호 배지·박스·화살표·안내 문구를 얹었습니다.
- 가벼운 **WebP 6장(총 158 KB)** — `src/broccoli/web/assets/api-guide/gemini-step1~6.webp` (1280px 폭, quality 84).
- 마법사 1단계 **[발급 가이드 보기]** 는 전체 API 키 도움말이 아니라 Google AI Studio 6단계 이미지 가이드만 담은 전용 모달을 바로 엽니다(단계 탭·`← 이전 / 다음 →`, ESC·바깥 클릭으로 닫힘). 2/3 키 확인 화면에도 [Google AI Studio 다시 열기] 옆에 **[발급 가이드 보기]**·**[← 이전]** 버튼을 두어 AI Studio에서 돌아온 뒤에도 바로 가이드를 다시 열 수 있습니다.
- 정적 자산 캐시 버전을 `?v=20261218-v058-2` 로 올렸습니다.

## 4. 시작 마법사 2열 카드 · BYOK 바로 연결 · 설정 버전 표기 수정
- **시작 마법사(브로콜리 시작하기) 좌/우 2열 카드**: 좌측은 Google 계정으로 무료 시작(추천 배지·카드 없이 무료·[Google 계정으로 무료 시작] 버튼), 우측은 "이미 다른 AI 키가 있어요" 카드로 지원 BYOK 업체(OpenAI, Anthropic, OpenGateway, 직접 입력(OpenAI 호환), 내 PC(Ollama·LM Studio))를 바로 선택해 연결 화면으로 넘어갑니다. 기존 하단 작은 텍스트 링크는 제거했습니다.
- **업체 선택/입력 화면**: 상단에 **[API가 뭔가요? · 발급 가이드]** 버튼을 두어, 고른 업체의 탭이 열린 상태의 API 키 도움말 모달을 바로 띄웁니다.
- **설정 › 앱 정보 · 업데이트 확인 버전 표기**: "현재 버전 v0.5.4"로 고정 출력되던 하드코딩을 제거하고 `/api/settings` 스냅샷의 `version`(서버 `__version__`)과 `/api/health`의 버전 값으로 동적으로 동기화했습니다. 사이드바 하단 버전도 `/api/health`에서 채웁니다. 재발 방지 테스트(`test_settings_version_syncs_with_app_version_and_health`)를 추가했습니다.

## 5. E2E 실측 기록 (2026-12-18, 실제 `AQ.` 키)
- 테스트용 구글 계정으로 AI Studio 로그인(2단계 인증 없음) → 약관 동의 → `broccoli-key-test` 프로젝트 생성 → `AQ.` 키 발급(53자) → 패치된 브로콜리 온보딩 키 입력칸에 붙여넣기 → **인식·검증 통과** → 기본 모델 자동 설정(`gemini-3.8-flash`, 보조 `gemini-3.5-flash-lite`).
- **실제 Gemini 채팅 1회**: "안녕! 딱 한 문장으로 자기소개해 줘. 도구는 쓰지 마." → 응답 **"안녕하세요, 저는 사용자님의 브로, 콜리에요!"** (모델 혼잡으로 2분 9초 소요).
- 실측 중 확인: `aiplatform.googleapis.com` 프로브 → 403(Agent Platform API 미사용) → AI Studio(Gemini API)용 키로 판별.
- **테스트 키 즉시 삭제**: AI Studio에서 삭제 → 같은 키로 모델 목록 호출 시 **401 `API key not valid`** 확인. 테스트 프로젝트도 AI Studio에서 제거.
- **잔존 확인**: 저장소(텍스트 2,649개 파일)에서 테스트 키·이메일·프로젝트 번호 **0건**, 번들 이미지는 민감 영역을 검은 박스로 가린 상태(육안 검수). 임시 Chrome 프로필·E2E 데이터·임시 키 파일 삭제, 클립보드 비움.

## 검증
- 전체 테스트 **814 passed · 1 skipped** (`python -m pytest`, 네트워크 없이). `tests/test_v0_5_8_aq_keys.py` 19개: `AQ.`/`AIza` 형식·줄임 표시 감지·클립보드 브리지·잘린 키 안내(마법사·서버)·1분 시작 검증 200/401 재시도/지속 401 안내/Vertex 전용 판별/저장 엔드포인트·가이드 6단계 이미지·`AQ.` 마스킹·프로브 모델 회귀·온보딩 2열 카드·발급 가이드 분리·설정 버전 동기화.
- **브라우저 실측**: 시작 마법사 2열 카드(좌우 354px 동일) · 우측 OpenAI 선택→연결 화면 상단 가이드 버튼→OpenAI 탭 도움말 모달 · 1단계 발급 가이드 전용 모달(6단계 이미지만, `api-help-root` 없음) · ESC로 가이드만 닫히고 마법사 유지 · 2/3 화면 [발급 가이드 보기]/[← 이전]/[Google AI Studio 다시 열기] 노출 · 설정 화면 `현재 버전 v0.5.8` 표기(구 버전 문자열 없음).
- **동결 EXE 스모크(실측)**: `dist/Broccoli/Broccoli.exe --no-window` → `/api/health` **0.5.8**, `/api/settings` `version=0.5.8`, 사이드바 `v0.5.8`, `/onboarding.js` 2열 카드·`/api_help.js` `openGuide`·`/index.html` `app-version` 반영 확인.
- **산출물**: `dist/Broccoli-Setup-0.5.8.exe` **53,049,051 B(50.6 MB)** · SHA-256 `d5ef132ed51698580d2efb0c4b19355009999959c4873e9dafea83faf50cf3e6` · `dist/Broccoli-Setup-0.5.8.exe.sha256` 91 B · `dist/Broccoli-portable-0.5.8.zip` 71,516,073 B(68.2 MB) · `dist/Broccoli/Broccoli.exe` 14,424,166 B.

---

도움 주신 분: [@ttugittuba](https://www.threads.com/@ttugittuba)
