---
name: codebase-inspection
description: pygount로 코드베이스의 코드 줄 수(LOC), 언어별 비중, 주석 비율을 검사한다.
triggers: ["codebase inspection", "pygount", "LOC", "Code Analysis", "Codebase", "Metrics", "코드베이스", "코드줄수"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- pygount(python) — 없으면 fs_search·shell_exec 로 대신 센다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# pygount로 코드베이스 검사

`pygount`로 저장소의 코드 줄 수, 언어별 구성, 파일 수, 코드 대비 주석 비율을 분석한다.

## 언제 쓰나

- 사용자가 LOC(코드 줄 수)를 묻는다.
- 저장소의 언어별 구성을 알고 싶어 한다.
- 코드베이스 크기나 구성 비율을 묻는다.
- 코드 대비 주석 비율을 원한다.
- "이 저장소가 얼마나 큰가" 같은 일반적인 질문이다.

## 설치

```bash
pip install --break-system-packages pygount 2>/dev/null || pip install pygount
```

## 1. 기본 요약 (가장 흔함)

파일 수, 코드 줄, 주석 줄을 포함한 전체 언어별 구성을 얻는다.

```bash
cd /path/to/repo
pygount --format=summary \
  --folders-to-skip=".git,node_modules,venv,.venv,__pycache__,.cache,dist,build,.next,.tox,.eggs,*.egg-info" \
  .
```

**중요:** 의존성·빌드 디렉터리를 빼려고 항상 `--folders-to-skip`를 쓴다. 빼지 않으면 pygount가 그 안까지 훑느라 매우 오래 걸리거나 멈출 수 있다.

## 2. 자주 빼는 폴더

프로젝트 종류에 맞게 조정한다.

```bash
# Python
--folders-to-skip=".git,venv,.venv,__pycache__,.cache,dist,build,.tox,.eggs,.mypy_cache"

# JavaScript/TypeScript
--folders-to-skip=".git,node_modules,dist,build,.next,.cache,.turbo,coverage"

# 일반용
--folders-to-skip=".git,node_modules,venv,.venv,__pycache__,.cache,dist,build,.next,.tox,vendor,third_party"
```

## 3. 특정 언어만 세기

```bash
# Python 파일만
pygount --suffix=py --format=summary .

# Python과 YAML만
pygount --suffix=py,yaml,yml --format=summary .
```

## 4. 파일별 상세 출력

```bash
# 기본 형식은 파일별 내역을 보여 준다
pygount --folders-to-skip=".git,node_modules,venv" .

# 코드 줄 수로 정렬
pygount --folders-to-skip=".git,node_modules,venv" . | sort -t$'\t' -k1 -nr | head -20
```

## 5. 출력 형식

```bash
# 요약 표 (기본 권장)
pygount --format=summary .

# 프로그램에서 쓰기 좋은 JSON
pygount --format=json .

# 파이프에 쓰기 좋게: Language, file count, code, docs, empty, string
pygount --format=summary . 2>/dev/null
```

## 6. 결과 읽기

요약 표의 열은 다음과 같다.
- **Language** — 감지된 프로그래밍 언어
- **Files** — 해당 언어의 파일 수
- **Code** — 실제 코드 줄 수(실행·선언 코드)
- **Comment** — 주석이나 문서 줄 수
- **%** — 전체에서 차지하는 비율

특수 가상 언어:
- `__empty__` — 빈 파일
- `__binary__` — 바이너리 파일(이미지, 컴파일 결과 등)
- `__generated__` — 자동 생성 파일(휴리스틱으로 감지)
- `__duplicate__` — 내용이 같은 파일
- `__unknown__` — 알 수 없는 파일 형식

## 주의

1. **.git, node_modules, venv는 항상 뺀다** — `--folders-to-skip`가 없으면 모든 것을 훑느라 몇 분이 걸리거나 큰 의존성 트리에서 멈출 수 있다.
2. **Markdown은 코드 줄이 0으로 나온다** — pygount가 Markdown 내용을 모두 주석으로 분류하기 때문이며 정상이다.
3. **JSON 파일은 코드 줄이 낮게 나온다** — 보수적으로 세는 경향이 있다. 정확한 JSON 줄 수는 `wc -l`로 직접 센다.
4. **큰 모노레포** — 아주 큰 저장소는 전부 훑지 말고 `--suffix`로 특정 언어만 대상으로 삼는다.
