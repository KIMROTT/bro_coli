# 브로콜리 v0.7.3 릴리스 노트 (핫픽스)

v0.7.2를 실사용하며 찾은 Gmail 보내기 버튼 오인, 영수증 출처 혼동, 지출결의서·품의서 누락, UI 문구를 고친 버전입니다.

## 1. Gmail 보내기 단계에서 hovercard iframe을 현재 페이지로 오인하던 문제

- **원인**: Gmail이 `contacts.google.com/widget/hovercard/v2?...` 같은 보조 iframe(hovercard)을 불러올 때 발생하는 `Page.frameNavigated` 이벤트를 현재 탭 이동으로 처리해, 현재 페이지 주소(`last_url`)가 hovercard 주소로 바뀌었습니다. 이 주소가 직접 조작 카드의 `사이트:` 줄에도 표시되어 보내기 버튼을 찾지 못했습니다.
- **수정**
  - 최상위 프레임(top frame) id를 기억하고, `parentId`가 있는 서브프레임 이동은 현재 탭 주소(`last_url`)를 덮어쓰지 않습니다. 정책 검사는 서브프레임에도 그대로 적용합니다.
  - 페이지 읽기·요소 탐색·클릭은 계속 최상위 프레임(mail.google.com)의 DOM만 대상으로 합니다.
  - Gmail 보내기 버튼(`role=button`, aria-label·글자 `보내기`/`Send`, `div[data-tooltip*="보내기"]`)은 일반 클릭 요소보다 먼저 요소 목록에 담아 DOM 뒤쪽·80개 상한에 밀리지 않게 했습니다.
- **실측**: 실제 Gmail 로그인 프로필 사본으로 편지쓰기 → 받는사람 칩 확정 → 제목 → 본문 입력 후, 모든 도구 결과의 주소가 `https://mail.google.com/...`였고 `contacts.google.com/widget/hovercard` 출현 0회, 직접 조작 카드(`browser_takeover`) 0회였습니다. 마지막 요소 목록에서 `보내기` 버튼(`role=button`, `div.T-I J-J5-Ji aoO ...`)을 찾았으며 실제 발송은 하지 않았습니다. 테스트 프로필 사본과 데이터는 검증 뒤 삭제했습니다.

## 2. 지정한 영수증 대신 폴더의 예전 테스트 파일을 읽던 문제

- **원인**: 사용자가 `C:\Users\...\Downloads\D영수증샘플.jpg` 경로를 직접 지정했지만 `fs_read`가 이미지 바이너리를 글자처럼 읽어 쓸 수 없는 값이 나왔고, 이어서 Downloads 폴더를 훑어 예전 테스트 파일 `expense_data.json`(GS25, 2021-10-31, 7,080원)을 읽어 지출결의서 1개만 만들었습니다.
- **수정**
  - `fs_read`가 이미지 파일을 읽으면 회색·대비 보정과 확대(작은 사진 영수증)를 거쳐 Windows OCR 글자를 돌려주고, `kind: "image"`, `image_path`, `ocr` 표시와 "다른 `.json`·임시 문서로 대체하지 말라"는 안내를 붙입니다. 비전 모델에는 같은 이미지도 함께 보냅니다.
  - 요청에 특정 영수증 이미지·PDF 경로가 있고 지출 관련 요청이면, `fs_list`·`fs_search` 폴더 탐색과 지정 파일 외의 `fs_read`(스킬 안내 파일 제외)를 실행 전에 막고 지정 파일만 읽으라는 안내를 돌려줍니다. 지정 영수증을 읽지 않은 채 답하려 하면 한 번 되돌려 읽게 합니다.
  - `expense-report` 스킬(v3)과 시스템 규칙에 "지정한 영수증만 읽는다", "같은 폴더의 `expense_data.json`·예전 테스트 문서를 읽지 않는다"를 추가했습니다.
- **실측(동결 EXE)**: 가짜 공급자로 `"...\Downloads\D영수증샘플.jpg"` 지정 요청을 실행했습니다. `fs_list(Downloads)`와 `fs_read(expense_data.json)`은 실행되지 않았고(도구 호출 기록 0), 지정 이미지 `fs_read` 결과에서 OCR(`2025`, `89`, `184`, 733자)과 이미지 파트 전달을 확인했습니다. 그 결과로 `지출결의서_2025-09-01.hwpx`(14,514 B)와 `품의서_2025-09-01.xlsx`(5,744 B)가 둘 다 생성됐고, 문서에 가평주유소 89,000원·서당골산재 184,000원·합계 273,000원이 들어갔으며 GS25·2021-10-31 값은 0건이었습니다. 최종 답변에 두 파일 경로가 모두 표시됐습니다.

## 3. 지출결의서와 품의서를 함께 요청했을 때 한쪽만 만들던 문제

- `hwpx_expense` 성공 결과를 확장자별로 확인해, 지출결의서와 품의서를 둘 다 요청했는데 한쪽만 있으면 빠진 문서도 같은 data로 만들라고 한 번 안내합니다.
- 최종 답변에 두 파일 경로가 모두 들어가 있는지 확인하고 빠진 경로를 덧붙입니다.
- `expense-report` 스킬에 "둘 다 요청하면 둘 다 만든다, 한쪽만 만들고 묻지 않는다, 두 경로를 모두 적는다"를 명시했습니다.

## 4. UI 문구와 README 정리

- 도구 칩에서 `skills/expense-report.md 읽기` 같은 내부 스킬 경로·영문 슬러그가 보이지 않도록 `영수증 정리 안내 읽기`처럼 쉬운 한국어로 바꿨습니다.
- README의 테스트 수를 실제 통과 수(1040 passed, 1 skipped)로 고치고, 상주 기능이 없는 트레이 아이콘 언급을 지우고, 하단 규모 줄을 내장 도구 36개·세부 설정 127개·기본 스킬 43종·테스트 1040개로 갱신했습니다.
- 앱 자산 캐시 토큰을 `20261220-v073`으로 올렸습니다.

## 검증

- **전체 pytest**: **1040 passed, 1 skipped** (총 1041개, 실패·오류 0, 2026-12-20, 네트워크 없이). 신규 `tests/test_v073_hotfix.py` 9개(서브프레임 URL 비덮어쓰기, 보내기 버튼 우선 탐지, 영수증 경로 가드, 이미지 OCR `fs_read`, 지정 영수증 통합 테스트, 도구 칩 문구, 프롬프트·스킬 규칙, README) 추가.
- **스킬 번들**: `bundle_version=8 skills=43 support_files=266 support_bytes=4364255`, `check_skills_bundle.py` `errors=0 warnings=0`.
- **빌드**: `scripts/build.ps1 -Installer` 성공.
  - `dist/Broccoli/Broccoli.exe` 18,505,858 B
  - `dist/Broccoli-portable-0.7.3.zip` 99,512,920 B (94.9 MB), SHA-256 `6e6b3bc9e795b331f23496a1ec2fdbca6df51e1fe4baf59c6b2361a81aef218c`
  - `dist/Broccoli-Setup-0.7.3.exe` **71,439,425 B (68.1 MB), SHA-256 `f91b6a046bf1cb5f445cbfdb9e70aadec76648f0d6a4e2cb98f362d252b08a26`**
  - `dist/Broccoli-Setup-0.7.3.exe.sha256` 91 B (`sha256sum -c` OK)
- **동결 EXE `/api/health`**: `version: 0.7.3`, 시드 스킬 `expense-report` version 3.
