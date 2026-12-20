# 브로콜리(Broccoli) v0.5.5 성능·토큰 효율 개선 계획서

## 핵심 원칙 (주의사항)
1. **JSON 플래너 구조 유지 (`native tool calling` 전면 교체 금지)**
   - 로컬(Ollama)·무료 모델 호환성과 기존 730개 테스트·승인/실시간 출력 안정성을 지키기 위해 `{"action": "respond" / "tool"}` JSON 구조는 그대로 유지한다.
   - 대신 `max_tokens` 상향으로 긴 답변 잘림(`빈 응답 3회`) 문제를 해결한다.
2. **단계별 검증**: 각 Step이 끝날 때마다 `uv run pytest -q` 전체 회귀 테스트 + 신규 단위 테스트 통과를 확인한 뒤 커밋한다.

---

## Step 1. 프롬프트 캐시 구조 개편 + Claude `max_tokens` 상향 (최우선)
- **목표**: 매 스텝 24~40KB 시스템 프롬프트 정가 재전송(캐시 0%) 해결 + 긴 답변 잘림 버그 제거
- **수정 대상**:
  1. `core/prompts.py`
     - 시스템 프롬프트 앞부분을 **정적 영역**(규칙·가이던스·SOUL·도구 카탈로그)으로 고정하고, **동적 영역**(현재 시각 `now`, 목표, `steps_summary`, 남은 스텝)을 맨 뒤로 이동한다.
     - OpenAI·DeepSeek·Gemini의 자동 prefix 캐시가 매 분/매 턴 무효화되지 않도록 유지한다.
  2. `llm/anthropic.py`
     - `system` 필드를 블록 배열로 바꾸고 정적 영역에 `cache_control: {"type": "ephemeral"}`를 적용한다.
     - 응답 usage에서 `cache_read_input_tokens`를 읽어 캐시 히트율을 계측한다.
     - `DEFAULT_MAX_TOKENS`를 `1024`에서 `4096~8192`로 상향해 한국어 1,500자 이상 답변·스킬 생성 시 JSON 중간 잘림(`빈 응답 3회` 실패)을 방지한다.
  3. `core/runner.py`: 위 프롬프트 조립 순서 변경에 맞춰 호출부 정합성 유지.
- **검증**: 기존 회귀 테스트 + 프롬프트 정적 prefix 불변/캐시 블록/Anthropic max_tokens 테스트 통과.

---

## Step 2. 커넥션 재사용 & 스트리밍 지연 단축 (체감 속도 개선)
- **목표**: "글자가 ~1초마다 툭툭 끊겨 나오는" 현상 제거 및 스텝 간 통신 지연 축소
- **수정 대상**:
  1. `llm/openai_compat.py`, `llm/anthropic.py`
     - 매 호출마다 새 TCP+TLS 연결을 여는 `urllib.request.urlopen` 대신 공유 `httpx.Client`(keep-alive · HTTP/2 지원)로 교체해 핸드셰이크 지연을 제거한다.
  2. `core/runner.py`
     - 워커 스레드의 `120ms` 폴링 배칭을 `queue.get` 기반으로 즉시 전달(취소 워치독 분리)로 개선한다.
     - `streaming.edit_interval` 기본값을 `0.8초` → `0.08~0.15초`로 단축한다.
  3. `api/routes_chat.py` & `core/planner.py`
     - SSE 루프의 150ms 동기 SQLite 폴링 부하를 줄인다(50ms 수준 또는 이벤트 기반).
     - `partial_respond_text`가 토큰 조각마다 전체 버퍼를 O(n²)로 재스캔하지 않고 마지막 인덱스부터 이어 파싱하도록 고친다.
- **검증**: 스트리밍 응답·취소(abort)·SSE 재연결 테스트 통과.

---

## Step 3. 긴 도구 인자 요약 치환 + 부가 LLM 호출 게이트 (429 한도 보호)
- **목표**: 컨텍스트 비대화 방지 및 단순 대화 시 백그라운드 LLM 낭비(무료 API 429) 차단
- **수정 대상**:
  1. `core/runner.py` (`_append_step` 등)
     - `fs_write` 등 500자를 넘는 긴 도구 인자(`args`)는 DB 원본에만 보관하고, 이후 스텝 컨텍스트에 실리는 `plan_json`에서는 `<N자 생략 · sha1:...>` 형태로 요약 치환해 중복 재전송을 막는다.
  2. `core/reflection.py`
     - 매 대화 완료마다 무조건 돌던 `_extract_memory`에 하드 게이트(최소 대화 턴/의미 있는 정보 후보 존재 시만 실행)를 추가하고, `_extract_skill`도 도구 3회 이상·새 절차 신호일 때만 실행되게 제한한다.
  3. `core/compression.py` & `core/kb.py`
     - 대화 압축 실패 시 최대 1회만 재시도(기존 3회)하도록 줄인다.
     - KB(내 자료) 임베딩 검색은 키워드(FTS) 히트 등 필요할 때만 호출하도록 게이트를 둔다.
- **검증**: 기억/스킬 추출 게이트 테스트, `fs_write` 후 후속 턴 컨텍스트 크기 감소 확인, 전체 테스트 통과.
