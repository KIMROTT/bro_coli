---
name: expense-report
description: 영수증 이미지·PDF·거래 내역에서 날짜·거래처·금액을 뽑아 지출결의서(.hwpx)나 엑셀 품의서(.xlsx)로 만들고, 회사 양식이 있으면 그 양식 그대로 채워 새 파일로 저장한다.
triggers: ["영수증", "지출결의서", "품의서", "지출 결의", "경비 처리", "법인카드 영수증", "엑셀 품의서", "영수증 정리", "receipt", "expense-report"]
version: 3
enabled: true
created: 2026-12-19
updated: 2026-12-20
use_count: 0
source: builtin
---

## 준비물
- 한컴오피스·엑셀·파이썬 설치는 필요 없다. 브로콜리 안에 들어 있는 도구가 같은 프로세스 안에서 바로 만든다.
  - 지출결의서(.hwpx)·엑셀 품의서(.xlsx): 내장 도구 `hwpx_expense` 가 `skills/expense-report/scripts/make_expense_report.py`(지출결의서)와 `skills/expense-report/scripts/make_expense_xlsx.py`(엑셀 품의서)를 브로콜리 안에서 직접 실행한다.
  - 만든 .hwpx 검수: `hwpx_check` (hangeul-gosu `check_all.py` 점검 결과도 함께 돌려준다)
  - 회사 양식(.hwpx) 채우기: hangeul-gosu `fill_form.py` 를 `shell_exec` 로 실행하면 브로콜리 내장 실행기가 외부 파이썬 없이 돌린다.
- **사용자에게 pip install·파이썬 설치를 절대 요구하지 않는다.** "PIL/openpyxl이 없다"는 식의 안내도 하지 않는다. 설치할 것이 없다.
- 결과 파일은 설정의 허용 폴더 안에만 저장한다. 밖 경로면 "설정의 허용 폴더에 이 폴더를 추가해 주세요"라고 안내하고 멈춘다.
- 사용자가 저장 위치를 말하지 않았거나 "임의로 만들어"처럼 맡겼으면 위치를 다시 묻지 말고 기본 폴더 `문서\브로콜리`(예: `C:\Users\<사용자>\Documents\브로콜리`)에 바로 저장한 뒤 경로를 알려 준다. "다운로드에 저장해"처럼 말하면 그 폴더에 저장한다.
- **지정한 영수증만 읽는다**: 사용자가 특정 영수증 이미지 경로를 직접 지정하면 `fs_list`·`fs_search`로 그 폴더를 뒤지지 말고, 지정된 파일만 `fs_read(path)`로 한 번 읽는다. `fs_read`가 이미지면 글자 추출(OCR) 결과(와 이미지)를 돌려주므로 그 결과를 날짜·거래처·금액의 근거로 그대로 쓴다. 같은 폴더의 `expense_data.json`·예전 테스트 파일·임시 문서·내보낸 대화 `.md`를 읽어 데이터를 대체하거나 섞지 않는다. OCR로도 읽히지 않는 값은 지어내지 말고 `ask_user`로 묻는다(단, 사용자가 "임의로 생성"처럼 값을 맡긴 항목만 초안으로 채운다).

## 브로콜리 도구 이름
- 읽기·목록: fs_list · fs_read (영수증 이미지·PDF·기존 양식 확인)
- 지출 문서 생성: **hwpx_expense(output, data, format)** — 승인 카드 1장. format `"hwpx"`=지출결의서, `"xlsx"`=엑셀 품의서.
- 문서 도구: hwpx_read · hwpx_check · hwpx_fill · hwpx_create
- 양식 채우기·검수 스크립트(승인 카드): shell_exec — `python "skills/hwpx-docs/gosu/tools/fill_form.py" …`, `python "skills/hwpx-docs/gosu/tools/check_all.py" "파일.hwpx" --no-render`
- 질문: ask_user (빠진 날짜·거래처·금액·용도·부서·기안자)

## 언제 쓰는가
- "이 영수증으로 지출결의서 만들어 줘", "법인카드 영수증들 정리해서 품의서 올려야 해"
- "우리 회사 지출결의서 양식에 이 영수증 내용 채워 줘"
- "영수증 PDF 읽고 엑셀 품의서로 정리해 줘"

## 안전 원칙
1. **원본 덮어쓰기 금지**: 사용자가 준 영수증·PDF·회사 양식은 그대로 둔다. 새 파일 이름(예: `지출결의서_2026-12-19.hwpx`)으로 저장한다.
2. **지어내기 금지**: 영수증·PDF에 없는 금액·거래처·사업자번호·날짜를 채우지 않는다. 빠진 값은 `ask_user` 로 묻고, 사용자가 "비워 둬"라고 하면 비운 채로 알린다. 사용자가 "임의로 채워"라고 맡긴 값(예: 부서·기안자·용도·메모)은 지어내기가 아니라 요청된 초안이므로 묻지 않고 채운 뒤 "임의로 채운 항목"이라고 알린다.
3. **개인정보 최소화**: 카드번호 전체·주민번호·계좌번호는 문서에 꼭 필요한 경우가 아니면 적지 않는다. 필요한 항목만 뽑고, 채팅에 민감번호를 길게 붙여 넣지 않는다.
4. **승인**: 파일 생성은 `hwpx_expense`·`hwpx_fill`·`hwpx_create` 승인 카드 1장을 거친다. 승인 없이 저장하지 않는다.
5. **검수**: `hwpx_expense` 결과의 `check` 가 `"ok": true`(`고칠 것 0`)인지 확인한다. 부족하면 `hwpx_check` 로 한 번 더 본다.
6. **설치 요구 금지**: pip·파이썬 설치를 안내하지 않는다. 위 내장 도구만으로 끝낸다.

## 절차 1 — 영수증·PDF에서 값 뽑기
1. 사용자가 지정한 영수증 경로가 있으면 **그 파일만** `fs_read`로 읽는다. 폴더 목록(`fs_list`)·검색(`fs_search`)으로 다른 파일을 찾지 않는다. 이미지면 `fs_read` 결과의 글자 추출(OCR)·이미지에서 바로 날짜·거래처·품목·금액을 뽑는다.
   PDF면 아래로 글자를 뽑는다.
   ```
   shell_exec: python "skills/hwpx-docs/gosu/tools/extract.py" "영수증.pdf"
   ```
   또는 pdf 스킬의 `skills/pdf/scripts/pdf_read.py`. 브로콜리 안에서 실행되므로 파이썬이 설치돼 있지 않아도 된다.
2. 뽑을 값: 날짜, 거래처(상호), 품목·수량·단가·금액(또는 총액), 용도·지출 사유, 부서, 기안자. 사업자번호·결제수단은 있으면 참고만 한다.
   같은 폴더의 다른 `.json`·`expense_data.json`·예전 테스트 문서·임시 파일은 읽지 않는다(영수증에 없는 값이 섞인다).
3. 빠진 값이 있으면 `ask_user` 로 짧게 묻는다. 여러 영수증이면 한 표로 정리해 확인받는다. 단, 저장 위치나 임의 생성 항목은 다시 묻지 않는다.
4. 한 번 읽은 영수증 값은 대화에 적어 두고 다음 턴에서 다시 읽지 않는다. 사용자가 "네"처럼 짧게 답하거나 "다운로드에 저장해줘"처럼 저장 위치를 주면 직전에 확인한 내용으로 바로 이어서 진행한다(스킬 검색·영수증 다시 읽기 금지).
5. 답변에는 내부 도구·스킬 영문 이름(`expense-report`, `hwpx_expense` 등)을 쓰지 않고 "영수증 정리", "지출 문서 만들기"처럼 쉬운 한국어로 적는다.

## 절차 2 — 회사 양식(.hwpx)이 있으면 (양식 그대로 채우기)
1. 양식이 .hwpx·.hwp 면 gosu `fill_form.py` 로 자리를 찾는다.
   ```
   shell_exec: python "skills/hwpx-docs/gosu/tools/fill_form.py" "회사_지출결의서.hwpx" --map --json > "temp/expense_map.json"
   ```
2. 안내된 키(cells·below·rows·total·replace)에 뽑은 값을 채워 `data.json` 을 만들고, 원본과 다른 새 파일로 저장한다.
   ```
   shell_exec: python "skills/hwpx-docs/gosu/tools/fill_form.py" "회사_지출결의서.hwpx" "지출결의서_완성.hwpx" "temp/data.json"
   ```
   못 찾은 항목이 있으면 종료 코드 1과 함께 알려 준다. 빠진 값을 확인해 다시 채운다. .hwp 양식도 fill_form.py 가 HWPX로 바꿔 채운다.
3. 양식이 .xlsx 면 표준 품의서(`hwpx_expense`, format `"xlsx"`)로 새로 만들어도 되는지 `ask_user` 로 묻거나, 양식의 라벨 칸 이름을 확인해 같은 값으로 표준 품의서를 만든다. 원본 양식은 건드리지 않는다.
4. 결과를 검수한다: `hwpx_check(path="지출결의서_완성.hwpx")` 또는 `shell_exec: python "skills/hwpx-docs/gosu/tools/check_all.py" "지출결의서_완성.hwpx" --no-render` → `고칠 것 0` 확인.

## 절차 3 — 양식이 없으면 표준 지출결의서(.hwpx) 만들기
1. 뽑은 값을 `data` JSON 객체로 정리해 `hwpx_expense` 로 바로 만든다(별도 data.json 파일을 만들 필요 없다).
   형식: `{"date": "2026-12-19", "department": "총무과", "requester": "홍길동", "vendor": "GS25", "purpose": "간식 구입", "note": "영수증 첨부", "items": [{"name": "생수", "qty": 2, "unit_price": 800}, {"name": "컵라면", "qty": 1, "unit_price": 1200}, {"name": "도시락", "qty": 1, "unit_price": 4280}], "amount": 7080}`
   호출 예: `{"action":"tool","tool":"hwpx_expense","args":{"output":"지출결의서_2026-12-19.hwpx","format":"hwpx","data":{…}}}`
   - 항목의 `amount` 는 생략하면 수량×단가로 계산된다. `amount`(합계)를 적으면 항목 합과 대조하고 다르면 오류로 멈춘다.
   - `format` 을 생략하면 output 확장자로 정한다(.hwpx → 지출결의서).
2. 결과의 `check` 를 확인한다. `{"ok": true, "fix": 0, "look": 0, "summary": "고칠 것 0 · 살펴볼 것 0"}` 이면 통과다. `fix` 가 0이 아니거나 `ok` 가 false 면 내용을 고쳐 **같은 output 경로**로 다시 만든다.
   더 자세히 보려면 `hwpx_check(path="지출결의서_2026-12-19.hwpx")`.
3. 필요하면 `hwpx_read(path="지출결의서_2026-12-19.hwpx")` 로 표·금액을 다시 확인한다.

## 절차 4 — 엑셀 품의서(.xlsx) 만들기
같은 `data` 로 `format: "xlsx"`, `output: "품의서_2026-12-19.xlsx"` 를 지정해 `hwpx_expense` 를 호출한다. 시트에는 제목, 기안 정보, 품목 표(연번·품목·수량·단가·금액), 합계, 결재란(기안·검토·팀장·승인)이 들어간다.
- 결과의 `check`(`summary: "합계 확인"`)와 `total` 로 합계가 항목 합과 같은지 확인한다.
- 엑셀 파일을 따로 열어 볼 필요 없이 결과만 보고한다.
- **둘 다 요청하면 둘 다 만든다**: 사용자가 "지출결의서/품의서 둘 다" 또는 "지출결의서와 품의서"처럼 함께 요청하면 절차 3(.hwpx)과 절차 4(.xlsx)를 모두 실행하고, 한쪽만 만들고 끝내거나 "추가로 만들어 드릴게요"라고 묻지 않는다. 최종 답에 두 파일의 실제 경로를 모두 적는다.

## 보고
- "지출결의서_2026-12-19.hwpx 저장 · GS25 7,080원 · 검수 고칠 것 0"처럼 파일 경로·거래처·금액·검수 결과만 2~3줄로 보고한다.
- 지출결의서와 품의서를 둘 다 만들었으면 두 파일 경로를 각각 한 줄씩 모두 적는다.
- 빠진 값·확인할 값이 있으면 목록으로 알린다.

## 하지 않는 것
- pip install·파이썬 설치·외부 프로그램 설치를 사용자에게 요구하기.
- 영수증에 없는 금액·거래처·날짜 지어내기, 원본 양식·영수증 덮어쓰기, 승인 없는 저장.
- 세무·회계 판단(계정 과목 적정성, 부가세 공제 여부) 단정. 필요하면 담당자 확인을 안내한다.
- 카드번호·주민번호 같은 민감번호를 문서·채팅에 불필요하게 남기기.
