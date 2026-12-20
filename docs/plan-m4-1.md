# M4-1 계획서(예약) — 헤르메스 기본 스킬 39개 번들 탑재

- 작성: 2026-12-16, 브로콜리(`hermes-kr`) 개발 세션
- 상태: **대기(예약)** — 착수 조건: **브로콜리 UI 정리 작업(상·하단 점진 블러 등)이 마무리된 뒤** 착수. 착수 직전에 이 문서로 D1~D7 확정 → 승인 → 구현.
- 기준선(작성 시): HEAD `b290367`(UI 4차), 테스트 **298 passed**, 스키마 **v8**, 설정 키 91개
- 번호: **M4-1 제안.** 스펙 `docs/00-master-spec-v1.3.md` 에는 아직 M4 가 없다(M1~M3 만 정의). 착수 시 스펙 **v1.4** 에 "M4 — 기본 스킬 탑재"를 신설한다. (M3 는 '일을 맡기는 앱' 축이라 이 작업과 결이 다름)
- 원본: Hermes Agent v0.23.5 설치본 `skills/` 의 **번들 기본 스킬 44개** 중 Windows 에서 못 쓰는 5개(apple-notes·apple-reminders·findmy·imessage·xurl)를 뺀 **39개**

## 한 줄 요약

헤르메스 기본 스킬 39개를 **브로콜리 스킬 형식(단일 `.md`, 본문 7,000자 이하)** 으로 압축·치환해 앱에 동봉하고,
새 데이터 폴더 첫 실행 때 `skills/` 로 시드한다. 스킬 화면에 **기본** 배지로 보이고, 끄기·편집·'기본값으로 되돌리기' 가 된다.
앱 업데이트로 번들이 바뀌면 **사용자가 손대지 않은 기본 스킬만** 새 판으로 바꾼다.

## 실측한 제약 (착수 전 반드시 결정 필요)

| 제약 | 현재 값 | 39개에 미치는 영향 |
|---|---|---|
| 스킬 파일 크기 | `SKILL_MAX_BYTES` 8,192 · `BODY_MAX` 7,000자 (`core/skills.py`) | **22개가 8KB 초과** (claude-code 36KB, humanizer 34KB, p5js 28KB, claude-design 25KB, computer-use 18KB, hermes-agent 16KB, pdf 15KB, ascii-video 15KB, simplify-code 15KB, google-workspace 14KB, systematic-debugging 14KB, grounded-citations 13KB, manim-video 12KB, songwriting 11KB, baoyu-infographic 10KB, test-driven-development 10KB, arxiv 10KB, popular-web-designs 10KB, sdlc-review 9KB, requesting-code-review 9KB, spike 9KB, dogfood 9KB) → 그대로는 못 넣음 |
| 스킬 형식 | 단일 `skills/<슬러그>.md`, frontmatter `name·description·triggers·version·enabled·created·updated·use_count·source(auto\|user)` | 헤르메스의 `references/`·`templates/`·`scripts/` 폴더(18개 스킬에 존재)는 로더가 안 읽음 → 핵심만 본문에 흡수하거나 포기 |
| 프롬프트 카탈로그 | `SKILLS_INDEX_LIMIT = 40` (스킬당 1줄, `use_count` 높은 순) | 번들 39줄이면 자동 생성·사용자 스킬 자리가 **1칸**만 남음 → 상한 조정 또는 그룹화 필요 |
| 도구 이름 | 브로콜리 도구: `fs_list·fs_read·fs_search·fs_write·fs_delete·shell_exec·web_search·fetch_url·http_request·kb_search·ask_user` | 헤르메스 스킬 본문의 `terminal`·`read_file`·`write_file`·`patch`·`search_files`·`web_extract`·`browser_exec`·`delegate_task`·`memory`·`skill_manage`·`execute_code` 등을 치환/삭제해야 함 |
| 큐레이터(M3-3) | 오래 안 쓴 스킬을 stale→archived 로 정리 | 기본 스킬이 정리 대상이 되면 안 됨 (`source` 구분 필요) |

## 결정 요약 (승인 받을 항목)

| # | 결정 | 추천 A안 | 대안 B |
|---|---|---|---|
| **D1** | 번들 파일 위치·배포 | `src/hermes_kr/skills_bundled/<슬러그>.md` 39개 + `bundled_manifest.json`(슬러그·해시·번들 버전). `packaging/broccoli.spec` datas 에 추가. 앱 시작 시 `skills.bootstrap` 에서 시드 — 대상 슬러그 파일이 없으면 복사, 있고 해시가 매니페스트(=사용자 무수정)와 같으면 새 판으로 교체, 다르면(사용자 편집) 건드리지 않음 | 데이터 폴더에 안 심고 '기본 스킬(읽기 전용)' 로만 목록에 합침(외부 스킬 폴더 방식) — 편집·끄기 불가라 사용자 부담은 적지만 화면·프롬프트 분기 증가 |
| **D2** | 8KB 상한과 22개 대형 스킬 | 39개 전부 **브로콜리용으로 압축 재작성**(각 7,000자 이하·한국어 안내·도구명 치환본, 헤르메스 references 핵심만 1페이지에 흡수). `scripts/`·`templates/`·`references/` 폴더는 동봉하지 않음 | 상한을 올리고(예: 24KB) references 폴더 지원 — 로더·프롬프트·토큰·테스트 변경 큼 |
| **D3** | 카탈로그 40줄 상한 | `SKILLS_INDEX_LIMIT` 40 → **60** (번들 39 + 사용자·자동 21줄). 번들 줄은 `use_count` 0 이라 사용자 스킬 뒤로 밀리지 않게 정렬을 "사용자 → 번들" 로 고정 | 번들을 카테고리 12그룹 × 1줄로 접어 12줄만 사용(나머지는 스킬 화면/도구로 탐색) — 프롬프트 절약, 코드 추가 |
| **D4** | 도구·경로 치환 규칙 | 고정 치환표로 재작성: `terminal`→`shell_exec` · `read_file`→`fs_read` · `write_file`/`patch`→`fs_write` · `search_files`→`fs_search` · `web_search` 그대로 · `web_extract`→`fetch_url` · `execute_code`→`shell_exec`(+허용 폴더 안 파이썬) · `delegate_task`·`browser_exec`·`computer_use`·`vision_analyze`·`skill_manage`·`memory`·`hermes-agent` 관련 절차는 **문장 삭제 또는 "이 앱에서는 생략"으로 대체** · `~/.hermes/...` 경로는 데이터 폴더/허용 폴더 표기로 | 원문 유지 + 본문 머리에 "도구 이름 대응표" 1블록만 붙임(빠르지만 모델이 없는 도구를 부르려다 실패할 수 있음) |
| **D5** | 스킬 화면 표시 | 스킬 목록에 **기본** 배지(`source` 에 `builtin` 추가, 스키마 변경 없음 — 문자열 값). 편집·토글 가능, 삭제 버튼 대신 **기본값으로 되돌리기**(`skills_bundled/` 원본 복사). 사용자 스킬과 같은 목록에서 한 섹션("기본 스킬 39")으로 접기 | 배지 없이 일반 스킬과 동일 취급(코드 최소, 사용자가 헷갈릴 수 있음) |
| **D6** | 자동 생성·큐레이터와의 관계 | `source=builtin` 은 (1) 큐레이터 정리 대상 제외, (2) 사용자 스킬 자동 저장 시 중복 판정(`is_duplicate`) 대상에 포함, (3) `use_count` 는 기록하되 기본 정렬은 "사용자 → 기본" | 큐레이터·중복 판정에 그대로 포함(기본 스킬이 archived 되거나 같은 주제 자동 스킬이 중복 생성될 수 있음) |
| **D7** | 외부 CLI 가 필요한 스킬 | 39개 전부 넣되 본문 맨 앞에 **준비물** 블록(예: `github`→`gh`, `himalaya`→himalaya CLI, `google-workspace`→gws/OAuth, `teams-meeting-pipeline`→MS Graph, `claude-code`/`codex`→각 CLI, `ascii-video`→ffmpeg, `manim-video`→Manim CE, `codebase-inspection`→pygount, `microsoft-office`/`pdf`→파이썬 패키지). 없으면 콜리가 "이 스킬은 ○○가 필요해요" 로 안내하고 다른 방법으로 시도 | 준비물 없는 **약 27개만** 번들(github·himalaya·google-workspace·teams·claude-code·codex·computer-use·ascii-video·manim-video·codebase-inspection·microsoft-office·pdf 등 제외) |

## 범위

**넣는 것 (39)**
- autonomous-ai-agents: hermes-agent, claude-code, codex, computer-use
- creative: architecture-diagram, ascii-video, baoyu-infographic, claude-design, humanizer, manim-video, p5js, popular-web-designs, songwriting-and-ai-music
- devops: sdlc-review · email: himalaya, email-inbox-triage · media: youtube-content · note-taking: obsidian
- productivity: document-to-action-items, google-workspace, maps, meeting-action-items, microsoft-office, pdf, product-price-monitor, teams-meeting-pipeline, weekly-review-planning
- research: arxiv, competitor-news-monitor, grounded-citations
- software-development: codebase-inspection, dogfood, github, requesting-code-review, simplify-code, spike, systematic-debugging, test-driven-development
- web: blocked-page-recovery

**빼는 것 (5)**: apple-notes, apple-reminders, findmy, imessage (macOS 전용) · xurl (linux/macos + CLI)

**하지 않는 것**: 본문을 원문 그대로 넣기(8KB·도구명·개념 불일치), references/scripts 폴더 동봉(D2-B 를 고르면 예외), 새 도구 추가, 스킬 자동 설치/마켓, 외부 스킬 폴더 기능 변경.

## 작업 순서 (착수 후)

1. **스펙 v1.4**: §13 에 "M4 — 기본 스킬 탑재" 신설(M4-1 이 항목), 변경 이력 추가.
2. **D1~D7 확정** → 이 문서에 승인 결과 기록.
3. **번들 작성**: `skills_bundled/` 39개 `.md` 재작성(스킬별 준비물 블록·치환표·한국어 안내) + `bundled_manifest.json`.
4. **시드 로직**: `core/skills.py` `bootstrap` 에 번들 시드(해시 비교 3분기), `source=builtin`, 되돌리기 함수, 큐레이터·중복 판정 예외, `SKILLS_INDEX_LIMIT`(D3).
5. **API·화면**: `list_skills` 에 `builtin` 노출, 스킬 화면 기본 배지·되돌리기 버튼·"기본 스킬" 섹션.
6. **패키징**: `broccoli.spec` datas 에 `skills_bundled` 추가, exe 에서 첫 실행 시드 확인.
7. **검증**: 단위 테스트(시드 3분기·되돌리기·큐레이터 제외·중복 판정·인덱스 상한·카탈로그에 39줄 등장), `uv run pytest`, 브라우저 실측(새 데이터 폴더 → 스킬 화면 기본 39 → 하나 끄기·편집·되돌리기 → 대화에서 기본 스킬 1개가 실제로 읽혀 사용되는지 가짜 LLM 스크립트로 확인).

## 바꿀 수 있는 값

| 값 | 추천 |
|---|---|
| 번들 스킬 수 | 39 (D7-B 면 27) |
| 카탈로그 상한 | 60 (D3-A) |
| 준비물 블록 문구 | "준비물: ○○ (없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다)" |
| 되돌리기 확인 문구 | "기본 스킬을 처음 모습으로 되돌릴까요? 직접 고친 내용은 사라져요." |

## 구현 결과 (2026-12-16, D1~D7 A안)
- 완료: 번들 39개(`src/hermes_kr/skills_bundled/`)·빌드 스크립트(`scripts/build_skills_bundle.py`)·시드/되돌리기/보존(`core/skills.py`)·큐레이터 제외·`SKILLS_INDEX_LIMIT=60`·목록 기본 섹션/배지/되돌리기 버튼·패키징 spec datas.
- 결정과 달라진 점: (1) DB `skills.source` CHECK(auto/user) 를 유지하려고 DB 행은 user 로 저장하고 파일 frontmatter `source: builtin` 이 기준. (2) "해시가 매니페스트와 같으면" 판정은 `skills/.bundled_state.json` 에 설치 당시 해시를 둬서 사용자 무수정 여부를 비교하는 방식으로 구현. (3) 본문 전면 한국어 재작성 대신 원문 압축·도구명 치환·한국어 머리말 머리말(준비물/도구 이름)로 처리 — 39개 본문 한국어화는 후속.
- 테스트: `tests/test_m4_1_bundle.py` 7개 + `test_skills.py` 인덱스 60 갱신.
