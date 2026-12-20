# HANDOFF — hermes-agent 기능 감사 결과 → 브로콜리 이식 (M3)

- 작성: 2026-12-16, `godot-dev-v1` 프로필 세션(분석 전용)
- 받는 곳: 브로콜리(`hermes-kr`) 개발 세션
- 상태: **분석만 완료. 코드 변경 0줄.** 문서 3개 추가(커밋 안 함)

## 한 줄 요약

`NousResearch/hermes-agent` (`8742d763`, 2026-12-15) 의 `DEFAULT_CONFIG` 102섹션·**1,014키**를 전부 펼쳐 브로콜리 이식 후보를 S/A/B 등급으로 정리했다.

## 먼저 읽을 것

| 순서 | 파일 | 내용 |
|---|---|---|
| 1 | `docs/hermes-agent-feature-audit.md` | **본 보고서**. 판정 집계 · S급 8항목 · A급 10 · B급 8 · 제외 이유 · 추천 마일스톤 M3-1~6 · 102섹션 판정표 |
| 2 | `docs/hermes-agent-settings-full.md` | 1,014키 전체 카탈로그(키·기본값·판정·메모). 필요할 때만 |
| 3 | `docs/hermes-agent-settings-full.tsv` | 위와 같은 내용, 스프레드시트 필터용 |

## 결론 요약

- 판정 집계: **이식 88 / 변형 325 / 있음 29 / 제외 572** (키 기준)
- S급(거의 그대로, 반나절~1일):
  1. `tool_loop_guardrails.*` — 같은 호출 반복 감지·경고·중단 (브로콜리는 문장만 있고 강제 없음)
  2. 프롬프트 실행 규율 4종 — `task_completion_guidance`, `tool_use_enforcement`, `execution_guidance`, `verify_on_stop`(+`max_verify_nudges`)
  3. `memory.nudge_interval 10` + `memory_char_limit 2200`
  4. `security.website_blocklist`, `protected_instruction_files`, `redact_phone_numbers`
  5. `approvals.deny`, `command_allowlist`(영구 허용), `agent.clarify_timeout 90`
  6. `sessions` 자동 정리(90일)·`web` 캐시(20분)·`compression` 보호 구간
  7. `display` 웹 UI 표시 8종(비용·시각·턴 요약·친근한 도구 라벨 …)·`paste_collapse_*`
  8. `tool_output.*`, `logging.*` 로테이션
- A급: `curator`(스킬 정리, PROGRESS "남은 일"의 그 항목), `streaming`(남은 항목), 작업별 보조 모델(`auxiliary.*`), `fallback_providers` 목록, `tool_search`, 쉘 훅, 실행 안전 4종, 프로젝트 지침 파일(`AGENTS.md` 류), 로그·진단·시간대, `skills.external_dirs`
- B급(별도 마일스톤): cron 예약 작업 ★, 음성 TTS(edge 무료)/STT, 이미지 입력, 자율 목표 모드, 로컬 LLM 자동 감지, 코드 커널, 업데이트 확인, 타이핑 지연
- 제외: 게이트웨이·메신저 6종, `delegation`/`moa`/`kanban`, Electron `desktop`, CLI/TUI `display`, `browser`/`computer_use`/`lsp`/`worktrees`, 1Password·Bitwarden, 텔레메트리, `wake_word`/`voice` 실시간, `plugins` (이유는 보고서 §5)

## 추천 순서 (보고서 §6)

| 단계 | 내용 | 예상 |
|---|---|---|
| M3-1 | 루프 안전·프롬프트 (S1·S2·A7·clarify_timeout) | 1.5일 |
| M3-2 | 설정·보안 세분화 (S4·S5·S3·S6·tool_output·logging) | 1.5일 |
| M3-3 | 스킬 큐레이터 + 스트리밍 (A1·A2) | 1.5일 |
| M3-4 | 모델·도구 확장 (A3·A4·A5·A8·A9·A10) | 1.5일 |
| M3-5 | 예약 작업 cron (B1) — 별도 설계 | 2~3일 |
| M3-6 | (선택) 음성·이미지 입력·로컬 LLM 감지·업데이트 확인 | 각 0.5~2일 |

**지금 상태: 사용자 승인 대기.** 아직 M3-1 착수 전.

## 주의·전제

- 이 분석은 `godot-dev-v1` 프로필 세션에서 했다. 브로콜리 개발 세션과 프로필이 다르면 **세션 기억·대화는 공유되지 않는다.** 공유되는 건 `hermes-kr/docs/` 의 파일뿐이다.
- 문서 3개는 **untracked**(커밋 안 함). `git status` 에 보이는 `src/hermes_kr/web/*` 수정은 이 작업과 무관한 기존 변경분.
- 소스 클론: `git clone --depth 1 https://github.com/nousresearch/hermes-agent.git` → 커밋 `8742d763`. 기본값은 `hermes_cli/config_defaults.py` 의 `DEFAULT_CONFIG`, 동작 설명은 `cli-config.yaml.example` + 각 구현 파일(`agent/tool_guardrails.py`, `agent/curator.py`, `agent/prompt_builder.py`, `tools/website_policy.py`, `tools/builtin/files/guards.py`, `agent/shell_hooks.py`, `tools/web_result_cache.py` 등)에서 확인.
- '이식' 판정은 "거의 그대로 쓸 수 있다"는 뜻이고 **구현·테스트는 아직 없다.**
- 사용자 선호: 큰 작업은 **파트별 우선순위 제시 → 승인 → 순서대로**. 문서·테스트·예시에 개인 폴더 경로(`C:\Users\<이름>`) 쓰지 않기.
- 구현 규칙(기존 프로젝트 관례): `uv run pytest -p no:warnings`(현재 186 passed), 가짜 공급자로 네트워크 없이 테스트, 화면은 브라우저 실측, `USER_SETTING_KEYS` 에 새 설정 키 추가.

## 대상 세션에서 보낼 첫 메시지 (복사용)

> `docs/HANDOFF-hermes-audit.md` 읽고 브로콜리 이식 이어서 진행해줘.
> 먼저 `docs/hermes-agent-feature-audit.md` 요약을 확인하고, 현재 `git status` 와 `PROGRESS.md` 상태를 점검한 뒤
> **M3-1(루프 안전·프롬프트: tool_loop_guardrails, 프롬프트 규율 4종+verify_on_stop, 실행 안전 4종, clarify_timeout)** 을
> 계획으로 정리해서 내 승인을 받고 시작해.
