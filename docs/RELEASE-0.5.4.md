# 브로, 콜리 v0.5.4

## 1. browser_open 재발 근본 수정 — Edge 가 즉시 exit 0 으로 끝나던 원인
- **증상**: 브라우저 전용 프로필(`browser\profile`)에 `SingletonLock` 조차 없고 `msedge.exe` 프로세스도 0개인데, 실행하면 프로필의 `Default`·`Crashpad` 만 갱신되고 `브라우저가 기존 인스턴스로 넘겨져(종료 코드 0) CDP 연결에 실패했어요` 가 반복됐습니다. 잔존 잠금 파일 정리·임시 프로필 재시도·Chrome 폴백은 이 경우를 덮지 못하는 **다른 원인**이었습니다.
- **원인(실측)**: 앱 프로세스가 부모로부터 **`__COMPAT_LAYER=DetectorsAppHealth`** 환경변수를 상속하고 있었고, 그대로 `msedge.exe` 에 전파되면 Windows 호환성 계층이 Edge 에도 적용되어 **0.2초 만에 exit 0** 으로 끝나 CDP 포트(`--remote-debugging-port`)를 열지 못했습니다.
  - 브로콜리가 쓰는 정확한 인자(`--user-data-dir=… --remote-debugging-port=… --headless=new`)를 터미널에서 그대로 실행하면 0.27초에 CDP 준비 완료(정상) — 같은 인자라도 실행 중 앱의 환경(PEB 환경 블록)을 그대로 물려주면 exit 0 재현.
  - 환경 변수를 하나씩 제거해 단일 원인 `__COMPAT_LAYER` 확정. PyInstaller `--windowed` 동결 프로브에서도 동일.
- **수정**
  1. 앱 시작(`main()` 첫 줄)에서 상속된 `__COMPAT_LAYER` 의 `DetectorsAppHealth` 토큰만 제거(다른 호환성 계층 토큰은 보존).
  2. 브라우저 자식에게 넘기는 환경을 복사해 `__COMPAT_LAYER`·`CHROME_CRASHPAD_PIPE_NAME`·`CHROME_HEADLESS`·`CHROME_DESKTOP`·`CHROME_RESTART` 를 대소문자 무시로 삭제한 뒤 실행.
  3. 기존 자가 복구 유지: 실행 전 잔존 잠금 파일(`SingletonLock`·`SingletonSocket`·`SingletonCookie`·`lockfile`)과 해당 프로필 전용 잔존 프로세스 정리 → exit 0 핸드오프면 새 임시 프로필(`profile-fresh-*`)로 **Edge 1회 재시도** → 그래도 복구 불가일 때만 **Chrome 자동 폴백**.
- **검증(이 PC 실측)**
  - live 앱과 같은 오염 환경(`__COMPAT_LAYER=DetectorsAppHealth`)에서 **Edge(msedge.exe)** 로 `https://www.youtube.com/` 열기: **0.68초에 CDP 준비**(port 53200, `--headless=new`, 전용 프로필) · 제목 `YouTube`(navigate 2.49초) · PNG 스크린샷 캡처 20,272B 성공(육안 확인: YouTube 홈페이지).
  - **동결 EXE 검증** — `dist/Broccoli/Broccoli.exe`(0.5.4)를 같은 오염 환경(`__COMPAT_LAYER=DetectorsAppHealth` 상속)에서 `--no-window` 로 띄워: `/api/health` → `0.5.4`(0.6초) · EXE 프로세스 환경에 `__COMPAT_LAYER` 없음 확인 · 채팅에서 `browser_open(https://www.youtube.com/)` → `browser_screenshot` 모두 ok(총 5.2초, 실행 중 프로필 `msedge.exe` 18개) · 캡처 PNG 20,149B 육안 확인: YouTube 홈 정상 렌더링.

## 2. 기본 브라우저 선택 — 설정 › 브라우저
- **기본 브라우저 (Edge / Chrome)** 세그먼트 컨트롤 추가. 기본값은 **Edge**(`browser.default_browser`, `/api/settings` 검증 — edge·chrome 외 값은 422). 설치된 브라우저 표시.
- 채팅에서 브라우저를 따로 말하지 않으면(`브라우저로 열어줘`) 설정에서 고른 기본 브라우저로 실행하고, 그 브라우저가 **미설치이거나 복구 불가로 실패할 때만** 나머지 브라우저로 자동 폴백합니다.
- 설정 키가 1개 늘어 **127개**(일반 14 · 개발자 전용 113)가 됐습니다.

## 3. 대화 내보내기 [다른 이름으로 저장] · [폴더 찾기] 대화상자
- 우상단 **대화 내보내기** 버튼을 누르면 임의 경로에 바로 저장하지 않고 윈도우 기본 **[다른 이름으로 저장]** 창(pywebview `SAVE_DIALOG`)을 띄웁니다. 기본 파일명 `<대화 제목>.md`, 형식 `Markdown (*.md)`·`모든 파일 (*.*)`, 확장자가 없으면 `.md` 를 붙여 저장하고, 취소하면 아무것도 저장하지 않습니다. 저장 결과는 토스트로 알려 줍니다.
  - 대화상자는 js_api(HTTP 스레드)에서 호출되므로 WinForms UI 스레드로 넘겨 실행하고, 브라우저 실행(개발 서버)처럼 대화상자를 쓸 수 없는 환경에서는 기존 다운로드 방식으로 자연스럽게 넘어갑니다.
- **내 자료** 폴더 추가·**허용 폴더** 등 경로를 넣는 곳에 **[폴더 찾기]** 버튼(pywebview `FOLDER_DIALOG`)을 붙였습니다(직접 입력도 그대로 가능).

## 4. 「내 자료」 정리 & 가벼운 청소 최적화
- **의미 검색(임베딩) 고급 옵션을 설정 › 개발자 모드로 이동** — 내 자료 화면은 폴더 목록·색인 상태·검색 미리보기만 남겨 단순해졌습니다. 임베딩 켜기/끄기·모델은 개발자 모드의 「내 자료」 그룹에서 설정합니다(값·동작은 그대로).
- **시작 시 백그라운드 청소** — 앱이 시작되면 별도 스레드에서 **7일 이상 지난** 임시 파일(`temp/`·`cache/`·`.trash/`·`profile-fresh-*` 임시 프로필)과 오래된 로그(`*.log.*`)를 가볍게 정리해 장기 사용 시 용량이 불어나지 않습니다. 실패해도 앱 시작을 막지 않습니다.

## 5. 구버전 자동 진단 스킬 정리
- browser_open 실패 때마다 AI 가 셸 승인 카드를 띄우며 프로세스·잠금 파일을 뒤지게 만들던 자동 스킬 `browser_open-실패-원인-진단` 을 퇴역 처리합니다(자동 생성 스킬만 대상, `.trash/` 로 이동해 복구 가능 · 사용자가 직접 만든 스킬은 보존). 앱 시작 시 자동으로 정리되며, HARD_RULES·스킬 생성 규칙에도 브라우저 실패를 셸로 진단하지 말라는 지침을 넣었습니다.

## 검증
- 테스트 **752개 통과 · 1개 스킵** (`uv run pytest -q`) — v0.5.4 가드: 내보내기 .md 포맷·저장 브리지·파일명 정리, 폴더 선택, 7일 정리, 스킬 퇴역·HARD_RULES, `browser_child_env`·`__COMPAT_LAYER` 제거·기본 브라우저 설정·폴백 순서.
- **실제 설치 파일 덮어쓰기·데이터 보존 실측(`BROCCOLI_TEST_SETUP_EXE=dist\Broccoli-Setup-0.5.4.exe`) 통과.**
- **산출물**: `dist/Broccoli-Setup-0.5.4.exe` 52,238,831B(49.8 MB) · SHA-256 `cda9efa0cc5e2b4e69f7726d506be944ce47f22c1092a590ee887632ea7af531` · `dist/Broccoli-portable-0.5.4.zip` 70,694,652B(67.4 MB, SHA-256 `2c2f63b81a43b9d20483f78f5bc293fbe2c7003d4816fcbaf0e71ef95ed88a9f`) · `dist/Broccoli/Broccoli.exe` 13,882,963B.
