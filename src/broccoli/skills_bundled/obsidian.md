---
name: obsidian
description: Obsidian 보관함의 노트를 읽고 검색하고 생성·편집하는 스킬.
triggers: ["Obsidian", "Notes", "Markdown", "Vault", "옵시디언", "노트"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- Obsidian 보관함 폴더(허용 폴더 안) — 없으면 일반 마크다운 파일로 대신한다
- `OBSIDIAN_VAULT_PATH` 환경 변수나 사용자가 알려 준 보관함 경로 — 모르면 `ask_user` 로 묻는다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Obsidian 보관함

파일 시스템을 먼저 쓰는 Obsidian 보관함 작업에 이 스킬을 쓴다. 노트 읽기, 노트 목록 보기, 노트 파일 검색, 노트 생성, 내용 덧붙이기, 위키링크 추가를 다룬다.

## 보관함 경로

파일 도구를 부르기 전에 알려진 보관함 경로를 확정한다.

문서화된 관례는 `OBSIDIAN_VAULT_PATH` 환경 변수다(예: `.env` 파일, 브로콜리 에서는 `$BROCCOLI_DATA_DIR/.env`). 설정돼 있지 않으면 `~/Documents/Obsidian Vault` 를 쓴다.

파일 도구는 셸 변수를 펼치지 않는다. `$OBSIDIAN_VAULT_PATH` 가 들어간 경로를 `fs_read`, `fs_write`, `fs_search` 에 넘기지 말고, 먼저 경로를 확인해 구체적인 절대 경로로 넘긴다. 보관함 경로에는 공백이 있을 수 있으므로 셸 명령보다 파일 도구를 우선한다.

보관함 경로를 모르면 `shell_exec` 로 `OBSIDIAN_VAULT_PATH` 를 확인하거나 기본 경로가 있는지 보는 데까지만 써도 된다. 경로를 알게 되면 다시 파일 도구로 돌아간다.

## 노트 읽기

확인한 절대 경로로 `fs_read` 를 쓴다. 줄 번호와 페이지 나눔을 주므로 `cat` 보다 이걸 우선한다.

## 노트 목록

확인한 보관함 경로로 `fs_list` 를 쓴다. `find` 나 `ls` 보다 우선한다.

- 모든 마크다운 노트를 보려면 보관함 경로에서 `pattern="*.md"` 로 `fs_list` 를 부른다(하위 폴더까지 보려면 `recursive=true`).
- 하위 폴더를 보려면 그 폴더의 절대 경로로 부른다.

## 검색

파일 이름과 내용 검색 모두 `fs_search` 를 쓴다. `grep`, `find`, `ls` 보다 우선한다.

- 내용 검색은 `fs_search` 에 내용 정규식을 `pattern` 으로 주고, 마크다운 노트로만 좁히려면 `glob="*.md"` 를 준다.
- 파일 이름으로 찾으려면 `fs_list` 의 `pattern` 을 쓴다.

## 노트 생성

확인한 절대 경로와 전체 마크다운 내용으로 `fs_write` 를 쓴다. 셸 heredoc 이나 `echo` 보다 우선한다. 셸 인용 문제를 피하고 구조화된 결과를 돌려받기 때문이다.

## 노트에 덧붙이기

파일 도구만으로 어색하지 않으면 파일 도구로 처리한다.

- `fs_read` 로 대상 노트를 읽는다.
- 고정된 문맥(기존 제목 뒤에 절을 추가하거나 알려진 끝 블록 앞에 덧붙이기)이 있으면 그 내용을 다시 써서 `fs_write` 한다. 원문은 이 앱에서 `patch`(이 앱에서는 생략)에 해당하는 작업이 따로 없으므로, 읽은 내용에 새 내용을 이어 붙여 전체를 `fs_write` 로 저장한다.
- 전체를 다시 쓰는 편이 어설픈 부분 수정보다 명확하면 `fs_write` 를 쓴다.

고정된 문맥이 없는 단순 추가는 가장 명확하고 안전한 선택지라면 `shell_exec` 를 써도 된다(또는 `fs_write` 의 `mode="append"`).

## 부분 편집

현재 내용이 안정된 문맥을 주면 해당 부분만 고친다. 셸 텍스트 재작성보다 `fs_read` → `fs_write` 흐름을 우선한다.

## 위키링크

Obsidian 은 `[[Note Name]]` 문법으로 노트를 연결한다. 노트를 만들 때 관련 내용을 이 문법으로 연결한다.
