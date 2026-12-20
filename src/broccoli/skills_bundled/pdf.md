---
name: pdf
description: PDF 생성·읽기·병합·양식 채우기·OCR·텍스트 편집을 다루는 스킬.
triggers: ["pdf", "documents", "ocr", "text-extraction", "pypdf", "pdfplumber", "PDF편집", "문서"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- `skills/pdf/scripts/pdf_read.py` — 동봉된 읽기 보조 스크립트(`--text`, `--tables`, `--meta`, `--fields`)
- `skills/pdf/references/forms.md` · `skills/pdf/references/ocr-extraction.md` · `skills/pdf/references/nano-pdf-editing.md` — 해당 작업 전에 먼저 읽는다
- 패키지 `pypdf`, `reportlab`, `pdfplumber`, 페이지 렌더링용 `pypdfium2` 또는 poppler `pdftoppm` — 없으면 사용자에게 알린다
- 원문의 다른 보조 스크립트(`pdf_create.py` 등)는 이 앱에 동봉되지 않았다 — 같은 작업을 `pypdf`·`reportlab`·`pdfplumber` 로 직접 하거나, 필요 패키지를 사용자에게 알린다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# PDF 스킬

PDF 를 JSON 명세로 만들고, AcroForm 양식을 레이아웃 검사·시각 오버레이와 함께 생성·채우기, 텍스트·표·메타데이터 추출, 병합/분할/회전/워터마크/스탬프, 페이지 이미지 내보내기, 메타데이터·첨부 관리, 암호화/복호화를 `pypdf`·`reportlab`·`pdfplumber` 로 처리한다. 참조 문서는 작업 전에 먼저 읽는다.

- **스캔/이미지 전용 PDF 와 OCR**(pymupdf 빠른 경로, marker-pdf 품질 경로): `skills/pdf/references/ocr-extraction.md`
- **자연어 프롬프트로 기존 PDF 본문 편집**(nano-pdf CLI): `skills/pdf/references/nano-pdf-editing.md`

## 사용할 때

- 보고서·청구서·다쪽 문서를 PDF 로 생성할 때.
- JSON 명세로 채울 수 있는 AcroForm(텍스트/체크박스/라디오/드롭다운)을 만들 때 — 먼저 레이아웃을 검사한다.
- PDF 에서 텍스트, 표(JSON/CSV), 메타데이터, 양식 필드 값을 뽑을 때.
- 병합, 분할, 회전, 페이지 부분 추출, 워터마크, 좌표에 텍스트/이미지 스탬프, 북마크, 압축.
- 페이지를 PNG 로 내보내 검토·OCR 인계, 메타데이터 설정/삭제, 첨부 추가/추출.
- 스캔/이미지 전용 PDF 와 픽셀 단위 HTML→PDF 렌더링(헤드리스 브라우저)은 대상이 아니다.

## 실행

Python 3.10+ 와 패키지가 필요하다. `shell_exec` 로 확인한다.

```bash
python -c "import pypdf, reportlab, pdfplumber" || pip install pypdf reportlab pdfplumber pypdfium2
python skills/pdf/scripts/pdf_read.py --help
```

아래 원문 명령은 참고. **이 앱에는 스크립트가 동봉되지 않아 실행 불가.** 같은 작업은 `pypdf`·`reportlab` API 로 직접 한다.

```text
python scripts/pdf_create.py spec.json -o out.pdf         # build PDF from JSON spec
python scripts/pdf_make_form.py formspec.json -o form.pdf # build fillable AcroForm from JSON spec
python scripts/pdf_form_layout.py formspec.json           # lint form layout BEFORE building
python scripts/pdf_form_layout.py formspec.json --render-overlay boxes.png [--pdf form.pdf]
python scripts/pdf_read.py doc.pdf --text                 # per-page text (JSON)
python scripts/pdf_read.py doc.pdf --tables --csv-dir t/  # tables to JSON + CSV files
python scripts/pdf_read.py doc.pdf --meta                 # metadata, page sizes, encrypted/scanned flags
python scripts/pdf_read.py form.pdf --fields              # form fields: name, type, value
python scripts/pdf_merge.py a.pdf b.pdf -o merged.pdf [--bookmarks]
python scripts/pdf_split.py doc.pdf --pages 1-3,7 -o part.pdf [--rotate 90]
python scripts/pdf_fill_form.py form.pdf --fields-json values.json -o filled.pdf [--flatten]
python scripts/pdf_secure.py doc.pdf --encrypt -o enc.pdf --user-password your-password
python scripts/pdf_secure.py enc.pdf --decrypt -o dec.pdf --password «redacted-secret»
python scripts/pdf_watermark.py doc.pdf --stamp mark.pdf -o stamped.pdf [--under]
python scripts/pdf_stamp.py doc.pdf -o out.pdf --text "DRAFT" --x 150 --y 400 \
    --font-size 60 --rotation 45 --opacity 0.3 --color "#cc0000" [--pages 1-3]
python scripts/pdf_stamp.py doc.pdf -o out.pdf --image sig.png --x 400 --y 60 --width 120
python scripts/pdf_page_image.py doc.pdf --pages 1-3 --dpi 150 --out-dir imgs/
python scripts/pdf_meta.py doc.pdf --set-meta --title "T" --author "A" -o out.pdf
python scripts/pdf_meta.py doc.pdf --attach data.csv -o out.pdf
python scripts/pdf_meta.py doc.pdf --list-attachments | --extract-attachments dir/
```

페이지 래스터화는 `pypdfium2` → `pdftoppm` 순으로 대체한다. 둘 다 없으면 `{"rendered": false, "missing": [...]}` 를 내고 종료 코드 0 으로 끝난다.

## 절차

1. **먼저 점검한다.** `skills/pdf/scripts/pdf_read.py file.pdf --meta` 로 `encrypted` 와 `likely_scanned_pages` 를 본다. 암호화면 다른 작업 전에 복호화하고, 이미지뿐인 페이지는 PNG 로 내보내 `skills/pdf/references/ocr-extraction.md` 로 넘긴다. 빈 텍스트를 "내용 없음"으로 보고하지 않는다.
2. **생성한다.** `fs_write` 로 JSON 명세(`heading`, `paragraph`, `table`, `image`, `pagebreak`, 선택 `title`/`author`, 페이지 번호 자동)를 쓰고 생성 스크립트에 해당하는 절차를 돌린다. 레이아웃이 중요하면 페이지를 렌더링해 `vision_analyze`(이 앱에서는 생략 — 사용자에게 이미지 확인을 부탁)로 본다.
3. **추출한다.** `--text` 는 페이지별 문자열 JSON, `--tables` 는 페이지별 행 배열과 CSV 파일을 준다. 결과는 `fs_read` 로 읽고, 바이너리 PDF 를 눈으로 읽지 않는다.
4. **조작한다.** 병합은 파일마다 북마크를 추가할 수 있고, 분할은 1-기반 범위(`1-3,5,9-`), 90° 단위 회전, `--compress` 를 지원한다. 워터마크는 한 페이지 스탬프 PDF 를 오버레이하고, 짧은 스탬프("sign here", 대각선 DRAFT)는 좌표를 지정해 텍스트/이미지로 찍는다.
5. **양식을 만든다.** 필드의 `label_box`/`entry_box` 를 PDF 포인트로 적은 명세를 쓰고(`skills/pdf/references/forms.md`) 레이아웃 검사에서 보고된 문제를 모두 고친 뒤 `--render-overlay` PNG 를 확인한다.
6. **양식을 채운다.** `--fields` 로 정확한 필드 이름과 형식을 익힌다. `fs_write` 로 UTF-8 JSON `{"FieldName": "value"}` 를 쓰고(체크박스는 `true`/`false`, 라디오/선택 값은 내보내기 옵션과 일치), 채운 뒤 다시 `--fields` 로 값을 확인한다.
7. **메타데이터와 첨부.** `pdf_meta.py --set-meta` 는 Title/Author/Subject/Keywords(DocInfo)를 쓰고 `--clear-meta` 는 지운다. `--attach`/`--list-attachments`/`--extract-attachments` 로 첨부 파일을 다룬다.
8. **보안.** 서로 다른 사용자/소유자 암호와 AES-256 으로 암호화하고, 아는 암호는 `--decrypt` 로 풀어 암호 없는 사본을 만든다.
9. **검증**(아래 절) 후 성공을 보고한다.

## 함정

- **스캔 PDF**: `extract_text()` 가 비고 페이지가 이미지면 텍스트 레이어가 없다. OCR 참조 문서로 넘기고 텍스트를 지어내지 않는다.
- **평탄화 한계**: `pdf_fill_form.py --flatten` 은 위젯 모양을 페이지 내용으로 바꾼다. 일반 텍스트 필드와 체크박스는 믿을 만하지만 리치 텍스트, 사용자 모양 스트림, 일부 라디오 그룹은 빠지거나 잘못 그려질 수 있다. 렌더링해 확인하고, 확실한 평탄화가 필요하면 Ghostscript 같은 외부 렌더러를 대안으로 쓴다.
- **`NeedAppearances`**: 채운 뒤 뷰어가 값을 그리려면 모양 스트림이 있어야 한다. 채우기 스크립트는 이 플래그를 켜지만 일부 최소 뷰어는 무시하니, 표시 정확도가 중요하면 평탄화한다.
- **비라틴 양식 값**: 값은 UTF-16 으로 제대로 저장되지만 기본 글꼴에 글리프가 없으면 뷰어에 빈칸으로 보일 수 있다. 눈이 아니라 `--fields` 로 확인한다.
- **압축 기대치**: `--compress` 는 내용 스트림만 압축한다. 보통 0~20% 절감이며 이미지 위주나 이미 압축된 스트림에는 효과가 없다.
- **권한 플래그는 강제되지 않는다**: 소유자 암호의 인쇄/복사 금지 비트는 뷰어가 지켜 주기를 바라는 요청일 뿐이고 라이브러리로 벗길 수 있다. 내용을 실제로 막는 것은 사용자 암호다. 권한 플래그를 보안으로 제시하지 않는다.
- **표 추출은 휴리스틱**: pdfplumber 는 괘선과 단어 정렬로 표를 찾는다. 테두리 없는 표나 병합 셀은 `table_settings` 조정이나 수동 정리가 필요할 수 있다.
- **페이지 번호**: 보조 CLI 는 1-기반, pypdf API 는 0-기반이다. 스크립트가 변환하니 이중 변환하지 않는다.
- **회전된 스탬프 텍스트**: pdfplumber 의 줄 묶기가 회전 글자를 뒤섞는다(45° "DRAFT" 가 흩어진 글자로 추출됨). 회전 스탬프는 pypdf 의 `extract_text()` 나 렌더링 이미지로 확인한다.
- **라디오 그룹**: reportlab 은 그룹마다 `radio()` 위젯이 2개 이상 필요하고, 채우려면 슬래시 붙은 내보내기 값(`"/red"`)을 써야 하며, 평탄화 품질이 가장 나쁘다(`skills/pdf/references/forms.md`).
- 회전은 90° 배수여야 하고, 암호화된 입력은 먼저 복호화한다.

## 검증

- 생성/병합/분할 후: `--meta` 로 `page_count` 와 (회전 시) 페이지별 `rotation` 을 확인한다.
- 추출 후: JSON 이 비어 있지 않은지, 아는 문자열·셀 값을 표본 확인한다.
- 양식 설계: 레이아웃 검사가 종료 코드 0 인지 확인하고 `--render-overlay boxes.png --pdf form.pdf` PNG 에서 겹침·정렬 어긋남·라벨 분리를 본다(빨강=입력 상자, 파랑=라벨 상자). 깨끗해질 때까지 명세 → 검사 → 오버레이를 반복한다.
- 양식 생성 후: `--fields` 가 모든 명세 필드를 올바른 형식·옵션으로 나열하는지 본다.
- 채운 뒤: `--fields` 로 값을 비교한다(비ASCII 포함 정확 일치).
- 스탬프 후: 텍스트를 다시 추출하거나(pypdf) 페이지를 렌더링해 확인한다.
- 메타데이터/첨부 편집 후: `--meta` 와 `--list-attachments` 를 보고, 첨부를 다시 추출해 바이트 비교한다.
- 암호화 후: `--meta` 에 `"encrypted": true` 가 보이고 암호 없이 열면 실패해야 한다. 복호화 후 텍스트 추출이 원본과 같아야 한다.
- 워터마크·평탄화 양식은 렌더링해 사용자에게 확인을 부탁한다.

원문이 길어 핵심 절차만 담았다.
