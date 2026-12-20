---
name: github
description: gh CLI로 GitHub의 PR, 이슈, 코드 리뷰, 저장소, 인증, CI를 다룬다.
triggers: ["github", "gh", "git", "pull-requests", "issues", "code-review", "깃허브", "저장소"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- `gh` CLI (GitHub CLI) — 없으면 웹 검색·fetch_url 로 대신 시도
- 함께 동봉된 보조 파일은 `skills/github/` 아래에 있다 (`skills/github/references/`, `skills/github/templates/`).
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# GitHub

`gh` CLI로 GitHub 작업을 끝까지 처리한다(필요한 곳은 REST로 대체): 인증, 이슈, PR 수명 주기, 이슈→PR 전달, 코드 리뷰, 저장소 관리. 이 스킬은 예전 스킬 여섯 개를 하나로 합친 것이다. 각 워크플로의 전체 절차는 해당 참고 파일에 있으므로, 시작 전에 **반드시** 맞는 참고 파일을 먼저 읽는다. 아래 본문은 길을 안내할 뿐이다.

## 길잡이
| 작업 | 먼저 읽을 파일 |
|---|---|
| 인증 문제 / 새 기기 / 토큰·SSH 설정 / gh 로그인 | `skills/github/references/auth.md` |
| 이슈 생성·분류·라벨·담당자 지정·닫기 | `skills/github/references/issues.md` |
| 브랜치, 커밋, PR 생성, CI 확인, 병합 | `skills/github/references/pr-workflow.md` |
| 이슈를 검증된 PR까지 (전체 전달 루프) | `skills/github/references/issue-to-pr.md` |
| 남의 PR 리뷰: diff, 인라인 코멘트, 판정 | `skills/github/references/code-review.md` |
| 저장소 클론·생성·포크, 원격, 릴리스 | `skills/github/references/repo-management.md` |

보조 파일은 `skills/github/references/`(위 표의 문서와 `skills/github/references/ci-troubleshooting.md`, `skills/github/references/conventional-commits.md`, `skills/github/references/github-api-cheatsheet.md`, `skills/github/references/review-output-template.md`)와 `skills/github/templates/`(`skills/github/templates/pr-body-bugfix.md`, `skills/github/templates/pr-body-feature.md`, `skills/github/templates/bug-report.md`, `skills/github/templates/feature-request.md`)에 있다. 원문의 `scripts/gh-env.sh`·`scripts/git-credential-token.py` 인증 도우미는 이 번들에 없다. 인증 도우미가 필요하면 사용 가능한 `gh` CLI의 `gh auth login`·`gh auth setup-git` 또는 credential helper로 대신한다.

## 핵심 원칙 (모든 워크플로 공통)

- 세션마다 한 번 사전 점검한다: `gh auth status`. 실패하면 무엇보다 먼저 `skills/github/references/auth.md`를 본다.
- 원시 REST보다 `gh`를 우선하고, `gh`의 일반 명령이 다루지 못하는 엔드포인트에만 `gh api`로 내려간다(목록은 cheatsheet에 있다).
- `gh pr checks`로 직접 확인하지 않고 CI 통과를 보고하지 않는다. `state,mergedAt`을 확인하지 않고 병합됐다고 말하지 않는다.
- 쓰기 전에 전체 맥락을 읽는다: `gh issue view --comments` / `gh pr view --comments`. 결정은 제목이 아니라 스레드에 있다.
- 무언가를 만들기 전에 중복을 훑는다: `gh pr list --search` / `gh issue list --search`.

## 검증

- 각 워크플로에서 "끝"의 기준은 그 작업의 참고 파일이 정한다.
- 공통: CI, 병합, 릴리스, 이슈 상태처럼 원격 상태에 대한 모든 주장은 기억이 아니라 새로 실행한 `gh` 읽기 결과로 뒷받침한다.
