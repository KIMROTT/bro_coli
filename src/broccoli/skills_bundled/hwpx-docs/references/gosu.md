# hangeul-gosu 엔진 참고 (브로콜리 이식판)

한컴오피스 없이 HWPX를 읽고·채우고·짓고·점검하는 MIT 라이선스 도구 묶음(hangeul-gosu, Copyright (c) 2026 유영재 (yoorrard))을 기본 스킬 `hwpx-docs` 안에 그대로 넣었다. 원본 소스: https://github.com/yoorrard/hangeul-gosu (commit 658db25). 라이선스 전문은 `licenses/hangeul-gosu/LICENSE.txt` 와 `skills/hwpx-docs/gosu/LICENSE` 에 있다.

## 설치 위치와 호출 방법

기본 스킬이 시드되면 모든 파일이 브로콜리 데이터 폴더의 `skills/hwpx-docs/gosu/` 아래에 복사된다. 스크립트는 자기 위치(`__file__`)를 기준으로 `../engine`, `../presets`, `presets`, `template/` 을 찾으므로 **어느 작업 폴더에서 실행해도 상대 경로가 맞는다**. 브로콜리 작업 폴더 기준 경로로는 다음과 같다.

| 하는 일 | 명령(브로콜리 허용 폴더 기준) |
|---|---|
| 받은 양식 채우기 | `python "skills/hwpx-docs/gosu/tools/fill_form.py" "양식.hwpx" --map --json > data.json` → `python "skills/hwpx-docs/gosu/tools/fill_form.py" "양식.hwpx" "결과.hwpx" data.json` |
| 문서 글 몇 곳 고치기 | `python "skills/hwpx-docs/gosu/tools/fill_form.py" "문서.hwpx" "결과.hwpx" --replace "전" "후"` |
| 전문 점검 | `python "skills/hwpx-docs/gosu/tools/check_all.py" "문서.hwpx" --no-render` |
| 받은 자료 읽기 | `python "skills/hwpx-docs/gosu/tools/extract.py" "자료"` |
| 예시 모양 따르기 | `python "skills/hwpx-docs/gosu/tools/like.py" "예시.hwpx" --show` |
| 새 문서 조판 | 스킬 폴더의 `skills/hwpx-docs/gosu/samples/make_*.py` 견본을 복사해 `skills/hwpx-docs/gosu/engine/gosu.py` 의 `Book` 부품으로 짠다 |
| 브로콜리 hwpx 도구 연결 | `skills/hwpx-docs/gosu/tools/broccoli_create.py` — `hwpx_create` 의 template·markdown·plan 모드가 내부에서 호출한다 |

- 파이썬은 브로콜리 실행 환경의 파이썬(`sys.executable`)을 쓴다. 추가 설치·네트워크·렌더러가 필요 없다(`check_all.py --no-render` 는 렌더러 없이 쪽을 어림한다).
- 브로콜리 `shell_exec` 는 승인 카드 1장이 뜬다. 파일 읽기·검수만 필요하면 `hwpx_read`·`hwpx_check` 로 끝낸다.
- 경로 규칙: 허용 폴더 밖에 쓰지 않는다. 원본은 덮어쓰지 않는다.

## 상황 6가지 — 어느 절차를 밟을지 먼저 고른다

| 상황(이렇게 말하면) | 하는 일 | 하지 않는 일 |
|---|---|---|
| ① 받은 양식에 채우기: 신청서·서식·회사 양식(.hwpx·.hwp)을 주며 "이 양식에", "양식대로", "칸에 넣어" | 그 파일에 글만 넣는다: `fill_form.py 양식 --map` → data.json → `fill_form.py` → 검수. 브로콜리 도구로는 `hwpx_read` → `hwpx_fill` → `hwpx_check`. .hwp 양식도 fill_form.py 가 HWPX로 바꿔 채운다. | 엔진으로 새로 짜기, 양식의 글꼴·표·여백·기호 바꾸기 |
| ② 있는 문서 고치기: "오탈자만", "이 문단만 바꿔", "숫자 고쳐" | 그 자리만: `fill_form.py 원본 결과 --replace 전 후` → `difftext.py` 로 바뀐 곳 확인 | 다시 만들기, 점검에서 나온 다른 것까지 고치기 |
| ③ 예시 모양 따르기: 예시·작년 문서 + "이 모양으로", "같은 형식으로" | `like.py 예시 --show` → 내용 파일 → `like.py 예시 내용 결과` | 프리셋 디자인 입히기, 예시에 없는 표지·차례·도식 넣기 |
| ④ 자료로 새 문서: 메모·엑셀·회의록·영수증 + "이걸로 ○○ 만들어 줘" | `extract.py` 로 자료를 읽고 내용은 자료 안에서만. 갈래에 맞는 견본을 복사해 조판 → `check_all.py --no-render` | 자료에 없는 사실·수치 지어 넣기 |
| ⑤ 새로 만들기(자료 거의 없음) | `Book(preset=...)` 견본으로 조판 → `check_all.py --no-render`. 모르는 값은 빨간 `○○` 또는 빈칸으로 남기고 알린다. 브로콜리 도구 `hwpx_create(template=...)` 도 같은 엔진을 쓴다. | 그럴듯한 수치·사례 지어내기 |
| ⑥ 점검만: "이 문서 점검해 줘", "검토해 줘" | `check_all.py 문서 --no-render` (또는 `hwpx_check`)로 찾은 것을 목록으로 보고 | 묻지 않고 고치거나 다시 만들기 |

## 브로콜리 도구와의 관계

- `hwpx_create(template="gongmun"|"report"|"plan"|"minutes")` → `broccoli_create.py` 가 hangeul-gosu `Book` 으로 문서를 만들고 `check_all.py --no-render` 요약(고칠 것·살펴볼 것)을 결과에 담는다.
  - `gongmun`: 공문서(기안문·시행문) 꼴 — 제목·수신·경유·본문 항목·붙임·발신명의·시행일·공개구분·담당.
  - `report`: 보고서(요약·추진배경·추진내용·기대효과·향후계획·붙임·참고).
  - `plan`: 계획서(목표·추진배경·세부계획1~3·일정·예산·기대효과·담당).
  - `minutes`: 회의록·메모(일시·장소·참석자·안건1~3·논의내용·결정사항·후속조치·작성자).
- `hwpx_create(markdown=…)`, `hwpx_create(plan=…)` 도 같은 엔진으로 만들어진다. 결과에 `engine: "hangeul-gosu"` 와 `check` 요약이 붙는다.
- `hwpx_read`·`hwpx_check`·`hwpx_fill`·`hwpx_convert` 는 기존 브로콜리 엔진(kordoc)을 그대로 쓴다. gosu로 만든 문서도 `hwpx_read`/`hwpx_check` 로 읽고 검수된다.
- 더 정교한 점검(문장·수치·인용·인쇄 대비·개인정보)은 `check_all.py --no-render` 를 쓴다. 결과는 `고칠 것 0`을 목표로 하고 `살펴볼 것`은 하나씩 판단한다. 자세한 기록은 옆에 생기는 `<파일>.check.txt` 에 남는다.

## 구성

- `gosu/engine/` — `gosu.py`(Book), `hwpx.py`(Doc·셀·문단), `blocks.py`, `deco.py`, `show.py`, `shapes.py`, `art.py`, `school.py`, `thinking.py`
- `gosu/presets/` — formal·refined·casual·plain·report-box·report-band·school
- `gosu/tools/` — `fill_form.py`, `check_all.py`, `check_*.py`, `lint_*.py`, `dumptext.py`, `hwp2hwpx.py`, `extract.py`, `like.py`, `render.py`, `utf8io.py`, `broccoli_create.py` 등
- `gosu/samples/` — 갈래별 `make_*.py` 견본과 설계서 JSON·견본 그림
- `gosu/rules/` — 문장·디자인·레이아웃·공문 규칙, `gosu/refs/` — 참고 문서
- `gosu/docs/engine.md` — 부품·색·글꼴·쪽 채움 안내, `gosu/template/` — HWPX 기본 서식

## 주의

- `render.py`/`autofit.py` 의 쪽 그림 렌더러(rhwp)는 브로콜리에 포함하지 않았다. 쪽 채움·꼬리 줄 점검은 렌더러 없이 `estimate.py`·`flowcheck` 계열 도구(`check_all.py --no-render`)로만 한다. 네트워크로 렌더러를 설치하지 않는다.
- 업스트림 견본(`make_plan.py` 등)에는 지어낸 견본 수치가 들어 있다. 실제 문서를 만들 때 견본 수치를 그대로 옮기지 않는다.
- 업스트림 라이선스(MIT) 원문은 `skills/hwpx-docs/gosu/LICENSE`, 루트 고지는 `THIRD_PARTY_NOTICES.md`, `licenses/hangeul-gosu/LICENSE.txt` 에 있다.
