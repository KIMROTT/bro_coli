# M3-7 계획서 — 입력·추론·로컬·업데이트·자율 목표: 채팅을 '진짜 일꾼'으로 만드는 6종

- 작성: 2026-12-16 · 상태: **승인 대기 (구현 없음)**
- 기준선: `main` (`14344ab`), 테스트 **298 passed**, DB 스키마 **v8**, 사용자 설정 키 **90** (`routes_settings.USER_SETTING_KEYS`), 공급자 6종, `APP_VERSION` **0.1.0**
- 번호: **M3-7** (M3 의 여섯 번째 후속). **헤르메스 기본 스킬 39개 번들링은 사용자 결정으로 M4 로 미룸**(`docs/plan-m4-1.md` 는 그대로 예약 보존). 이전 초안 `docs/plan-m4-2.md`(이미지 입력 단독)는 **이 문서 Part C·D 로 흡수하고 삭제**.
- **제외 유지**: 음성 TTS/STT, 코드 실행 커널, `tool_search`(D3), 셸 훅(A6).
- 구성 6종: ① 추론 강도 슬라이더 ② 이미지 입력(멀티모달) ③ 파일 첨부 ④ 로컬 LLM 자동 감지 ⑤ 업데이트 확인 ⑥ 자율 목표 모드

## 한 줄 요약

채팅 입력창 옆에 **[추론][첨부][자율 목표]** 세 도구를 붙인다. 추론은 6단계 슬라이더로 공급자별 파라미터(`reasoning_effort` / Anthropic `thinking.budget_tokens`)에 매핑하고 미지원 모델은 조용히 생략·안내. 첨부는 이미지(붙여넣기·끌어놓기·선택 → 리사이즈 → 모델에 실제 이미지로)와 일반 파일(텍스트/코드·PDF·DOCX·XLSX·PPTX → 텍스트 추출 후 프롬프트 주입) 둘 다 지원. 설정에는 **로컬 LLM 자동 감지**(Ollama 11434 · LM Studio 1234 등 루프백 포트)와 **업데이트 확인**(GitHub Releases 최신 버전 비교)을 추가하고, **자율 목표 모드**는 기존 run 구조 위에서 단일 run·턴=스텝 상한·시간·월 한도 안전장치로 가볍게 얹는다.

## 확인된 사실 (설계 근거)

| 항목 | 실측·코드 근거 |
|---|---|
| 현재 모델의 이미지 지원 | OpenGateway `/models` 응답의 `modalities.input` 에 `["text","image"]` 존재. `deepseek/deepseek-v4.1-flash-eco` 도 `input:["text","image"]`, ctx 1,000,000, active — 단 게이트웨이가 `image_url` 파트를 실제 통과시키는지는 구현 후 실호출 1회로 확인 (128개 모델 중 73개가 이미지 입력 지원 텍스트 모델) |
| PDF 추출 | `pypdf>=7.4.0` 이 **이미 런타임 의존성**(pyproject) — 추가 의존성 없음. Pillow 는 dev 그룹(pyinstaller 용)이라 서버 런타임에 쓰지 않는다 |
| run 예산 재사용 | `runs.max_steps`, `agent.run_budget_seconds`(기본 600초), `team/runner` 의 `cfg["run_budget_seconds"]`·`step_warning_ratio`, `cron.for_run` 이 job 의 `max_steps`·`max_budget_seconds`·`mode` 주입 — 자율 목표 모드도 같은 구멍으로 주입 |
| 월 한도 | `usage.usage_summary()` → `budget: {monthly_cap_krw, usd_krw_rate, used_pct}`. `cron` 이 `used_pct >= 100` 일 때 시작 건너뛰기 (`cron.skip_when_over_budget`) — 같은 함수를 자율 목표 모드에 재사용 |
| approvals·보호 파일 | `approval_mode` `approve`/`autonomy`. M3-5 cron 의 autonomy 는 승인 카드가 필요할 상황이면 approval 행 없이 `denied` + error (보호 파일 쓰기 등). 자율 목표 모드도 이 처리를 공유(cfg 플래그 하나) |
| 플래너 계약 | `planner.ACTIONS = ("tool","respond","ask_user")` — 자율 목표 모드는 **새 action 없이** 기존 루프를 확장 |
| 로컬 공급자 | `PROVIDERS["local"]` = "내 PC (Ollama · LM Studio)", OpenAI 호환, 기본 `http://127.0.0.1:11434/v1`, `needs_key=False`, `needs_base_url=True`, `local=True`. 모델 캐시 키 `providers.local.models_cache` |
| 공급자 어댑터 | `provider.chat(model, messages, *, stream, on_token, max_tokens, timeout)` — `reasoning` 키워드 추가 대상. OpenAI 호환 body 는 `{model, messages, stream}` (+max_tokens), Anthropic body 는 `{model, max_tokens, messages, system?}` |
| 설정 키 등록부 | `USER_SETTING_KEYS` 90개, 타입별 `INT_SETTING_KEYS`/`FLOAT_SETTING_KEYS`/enum 검증이 `put_settings` 한 곳에 있음 — 새 키도 여기 추가 + `web/settings.js` 렌더 |
| 테스트 기준 | 298 passed, fake LLM(`tests/fakes/fake_llm.py`)로 요청 캡처, UI 가드는 `tests/test_web.py` |

## 결정 요약 (승인 받을 항목)

| # | 항목 | A안 (추천) | B안 (대안) |
|---|---|---|---|
| **D1** | 입력창 도구 배치 | **컴포저 왼쪽 도구 줄에 칩 3개**(`추론: 자동` · `첨부` · `자율 목표`) — 누르면 위로 뜨는 팝오버(슬라이더·파일 선택)나 경고 모달. 컴포저 높이·하단 블러 띠(`--bottom-dock-h` 70px) 구조 유지 | 컴포저를 2줄로 늘려 인라인 슬라이더 상시 표시(하단 블러·레이아웃 재조정 필요) |
| **D2** | 추론 강도 매핑 | **`llm/reasoning.py` 신규**: 6단계 `auto·low·medium·high·ultra·max`. Anthropic=`thinking:{type:"enabled",budget_tokens:{low:1024, medium:2048, high:4096, ultra:8192, max:16384}}` + `max_tokens=budget+4096`; OpenAI 호환=`reasoning_effort` `{low:"low", medium:"medium", high:"high", ultra:"xhigh", max:"max"}`. 모델 힌트 표로 미지원 추정 모델은 미리 생략. 400 파라미터 오류면 한 단계 낮춰 1회 재시도(xhigh→high, max→high) → 그래도 실패면 생략 + notice "이 모델은 '높음' 추론 강도를 지원하지 않아 자동으로 생략했어요" + 모델을 `llm.reasoning_unsupported` 캐시에 기록(다음부터 바로 생략) | 미지원 모델은 힌트 표만으로 슬라이더 비활성(재시도·학습 캐시·notice 없음) |
| **D3** | 추론 값 저장 | **마지막 선택을 `llm.reasoning_level` 설정에 저장**(슬라이더 기본값) + **메시지 POST 에 `reasoning` 을 실어 `runs.reasoning_level` 에 기록**(실행 단위 — 그 run 의 모든 스텝·재개에 적용, 예약 run 은 설정 기본값) | 전역 설정만 사용(모든 run 이 같은 값) |
| **D4** | 업로드 경로 | **인증된 원시 바이트 업로드 `POST /api/attachments?filename=…`** → `{id}` → 메시지 POST 에 `attachment_ids` (첨부 시점에 미리 업로드, 전송 안 된 업로드는 24h 뒤 정리) | 메시지 POST 본문에 data URL 동봉(이미지엔 가능하지만 20MB 파일엔 부담) |
| **D5** | 이미지 처리 | **브라우저 canvas 리사이즈**(긴 변 ≤1568px, 목표 ≤ `vision.embed_target_bytes` 256KB, PNG 가 목표 이하면 PNG 유지 → 아니면 WebP 품질 0.9→0.6 → 그래도 크면 0.85배 축소) + 서버 매직바이트·MIME·크기 검증(PNG/JPEG/WebP/GIF, 장당 10MB, 메시지당 `attachments.max_images` 4장, SVG 거부) | 서버 Pillow 리사이즈(dev 의존성 Pillow 를 런타임 승격) |
| **D6** | 이미지 모델 전달·비전 감지 | **직접 멀티모달**: 공통 parts(`{"type":"text"}` / `{"type":"image","mime","data"}`) → OpenAI 호환 `image_url`(data URL), Anthropic `image`(base64 블록). 오래된 첨부는 이미지 생략하고 텍스트 안내(최근 `vision.replay_recent_images` 3개 메시지만 전송). `openai_compat.list_models` extra 에 `modalities`·`status` 추가 캐시 → `registry.supports_vision()` True/False/None. `agent.image_input_mode` auto/on/off(auto: 미지원 명시 모델이면 첨부 버튼 숨김, 메타 없으면 허용). 미지원 오류(400 image/vision…)는 "지금 모델(또는 공급자)이 이미지 입력을 지원하지 않아요"로 번역 | 보조 비전 모델에 위임(이미지 설명 텍스트 주입, `auxiliary.vision.*` 슬롯 재사용) |
| **D7** | 파일 형식·추출 | **텍스트/코드**(확장자 목록 + UTF-8→CP949 자동 디코드, 인쇄가능 비율 검사), **PDF**(pypdf), **DOCX·XLSX·PPTX**(내장 `zipfile`+XML 로 문단·셀·슬라이드 텍스트 추출, 의존성 0). 파일당 `attachments.max_file_chars`(20,000자)·메시지 총 40,000자 상한(고정), 초과 시 앞부분만 + "(나머지 생략)" 안내. 추출 불가(스캔 PDF·바이너리·실행 파일 등)는 422 "이 파일은 내용을 읽을 수 없어요 — 지원: 텍스트/코드·PDF·DOCX·XLSX·PPTX·이미지" | 텍스트/코드 + PDF 만 지원 |
| **D8** | 파일 전달·저장 | **원본을 `attachments/<id>.<ext>` 에 보관 + 추출 텍스트를 `attachments.text_content` 에 저장**. 모델에는 사용자 메시지 텍스트 뒤에 `[첨부 파일 1: 이름 (12.3KB, 1234자)]\n<추출 텍스트>` 블록을 붙여 전달(매 스텝 DB 에서 읽음 — 업로드 때만 전송). 이미지와 같은 `attachments` 테이블(`kind='file'`), 말풍선엔 파일 카드(클릭 → 원본 다운로드 blob) | 원본 저장 안 하고 추출 텍스트만 DB 에 |
| **D9** | DB 스키마 v9 | **v8→v9 백업 마이그레이션**: `attachments` 테이블(`session_id`·`message_id` NULL 허용 — 업로드 후 바인딩) + `ALTER TABLE runs ADD COLUMN reasoning_level TEXT` + `ADD COLUMN goal_mode INTEGER NOT NULL DEFAULT 0`. `messages` 변경 없음. 기존 스키마 기대값(테스트 4곳) 갱신 | 스키마 변경 없이 설정 JSON·messages 에 우겨넣기(검색·정리 어려움) |
| **D10** | 로컬 LLM 감지 | **`core/local_runtime.py` 신규**: `local_runtime.enabled`(true) + `local_runtime.detect_ports`("11434,1234,8000,8080", 1~65535·최대 8개 검증). **루프백(127.0.0.1·localhost·::1)만** 짧은 타임아웃(0.6s)으로 GET — Ollama `{base}/api/tags`, LM Studio/OpenAI 호환 `{base}/v1/models`. 앱 시작 뒤 백그라운드 1회 + 설정 [다시 감지] → `GET/POST /api/local/probe`. 설정 '내 PC' 카드에 감지된 서버(이름·주소·모델 수)와 **[이 서버 사용]** → `POST /api/local/use` 가 `providers.local.base_url` 설정·모델 목록을 `providers.local.models_cache` 에 채움·공급자 `local` 선택. 감지 없으면 "실행 중인 로컬 AI 서버를 찾지 못했어요. Ollama(11434)나 LM Studio(1234)를 켜고 다시 감지해 주세요" | 감지 없이 수동 주소 입력만 (기각 추천) |
| **D11** | 업데이트 확인 | **GitHub Releases 최신 API** (`GET https://api.github.com/repos/{updates.repo}/releases/latest`, 인증 없음, `updates.check` true). `updates.repo`("owner/repo", 기본 빈 값)이 비면 네트워크 호출 없이 "배포 저장소가 아직 설정되지 않았어요" 안내만. 하루 1회 시작 뒤 백그라운드 확인 + 설정 [지금 확인] (`POST /api/updates/check`), 결과 캐시 `updates.last_check`. semver 비교(접두 `v` 무시)로 latest > 현재면 → 설정 메뉴 점 배지 + '앱 정보' 패널 "새 버전 vX.Y.Z 있음" + 릴리스 URL 표시·**[복사] 버튼**(자동 다운로드·설치 없음). 실패는 마지막 성공 결과 유지 + 친절한 오류 | 자체 JSON 피드 URL(`updates.feed_url`) — 서버 운영 필요 |
| **D12** | 자율 목표 실행 구조 | **단일 run · 턴=플래너 스텝**. 새 action 없이: `goal_mode` 면 run `max_steps = goals.max_turns`(기본 20, 3~50), `cfg["mode"]="autonomy"` 고정, `cfg["run_budget_seconds"] = goals.max_minutes`(기본 30, 1~120)분, `cfg["goal_mode"]=True`(cron 과 같은 방식으로 cron 처리 분기 공유). 시작 전 `usage_summary().budget.used_pct >= 100` 이면 422 "이번 달 사용 한도에 도달해 자율 목표 모드를 시작할 수 없어요"; 진행 중 매 스텝 전 재확인 → 초과 시 `failed/budget_exceeded`("이번 달 사용 한도를 넘어 자율 목표 모드를 멈췄어요"). 턴 소진 `max_steps_exceeded`·시간 초과 `run_budget_exceeded` 는 자율 모드용 문구로 교체. 보호 파일·`approvals.deny` 등 승인이 필요할 상황은 **승인 카드 없이 denied + error**(cron 과 동일). `ask_user` 는 질문 카드로 대기·답하면 기존 재개 흐름(모드·예산 유지). 프롬프트에 `GOAL_MODE_NOTE` 블록(남은 턴·남은 시간·이번 달 사용량 포함) | 여러 run 이어달리기(새 플래너 action `goal_continue` + 자동 후속 run — 무겁다) |
| **D13** | 자율 목표 UI·확인 | **컴포저 '자율 목표' 칩 → 켤 때 경고 모달**: "승인 카드 없이 도구(파일 쓰기·삭제·셸 포함) 실행 · 최대 20턴 · 최대 30분 · API 비용이 평소보다 많이 들 수 있음(이번 달 사용률 X% / 한도 ₩10,000)" + [취소][켜기]. **메시지 1건 전송하면 자동으로 꺼짐**(매번 확인). 진행 중 컴포저 위 상태 줄 "자율 목표 · 7/20턴 · 03:12 / 30:00" + 기존 중지 버튼. 자동 중지 사유는 notice 이벤트로 표시 | 세션 내 계속 유지, 모달 없이 툴팁만 |
| **D14** | 설정 키 수 | **14개 추가(90→104)** — 아래 표. 내부 캐시 3개(`llm.reasoning_unsupported`·`local_runtime.last_probe`·`updates.last_check`)는 `USER_SETTING_KEYS` 에 넣지 않음 | 최소 6개만(추론 기본값·이미지 모드·로컬 enabled·업데이트 repo·자율 목표 2개), 나머지 상수 |

### D14 — 새 사용자 설정 키 14개 (90 → 104)

| 키 | 기본값 | 검증 | 화면 |
|---|---|---|---|
| `llm.reasoning_level` | `"auto"` | enum auto/low/medium/high/ultra/max | 컴포저 슬라이더 기본값 |
| `agent.image_input_mode` | `"auto"` | enum auto/on/off | 설정 › 이미지·파일 |
| `vision.embed_target_bytes` | `262144` | 65536~1048576 | 설정 › 이미지·파일 (KB 표시) |
| `vision.replay_recent_images` | `3` | 1~10 | 설정 › 이미지·파일 |
| `attachments.max_images` | `4` | 1~8 | 설정 › 이미지·파일 |
| `attachments.max_files` | `5` | 0~10 | 설정 › 이미지·파일 |
| `attachments.max_file_mb` | `20` | 1~100 | 설정 › 이미지·파일 |
| `attachments.max_file_chars` | `20000` | 2000~100000 | 설정 › 이미지·파일 |
| `local_runtime.enabled` | `true` | bool | 설정 › 내 PC (로컬 LLM) |
| `local_runtime.detect_ports` | `"11434,1234,8000,8080"` | 쉼표 구분 1~65535, 최대 8개 (문자열) | 설정 › 내 PC (로컬 LLM) |
| `updates.check` | `true` | bool | 설정 › 앱 정보 |
| `updates.repo` | `""` | `owner/repo` 형식(`^[\w.-]+/[\w.-]+$`) 또는 빈 값 | 설정 › 앱 정보 |
| `goals.max_turns` | `20` | 3~50 | 설정 › 자율 목표 (경고 모달에도 표시) |
| `goals.max_minutes` | `30` | 1~120 | 설정 › 자율 목표 |

`attachments.storage` 는 데이터 폴더 고정(선택 없음). `vision.max_calls_per_image`·`pre_update_backup`·`backup_keep`·`goals.max_turns 250`(헤르메스 값)은 이번 범위에서 제외 — D14 의 `goals.max_turns` 기본 20 은 비용 안전을 위한 의도적 축소.

## 공통 구조

```
컴포저 (chat 화면)
 ┌ [추론:자동 ▾] [첨부 ▾] [자율 목표] ──────── chips: [🖼 img.png ×] [📄 report.pdf ×] ┐
 │ [        메시지를 입력하세요…                              ] [⏹] [↑]            │
 └ 상태 줄(자율 목표 진행 중일 때): 자율 목표 · 7/20턴 · 03:12 / 30:00               ┘
        │ POST /api/attachments (원시 바이트) → att_id
        ▼
 POST /api/sessions/{sid}/messages {content, attachment_ids[], reasoning, goal_mode}
        ▼
 routes_chat: 검증 → runs(reasoning_level, goal_mode, max_steps) → messages → attachments 바인딩
        ▼
 runner: reasoning → provider.chat(..., reasoning=level)  [어댑터가 공급자 파라미터로 변환]
         attachments → LLM 메시지 parts (최근 이미지 N개 / 파일 텍스트 블록)
         goal_mode → autonomy·턴/시간/월 한도·GOAL_MODE_NOTE
```

## 파트 A. 컴포저 도구 줄·아이콘 (`web/index.html`, `web/chat.js`, `web/style.css`, `phosphor-sprite.svg`)

- `.composer` 안에 왼쪽 도구 칩 줄 `.composer-tools`(칩 3개) 추가 — 기존 `form` 높이(54px) 안에 들어가게 칩은 32px 높이. chips(첨부 목록)와 추론 팝오버는 컴포저를 기준으로 **absolute 로 위로** 띄워 `--bottom-dock-h`(70px)·하단 블러 띠 구조를 건드리지 않는다. 단, 첨부 chips 가 떠 있으면 입력창 위로 겹쳐 보이게(블러 띠 위) — 작업 후 1603×676 실측으로 하단 블러가 말풍선을 가리지 않는지 확인.
- 아이콘: 현재 스프라이트에 `image`·`paperclip`·`target` 없음 → `@phosphor-icons/core` 공식 SVG path 로 `ph-image`, `ph-paperclip`, `ph-target` 추가(`ph-gauge`·`ph-x`·`ph-warning-circle`·`ph-info`·`ph-copy`·`ph-arrows-clockwise` 는 이미 있음).
- `#btn-reasoning`(칩: `추론: 자동`), `#reasoning-pop`(6단계 `<input type="range" min="0" max="5">` + 눈금 라벨 자동/낮음/보통/높음/울트라/맥스, 모델 지원 안내 줄), `#btn-attach` + `#file-input`(multiple), `#btn-goal`, `#goal-modal`(경고 모달), `#attach-chips`, `#goal-status`.
- `app.js`: 설정 스냅샷의 계산 필드(`composer` 블록 — 아래 파트 E)를 `state` 에 보관, 모델 변경·설정 저장 후 갱신.

## 파트 B. 추론 강도 (`llm/reasoning.py` 신규, `llm/openai_compat.py`, `llm/anthropic.py`, `llm/base.py`, `core/runner.py`, `api/routes_chat.py`)

- **`llm/reasoning.py`**
  - `LEVELS = ("auto","low","medium","high","ultra","max")`, `LABELS = {auto:"자동", low:"낮음", medium:"보통", high:"높음", ultra:"울트라", max:"맥스"}`.
  - `MODEL_HINTS`: 모델 이름 정규식 → 지원 여부 추정(예: anthropic `claude-(3-7|4|5|opus-4|sonnet-4|haiku-4|fable…)` → True, `claude-3-5`·`claude-3-` → False; openai `^o[134]|gpt-5` → True, `gpt-4` → False; `reasoner|thinking|-r1` → True; gemini `gemini-(2\\.5|[3-9])` → True; 그 외 None=알 수 없음).
  - `apply_to_openai_body(body, level)` → `reasoning_effort` 값(`low→low, medium→medium, high→high, ultra→xhigh, max→max`), 반환 `{"applied": True, "param": "reasoning_effort", "value": …}`; `auto`/None → `{"applied": False}`.
  - `apply_to_anthropic_body(body, level)` → `body["thinking"]={"type":"enabled","budget_tokens": N}`, `body["max_tokens"] = max(기존, N + 4096)`; `auto` → 생략.
  - `downgrade(level)` → 사다리(`max→high`, `ultra→high`, `high→medium`, `medium→low`, `low→None`).
  - `supports_hint(provider_id, model) -> True|False|None`.
- **어댑터**: `Provider.chat(..., reasoning: str | None = None)` 키워드 추가(양쪽 어댑터 + base 시그니처).
  - `OpenAICompatProvider.chat`: `reasoning` 이 있으면 body 에 `apply_to_openai_body`. 요청이 HTTP 400(`_http_error` → `ProviderError.kind=="permanent"` & status 400)이고 원문이 파라미터 오류(`reasoning|effort|unsupported|invalid|unknown field|unrecognized`)면 → `downgrade` 값으로 1회 재시도 → 또 400 이면 reasoning 없이 1회 재시도하며 `ChatResult(reasoning_dropped=True, notice="이 모델은 'X' 추론 강도를 지원하지 않아 자동으로 생략했어요.")`. 재시도는 스트리밍 시작 전(아직 토큰 없음)에만.
  - `AnthropicProvider.chat`: 같은 방식으로 `thinking` 적용; 400 시 예산 한 단계 낮춰 1회(xhigh→4096…), 그래도 400 이면 thinking 없이. `auto` 면 아무것도 안 넣음.
  - `ChatResult` 에 `notice: str = ""`, `reasoning_dropped: bool = False` 필드 추가(기존 호출자 무영향).
- **runner**: `cfg["reasoning"]` = run 의 `reasoning_level`(없으면 `llm.reasoning_level` 설정, `auto`). `call_llm` → `provider.chat(..., reasoning=cfg["reasoning"] if not in unsupported cache else None)`. 결과에 notice/reasoning_dropped 면: `repo.add_event(notice)` + `llm.reasoning_unsupported` 목록에 `"<provider>/<model>"` 추가(이후 그 모델은 파라미터 없이 호출). 보조 호출(압축·제목·기억)은 `reasoning=None` 유지.
- **API**: `POST .../messages` body `reasoning` (없으면 설정 기본값, enum 아니면 422) → `runs.reasoning_level`. `GET /api/settings` 계산 필드 `composer.reasoning = {level, support: "supported"|"unsupported"|"unknown", note}` (`support` 는 현재 모델의 힌트 + `reasoning_unsupported` 캐시 기준).
- **실측 주의**: 스트리밍 중 reasoning 모델이 content 없이 reasoning_content 만 흘리면 기존 스트리머가 조용히 무시(빈 응답 가드 3회 로직은 그대로). Anthropic `thinking` 은 `content_block_delta` 의 `thinking_delta` 가 `delta.text` 없음 → 기존 코드가 자연히 무시.
- **참고(모델별 차이)**: 게이트웨이/커스텀/로컬은 `reasoning_effort` 오류 시 위 폴백으로 자동 생략. OpenAI 공식 값 집합(minimal/low/medium/high) 밖의 `xhigh`·`max` 는 폴백으로 `high` 까지 내려감 — "자동 생략·안내" 요구 충족.

## 파트 C. 첨부 코어 (`core/attachments.py` 신규)

- **상수**: `IMAGE_MIMES = {png,jpeg,webp,gif}`, `IMAGE_MAX_BYTES = 10MB`, `FILE_MAX_BYTES` = `attachments.max_file_mb`(20MB), `TOTAL_TEXT_MAX = 40000`, `PENDING_TTL_HOURS = 24`, `IMAGE_LONG_SIDE = 1568`.
- `sniff_image(raw)` — 매직바이트(PNG/JPEG/GIF/WebP) 판별 + `image_size(raw)` 헤더 파싱(PNG IHDR/JPEG SOF/GIF/WebP).
- `sniff_file(raw, filename)` — `kind` 결정: 이미지 매직이면 `"image"`; `.pdf`/`%PDF-` → PDF; `.docx`/`.xlsx`/`.pptx`(zip + `word/document.xml`·`xl/`·`ppt/` 존재) → 오피스; 확장자가 텍스트/코드 목록에 있고 디코드 성공(UTF-8 → 실패 시 CP949, 제어문자 비율 < 5%) → `"file"`(텍스트); 그 외 None(422).
- **텍스트 추출** (`extract_text(kind, raw, filename)`):
  - 텍스트/코드: 디코드 결과 그대로. 코드 확장자 목록은 `md, txt, csv, tsv, json, jsonl, yaml, yml, xml, html, htm, css, scss, js, jsx, ts, tsx, py, java, kt, c, h, cpp, hpp, cs, go, rs, rb, php, sh, bash, ps1, bat, sql, log, ini, toml, cfg, conf, env, gitignore, dockerfile, makefile`.
  - PDF: `pypdf.PdfReader(BytesIO(raw))` 각 페이지 `extract_text()` (최대 300쪽, 예외 시 빈 문자열). 텍스트 없으면 `chars=0` → notice "PDF 에서 글자를 찾지 못했어요(스캔 PDF 는 이미지로 첨부해 주세요)".
  - DOCX: `zipfile` → `word/document.xml` 의 `<w:t>` 텍스트를 문단(`</w:p>`) 단위로 join.
  - XLSX: `xl/sharedStrings.xml` + `xl/worksheets/sheet*.xml` 에서 셀 값(인라인 문자열·공유 문자열 인덱스) → 시트별 TSV.
  - PPTX: `ppt/slides/slide*.xml` 의 `<a:t>` 텍스트를 슬라이드별로.
  - 공통: 정규식 HTML 엔티티(`&amp;` 등) 복원, 연속 빈 줄 정리, `max_file_chars` 로 자름(`truncated=1` + `"(나머지 생략)"` 표시).
- `save_upload(settings, conn, raw, filename, mime_hint, limits) -> dict` — 검증(크기·형식·매직) → `att_` id·sha256 → `attachments/<id>.<ext>` 저장 → `attachments` 행 삽입(`session_id`·`message_id` NULL, `text_content` 이미지면 NULL).
- `bind_to_message(conn, att_ids, session_id, message_id, max_images, max_files)` — 개수 제한·이미 바인딩/만료 검사 → UPDATE.
- `message_parts(settings, msg, atts, *, include_images: bool) -> str | list[dict]` — 첨부 없는 메시지는 기존 str 그대로. 이미지+텍스트 있으면 parts 리스트(`text` + 각 `image`), 오래된 이미지는 `include_images=False` 면 `text + "\n(첨부 이미지 N장은 오래되어 이번 요청에서 생략됨)"`. 파일은 텍스트 블록을 text 에 이어 붙임:
  ```
  <사용자 텍스트>
  [첨부 파일 1: report.pdf (132.4KB, 8,210자)]
  <추출 텍스트…>
  ```
- `cleanup(settings, conn)` — (1) `message_id IS NULL` 이고 24h 지난 업로드 파일·행 삭제, (2) DB 없는 파일·파일 없는 행 삭제. `maintenance.startup` 에서 호출, 카운트 로그.
- `delete_files(settings, atts)`.

## 파트 D. 첨부 API·메시지 POST (`api/routes_chat.py` 또는 `api/routes_attachments.py` 신규)

- `POST /api/attachments?filename=<인코딩>&session_id=<선택>` — `await request.body()` 원시 바이트(최대 20MB+1 → 413/422 한국어), `Content-Type` 은 힌트로만. 성공 `{id, kind, filename, mime, bytes, width, height, chars, truncated, url:"/api/attachments/<id>"}`. 실패 422: "지원하지 않는 파일 형식이에요 — 이미지(PNG/JPEG/WebP/GIF), 텍스트/코드, PDF, DOCX, XLSX, PPTX", "파일이 너무 커요(최대 20MB)", "이미지는 최대 10MB", "파일 내용이 형식과 맞지 않아요".
- `GET /api/attachments/{id}` (Bearer, 미들웨어) — 저장 mime, `X-Content-Type-Options: nosniff`, `Content-Disposition: inline`(이미지) / `attachment; filename*=UTF-8''…`(`?download=1`), `Cache-Control: private, max-age=86400`. 파일 없으면 404.
- `POST /api/sessions/{sid}/messages` body 확장:
  - `content: str`(빈 값 가능 — `attachment_ids` 1개 이상이면 통과), `attachment_ids: [str]`(선택), `reasoning: str`(선택, enum 검증), `goal_mode: bool`(선택, 기본 false).
  - 검증: ids 존재·미바인딩·미만료, 이미지 ≤ `attachments.max_images`, 파일 ≤ `attachments.max_files` → 다음 순서로 한 트랜잭션: (goal_mode 월 한도 사전 검사 422) → `runs` 생성(`goal_mode`→`max_steps=goals.max_turns`, `reasoning_level`) → `messages` 행 → `attachments` 바인딩 → 제목 설정(`content[:40]` 또는 `"이미지 N장"`/`"파일 N개"`/`"첨부 N개"`).
  - 응답 `{run_id, message_id, attachments:[{id, kind, filename, mime, bytes, width, height, chars}]}`.
- `GET /api/sessions/{sid}/messages` — 각 메시지에 `attachments` 배열(없으면 `[]`) 추가.
- `GET /api/settings` — 계산 필드 `composer` 블록 추가:
  ```json
  {"reasoning": {"level": "auto", "support": "supported", "note": ""},
   "image": {"mode": "auto", "model_vision": true},
   "attach": {"max_images": 4, "max_files": 5, "max_file_mb": 20, "image_target_bytes": 262144},
   "goal": {"max_turns": 20, "max_minutes": 30, "used_pct": 12.4, "cap_krw": 10000}}
  ```
- 세션 삭제: 파일 삭제 → DB 삭제.

## 파트 E. 어댑터 이미지 변환 (`llm/openai_compat.py`, `llm/anthropic.py`, `llm/base.py`)

- 공통 parts 규약: `content` = str **또는** `[{"type":"text","text":…}, {"type":"image","mime":"image/png","data":"<base64>"}]`.
- `openai_compat`: body 만들기 직전 `_wire_messages(messages)` — 리스트면 텍스트 파트 그대로 + `{"type":"image_url","image_url":{"url":"data:<mime>;base64,<data>"}}`. 스트리밍·비스트리밍 공통.
- `anthropic._split_system`: system 은 str 유지, user/assistant 의 리스트 content → `[{"type":"text","text":…},{"type":"image","source":{"type":"base64","media_type":mime,"data":…}}]`, str 은 그대로.
- `base.estimate_messages_tokens`/`estimate_tokens`: 리스트 content 처리(`content_text()` 헬퍼, 이미지 1장당 `IMAGE_TOKEN_ESTIMATE=1100`).
- 비전 감지: `openai_compat.list_models` extra 키에 `modalities`, `status` 추가 저장 → `registry.supports_vision(conn, provider_id, model) -> True|False|None`. `image_input_mode=="auto"` + `False` → 컴포저 첨부 버튼 숨김+툴팁; `on` → 항상; `off` → 숨김. 모델 메타 없음(Anthropic 네이티브·로컬) → None = 허용.
- 미지원 오류 번역: 이미지 parts 가 포함된 호출에서 `ProviderError` 원문이 `image|vision|modalit|unsupported` 류면 runner `call_llm` 예외 처리에서 "지금 모델(또는 공급자)이 이미지 입력을 지원하지 않아요 — 다른 모델을 고르거나 이미지를 빼고 보내 주세요." + 원문 요약으로 재포장.

## 파트 F. runner — 첨부 주입·자율 목표 (`core/runner.py`, `core/prompts.py`)

- **첨부 주입**: history 행 + `repo.attachments_for_messages()` 를 묶어 `attachments.message_parts(...)` 로 변환. 최근 `vision.replay_recent_images` 개의 *첨부 있는 user 메시지* 만 이미지 포함, 그 이전은 생략 안내. 파일 텍스트는 파일이 첨부된 메시지에서만(오래돼도 텍스트는 유지 — 이미지와 달리 용량 부담 없음). 이미지 전용 메시지(`content==""`)는 text 파트를 `"(첨부한 이미지)"` 로 채움.
- `prompts.build_system_prompt(..., has_images=False, goal_mode=None)`: `has_images` 면 `IMAGE_GUIDE`("첨부 이미지는 직접 보이는 대로만 답한다. 이미지를 열어보려고 fs_read 를 부르지 않는다."). `goal_mode` 면 `GOAL_MODE_NOTE`:
  ```
  ## 자율 목표 모드
  지금은 사용자 확인 없이 도구를 실행해도 된다(금지 규칙·보호 파일·월 한도는 그대로 차단).
  목표가 실제로 달성될 때까지 계획→실행→검증을 반복하고, 검증이 끝났을 때만 respond 로 최종 보고한다.
  남은 턴: N · 남은 시간: M분 · 이번 달 사용률: P% (한도 ₩C)
  같은 도구를 같은 인자로 반복하지 않는다. 막히면 지어내지 말고 무엇이 막혔는지 보고한다.
  ```
- **자율 목표 실행**: `execute_run` 시작 때 run 이 `goal_mode` 면 (cron 주입부 바로 옆에서) `cfg["goal_mode"]=True`, `cfg["mode"]="autonomy"`, `cfg["run_budget_seconds"]=goals.max_minutes*60`, `cfg["cron"]` 아님. cron 전용 분기(`if cfg.get("cron")`) 중 **승인 없이 거부**와 **ask_user 처리**는 `cron` 만 유지(자율 목표는 대화형이라 ask_user 는 질문 카드 대기·재개), `_needs_verify_nudge`·가이던스는 그대로.
  - 매 스텝 시작 전 월 한도 확인: `usage.usage_summary(conn).budget.used_pct is not None and used_pct >= 100` → `_finish(conn, run_id, "failed", "budget_exceeded", error="이번 달 사용 한도(₩C)를 넘어 자율 목표 모드를 멈췄어요 — 설정에서 한도를 늘리거나 다음 달에 다시 시도해 주세요.")`.
  - 루프 종료 시 `max_steps_exceeded` 문구: goal_mode 면 "자율 목표 모드가 최대 턴(N)을 다 써서 멈췄어요. 목표를 더 잘게 나눠 다시 시도해 주세요." / `run_budget_exceeded`: "자율 목표 모드 최대 시간(M분)을 넘어 멈췄어요."
  - 승인이 필요한 도구 호출(보호 파일 쓰기·삭제 등): autonomy 이므로 기존 `VERDICT_ASK` 처리에서 approval 행을 만들지 않고 denied + error + 관찰 "자율 목표 모드에서 승인이 필요한 도구는 실행할 수 없어요…"(cron M3-5 코드와 같은 헬퍼로 통합).
  - `ask_user`: 기존 `waiting_input` + question 이벤트 그대로(답이 오면 기존 재개 경로). 재개 때도 `goal_mode`·예산 유지되도록 `runs.goal_mode` 기준으로 cfg 재구성.
  - `runs` 상태 이벤트: 기존 `step` 이벤트의 `step_no` 로 진행 표시; UI 상태 줄은 `/api/runs/{id}` 폴링(현재 attachRun 폴링) 의 `step_no`·`max_steps` + 시작 시각으로 계산(서버 추가 API 불필요 — `GET /api/runs/{id}` 에 `goal_mode`, `max_steps`, `started_at`(runs.created_at 재사용) 추가).
- 압축·제목·기억 검색은 DB `content` 만 사용(이미지 전용이면 `(이미지 N장)`, 첨부 파일만 있으면 `(파일 N개)` 로 대체).

## 파트 G. 로컬 LLM 자동 감지 (`core/local_runtime.py` 신규, `api/routes_local.py` 신규)

- `probe_ports(ports) -> list[dict]` — 각 포트에 `http://127.0.0.1:<port>` 만 시도(응답의 어떤 주소도 신뢰하지 않음), 타임아웃 0.6s, 동시 시도(ThreadPoolExecutor 4).
  - Ollama: `GET /api/tags` → `{"models":[{"name":"llama3:8b",…}]}` → `kind:"ollama", name:"Ollama", base_url:"http://127.0.0.1:11434/v1", models:[...]`.
  - 그 외(또는 Ollama 도 OpenAI 호환 `/v1/models` 가능): `GET /v1/models` → `{"data":[{"id":...}]}`. 포트 1234 면 name "LM Studio", 8000 "로컬 OpenAI 호환 서버", 그 외 "로컬 AI 서버".
  - 모델 목록 0개거나 응답 형식 안 맞으면 미감지. 결과 캐시 `local_runtime.last_probe` = `{at, servers:[…]}`.
- 시작 시: `create_app` 부트스트랩에서 `local_runtime.enabled` 면 `local_runtime.start_probe_async(settings)`(데몬 스레드 1회, 실패 무시 — 앱 기동 지연 0). 테스트는 `Settings.local_runtime_enabled`(=false, conftest) 로 끔.
- API: `GET /api/local/probe` → 캐시(없으면 probe 실행) `{enabled, at, servers:[{kind, name, base_url, models:[id…], count}]}`; `POST /api/local/probe` → 즉시 재감지; `POST /api/local/use` `{base_url, models:[…]}` → `base_url` 은 loopback+port 만 허용(검증), `providers.local.base_url` 설정, `providers.local.models_cache` = `{"at": now, "models":[{"id":…, "extra":{}}]}` 채움, `local` 공급자가 빈 모델이면 `llm.primary_model` 이 비어 있을 때만 첫 모델로 지정(사용자 모델 덮어쓰지 않음) — 응답 `{ok, provider:"local", base_url, count}`.
- UI(설정 › AI 연결 '내 PC' 카드): 자동 감지 블록 — "자동 감지" 토글(`local_runtime.enabled`), 감지 포트 입력(`local_runtime.detect_ports`), [다시 감지] 버튼, 결과 목록(● Ollama · http://127.0.0.1:11434 · 모델 3개 [사용]) 또는 "실행 중인 로컬 AI 서버를 찾지 못했어요…" 안내. [사용] 누르면 `POST /api/local/use` → 연결 테스트 자동 실행 → 모델 드롭다운에 감지 모델 표시.
- 주의: 이 개발 PC 에 Ollama/LM Studio 없음 → 테스트는 인프로세스 가짜 HTTP 서버, 브라우저 실측은 스크래치용 가짜 Ollama(11434) 서버를 잠깐 띄워 확인 후 종료.

## 파트 H. 업데이트 확인 (`core/updates.py` 신규, `api/routes_updates.py` 신규)

- `parse_version("v0.2.0") -> (0,2,0)` (숫자 3개, 없으면 패딩; 비교 불가면 None), `is_newer(latest, current) -> bool`.
- `check_for_update(conn, settings, *, force=False) -> dict` — `updates.check` 꺼짐/`updates.repo` 빈 값 → `{configured:false, has_update:false, current:APP_VERSION, message:"배포 저장소가 아직 설정되지 않았어요"}` (네트워크 없음). 캐시 `updates.last_check` 가 24h 이내 & not force 면 그대로 반환. `urllib.request` GET `https://api.github.com/repos/{repo}/releases/latest` (headers: `Accept: application/vnd.github+json`, `User-Agent: Broccoli/{APP_VERSION}`, timeout 8s) → `tag_name`, `html_url`, `name`, `published_at`, `body[:500]`. latest > APP_VERSION → `has_update:true`. 404 → "저장소를 찾을 수 없어요 — updates.repo 값을 확인해 주세요"; 네트워크 오류 → "업데이트를 확인하지 못했어요 — 인터넷 연결을 확인해 주세요"(마지막 성공 캐시는 유지, `error` 필드만). 결과를 `updates.last_check` 에 저장.
- 시작 시: `updates.check` true & repo 있음 → `start_check_async(settings)`(데몬 스레드, 하루 1회 = 캐시 TTL). 실패 무시.
- API: `GET /api/updates` → 캐시(없으면 check 실행); `POST /api/updates/check` → force=True. 응답 `{configured, current, latest, has_update, url, name, published_at, notes, checked_at, error, message}`.
- UI: 설정 맨 아래 **'앱 정보'** 패널(현재 버전 `0.1.0` · [업데이트 확인] · 결과 줄: "최신 버전이에요(v0.1.0)" / "새 버전 vX.Y.Z 가 나왔어요" + [릴리스 페이지 주소 표시 + 복사 버튼] / 오류 안내) + `updates.repo` 입력란(placeholder `예: owner/repo`) + `updates.check` 토글. 새 버전이 있으면 사이드바 **설정** 메뉴에 작은 점 배지(`#nav-update-dot`) — `app.js` 시작 시 `GET /api/updates` 로 판단(실패 조용히). 자동 다운로드·설치 없음.

## 파트 I. 설정 (`api/routes_settings.py`, `web/settings.js`)

- D14 표의 14키를 `USER_SETTING_KEYS` 에 추가(90→104), 정수 키는 `INT_SETTING_KEYS`, 부울 키는 기존 불리언 집합, enum(`llm.reasoning_level`, `agent.image_input_mode`)·`updates.repo` 정규식·`local_runtime.detect_ports` 파서를 `put_settings` 검증 분기에 추가. 422 문구는 한국어.
- `settings.js`: AI 연결 카드 아래 "이미지·파일" 소제목(모드 select·정수 5개·모델 비전 지원 배지 3종 상태), 자율 목표 2키(에이전트 섹션 또는 새 소제목), '앱 정보' 패널(업데이트). 기존 `#m34-section` 처럼 섹션별 렌더 함수 추가.

## 파트 J. 화면 (`web/index.html`, `web/chat.js`, `web/style.css`, `web/settings.js`, `phosphor-sprite.svg`)

- **컴포저 도구 줄**(파트 A): `추론: 자동` 칩 → 팝오버(슬라이더 6단계, 라벨, 지원 안내 "이 모델은 추론 강도 조절을 지원하지 않아 자동으로 생략돼요" — `support=="unsupported"` 일 때), `첨부` 칩 → 파일 선택(이미지+파일, multiple, accept 는 이미지 + 텍스트/PDF/오피스 확장자), `자율 목표` 칩(켜짐 상태 강조). 슬라이더 변경 시 즉시 `PUT /api/settings {llm.reasoning_level}` (debounce 300ms) + 다음 전송 body `reasoning` 에 반영.
- **첨부 흐름**: `paste`(입력창·document, clipboard image → 업로드; 텍스트는 기본 동작), `dragover/drop`(.view 영역, 이미지·파일), 버튼 → `#file-input`. 각 파일: (이미지) canvas 리사이즈·PNG→WebP 인코딩 → `POST /api/attachments` → chips 추가(썸네일·이름·크기·`×`, 업로드 중 스피너·실패 시 `다시` 표시). 파일은 원본 그대로 `POST /api/attachments` (Content-Type 힌트). chips 는 컴포저 위 absolute(위→아래로 최신 1줄, 5개 초과 시 스크롤). 이미지 장수/파일 개수/용량 초과는 업로드 전에 막고 토스트 안내.
- **전송**: `onSubmit` — 텍스트 또는 업로드 완료된 첨부가 있으면 진행(업로드 중이면 기다림 표시). body `{content, attachment_ids:[…], reasoning, goal_mode: goalModeOn}`. 낙관적 말풍선에 썸네일/파일 카드 표시, 실패 시 노트 + 칩 복원. 전송 성공 시 chips·goalModeOn 해제(자율 목표는 1회성, D13).
- **말풍선**: `.msg.user .att-grid`(이미지 썸네일 최대 높이 180px, 2열, 클릭 → 전체 화면 라이트박스) + `.att-files`(파일 카드: 아이콘 `ph-file-text`, 이름, `12.3KB · 8,210자`, 클릭 → 원본 다운로드). blob URL 은 Bearer fetch 로 만들고 화면 전환·제거 시 revoke(토큰 URL 노출 금지). 이미지 전용 메시지는 빈 텍스트 문단 생략.
- **자율 목표 모달**: `#goal-modal` — 제목 "자율 목표 모드로 실행할까요?", 본문(승인 없이 도구 실행·최대 N턴·최대 M분·비용 주의 + 이번 달 사용률/한도), 체크 없이 [취소][켜기]. 켜면 컴포저 위 상태 줄 표시(실행 중: `자율 목표 · 7/20턴 · 03:12 / 30:00`, 끝나면 사라짐). 경고 문구·수치는 `composer.goal` 값으로 채움.
- **CSS**: `.composer-tools`, `.tool-chip`, `.reasoning-pop`, `.range`, `.attach-chips`, `.attach-chip`, `.att-grid`, `.att-files`, `.lightbox`, `.goal-modal`, `.goal-status`, `.nav-dot` — 색·반경 전부 `var(--…)` 토큰만. 하단 블러(`--bottom-dock-h` 70px) 실측 회귀 확인.
- **아이콘 추가**: `ph-image`, `ph-paperclip`, `ph-target` (+ 필요 시 `ph-circle-notch` 회전은 있음).

## 파트 K. 내보내기·유지보수·마이그레이션 (`core/backup.py`, `core/maintenance.py`, `db/migrate.py`, `db/schema.sql`, `config.py`)

- 스키마 v9:
  ```sql
  CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY, session_id TEXT REFERENCES sessions(id) ON DELETE CASCADE,
    message_id TEXT REFERENCES messages(id) ON DELETE CASCADE, kind TEXT NOT NULL CHECK (kind IN ('image','file')),
    filename TEXT NOT NULL DEFAULT '', mime TEXT NOT NULL, bytes INTEGER NOT NULL,
    width INTEGER NOT NULL DEFAULT 0, height INTEGER NOT NULL DEFAULT 0, sha256 TEXT NOT NULL DEFAULT '',
    text_content TEXT, chars INTEGER NOT NULL DEFAULT 0, truncated INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL);
  CREATE INDEX IF NOT EXISTS idx_attachments_session ON attachments(session_id, created_at);
  CREATE INDEX IF NOT EXISTS idx_attachments_message ON attachments(message_id);
  ALTER TABLE runs ADD COLUMN reasoning_level TEXT;
  ALTER TABLE runs ADD COLUMN goal_mode INTEGER NOT NULL DEFAULT 0;
  ```
  `SCHEMA_VERSION=9`. v8→v9 백업 후 적용(기존 `_migrate_to_v8` 패턴). 기존 테스트 기대값(`test_db`·`test_kb`·`test_web` '스키마 v8' 문자열·설정 스냅샷) 갱신.
- `repo.py`: `add_attachment`, `get_attachment`, `list_attachments`, `attachments_for_messages`, `bind_attachments`, `delete_attachments_for_session`, `delete_pending_older_than`; `runs` select/insert 에 `reasoning_level`, `goal_mode` 추가(`create_run` kwargs).
- `export_session_markdown`: 이미지 `![image](attachments/<id>.<ext>)`, 파일 `[첨부: name](attachments/<id>.<ext>)`. `export_session_zip`: 첨부 파일 동봉 + `manifest.attachment_count`. 기존 zip 테스트 확장.
- 세션 삭제 시 파일 삭제. `maintenance.startup` 에서 `attachments.cleanup(settings, conn)` 호출(고아·만료 업로드 정리).
- `GET /api/runs/{run_id}` 응답에 `goal_mode`, `max_steps`, `created_at` 추가(UI 상태 줄 계산용).

## 파트 L. 테스트 계획 (예상 +48~56 → 약 346~354 passed)

신규 `tests/test_m3_7_*.py` (파트별 분할: `test_m3_7_reasoning.py`·`test_m3_7_attachments.py`·`test_m3_7_local.py`·`test_m3_7_updates.py`·`test_m3_7_goal.py`) + `test_db` 마이그레이션 + `test_web` 가드.

**추론 (≈10)**: 6단계 라벨·enum 검증 422 / `apply_to_openai_body` 매핑표 전 레벨·auto 생략 / `apply_to_anthropic_body` budget·`max_tokens=budget+4096`·auto 생략 / OpenAI 호환 요청 body 에 `reasoning_effort` 포함(가짜 공급자 캡처)·auto 면 키 없음 / Anthropic body 에 `thinking` 포함·budget×max_tokens / 400 파라미터 오류 → 다운그레이드 재시도 성공 / 400 반복 → 생략 호출 + notice + `reasoning_dropped` / runner 가 notice 이벤트 기록 + `llm.reasoning_unsupported` 저장 → 다음 호출엔 파라미터 없음 / run `reasoning_level` 이 POST body 값으로 저장되고 스텝 전체에 적용 / 모델 힌트 supported·unsupported·unknown + `composer.reasoning.support` 계산.

**첨부 (≈20)**: 업로드 PNG → 200·kind image·파일 존재·dims / 매직바이트 불일치(가짜 PNG) 422 / SVG·HTML·실행파일 바이너리 422 / 장당 10MB 초과·이미지 4장 초과 422 / 파일 20MB 초과·5개 초과 422 / 텍스트 UTF-8·CP949 디코드 / PDF(pypdf 로 만든 최소 PDF, 또는 `reportlab` 없이 손수 만든 PDF 바이트) 텍스트 추출 / 스캔(텍스트 없는) PDF → chars 0 + notice / DOCX(zip+xml)·XLSX·PPTX 추출 / 파일당 20,000자 절단 + truncated + "(나머지 생략)" / 메시지 POST 바인딩·응답 attachments·GET messages attachments 배열 / 이미지 전용 메시지 허용·제목·goal / 텍스트·첨부 없음 422 / 미바인딩·만료 id 422 / `GET /api/attachments/{id}` 인증 401·nosniff·download 헤더·404 / 세션 삭제 → 파일·행 제거 / `cleanup` 만료 업로드·고아 파일·깨진 행 정리 / OpenAI 변환 `image_url` data URL 순서 / Anthropic `image` base64 블록 / replay 3개 초과 시 오래된 이미지 생략 문구 / 파일 텍스트 블록 주입·비전 미지원 모델 이미지 시 오류 번역 문구 / zip 내보내기 첨부 동봉.

**로컬 (≈7)**: 포트 문자열 파서·검증(잘못된 포트 422·최대 8개) / 가짜 Ollama HTTP 서버(`/api/tags`) 감지 → kind·name·base_url·models / 가짜 `/v1/models` 서버(LM Studio) 감지 / 닫힌 포트 → 빈 목록 / 비루프백 주소 무시 / `POST /api/local/use` → base_url 설정·models_cache 채움·첫 모델은 빈 경우에만 지정 / `local_runtime.enabled=false` 면 probe 안 함·빈 결과 / UI 가드.

**업데이트 (≈7)**: `parse_version`·`is_newer` 케이스(접두 v, 같은 버전, 낮은 버전, 이상한 문자열) / repo 빈 값 → configured false·네트워크 호출 0 / 가짜 GitHub 응답(최신 > 현재) → has_update·url·notes 캐시 저장 / 최신 == 현재 → has_update false / 404 → 한국어 안내·error 기록 / 네트워크 예외 → 안내·마지막 캐시 유지 / 24h 캐시 재사용(force 시 재조회) / `POST /api/updates/check` 강제 / `updates.repo` 형식 422.

**자율 목표 (≈10)**: `goals.max_turns`·`goals.max_minutes` 검증 422 / goal_mode POST → run `goal_mode=1`·`max_steps=goals.max_turns`·`reasoning_level` 저장 / 월 한도 100% → 422 문구 / 진행 중 월 한도 초과 → `failed/budget_exceeded` 문구 / 턴 소진 → `failed/max_steps_exceeded` 자율 모드 문구 / 시간 초과 → `run_budget_exceeded` 자율 모드 문구 / fake_llm 으로 autonomy 실행: 승인 카드(approval 행) 0, 보호 파일 쓰기·`approvals.deny` 대상은 `denied`+error, 파일 보존 / `ask_user` → waiting_input + question 이벤트, 답으로 재개해도 goal_mode·잔여 예산 유지 / 시스템 프롬프트에 `GOAL_MODE_NOTE`(남은 턴·시간·사용률) 포함·일반 run 엔 없음 / `GET /api/runs/{id}` 에 goal_mode·max_steps·created_at.

**DB·UI (≈6)**: v8→v9 마이그레이션(백업·attachments 테이블·runs 컬럼 2개·기존 데이터 보존·멱등, `test_db` +1~2) / `test_kb`·`test_web` 스키마 v9 기대값 / `test_web` UI 가드(composer-tools·btn-reasoning·reasoning-pop·btn-attach·file-input·btn-goal·goal-modal·attach-chips·att-grid·att-files·lightbox·goal-status·ph-image/paperclip/target·settings '이미지·파일'·'앱 정보'·'자동 감지'·nav-dot).
- 회귀: 전체 `uv run pytest -p no:warnings`.

## 파트 M. 실측 계획 (8783 · 실제 공급자 · 브라우저 1603×676)

1. 앱 재시작 → v8→v9 마이그레이션(백업 파일 생성·`/api/health` 이상 없음·기존 대화 그대로).
2. **추론 슬라이더**: 팝오버 열기 → 6단계 라벨·모델 지원 안내 확인 → '높음' 선택 후 실제 eco 모델로 메시지 1회 (`reasoning_effort` 통과/자동 생략 notice 어느 쪽이든 UI·DB `runs.reasoning_level`·`llm_usage` 기록 확인, 실패한 이유가 원문으로 남는지 확인).
3. **이미지**: Playwright 로 `비밀 코드 4821` 큰 글씨 PNG 생성 → 파일 선택 첨부 → chip·라이트박스 → 전송 → 답변에 4821 등장 확인. `paste`/`drop` 이벤트는 JS 디스패치로 chip 생성 확인. (게이트웨이가 eco 모델의 `image_url` 을 거부하면 notice 문구·모델 전환 안내가 뜨는지 기록하고 D6-B 전환 여부를 사용자에게 질문.)
4. **파일**: `.md`(한글) · `.docx`(zip+xml 로 생성) · PDF(Chromium `Page.printToPDF` 로 생성) 첨부 → 전송 → 모델이 내용을 근거로 답하는지 확인. 20MB/형식 초과 422 토스트 확인.
5. **로컬 감지**: 스크래치에 가짜 Ollama HTTP 서버(11434) 띄움 → 설정 '내 PC' [다시 감지] → "Ollama · 11434 · 모델 N개" → [사용] → 모델 드롭다운 반영 → 서버 끄고 다시 감지 → "찾지 못했어요".
6. **업데이트**: `updates.repo` 에 임시로 공개 릴리스 저장소(예: `cli/cli`) 저장 → [지금 확인] → 새 버전 안내·설정 메뉴 점 배지 확인 → 원래 빈 값으로 복원("배포 저장소 미설정" 안내). (실제 브로콜리 배포 저장소는 아직 없음 — 주소는 사용자 지정)
7. **자율 목표**: (a) 월 한도를 1원으로 임시 설정 → 모달 확인 후 전송 → 422 한도 안내 확인 → 한도 복원. (b) fake 공급자 시나리오 or 실제 eco 로 짧은 목표("사용자 홈의 .md 파일 개수 세서 보고") → 경고 모달 → 자동 실행(승인 카드 0) → 상태 줄(턴·시간) → 완료 → 토글 자동 꺼짐. (c) `goals.max_turns` 3 으로 낮춰 다중 스텝 목표 → 턴 소진 중지 문구 확인.
8. 새로고침 후 말풍선 썸네일·파일 카드·다운로드, 세션 zip 내보내기(첨부 동봉) 확인. 스크린샷 `docs/screenshots/m3-7-reasoning.png` · `m3-7-attach.png` · `m3-7-files.png` · `m3-7-local.png` · `m3-7-update.png` · `m3-7-goal.png` 커밋. 최종 `docs/PROGRESS.md` M3-7 절 + 커밋 `M3-7: … + 테스트 N개(NNN passed)`.

## 예상 규모·일정

- 2~2.5일(추론 0.3 · 첨부 0.9 · 로컬 0.3 · 업데이트 0.2 · 자율 목표 0.5 · 테스트·실측 0.4). 변경 파일 약 28~34개, 신규 `llm/reasoning.py`·`core/attachments.py`·`core/local_runtime.py`·`core/updates.py`·`api/routes_local.py`·`api/routes_updates.py`(+ 필요 시 `api/routes_attachments.py`)·테스트 5파일.

## 리스크·주의

1. **게이트웨이·모델별 reasoning 파라미터 차이**: `xhigh`/`max` 값이 거부될 수 있음 → 다운그레이드 폴백·자동 생략·학습 캐시로 "에러 없음" 보장. Anthropic `thinking` 은 `budget_tokens < max_tokens` 제약을 어댑터가 보정.
2. **eco 모델의 이미지 통과 여부 미확정**: 실측 3에서 판명. 거부 시 D6-B(보조 비전 모델 위임) 전환 여부를 사용자에게 질문.
3. **추론 토큰 비용**: thinking·reasoning 토큰은 completion 으로 과금 — 자율 목표 경고 모달과 월 한도 안전장치가 1차 방어. 슬라이더 '울트라/맥스'는 비용 안내 툴팁.
4. **대용량 파일**: 업로드 20MB·추출 20,000자/파일·총 40,000자 상한으로 프롬프트 폭주 방지. base64 재전송은 이미지만(≤256KB×4).
5. **저장·정리**: 미전송 업로드 24h 만료·고아 파일 정리, 세션 삭제 시 파일 삭제, 원본 파일명은 저장 경로에 미사용. 첨부 `GET` 은 인증 필수·`nosniff`·SVG 거부.
6. **자율 목표 사고**: autonomy 고정이라 승인 카드가 없으므로 `approvals.deny`·보호 파일·월 한도·턴/시간 상한이 유일한 방어선 — cron 과 같은 deny 코드 경로를 공유해 누락 없이. 토글 1회성 + 경고 모달로 오발동 방지.
7. **레거시 호환**: `provider.chat(..., reasoning=None)` 기본값으로 기존 호출자·테스트 영향 없음. 스키마는 추가 컬럼·새 테이블만(기존 행 보존). 스키마 기대값 갱신 4곳.
8. **하단 블러 레이아웃**: 컴포저 도구 줄·chips·상태 줄이 `--bottom-dock-h`(70px)를 침범하면 7차까지 맞춘 블러가 무너짐 — 팝오버·chips 는 absolute, 실측 회귀 필수.
9. **설정 키 90→104**: `test_web` 설정 스냅샷·`routes_settings` 테스트가 키 개수를 단언하면 갱신.

## 아웃 오브 스코프

- 음성 TTS/STT, 코드 실행 커널, `tool_search`, 셸 훅.
- 추론 과정(thinking) 본문 화면 표시·`display.show_reasoning`, 모델별 추론 강도 오버라이드(`agent.reasoning_overrides`).
- 이미지 생성·편집, 카메라, GIF 애니메이션 인식(첫 프레임).
- 로컬 서버 자동 설치·자동 실행(감지·연결만), 원격(비루프백) 서버 탐색.
- 업데이트 자동 다운로드·자동 설치·사전 백업(`pre_update_backup`) — 확인·안내·복사만.
- 자율 목표의 여러 run 이어달리기·`goals.max_turns 250`(헤르메스 값) — 단일 run·20턴 기본.
- 헤르메스 기본 스킬 39개 번들(M4-1 로 예약 유지), M4 이후 자잘(타이핑 지연 등).

## 승인 요청

**D1~D14 를 모두 A안**으로 진행해도 될까요? 바꿀 항목은 번호와 함께 적어 주세요.
(예: "D12 는 B안(여러 run 이어달리기)으로", "D14 중 attachments.max_file_mb 는 10 으로", "D11 기본 repo 는 `ooo/ooo` 로")
