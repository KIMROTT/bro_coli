# M4-3 계획서 — 기본 스킬 39개 한국어 재작성 + 원문 동봉 파일 선별 (승인 요청)

> 작성일: 2026-12-16
> 기준선: HEAD `525da28` (M4-2 완료) · **399 passed** · DB 스키마 **v10** · 설정 키 **118개** · `skills_bundled/` 39개(총 262,845바이트, 최대 7,935바이트) · 기준 스펙 `docs/00-master-spec-v1.4.md`
> **이 문서는 승인용 계획서다 — 승인 전까지 코드·스킬 파일 변경 없음.**
> 이번 M4-3 마무리에는 **3번 작업(docs/PROGRESS.md 상단 표·최신 수치 정리)을 함께 반영**한다(사용자 지시).

---

## 한 줄 요약

M4-1에서 자동 변환으로 임시 탑재한 Hermes 기본 스킬 39개를 **한국어 정본으로 전면 재작성**하고, 원문에 딸린 `references/`·`templates/`·`scripts/`(18개 스킬, 239개 파일 2,056.6KB) 중 **브로콜리에서 실제로 쓸 만한 14개 스킬·82개 파일(298.1KB)** 을 선별해 스킬별 폴더로 동봉한다. 마지막에 `docs/PROGRESS.md` 상단 요약·수치를 현재 기준으로 정리한다. 번들 버전 v1 → **v2**, 스킬 파일 상한 8KB → **24KB**(본문 7,000자 유지), 예상 테스트 +8~10개(399 → **407~409**).

---

## 1. 범위

| # | 작업 | 내용 |
|---|---|---|
| 1 | **본문 한국어 재작성** | `src/hermes_kr/skills_bundled/*.md` 39개 전부. 설명·절차·주의·예시 설명을 자연스러운 한국어로. 명령어·도구명·코드·경로·식별자는 원형 유지 |
| 2 | **원문 동봉 파일 선별·번들링** | 18개 스킬의 `references/`·`templates/`·`scripts/` 중 14개 스킬 82개 파일(298.1KB)을 `skills_bundled/<slug>/…` 로 동봉. 시드·보존·되돌리기·매니페스트 v2 확장 |
| 3 | **문서 최신화** | `docs/PROGRESS.md` 맨 위 "한눈에" 표·기준 문서·테스트/스키마/설정 키 수치·재현 방법 갱신, M4-3 절 추가. 스펙 v1.4 §19에 M4-3 결과 한 줄 보강 |

**하지 않는 것**: EXE 재포장 · 배포용 글꼴(OFL) · Inno Setup 설치 파일은 계속 보류(사용자 지시). 스킬 동작 규칙(`SKILLS_INDEX_LIMIT` 등)·새 설정 키 추가는 없다(설정 키 118 유지).

---

## 2. 실측 기준선 (계획 근거)

### 2.1 현재 번들 39개
- 현재 파일은 M4-1의 자동 변환본: 한국어 머리말(`## 준비물`, `## 브로콜리 도구 이름`) + **영문 원문 압축**(최대 6,937자 / 7,935바이트). 영문 설명·절차가 그대로 남아 있음. `description`도 영문.
- 39개 전부 `source: builtin`, `version: 1`, `bundle_version: 1`.

### 2.2 원문 동봉 파일 실측 (Hermes Agent 설치본)
`SKILL.md` 외 `references/`·`templates/`·`scripts/` 파일 기준(테스트용 `__pycache__/`·`tests/` 제외):

| 구분 | 스킬 수 | 파일 수 | 용량 |
|---|---:|---:|---:|
| refs/templates/scripts 있음 | **18** | **239** | **2,056.6KB** |
| 그중 선별안(A) 포함 | **14** | **82** | **298.1KB** |
| 그중 제외 | 4개 스킬 전체 + 선택 스킬의 일부 | 157 | 1,758.5KB |

- `humanizer`는 `LICENSE`만 있어 refs/templates/scripts 18개에 들지 않는다.
- `ascii-video`·`baoyu-infographic`·`manim-video`·`p5js`·`microsoft-office`·`pdf`·`google-workspace` 등은 루트에 `README.md`/`PORT_NOTES.md`/`LICENSE`가 있으나 선별 대상에서 제외한다.
- `__pycache__/*.pyc`, `tests/*`, `LICENSE`, 루트 `README.md`·`PORT_NOTES.md`는 선별 대상이 아니다(제외).

### 2.3 반드시 짚어야 할 제약 — 한국어는 UTF-8 바이트가 3배
- 현재 `SKILL_MAX_BYTES = 8192`(8KB)이고 `BODY_MAX = 7000`자다. 한글은 UTF-8에서 글자당 3바이트라 **7,000자 한국어 ≈ 21KB + 머리말·frontmatter ≈ 22.5KB** → 현 8KB 상한으로는 한국어 전면 재작성을 담을 수 없다.
- 그래서 **D4에서 상한 인상(8KB → 24KB)** 여부를 결정한다. (M4-1 계획서 D2의 "8KB 상한"은 영문 자동 변환 기준이었음 — 이 계획서가 한국어 정본에 맞게 갱신)

---

## 3. 결정 요약 (승인 받을 항목 — 추천 A)

| # | 결정 | A안 (추천) | B안 (대안) | 왜 A인가 |
|---|---|---|---|---|
| **D1** | 한국어화 수준 | **39개 전부 본문 전면 한국어 재작성** — 원문 구조(제목·절차·주의·예시) 유지, 설명·절차·주의·팁을 자연스러운 한국어로. 원문에 없는 절차를 지어내지 않음 | 제목·요약만 한국어로 바꾸고 세부 절차는 영문 원문 병기 | 사용자가 요구한 "본문 한국어 재작성"의 기준. 프롬프트에 섞인 영문 산문을 없애 모델이 바로 따르게 함 |
| **D2** | 한국어 톤·용어 규칙 | **간결한 지시문(「~한다」체)** — 예: "파일을 먼저 읽는다.", "결과가 없으면 사용자에게 알린다." 기존 시스템 프롬프트·테스트 스킬(`## 절차\n1. …한다.`)과 같은 톤 | 친근한 해요체("~해요") 안내문 | 스킬은 사용자 표시용 글이 아니라 **모델 지시문**이라 짧은 명령형이 지시가 분명하고 토큰도 아낌. UI 문구(해요체)와는 역할이 다름 |
| **D3** | frontmatter 처리 | `name`·`slug`·`version`·`enabled`·`created`·`updated`·`use_count`·`source: builtin` **유지**. `description`은 **한국어로 번역**(180자 이하, 고유명사·CLI 이름 유지). `triggers`는 원문 유지 + 한국어 대표어 1~2개 추가(최대 8개 유지) | frontmatter는 영문 그대로, 본문만 한국어 | 스킬 목록·프롬프트 카탈로그·검색이 모두 `description`/`triggers`를 쓰므로 한국어화 이득이 큼 |
| **D4** | 스킬 파일 크기 상한 | **`SKILL_MAX_BYTES` 8,192 → 24,576(24KB)** 로 인상, `BODY_MAX` 7,000자 유지. 오류 문구 "최대 24KB", 테스트·문서 갱신 | 8KB 유지하고 한국어 본문을 약 2,200자로 압축 | 8KB 유지 시 한국어 2,300자 안팎으로만 써야 해 절차 대부분이 잘림. 24KB면 7,000자 한국어(≈21KB+머리말)를 담고 기존 7,000자 상한도 그대로 |
| **D5** | 동봉 파일 선별 범위 | **기준 기반 선별: 14개 스킬·82개 파일·298.1KB** (아래 §4 표). 총량 예산 300KB | 18개 스킬의 refs/templates/scripts 전부(239개·2,056.6KB) | 2MB는 앱 번들·복사 비용 대비 효용 낮음. Hermes 전용 문서·미설치 도구 심화 문서·대형 카탈로그를 빼고 바로 쓰는 것만 |
| **D6** | 동봉 파일 저장·시딩·되돌리기 | **`skills_bundled/<slug>/references|templates|scripts/...` 폴더 구조** + 매니페스트 v2(파일별 sha256·bytes) + `seed_bundled`/`reset_builtin` 확장. 대상은 데이터 폴더 `skills/<slug>/…`(본문에서 `skills/<slug>/references/…` 로 읽음 — `fs_read`가 이미 `skills/` 경로 허용) | 동봉 파일을 두지 않고 SKILL.md 안에 핵심만 인라인 | 인라인은 D4의 7,000자 상한을 잡아먹어 대부분 불가. 폴더 구조는 원문 스킬의 "필요할 때 읽는다" 방식과 같고 fs_read 허용 경로와도 맞음 |
| **D7** | 스크립트 포함 기준 | **표준 라이브러리만 쓰는 것 4개만 동봉**(maps_client.py·search_arxiv.py·recover_page.py·pdf_read.py). 안의 `HermesAgent/1.0` User-Agent·Hermes 안내 문구는 브로콜리 표기로 정리, 경로 호출은 `skills/<slug>/scripts/…` 로 치환, `python -m py_compile` 확인. 제3자 패키지·Hermes 내부(`_hermes_home` 등) 의존 스크립트는 제외하고 본문에 "필요한 패키지/CLI가 없으면 다른 방법으로 시도" 안내 | 제3자 의존 스크립트까지 전부 동봉하고 각 스킬 준비물에 설치 안내 추가 | 브로콜리 기본 환경에 없는 라이브러리(youtube_transcript_api·python-docx·pypdf·reportlab·marker·PIL·google API·gh 등)를 전제로 한 스크립트는 깨진 참조가 됨. stdlib 4개는 별도 설치 없이 실행 가능 |
| **D8** | 번역 정본·빌드 스크립트 | `skills_bundled/`의 **한국어 파일을 정본**으로 삼는다. `scripts/build_skills_bundle.py` 는 `--manifest-only`(매니페스트 v2 재생성) 중심으로 바꾸고, 원문 자동 변환 기능은 `scripts/import_hermes_skills.py --source … --out …` 로 분리·보존. `bundle_version` 1 → **2** | 번역문을 `skills_bundled_ko/` 오버레이로 두고 부팅 시 원문과 합성 | 정본이 하나라 검증·시딩·매니페스트가 단순. 기존 자동 변환 스크립트를 다시 돌려 한국어를 영문으로 덮는 사고 방지 |
| **D9** | 번역 검증·QA | **자동 검증 스크립트(`scripts/check_skills_bundle.py`) + 39개 전수 사람 검수(배치별 체크리스트) + 브라우저 실측** — 상세 기준 §5.1 | 자동 검사(길이·한글 비율)만 통과하면 완료 | 코드·명령 토큰 보존과 의미 왜곡은 기계 검사만으로 부족. 39개 전수 검수로 품질 보증 |
| **D10** | 작업 배치·문서 반영 | **4배치로 나눠 각 배치마다 테스트·커밋**, 마무리 커밋에서 **PROGRESS 상단 표·수치·재현 방법·M4-3 절 + 스펙 v1.4 §19 보강을 함께 반영** (사용자 지시 3번) | 39개를 한 번에 바꿔 단일 커밋, 문서는 별도 후속 | 배치 커밋으로 문제 시 되돌리기 쉬움. 문서 최신화는 M4-3 마무리의 완료 조건 |

> 승인 문구 예: "D1~D10 전부 A안으로 진행해 줘." (일부만 B로 바꾸려면 번호를 말씀해 주세요.)

---

## 4. 동봉 파일 선별 기준과 선별표 (D5·D7)

### 4.1 선별 기준 (모두 만족해야 포함)
1. **브로콜리 작업에 직접 유용**: 스킬 본문이 안내하는 산출물(템플릿·보고서 서식·프롬프트 카탈로그·레퍼런스)로 바로 쓰이거나, 모델이 작업 중 읽어야 하는 문서.
2. **브로콜리에서 동작**: 문서·템플릿은 텍스트(md/html 등)만. 스크립트는 **Python 표준 라이브러리만** 사용(또는 실행에 추가 패키지·외부 CLI·Hermes 내부 파일이 전혀 없음). 바이너리·이미지·`__pycache__`·`tests/`·`LICENSE`·루트 README 제외.
3. **Hermes 전용 제외**: Hermes CLI/TUI/플러그인/게이트웨이/데스크톱 앱 내부 문서와 템플릿은 제외.
4. **크기 예산**: 전체 동봉 파일 **≤ 300KB**, 단일 파일 **≤ 50KB**. 대형 심화 문서·대형 카탈로그는 본문 요약으로 대신.
5. **본문 정합**: 본문의 참조 경로가 실제 동봉 파일과 일치해야 한다(`skills/<slug>/…`). 제외한 파일을 가리키던 문장은 "해당 패키지/CLI가 있으면 사용하고, 없으면 다른 방법으로 시도" 형태로 재작성.

### 4.2 18개 스킬 선별표 (A안)

| 스킬 | 원문 refs/tpl/scripts | A안 포함 | 포함/제외 이유 |
|---|---|---|---|
| `hermes-agent` | 22개 123.7KB (refs 19·templates 3) | **제외 (0)** | Hermes CLI/TUI/플러그인/웹훅 등 Hermes 자신의 내부 문서·템플릿 — 브로콜리와 무관 |
| `architecture-diagram` | 1개 12.2KB (templates 1) | **1개 12.2KB** `templates/template.html` | 아키텍처 다이어그램 HTML 템플릿, 바로 사용 |
| `ascii-video` | 8개 284.1KB (references 8) | **제외 (0)** | ffmpeg 심화 레퍼런스 284KB·ffmpeg 미설치 환경, 본문 절차로 충분 |
| `baoyu-infographic` | 45개 57.6KB (references 45) | **45개 57.6KB** (레이아웃 21·스타일 21·프롬프트 3) | 인포그래픽 레이아웃/스타일 카탈로그. 본문이 골라 읽는 구조라 전부 유용 |
| `manim-video` | 15개 85.5KB (refs 14·script 1) | **제외 (0)** | Manim CE 미설치·참고 문서 85KB(본문으로 대체) |
| `p5js` | 15개 136.2KB (refs 10·scripts 4·tpl 1) | **1개 10.6KB** `templates/viewer.html` | 스케치 미리보기 HTML 템플릿. references 110KB·node/ffmpeg 의존 스크립트 제외 |
| `popular-web-designs` | 54개 845.6KB (templates 54) | **제외 (0)** | 디자인 시스템 54종 카탈로그 846KB — 예산 초과·단일 파일 다수, 본문 목록으로 대체 |
| `himalaya` | 2개 9.5KB (references 2) | **2개 9.5KB** `configuration.md`·`message-composition.md` | Himalaya CLI 설정·메일 작성 레퍼런스, 작고 유용 |
| `youtube-content` | 2개 5.2KB (refs 1·script 1) | **1개 1.2KB** `references/output-formats.md` | 출력 형식 문서. `fetch_transcript.py` 는 `youtube_transcript_api` 의존으로 제외 |
| `google-workspace` | 7개 74.9KB (refs 2·scripts 5) | **2개 5.2KB** `references/daily-brief.md`·`gmail-search-syntax.md` | 브리핑·Gmail 검색 문법 문서. 스크립트는 Google API·`_hermes_home` 의존으로 제외 |
| `maps` | 1개 45.6KB (scripts 1) | **1개 45.6KB** `scripts/maps_client.py` | 표준 라이브러리만 사용(지오코딩·경로). Hermes UA 표기만 정리 |
| `microsoft-office` | 25개 170.2KB (refs 5·scripts 20) | **5개 34.7KB** `references/{word,excel,powerpoint,restructuring,revisions-and-comments}.md` | 오피스 작업 지침 5편. 스크립트는 python-docx/openpyxl/python-pptx/lxml 의존으로 제외 |
| `pdf` | 18개 74.2KB (refs 3·scripts 15) | **4개 19.5KB** `references/{forms,nano-pdf-editing,ocr-extraction}.md` + `scripts/pdf_read.py` | PDF 지침 3편 + 표준 라이브러리만 쓰는 읽기 스크립트. 나머지 스크립트는 pypdf/reportlab/PIL/marker 의존으로 제외 |
| `arxiv` | 1개 4.2KB (script 1) | **1개 4.2KB** `scripts/search_arxiv.py` | 표준 라이브러리만 사용하는 arXiv 검색 |
| `grounded-citations` | 4개 31.4KB (refs 2·scripts 2) | **2개 5.4KB** `references/citation-formats.md`·`grounding-rationale.md` | 인용 형식·근거 문서. 스크립트는 `_hermes_home` 의존으로 제외 |
| `dogfood` | 2개 5.1KB (refs 1·templates 1) | **2개 5.1KB** `references/issue-taxonomy.md`·`templates/dogfood-report-template.md` | QA 분류·보고서 템플릿 |
| `github` | 16개 83.2KB (refs 10·scripts 2·tpl 4) | **14개 79.0KB** refs 10 + templates 4 (`bug-report`·`feature-request`·`pr-body-bugfix`·`pr-body-feature`) | PR/이슈/리뷰 워크플로 레퍼런스·템플릿. `gh-env.sh`·`git-credential-token.py`는 gh 환경 의존으로 제외 |
| `blocked-page-recovery` | 1개 8.3KB (script 1) | **1개 8.3KB** `scripts/recover_page.py` | 표준 라이브러리만 쓰는 차단 페이지 복구 스크립트 |
| **합계** | **18개 스킬 · 239개 · 2,056.6KB** | **14개 스킬 · 82개 · 298.1KB** | `humanizer`는 LICENSE만 있어 제외(참고). 예산 ≤300KB 충족 |

> B안(전부 동봉)이면 위 표의 "A안 포함" 대신 18개 스킬 239개 2,056.6KB 전부가 들어가고, 제3자 의존 스크립트도 함께 들어간다(D7도 B로 같이 바꾸는 것을 권장).

### 4.3 동봉 파일 저장 구조와 매니페스트 v2 (D6)

```
src/hermes_kr/skills_bundled/
  bundled_manifest.json        ← bundle_version: 2
  github.md                    ← 한국어 정본
  github/
    templates/bug-report.md …
    references/auth.md …
  baoyu-infographic/
    references/layouts/*.md …
  maps/scripts/maps_client.py …
```

```json
{"bundle_version": 2, "generated": "2026-12-…", "count": 39, "skills": [
  {"slug": "github", "name": "github", "description": "…한국어…",
   "sha256": "…", "chars": 1234, "bytes": 5678,
   "files": [{"path": "templates/bug-report.md", "sha256": "…", "bytes": 469}, …]}
]}
```

- 시드 대상: `data/skills/<slug>.md` + `data/skills/<slug>/<files…>`.
- 상태 파일 `skills/.bundled_state.json` v2: `{"bundle_version": 2, "installed": {"<slug>": {"main": "hash", "files": {"relative/path": "hash"}}}}`. v1의 문자열(`{"slug": "hash"}`)은 "main 해시만 있는 v1 상태"로 읽어 호환(기존 설치에서 업그레이드 시 사용자 수정 판정 유지).
- 시드 3분기(파일별 동일 규칙): 대상이 없으면 복사 / 설치 당시 해시와 현재 해시가 같으면(무수정) 새 번들로 교체 / 다르면(사용자 편집) 보존. 본문을 사용자가 고쳐도 동봉 파일이 무수정이면 동봉 파일은 갱신.
- `reset_builtin(slug)`: 본문 + 동봉 파일 모두 번들 원본으로 덮어쓰기(사용자가 `<slug>/` 폴더에 **직접 추가한** 파일은 보존, 원본 목록 파일만 복원). `read_skill` 은 지금처럼 `<slug>.md` 만 읽고, 동봉 폴더는 스킬 목록(`scan_skills`)에 잡히지 않음(디렉터리라서 — 테스트로 확인).
- 백업·초기화: 사용자가 기본 스킬을 삭제(본문 삭제)하면 다음 시작 때 본문과 동봉 파일이 다시 시드됨(기존 동작 유지).
- 프롬프트·본문 경로: 동봉 파일은 `fs_read("skills/<slug>/references/…")` 로 읽는다. `resolve_path` 가 이미 `skills/` 경로를 데이터 폴더 기준으로 허용하므로 앱 코드 변경 없이 읽힘. 단 M4-1 본문 머리말의 도구 이름 안내는 유지하고, 파일 참조 문장을 새 경로로 바꾼다.

---

## 5. 한국어 재작성 사양 (D1·D2·D3·D8·D9)

### 5.1 톤·표기 규칙
- **문체**: 간결한 지시문 「~한다」체. 예: "먼저 관련 파일을 읽는다.", "실패하면 오류 문구를 확인하고 다른 방법을 시도한다.", "결과를 지어내지 않는다."
- **유지(원형 그대로)**: 코드 블록(```…```)와 인라인 코드, CLI 명령·서브커맨드·플래그(`gh pr create --fill`), 도구 이름(`fs_read`·`shell_exec`·`web_search` 등), 파일 경로·환경변수·URL·API 이름·제품/라이브러리 고유명사, 에러 메시지 원문, frontmatter `name`·`triggers`의 영문 태그, `source: builtin`.
- **번역**: `description`(한국어 180자 이하), 제목(##)의 설명 부분, 모든 산문(설명·절차·주의·예시 설명·표의 설명 칸). 제목은 기존 관례(`## 언제 쓰나`, `## 절차`, `## 주의`, `## 준비물`)를 따르고 원문에 없는 새 절차는 만들지 않는다.
- **허용 치환**: 동봉 파일 경로(`references/x.md` → `skills/<slug>/references/x.md`, `scripts/x.py` → `skills/<slug>/scripts/x.py`), Hermes 전용 표현("Hermes" → "브로콜리" — 단 고유 기능명·CLI 이름은 유지), Hermes 워크스페이스 경로(`~/.hermes/` → 데이터 폴더), Hermes 내부 기능 안내는 "(이 앱에서는 생략)" 또는 대체 절차.
- **머리말**: 기존 `## 준비물`(스킬별 준비물 한 줄 + 없으면 다른 방법 안내)과 `## 브로콜리 도구 이름`(공통 도구 안내)을 유지한다. 14개 선별 스킬은 준비물에 동봉 파일 위치(`skills/<slug>/…`)를 한 줄 덧붙인다.
- **길이**: 본문 7,000자 이하 유지, 파일 24KB 이하(D4). 원문이 길어 줄일 때는 반복 예시·부록을 줄이고 절차·주의·명령은 남긴다. 잘린 부분이 있으면 끝에 "원문이 길어 핵심 절차만 담았다" 한 줄.

### 5.2 자동 검사 (`scripts/check_skills_bundle.py`) — 테스트로도 고정
1. **구성**: 39개 슬러그·매니페스트 v2 정합(해시·count·bundle_version 2), `source: builtin`, `name`·`description`·`triggers` 존재, `description` 한글 포함.
2. **크기**: 본문 ≤ `BODY_MAX`(7,000자), 파일 ≤ `SKILL_MAX_BYTES`(24KB).
3. **구조**: `## 준비물`·`## 브로콜리 도구 이름` 존재, `##` 절 2개 이상.
4. **한국어 비율**: 코드 펜스·인라인 코드·URL·경로·표 구분선을 제거한 산문에서 한글 음절 수 / (한글 + 영문 알파벳) ≥ **0.45**. (기준선: 현재 자동 변환본은 머리말을 빼면 사실상 0)
5. **토큰 보존**: 원문에서 추출한 코드 펜스·인라인 코드·도구 이름·CLI 명령 토큰이 번역문에도 남아 있는지 비교(허용 치환 목록 제외). 누락 시 목록 출력 → 사람이 검수.
6. **동봉 파일**: 선별표와 실제 파일 목록 일치(14개 스킬 82개), 제외 대상(hermes-agent/ascii-video/manim-video/popular-web-designs 폴더, `__pycache__`, `.pyc`, `tests/`, 50KB 초과 파일) 없음, 총 ≤ 300KB, 모든 스크립트 `py_compile` 통과.
7. **경로 정합**: 본문에 나오는 `skills/<slug>/...` 참조가 실제 매니페스트 파일과 일치. 깨진 참조 0건.

### 5.3 전수 사람 검수 체크리스트 (39개 각 1회)
- [ ] 절차 순서·명령·경로·플래그가 원문과 같은가 (자동 토큰 검사에서 빠진 것이 없는가)
- [ ] 원문에 없는 절차·도구·권한·보안 지시를 추가하지 않았는가
- [ ] 영문 산문 문장이 남아 있지 않은가 (고유명사·코드·표 이름 제외)
- [ ] 동봉 파일 참조 경로가 맞는가 / 제외된 스크립트를 가리키는 문장이 없는가
- [ ] 준비물 안내가 "없으면 다른 방법으로"로 끝나는가

### 5.4 작업 배치 (4배치, 배치마다 테스트·커밋)

| 배치 | 분야 | 스킬 (39개) |
|---|---|---|
| **B1** | 개발·코드·디버깅 (10) | github, claude-code, codex, codebase-inspection, requesting-code-review, sdlc-review, simplify-code, spike, systematic-debugging, test-driven-development |
| **B2** | 오피스·문서·지식 (10) | pdf, microsoft-office, obsidian, grounded-citations, humanizer, document-to-action-items, meeting-action-items, weekly-review-planning, arxiv, google-workspace |
| **B3** | 이메일·리서치·생산성 (10) | himalaya, email-inbox-triage, competitor-news-monitor, product-price-monitor, teams-meeting-pipeline, youtube-content, maps, blocked-page-recovery, dogfood, computer-use |
| **B4** | 디자인·미디어·에이전트·기타 (9) | architecture-diagram, ascii-video, baoyu-infographic, claude-design, popular-web-designs, p5js, manim-video, songwriting-and-ai-music, hermes-agent |

- 각 배치 후: 해당 배치 자동 검사 통과 + 전체 pytest 통과 + 커밋. B1에서 공통 시딩·매니페스트 v2·크기 상한 코드 변경을 먼저 넣고(그때 기존 M4-1 테스트 갱신), B2~B4는 번역·동봉 파일 추가 중심.
- 마무리 커밋 전에 39개 전수 검수 체크리스트와 브라우저 실측(스킬 화면 한국어 설명·`github` 편집기·기본값으로 되돌리기·동봉 파일 `fs_read('skills/github/templates/bug-report.md')` 가능 여부)을 확인.

---

## 6. 시딩·매니페스트 변경 상세 (D6)

| 대상 | 변경 |
|---|---|
| `core/skills.py` | `SKILL_MAX_BYTES` 8192→24576. `bundled_manifest()` v2 `files` 지원. `seed_bundled`: 본문+동봉 파일 시드, 상태 v2 기록, v1 문자열 상태 호환. `reset_builtin`: 본문+동봉 파일 복원. `builtin_slugs()` 유지. `scan_skills`·`list_skills` 영향 없음(폴더는 슬러그 아님). |
| `scripts/build_skills_bundle.py` | `--manifest-only`(기본) — `skills_bundled/` 와 `<slug>/` 폴더를 훑어 매니페스트 v2 생성(해시·bytes·files). 기존 원문→영문 자동 변환은 `scripts/import_hermes_skills.py` 로 이동(원문 스테이징용, 덮어쓰기 방지). |
| `scripts/check_skills_bundle.py` (신규) | §5.2 자동 검사. 테스트에서 함수로도 호출. |
| `docs/PROGRESS.md`·`docs/00-master-spec-v1.4.md` | D10 문서 최신화 |
| 테스트 | `tests/test_m4_3_bundle.py` 신규 + `tests/test_m4_1_bundle.py` 기대값 갱신(아래 §7) |

---

## 7. 테스트 계획

| 구분 | 내용 | 예상 |
|---|---|---:|
| 번역 검증 | 39개 한글 비율 ≥0.45, `description` 한국어, `## 준비물`·`## 브로콜리 도구 이름`, 원문 코드/도구 토큰 보존(허용 치환 제외) | +2 |
| 크기·매니페스트 | 39개 본문 ≤7,000자·파일 ≤24KB, 매니페스트 v2 count 39·해시 정합·번들 버전 2, `SKILL_MAX_BYTES == 24576` | +1 |
| 동봉 파일 | 14개 스킬 82개·298KB 이내, 제외 4개 폴더 없음, `__pycache__`/pyc/tests 없음, 스크립트 4개 `py_compile`, 본문의 `skills/<slug>/...` 참조가 매니페스트 파일과 일치 | +2 |
| 시딩 | 새 설치: 본문+동봉 파일 복사, 스킬 목록 39개 유지(폴더 미포함), 상태 v2 기록. v1 상태 호환. 수정 보존: 본문 수정 + 동봉 파일 무수정 → 본문 보존·동봉 파일 교체. reset: 본문+동봉 파일 원복·사용자 추가 파일 보존 | +2 |
| 문서 가드 | PROGRESS 상단 요약에 M4-3·최신 테스트 수·스키마 v10·설정 118 반영, 재현 방법 최신 수치(187 제거) | +1 |
| 기존 테스트 갱신 | `test_m4_1_bundle.py`: `weights`/`description` 영문 단언 → 한국어 설명으로, `reset` 후 설명 단언, 8KB→24KB 상수 기반 유지, 헤더 문구 변형 시 갱신. `test_m4_1_bundle`의 39개·제외 5개·멱등 단언은 유지 | (갱신) |
| **합계** | 399 → **약 407~409 passed** | **+8~10** |

---

## 8. 문서 최신화 항목 (D10 — 3번 작업, M4-3 마무리 시 함께)

`docs/PROGRESS.md`:
1. 머리쪽 `기준 문서: docs/00-master-spec-v1.3.md` → **v1.4**.
2. **"한눈에" 표 전면 갱신** — 현재 M1·M2까지만 있음:
   - M1-1~M1-4 + M1 화면 / M2-1~M2-8 / M3-1~M3-11(+M3-6.1) / M4-1 / M4-2 / **M4-3** 행을 상태·커밋·테스트 수와 함께 표로.
   - 표 아래 요약: **전체 테스트 399 → (최종 수)**, DB 스키마 **v10**, 설정 키 **118**, 커밋 수, 번들 39개·동봉 82파일.
3. **"재현 방법"** 의 `187 passed` → 최신 수치·현재 실행 예시로 교체.
4. **"남은 일"** 갱신: S급 잔여 6종 완료(M4-2), 기본 스킬 후속 완료(M4-3), 계속 보류(EXE 재포장·배포용 글꼴·Inno Setup·`tool_search`·쉘 훅·음성·코드 커널) 명시.
5. **M4-3 절** 추가(한국어 재작성·선별 82파일·매니페스트 v2·24KB·검증 결과·실측·스크린샷).
6. `docs/00-master-spec-v1.4.md` §19(M4 기본 스킬)에 M4-3 결과 한 단락 보강: 한국어 정본·스킬 파일 상한 24KB·동봉 파일 14개 스킬 82파일(298KB)·매니페스트 v2.

---

## 9. 위험과 완화

| 위험 | 완화 |
|---|---|
| 한글 UTF-8 3바이트로 8KB 상한 초과 | D4: `SKILL_MAX_BYTES` 24KB 인상. 39개 전수 바이트 검사 |
| 번역하며 절차·명령 누락/왜곡 | 토큰 보존 자동 비교 + 39개 전수 사람 검수 체크리스트 + 원문 없는 절차 금지 |
| 영문 잔존·어색한 톤 | 한글 비율 자동 검사(≥0.45) + 「~한다」체 통일, 배치별 검수 |
| 빌드 스크립트 재실행이 한국어를 영문으로 덮음 | D8: 한국어 파일 정본, `--manifest-only` 기본, 원문 변환은 `import_hermes_skills.py` 로 분리 |
| 동봉 파일 시딩이 사용자 편집을 덮거나 목록을 오염 | 파일별 해시 3분기(v2 상태, v1 호환) + 폴더는 `scan_skills` 대상 아님 테스트 + reset 사용자 추가 파일 보존 |
| 제3자 패키지 의존 스크립트가 깨진 채 동봉 | D7: stdlib 4개만 동봉, 나머지는 본문 안내로 대체. `py_compile`·경로 정합 검사 |
| 기존 M4-1 테스트의 영문 설명·8KB 기대 단언이 깨짐 | B1에서 `test_m4_1_bundle.py` 기대값을 한국어·24KB에 맞게 갱신, 나머지 단언 유지 |
| 39개 대량 작업 중간 품질 저하 | 4배치·배치별 자동 검사·pytest·커밋, 마무리 전 전수 체크리스트 |

---

## 10. 승인 요청

- **D1 ~ D10 전부 A안**으로 진행해도 될까요?
- B안으로 바꾸고 싶은 번호(특히 **D5 동봉 범위**: 선별 298KB vs 전부 2.0MB, **D7 스크립트**: stdlib 4개만 vs 전부)가 있으면 말씀해 주세요.
- 승인해 주시면 **B1(개발·코드 10개 + 공통 시딩·매니페스트 v2·24KB 상한)** 부터 시작해 배치별로 테스트·커밋 후 보고하고, 마지막에 문서 최신화(3번)까지 함께 마치겠습니다.

## 구현 결과 (2026-12-16, D1~D10 전부 A안)
- 완료: 39개 한국어 정본(평균 한글 비율 0.813·최소 0.566·최대 6,999자/14,201B), `SKILL_MAX_BYTES` 24,576, 동봉 14개 스킬 82파일 306,657바이트(299.5KB), 매니페스트 v2, 시드/되돌리기 파일별 3분기·v1 상태 호환, `build_skills_bundle.py` 매니페스트 전용 + `import_hermes_skills.py --out` 분리, `check_skills_bundle.py` 신규, PROGRESS 상단 표·수치·M4-3 절·스펙 §19 보강.
- 계획과 달라진 점: (1) 번역은 9개 병렬 배치로 작성했고, 매니페스트가 39개 전체 해시에 결합돼 있어 배치별 커밋 대신 단일 마무리 커밋으로 통합(각 배치 파일은 checker로 개별 검증). (2) 동봉 참고 문서(references/templates)는 원문 영문을 그대로 두고 스크립트 4개의 User-Agent만 브로콜리 표기로 정리. (3) 테스트는 +8개(7개 파일 + 통합 1개)로 407 passed.
- 검증: `check_skills_bundle.py` 39/39 OK(errors=0, 경고 12건은 의도된 도구명 치환·미동봉 스크립트), `uv run pytest -p no:warnings -o addopts="" -q` 407 passed, 브라우저 실측 8792 완료.
