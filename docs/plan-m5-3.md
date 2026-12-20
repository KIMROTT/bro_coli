# M5-3 계획서 — 차별화 3단계: 한글(.hwpx) 공문서·양식 비서 (한컴오피스 없이 100% 백그라운드)

- **상태**: **완료** (2026-12-17, D1~D16 모두 A안) — 구현·검증·커밋 완료(584 passed · 도구 29종 · 스킬 40개 v6 · 스펙 v1.7)
- **기준선**: 커밋 `d0adfc9` (M5-2) · 전체 테스트 **522 passed** · 내장 도구 **24종** · DB 스키마 **v11** · 사용자 설정 키 **120개** · 기본 스킬 **39개**(번들 v5·동봉 82파일) · 스펙 `docs/00-master-spec-v1.6.md`
- **요청 범위**:
  1. **엔진 & 규칙 통합 비교** — `python-hwpx-automation` 단독 / `hwpx-kit` 단독 / **두 패키지 동시 설치** 세 가지를 실제 설치·용량·충돌까지 확인해 최적안을 정한다.
  2. **핵심 기능 (한컴오피스 없이 100% 백그라운드)** — `.hwpx` 읽기·표/문단 구조 분석 · 기존 양식의 서식(폰트·표·조판)을 깨지 않고 빈칸·표를 채워 **새 파일로 저장**(원본 덮어쓰기 금지) · 양식이 없을 때 표준 템플릿(공문서·보고서·계획서·회의록)으로 새 `.hwpx` 생성 · 구형 `.hwp` 안전 처리/안내.
  3. **규칙 통합** — 행안부 공문 규약(□ ○ - ※), 금액 한글 병기, 제출 전 빈칸·날짜/요일·개인정보 검수 규칙을 충돌 없는 **1세트 도구 + 기본 스킬**로 합친다.
  4. **승인·안전장치** — 파일 생성·수정은 허용 폴더 안에서만, 기존 승인 카드 흐름을 따른다.
  5. **고지·패키징** — `THIRD_PARTY_NOTICES.md` 반영, PyInstaller spec 포함 여부 정리.
- **이번 작업에서 하지 않는 것**: 한컴오피스 COM/자동화(한글 설치 불필요), PDF/PNG 미리보기·렌더(엔진 extras 미설치), `.hwp` 작성·저장, `.hwp→.hwpx` 서식 완전 보존 보장, OCR·스캔 PDF, 웹 편집기·미리보기 화면 신설, 전자서명·결재, Node.js(kordoc) 의존 기능, 참고 저장소 코드 복사, EXE 재포장·배포용 글꼴 교체·Inno Setup(계속 보류).

---

## 0. 한눈에 보는 결론 (A안 권장)

- **엔진은 `python-hwpx-automation==8.3.1` 단독** (+전이 의존성 `python-hwpx 7.3.2`, `lxml 6.2.1`; `pydantic`은 이미 있음). 순수 파이썬으로만 동작하고, 요구 기능 5종을 **전부** 외부 런타임 없이 수행한다(실측).
- **`hwpx-kit`은 단독으로는 요구를 못 채운다** — 새 문서 생성(`generate`)은 외부 `kordoc`(Node.js 18+)를, 구형 `.hwp` 읽기·변환은 한컴오피스 또는 `kordoc`을 요구한다(둘 다 없으면 `COMMAND_FAILED`). 엔진도 구버전 `python-hwpx 2.x`다.
- **두 패키지 동시 설치는 불가** — `hwpx-kit-cli`는 `python-hwpx>=2.24,<3`, `python-hwpx-automation`은 `python-hwpx>=7.3.1,<8`을 요구해 의존성이 정면 충돌한다(`uv pip install` 해석 실패 실측). 강제 설치도 같은 `hwpx` 모듈을 2.x/7.x가 덮어써 불가.
- **도구 5종 추가(24 → 29종)**: 읽기 자동 `hwpx_read`(구조·표·마커 분석) · `hwpx_check`(제출 전 검수) / 승인 카드 `hwpx_fill`(양식 채워 새 파일) · `hwpx_create`(표준 템플릿·Markdown·document_plan으로 새 문서) · `hwpx_convert`(.hwp → .hwpx 사본, 실험적).
- **원본은 절대 안 건드린다** — 출력 경로가 원본과 같으면 거부, 이미 있는 파일은 `이름 (1).hwpx`로 번호를 붙인다(덮어쓰기 옵션 없음). 미채움 칸이 1개라도 있으면 **저장하지 않고** 목록을 보고한다(기본 엄격, `allow_partial=true`일 때만 부분 저장).
- **표준 템플릿 4종을 기본 스킬에 동봉**: `hwpx-docs`(40번째 기본 스킬·번들 v6) + `templates/{gongmun,report,plan,minutes}.hwpx`(동봉 82 → 86파일). 템플릿은 `{{제목}}` 같은 마커가 박힌 `.hwpx`라 `hwpx_fill`/`hwpx_create(template=…)`로 값만 채운다.
- **검수는 한 번에**: 엔진의 공문 표기 lint(번호 위계 `1./가./1)`·`끝.`·붙임·날짜/금액 표기·띄어쓰기 + `doc_type="공문"`이면 두문·결문 구조) + 자체 규칙(`core/hwpx_rules.py`: **□ > ○ > - 위계**, **날짜·요일 실제 달력 대조**, **금액 한글 병기 일치**, 잔존 마커 `{{…}}`·`○○○`·`(예시)`, 개인정보 주민번호·휴대전화·이메일, 빈칸)을 `hwpx_check` 한 번으로 돌린다. 요일·금액 한글은 계산으로만(암산 금지).
- **구형 `.hwp`**: `hwpx_read`·`hwpx_check`는 임시 변환으로 읽어 준다(디스크에 저장 안 함). 양식 채우기(`hwpx_fill`) 입력으로는 받지 않고 "한글에서 `.hwpx`로 저장해 주세요" 안내. 저장이 필요하면 `hwpx_convert`(승인 카드, "서식 완전 보존은 보장하지 않아요" 안내).
- **새 설정 키 0개(120 유지)**. 정책 등급은 `hwpx_read`·`hwpx_check`=읽기 자동, `hwpx_fill`·`hwpx_create`·`hwpx_convert`=쓰기(승인 카드 1장, 세션·영구 허용 없음 — M5-1 이동 도구와 동일). 모든 입출력 경로는 `fs.resolve_path`로 **허용 폴더 안에서만**.
- **패키징**: `pyproject.toml`에 `python-hwpx-automation==8.3.1` 정확 고정, `packaging/broccoli.spec`에 `collect_all('hwpx_automation')`·`collect_all('hwpx')` 추가. 추가 용량은 언패킹 기준 **약 26MB**(hwpx 11 + lxml 10 + hwpx_automation 5; pydantic 계열은 이미 포함) → EXE 폴더 49→약 75MB, zip 22.5→약 33~36MB **예상**(빌드는 보류, 재포장 때 실측). `THIRD_PARTY_NOTICES.md`에 Apache-2.0·BSD-3-Clause 고지 절 추가.
- **알아 둘 것**: PyPI 최신은 8.3.1(2026-12-09)이고 GitHub main은 8.3.2(+`template` 모듈)다. 이번엔 PyPI 8.3.1로 고정하고, 8.3.2 배포 후 업그레이드를 검토한다.

### 결정 요약 (D1~D16)

| 번호 | 결정 | A안 (권장) | B안 | 권장 |
|---|---|---|---|---|
| D1 | **엔진 선택** | `python-hwpx-automation==8.3.1` 단독 (+`python-hwpx 7.3.2`·`lxml 6.2.1`) | `hwpx-kit-cli==0.13.1` 단독 (+`python-hwpx 2.29.2`·`python-docx`·`openpyxl`) | **A** |
| D2 | **도구 구성 (5종, 24→29)** | `hwpx_read` · `hwpx_check` · `hwpx_fill` · `hwpx_create` · `hwpx_convert` | 4종(`hwpx_convert`를 `hwpx_create`의 옵션으로 흡수) | **A** |
| D3 | `hwpx_create` 생성 방식 | 3모드: **표준 템플릿+값** / **Markdown**(`from_markdown`) / **document_plan**(JSON) | 표준 템플릿+값만 | **A** |
| D4 | 양식 채우기 대상 지정 | **3방식 자동**: `values`(표 라벨 자동) + `{{마커}}` 자동(placeholder 타깃) + `cells`(표 좌표 명시) | `values` 라벨 자동만 | **A** |
| D5 | 미채움 칸 처리 | **기본 엄격**: 미해결 칸이 1개라도 있으면 저장하지 않고 목록 보고(`allow_partial=true`일 때만 부분 저장) | 채울 수 있는 것만 저장 | **A** |
| D6 | 출력 파일 규칙 | 원본=출력 **거부** · 이미 있는 출력은 `이름 (1).hwpx` 번호 붙이기 · **덮어쓰기 옵션 없음** | 출력이 있으면 오류로 중단 | **A** |
| D7 | 표준 템플릿 | **4종**: 공문서(`gongmun`) · 보고서(`report`) · 계획서(`plan`) · 회의록(`minutes`) | 2종(공문서·보고서) | **A** |
| D8 | 템플릿 제작 | 빌드 스크립트(`scripts/build_hwpx_templates.py`)가 엔진으로 **결정론 생성** → `.hwpx` 리포 커밋, 해시 검증 | 손으로 만든 파일 커밋 | **A** |
| D9 | 검수 규칙 통합 | 엔진 `official_lint`(6종+공문 구조) + 자체 규칙(□○-※·요일·금액 병기·잔존·PII·빈칸)을 `hwpx_check` 한 번에 | 자체 규칙만 | **A** |
| D10 | 공문 구조 게이트 | `doc_type="공문"` 옵션일 때만 두문·결문(수신·발신명의·시행·공개구분·`끝.`) **오류** | 문서 유형과 무관하게 항상 검사 | **A** |
| D11 | 구형 `.hwp` | 읽기·검수는 **임시 변환 자동 읽기** / 채우기 입력은 **거부+안내** / `hwpx_convert`로 사본 변환(실험적) | 전부 거부 + 안내만 | **A** |
| D12 | 정책 등급·경로 | read·check=자동 / fill·create·convert=**승인 카드 1장**(세션·영구 허용 없음) · 경로는 허용 폴더+보호 경로 검사 | 외부 경로도 승인 카드로 허용 | **A** |
| D13 | 규칙 모듈 위치 | `core/hwpx_rules.py` 분리(순수 파이썬, 엔진 의존 없음) | `tools/hwpx.py`에 통합 | **A** |
| D14 | 설정 키 | **0개 추가**(120 유지) | `hwpx.enabled` 1개 추가(121) | **A** |
| D15 | 기본 스킬·번들 | `hwpx-docs` 40번째 · 번들 **v6** · 동봉 **86파일**(템플릿 4) · 동봉 상한 300KB→400KB | 스킬 없이 `HARD_RULES`·도구 설명만(39개·v5) | **A** |
| D16 | 패키징·고지·버전 | 버전 정확 고정 `==8.3.1` · spec `collect_all` · `THIRD_PARTY_NOTICES.md` 새 절 · EXE 재포장은 보류(영향만 기록) | 버전 범위 `>=8.3.1,<9` 허용 · 고지 최소 | **A** |

---

## 1. 엔진 & 규칙 통합 비교 (실측: 2026-12-17 · Python 3.14.9 · uv)

임시 venv 3개를 따로 만들어 **실제로 설치하고 실행**한 결과만 적는다(저장소 main shallow clone도 확인).

### 1.1 세 후보 설치·용량 실측

| 후보 | PyPI 버전(배포일) | 의존성 | Python 3.14.9 | 추가 용량(언패킹) | 라이선스 |
|---|---|---|---|---|---|
| **A. python-hwpx-automation 단독** | 8.3.1 (2026-12-09, wheel 1,230KB) · GitHub main 8.3.2 | `python-hwpx>=7.3.1,<8` → 7.3.2 · `pydantic>=2.11,<3`(이미 있음) | ✅ 설치·import OK | **약 26MB** (`hwpx` 11 + `lxml` 10 + `hwpx_automation` 5) · pydantic_core/pydantic 8MB는 앱에 이미 있음 | Apache-2.0 (NOTICE 포함) |
| **B. hwpx-kit 단독** | 0.13.1 (2026-07-22, wheel 90KB) | `python-hwpx>=2.24,<3` → 2.29.2 · `python-docx` 1.2.0 · `openpyxl` 3.1.5 · `pypdf`(이미 있음) | ✅ 설치·CLI OK | **약 19MB** (`lxml` 10 + `hwpx` 5 + `docx` 2 + `openpyxl` 2 + `hwpx_kit` 0.3) | Apache-2.0 |
| **C. 둘 다 동시 설치** | — | — | ❌ **해석 실패(설치 불가)** | — | — |

- 추가로 필요한 기본 패키지: 양쪽 모두 `lxml`(BSD-3-Clause, Windows wheel 제공). 앱 기존 의존성(`pydantic`·`pypdf`·`pillow`)과는 충돌 없음.
- A는 `pydantic`을 쓰고 `pydantic-core`가 이미 앱에 있어 실제 증가는 위 26MB가 전부다. B는 앱에 없는 `python-docx`·`openpyxl`이 추가된다.
- 참고 저장소 **kofic-form**은 MIT 라이선스(LICENSE 파일 확인; GitHub API는 NOASSERTION으로 표시)이지만 **Node.js ≥20** 스킬이다(npm `@rhwp/core`·`kordoc`·`jszip`). 파이썬 앱 의존성으로 넣지 않고 **검수 규칙 아이디어만** 참고한다(§1.4).

### 1.2 핵심 기능 실측 매트릭스 (모두 실제 실행 결과)

| 요구 기능 | A. python-hwpx-automation 8.3.1 | B. hwpx-kit 0.13.1 |
|---|---|---|
| `.hwpx` 읽기·문단/표 구조 분석 | ✅ `HwpxDocument.open()` → `paragraphs`·`tables`(행/셀 텍스트)·`fields`, 문서 지도/아웃라인 핸들러 | ✅ `read`·`outline`·`analyze`·`table-map` (python-hwpx 2.x) |
| 기존 양식 서식 유지 + 빈칸/표 채워 **새 파일** 저장 | ✅ `analyze_form_fill` → `apply_form_fill`: 라벨 `붙임 3` → 셀 자동 매핑(`label-exact`), resolved 1/unresolved 0 → 10,407B 새 파일, `validation.validate_structure/validate_package` OK. 같은 이름 원본 쓰기 거부(`confirm=True` 강제) | ✅ `analyze`→`fill`(필드·`{{마커}}`, 원본 불변 사본) |
| `{{마커}}` 템플릿 채우기 | ✅ 명시 타깃 `{"kind":"placeholder","token":"{{제목}}"}` 3개 → resolved 3 → applied 3 → 7,710B(원본 7,560B 그대로) | ✅ `{{마커}}` 탐지·치환 |
| 새 문서 생성(양식 없을 때) | ✅ `create_document_from_plan(document_plan.v1)` → 10,481B·문단 9·표 2 ✅ `from_markdown(md, style="report")` → 9,719B·표 4 ✅ `HwpxDocument.new()`로 빈 문서부터 | ⚠️ `generate`는 **`kordoc`(Node.js 18+) 필요** → 없으면 `COMMAND_FAILED: kordoc가 필요합니다` (동봉 템플릿 `Default_Template.hwpx` 1개뿐) |
| 공문서 구조(두문·결문·`끝.`) | ✅ `metadata.document_type="공문"` → `official_notice` 프로필(수신/경유·결문 자동) + `official_lint(document_type="공문")` → `missing-sihaeng`·`missing-disclosure`·`missing-balsinmyeongui` 검출. 별지 제1호서식 기안문 합성(`gianmun.py`, clean-room) | ⚠️ `gongmun-format` 스킬 규약 + `inspect`의 `gongmun` 3종(날짜·시각·금액 표기)만 — 구조 게이트 없음 |
| 공문 표기 lint | ✅ `official_lint`: `item-marker-hierarchy`·`end-marker`·`attachment-notation`·`date-notation`·`amount-notation`·`colon-question-spacing` (+공문 구조 5종) | ✅ `inspect`: `residue`/`gongmun`/`pii`/`structure`/`preview` (fixture에서 `date_no_trailing_dot` 검출) |
| 날짜·요일·금액 한글 병기 | ⚠️ lint만(표기 검사) — 변환은 자체 규칙으로 | ✅ `fmt --date 2026-07-10` → `2026.7.10.(금)`, `fmt --amount 12340` → `금12,340원(금일만이천삼백사십원)` / `ilgeum` 스타일 |
| 구형 `.hwp` 읽기 | ✅ `convert_hwp_to_hwpx(hwp, out)` → 13,824B 샘플이 7,439B `.hwpx`로 변환(순수 파이썬) | ❌ `read x.hwp` → `COMMAND_FAILED`: "한글 convert 또는 kordoc(Node) 설치" 안내 |
| 구형 `.hwp` → `.hwpx` 변환 | ✅ 순수 파이썬 | ❌ `convert`는 Windows+한글(pyhwpx) 필요 |
| 외부 런타임 요구 | **없음** | `generate`·`.hwp` 읽기 → Node `kordoc`; `convert`·`export` → 한컴오피스 |

- A의 `template.py`(`inspect_template`/`render_template`)는 8.3.1에는 **없고** GitHub main(8.3.2)에만 있다 → 이번엔 마커를 우리가 직접 찾아 placeholder 타깃으로 넘긴다(실측 동작 확인).
- A의 `analyze_form_fill`은 `input_json`(canonical `hwpx.formfill.v1`)이 **필수**다. 문단의 `{{제목}}`은 라벨 지정(`label:"제목"`)만으로는 미해결(blocked)이고, `target:{kind:"placeholder", token:"{{제목}}"}`로는 해결된다(실측). → `hwpx_fill`이 `{{키}}` 마커를 자동으로 이 타깃 형식으로 바꿔 넘긴다(D4).
- 값에 줄바꿈(`\n`)이 있으면 **한 문단 안의 개행**으로 들어간다(문단이 늘어나지 않음 — 실측). → 공문 본문은 템플릿에 위계별 슬롯(□/○/-/※)을 두고, 긴 원고형 문서는 `markdown`/`plan` 모드로 만든다.
- 절대 경로를 넘기면 `HWPX_AUTOMATION_WORKSPACE_ROOTS` 환경변수 없이 동작함을 확인(상대 경로는 env 필요). 엔진의 `validate_structure`·`validate_package`(mimetype·version.xml·header.xml·section0.xml…)가 저장 검증을 돌려준다.

### 1.3 두 패키지 동시 설치 — 불가 (실측)

```
$ uv pip install python-hwpx-automation==8.3.1 hwpx-kit-cli==0.13.1
error: No solution found when resolving dependencies
  cause: Because hwpx-kit-cli>=0.13.1 depends on python-hwpx>=2.24,<3 and
  python-hwpx-automation>=8.3.1 depends on python-hwpx>=7.3.1,<8, we can conclude
  that hwpx-kit-cli>=0.13.1 and python-hwpx-automation>=8.3.1 are incompatible.
```

- 두 패키지는 같은 `python-hwpx`(import 이름 `hwpx`)의 **서로 겹치지 않는 major**를 요구한다. `--no-deps`로 강제해도 `hwpx` 모듈 파일을 2.x·7.x가 같은 경로에 덮어쓰고(`hwpx-kit`은 2.x 전용 API `list_form_fields`·`replace_text_in_runs` 사용), 어느 한쪽이 깨진다. → **후보 C(동시 사용)는 제외**.

### 1.4 kofic-form — 규칙 아이디어 참고만 (MIT)

- `verify.mjs`의 `checkWeekdays` — `2026. 8. 10.(월)` 같은 **요일 붙은 날짜가 실제 달력과 맞는지** 대조(연도만 복붙한 사고 방지, "2026. 8. 10.은 월요일" 같은 교정 힌트). → `core/hwpx_rules.py`의 `weekday` 검사로 구현(코드 비복사, 아이디어 차용).
- "이전 문서 값 잔존" 검사 — 템플릿을 다른 문서에 복사했다가 남는 옛 값. → 우리는 `hwpx_fill` 후 `hwpx_check`의 `residue`(미채움 `{{…}}`·`○○○`·`(예시)`) 검사로 반영.
- 고지: `THIRD_PARTY_NOTICES.md`에 "규칙 아이디어 참고: kofic-form (MIT)" 한 줄로 출처 표기.

### 1.5 결론 — A안 채택

| 기준 | A. python-hwpx-automation | B. hwpx-kit |
|---|---|---|
| 요구 5종을 순수 파이썬으로 100% | ✅ (생성·변환·채우기·검수·공문 구조 전부) | ❌ (생성·`.hwp`가 Node/한글 필요) |
| 외부 런타임(한컴·Node) | 없음 | `generate`/`.hwp`에 필요 |
| 엔진 최신도·관리 | python-hwpx 7.3.2(2026-12-15), 저장소 72★, main 활발(226모듈) | python-hwpx 2.29.2(구버전), 4★, 2026-07 이후 정체 |
| 추가 용량 | 약 26MB | 약 19MB (7MB 가벼움 — 기능 손실이 더 큼) |
| 라이선스 | Apache-2.0 (NOTICE 포함) | Apache-2.0 |
| 기존 앱/도구와 충돌 | 없음(새 모듈명 `hwpx_automation`·`hwpx`) | 없음 |

→ **A안: `python-hwpx-automation==8.3.1` 단독** + 자체 규칙 모듈(행안부 □○-※ 위계·요일·금액 병기·잔존·PII·빈칸). `hwpx-kit`의 `fmt`(날짜/금액 변환) 아이디어는 자체 규칙 모듈로 옮긴다(외부 의존 없이 단위 테스트 가능).

---

## 2. 모듈 구성 (신규 4개 + 변경)

| 파일 | 역할 |
|---|---|
| `pyproject.toml` | 의존성 `python-hwpx-automation==8.3.1` 추가(전이: `python-hwpx 7.3.2`·`lxml 6.2.1`; pydantic 계열 기존) |
| **`src/broccoli/core/hwpx_rules.py`** (신규) | 순수 파이썬(엔진 import 없음): ① `amount_to_korean(n)`·`format_amount(n)` → `금12,340원(금일만이천삼백사십원)` ② `gongmun_date(date)` → `2026.7.10.(금)`·`weekday_of()` ③ `check_hierarchy(lines)` — □ > ○ > - 건너뜀/역행, ※ 참고 ④ 텍스트 검수: `check_weekdays`·`check_amount_brackets`·`check_residue`·`check_pii`·`check_blank_labels` |
| **`src/broccoli/core/hwpx_engine.py`** (신규) | 엔진 lazy import 래퍼. `read_structure(path)`·`find_markers(path)`·`fill(...)`·`create_from_template(...)`·`create_from_markdown(...)`·`create_from_plan(...)`·`official_check(path, doc_type)`·`validate_file(path)`·`convert_hwp(path, out)`·`detect_kind(path)`(`hwpx`=zip+`mimetype`/`hwp`=매직 `D0CF11E0`). 엔진 예외 → 한국어 `HwpxError`(코드)로 정규화, 임시 폴더 변환(읽기용)·같은 폴더 `.tmp` → `os.replace` 원자 저장 |
| **`src/broccoli/tools/hwpx.py`** (신규) | 도구 5종 등록 · `fs.resolve_path` 경로 검증 · `ToolSpec.preview`(승인 카드 요약) · `.hwp` 감지·안내 |
| `src/broccoli/tools/__init__.py`·`core/policy.py` | `from . import hwpx`; `READ_TOOLS` += `hwpx_read`·`hwpx_check`; `WRITE_TOOLS` += `hwpx_fill`·`hwpx_create`·`hwpx_convert`; `PATH_WRITE_TOOLS` += 3종; `protected_candidate_paths()`에 3종의 `output` 추가 |
| `src/broccoli/core/prompts.py` | `HARD_RULES` 2~3줄 추가(§7) |
| `src/broccoli/web/chat.js`·`index.html`·`settings.js` | `TOOL_LABELS` 5개(`hwpx_read:"한글 문서 읽기"`, `hwpx_check:"문서 검수"`, `hwpx_fill:"한글 양식 채우기"`, `hwpx_create:"한글 문서 만들기"`, `hwpx_convert:"HWP 변환"`), 자산 `?v=20261217-m53`, 푸터 `v0.1.0 · M5-3` |
| `src/broccoli/skills_bundled/hwpx-docs.md` + `hwpx-docs/templates/*.hwpx` 4개 | 기본 스킬 40번째 + 표준 템플릿 4종(§4) |
| `scripts/build_hwpx_templates.py` (신규) · `scripts/build_skills_bundle.py` · `scripts/check_skills_bundle.py` | 템플릿 결정론 생성·해시 기록 / `BUNDLE_VERSION=6`, `EXPECTED_COUNT=40`, `EXPECTED_SUPPORT_FILES=86`, `SUPPORT_MAX_BYTES` 300KB→400KB, 템플릿 4종 존재·크기·해시 검증 |
| `packaging/broccoli.spec` | `collect_all('hwpx_automation')`·`collect_all('hwpx')` + hiddenimports, 주석 `40개(매니페스트 v6)` |
| `THIRD_PARTY_NOTICES.md` | 새 절 "한글(HWPX) 문서 엔진"(§8) |
| `tests/test_m5_3_hwpx.py` · `tests/fixtures/border_3d.hwp` | 신규 테스트 + `.hwp` 픽스처(§9) |

---

## 3. 도구 5종 설계 (24 → 29종)

### 3.1 정책 등급 표

| 도구 | 등급 | 승인 | 하는 일 |
|---|---|---|---|
| `hwpx_read` | 읽기 자동(`READ_TOOLS`) | 없음 | 문서 구조·표·마커·텍스트 읽기(수정 안 함) |
| `hwpx_check` | 읽기 자동(`READ_TOOLS`) | 없음 | 제출 전 기계 검수(수정 안 함) |
| `hwpx_fill` | 쓰기(`WRITE_TOOLS`) | **카드 1장** | 양식에 값 채워 **새 `.hwpx`** 저장 |
| `hwpx_create` | 쓰기(`WRITE_TOOLS`) | **카드 1장** | 표준 템플릿·Markdown·plan으로 새 `.hwpx` 생성 |
| `hwpx_convert` | 쓰기(`WRITE_TOOLS`) | **카드 1장** | `.hwp` → `.hwpx` 사본 변환(실험적) |

- 세션 허용·영구 허용 옵션 없음(M5-1 이동 도구와 동일: 항상 카드 1장). 자율 모드 자동 허용, 읽기 전용 모드 거부.
- `fs.resolve_path(ctx, raw, must_exist=True / write=True)`로 모든 경로 검증 — **허용 폴더 밖 거부**. 동봉 템플릿은 데이터 폴더 `skills/` 읽기 루트(기존 `skills/…` 규칙)에서만 읽는다.
- 보호 파일: `PATH_WRITE_TOOLS`·`protected_candidate_paths`에 `hwpx_fill`/`hwpx_create`/`hwpx_convert`의 `output` 경로를 넣어 **보호 경로 출력 DENY**(예: `.env`, 키 파일 등 기존 `PROTECTED_FILE_NAMES` 규칙 그대로).

### 3.2 `hwpx_read(path, include_text=true, max_chars=6000, tables="summary")` — 읽기

- 반환(JSON):

```json
{"file": "…/신청서.hwpx", "kind": "hwpx", "converted_from": null,
 "summary": {"paragraphs": 14, "tables": 2, "chars": 812, "markers": ["제목", "성명"]},
 "markers": [{"key": "제목", "where": "paragraph:0"}],
 "tables": [
   {"index": 0, "rows": 4, "cols": 2, "header": [["항목", "내용"]],
    "cells": [["성명", ""], ["소속", ""], ["연락처", ""]], "empty_cells": [{"row": 1, "col": 1}, …]},
   {"index": 1, "rows": 3, "cols": 3, "cells": [["구분", "기간", "내용"], …], "empty_cells": []}],
 "paragraphs": [{"i": 0, "text": "□ 사업 개요"}, …],
 "text": "…(include_text=true, max_chars 상한)…"}
```

- `tables="summary"`는 각 표의 행/열 수 + 머리행 + 빈칸 좌표 + 셀 텍스트(각 40자 말줄임), `"full"`은 전체 셀. 문단은 빈 문단 제외. `.hwp`면 자동 임시 변환해 같은 형식 반환 + `converted_from:"hwp"`.
- 구조 분석은 `hwpx.HwpxDocument.open()`의 `paragraphs`·`tables`(행·셀 텍스트)에서, 마커는 본문·표 셀 전체에서 `{{...}}` 정규식으로 찾는다.

### 3.3 `hwpx_fill(path, output, values={}, cells=[], allow_partial=false, allow_fuzzy=true)` — 양식 채우기

- **대상 지정 3방식 자동(D4)**:
  1. `{{키}}` 마커 — 문서에 `{{키}}`가 있고 `values`에 `키`가 있으면 → `target:{"kind":"placeholder","token":"{{키}}"}`로 자동 지정(실측 동작).
  2. `values`(라벨) — 표의 "라벨 칸 옆(오른쪽)·아래" 빈 칸을 엔진 `label-path`로 찾음(실측: `붙임 3` → 오른쪽 셀 `label-exact`).
  3. `cells` — `[{"table":0,"row":1,"col":1,"value":"홍길동"}]`로 좌표 직접 지정(`target:{"kind":"cell","table_index":0,"row":1,"col":1}`).
- **흐름**: `analyze_form_fill`(변경 없음) → 미해결이 1개라도 있으면 **저장하지 않고** `{blocked:true, unresolved:[{key,label,value_len}], resolved:[…]}` 반환(기본 엄격; `allow_partial=true`면 해결된 것만 저장하고 `unresolved`를 함께 반환) → `apply_form_fill(confirm=True, destination≠source)` → 엔진 `validate_structure`·`validate_package` → **원본 sha256 불변 재확인** → 반환:

```json
{"output": "…/신청서_채움.hwpx", "blocked": false, "filled": 3, "unresolved": [],
 "applied": [{"key": "붙임 3", "label": "붙임 3", "cell": [0, 0, 1], "value_len": 2, "confidence": "label-exact"}],
 "validation": {"validate_structure": {"ok": true}, "validate_package": {"ok": true}},
 "source_unchanged": true, "notes": ["값에 줄바꿈이 있으면 한 문단 안의 개행으로 들어갑니다."]}
```

- `allow_fuzzy=true`: 정확 일치(`label-exact`) 우선, 부족분만 엔진 fuzzy 매칭(결과에 `confidence` 표시). fuzzy로도 못 찾으면 미해결.
- 원본 경로 = 출력 경로 → 오류. 출력이 이미 있으면 `이름 (1).hwpx` 자동 번호(§4 안전 규칙과 같은 헬퍼).
- `.hwp` 입력 → 거부 + "양식의 서식을 그대로 보존하려면 한글에서 **다른 이름으로 저장 → 한글 문서(*.hwpx)** 로 저장한 뒤 다시 시도해 주세요." (읽기만 원하면 `hwpx_read`).

### 3.4 `hwpx_create(output, template=None, values=None, markdown=None, style="report", plan=None)` — 새 문서 생성

정확히 하나의 모드만 지정(둘 이상/없음 → 인자 오류).

| 모드 | 인자 | 처리 |
|---|---|---|
| 표준 템플릿 | `template`(이름 `gongmun`\|`report`\|`plan`\|`minutes` 또는 템플릿 `.hwpx` 경로) + `values` | 동봉(또는 사용자가 고친) 템플릿 **사본**에 `hwpx_fill` 흐름으로 값 채움 → `output` |
| Markdown | `markdown`(원고 문자열) + `style`(`report` 기본 \| `plain`) | 엔진 `from_markdown(md, style=…)` → `output` (실측: report 9,719B·표 4개) |
| document_plan | `plan`(`hwpx.document_plan.v1` JSON: `title`·`design`·`blocks`[heading·paragraph·bullets·table·summary·metrics·steps·gantt·budget·comparison·page_break]·`metadata.document_type`) | 엔진 `create_document_from_plan(plan)` → `output`. `metadata.document_type="공문"`이면 두문(수신)·결문(발신명의·시행·공개구분) 자동·공문 lint 적용(실측) |

- 템플릿 이름 → `<데이터 폴더>/skills/hwpx-docs/templates/<이름>.hwpx`(번들 시드, 사용자가 편집·교체 가능). 없는 템플릿 이름이면 "사용 가능한 템플릿: gongmun, report, plan, minutes" 안내.
- 템플릿 모드에서 값이 일부 비면 `hwpx_fill`과 같은 엄격 규칙(미해결 있으면 미저장) + 슬롯 목록을 `unresolved`로 반환.
- 결과 파일은 생성 후 엔진 `validate_structure`·`validate_package` 통과해야 남긴다(실패 시 삭제·오류).

### 3.5 `hwpx_check(path, checks=None, doc_type=None)` — 제출 전 검수

기본 `checks` = 아래 8종 전부. 각 검사는 `issue{check, code, severity, message, context}`를 낸다. **`pass = error가 0개`**.

| check | 규칙 | 심각도 | 출처 |
|---|---|---|---|
| `structure` | 패키지·XML 구조 무결성(엔진 `validate_structure`·`validate_package`) | error | 엔진 |
| `official` | 엔진 `official_lint`: `item-marker-hierarchy`(1.·가.·1)·가)·(1)·(가) 체계), `end-marker`(`끝.`), `attachment-notation`(`붙임 1. … 1부.`), `date-notation`(하이픈·0채움 날짜), `amount-notation`, `colon-question-spacing`. `doc_type="공문"`이면 `missing-susin`·`missing-balsinmyeongui`·`missing-sihaeng`·`missing-disclosure`·`missing-end-marker` 추가(실측 코드) | warning / 공문 구조는 error | 엔진 |
| `hierarchy` | **행안부 글머리 위계 □ > ○ > -** — 상위 없이 `○`·`-` 시작(건너뜀), `□` 다음 바로 `-`, `-` 뒤 `○`로 역행. `※`는 참고라 예외(어느 단계든 허용) | error | 자체 |
| `weekday` | 문서 안 `YYYY. M. D.(요일)`·`YYYY. M. D.`의 요일이 **실제 달력**과 다르면 error("2026. 7. 10.은 금요일입니다"), 날짜 뒤 요일 누락은 warning, `2026-07-10`·`2026. 07. 10.` 표기는 warning | error / warning | 자체 |
| `amount` | 숫자 금액(`4자리 이상 + 원`)에 `금…원(금…원)` 병기가 없으면 warning(공문이면 error), 병기 한글이 숫자와 다르면 error(`amount_to_korean`로 재계산 비교), `금 12,340원` 처럼 띄어쓰기 warning | error / warning | 자체 |
| `residue` | `{{…}}` 마커, `○○○`·`□□□`·`△△△`, `(예시…)`, `← 해당 시` 안내문 잔존 | error | 자체 |
| `pii` | 주민등록번호(`######-#######`), 휴대전화(`01x-####-####`), 이메일 — **마스킹된 문맥만** 보고 | warning | 자체 |
| `blank` | 빈 표 셀(머리행 제외), `성명:`·`제목:`·`일시:` 등 라벨 뒤 빈칸 | warning(error 아님 — 빈칸이 정상인 양식도 있음) | 자체 |

- 출력:

```json
{"file": "…/계획서.hwpx", "pass": false, "errors": 2, "warnings": 1,
 "checks_run": ["structure","official","hierarchy","weekday","amount","residue","pii","blank"],
 "issues": [
   {"check": "weekday", "code": "weekday-mismatch", "severity": "error",
    "message": "2026. 7. 10.(금)의 요일이 실제와 달라요 — 2026. 7. 10.은 금요일입니다.",
    "context": "추진 일정: 2026. 7. 10.(목) …", "where": "paragraph:6"},
   {"check": "residue", "code": "residue-marker", "severity": "error", "message": "채우지 않은 마커 {{담당}}", "context": "담당: {{담당}}", "where": "table:0 r2c1"}],
 "summary": {"official": "공문 아님", "hierarchy": "ok", "weekday": "1건"}}
```

- 텍스트는 `hwpx_read`와 같은 방식으로 문단·표 셀 전체를 이어 붙여 검사(위치 표기 `paragraph:i` / `table:t rRcC`). `.hwp`면 임시 변환 후 검사.

### 3.6 `hwpx_convert(path, output)` — `.hwp` → `.hwpx` 사본 (실험적)

- 입력이 `.hwpx`(zip+`mimetype`=HWPX)면 오류("이미 한글 문서(.hwpx)예요 — 변환이 필요 없어요"). `.hwp`(매직 `D0CF11E0`)만 변환. 엔진 `convert_hwp_to_hwpx(path, output)` → 새 파일. 결과에 "구형 한글 문서를 변환했어요. 일부 서식·개체가 달라질 수 있으니 한글에서 열어 확인해 주세요." 안내 + `validate_structure`/`validate_package`.
- 출력 규칙은 §4와 동일(원본=출력 거부·존재 시 번호·허용 폴더·승인 카드 1장).

---

## 4. 표준 템플릿 4종 (동봉 `skills/hwpx-docs/templates/`)

`scripts/build_hwpx_templates.py`가 엔진 `HwpxDocument` API로 **결정론 생성**한다(재실행 시 동일 바이트). 각 템플릿에 `{{키}}` 마커를 박고, `hwpx_fill`은 마커를 placeholder 타깃으로 자동 지정한다.

| 파일 | 용도·골격 | 마커(예시) | 크기 목표 |
|---|---|---|---|
| `gongmun.hwpx` | **공문서(기안·시행문)** — 수신/(경유)/제목, 본문 `□ {{대항목1}}` → ` ○ {{중항목1}}` → `  - {{소항목1}}` → `   ※ {{참고1}}` 위계 2블록, `붙임`, `끝.`, 결문(발신명의·시행일·담당부서·담당자·연락처) | 수신, 경유, 제목, 대항목1, 중항목1, 중항목2, 소항목1, 참고1, 대항목2, 중항목3, 소항목2, 붙임, 발신명의, 시행일, 담당부서, 담당자, 연락처 (17) | ≤ 25KB |
| `report.hwpx` | **보고서** — 제목·부제·작성일·작성부서·요약 상자·본문 절 4개(추진배경/추진내용/기대효과/향후계획)·붙임·참고 | 보고서명, 부제, 작성일, 작성부서, 요약, 추진배경, 추진내용, 기대효과, 향후계획, 붙임, 참고 (11) | ≤ 25KB |
| `plan.hwpx` | **계획서** — 사업명·기간·목표·추진배경·세부계획 3·일정표(라벨 2열: `추진 일정`\|`{{일정}}` 등)·예산표(라벨 칸)·기대효과·담당 | 사업명, 기간, 목표, 추진배경, 세부계획1, 세부계획2, 세부계획3, 일정, 예산, 기대효과, 담당 (11) | ≤ 30KB |
| `minutes.hwpx` | **회의록** — 회의명·일시·장소·참석자·안건 3·논의내용·결정사항·후속조치·작성자 | 회의명, 일시, 장소, 참석자, 안건1, 안건2, 안건3, 논의내용, 결정사항, 후속조치, 작성자 (11) | ≤ 25KB |

- 동봉 파일 82 → **86**(템플릿 4), 총 바이트 306,948 → 약 370KB → `check_skills_bundle.py`의 `SUPPORT_MAX_BYTES`를 300KB → **400KB**로 올린다(파일당 50KB 상한은 그대로 — 템플릿 ≤30KB).
- 각 템플릿은 제목/본문 글꼴·표 테두리 등 기본 조판을 포함한다(함초롬 계열 글꼴 **이름**만 기록 — 글꼴 파일은 동봉하지 않음). 사용자가 한글에서 자기 기관 양식으로 바꿔 `skills/hwpx-docs/templates/`에 덮어써도 된다(기존 3분기 시드 규칙: 사용자 편집 파일은 업데이트 때 보존).
- 테스트는 "샘플 값으로 채운 공문/회의록이 `hwpx_check`(공문은 `doc_type="공문"`)를 통과"하는 **정답 예시**를 포함한다.
- 템플릿 모드에서 긴 줄바꿈이 필요한 본문은 값 안 `\n`(한 문단 내 개행) 또는 `markdown`/`plan` 모드로 안내(스킬 본문에 명시).

---

## 5. 행안부 공문 규약·검수 요약 (스킬·HARD_RULES에 넣는 내용)

- **글머리 위계**: `□`(대항목) > `○`(중항목) > `-`(소항목), `※`는 참고로 어느 단계든. **건너뛰지 않는다**(`□` 아래 바로 `-` 금지). 항목이 두 줄 이상이면 둘째 줄부터 첫 줄 글자에 맞춰 들여쓴다.
- **날짜**: `2026. 7. 10.(금)` — 0 없음, 일 뒤 마침표, 요일 괄호. 기간은 `~`, 시각은 24시제, `2026-07-10` 금지. **요일은 계산**(`hwpx_rules.gongmun_date`), 암산 금지.
- **금액**: `금12,340원(금일만이천삼백사십원)` 병기(`hwpx_rules.format_amount`). 증감 `△`, 비율 `%p`.
- **법령·문서명**: 홑낫표 `「행정 효율과 협업 촉진에 관한 규정」`.
- **공문 구조**: 두문(수신/경유)·제목·본문·붙임(`붙임 1. ○○ 1부.`)·`끝.`·결문(발신명의·시행·공개구분). `doc_type="공문"`에서 error 게이트.
- **절차**: 기계 검수(`hwpx_check`) 먼저 → 사람 말로 요약 → 고칠 항목 확인 → 고친 뒤 재검사.

---

## 6. 승인·안전장치

- 정책 등급·경로·보호 경로는 §3.1. 카드 1장에는 `ToolSpec.preview` 요약:
  - "한글 양식 채우기: 신청서.hwpx → 신청서_채움.hwpx · 12칸 중 12칸 채움 · 미채움 0 · **원본은 그대로**" (미해결 있으면 "미채움 2칸: 성명, 연락처 — 저장 보류")
  - "새 한글 문서(표준 템플릿 '회의록') → 회의록.hwpx"
  - "HWP 변환(실험적): x.hwp → x.hwpx · 서식 일부가 달라질 수 있어요"
- **원본 불변 3중 방어**: ① output == source → 도구가 거부 ② 엔진 `apply_form_fill(confirm=True)`가 같은 파일 쓰기를 자체 거부 ③ 적용 후 원본 sha256 재확인(다르면 오류·출력 삭제).
- **출력 번호 규칙**(M5-1과 동일): 이미 있으면 `이름 (1).hwpx` 첫 빈 번호. 덮어쓰기 옵션 없음.
- **원자적 저장**: `output.tmp`에 쓴 뒤 검증 통과 시 `os.replace`. 실패·검증 실패 시 임시 파일·부분 출력 삭제, 원본·기존 파일 미변경.
- **로그/이벤트**: 값 원문은 요약하지 않고 길이만. `hwpx_check`의 `pii` 문맥은 마스킹(`******-*******`). 첨부·백업·데이터 복사 변경 없음(문서 파일은 사용자 폴더에만).
- **경로 밖 템플릿 금지**: 템플릿은 `skills/` 루트(읽기 전용)와 허용 폴더의 `.hwpx`만.

---

## 7. 프롬프트·기본 스킬 `hwpx-docs` (40번째 · 번들 v6)

- `HARD_RULES` 추가(3줄):
  - "한글(.hwpx) 문서는 `hwpx_read`로 구조(표·빈칸·마커)를 먼저 보고, 양식 채우기는 `hwpx_fill`, 새 문서는 `hwpx_create`, 제출 전에는 `hwpx_check`로 검수한다."
  - "`.hwp`는 `hwpx_read`/`hwpx_check`만 가능 — 양식 채우기·템플릿 입력으로는 받지 말고 한글에서 `.hwpx`로 저장하라고 안내한다(`hwpx_convert`는 사본 변환)."
  - "금액 한글 병기·날짜 요일은 `hwpx_check`/규칙 도구가 계산한다 — 암산하지 않는다."
- 스킬 `hwpx-docs.md`(한국어 「~한다」체, 본문 ≤7,000자·≤24KB): 언제 쓰나 → **양식이 있을 때** 절차(① `.hwpx`/`.hwp` 판별 ② `hwpx_read`로 표·빈칸·라벨·마커 보고 ③ 빠진 값은 `ask_user`로 질문 ④ `hwpx_fill`(계획 요약·새 파일명 확인) ⑤ `hwpx_check` ⑥ 결과·미채움·검수 남은 항목 보고 + 한글에서 열기 안내) → **양식이 없을 때**(템플릿 표 `gongmun`/`report`/`plan`/`minutes` 제시 → `hwpx_create` → `hwpx_check`) → 행안부 규약 요약(§5) → 검수 코드 표(§3.5) → 흔한 실패(설치… 아님; 미해결 칸·.hwp·경로 밖) 대처.
- 번들 갱신: `bundled_manifest.json` **v6·40개 + 템플릿 4파일**, `scripts/build_skills_bundle.py`·`check_skills_bundle.py` 상수, `tests/test_m4_1_bundle.py`·`test_m4_3_bundle.py`(동봉 82→86, 39→40)·`test_m4_4_speed.py`(bundle_version 5→6)·스킬 카탈로그 줄 수 가드 갱신.

---

## 8. 스펙·문서·패키징·고지

- `docs/00-master-spec-v1.7.md`(v1.6 복사 + **§22 한글(.hwpx) 공문서·양식 비서**), 이 계획서 상태, `docs/PROGRESS.md`(한눈에 표 M5-3 행·기준선·M5-3 절·재현 방법), `README.md`(현재 단계 M5-3·도구 29종·테스트 수).
- **`pyproject.toml`**: `python-hwpx-automation==8.3.1` (D16 A — 정확 고정; 전이 `python-hwpx 7.3.2`·`lxml 6.2.1`). `uv.lock` 갱신.
- **`packaging/broccoli.spec`**: `from PyInstaller.utils.hooks import collect_all, collect_data_files` 후 `collect_all("hwpx_automation")`·`collect_all("hwpx")`의 datas/binaries/hiddenimports 병합(lxml은 PyInstaller 기본 hook), 엔진의 지연 import 대비 `collect_submodules("hwpx_automation")` 포함. `excludes`는 그대로(tkinter·PIL·numpy·pandas·matplotlib·pytest — automation의 extras `oracle`/`vision`(pymupdf·numpy)·`preview`(latex2mathml)·`xlsx`(openpyxl) **미설치**). 주석 `기본 스킬 번들 40개(매니페스트 v6)`.
- **EXE 크기 영향(예상 — 실제 빌드는 보류)**: 언패킹 약 +26MB → `dist/Broccoli` 49MB → **약 75MB**, 포터블 zip 22.5MB → **약 33~36MB**. 재포장 때 실측·기록.
- **`THIRD_PARTY_NOTICES.md` 새 절**(초안):

```markdown
## 한글(HWPX) 문서 엔진
- **python-hwpx-automation** (airmang) — Apache License 2.0, NOTICE 포함 (`python_hwpx_automation` 배포물의 LICENSE·NOTICE)
- **python-hwpx** (airmang) — Apache License 2.0 (HWPX 공개 표준 OWPML/KS X 6101 읽기·쓰기 엔진, HWP 5.0 읽기 포함)
- **lxml** — BSD-3-Clause (python-hwpx의 XML 처리 의존성)
- 규칙 아이디어 참고(코드 미포함): hwpx-kit (Apache-2.0) · kofic-form (MIT, Moon-Jung Kim) — 공문 표기 검수·날짜/요일 대조 개념
```

---

## 9. 테스트 계획

- **신규 `tests/test_m5_3_hwpx.py` 약 40개** (가짜 LLM 불필요, 네트워크 없음; 엔진은 실제 설치본):
  - `hwpx_rules` 단위 약 14개: 금액 한글 변환 표(0·1·10·100·1,000·10,000·10,001·12,340·100,000·123,456,789·1조·십억대·한계), `format_amount` 형식, `gongmun_date` 요일(2026-07-10=금, 윤년 2024-02-29=목), `weekday` 불일치/누락/하이픈·0채움, □○- 위계 건너뜀/역행/※ 예외, 잔존(`{{}}`·○○○·(예시)), PII 3종(마스킹 문맥), 빈칸.
  - 도구 단위·통합 약 20개: `hwpx_read`(표·빈칸·마커·텍스트 상한·`.hwp` 자동 변환), `hwpx_fill`(라벨 자동 Label-exact / `{{마커}}` 자동 / `cells` 명시 / 미해결 blocked·미저장 / `allow_partial=true` / 원본=출력 거부 / 출력 존재 시 `(1)` / 원본 sha256 불변 / 허용 폴더 밖 DENY / 보호 경로 DENY / `.hwp` 입력 거부 안내), `hwpx_create`(템플릿 4종 각각 샘플 값으로 생성→`hwpx_read` 확인, 없는 템플릿 오류, `markdown` report/plain, `plan` 공문(두문·결문 자동)+`document_type="공문"` lint, 모드 2개 동시 지정 오류), `hwpx_check`(structure·official·hierarchy·weekday·amount·residue·pii·blank 각각 정상/위반 케이스, `doc_type="공문"` 구조 error, `pass` 계산), `hwpx_convert`(`.hwp`→`.hwpx` 성공·`.hwpx` 입력 오류), 정책(READ/WRITE 등급, 승인 모드 카드 1장·자율 자동·읽기전용 거부, runner 승인 이벤트 1개).
  - 번들·정적 가드 약 6개: `hwpx-docs` 40번째 스킬·템플릿 4파일 존재·크기·매니페스트 v6·해시, `check_skills_bundle` 통과(직접 호출), `build_hwpx_templates.py` 재실행 해시 동일(결정론), `HARD_RULES`·`TOOL_LABELS` 5종·자산 `?v=20261217-m53`·푸터 `v0.1.0 · M5-3`, `test_tools.ALL_NAMES` 29종, `test_m4_5` 120키 유지.
- **픽스처**: `.hwpx` 양식·템플릿은 테스트가 엔진으로 즉석 생성(저장소에 이진 대형 파일 없음). `.hwp`는 `tests/fixtures/border_3d.hwp`(13,824B, 한컴오피스로 저장한 HWP 5.0 샘플) 복사 + `tests/fixtures/NOTICE.md`(출처: python-hwpx-automation `tests/fixtures/hwp5/` → 원본 airmang/python-hwpx 커밋 `5248e88…`, Apache-2.0, SHA-256 `639d3d…c943`).
- 기존 가드 갱신: `test_tools.py`(29종) · `test_m4_1_bundle.py`(40개) · `test_m4_3_bundle.py`(동봉 86·문서 가드 `v1.7`·`562`·`29종`) · `test_m4_4_speed.py`(v6) · `test_audit_fixes.py`(spec 40개·자산 버전) · `test_m4_6.py`(변경 없음 확인).
- 예상: 522 + 약 40 = **약 562 passed** (최종 수치는 구현 후 전체 실행으로 확정).
- **구현 순서(승인 후, 커밋 단위)**:
  1. `docs(api)` 스펙 v1.7 §22 + 이 계획서 상태 (docs-only)
  2. `pyproject.toml` 의존성 + `uv.lock` + `core/hwpx_rules.py` + `core/hwpx_engine.py` + 규칙 테스트
  3. `tools/hwpx.py` 5종 + `policy` 등급·보호 경로 + `tools/__init__` + `prompts` HARD_RULES + 도구 테스트 (도구 29종)
  4. `scripts/build_hwpx_templates.py` → 템플릿 4개 .hwpx 커밋 + `hwpx-docs.md` 스킬 + 번들 v6(40개·86파일) + build/check 스크립트 상수 + 번들 가드
  5. `.hwp` 픽스처·NOTICE + 통합 테스트 마무리 + `chat.js` TOOL_LABELS·자산 버전·푸터 → 전체 스위트
  6. `packaging/broccoli.spec`·`THIRD_PARTY_NOTICES.md`·`PROGRESS.md`·`README.md`·계획서 완료 + 실측(가짜 LLM으로 "이 양식 채워 줘" → `hwpx_read` → `hwpx_fill` 승인 카드 → `hwpx_check`) + 최종 수치 동기화

---

## 10. 위험·완화

| 위험 | 영향 | 완화 |
|---|---|---|
| 엔진 표면이 큼(226모듈) — 예외 종류·메시지 다양 | 도구 오류가 영문·불투명 | facade 5함수만 사용, 예외→한국어 `HwpxError` 정규화, 버전 정확 고정, 단위 테스트로 동작 고정 |
| PyInstaller가 지연 import 모듈 누락 | EXE에서 `ModuleNotFoundError` | `collect_all`/`collect_submodules` + spec 문자열 가드 테스트, 재포장 시 스모크(읽기·생성·검수) |
| 한글에서 실제 열림은 자동 검증 불가 | 조판 이상 | 엔진 `validate_structure`·`validate_package`·저장 파이프라인 게이트 통과 확인 + 템플릿은 한글 호환 기본 서식으로 생성, 실사용자 1회 열어 확인 안내 |
| 라벨 자동 매칭 오채움 | 엉뚱한 칸에 값 | 정확 일치 우선·`confidence` 표시, 미해결 시 저장 안 함, 채운 결과 `hwpx_read`·`hwpx_check`(잔존/빈칸)로 확인 |
| `.hwp` 변환 품질 | 표·개체 누락 가능 | 읽기 전용 자동 변환 + 명시 변환에 실험적 안내·검증, 양식 채우기는 `.hwpx`만 |
| 템플릿 파일 크기·해시 | 번들 검사 실패 | 템플릿 ≤30KB·4개, `SUPPORT_MAX_BYTES` 400KB 상향, 빌드 스크립트 결정론·해시 검증 |
| 금액 병기·요일 규칙 오류 | 잘못된 문서 | 경계값 표 테스트, 엔진 lint와 교차 확인 |
| PII 오탐 | 불필요한 경고 | warning 등급·마스킹 문맥, "공개 배포 문서 확인" 안내 |
| 의존성 공급망 | 버전 드리프트 | `==8.3.1` 고정(전이 `python-hwpx<8`), 업그레이드는 별도 작업·테스트 |

---

## 11. 범위 밖 (이번에 하지 않음)

- 한컴오피스 COM 자동화·`pyhwpx`·`.hwp` 작성/저장, `.hwp→.hwpx` 서식 완전 보존 보장.
- PDF/PNG/HTML 미리보기·렌더(엔진 extras pymupdf·numpy·latex2mathml 미설치), OCR·스캔 PDF, 이미지·차트·도장 삽입 도구.
- `hwpx-kit`의 CLI 40여 명령(표 행/열 편집·병합·색·메일머지·diff 등)과 `kordoc`(Node) 기능 — 필요하면 후속 마일스톤.
- 웹 UI 문서 미리보기·편집기 화면, 첨부 `.hwpx` 본문 자동 추출(첨부 파서 확장), 결재·전자서명.
- 예약(cron)·자율 목표에서 문서 생성 자동 실행(도구는 일반 실행에서만 동작 — 자율 모드 자동 허용은 예외).
- 참고 저장소(hwpx-kit·kofic-form) 코드 복사, 라이브러리 포크.
- EXE 재포장 · 배포용 제목 글꼴 OFL 교체 · Inno Setup 설치 파일(계속 보류).

---

## 12. 승인 요청

D1~D16 모두 A안으로 진행해도 될까요?

- **"승인, D1~D16 모두 A로"** → §9 구현 순서대로 시작
- 바꾸고 싶은 항목이 있으면 **"D7만 B로, 나머지 A로"** 처럼 알려 주세요.
