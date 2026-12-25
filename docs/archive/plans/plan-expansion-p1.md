# 브로콜리 확장 1차 + v0.5.0 릴리스 작업 지시서 — 내 자료 형식 확장 · 스캔 OCR · 외부 도구 진단 → v0.5.0 발행

작성일: 2026-12-17
상태: **승인됨(사용자 지시) — 이 문서를 받은 세션은 §0부터 바로 착수. 확장 1차(A~C)를 끝내고 §5 파트 D에서 v0.5.0 발행·소개 페이지 갱신까지 한 번에 진행한다.**
근거: `docs/FEATURE-ANALYSIS.md` §5 P1(1 KB 형식 확장 · 2 외부 도구 점검 · 3 OCR) + v0.5.0 릴리스
기준 코드: v0.4.0 + 미커밋 v0.5.0 작업 트리 (작성 시점 `pytest -q` **651 passed, exit 0**)

> 이 문서는 "구현 + 릴리스 지시서"다. §1의 확정 결정(D1~D21)은 다시 묻지 말고 그대로 따른다.
> 이 문서에 없는 기능(로컬 임베딩, 자동 업데이트, TTS/STT, 검색 엔진, DB 암호화 등)은 건드리지 않는다.

---

## 0. 이 문서를 받은 세션 — 첫 행동 (순서 고정)

1. **현재 상태 확인**: `git status --short`, `docs/PROGRESS.md` 끝부분, `docs/plan-v0.5.md`, `pytest -q` 기준선(작성 시점 651 passed, exit 0).
2. **v0.5 처리**: 작업 트리에 있는 v0.5 코드·테스트는 **그대로 유지**하고 파트 A로 넘어간다(작성 시점 파트 1~5 구현·6 검증 통과). v0.5의 릴리스는 이 문서 **파트 D**에 포함됐다 — 파트 D 전에는 버전 상향·빌드·배포를 하지 않는다. 실패하는 테스트가 있으면 그것부터 고친다.
3. **작업 순서**: **파트 A → B → C → D**. A~C는 파트마다 ① 구현 ② 테스트 ③ 전체 `pytest` ④ `docs/PROGRESS.md` 기록 ⑤ 사용자에게 5줄 이내 보고 → 다음 파트. **파트 D는 한 번에 수행**하고 최종 보고(§5 D-9 형식).
4. **규칙(기존 관례)**: Python 3.14 · FastAPI · 순수 JS. **새 pip 의존성 추가 금지**(선택 기능은 런타임 감지). 테스트는 네트워크 없이(가짜 공급자·가짜 백엔드). 문서·테스트·기록에 개인 폴더 경로(`C:\Users\<이름>`) 금지(중립 표기). 주석·docstring·UI 문구 한국어. 새 설정 키는 `USER_SETTING_KEYS`+타입별 집합에 넣고 `tests/test_m4_5.py` 키 파티션 테스트를 갱신.
5. **정직성**: 빌드 실패·라이브 확인 실패는 그대로 보고하고 멈춘다. 확인하지 않은 것을 "성공"이라고 쓰지 않는다. 사용자가 중간에 결정을 바꾸지 않는 한 §1 결정을 다시 묻지 않는다.

---

## 1. 확정 결정 (D1~D21 — 질문 없이 이대로)

| # | 결정 |
|---|---|
| D1 | KB 새 형식: `.docx .xlsx .pptx .html .htm .csv .hwpx` 추가(기존 `.pdf .md .txt` 유지). 구형 `.doc .xls .ppt .hwp`는 범위 밖(스킵 사유 표시). |
| D2 | 새 의존성 0. 오피스 파싱은 `core/attachments.py`의 기존 zip+XML 파서를 공용 모듈로 옮겨 재사용. `.hwpx`는 번들 kordoc(`core/hwpx_engine.extract`) 재사용. |
| D3 | 텍스트 합치는 순서: 문단 → 표(행 단위, 셀은 탭 구분). hwpx는 `paragraphs` + `tables` 셀. xlsx는 `[시트 N]` 머리말 유지(기존 파서 그대로). |
| D4 | OCR 백엔드 우선순위: ① Windows 내장 OCR(PowerShell WinRT, 번들 0) ② 선택 설치된 `rapidocr`(있으면) ③ 없으면 OCR 미제공 — 조용히 기존 동작 유지. `pyproject.toml`에 OCR 패키지를 넣지 않는다. |
| D5 | OCR 범위: (a) 이미지 첨부(png/jpg/webp/gif) → 글자 추출해 첨부 `text_content`에 저장(비전 모델의 이미지 파트는 지금처럼 유지) (b) 글자층이 없는 PDF(첨부·KB) → 앞 `ocr.max_pages`페이지만 렌더+OCR. |
| D6 | OCR 제한: 타임아웃 이미지 20초·PDF 전체 120초, 결과는 기존 `attachments.max_file_chars`(기본 20,000자)로 자름. OCR 실패는 예외를 올리지 않고 빈 문자열 + 사유 기록. |
| D7 | 새 설정 키는 **2개만**: `ocr.enabled`(bool, 기본 true), `ocr.max_pages`(int, 기본 20, 1~100). `USER_SETTING_KEYS` + `BOOL_SETTING_KEYS` / `NUMBER_SETTING_KEYS`에 각각 등록. |
| D8 | KB 스킵/오류 사유는 기존 `knowledge_docs.error`에 한국어로: 손상된 오피스 zip, 빈 문서, 글자층 없는 PDF(OCR 불가 시), 30MB 초과 hwpx 등. |
| D9 | 외부 도구 진단: `core/doctor.py` `local_checks`에 id `"external_tools"` 추가. **ok=True 유지, level은 "warn"(없을 때) 또는 "ok"(모두 있을 때)** — overall `ok`를 망치지 않는다. CLI `gh himalaya gws ffmpeg pygount claude codex soffice`, 파이썬 모듈 `docx pptx openpyxl reportlab pdfplumber pypdfium2 youtube_transcript_api pygount rapidocr`. 번들 kordoc·Node는 제외. |
| D10 | UI: `web/kb.js` 형식 안내 2곳과 `core/kb.py` 첫 docstring의 "PDF·MD·TXT" 문구를 새 형식 목록으로 갱신. 진단 화면은 기존 렌더러 그대로(새 화면 없음). |
| D11 | 문서(A~C): 완료 시 `docs/PROGRESS.md`에 새 절 + `README.md` "지금 상태"에 한 줄. 새 번들 의존성이 없으므로 `THIRD_PARTY_NOTICES.md` 변경 없음(Windows OCR은 OS 기능). |
| D12 | **릴리스 범위**: v0.5.0 한 번으로 발행. **v0.5.0 = v0.5 파트 1~5(Gemini 무료 키 1분 마법사 · 같은 키 자동 폴백 체인 · '바로 시켜보기' 카드 4종 · 랜딩 모바일 안내) + 확장 1차 파트 A~C(KB 형식 확장 · 스캔 OCR · 외부 도구 진단)**. 버전 0.6.0은 만들지 않는다. |
| D13 | 버전 문자열은 **0.5.0**으로 일괄 갱신(§5 D-2 표의 9곳). `tests`의 버전 단언도 함께 갱신. |
| D14 | 앱 정적 자산 캐시 태그(`?v=`)를 `src/broccoli/web/index.html` 전체에서 **`20261217-v050`** 하나로 통일(현재 `-splash`·`-v040`·`-v050` 혼재). 이 문자열을 단언하는 테스트도 갱신. |
| D15 | 랜딩 숫자 실측 반영: 설정 **126개**(일반 13 · 개발자 전용 **113**), 내장 도구 **31개**(히어로 "29개" 오류 수정), 스킬 40 유지. 랜딩 안전 섹션 KB 불릿에 새 형식·OCR 한 줄 추가. 새 섹션·새 이미지·영상 재렌더 없음. |
| D16 | 릴리스 노트 `docs/RELEASE-0.5.0.md` 신규(한국어 불릿, 이모지 없음). GitHub Release 본문은 이 파일(`--notes-file`)로 쓴다. |
| D17 | 빌드 명령은 `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Installer` 하나. 산출물 `dist/Broccoli-Setup-0.5.0.exe`·`dist/Broccoli-portable-0.5.0.zip`·`dist/Broccoli/`. |
| D18 | EXE 스모크는 고정 토큰 환경변수(`BROCCOLI_TOKEN=smoke0v5`)와 임시 데이터 폴더로 `--no-window --port 8798` 실행 → `/api/health`의 `version == "0.5.0"` 확인. 끝나면 프로세스 종료·임시 폴더 삭제. |
| D19 | GitHub Release: `gh release create v0.5.0 dist/Broccoli-Setup-0.5.0.exe -R KIMROTT/bro_coli --title "브로, 콜리 v0.5.0" --notes-file docs/RELEASE-0.5.0.md --latest`. 자산은 Setup exe 1개(0.4.0과 동일, portable zip은 올리지 않음). |
| D20 | 소개 페이지: `docs/landing/`의 `index.html`(+ 변경된 assets만)을 공개 저장소 `KIMROTT/bro_coli` `main` **루트**에 반영(`index.html`·`assets/`만, 앱 소스·docs·테스트 금지). 공개 README.md는 필수 변경 아님(새 기능 한 줄 추가는 선택). |
| D21 | git: 소스 저장소엔 `release: v0.5.0 (…)` 커밋 1개(태그 없음 — 공개 저장소 Release가 태그 `v0.5.0`을 만든다). 공개 저장소 커밋은 임시 클론에서 한다. |

---

## 2. 파트 A — 내 자료(KB) 입력 형식 확장

### A1. 공용 텍스트 추출 모듈 `core/docs_text.py` (신설)

- `attachments.py`의 `_docx_text`·`_xlsx_text`·`_pptx_text`·`_strip_xml_tags`·`_normalize_text`·`_check_zip_budget`·`_zip_text`를 이 모듈로 옮기고, `attachments.py`는 import해서 기존 동작을 그대로 유지한다(중복 구현 금지).
- 공개 API(안):
  - `extract_office_text(raw: bytes, ext: str) -> str` — docx/xlsx/pptx. **엄격 모드**: 손상 zip·필수 멤버 없음·암호화 zip·zip 예산 초과면 `DocsTextError("손상되었거나 암호가 걸린 오피스 문서예요…")` 같은 한국어 메시지로 raise.
  - `extract_html_text(raw: bytes) -> str` — `html.parser` 기반, `<script>/<style>` 내용 제거, 블록 태그에서 줄바꿈.
  - `extract_csv_text(raw: bytes) -> str` — BOM `utf-8-sig` → `utf-8` → `cp949` 순 디코드, 셀은 탭/콤마 유지(행 구분은 줄바꿈).
  - `extract_hwpx_text(path: Path) -> str` — `hwpx_engine.extract(path)`의 `paragraphs`와 `tables`(행별 셀 탭 구분)를 합침. `HwpxError`는 `DocsTextError`로 감싼다.
- `attachments.extract_text`는 **관대 모드 유지**: 내부에서 `DocsTextError`/예외를 잡고 지금처럼 `""`를 돌려준다(기존 테스트 `tests/test_m3_7_attachments.py` 통과 필수).
- 기존 zip 폭탄 가드 상수(항목 5,000 · 멤버 20MB · 총 100MB)는 그대로 가져간다.

### A2. `core/kb.py`

- `SUPPORTED_EXTS = (".pdf", ".md", ".txt", ".docx", ".xlsx", ".pptx", ".html", ".htm", ".csv", ".hwpx")`
- `extract_path(path: Path) -> str` 신설 후 `index_source`의
  `text = extract_pdf(path) if ext == "pdf" else _decode_text(path.read_bytes())` 한 줄을 `text = extract_path(path)`로 교체.
  - 분기: pdf→`extract_pdf`, md/txt→`_decode_text`, docx/xlsx/pptx→`docs_text.extract_office_text`, html/htm→`extract_html_text`, csv→`extract_csv_text`, hwpx→`docs_text.extract_hwpx_text`.
- 빈 텍스트 스킵 사유: pdf→"이미지 PDF(글자층 없음)"(파트 B에서 OCR 시도 후에도 비면 이 문구), hwpx→"빈 문서" 등 형식별로 사람이 읽을 수 있게.
- `.hwpx` 크기: KB 상한 50MB보다 `hwpx_engine.MAX_FILE_BYTES`(30MB)가 작으므로 30MB 초과 hwpx는 스킵 사유 "30MB 가 넘는 한글 문서".
- `chunk_text(..., markdown=(ext == "md"))` 유지(html은 plain으로 분할).
- `_scan_files`는 수정 불필요(확장자 목록만 넓어지면 됨). `~$`·숨김 파일 스킵 유지.
- 모듈 docstring 첫 줄의 "PDF·MD·TXT" 문구를 새 형식에 맞게 고친다.
- hwpx 처리 중 `HwpxError`/워커 오류는 그 파일만 `error`로 기록하고 나머지 파일 색인은 계속(기존 try/except 구조 활용).

### A3. UI 문구

- `web/kb.js` 17행(page-desc)과 26행(field-hint)의 "PDF·MD·TXT" 나열을 새 형식으로 갱신. 예: `PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX`.
- 스킵 사유 안내 문장에는 "글자층이 없는 스캔 PDF(OCR 불가 시)·손상된 오피스 문서"를 포함.

### A4. 테스트 `tests/test_kb_formats.py` (신규)

- 픽스처는 테스트 안에서 직접 생성(네트워크·외부 파일 금지):
  - docx: `zipfile`로 `word/document.xml`( `<w:p><w:r><w:t>…</w:t></w:r></w:p>` ) 넣은 최소 zip.
  - xlsx: `xl/sharedStrings.xml` + `xl/worksheets/sheet1.xml`(셀 1~2개).
  - pptx: `ppt/slides/slide1.xml`( `<a:p><a:r><a:t>…</a:t></a:r></a:p>` ).
  - html/csv: 문자열 바이트.
  - hwpx: `tests/test_m5_3_hwpx.py`가 쓰는 방식대로 `hwpx_engine.create_from_markdown(...)`로 생성(개발 번들 `build/kordoc-bundle` 사용 — 기존 테스트와 같은 패턴).
- 검증:
  1. 새 형식 7종에서 기대 문자열이 추출된다.
  2. 혼합 폴더 색인 후 `kb.search`(FTS5)가 각 형식 문서를 출처로 찾는다.
  3. 손상 zip·빈 html·암호 zip·빈 hwpx → `error`/`skipped` 사유가 한국어로 남는다.
  4. 기존 증분 색인 테스트(`tests/test_kb.py::test_reindex_replaces_only_changed_files_and_drops_deleted`)가 그대로 통과한다.
  5. `attachments.extract_text` 회귀: 기존 테스트 통과 + 손상 zip에서 예외 없이 `""`.
  6. `web/kb.js`에 새 확장자 문구가 들어 있다(정적 문자열 검사).

---

## 3. 파트 B — OCR (스캔 문서·이미지 글자 추출)

### B1. `core/ocr.py` (신설)

- `available() -> str | None`: 백엔드 이름 `"windows"` / `"rapidocr"` / `None`을 **캐시**해 돌려준다.
  - Windows 판정: `sys.platform == "win32"` + `powershell.exe`(없으면 `pwsh`) 존재 + WinRT OCR 언어 확인. 확인 자체가 느리면 첫 사용 시점까지 미룬다(지연 판정).
  - rapidocr 판정: `importlib.util.find_spec("rapidocr") is not None`.
- `image_to_text(raw: bytes, suffix: str = ".png", *, timeout: float = 20.0) -> str`
  - 임시 파일(`tempfile`)에 원본 바이트 기록 → WinRT OCR 실행 → 텍스트 반환 → 임시 파일 삭제.
  - 실패·타임아웃·백엔드 없음 → `""`(예외 금지).
- `pdf_to_text(path: Path, *, max_pages: int = 20, timeout: float = 120.0) -> str`
  - Windows 백엔드: WinRT `Windows.Data.Pdf`로 앞 `max_pages`페이지만 렌더 → 페이지별 OCR → 페이지 사이 빈 줄로 합침.
  - rapidocr 백엔드: `pypdfium2`도 import 가능할 때만 렌더 후 OCR. 없으면 `""`.
- WinRT 스크립트는 파이썬 문자열 상수로 두고(패키징 datas 변경 없음) 임시 `.ps1` 파일로 기록해 실행:
  - `powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -File <임시.ps1> <인자…>`
  - stdout는 UTF-8 JSON 1줄(`[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`), 결과 텍스트는 JSON 문자열로만 출력.
  - `subprocess.run(..., timeout=..., creationflags=CREATE_NO_WINDOW)` — 콘솔 창이 뜨지 않게. Windows가 아니면 즉시 `""`.
  - WinRT 비동기 호출은 `System.Runtime.WindowsRuntime`의 `AsTask` 헬퍼로 동기 대기(파워셸 5.1 호환). 이미지: `StorageFile` → `BitmapDecoder` → `SoftwareBitmap` → `OcrEngine.TryCreateFromLanguage("ko")`(없으면 `TryCreateFromUserProfileLanguages()`). PDF: `PdfDocument.LoadFromFileAsync` → `GetPage(i)` → `RenderToStreamAsync` → `BitmapDecoder` → OCR.
- OCR 결과는 `secrets.redact.redact` 불필요(첨부 원문 텍스트와 같은 등급으로 DB `text_content`에 저장).

### B2. `core/attachments.py` 연동

- `save_upload` 이미지 분기: `ocr.enabled`이고 `ocr.available()`이 있으면 `ocr.image_to_text(raw, suffix=...)` 시도 → 성공 시 `text_content = text[:cfg["max_file_chars"]]`, `chars`, `truncated` 채움. 실패/미가용이면 지금처럼 `None, 0, False`.
  - **`build_content`/`history_messages`(비전 이미지 파트)는 손대지 않는다** — OCR 텍스트는 비전 미지원 모델·검색·요약용 보조.
- PDF: `save_upload` 파일 분기에서 `subtype == "pdf"`이고 `_pdf_text` 결과가 비거나 매우 짧으면(기준 40자) OCR 시도.
  - `extract_text(subtype, raw, max_chars)` 시그니처를 억지로 바꾸지 말고, `save_upload`에서 OCR 텍스트를 합치거나 `extract_text(..., allow_ocr=True)` 같은 기본값 인자를 추가한다(기존 호출부·테스트 호환 우선).
- `notice`: OCR로도 글자가 없을 때만 기존 "PDF 에서 글자를 찾지 못했어요…" 표시. OCR 성공 시 notice 없음.
- `_pdf_text`의 300페이지 상한 유지.

### B3. `core/kb.py` 연동

- `extract_pdf`가 빈 문자열이면(스캔 PDF) `ocr.enabled`일 때 `ocr.pdf_to_text(path, max_pages=ocr.max_pages)` 시도 → 글자가 있으면 사용, 없으면 기존 skipped "이미지 PDF(글자층 없음)".
- `ocr.enabled`·`ocr.max_pages`는 `repo.get_setting(conn, key, 기본값)`으로 읽는다(`extract_path`에 conn/ocr 설정 전달 경로를 만든다 — `index_source`에서 읽어 인자로 넘기는 방식 권장).

### B4. 설정 키·화면

- `api/routes_settings.py`: `USER_SETTING_KEYS`에 `"ocr.enabled"`, `"ocr.max_pages"`; `BOOL_SETTING_KEYS`에 `"ocr.enabled"`; `NUMBER_SETTING_KEYS`에 `"ocr.max_pages"`. `ocr.max_pages`는 **1~100 밖이면 422**가 되도록 `routes_settings.py`의 숫자 검증부에 키별 범위 검사(최소 1·최대 100)를 추가한다(기존 다른 키의 검증 동작은 바꾸지 않는다).
- `web/settings.js` 개발자 모드 목록에 두 키 추가(라벨 예: `이미지·스캔 PDF 글자 추출(OCR)`, `OCR 최대 페이지`).
- `tests/test_m4_5.py::test_m45_setting_key_partition_is_121`: v0.5 키를 빼는 기존 방식 그대로 `v050_keys` 옆에 새 키 2개도 제외해 121/122 단언이 계속 통과하게 갱신.

### B5. 테스트 `tests/test_ocr.py` (신규)

- 실제 PowerShell·WinRT를 호출하지 않는다(백엔드 함수 monkeypatch).
- 검증:
  1. `ocr.available()` 백엔드 선택(가짜 `find_spec`·플랫폼·which 조합) — windows 우선, 없으면 rapidocr, 없으면 None.
  2. 이미지 첨부 업로드 시 `text_content`·`chars`·`truncated`가 채워진다(가짜 `image_to_text`).
  3. OCR 미가용이면 기존처럼 이미지 `text_content`는 None.
  4. 스캔 PDF 첨부(빈 `_pdf_text` + 가짜 `pdf_to_text`) → 텍스트 저장·notice 없음.
  5. OCR 결과도 비면 skipped 사유 "이미지 PDF(글자층 없음)" 유지(KB), 첨부 notice 유지.
  6. `ocr.max_pages`가 `pdf_to_text` 호출 인자로 전달된다. `ocr.enabled=false`면 OCR 함수가 호출되지 않는다.
  7. WinRT 스크립트 문자열 정적 검사: `Windows.Media.Ocr`·`Windows.Data.Pdf`·UTF-8 콘솔 설정·`CREATE_NO_WINDOW`·타임아웃 인자 존재.
  8. 설정 API: 두 키 PUT/GET 검증·저장·`ocr.max_pages` 0/101 → 422.

### B6. 수동 확인 (PROGRESS에 결과 기록)

- 한국어 Windows 11에서 (a) 글자가 있는 스크린샷 PNG를 첨부 → 응답의 `chars > 0`인지 (b) 스캔 PDF 1~2쪽을 KB에 넣고 검색되는지. 실패하면 사유(한국어 OCR 언어 팩 없음 등)를 솔직히 기록. **안 되면 된다고 보고하지 않는다.**

---

## 4. 파트 C — 외부 도구 진단 (doctor)

### C1. `core/doctor.py`

- 헬퍼 `_external_tools()`: CLI는 `shutil.which(name)`, 파이썬 모듈은 `importlib.util.find_spec(name) is not None`(import 실행 금지). 대상은 D9 목록 그대로.
- `local_checks` 끝에 `_check("external_tools", "외부 도구(선택)", True, detail, level=...)` 추가.
  - 모두 있으면 `level="ok"`, detail `"모두 있음"`.
  - 일부 없으면 `level="warn"`, detail `"설치됨 N/M · 없음: gh, ffmpeg …"`(최대 몇 개만 나열하고 나머지는 "외 N개").
  - **`ok`는 항상 True** — 기존 "허용 폴더" warn과 같은 방식으로 overall `ok`를 유지.
- `/api/doctor` 응답 형태는 그대로(체크 1개 추가). `web/settings.js` 진단 렌더러가 새 체크를 자동 표시하는지 확인(필요한 변경 없으면 그대로).

### C2. 테스트 `tests/test_doctor_tools.py` (신규 또는 `tests/test_health.py` 보강)

- `shutil.which`·`importlib.util.find_spec` monkeypatch:
  1. 일부만 설치 → detail에 "없음: …" 포함·`level="warn"`.
  2. 전부 설치 → "모두 있음"·`level="ok"`.
  3. 아무것도 없어도 `run()`의 overall `ok`가 유지된다.
  4. check `id == "external_tools"`·label 존재, 기존 check 목록 불변.

---

## 5. 파트 D — v0.5.0 릴리스 + 소개 페이지 갱신

> A~C가 끝나고 전체 테스트가 통과한 상태에서 한 번에 진행한다. **D-1 → D-9 순서 고정.**

### D-1. 릴리스 노트 `docs/RELEASE-0.5.0.md` (신규)

- 한국어 불릿, 이모지 없음, 기존 `docs/RELEASE-0.3.1.md` 톤. 포함할 내용:
  - **v0.5 기능**: Google Gemini 무료 키 1분 시작 마법사(클립보드 감지·마스킹 확인·모델 자동 선택) / 같은 키 안에서 더 가벼운 모델로 자동 폴백(429·일시 오류) + 429 한국어 안내 / 첫 화면 '바로 시켜보기' 추천 카드 4종 / 소개 페이지 모바일 접속 안내.
  - **확장 1차**: 내 자료(지식 베이스) 입력 형식 `.docx .xlsx .pptx .html .csv .hwpx` 추가 / 이미지·스캔 PDF 글자 추출(Windows 내장 OCR, 없으면 건너뜀) / 설정 › 진단에 '외부 도구(선택)' 점검.
  - 테스트 수(실측), 데이터 폴더·기존 설정 호환(마이그레이션 없음).

### D-2. 버전 문자열 일괄 갱신 (0.4.0 → 0.5.0)

| 파일 | 위치 | 변경 |
|---|---|---|
| `pyproject.toml` | `version = "0.4.0"` | `"0.5.0"` |
| `src/broccoli/__init__.py` | `__version__ = "0.4.0"` | `"0.5.0"` |
| `src/broccoli/config.py` | `APP_VERSION = "0.4.0"` | `"0.5.0"` |
| `src/broccoli/web/index.html` | `<div class="side-foot">v0.4.0</div>` | `v0.5.0` |
| `src/broccoli/web/index.html` | 모든 스크립트·CSS `?v=`(현재 `-splash`·`-v040`·`-v050` 혼재) | 전부 `?v=20261217-v050` (D14) |
| `src/broccoli/web/settings.js` | 기본값·표시 4곳(1550·1556·1630·2204행 부근 `"0.4.0"` / `v0.4.0`) | `0.5.0` / `v0.5.0` |
| `packaging/installer.iss` | `#define AppVersion "0.4.0"` · `VersionInfoVersion=0.4.0.0` | `"0.5.0"` · `0.5.0.0` |
| `docs/landing/index.html` | 다운로드 href 3곳(63·77·606행 부근) + 파일명 문구(602·606행) + 히어로 태그(77행 `v0.4.0`) | `Broccoli-Setup-0.5.0.exe` · `v0.5.0` |
| `docs/landing/README.md` | `0.4.0`·`122`·`109` | `0.5.0`·`126`·`113` |
| `README.md` | "지금 상태" 절(헤더·버전·테스트 수·도구/설정 수·설치 파일 링크·현재 단계) | 최신 실측으로 정리(아래) |

- `README.md` "지금 상태"는 낡아 있다(현재 M5-3·590 passed·Setup 0.1.0 표기) → 헤더를 `## 지금 상태 (v0.5.0)`으로, v0.5 기능 4종 + 확장 1차 3종을 앞에 두고, 테스트 수(실측)·내장 도구 31종·설정 키 126개·DB 스키마 v11·스킬 40개·Setup 0.5.0 링크로 갱신. 기존 M5-1~3 설명은 짧게 유지.

### D-3. 랜딩 숫자·문구 (`docs/landing/index.html`)

| 위치(행 부근) | 현재 | 변경 |
|---|---|---|
| 84 | `<strong>29개</strong><span>내장 도구</span>` | `31개` |
| 85 · 325 · 328 · 359 · 615 | `122개` | `126개` |
| 354 | `나머지 107개 키` | `나머지 113개 키` |
| 361 | `aria-label="전체 122개 중 일반 13개, 개발자 전용 109개"` | `전체 126개 중 일반 13개, 개발자 전용 113개` |
| 362 | `개발자 모드 전용 107개` | `개발자 모드 전용 113개` |
| 606 | `(Windows 64비트 · 49.7 MB)` | 빌드 후 실측 크기(`D-4`에서 확정) |
| 545 부근 KB 불릿 | `‘내 자료(지식 베이스)’의 색인도 내 PC 폴더에만 만들어요.` | 뒤에 한 줄: `PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX까지 색인하고, 글자층 없는 스캔 PDF는 이 PC의 Windows OCR로 읽어요.` |

- "핵심 11개 설정만" 문구는 그대로 둔다(일반 13 = 핵심 11 + 브라우저 + 화면 모드).
- 새 섹션·새 이미지·스크린샷 재촬영·영상 재렌더는 하지 않는다.
- `docs/landing/README.md`의 "숫자·목록의 출처" 절도 위 숫자(126·13·113·0.5.0)에 맞춘다.

### D-4. 테스트 갱신 + 전체 실행 + 빌드

- 버전·자산 태그를 단언하는 테스트를 갱신(값은 `"v0.5.0"`·`"?v=20261217-v050"` 또는 `__version__` 기반):
  - `tests/test_audit_fixes.py` (`v0.4.0` 2곳, `chat.js?v=20261217-splash`)
  - `tests/test_m5_2_browser.py` 869·873 (`v0.4.0`, `chat.js?v=20261217-splash`)
- `tests/test_packaging.py`와 `tests/test_v0_5_web.py`의 랜딩 다운로드 링크 검사는 `__version__` 기반이라 버전 갱신 후 자동 통과해야 한다 — 반드시 확인.
- 전체 `pytest -q` → **exit 0** (신규 테스트 포함 수 기록).
- 빌드: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Installer`
  - 성공 시 `dist/Broccoli/Broccoli.exe` · `dist/Broccoli-portable-0.5.0.zip` · `dist/Broccoli-Setup-0.5.0.exe` 크기(MB, 바이트) 기록.
  - ISCC 미설치로 실패하면 `winget install --id JRSoftware.InnoSetup -e` 시도, 그래도 안 되면 보고 후 중단.
  - 빌드 실패 시 테스트를 깨뜨려 통과시키지 말고 실패 로그를 보고한다.
- 빌드 후 `docs/landing/index.html` 606행의 설치 파일 크기 문구를 **실측 MB**로 갱신.

### D-5. EXE 스모크

- 임시 데이터 폴더 + 고정 토큰:
  `BROCCOLI_TOKEN=smoke0v5 BROCCOLI_DATA_DIR=<임시폴더> dist\Broccoli\Broccoli.exe --no-window --port 8798`
- 확인(모두 실제 응답으로):
  1. `GET /api/health` → `"version":"0.5.0"` (토큰 없이도 200)
  2. `Authorization: Bearer smoke0v5`로 `GET /api/skills` → 40개
  3. `GET /api/doctor` → `checks`에 `external_tools` 존재
  4. `PUT /api/settings` `{"ui.mode":"developer"}` → 200 후 `PUT /api/settings` `{"ocr.enabled": false, "ocr.max_pages": 10}` → 200, `GET /api/settings`의 `settings`에 두 키가 반영(일반 모드 GET은 3키만 돌려주므로 개발자 모드로 확인)
  5. 정적 `GET /fonts/NemoBandeut-Regular.ttf` → 200
- 끝나면 프로세스 종료 + 임시 폴더 삭제. 실패하면 빌드/스모크 결과를 그대로 보고하고 D-6으로 넘어가지 않는다.

### D-6. GitHub Release

- `gh release create v0.5.0 dist/Broccoli-Setup-0.5.0.exe -R KIMROTT/bro_coli --title "브로, 콜리 v0.5.0" --notes-file docs/RELEASE-0.5.0.md --latest`
- 자산은 Setup exe 1개(0.4.0과 동일). 실패 시 `gh release delete v0.5.0 -R KIMROTT/bro_coli --yes` 후 원인 보고.
- 릴리스 노트 첫 줄은 `# 브로, 콜리 v0.5.0`.

### D-7. 소개 페이지 반영 (공개 저장소 `KIMROTT/bro_coli`)

- 공개 저장소 `main` 루트 구성은 `index.html` · `README.md` · `assets/` 뿐이다(앱 소스·docs·테스트 금지).
- 임시 클론(`gh` 자격증명 사용, `git -c core.autocrlf=true`) → `docs/landing/index.html`을 루트 `index.html`로 복사(변경된 asset이 있으면 `assets/`에도) → 커밋 → `main` 푸시.
- 공개 README.md는 버전 문자열이 없으므로 필수 변경 아님. 새 기능 한 줄(KB 형식·OCR) 추가는 선택 — 넣는다면 `assets/shots` 등 기존 이미지 참조를 깨뜨리지 않게.
- 커밋 메시지 예: `landing: v0.5.0 다운로드 링크·설정 126개·도구 31개·KB 형식/OCR 안내`.

### D-8. 라이브 검증 (실측만 보고)

1. `gh release view v0.5.0 -R KIMROTT/bro_coli --json tagName,name,isLatest,assets --jq '{tag:.tagName,name:.name,latest:.isLatest,assets:[.assets[]|{name:.name,size:.size}]}'` → 태그 `v0.5.0`, Latest, 자산 1개 `Broccoli-Setup-0.5.0.exe` 크기 일치.
2. `curl -sIL https://github.com/KIMROTT/bro_coli/releases/latest/download/Broccoli-Setup-0.5.0.exe` → 최종 200 + `Content-Length` = dist 파일 바이트 수.
3. 내려받은 파일(또는 리다이렉트 최종 URL) sha256 == `dist/Broccoli-Setup-0.5.0.exe` sha256.
4. Pages 빌드: `gh api repos/KIMROTT/bro_coli/pages/builds/latest --jq '.status,.commit'` → `built`.
5. 라이브 HTML(`https://kimrott.github.io/bro_coli/`)에 `Broccoli-Setup-0.5.0.exe`(href 3곳 + 문구)·`v0.5.0`·`126개`·`31개`·새 KB 문장 확인. 공개 저장소 `index.html`과 로컬 `docs/landing/index.html`이 `diff --strip-trailing-cr`로 동일함을 확인.
6. `GET https://kimrott.github.io/bro_coli/assets/landing.js` 200(캐시 태그 변경 없음 확인용).
- 하나라도 실패하면 실패 항목과 응답을 그대로 보고한다.

### D-9. 기록 · 커밋 · 최종 보고

- `docs/PROGRESS.md`에 "## v0.5.0 릴리스 (2026-12-17)" 절 추가: 릴리스 범위, 테스트 수(exit 0), 산출물 크기(onedir·portable zip·Setup exe)·sha256, Release URL, 공개 저장소 커밋 해시, Pages `built`, 라이브 확인 결과(링크 3곳·126·31·다운로드 200), 수동 확인(OCR) 결과.
- 소스 저장소(로컬) 커밋 1개: `release: v0.5.0 (Gemini 1분 마법사·자동 폴백 체인·바로 시켜보기 카드·모바일 안내 + KB 형식 확장·스캔 OCR·외부 도구 진단)`. (소스 저장소엔 태그 없음)
- 최종 보고 6줄: ① 테스트 수/exit code ② 산출물 크기 3종 + Setup sha256 ③ Release URL ④ 소개 페이지 커밋·Pages 상태 ⑤ 라이브 다운로드 검증 결과 ⑥ 남은 것(수동 확인 포함).

---

## 6. 완료 기준 (인수 조건)

- [ ] KB가 기존 3형식 + 신규 7형식을 색인·검색함을 테스트로 증명(파트 A)
- [ ] OCR: 백엔드 추상화 + 이미지 첨부·스캔 PDF(첨부·KB) 연동, 미가용/비활성 시 기존 동작 불변(파트 B)
- [ ] `/api/doctor`에 `external_tools` 체크 추가, overall 판정 영향 없음(파트 C)
- [ ] 새 설정 키 2개 저장·조회·검증(`ocr.max_pages` 1~100, 밖이면 422) + 키 파티션 테스트 갱신
- [ ] 버전 문자열 0.5.0 일괄(코드 6곳+설치기+랜딩+README), 자산 `?v=20261217-v050` 통일, 랜딩 숫자(126·13·113·31) 갱신
- [ ] 전체 `pytest -q` **exit 0** (작성 시점 651 + 신규 테스트 수)
- [ ] `dist/Broccoli-Setup-0.5.0.exe` 생성 + EXE 스모크 통과(version 0.5.0 · skills 40 · external_tools · ocr 키 · 폰트 200)
- [ ] GitHub Release `v0.5.0`(Latest, 자산 1개) + `latest/download/Broccoli-Setup-0.5.0.exe` 200 · Content-Length · sha256 일치
- [ ] 소개 페이지 공개 저장소 반영 → Pages `built` → 라이브 HTML에서 `v0.5.0`·Setup 링크 3곳·`126개`·`31개`·KB/OCR 문장 확인
- [ ] `docs/RELEASE-0.5.0.md`·`docs/PROGRESS.md`·`README.md`·`docs/landing/README.md` 기록 완료, 파트별(최종은 6줄) 보고

---

## 7. 이번에 안 하는 것

- 로컬 임베딩·sqlite-vec, 자동 업데이트 **구현**(업데이트 확인 기능만 유지), TTS/STT, 검색 엔진(네이버) 추가, DB·첨부 암호화, 대화 PDF 내보내기, 새 내장 도구 추가
- `.hwp`(구형)·`.doc`·`.xls`·`.ppt` 직접 지원(스캔 OCR은 PDF·이미지만)
- OCR 패키지 번들(RapidOCR 등) — pip 의존 추가 금지
- 버전 0.6.0, Release 자산에 portable zip 추가, 코드 서명, EXE·설치 파일 자동 업데이트
- 랜딩 새 섹션·새 스크린샷·소개 영상 재렌더·OG 이미지 재생성(기존 자산 유지), 공개 저장소에 앱 소스·docs 올리기
- v0.5 작업 트리의 기존 동작 변경(리팩터링은 `docs_text.py`로의 이동과 OCR 연동에 필요한 최소한만)

---

## 8. 붙여넣을 때 쓸 한 줄 (복사용)

> `docs/plan-expansion-p1.md` 읽고 §0부터 시작해. 파트 A → B → C 구현·테스트 후, 파트 D에서 v0.5.0 버전 갱신·전체 테스트·EXE/설치 파일 빌드·EXE 스모크·GitHub Release v0.5.0·소개 페이지 반영·라이브 확인까지 한 번에 진행해. 파트마다(마지막은 최종 결과 6줄) 5줄 이내로 보고하고, 확인하지 못한 건 성공이라고 쓰지 마.
