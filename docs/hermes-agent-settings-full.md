# hermes-agent 설정 전체 카탈로그 (자동 생성)

> 출처: NousResearch/hermes-agent `8742d763`(2026-12-15) `hermes_cli/config_defaults.py` DEFAULT_CONFIG
> 기준: 브로콜리(hermes-kr) v0.1.0, 스키마 v6

판정: **이식** = 거의 그대로 넣을 만함 · **변형** = 아이디어 차용/재설계 · **있음** = 브로콜리에 이미 있음 · **제외** = 범위 밖

| 판정 | 키 수 |
|---|---:|
| 이식 | 88 |
| 변형 | 325 |
| 있음 | 29 |
| 제외 | 572 |
| 합계 | 1014 |

## 이식 — 그대로 넣을 만한 키

### agent

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `agent.budget_warning_ratio` | `null` | 이식 | 턴 상한 임박 경고(model-visible) — run.max_steps 와 연동 |
| `agent.run_budget_seconds` | `null` | 이식 | 한 실행 최대 시간(초) 상한 |
| `agent.api_max_retries` | `3` | 이식 | 공급자 호출 재시도 횟수 |
| `agent.empty_response_guard.enabled` | `true` | 이식 | 빈 응답 반복 감지 |
| `agent.empty_response_guard.cost_threshold_usd` | `0.25` | 이식 | 빈 응답 가드 비용 임계 |
| `agent.tool_use_enforcement` | `"auto"` | 이식 | ★ '말만 하지 말고 도구로 실행' 프롬프트 지침 — 모델명 게이트 auto |
| `agent.execution_guidance` | `"auto"` | 이식 | ★ 실행 규율 프롬프트(계산·검증·수치 확인) — auto/true/false/모델 목록 |
| `agent.stall_guards` | `true` | 이식 | 동일 호출 반복 시 정지 가드 |
| `agent.task_completion_guidance` | `true` | 이식 | ★ '끝까지 해내기' 지침(모든 모델) |
| `agent.environment_hint` | `""` | 이식 | 사용자 지정 환경 힌트 문장 |
| `agent.coding_instructions` | `""` | 이식 | 코딩 지침 문장 |
| `agent.verify_guidance` | `true` | 이식 | 작업 후 검증 안내 |
| `agent.max_verify_nudges` | `3` | 이식 | 검증 재촉 최대 횟수 |
| `agent.verify_on_stop` | `false` | 이식 | ★ 코드 수정 후 검증 없이 끝내려 하면 한 번 더 검증하게 |
| `agent.clarify_timeout` | `90` | 이식 | ask_user(질문 카드) 무응답 만료 — 현재 무기한 |

### web

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `web.extract_char_limit` | `15000` | 이식 | 본문 최대 15,000자 |
| `web.cache_enabled` | `true` | 이식 | ★ web_search/fetch_url 결과 캐시(TTL) |
| `web.cache_ttl_minutes` | `20` | 이식 | 20분 |
| `web.cache_exempt_hosts` | `[]` | 이식 | 캐시 제외 호스트 |

### checkpoints

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `checkpoints.max_total_size_mb` | `500` | 이식 | 체크포인트 폴더 500MB 상한 + 오래된 것 정리 |
| `checkpoints.auto_prune` | `true` | 이식 | 자동 정리 |
| `checkpoints.retention_days` | `7` | 이식 | 7일 보관 |

### mcp_discovery_timeout

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `mcp_discovery_timeout` | `1.5` | 이식 | tools/list 타임아웃 |

### tool_output

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `tool_output.max_bytes` | `50000` | 이식 | 도구 결과 50KB 상한 |
| `tool_output.max_lines` | `2000` | 이식 | 2,000줄 상한 |
| `tool_output.max_line_length` | `2000` | 이식 | 줄 길이 2,000자 상한 |

### tool_loop_guardrails

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `tool_loop_guardrails.warnings_enabled` | `true` | 이식 | ★ 반복 실패 경고 문구 주입 |
| `tool_loop_guardrails.hard_stop_enabled` | `false` | 이식 | ★ 하드스톱(기본 꺼짐) |
| `tool_loop_guardrails.warn_after.exact_failure` | `2` | 이식 | 같은 호출 2회 실패 → 경고 |
| `tool_loop_guardrails.warn_after.same_tool_failure` | `3` | 이식 | 같은 도구 3회 실패 → 경고 |
| `tool_loop_guardrails.warn_after.idempotent_no_progress` | `2` | 이식 | 읽기 도구 같은 결과 2회 → 경고 |
| `tool_loop_guardrails.hard_stop_after.exact_failure` | `5` | 이식 | 5회 |
| `tool_loop_guardrails.hard_stop_after.same_tool_failure` | `8` | 이식 | 8회 |
| `tool_loop_guardrails.hard_stop_after.idempotent_no_progress` | `5` | 이식 | 5회 |
| `tool_loop_guardrails.loop_caps.max_web_searches` | `50` | 이식 | 한 실행 웹 검색 상한 |

### compression

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `compression.min_tail_user_messages` | `1` | 이식 | 최소 사용자 메시지 보존 |
| `compression.max_attempts` | `3` | 이식 | 요약 실패 재시도 |
| `compression.protect_first_n` | `3` | 이식 | 첫 N개(요청·첫 답) 보호 |
| `compression.abort_on_summary_failure` | `false` | 이식 | 요약 실패 시 압축 중단 |

### auxiliary

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `auxiliary.transient_retries` | `2` | 이식 | 보조 모델 일시 오류 재시도 2회 |
| `auxiliary.curator.provider` | `"auto"` | 이식 | 큐레이터 정리 호출도 보조 모델 |
| `auxiliary.curator.model` | `""` | 이식 | 큐레이터 정리 호출도 보조 모델 |

### display

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `display.bell_on_complete` | `false` | 이식 | 완료 알림음(선택) |
| `display.streaming` | `false` | 이식 | → streaming 섹션과 함께 |
| `display.timestamps` | `false` | 이식 | 말풍선 시각 표시 |
| `display.timestamp_format` | `"%H:%M"` | 이식 | 시각 형식(%H:%M) |
| `display.show_cost` | `false` | 이식 | 답변별 토큰·비용 표시(usage 테이블 있음) |
| `display.tool_preview_length` | `0` | 이식 | 도구 인자 미리보기 길이(0=기본) |
| `display.friendly_tool_labels` | `true` | 이식 | 도구 이름을 친근한 한국어 라벨로 |
| `display.turn_summary` | `true` | 이식 | 한 턴 요약 한 줄(시간·파일 수·도구 수) |
| `display.tool_progress_grouping` | `"accumulate"` | 이식 | 단계 칩 묶기(accumulate) |

### memory

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `memory.memory_char_limit` | `2200` | 이식 | 기억 글자 상한(2200) — 현재 1500 자동 패치 스킵 |
| `memory.nudge_interval` | `10` | 이식 | ★ N턴마다 '기억할 것 없나' 재촉 — reflection 은 완료 후에만 |

### skills

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `skills.index_desc_limit` | `60` | 이식 | 인덱스 설명 길이 제한(60자) |

### curator

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `curator.enabled` | `true` | 이식 | ★ 스킬 큐레이터(백로그 항목) |
| `curator.interval_hours` | `168` | 이식 | 7일마다 |
| `curator.min_idle_hours` | `2` | 이식 | 2시간 이상 유휴 시 |
| `curator.stale_after_days` | `14` | 이식 | 14일 안 쓴 스킬 → stale |
| `curator.archive_after_days` | `30` | 이식 | 30일 → archive(.trash 이동) |
| `curator.archive_ttl_days` | `0` | 이식 | 0=영구(복구 가능) |
| `curator.backup.enabled` | `true` | 이식 | 정리 전 백업 |
| `curator.backup.keep` | `2` | 이식 | 백업 2개 보관 |

### timezone

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `timezone` | `""` | 이식 | 사용자 시간대(IANA) |

### approvals

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `approvals.deny` | `[]` | 이식 | 금지 규칙 목록(패턴) |

### command_allowlist

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `command_allowlist` | `[]` | 이식 | ★ 영구 허용 명령 패턴('항상 허용' 승인으로 저장) — 브로콜리는 '이번 대화'만 있어 영구 목록 없음 |

### security

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `security.redact_phone_numbers` | `true` | 이식 | 전화번호 마스킹 — redact.py 에 추가 |
| `security.protected_instruction_files` | `true` | 이식 | ★ SOUL.md·MEMORY.md·지침 파일 쓰기 보호(항상 승인) |
| `security.protected_instruction_extra_patterns` | `[]` | 이식 | 보호 패턴 추가 |
| `security.website_blocklist.enabled` | `false` | 이식 | ★ 웹사이트 차단 목록 |
| `security.website_blocklist.domains` | `[]` | 이식 | 차단 도메인(fnmatch) |

### logging

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `logging.level` | `"INFO"` | 이식 | 로그 레벨 |
| `logging.max_size_mb` | `5` | 이식 | 로그 파일 5MB 로테이션 |
| `logging.backup_count` | `3` | 이식 | 로그 백업 3개 |

### streaming

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `streaming.enabled` | `false` | 이식 | ★ 최종 답변 토큰 스트리밍(남은 항목) |
| `streaming.edit_interval` | `0.8` | 이식 | UI 갱신 간격(초) |
| `streaming.buffer_threshold` | `24` | 이식 | 버퍼 최소 글자 수 |
| `streaming.cursor` | `" ▉"` | 이식 | 커서 '▉' |

### sessions

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `sessions.auto_prune` | `false` | 이식 | 오래된 대화 자동 삭제(기본 꺼짐) |
| `sessions.retention_days` | `90` | 이식 | 90일 |
| `sessions.vacuum_after_prune` | `true` | 이식 | 삭제 후 VACUUM |
| `sessions.min_vacuum_interval_days` | `30` | 이식 | 30일 |
| `sessions.min_interval_hours` | `24` | 이식 | 하루 한 번만 실행 |
| `sessions.max_resume_messages` | `20000` | 이식 | 이어하기 시 최대 메시지 수 |
| `sessions.max_export_messages` | `20000` | 이식 | 내보내기 최대 메시지 수 |

### doctor

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `doctor.live_probe_timeout` | `10` | 이식 | 진단 연결 확인 타임아웃 |

### paste_collapse_threshold

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `paste_collapse_threshold` | `5` | 이식 | 긴 붙여넣기 접기(글자 수) |

### paste_collapse_threshold_fallback

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `paste_collapse_threshold_fallback` | `5` | 이식 | 긴 붙여넣기 접기(줄 수) |

### paste_collapse_char_threshold

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `paste_collapse_char_threshold` | `2000` | 이식 | 긴 붙여넣기 접기 보조 기준 |

## 변형 — 재설계 후 차용

### fallback_providers

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `fallback_providers` | `[]` | 변형 | 브로콜리는 llm.fallback_model 1개 → 순서 있는 목록으로 확장 권장 |

### database

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `database.wal_autocheckpoint` | `null` | 변형 | 체크포인트 주기 |
| `database.journal_size_limit` | `null` | 변형 | WAL 크기 상한 |

### attachments

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `attachments.storage` | `"hermes-home"` | 변형 | 첨부 저장 위치 — 이미지·파일 입력 도입 시 |

### agent

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `agent.gateway_timeout` | `1800` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_turn_lease_timeout` | `5` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.restart_drain_timeout` | `0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.cron_drain_timeout` | `30` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.restart_after_turn_timeout` | `1800` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.build_wait_timeout` | `600` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.codex_request_compression` | `true` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.auto_recovery_cycles` | `5` | 변형 | 빈 응답·끊김 시 자동 재시도 횟수 |
| `agent.stream_drain_timeout` | `2.0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.text_verbosity` | `""` | 변형 | 응답 길이 지시(low/medium/high) |
| `agent.intent_ack_continuation` | `"auto"` | 변형 | '알겠습니다'만 하고 끝내는 응답 이어가기 |
| `agent.parallel_tool_call_guidance` | `true` | 변형 | 병렬 호출 지침 — 브로콜리는 1스텝 1도구 JSON이라 문구 조정 필요 |
| `agent.environment_probe` | `true` | 변형 | 환경 한 줄(OS·셸) 프롬프트 주입 |
| `agent.coding_context` | `"auto"` | 변형 | 코딩 작업 맥락 자동 주입 |
| `agent.gateway_timeout_warning` | `900` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_notify_interval` | `180` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.session_stall_timeout` | `300` | 변형 | 게이트웨이 정지 타임아웃 |
| `agent.sanitizer_heal_escalation_threshold` | `3` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.reconnect_attention_after` | `7200` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_auto_continue_freshness` | `3600` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_startup_restore_drain_timeout` | `30` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_startup_warmup_timeout` | `20` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.local_stream_stale_timeout` | `900` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.stream_max_lifetime` | `0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.image_input_mode` | `"auto"` | 변형 | 이미지 입력 지원 시(auto/on/off) |
| `agent.disabled_toolsets` | `[]` | 변형 | 도구 묶음 끄기 |
| `agent.turn_liveness.timeout_s` | `600.0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.turn_liveness.poll_s` | `15.0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |

### terminal

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `terminal.env_passthrough` | `[]` | 변형 | 전달할 환경변수 허용 목록 |
| `terminal.persistent_shell` | `true` | 변형 | 지속 셸 세션 — 현재 매 호출 새 프로세스 |

### web

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `web.backend` | `""` | 변형 | 검색/추출 백엔드 선택 설정화 |
| `web.search_backend` | `""` | 변형 | 검색 엔진 선택 |
| `web.extract_backend` | `""` | 변형 | 본문 추출기 선택 |

### context_file_max_chars

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `context_file_max_chars` | `null` | 변형 | 프로젝트 지침 파일(AGENTS.md 류) 자동 주입 — 없음 |

### context_file_read_timeout

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `context_file_read_timeout` | `5.0` | 변형 | 위와 함께 |

### mcp

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `mcp.discovery_concurrency` | `4` | 변형 | 여러 서버 병렬 발견 |

### compression

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `compression.threshold` | `0.5` | 변형 | 브로콜리: 오래된 6개+3,000자 → 토큰 기반으로 |
| `compression.threshold_tokens` | `null` | 변형 | 토큰 임계 직접 지정 |
| `compression.target_ratio` | `0.2` | 변형 | 압축 후 남길 비율 |
| `compression.micro_compact` | `false` | 변형 | 턴마다 가벼운 미세 압축 |
| `compression.micro_compact_every_n_turns` | `1` | 변형 | 브로콜리 기본 압축 있음 → 토큰 기반 임계·보호 구간 파라미터만 차용 |
| `compression.micro_compact_defrag_threshold_tokens` | `2000` | 변형 | 브로콜리 기본 압축 있음 → 토큰 기반 임계·보호 구간 파라미터만 차용 |

### prompt_caching

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `prompt_caching.cache_ttl` | `"auto"` | 변형 | Anthropic cache_control TTL·OpenAI 자동 캐시 힌트 |

### auxiliary

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `auxiliary.openrouter_model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.stream_only_base_urls` | `[]` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.provider` | `"auto"` | 변형 | 이미지 입력 도입 시 |
| `auxiliary.vision.model` | `""` | 변형 | 이미지 입력 도입 시 |
| `auxiliary.vision.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.download_timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.no_progress_timeout` | `null` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.api_mode` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.model_upgrade_enabled` | `true` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.prefer_fast_model` | `false` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.language` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.memory_query_rewrite.provider` | `"auto"` | 변형 | 기억 검색 질의 재작성 |
| `auxiliary.memory_query_rewrite.model` | `""` | 변형 | 기억 검색 질의 재작성 |
| `auxiliary.memory_query_rewrite.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.memory_query_rewrite.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.memory_query_rewrite.timeout` | `8` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.memory_query_rewrite.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.reasoning_effort` | `"none"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.timeout` | `180` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.timeout` | `60` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.timeout` | `60` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.timeout` | `20` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.timeout` | `600` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.timeout` | `60` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.enabled` | `true` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.timeout` | `900` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.timeout` | `900` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |

### display

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `display.show_reasoning` | `true` | 변형 | '생각' 펼쳐 보기 |
| `display.reasoning_full` | `false` | 변형 | 생각 전문 표시 |
| `display.file_mutation_verifier` | `true` | 변형 | 파일 변경 검증기 |
| `display.turn_completion_explainer` | `true` | 변형 | 턴 완료 설명 |
| `display.interim_assistant_messages` | `true` | 변형 | 중간 진행 메시지 표시 |
| `display.show_commentary` | `true` | 변형 | 중간 코멘트 표시 |
| `display.spinner_token_flow` | `true` | 변형 | 생성 중 토큰 수 표시 |
| `display.status_phrases` | `{}` | 변형 | 상태 문구 사전 — 콜리 말투로 |

### privacy

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `privacy.redact_pii` | `false` | 변형 | PII 마스킹 옵션 |

### tts

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `tts.provider` | `"edge"` | 변형 | edge(무료·키 없음) 추천 |
| `tts.keep_warm_seconds` | `60` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.streaming.min_len` | `20` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.edge.voice` | `"en-US-AriaNeural"` | 변형 | 한국어 음성 ko-KR-SunHiNeural 등 |
| `tts.elevenlabs.voice_id` | `"pNInz6obpgDQGcFmaJgB"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.elevenlabs.model_id` | `"eleven_multilingual_v2"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.model` | `"gpt-4o-mini-tts"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.voice` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.instructions` | `"Speak warmly and conversationally, at a natural, relaxed pace."` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.consent_attestation` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.pcm_sample_rate` | `24000` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.gemini.model` | `"gemini-2.5-flash-preview-tts"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.gemini.voice` | `"Kore"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.gemini.audio_tags` | `false` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.gemini.persona_prompt_file` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.voice_id` | `"eve"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.language` | `"en"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.speed` | `1.0` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.auto_speech_tags` | `false` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.optimize_streaming_latency` | `0` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.sample_rate` | `24000` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.bit_rate` | `128000` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.mistral.model` | `"voxtral-mini-tts-2603"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.mistral.voice_id` | `"c69964a6-ab8b-4f8a-9465-ec0925096ec8"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.minimax.model` | `"speech-02-hd"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.minimax.voice_id` | `"English_expressive_narrator"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.kittentts.model` | `"KittenML/kitten-tts-nano-0.8-int8"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.kittentts.voice` | `"Jasper"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.neutts.ref_audio` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.neutts.ref_text` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.neutts.model` | `"neuphonic/neutts-air-q4-gguf"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.neutts.device` | `"cpu"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.piper.voice` | `"en_US-lessac-medium"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.deepinfra.model` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.deepinfra.voice` | `"default"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |

### stt

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `stt.enabled` | `true` | 변형 | 음성 입력 — whisper 키 필요 |
| `stt.echo_transcripts` | `true` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.language` | `"en"` | 변형 | ko |
| `stt.streaming` | `false` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.cloud_trim_silence` | `true` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.cloud_trim_threshold_db` | `-40` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.cloud_trim_keep_ms` | `300` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.model` | `"base"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.initial_prompt` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.vad` | `true` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.vad_min_silence_ms` | `500` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.no_speech_prob_threshold` | `0.6` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.logprob_threshold` | `-1.0` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.unload_after_idle_seconds` | `0` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.groq.model` | `"whisper-large-v3-turbo"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.groq.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.openai.model` | `"whisper-1"` | 변형 | whisper-1 |
| `stt.openai.streaming_model` | `"gpt-live-transcribe"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.openai.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.openai.timeout` | `60` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.openai.max_retries` | `1` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.mistral.model` | `"voxtral-mini-latest"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.mistral.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.xai.model` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.xai.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.elevenlabs.model_id` | `"scribe_v2"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.elevenlabs.language_code` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.elevenlabs.tag_audio_events` | `false` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.elevenlabs.diarize` | `false` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.deepinfra.model` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.gemini.model` | `"gemini-transcribe-1"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.gemini.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.gemini.mode` | `"verbatim"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |

### vision

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `vision.embed_target_bytes` | `262144` | 변형 | 이미지 입력 도입 시 |
| `vision.max_calls_per_image` | `null` | 변형 | 이미지 입력 도입 시 |
| `vision.replay_recent_images` | `3` | 변형 | 이미지 입력 도입 시 |

### human_delay

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `human_delay.mode` | `"off"` | 변형 | 답변 전 타이핑 지연 연출 |
| `human_delay.min_ms` | `800` | 변형 | 지연 최소 |
| `human_delay.max_ms` | `2500` | 변형 | 지연 최대 |

### memory

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `memory.user_char_limit` | `1375` | 변형 | 프로필 상한 — SOUL 2000자 경고와 연동 |

### goals

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `goals.max_turns` | `250` | 변형 | 자율 목표 모드 최대 턴 |

### skills

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `skills.external_dirs` | `[]` | 변형 | 외부 스킬 폴더 읽기 전용 |
| `skills.project_discovery` | `true` | 변형 | 프로젝트 폴더의 스킬 자동 발견 |
| `skills.trusted_project_dirs` | `[]` | 변형 | 신뢰한 프로젝트 폴더만 |
| `skills.guard_agent_created` | `false` | 변형 | 에이전트가 만든 스킬 위험 문구 보안 스캔 |
| `skills.ledger` | `true` | 변형 | 스킬 사용 장부(누가 언제 썼나) |
| `skills.ledger_max_bytes` | `5242880` | 변형 | 장부 크기 상한 |

### curator

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `curator.consolidate` | `false` | 변형 | AI 로 스킬 합치기 — 선택 |

### approvals

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `approvals.denial_breaker_threshold` | `3` | 변형 | 스마트 승인(LLM 판정관) 연속 DENY 3회 → 하드스톱 — 판정관 도입 시에만 |
| `approvals.mcp_reload_confirm` | `true` | 변형 | MCP 재적재 확인(프롬프트 캐시 무효화 방지) |

### quick_commands

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `quick_commands` | `{}` | 변형 | 사용자 정의 슬래시 명령(exec 셸 스니펫·alias) — 브로콜리엔 '저장 프롬프트 단축어'로 변형 권장 |

### hooks

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `hooks` | `{}` | 변형 | 쉘 훅(pre/post tool, pre_llm) — 중급. 확장 지점으로 유용 |

### hooks_auto_accept

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `hooks_auto_accept` | `false` | 변형 | 훅 첫 사용 동의 생략 |

### personalities

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `personalities` | `{}` | 변형 | 페르소나 프리셋 — 브로콜리 SOUL 프리셋 4종으로 이미 존재 |

### cron

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `cron.catch_up_missed` | `true` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.allow_agent_scheduling` | `false` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.preflight` | `true` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.model` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.model_provider` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.provider` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.chronos.portal_url` | `"https://portal.nousresearch.com"` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.chronos.callback_url` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.chronos.expected_audience` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.chronos.nas_jwks_url` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.wrap_response` | `true` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.delivery.notify` | `true` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.mirror_delivery` | `false` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.max_parallel_jobs` | `null` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.output_retention` | `50` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.script_timeout_seconds` | `3600` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.session_db_timeout_seconds` | `10` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.media_send_timeout_seconds` | `300` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.require_restart_safe_scope` | `false` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.failure_repeat_alert_hours` | `6` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |

### code_execution

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `code_execution.mode` | `"project"` | 변형 | 코드 실행 커널 |
| `code_execution.kernel_idle_timeout` | `1800` | 변형 | 커널 유휴 종료 |
| `code_execution.max_session_kernels` | `4` | 변형 | 세션당 커널 수 |

### tools

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `tools.tool_search.enabled` | `"auto"` | 변형 | ★ MCP 도구 지연 발견 — 도구 목록이 프롬프트를 잡아먹을 때 |
| `tools.tool_search.threshold_pct` | `5` | 변형 | 임계 비율 |
| `tools.tool_search.search_default_limit` | `5` | 변형 | 기본 검색 수 |
| `tools.tool_search.max_search_limit` | `25` | 변형 | 최대 검색 수 |
| `tools.tool_search.listing` | `"auto"` | 변형 | 목록 표시 방식 |
| `tools.tool_search.listing_max_tokens` | `4000` | 변형 | 목록 토큰 상한 |

### model_catalog

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `model_catalog.enabled` | `true` | 변형 | 모델 카탈로그 캐시 |
| `model_catalog.url` | `"https://hermes-agent.nousresearch.com/docs/api/model-catalog.json"` | 변형 | 카탈로그 URL |
| `model_catalog.ttl_minutes` | `20` | 변형 | 캐시 20분 |

### model_overrides

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `model_overrides` | `{}` | 변형 | 모델별 context_length·가격 덮어쓰기 |

### network

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `network.force_ipv4` | `false` | 변형 | IPv4 강제 — Windows IPv6 행 이슈 |

### streaming

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `streaming.transport` | `"auto"` | 변형 | SSE 사용(브로콜리는 이미 SSE) |

### sessions

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `sessions.auto_archive` | `false` | 변형 | 오래된 대화 아카이브(목록에서 숨김) |
| `sessions.auto_archive_days` | `3` | 변형 | 3일 |

### updates

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `updates.check` | `true` | 변형 | GitHub 릴리스 새 버전 확인 |
| `updates.pre_update_backup` | `"quick"` | 변형 | 업데이트 전 백업 — 브로콜리 zip 백업 있음 |
| `updates.backup_keep` | `5` | 변형 | 백업 보관 수 |
| `updates.non_interactive_local_changes` | `"stash"` | 변형 | 업데이트 확인 — 서버 없이 GitHub 릴리스 확인 정도만 |
| `updates.auto_switch_parked_branch` | `true` | 변형 | 업데이트 확인 — 서버 없이 GitHub 릴리스 확인 정도만 |
| `updates.parked_branch_strategy` | `"switch"` | 변형 | 업데이트 확인 — 서버 없이 GitHub 릴리스 확인 정도만 |
| `updates.refresh_cua_driver` | `true` | 변형 | 업데이트 확인 — 서버 없이 GitHub 릴리스 확인 정도만 |

### local_runtime

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `local_runtime.enabled` | `false` | 변형 | 로컬 LLM 자동 감지 |
| `local_runtime.backend` | `"auto"` | 변형 | 로컬 LLM 자동 감지(Ollama/LM Studio 포트) — 브로콜리 공급자 목록 보강에 유용 |
| `local_runtime.models_max` | `4` | 변형 | 로컬 LLM 자동 감지(Ollama/LM Studio 포트) — 브로콜리 공급자 목록 보강에 유용 |
| `local_runtime.port` | `0` | 변형 | 로컬 LLM 자동 감지(Ollama/LM Studio 포트) — 브로콜리 공급자 목록 보강에 유용 |
| `local_runtime.detect_ports` | `[]` | 변형 | Ollama 11434·LM Studio 1234 |

## 전체 키 (섹션별)

### model (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `model` | `""` | 있음 | llm.primary_model 로 동일 |

### providers (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `providers` | `{}` | 있음 | providers.<id>.base_url + DPAPI 금고로 동일 |

### fallback_providers (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `fallback_providers` | `[]` | 변형 | 브로콜리는 llm.fallback_model 1개 → 순서 있는 목록으로 확장 권장 |

### fallback (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `fallback.min_switch_reset_seconds` | `0` | 제외 | 게이트웨이 레이트리밋 대기 |

### credential_pool_strategies (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `credential_pool_strategies` | `{}` | 제외 | 키 여러 개 로테이션 — 1인 데스크톱엔 불필요 |

### toolsets (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `toolsets` | `["hermes-cli"]` | 제외 | 브로콜리 도구는 스킬/MCP 단위 on·off 로 이미 제어 |

### database (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `database.journal_mode` | `"wal"` | 있음 | WAL |
| `database.wal_autocheckpoint` | `null` | 변형 | 체크포인트 주기 |
| `database.journal_size_limit` | `null` | 변형 | WAL 크기 상한 |

### runtime (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `runtime.nofile_soft_limit` | `4096` | 제외 | 서버 fd/arena 튜닝 |
| `runtime.malloc_arena_max` | `4` | 제외 | 서버 fd/arena 튜닝 |
| `runtime.disk_reserve_mb` | `16` | 제외 | 서버 fd/arena 튜닝 |

### max_concurrent_sessions (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `max_concurrent_sessions` | `null` | 제외 | 단일 사용자 로컬 앱 |

### max_live_sessions (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `max_live_sessions` | `16` | 제외 | 단일 사용자 로컬 앱 |

### session (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `session.terminal_continue` | `true` | 제외 | 터미널 세션 이어하기 |

### attachments (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `attachments.storage` | `"hermes-home"` | 변형 | 첨부 저장 위치 — 이미지·파일 입력 도입 시 |

### agent (57)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `agent.max_turns` | `null` | 있음 | run.max_steps(기본 12) |
| `agent.budget_warning_ratio` | `null` | 이식 | 턴 상한 임박 경고(model-visible) — run.max_steps 와 연동 |
| `agent.run_budget_seconds` | `null` | 이식 | 한 실행 최대 시간(초) 상한 |
| `agent.gateway_timeout` | `1800` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_turn_lease_timeout` | `5` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.agent_cache.max_size` | `128` | 제외 | 게이트웨이 에이전트 캐시 |
| `agent.agent_cache.idle_ttl_secs` | `3600` | 제외 | 게이트웨이 에이전트 캐시 |
| `agent.agent_cache.memory_high_mb` | `"auto"` | 제외 | 게이트웨이 에이전트 캐시 |
| `agent.agent_cache.max_evictions_per_pass` | `16` | 제외 | 게이트웨이 에이전트 캐시 |
| `agent.agent_cache.protect_recent` | `8` | 제외 | 게이트웨이 에이전트 캐시 |
| `agent.restart_drain_timeout` | `0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.cron_drain_timeout` | `30` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.restart_after_turn_timeout` | `1800` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.build_wait_timeout` | `600` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.api_max_retries` | `3` | 이식 | 공급자 호출 재시도 횟수 |
| `agent.codex_request_compression` | `true` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.auto_recovery_cycles` | `5` | 변형 | 빈 응답·끊김 시 자동 재시도 횟수 |
| `agent.stream_drain_timeout` | `2.0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.empty_response_guard.enabled` | `true` | 이식 | 빈 응답 반복 감지 |
| `agent.empty_response_guard.cost_threshold_usd` | `0.25` | 이식 | 빈 응답 가드 비용 임계 |
| `agent.service_tier` | `""` | 제외 | OpenAI service_tier |
| `agent.fast_auto_seconds` | `60` | 제외 | 게이트웨이 자동 전환 |
| `agent.text_verbosity` | `""` | 변형 | 응답 길이 지시(low/medium/high) |
| `agent.daybreak` | `false` | 제외 | 내부 플래그 |
| `agent.tool_use_enforcement` | `"auto"` | 이식 | ★ '말만 하지 말고 도구로 실행' 프롬프트 지침 — 모델명 게이트 auto |
| `agent.execution_guidance` | `"auto"` | 이식 | ★ 실행 규율 프롬프트(계산·검증·수치 확인) — auto/true/false/모델 목록 |
| `agent.intent_ack_continuation` | `"auto"` | 변형 | '알겠습니다'만 하고 끝내는 응답 이어가기 |
| `agent.stall_guards` | `true` | 이식 | 동일 호출 반복 시 정지 가드 |
| `agent.task_completion_guidance` | `true` | 이식 | ★ '끝까지 해내기' 지침(모든 모델) |
| `agent.parallel_tool_call_guidance` | `true` | 변형 | 병렬 호출 지침 — 브로콜리는 1스텝 1도구 JSON이라 문구 조정 필요 |
| `agent.environment_probe` | `true` | 변형 | 환경 한 줄(OS·셸) 프롬프트 주입 |
| `agent.bot_mode_protocol` | `true` | 제외 | 봇 모드 |
| `agent.environment_hint` | `""` | 이식 | 사용자 지정 환경 힌트 문장 |
| `agent.coding_context` | `"auto"` | 변형 | 코딩 작업 맥락 자동 주입 |
| `agent.coding_instructions` | `""` | 이식 | 코딩 지침 문장 |
| `agent.verify_guidance` | `true` | 이식 | 작업 후 검증 안내 |
| `agent.max_verify_nudges` | `3` | 이식 | 검증 재촉 최대 횟수 |
| `agent.verify_on_stop` | `false` | 이식 | ★ 코드 수정 후 검증 없이 끝내려 하면 한 번 더 검증하게 |
| `agent.gateway_timeout_warning` | `900` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.clarify_timeout` | `90` | 이식 | ask_user(질문 카드) 무응답 만료 — 현재 무기한 |
| `agent.gateway_notify_interval` | `180` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.session_stall_timeout` | `300` | 변형 | 게이트웨이 정지 타임아웃 |
| `agent.sanitizer_heal_escalation_threshold` | `3` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.reconnect_attention_after` | `7200` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_auto_continue_freshness` | `3600` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_startup_restore_drain_timeout` | `30` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.gateway_startup_warmup_timeout` | `20` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.local_stream_stale_timeout` | `900` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.stream_max_lifetime` | `0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.image_input_mode` | `"auto"` | 변형 | 이미지 입력 지원 시(auto/on/off) |
| `agent.audio_input_mode` | `"auto"` | 제외 | 오디오 입력 없음 |
| `agent.video_input_mode` | `"auto"` | 제외 | 비디오 입력 없음 |
| `agent.disabled_toolsets` | `[]` | 변형 | 도구 묶음 끄기 |
| `agent.reasoning_overrides` | `{}` | 제외 | 모델별 추론 강도 오버라이드 |
| `agent.reasoning_echo` | `false` | 제외 | 추론 과정 에코 |
| `agent.turn_liveness.timeout_s` | `600.0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |
| `agent.turn_liveness.poll_s` | `15.0` | 변형 | 섞여 있음 — 프롬프트 지침 계열은 이식, 게이트웨이 계열은 제외 |

### terminal (36)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `terminal.backend` | `"local"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.modal_mode` | `"auto"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.degraded_mode` | `"warn"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.cwd` | `"."` | 있음 | 허용 폴더 기준 |
| `terminal.temp_dir` | `""` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.font_family` | `""` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.timeout` | `180` | 있음 | shell_exec timeout |
| `terminal.daemon_term_grace_seconds` | `2.0` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.oneshot_completion_wait_seconds` | `600.0` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.process_wait_auto_notify` | `true` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.env_passthrough` | `[]` | 변형 | 전달할 환경변수 허용 목록 |
| `terminal.client_env_passthrough` | `[]` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.sync_back_max_bytes` | `2147483648` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.home_mode` | `"auto"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.shell_init_files` | `[]` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.auto_source_bashrc` | `true` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_image` | `"nousresearch/hermes-sandbox:desktop"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_forward_env` | `[]` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_env` | `{}` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.modal_image` | `"nousresearch/hermes-sandbox:desktop"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.daytona_image` | `"nousresearch/hermes-sandbox:desktop"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.vercel_image` | `"vercel/sandbox/universal:latest"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.vercel_runtime` | `""` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.container_cpu` | `1` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.container_memory` | `5120` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.container_disk` | `51200` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.container_persistent` | `true` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_volumes` | `[]` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_mount_cwd_to_workspace` | `false` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_network` | `true` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_extra_args` | `[]` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_shm_size` | `"1g"` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_run_as_host_user` | `false` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_snap_compat` | `false` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.docker_shared_container_key` | `""` | 제외 | 도커/모달/데이토나 샌드박스 백엔드 |
| `terminal.persistent_shell` | `true` | 변형 | 지속 셸 세션 — 현재 매 호출 새 프로세스 |

### web (10)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `web.backend` | `""` | 변형 | 검색/추출 백엔드 선택 설정화 |
| `web.search_backend` | `""` | 변형 | 검색 엔진 선택 |
| `web.extract_backend` | `""` | 변형 | 본문 추출기 선택 |
| `web.extract_char_limit` | `15000` | 이식 | 본문 최대 15,000자 |
| `web.keyless_fallback` | `true` | 있음 | keenable→Bing→DDG 체인 |
| `web.keyless_rescue` | `true` | 있음 | 키 없이 동작하는 폴백 |
| `web.provider_tier` | `{}` | 제외 | 유료 등급 선택 |
| `web.cache_enabled` | `true` | 이식 | ★ web_search/fetch_url 결과 캐시(TTL) |
| `web.cache_ttl_minutes` | `20` | 이식 | 20분 |
| `web.cache_exempt_hosts` | `[]` | 이식 | 캐시 제외 호스트 |

### browser (16)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `browser.inactivity_timeout` | `120` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.command_timeout` | `30` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.headed` | `false` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.allow_private_urls` | `false` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.engine` | `"auto"` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.executable_path` | `""` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.user_data_dir` | `""` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.chromium_args` | `[]` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.auto_local_for_private_urls` | `true` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.cdp_url` | `""` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.use_real_profile` | `false` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.real_profile_autoclose` | `false` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.real_profile_pin` | `""` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.dialog_policy` | `"must_respond"` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.dialog_timeout_s` | `300` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |
| `browser.camofox` | `{}` | 제외 | 브라우저 자동화 도구 없음(브로콜리) |

### worktree_min_free_gb (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `worktree_min_free_gb` | `2` | 제외 | git worktree 전용 |

### worktrees (5)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `worktrees.archive_dirty` | `true` | 제외 | git worktree 전용 |
| `worktrees.archive_max_file_mb` | `50` | 제외 | git worktree 전용 |
| `worktrees.archive_retention_days` | `30` | 제외 | git worktree 전용 |
| `worktrees.max_total_gb` | `0` | 제외 | git worktree 전용 |
| `worktrees.install_state_retention_days` | `14` | 제외 | git worktree 전용 |

### checkpoints (7)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `checkpoints.enabled` | `false` | 있음 | file_checkpoints(run 단위) |
| `checkpoints.max_snapshots` | `20` | 제외 | shadow git 스냅샷 전용 |
| `checkpoints.max_total_size_mb` | `500` | 이식 | 체크포인트 폴더 500MB 상한 + 오래된 것 정리 |
| `checkpoints.max_file_size_mb` | `10` | 있음 | 5MB 초과 파일은 건너뜀 |
| `checkpoints.auto_prune` | `true` | 이식 | 자동 정리 |
| `checkpoints.retention_days` | `7` | 이식 | 7일 보관 |
| `checkpoints.min_interval_hours` | `24` | 제외 | shadow git 스냅샷 주기 |

### context_file_max_chars (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `context_file_max_chars` | `null` | 변형 | 프로젝트 지침 파일(AGENTS.md 류) 자동 주입 — 없음 |

### context_file_read_timeout (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `context_file_read_timeout` | `5.0` | 변형 | 위와 함께 |

### file_read_max_chars (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `file_read_max_chars` | `100000` | 있음 | fs_read MAX_READ=20000 |

### mcp_discovery_timeout (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `mcp_discovery_timeout` | `1.5` | 이식 | tools/list 타임아웃 |

### mcp_single_query_discovery_timeout (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `mcp_single_query_discovery_timeout` | `15.0` | 제외 | 게이트웨이 단일 쿼리 발견 |

### mcp (2)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `mcp.auto_reload_on_config_change` | `true` | 있음 | 서버 추가/삭제 즉시 반영 |
| `mcp.discovery_concurrency` | `4` | 변형 | 여러 서버 병렬 발견 |

### tool_output (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `tool_output.max_bytes` | `50000` | 이식 | 도구 결과 50KB 상한 |
| `tool_output.max_lines` | `2000` | 이식 | 2,000줄 상한 |
| `tool_output.max_line_length` | `2000` | 이식 | 줄 길이 2,000자 상한 |

### tool_loop_guardrails (11)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `tool_loop_guardrails.warnings_enabled` | `true` | 이식 | ★ 반복 실패 경고 문구 주입 |
| `tool_loop_guardrails.hard_stop_enabled` | `false` | 이식 | ★ 하드스톱(기본 꺼짐) |
| `tool_loop_guardrails.non_interactive_hard_stop_enabled` | `true` | 제외 | 무인 세션 전용 |
| `tool_loop_guardrails.warn_after.exact_failure` | `2` | 이식 | 같은 호출 2회 실패 → 경고 |
| `tool_loop_guardrails.warn_after.same_tool_failure` | `3` | 이식 | 같은 도구 3회 실패 → 경고 |
| `tool_loop_guardrails.warn_after.idempotent_no_progress` | `2` | 이식 | 읽기 도구 같은 결과 2회 → 경고 |
| `tool_loop_guardrails.hard_stop_after.exact_failure` | `5` | 이식 | 5회 |
| `tool_loop_guardrails.hard_stop_after.same_tool_failure` | `8` | 이식 | 8회 |
| `tool_loop_guardrails.hard_stop_after.idempotent_no_progress` | `5` | 이식 | 5회 |
| `tool_loop_guardrails.loop_caps.max_web_searches` | `50` | 이식 | 한 실행 웹 검색 상한 |
| `tool_loop_guardrails.loop_caps.max_subagents` | `50` | 제외 | 서브에이전트 없음 |

### compression (34)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `compression.enabled` | `true` | 있음 | core/compression.py |
| `compression.checkpoint_required` | `false` | 제외 | 메모리 프로바이더 체크포인트 전제 |
| `compression.progress_notices` | `false` | 있음 | '긴 대화 N개를 요약했어요' notice |
| `compression.threshold` | `0.5` | 변형 | 브로콜리: 오래된 6개+3,000자 → 토큰 기반으로 |
| `compression.threshold_tokens` | `null` | 변형 | 토큰 임계 직접 지정 |
| `compression.target_ratio` | `0.2` | 변형 | 압축 후 남길 비율 |
| `compression.tail_mode` | `"lean"` | 제외 | 게이트웨이 꼬리 모드 |
| `compression.protect_last_n` | `20` | 있음 | 최근 12개 원문 유지 |
| `compression.min_tail_user_messages` | `1` | 이식 | 최소 사용자 메시지 보존 |
| `compression.max_attempts` | `3` | 이식 | 요약 실패 재시도 |
| `compression.proactive_prune_tokens` | `0` | 제외 | 게이트웨이 |
| `compression.proactive_prune_min_result_chars` | `8000` | 제외 | 게이트웨이 |
| `compression.proactive_prune_min_reclaim_tokens` | `4096` | 제외 | 게이트웨이 |
| `compression.micro_compact` | `false` | 변형 | 턴마다 가벼운 미세 압축 |
| `compression.micro_compact_every_n_turns` | `1` | 변형 | 브로콜리 기본 압축 있음 → 토큰 기반 임계·보호 구간 파라미터만 차용 |
| `compression.micro_compact_defrag_threshold_tokens` | `2000` | 변형 | 브로콜리 기본 압축 있음 → 토큰 기반 임계·보호 구간 파라미터만 차용 |
| `compression.hygiene_hard_message_limit` | `5000` | 제외 | 게이트웨이 |
| `compression.hygiene_timeout_seconds` | `30` | 제외 | 게이트웨이 |
| `compression.hygiene_total_ceiling_seconds` | `600` | 제외 | 게이트웨이 |
| `compression.hygiene_failure_cooldown_seconds` | `300` | 제외 | 게이트웨이 |
| `compression.hygiene_max_turn_hold_seconds` | `10` | 제외 | 게이트웨이 |
| `compression.context_timeout_seconds` | `120` | 제외 | 게이트웨이 |
| `compression.context_total_ceiling_seconds` | `600` | 제외 | 게이트웨이 |
| `compression.protect_first_n` | `3` | 이식 | 첫 N개(요청·첫 답) 보호 |
| `compression.abort_on_summary_failure` | `false` | 이식 | 요약 실패 시 압축 중단 |
| `compression.codex_gpt55_autoraise` | `true` | 제외 | Codex 전용 |
| `compression.codex_gpt55_autoraise_notice` | `true` | 제외 | Codex 전용 |
| `compression.codex_app_server_auto` | `"native"` | 제외 | Codex 전용 |
| `compression.codex_responses_native` | `"auto"` | 제외 | Codex 전용 |
| `compression.codex_responses_compact_threshold` | `null` | 제외 | Codex 전용 |
| `compression.in_place` | `true` | 제외 | 게이트웨이 |
| `compression.model_thresholds` | `{}` | 제외 | 모델별 임계 |
| `compression.idle_compact_after_seconds` | `0` | 제외 | 게이트웨이 |
| `compression.prepare_ahead` | `true` | 제외 | 게이트웨이 |

### prompt_caching (2)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `prompt_caching.cache_ttl` | `"auto"` | 변형 | Anthropic cache_control TTL·OpenAI 자동 캐시 힌트 |
| `prompt_caching.route_ttl_ceilings` | `{}` | 제외 | 게이트웨이 |

### openrouter (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `openrouter.response_cache` | `true` | 제외 | OpenRouter 전용 |
| `openrouter.response_cache_ttl` | `300` | 제외 | OpenRouter 전용 |
| `openrouter.min_coding_score` | `0.65` | 제외 | OpenRouter 전용 |

### bedrock (8)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `bedrock.region` | `""` | 제외 | AWS Bedrock 전용 |
| `bedrock.discovery.enabled` | `true` | 제외 | AWS Bedrock 전용 |
| `bedrock.discovery.provider_filter` | `[]` | 제외 | AWS Bedrock 전용 |
| `bedrock.discovery.refresh_interval` | `3600` | 제외 | AWS Bedrock 전용 |
| `bedrock.guardrail.guardrail_identifier` | `""` | 제외 | AWS Bedrock 전용 |
| `bedrock.guardrail.guardrail_version` | `""` | 제외 | AWS Bedrock 전용 |
| `bedrock.guardrail.stream_processing_mode` | `"async"` | 제외 | AWS Bedrock 전용 |
| `bedrock.guardrail.trace` | `"disabled"` | 제외 | AWS Bedrock 전용 |

### auxiliary (139)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `auxiliary.transient_retries` | `2` | 이식 | 보조 모델 일시 오류 재시도 2회 |
| `auxiliary.free_only` | `false` | 제외 | 무료 모델만 |
| `auxiliary.openrouter_model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.stream_only_base_urls` | `[]` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.provider` | `"auto"` | 변형 | 이미지 입력 도입 시 |
| `auxiliary.vision.model` | `""` | 변형 | 이미지 입력 도입 시 |
| `auxiliary.vision.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.vision.download_timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.provider` | `"auto"` | 있음 | llm.aux_model 사용 |
| `auxiliary.compression.model` | `""` | 있음 | llm.aux_model 사용 |
| `auxiliary.compression.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.compression.no_progress_timeout` | `null` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.provider` | `"auto"` | 제외 | LLM 승인 판정관 |
| `auxiliary.approval.model` | `""` | 제외 | LLM 승인 판정관 |
| `auxiliary.approval.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.approval.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.review.api_mode` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.mcp.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.enabled` | `true` | 있음 | 세션 제목 자동 생성 |
| `auxiliary.title_generation.model_upgrade_enabled` | `true` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.prefer_fast_model` | `false` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.title_generation.language` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.memory_query_rewrite.provider` | `"auto"` | 변형 | 기억 검색 질의 재작성 |
| `auxiliary.memory_query_rewrite.model` | `""` | 변형 | 기억 검색 질의 재작성 |
| `auxiliary.memory_query_rewrite.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.memory_query_rewrite.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.memory_query_rewrite.timeout` | `8` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.memory_query_rewrite.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.timeout` | `30` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.tts_audio_tags.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.voice_chat.reasoning_effort` | `"none"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.triage_specifier.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.timeout` | `180` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.kanban_decomposer.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.timeout` | `60` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.profile_describer.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.timeout` | `60` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.goal_judge.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.timeout` | `20` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.group_router.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.provider` | `"auto"` | 이식 | 큐레이터 정리 호출도 보조 모델 |
| `auxiliary.curator.model` | `""` | 이식 | 큐레이터 정리 호출도 보조 모델 |
| `auxiliary.curator.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.timeout` | `600` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.curator.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.timeout` | `60` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.monitor.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.enabled` | `true` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.timeout` | `120` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.background_review.reasoning_effort` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.timeout` | `900` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_reference.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.provider` | `"auto"` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.model` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.base_url` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.api_key` | `""` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.timeout` | `900` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |
| `auxiliary.moa_aggregator.extra_body` | `{}` | 변형 | 작업별 보조 모델 슬롯 19종 — 브로콜리는 aux_model 하나. 작업별로 쪼개면 비용 절감 |

### display (73)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `display.compact` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.personality` | `""` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.resume_display` | `"full"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.resume_exchanges` | `10` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.resume_max_user_chars` | `300` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.resume_max_assistant_chars` | `200` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.resume_max_assistant_lines` | `3` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.resume_skip_tool_only` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.busy_input_mode` | `"interrupt"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.busy_steer_ack_enabled` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.cli_multiline_shortcuts` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.interface` | `"cli"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.cli_layout` | `"modern"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.answer_wrap` | `"word"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.tui_native` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.tui_auto_resume_recent` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.resume_last_session` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.tui_agents_nudge` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.bell_on_complete` | `false` | 이식 | 완료 알림음(선택) |
| `display.bell_on_prompt` | `false` | 제외 | 입력 대기 벨(CLI) |
| `display.program_status` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.program_resume` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.show_reasoning` | `true` | 변형 | '생각' 펼쳐 보기 |
| `display.reasoning_full` | `false` | 변형 | 생각 전문 표시 |
| `display.memory_notifications` | `"on"` | 있음 | '기억에 저장했어요' 노트 |
| `display.background_process_notifications` | `"concise"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.streaming` | `false` | 이식 | → streaming 섹션과 함께 |
| `display.timestamps` | `false` | 이식 | 말풍선 시각 표시 |
| `display.timestamp_format` | `"%H:%M"` | 이식 | 시각 형식(%H:%M) |
| `display.final_response_markdown` | `"strip"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.persistent_output` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.persistent_output_max_lines` | `200` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.cli_rebuild_scrollback_on_redraw` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.persist_prompts` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.inline_diffs` | `true` | 있음 | 승인 카드 diff 미리보기(에디트 미리보기) |
| `display.inline_images` | `"auto"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.file_mutation_verifier` | `true` | 변형 | 파일 변경 검증기 |
| `display.credits_notices` | `true` | 제외 | 크레딧 공지 |
| `display.turn_completion_explainer` | `true` | 변형 | 턴 완료 설명 |
| `display.show_cost` | `false` | 이식 | 답변별 토큰·비용 표시(usage 테이블 있음) |
| `display.battery` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.focus_view` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.focus_saved_tool_progress` | `"all"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.skin` | `"default"` | 제외 | 브로콜리 자체 테마(라이트/다크/시스템) |
| `display.language` | `"en"` | 있음 | 한국어 고정 |
| `display.tui_status_indicator` | `"kaomoji"` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.cli_refresh_interval` | `1.0` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.vim_mode` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.user_message_preview.first_lines` | `2` | 제외 | CLI 접기 |
| `display.user_message_preview.last_lines` | `2` | 제외 | CLI 접기 |
| `display.interim_assistant_messages` | `true` | 변형 | 중간 진행 메시지 표시 |
| `display.suppress_warning_notifications` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.show_commentary` | `true` | 변형 | 중간 코멘트 표시 |
| `display.tool_progress_command` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.tool_preview_length` | `0` | 이식 | 도구 인자 미리보기 길이(0=기본) |
| `display.friendly_tool_labels` | `true` | 이식 | 도구 이름을 친근한 한국어 라벨로 |
| `display.turn_summary` | `true` | 이식 | 한 턴 요약 한 줄(시간·파일 수·도구 수) |
| `display.spinner_token_flow` | `true` | 변형 | 생성 중 토큰 수 표시 |
| `display.tool_progress_grouping` | `"accumulate"` | 이식 | 단계 칩 묶기(accumulate) |
| `display.status_phrases` | `{}` | 변형 | 상태 문구 사전 — 콜리 말투로 |
| `display.reasoning_style` | `"code"` | 제외 | CLI 코드블록 스타일 |
| `display.ephemeral_system_ttl` | `0` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.platforms.telegram.streaming` | `true` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.platforms.discord.streaming` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.platforms.slack.streaming` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.runtime_footer.enabled` | `false` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.runtime_footer.fields` | `["model", "context_pct", "cwd"]` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.status_bar.fields` | `[]` | 제외 | CLI/TUI 전용 표시 옵션 — 웹 UI 에 맞는 키만 아래에서 따로 이식/변형 표시 |
| `display.pet.enabled` | `false` | 제외 | CLI 펫 |
| `display.pet.slug` | `""` | 제외 | CLI 펫 |
| `display.pet.render_mode` | `"auto"` | 제외 | CLI 펫 |
| `display.pet.scale` | `0.33` | 제외 | CLI 펫 |
| `display.pet.unicode_cols` | `0` | 제외 | CLI 펫 |

### webapp (4)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `webapp.enabled` | `false` | 제외 | 웹 대시보드 서버 |
| `webapp.host` | `"127.0.0.1"` | 제외 | 웹 대시보드 서버 |
| `webapp.port` | `9120` | 제외 | 웹 대시보드 서버 |
| `webapp.public_url` | `""` | 제외 | 웹 대시보드 서버 |

### dashboard (22)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `dashboard.theme` | `"default"` | 제외 | 웹 대시보드 |
| `dashboard.turn_isolation` | `false` | 제외 | 웹 대시보드 |
| `dashboard.compute_host_heartbeat_secs` | `15` | 제외 | 웹 대시보드 |
| `dashboard.compute_host_respawn_max` | `3` | 제외 | 웹 대시보드 |
| `dashboard.show_token_analytics` | `false` | 제외 | 웹 대시보드 |
| `dashboard.trusted_proxies` | `[]` | 제외 | 웹 대시보드 |
| `dashboard.ws_ping_interval` | `20.0` | 제외 | 웹 대시보드 |
| `dashboard.ws_ping_timeout` | `20.0` | 제외 | 웹 대시보드 |
| `dashboard.ws_orphan_reap_grace_s` | `20.0` | 제외 | 웹 대시보드 |
| `dashboard.ws_orphan_activity_stale_s` | `600.0` | 제외 | 웹 대시보드 |
| `dashboard.startup_orphan_sweep` | `true` | 제외 | 웹 대시보드 |
| `dashboard.oauth.client_id` | `""` | 제외 | 웹 대시보드 |
| `dashboard.oauth.portal_url` | `""` | 제외 | 웹 대시보드 |
| `dashboard.basic_auth.username` | `""` | 제외 | 웹 대시보드 |
| `dashboard.basic_auth.password_hash` | `""` | 제외 | 웹 대시보드 |
| `dashboard.basic_auth.password` | `""` | 제외 | 웹 대시보드 |
| `dashboard.basic_auth.secret` | `""` | 제외 | 웹 대시보드 |
| `dashboard.basic_auth.session_ttl_seconds` | `0` | 제외 | 웹 대시보드 |
| `dashboard.session_token_auth.enabled` | `true` | 제외 | 웹 대시보드 |
| `dashboard.drain_auth.scope` | `"drain"` | 제외 | 웹 대시보드 |
| `dashboard.drain_auth.min_secret_chars` | `43` | 제외 | 웹 대시보드 |
| `dashboard.public_url` | `""` | 제외 | 웹 대시보드 |

### privacy (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `privacy.redact_pii` | `false` | 변형 | PII 마스킹 옵션 |

### tts (35)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `tts.provider` | `"edge"` | 변형 | edge(무료·키 없음) 추천 |
| `tts.keep_warm_seconds` | `60` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.streaming.min_len` | `20` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.edge.voice` | `"en-US-AriaNeural"` | 변형 | 한국어 음성 ko-KR-SunHiNeural 등 |
| `tts.elevenlabs.voice_id` | `"pNInz6obpgDQGcFmaJgB"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.elevenlabs.model_id` | `"eleven_multilingual_v2"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.model` | `"gpt-4o-mini-tts"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.voice` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.instructions` | `"Speak warmly and conversationally, at a natural, relaxed pace."` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.consent_attestation` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.openai.pcm_sample_rate` | `24000` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.gemini.model` | `"gemini-2.5-flash-preview-tts"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.gemini.voice` | `"Kore"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.gemini.audio_tags` | `false` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.gemini.persona_prompt_file` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.voice_id` | `"eve"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.language` | `"en"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.speed` | `1.0` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.auto_speech_tags` | `false` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.optimize_streaming_latency` | `0` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.sample_rate` | `24000` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.xai.bit_rate` | `128000` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.mistral.model` | `"voxtral-mini-tts-2603"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.mistral.voice_id` | `"c69964a6-ab8b-4f8a-9465-ec0925096ec8"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.minimax.model` | `"speech-02-hd"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.minimax.voice_id` | `"English_expressive_narrator"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.kittentts.model` | `"KittenML/kitten-tts-nano-0.8-int8"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.kittentts.voice` | `"Jasper"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.neutts.ref_audio` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.neutts.ref_text` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.neutts.model` | `"neuphonic/neutts-air-q4-gguf"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.neutts.device` | `"cpu"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.piper.voice` | `"en_US-lessac-medium"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.deepinfra.model` | `""` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |
| `tts.deepinfra.voice` | `"default"` | 변형 | 음성 출력 — edge TTS 는 키 없이 무료라 콜리 음성에 바로 쓸 수 있음(중간 작업) |

### stt (34)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `stt.enabled` | `true` | 변형 | 음성 입력 — whisper 키 필요 |
| `stt.echo_transcripts` | `true` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.language` | `"en"` | 변형 | ko |
| `stt.streaming` | `false` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.cloud_trim_silence` | `true` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.cloud_trim_threshold_db` | `-40` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.cloud_trim_keep_ms` | `300` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.model` | `"base"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.initial_prompt` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.vad` | `true` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.vad_min_silence_ms` | `500` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.no_speech_prob_threshold` | `0.6` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.logprob_threshold` | `-1.0` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.local.unload_after_idle_seconds` | `0` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.groq.model` | `"whisper-large-v3-turbo"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.groq.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.openai.model` | `"whisper-1"` | 변형 | whisper-1 |
| `stt.openai.streaming_model` | `"gpt-live-transcribe"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.openai.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.openai.timeout` | `60` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.openai.max_retries` | `1` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.mistral.model` | `"voxtral-mini-latest"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.mistral.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.xai.model` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.xai.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.elevenlabs.model_id` | `"scribe_v2"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.elevenlabs.language_code` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.elevenlabs.tag_audio_events` | `false` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.elevenlabs.diarize` | `false` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.deepinfra.model` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.gemini.model` | `"gemini-transcribe-1"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.gemini.language` | `""` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |
| `stt.gemini.mode` | `"verbatim"` | 변형 | 음성 입력 — OpenAI/Groq whisper 키 필요(중간 작업) |

### voice (46)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `voice.voice_chat_mode` | `"auto"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.greeting` | `true` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gpt_live.auth` | `"auto"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gpt_live.model` | `"gpt-live-1.1"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gpt_live.voice` | `"cedar"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gpt_live.instructions` | `""` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.auth` | `"auto"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.model` | `"grok-voice-latest"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.voice` | `"ara"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.instructions` | `""` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.full_duplex` | `false` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.idle_pause_seconds` | `120` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.discord` | `false` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.require_wake_name` | `"auto"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.wake_names` | `[]` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.grok_live.discord_text_mirror` | `false` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gemini_live.model` | `"gemini-3.8-live"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gemini_live.voice` | `"Kore"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gemini_live.instructions` | `""` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gemini_live.google_search` | `false` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.gemini_live.turn_detection` | `"balanced"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.elevenlabs_live.model` | `"eleven_realtime_v1_mini"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.elevenlabs_live.voice` | `"brian"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.elevenlabs_live.instructions` | `""` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.record_key` | `"ctrl+b"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.submit_mode` | `"direct"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.max_recording_seconds` | `120` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.input_device` | `null` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.output_device` | `null` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.auto_tts` | `false` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.auto_tts_mode` | `"all"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.client_direct` | `true` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.concise_responses` | `true` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.instructions` | `""` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.beep_enabled` | `true` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.beep_volume` | `0.3` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.thinking_sound` | `true` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.silence_threshold` | `200` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.silence_duration` | `3.0` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.barge_in` | `true` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.barge_in_grace_seconds` | `0.5` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.barge_in_threshold_multiplier` | `3.0` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.streaming_stt` | `"auto"` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.endpoint_ms` | `600` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.endpoint_max_ms` | `1400` | 제외 | 실시간 양방향 음성 대화 — 과함 |
| `voice.stop_phrases` | `["stop"]` | 제외 | 실시간 양방향 음성 대화 — 과함 |

### vision (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `vision.embed_target_bytes` | `262144` | 변형 | 이미지 입력 도입 시 |
| `vision.max_calls_per_image` | `null` | 변형 | 이미지 입력 도입 시 |
| `vision.replay_recent_images` | `3` | 변형 | 이미지 입력 도입 시 |

### wake_word (13)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `wake_word.enabled` | `false` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.surface` | `"auto"` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.input_device` | `null` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.capture` | `"auto"` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.provider` | `"auto"` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.phrase` | `"hey hermes"` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.sensitivity` | `0.6` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.confirmation_frames` | `3` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.start_new_session` | `true` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.profile_routing` | `true` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.openwakeword.model` | `"hey_hermes"` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.sherpa.model_dir` | `""` | 제외 | 웨이크워드 상시 청취 |
| `wake_word.porcupine.keyword` | `"jarvis"` | 제외 | 웨이크워드 상시 청취 |

### human_delay (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `human_delay.mode` | `"off"` | 변형 | 답변 전 타이핑 지연 연출 |
| `human_delay.min_ms` | `800` | 변형 | 지연 최소 |
| `human_delay.max_ms` | `2500` | 변형 | 지연 최대 |

### context (5)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `context.engine` | `"compressor"` | 제외 | 게이트웨이 메모리 트림 |
| `context.memory_trim.enabled` | `true` | 제외 | 게이트웨이 메모리 트림 |
| `context.memory_trim.cooldown_seconds` | `60.0` | 제외 | 게이트웨이 메모리 트림 |
| `context.memory_trim.log_every_n` | `1` | 제외 | 게이트웨이 메모리 트림 |
| `context.memory_trim.info_log_min_delta_mb` | `0.0` | 제외 | 게이트웨이 메모리 트림 |

### memory (8)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `memory.memory_enabled` | `true` | 있음 | MEMORY.md |
| `memory.user_profile_enabled` | `true` | 있음 | SOUL.md |
| `memory.prefetch_spill_enabled` | `false` | 제외 | 외부 프로바이더 전용 |
| `memory.write_approval` | `false` | 있음 | memory_save_mode=ask |
| `memory.memory_char_limit` | `2200` | 이식 | 기억 글자 상한(2200) — 현재 1500 자동 패치 스킵 |
| `memory.user_char_limit` | `1375` | 변형 | 프로필 상한 — SOUL 2000자 경고와 연동 |
| `memory.nudge_interval` | `10` | 이식 | ★ N턴마다 '기억할 것 없나' 재촉 — reflection 은 완료 후에만 |
| `memory.provider` | `""` | 제외 | 외부 메모리 프로바이더 |

### delegation (28)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `delegation.backend` | `"default"` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.backends` | `{}` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.model` | `""` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.provider` | `""` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.fallback_providers` | `null` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.base_url` | `""` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.api_key` | `""` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.api_mode` | `""` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.request_overrides` | `{}` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.compression_threshold_tokens` | `0` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.inherit_mcp_toolsets` | `true` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.max_iterations` | `null` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.max_summary_chars` | `24000` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.child_timeout_seconds` | `0` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.reasoning_effort` | `""` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.max_concurrent_children` | `10` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.prefix_stagger_seconds` | `0` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.independent_completions` | `false` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.gateway_mode` | `"auto"` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.max_spawn_depth` | `1` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.orchestrator_enabled` | `true` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.oneshot_max_children` | `2` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.subagent_auto_approve` | `false` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.surface_child_process_notifications` | `false` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.resumable_ttl_hours` | `48` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.max_resumable` | `32` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.auto_resume` | `false` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |
| `delegation.auto_resume_deadline_minutes` | `360` | 제외 | 서브에이전트 — 1인 데스크톱엔 과함(선택 시 변형) |

### prefill_messages_file (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `prefill_messages_file` | `""` | 제외 | 프리필 메시지 파일 |

### goals (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `goals.max_turns` | `250` | 변형 | 자율 목표 모드 최대 턴 |

### loops (4)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `loops.min_interval_seconds` | `30` | 제외 | 자기 페이스 루프 — 게이트웨이 전용 |
| `loops.max_ticks` | `100` | 제외 | 자기 페이스 루프 — 게이트웨이 전용 |
| `loops.self_paced_floor_seconds` | `60` | 제외 | 자기 페이스 루프 — 게이트웨이 전용 |
| `loops.self_paced_ceiling_seconds` | `900` | 제외 | 자기 페이스 루프 — 게이트웨이 전용 |

### moa (9)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `moa.default_preset` | `"default"` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |
| `moa.active_preset` | `""` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |
| `moa.save_traces` | `false` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |
| `moa.trace_dir` | `""` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |
| `moa.privacy_filter` | `""` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |
| `moa.presets.default.reference_models` | `[{"provider": "openai-codex", "model": "gpt-6.1-sol"}, {"provider": "o` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |
| `moa.presets.default.aggregator.provider` | `"openrouter"` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |
| `moa.presets.default.aggregator.model` | `"anthropic/claude-opus-4.8"` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |
| `moa.presets.default.enabled` | `true` | 제외 | Mixture of Agents — 유료 다중 모델 호출 |

### skills (14)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `skills.external_dirs` | `[]` | 변형 | 외부 스킬 폴더 읽기 전용 |
| `skills.index_desc_limit` | `60` | 이식 | 인덱스 설명 길이 제한(60자) |
| `skills.create_dir` | `""` | 제외 | 별도 생성 폴더 |
| `skills.project_discovery` | `true` | 변형 | 프로젝트 폴더의 스킬 자동 발견 |
| `skills.trusted_project_dirs` | `[]` | 변형 | 신뢰한 프로젝트 폴더만 |
| `skills.auto_load` | `[]` | 제외 | 항상 로드할 스킬 |
| `skills.template_vars` | `true` | 제외 | 템플릿 변수 |
| `skills.inline_shell` | `false` | 제외 | 스킬 안 셸 실행 |
| `skills.inline_shell_timeout` | `10` | 제외 | 스킬 안 셸 실행 |
| `skills.guard_agent_created` | `false` | 변형 | 에이전트가 만든 스킬 위험 문구 보안 스캔 |
| `skills.tier1_advisory` | `true` | 제외 | 내부 |
| `skills.write_approval` | `false` | 있음 | skill_save_mode=ask |
| `skills.ledger` | `true` | 변형 | 스킬 사용 장부(누가 언제 썼나) |
| `skills.ledger_max_bytes` | `5242880` | 변형 | 장부 크기 상한 |

### curator (10)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `curator.enabled` | `true` | 이식 | ★ 스킬 큐레이터(백로그 항목) |
| `curator.interval_hours` | `168` | 이식 | 7일마다 |
| `curator.min_idle_hours` | `2` | 이식 | 2시간 이상 유휴 시 |
| `curator.stale_after_days` | `14` | 이식 | 14일 안 쓴 스킬 → stale |
| `curator.archive_after_days` | `30` | 이식 | 30일 → archive(.trash 이동) |
| `curator.consolidate` | `false` | 변형 | AI 로 스킬 합치기 — 선택 |
| `curator.prune_builtins` | `false` | 제외 | 기본 스킬 정리 |
| `curator.archive_ttl_days` | `0` | 이식 | 0=영구(복구 가능) |
| `curator.backup.enabled` | `true` | 이식 | 정리 전 백업 |
| `curator.backup.keep` | `2` | 이식 | 백업 2개 보관 |

### timezone (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `timezone` | `""` | 이식 | 사용자 시간대(IANA) |

### slack (7)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `slack.require_mention` | `true` | 제외 | 메신저 플랫폼 |
| `slack.free_response_channels` | `""` | 제외 | 메신저 플랫폼 |
| `slack.allowed_channels` | `""` | 제외 | 메신저 플랫폼 |
| `slack.require_mention_channels` | `""` | 제외 | 메신저 플랫폼 |
| `slack.ignore_other_user_mentions` | `false` | 제외 | 메신저 플랫폼 |
| `slack.thread_require_mention` | `false` | 제외 | 메신저 플랫폼 |
| `slack.channel_prompts` | `{}` | 제외 | 메신저 플랫폼 |

### discord (37)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `discord.require_mention` | `true` | 제외 | 메신저 플랫폼 |
| `discord.free_response_channels` | `""` | 제외 | 메신저 플랫폼 |
| `discord.allowed_channels` | `""` | 제외 | 메신저 플랫폼 |
| `discord.auto_thread` | `true` | 제외 | 메신저 플랫폼 |
| `discord.free_response_auto_thread` | `false` | 제외 | 메신저 플랫폼 |
| `discord.thread_require_mention` | `false` | 제외 | 메신저 플랫폼 |
| `discord.bots_require_inline_mention` | `true` | 제외 | 메신저 플랫폼 |
| `discord.history_backfill` | `true` | 제외 | 메신저 플랫폼 |
| `discord.history_backfill_limit` | `50` | 제외 | 메신저 플랫폼 |
| `discord.missed_message_backfill.enabled` | `false` | 제외 | 메신저 플랫폼 |
| `discord.missed_message_backfill.channels` | `""` | 제외 | 메신저 플랫폼 |
| `discord.missed_message_backfill.window_seconds` | `21600` | 제외 | 메신저 플랫폼 |
| `discord.missed_message_backfill.limit` | `100` | 제외 | 메신저 플랫폼 |
| `discord.missed_message_backfill.max_dispatches` | `10` | 제외 | 메신저 플랫폼 |
| `discord.missed_message_backfill.max_attempts` | `3` | 제외 | 메신저 플랫폼 |
| `discord.reactions` | `true` | 제외 | 메신저 플랫폼 |
| `discord.websocket_liveness_interval_seconds` | `15` | 제외 | 메신저 플랫폼 |
| `discord.websocket_liveness_failure_threshold` | `2` | 제외 | 메신저 플랫폼 |
| `discord.websocket_heartbeat_ack_max_age_seconds` | `60` | 제외 | 메신저 플랫폼 |
| `discord.websocket_max_latency_seconds` | `30` | 제외 | 메신저 플랫폼 |
| `discord.websocket_event_max_silence_seconds` | `14400` | 제외 | 메신저 플랫폼 |
| `discord.channel_prompts` | `{}` | 제외 | 메신저 플랫폼 |
| `discord.dm_role_auth_guild` | `""` | 제외 | 메신저 플랫폼 |
| `discord.server_actions` | `""` | 제외 | 메신저 플랫폼 |
| `discord.allow_any_attachment` | `false` | 제외 | 메신저 플랫폼 |
| `discord.max_attachment_bytes` | `33554432` | 제외 | 메신저 플랫폼 |
| `discord.approval_mentions` | `false` | 제외 | 메신저 플랫폼 |
| `discord.voice_channel_inactivity_timeout_seconds` | `300` | 제외 | 메신저 플랫폼 |
| `discord.voice_playback_timeout_seconds` | `120` | 제외 | 메신저 플랫폼 |
| `discord.voice_fx.enabled` | `false` | 제외 | 메신저 플랫폼 |
| `discord.voice_fx.ambient_enabled` | `true` | 제외 | 메신저 플랫폼 |
| `discord.voice_fx.ambient_path` | `""` | 제외 | 메신저 플랫폼 |
| `discord.voice_fx.ambient_gain` | `0.18` | 제외 | 메신저 플랫폼 |
| `discord.voice_fx.duck_gain` | `0.06` | 제외 | 메신저 플랫폼 |
| `discord.voice_fx.speech_gain` | `1.0` | 제외 | 메신저 플랫폼 |
| `discord.voice_fx.ack_enabled` | `true` | 제외 | 메신저 플랫폼 |
| `discord.voice_fx.ack_phrases` | `["Let me look into that.", "One moment.", "Checking on that now.", "Gi` | 제외 | 메신저 플랫폼 |

### whatsapp (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `whatsapp` | `{}` | 제외 | 메신저 플랫폼 |

### telegram (8)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `telegram.reactions` | `false` | 제외 | 메신저 플랫폼 |
| `telegram.channel_prompts` | `{}` | 제외 | 메신저 플랫폼 |
| `telegram.allowed_chats` | `""` | 제외 | 메신저 플랫폼 |
| `telegram.extra.rich_messages` | `false` | 제외 | 메신저 플랫폼 |
| `telegram.extra.rich_drafts` | `false` | 제외 | 메신저 플랫폼 |
| `telegram.extra.plain_drafts` | `false` | 제외 | 메신저 플랫폼 |
| `telegram.extra.allow_cjk_rich_messages` | `false` | 제외 | 메신저 플랫폼 |
| `telegram.extra.dm_topic_auto_transfer` | `false` | 제외 | 메신저 플랫폼 |

### mattermost (4)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `mattermost.require_mention` | `true` | 제외 | 메신저 플랫폼 |
| `mattermost.free_response_channels` | `""` | 제외 | 메신저 플랫폼 |
| `mattermost.allowed_channels` | `""` | 제외 | 메신저 플랫폼 |
| `mattermost.channel_prompts` | `{}` | 제외 | 메신저 플랫폼 |

### matrix (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `matrix.require_mention` | `true` | 제외 | 메신저 플랫폼 |
| `matrix.free_response_rooms` | `""` | 제외 | 메신저 플랫폼 |
| `matrix.allowed_rooms` | `""` | 제외 | 메신저 플랫폼 |

### approvals (13)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `approvals.mode` | `"smart"` | 있음 | approve/autonomy/readonly 3택 |
| `approvals.timeout` | `300` | 있음 | approval_ttl_s |
| `approvals.discord_prompt_timeout` | `300` | 제외 | Discord |
| `approvals.cron_mode` | `"deny"` | 제외 | cron 승인 정책(브로콜리 cron 없음) |
| `approvals.single_query_mode` | `"deny"` | 제외 | 단일 질의 모드 |
| `approvals.unattended_mode` | `"deny"` | 제외 | 무인 모드 |
| `approvals.smart_policy` | `""` | 제외 | LLM 판정관 정책 문서 |
| `approvals.denial_breaker_threshold` | `3` | 변형 | 스마트 승인(LLM 판정관) 연속 DENY 3회 → 하드스톱 — 판정관 도입 시에만 |
| `approvals.deny` | `[]` | 이식 | 금지 규칙 목록(패턴) |
| `approvals.approvers` | `["*"]` | 제외 | 메신저 승인자 |
| `approvals.approvers_only` | `false` | 제외 | 메신저 승인자 |
| `approvals.mcp_reload_confirm` | `true` | 변형 | MCP 재적재 확인(프롬프트 캐시 무효화 방지) |
| `approvals.destructive_slash_confirm` | `true` | 제외 | 슬래시 명령 |

### command_allowlist (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `command_allowlist` | `[]` | 이식 | ★ 영구 허용 명령 패턴('항상 허용' 승인으로 저장) — 브로콜리는 '이번 대화'만 있어 영구 목록 없음 |

### quick_commands (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `quick_commands` | `{}` | 변형 | 사용자 정의 슬래시 명령(exec 셸 스니펫·alias) — 브로콜리엔 '저장 프롬프트 단축어'로 변형 권장 |

### platform_hints (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `platform_hints` | `{}` | 제외 | 메신저 플랫폼 힌트 |

### plugins (8)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `plugins.clone_timeout_seconds` | `300` | 제외 | 플러그인 호스트 — 브로콜리 확장 시스템 없음 |
| `plugins.hook_callback_timeout` | `30` | 제외 | 플러그인 호스트 — 브로콜리 확장 시스템 없음 |
| `plugins.load_timeout_seconds` | `10` | 제외 | 플러그인 호스트 — 브로콜리 확장 시스템 없음 |
| `plugins.auto_update_check_hours` | `24` | 제외 | 플러그인 호스트 — 브로콜리 확장 시스템 없음 |
| `plugins.auto_apply` | `true` | 제외 | 플러그인 호스트 — 브로콜리 확장 시스템 없음 |
| `plugins.isolation` | `"in_process"` | 제외 | 플러그인 호스트 — 브로콜리 확장 시스템 없음 |
| `plugins.host.launcher` | `[]` | 제외 | 플러그인 호스트 — 브로콜리 확장 시스템 없음 |
| `plugins.mcp_tools` | `{}` | 제외 | 플러그인 호스트 — 브로콜리 확장 시스템 없음 |

### hooks (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `hooks` | `{}` | 변형 | 쉘 훅(pre/post tool, pre_llm) — 중급. 확장 지점으로 유용 |

### hooks_auto_accept (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `hooks_auto_accept` | `false` | 변형 | 훅 첫 사용 동의 생략 |

### personalities (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `personalities` | `{}` | 변형 | 페르소나 프리셋 — 브로콜리 SOUL 프리셋 4종으로 이미 존재 |

### auth (2)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `auth.adopt_external_logins` | `true` | 제외 | OAuth 로그인 |
| `auth.codex_login_flow` | `"device_code"` | 제외 | OAuth 로그인 |

### security (15)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `security.allow_private_urls` | `false` | 있음 | web_fetch_allow_local |
| `security.fake_ip_ranges` | `[]` | 제외 | 가짜 IP 대역 |
| `security.redact_secrets` | `true` | 있음 | secrets/redact.py |
| `security.redact_phone_numbers` | `true` | 이식 | 전화번호 마스킹 — redact.py 에 추가 |
| `security.allow_data_training_tiers_noninteractive` | `false` | 제외 | 공급자 정책 |
| `security.approval.transport` | `"builtin"` | 제외 | 게이트웨이 승인 전송 |
| `security.approval.transport_fallback` | `"deny"` | 제외 | 게이트웨이 승인 전송 |
| `security.protected_instruction_files` | `true` | 이식 | ★ SOUL.md·MEMORY.md·지침 파일 쓰기 보호(항상 승인) |
| `security.protected_instruction_extra_patterns` | `[]` | 이식 | 보호 패턴 추가 |
| `security.website_blocklist.enabled` | `false` | 이식 | ★ 웹사이트 차단 목록 |
| `security.website_blocklist.domains` | `[]` | 이식 | 차단 도메인(fnmatch) |
| `security.website_blocklist.shared_files` | `[]` | 제외 | 공유 목록 파일 |
| `security.acked_advisories` | `[]` | 제외 | 보안 공지 확인 기록 |
| `security.allow_lazy_installs` | `true` | 제외 | 지연 설치 |
| `security.require_https_downloads` | `false` | 제외 | 패키지 매니저 http 미러 거부 — 브로콜리 해당 없음 |

### cron (20)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `cron.catch_up_missed` | `true` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.allow_agent_scheduling` | `false` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.preflight` | `true` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.model` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.model_provider` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.provider` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.chronos.portal_url` | `"https://portal.nousresearch.com"` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.chronos.callback_url` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.chronos.expected_audience` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.chronos.nas_jwks_url` | `""` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.wrap_response` | `true` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.delivery.notify` | `true` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.mirror_delivery` | `false` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.max_parallel_jobs` | `null` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.output_retention` | `50` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.script_timeout_seconds` | `3600` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.session_db_timeout_seconds` | `10` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.media_send_timeout_seconds` | `300` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.require_restart_safe_scope` | `false` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |
| `cron.failure_repeat_alert_hours` | `6` | 변형 | ★ 예약 작업(리마인더·매일 브리핑) — 데스크톱 비서 핵심, 중간 작업 |

### kanban (18)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `kanban.auto_subscribe_on_create` | `true` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.notify_in_gateway` | `true` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.dispatch_in_gateway` | `true` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.review_dispatch` | `true` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.dispatch_interval_seconds` | `60` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.failure_limit` | `2` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.worker_log_rotate_bytes` | `2097152` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.worker_log_backup_count` | `1` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.orchestrator_profile` | `""` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.default_assignee` | `""` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.max_in_progress` | `null` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.max_in_progress_per_profile` | `null` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.dispatch_profiles` | `null` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.auto_decompose` | `true` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.auto_decompose_per_tick` | `3` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.dispatch_stale_timeout_seconds` | `14400` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.reconcile_orphans` | `true` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |
| `kanban.done_sub_retention_days` | `30` | 제외 | 칸반 보드 — 멀티 에이전트 작업 분배 |

### bot_mode (2)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `bot_mode.envelope_ttl_seconds` | `900` | 제외 | 봇 모드 |
| `bot_mode.turn_wait_seconds` | `120` | 제외 | 봇 모드 |

### code_execution (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `code_execution.mode` | `"project"` | 변형 | 코드 실행 커널 |
| `code_execution.kernel_idle_timeout` | `1800` | 변형 | 커널 유휴 종료 |
| `code_execution.max_session_kernels` | `4` | 변형 | 세션당 커널 수 |

### tools (8)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `tools.tool_search.enabled` | `"auto"` | 변형 | ★ MCP 도구 지연 발견 — 도구 목록이 프롬프트를 잡아먹을 때 |
| `tools.tool_search.threshold_pct` | `5` | 변형 | 임계 비율 |
| `tools.tool_search.search_default_limit` | `5` | 변형 | 기본 검색 수 |
| `tools.tool_search.max_search_limit` | `25` | 변형 | 최대 검색 수 |
| `tools.tool_search.listing` | `"auto"` | 변형 | 목록 표시 방식 |
| `tools.tool_search.listing_max_tokens` | `4000` | 변형 | 목록 토큰 상한 |
| `tools.tool_search.defer` | `["computer_use", "session_search", "image_generate", "todo_list", "pro` | 제외 | 브로콜리 도구 이름과 다름 |
| `tools.connectors.enabled` | `true` | 제외 | 커넥터 |

### logging (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `logging.level` | `"INFO"` | 이식 | 로그 레벨 |
| `logging.max_size_mb` | `5` | 이식 | 로그 파일 5MB 로테이션 |
| `logging.backup_count` | `3` | 이식 | 로그 백업 3개 |

### model_catalog (4)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `model_catalog.enabled` | `true` | 변형 | 모델 카탈로그 캐시 |
| `model_catalog.url` | `"https://hermes-agent.nousresearch.com/docs/api/model-catalog.json"` | 변형 | 카탈로그 URL |
| `model_catalog.ttl_minutes` | `20` | 변형 | 캐시 20분 |
| `model_catalog.providers` | `{}` | 제외 | 공급자별 카탈로그 설정 |

### model_overrides (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `model_overrides` | `{}` | 변형 | 모델별 context_length·가격 덮어쓰기 |

### models_dev (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `models_dev.url` | `""` | 제외 | models.dev 카탈로그 |

### network (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `network.force_ipv4` | `false` | 변형 | IPv4 강제 — Windows IPv6 행 이슈 |

### monitoring (12)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `monitoring.install_id` | `""` | 제외 | 게이트웨이 모니터링 |
| `monitoring.gateway_health_export.enabled` | `false` | 제외 | 게이트웨이 모니터링 |
| `monitoring.gateway_health_export.metrics_enabled` | `true` | 제외 | 게이트웨이 모니터링 |
| `monitoring.gateway_health_export.diagnostic_events_enabled` | `true` | 제외 | 게이트웨이 모니터링 |
| `monitoring.gateway_health_export.warning_error_events_enabled` | `true` | 제외 | 게이트웨이 모니터링 |
| `monitoring.gateway_health_export.export_interval_seconds` | `60` | 제외 | 게이트웨이 모니터링 |
| `monitoring.gateway_health_export.logs_export_interval_seconds` | `5` | 제외 | 게이트웨이 모니터링 |
| `monitoring.gateway_health_export.resource_attributes.service.name` | `"hermes-gateway"` | 제외 | 게이트웨이 모니터링 |
| `monitoring.gateway_health_export.resource_attributes.deployment.environment.name` | `"production"` | 제외 | 게이트웨이 모니터링 |
| `monitoring.export.otlp.enabled` | `false` | 제외 | 게이트웨이 모니터링 |
| `monitoring.export.otlp.endpoint` | `""` | 제외 | 게이트웨이 모니터링 |
| `monitoring.export.otlp.headers_env` | `{}` | 제외 | 게이트웨이 모니터링 |

### hosted_rooms (2)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `hosted_rooms.discussion.max_rounds` | `3` | 제외 | 호스팅 룸 |
| `hosted_rooms.discussion.max_messages` | `10` | 제외 | 호스팅 룸 |

### gateway (39)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `gateway.unmanaged_idle_exit_seconds` | `600` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.api_port` | `0` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.signal_interrupt_grace_timeout` | `1` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.service_install_choice` | `null` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.delivery_ledger` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.platform_connect_timeout` | `30` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.loop_watchdog` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.loop_watchdog_probe_interval_s` | `30.0` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.loop_watchdog_probe_timeout_s` | `10.0` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.loop_watchdog_max_strikes` | `3` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.sessiondb_loop_guard` | `"off"` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.allow_all_users` | `false` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.bot_loop_guard.enabled` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.bot_loop_guard.max_events` | `20` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.bot_loop_guard.window_seconds` | `300` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.bot_loop_guard.cooldown_seconds` | `600` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.bot_loop_guard.max_hops` | `4` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.bot_loop_guard.bot_replies_expect_reply` | `false` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.startup_watchdog` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.startup_watchdog_timeout_seconds` | `300` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.write_sessions_json` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.multiplex_profiles` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.auto_multiplex_migration` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.profile_routes` | `[]` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.scale_to_zero.idle_timeout_minutes` | `2` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.restart_loop_guard.max_restarts` | `3` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.restart_loop_guard.window_seconds` | `60` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.restart_loop_guard.max_gap_seconds` | `300` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.respawn_storm.max_starts` | `5` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.respawn_storm.window_seconds` | `120` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.message_timestamps.enabled` | `false` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.max_inbound_media_bytes` | `134217728` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.trust_env` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.strict` | `false` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.media_delivery_allow_dirs` | `[]` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.trust_recent_files` | `true` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.trust_recent_files_seconds` | `600` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.api_server.max_concurrent_runs` | `10` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |
| `gateway.api_server.history_tool_output_max_chars` | `0` | 제외 | 멀티 플랫폼 게이트웨이 — 브로콜리는 로컬 단일 앱 |

### streaming (6)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `streaming.enabled` | `false` | 이식 | ★ 최종 답변 토큰 스트리밍(남은 항목) |
| `streaming.transport` | `"auto"` | 변형 | SSE 사용(브로콜리는 이미 SSE) |
| `streaming.edit_interval` | `0.8` | 이식 | UI 갱신 간격(초) |
| `streaming.buffer_threshold` | `24` | 이식 | 버퍼 최소 글자 수 |
| `streaming.cursor` | `" ▉"` | 이식 | 커서 '▉' |
| `streaming.fresh_final_after_seconds` | `0.0` | 제외 | 플랫폼 편집 메시지 |

### sessions (13)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `sessions.auto_prune` | `false` | 이식 | 오래된 대화 자동 삭제(기본 꺼짐) |
| `sessions.retention_days` | `90` | 이식 | 90일 |
| `sessions.auto_archive` | `false` | 변형 | 오래된 대화 아카이브(목록에서 숨김) |
| `sessions.auto_archive_days` | `3` | 변형 | 3일 |
| `sessions.show_subagents` | `false` | 제외 | 서브에이전트 |
| `sessions.vacuum_after_prune` | `true` | 이식 | 삭제 후 VACUUM |
| `sessions.min_vacuum_interval_days` | `30` | 이식 | 30일 |
| `sessions.min_interval_hours` | `24` | 이식 | 하루 한 번만 실행 |
| `sessions.fts_optimize_notice` | `"advise"` | 제외 | CLI 안내 |
| `sessions.search_slow_ms` | `1000` | 제외 | CLI 안내 |
| `sessions.max_resume_messages` | `20000` | 이식 | 이어하기 시 최대 메시지 수 |
| `sessions.max_export_messages` | `20000` | 이식 | 내보내기 최대 메시지 수 |
| `sessions.orphan_end_grace_s` | `300.0` | 제외 | 게이트웨이 |

### onboarding (4)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `onboarding.seen` | `{}` | 제외 | 브로콜리 자체 온보딩 상태 |
| `onboarding.profile_build` | `"ask"` | 제외 | 브로콜리 자체 온보딩 |
| `onboarding.run` | `null` | 제외 | 브로콜리 자체 온보딩 |
| `onboarding.step` | `null` | 제외 | 브로콜리 자체 온보딩 |

### telemetry (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `telemetry.shared_metrics.enabled` | `false` | 제외 | 텔레메트리 — 브로콜리는 서버 없음(보내지 않음) |
| `telemetry.shared_metrics.send` | `false` | 제외 | 텔레메트리 — 브로콜리는 서버 없음(보내지 않음) |
| `telemetry.shared_metrics.endpoint` | `"https://telemetry.nousresearch.com/v1/telemetry"` | 제외 | 텔레메트리 — 브로콜리는 서버 없음(보내지 않음) |

### doctor (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `doctor.live_probe_timeout` | `10` | 이식 | 진단 연결 확인 타임아웃 |

### updates (7)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `updates.check` | `true` | 변형 | GitHub 릴리스 새 버전 확인 |
| `updates.pre_update_backup` | `"quick"` | 변형 | 업데이트 전 백업 — 브로콜리 zip 백업 있음 |
| `updates.backup_keep` | `5` | 변형 | 백업 보관 수 |
| `updates.non_interactive_local_changes` | `"stash"` | 변형 | 업데이트 확인 — 서버 없이 GitHub 릴리스 확인 정도만 |
| `updates.auto_switch_parked_branch` | `true` | 변형 | 업데이트 확인 — 서버 없이 GitHub 릴리스 확인 정도만 |
| `updates.parked_branch_strategy` | `"switch"` | 변형 | 업데이트 확인 — 서버 없이 GitHub 릴리스 확인 정도만 |
| `updates.refresh_cua_driver` | `true` | 변형 | 업데이트 확인 — 서버 없이 GitHub 릴리스 확인 정도만 |

### lsp (11)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `lsp.enabled` | `true` | 제외 | LSP 언어 서버 |
| `lsp.wait_mode` | `"document"` | 제외 | LSP 언어 서버 |
| `lsp.wait_timeout` | `5.0` | 제외 | LSP 언어 서버 |
| `lsp.warmup_timeout` | `0.0` | 제외 | LSP 언어 서버 |
| `lsp.broken_retry_seconds` | `0.0` | 제외 | LSP 언어 서버 |
| `lsp.exclude_roots` | `[]` | 제외 | LSP 언어 서버 |
| `lsp.trusted_workspaces` | `[]` | 제외 | LSP 언어 서버 |
| `lsp.install_strategy` | `"auto"` | 제외 | LSP 언어 서버 |
| `lsp.package_manager` | `"npm"` | 제외 | LSP 언어 서버 |
| `lsp.idle_timeout` | `600.0` | 제외 | LSP 언어 서버 |
| `lsp.servers` | `{}` | 제외 | LSP 언어 서버 |

### x_search (5)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `x_search.provider` | `null` | 제외 | X(트위터) 검색 전용 |
| `x_search.model` | `"grok-4.5"` | 제외 | X(트위터) 검색 전용 |
| `x_search.reasoning_effort` | `null` | 제외 | X(트위터) 검색 전용 |
| `x_search.timeout_seconds` | `180` | 제외 | X(트위터) 검색 전용 |
| `x_search.retries` | `2` | 제외 | X(트위터) 검색 전용 |

### vault (7)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `vault.key_storage` | `"file"` | 제외 | 1Password/Bitwarden 연동 — 브로콜리는 DPAPI 금고 |
| `vault.onepassword.enabled` | `true` | 제외 | 1Password/Bitwarden 연동 — 브로콜리는 DPAPI 금고 |
| `vault.onepassword.account` | `""` | 제외 | 1Password/Bitwarden 연동 — 브로콜리는 DPAPI 금고 |
| `vault.onepassword.binary_path` | `""` | 제외 | 1Password/Bitwarden 연동 — 브로콜리는 DPAPI 금고 |
| `vault.onepassword.service_account_token_env` | `"OP_SERVICE_ACCOUNT_TOKEN"` | 제외 | 1Password/Bitwarden 연동 — 브로콜리는 DPAPI 금고 |
| `vault.bitwarden.enabled` | `true` | 제외 | 1Password/Bitwarden 연동 — 브로콜리는 DPAPI 금고 |
| `vault.bitwarden.binary_path` | `""` | 제외 | 1Password/Bitwarden 연동 — 브로콜리는 DPAPI 금고 |

### secrets (16)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `secrets.bitwarden.enabled` | `false` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.bitwarden.access_token_env` | `"BWS_ACCESS_TOKEN"` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.bitwarden.project_id` | `""` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.bitwarden.cache_ttl_seconds` | `300` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.bitwarden.encrypted_cache.enabled` | `false` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.bitwarden.encrypted_cache.max_stale_seconds` | `0` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.bitwarden.override_existing` | `true` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.bitwarden.auto_install` | `true` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.bitwarden.server_url` | `""` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.onepassword.enabled` | `false` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.onepassword.env` | `{}` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.onepassword.account` | `""` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.onepassword.service_account_token_env` | `"OP_SERVICE_ACCOUNT_TOKEN"` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.onepassword.binary_path` | `""` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.onepassword.cache_ttl_seconds` | `300` | 제외 | Bitwarden/1Password 시크릿 소스 |
| `secrets.onepassword.override_existing` | `true` | 제외 | Bitwarden/1Password 시크릿 소스 |

### paste_collapse_threshold (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `paste_collapse_threshold` | `5` | 이식 | 긴 붙여넣기 접기(글자 수) |

### paste_collapse_threshold_fallback (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `paste_collapse_threshold_fallback` | `5` | 이식 | 긴 붙여넣기 접기(줄 수) |

### paste_collapse_char_threshold (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `paste_collapse_char_threshold` | `2000` | 이식 | 긴 붙여넣기 접기 보조 기준 |

### bot_desktop (5)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `bot_desktop.geometry` | `"1440x900"` | 제외 | 봇 데스크톱 |
| `bot_desktop.auto_start` | `false` | 제외 | 봇 데스크톱 |
| `bot_desktop.min_free_memory_mb` | `1536` | 제외 | 봇 데스크톱 |
| `bot_desktop.idle_stop_minutes` | `30` | 제외 | 봇 데스크톱 |
| `bot_desktop.placement` | `"auto"` | 제외 | 봇 데스크톱 |

### computer_use (10)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `computer_use.cua_telemetry` | `false` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.autostart` | `false` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.native_wayland` | `false` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.max_image_dimension` | `1456` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.capture_after_mode` | `"som"` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.ax_max_elements` | `200` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.no_overlay` | `null` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.permission_mode` | `"standard"` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.capability_manifest` | `""` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |
| `computer_use.allow_unsigned_driver` | `false` | 제외 | 화면 제어(마우스·키보드) — 고위험·대형 작업, 별도 판단 |

### proxy (8)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `proxy.enabled` | `false` | 제외 | 터널 프록시 |
| `proxy.tunnel_port` | `9090` | 제외 | 터널 프록시 |
| `proxy.auto_install` | `true` | 제외 | 터널 프록시 |
| `proxy.credential_source` | `"env"` | 제외 | 터널 프록시 |
| `proxy.enforce_on_docker` | `true` | 제외 | 터널 프록시 |
| `proxy.allow_env_fallback` | `false` | 제외 | 터널 프록시 |
| `proxy.upstream_deny_cidrs` | `null` | 제외 | 터널 프록시 |
| `proxy.extra_allowed_hosts` | `[]` | 제외 | 터널 프록시 |

### desktop (16)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `desktop.font_family` | `""` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.repo_scan_enabled` | `true` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.repo_scan_roots` | `[]` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.repo_scan_exclude_paths` | `[]` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.electron_flags` | `[]` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.renderer_max_old_space_mb` | `0` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.ozone_platform_hint` | `"auto"` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.disable_gpu` | `"auto"` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.password_store` | `"auto"` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.renderer_accessibility` | `true` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.manage_launcher_entry` | `true` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.macos_signing_identity` | `""` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.ssh_path` | `""` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.auto_continue.enabled` | `true` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.auto_continue.freshness_minutes` | `15` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |
| `desktop.auto_continue.max_attempts` | `2` | 제외 | Electron 데스크톱 앱 — 브로콜리는 pywebview |

### nous (3)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `nous.keepalive_interval_seconds` | `900` | 제외 | Nous 포털 |
| `nous.anthropic_wire` | `"chat"` | 제외 | Nous 포털 |
| `nous.guest` | `true` | 제외 | Nous 포털 |

### vertex (2)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `vertex.project_id` | `""` | 제외 | GCP Vertex |
| `vertex.region` | `"global"` | 제외 | GCP Vertex |

### local_runtime (5)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `local_runtime.enabled` | `false` | 변형 | 로컬 LLM 자동 감지 |
| `local_runtime.backend` | `"auto"` | 변형 | 로컬 LLM 자동 감지(Ollama/LM Studio 포트) — 브로콜리 공급자 목록 보강에 유용 |
| `local_runtime.models_max` | `4` | 변형 | 로컬 LLM 자동 감지(Ollama/LM Studio 포트) — 브로콜리 공급자 목록 보강에 유용 |
| `local_runtime.port` | `0` | 변형 | 로컬 LLM 자동 감지(Ollama/LM Studio 포트) — 브로콜리 공급자 목록 보강에 유용 |
| `local_runtime.detect_ports` | `[]` | 변형 | Ollama 11434·LM Studio 1234 |

### _config_version (1)

| 키 | 기본값 | 판정 | 메모 |
|---|---|---|---|
| `_config_version` | `59` | 제외 | 설정 마이그레이션 버전 |

