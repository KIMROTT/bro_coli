---
name: dogfood
description: 웹 앱을 탐색적으로 QA해 버그·증거·보고서를 만든다.
triggers: ["dogfood", "qa", "testing", "browser", "web", "웹앱 QA", "버그 리포트"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- `browser_exec` 도구(이 앱에서는 생략) — 없으면 `fetch_url`·`web_search`로 읽을 수 있는 범위만 점검
- 이슈 분류표 `skills/dogfood/references/issue-taxonomy.md` · 보고서 서식 `skills/dogfood/templates/dogfood-report-template.md`
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Dogfood: 체계적 웹 애플리케이션 QA

## 개요

이 스킬은 `browser_exec`(이 앱에서는 생략)로 웹 앱을 체계적으로 탐색 QA하는 절차를 안내한다. 앱을 돌아다니고 요소와 상호작용하며 문제 증거를 수집하고 구조화된 버그 보고서를 작성한다. 이 앱에는 `browser_exec`가 없으므로 `fetch_url`·`web_search`로 읽을 수 있는 범위만 점검하고, 동작·시각 검증을 하지 못한 부분은 테스트 노트에 적는다.

## 사전 요구사항

- `browser` 도구셋이 활성화되어 있어야 한다(`browser_exec`, 이 앱에서는 생략). `browser_exec`는 미리 가져온 헬퍼(`new_tab`, `goto_url`, `wait_for_load`, `page_info`, `js`, `fill_input`, `click_at_xy`, `capture_screenshot`, `cdp`)가 있는 Python을 실행한다. 브라우저 상태는 호출 간 유지되지만 Python 변수는 유지되지 않는다.
- 사용자가 준 대상 URL과 테스트 범위

## 입력

사용자가 제공한다:
1. **대상 URL** — 테스트 진입점
2. **범위** — 집중할 영역/기능(전체 테스트는 "full site")
3. **출력 폴더**(선택) — 스크린샷과 보고서 저장 위치(기본값: `./dogfood-output`)

## 워크플로

5단계 체계적 워크플로를 따른다.

### 1단계: 계획

1. 출력 폴더 구조를 만든다:
   ```
   {output_dir}/
   ├── screenshots/       # Evidence screenshots
   └── report.md          # Final report (generated in Phase 5)
   ```
2. 사용자 입력으로 테스트 범위를 정한다.
3. 테스트할 페이지와 기능을 계획해 대략적인 사이트맵을 만든다:
   - 랜딩/홈 페이지
   - 내비게이션 링크(헤더, 푸터, 사이드바)
   - 핵심 사용자 흐름(가입, 로그인, 검색, 결제 등)
   - 폼과 상호작용 요소
   - 엣지 케이스(빈 상태, 오류 페이지, 404)

### 2단계: 탐색

각 단계의 동작을 하나의 `browser_exec` 호출로 묶는다. 계획의 각 페이지/기능마다:

1. **콘솔 훅을 설치한 채로 이동한다.** 페이지 로드 중 오류까지 잡도록 이동 전에 탭에 훅을 등록한다:
   ```python
   # Open page with console-error capture
   HOOK = """window.__qa_errors = [];
   const _e = console.error;
   console.error = (...a) => { window.__qa_errors.push(a.map(String).join(' ')); _e(...a); };
   addEventListener('error', e => window.__qa_errors.push('uncaught: ' + e.message));
   addEventListener('unhandledrejection', e => window.__qa_errors.push('rejection: ' + String(e.reason)));"""
   new_tab('about:blank')  # first call only: the hook binds to the current tab
   cdp('Page.addScriptToEvaluateOnNewDocument', source=HOOK)
   goto_url("https://example.com/page")
   wait_for_load()
   print(page_info())
   print(js('window.__qa_errors || []'))
   ```
   이후 이동하는 호출의 시작에서도 훅을 다시 등록한다. 조용한 JS 오류는 가치 높은 발견이다.

2. **페이지 구조를 읽는다** — 보이는 상호작용 요소와 뷰포트 중심 좌표를 나열한다(역할/이름이 필요하면 `cdp('Accessibility.getFullAXTree')`를 쓰고 Python에서 필터링):
   ```python
   # List interactive elements
   print(js("""(() => [...document.querySelectorAll('a,button,input,select,textarea,[role=button]')]
     .filter(e => e.offsetParent).slice(0, 80).map((e, i) => { const r = e.getBoundingClientRect();
       return {i, tag: e.tagName, text: (e.innerText || e.value || e.getAttribute('aria-label') || '').trim().slice(0, 60),
               id: e.id, name: e.name, x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2)}; }))()"""))
   ```

3. **페이지를 시각적으로 평가한다:** `capture_screenshot()`을 호출해 첨부 이미지를 레이아웃 문제, 깨진 요소, 접근성 문제 관점에서 본다. 모델이 이미지를 못 보면 인쇄된 경로를 `vision_analyze`(이 앱에서는 생략)에 넘긴다.

4. **상호작용 요소를 체계적으로 테스트한다:**
   - 버튼·링크 클릭: `js("document.querySelector('#submit').click()")` 또는 2번의 중심 좌표로 `click_at_xy(x, y)`
   - 폼 입력: `fill_input('input[name=email]', 'test input')`
   - 키보드 내비게이션: `cdp('Input.dispatchKeyEvent', type='keyDown', key='Tab', code='Tab', windowsVirtualKeyCode=9)` 뒤 대응 `keyUp`, 그리고 `js('document.activeElement.outerHTML.slice(0, 200)')`로 포커스 위치 확인. `key='Enter'`, `code='Enter'`, `windowsVirtualKeyCode=13`도 같은 패턴
   - 콘텐츠 스크롤: `js('window.scrollBy(0, 800)')`
   - 뒤로 가기: `js('history.back()')` 후 `wait_for_load()`
   - 잘못된 입력으로 폼 검증 테스트
   - 빈 제출 테스트

5. **각 상호작용 후** 같은 호출에서 확인한다:
   - 콘솔 오류: `print(js('window.__qa_errors || []'))`
   - 시각 변화: `capture_screenshot()` 후 이전 것과 비교
   - 기대 vs 실제 동작(`page_info()` 또는 관련 요소를 읽는 `js()`)

### 3단계: 증거 수집

발견한 모든 이슈마다:

1. **스크린샷**: 문제를 보여 주는 `capture_screenshot()`은 저장 경로를 인쇄한다. `{output_dir}/screenshots/`에 설명적인 이름(예: `issue-03-broken-login.png`)으로 복사한다 — 보고서에서 참조한다.
2. **세부 기록**: 발생 URL, 재현 단계, 기대 동작, 실제 동작, 콘솔 오류(있으면), 스크린샷 경로.
3. **분류**: `skills/dogfood/references/issue-taxonomy.md`의 분류표로 심각도(Critical / High / Medium / Low)와 카테고리(Functional / Visual / Accessibility / Console / UX / Content)를 정한다.

### 4단계: 분류

1. 수집한 이슈를 모두 검토한다.
2. 중복 제거 — 같은 버그가 다른 위치에서 나타난 것은 합친다.
3. 각 이슈에 최종 심각도와 카테고리를 부여한다.
4. 심각도 순으로 정렬한다(Critical → High → Medium → Low).
5. 요약을 위해 심각도·카테고리별 개수를 센다.

### 5단계: 보고서

`skills/dogfood/templates/dogfood-report-template.md` 서식으로 최종 보고서를 만든다.

보고서에 포함할 내용:
1. **요약** — 전체 이슈 수, 심각도별 분포, 테스트 범위
2. **이슈별 섹션** — 번호와 제목, 심각도·카테고리 배지, 관찰 URL, 설명, 재현 단계, 기대 vs 실제 동작, 스크린샷 참조(인라인 이미지는 `MEDIA:<screenshot_path>` 사용), 관련 시 콘솔 오류
3. **전체 이슈 요약 표**
4. **테스트 노트** — 테스트한 것, 하지 못한 것, 차단 요인

보고서를 `{output_dir}/report.md`에 저장한다.

## 도구 참조

모든 브라우저 동작은 `browser_exec` 호출(이 앱에서는 생략)이며, 위에서 쓴 헬퍼와 관용구는 다음과 같다.

| 동작 | `browser_exec` 관용구 |
|------|---------|
| URL 이동 | 처음 한 번 `new_tab(url)`(훅 등록 전에는 `new_tab('about:blank')`), 이후 `goto_url(url)`; 그리고 `wait_for_load()` |
| 페이지 상태 | `page_info()` |
| DOM / 접근성 트리 | `js(...)` 추출 또는 `cdp('Accessibility.getFullAXTree')`를 Python에서 필터링 |
| 클릭 | `js("document.querySelector(sel).click()")` 또는 `click_at_xy(x, y)` |
| 입력란 타이핑 | `fill_input(selector, text)` |
| 스크롤 | `js('window.scrollBy(0, 800)')` |
| 뒤로 가기 | `js('history.back()')` |
| 키 입력 | `cdp('Input.dispatchKeyEvent', type='keyDown', key=..., code=..., windowsVirtualKeyCode=...)` + `keyUp` |
| 스크린샷 | `capture_screenshot()`(결과에 이미지 첨부; 텍스트 전용 모델은 경로로 `vision_analyze`) |
| JS 콘솔 오류 | `cdp('Page.addScriptToEvaluateOnNewDocument', source=HOOK)`로 훅, `js('window.__qa_errors || []')`로 읽기 |

## 팁

- **이동 후와 중요한 상호작용 후에는 항상 `window.__qa_errors`를 읽는다.** 조용한 JS 오류는 가장 가치 있는 발견이다.
- **하위 절차를 하나의 `browser_exec` 호출로 묶는다**(이동, 대기, 추출, 동작, 오류 확인) — 왕복이 줄고 훅이 유지된다.
- 요소 위치를 판단해야 하거나 DOM 추출이 모호하면 `capture_screenshot()`을 쓴다. `click_at_xy`는 요소 목록의 중심 좌표를 받는다.
- 유효한 입력과 잘못된 입력을 모두 테스트한다 — 폼 검증 버그가 흔하다.
- 긴 페이지는 스크롤한다 — 접힌 아래 콘텐츠에 렌더링 문제가 있을 수 있다.
- 다단계 흐름을 끝까지 클릭해 내비게이션을 테스트한다.
- 스크린샷에서 보이는 레이아웃 문제로 반응형 동작을 점검한다.
- 엣지 케이스를 잊지 않는다: 빈 상태, 매우 긴 텍스트, 특수 문자, 빠른 연속 클릭.
- 사용자에게 스크린샷을 보고할 때는 `MEDIA:<screenshot_path>`를 넣어 증거를 인라인으로 보여 준다.
- 원문이 길어 핵심 절차만 담았다.
