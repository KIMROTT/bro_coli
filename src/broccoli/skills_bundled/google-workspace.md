---
name: google-workspace
description: Gmail·Calendar·Drive·Docs·Sheets 를 gws CLI 또는 파이썬으로 다룬다.
triggers: ["google workspace", "Google", "Gmail", "Calendar", "Drive", "Sheets", "Docs", "구글워크스페이스"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- `gws` CLI 또는 Google API 파이썬 패키지(`google-api-python-client`, `google-auth`)와 OAuth 자격 증명이 필요하다. 원문 스크립트는 동봉되지 않았으므로 `gws` 나 패키지가 있으면 직접 호출하고, 없으면 `fetch_url` 로 공개 정보 일부만 확인한다.
- 참고 문서 `skills/google-workspace/references/gmail-search-syntax.md`, `skills/google-workspace/references/daily-brief.md` 는 동봉되어 있다.
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Google Workspace

Gmail, Calendar, Drive, Contacts, Sheets, Docs 를 OAuth 와 얇은 CLI 래퍼로 다룬다. `gws` 가 있으면 실행 백엔드로 쓰고 없으면 파이썬 클라이언트를 쓴다. 원문의 `setup.py`·`google_api.py` 는 동봉되지 않았으므로 아래 `$GSETUP`·`$GAPI` 명령은 `gws` 나 파이썬 클라이언트로 같은 인자를 옮겨 실행한다.

## 참고 문서

- `skills/google-workspace/references/gmail-search-syntax.md` — Gmail 검색 연산자(`is:unread`, `from:`, `newer_than:` 등)
- `skills/google-workspace/references/daily-brief.md` — 아침 브리핑: 일정·충돌·회의 준비·급한 메일. 해당 요청에 불러온다.

## 첫 설정

대화형 질문 없이 단계별로 진행한다. OAuth 도구는 `gws` 나 파이썬 패키지로 준비한다.

### 0단계: 이미 설정됐는지 확인

`$GSETUP --check` 에서 `AUTHENTICATED` 가 출력되면 설정이 끝난 것이므로 사용으로 넘어간다.

### 1단계: 사용자 요구 파악

OAuth 설정 전에 두 가지를 묻는다.

1. 필요한 Google 서비스는 무엇인가.
   - 메일만 → 이 스킬 대신 `himalaya` 스킬이 낫다(Gmail 앱 비밀번호, 2분, Google Cloud 프로젝트 불필요).
   - 메일+Calendar → `--services email,calendar`
   - Calendar/Drive/Sheets/Docs 만 → `--services calendar,drive,sheets,docs`
   - 전체 Workspace → 기본값 `all`
2. 계정이 고급 보호(Advanced Protection, 하드웨어 보안 키)를 쓰는가. 잘 모르면 대개 아니다. 쓴다면 Workspace 관리자가 4단계 전에 OAuth 클라이언트 ID 를 허용 목록에 추가해야 한다고 알린다.

### 2단계: OAuth 자격 증명 만들기(1회, 약 5분)

사용자에게 다음을 안내한다.

1. 프로젝트를 만들거나 고른다: https://console.cloud.google.com/projectselector2/home/dashboard
2. https://console.cloud.google.com/apis/library 에서 Gmail API, Google Calendar API, Google Drive API, Google Sheets API, Google Docs API, People API 를 켠다.
3. https://console.cloud.google.com/apis/credentials 에서 사용자 인증 정보 만들기 → OAuth 2.0 클라이언트 ID 를 만든다. 애플리케이션 유형은 "Desktop app" 으로 둔다.
4. 앱이 테스트 중이면 https://console.cloud.google.com/auth/audience 에서 테스트 사용자로 Google 계정을 추가한다.
5. JSON 을 내려받아 경로를 알려 달라고 한다. CLI 에서 `/` 로 시작하는 경로만 단독으로 보내면 슬래시 명령으로 오인될 수 있으니 `The JSON file path is: ~/Downloads/client_secret_....json` 처럼 문장으로 보내게 한다.

경로를 받으면 `$GSETUP --client-secret /path/to/client_secret.json` 을 실행한다. 파일 대신 클라이언트 ID·시크릿 값을 받으면 Desktop OAuth JSON 을 직접 만들어 명시적 경로(예: `~/Downloads/broccoli-google-client-secret.json`)에 저장하고 그 파일로 실행한다.

### 3단계: 인증 URL 받기

1단계에서 고른 서비스 집합으로 실행한다.

```bash
$GSETUP --auth-url --services email,calendar --format json
$GSETUP --auth-url --services calendar,drive,sheets,docs --format json
$GSETUP --auth-url --services all --format json
```

JSON 의 `auth_url` 필드를 한 줄로 그대로 보낸다. 승인 후 브라우저가 `http://localhost:1` 에서 실패하는 것은 정상이며, 주소창의 전체 리디렉션 URL 을 복사해 오게 한다. `Error 403: access_denied` 면 https://console.cloud.google.com/auth/audience 에서 테스트 사용자로 추가하도록 안내한다.

### 4단계: 코드 교환

`http://localhost:1/?code=4/0A...&scope=...` 같은 URL 이나 코드 문자열만 붙여 와도 된다.

```bash
$GSETUP --auth-code "THE_URL_OR_CODE_THE_USER_PASTED" --format json
```

코드가 만료됐거나 이미 쓰였으면 새 `fresh_auth_url` 을 돌려준다. 새 URL 을 바로 보내고 가장 최근 리디렉션으로만 다시 시도하게 한다.

### 5단계: 확인

```bash
$GSETUP --check
```

`AUTHENTICATED` 가 나오면 끝이다. 토큰은 자동 갱신된다.

### 참고

토큰은 `데이터 폴더/google_token.json` 에 저장되고 자동 갱신된다. `gws` 도 같은 토큰 파일을 쓰므로 별도 `gws auth login` 은 필요 없다. 취소는 `$GSETUP --revoke`.

## 사용

아래 `$GAPI` 는 원문 래퍼 기준이다 — 이 앱에서는 `gws` 나 파이썬 클라이언트로 같은 기능을 호출한다.

### Gmail

```bash
$GAPI gmail search "is:unread" --max 10
$GAPI gmail get MESSAGE_ID
$GAPI gmail send --to user@example.com --subject "Hello" --body "Message text"
$GAPI gmail reply MESSAGE_ID --body "Thanks, that works for me."
$GAPI gmail labels
$GAPI gmail modify MESSAGE_ID --remove-labels UNREAD
```

### Calendar

```bash
$GAPI calendar list --start 2026-03-01T00:00:00Z --end 2026-03-07T23:59:59Z
$GAPI calendar create --summary "Team Standup" --start 2026-03-01T10:00:00-06:00 --end 2026-03-01T10:30:00-06:00
$GAPI calendar delete EVENT_ID
```

### Drive

```bash
$GAPI drive search "quarterly report" --max 10
$GAPI drive upload /path/to/report.pdf
$GAPI drive download FILE_ID --output ~/doc.pdf
$GAPI drive share FILE_ID --email alice@example.com --role reader
$GAPI drive delete FILE_ID
```

### Contacts / Sheets / Docs

```bash
$GAPI contacts list --max 20
$GAPI sheets create --title "Q4 Budget"
$GAPI sheets get SHEET_ID "Sheet1!A1:D10"
$GAPI sheets update SHEET_ID "Sheet1!A1:B2" --values '[["Name","Score"],["Alice","95"]]'
$GAPI docs get DOC_ID
$GAPI docs create --title "Meeting Notes" --body "First paragraph..."
$GAPI docs append DOC_ID --text "Additional content to append"
```

## 출력 형식

모든 명령은 JSON 을 돌려준다. `jq` 로 파싱하거나 직접 읽는다. 주요 필드:

- Gmail: search `[{id, threadId, from, to, subject, date, snippet, labels}]`, get `{id, threadId, from, to, subject, date, labels, body}`, send·reply `{status: "sent", id, threadId}`
- Calendar: list `[{id, summary, start, end, location, description, htmlLink}]`, create `{status: "created", id, summary, htmlLink}`
- Drive: search `[{id, name, mimeType, modifiedTime, webViewLink}]`, get `{id, name, mimeType, modifiedTime, size, webViewLink, parents, owners}`, upload `{status: "uploaded", id, name, mimeType, webViewLink}`, download `{status: "downloaded", id, name, path, mimeType}`, create-folder `{status: "created", id, name, webViewLink}`, share `{status: "shared", permissionId, fileId, role, type}`, delete `{status: "trashed" | "deleted", fileId, permanent}`
- Contacts: list `[{name, emails: [...], phones: [...]}]`
- Sheets: get `[[cell, cell, ...], ...]`, create `{status: "created", spreadsheetId, title, spreadsheetUrl}`
- Docs: create `{status: "created", documentId, title, url}`, append `{status: "appended", documentId, inserted_at, characters}`

## 규칙

1. **확인 없이 메일 발송, 일정 생성·삭제, Drive 삭제·공유, Docs/Sheets 수정을 하지 않는다.** 수신자, 파일 ID, 내용, 공유 권한을 보여 주고 승인을 받는다. `drive delete` 는 `--permanent` 보다 기본 휴지통을 쓴다.
2. **처음 쓰기 전에 인증을 확인한다** — `setup.py --check`. 실패하면 설정을 안내한다.
3. **복잡한 검색에는 Gmail 검색 문법 문서를 쓴다** — `skills/google-workspace/references/gmail-search-syntax.md` 를 `fs_read` 로 읽는다.
4. **캘린더 시각에는 시간대가 필요하다** — ISO 8601 오프셋(`2026-03-01T10:00:00-06:00`)이나 UTC(`Z`)를 쓴다.
5. **호출 제한을 지킨다** — 연속 호출을 피하고 가능하면 읽기를 묶는다.

## 문제 해결

| 문제 | 해결 |
|---------|-----|
| `NOT_AUTHENTICATED` | 위 설정 2~5단계를 다시 한다 |
| `REFRESH_FAILED` | 토큰 취소·만료 — 3~5단계를 다시 한다 |
| `HttpError 403: Insufficient Permission` | API 범위 부족 — `$GSETUP --revoke` 후 3~5단계를 다시 한다 |
| `AUTHENTICATED (partial)` 또는 "Token missing scopes" | 쓰기 권한(Drive 쓰기·삭제, Docs 생성·편집)은 재인증 필요 — `$GSETUP --revoke` 후 3~5단계를 다시 한다 |
| `HttpError 403: Access Not Configured` | API 가 꺼져 있음 — Google Cloud Console 에서 켠다 |
| `ModuleNotFoundError` | `$GSETUP --install-deps` 실행 |
| Advanced Protection 이 인증을 막음 | Workspace 관리자가 OAuth 클라이언트 ID 를 허용해야 한다 |

원문이 길어 핵심 절차만 담았다.
