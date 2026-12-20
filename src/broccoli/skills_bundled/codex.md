---
name: codex
description: OpenAI Codex CLI에 기능 구현, 리팩터링, PR 리뷰 같은 코딩 작업을 위임한다.
triggers: ["codex", "Codex", "OpenAI", "Code-Review", "Refactoring", "pty", "코덱스", "코딩위임"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- OpenAI Codex CLI — 없으면 직접 편집·shell_exec 로 대신 시도
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Codex CLI

[Codex](https://github.com/openai/codex)(OpenAI의 자율 코딩 에이전트 CLI)에 코딩 작업을 위임한다. 브로콜리에서는 `shell_exec`로 호출한다.

## 언제 쓰나

- 기능 구현
- 리팩터링
- PR 리뷰
- 여러 이슈 일괄 수정

`codex` CLI와 git 저장소가 필요하다.

## 설치와 인증

- Codex 설치: `npm install -g @openai/codex`
- OpenAI 인증 설정: `OPENAI_API_KEY` 또는 Codex CLI 로그인 흐름의 OAuth 자격 증명
- **반드시 git 저장소 안에서 실행한다** — Codex는 저장소 밖에서 실행을 거부한다.
- `shell_exec` 호출에 `pty=true`를 준다. Codex는 대화형 터미널 앱이다.
- 브로콜리 자체의 `model.provider: openai-codex`는 `broccoli auth add openai-codex` 뒤 `데이터 폴더/auth.json`에 있는 브로콜리 관리 Codex OAuth를 쓴다. 독립 Codex CLI의 OAuth 세션은 `~/.codex/auth.json`에 있을 수 있으므로, `OPENAI_API_KEY`가 없다는 것만으로 인증이 빠졌다고 판단하지 않는다.

## 한 번 실행

```bash
shell_exec(command="codex exec 'Add dark mode toggle to settings'", workdir="~/project", pty=true)
```

임시 작업용(Codex는 git 저장소가 필요):

```bash
shell_exec(command="cd $(mktemp -d) && git init && codex exec 'Build a snake game in Python'", pty=true)
```

## 백그라운드 모드 (긴 작업)

```bash
# PTY로 백그라운드 시작
shell_exec(command="codex exec --sandbox workspace-write 'Refactor the auth module'", workdir="~/project", background=true, pty=true)
# session_id 반환

# 진행 확인
process(action="poll", session_id="<id>")
process(action="log", session_id="<id>")

# Codex가 질문하면 입력 전달
process(action="submit", session_id="<id>", data="yes")

# 필요하면 종료
process(action="kill", session_id="<id>")
```

`process` 도구는 이 앱에 없다(이 앱에서는 생략). 긴 작업은 `shell_exec`의 `background=true`로 시작하고 출력·로그를 주기적으로 확인하는 방식으로 대신한다.

## 주요 플래그

| 플래그 | 효과 |
|---|---|
| `exec "prompt"` | 한 번 실행하고 끝나면 종료 |
| `--sandbox workspace-write` (`-s`) | 샌드박스로 실행하되 작업 공간 안의 파일 변경은 자동 승인 (권장 자동 빌드 모드) |
| `--dangerously-bypass-approvals-and-sandbox` | 샌드박스·승인 모두 없음 (가장 빠르고 가장 위험함, `--yolo`도 숨은 별칭으로 동작) |
| `--sandbox danger-full-access` | Codex 샌드박스 없음. 호스트 서비스 문맥이 bubblewrap을 깨뜨릴 때 유용 |

> **폐기 예정:** `--full-auto`는 아직 동작하지만 현재 CLI가 `--sandbox workspace-write`를 쓰라고 경고한다.

## 브로콜리 게이트웨이 주의

브로콜리 게이트웨이·서비스 문맥(예: Telegram으로 구동되는 세션)에서 Codex CLI를 부르면, 사용자의 대화형 셸에서는 되던 명령도 `workspace-write` 샌드박스가 실패할 수 있다. 흔한 증상은 `setting up uid map: Permission denied`나 `loopback: Failed RTM_NEWADDR: Operation not permitted` 같은 bubblewrap·user-namespace 오류다.

그 문맥에서는 다음을 선호한다.

```bash
codex exec --sandbox danger-full-access "<task>"
```

대신 안전 경계는 프로세스 경계로 만든다. 명시적 `workdir`, 실행 전 깨끗한 git 상태, 좁은 작업 프롬프트, `git diff` 검토, 대상 테스트, 광범위한 변경을 커밋하기 전 사람·에이전트의 확인을 쓴다.

## PR 리뷰

안전한 리뷰를 위해 임시 디렉터리에 클론한다.

```bash
shell_exec(command="REVIEW=$(mktemp -d) && git clone https://github.com/user/repo.git $REVIEW && cd $REVIEW && gh pr checkout 42 && codex review --base origin/main", pty=true)
```

## worktree로 이슈 병렬 수정

```bash
# worktree 생성
shell_exec(command="git worktree add -b fix/issue-78 데이터 폴더/cache/scratch/issue-78 main", workdir="~/project")
shell_exec(command="git worktree add -b fix/issue-99 데이터 폴더/cache/scratch/issue-99 main", workdir="~/project")

# 각각에서 Codex 실행
shell_exec(command="codex --sandbox workspace-write exec 'Fix issue #78: <description>. Commit when done.'", workdir="데이터 폴더/cache/scratch/issue-78", background=true, pty=true)
shell_exec(command="codex --sandbox workspace-write exec 'Fix issue #99: <description>. Commit when done.'", workdir="데이터 폴더/cache/scratch/issue-99", background=true, pty=true)

# 모니터링
process(action="list")

# 완료 후 푸시하고 PR 생성
shell_exec(command="cd 데이터 폴더/cache/scratch/issue-78 && git push -u origin fix/issue-78")
shell_exec(command="gh pr create --repo user/repo --head fix/issue-78 --title 'fix: ...' --body '...'")

# 정리
shell_exec(command="git worktree remove 데이터 폴더/cache/scratch/issue-78", workdir="~/project")
```

## 배치 PR 리뷰

```bash
# PR ref 모두 가져오기
shell_exec(command="git fetch origin '+refs/pull/*/head:refs/remotes/origin/pr/*'", workdir="~/project")

# 여러 PR을 병렬로 리뷰
shell_exec(command="codex exec 'Review PR #86. git diff origin/main...origin/pr/86'", workdir="~/project", background=true, pty=true)
shell_exec(command="codex exec 'Review PR #87. git diff origin/main...origin/pr/87'", workdir="~/project", background=true, pty=true)

# 결과 게시
shell_exec(command="gh pr comment 86 --body '<review>'", workdir="~/project")
```

## 규칙

1. **항상 `pty=true`를 쓴다** — Codex는 대화형 터미널 앱이라 PTY 없이 멈춘다.
2. **git 저장소가 필수다** — git 디렉터리 밖에서는 실행되지 않는다. 임시 작업은 `mktemp -d && git init`을 쓴다.
3. **한 번 실행에는 `exec`를 쓴다** — `codex exec "prompt"`는 실행 후 깔끔하게 종료된다.
4. **빌드에는 `--sandbox workspace-write`를 쓴다** — 샌드박스 안의 변경을 자동 승인한다(`--full-auto`는 이 용도로 폐기 예정).
5. **긴 작업은 백그라운드로** — `background=true`를 쓰고 `process` 도구로 확인한다(이 앱에서는 생략, `shell_exec` 출력 확인으로 대신).
6. **방해하지 않는다** — `poll`/`log`로 지켜보며 오래 걸리는 작업을 참는다.
7. **병렬도 괜찮다** — 배치 작업으로 Codex 프로세스를 여러 개 동시에 돌린다.
