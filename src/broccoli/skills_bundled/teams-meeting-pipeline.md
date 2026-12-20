---
name: teams-meeting-pipeline
description: Microsoft Teams 회의 요약·대본·실행 항목 파이프라인을 운영하고, 저장 작업 재실행과 Graph 구독을 관리한다.
triggers: ["teams meeting pipeline", "Teams", "Microsoft Graph", "Meetings", "Productivity", "Operations", "회의 요약"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- Microsoft Graph 자격 증명(`MSGRAPH_TENANT_ID`, `MSGRAPH_CLIENT_ID`, `MSGRAPH_CLIENT_SECRET`)과 `broccoli` CLI — 없으면 이 파이프라인은 "(이 앱에서는 생략)"이고, 사용자에게 필요 사항을 알린다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# Teams 회의 파이프라인

Microsoft Teams 회의 요약, 대본, 녹음, 실행 항목, Graph 구독 또는 Teams 회의 파이프라인 운영에 관한 질문이면 이 스킬을 쓴다. 어떤 언어로 질문해도 되며 아래 트리거는 예시일 뿐 전부가 아니다.

운영자를 위한 모든 명령은 shell_exec 로 실행하는 `broccoli teams-pipeline` 하위 명령이다. 이 파이프라인용 별도 모델 도구는 없고 CLI 가 인터페이스다. 이 앱에 `broccoli` CLI 나 Graph 자격 증명이 없으면 이 스킬은 "(이 앱에서는 생략)"으로 표시하고, 사용 가능한 Teams 내보내기·대본 파일로 요약과 실행 항목 추출을 대신한다.

## 사용 시점

- Teams 회의 요약, 실행 항목 추출, 회의 노트 가져오기
- 파이프라인 상태 확인, 저장된 회의 작업 조회, 최근 회의 목록
- 실패했거나 새 요약이 필요한 저장 작업 재실행(replay)
- 환경·설정 변경 후 Microsoft Graph 설정 검증
- "회의 요약이 도착하지 않는다", "새 회의가 수집되지 않는다" 문제 해결
- Graph 웹훅 구독 생성·갱신·삭제·조회
- 구독 자동 갱신 설정(아래 함정 참고)

다국어 트리거 예(전부 아님): "summarize the Teams meeting", "pipeline status", "replay job X", "Teams meeting özetle", "action item çıkar", "toplantı notu", "pipeline durumu".

## 사전 준비

파이프라인을 쓰기 전에 `$BROCCOLI_DATA_DIR/.env` 에 다음 값이 설정됐는지 확인한다.

```bash
MSGRAPH_TENANT_ID=...
MSGRAPH_CLIENT_ID=...
MSGRAPH_CLIENT_SECRET=...
```

빠진 값이 있으면 Azure 앱 등록 안내 `/docs/guides/microsoft-graph-app-registration` 을 알려 준다. 파이프라인이 동작하려면 관리자 동의를 받은 Graph 애플리케이션 권한이 있는 Azure AD 앱 등록이 필요하다.

## 명령 참조

### 상태와 조회(여기서 시작)

```bash
broccoli teams-pipeline validate              # config snapshot — run first after any change
broccoli teams-pipeline token-health          # Graph token status
broccoli teams-pipeline token-health --force-refresh   # force a fresh token acquisition
broccoli teams-pipeline list                  # recent meeting jobs
broccoli teams-pipeline list --status failed  # only failed jobs
broccoli teams-pipeline show <job-id>         # full detail of one job
broccoli teams-pipeline subscriptions         # current Graph webhook subscriptions
```

### 재실행·디버깅

```bash
broccoli teams-pipeline run <job-id>          # replay a stored job (re-summarize, re-deliver)
broccoli teams-pipeline fetch --meeting-id <id>   # dry-run: resolve meeting + transcript without persisting
broccoli teams-pipeline fetch --join-web-url "<url>"   # dry-run by join URL
broccoli teams-pipeline fetch --join-web-url "<url>" --organizer-user-id <id>   # organizer-scoped lookup (required for /meet/ short URLs)
```

### 구독 관리

```bash
broccoli teams-pipeline subscribe \
  --resource communications/onlineMeetings/getAllTranscripts \
  --notification-url https://<your-public-host>/msgraph/webhook \
  --client-state "$MSGRAPH_WEBHOOK_CLIENT_STATE"

broccoli teams-pipeline renew-subscription <sub-id> --expiration <iso-8601>
broccoli teams-pipeline delete-subscription <sub-id>
broccoli teams-pipeline maintain-subscriptions            # renew near-expiry ones
broccoli teams-pipeline maintain-subscriptions --dry-run  # show what would be renewed
```

## 자주 하는 요청의 결정 트리

- "오늘 회의 요약이 왜 안 왔지?" → `list --status failed` 로 시작하고 해당 행에 `show <job-id>` 를 실행한다. 작업 자체가 없으면 `subscriptions` 를 확인한다. 웹훅이 만료됐을 수 있다(아래 함정).
- "설정이 동작해?" → `validate`, `token-health`, `subscriptions` 순서로 확인한다. 셋 다 통과하면 시험 회의를 요청하고 `list` 에 새 행이 뜨는지 본다.
- "X 회의 요약을 다시 돌려 줘" → `list` 로 작업 ID를 찾고 `run <job-id>` 로 재실행한다. 또 실패하면 `show <job-id>` 로 오류를 보고 `fetch --meeting-id` 로 산출물 조회를 드라이런한다.
- "X 회의를 파이프라인에 추가해 줘" → 보통 직접 추가하지 않는다. 파이프라인은 회의별이 아니라 구독으로 돈다. 과거 특정 회의 요약이 필요하면 `fetch` 로 대본을 가져오고 작업을 만든 뒤 `run` 한다.

## 치명적 함정: Graph 구독은 72시간 후 만료

Microsoft Graph 웹훅 구독은 최대 72시간이며 **자동 갱신되지 않는다**. `maintain-subscriptions` 를 예약하지 않으면 수동 구독을 만든 지 3일 뒤부터 회의 알림이 조용히 끊긴다.

"어제는 파이프라인이 동작했는데 오늘은 아무것도 안 온다" 는 신고가 들어오면:
1. `broccoli teams-pipeline subscriptions` 를 실행한다. 비었거나 모든 항목의 `expirationDateTime` 이 과거면 그것이 원인이다.
2. 위의 `subscribe` 로 다시 만든다.
3. **즉시 자동 갱신을 설정한다.** `broccoli cron add`, systemd 타이머, 일반 crontab 중 하나를 쓴다. 운영 런북 `/docs/guides/operate-teams-meeting-pipeline#automating-subscription-renewal-required-for-production` 에 세 방법이 있다. 12시간 간격이 안전하다(72시간 한도에 6배 여유). 이 앱에 `broccoli cron add` 가 없으면 "(이 앱에서는 생략)"으로 하고 사용자에게 외부 스케줄러 설정을 안내한다.

## 기타 함정

- **대본이 아직 없을 수 있다.** 회의 종료 후 Teams 가 대본 산출물을 만드는 데 시간이 걸린다. 막 끝난 회의에 `fetch --meeting-id` 를 실행하면 비어 있을 수 있다. 2-5분 기다려 재시도하거나 Graph 웹훅이 자연스럽게 수집하게 둔다.
- **전달 방식 불일치.** 요약은 생산되는데(`list` 성공 표시) Teams 에 도착하지 않으면 `platforms.teams.extra.delivery_mode` 와 대응 대상 설정(`incoming_webhook_url` 또는 `chat_id` 또는 `team_id`+`channel_id`)을 확인한다. 기록기는 config.yaml 이나 `TEAMS_*` 환경변수에서 이를 읽는다.
- **Graph 앱 권한.** 토큰은 정상 발급되고 `token-health` 도 통과하는데 Graph API 호출이 401/403 을 반환하면 권한은 추가됐지만 관리자 동의가 다시 부여되지 않은 것이다. Azure 포털의 앱 등록에서 "Grant admin consent" 를 다시 누르게 한다.

## 관련 문서

더 깊은 내용이 필요하면 사용자에게 다음 문서를 안내한다.
- Azure 앱 등록 절차: `/docs/guides/microsoft-graph-app-registration`
- 전체 파이프라인 설정: `/docs/user-guide/messaging/teams-meetings`
- 운영 런북(갱신 자동화, 문제 해결, 출시 점검): `/docs/guides/operate-teams-meeting-pipeline`
- 웹훅 수신기 설정: `/docs/user-guide/messaging/msgraph-webhook`
