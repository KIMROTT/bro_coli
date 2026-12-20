---
name: arxiv
description: arXiv 논문을 키워드·저자·분야·ID로 검색하고 인용·전문까지 정리한다.
triggers: ["arxiv", "Research", "Arxiv", "Papers", "Academic", "Science", "API", "논문"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- arXiv·Semantic Scholar API 는 `fetch_url` 또는 `shell_exec`(`curl`)로 호출한다 — API 키나 추가 패키지가 없다.
- 검색 도우미 스크립트 `skills/arxiv/scripts/search_arxiv.py` 가 동봉되어 있다(파이썬 표준 라이브러리만 사용).
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# arXiv 논문 조사

arXiv의 무료 REST API로 학술 논문을 검색·조회한다. API 키가 필요 없고 의존성도 없다 — `curl` 만 있으면 된다.

## 빠른 참조

| 작업 | 명령 |
|------|------|
| 논문 검색 | `curl "https://export.arxiv.org/api/query?search_query=all:QUERY&max_results=5"` |
| 특정 논문 조회 | `curl "https://export.arxiv.org/api/query?id_list=2402.03300"` |
| 초록 읽기(웹) | `fetch_url(urls=["https://arxiv.org/abs/2402.03300"])` |
| 전문 읽기(PDF) | `fetch_url(urls=["https://arxiv.org/pdf/2402.03300"])` |

## 논문 검색

API 는 Atom XML 을 돌려준다. `grep`/`sed` 로 파싱하거나 `python` 으로 넘겨 깔끔하게 출력한다.

### 기본 검색

```bash
curl -s "https://export.arxiv.org/api/query?search_query=all:GRPO+reinforcement+learning&max_results=5"
```

### 깔끔한 출력

이 앱에는 XML 파싱을 대신해 주는 도우미 스크립트 `skills/arxiv/scripts/search_arxiv.py` 가 동봉되어 있다(파이썬 표준 라이브러리만 사용). 아래 예시는 편의상 `scripts/search_arxiv.py` 로 적었으니, 동봉 경로로 바꿔 실행한다.

```bash
python scripts/search_arxiv.py "GRPO reinforcement learning"
python scripts/search_arxiv.py "transformer attention" --max 10 --sort date
python scripts/search_arxiv.py --author "Yann LeCun" --max 5
python scripts/search_arxiv.py --category cs.AI --sort date
python scripts/search_arxiv.py --id 2402.03300
python scripts/search_arxiv.py --id 2402.03300,2401.12345
```

## 검색 쿼리 문법

| 접두사 | 검색 대상 | 예 |
|--------|----------|-----|
| `all:` | 모든 필드 | `all:transformer+attention` |
| `ti:` | 제목 | `ti:large+language+models` |
| `au:` | 저자 | `au:vaswani` |
| `abs:` | 초록 | `abs:reinforcement+learning` |
| `cat:` | 분야 | `cat:cs.AI` |
| `co:` | 주석 | `co:accepted+NeurIPS` |

### 불리언 연산자

```
# AND (default when using +)
search_query=all:transformer+attention

# OR
search_query=all:GPT+OR+all:BERT

# AND NOT
search_query=all:language+model+ANDNOT+all:vision

# Exact phrase
search_query=ti:"chain+of+thought"

# Combined
search_query=au:hinton+AND+cat:cs.LG
```

## 정렬과 페이지네이션

| 매개변수 | 선택 값 |
|-----------|---------|
| `sortBy` | `relevance`, `lastUpdatedDate`, `submittedDate` |
| `sortOrder` | `ascending`, `descending` |
| `start` | 결과 오프셋(0부터) |
| `max_results` | 결과 수(기본 10, 최대 30000) |

```bash
# Latest 10 papers in cs.AI
curl -s "https://export.arxiv.org/api/query?search_query=cat:cs.AI&sortBy=submittedDate&sortOrder=descending&max_results=10"
```

## 특정 논문 가져오기

```bash
# By arXiv ID
curl -s "https://export.arxiv.org/api/query?id_list=2402.03300"

# Multiple papers
curl -s "https://export.arxiv.org/api/query?id_list=2402.03300,2401.12345,2403.00001"
```

## 논문 내용 읽기

초록 페이지는 `fetch_url(urls=["https://arxiv.org/abs/2402.03300"])`, 전문 PDF 는 `fetch_url(urls=["https://arxiv.org/pdf/2402.03300"])` 로 읽는다. 원문의 `web_extract(urls=["https://arxiv.org/abs/2402.03300"])`·`web_extract(urls=["https://arxiv.org/pdf/2402.03300"])` 표기를 `fetch_url` 로 바꾼 것이다. 로컬 PDF 처리는 원문의 `ocr-and-documents` 스킬 대신 이 앱의 `pdf` 스킬을 쓴다.

## 주요 분야

| 분야 | 이름 |
|----------|-------|
| `cs.AI` | 인공지능 |
| `cs.CL` | 계산언어학(NLP) |
| `cs.CV` | 컴퓨터 비전 |
| `cs.LG` | 기계학습 |
| `cs.CR` | 암호학과 보안 |
| `stat.ML` | 기계학습(통계) |
| `math.OC` | 최적화와 제어 |
| `physics.comp-ph` | 전산물리 |

전체 목록: https://arxiv.org/category_taxonomy

## Semantic Scholar(인용·관련 논문·저자 프로필)

arXiv 는 인용 데이터와 추천을 제공하지 않는다. 그건 Semantic Scholar API 로 얻는다 — 무료이고 기본 사용에는 키가 필요 없으며(초당 1회), JSON 을 돌려준다.

### 논문 정보와 인용 수

```bash
# By arXiv ID
curl -s "https://api.semanticscholar.org/graph/v1/paper/arXiv:2402.03300?fields=title,authors,citationCount,referenceCount,influentialCitationCount,year,abstract" | python -m json.tool

# By Semantic Scholar paper ID or DOI
curl -s "https://api.semanticscholar.org/graph/v1/paper/DOI:10.1234/example?fields=title,citationCount"
```

### 인용·참고문헌·검색·추천·저자

```bash
# 이 논문을 인용한 논문
curl -s "https://api.semanticscholar.org/graph/v1/paper/arXiv:2402.03300/citations?fields=title,authors,year,citationCount&limit=10" | python -m json.tool

# 이 논문이 인용한 참고문헌
curl -s "https://api.semanticscholar.org/graph/v1/paper/arXiv:2402.03300/references?fields=title,authors,year,citationCount&limit=10" | python -m json.tool

# 논문 검색(JSON 반환)
curl -s "https://api.semanticscholar.org/graph/v1/paper/search?query=GRPO+reinforcement+learning&limit=5&fields=title,authors,year,citationCount,externalIds" | python -m json.tool

# 추천
curl -s -X POST "https://api.semanticscholar.org/recommendations/v1/papers/" \
  -H "Content-Type: application/json" \
  -d '{"positivePaperIds": ["arXiv:2402.03300"], "negativePaperIds": []}' | python -m json.tool

# 저자 프로필
curl -s "https://api.semanticscholar.org/graph/v1/author/search?query=Yann+LeCun&fields=name,hIndex,citationCount,paperCount" | python -m json.tool
```

유용한 필드: `title`, `authors`, `year`, `abstract`, `citationCount`, `referenceCount`, `influentialCitationCount`, `isOpenAccess`, `openAccessPdf`, `fieldsOfStudy`, `publicationVenue`, `externalIds`(arXiv ID, DOI 등 포함).

## 전체 조사 흐름

1. **탐색**: `python scripts/search_arxiv.py "your topic" --sort date --max 10`
2. **영향력 평가**: `curl -s "https://api.semanticscholar.org/graph/v1/paper/arXiv:ID?fields=citationCount,influentialCitationCount"`
3. **초록 읽기**: `fetch_url(urls=["https://arxiv.org/abs/ID"])`(원문 `web_extract(urls=["https://arxiv.org/abs/ID"])`)
4. **전문 읽기**: `fetch_url(urls=["https://arxiv.org/pdf/ID"])`(원문 `web_extract(urls=["https://arxiv.org/pdf/ID"])`)
5. **관련 연구 찾기**: `curl -s "https://api.semanticscholar.org/graph/v1/paper/arXiv:ID/references?fields=title,citationCount&limit=20"`
6. **추천 받기**: Semantic Scholar 추천 엔드포인트에 POST
7. **저자 추적**: `curl -s "https://api.semanticscholar.org/graph/v1/author/search?query=NAME"`

## 호출 제한

| API | 제한 | 인증 |
|-----|------|------|
| arXiv | 3초에 약 1회 | 필요 없음 |
| Semantic Scholar | 1초에 1회 | 필요 없음(API 키가 있으면 초당 100회) |

## 참고 사항

- arXiv 는 Atom XML 을 돌려준다 — 깔끔한 출력에는 도우미 스크립트나 파싱 코드를 쓴다.
- Semantic Scholar 는 JSON 을 돌려준다 — `python -m json.tool` 로 읽기 좋게 정리한다.
- arXiv ID: 구형(`hep-th/0601001`)과 신형(`2402.03300`)
- PDF: `https://arxiv.org/pdf/{id}` — 초록: `https://arxiv.org/abs/{id}`
- HTML(있을 때): `https://arxiv.org/html/{id}`

## ID 버전

- `arxiv.org/abs/1706.03762` 은 항상 **최신** 버전을 가리킨다.
- `arxiv.org/abs/1706.03762v1` 은 바뀌지 않는 **특정** 버전을 가리킨다.
- 인용을 만들 때는 실제로 읽은 버전 접미사를 보존한다 — 나중 버전에서 내용이 크게 바뀔 수 있다.
- API `<id>` 필드는 버전이 붙은 URL(예: `http://arxiv.org/abs/1706.03762v7`)을 돌려준다.

## 철회된 논문

논문은 제출 후 철회될 수 있다. 그럴 때는 다음과 같다.

- `<summary>` 필드에 철회 안내가 들어 있다("withdrawn", "retracted"를 찾는다).
- 메타데이터 필드가 비어 있을 수 있다.
- 결과를 유효한 논문으로 다루기 전에 항상 초록을 확인한다.

원문이 길어 핵심 절차만 담았다.
