---
name: claude-code
description: Claude Code CLI에 기능 구현, 리뷰, PR 같은 코딩 작업을 위임하고 오케스트레이션한다.
triggers: ["claude code", "claude-code", "Claude", "Anthropic", "Code-Review", "PTY", "클로드코드", "코딩위임"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- Claude Code CLI — 없으면 직접 편집·shell_exec 로 대신 시도
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Claude Code — 오케스트레이션 안내

[Claude Code](https://code.claude.com/docs/en/cli-reference)(Anthropic의 자율 코딩 에이전트 CLI)에 코딩 작업을 위임한다. 브로콜리에서는 `shell_exec`로 호출한다. Claude Code v2.x는 파일 읽기, 코드 작성, 셸 명령, 서브에이전트 생성, git 워크플로를 스스로 처리한다.

## 설치와 인증

- 설치: `npm install -g @anthropic-ai/claude-code`
- 인증: `claude`를 한 번 실행해 로그인한다(Pro/Max는 브라우저 OAuth, 또는 `ANTHROPIC_API_KEY` 설정). 콘솔은 `claude auth login --console`, SSO는 `claude auth login --sso`.
- 확인: `claude auth status`(JSON) 또는 `claude auth status --text`, 점검은 `claude doctor`, 버전은 `claude --version`(v2.x 이상), 업데이트는 `claude update` 또는 `claude upgrade`.

## 두 가지 실행 모드

### 모드 1: 프린트 모드(`-p`) — 비대화형 (대부분 권장)

한 번 실행하고 결과를 내고 종료한다. PTY도 대화형 확인 창도 필요 없어 가장 깔끔하다.

```bash
shell_exec(command="claude -p 'Add error handling to all API calls in src/' --allowedTools 'Read,Edit' --max-turns 10", workdir="/path/to/project", timeout=120)
```

- 한 번짜리 코딩 작업(버그 수정, 기능 추가, 리팩터링), CI/CD 자동화, `--json-schema` 구조 추출, 파이프 입력(`cat file | claude -p "analyze this"`)에 쓴다.
- 모든 대화형 창을 건너뛴다: 작업 공간 신뢰 창도, 권한 확인도 없다.

### 모드 2: tmux 기반 대화형 PTY — 여러 턴 세션

후속 프롬프트와 슬래시 명령을 쓰며 실시간으로 지켜볼 수 있다. tmux 조율이 **필요**하다.

```bash
shell_exec(command="tmux new-session -d -s claude-work -x 140 -y 40")
shell_exec(command="tmux send-keys -t claude-work 'cd /path/to/project && claude' Enter")
shell_exec(command="sleep 15 && tmux capture-pane -t claude-work -p -S -50")
shell_exec(command="tmux send-keys -t claude-work '/exit' Enter")
```

- 여러 턴의 반복 작업(리팩터링 → 리뷰 → 수정 → 테스트)과 `/compact`·`/review`·`/model` 같은 슬래시 명령에 적합하다.

## 대화상자 처리 (대화형 모드에서 중요)

Claude Code는 첫 실행 때 최대 두 개의 확인 창을 띄운다. tmux send-keys로 반드시 처리한다.

- **작업 공간 신뢰(디렉터리 첫 방문):** 기본값이 "Yes, I trust this folder"이므로 `tmux send-keys -t <session> Enter`면 된다. 한 번 승인한 디렉터리에서는 다시 뜨지 않는다.
- **개별 권한 요청:** 파일 쓰기·셸·네트워크마다 창이 뜬다. 먼저 `tmux capture-pane -t <session> -p -S -30`으로 창을 읽고 `tmux send-keys -t <session> Enter`로 그 하나만 승인한다(Esc는 거절).
- 더 좁은 선택으로 `--permission-mode acceptEdits`가 있다. 작업 디렉터리 안의 파일 편집만 자동 승인하고 셸 등은 계속 묻는다.
- `--dangerously-skip-permissions`는 전체 실행의 권한 창을 없앤다. 명시적으로 요청받았고, 전체 프로세스가 컨테이너·VM·[sandbox runtime](https://code.claude.com/docs/en/sandbox-environments#sandbox-runtime) 같은 격리 경계 안에서 비루트 사용자로 돌 때만 쓴다. git worktree(`claude -w`)는 파일 편집만 격리할 뿐 샌드박스가 아니고, `/sandbox`도 그 자체로는 부족하다. 경고 창 기본값은 "No, exit"이므로 승인은 `tmux send-keys -t <session> Down && sleep 0.3 && tmux send-keys -t <session> Enter`로 한다. 프린트 모드는 이 창을 건너뛴다.

## 주요 CLI 하위 명령

| 명령 | 용도 |
|---|---|
| `claude`, `claude "query"`, `claude -p "query"` | REPL 시작 / 초기 프롬프트 / 프린트 모드 |
| `cat file \| claude -p "query"`, `claude -c`, `claude -r "id"` | 파이프 입력 / 최근 대화 계속 / 세션 재개 |
| `claude auth login`, `claude auth status` | 로그인(`--console`, `--sso`) / 상태 확인(`--text`) |
| `claude mcp add <name> -- <cmd>`, `claude mcp list`, `claude mcp remove <name>` | MCP 서버 추가·목록·삭제 |
| `claude agents`, `claude doctor`, `claude install [target]`, `claude setup-token` | 에이전트 목록 / 설치 점검 / 네이티브 설치 / 장기 토큰 |

## 출력과 세션 활용

- 구조화 JSON: `--output-format json`. 결과의 `structured_output`을 파싱한다. 주요 필드는 `session_id`, `num_turns`, `total_cost_usd`, `subtype`(`success`, `error_max_turns`, `error_budget`)다.
- 스트리밍: `--output-format stream-json --verbose --include-partial-messages`. 이벤트의 `system/api_retry`에서 `attempt`, `max_retries`, `error`(`rate_limit`, `billing_error`)를 본다.
- 파이프 입력: `cat src/auth.py | claude -p 'Review this code for bugs' --max-turns 1`, `git diff HEAD~3 | claude -p 'Summarize these changes' --max-turns 1`.
- 스키마 추출: `--json-schema '<schema>'`를 주고 `structured_output`을 읽는다.
- 세션 재개: `--resume <id>`, 같은 디렉터리의 최근 세션은 `--continue`, 새 ID로 갈라가기는 `--fork-session`이다.
- CI용: `claude --bare -p 'Run all tests and report failures' --allowedTools 'Read,Bash' --max-turns 10`. `--bare`는 훅·플러그인·MCP 탐색·CLAUDE.md 로딩을 건너뛰어 빠르고 `ANTHROPIC_API_KEY`가 필요하다. 과부하 대비는 `--fallback-model haiku`.

## 주요 플래그

| 플래그 | 효과 |
|---|---|
| `-p, --print` / `-c, --continue` / `-r, --resume <id>` | 원샷 비대화형 / 최근 대화 계속 / 세션 재개 |
| `--model <alias>`, `--effort <level>`, `--max-turns <n>`, `--max-budget-usd <n>`, `--fallback-model <model>` | 모델 / 추론 깊이 / 턴 제한 / 지출 상한 / 과부하 대체 모델 |
| `--allowedTools <tools...>`, `--disallowedTools <tools...>`, `--tools <tools...>` | 도구 허용·차단·재정의 |
| `--permission-mode <mode>` | `default`, `acceptEdits`, `plan`, `auto`, `dontAsk`, `bypassPermissions` |
| `--output-format <fmt>`, `--input-format <fmt>`, `--json-schema <schema>`, `--verbose` | `text`·`json`·`stream-json` / 입력 형식 / 스키마 / 상세 출력 |
| `--append-system-prompt <text>`, `--system-prompt <text>`, `--settings <file-or-json>`, `--mcp-config <path>`, `--strict-mcp-config` | 시스템 프롬프트 추가·교체 / 설정·MCP 구성 |

## 설정과 확장

- 설정 우선순위(높음→낮음): CLI 플래그 → `.claude/settings.local.json` → `.claude/settings.json` → `~/.claude/settings.json`. 권한은 `permissions`의 `allow`, `ask`, `deny`로 정한다.
- 프로젝트 기억은 루트의 `CLAUDE.md`를 자동 로딩한다. 전역은 `~/.claude/CLAUDE.md`, 개인용은 `.claude/CLAUDE.local.md`다. 규칙이 많으면 `.claude/rules/*.md`와 `~/.claude/rules/*.md`로 나눈다. 대화형에서 `#` 접두사로 기억을 바로 추가하고,
- 슬래시 명령은 `.claude/commands/<name>.md` 또는 `~/.claude/commands/<name>.md`에 두며 `$ARGUMENTS`가 인자로 치환된다. 스킬은 `.claude/skills/`의 안내서로 자연어 작업에 자동 호출된다.
- 서브에이전트는 `.claude/agents/`, `~/.claude/agents/`, 또는 `--agents '<json>'`로 정의하고 `@security-reviewer review the auth module`처럼 부른다.
- 훅은 `.claude/settings.json`의 `hooks`에 둔다: `UserPromptSubmit`, `PreToolUse`(exit 2로 차단), `PostToolUse`, `Notification`, `Stop`, `SubagentStop`, `PreCompact`, `SessionStart`. 환경 변수는 `CLAUDE_PROJECT_DIR`, `CLAUDE_FILE_PATHS`, `CLAUDE_TOOL_INPUT`이다.
- MCP는 `claude mcp add`로 추가한다(범위: `-s user`, `-s local`, `-s project`). `--strict-mcp-config`는 `--mcp-config`의 서버만 쓴다.

## 주의사항

1. 대화형 모드는 tmux가 **필수**다. `pty=true`와 `workdir`만으로도 돌지만 `capture-pane`·`send-keys`가 있어야 조율할 수 있다.
2. `--max-budget-usd` 최소값은 약 $0.05이고, `--max-turns`는 프린트 전용이라 대화형에서 무시된다.
3. 세션 재개는 같은 디렉터리에서만 된다. `--json-schema`는 파일을 읽을 턴이 필요하므로 `--max-turns`를 넉넉히 준다.
4. tmux 세션은 남으므로 끝나면 `tmux kill-session -t <name>`으로 정리한다. 느린 세션은 죽이지 말고 `tmux capture-pane -t <session> -p -S -50`으로 확인한다.
5. `/commit` 같은 슬래시 명령은 대화형 전용이다. `--bare`는 OAuth를 건너뛰므로 `ANTHROPIC_API_KEY`나 설정의 `apiKeyHelper`가 필요하다.
6. 컨텍스트가 70%를 넘으면 품질이 떨어지므로 `/context`로 보고 `/compact`한다.

## 작업 규칙

1. 단일 작업은 프린트 모드(`-p`)를 우선한다.
2. 여러 턴은 tmux 대화형으로 조율하고, 항상 `workdir`를 정한다.
3. 프린트 모드에서는 `--max-turns`로 무한 루프와 비용 폭주를 막는다.
4. 완료 후 무엇을 했고 무엇이 바뀌었는지 사용자에게 요약한다.

원문이 길어 핵심 절차와 주요 플래그만 담았다.
