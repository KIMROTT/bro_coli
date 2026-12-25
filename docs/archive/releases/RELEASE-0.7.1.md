# 브로콜리 v0.7.1 릴리스 노트 (핫픽스)

v0.7.0을 직접 써 보며 잡은 버그 6가지를 고친 버전입니다.
가장 큰 문제였던 **지출결의서·엑셀 품의서 생성**을 브로콜리 안에서 끝내고, 턴이 바뀔 때 앞 내용을 잊거나 같은 스킬·도구를 다시 불러오던 루프를 막았습니다.

## 1. 지출결의서(.hwpx)·엑셀 품의서(.xlsx)를 브로콜리 안에서 만든다

- **원인**: `expense-report` 스킬이 `shell_exec("python make_expense_report.py …")`로 PC의 외부 파이썬을 불렀습니다. v0.7.0 EXE에 Pillow·openpyxl·hangeul-gosu가 들어 있는데도 외부 파이썬에는 없어서 `No module named PIL / openpyxl`로 실패했습니다.
- **수정**
  - 내장 도구 `hwpx_expense` 추가(도구 35 → 36): `format="hwpx"` 또는 `"xlsx"`, `data={...}`로 같은 프로세스에서 `skills/expense-report/scripts/make_expense_report.py`·`make_expense_xlsx.py`의 `build()`를 직접 실행합니다.
    - `.hwpx`는 만든 뒤 hangeul-gosu `check_all.py --no-render` 점검 요약(`고칠 것 0`)을 함께 돌려주고, `.xlsx`는 다시 열어 합계 칸을 확인합니다. 작업 폴더에 `.check.txt` 같은 곁파일을 남기지 않고, 원본 파일은 덮어쓰지 않습니다.
    - 쓰기 도구라 승인 카드 1장, 미리보기에 상호·금액·항목·"pip 설치가 필요 없다" 안내를 보여 줍니다.
  - 스킬 문서 `expense-report.md`를 version 2로 올려 "사용자에게 pip install·파이썬 설치를 절대 요구하지 않는다"를 명시하고, 절차를 `hwpx_expense` 중심으로 바꿨습니다.
  - 동결 EXE에는 `python.exe`가 없으므로 **내장 파이썬 실행기**를 넣었습니다: `python "skills/<스킬>/…/script.py" 인자…` 꼴 명령은 같은 프로세스(runpy)에서 돌립니다. 이어서 hangeul-gosu `utf8io.run`·`broccoli_create` 점검(`check_all`)도 동결 모드에서 같은 프로세스로 돌게 했습니다.
  - 추가로 찾은 잠재 버그: 동결 앱에 들어 있던 서드파티 `python-hwpx` 패키지는 번들 gosu 엔진의 `engine/hwpx.py`와 이름이 같아, `from hwpx import Doc`이 엉뚱한 패키지로 잡히면 한글 문서 생성·검수가 깨졌습니다. 번들에서 python-hwpx를 빼고, 실행 중에는 `sys.modules`의 `hwpx`를 잠시 치워 두는 보호 장치를 넣었습니다. 스킬 폴더에 `__pycache__`가 생기지 않도록 `dont_write_bytecode`도 켰습니다.
- **실측(동결 EXE 스모크, GS25 3품목 7,080원)**
  - `hwpx_expense` hwpx → `total 7080, items 3, vendor GS25, check {"ok": true, "fix": 0, "look": 0, "summary": "고칠 것 0 · 살펴볼 것 0"}`
  - `hwpx_expense` xlsx → `total 7080, check {"ok": true, "summary": "합계 확인", "sheet": "품의서", "total": 7080}`
  - `shell_exec` 로 `check_all.py "<지출결의서>.hwpx" --no-render` → `embedded: true, exit_code: 0`, 출력 `고칠 것 0 · 살펴볼 것 0`

## 2. 턴이 바뀌어도 앞 내용을 이어받고, 같은 스킬·도구를 다시 불러오지 않는다

- **원인**: 새 턴마다 이전 턴의 도구 결과·사용자 동의를 프롬프트에서 못 봤고, 이미 불러온 도구 그룹·읽은 스킬을 다시 `tool_load`·`skill_search`·`fs_read`로 불러오는 반복이 있었습니다.
- **수정**
  - `core/carryover.py` 추가: 직전 턴의 사용자 요청·도우미 답·도구로 확인한 내용(파일·도구 결과 한 줄 발췌)·"네/ㅇㅇ" 같은 짧은 긍정 응답의 대상 작업을 동적 프롬프트(`## 직전 턴 이어받기`)에 넣습니다. 이 대화에서 이미 불러온 도구 그룹·검색한 스킬·읽은 스킬 줄·검색어도 `## 이 대화에서 이미 확인한 것`으로 붙습니다.
  - 같은 대화에서 이미 불러온 그룹을 `tool_load`로, 이미 검색한 질문을 `skill_search`로 다시 부르면 실행하지 않고 1줄 캐시 안내를 돌려줍니다. 같은 실행 안에서의 반복 차단 목록에도 `tool_load`·`skill_search`를 넣었고, 이전 턴에 불러온 그룹은 지금 턴 도구 목록에 그대로 합칩니다.
  - `fs_read`로 스킬 본문을 읽은 것도 그 스킬·`fs` 그룹을 확인한 것으로 기억합니다.
- **실측(가짜 LLM 통합 테스트)**: 1턴에서 영수증을 읽고 "지출결의서로 만들까요?"라고 물은 뒤 2턴 "네" → 첫 LLM 요청의 시스템 프롬프트에 `직전 턴 이어받기`·`GS25 7,080`·`이 대화에서 이미 확인한 것`·`짧은 긍정 응답`이 들어갔고, `tool_load(fs)` 재호출은 실행되지 않고 캐시 안내만 남았습니다.

## 3. Gmail 받는사람 입력 성공 + 페이지 읽기 반복 멈춤

- **원인**: 받는사람 입력칸(`input.agP`, `aria-label="수신자"`, 바깥 `div[name=to][aria-label=받는사람]`)이 화면 요소 수집 상한(80) 뒤로 밀리고, 같은 이름을 가진 검색 필터 버튼 2개에 걸려 `「받는사람」와 일치하는 요소가 2개예요`로 실패했습니다. 또 같은 화면에서 `browser_read`를 연속 6회 불렀습니다.
- **수정**
  - 화면 스냅샷이 입력칸(`input`·`contenteditable`·`role=combobox`·`searchbox`·`textbox`)을 먼저 모으고, 입력칸 라벨에 조상 `aria-label` 별칭(`받는사람`·`참조`·`숨은참조`·`제목`·`메일 본문`)을 12홉까지 찾아 `수신자 (받는사람)`처럼 함께 표시합니다. 같은 이름이 여러 개여도 입력칸이 하나뿐이면 그 칸을 고릅니다.
  - `browser_type`은 combobox 입력칸에서도 실제 클릭 → 글자 입력(`Input.insertText`) → `submit`이면 실제 Enter 키로 입력합니다.
  - `browser_read`는 같은 실행·같은 화면에서 두 번째부터 페이지를 다시 읽지 않고 앞 결과를 그대로 돌려주며 `repeated: true`와 "같은 화면이에요" 안내를 붙입니다. 클릭·이동처럼 화면이 바뀌거나 다음 턴이면 새로 읽습니다. 지시문에도 `browser_read` 연속 호출 금지를 넣었습니다.
- **실측(실제 로그인된 Edge, Gmail 임시보관함)**: 편지쓰기 → `browser_type {"text":"받는사람","value":"…","submit":true}` → `typed {"target":"수신자","verified":true}`, 필드 `수신자 (받는사람)`·`제목`·`메일 본문`, `임시보관함에 저장됨` 확인. 연속 `browser_read`는 2회째에 `repeated: true`로 멈췄습니다. 테스트로 만든 `(제목 없음)` 초안은 버려 임시보관함이 다시 1개(기존 초안만)로 돌아왔습니다.

## 4. hangeul-gosu 제목 번호 중복 정리

- 원고 제목에 이미 `I.`·`II.`·`Ⅰ.`·`1.`·`1)`·`①`·`가.` 같은 번호가 붙어 있으면 자동 번호 배지와 겹쳐 `1  I. 계약 당사자`처럼 두 번 찍히던 문제를 고쳤습니다. 이제 번호를 떼고 한 번만 표시합니다(`## I. 계약 당사자` → `1. 계약 당사자`). `1.5% 금리`처럼 번호가 아닌 숫자는 건드리지 않습니다.
- **실측**: `## I. 계약 당사자 / ## II. 계약 목적 / ## 3. 계약 기간` → `1. 계약 당사자 / 2. 계약 목적 / 3. 계약 기간`, 점검 `고칠 것 0 · 살펴볼 것 0`. 동결 EXE에서도 `hwpx_create` → `hwpx_read` 결과가 `1. 2. 3.`으로 확인됐습니다.

## 5. 진행률 바 문구 순화

- 에이전트 `max_steps=60`을 그대로 분모로 써서 단순 작업도 `1/60 · 2%`처럼 보이던 표시를 없앴습니다. 서버가 실행 정보와 `step_start` 이벤트에 `plan_total`을 싣고(자율 목표 실행에서만 목표 턴 수, 일반 대화는 0), 화면은 계획이 있을 때만 `완료/계획 · P%`를, 계획을 모를 때는 `실행 중 · N단계`와 흐르는 막대를 보여 줍니다. 모션 줄이기 설정에서는 막대가 흐르지 않습니다.
- **실측**: 일반 대화 실행의 `/api/runs/{id}` → `plan_total: 0`, 화면 문구 `실행 중 · N단계`, `progressState.total`(가짜 분모) 코드 제거 확인.

## 6. 단순 텍스트 메모 정리 · 내부 도구 이름 노출 방지

- 파일 경로·저장·첨부가 없는 단순 텍스트 정리 요청(`… 메모 정리해 줘`)에서는 `fs_list`·`fs_search`·`fs_read`·`tool_load`·`skill_search`를 실행하지 않고 "지금 대화 내용만으로 바로 답하라"는 안내만 한 번 줍니다. `바탕화면`·`다운로드`·`메모로 남겨`·`파일`·`저장`처럼 파일 작업이 섞인 요청은 이 규칙에 걸리지 않습니다.
- 최종 답변 뒤처리와 지시문에서 내부 도구 이름을 사람이 읽는 말로 바꿉니다(`shell_exec`→`터미널 명령 실행`, `fs_read`→`파일 읽기`, `hwpx_read`→`문서 읽기` 등). 빈 응답 대체 답변도 같은 말을 씁니다.
- **실측(가짜 LLM 통합 테스트)**: `010-1234-5678, 990101-1234567 메모 정리해 줘` → 모델이 `fs_list`를 불러도 실행 0회, 최종 답변에 `shell_exec`·`fs_read` 없음.

## 검증

- **전체 pytest**: **1021 passed, 1 skipped** (총 1022개, 실패·오류 0, 364.9초, `--junitxml` 기록). 신규 회귀 테스트 `tests/test_v071_hotfix.py` 포함(6개 항목 단위·통합 테스트 21개).
- **스킬 번들**: `bundle_version=8 skills=43 support_files=266 support_bytes=4364255`, `check_skills_bundle.py` `errors=0 warnings=0`.
- **설치 빌드**(`scripts/build.ps1 -Installer` 성공):
  - `dist/Broccoli/Broccoli.exe` 18,136,765 B (SHA-256 `8a6486695dceff3cf38afda0817b3292bb8cb314febd2d9e51b3101149eef979`)
  - `dist/Broccoli-portable-0.7.1.zip` 99,472,962 B (94.9 MB), SHA-256 `9f696bd2d47fbcc7386623321c0ce902536c01d6784a7806e80605ff15980f65`
  - `dist/Broccoli-Setup-0.7.1.exe` **71,078,128 B(67.8 MB), SHA-256 `4429c3667b012068b92eb14fd31f8ee7df70d115b4e60b0cc4159909bc74af1b`**, `.sha256` 91 B `sha256sum -c` OK
- **동결 EXE 스모크**(실제 `dist/Broccoli/Broccoli.exe`, 임시 데이터 폴더 + 가짜 LLM):
  - `/api/health` → `version: 0.7.1`; `/` 자산 토큰 `20261219-v071` 22곳·`v070` 0곳; `/chat.js` → `실행 중 · `·`plan_total`·`progress-fill indeterminate`; `/api/skills` → 43개(`expense-report`·`hwpx-docs` 포함, 시드 스킬에 `hwpx_expense`·`strip_heading_number` 반영)
  - 실행 1건에서 `hwpx_expense`(hwpx: check `고칠 것 0 · 살펴볼 것 0`, 14,588 B / xlsx: `합계 확인`, 5,773 B) → `shell_exec check_all` (`embedded: true`, `exit_code: 0`, `고칠 것 0 · 살펴볼 것 0`) → `hwpx_create`(12,524 B, `check fix 0`) → `hwpx_read` 결과 `1. 계약 당사자 / 2. 계약 목적 / 3. 계약 기간` 모두 성공, `plan_total: 0`.
- **공개 배포**(배포 후 실측):
  - GitHub Release `v0.7.1` (https://github.com/KIMROTT/bro_coli/releases/tag/v0.7.1) — `releases/latest`가 `v0.7.1`으로 연결. 자산 `Broccoli-Setup-0.7.1.exe` 71,078,128 B(digest `sha256:4429c366…af1b`) + `Broccoli-Setup-0.7.1.exe.sha256` 91 B. `releases/latest/download/…`로 실제 내려받은 파일이 `dist/`와 바이트 동일, `sha256sum -c` OK.
  - 소개 페이지(공개 `KIMROTT/bro_coli`) 커밋 `8b52307` — 다운로드 링크 5곳·태그 `v0.7.1`·용량 67.8 MB 갱신, `0.7.0` 0곳. Pages `built @ 8b52307`, 라이브 HTML 200·58,368 B가 공개 클론과 바이트 동일.
  - 로컬 저장소 커밋 `bac84d1`(v0.7.1 코드·테스트·이 노트). `promo-video/`·`docs/landing/` 로컬 변경은 이 커밋에 섞지 않았습니다.
