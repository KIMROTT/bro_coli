---
name: spike
description: "빌드 전에 아이디어를 검증하는 일회용 실험."
triggers: ["spike", "prototype", "experiment", "feasibility", "proof-of-concept", "research", "mvp", "스파이크"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- 필수 준비물은 없다 — 조사 단계에서 문서를 읽고, 프로젝트에 이미 설치된 도구만 쓴다.
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Spike

실제 빌드에 들어가기 전에 아이디어를 **가늠해 보는** 스킬이다. 실행 가능성 검증, 접근법 비교, 어떤 조사로도 답이 안 나오는 미지수 확인에 쓴다. 스파이크는 설계상 일회용이다. 빚을 갚았으면 버린다.

사용자가 "이거 한번 해 보자", "X가 되는지 보고 싶다", "spike this out", "Y에 들어가기 전에", "Z 빠른 프로토타입", "이게 가능은 해?", "A와 B 비교" 같은 말을 할 때 이 스킬을 쓴다.

## 쓰지 않는 경우

- 문서나 코드를 읽으면 답을 알 수 있다 — 조사만 하고 만들지 않는다
- 프로덕션 경로의 작업이다 — `plan` 스킬을 쓴다
- 이미 검증된 아이디어다 — 바로 구현으로 간다

## 전체 GSD 시스템이 설치된 경우

`npx get-shit-done-cc --broccoli`로 `gsd-spike`가 형제 스킬로 보이면, 전체 GSD 워크플로가 필요할 때는 **`gsd-spike`**를 선호한다: `.planning/spikes/` 영속 상태, 세션 간 MANIFEST 추적, Given/When/Then 판정 형식, GSD 나머지와 통합되는 커밋 패턴. 이 스킬은 전체 시스템이 없거나 원치 않는 사용자용 경량 독립 버전이다.

## 핵심 방법

규모와 무관하게 모든 스파이크는 이 루프를 따른다.

```
decompose  →  research  →  build  →  verdict
   ↑__________________________________________↓
                  iterate on findings
```

### 1. 분해

아이디어를 **독립적 실행 가능성 질문 2-5개**로 쪼갠다. 질문 하나가 스파이크 하나다. Given/When/Then 틀로 표로 제시한다.

```
spikes/
├── 001-websocket-streaming/
│   ├── README.md
│   └── main.py
├── 002a-pdf-parse-pdfjs/
│   ├── README.md
│   └── parse.js
└── 002b-pdf-parse-camelot/
    ├── README.md
    └── parse.py
```

**스파이크 유형:**
- **standard** — 한 접근으로 한 질문에 답함
- **comparison** — 같은 질문, 다른 접근(번호 공유, 접미어 `a`/`b`/`c`)

**좋은 질문:** 구체적 실행 가능성 + 관찰 가능한 출력.
**나쁜 질문:** 너무 넓거나, 관찰 가능한 출력이 없거나, 그냥 "X 문서 읽기".

**위험 순으로 정렬한다.** 아이디어를 가장 죽일 가능성이 큰 스파이크를 먼저 한다. 어려운 부분이 안 되면 쉬운 부분 프로토타입은 소용없다.

사용자가 무엇을 스파이크할지 정확히 알고 있다고 말하면 분해를 건너뛰고 그 아이디어를 스파이크 하나로 다룬다.

### 2. 정렬 (스파이크가 여럿일 때)

스파이크 표를 제시하고 묻는다: "이 순서로 모두 만들까요, 조정할까요?" 코드를 쓰기 전에 사용자가 빼거나, 순서를 바꾸거나, 다시 틀 수 있게 한다.

### 3. 조사 (스파이크마다, 만들기 전)

스파이크도 조사가 필요하다 — 맞는 접근을 고를 만큼만 조사하고 만든다. 스파이크마다:

1. **간단히 설명한다.** 2-3문장: 무엇인지, 왜 중요한지, 핵심 위험.
2. 선택지가 실재하면 **경쟁 접근을 나열한다.**

   | 접근 | 도구/라이브러리 | 장점 | 단점 | 상태 |
   |---|---|---|---|---|
   | ... | ... | ... | ... | 유지 중 / 중단됨 / 베타 |

3. **하나를 고른다.** 이유를 밝힌다. 믿을 만한 것이 2개 이상이면 스파이크 안에서 빠른 변형을 만든다.
4. 외부 의존성이 없는 순수 로직이면 조사를 건너뛴다.

조사에는 다음 도구를 쓴다.

- `web_search("python websocket streaming libraries 2025")` — 후보 찾기
- `web_extract(urls=["https://websockets.readthedocs.io/..."])` — 실제 문서 읽기(마크다운 반환). 이 앱에서는 `fetch_url`로 대신한다.
- `terminal("pip show websockets | grep Version")` — 프로젝트 venv에 설치된 버전 확인. 이 앱에서는 `shell_exec`로 대신한다.

문서 페이지가 없는 라이브러리는 클론해서 `read_file`로 `README.md` / `examples/`를 읽는다. Context7 MCP가 설정돼 있으면 `mcp_*_resolve-library-id` → `mcp_*_query-docs`도 좋은 출처다.

### 4. 만들기

스파이크마다 디렉터리 하나. 독립적으로 유지한다.

```
terminal("mkdir -p spikes/001-websocket-streaming")
write_file("spikes/001-websocket-streaming/README.md", "# 001: websocket-streaming\n\n...")
write_file("spikes/001-websocket-streaming/main.py", "...")
terminal("cd spikes/001-websocket-streaming && python main.py")
# Observe output, iterate.
```

**사용자가 만질 수 있는 쪽을 선호한다.** 출력이 "it works" 로그 한 줄뿐인 스파이크는 실패다. 사용자는 스파이크가 도는 것을 *느끼고* 싶어 한다. 기본 선택지(선호 순):

1. 입력을 받고 관찰 가능한 출력을 내는 실행 가능한 CLI
2. 동작을 보여 주는 최소 HTML 페이지
3. 엔드포인트 하나짜리 작은 웹 서버
4. 알아볼 수 있는 단언으로 질문을 검증하는 단위 테스트

**빠름보다 깊이.** 해피 패스 한 번 돌려 보고 "된다"고 선언하지 않는다. 엣지 케이스를 시험하고, 의아한 결과를 따라간다. 조사가 정직해야 판정을 믿을 수 있다.

스파이크가 특별히 요구하지 않으면 **피한다:** 복잡한 패키지 관리, 빌드 도구·번들러, Docker, env 파일, 설정 시스템. 전부 하드코딩한다 — 스파이크니까.

**스파이크 하나 만들기** — 전형적 도구 순서:

```
delegate_task(tasks=[
    {"goal": "Build 002a-pdf-parse-pdfjs: ...", "toolsets": ["terminal", "file", "web"]},
    {"goal": "Build 002b-pdf-parse-camelot: ...", "toolsets": ["terminal", "file", "web"]},
])
```

**병렬 비교 스파이크(002a / 002b) — 위임.** 두 접근이 병렬로 돌 수 있고 둘 다 실제 작업(10줄 프로토타입이 아닌)이 필요하면 `delegate_task`로 분기한다. 각 서브에이전트가 판정을 돌려주고, 내가 정면 비교를 쓴다. (이 앱에서는 생략 — 비교 변형을 직접 하나씩 만든다.)

### 5. 판정

각 스파이크의 `README.md`는 이렇게 끝낸다.

```markdown
## Verdict: VALIDATED | PARTIAL | INVALIDATED

### What worked
- ...

### What didn't
- ...

### Surprises
- ...

### Recommendation for the real build
- ...
```

**VALIDATED** = 핵심 질문에 증거와 함께 "예".
**PARTIAL** = 제약 X, Y, Z 아래에서 동작 — 제약을 기록한다.
**INVALIDATED** = 동작하지 않음, 이유는 이것. 이것도 성공한 스파이크다.

## 비교 스파이크

두 접근이 같은 질문에 답하면(002a / 002b) **연달아** 만든 뒤 마지막에 정면 비교한다.

```markdown
## Head-to-head: pdfjs vs camelot

| Dimension | pdfjs (002a) | camelot (002b) |
|-----------|--------------|----------------|
| Extraction quality | 9/10 structured | 7/10 table-only |
| Setup complexity | npm install, 1 line | pip + ghostscript |
| Perf on 100-page PDF | 3s | 18s |
| Handles rotated text | no | yes |

**Winner:** pdfjs for our use case. Camelot if we need table-first extraction later.
```

## 프론티어 모드 (다음에 무엇을 스파이크할지 고르기)

스파이크가 이미 있고 사용자가 "다음엔 뭘 스파이크하지?"라고 물으면 기존 디렉터리를 훑어 찾는다.

- **통합 위험** — 같은 자원을 건드리지만 따로 시험된 검증된 스파이크 둘
- **데이터 핸드오프** — A의 출력이 B의 입력과 호환된다고 가정만 하고 증명 안 한 것
- **비전의 빈틈** — 가정했지만 미검증인 기능
- **대안 접근** — PARTIAL이나 INVALIDATED 스파이크의 다른 각도

후보 2-4개를 Given/When/Then으로 제안하고 사용자가 고르게 한다.

## 출력

- 저장소 루트에 `spikes/` 생성(GSD 관례이면 `.planning/spikes/`)
- 스파이크당 디렉터리 하나: `NNN-descriptive-name/`
- 스파이크마다 `README.md`에 질문, 접근, 결과, 판정 기록
- 코드는 버릴 것 — 프로덕션 정리에 이틀이 걸리는 스파이크는 나쁜 스파이크다

## 출처

GSD(Get Shit Done) 프로젝트의 `/gsd-spike` 워크플로에서 각색 — MIT © 2025 Lex Christopherson ([gsd-build/get-shit-done](https://github.com/gsd-build/get-shit-done)). 전체 GSD는 영속 스파이크 상태, MANIFEST 추적, 더 넓은 스펙 주도 개발 파이프라인 통합을 제공한다. `npx get-shit-done-cc --broccoli --global`로 설치한다.
