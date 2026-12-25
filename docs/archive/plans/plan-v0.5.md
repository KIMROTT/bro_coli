# 브로콜리 v0.5.0 계획서 — 누구나 1분 만에 시작해서 막힘 없이 쓰는 브로콜리

작성일: 2026-12-17
상태: **①~⑥ 구현·검증 완료 (2026-12-17) — 릴리스(⑦)는 별도 승인 대기**
확정 결정: D1 입력창 채움+포커스 · D2 명시 폴백 → 자동 체인 · D3 일반 모드 완전 조용(개발자 모드만 안내) · D4 코드·테스트·수동 확인까지 후 릴리스 별도 승인
기준 코드: v0.4.0 작업 트리 (`src/broccoli`, `docs/landing`, `tests`)
범위: ① Google Gemini 무료 키 1분 시작 마법사 ② 동일 키 내 모델 자동 폴백 체인 ③ 첫 화면 '바로 시켜보기' 카드 4종 ④ 소개 페이지 모바일 안내

> 원칙: 기존 공급자(Anthropic·OpenAI·OpenGateway·직접 입력·로컬 LLM)의 선택과 동작은 그대로 둔다. 새 기능은 모두 "기본값으로 켜져 있고, 설정이 없어도 동작"해야 한다. API 키는 지금처럼 Windows DPAPI 금고(`secrets/vault.py`)에만 저장하고, 로그·DB·화면·응답 어디에도 평문으로 남기지 않는다.

---

## 0. 현황 요약 (코드 기준)

| 영역 | 현재 구현 | v0.5.0에서 바꿀 점 |
|---|---|---|
| 공급자 정의 `llm/registry.py` | `gemini`는 OpenAI 호환 모드(`generativelanguage.googleapis.com/v1beta/openai`)로 이미 등록. `PROVIDER_ORDER = (anthropic, openai, gemini, opengateway, custom, local)` | 순서를 `gemini` 최상단으로. 추천 모델 선택 도우미 추가 |
| 온보딩 `web/onboarding.js` | 6단계 마법사(모드 → AI → 모델 → 말투 → 언어/폴더 → 저장 방식). 2단계에서 공급자 카드 나열 후 키 저장·연결 테스트·모델 선택을 수동으로 | Gemini 카드 최상단 + 추천 배지, 선택 시 **3단계 1분 마법사**(열기 → 키 감지 → 연결·자동 설정) |
| 설정 `web/settings.js` | AI 연결 화면의 공급자 카드 순서는 서버 `providers_public()` 순서를 따름. 기본 선택 `opengateway` | Gemini 최상단 + 같은 배지, 기본 선택 `gemini` |
| 키 저장 `api/routes_settings.py` | `POST /api/providers/{id}/key`가 gold vault에 저장, 응답에 `last4`만 노출. 연결 테스트 `POST /api/providers/{id}/test`는 `/models` + 1토큰 프로브 호출 | Gemini 전용 **원스텝 빠른 설정** API 추가(키 검증 → 저장 → 기본 모델 2개 설정) |
| 폴백 `core/runner.py` `call_llm()` | 1순위 → 사용자가 `llm.fallback_models`에 넣어 둔 최대 3개(없으면 1개). `transient`/`rate_limit`는 재시도 후 다음 후보로. 후보가 없으면 에러 | **같은 공급자·같은 키의 더 가벼운 모델** 자동 체인 추가. 미등록 공급자는 절대 시도하지 않음 |
| 오류 안내 `_translate_provider_error()` | 이미지 미지원 문구만 한국어 안내로 변환. 429는 날것의 메시지가 그대로 노출 | 429(rate_limit)를 지정 문구로 변환. 연결 테스트 429에도 같은 문구 |
| 빈 대화 화면 `web/chat.js` | `#chat-empty`에 예시 질문 `<li>` 3개(클릭 시 입력값 채우고 즉시 전송) | **'바로 시켜보기' 카드 4종**(이모티콘 없음)으로 교체. 클릭 시 입력창에 채우고 포커스(권장안) |
| 소개 페이지 `docs/landing/` | 데스크톱 기준. 모바일에서도 Windows 설치 파일(.exe) 다운로드 버튼이 그대로 보임 | 모바일(iOS/Android) 감지 시 안내 배너 + [소개 페이지 링크 복사] 버튼 표시, 다운로드 버튼 대신 PC 안내 |
| 버전 표기 | `pyproject.toml`, `__init__.py`, `config.py`, 사이드바, 설정 화면 기본값, 랜딩 링크 3곳 + 파일 크기 문구 | ①~④ 완료 후 별도 승인 시 0.5.0으로 일괄 갱신 |

---

## 1. Google Gemini 무료 키 1분 시작 마법사

### 1.1 공급자 선택 화면 — Gemini 최상단 + 추천 배지

- `llm/registry.py`: `PROVIDER_ORDER = ("gemini", "anthropic", "openai", "opengateway", "custom", "local")`.
  - `providers_public()`가 이 순서로 내려주므로 온보딩 2단계·설정 AI 연결 화면·개발자 고급 설정의 공급자 드롭다운이 자동으로 같은 순서가 된다.
  - `api_help.js`의 `TAB_ORDER`도 `["gemini", "openai", "anthropic", "opengateway", "custom", "local"]`로 맞춘다.
- `web/onboarding.js` 2단계 + `web/settings.js` AI 연결 화면의 Gemini 카드에 배지 2개를 붙인다(다른 카드에는 없음):
  - `처음이면 이걸 추천해요`
  - `카드 없이 무료 · 1분 완료`
- 아직 공급자를 고른 적이 없을 때의 기본 선택을 `opengateway` → `gemini`로 바꾼다(`onboarding.js`, `settings.js`, `app.js`의 폴백 기본값). 기존에 `llm.provider`가 저장된 사용자는 그 값을 그대로 유지한다(마이그레이션 없음, `default_target()`의 옛 `opengateway` 기본값도 유지 — 저장된 설정이 없는 레거시 경로 보호).
- 배지 문구는 `data-testid` 성격의 클래스(`.provider-badge.recommended`)로 두어 테스트에서 확인한다.

### 1.2 Gemini 3단계 마법사 (`web/onboarding.js` 안의 새 모듈 함수 + 독립 모달)

진입점:
1. 온보딩 2단계에서 Gemini 카드를 선택하면 공급자 입력 상자 위에 `[Google Gemini로 1분 시작]` 기본 버튼과 `[이미 키가 있어요 — 직접 붙여넣기]` 보조 버튼이 보인다.
2. 설정 → AI 연결에서 Gemini를 선택했을 때도 같은 버튼이 보인다(`GeminiQuickSetup.open()` 공용 모듈로 분리, 온보딩/설정 양쪽에서 호출).
3. 기존처럼 키 입력칸에 직접 붙여넣고 [키 저장]을 쓰는 경로는 그대로 남긴다(이미 키가 있는 사용자·다른 키 형식 사용자용).

마법사는 기존 `#modal-root` 위에 뜨는 모달(닫기 X, [나중에] 가능)이며 3단계로 진행한다.

#### 1단계 — Google AI Studio 열기
- 본문: `[Google AI Studio 열기]` 버튼 + 바로 옆에 3줄 안내
  1. 구글 계정으로 로그인
  2. `API 키 만들기` 클릭
  3. 만든 키 복사 (`AIza...`)
- 버튼 동작: 시스템 기본 브라우저로 `https://aistudio.google.com/apikey`를 연다.
  - pywebview 앱 창에서는 `target="_blank"`가 새 창을 막을 수 있으므로 `app.py`의 `_WindowApi`에 `open_url(url)` 브리지를 추가하고, 허용 목록(`https://aistudio.google.com/` 계열만)일 때 `webbrowser.open()`을 호출한다. 브리지가 없는 브라우저 모드에서는 `window.open(url, "_blank", "noopener")`로 대체한다.
  - 주소는 상수 1곳(`GEMINI_KEY_URL`)에만 둔다.
- 열기 버튼을 누르면 자동으로 2단계(키 확인)로 넘어가며 클립보드 감지를 시작한다.
- 1단계 아래에 접이식 영역 "이미 키가 있어요" — 직접 붙여넣기 입력칸(`#gemini-manual-key`, password 타입, 자동완성 끔) + `[이 키로 연결]` 버튼. 붙여넣기 즉시 3단계(연결 테스트)로 간다.

#### 2단계 — 클립보드에서 `AIza...` 키 자동 감지
- 형식 검사: `^AIza[0-9A-Za-z_\-]{35}$` (Google API 키 39자). 이 형식과 **정확히 일치하는 문자열만** 키 후보로 본다.
- 감지 방식(앱 창 / 브라우저 모드 공통 원칙: "마법사가 열려 있는 동안에만"):
  - **앱 창(pywebview)**: `app.py`의 `_WindowApi`에 3개 브리지 메서드를 추가한다.
    - `clipboard_watch_start(session: str)`: 감지 세션 시작(마지막 호출 후 10초 뒤 자동 만료). 세션 ID만 메모리에 보관.
    - `clipboard_probe(session: str)`: 활성 세션이고 만료 전일 때만 Win32 클립보드(`ctypes` `OpenClipboard`/`GetClipboardData(CF_UNICODETEXT)`)를 읽어, `AIza...` 패턴과 일치하는 **키가 있을 때만** `{"found": true, "key": "..."}`를 돌려준다. 일치하지 않으면 `{"found": false}`. 읽은 원문은 어디에도 저장·로깅하지 않는다.
    - `clipboard_watch_stop(session: str)`: 세션 해제(즉시 감지 중단).
  - **브라우저 모드**: `navigator.clipboard.readText()`는 사용자 제스처 밖에서 거부되므로 자동 폴링하지 않는다. 대신 같은 2단계 화면에 `[클립보드에서 붙여넣기]` 버튼을 두고, 클릭(사용자 제스처) 시에만 읽어 패턴 검사 후 채운다.
- 감지 표시: 키 원문을 화면에 그대로 띄우지 않고 `AIza••••••••1234`(끝 4자리만)로 마스킹해 보여 주고, `이 키를 사용할까요?` 확인 버튼을 누르면 3단계로 진행한다("입력 확인 후 채워 줌").
- 중단 보장: 모달 닫기·[나중에]·뒤로·`pagehide`·`pywebviewready` 해제 시 즉시 `clearInterval` + `clipboard_watch_stop(session)` 호출. 브리지 쪽도 10초 자동 만료가 있어 JS가 죽어도 감지가 남지 않는다.
- 안전 문구: 2단계 화면에 `복사된 키는 이 PC의 암호화 금고에만 저장되고, 다른 내용은 읽거나 저장하지 않아요.` 한 줄 표시.

#### 3단계 — 연결 테스트 → 기본 모델 자동 설정 → 채팅 화면 이동
- 키 확인 버튼을 누르면 새 API `POST /api/providers/gemini/quick-setup` (`{"api_key": "..."}`)을 호출한다. 서버 동작 순서:
  1. 키 형식 최소 검사(길이 ≥ 8, 앞뒤 공백 제거).
  2. **금고에 쓰기 전에** 임시 `OpenAICompatProvider`로 `/models` 조회 + 1토큰 프로브 채팅으로 인증·연결 확인. 실패하면 금고·설정을 건드리지 않고 `{ok: false, kind, message}` 반환.
  3. 성공 시 `vault.set("provider.gemini.api_key", key)` (DPAPI 암호화, 기존 경로 그대로).
  4. 모델 캐시를 갱신하고 `registry.recommend_gemini_models(conn)`로 기본 모델 2개를 고른다.
     - 메인: 목록에 있는 것 중 `gemini-<버전>-flash` 계열(정식 버전, `preview`/`exp`/`lite`/`thinking` 제외) 최신 버전.
     - 보조: `gemini-<버전>-flash-lite` 계열 최신 버전. 없으면 메인과 같은 계열의 가장 가벼운 모델, 그래도 없으면 메인과 동일.
     - 모델 이름은 코드에 하나로 박지 않고 **이 규칙 + `/models` 실목록**으로 고른다. `/models`가 비거나 규칙에 맞는 이름이 없을 때만 `registry.py`의 `GEMINI_FALLBACK_MODELS` 상수(현재 무료 티어에서 안정적인 flash / flash-lite 짝)를 쓴다.
  5. 설정 저장: `llm.provider = "gemini"`, `llm.primary_model = {provider: "gemini", model: 메인}`, `llm.aux_model = {provider: "gemini", model: 보조}`.
  6. 응답: `{ok: true, primary: {...}, aux: {...}, message: "연결됐어요..."}` — 키 원문은 응답에 넣지 않는다(`last4`만).
- 프런트: 성공 시 모달을 닫고, 미리보기·확인용으로 `메인 Gemini Flash · 보조 Flash-Lite 로 설정했어요` 한 줄을 토스트로 3초 표시한 뒤 **채팅 화면(새 대화)** 으로 이동한다. 온보딩 6단계 중이었다면 온보딩을 닫고 `onboarding_done = true`로 마무리(말투 기본 프리셋 적용), 사용자가 그냥 채팅으로 간 경우 현재 화면을 새 대화로 리셋한다.
- 429로 테스트가 막히면 1.4의 안내 문구를 그대로 보여 주고, 키는 저장하지 않는다.

### 1.3 무료 티어 한도(429) 안내

- `core/runner.py`의 `_translate_provider_error()`를 확장해 `exc.kind == "rate_limit"`이면 이미지 포함 여부와 무관하게 아래 문구로 바꾼다.
  - `무료 호출 한도에 잠시 도달했어요. 약 1분 뒤 다시 시도하거나 설정에서 다른 키를 연결할 수 있어요.`
- `api/routes_settings.py`의 연결 테스트(`POST /api/providers/{id}/test`)와 `quick-setup`도 `kind == "rate_limit"`이면 같은 문구를 `message`로 돌려준다.
- 이미 429 오류 분류(`openai_compat.error_kind_for_status`: 429 → `rate_limit`, 5xx → `transient`, Gemini 400 키 오류 → `auth`)는 있으므로 새 분류표는 만들지 않는다.
- 채팅 화면은 지금처럼 백엔드가 준 `error.message`를 그대로 보여 준다(별도 프런트 분기 최소화).

### 1.4 키 보안 (변경 없음 + 테스트로 고정)

- 저장은 기존 `Vault`(DPAPI) 경로만 쓴다. 마법사도 `vault.set()` 외의 저장 경로를 만들지 않는다.
- 키가 `run_events`·`logs`·`llm_usage`·에러 메시지·HTTP 응답에 평문으로 나가지 않는지 테스트로 확인한다(`secrets/redact.py`의 마스킹 동작 유지).
- `clipboard_probe`는 일치한 키만 반환하고, 일치하지 않은 클립보드 원문은 반환·보관·로깅하지 않는다(테스트에서 브리지 내부 상태에 원문이 남지 않음 확인).

---

## 2. 동일 키 내 모델 자동 폴백 체인

### 2.1 동작 규칙

- 대화의 메인 LLM 호출(`call_llm`)이 **`rate_limit`(429) 또는 `transient`(503·5xx·타임아웃·연결 끊김)** 로 실패하면 에러로 끝내지 않고 다음 후보로 넘어간다. `auth`/`permanent`/`policy`는 폴백하지 않는다(지금과 동일).
- 후보 순서(기본값, 승인 시 §7 결정 반영):
  1. **1순위**: 사용자의 메인 모델.
  2. **명시 폴백**: 사용자가 `llm.fallback_models`에 넣어 둔 후보 중 **해당 공급자의 키가 금고에 실제로 있을 때만** 통과. 키가 없는 항목은 조용히 건너뛴다.
  3. **자동 체인(신규)**: 1순위와 **같은 공급자**에서, 금고에 키가 있고 `needs_key=True`인 공급자에 한해 더 가벼운 모델로 내려간다. 예: Gemini Pro → Gemini Flash → Gemini Flash-Lite.
- 절대 하지 않는 것: 키가 등록되지 않은 다른 공급자·모델 시도, 다른 공급자의 키로 대체, 로컬·직접 입력 공급자에 대한 자동 체인(키 개념이 없거나 사용자 정의 서버라 자동 전환 대상에서 제외).
- 자동 체인 전체 길이 상한: 메인 제외 최대 3개(명시 + 자동 합산). 중복 모델은 제거.
- 429에 대해서는 기존 재시도 대기(같은 모델 재호출)를 건너뛰고 바로 다음 후보로 넘어간다(무료 한도는 몇 초 뒤 재시도로 풀리지 않는다). 503/타임아웃 같은 transient는 기존처럼 1회 재시도 후 다음 후보로 넘어간다.
- 성공 시 `llm_usage`에는 **실제로 응답한 모델**이 기록된다(이미 `result.model or target["model"]` 사용 중).
- 알림: 일반 모드(`ui.mode != "developer"`)에서는 조용히 동작한다 — 별도 안내 이벤트 없음, 답변 하단 메타/사용량 기록으로만 확인 가능. 개발자 모드에서는 지금처럼 `notice` 이벤트(`무료 한도·일시 오류로 가벼운 모델(Flash)로 자동 전환해 답했어요`)를 남긴다.

### 2.2 자동 체인 규칙 (`llm/fallback.py` 신설)

순수 함수 모음으로 만들어 단위 테스트하기 쉽게 둔다.

- `is_fallback_kind(kind) -> bool`: `rate_limit`, `transient`만 True.
- `model_tier(model: str) -> int`: 모델 이름의 가벼움 등급(0=가벼움 … 3=무거움).
  - 경량 표시: `flash`, `lite`, `mini`, `nano`, `haiku`, `small`, `8b` → 낮은 등급
  - 중간: 기본값
  - 고성능 표시: `pro`(단, `flash`가 없을 때), `opus`, `ultra`, `max`, `o1`/`o3`/`o4`, `large`, `70b` 이상 → 높은 등급
- `auto_ladder(conn, provider_id, primary_model) -> list[str]`:
  - 모델 캐시(`providers.<id>.models_cache`)에서 `status`가 `retired`/`deprecated`/`inactive`인 항목 제외.
  - 같은 계열(이름 접두 규칙: `gemini-` / `claude-` / `gpt-` / `o` 시리즈 등)을 우선하고, `model_tier(후보) < model_tier(primary)`인 것만 고른다.
  - 등급이 낮은(더 가벼운) 순서 → 같은 등급이면 이름이 짧고 버전이 최신인 순. 같은 계열이 없으면 같은 공급자의 더 가벼운 모델을 허용하되, 다른 계열로 넘어가는 것은 자동 체인에서 제외(예: `gemini-*`에서 `gemma-*`로 가지 않음).
  - 최대 2개.
- `resolve_chain(conn, vault, primary, *, explicit=None, auto_enabled=True) -> list[dict]`:
  - 각 항목은 `{provider, model, source: "primary"|"explicit"|"auto"}`.
  - 명시 폴백·자동 후보 모두 `provider_allowed(conn, vault, pid)` 검사: `PROVIDERS[pid].needs_key`면 `vault.has(key_ref(pid))`가 True일 때만 통과. `local`/`custom`은 자동 체인에서 제외.
  - `llm.auto_fallback`이 `false`면 자동 항목 없음(명시 폴백은 유지).
  - 개발자 모드에서 사용자가 지정한 순서 `llm.auto_fallback_order`(아래 2.3)가 있으면 그 순서를 자동 항목 앞에 둔다.

### 2.3 설정 키와 개발자 모드 UI

| 설정 키 | 형식 | 기본값 | 노출 |
|---|---|---|---|
| `llm.auto_fallback` | bool | `true` | 개발자 모드에만 토글 |
| `llm.auto_fallback_order` | `{"gemini": ["gemini-..."], ...}` 또는 `null` | `null`(규칙 기반 자동) | 개발자 모드에서만 편집 |
| `llm.auto_fallback_notice` | bool | 개발자 모드 기본 `true` 아님 — 별도 키 없이 `ui.mode`로 결정 | 없음 |

- `api/routes_settings.py`: 두 키를 `USER_SETTING_KEYS`(또는 bool 목록)에 추가하고, `llm.auto_fallback_order`는 `{공급자ID: [모델ID,…]}`(각 목록 최대 5, 문자열만) 형식 검증.
- 새 읽기 전용 API `GET /api/llm/fallback-chain`: 현재 메인 모델 기준으로 `resolve_chain()` 결과(`[{provider, model, source, key_registered}]`)와 공급자별 후보 목록(캐시 기반)을 돌려준다.
- `web/settings.js` 개발자 모드의 "모델·도구" 영역에 **자동 폴백 체인** 패널 추가:
  - `[자동 폴백]` 켜기/끄기 토글.
  - 현재 체인을 순서대로 표시(1순위 → 명시 → 자동). 각 행에 위/아래 이동 버튼과 제거 버튼(자동 항목은 순서 조정만, 명시 항목은 기존 `llm.fallback_models` 편집과 동기화).
  - "후보 추가" 드롭다운: 같은 공급자의 모델 캐시에서만.
  - 저장 시 `llm.auto_fallback`, `llm.auto_fallback_order`를 PUT.
- 일반 모드에는 어떤 UI도 노출하지 않는다(설정 화면 변화 없음).

### 2.4 실행 루프 변경점 (`core/runner.py`)

- `_targets(conn)`을 `registry`/`fallback`의 `resolve_chain()` 결과로 대체한다. 호출 시점의 금고 상태를 함께 넘겨 키 없는 후보를 미리 걸러 낸다.
- `call_llm()` 수정:
  - 후보를 돌 때 `build_provider()`가 `auth`로 실패하면(키 없음) 그 후보만 건너뛰고 다음 후보로 간다(기존에는 `break`로 전체를 중단했음 — 1순위 자체의 키 오류는 기존처럼 즉시 중단).
  - `rate_limit`은 재시도 없이 다음 후보로, `transient`는 기존 1회 재시도 후 다음 후보로.
  - 후보 전환 안내는 `ui.mode == "developer"`일 때만 `notice` 이벤트로 보낸다.
  - 보조 슬롯 호출(`target_list` 명시: 압축·제목·성찰·승인 판정)은 지금처럼 지정 대상만 시도한다(자동 체인 미적용 — 보조 호출 실패는 기존 폴백 동작 유지).
- 기존 `llm.fallback_model`(단일) → `llm.fallback_models` 이관 로직(`migrate_fallbacks`)은 그대로 둔다.

---

## 3. 첫 화면 '바로 시켜보기' 추천 카드 4종

### 3.1 UI (`web/chat.js` `renderChat()` + `web/style.css`)

- 빈 대화(새 대화, 메시지 0개)에서 보이는 `#chat-empty` 안의 기존 `<ul class="examples">` 3개를 제거하고 다음 구조로 바꾼다.

```
오늘은 뭘 해볼까요?
(기존 안내 문장 1줄 유지)
바로 시켜보기
[ 다운로드 폴더 정리해 줘 ]   [ 한글(.hwpx) 양식 채워 줘 ]
[ 브라우저로 최신 정보 찾아 줘 ] [ 내 PC 사양 알려 줘 ]
```

- 카드: `<button type="button" class="starter-card" data-prompt="...">` 4개. **이모티콘·이모지 없음**, 아이콘도 넣지 않고 텍스트만. 2×2 그리드(좁은 폭에서는 1열), 카드 배경·테두리·호버는 기존 토큰(`tokens.css`) 사용, 포커스 링 유지.
- 클릭 동작(권장안): 카드의 프롬프트를 입력창(`#composer-input`)에 채우고 자동 높이 조절 후 포커스·커서 끝으로 이동한다. **자동 전송은 하지 않는다** — 사용자가 한 번 더 Enter를 누르게 해 실수 실행을 막고, 다운로드 정리 같은 작업은 승인 카드 흐름을 그대로 타게 한다.
- 삽입되는 프롬프트(카드 라벨은 위 4개 문구 그대로):

| 카드 라벨(화면 표시) | 입력창에 들어가는 프롬프트 |
|---|---|
| 다운로드 폴더 정리해 줘 | 다운로드 폴더 정리해 줘. 먼저 어떤 파일이 있는지 알려 주고, 어떻게 정리할지 물어봐 줘. |
| 한글(.hwpx) 양식 채워 줘 | 한글(.hwpx) 양식 채워 줘. 어떤 양식 파일을 채울지 먼저 물어봐 줘. |
| 브라우저로 최신 정보 찾아 줘 | 브라우저로 최신 정보 찾아 줘. 무엇을 찾을지 먼저 물어봐 줘. |
| 내 PC 사양 알려 줘 | 내 PC 사양 알려 줘. |

- 4개 카드는 모두 이미 구현된 도구로 첫 1분 안에 끝까지 체험 가능한 것들이다: `fs_plan_organize`/`fs_list`(정리), `hwpx_*`(한글 양식), `browser_*`(브라우저), `system_info`(PC 사양·무승인 읽기 전용).
- 메시지가 하나라도 생기면 기존 `showEmpty()`/`hideEmpty()` 로직대로 카드 영역이 숨는다. `#chat-setup-note`(모델 미설정 안내)는 그대로 유지.

---

## 4. 소개 페이지(`docs/landing/index.html`) 모바일 접속 안내 보강

### 4.1 화면

- 모바일(iOS/Android)로 접속한 경우에만:
  1. **하단 고정 안내 배너**(`<aside class="mobile-notice" id="mobile-notice" hidden>`, safe-area 패딩 대응, 기존 유리 톤):
     - 제목: `Windows 10/11 PC에서 열어 주세요`
     - 본문: `브로, 콜리는 Windows 10/11 PC 전용 앱이에요. 이 링크를 복사해 PC 브라우저에서 열면 설치 파일을 받을 수 있어요.`
     - 버튼: `[소개 페이지 링크 복사]` (다른 버튼 없음, 닫기 X로도 숨길 수 있게)
  2. 히어로 영역·다운로드 카드의 Windows 설치 파일 다운로드 버튼은 모바일에서 숨기고, 같은 자리에 `PC에서 다운로드할 수 있어요 — 링크를 복사해 PC로 보내 주세요` 문구와 `[소개 페이지 링크 복사]` 버튼을 대신 보여 준다(CSS `.is-mobile` 클래스로 전환, HTML의 기존 다운로드 링크 3곳은 그대로 유지 — `tests/test_packaging.py`의 링크 3곳 검증과 데스크톱 화면 보존).
- 데스크톱에서는 배너·대체 문구 모두 보이지 않고 현재 화면과 동일하다.
- [소개 페이지 링크 복사] 동작(`assets/landing.js`):
  - `navigator.clipboard.writeText(location.href)` 시도 → 실패(구형 iOS Safari·비보안 컨텍스트) 시 임시 `<textarea>` + `execCommand("copy")` 폴백.
  - 성공 토스트: `링크를 복사했어요. PC 브라우저에서 붙여넣어 열어 주세요.`
  - 둘 다 실패하면 배너 안에 주소를 선택 가능한 입력칸으로 펼쳐 보여 준다.

### 4.2 기기 감지

- `landing.js`에서 UA + `navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1`(iPadOS) 조합으로 `isMobile` 판정 → `document.body.classList.add("is-mobile")`, 배너 `hidden` 해제, 배너의 `data-copy-link` 버튼에 핸들러 연결.
- UA 문자열은 저장·전송하지 않는다(로컬 DOM 클래스만).
- `docs/landing/index.html`에는 배너 마크업(기본 `hidden`)과 두 번째 링크 복사 버튼용 마크업을 정적으로 넣어 JS 미실행 시에도 기존 데스크톱 동작이 깨지지 않게 한다.

---

## 5. 공통 — 버전 표기와 문서 (릴리스는 별도 승인 시)

- `pyproject.toml`, `src/broccoli/__init__.py`, `src/broccoli/config.py`의 `APP_VERSION`, `web/index.html` 사이드바 `v0.4.0`, `web/settings.js`의 기본 버전 문자열, `packaging/installer.iss`(버전 참조 여부 확인), `docs/landing/index.html` 링크 3곳(`Broccoli-Setup-0.5.0.exe`) + 파일 크기 문구 → **0.5.0**.
- `docs/landing/README.md`·`docs/HANDOFF*.md` 등 릴리스 기록 문서 갱신은 릴리스 단계에서.

---

## 6. 테스트 · 검증 계획

이 저장소는 pytest 기반(기존 600+ 통과)이며 화면은 API/정적 문자열 검사 + 수동 스크린샷 확인을 병행한다.

### 6.1 자동 테스트 (신규/수정)

| 파일 | 확인 내용 |
|---|---|
| `tests/test_v0_5_gemini_wizard.py` (신규) | `PROVIDER_ORDER[0] == "gemini"`, `providers_public()` 첫 항목 gemini, `api_help.js`·`onboarding.js`·`settings.js`에 추천 배지 문구 2종과 `GEMINI_KEY_URL` 존재, 기본 선택 gemini. `quick-setup`: 정상 키 → 금고 저장(목록에 `provider.gemini.api_key` 존재)·`llm.provider`/`primary_model`/`aux_model` 설정, 응답에 키 원문 없음·`last4`만. 인증 실패 → 금고 미변경. 429 → 지정 안내 문구. `recommend_gemini_models()` 규칙(pro→flash→flash-lite, preview/exp 제외, lite 없을 때 폴백). 429 번역(`_translate_provider_error`)과 `/test` 429 메시지. `open_url` 브리지 허용 목록(외부 임의 URL 거부). 클립보드 감지 함수: `AIza` 39자만 매칭, 일반 텍스트는 미반환·미보관, `clipboard_watch_stop` 후 미동작. |
| `tests/test_v0_5_fallback.py` (신규) | `resolve_chain`: 키 있는 같은 공급자만 자동 후보, 키 없는 다른 공급자·미등록 공급자 제외, `llm.auto_fallback=false` 시 자동 제외, `llm.auto_fallback_order` 반영, 상한 3·중복 제거. `auto_ladder`: Gemini Pro → Flash → Flash-Lite, Claude Opus → Sonnet → Haiku, retired 제외, 다른 계열 제외. runner 통합(fakes): 1순위 429 → 같은 키 Flash로 성공·`llm_usage`에 Flash 기록·일반 모드 notice 없음, 개발자 모드 notice 1건, 503 transient 후 폴백, `auth`는 폴백 없음, 키 1개만 등록된 사용자 시나리오에서 에러 없음, 보조 호출은 체인 미적용. 설정 API: `llm.auto_fallback`/`llm.auto_fallback_order` 검증·저장, `GET /api/llm/fallback-chain` 응답 형태. |
| `tests/test_v0_5_web.py` (신규 또는 `test_web.py` 보강) | 제공되는 `chat.js`에 '바로 시켜보기' 4개 라벨과 `starter-card` 존재, 기존 예시 `<li data-example>` 제거, 이모지 없음(라벨 4개에 이모지 문자 미포함), `#chat-empty` 구조. |
| `tests/test_packaging.py` (보강) | 모바일 배너 id·문구·링크 복사 버튼·`is-mobile` CSS/JS 훅 존재, 다운로드 링크 3곳 유지, 랜딩 폴더에 앱 코드 없음. 버전 0.5.0 반영 시 링크 검증 자동 일치. |

### 6.2 수동 확인

- `pytest -q` 전량 통과.
- 앱 실행(개발 모드 `python -m broccoli --window` 또는 브라우저 모드):
  1. 첫 실행 온보딩 2단계에서 Gemini 카드가 맨 앞 + 배지 표시, [Google AI Studio 열기]가 기본 브라우저로 열림.
  2. 클립보드에 더미 `AIza` 39자 문자열을 복사한 상태에서 마법사 2단계가 마스킹 확인을 띄우고, [나중에]로 닫은 뒤 클립보드를 바꿔도 반응하지 않음.
  3. 실제 Gemini 무료 키로 3단계 성공 → 채팅 화면 이동, 모델 선택 표시가 Flash / 보조 Flash-Lite.
  4. 빈 대화 화면 카드 4종 클릭 → 입력창 채움 → Enter로 `내 PC 사양 알려 줘`가 `system_info`로 답하는지.
  5. 하루 무료 한도를 소진했거나 429를 흉내 낸 가짜 서버로: 채팅에서 안내 문구 표시, 같은 키의 Flash로 자동 폴백 성공(개발자 모드에서 체인 순서 확인·저장).
  6. 랜딩 페이지를 모바일 UA(예: iPhone Safari 에뮬레이션)로 열어 배너·링크 복사·다운로드 버튼 숨김 확인, 데스크톱 UA에서는 기존 화면 그대로임을 스크린샷으로 확인.

---

## 7. 작업 순서 (파트별)

| 순서 | 파트 | 내용 | 예상 규모 |
|---|---|---|---|
| 1 | Gemini 마법사 — 백엔드 | `PROVIDER_ORDER`, `recommend_gemini_models`, `quick-setup` API, 429 문구, `_WindowApi.open_url`·클립보드 브리지 | 소~중 |
| 2 | Gemini 마법사 — UI | 온보딩 2단계 Gemini 카드/배지/기본 선택, `GeminiQuickSetup` 3단계 모달, 설정 화면 연동, 채팅 이동 | 중 |
| 3 | 자동 폴백 체인 | `llm/fallback.py`, runner `call_llm` 연동, 설정 키·API·개발자 패널 | 중 |
| 4 | 바로 시켜보기 카드 | `chat.js` 빈 화면 + `style.css` | 소 |
| 5 | 랜딩 모바일 안내 | `index.html` 배너·버튼, `landing.js` 감지·복사, `landing.css` | 소 |
| 6 | 검증 | 신규 테스트 작성, `pytest -q` 전량, 수동 확인 스크린샷 | 중 |
| 7 | (별도 승인) 릴리스 | 버전 0.5.0, EXE 빌드·스모크, GitHub Release·Pages | 중 |

각 파트는 끝날 때마다 실행·테스트로 확인한 결과를 보고한 뒤 다음 파트로 진행한다.

---

## 8. 승인 시 확정할 결정 사항

| # | 항목 | 권장안 | 대안 |
|---|---|---|---|
| D1 | 카드 클릭 동작 | 입력창에 채우고 포커스(Enter로 전송) | 즉시 실행 |
| D2 | 폴백 순서 | 명시 폴백 → 자동 체인 | 자동 체인 → 명시 폴백 |
| D3 | 일반 모드 폴백 알림 | 완전 조용(기록만, 개발자 모드에서만 안내) | 답변 아래 한 줄 안내 |
| D4 | 이번 마일스톤 범위 | ①~⑥(코드·테스트·문서)까지 후 릴리스(⑦)는 별도 승인 | 빌드·GitHub 배포까지 한 번에 |

> 위 표에 대한 답이 없으면 권장안으로 진행한다.

---

## 9. 구현 결과 (2026-12-17, ①~⑥ 완료)

### 9.1 변경 파일

| 파트 | 파일 |
|---|---|
| ① Gemini 1분 시작 | `src/broccoli/llm/registry.py`(순서·모델 추천·quick-setup·429 문구), `src/broccoli/api/routes_settings.py`(`POST /api/providers/gemini/quick-setup`), `src/broccoli/app.py`(`open_url`·클립보드 감지 브리지 3종), `src/broccoli/web/gemini_wizard.js`(신규 3단계 마법사), `web/onboarding.js`·`web/settings.js`(최상단 카드·추천 배지·기본 선택·진입 버튼), `web/api_help.js`(탭 순서), `web/index.html`(스크립트), `web/style.css` |
| ② 자동 폴백 체인 | `src/broccoli/llm/fallback.py`(신규), `src/broccoli/core/runner.py`(체인 적용·429 즉시 다음 후보·개발자 모드만 안내·429 번역), `routes_settings.py`(`llm.auto_fallback`·`llm.auto_fallback_order` 검증, `GET /api/llm/fallback-chain`), `web/settings.js`(개발자 모드 체인 패널), `web/style.css` |
| ③ 바로 시켜보기 | `web/chat.js`(빈 화면 카드 4종), `web/style.css` |
| ④ 모바일 안내 | `docs/landing/index.html`, `docs/landing/assets/landing.js`, `docs/landing/assets/landing.css` |
| 테스트 | `tests/test_v0_5_gemini_wizard.py`(신규 12), `tests/test_v0_5_fallback.py`(신규 16), `tests/test_v0_5_web.py`(신규 5), `tests/fakes/fake_llm.py`(모델별 오류 주입), 기존 테스트 4곳 갱신(공급자 순서·TAB_ORDER·키 개수 파티션·개발자 모드 notice) |

### 9.2 자동 테스트

- `uv run pytest -q` (전체 651개, 브라우저 테스트 포함): **EXIT 0 — 전량 통과** (기존 623 + 신규 28).
- 참고: `style.css`는 Windows 전용 앱 정책상 `@media (max-width…)` 금지(기존 테스트), 그래서 카드 그리드는 2열 고정.

### 9.3 수동 확인 (실제 실행 — 격리 데이터 폴더 + OpenAI 호환 가짜 Gemini 서버)

1. 온보딩 2단계: 공급자 순서 `gemini → anthropic → openai → opengateway → custom → local`, Gemini 카드에 배지 2종(`처음이면 이걸 추천해요`, `카드 없이 무료 · 1분 완료`)와 `[Google Gemini로 1분 시작]` 상자 표시 확인.
2. 마법사 1단계: 제목·3줄 안내·`[Google AI Studio 열기]`·직접 붙여넣기 영역 확인. `[Google AI Studio 열기]` 클릭 → 2단계 전환, 브라우저 모드에서는 `[클립보드에서 붙여넣기]` 버튼과 직접 입력칸 표시(앱 창 모드의 자동 감지는 단위 테스트로 확인).
3. 잘못된 키 → 3단계에서 친절한 오류 카드 + 다시 확인/다른 키 입력. 올바른 키 → `연결됐어요. 메인 gemini-2.5-flash · 보조 gemini-2.5-flash-lite` 토스트 후 온보딩·마법사가 닫히고 채팅 화면으로 이동, 모델 선택 표시 `gemini-2.5-flash`.
4. 빈 대화 화면: '바로 시켜보기' 카드 4종(이모티콘 없음, 2×2) 표시. `내 PC 사양 알려 줘` 클릭 → 입력창에 `내 PC 사양 알려 줘.`가 채워지고 포커스(자동 전송 안 함) → 전송 시 `system_info` 도구 실행 후 답변까지 완료.
5. 소개 페이지: 모바일 UA(iPhone/Android, 390×844)에서 `is-mobile` 적용 → 하단 배너·`[소개 페이지 링크 복사]` 표시, 다운로드 버튼 숨김, 신뢰된 클릭으로 복사 시 `링크를 복사했어요. PC 브라우저에서 붙여넣어 열어 주세요.` 토스트 확인. 데스크톱 UA에서는 배너·모바일 전용 버튼 숨김, 다운로드 링크 3곳 그대로 표시.

### 9.4 남은 것 (⑦ 릴리스 — 별도 승인 후)

- 버전 0.5.0 표기 일괄 갱신(`pyproject.toml`, `__init__.py`, `config.py` `APP_VERSION`, 사이드바, 설정 기본값, 랜딩 링크 3곳·파일 크기 문구, installer.iss 확인), EXE 빌드·스모크, GitHub Release·Pages 배포, `docs/landing/README.md` 등 릴리스 기록.
