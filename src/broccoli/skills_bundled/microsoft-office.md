---
name: microsoft-office
description: Word·PowerPoint·Excel 파일을 오프라인에서 생성·읽기·편집하는 스킬.
triggers: ["office", "word", "docx", "powerpoint", "excel", "xlsx", "오피스", "문서편집"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- `skills/microsoft-office/references/word.md` · `skills/microsoft-office/references/excel.md` · `skills/microsoft-office/references/powerpoint.md` · `skills/microsoft-office/references/restructuring.md` · `skills/microsoft-office/references/revisions-and-comments.md` — 형식별 작업 전에 먼저 읽는다
- Python 3.10+ 와 `python-docx`, `python-pptx`, `openpyxl`(import 이름 `docx`, `pptx`, `openpyxl`) — 없으면 사용자에게 알린다
- PDF 변환·슬라이드 PNG 렌더링은 선택: LibreOffice `soffice`, poppler `pdftoppm`/`pdftocairo`
- 원문 보조 스크립트(`docx_create.py` 등)는 이 앱에 동봉되지 않았다 — 같은 작업을 위 라이브러리로 직접 하거나, 필요한 패키지를 사용자에게 알린다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Microsoft Office 스킬

Word(`.docx`), PowerPoint(`.pptx`), Excel(`.xlsx`, `.csv`) 파일을 `python-docx`, `python-pptx`, `openpyxl` 로 오프라인에서 생성·읽기·편집·템플릿 처리한다. Office 자체는 필요 없다. 레거시 바이너리 형식(`.doc`, `.ppt`, `.xls`)은 열지 않고, LibreOffice 없이는 페이지를 렌더링하지 않는다.

## 사용할 때

형식을 정한 뒤 작업 전에 해당 참조 문서를 `fs_read` 로 읽는다.

| 파일 | 참조 | 대표 요청 |
| --- | --- | --- |
| `.docx` | `skills/microsoft-office/references/word.md` | 보고서, 편지, 계약서, `{{token}}` 템플릿, 변경 추적, 메모 |
| `.pptx` | `skills/microsoft-office/references/powerpoint.md` | 피치 덱, 브랜드 템플릿 덱, 차트 갱신, 발표자 노트, 슬라이드 PNG |
| `.xlsx`, `.csv` | `skills/microsoft-office/references/excel.md` | 스타일 다중 시트 통합 문서, 수식, 차트, CSV 변환, 행/열 재구성 |

깊은 내용: `skills/microsoft-office/references/revisions-and-comments.md`(Word 검토 표시), `skills/microsoft-office/references/restructuring.md`(Excel 참조 이동).

- `.doc`/`.ppt`/`.xls` 는 대상이 아니다. LibreOffice 가 있으면 `soffice --headless --convert-to docx|pptx|xlsx old-file` 로 먼저 변환한다.
- `.odt`/`.odp`/`.ods` 와 WYSIWYG 레이아웃 작업도 대상이 아니다.

## 실행

보조 스크립트가 없으므로 `shell_exec` 로 `python` 에서 라이브러리를 직접 호출한다. 먼저 import 를 확인한다.

```bash
python -c "import docx, pptx, openpyxl" || pip install python-docx python-pptx openpyxl
```

원문 보조 스크립트가 맡던 기능은 다음과 같다(참고용 이름). `write_file`·`read_file` 에 해당하는 작업은 `fs_write`·`fs_read` 로 한다.

| 작업 | Word | PowerPoint | Excel |
| --- | --- | --- | --- |
| JSON 명세로 생성 | `docx_create.py` | `pptx_create.py` | `xlsx_create.py`, `csv_to_xlsx.py` |
| 다시 읽기 | `docx_read.py --text/--structure` | `pptx_read.py --outline` | `xlsx_read.py --sheets/--json` |
| 편집 | `docx_edit.py` | `pptx_edit.py` | `xlsx_edit.py`, `xlsx_restructure.py` |
| 템플릿 채우기 | `docx_template.py` | `pptx_from_template.py` | — |
| 검토/확인 | `docx_revisions.py`, `docx_comments.py`, `docx_validate.py` | `pptx_render.py`(슬라이드 PNG) | `xlsx_recalc.py`, `xlsx_to_csv.py` |

## 절차

1. 확장자나 요청으로 형식을 정하고 해당 참조 문서를 `fs_read` 로 읽는다.
2. `shell_exec` 로 import 가능 여부를 확인하고, 없으면 패키지 설치가 필요하다고 사용자에게 알린다.
3. 그 형식의 라이브러리 API 로 생성·편집·읽기. 원본을 남기려면 출력 경로를 따로 준다.
4. 참조 문서의 검증 절로 결과를 확인한 뒤 정확한 출력 경로를 사용자에게 알린다.

## PDF 변환

LibreOffice 가 있으면 헤드리스로 변환한다.

```bash
soffice --headless --convert-to pdf --outdir out/ file.docx   # also .pptx, .xlsx
soffice --headless --convert-to csv --outdir out/ report.xlsx # first sheet only
```

먼저 `command -v soffice || command -v libreoffice` 로 확인한다. 호스트에 없는 글꼴은 대체되므로 덱은 배포 전에 렌더링해 확인한다. 이 형식들을 PDF 로 만드는 순수 Python 경로는 없으니 `soffice` 가 없으면 그렇다고 말한다. 다른 시트는 `xlsx_to_csv.py --sheet NAME` 에 해당하는 작업을 한다.

## 함정

- **XML 을 풀어 직접 고치지 않는다.** 이 파일들은 zip 꾸러미라 원시 텍스트 치환이 파일을 망가뜨린다. 라이브러리 API 로 편집하고 `fs_write` 는 JSON 입력에만 쓴다.
- **텍스트는 run 으로 쪼개진다.** Word 와 PowerPoint 는 편집 경계에서 텍스트를 분할한다. 치환 헬퍼는 같은 서식 run 을 먼저 합치지만, 서식이 다른 run 을 넘나드는 일치는 첫 run 의 서식을 따른다.
- **필드·수식은 계산되지 않는다.** Word 목차/페이지 필드와 Excel 수식은 Office 앱이 열 때(또는 `xlsx_recalc.py` 에 해당하는 재계산으로) 채워진다.
- **인코딩.** 명세는 UTF-8 로 쓴다.
- 형식별 함정은 각 참조 문서에 있다.

## 검증

- 모든 출력을 그 형식의 읽기 절차로 다시 읽어 기대 내용이 있고 이전 내용이 사라졌는지 확인한다.
- Word: 변경 추적·메모·필드 작업 후 문서가 정상으로 열리고 구조가 유효한지 확인한다(`docx_validate.py` 대응).
- PowerPoint: 렌더링 도구가 있으면 슬라이드를 PNG 로 만들어 `vision_analyze`(이 앱에서는 생략 — 사용자에게 이미지 확인을 부탁)로 본다.
- Excel: 수식이 쓰였는지 확인하고, 캐시 값이 중요하면 재계산한다.
- 원문의 번들 테스트는 이 앱에 동봉되지 않았으니 재읽기와 구조 확인으로 검증한다.
