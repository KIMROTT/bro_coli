# 브로콜리 UX 개선 5종 계획서

작성 기준: 실제 빌드(`dist/Broccoli/Broccoli.exe`) 사용 테스트 피드백 5건.
이 문서는 **구현 전 계획·결정 사항**이며, 승인 전에는 소스 코드를 바꾸지 않는다.

## 한눈에 보기

| # | 항목 | 사용자 가치 | 주요 변경 범위 | 위험도 | 예상 순서 |
|---|------|------------|---------------|--------|----------|
| 1 | 업데이트 주소 기본값·앱 정보 화면 정리 | 새 버전 확인이 바로 되고 연결된 릴리즈 주소가 보임 | `core/updates.py`, `api/routes_settings.py`, `web/settings.js`, `web/style.css` | 낮음 | 1 |
| 3 | 클로드 코드식 승인 UX | 승인 피로 감소, 안전장치는 유지 | `core/policy.py`, `core/runner.py`, `api/routes_chat.py`, `web/chat.js`, `web/style.css` | 중간(보안 민감) | 2 |
| 4 | 살아 있는 로딩 모션·경과 표시 | 멈춘 것처럼 보이지 않고 현재 상태를 앎 | `core/runner.py`, `web/chat.js`, `web/style.css`, `web/index.html` | 낮음~중간 | 3 |
| 5 | 작업 중 추가 입력 대기열(Queue) | 기다리지 않고 연속 지시, 자동 이어서 실행 | `web/chat.js`, `web/index.html`, `web/style.css` (+ 필요 시 `api/routes_chat.py` 소폭) | 중간 | 4 |
| 2 | 타이틀바 경계·제목 정리(DWM) | 앱 테마와 창 테두리가 한 덩어리로 보임 | `app.py`, `web/app.js`, `web/tokens.css`(색 상수) | 중간(OS/WebView2 의존) | 5 |

권장 진행 순서는 **1 → 3 → 4 → 5 → 2 → 전체 테스트 → EXE/설치파일 재빌드**다.  
이유: 앞 4개는 웹 UI·파이썬 로직 중심으로 자동 테스트가 가능하고, 2번(네이티브 타이틀바)은 Windows 실물 창 확인이 필요해 마지막에 몰아 검증한다.

---

## 1. 업데이트 주소 기본값 고정 (`KIMROTT/bro_coli`)

### 현재 상태
- `core/updates.py`에 `DEFAULT_REPO = "KIMROTT/bro_coli"` 이미 존재.
- `GET /api/settings`는 `updates.repo` 기본값을 `updates.DEFAULT_REPO`로 채워 내려줌.
- 그러나 DB에 빈 문자열 `""`이 저장돼 있으면 `get_setting(..., DEFAULT_REPO)`가 `""`을 그대로 반환해 “배포 저장소가 설정되지 않았어요”가 될 수 있음.
- 설정 화면의 “앱 정보 · 업데이트 확인” 패널은 개발자 모드(`m37b`)에 묶여 있고, `owner/repo` 입력칸이 주인공이라 일반 사용자에게 연결된 릴리즈 주소가 잘 보이지 않음.

### 결정 사항
- **D1-1. 기본값은 코드 상수 하나만 사용한다.** `updates.repo`가 비어 있거나 공백이면 항상 `KIMROTT/bro_coli`로 해석한다(기존 빈 값 저장 데이터도 자동으로 기본값 적용). 명시적으로 끄고 싶으면 `updates.check`(자동 확인)를 끄거나, 개발자 모드에서 다른 `owner/repo`를 입력한다.
- **D1-2. “앱 정보 · 업데이트”를 일반/개발 모드 모두 보이는 독립 패널로 분리한다.** 로컬 LLM 자동 감지는 지금처럼 개발자 모드에 남긴다.
  - 표시 내용: 현재 버전, 연결된 릴리즈 저장소(`KIMROTT/bro_coli`), 저장소 페이지 링크(`https://github.com/KIMROTT/bro_coli/releases`), 마지막 확인 결과(최신/새 버전/오류), **[업데이트 확인]** 버튼.
  - 새 버전이 있으면 릴리스 주소/복사 버튼과 함께 눈에 띄는 [릴리스 열기] 링크를 보여 준다.
  - 확인 중에는 버튼을 비활성화하고 “확인 중… N초”처럼 진행 상태를 표시한다.
- **D1-3. 저장소 입력칸은 개발자 모드에만 둔다.** 기본값으로 되돌리는 [기본값으로] 버튼을 함께 둔다. 일반 모드에서는 읽기 전용 텍스트/링크만 노출한다.
- **D1-4. API 응답에 표시용 주소를 추가한다.** `/api/updates` 응답에 `releases_url`(저장소 릴리스 페이지)을 추가하고, 기존 `url`(최신 릴리스 `html_url`)은 유지한다. 기존 키 삭제·이름 변경 없음(하위 호환).

### 변경 파일
- `src/broccoli/core/updates.py` — 빈 저장값을 기본값으로 해석, `releases_url` 반환.
- `src/broccoli/api/routes_settings.py` — 기본값 노출 유지·검증 보강.
- `src/broccoli/web/settings.js` — 앱 정보 패널 분리, 릴리즈 링크/확인 버튼 상태 표시.
- `src/broccoli/web/style.css` — 업데이트 패널 스타일(링크·상태 배지).
- `tests/test_m3_7_updates.py`, `tests/test_m5_2_browser.py`(정적 UI 가드 필요 시) — 기본값·빈 값 폴백·UI 문구 테스트.

### 검증
- 단위 테스트: 설정 없음 → `KIMROTT/bro_coli`, `""` 저장 → 기본값 해석, 다른 repo 저장 → 그 값 유지, `releases_url` 포함.
- 화면: 일반 모드에서도 설정 › 앱 정보에 저장소 주소·[업데이트 확인] 버튼이 보이고, 네트워크 실패 시 한국어 오류가 패널 안에 표시되는지 확인.

---

## 2. 창 상단 타이틀바 경계·제목 정리 (DWM)

### 현재 상태
- `app.py::_run_window()`가 `webview.create_window(WINDOW_TITLE, url, width=1280, height=860, min_size=(980, 640))`로 창을 만들고, pywebview WinForms 폼이 `Form.Text = window.title`과 기본 아이콘을 사용한다.
- pywebview는 `window.native`로 WinForms `BrowserForm`을 노출하고, 내부적으로 시스템 테마 기준 `DwmSetWindowAttribute`를 일부 적용하지만, 앱의 수동 테마(`theme: light/dark/system`)와 캡션 색이 따로 논다.

### 결정 사항
- **D2-1. 테마 동기화는 “프론트가 실제 배경색을 보내고, 파이썬이 DWM에 적용”한다.**
  - `applyTheme()`에서 현재 유효 테마(light/dark)와 CSS 토큰 `--bg-grouped`의 실제 RGB를 읽어 pywebview JS API(`window.pywebview.api.set_window_theme(effectiveTheme, bgHex)`)로 전달한다.
  - 파이썬 쪽 얇은 브리지 객체를 `webview.create_window(..., js_api=window_api)`로 등록하고, WinForms UI 스레드(`native.Invoke`)에서 `DwmSetWindowAttribute`를 호출한다.
  - 적용 속성: `DWMWA_USE_IMMERSIVE_DARK_MODE`(20, 실패 시 19 재시도), `DWMWA_CAPTION_COLOR`(35), `DWMWA_BORDER_COLOR`(34), 필요 시 `DWMWA_TEXT_COLOR`(36). 값은 COLORREF(`0x00BBGGRR`).
  - 시스템 테마(`system`)일 때: 창 생성 전 DB의 `theme` 설정과 Windows `AppsUseLightTheme`로 초기값을 정하고, 프론트의 `matchMedia('(prefers-color-scheme: dark)')` 변경 리스너가 바뀔 때마다 다시 전송한다.
  - 창 생성 시 `background_color`도 같은 초기 배경색으로 지정해 첫 프레임 흰 번쩍임을 줄인다.
- **D2-2. 제목·아이콘은 캡션에서만 숨기고 작업표시줄 이름은 유지한다.**
  - `Form.Text`는 `"브로, 콜리"` 그대로 두어 작업표시줄·Alt-Tab 이름을 유지한다.
  - `Form.ShowIcon = False`로 캡션 아이콘을 숨긴다.
  - 캡션 글자는 1차적으로 `DWMWA_TEXT_COLOR`를 캡션 배경색과 같게 두어 숨긴다. Windows 11 실물 확인에서 캡션 버튼(— ㅁ ×) 글리프까지 안 보이거나 클릭 영역이 어색하면, 같은 DWM 테마 색을 유지한 채 **프레임리스 + HTML 커스텀 창 버튼** 방식(드래그 영역, 최소화/최대화/닫기 JS 브리지, 리사이즈 처리 포함)으로 전환한다. 단, 프레임리스 전환은 마지막 수단으로 하고 작업표시줄/Alt-Tab 이름 유지와 리사이즈를 먼저 검증한다.
- **D2-3. 네이티브를 못 쓰는 환경에서도 앱은 정상 동작해야 한다.**
  - `webview` 미설치/브리지 미준비/`window.pywebview` 지연 생성 시 프론트 호출은 조용히 무시하고, 파이썬 DWM 호출은 예외를 삼킨다(로그만 디버그).
  - `--window` 모드가 아닌 브라우저 모드에는 영향 없음.

### 변경 파일
- `src/broccoli/app.py` — `js_api` 윈도우 브리지, 초기 테마/배경색 조회, DWM 적용 헬퍼(테스트 가능한 순수 함수 분리).
- `src/broccoli/web/app.js` — `applyTheme()`·시스템 테마 리스너에서 브리지 호출.
- `src/broccoli/web/tokens.css` — 유효 배경색 확인(필요 시 테마별 `--titlebar-bg` 별칭 추가, 기존 토큰 값은 유지).
- `tests/test_*` — COLORREF 변환·DWM 속성 호출 인자(모의 windll), JS 브리지 호출 가드 테스트. 실제 창 모양은 수동 체크리스트로 확인.

### 수동 검증 체크리스트
1. 라이트/다크/시스템 각각에서 창 테두리·타이틀바 배경이 앱 배경과 이어진다.
2. 오른쪽 — ㅁ × 버튼이 보이고 정상 동작(호버 색 포함), 드래그 이동·리사이즈 정상.
3. 상단에 작은 아이콘·“브로, 콜리” 글자가 보이지 않는다.
4. 작업표시줄·Alt-Tab 이름은 “브로, 콜리”로 유지된다.
5. 설정에서 테마를 바꾸면 창 테마도 즉시 따라온다.

---

## 3. 클로드 코드식 승인 UX 개선 (승인 피로도 감소)

### 현재 상태
- 승인 카드(`chat.js::showApprovalCard`)에 [취소]/[실행] 버튼과 체크박스(세션 허용·앞으로 항상 허용·읽기 명령 접두어)가 섞여 있다.
- `core/policy.py::session_scope()`는 현재 `fs_write`(같은 부모 폴더), `http_request` 쓰기(같은 호스트+메서드), `browser_click`/`browser_type`(같은 사이트)만 세션 범위 키를 만든다.
- `fs_delete`, `shell_exec`, 민감 입력칸, 보호 파일은 세션 허용 대상이 아니다(항상 승인/거부).
- 승인 API(`POST /api/runs/{run_id}/approvals`)는 이미 `allow_for_session`을 받아 `policy.remember_session_allow()`를 호출한다(메모리 전용).

### 결정 사항
- **D3-1. 도구를 3등급으로 명시하고 카드 버튼을 [취소] / [이번만 실행] / [이 대화에서 자동 허용]으로 정리한다.**
  - **자동 허용(등급 A, 카드 없음)**: 읽기 도구(`fs_read`, `fs_list`, `fs_search`, 웹 읽기, `browser_read/open/screenshot/close`, 한글 읽기 등) — 현재와 동일.
  - **세션 자동 허용 가능(등급 B, 굵직한 범주 단위)**: [이 대화에서 자동 허용]을 누르면 명령어 글자 한두 개가 달라져도 다시 묻지 않도록 **범주 전체**를 기억한다.
    - **허용 폴더 내 파일 수정 전부** — `fs_write`, `fs_mkdir`, 허용 폴더 안 `fs_move` 등 파일 수정 계열 전체. 설정의 허용 폴더 밖 경로·보호 파일은 범위 밖.
    - **읽기 전용 셸 전부** — `policy`의 읽기 전용 판정을 통과하는 모든 명령(고정 허용목록 기반, 예: `dir`, `ls`, `git status`, `Get-ChildItem`). 명령 접두어가 달라져도 모두 자동 허용. 파이프·리다이렉트·쓰기·삭제·미지의 명령은 범위 밖.
    - `http_request` 쓰기 메서드 — 같은 호스트+메서드
    - `browser_click`/`browser_type`(비위험·민감 아님) — 같은 사이트(호스트)
  - **항상 1회 승인(등급 C, 자동 허용 버튼 없음)**: `fs_delete`, 보호 파일(`SOUL.md`, DB, 스킬 `.md` 등) 관련 쓰기, 위험·비읽기 `shell_exec`(읽기 전용 판정 실패한 모든 명령)·파이프/리다이렉트 명령, `browser` 위험 키워드(결제·제출·삭제 등)·`submit=true`, `hwpx_*` 쓰기, MCP 쓰기 도구, 미확인 브라우저 대상.
  - **항상 거부/보호**: `browser_type` 민감 입력칸, 금지 규칙(`approvals.deny`), 읽기 전용 모드의 쓰기·셸·브라우저 조작.
- **D3-2. [이 대화에서 자동 허용]은 명시적 버튼 클릭으로만 적용한다.** 체크박스는 제거하고 버튼 아래에 적용 범위를 문구로 표시한다(“허용 폴더 안 파일 수정 전체”, “읽기 전용 명령 전체”, “example.com 사이트 조작”). 서버는 `allow_for_session=true`를 받아도 `policy.session_scope()`가 없거나 보호 대상이면 무시한다(클라이언트 조작 방어). 세션 범위 키도 글자 단위가 아닌 **범주 키**(`fs_edit:allowed_roots`, `shell:read_only_all`, `http:<host>:<method>`, `browser:site:<host>`)로 저장한다.
- **D3-3. “앞으로 항상 허용”(영구 허용)은 개발자 모드의 보조 옵션으로 격하한다.** 일반 사용자 카드에서는 [이번만] / [이 대화에서 자동 허용]만 보이게 해 결정을 단순화한다. 기존 `command_allowlist` 기능·설정 화면은 유지한다.
- **D3-4. 세션 자동 허용은 프로세스 메모리 유지 + 화면에서 해제 가능하게 한다.**
  - 현재처럼 앱을 재시작하면 초기화된다(영구 저장 아님).
  - 작업 중 현재 대화에 적용된 세션 허용이 있으면 입력창 위 또는 상단에 작은 칩 `이 대화 자동 허용 N개 · 모두 해제`를 보여 주고, `DELETE /api/sessions/{session_id}/session-allows`로 즉시 해제할 수 있게 한다(`policy.clear_session_allow(session_id)` 호출).
- **D3-5. 위험 조작은 기존 안전장치를 그대로 유지한다.** `fs_delete`과 위험 셸은 `reading`·세션 허용·자율 모드와 무관하게 항상 카드/금지 규칙을 거친다. 승인 없는 자동 허용은 등급 B의 범위 일치 시에만 일어난다.
- **D3-6. 카드 문구·키보드 동작.** 기본 포커스는 안전하게 [취소] 유지, Enter는 명시적으로 포커스된 버튼만 실행, Esc는 취소. 자동 허용 버튼을 누르면 “이 대화에서 자동 허용했어요 — 허용 폴더 파일 수정 전체”처럼 짧은 노트만 남긴다.
- **D3-7. 승인 결과 “승인했어요” 초록 박스 도배 제거 — 도구 칩 안으로 조용히 합친다.**
  - 현재 `chat.js`는 승인 성공 때마다 `addChip("승인했어요. 실행을 이어서 진행합니다.", "ok", "check")`로 별도 초록 박스를 쌓는다. 이를 없애고, 해당 도구 호출의 **도구 칩(step/tool chip) 안에 작은 인라인 배지** `승인됨 · 이번만` 또는 `승인됨 · 이 대화 자동 허용`으로 합친다.
  - 승인 직후 도구 칩이 아직 없으면 승인 이벤트(`tool_call_id`/도구명)를 기억해 두었다가 이어지는 `step` 칩에 배지를 붙인다. 이력 재생(replay)에서도 `approval`+`step` 이벤트를 매칭해 같은 위치에 배지를 복원한다.
  - 거부·만료·전송 실패만 기존처럼 눈에 띄는 오류 노트/칩으로 표시한다. 승인 성공의 스크린리더 알림은 상태 필의 `aria-live`(또는 배지의 `aria-label`)로 대신하고, 줄을 새로 쌓지 않는다.
  - 도구 칩 배지에는 마우스 오버/탭 시 상세 툴팁(“파일 쓰기 승인 · 이번만” / “승인 범위: 허용 폴더 파일 수정 전체”)을 붙인다.

### 변경 파일
- `src/broccoli/core/policy.py` — 등급 헬퍼/`session_scope` 확장(허용 폴더 파일 수정 범주·읽기 전용 셸 전체 범주), 라벨 생성 헬퍼.
- `src/broccoli/core/runner.py` — 승인 payload에 `allow_for_session`·`session_scope_label`·등급 정보 전달(등급 C는 False).
- `src/broccoli/api/routes_chat.py` — 승인 처리 시 `session_scope` 검증 강화, `DELETE /api/sessions/{session_id}/session-allows` 추가, 라벨 계산 일원화.
- `src/broccoli/web/chat.js` — 카드 버튼 재구성, 세션 자동 허용 칩/해제.
- `src/broccoli/web/style.css` — 카드 액션·범위 라벨·칩 스타일.
- `tests/test_policy.py`, `tests/test_session_allow.py`, `tests/test_m5_2_browser.py`, `tests/test_m4_...` 관련 — 등급별 허용/거부 회귀 테스트.

### 검증 (필수 보안 회귀)
- 허용 폴더 안 `fs_write` 첫 카드에서 [이 대화에서 자동 허용] → 같은 허용 폴더의 다른 경로·다른 파일 이름·`fs_mkdir`도 카드 없음. 허용 폴더 밖 쓰기·보호 파일·`fs_delete`는 다시 카드.
- 읽기 전용 셸 첫 승인에서 [이 대화에서 자동 허용] → 다음에 다른 읽기 전용 명령(`dir` → `git status` → `Get-ChildItem`)을 실행해도 카드 없음. 허용목록 밖 명령·쓰기/삭제 명령·파이프/리다이렉트는 다시 카드.
- `browser_click` 일반 클릭은 사이트 단위 자동 허용, 결제·제출(`submit=true`)은 계속 카드.
- `fs_delete`, 비읽기 `shell_exec`, 금지 규칙 해당 명령, 보호 파일 쓰기, 민감 입력칸은 절대 `allow_for_session`이 붙지 않고 자동 허용되지 않는다.
- 승인 성공 시 “승인했어요” 별도 초록 칩이 새로 생기지 않고, 해당 도구 칩 안의 `승인됨 · 이번만/이 대화 자동 허용` 배지로만 표시된다(거부·만료·실패만 별도 오류 표시).
- `DELETE /api/sessions/{id}/session-allows` 후 같은 동작이 다시 카드를 띄운다.
- 기존 `test_m5_2_browser.py`의 승인 카드·세션 허용 테스트가 새 UI 버튼과 호환되도록 갱신.

---

## 4. 작업 중 살아 있는 로딩 모션 & 경과 표시

### 현재 상태
- `chat.js::showTyping()`은 “콜리가 생각하고 있어요…” 스피너 한 줄만 보여 주고, `step`/`approval`/`question`/`message` 이벤트가 오면 숨긴다.
- 도구 실행 중에는 완료 후 `step` 이벤트만 오므로 “지금 도구를 실행 중인지”를 알 수 없고, 경과 시간도 표시되지 않는다.
- 상단에는 자율 목표 상태 줄(`goal-status`)만 있다.

### 결정 사항
- **D4-1. 상단 고정 라이브 상태 필과 말풍선 타이핑 표시를 함께 둔다.**
  - 상단(`topbar-right` 또는 제목 옆)에 `#run-live-status` 필: 은은한 펄스 점 + “생각 중… 3초” / “도구 실행 중 · 파일 읽기… 4초” / “승인을 기다리는 중…” / “답변 작성 중…” / “입력을 기다리는 중…”. `aria-live="polite"`, `role="status"`.
  - 말풍선 영역의 `#run-typing`은 점 3개가 물결치는 모션 + 단계 라벨 + 경과 초로 교체한다. 상단 필과 같은 상태 머신을 공유한다.
  - 경과 시간은 현재 단계 시작 시각 기준으로 0.25초 간격 갱신(“4초”, 1분 이상은 “1분 04초”). `prefers-reduced-motion`이면 모션을 끄고 점멸/텍스트만 갱신.
- **D4-2. 도구 실행 시작 이벤트를 추가한다.** `core/runner.py`에서 도구 실행 직전 `step_start` 이벤트(`step_no`, `tool`, `summary`)를 기록하고, `_execute_call`의 완료 `step` 이벤트는 유지한다. 채팅 SSE `EVENT_TYPES`에 `step_start` 추가.
  - 상태 전이: 요청 전송/재부착 → “생각 중…”, `step_start` → “도구 실행 중…”, `step`/`token` → “생각 중…” 또는 “답변 작성 중…”, `approval` → “승인을 기다리는 중…”, `question`/`browser_takeover` → “입력을 기다리는 중…”, `done`/`error` → 상태 해제.
  - 승인 대기 중에는 카드 타이머가 이미 있으므로 상단 필은 짧게 “승인을 기다리는 중…”만 표시하고 초과 시간은 카드에 맡긴다.
  - 새로고침 후 진행 중 run에 재부착하면 첫 이벤트 전까지 “작업 진행 중…”으로 표시하고 이벤트가 오면 위 상태로 전환한다.
- **D4-3. 모션은 CSS 토큰으로 관리한다.** `tokens.css`에 상태 모션 지속시간/이징을 추가하고 `style.css`는 `var(--…)`만 사용한다. 기존 `.spinner`는 다른 곳에서 쓰므로 삭제하지 않고 재사용/확장한다.
- **D4-4. 이벤트 추가는 하위 호환.** `step_start`는 기존 `EVENT_TYPES`/이벤트 재생 로직이 무시해도 문제없게 추가하며, `replayToolSteps`는 완료 `step`만 재생한다(새 이벤트는 라이브 상태 전용).

### 변경 파일
- `src/broccoli/core/runner.py` — 도구 실행 직전 `step_start` 이벤트(승인 후 실행·병렬 도구 배치 포함).
- `src/broccoli/web/chat.js` — 라이브 상태 머신·타이머·`step_start` 처리·상단 필/타이핑 갱신.
- `src/broccoli/web/index.html` — 상단 라이브 상태 노드(또는 JS 동적 생성).
- `src/broccoli/web/style.css`, `src/broccoli/web/tokens.css` — 펄스/점 모션·상태 필·경과 타이머 스타일.
- `tests/` — `step_start` 이벤트 순서 테스트, 정적 UI 가드(`run-live-status`, `step_start`, `prefers-reduced-motion`).

### 검증
- 느린 도구(웹 요청/파일 검색) 실행 중 상단 필과 말풍선이 “도구 실행 중 · 4초”처럼 초가 올라가고, 승인 카드/질문 카드에서 상태가 바뀌는지 확인.
- 답변 스트리밍 중 “답변 작성 중…”, 완료 뒤 즉시 상태 필과 타이머가 사라지는지 확인.
- `prefers-reduced-motion: reduce`에서 애니메이션 없이 상태/시간만 갱신되는지 확인.

---

## 5. 작업 중 추가 입력 대기열(Queue)

### 현재 상태
- `chat.js::updateComposer()`가 `run.busy`일 때 전송 버튼을 비활성화하고, `onSubmit()`도 `if (run.busy) return;`으로 전송을 막는다.
- 한 대화에서 실행은 `run` 객체 하나(`run.id`, `run.busy`, `run.es`)로만 추적한다.
- `POST /api/sessions/{session_id}/messages`는 호출 즉시 run을 만들고 `runner.start_run_thread()`로 실행한다.

### 결정 사항
- **D5-1. 대기열은 세션별 프론트엔드 메모리 큐로 구현한다(스키마/DB 변경 없음).**
  - 구조: `queues = { sessionId: [ { id, content, attachments: [...], attachment_ids: [...], reasoning, goal_mode, optimistic, created_at } ] }`.
  - 앱을 새로고침/종료하면 대기열은 사라진다(대화 기록·첨부파일은 서버에 그대로 남음). 서버 스키마 변경 없이 기존 `POST /messages` 경로를 그대로 재사용해 실행 중복·동시성 문제를 만들지 않는다.
  - 대화 전환 시 각 대화의 큐가 따로 보존되며, 현재 보고 있는 대화의 큐가 있으면 입력창 위에 바가 뜬다.
- **D5-2. 실행 중 전송은 “대기열 추가”로 동작한다.**
  - 입력창은 계속 활성화하고, 실행 중에는 전송 버튼 라벨/툴팁이 “대기열에 추가”로 바뀐다. Enter는 실행 중이면 큐에 추가(Shift+Enter 줄바꿈 유지).
  - 큐에 넣은 메시지는 즉시 말풍선으로 채팅에 넣지 않고, 입력창을 비운 뒤 **입력창 바로 위 접힘 바**에만 표시한다. 첨부 칩도 함께 비우고 큐 항목에 첨부 메타·업로드 ID를 보관한다(업로드 완료된 첨부만 큐잉 허용; 업로드 중이면 기존처럼 안내).
  - 첨부 ID는 서버에서 메시지에 바인딩되기 전까지 대기 상태이며 TTL(현재 1일) 내 유효하다. 큐에서 취소해도 업로드된 첨부는 서버 TTL 정리 대상으로 남는다(별도 삭제 API 호출은 하지 않음 — 단순성 우선).
- **D5-3. 대기열 바 UI.**
  - 접힌 상태: `대기 중인 작업 N건 ▾` 버튼(0건이면 숨김). 클릭하면 펼쳐져 각 항목의 한 줄 미리보기(60자 클립)·첨부 개수·[취소] 버튼, 하단에 [모두 취소].
  - [취소]는 해당 항목을 큐에서 제거하고, 현재 실행 중인 작업은 건드리지 않는다.
  - 키보드 접근 가능(버튼, `aria-expanded`), 펼침 상태에서 새 항목이 추가되면 목록 갱신.
- **D5-4. 자동 이어서 실행(디스패치).**
  - 현재 실행이 `completed` 또는 `canceled`로 끝나면(`finishRun`) 같은 대화의 큐에서 첫 항목을 꺼내 즉시 실행한다. UI는 그 항목을 말풍선으로 추가하고 `setBusy(true)` → `POST /messages` → SSE 연결을 새 run에 붙인다.
  - 현재 실행이 `failed`로 끝나면 자동 실행하지 않고 큐를 유지하며 바에 “이전 작업이 실패했어요 — [다음 작업 실행]” 버튼을 표시한다(연속 실패 방지).
  - 승인 대기(`waiting_approval`)·질문 대기(`waiting_input`)는 “끝난 것”이 아니므로 큐를 꺼내지 않는다. 현재 작업을 승인/답변해 끝까지 진행한 뒤 다음 항목이 실행된다.
  - 사용자가 [중지]로 현재 작업을 취소하면 `canceled`이므로 다음 대기 항목이 이어서 실행된다. 중지 직후까지 멈추고 싶으면 대기열 바에서 항목을 취소하면 된다.
  - 대화를 떠났다가 돌아왔을 때: 해당 대화의 마지막 run이 이미 끝났고 큐가 남아 있으면 자동 디스패치한다(단, 화면을 다시 열었을 때만; 다른 대화에서 몰래 실행하지 않음).
- **D5-5. 전송 실패 처리.** 큐에서 꺼낸 항목의 `POST /messages`가 실패하면(네트워크/검증 오류) 오류 노트를 표시하고, 입력창이 비어 있으면 해당 텍스트를 입력창으로 되돌린다. 큐는 다음 항목으로 넘어가지 않고 멈춘다.
- **D5-6. 자율 목표·추론 강도 옵션도 항목별로 보관한다.** 큐에 넣을 때의 `reasoning`·`goal_mode`를 그 항목에 저장하고 실제 전송 시 그 값으로 보낸다. 큐잉 후 입력창의 옵션을 바꿔도 이미 큐에 들어간 항목은 바뀌지 않는다.

### 변경 파일
- `src/broccoli/web/chat.js` — 세션별 큐 상태, 제출/디스패치/취소/실패 복구, `finishRun` 연동, `updateComposer`에서 전송 버튼 활성 조건 변경.
- `src/broccoli/web/index.html` — 대기열 바 컨테이너(입력창 바로 위).
- `src/broccoli/web/style.css` — 접힘/펼침 바·목록·항목·취소 버튼 스타일.
- `src/broccoli/api/routes_chat.py` — **원칙적으로 변경 없음**(기존 `/messages` 재사용). 필요 시 메시지 POST의 첨부 검증 오류 문구만 확인.
- `tests/` — 정적 UI 계약 테스트(`대기 중인 작업`, `queue`, `data-queue` 등) + 가능하면 JS 로직을 분리해 Node 기반 단위 테스트가 가능한지 검토(불가하면 수동 체크리스트).

### 검증 (수동 시나리오 포함)
1. 느린 작업 실행 중 메시지 2건 전송 → 입력창 비움, 말풍선은 아직 안 뜨고 바에 “대기 중인 작업 2건” 표시.
2. 바를 펼쳐 내용 확인·1건 취소 → 현재 작업은 계속 진행, 남은 1건만 유지.
3. 현재 작업 완료 → 남은 1건이 자동으로 말풍선+실행 시작, 완료 후 바가 사라짐.
4. 승인 카드 대기 중 큐에 추가 → 승인 전에는 다음 작업이 시작되지 않고, 승인 후 현재 작업 완료 시 이어서 실행.
5. 현재 작업 [중지] → 큐의 다음 항목 자동 시작(또는 큐를 비우면 아무 일도 없음).
6. 현재 작업 실패 → 큐 유지 + [다음 작업 실행] 버튼 표시.
7. 대화 A에서 큐에 넣고 대화 B로 이동 → B에는 A의 큐 바가 보이지 않고, A로 돌아오면 유지.

---

## 공통 구현 원칙

- Godot/Python? 해당 없음 — 이 프로젝트는 Python(FastAPI)+바닐라 JS 웹 UI다. 기존 패턴을 따른다.
- **스키마 변경 없음**: 5개 항목 모두 DB 마이그레이션 없이 구현 가능(업데이트 기본값은 코드 상수, 승인은 기존 메모리 세션 허용, 로딩은 이벤트 추가, 대기열은 프론트 메모리).
- **하위 호환**: 기존 API 키·이벤트 타입·설정 키 삭제/이름 변경 없음. 새 이벤트(`step_start`)와 새 응답 키(`releases_url`, 라벨)만 추가.
- **안전 불변식**:
  - 파일 삭제(`fs_delete`), 보호 파일 쓰기, 위험/비읽기 셸 명령, 민감 입력칸, 금지 규칙은 어떤 변경으로도 자동 허용되지 않는다.
  - `browser_open`/`browser_close`의 전용 프로필 프로세스 정리 로직은 이번 UX 변경에서 건드리지 않는다.
- **테마/모션 접근성**: `prefers-reduced-motion` 존중, 상태 표시는 `aria-live`로 읽힘.
- **문서/테스트**: 각 단계마다 해당 테스트 갱신 + 전체 `pytest` 통과 후 다음 단계로 넘어간다.

## 최종 검증 및 배포

1. 전체 테스트 스위트 통과(신규 테스트 포함).
2. 실제 Windows 창 모드에서 수동 체크리스트(타이틀바 테마·창 버튼·작업표시줄 이름).
3. 실제 느린 작업으로 로딩 상태·대기열 시나리오 확인.
4. `scripts/build.ps1 -Installer`로 `Broccoli.exe`·`Broccoli-Setup-0.1.0.exe` 재빌드 후, 빌드된 EXE 스모크 테스트(임시 데이터 폴더 기동 → `/api/health`·설정/업데이트 API 확인).
5. 변경 파일과 빌드 산출물 크기·시각 보고.

## 승인 요청 시 확인하고 싶은 결정 2가지

아래는 권장안대로 진행하되, 다르게 원하시면 알려 주세요.
1. **대기열 저장 범위**: 프론트 메모리(새로고침 시 사라짐, DB 변경 없음 — 권장) vs DB/세션 영속 큐(앱 재시작 후에도 유지, 마이그레이션 필요).
2. **타이틀바 숨김 방식**: 네이티브 캡션 유지 + 아이콘/제목 숨김(권장, 실패 시 프레임리스 커스텀 버튼 폴백) vs 처음부터 프레임리스 + HTML 창 버튼.

> 세션 자동 허용은 승인 방향에 따라 **읽기 전용 셸 전체 / 허용 폴더 내 파일 수정 전체**로 확대하는 것으로 확정했고, 승인 성공 표시는 도구 칩 안 배지로 합치는 것으로 확정했다.
