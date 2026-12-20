---
name: himalaya
description: Himalaya CLI 로 터미널에서 IMAP·SMTP 메일을 읽고 보낸다.
triggers: ["himalaya", "Email", "IMAP", "SMTP", "CLI", "Communication", "이메일", "메일"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- `himalaya` CLI 와 IMAP/SMTP 자격 증명이 필요하다(`himalaya --version` 으로 확인). 설정 파일은 `~/.config/himalaya/config.toml`.
- 참고 문서 `skills/himalaya/references/configuration.md`(설정·인증), `skills/himalaya/references/message-composition.md`(MML 문법)가 동봉되어 있다.
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Himalaya 이메일 CLI

Himalaya 는 IMAP, SMTP, Notmuch, Sendmail 백엔드로 터미널에서 메일을 관리하는 CLI 클라이언트다.

이 스킬은 브로콜리 Email 게이트웨이 어댑터와 별개다. 게이트웨이는 사람이 에이전트에게 메일을 보내는 용도이고, 이 스킬은 에이전트가 터미널 도구로 사서함을 조작하는 용도이며 외부 `himalaya` CLI 가 필요하다.

## 참고 문서

- `skills/himalaya/references/configuration.md` — 설정 파일과 IMAP/SMTP 인증
- `skills/himalaya/references/message-composition.md` — 메일 작성용 MML 문법

## 준비 사항

1. Himalaya CLI 설치(`himalaya --version` 으로 확인)
2. `~/.config/himalaya/config.toml` 설정 파일
3. IMAP/SMTP 자격 증명(비밀번호는 안전하게 보관)

### 설치

```bash
# Pre-built binary (Linux/macOS — recommended)
curl -sSL https://raw.githubusercontent.com/pimalaya/himalaya/master/install.sh | PREFIX=~/.local sh

# macOS via Homebrew
brew install himalaya

# Or via cargo (any platform with Rust)
cargo install himalaya --locked
```

## 설정

대화형 마법사로 계정을 설정할 수 있지만, 마법사는 대화형 입력이 필요하므로 이 앱에서는 생략한다. 원문은 `terminal(command="himalaya account configure", pty=true)` 처럼 PTY 모드를 쓴다. 대신 `~/.config/himalaya/config.toml` 을 직접 만든다.

```toml
[accounts.personal]
email = "you@example.com"
display-name = "Your Name"
default = true

backend.type = "imap"
backend.host = "imap.example.com"
backend.port = 993
backend.encryption.type = "tls"
backend.login = "you@example.com"
backend.auth.type = "password"
backend.auth.cmd = "pass show email/imap"  # or use keyring

message.send.backend.type = "smtp"
message.send.backend.host = "smtp.example.com"
message.send.backend.port = 587
message.send.backend.encryption.type = "start-tls"
message.send.backend.login = "you@example.com"
message.send.backend.auth.type = "password"
message.send.backend.auth.cmd = "pass show email/smtp"

# Folder aliases (himalaya v1.2.0+ syntax). Required whenever the
# server's folder names don't match himalaya's canonical names
# (inbox/sent/drafts/trash). Gmail is the common case — see
# `references/configuration.md` for the `[Gmail]/Sent Mail` mapping.
folder.aliases.inbox = "INBOX"
folder.aliases.sent = "Sent"
folder.aliases.drafts = "Drafts"
folder.aliases.trash = "Trash"
```

> **별칭 문법 주의.** v1.2.0 이전 문서의 `[accounts.NAME.folder.alias]`(단수)는 v1.2.0 이 조용히 무시한다. TOML 파싱은 되지만 별칭 해석기가 읽지 않아 모든 조회가 표준 이름으로 넘어간다. Gmail 에서는 SMTP 전송이 성공한 뒤 Sent 저장이 실패하고 `himalaya message send` 가 0이 아닌 코드로 끝난다. 이 종료 코드를 보고 재시도하는 호출자는 메일을 중복 발송하게 된다. 항상 `folder.aliases.X`(복수, 점 표기, `[accounts.NAME]` 바로 아래)를 쓴다.

## 이 앱에서의 사용

- 읽기, 목록, 검색, 이동, 삭제는 모두 `shell_exec` 로 직접 된다.
- 작성·답장·전달은 파이프 입력(`cat << EOF | himalaya template send`)이 안정적이다. 대화형 `$EDITOR` 모드는 이 앱에서 생략한다.
- 구조화 출력은 `--output json` 을 쓴다.
- `himalaya account configure` 마법사는 대화형 입력이 필요하다 — PTY 가 없으면 설정 파일을 직접 만든다.

## 주요 작업

### 폴더 목록

```bash
himalaya folder list
```

### 메일 목록

INBOX(기본):

```bash
himalaya envelope list
```

특정 폴더:

```bash
himalaya envelope list --folder "Sent"
```

페이지:

```bash
himalaya envelope list --page 1 --page-size 20
```

### 메일 검색

```bash
himalaya envelope list from john@example.com subject meeting
```

### 메일 읽기

ID 로 읽기(본문 텍스트 표시):

```bash
himalaya message read 42
```

원본 MIME 내보내기:

```bash
himalaya message export 42 --full
```

### 답장

비대화형으로 하려면 원문을 읽고 답장을 만들어 파이프한다.

```bash
# Get the reply template, edit it, and send
himalaya template reply 42 | sed 's/^$/\nYour reply text here\n/' | himalaya template send
```

직접 만들 수도 있다.

```bash
cat << 'EOF' | himalaya template send
From: you@example.com
To: sender@example.com
Subject: Re: Original Subject
In-Reply-To: <original-message-id>

Your reply here.
EOF
```

전체 답장(대화형 — `$EDITOR` 필요, 위 템플릿 방식을 쓴다):

```bash
himalaya message reply 42 --all
```

### 전달

```bash
# Get forward template and pipe with modifications
himalaya template forward 42 | sed 's/^To:.*/To: newrecipient@example.com/' | himalaya template send
```

### 새 메일 쓰기

비대화형(이 앱에서는 이 방식) — 메시지를 stdin 으로 파이프한다.

```bash
cat << 'EOF' | himalaya template send
From: you@example.com
To: recipient@example.com
Subject: Test Message

Hello from Himalaya!
EOF
```

헤더 플래그 사용:

```bash
himalaya message write -H "To:recipient@example.com" -H "Subject:Test" "Message body here"
```

`himalaya message write` 는 파이프 입력이 없으면 `$EDITOR` 를 연다. PTY 모드가 있으면 백그라운드로 쓸 수 있지만 파이프가 더 간단하고 안정적이다.

### 이동·복사

이동(대상 폴더가 먼저, 메시지 ID 가 뒤):

```bash
himalaya message move "Archive" 42
```

복사(대상 폴더가 먼저, 메시지 ID 가 뒤):

```bash
himalaya message copy "Important" 42
```

### 삭제

```bash
himalaya message delete 42
```

### 플래그

```bash
himalaya flag add 42 --flag seen
himalaya flag remove 42 --flag seen
```

## 여러 계정

```bash
himalaya account list
himalaya --account work envelope list
```

## 첨부 파일

```bash
himalaya attachment download 42
himalaya attachment download 42 --downloads-dir ~/Downloads
```

## 출력 형식

대부분의 명령이 `--output` 을 지원한다.

```bash
himalaya envelope list --output json
himalaya envelope list --output plain
```

## 디버깅

```bash
RUST_LOG=debug himalaya envelope list
RUST_LOG=trace RUST_BACKTRACE=1 himalaya envelope list
```

## 팁

- 세부 사용법은 `himalaya --help`, `himalaya <command> --help`.
- 메시지 ID 는 현재 폴더 기준이므로 폴더를 바꾸면 다시 목록을 가져온다.
- 첨부가 있는 서식 있는 메일은 MML 문법을 쓴다(`skills/himalaya/references/message-composition.md`).
- 비밀번호는 `pass`, 시스템 키링, 비밀번호를 출력하는 명령으로 안전하게 보관한다.
