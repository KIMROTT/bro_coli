# 진행 기록 (PROGRESS)

> 2026-12-15 ~ 2026-12-17 개발 기록.
> 기준 문서: `docs/00-master-spec-v1.7.md` (M1~M3 원문 + §19 M4 기본 스킬 + §20 M5-1 폴더 정리 비서 + §21 M5-2 내 PC 브라우저 연동 + §22 M5-3 한글(.hwpx) 공문서·양식 비서)

## 한눈에

| 마일스톤 | 상태 | 대표 커밋 | 완료 시점 테스트 |
|---|---|---|---|
| M1-1~M1-4 + 화면 연결 (로컬 서버·토큰·BYOK 금고·루프·도구 8종·기억/성격/스킬·온보딩) | ✅ 완료 | `da14296`·`8a80222`·`4aefcea`·`72cbcb9` | 102 |
| M2-1~M2-8 (내 자료 KB·http_request·보조 모델·체크포인트/압축·스킬 버전/실패 보강·검색/백업·첫 실행 마법사·포터블 EXE·MCP) | ✅ 완료 | `908a002`…`3fd0b48` | 185 |
| M3-1~M3-11 + M3-6.1 (Hermes 감사 이식 — 루프 안전·보안 세분화·큐레이터/스트리밍·모델/도구 확장·예약 cron·승인 마찰·추론/이미지/파일/로컬 LLM/업데이트/자율 목표·스킬 향상 노트·예약 UI 개편·pricing·타이핑 지연/표시 개선) | ✅ 완료 | `083ecb9`…`308e20f` | 385 |
| M4-1 Hermes 기본 스킬 39개 번들(첫 실행 시드·편집 보존·되돌리기·기본 섹션/배지·큐레이터 제외·인덱스 60) | ✅ 완료 | `7550628` | 392 |
| M4-2 Hermes 감사 S급 잔여 6종(quick_commands·paste_collapse·tool_progress_grouping+재생·turn_summary·tool_preview_length·bell_on_complete) | ✅ 완료 | `525da28` | 399 |
| M4-3 기본 스킬 39개 한국어 정본 + 원문 동봉 파일 선별(14개 스킬·82파일·299KB) + 매니페스트 v2·스킬 파일 24KB 상한 | ✅ 완료 | 이번 커밋 | **407** |
| M4-4 전역 속도 개선(실행 단위 중복 차단·읽기/검색 병렬 `tool_batch`·단순 질문/경로 프롬프트 지침·maps 한국 대중교통 예외·번들 v3) | ✅ 완료 | 이번 커밋 | **414** |
| M4-5 일반 사용자/개발자 모드 분리(118키 분류·`ui.mode`·42키 자동 폼·예약 고급) + API 입력 `?` 도움말 팝업(온보딩·설정 공통·6개 공급자) | ✅ 완료 | 이번 커밋 | **421** |
| M4-6 설정 홈 = 세부 설정 목록(카테고리 카드) + 항목별 설정 팝업 편집 · 개발자 고급 값 그룹 접기·검색 정리 · 시작 마법사 화면 모드 소개·선택 | ✅ 완료 | 이번 커밋 | **424** |
| M4-7 설정 팝업 상단 블러 가림·제목 잘림 수정 · 고급 값 개수 배지 정렬 · 예제/코드 폰트 적용 · 시작 마법사 1단계 모드 선택 + 일반 모드 API 안내 박스 | ✅ 완료 | 이번 커밋 | **425** |
| M4-9 M4-8 캐시 우회 되돌림 · 온보딩 AI 단계 순서 교체(보안 안내→API 안내 박스) · 중복 `? API 도움말` 제거 · 개발자 토글 색상 즉시 반영 · 온보딩 설정 재조회 폴백 · 개발용 고정 토큰(`HERMES_KR_TOKEN`) | ✅ 완료 | 이번 커밋 | **425** |
| M4-10 브로콜리 캐릭터 이미지 전부 제거(브랜드·빈 채팅·메시지 아바타·온보딩·파비콘·web/assets) · 텍스트 정렬 보정 · 앱 아이콘은 문자 B로 대체 | ✅ 완료 | `742f05f` | **425** |
| M4-11 사이드바 대화 목록 상대 시간(`방금`/`N분`/`N시간`/`N일`/7일 이상 `M/D`)·hover 시 편집/삭제 아이콘 교체(겹침 없음)·30초 자동 갱신 · 비입력 요소 `caret-color: transparent` · UI 컨트롤 `user-select: none`(채팅·코드 선택 유지) | ✅ 완료 | `0f931c2` | **428** |
| M4-12 broccoli 이름 일원화 — DB `broccoli.db`·패키지 `broccoli`·JS `Broccoli*`·환경변수 `BROCCOLI_*`·`.broccoli.md`·번들 38개(옛 `hermes-agent` 제외)·외부 옛 경로 제거 + 기존 DB/백업/환경변수 안전 자동 마이그레이션 | ✅ 완료 | 이번 커밋 | **435** |
| M4-13 디스크 용량·대용량 파일 내장 읽기 도구(`fs_disk_usage`·`fs_large_files`) + 프롬프트의 셸 대신 fs 도구 사용 유도 | ✅ 완료 | 이번 커밋 | **438** |
| M4-14 reflection 기억 엄선(일회성 질문·잡담·대화 이력 하드 필터·빈 결과) + 기존 기억 유사 병합·`update_id` 갱신 | ✅ 완료 | 이번 커밋 | **445** |
| M4-15 전수 감사 수정(H1~H3·M1~M10·L1~L7) + 실전 16종 검증 보완 + 검색·탐색 예산/RAG 문서 목록/단순 계산 도구 금지 | ✅ 완료 | 이번 커밋 | **463** |
| M5-1 차별화 1단계: 윈도우 폴더 정리 비서 — 안전 이동 도구 4종(`fs_mkdir`·`fs_move`·`fs_batch_move`·`fs_plan_organize`) + 승인 카드 1장 + 이동 되돌리기(스키마 v11) + 기본 스킬 `folder-organizer`(39개·번들 v5) | ✅ 완료 | `71a60b9` | **491** |
| M5-2 차별화 2단계: 내 PC 브라우저 연동 — PC 내장 Edge/Chrome 전용 프로필·헤드리스 기본 + 필요할 때만 창 표시·직접 조작 카드, 브라우저 도구 7종(24종), SSRF·위험 조작 가드, 설정 `browser.enabled`(120키) | ✅ 완료 | 이번 커밋 | **522** |
| M5-3 차별화 3단계: 한글(.hwpx) 공문서·양식 비서 — 엔진 python-hwpx-automation 8.3.1 단독, 한글 도구 5종(29종), 검수 8종·행안부 공문 규약, 표준 템플릿 4종 + 기본 스킬 `hwpx-docs`(40개·번들 v6), 승인 카드 1장·원본 보존 | ✅ 완료 | 이번 커밋 | **584** |
| v0.8.0 승인 카드 축소·오류 수정 · 화면 한국화 · 첫 화면 지연 로드 · 45초 소개 영상 | ✅ 완료 | `704a549` | **1091** |
| v0.8.1 PTT 음성 제어 · 한국어 무료 즉시 명령 80종 이상 · AI 화면 조작(Drive) · 말풍선 · 사이드바 개편 · 'API 키' 문구 통일 | ✅ 완료 | 이번 커밋 | **1313** |
| v0.8.2 UX 완성도 개선 · 업데이트 10분 알림 · 마이크 버튼/테스트 · 무료 명령 예제 · Whisper 무음·환각 차단 · 말풍선 리디자인 · Drive 안전 수정 | ✅ 완료 | 이번 커밋 | **1361** |
| v0.8.3 핫픽스 · freefall 우선 라우팅·말줄임표 · PTT 선점 · 탭에서 사이트 열기 · 짧게/작게 문구 분리 · 생각 중 스피너 · 말풍선 초기화·배지 간격/즉시 숨김 | ✅ 완료 | 이번 커밋 | **1398** |
| v0.8.4 음성 인식 개선 · 로컬 Whisper Small/Large(GPU)·GPU 스캔·백그라운드 워밍업 · Drive WebP·좌표 역변환 · 빠른 모델 · 테마 원형 전환 · 단축키 모달 · 연속 스크린샷 복구·Ctrl+L | ✅ 완료 | 이번 커밋 | **1470** |
| v0.8.4.1 핫픽스 · Drive 마지막 빈 응답 실패 수정 · 완료 도구 요약 정상 종료 · 빈 응답 원인 진단 이벤트 | ✅ 완료 | 이번 커밋 | **1472** |
| v0.8.5 v0.8.4.1과 동일 내용 3자리 버전 재릴리스 · v0.8.4 업데이트 알림 호환 | ✅ 완료 | 이번 커밋 | **1472** |
| v0.8.6 긴급 안정화·보안 패치 · 음성·Drive 말풍선 멈춤·오클릭 수정 · PC 전역 락 · Drive 3단계 폴백 · 빈 응답 카운터 초기화 · Whisper 재설치 방지 · 빈 홈 [새 대화 시작하기] · 보안 P0 | ✅ 완료 | 이번 커밋 | **1489** |
| v0.9.0 비동기 음성·화면 조작 개편 — PTT 잠김·pause 충돌·verify 오판 수정 · CommandBus/Utterance/Leases · 단계 말풍선·SSE · 상주 UIA·DOM 우선 · 단골 앱 레시피(YouTube 타임라인·Gmail 작성·최근 문서) · 짧은 확인음 TTS(기본 꺼짐)·부분 인식·상시 모드 무음 0.6초 끝점 | ✅ 완료 | 이번 커밋 | **1575** |
| v0.9.2 보안·안정성 패치 — 파일(fs_read) taint 승인 게이트·출처 표시 · GET/검색 반출 값 검사(tainted 무관) · 응답 형식 이탈(DSML·action 오타·JSON 절단·빈 응답) 관측·1회 복구 · 마스킹 안내 후처리 · 즉시 명령 130개 문구 정합 | ✅ 완료 | 이번 커밋 | **1598** |
| v0.9.4 로고 교체(A. 오디오 파형) — 다크 타일 #0A0F0C + 막대 5개 #22C55E · 앱 아이콘 .ico 9프레임·트레이·파비콘·웹 UI·소개 페이지·공유 배너 일괄 교체 · 16~48px 정수 픽셀 컷 · 락업 3종 | ✅ 완료 | 이번 커밋 | **1614** |
| v0.9.3 속도·알람음·UX 패치 — 단순 스크롤·연속 동작 freefall(좀만 더·맥락) · 반복 꼬리 사이트 열기 즉시 URL · 요청 외 클릭 차단·목표 도달 즉시 종료 · 키보드 연속 3동작 캡처 허용·Drive 관찰 턴 간 제외 · 세션 0개 PTT 조용한 실행 · TTS 제거→로컬 알람음(완료·승인 필요·오류) · 말풍선 너비·"~했어요"체 통일 | ✅ 완료 | 이번 커밋 | **1614** |
| v0.9.1 핫픽스 — 전역 단축키(PTT) 전체 불통 수정(win_hooks 시간 모듈 누락·훅 콜백 예외 삼킴) · 콜백 예외/등록 실패/훅 중단을 상태·파일 로그·UI에 표시 · 단축키 재등록·실제 Windows 훅·실제 마이크 검증 | ✅ 완료 | 이번 커밋 | **1588** |

- **현재 기준선**: 전체 테스트 **1614 passed** (2 skipped, 가짜 공급자·가짜 CDP 서버·네트워크 없음) · DB 스키마 **v13** · 사용자 설정 키 **144개** · 기본 스킬 **43종** · 도구 **45종**(Drive 7종 · 단골 앱 레시피 포함) · 스펙 **v1.7** · 최신 버전 **v0.9.4**.
- **Hermes 감사 이식**: S급 8/8 완료, A급 8/10(A5 `tool_search` 보류·A6 쉘 훅 제외), B급 6/8(B2 음성·B6 코드 커널 제외).
- **포장 완료(2026-12-17)**: EXE 재포장 + Inno Setup 설치 파일 + 앱 `LICENSE`·`licenses/` 원문 고지 — `dist/Broccoli/` 85.2MB · `Broccoli-portable-0.1.0.zip` 43.5MB · `Broccoli-Setup-0.1.0.exe` 36.4MB(사용자 단위 설치·관리자 권한 불필요·제거 시 데이터 보존·코드 서명 없음 → SmartScreen 경고 가능). 계획서 `docs/plan-packaging.md` (D1~D10 + L1·L2·L3·C1 모두 A).
- 아래의 M1·M2·M3·M4-1·M4-2·M4-3·M4-4·M4-5·M4-6·M4-7·M4-9·M4-10·M4-11·M4-12·M4-13·M4-14 절에 마일스톤별 상세 기록이 이어진다. M4-15 감사 수정·실전 검증 기록은 문서 끝에 추가했다. M5-2 브라우저 연동·M5-1 폴더 정리 비서 기록은 재현 방법 절 바로 앞에 있다.

## M1 완료 인수 조건 체크 (§13)

- [x] 1. 새 설치 상태에서 온보딩만으로 대화 시작 — API 흐름 테스트(`test_onboarding_flow_alone_starts_a_chat`) + 브라우저에서 4단계 마법사로 실제 진행 확인. 로컬 LLM 경로는 가짜 OpenAI 호환 서버(127.0.0.1)로 모델 목록·연결 테스트·대화 통과 (이 PC에 Ollama/LM Studio 없음).
- [x] 2. 파일 조회·웹 검색 승인 없음 / 쓰기·터미널 승인 카드 — 루프 테스트(`fs_read` 무승인, `fs_write` waiting_approval) + 브라우저 승인 카드 실측.
- [x] 3. 승인 거부 시 다른 방법 모색 — `test_loop_reject_does_not_execute_and_replans` (거부 관찰을 모델에 돌려주고 재계획).
- [x] 4. 강제 종료 후 재시작해도 저장 단계부터 이어지고 쓰기 부작용 2회 없음 — `test_crash_restart_resumes_from_saved_step_without_double_write` (승인 직후 재시작 재현, `tool_calls.idempotency_key` 로 이미 성공한 호출은 다시 실행하지 않음).
- [x] 5. 데모 시나리오(도구 2회 이상)에서 스킬 1개 자동 생성·편집 — `test_completed_run_extracts_memory_and_auto_saves_skill` + 브라우저에서 실제 자동 생성·스킬 탭 편집기 열기 확인. '물어보고 저장' 모드에서는 카드(`skill_suggested`)만 띄움(`test_skill_save_mode_ask_only_suggests_candidate`).
- [x] 6. 앱을 껐다 켜도 대화·기억·스킬 유지 — SQLite + `data/MEMORY.md`·`data/SOUL.md`·`data/skills/*.md` 파일. 브라우저 새로고침 후 유지 확인.
- [x] 7. `vault.dat`·로그·DB 에 키 평문 없음 — 기존 `test_vault.py`·`test_api_llm.py` 비밀 검사 통과(이번 변경과 무관하게 유지).
- [x] 8. 핵심 흐름 테스트 네트워크 없이 통과 — 가짜 공급자. DuckDuckGo 검색 파서·본문 추출도 monkeypatch 로 검증.
- [x] 9. (UI) 사이드바 사용량 위젯·'사용량 상세'·토큰 단일 파일·브로콜리/콜리·Phosphor·유리 기능 레이어만 — `test_web.py` 로 강제 + 이번에 수동 테마(라이트/다크/시스템) 추가.

## M1-4에서 만든 것 (백엔드)

| 파일 | 역할 |
|---|---|
| `core/prompts.py` | SOUL 프리셋 4종 원문(부록 A) · 불변 규칙([2]) · JSON 응답 규칙 · `build_system_prompt()` (§부록 C 순서) |
| `core/soul.py` | `SOUL.md` 읽기/쓰기 · 프리셋 적용(고친 내용 있으면 `needs_confirm`) · [기본값으로] · 글자 수 경고(2,000자) |
| `core/memory.py` | `MEMORY.md` + `memory_items`(FTS5 접두 매칭, LIKE 폴백) · 중복(유사도 0.9) 금지 · 민감정보 차단 · pinned · 내보내기/전체삭제 |
| `core/skills.py` | `skills/*.md` 스캔·frontmatter 파싱/직렬화 · 슬러그(한글 유지) · CRUD · `.trash` 삭제 · 8KB 상한 · 인덱스(최대 40개, use_count 순) · 중복 판정 |
| `core/reflection.py` | run 완료 뒤 백그라운드 스레드: 기억 추출(purpose=memory)·스킬 후보(purpose=skill) 가벼운 LLM 1회, 실패 시 1회 재시도, 실패는 무시. 자동 모드 → `skill_saved` 이벤트 / 물어보고 저장 → `skill_suggested` 이벤트 + `skill_candidates` |
| `api/routes_memory.py` | `/api/skills*`, `/api/memory*`, `/api/soul*`, `/api/soul/presets`, `/api/onboarding` |
| `api/app.py` | 시작 시 `SOUL.md`·`MEMORY.md` 기본 파일 생성 + `skills/` 스캔(DB 동기화) |
| `core/runner.py` | 시스템 프롬프트를 prompts 조립(SOUL·기억·스킬 인덱스·지금 상황·허용 폴더·승인 모드·목표)으로 교체, `fs_read("skills/<슬러그>.md")` 시 `skill_used` 이벤트 + use_count+1, 완료 시 reflection 예약 |

## M1 화면 (web/) — 이번에 새로 연결

- `chat.js` — 메시지 말풍선(사용자/AI·복사 버튼), 단계 칩, 승인 카드(요약·인자 미리보기·남은 시간·[취소] 기본 포커스·Esc=취소), 질문 카드(답변→재개), 스킬 저장 노트([보기]→편집기), '물어보고 저장' 제안 카드([저장][무시][내용 보기]), 기억 저장 노트, [중지] 버튼, 오류 노트, SSE 재연결(`Last-Event-ID` 대신 `last_event_id` 쿼리), 완료 후 4.5초 추가 감시(백그라운드 기억·스킬 이벤트 수신).
- `settings.js` — AI 공급자 카드 6종·키 저장/삭제(마스킹만)·서버 주소·연결 테스트·모델 목록 불러오기·1순위/2순위·직접 입력 / 동작: 승인 모드 3택·만료 시간·스킬 저장 방식·테마(시스템/라이트/다크)·허용 폴더·로컬 주소 fetch 허용 / 사용량 상세(기존).
- `memory.js` — 탭 2개: 장기 기억(`MEMORY.md` 편집·글자 수·항목 추가/검색/고정/수정/삭제·내보내기·전체 삭제) / 말투·성격(프리셋 4종·미리보기·편집·저장·[기본값으로 되돌리기]).
- `skills.js` — 목록(정렬 3종·검색·켜짐/꺼짐·자동/직접 배지·버전·사용 횟수), 편집기(이름·설명·트리거·본문/미리보기·저장 안 됨 표시·켜짐/꺼짐·삭제→.trash), 새 스킬.
- `onboarding.js` — 4단계 마법사(공급자+키+연결 테스트 → 모델 → 말투+SOUL 미리보기 → 저장 방식+고지 3줄), [나중에] 탈출구, 설정에서 다시 열기.
- `app.js` — 대화 목록(생성·선택·삭제), 해시 라우터 `#/chat/<id>`·`#/skills/<슬러그>`·`#/memory/<탭>`, 테마 적용(`data-theme`), 온보딩 자동 표시, 리퀴드 글래스 '+' → 새 세션.
- `tokens.css` — 테마 4블록(시스템·수동 다크·수동 라이트) + 컴포넌트 토큰 추가. `style.css` 는 `var(--…)` 만 사용(색 상수 0건 유지).
- Phosphor 스프라이트에 19종 추가(41개 심볼) — 공식 `@phosphor-icons/core@2.1.1` regular SVG에서 추출. (`magnifying-glass` 는 이름에 'glass' 가 들어가 테스트에 걸려 `search` 별칭을 따로 둠)

## 브라우저 실측 (1280×800, 가짜 OpenAI 호환 서버 127.0.0.1:18901)

- 온보딩 1~4단계 진행 → "연결됐어요. 모델 2개를 찾았어요." → 완료 후 사이드바 모델 `model-a`.
- "안녕 콜리!" → 답변 버블 표시, 세션 제목 자동 생성, `#/chat/<id>` 로 주소 갱신.
- 2도구 시나리오: `[1] fs_list`, `[2] fs_search` 칩 → 답변 → "기억에 저장했어요: …" 노트 → "스킬 저장됨 · 프로젝트 폴더 구조 확인 [보기]" 노트 + 토스트.
- 승인 흐름: `fs_write` → 승인 카드(요약·인자 JSON·남은 시간 4:59·해시 앞 12자·[취소] 포커스) → [실행] → 파일 실제 생성 확인 후 삭제.
- `ask_user` 카드 → 답변 전송 → 사용자 말풍선 + 이후 응답 완료.
- 스킬 탭: 자동 생성 스킬 1개, 편집기 로드(필드·미리보기·메타). 기억 탭: MEMORY.md·항목 1건. 성격 탭: 프리셋 4종·편집기·310자. 설정: 사용량 카드/표·공급자 6종·모델 선택·승인 모드/테마 토글(다크 `data-theme=dark` 확인).
- 화면 캡처: `docs/screenshots/m1-{chat,skills,memory,soul,settings,onboarding}.png`

## 이번에 내린 임의 결정 (스펙에 명시 없음 → 기본값, 바꾸고 싶으면 말씀)

| 항목 | 정한 것 | 이유 |
|---|---|---|
| 기본 성격 프리셋 | `friend` (친근한 친구 반말) | 스펙 완료 장면의 말투 예시와 일치 |
| 도구 이름 표기 | 스펙 §5.2 의 `fs_*`·`shell_exec`·`web_search`·`fetch_url` | M1-3 에서 이미 구현 |
| `shell_exec` 자율 모드 | 허용 접두어(`Get-`·`dir`·`ls`·`echo`·`whoami`·`where`·`type `·`python --version`·`python -V`·`uv --version`·`git status`·`git log`)이고 연결·리다이렉트(`;`·`&&`·`||`·`|`·백틱·`$(`·`>`·`<`)가 없을 때만 자동, 아니면 승인 (`policy.DEFAULT_SHELL_PREFIXES`) | 정책 기본값 |
| 승인 만료 하한 | 1초(설정 검증 1~3600초). 화면 선택지는 1·3·5·10분 | 테스트에서 1초 만료 재현 |
| 스킬 자동 생성 조건 | 완료된 run + 성공한 도구 호출 2회 이상 + 중복 아님 | §6.4 |
| 스킬 8KB 상한 | 본문 7,000자 + frontmatter 합쳐 8,192바이트 검사 | §6.4 |
| 기억 자동 저장 | 민감정보(주민번호·카드·계좌·키 모양·비밀번호=)는 원문 검사로 차단 후 저장. `MEMORY.md` 자동 패치는 1,500자 넘으면 건너뜀 | §7.4 |
| 기억 '물어보고 저장' 모드 | 현재는 스킬에만 카드 적용, 기억은 자동 저장 | UI 단순화 — 필요하면 다음에 카드 추가 |
| reflection 끄기 | `Settings.reflection_enabled` (테스트 기본 False, 앱 기본 True) | 기존 루프 테스트가 가짜 LLM 호출 순서에 의존 |
| 테마 | 수동 토글은 `data-theme` 속성, 토큰 파일에 라이트/다크 블록 4개 | CSS 미디어쿼리만으로는 수동 전환 불가 |
| 승인 카드 인자 표시 | `redact` 통과한 인자 JSON 앞 1,400자 | §11.2 |
| 스킬 frontmatter use_count | `fs_read("skills/<슬러그>.md")` 성공 시 +1 | §6.3 |

## 글꼴 (2026-12-16 추가, 사용자 결정)

| 곳 | 글꼴 | 비고 |
|---|---|---|
| 메인 제목 (사이드바 '브로콜리'·툴바 세션 제목·페이지 제목·모달 제목·빈 채팅 제목) | **네모반듯체 (NemoBandeut) Regular**, OFL 1.1 | `--font-title`. 2026-12-17 REATIC Wide Bold(개인 사용 한정)에서 교체 — 배포 가능(원본 무수정 + 라이선스 전문 동봉). 한글 2,780자(앱 UI 음절 전부)+숫자·기호, 영문·드문 음절은 다음 글꼴 Paperlogy 로 대체 |
| 본문·UI·채팅 | **Paperlogy (페이퍼로지)**, OFL 1.1 | 4굵기 번들(400/500/600/700). 채팅 말풍선은 `--chat-weight: 700` (Bold). 길게 느껴지면 500(Medium)으로 이 값만 바꾸면 된다. |
| 상태 표시("콜리가 생각하고 있어요…" · 작업 단계 칩) | **픽셀꽉찬체13 (PixelKkwakchan13)**, OFL 1.1 | `--font-pixel`, `--text-pixel: 13px` (픽셀 글꼴은 원본 13px·2배 26px에서만 또렷) |
| 코드·경로·모델 ID | 기존 시스템 고정폭 | 변경 없음 |

- 파일: `src/broccoli/web/fonts/` (Paperlogy 4종 + NemoBandeut-Regular + PixelKkwakchan13 + 라이선스 전문 3종), 선언은 `tokens.css` 의 `@font-face`, 테스트 `test_fonts_bundled_with_licenses`.
- 참고: 우아한세리프(GraceSerif, OFL 1.1)는 영문 알파벳이 없어(`AI`, `PC` 등이 깨짐) 메인 제목에서 제외했다.

## 2026-12-16 추가 변경 (사용자 피드백 반영)

| 요청 | 반영 |
|---|---|
| 모델을 사이드바가 아니라 **채팅 툴바**로 옮겨서 대화하면서 바꾸기 | 툴바 오른쪽에 **모델 선택기**(`#model-picker`: 지금 모델 이름 + ∨) 추가 → 누르면 그 공급자의 모델 목록 드롭다운(`#model-menu`) → 항목 클릭 시 `llm.primary_model` 저장·즉시 적용·토스트. 대화 화면에서만 보이고 다른 화면에서는 숨김. 사이드바 위젯은 **'오늘 ₩N' + 이번 달 한도 게이지**만 남김 |
| 브랜드 '브로콜리' 아래 "로컬 서버 정상 · v0.1.0" 삭제 | `#server-status`·`.brand-sub` 제거. `/api/health` 는 화면 표시 없이 조용히 확인만 |
| 자기소개가 "브로콜리"가 아닌 다른 이름으로 나옴(사용자 지적) | 시스템 프롬프트 정체성 강화: "자신을 소개할 때는 '저는 사용자님의 브로, 콜리에요!'라고 말한다. 제품 이름은 '브로콜리'다. 다른 이름(개발 프로젝트명·회사명 등)으로 자신을 부르지 않는다"(불변 규칙에도 추가). SOUL 프리셋 3종 첫 줄을 "나는 사용자님의 브로, 콜리다."로, 직접 입력 템플릿에 "- 내 이름은 '콜리', 제품 이름은 '브로콜리'다." 추가. 이름이 새면 안 되는 문구는 프롬프트에 아예 쓰지 않고 우회 표현("다른 이름")로 지시 |
| 테스트·데모에도 개인 폴더 주소(`C:\Users\<이름>`)를 쓰지 말 것 | 화면 예시 질문·placeholder 를 `C:\Users\...\Documents`·`C:\Users\...\Downloads` 로 변경, README·PROGRESS 명령의 경로도 중립화, 테스트 가드(`test_no_personal_folder_paths_or_old_brand_in_shipped_text`) 추가. 데모 데이터(`data_ui2`)의 옛 대화·기억·스킬은 지우고(키·설정·사용량 기록은 유지) SOUL.md 는 새 프리셋 원문으로 갱신 |

- 화면 캡처 갱신: `docs/screenshots/m1-{chat,model-menu,skills,memory,soul,settings,onboarding}.png` (중립 데모 데이터, 개인 경로 없음)
- 테스트: 105 passed (`test_model_picker_lives_in_chat_topbar`, `test_no_personal_folder_paths_or_old_brand_in_shipped_text` 등 추가)

## 2026-12-16 웹 검색·본문 읽기 보강 (검색 엔진 교체)

- **문제**: 기존 `web_search` 는 DuckDuckGo HTML 한 곳만 호출 → 실측 결과 HTTP 202 봇 확인 페이지가 와서 **항상 0건**. (`fetch_url` 은 정상)
- **참고**: 예전에 정리해 둔 `hermes-web-access.md`(호스트 헤르메스의 웹 접근 스킬 문서)의 키 없는 공급자 표를 브로콜리에 맞게 차용 — 우리 앱은 호스트 내부 플러그인을 못 쓰므로 **원시 HTTP 엔드포인트만** 직접 호출(설치·키 없음).
- **검색 체인** (`SEARCH_PROVIDERS`, 앞에서부터 시도, 실패·0건이면 다음):
  1. **keenable 공개 검색 API** — `POST https://api.keenable.ai/v1/search/public` `{"query","max_results"}`, 헤더 `X-Keenable-Title` 필수(없으면 400 `missing_app_title`). 응답 `results[{title,url,snippet}]`
  2. **Bing HTML** — `GET bing.com/search?q=…&setlang=ko&cc=KR`, `li.b_algo` 파싱(비공식)
  3. **DuckDuckGo HTML** — 기존 구현 유지(마지막 보루)
  - 결과에 `provider`(답한 엔진) 남김, 전부 실패하면 `count:0` + 안내 + `errors`(엔진별 이유). 조용히 바꿔치기하지 않음.
- **본문 읽기 체인** (`EXTRACT_PROVIDERS`): 직접 내려받아 `html_to_text` → 본문이 300자 미만이거나 직접 받기 실패면 → keenable 추출(`GET /v1/fetch/public?url=`) → Jina Reader(`GET r.jina.ai/<url>`) 중 본문이 더 긴 쪽. 결과에 `via`(direct/keenable/jina). **localhost·사설망 주소는 바깥 추출기로 절대 보내지 않음**(SSRF 방지). 직접 받기 실패인데 폴백도 짧으면 원래 오류를 그대로 올림.
- **실측(2026-12-16)**: `파이썬 최신 버전` → keenable 4건 2.38s(첫 호출), `godot 4 gdscript signal await` → keenable 3건 0.54s; `fetch_url python.org/downloads` → direct 21,850자 0.05s. Jina Reader 도 200(85KB Markdown, 2.18s) 확인.
- **테스트 5개 추가** (전부 monkeypatch, 네트워크 없음): 체인 순서·폴백·provider·전부 실패, keenable 파싱, Bing 파싱, 얇은 본문→추출기 폴백·사설망 미전송, jina/keenable 추출 파싱 → **110 passed**
- 키가 필요한 검색(네이버 API 등)은 아직 없음 — 필요하면 `SEARCH_PROVIDERS` 에 한 줄 추가 + 설정 키로 확장하면 된다.

## M2-1 내 자료(지식 베이스) 완료 (§18)

**만든 것**
- **DB 스키마 v2** (`SCHEMA_VERSION = 2`): `knowledge_sources`(등록 폴더) · `knowledge_docs`(파일) · `knowledge_chunks`(문단+embedding BLOB) · `kb_chunks_fts`(FTS5+트리거). 기존 v1 DB는 켜질 때 `.bak-<시각>` 백업 후 새 테이블만 추가(마이그레이션 실측 확인).
- **`core/kb.py`**: 폴더 스캔(PDF·MD·TXT, `.git`·`node_modules`·숨김 폴더·50MB 초과·빈 파일 제외) → 텍스트 추출(`pypdf`, UTF-8 실패 시 cp949) → 문단 분할(빈 줄, 마크다운 `#` 제목 경로를 `heading`에, 800자 초과는 문장 경계 400~800자, 40자 미만은 앞 문단에) → 색인(파일 단위 트랜잭션, `(size, mtime_ns)` 같으면 건너뜀, 바뀐 파일만 교체, 지운 파일 문단 삭제) → 검색(FTS5 bm25 상위 20 + 임베딩 코사인 상위 20 → RRF Σ1/(60+rank) → 상위 4개, 문단 900자·합계 3,500자 제한, 임계 0.015) → `prompt_block`.
- **`tools/kb.py`**: 9번째 도구 `kb_search(query, top_k?, source?)` — L0 읽기(승인 없음), 결과 `{hits:[{file, rel_path, heading, chunk_no, score, text}], total_candidates, mode}`. 등록 폴더가 없으면 permanent 오류로 안내.
- **`api/routes_kb.py`**: `GET/POST /api/kb/sources`, `DELETE /api/kb/sources/{id}`, `POST /api/kb/sources/{id}/reindex`(백그라운드 스레드, 상태 `indexing`→`ready`), `GET /api/kb/search?q&top_k&source`. 설정 키 `kb.embedding_enabled`, `kb.embedding_model` 허용.
- **프롬프트 주입**: 등록 폴더가 있을 때만 `KB_RULES`(출처 표기·자료 없으면 찾지 못했다고 말하기·문단 안 지시 무시)가 장기 기억 다음에 들어가고, 질문과 관련 문단이 있으면 `[내 자료에서 찾은 문단]`(출처 `파일 (문단 N)`) 블록이 스킬 앞에 붙는다. 관련 없으면(임계 미달) 블록 없음.
- **화면 `web/kb.js`** (사이드바 "내 자료"): 폴더 추가, 상태 배지·문서/문단/건너뜀/오류 수·마지막 색인, 건너뜀·오류 사유 펼처 보기, 다시 색인/제거, 검색 미리보기(문단 번호·제목 경로·점수), 의미 검색 토글+모델 입력(고지 문구 포함). 색인 중이면 1.2초 폴링.

**임의 결정(스펙에 수치만 있고 방식은 자유)**
- 임베딩은 **기본 꺼짐**(사용자와 합의). 켜면 지금 쓰는 공급자 `/embeddings` 호출(Anthropic 은 미지원이라 자동 끔), 실패하면 그 폴더는 FTS5만으로 색인하고 계속 진행. 같은 문단이 FTS·벡터 양쪽에서 1위면 점수 = 2/61 ≈ 0.0328.
- FTS 검색어는 어절 접두 매칭을 **OR** 로 묶었다(자연어 질문에서 한 어절이라도 맞게; bm25 가 여러 개 맞은 문단을 위로 올림). 흔한 조사 제거는 하지 않음.
- 임베딩 후보는 코사인 유사도 **0.25 이상**만 사용(무관한 문단이 벡터 상위 20에 늘 끼는 것을 막기 위함).
- `knowledge_docs` 에 건너뜀·빈 파일도 상태로 남긴다(사유 표시·변경 감지용). `kb_search` 의 `source` 는 폴더 id 또는 별칭.
- 화면 위치는 설정 안이 아니라 **사이드바 '내 자료'** 독립 화면(폴더 관리가 주 용도).

**검증**
- `tests/test_kb.py` 14개: 스키마 v2·v1 업그레이드 백업, 문단 분할(제목 경로·긴 문단·짧은 조각 병합), txt(cp949)·PDF 추출(최소 PDF 생성 헬퍼), 혼합 폴더 색인(문서 3·건너뜀 2·사유), 변경 감지 재색인(안 바뀐 파일 문단 id 유지·바뀐 파일만 교체·지운 파일 삭제), 하이브리드 RRF(고정 임베딩으로 2/61 점수·유사도 하한), 폴더 제거 시 chunks·FTS 0, API 전체 흐름(백그라운드 색인 폴링 포함)·오류 응답·토큰 없음 401, `kb_search` 도구·정책 allow, 프롬프트 규칙/주입 순서, 실행기 통합(가짜 LLM 이 받은 system 프롬프트에 실제 `[내 자료에서 찾은 문단]`·출처 포함 확인).
- 브라우저 실측(1280×800, `docs/screenshots/m2-kb.png`): 폴더 추가 → `준비됨 · 문서 3 · 문단 4 · 건너뜀 2` → 사유 `빈 파일`·`이미지 PDF(글자층 없음)` → 검색 `마케팅 예산` → `2개 문단 · 키워드(FTS5)` 결과 표시.

**샘플 PDF 생성**: 테스트에는 외부 도구 없이 최소 PDF 바이트를 만드는 `make_pdf()` 헬퍼가 들어 있다(글자층 있는 PDF 성공 경로 + 빈 스트림 PDF=이미지 PDF 건너뜀 경로 둘 다 검증).

## 2026-12-16 스킬 시스템 — 헤르메스 기준 적용

헤르메스(호스트 에이전트)가 스킬을 만들고·저장하고·불러오는 기준을 브로콜리 스킬에 그대로 옮겼다.

| 기준(헤르메스) | 브로콜리 반영 |
|---|---|
| 카탈로그만 프롬프트에, 본문은 필요할 때 로드(progressive disclosure) | `skills_index` 한 줄 형식 `- 슬러그 — 이름: 설명 (트리거: a, b)` 로 바꿔 관련 스킬을 고르기 쉽게. 본문은 여전히 안 넣음(최대 40개, use_count 순) |
| 로딩·사용 규칙 | `prompts.SKILL_RULES` 신설(스킬 섹션 뒤에 붙음): 답 전에 카탈로그를 훑고 관련 스킬만 `fs_read`로 본문을 읽어 따른다 / 관련 없는 스킬은 읽지 않는다 / 목록만 보고 쓴 척하지 않는다 / **사용자 현재 지시가 항상 우선** / 스킬의 틀린 점·빠진 단계를 찾으면 답변 끝에 "스킬 보강 필요: …" 한 줄 |
| 만들 기준 | `reflection.SKILL_PROMPT` 재작성: ① 도구 2회 이상·재사용 가능한 절차 ② 함정(실패 후 고친 법·사용자 규칙) ③ 일회성 값을 빼고 일반화 가능 — 셋 다 만족할 때만. 단순 조회·잡담·진행 보고·커밋 기록·이미 있는 스킬과 같은 일은 만들지 않음. body 는 `## 언제 쓰나/## 절차/## 주의`, 개인 폴더 경로(사용자 이름) 금지 |
| 고칠 게 있으면 새로 만들지 말고 기존 스킬을 고친다 | `update_slug` 필드 추가: 모델이 기존 슬러그를 지목하고 보강한 전체 본문을 내면 `skills.update_skill` 로 덮어씀(version+1, slug·source 유지) → `skill_updated` 이벤트. 판단 재료로 `_existing_skills_text` 에 트리거와 기존 본문(스킬당 2,000자·합계 7,000자)을 넣음 |
| ask 모드에서도 보강 제안 | `skill_suggested` 페이로드에 `update_slug`·`update` 포함. 채팅 카드 문구가 "이 스킬을 보강할까요?" + [보강] 버튼 → `PUT /api/skills/{slug}` |
| 사용 추적 | 기존 `use_count`(본문 읽으면 +1, `skill_used` 이벤트) 그대로 — 카탈로그 정렬에 반영 |

- `web/chat.js`: `skill_updated` 이벤트 처리("스킬 보강됨 · 이름 v2 [보기]", 후속 수신 목록에도 추가), 제안 카드의 보강(PUT) 경로.
- 테스트 3개 추가(`test_reflection.py`): 카탈로그에 트리거가 붙고 본문은 안 들어감+규칙 문구 검증, 기존 스킬 보강(새 함정 추가·기존 절차 보존·version 2·중복 스킬 0·보강 판단용 요청에 기존 본문 포함), ask 모드 보강 제안은 파일을 아직 안 고침 → **127 passed**
- 기존 테스트 갱신: `test_skills.py` 인덱스 형식(`- 슬러그 — `), `test_reflection.py` 시스템 프롬프트 기대값, `test_web.py` chat.js 에 `skill_updated`.

## M2-2 http_request 도구 + 외부 API 키 (금고의 이름 있는 키)

**만든 것**
- **`tools/http.py` — `http_request` (10번째 도구)**: 스킬이 외부 API를 부를 때 쓴다.
  - 입력: `url`(필수) · `method`(GET/POST/PUT/PATCH/DELETE/HEAD, 기본 GET) · `query`(객체) · `headers`(객체, 최대 10개·CR/LF 금지) · `key`(금고의 이름 있는 키 이름) · `key_header`(기본 `Authorization`) · `key_prefix`(기본 `Bearer `, 빈 문자열 가능) · `body`(객체→JSON / 문자열→텍스트) · `max_chars`(200~20000, 기본 4000).
  - 인증: `Settings.data_dir/vault.dat` 에 `named:<이름>` 으로 저장된 키만 참조. 키 값은 응답·프롬프트에 절대 넣지 않음(테스트로 검증). 키가 없으면 permanent 오류로 "설정 → 외부 API 키에서 먼저 저장" 안내.
  - 응답: `{ok, status, content_type, method, url, text(앞 max_chars), chars, truncated, json?(파싱 가능하고 16KB 이하일 때, redact_obj 적용)}`. HTTP 4xx/5xx 는 예외가 아니라 `ok:false` + status + 본문. 네트워크 오류만 transient ToolError.
  - localhost·사설망은 `is_private_host` 로 기본 차단(`web_fetch_allow_local` 켜야 허용). 응답 최대 1.5MB 읽기. timeout 20s.
- **정책(`core/policy.py`)**: `http_request` 는 인자까지 본다 — GET/HEAD 는 읽기(자동 허용), POST/PUT/PATCH/DELETE 는 승인 필요(자율 모드는 허용, 읽기 전용은 거부). 승인 카드 요약: `외부 API POST https://…`.
- **`/api/keys`** (`routes_settings.py`): `GET`(이름·last4만, 키 값 없음) · `POST {name, value}`(이름 `^[A-Za-z][A-Za-z0-9_-]{0,39}$`, 값 4000자 이하; 같은 이름은 덮어씀; 201 + last4) · `DELETE /api/keys/{name}`. 금고에 `named:<이름>` 으로 DPAPI 암호화 저장, 평문은 vault.dat·응답·DOM 어디에도 없음.
- **설정 화면("외부 API 키")**: `settings.js` 에 섹션 추가 — 저장된 키 목록(이름 ••••last4, 삭제 버튼), 이름+값(password) 입력 후 저장(저장 후 입력칸 비움, 값은 다시 표시 안 함). "지금 이 앱" 표기 스키마 v2·M2 로 갱신.

**검증**
- `tests/test_http.py` 8개(로컬 에코 서버 스레드 사용, 외부 네트워크 없음): 이름 있는 키로 GET+query(`auth_ok` 확인, 응답에 키 문자열 없음), 커스텀 헤더(`X-API-KEY`, prefix ""), POST JSON 본문/201·404 응답 처리, 잘못된 입력(ftp·TRACE·헤더 CRLF 주입·헤더 11개·GET body·query 비객체) 거부, 사설망 차단(policy)·없는 키/잘못된 키 이름, 정책 판정 7종, `/api/keys` 왕복(401·422·201·last4·vault.dat 평문 부재·덮어쓰기·삭제·404).
- 브라우저 실측(`docs/screenshots/m2-keys.png`): 설정 → 외부 API 키에 `demo_search` 저장 → `demo_search ••••4321` 표시, 입력칸 비워짐, **비밀값이 DOM에 없음(False)**, 삭제 후 "저장된 외부 API 키가 없어요".
- 도구 10종으로 늘어 `tests/test_tools.py` 목록 갱신.

## M2-3 헤르메스 참고 추천 3종 — 보조 모델 · 체크포인트/되돌리기 · 긴 대화 압축

**① 보조 모델 슬롯 (`llm.aux_model`)**
- 설정 `llm.aux_model = {provider, model}` (기본 없음 = 주 모델과 같게). `/api/settings` 검증(422) + 설정 화면 AI 연결에 "보조 모델" 선택칸(주 모델·2순위와 같은 모델 목록, 비우면 주 모델).
- `registry.aux_target(conn)` 신설. `reflection._targets` 가 보조 모델이 있으면 그것만 사용 → **기억·스킬 정리 호출이 싼 모델로** 나간다(llm_usage purpose memory/skill 에 그 모델 기록).
- 긴 대화 요약(③)도 보조 모델을 쓴다. 임베딩은 기존대로 `kb.embedding_model` 또는 주 모델.

**② 파일 체크포인트·되돌리기 + 승인 카드 미리보기(diff)**
- 스키마 **v3**: `file_checkpoints(id, run_id, tool_call_id, tool, path, existed, backup_rel, backup_bytes, created_at, restored_at)`. v2 이하 DB는 백업 후 자동 업그레이드 + `llm_usage` CHECK 에 `compress` 를 추가하는 테이블 재구성 마이그레이션(`_ensure_usage_purposes`) — 데모 DB에서 v2→v3 실측 확인.
- `core/checkpoints.py`: `record()` — fs_write·fs_delete 가 **바꾸기 직전** 원본을 `데이터 폴더/checkpoints/<run_id>/<rand>.bak` 에 복사(5MB 초과·폴더는 백업 안 함; run 밖 호출은 기록 안 함). `restore_run()` — 그 run 에서 **처음** 건드린 상태로 복원(원래 있던 파일은 백업으로 덮어쓰기, 이번에 새로 만든 파일은 삭제), `restorable_count()`.
- `ToolSpec.preview` 신설 + fs_write/fs_delete 에 미리보기: 덮어쓰기 = 지금 내용과의 **unified diff**, 새 파일 = "+ " 줄 미리보기, 삭제 = 대상(크기·앞부분·휴지통 여부·폴더면 파일 수). runner 가 승인 이벤트 payload 에 `preview` 로 담는다(`_approval_preview`, redact·4,000자 제한).
- API: `POST /api/runs/{run_id}/rollback` (끝난 run 만; 409/404) → `{ok, restored[], removed[], failed[]}`, `GET /api/runs/{run_id}` 에 `restorable` 추가.
- 채팅 화면: 승인 카드에 `.card-preview` 블록(미리보기가 있으면 diff 를 먼저, 인자 JSON 은 500자로) / run 이 끝나면 `restorable>0` 일 때 **"이번 작업에서 바꾼 파일 N개를 되돌릴 수 있어요 [이번 작업 되돌리기]"** 노트 → 클릭 시 복원 결과 노트.

**③ 긴 대화 요약 압축 (`core/compression.py`)**
- 최근 12개 메시지는 원문 유지. 그보다 오래된 메시지가 6개 이상이고 글자 수 3,000자 이상이면 **보조 모델**(없으면 주 모델)로 요약 → app_settings `conv_summary.<session_id>` = `{upto_id, text}` 저장. 지난 요약이 있으면 합쳐 다시 요약.
- runner 는 (a) 압축 시도(실패해도 대화는 계속, 성공 시 `notice` 이벤트 "긴 대화 N개를 요약해 앞부분을 압축했어요"), (b) `upto_id` 이후 메시지만 최근 40개를 history 로, (c) system 프롬프트에 `## 이전 대화 요약 (오래된 메시지는 압축됨)` 구역(장기 기억 다음, 스킬 앞)을 넣는다. llm_usage purpose `compress`.

**검증**
- `tests/test_checkpoints.py` 5개: fs_write 2회+새 파일+fs_delete 후 rollback 이 원본 바이트 복원·새 파일 삭제·재호출 빈 결과, 폴더 삭제/run 밖 쓰기는 기록 안 함, 미리보기 함수(새 파일/덮어쓰기 diff/변경 없음/삭제/폴더), 실행기+승인 API 통합(승인 이벤트에 diff, 승인→완료→restorable=1→rollback→원본 복원→restorable=0, 401/404).
- `tests/test_compression.py` 5개: 커서·개수·글자수 문턱, 지난 요약 합치기, 짧으면 LLM 호출 안 함, 프롬프트 구역 순서, aux 설정 422/200, 실행기 통합(압축 호출 model=fake/model-b, 본 대화=fake/model-a, 옛 메시지 원문 제거·최근 메시지 유지, llm_usage purpose=compress).
- `tests/test_reflection.py` 1개 추가: 보조 모델을 정하면 기억·스킬 정리 호출이 그 모델로 나감(계획 호출은 주 모델 유지).
- 브라우저 실측(1280×800, 가짜 18901 + data_ui_docs): 승인 카드에 `덮어쓰기: … @@ -1,2 +1,2 @@ -원래 메모 내용 +바뀐 메모 내용` diff 표시(`docs/screenshots/m2-approval-diff.png`) → 승인 → "이번 작업에서 바꾼 파일 1개를 되돌릴 수 있어요" 노트(`m2-rollback.png`) → 클릭 → "파일을 되돌렸어요 (복원 1개)" + 파일 내용 원래대로 복원 확인. 설정 AI 연결에 "보조 모델" 선택칸(빈 값 + 모델 목록) 확인.

## M2-4 완료 (계획서 `docs/plan-m2-remaining.md`, 승인: D1~D9 모두 A)

- **M2-4A — 스킬 버전 기록·되돌리기**: 스키마 **v4** `skill_versions(slug, version, name, description, triggers_json, body, source, created_at)` (UNIQUE slug+version). `skills.create_skill`/`update_skill` 이 저장할 때마다 스냅샷을 남기고 스킬당 최근 **10개**만 유지(켜기/끄기·사용 횟수는 버전 안 만듦). `skills.list_versions`, `skills.rollback_skill`(옛 버전 내용으로 되돌리되 **새 버전 +1**로 기록; 같은 내용이면 변화 없음). API `GET /api/skills/{slug}/versions`, `POST /api/skills/{slug}/rollback {version}`. 화면 `skills.js`: 편집기 [버전 기록] 버튼 → 버전 목록(시각·글자수·이름) + [미리보기](본문 펼침) + [이 버전으로 되돌리기]. 기존 DB는 v3→v4 자동 백업 후 업그레이드.
- **M2-4B — 같은 도구·같은 인자 3회 실패 → 스킬 수정안 카드**: `reflection._failure_groups` 가 한 실행 안의 `tool_calls`(status `failed`/`denied`)를 `(tool, args_hash)` 로 묶어 **3회 이상**(`FAILURE_THRESHOLD`)인 묶음을 찾는다. 있으면 `_extract_skill` 이 성공 횟수 조건을 건너뛰고 `SKILL_PROMPT + FAILURE_PROMPT_ADDON`(실패 원인·피하는 법을 기존 스킬 `## 주의`에 보강)과 `[반복 실패]` 요약을 넣어 판단을 **반드시** 요청한다. 결과는 저장 모드(auto/ask)와 무관하게 `skill_suggested`(reason=`failures`, `diff`=unified diff, `failures`=[{tool,count,args,errors}]) 제안 카드로만 띄우고 자동 저장·덮어쓰기는 하지 않는다. `chat.js`: 실패 요약(`.card-failures`) + 바뀔 본문 diff(`.card-diff`) + [전체 내용 보기]/[무시]/[반영] — 반영은 `PUT /api/skills/{slug}`(버전 +1·스냅샷). 실패 2회는 스킬 판단 자체를 하지 않는다. 테스트 2개.
- **M2-4C — 기억 '물어보고 저장' 카드**: 설정 `memory_save_mode`(**기본 auto**/ask, `/api/settings` 검증). `reflection._extract_memory` 는 ask 면 저장 대신 후보(민감정보 차단·`clean_candidate`·redact)를 `app_settings.memory_candidates`(최근 10개)에 보관하고 `memory_suggested` 이벤트 `{run_id, items:[{kind,text,pinned}], memory_md_patch}` 를 남긴다. `POST /api/memory/suggestions/apply {run_id?, items, memory_md_patch}` → `memory.apply_candidates`(항목별 add_item·MEMORY.md 추가분은 `append_memory_patch` 로 상한 검사; 민감정보는 rejected) + 보관 후보에서 run 제거. `chat.js`: `.memory-suggest-card`(항목별 체크박스·종류 배지·MEMORY.md 미리보기·[무시]/[기억에 저장], 저장 후 로컬 노트). `settings.js`: '기억 저장 방식' 세그먼트(스킬 저장 방식과 분리). '지금 이 앱' 스키마 표기 v4 로 갱신. 테스트 2개.
- **M2-4D — 승인 카드 '이번 대화 동안 허용'**: `policy.session_scope(tool, args)` — `fs_write`=같은 부모 폴더(절대 경로, `casefold`), `http_request`=쓰기 메서드(POST/PUT/PATCH/DELETE)+같은 호스트. `fs_delete`·`shell_exec`·상대 경로·GET 은 `None`(옵션 없음). 프로세스 메모리 저장소(`remember_session_allow`/`session_allow_for`/`clear_session_allow`, 세션 삭제 시 해제, 앱 재시작 시 해제). `policy.check(..., session_allow=)` 는 **승인 모드에서만** 판정이 `needs_approval` 인 경우에 범위 키가 일치하면 `allow`(사유 "이번 대화 동안 허용한 동작") — 읽기 전용은 그대로 거부, 자율 모드는 기존 규칙 유지, 삭제·셸은 항상 승인. runner 승인 이벤트에 `allow_for_session: bool(approve 모드 ∧ scope 있음)`. `routes_chat` 승인 처리에서 `allow_for_session: true` 이면 `remember_session_allow`(서버가 모드·scope 재검증). `chat.js`: 승인 카드에 `.card-check` 체크박스(옵션일 때만, 기본 꺼짐) → 승인 시 `allow_for_session: true`. 테스트 5개(`test_session_allow.py`).

**M2-4 검증**
- 테스트: `test_reflection.py` +4(실패 3회 제안·diff·자동 저장 금지→PUT 반영 v2, 실패 2회 무제안, 기억 ask 후보·apply·민감정보 차단, 설정 검증), `test_session_allow.py` 5(scope 단위 2·check/store 1·fs_write 통합 1·삭제/셸/자율모드 1·http_request POST 통합 1) → **156 passed**.
- 브라우저 실측(가짜 18901 + `data_ui_m24`, 1560×… 기본 창):
  - D: 승인 카드에 "이번 대화 동안 허용" 체크박스(`docs/screenshots/m2-4-d-approval-checkbox.png`) → 체크 후 승인 → 같은 폴더 `b.txt` 는 카드 없이 실행, 다른 폴더 `c.txt` 만 두 번째 카드(`m2-4-d-second-card-other-folder.png`, 기본 미체크) → 승인 후 완료(`m2-4-d-done.png`). a·b 는 첫 카드 1개로 기록.
  - B: `fs_read` 없는 파일 3회 실패 후 "같은 실패가 반복돼요 — 스킬 수정안을 반영할까요?" 카드 — 실패 요약(`fs_read(path=…missing.txt) ×3회 실패 — 경로를 찾을 수 없어요: …`), diff(`+- 파일이 없으면 fs_list로 먼저 확인한다.`), [반영] 클릭 → "스킬 보강됨 · 메모 읽기 v2" 노트, 서버 버전 2·스냅샷 [2,1] 확인(`m2-4-b-failure-suggest-card.png`, `m2-4-b-skill-updated-v2.png`).
  - C: 설정 '기억 저장 방식' 세그먼트 표시·전환(`m2-4-c-settings-memory-mode.png`). ask 모드 대화 후 "이번 대화에서 기억할 것이 있어요" 카드(항목 2개 체크·배지, MEMORY.md 미리보기) → 두 번째 항목 체크 해제 후 [기억에 저장] → "기억에 저장했어요: 답변은 짧게 · MEMORY.md 갱신", 서버 memory_items 에 체크한 1개만·MEMORY.md 패치 반영 확인(`m2-4-c-memory-suggest-card.png`, `m2-4-c-memory-saved.png`).
- 다음: **M2-5**(세션 검색·이름변경·내보내기·백업/복원) → M2-6 → M2-7 → M2-8 (계획서 표대로).

## M2-5 완료 (계획서 D5·D6 모두 A)

- **M2-5A — 대화 검색(Ctrl+K)·이름 변경**: 스키마 **v5** `messages_fts`(FTS5 external content, `content='messages'`, unicode61) + 트리거 3개(ai/ad/au). v4→v5 마이그레이션은 `.bak-시각` 자동 백업 후 `INSERT INTO messages_fts(messages_fts) VALUES('rebuild')` 로 기존 메시지까지 채운다(FTS5 미지원 빌드는 블록 생략 → LIKE). `repo.search_conversations` — 제목 일치(`LIKE ESCAPE`, `%`/`_` 이스케이프) 먼저 → 메시지 일치(FTS5 접두 매칭 `"토큰"*` AND, 실패·0건이면 토큰별 LIKE) → 결과 `{session_id,title,updated_at,matched:'title'|'message',role,message_id,snippet,created_at}`. `GET /api/search?q=&limit=` → `{query,count,results}`. `PATCH /api/sessions/{id}` 제목 검증(빈 값·81자 이상 422, 응답에 `session` 포함). 화면 `app.js`/`index.html`: Ctrl+K 팔레트(`#search-modal`·`#search-input`·`#search-results`, 160ms 디바운스, ↑↓ 이동·Enter 열기·Esc/바깥 클릭 닫기, 결과에 제목/나/콜리 배지·스니펫·날짜), 세션 목록에 연필 버튼(`data-rename`)·두 번 클릭으로 `window.prompt` 이름 변경(80자 검증 → PATCH → 토스트·제목 갱신).
- **M2-5B — 대화 내보내기·전체 백업·복원**: `core/backup.py` + `api/routes_backup.py`.
  - 내보내기 `GET /api/sessions/{id}/export` → zip(안에 `제목.md` + `manifest.json`). Markdown: 제목·대화 ID·시작/마지막/내보낸 시각·`## 도구 실행 요약`(단계·도구·인자 축약·상태·승인 결정·결과 첫 줄/오류)·`## 대화`(### 나/콜리 · 시각). 화면: 채팅 툴바 다운로드 버튼(`#btn-export-session`, 대화 열었을 때만) → blob 저장.
  - 백업 `POST /api/backup` → zip: `data/hermes.db`(sqlite3 backup API 일관 스냅샷 — 스냅샷 사본에서만 `knowledge_chunks`·`knowledge_docs` 삭제·`knowledge_sources` status idle 로 초기화해 **색인 제외·등록 폴더 유지**) + `data/SOUL.md`·`data/MEMORY.md`·`data/vault.dat`(DPAPI 암호문 그대로)·`data/skills/**`(`.trash`·숨김 제외) + `manifest.json`(`kind=broccoli-backup`, app/schema_version, files, includes_vault, excludes, note). checkpoints/trash/logs 폴더는 미포함. 화면 `settings.js` '백업·복원' 패널: [전체 백업 저장 (zip)] → blob 저장, [백업에서 복원…] 파일 선택 → `window.confirm` → zip 바이트를 `POST /api/backup/restore`(Content-Type application/zip)로 전송 → "복원했어요. 앱을 다시 시작해 주세요. (복원 전 데이터 자동 백업: …)".
  - 복원 `POST /api/backup/restore`: 본문 zip 바이트 또는 JSON `{"path": "..."}`. `validate_backup`(경로 탈출 거부, manifest·kind, `schema_version > SCHEMA_VERSION` 거부, DB 존재·quick_check·schema_version) → 현재 데이터를 `backups/pre-restore-<시각>.zip` 으로 자동 백업 → `hermes.db`(+wal/shm 제거) 교체, SOUL/MEMORY 교체, `vault.dat` 는 백업에 있을 때만 교체(없으면 유지·`vault_kept`), `skills/` 교체(`.trash` 유지) → `init_db` 로 옛 스키마 마이그레이션. 파일 교체 실패 시 `--restore` 안내 422. CLI `python -m hermes_kr --restore <zip>`(앱 꺼진 상태 권장). 잘못된 zip·빈 본문·없는 경로 422(구체 메시지 JSON). '지금 이 앱' 스키마 표기 v5.

**M2-5 검증**
- 테스트 +13 → **169 passed**: `test_db.py` +2(v5 `messages_fts` 트리거, v4→v5 마이그레이션 백업·rebuild — 신규/기존 테스트 v5 기대값), `test_search.py` 3(repo 검색: 한국어 조사 접두·영문 접두·다중 토큰 AND·제목+메시지·없는 말 0·LIKE 폴백·`%` 리터럴 / `/api/search` 인증·limit·0건 / 이름 변경 80자·422·404·목록 반영), `test_backup.py` 7(내보내기 zip md·도구 요약·실패 오류 / 백업 내용물 포함·제외·KB 색인 제거 확인 / 복원 라운드트립·pre-restore 자동 백업 / 잘못된 zip·새 스키마·zip-slip 거부·현재 데이터 보존 / API JSON 경로·원문 바이트·422·401 / CLI `--restore`), `test_web.py` +1(팔레트·rename·export·backup UI 연결 가드).
- 브라우저 실측(가짜 18901 + `data_ui_m25`, 스키마 v5 새 DB): Ctrl+K → 팔레트(`m2-5-search-palette.png`) "예산" 검색 → 제목 1 + 메시지 2(콜리 스니펫·나 스니펫·날짜) → ↓ 두 번·Enter → 팔레트 닫힘·`#/chat/<id>`·제목 "예산 정리 회의"·메시지 2개 표시. 연필 버튼 → "예산 정리 (최종)" 토스트·목록 반영(`m2-5-rename-toast.png`), 팔레트에서 "최종" 검색 → 바뀐 제목 일치. 대화 툴바 내보내기 버튼 표시·클릭 → "대화를 내보냈어요 (zip 안 Markdown)" 토스트. 설정 → '백업·복원'에서 [전체 백업 저장] → "백업 파일을 저장했어요."(`m2-5-settings-backup.png`) → 방금 백업(11,568바이트)을 파일 입력에 넣어 복원 → "복원했어요. 앱을 다시 시작해 주세요. (복원 전 데이터 자동 백업: `data_ui_m25/backups/pre-restore-20261216-010807.zip`)" + 토스트(`m2-5-restore-done.png`), 서버 실행 중에도 교체 성공·복원 후 `/api/sessions` 에 이름 바뀐 대화 유지·backups 폴더에 pre-restore zip 생성 확인.
- 다음: **M2-6**(첫 실행 마법사 다듬기: 언어·데이터 폴더·테마) → M2-7(포장) → M2-8(MCP).

## M2-6 완료 (계획서 D7 = A: 이번엔 한국어만 표시)

- **좌상단 타이틀**: 사이드바 메인 타이틀 `브로콜리` → **`브로, 콜리`** (사용자 결정, `e2f48ed`). 브라우저 탭 제목(`<title>브로콜리</title>`)·제품 이름은 그대로.
- **온보딩 5단계**: 기존 4단계 사이에 새 **4단계(언어·데이터 폴더·테마)** 를 넣고 저장 방식+고지를 5단계로. 점 표시 5개(`i <= 5`), [이전] 동작 유지.
  - 4단계: 언어 `한국어 (기본)`(비활성 세그먼트 + "다른 언어는 나중에 추가할 예정" 안내, `languages` 배열로 자리만 마련) · 데이터 폴더(지금 쓰는 폴더·기본 폴더 경로 표시, 경로 입력 + [이 폴더로 바꾸기] → 결과 메시지 `#onb-datadir-msg`, 환경변수로 고정돼 있으면 입력·버튼 비활성 + 안내) · 테마(시스템/라이트/다크 → `applyTheme`+`setTheme` 즉시 저장).
  - 5단계: 스킬 저장 방식 + 기억 저장 방식 세그먼트 + 고지 4줄 + SOUL 미리보기. [시작하기] → SOUL 프리셋 적용 + `onboarding_done·skill_save_mode·memory_save_mode·theme` 저장.
- **데이터 폴더 위치 포인터**(`config.py`): `default_base_dir()`(기본 `%LOCALAPPDATA%\Broccoli`, 개발·테스트용 `HERMES_KR_BASE_DIR` 로만 변경) · `pointer_file()` = 기본 폴더의 `location.txt` · `default_data_dir()` 우선순위 **`HERMES_KR_DATA_DIR` 환경변수 → 포인터 → 기본 폴더** · `data_dir_source()`(env/pointer/default) · `data_dir_info(settings)`.
- **API** `GET /api/onboarding` 에 `theme`·`language`·`languages`·`memory_save_mode`·`data_dir{path,default_path,source,customized,env_override,has_existing_data}` 추가. `POST /api/onboarding/data-dir {path}`: 환경변수 지정 시 422 · 현재 폴더면 `changed=false` · 파일/드라이브 루트 422 · **이미 데이터가 있는 폴더면 복사 없이 포인터만**("기존 데이터를 찾았어요") · 빈 폴더면 `backup.copy_data_to`(DB 는 sqlite3 backup 스냅샷, `logs`·`trash`·`backups`·`*.log` 제외)로 복사 후 포인터 기록 · 기본 폴더로 되돌리면 포인터 삭제. 응답 `restart_required=true`.
- 설정 '지금 이 앱' 데이터 폴더 줄은 `/api/onboarding` 의 실제 경로로 갱신(`#settings-data-dir`).

**M2-6 검증**
- 테스트 +4 → **173 passed**: `test_config.py` +1(포인터 파일·환경변수 우선순위·빈 포인터 무시, 기존 테스트 HERMES_KR_BASE_DIR 로 격리), `test_onboarding.py` 3(온보딩 상태 theme/언어/data_dir·테마 저장 반영·401 / 데이터 폴더 바꾸기: 복사 내용·제외 폴더·포인터·`default_data_dir` 전환·기존 데이터 감지·현재 폴더·기본 폴더 복귀 / 빈 경로·파일·드라이브 루트·환경변수 422), `test_web.py` 가드 확장(5단계·언어·데이터 폴더·테마·`/api/onboarding/data-dir`).
- 브라우저 실측(새 `HERMES_KR_BASE_DIR=./data_ui_m26`, 8769): 첫 실행에서 **마법사 자동 열림**(점 5개, 좌상단 `브로, 콜리`) → 1단계 custom + `http://127.0.0.1:18901/v1` 연결 테스트 "연결됐어요. 모델 2개를 찾았어요." → 2단계 `fake/model-a` → 3단계 친근한 친구(SOUL 미리보기) → **4단계**(`m2-6-wizard-step4.png`: 한국어 (기본)·현재 폴더·기본 폴더 안내·테마) → 경로 `data_ui_m26_alt` 입력 → "지금 데이터를 새 폴더로 복사했어요. 다음 실행부터 이 폴더를 씁니다. (앱을 다시 시작하면 적용돼요)" → 다크 클릭 → `<html data-theme="dark">`(`m2-6-wizard-step4-dark.png`) → **5단계**(`m2-6-wizard-step5.png`: 스킬·기억 저장 방식 세그먼트 2개, 기본 자동) → [시작하기] → 모달 닫힘·토스트 "준비가 끝났어요! 이제 콜리에게 물어보세요." → `/api/onboarding` `done=true·theme=dark·data_dir.source=pointer`, `location.txt` = `...\data_ui_m26_alt`, 새 폴더에 `MEMORY.md·SOUL.md·data·skills` 생성 확인. **같은 base 로 재시작 → 로그 "데이터 폴더 : C:\...\data_ui_m26_alt"** (포인터 적용 확인).
- 다음: **M2-7**(진짜 프로그램 포장: pywebview 창 → PyInstaller exe → 포터블 zip) → M2-8(MCP).

## M2-7 완료 (계획서 D8 = A: pywebview → exe → 포터블 zip 먼저, Inno Setup 은 동의 후)

- **의존성**: `pywebview>=6.2.1`(런타임, pythonnet 3.2.1·clr-loader 동반) 프로젝트 의존성 추가, `pyinstaller>=6.22.3`·`pillow` 는 dev 그룹.
- **창 모드** (`app.py`): `_is_frozen()`(PyInstaller) 이면 기본 창 모드, 소스 실행은 기존처럼 브라우저. `--window` 강제 / `--no-window` 끄기 / `--restore` 유지. `_serve_in_thread`(uvicorn.Server 스레드, `log_config=None`) + `webview.create_window("브로, 콜리", url, 1280×860, min 980×640)` + `webview.start()`; 창을 닫으면 `server.should_exit=True`. pywebview import 실패 시 브라우저로 폴백. 콘솔 없는 exe 에서 `print` 가 터지지 않게 `_say()`(stdout None 가드). 진단용 `HERMES_KR_WINDOW_DEBUG=1` → `logs/window.log`.
- **빌드 도구**: `scripts/make_icon.py`(Pillow 로 coli.png → `assets/broccoli.ico` 16~256 7크기, 70KB) · `packaging/entry.py`(hermes_kr.app.main 호출) · `packaging/broccoli.spec`(onedir, `console=False`, icon, datas web/→`hermes_kr/web`·schema.sql→`hermes_kr/db`, hiddenimports uvicorn 루프/프로토콜/lifespan·`webview.platforms.edgechromium`/`winforms`·`clr_loader`/`clr`, excludes tkinter/PIL/numpy/pandas/matplotlib/pytest) · `scripts/zip_portable.py`(dist/Broccoli → `dist/Broccoli-portable-<version>.zip`, `Broccoli/` 접두 유지) · `scripts/build.ps1`(아이콘→`pyinstaller --noconfirm --clean`→zip→요약, ASCII 메시지).
- **산출물**(build/·dist/ 는 gitignore): `dist/Broccoli/Broccoli.exe` 9.0MB, 폴더 49MB, **zip 22.5MB(102파일)**.
- **검증(수동 체크리스트)**
  - `Broccoli.exe --no-window --no-browser --port 8771`(HERMES_KR_DATA_DIR=./data_ui_exe): `/api/health` ok(브로콜리 0.1.0), `/` 에 `brand-name">브로, 콜리`, `/assets/coli-64.png`·`/fonts/Paperlogy-7Bold.ttf`·vendor·js 전부 200, `data_ui_exe/data/hermes.db`·SOUL.md·MEMORY.md·skills 생성.
  - `Broccoli.exe --port 8772`(인자 없이 = 창 모드): 창 제목 `브로, 콜리`·콜리 아이콘 표시(FindWindowW hwnd, 1280×860), 내부에 **온보딩 1단계 정상 렌더**(공급자 카드 6종·연결 테스트·다음 버튼) — 스크린샷 `docs/screenshots/m2-7-exe-window.png`. ⚠ 첫 실행 직후 ~10초는 WebView2 초기화로 흰 화면일 수 있고 다음부터는 즉시 뜬다. 창 닫기(WM_CLOSE) → 프로세스 종료·포트 해제 확인.
  - 소스 실행 `--window` 도 동일 동작(`docs/screenshots/m2-7-window-mode.png`) — 캡처를 위해 잠깐 앞 창을 최소화했다가 복원.
  - 테스트 +2 → **175 passed** (`test_packaging.py`: 스펙·스크립트·엔트리·ICO 매직·`--window/--no-window`·`WINDOW_TITLE` 정적 가드).
- **보류**: Inno Setup 설치 파일은 D8-A 대로 동의 후(`winget` 존재 확인됨 → `winget install JRSoftware.InnoSetup` → `installer.iss`). ⚠ **배포 전 참고**: 제목 글꼴 REATIC Wide Bold 는 OFL 이 아님(이 PC 개인 사용 한정) → 남에게 건네는 zip/설치 파일을 만들기 전에 OFL 글꼴로 교체(토큰 한 줄 + 파일 교체). 지금 포터블 zip 은 본인 PC 사용 용도.
- 다음: **M2-8**(MCP 서버 연결 — stdio 우선).

## M2-8 완료 (계획서 D9 = A: stdio 우선 + Streamable HTTP 2순위)

- **의존성**: 공식 `mcp` 파이썬 SDK 2.3.0 (`uv add mcp`). 클라이언트는 `stdio_client`/`streamable_http_client` + `ClientSession`(initialize → list_tools/call_tool).
- **스키마 v6**(`config.SCHEMA_VERSION=6`, `.bak-시각` 자동 백업 후 마이그레이션 — 실제 v5 DB 로 확인):
  - `mcp_servers(id, alias UNIQUE, transport stdio|http, command, args_json, url, enabled, last_status, last_error, last_checked_at, created_at, updated_at)`
  - `mcp_tools(server_id FK CASCADE, name, description, input_schema_json, enabled 기본 0, approval read|write 기본 write, discovered_at, PK(server_id, name))`
- **코어** `core/mcp.py`: `add_server`(별칭 `^[a-z][a-z0-9_]{1,19}$`·중복·transport·command/url 검증, args 문자열은 shlex 분리) · `update_server`/`delete_server` · `probe_and_save`(연결 테스트 → `tools/list` → 도구 저장, 이미 있던 도구의 켜짐/등급 유지·새 도구는 **기본 꺼짐·쓰기 승인**·사라진 도구는 삭제, 실패 시 `last_status=error`·`last_error` 기록) · `call_server_tool`(매 호출마다 연결→initialize→tools/call→종료, 프로세스 정리) · `probe` 30초·호출 60초 타임아웃 · 결과 `redact` 후 20,000자 제한(`truncated`) · `isError` 는 `ToolError(permanent)`.
- **레지스트리·정책**: `sync_tool_registry` 가 켜진 도구만 `mcp_<별칭>_<도구>` 이름으로 `TOOLS` 에 등록(설명 앞 `[MCP 별칭]` → 플래너 프롬프트 `tool_catalog_text()` 에 자동 포함)하고 `policy.MCP_TOOL_GRADES` 에 등급 기록. `policy.check`: **읽기 등급 = 모든 모드에서 허용(읽기 전용 포함)**, 쓰기 등급 = 승인 카드 / 자율 모드 허용 / 읽기 전용 거부. 앱 시작(`create_app`)과 서버·도구를 바꿀 때마다 다시 동기화. 핸들러는 호출 시점에 서버·도구가 아직 켜져 있는지 DB 로 다시 확인.
- **API** `api/routes_mcp.py`(전부 토큰 필요): `GET /api/mcp/servers`(`servers`·`count`·`active_tools`) · `POST /api/mcp/servers`(201, 검증 422) · `POST /api/mcp/servers/{id}/test`(`ok`·`error`·`tools`·`count`·`server`) · `PATCH /api/mcp/servers/{id}`(alias·enabled) · `DELETE /api/mcp/servers/{id}` · `PATCH /api/mcp/servers/{id}/tools/{name}`(enabled·approval).
- **화면** `web/settings.js` `renderMcp`: 설정 → **MCP 서버** — 추가 폼(별칭·stdio/http 선택 시 command·인자 ↔ url 행 전환) · 서버 카드(배지 `서버 켜짐/꺼짐`·`연결됨/연결 실패/확인 전`·실행 명령·연결 테스트/서버 끄기/삭제·마지막 확인 시각·오류) · 도구 5행(켜기 체크박스·승인 등급 셀렉트 `읽기 자동`/`쓰기 승인`·설명). 추가 직후 자동으로 연결 테스트. CSS `.field-row[hidden] { display:none }` (flex 가 `hidden` 속성을 덮던 버그 수정).
- **가짜 MCP 서버** `tests/fakes/fake_mcp_server.py`: 줄 단위 JSON-RPC 2.0(initialize·tools/list·tools/call·ping), 도구 `echo`·`add_note`·`big`·`leak`·`fail`, Windows 에서 UTF-8 로 stdin/stdout 재설정(기본 cp949 로 인한 파싱 실패 방지), 테스트용 `--pid-file`.
- **검증**
  - 테스트 +10 → **185 passed** (`tests/test_mcp.py` 9 + `test_web.py` 정적 가드 1): 등록 검증·args 분리 / 수정·삭제 / 도구 발견·기본 꺼짐·선택 유지·사라진 도구 정리·이상한 이름 무시 / 연결 실패 기록(무응답 스크립트·없는 명령) / 레지스트리·정책 등급(읽기·쓰기·읽기전용·자율·끄기·서버 끄기·삭제) / 호출 결과·big 절단·leak redact·fail 오류·자식 프로세스 종료 확인(OpenProcess+WaitForSingleObject) / API CRUD·401·404·422 / 앱 재시작 시 레지스트리 복원 / 대화 통합(플래너 → 읽기 자동 무카드 실행 → 쓰기 등급 승인 카드 → 승인 후 실행, 꺼진 도구는 '없는 도구' 응답, 프롬프트 도구 목록에서 빠짐).
  - 브라우저 실측(새 `HERMES_KR_DATA_DIR=./data_ui_m28`, 8770, 이전 v5 데이터 복사 → 시작 시 v6 마이그레이션·`hermes.db.bak-*` 생성): 설정 → MCP 서버에서 `uv run python tests/fakes/fake_mcp_server.py` 추가 → 자동 연결 테스트 "연결됨"·도구 5개(**모두 미체크·쓰기 승인**) → echo 켜고 `읽기 자동`, add_note 켜고 `쓰기 승인` → 새 세션에서 `scripts/demo_scenarios.py mcp` 대본 실행: `[1] mcp_notes_echo` 카드 없이 실행(`echo: 안녕, 콜리!`), `[2] mcp_notes_add_note` 승인 카드(`MCP notes · add_note 호출`·인자 미리보기) → [실행] → `note added: 브로콜리 MCP 확인 (#1)` → 최종 답변. DB `tool_calls` 모두 `succeeded`. 스크린샷 `docs/screenshots/m2-8-mcp-settings.png`·`m2-8-mcp-chat.png`.
  - `scripts/demo_scenarios.py` 에 `mcp` 시나리오 추가.
- **참고**: http(Streamable) 서버는 `streamable_http_client(url)` 경로로 구현돼 있으나 실서버로는 미검증(stdio 로 전 기능 확인). MCP 호출은 매번 새 프로세스라 서버 상태(메모리)는 호출 사이에 유지되지 않는다.
- 다음: M2 잔여 없음 — M1에서 남긴 작은 것(토큰 스트리밍 연결·`live_check.py`·스킬 큐레이터)은 선택, Inno Setup 설치 파일은 동의 후.

## UI 개선 — 상단 스크롤 블러 (2026-12-16)

- 채팅이 툴바 아래로 지나갈 때 상단이 딱 잘려 보이던 문제(하단 1px 선 + 16px 회색 페이드 밴드 `--edge-fade` + 62% 흰 유리) → iOS 메시지 앱처럼 블러되며 사라지게.
  - `.topbar` 자체는 투명. `::before` 베일이 툴바 높이 + 아래 20px(`--topbar-feather`)까지 덮고 `backdrop-filter: blur(var(--topbar-blur)=22px) saturate(1.6)`, 배경 `--topbar-veil`(라이트 rgba(246,246,250,.64) / 다크 rgba(13,14,18,.62)), `mask-image` 로 아래 20px 구간에서 투명하게 페이드. `z-index:-1`(툴바 스태킹 컨텍스트 안)이라 제목·모델 선택기·`+` 버튼은 선명하게 유지, `--edge-fade`·`.topbar::after` 제거.
  - `prefers-reduced-transparency`·`@supports not backdrop-filter` 폴백은 `::before` 를 불투명(`--bg-cell`)으로, 마스크·블러 해제.
- 검증: 브라우저 실측(긴 대화 8메시지, scrollTop 293 → 파란 말풍선이 툴바 0~56px 뒤를 지나며 56~76px 페더로 부드럽게 이어짐, 하드 컷 없음, 라이트·다크) `docs/screenshots/ui-topbar-blur-light.png`·`ui-topbar-blur-dark.png`. 테스트 `test_topbar_scroll_blur_veil` +1 → **186 passed**.
- ※ 뒤이어 4겹 점진 블러 + unslop 작업으로 교체됨(아래 'UI unslop' 절).

## UI unslop (2026-12-16) — 폰트는 사용자 지시대로 그대로

- **상단 스크롤 블러 → 4겹 점진 블러**: 툴바 `::before`(blur 22px·saturate 1.6·`--topbar-veil` 64/62%·페더 16px) + `.topbar-blur` 안 `<i>` 3겹(8px→34px, 3.5px→80px, 1.5px→140px, 마스크는 툴바 하단에서 투명→불투명으로 시작해 아래로 갈수록 흐려짐이 풀림). 툴바→대화 영역이 끊기지 않고 이어짐. 라이트·다크 확인.
- **폰트 불변**: 글꼴·굵기·자간·크기 토큰 손대지 않음.
- **표면·색**: `--wallpaper` 3색 radial 그라디언트 → 단색(`#eceef2`/`#0b0c10`), `--content-bg` 불투명(`#f6f6fa`/`#0d0e12`). 사이드바 유리 제거 → `--bg-grouped` + 헤어라인. 입력 도크 유리 제거 → `--bg-cell` + 헤어라인 + `--shadow-1`. 유리는 툴바 스크롤 베일 한 곳만. 그림자는 떠 있는 표면(모델 메뉴·검색 팝업·모달·입력 도크·토스트)만 남기고 `.examples`·`.group`·`.usage-card`·`.panel`·`.card`·세그먼트 active 에서 제거. 승인/질문 카드 `border-left: 4px` 액센트 띠 제거.
- **여백 8px 그리드**: px 리터럴 약 50곳을 `--sp-*` 로 스냅(버튼·입력·배지·카드·탭·모달·표 등). topbar 좌우 `var(--sp-6)` 통일, view 하단 `calc(var(--sp-7) * 3)`, 토스트 bottom 동일. 페이지 폭 820(`wide` 포함)·스킬 편집 1080·빈 채팅 680·`.card` 최대폭 100%.
- **컴포넌트·카피**: 페이지 제목 40px 아이콘 박스(`.page-icon`) 제거, 빈 채팅 예시 줄 글리프(`.ex-glyph`) 제거(글자만). MCP 카드 배지 4→상태 배지(+꺼짐일 때만 `꺼짐`)와 `transport · 명령` 텍스트. "새 세션"→"새 대화"(index·app.js 라벨), 빈 채팅 카피 "오늘은 뭘 해볼까요?"·부제 갱신, 온보딩 완료 토스트 문구 변경. 화면 전환 슬라이드 제거(120ms 페이드만).
- **버그 수정**: `[hidden] { display: none !important; }` — `.stage-note`(flex)가 hidden 을 덮어 빈 회색 막대가 보이던 문제 해결. 외부 API 키 이름 placeholder 축약(`이름 (예: my_key)`).
- **검증**: 테스트 `test_topbar_scroll_blur_veil` 갱신 + `test_unslop_surface_spacing_and_copy_guards` 추가 → **187 passed**(당시 수치). 브라우저 실측 스크린샷 `docs/screenshots/ui-unslop-empty.png`·`ui-unslop-empty-dark.png`·`ui-unslop-settings.png`·`ui-topbar-blur-light.png`·`ui-topbar-blur-dark.png`.

## 남은 일 — 최신 현황 (2026-12-16, M4-3 기준)

**완료된 과거 잔여**
- [x] 스킬 편집기 고도화(버전 기록·되돌리기·실패 3회 보강 제안) — M2-4A·B
- [x] 기억 '물어보고 저장' 카드 / 승인 카드 '이번 대화 동안 허용' — M2-4C·D
- [x] 대화 검색·이름 변경·내보내기·백업/복원 — M2-5
- [x] 첫 실행 마법사 5단계 — M2-6 / 포터블 EXE(onedir·zip) — M2-7
- [x] MCP 서버 연결 — M2-8
- [x] 최종 답변 토큰 스트리밍 · Hermes식 스킬 큐레이터 — M3-3
- [x] Hermes 감사 S급 잔여 6종 — M4-2
- [x] 기본 스킬 39개 한국어 재작성 · 원문 동봉 파일 선별 — M4-3
- [x] M5-1 차별화 1단계 — 윈도우 폴더 정리 비서(이동 도구 4종·승인 1장·되돌리기·기본 스킬 `folder-organizer`) — 2026-12-17

**남은 것·보류**
- [x] 배포용 제목 글꼴 OFL 교체 — NemoBandeut(2026-12-17 완료)
- [x] EXE 재포장 + Inno Setup 설치 파일 — 2026-12-17 완료(`dist/Broccoli` 85.2MB · portable zip 43.5MB · `Broccoli-Setup-0.1.0.exe` 36.4MB, 계획서 `docs/plan-packaging.md` D1~D10 + L1·L2·L3·C1)
- [ ] (선택) `scripts/live_check.py`(실공급자 키로 짧은 실연결 점검) 미작성 — 앱 화면으로 실공급자 대화는 확인됨
- 보류·제외 유지: `tool_search`(A5) · 쉘 훅(A6) · 음성 TTS/STT(B2) · 코드 실행 커널(B6)
- 게임웨이·메신저·멀티에이전트·실시간 음성 등 Hermes 설정 572키는 범위 밖(제외)

## M3 준비 — hermes-agent 기능 감사 수용 (2026-12-16)

- 다른 프로필 세션(분석 전용)이 남긴 감사 문서 3개를 docs/ 에 추가·커밋: `docs/hermes-agent-feature-audit.md`(본 보고서: 102섹션·1,014키 판정, S급 8·A급 10·B급 8), `docs/hermes-agent-settings-full.md`/`.tsv`(전체 키 카탈로그), `docs/HANDOFF-hermes-audit.md`(인수인계).
- 수용 전 확인(이 세션): 기준선 **187 passed**(당시 수치; 감사 문서의 186 은 그 뒤 UI unslop 커밋 `34cf5f7` 의 +1 전 숫자) · HEAD `34cf5f7` · 스키마 v6 · 추천 붙임 지점(`core/runner.py` 스텝 루프, `core/prompts.py` `HARD_RULES`, `core/policy.py` `check()`, `repo.expire_stale`, `repo.update_run` 의 `updated_at`, `app_settings` JSON 저장)이 실제 코드와 일치. 감사 문서의 "브로콜리 현황" 도 맞음(`HARD_RULES` 문장만, 같은 모델 재시도 없음, 질문 대기 만료 없음, `ask_user` 대기만 무기한).
- 다음 단계: **M3-1 루프 안전·프롬프트** — 승인용 계획서 `docs/plan-m3-1.md` (D1~D7, 전부 A 추천). 승인 대기 중이며 승인 전 코드 변경 없음.
- 참고: 감사 때 쓰던 `hermes-agent` 클론은 이 PC에 남아 있지 않다(다른 프로필 임시 폴더). 필요하면 다시 얕은 클론.

## M3-1 완료 — 루프 안전·프롬프트 (2026-12-16, 계획서 `docs/plan-m3-1.md`, 승인 D1~D7 모두 A)

- **A 반복 호출 가드** `core/guardrails.py`(신규) + `core/runner.py`: 세 가지 반복 — `exact_failure`(경고 2/중단 5), `same_tool_failure`(3/8), `idempotent_no_progress`(2/5, 읽기 전용 도구가 같은 인자로 같은 결과). 경고는 도구 결과 관찰 끝에 `[반복 감지] …` 안내(steer), 중단은 `failed`/`loop_detected`. 웹 검색 상한(`loop_caps.max_web_searches` 50)은 실행 전 검사(관찰에 안내, 실행 안 함). 판정은 `tool_calls` 기록만으로 계산 → 승인·질문 대기로 재개돼도 카운트 유지. 실패로 세는 상태: failed·denied·canceled. 임계 0 = 그 항목 끄기.
- **B 프롬프트 실행 규율** `core/prompts.py`: 지침 블록 5종(`TASK_COMPLETION_GUIDANCE`·`TOOL_USE_ENFORCEMENT`·`EXECUTION_GUIDANCE`·`VERIFY_GUIDANCE`·`PARALLEL_GUIDANCE`(변형))을 `HARD_RULES` 앞에 배치, `build_system_prompt(guidance=...)` 로 켜진 것만(기본 None = 전부). 설정 키 `agent.task_completion_guidance`·`agent.tool_use_enforcement`·`agent.execution_guidance`·`agent.parallel_tool_call_guidance`(기본 true).
- **C verify_on_stop**: `fs_write`/`fs_delete` 로 코드 확장자(`CODE_EXTS` 23개, .md·.txt 제외)를 바꾼 run 이 `fs_read`(같은 파일)·`shell_exec`·`fs_list`(부모 폴더) 검증 없이 respond 하려 하면 `verify_nudge` 스텝을 남기고 한 번 더 묻게 함. `agent.max_verify_nudges` 기본 2, 마지막 남은 스텝에서는 넛지 생략(단계 상한에 걸려 답을 못 하는 일 방지).
- **D 실행 안전 4종**(`agent.*`): ① `run_budget_seconds` 600초 — 실행이 도는 동안만 세고(승인·질문 대기 제외) 초과 시 `failed`/`run_budget_exceeded`, 80% 경과 시 `[안내] 시간이 얼마 남지 않았어요…` ② `api_max_retries` 2 — 같은 모델에 transient/rate_limit 만 재시도(대기 1s→2s, `runner.RETRY_DELAYS` 를 테스트에서 0으로), auth·permanent 는 재시도 안 함·auth 는 폴백도 안 함 ③ `empty_response_guard` — 빈/해석 불가 플래너 응답이 누적 3회면 `failed`/`empty_response_guard`(교정 요청 최대 2회 반복; 끄면 예전처럼 2회에서 `planner_output_invalid`) ④ `budget_warning_ratio` 0.75 — 단계 상한 75% 도달 시 `[안내] 단계 상한이 가까워요…`.
- **E clarify_timeout**(기본 90초, 0=끔): 타이머 스레드 없이 `repo.expire_stale` 이 `runs.updated_at` 기준으로 `waiting_input` 실행을 `canceled`/`clarify_timeout` + notice·done 이벤트로 정리(기존 라우트 5곳·runner 진입부에서 지연 실행).
- **계획과 달라진 점**: ⓐ 시간·단계 안내를 `build_system_prompt` 인자 대신 `[안내]` 사용자 메시지로 붙임(시스템 프롬프트는 실행 구간마다 한 번만 만들어져 실행 중 조건 변화를 반영 못 함) ⓑ 지침 블록은 4종이 아니라 5종(parallel 포함) ⓒ `verify_on_stop` 검증 인정에 `fs_list`(수정 파일의 부모 폴더)도 포함(삭제 검증용) ⓓ `run_budget_seconds` 는 소수 허용(테스트용).
- **API**: `routes_settings.py` `USER_SETTING_KEYS` 17 → **35개**(가드 7 + agent 11), 새 숫자/불리언 설정 검증(422). 스키마 v6 유지(마이그레이션 없음), 화면 변경 없음(설정 화면 노출은 M3-2).
- **검증**: 테스트 +22 → **209 passed** — `tests/test_guardrails.py` 11(순수 함수 5 + 실행기 통합 6: 경고 관찰·무진행 하드스톱·exact 5회 하드스톱·질문 재개 후 카운트 유지·임계 0 비활성화·설정 검증 왕복), `tests/test_m3_safety.py` 11(B 2·C 2·D 5·E 2). 기존 테스트 2개 갱신(`test_loop`: 빈 응답 3회 → empty_response_guard, max_steps 테스트는 서로 다른 파일 읽기로 가드 회피; `test_api_llm` 폴백 테스트 `RETRY_DELAYS=(0,0)`), `tests/fakes/fake_llm.py` 에 `fail_next`(앞 N번만 실패) 추가.
- 화면 변경이 없어 브라우저 실측은 생략(실행기·API 경로는 TestClient 통합 테스트로 확인).
- 다음: **M3-2 설정·보안 세분화** — 승인용 계획서 `docs/plan-m3-2.md`.

## M3-2 완료 — 설정·보안 세분화 (2026-12-16, 계획서 `docs/plan-m3-2.md`, 승인 D1~D8 모두 A)

- **A 사이트 차단 목록** `core/web_policy.py`(신규): `security.website_blocklist` = `{enabled, domains}`. 소문자·`fnmatch`, 와일드카드 없으면 서브도메인 포함(`example.com` → `www.example.com`). `fetch_url` 은 실행 전 도구 오류(`policy`), `web_search` 는 결과에서 걸러 내고 `blocked_count`·안내. `ToolContext.blocked_domains` 로 전달(차단 목록이 꺼져 있으면 빈 튜플).
- **B 지침 파일 보호** `core/policy.py` `protected_spec(settings)`/`is_protected`: 데이터 폴더의 `SOUL.md`·`MEMORY.md`·`vault.dat`·`location.txt`·`data/hermes.db*`·`skills/**/*.md`. `policy.check(..., protected=...)` 이 `fs_write`/`fs_delete` 를 **자율 모드에서도 승인**으로 돌리고, '이번 대화·앞으로 항상 허용'·영구 허용보다 우선한다(읽기 전용 거부는 그대로). 승인 카드의 `allow_for_session`·`allow_for_always` 도 보호 파일은 False.
- **C 전화번호 마스킹** `secrets/redact.py`: 한국 휴대전화(`010-1234-5678`·`010 1234 5678`·`01012345678`·`+82 10-1234-5678`)·유선(`02-123-4567`·`031-1234-5678`) → `[PHONE]`. 카드·주민번호 패턴을 먼저 적용, 금액·날짜·버전은 건드리지 않음. `security.redact_phone_numbers`(기본 true) — `PUT /api/settings` 에서 즉시 `set_phone_masking()`, 앱 시작 때 `maintenance.startup` 이 DB 값으로 반영. `redact(text, phone=False)` 로 호출별 끄기 가능.
- **D 승인 강화** `approvals.deny`(기본 내장 5개 `rm -rf *`·`git push --force*`·`shutdown*`·`format *`·`reg delete *`, 설정 키가 없을 때만 기본값, 저장한 목록이 기준 — 빈 목록 = 끄기): `shell_exec` 명령을 대소문자 무시 `fnmatch` 로 자율·승인 모드 모두에서 거부. `command_allowlist`('앞으로 항상 허용'): 승인 카드 체크박스(`allow_for_always`) → 승인 시 `fs_write:<부모 폴더>`·`http_request:<메서드>:<호스트>`·`shell:<명령 한 줄>` 범위 키를 `app_settings` 에 저장(재시작 유지), `policy.check(persistent_allow=...)` 가 승인 모드에서 카드 없이 허용. `fs_delete`·보호 파일은 저장 불가. 설정 화면 '영구 허용 목록'에서 [삭제].
- **E 기억 넛지·상한** `memory.nudge_interval`(기본 10, 0=끔): 사용자 메시지 수가 N의 배수인 턴에 `[안내]` 메시지로 "오래 남을 사실은 '기억할 것: …' 한 줄" 안내. `memory.memory_char_limit`(기본 **2,200**, 0=상한 없음): `MEMORY_PROMPT_LIMIT` 상수 1500→2200, `memory.char_limit(conn)` 를 `memory_prompt_text`·`append_memory_patch`·`write_memory_md`·`reflection` 이 사용, `GET/PUT /api/memory` 도 설정값 반환.
- **F 자동 정리·캐시·압축** `core/maintenance.py`(신규): `prune_sessions` — `sessions.auto_prune`(기본 꺼짐)·`retention_days` 90·`min_interval_hours` 24, 진행 중 run 있는 대화·최근 대화 보존, 결과 `sessions.last_prune` 저장 → `GET /api/health` 의 `last_prune`. `tools/web.py` 검색 캐시 — `web.cache_enabled`(true)·`web.cache_ttl_minutes` 20, `<데이터 폴더>/cache/web/<해시>.json`, 같은 검색(대소문자 무시·max_results 포함)은 `cached: true` 로 반환, 결과 없음·오류는 캐시 안 함, `fetch_url` 본문은 캐시 안 함. `core/compression.py` — `compression.protect_first_n` 3(첫 3개 메시지 요약 제외)·`min_tail_user_messages` 1(꼬리에 사용자 메시지 남도록 원문 유지 구간 확장)·`max_attempts` 3(요약 예외·빈 요약 재시도).
- **G 도구 출력·로그** `tool_output.max_chars` 4000(기본 유지)·`max_lines` 200·`max_line_chars` 2000 — `runner._obs_text(observation, cfg)` 가 관찰 텍스트에만 적용(도구 원본 상한 유지). `logging.level`(info)·`logging.max_size_mb` 5·`logging.backup_count` 3 — `maintenance.rotate_logs`(시작 시 `logs/*.log` 회전 `.1~.N`), 창 모드 진단 로그는 `RotatingFileHandler`(`maintenance.log_config`).
- **H 설정 화면 '안전·정리' 섹션** `web/settings.js` `renderSafety`/`paintSafety`: 차단 목록(켜기+도메인)·명령 금지 규칙·영구 허용 목록([삭제])·기억 상한/넛지 간격·대화 자동 정리+보관 일수·전화번호 가리기·웹 검색 캐시+유지(분) → [안전 설정 저장]. `web/chat.js` 승인 카드에 [앞으로 항상 허용] 체크박스(`always_allow`). **버그 수정**: `renderSettings` 에 `var H = window.Hermes || {}` 누락 → `H.api("/api/onboarding")` 가 `ReferenceError` 를 내 `reload()`(동작 섹션·AI 연결 패널·새 섹션 값 채우기)가 통째로 안 돌던 기존 버그(설정 화면이 '불러오는 중…'으로 남음) 수정.
- **설정 키**: `USER_SETTING_KEYS` 35 → **57개**(M3-2 22키 추가), 목록/객체/로그 수준 검증(422). **스키마 v6 유지(마이그레이션 없음)**.
- **검증**: 테스트 +22 → **231 passed** — `tests/test_m3_2_security.py` 13(A 3·B 3·C 2·D 5), `tests/test_m3_2_ops.py` 8(E 2·F 4·G 2), `tests/test_web.py` +1(안전·정리 UI·항상 허용 체크박스 정적 가드). 기존 테스트 갱신: `test_compression.py` 2개(첫 3개 보호 반영 — count 14→11, `옛날이야기-000` 제외).
- **브라우저 실측**(가짜 공급자 18901 + `HERMES_KR_DATA_DIR` 임시 폴더, 1280×900): 설정 → '안전·정리' 값(차단 켜짐·기본 금지 5줄·기억 2200/10·정리 꺼짐/90·전화번호 켜짐·캐시 켜짐/20) → 도메인 `example.com`/`*.ads.example`·기억 1800·넛지 8·정리 켜짐 60·캐시 끔 저장 → 토스트 + `/api/settings` 저장 확인. 승인 카드 실측: `fs_write` 카드에 `session-allow`·`always-allow` 체크박스 → 항상 허용 체크 후 [실행] → 안내 "'앞으로 항상 허용'으로 저장했어요" + `command_allowlist`에 `fs_write:<폴더>` → 설정 목록에 표시 → [삭제] → 목록 비움·저장 확인. 스크린샷 `docs/screenshots/m3-2-settings-safety.png`.
- 참고: git-bash 에서 네이티브 python 에 `HERMES_KR_DATA_DIR=/c/...` 형태(MSYS 경로)를 주면 `C:\c\...` 로 잘못 해석된다 — `C:/...` 형식으로 넘길 것.
- 다음: **M3-3 스킬 큐레이터 + 최종 답변 스트리밍** — 승인 후 실제 공급자(OpenGateway)로 스트리밍 체감까지 검증 예정.

## M3-3 완료 — 스킬 큐레이터 + 최종 답변 스트리밍 (2026-12-16, 사용자 사전 승인: "M3-2가 끝나면 이어서 바로 M3-3")

- **A 최종 답변 스트리밍** (프로토콜 변경 없음 — 부분 파싱 방식)
  - `core/planner.py` `partial_respond_text(buffer)`: 스트림으로 들어오는 JSON 조각에서 `"action":"respond"` 가 확정된 뒤에만 `text` 문자열을 부분 해석한다(도구·질문 계획이면 None → 토큰을 흘리지 않음). `\n \t \" \\ \/ \uXXXX`(서로게이트 쌍 이모지 포함) 이스케이프는 **완성된 것만** 해석하고 버퍼 끝에서 잘린 이스케이프는 다음 조각을 기다린다. 닫는 따옴표 뒤 필드는 무시.
  - `core/runner.py` `call_llm(..., on_delta=, on_reset=)`: `on_delta` 를 주면 `provider.chat(..., stream=True, on_token=on_delta)` 로 부른다. 재시도·2순위 폴백으로 새 스트림을 시작하기 전에 `on_reset()` → 화면의 반쪽 버블을 지우게 함. 사용량 기록(`repo.record_usage`)은 그대로 1호출 1행.
  - `runner` 계획 받기 블록: `streaming.enabled`(기본 true)면 `_on_delta` 가 부분 텍스트를 **`token` 이벤트**(`{delta, text}`)로 남긴다. 송출 간격 = `streaming.buffer_threshold`(24자) 이상 쌓였거나 `streaming.edit_interval`(0.8초) 경과(첫 조각은 즉시), 스트림이 끝나면 미뤄 둔 마지막 조각을 flush(조각 합 == 최종 답변). 형식 오류·도구·질문 계획·`verify_nudge` 보류 시 **`token_reset`** 이벤트를 남겨 화면의 반쪽 버블을 지운다. 최종 `message` 이벤트는 기존 그대로(통째 텍스트) — 클라이언트가 반쪽 버블을 지우고 정식 말풍선으로 교체.
  - `web/chat.js`: `token`/`token_reset` 을 `EVENT_TYPES` 에 추가, `streamRow()/appendStream()/clearStream()` — `.msg.assistant.streaming` 반쪽 버블 + 깜빡이는 `.stream-cursor`(글자는 `streaming.cursor` 설정, 기본 `▉`), `message` 수신·`finishRun` 시 지움. `web/style.css`: `.bubble.streaming`(pre-wrap)·`.stream-cursor`(`stream-blink` 키프레임, `prefers-reduced-motion` 존중).
  - 설정 키 4: `streaming.enabled`(true)·`streaming.edit_interval`(0.8, 0↑)·`streaming.buffer_threshold`(24, 0↑)·`streaming.cursor`(`▉`, 8글자 이하, 빈 값은 `▉`).
- **B 스킬 큐레이터** `core/curator.py` (신규)
  - 판정 기준 = 스킬의 마지막 활동 날짜(`last_used` · `updated` · `created` 중 최신). `core/skills.py`: `mark_skill_used` 가 frontmatter 에 `last_used: YYYY-MM-DD` 를 기록(기존 스킬은 없으면 생략 → updated/created 로 판정), `list_skills` 에 `last_used` 포함.
  - `curator.maybe_run(settings, conn, force=False)`: `curator.enabled`(true) · 마지막 정리 뒤 `curator.interval_hours`(168=7일) · 마지막 사용 흔적(대화·메시지·실행의 최신 시각) 뒤 `curator.min_idle_hours`(2시간) 이 지났을 때만 실행. `stale_after_days`(14)↑ → **stale**(계속 쓸 수 있음, 목록에 '오래 안 씀' 배지), `archive_after_days`(30)↑ → **archived**(`skills.delete_skill` 로 `.trash/<시각>_<슬러그>.md` 이동 + DB 행 삭제 = 목록에서 숨김). 꺼 둔 스킬·날짜 없는 스킬은 건드리지 않음.
  - 정리할 것이 있으면 `curator.backup.enabled`(true)일 때 `backups/skills-backup-<시각>-<마이크로초>.zip` 으로 `skills/*.md` 백업 후 최근 `curator.backup.keep`(2)개만 남김(파일명 마이크로초로 같은 초 중복 방지). `curator.archive_ttl_days`(0) > 0 이면 archived 휴지통 파일을 그 일수 뒤 삭제.
  - 상태는 `app_settings` `curator.state` JSON(`last_run_at`, `stale[]`, `archived[{slug,name,file,archived_at}]`, `last{}`) — **스키마 v6 유지**.
  - `core/maintenance.py` `startup()` 에 `"curator": curator.maybe_run(...)` 추가(시작 시 유휴·간격 조건일 때만).
  - API `api/routes_memory.py`: `GET /api/skills` 각 항목에 `status`(active|stale) 추가, `GET /api/skills/curator`(상태), `POST /api/skills/curator/run`(force 실행) — `/api/skills/{slug}` 보다 먼저 등록. `web/skills.js` 목록에 '오래 안 씀' 배지(`badge stale`), `style.css` 스타일.
  - 설정 키 8: `curator.enabled`(true)·`interval_hours`(168)·`min_idle_hours`(2)·`stale_after_days`(14)·`archive_after_days`(30)·`archive_ttl_days`(0)·`backup.enabled`(true)·`backup.keep`(2).
- **설정 검증**: `USER_SETTING_KEYS` 57 → **69개**(M3-3 12키), 숫자/불리언/커서 길이 422 검증. `tests/fakes/fake_llm.py`: `script` 가 있으면 **스트리밍도** 스크립트를 4글자씩 잘라 흘려보냄(부분 JSON 파싱 테스트용, OpenAI·Anthropic SSE 양쪽). `tests/test_loop.py` 등 기존 테스트는 스트리밍 기본 켜짐 상태로 그대로 통과.
- **검증**: 테스트 +13 → **244 passed** — `tests/test_m3_3.py`: 부분 파서 단위 1, 스트리밍 통합 4(token→message 순서·조각 합==최종 답·누적 text), 도구 계획 무토큰 + 깨진 respond 리셋 1, 스트리밍 끄기 1, 설정 검증 1, verify_nudge 리셋 1, UI 정적 가드 1, 큐레이터 6(정책 stale/archive/disabled/백업, 조건 disabled/active/interval, ttl, 백업 keep, API+startup, last_used). 기간이 지난 스킬은 테스트 헬퍼가 frontmatter 날짜를 되돌려 시뮬레이션.
- **실제 공급자(OpenGateway) 실측** — 키는 **실행 시 환경변수로만** 넘겨 `POST /api/providers/custom/key`(금고 UI와 같은 경로, DPAPI `vault.dat`)에 저장, 프로젝트 파일·커밋에는 평문 없음. 임시 데이터 폴더(`HERMES_KR_DATA_DIR`, `C:/...` 형식) + `http://127.0.0.1:8781`:
  - 연결 테스트 성공(`ok`, 모델 1개 `deepseek/deepseek-v4.1-flash-eco`, 34ms).
  - 긴 답변(8줄, 도구 단계 뒤 respond): `token` 이벤트 **22개**, 첫 토큰 25.86s → 마지막 토큰 30.99s(5.13초에 걸쳐 도착), 조각 합 == 최종 `message` == 541자, 최종 `message`·`done`(completed).
  - 짧은 인사(기본 설정 0.8초/24자): 첫 토큰 **0.91s**, 2개 토큰, 1.22s 완료(체감 지연 대폭 감소).
  - **브라우저(CDP) 실측**: 앱 채팅에서 질문 전송 → `.msg.assistant.streaming` 버블이 1.28s에 22자로 나타나 `▉` 커서와 함께 62→102→160→198→238→279→318→356자로 자라다 4.66s에 사라지고 최종 말풍선(342자, 마크다운 렌더)으로 교체됨(표본 9개).
  - 실측 중 발견: `llm.max_tokens` 는 사용자 설정 키가 아니라 422(의도대로). `HERMES_KR_DATA_DIR` 에 MSYS 경로(`/c/...`)를 주면 `C:\c\...` 로 잘못 생성됨(기존 기록과 동일) → `C:/...` 사용.
- 다음: **M3-4 모델·도구 확장** (A3 작업별 보조 모델 · A4 폴백 목록 · A5 tool_search · A8 프로젝트 지침 파일 · A9 진단·시간대 · A10 외부 스킬 폴더) — 승인 필요 항목은 사용자 보고 참조. B급(cron·음성·이미지)은 사용자 지시로 보류.

## M3-4 완료 — 모델·도구 확장 (2026-12-16, 계획서 `docs/plan-m3-4.md`, 승인 D1~D6 A안 · A6 쉘 훅 제외)

- **A 작업별 보조 모델 슬롯 (D1)** — `llm/registry.py`: `AUX_SLOTS=("compression","title","reflection")`, `slot_target(conn, slot)` = `auxiliary.<slot>` `{provider, model}`, `aux_target(conn, slot=None)` = 슬롯 → `llm.aux_model` → None. `runner` 압축은 `aux_target(conn, "compression")`, `reflection._targets(conn, "reflection")`·`_call_json(..., slot="reflection")`.
  - **대화 제목 자동 짓기** `core/title.py`(신규): `routes_chat.post_message` 가 첫 메시지로 제목을 자동 채운 세션에 표식 `title_auto.<session_id>`(=시도 횟수)를 남기고, run 완료 뒤 백그라운드(`reflection.reflect_run` → `title.maybe_generate_title`, `settings.reflection_enabled` 게이트)에서 제목 슬롯으로 1회 요청 → `sanitize_title`(따옴표·#·불릿·`제목:` 머리말·코드펜스 제거, 첫 줄, 공백 합침, 24자) → `sessions.title` 갱신 + 표식 제거 + 이벤트 `title`({session_id,title}) + `llm_usage purpose='title'`. 3회 실패 시 포기(처음 제목 유지). 사용자가 제목을 정한 대화(`POST /api/sessions {"title":…}`)는 표식을 남기지 않아 건드리지 않음. 설정 `title.auto`(true, 끄면 표식만 두고 호출 안 함).
  - `chat.js`: `EVENT_TYPES`·done 뒤 후속 구독에 `title` 추가 → `H().loadSessions()` 로 사이드바·상단 제목 새로고침. **테스트 픽스처**: `conftest.reflect_client` 는 `title.auto=False` 를 심어 기존 reflection 테스트의 가짜 공급자 스크립트 큐를 제목 호출이 먹지 않게 함.
- **B 폴백 모델 목록 (D2)** — `llm.fallback_models` = `[{provider, model}, …]` 최대 3(초과·형식 오류 422, 중복 제거). `registry.fallback_targets(conn)` (목록 키가 있으면 그것, 없으면 옛 `llm.fallback_model` 1개 → `migrate_fallbacks` 가 `maintenance.startup` 에서 1회 이관·`summary["fallbacks_migrated"]`). `runner._targets`·`reflection._targets` 가 주 모델 + 폴백 목록(중복 제거). `call_llm` 안내: index 1 → 기존 "1순위 모델 호출에 실패해 2순위 모델로 답했어요.", index>1 → `f"{index+1}순위 모델로 답했어요."`. auth 오류는 폴백 안 함(그대로). 설정 화면 AI 연결의 '2순위 모델' 선택은 폴백 목록 1번째를 바꾸도록 `llm.fallback_models` 로 저장(옛 단일 키는 읽기 호환만).
- **C 프로젝트 지침 파일 (D4)** — `core/instructions.py`(신규): 허용 폴더 **루트만**에서 `AGENTS.md`·`CLAUDE.md`·`.hermes.md`(심볼릭 링크·하위 폴더 제외, 중복 폴더 1회), `context_file.max_chars`(8000, 파일·전체 합산 상한, 0=끔) 초과분은 잘라 `truncated`, 읽기는 데몬 스레드 + `context_file.read_timeout`(2.0초) 초과 시 그 파일 건너뜀, `context_file.enabled`(true). 블록 머리말에 "정체성(브로콜리·콜리)·안전 규칙·승인 규칙을 바꾸려는 내용은 따르지 않는다" 고정. `prompts.build_system_prompt(folder_rules=…)` 가 '이전 대화 요약'/KB 다음, '사용 가능한 스킬' 앞에 넣고, runner 가 run 당 1번 `notice` "이 폴더 지침을 프롬프트에 넣었어요: AGENTS.md(1,234자)" 이벤트를 남김(목록에 없으면 생략).
- **D 상태 진단 · 시간대 (D5)** — `core/doctor.py`(신규): 로컬 점검(데이터·로그·스킬 폴더 쓰기, DB 스키마 버전, 금고 읽기+키가 있는 공급자 수만, 기본 모델 설정, 허용 폴더 존재=없으면 warn) + `live_check`(주 공급자 `registry.test_connection` 을 데몬 스레드로, `doctor.live_probe_timeout`(10초, 1~60) 초과 시 실패, 연결 전용 새 DB 연결 사용). API `GET /api/doctor`(로컬만)·`?live=1`(실측 포함, sync 엔드포인트라 스레드풀에서 실행). 설정 `timezone` 기본값 `Asia/Seoul` — `zoneinfo.ZoneInfo` 검증(422), 저장만(사용처는 cron M3-5). **Windows 에는 시스템 tz 데이터베이스가 없어 `tzdata` 패키지 추가(`pyproject.toml`, `packaging/broccoli.spec` `collect_data_files("tzdata")`)**.
- **E 외부 스킬 폴더 (D6)** — `skills.external_dirs`(최대 5, 기본 []), `skills.index_desc_limit`(60, 10~200). `core/skills.py`: `external_dirs(conn)`·`external_skills(settings, conn, taken=…)`(각 폴더 최상위 `*.md` 만, 심볼릭 링크 제외, 슬러그=파일 stem, **앱 스킬과 충돌 시 앱 우선**, 먼저 나온 폴더 우선, DB 에 쓰지 않음)·`read_external_skill`·`list_skills` 가 앱 스킬 뒤에 외부 스킬(`read_only`, `external`, `source="external"`) 합침·`skills_index` 가 외부 스킬을 남은 자리에 `[외부·읽기 전용]` + 본문 경로로 포함하고 한 줄 설명을 `index_desc_limit` 로 자름(앱 스킬에도 적용).
  - 도구 읽기: `ToolContext.extra_read_roots` + `tools/fs.resolve_path(..., write=False)` — 외부 스킬 폴더는 **읽기만**(`fs_list`/`fs_read`/`fs_search`), `fs_write`/`fs_delete`/미리보기는 `write=True` 라 거부(policy). `runner._config` `external_skill_dirs`, `_tool_context` 가 전달. 큐레이터는 외부 스킬을 판정하지 않음.
  - API: `GET /api/skills` 항목에 `read_only`·`external`, `GET /api/skills/{slug}` 가 앱 스킬 없으면 외부 스킬 본문 반환(`read_only: true`), 외부 슬러그 PUT/PATCH/DELETE 는 404. `web/skills.js`: 목록 배지 "외부 · 읽기 전용", 편집기 읽기 전용(input readOnly, 저장·켜기·삭제·버전 버튼 없음, 경로 표시).
- **F 설정 화면 '모델·도구' 섹션** `web/settings.js` `renderM34`/`paintM34`(`#m34-section`): 보조 모델 슬롯 3칸(공급자 select + 모델 ID), 대화 제목 자동 짓기 체크, 폴백 목록 3줄(비움 버튼), 지침 파일(켜기·글자 상한·타임아웃), 외부 스킬 폴더 textarea·설명 길이, 시간대·실측 타임아웃, [모델·도구 설정 저장], [상태 진단] → `GET /api/doctor?live=1` 결과(정상/주의/문제 배지).
- **설정 키**: `USER_SETTING_KEYS` 69 → **81개**(M3-4 12키: auxiliary.* 3, title.auto, llm.fallback_models, context_file.* 3, doctor.live_probe_timeout, timezone, skills.external_dirs, skills.index_desc_limit). 숫자/불리언/목록/시간대/슬롯 검증 422.
- **스키마 v6 → v7** (계획의 "v6 유지"에서 변경): `llm_usage.purpose` CHECK 에 `'title'` 추가. `schema.sql` 갱신, `migrate.py` `USAGE_PURPOSES`+`_ensure_usage_purposes` 가 새 purpose 가 빠진 옛 테이블을 rebuild(업그레이드 경로), `SCHEMA_VERSION=7`. 테스트·화면의 "스키마 vN" 리터럴 갱신(`test_db`, `test_kb`, `test_web`, `settings.js`).
- **수동 가짜 서버** `scripts/fake_openai.py`: `stream=true` 요청에 OpenAI SSE 로 8글자씩 흘려보내는 `_send_sse` 추가(M3-3 스트리밍 기본 켜짐 이후 수동 UI 확인에서 빈 응답으로 보이던 문제 수정).
- **검증**: 테스트 +22 → **266 passed** — `tests/test_m3_4.py` 22개(슬롯 우선순위·검증, 압축 슬롯 사용, reflection 타깃 우선순위, sanitize 규칙, 제목 직접 성공(슬롯·usage·이벤트·표식 제거), 3회 실패 포기, 사용자 제목·title.auto 끔, 백그라운드 제목(첫 run 후 1회·usage), 폴백 목록 순서·422·4순위 안내, 레거시 이관·읽기, auth 폴백 없음, 지침 collect 규칙·타임아웃·프롬프트 주입+notice·프롬프트 순서, doctor 로컬/API·live 실측 ok/실패/타임아웃·주 모델 없음, timezone·doctor 설정 검증, 외부 스킬 목록/충돌/읽기 전용/API/DB 미기록, 프롬프트 카탈로그+설명 길이, 도구 읽기 전용 강제+큐레이터 무시, UI 정적 가드).
- **브라우저 실측**(가짜 공급자 18901 + `HERMES_KR_DATA_DIR` 임시 폴더, 1280×900): 설정 '모델·도구' 섹션 렌더(슬롯 값 custom/fake/model-b · 폴백 2줄 · 지침 8000/2 · 외부 폴더 경로 · 60 · Asia/Seoul · 10) → [저장] 으로 설명 길이 45·제목 자동 끔 저장 → `/api/settings` 반영 확인 → 되돌림. [상태 진단] → "이상 없음 · 공급자 실측 포함" 8항목 정상(스키마 v7, 실측 4~27ms). 채팅: "이 폴더 지침을 프롬프트에 넣었어요: AGENTS.md(52자)" 안내 1회, 스트리밍 답변 말풍선, 백그라운드 자동 제목 "브로콜리 폴더 규칙 확인" 이 상단 제목에 반영. 스킬: '외부 · 읽기 전용' 배지 + 읽기 전용 편집기(버튼 없음, readOnly, 경로 표시). 지침·외부 스킬이 실제 시스템 프롬프트에 들어간 것도 가짜 서버 `/__requests` 로 확인. 스크린샷 `docs/screenshots/m3-4-settings-tools.png`, `docs/screenshots/m3-4-doctor.png`.
- 참고: 실제 앱 시작 시 온보딩 모달이 남아 있으면 설정 스크린샷을 가리므로 온보딩 완료(`onboarding_done`) 후 촬영. 또 브라우저에서 같은 주소+해시만 바꾼 `goto_url` 은 새로고침되지 않는다(쿼리 난수 추가).
- 다음: **M3-5 예약 작업(cron) — 별도 설계 필요(사용자 지시로 B급 보류 중)**. 남은 A급 중 쉘 훅(A6)은 제외, `tool_search`(D3)는 보류.

## M3-5 완료 — 예약 작업(cron): 앱 안 데몬 스레드 스케줄러 (2026-12-16, 계획서 `docs/plan-m3-5.md`, 승인 D1~D9 모두 A)

- **기준선 → 결과**: M3-4 커밋 `182ae22`(266 passed, 스키마 v7, 설정 키 81개) → **289 passed**, 스키마 **v8**, 설정 키 **91개**. B급 보류 1건(cron) 해제. `tool_search`(D3)·쉘 훅(A6)은 계속 제외.
- **의존성**: `croniter>=8.0.0` 추가(`pyproject.toml`·`uv.lock`) — D1 A안. `@daily` 류 별칭은 거부(5필드만), `#`·`L`·`W` 확장도 미지원.
- **A. cron 식 (`core/cron.py`)**: `validate_schedule`(공백 정리·5필드·각 필드 범위/스텝 검사, 잘못된 식 `CronError`)·`next_run(expr, after=, tz=)`(tz-aware, croniter, 결과는 **UTC** 로 변환)·`describe`(프리셋 4종이면 "매일 09:00"·"매주 월요일 09:00"·"매시 정각"·"매월 1일 09:00", 아니면 식 그대로)·`local_text`(설정 tz 기준 `YYYY-MM-DD HH:MM`)·`parse_iso`/`to_utc_iso`. 저장은 `schedule` 정규화 식 + `next_run_at`(UTC ISO 문자열, 사전순 비교). 계산 불가(예: 2월 31일) 식은 422.
- **B. 스케줄러 (`core/cron.py`)**: `Scheduler` 데몬 스레드 1개(`cron-scheduler`, `TICK_SECONDS=15`, `threading.Event.wait(15)` 루프 — `stop()` 이면 즉시 깨어남). `create_app` lifespan 에서 `cron.start_scheduler(settings)` / 종료 시 `stop_scheduler`, `Settings.scheduler_enabled`(테스트 기본 False — `conftest` 두 픽스처에서 끔). 매 tick 자기 DB 연결을 열어 `cron.tick(settings, conn)` 호출(오류가 나도 스레드는 죽지 않고 `last_error` 에 남김).
  - `tick`: `cron.enabled` 꺼짐 → 무동작. due job(`enabled=1 AND paused=0 AND next_run_at <= now`)마다 — 그 job 활성 실행(queued/running) → `skipped/overlap`, 활성 예약 실행 수 ≥ `cron.max_parallel_jobs` → `skipped/busy`, `cron.skip_when_over_budget` 이고 이번 달 `usage_summary.used_pct >= 100` → `skipped/budget`. 통과 시 실행 1건 + `next_run_at` 을 지금 이후 다음 정시로.
  - **놓친 예약(D2)**: 지연이 `late_seconds <= 60` 이면 `trigger='schedule'`, 그보다 크면 `cron.missed_policy == "once"` 이고 지연 ≤ `cron.missed_grace_hours`(24h)일 때만 `trigger='catch_up'` **1회**(몇 개를 놓쳤든), 아니면 `skipped/missed` 기록 후 다음 정시로. 건너뛰어도 `next_run_at` 은 전진. `skip` 정책이면 유예 안이어도 항상 건너뜀.
  - 반환 요약 `{started:[{job_id,trigger,cron_run_id,run_id}], skipped:[{job_id,reason}], advanced:n, enabled}`.
- **C. 실행기 연동 (`core/runner.py`)**: `execute_run` 시작 때 `cron.for_run(conn, run_id)` → `(job_id, mode, max_budget_seconds)` 이면 `cfg["mode"]`(readonly/autonomy)·`cfg["cron"]=True`·`cfg["run_budget_seconds"]=min(전역, job 값)`(job 값 > 0 일 때)·`cfg["memory_nudge_interval"]=0`·`cron_job_id`. 시스템 프롬프트에 `prompts.CRON_RUN_NOTE`("## 예약 실행 안내" — 질문·승인 카드 불가, 승인 필요 도구는 거부) 1블록.
  - **readonly(기본)**: 쓰기·삭제·셸 등 승인 필요 도구는 기존 정책 거부 경로(정책 오류 관찰) — 모델이 다른 방법을 찾거나 보고.
  - **autonomy**: 자율 모드 규칙을 쓰되 **승인 카드가 필요할 상황이면 approval 행을 만들지 않고 그 tool_call 을 `denied` 로 닫고** 관찰 "예약 실행에서는 승인이 필요한 도구(보호 파일 쓰기·삭제 등)를 쓸 수 없어요…" + `tool_calls.error` 기록(초기 add_tool_call 이 error 없이 denied 로 들어가는 경우도 update 로 error 채우도록 수정).
  - `ask_user` 계획 → 질문 카드 없이 **`failed`/`needs_user`** 로 즉시 종료, 오류 문구에 "예약 실행이라 사용자 질문이 필요해 멈췄어요" 가 들어간다.
  - **`max_steps`**: `repo.create_run(..., max_steps=job.max_steps)` 로 그대로 적용(1 이면 도구 1회 뒤 두 번째 계획을 묻지 않고 종료). **`max_budget_seconds`** 는 전역 대신 job 값(1초 테스트: 1.2초 지연 응답 → `failed`/`run_budget_exceeded`).
  - **종료 반영**: `_finish` 에서 `cron.on_run_finished(conn, run_id)` — `cron_runs.status`(completed/failed/canceled)·`finished_at`·`result_text`(최종 답변 앞 `MAX_RESULT_CHARS`=2,000자 또는 오류/질문 문구), job `last_run_at`·`last_status`·`consecutive_failures`(성공 0 / 실패 +1 → `cron.failure_pause_after`(3) 도달 시 `paused=1, pause_reason='failures'`), 오래된 `cron_runs` 정리(최신 `cron.output_retention`(50)개만 남김). `seen_at IS NULL` 인 종료 기록이 안 읽음 개수.
- **D. 실행 시작·정리**: `cron._start_run`/`start_manual` — job 전용 대화 세션 확보(없으면 `예약 · <이름>` 제목으로 생성) → `repo.create_run(goal=job.prompt, max_steps=…)` → `cron_runs(queued)` → `runner.start_run_thread`. 수동 실행은 자동 일시정지와 무관하게 가능(409: 이미 활성 실행이 있으면 `invalid_state`). `cron.reconcile_startup(settings, conn)`(앱 시작, `create_app` 부트스트랩에서 `maintenance.startup` 다음): queued/running 인 `cron_runs` 중 연결 run 이 이미 종료면 그 상태로, run 이 running 이면 run·cron_run 모두 `canceled`/`interrupted`("앱이 꺼져 실행이 중단됐어요") + `done` 이벤트. 자동 재실행 없음.
- **E. 스키마 v7 → v8 (`db/schema.sql`, `config.SCHEMA_VERSION=8`, `db/migrate.py`)**: 새 테이블 `cron_jobs`(id, name, prompt, schedule, mode CHECK, max_steps, max_budget_seconds, enabled, paused, pause_reason, session_id, next_run_at, last_run_at, last_status, consecutive_failures, created_at, updated_at) · `cron_runs`(id, job_id REFERENCES cron_jobs ON DELETE CASCADE, run_id, scheduled_for, trigger CHECK, status CHECK, skip_reason, result_text, created_at, started_at, finished_at, seen_at) + 인덱스 `idx_cron_jobs_due`·`idx_cron_runs_job`·`idx_cron_runs_run`. **기존 테이블 변경 없음** — 업그레이드는 기존처럼 백업 후 `IF NOT EXISTS` 적용(`test_v7_to_v8_adds_cron_tables_with_backup`). 테스트 버전 리터럴 7→8 갱신(`test_db`, `test_kb`, `test_web`, `settings.js`), `test_m3_4` 진단 detail 은 `SCHEMA_VERSION` 사용.
- **F. 설정 키 10개 (`api/routes_settings.py` `USER_SETTING_KEYS` 81→91)**: `cron.enabled`(true) · `cron.missed_policy`("once"|"skip", "once") · `cron.missed_grace_hours`(24, 1~168) · `cron.max_parallel_jobs`(1, 1~5) · `cron.default_mode`("readonly"|"autonomy", "readonly") · `cron.default_max_steps`(6, 1~20) · `cron.default_max_budget_seconds`(180, 0~3600) · `cron.skip_when_over_budget`(true) · `cron.failure_pause_after`(3, 0~20, 0=끔) · `cron.output_retention`(50, 5~200). `timezone` 변경(PUT `/api/settings`) 시 `cron.recompute_next_runs(conn)` 로 모든 job `next_run_at` 재계산(D8).
- **G. API (`api/routes_cron.py`, prefix `/api/cron`)**:
  - `GET /api/cron` → `{jobs:[+next_run_local·describe·is_running·last_run_local], settings:{…10키}, timezone, unread, scheduler:{enabled, running, ticks}}`
  - `POST /api/cron` 201 `{job}` · `PUT /api/cron/{id}` · `PATCH /api/cron/{id}` `{enabled: bool}`(끄면 `enabled=0, paused=1, pause_reason='user'`; 켜면 `enabled=1, paused=0, pause_reason=NULL, consecutive_failures=0, next_run_at` 재계산) · `DELETE /api/cron/{id}` `{ok:true}`(기록 cascade 삭제, 대화 세션은 남김) · `POST /api/cron/{id}/run` `{run_id, cron_run_id, job_id}`(활성 실행 있으면 409) · `GET /api/cron/{id}/runs?limit=` `{job_id, count, runs:[+result_text 앞 200자·…local 시각]}` · `GET /api/cron/runs/{id}` 상세(+ 전체 `result_text`, `tool_calls` 요약) · `POST /api/cron/seen` `{unread: 0}`.
  - 검증 422: 빈 이름·빈 프롬프트·60자 초과 이름·잘못된 cron 식·mode/max_steps(1~20)/max_budget_seconds(0~3600) 범위 밖·알 수 없는 id 404.
- **H. UI (`web/cron.js` 신규 400여 행 · `index.html` · `app.js` · `style.css`)**:
  - 사이드바에 **예약** 메뉴(`data-view="cron"`, 시계 아이콘 `ph-clock`, 안 읽음 배지 `#nav-cron-badge` — `app.js` `loadCronBadge()` 가 시작 때 + 60초 간격으로 갱신, 0이면 숨김). `VIEW_TITLES` 에 `cron: "예약"`, 스크립트 `/cron.js` 는 `memory.js` 다음.
  - 화면: 안내문("브로콜리가 켜져 있을 때만 실행돼요 · 시간대 … · 예약은 사용자가 직접 만들어요") → 새 예약 폼(이름·프롬프트·스케줄+프리셋 4버튼 `data-preset`·모드 select(자율 선택 시 경고 `#cron-f-warn` 표시)·최대 단계·최대 시간·저장/취소·오류 메시지) → job 카드(상태 배지 켜짐/일시정지/실패로 일시정지/실행 중, 모드 배지 읽기 전용/자율, 연속 실패 배지, 스케줄·설명·다음 실행, 최근 실행 요약, 버튼 `data-act`: run 지금 실행 · toggle 일시정지/재개 · runs 최근 기록 · open 대화 열기 · edit 편집 · delete 삭제) → 최근 실행 기록 섹션(`#cron-runs-section`, 실행마다 트리거·상태 배지·시각·결과 요약·[자세히](펼치면 전체 결과+도구 호출 목록)/[대화 열기], 열면 안쪽 스크롤을 기록 제목 위치로) → 공통 설정 `<details>`(켜기·놓친 예약 정책/유예·동시 실행 수·연속 실패 정지·보관 개수·월 한도 건너뛰기·기본 모드/단계/시간 → `PUT /api/settings`).
  - 버그 수정(실측 중 발견): 일시정지 라벨이 사용자 일시정지에도 "실패로 일시정지"로 보이던 것 → `pauseLabel(job)` 으로 `pause_reason==='failures'` 일 때만 그 문구, 사용자 일시정지는 "일시정지".
  - `style.css`: `.nav-badge`, `.cron-card`·`.cron-head`·`.cron-sched`·`.cron-actions`·`.cron-run-row`·`.cron-run-text`·`.cron-run-detail`·`.cron-common`(+`.cron-sched strong` 줄바꿈 방지, `.cron-actions .btn.danger` 오른쪽 정렬) — 색은 토큰 변수만.
- **검증**:
  - 테스트 **+23 → 289 passed** — `tests/test_cron.py` 22개: cron 식 정규화/거부(13종)·tz 변환(서울/UTC/요일 7=일·매월 31일→3월 건너뜀·뉴욕 DST 전환일 단조 증가)·describe/local_text, tick 정시 시작+전진+재실행 없음, 꺼짐/자동 정지/`cron.enabled` 끔, overlap/busy/`max_parallel_jobs` 1→2, 월 한도 초과 skip(+끄면 실행), 놓친 예약 once/catch_up 1회/유예 초과 skip/`skip` 정책, readonly 쓰기 거부+시스템 프롬프트 `## 예약 실행 안내`+전용 세션 제목 `예약 · 이름`+승인 행 0, autonomy 쓰기 허용+승인 행 0, autonomy 보호 파일(`MEMORY.md`)·`fs_delete` 거부(`denied`+error 문구)+파일 보존, ask_user → `failed/needs_user`+질문 카드 0+실패 카운트, `max_steps=1` 두 번째 계획 없음, `max_budget_seconds=1`(1.2초 지연 → `run_budget_exceeded`), 연속 실패 3회 자동 일시정지→tick 무시→PATCH 재개 카운터 0·성공 시 0 복귀, 보관 개수 5 로 오래된 기록 정리, `reconcile_startup`(중단→canceled/interrupted+done, 이미 끝난 run 은 completed), 시간대 UTC 변경 시 09:00 UTC 재계산, 스케줄러 스레드 lifespan 시작/종료·꺼짐 기본, API CRUD·422 9종·일시정지/재개·404·삭제, 수동 실행 409(활성)·기록/상세/안 읽음→seen→삭제 시 대화 유지, 설정 키 검증 12종, UI 정적 가드. `tests/test_db.py` +1(v7→v8 업그레이드·백업·인덱스·기존 세션 보존). `tests/fakes/fake_llm.py` `delay` 필드(시간 예산 테스트용). `tests/test_m3_4.py` 제목 테스트 경합 수정(첫 run 완료를 기다린 뒤 요청 수 비교).
  - **브라우저 실측**(앱 8783 · 가짜 공급자 18901 · `HERMES_KR_DATA_DIR` 임시 폴더 · 1280×900): 예약 화면 빈 상태 → 새 예약 "매분 인사"(`* * * * *`, 읽기 전용, 6단계, 180초) 등록(자율 선택 시 경고 표시 확인) → **스케줄러가 13:38~13:47 매분 자동 실행**(5회 이상 `정시 완료`, 다음 실행 시각 매분 갱신) → [최근 기록] 에 실행 행·[자세히] 에 상태/예정/시작/끝/결과 표시 → [지금 실행] → `즉시 완료` 행 맨 위 추가 → [일시정지] "일시정지" 배지 → [재개] "켜짐"·다음 실행 재계산 → [대화 열기] → `#/chat/s_…` 전용 대화 `예약 · 매분 인사`(콜리 답 말풍선) → 채팅 화면에서 다음 예약 완료 뒤 새로고침 시 사이드바 **예약 배지 "2"** → 예약 화면 열면 배지 사라지고 `unread` 0 → 공통 설정 펼침(값 렌더) → [삭제] → 빈 상태·`0개`. 스크린샷 `docs/screenshots/m3-5-cron.png`(예약 카드+최근 기록+상세 펼침).
  - 참고: 브라우저가 `/cron.js` 를 캐시해 수정분이 안 보이면 CDP `Page.reload(ignoreCache=True)` 로 새로고침해야 한다. 본문 스크롤은 `window` 가 아니라 안쪽 스크롤 영역이라 섹션 이동은 조상 요소의 `scrollTop` 으로 처리.
- 다음: B급 잔여(음성 TTS/STT, 이미지 입력, 자율 목표 모드, 로컬 LLM 자동 감지, 코드 커널, 업데이트 확인, 타이핑 지연) — 계속 보류. A급 잔여: `tool_search`(보류)·쉘 훅(제외).

## M3-6 완료 — 승인 마찰 줄이기 (2026-12-16, 사용자 요청: "실행할때마다 이렇게 귀찮게 승인을 올려")

- **배경(실사용 중 발견)**: 8783 앱에서 실제 OpenGateway 키로 테스트하던 중 모델이 같은 작업을 매번 다른 셸 명령(`cmd /c dir` → `Get-ChildItem` → `gci` → `[IO.Directory]::EnumerateFiles` …)으로 시도해 승인 카드가 반복됨. 원인 두 가지 — (1) '앞으로 항상 허용'은 정확히 같은 명령 한 줄만 기억, (2) **하드 블록 오탐 버그**: `HARD_BLOCK` 의 `\bformat(\.com)?\b` 가 PowerShell `Format-Table`/`Format-List` 를 디스크 포맷 명령으로 막아("안전상 이 명령은 실행할 수 없어요(하드 블록)") 모델이 재시도를 반복. 오탐 수정은 커밋 `a0915c5`(디스크 포맷 `format c:` · `format.com d:` · `cmd /c format e:` 만 차단, `Format-Table`·경로 속 format 통과 — `tests/test_tools.py`).
- **A. 자율 모드 — 읽기 전용 접두어끼리의 파이프 체인 (`core/policy.py`)**: `READONLY_SHELL_PREFIXES`(get-·gci·gi·gc·dir·ls·cat·type·head·tail·select-string·sls·findstr·where(-object)·sort(-object)·select(-object)·measure(-object)·format-·ft·fl·out-string·echo·write-output·test-path·pwd·get-location·whoami·compare-object·group-object·uniq·wc) + `SHELL_CHAIN_BANNED`(`;` `&&` `||` 백틱 `$(` `>` `<` 줄바꿈 `&`). `_shell_prefix_allowed` 는 이제 파이프(`|`)도 거부(기존 단일 접두어 매칭 유지), 자율 모드 셸 판정 = 기존 허용 접두어(`shell_autonomy_prefixes` 설정, 비우면 기본) **또는** `_readonly_shell_command_allowed`(명령 하나·파이프 체인의 **모든 조각**이 읽기 전용 접두어). 쓰기 cmdlet(Remove-Item·Out-File·Set-Content·Add-Content·Invoke-Expression·Tee-Object…)·`cmd /c`·스크립트 블록 `%{ }`·리다이렉트·연결이 섞이면 계속 승인. `approvals.deny` 금지 규칙이 항상 우선. 승인/읽기 전용 모드 동작 불변.
  - 설정 `shell_autonomy_prefixes` 노출: `USER_SETTING_KEYS`·`LIST_SETTING_KEYS` 추가(소문자 정규화·중복 제거·최대 50개·40자 이하, `| ; & > < 백틱 $`·제어문자 422). runner 는 원래 이 키를 읽어 `policy.check(shell_prefixes=…)` 로 넘기고 있었다.
  - 설정 UI(`web/settings.js` '안전·정리'): `#set-shell-prefixes` textarea(자율 모드 접두어) + 안내(파이프 읽기 전용 체인, 리다이렉트·쓰기 섞이면 승인) + 저장/페인트.
- **B. '앞으로 항상 허용 · 접두어' (`core/policy.py` · `api/routes_chat.py` · `core/runner.py` · `web/chat.js`)**:
  - `shell_command_prefix(cmd)` — 명령 전체가 읽기 전용 명령/파이프 체인일 때만 첫 단어(소문자, `.exe` 제거). `persistent_prefix_scope(tool, args)` → `shell_prefix:<첫 단어>`(shell_exec 만).
  - `policy.check` 승인 모드에서 정확한 명령 키(`shell:<명령>`) 외에 `shell_prefix:<단어>` 도 검사. 접두어 키는 읽기 전용 체인일 때만 생성·매칭되므로 `Get-ChildItem . | Remove-Item`·`Get-ChildItem . > out.txt`·`Get-ChildItem . ; …` 는 같은 접두어가 기억돼 있어도 승인 카드. 금지 규칙은 그보다 우선.
  - 승인 API `POST /api/runs/{id}/approvals` 에 `always_allow_prefix: true`(승인 모드에서만, `command_allowlist` 에 추가). notice: "승인됐어요. 'get-childitem' 로 시작하는 읽기 명령을 '앞으로 항상 허용'으로 저장했어요 — 설정 → 안전·정리에서 지울 수 있어요."
  - 승인 이벤트 `allow_for_prefix`·`prefix_token` 추가(읽기 전용 명령일 때만). 카드에 체크박스 `data-act="prefix-allow"`: ""get-childitem" 로 시작하는 읽기 명령도 앞으로 항상 허용" — 기존 '앞으로 항상 허용'(정확한 명령)과 **상호 배타**(하나 켜면 다른 쪽 해제). 설정 '영구 허용 목록'에 `shell_prefix:` 항목은 "접두어 · get-childitem" 으로 표시(삭제 가능).
- **D. 프롬프트·도구 설명 (`core/prompts.py` · `tools/shell.py`)**: `HARD_RULES` 에 "파일 목록·검색·내용 읽기는 shell_exec 대신 fs_list·fs_search·fs_read 를 먼저 쓴다(승인 없이 바로 실행된다). 셸은 파일 도구로 안 되는 일(실행·빌드·설치 확인·시스템 조회)에만 쓴다." 추가, `EXECUTION_GUIDANCE` 첫 줄도 같은 취지로 수정, shell_exec 도구 설명 첫 문장에 같은 안내 + "자율 모드에서는 허용 접두어 명령과 읽기 전용 접두어의 파이프 체인만 자동 실행".
- **검증**:
  - 테스트 **+8 → 297 passed** — `tests/test_m3_6.py`: 자율 모드 읽기 파이프 체인 허용 9종/차단 23종(쓰기 조각·리다이렉트·연결·금지 규칙 우선·모드별 기존 동작), `shell_autonomy_prefixes` API 검증(정규화·422 10종·50개 초과), 접두어 범위 단위 규칙(같은 접두어라도 쓰기·리다이렉트·연결이면 승인, 다른 접두어·정확한 기억 확장 없음·금지 규칙 우선·자율 모드 미적용), API 승인 흐름(카드 이벤트 `allow_for_prefix`/`prefix_token` → `always_allow_prefix` 저장 `["shell_prefix:get-childitem"]` → 새 대화 같은 접두어 다른 명령 카드 없음 → 쓰기 조각 섞임 카드·접두어 옵션 없음 → 다른 접두어 카드), Windows 실행기 연동(설정 접두어 `Write-Output` 자동 실행·`Get-ChildItem | Sort-Object | Format-Table` 파이프 체인 자동 실행·`> 파일` 리다이렉트는 승인 카드·미허용 `mycmd` 승인 카드), 프롬프트/도구 설명 가드, UI 정적 가드.
  - **브라우저 실측**(임시 앱 8784 + scripted 가짜 LLM 18902, 1280×900): 카드에 두 체크박스 표시·상호 배타 동작 → 접두어 체크 후 [실행] → notice "…'get-childitem' 로 시작하는 읽기 명령…" · `/api/settings` `command_allowlist == ['shell_prefix:get-childitem']` → 새 대화에서 다른 `Get-ChildItem … | Measure-Object` 명령이 **카드 없이 실행**되어 "두 개예요." 답변 → 설정 '안전·정리'에 "접두어 · get-childitem" 표시·접두어 textarea 에 `Write-Output` 저장 → `/api/settings` 반영 확인.
  - 8783 앱 재시작(새 코드 반영 확인 `/chat.js` 에 `prefix-allow` 포함). 실측용 8784·18902 는 정리.
- **M3-6.1 (같은 날, 실사용 피드백 "몇번을 하는거야")**: 실제 키로 "가장 큰 파일 찾기"를 돌리던 8783 세션에서 승인 카드가 8번 연속 떴다. DB 확인 결과 `approval_mode` 는 여전히 승인 모드였고, 사용자가 매번 **'앞으로 항상 허용'(정확한 명령 한 줄)** 만 체크해 `shell:cmd /c dir c:\ /a /-c` · `shell:cmd /c wmic logicaldisk get …` · `shell:cmd /c dir d:\ /a /-c` … 10개가 쌓였으며 `shell_prefix:` 항목은 0개였다. 모델이 쓴 `cmd /c dir`·`cmd /c wmic logicaldisk get` 은 읽기 전용 접두어 목록에 없어 **접두어 체크박스 자체가 안 보였고**, 명령이 매번 달라질 때마다 새 카드가 떴다.
  - 수정(`core/policy.py`): `CMD_READONLY_SEQUENCES` 화이트리스트 추가 — 토큰 앞부분이 정확히 `cmd /c dir`·`type`·`where`·`echo`·`ver`·`hostname`·`ipconfig`·`systeminfo`·`tasklist`·`tree` 또는 `cmd /c wmic logicaldisk|os|cpu|diskdrive|computersystem|baseboard get`·`wmic logicaldisk|os|diskdrive|computersystem|cpu get` 인 **단일 명령**만 읽기 전용으로 판정(`_cmd_readonly_prefix`). `shell_command_prefix` 가 읽기 전용 체인 → 첫 단어, 단일 cmd 조회 → 그 토큰 순서(예: `cmd /c dir`, `cmd /c wmic logicaldisk get`)를 돌려준다. 그래서 승인 카드에 `"cmd /c dir" 로 시작하는 읽기 명령도 앞으로 항상 허용` 이 뜨고(한 번 체크로 `/a /-c`·`/s /b` 등 변형 전부 처리), 자율 모드에서는 이 조회 명령들이 카드 없이 실행된다. 연결(`& ; && ||`)·리다이렉트(`>`)·파이프가 붙거나 `cmd /c del`·`copy`·`rd`·`wmic process call create` 같은 하위 명령은 여전히 승인(자율 모드 포함), `cmd /c format d:` 는 하드 블록. 설정 힌트 문구에 cmd 조회 예 추가.
  - 8783 데이터의 `command_allowlist` 에는 이미 쌓인 정확한 명령 기억 옆에 안전 접두어 `shell_prefix:get-childitem` · `shell_prefix:get-psdrive` · `shell_prefix:cmd /c dir` · `shell_prefix:cmd /c wmic logicaldisk get` 를 추가해 두었다(설정 → 안전·정리에서 삭제 가능). `approval_mode`(승인 모드)는 사용자가 고르는 값이라 바꾸지 않음.
  - 테스트 +1 → **298 passed** — `test_cmd_readonly_sequences_autonomy_and_prefix`(자율 허용 7종/차단 12종, 접두어 기억 단위·같은 접두어라도 쓰기·연결·리다이렉트면 승인, 모드 구분), Windows 통합 테스트에 `cmd /c dir /b` 자율 자동 실행 단계 추가.
- 참고: 8783 실측 데이터에는 그 전 테스트에서 저장된 정확한 명령 기억 4개(`shell:cmd /c dir …` 등)와 테스트 대화 기록이 그대로 남아 있다(지우지 않음).

## UI 수정 — 상단 스크롤 블러 구간 축소 · 콘텐츠를 블러 아래에서 시작 (2026-12-16, 사용자 피드백 3건)

- **문제**: (1) 툴바 뒤 점진 블러가 `--topbar-feather`(16) + 층 3겹(최대 `feather+140`)으로 화면 위쪽 **약 196px** 까지 번져 블러 구간이 너무 길었다. (2) `.view` 위쪽 여백이 `topbar-h + sp-6` = 80px 이라 **새 대화 첫 말풍선·빈 대화 마크**가 블러 안에서 시작했고, (3) **내 자료·스킬·기억·성격·예약·설정** 화면의 본문 제목(`.page-title`)이 툴바 아래 블러 띠에 걸려 흐려 보였다.
- **수정** (`web/tokens.css`, `web/style.css` — JS/구조 변경 없음):
  - `tokens.css`: `--topbar-feather` 16px → **12px**, 새 토큰 `--topbar-clear: 92px`("툴바+블러 띠가 끝나는 자리 — 콘텐츠는 여기서부터 시작").
  - `style.css` `.topbar-blur i` 층 높이: `feather+34/80/140` → **`feather+10/18/28`**(블러 강도 비율 0.34/0.14/0.06 유지). 효과: 점진 블러가 y=84px 에서 끝남(이전 196px → 약 57% 축소). 툴바 자체의 진한 베일은 `topbar-h`(56)까지 불투명 후 56~68px 페이드.
  - `style.css` `.view` padding-top: `calc(var(--topbar-h) + var(--sp-6))` → **`var(--topbar-clear)`(92px)**. 본문 제목·첫 말풍선이 블러 끝(84px)보다 아래에서 시작.
- **실측**(8783, 1280×900, 강력 새로고침): `.view` computed padding-top 92px, `.topbar-blur` 세 번째 층 bottom **84px**, 설정 화면 `.page-title` top **93px**, 대화 화면 첫 말풍선 top **92px** — 둘 다 블러 아래에서 선명. 스킬 화면 제목 top 92px. 스크롤(130px) 시 툴바를 지나가는 말풍선만 짧게 흐려짐. 스크린샷 `docs/screenshots/ui-blur-chat.png` · `ui-blur-chat-scrolled.png` · `ui-blur-settings.png`.
- 테스트 298 passed 그대로(UI 정적 가드 포함). 참고: CSS 는 정적 파일이라 앱 재시작 없이 브라우저 강력 새로고침(Ctrl+F5)으로 반영되지만, 캐시 때문에 안 보이면 한 번 더 새로고침.

## UI 수정 2차 — 툴바를 겹침(블러) 레이어에서 레이아웃 행으로 분리 (2026-12-16, 사용자 피드백 "블러 아래가 아니라 블러에 전부 가려졌는데")

- **1차 수정(블러 구간 196→84px, padding-top 92px)으로도 부족했던 이유**: 툴바가 여전히 `.view` 위에 겹쳐 뜨는(`position:absolute` + 반투명 베일 + backdrop 블러) 레이어였다. 대화를 불러오면 `chat.js` 가 맨 아래로 스크롤(`view.scrollTop = view.scrollHeight`)하고, 내용이 짧아도 아래 여백 때문에 살짝 스크롤되어 **가장 최근 답변 말풍선 윗부분이 툴바~블러 띠(56~84px) 아래로 들어갔다**. 사용자 화면(1603×676) 스크린샷에서도 말풍선 상단이 툴바 바로 밑에 걸쳐 있었고, 브라우저 캐시로 예전 CSS 를 보고 있던 탭에서는 196px 블러가 그대로였다.
- **수정** — 겹침·블러를 없애고 툴바를 레이아웃의 한 줄로:
  - `web/style.css`: `.main { display:flex; flex-direction:column; }`. `.topbar` → `position: relative; flex: 0 0 auto; background: var(--content-bg); border-bottom: 1px solid var(--hairline);` (불투명 자기 줄). `.view` → `position: relative; flex: 1 1 auto; min-height: 0; overflow-y: auto; padding: var(--sp-5) …` — 스크롤 영역이 툴바 **아래**에서 시작하므로 스크롤 내용이 툴바/블러에 가리는 일 자체가 없다. `.topbar::before` 베일·`.topbar-blur` 3겹 규칙과 `@supports`/`prefers-reduced-transparency` 대체 규칙에서 관련 줄 삭제.
  - `web/index.html`: `<div class="topbar-blur">…</div>` 제거.
  - `web/tokens.css`: 1차에서 추가한 `--topbar-clear` 제거, `--topbar-feather` 16px 로 되돌리고 (미사용) 주석. `--topbar-veil` 등 토큰 정의는 다른 유리 표면 호환 위해 유지.
  - `web/app.js` 앵커 스크롤 보정 `-72` → `-8`, `web/cron.js` 섹션 스크롤 보정 `-108` → `-8`(겹침 툴바 전제 제거).
  - `tests/test_web.py`: `test_topbar_scroll_blur_veil` → `test_topbar_is_reserved_row_not_overlay` 로 교체(툴바가 flex 행으로 자리 차지·`.view` 가 그 아래 flex 자식·`topbar-blur`/`::before` 없음·JS 스크롤 보정값 확인).
- **실측**(8783, 사용자 화면과 같은 1603×676 에뮬레이션, 강력 새로고침, "다운로드 폴더 큰 파일 3개 찾기" 대화): `.topbar` bottom 56, `.view` top 56·padding-top 20, 첫 말풍선 top **76** (뷰포트 기준 — 툴바 아래 20px), 툴바를 넘어가는 말풍선 없음, `topbar-blur` 요소 0개. 맨 위로 스크롤 시에도 첫 사용자 말풍선·답변 모두 선명. 스크린샷 `docs/screenshots/ui-topbar-reserved.png` · `ui-topbar-reserved-top.png`.
- 테스트 298 passed.

## UI 수정 3차 — 경계선 없는 약한 점진 블러(상단 툴바 + 하단 입력 도크), 콘텐츠는 블러 밖에서 시작/종료 (2026-12-16, 사용자 지시)

- **사용자 요구**: 경계선(2차의 hairline) 없이, 1차처럼 **약한 블러**를 쓰되 방향을 반대로 — "상단 툴바 하단에서 상단으로 갈수록 불투명해지는 블러", 툴바 하단과 아래 레이어가 끊긴 느낌이 없을 것. 채팅창(입력 도크) **아래쪽에도 위와 같은 수준의 블러**. 그리고 옵션(게시 화면 제목)이나 채팅 시작(첫 말풍선)은 툴바와 겹치지 않게(블러가 적용되지 않게).
- **구현** (`web/tokens.css` · `web/style.css` · `web/index.html` · `web/app.js` · `web/cron.js`):
  - 상단: 툴바를 다시 `position:absolute` 겹침 레이어로 되돌리고(2차의 flex 행·border-bottom 제거), 1차의 점진 블러 구조 복원 — `.topbar::before`(베일 + `backdrop-filter: blur(22px) saturate(1.6)`, 마스크 `to bottom` black→transparent, 56px 불투명 후 14px 페이드 70px) + `.topbar-blur i` 3겹(가장 진한 층 0.34 → 0.14 → 0.06, 높이 feather+12/+22/+34, `to bottom` transparent→black→transparent). 블러가 완전히 사라지는 지점 ≈ 90px. 경계선 없음.
  - 하단: `index.html` `<main>` 안에 `<div class="composer-blur" aria-hidden="true"><i></i><i></i><i></i></div>` 추가(입력 폼 바로 앞). CSS 는 상단의 거울상 — `.composer-blur::before`(height `--bottom-dock-h`(72px)+`--bottom-feather`(14px), 베일·같은 blur 22px, 마스크 `to top` black→transparent) + 3겹(같은 비율 0.34/0.14/0.06, 높이 12/22/34 추가, `to top` transparent→black→transparent). z-index 4(뷰 위·컴포저 6 아래), pointer-events none. 블러가 사라지는 지점 ≈ 아래에서 106px.
  - 콘텐츠 여백: `.view` 를 다시 `position:absolute; inset:0` 로, padding `var(--topbar-clear)`(100px) / 좌우 sp-6 / `var(--bottom-clear)`(126px). 즉 평소(스크롤 맨 위·맨 아래)에 화면 제목·첫 말풍선은 위 블러 끝(≈90)보다 아래인 100px 에서 시작하고, 마지막 말풍선은 아래 블러 끝(≈106)보다 위인 126px 에서 끝난다 → **콘텐츠에는 블러가 적용되지 않음**. 스크롤할 때만 내용이 위·아래 띠를 지나며 약하게 흐려진다.
  - 토큰: `--topbar-feather` 14px · `--topbar-clear` 100px · `--bottom-dock-h` 72px · `--bottom-feather` 14px · `--bottom-clear` 126px. `--topbar-veil`(4곳)·`--topbar-blur` 그대로 사용.
  - 접근성/대체: `@supports not (backdrop-filter)` 와 `prefers-reduced-transparency` 에서 `.topbar-blur, .composer-blur { display: none; }` + 두 `::before` 베일을 `var(--bg-cell)` 불투명으로(블러·마스크 해제).
  - JS: 앵커 스크롤 보정 `app.js` `-72`, `cron.js` 섹션 스크롤 `-108` 로 되돌림(겹침 툴바+블러 띠 높이).
  - `tests/test_web.py`: `test_scroll_edge_gradient_blur_top_and_bottom` 으로 교체 — 상·하단 마스크 방향(`to bottom`/`to top`)·`backdrop-filter`·3겹 nth-child·베일·`.view` 패딩 토큰·`.topbar` absolute+transparent & border-bottom 없음·`composer-blur` 마크업/포지션·접근성 대체 규칙·JS 보정값 확인.
- **실측**(8783, 1603×676 에뮬레이션, 강력 새로고침):
  - 맨 위(대화 시작, "다운로드 폴더 큰 파일 3개 찾기"): `.view` padding-top 100px / bottom 126px, scrollTop 0, 첫 말풍선 top **100** — 블러에 안 닿음, 경계선 없음, 위·아래 블러층 각 3개.
  - 스크롤 중간("못 찾은 상황에 대한 반응", scrollTop 150): 상단 툴바 뒤 파란 말풍선이 위로 갈수록 흐려지고, 하단 입력창 뒤 다음 말풍선이 아래로 갈수록 흐려짐 — 둘 다 하드 컷·경계선 없음. `getComputedStyle(::before)` 확인: 위/아래 모두 `blur(22px) saturate(1.6)`, 높이 70px/86px.
  - 스크린샷 `docs/screenshots/ui-blur-rest.png` · `ui-blur-scroll.png`.
- 테스트 298 passed.

## UI 수정 4차 — 상단 블러는 '처음(원래) 블러' 세기·꼬리로 되돌리고 범위만 축소, 하단 블러는 컴포저 영역 안쪽·대화 화면 전용 (2026-12-16, 사용자 지시)

- **피드백**: (1) 하단 블러가 입력창 위쪽(채팅 박스 위) 말풍선부터 흐리게 만들었다 — "채팅 박스 위쪽에서부터 블러가 시작되면 어떡해". (2) 하단 블러가 대화 화면이 아닌 스킬·설정 등에서도 보였다 — "하단 블러는 세션에서만, 사이드 툴바 옵션에서는 적용하지 마". (3) 3차의 상단 블러(짧고 진한 3겹)는 느낌이 너무 다르다 — "처음 블러처럼 만들고 툴바 범위를 좀만 줄인 느낌이 나을 것".
- **수정** (`tokens.css` · `style.css` · `index.html` · `app.js` · `tests/test_web.py`):
  - **상단**: 원래 비율로 복원 — `--topbar-feather: 16px`, 층 비율 0.36/0.16/0.07, 층 높이 `feather+26` / `feather+60` / `feather+104`(원래 +34/+80/+140 → 전체 꼬리 196px → 약 160px 로 약 18% 축소, "툴바 범위를 좀만 줄인" 느낌). 베일은 원래대로 `--topbar-veil` + `blur(22px) saturate(1.6)`, 56px 불투명 후 16px 페이드. `--topbar-clear` 112px — 화면 제목·첫 말풍선은 112px 에서 시작(꼬리가 사실상 0이 되는 지점 위라 평소 선명).
  - **하단**: `--bottom-dock-h: 64px`(컴포저 영역 안쪽 — 컴포저는 아래 16px + 높이 ~54px 로 아래 70px 점유) · `--bottom-feather: 16px` · 층 높이 `feather+16` / `+30` / `+44`(비율은 상단과 같은 0.36/0.16/0.07). 베일은 아래 0~64px 진하게 → 64~80px 페이드, 블러 꼬리는 아래에서 약 108px 위에서 0(시각적으로는 입력창 위 20~25px 안쪽에서 마무리) — 입력창 위쪽 콘텐츠는 평소 선명. `--bottom-clear` 104px — 마지막 말풍선은 아래 104px 위에서 끝남.
  - **대화 화면 전용**: `index.html` 의 `.composer-blur` 에 `hidden` 기본값, `app.js` `showView` 에서 `composer` 와 함께 `composerBlur.hidden = name !== "chat"` 토글 → 스킬·설정·내 자료·기억·예약 화면에는 하단 블러 없음.
  - 앵커 스크롤 보정 `app.js` `-110`(툴바+블러 꼬리 아래).
- **실측**(8783, 1603×676, 강력 새로고침): 대화 화면 `.view` padding-top 112 / bottom 104, scrollTop 0, 첫 말풍선 top **112**, composer top 606(아래에서 70px), composer-blur 표시(block)·층 3개, 상단 베일 높이 72px(=56+16). 스킬 화면: composer-blur `display:none`, 제목 top 112 선명, 하단 블러 없음. 스크롤 중간: 상단 툴바 뒤 파란 말풍선이 위로 갈수록 부드럽게 사라지고(경계선 없음), 하단은 입력창 캡슐 뒤쪽에서만 흐려지며 그 위 말풍선은 선명. 스크린샷 `docs/screenshots/ui-blur-scroll.png` · `ui-blur-rest.png` · `ui-blur-skills.png`.
- 테스트 298 passed(`test_scroll_edge_gradient_blur_top_and_bottom` 에 하단 블러 hidden 토글·앵커 보정 확인 추가).

## 대기(예약) — M4-1 헤르메스 기본 스킬 39개 번들 탑재 (2026-12-16 사용자 결정)

- **사용자 결정**: 헤르메스 기본 번들 스킬 44개 중 Windows 에서 쓸 수 없는 5개(apple-notes·apple-reminders·findmy·imessage·xurl)를 뺀 **39개**를 브로콜리 도구명·경로에 맞게 치환해 **앱에 기본 탑재**(사용자 선택: 2번 안). 착수 시점은 **브로콜리 UI 정리 작업이 끝난 뒤**.
- **번호**: **M4-1**(제안). 스펙 v1.3 에는 M4 가 없으므로 착수 때 스펙 v1.4 에 "M4 — 기본 스킬 탑재"를 신설한다. (M3 는 '일을 맡기는 앱' 축)
- **승인용 계획 초안**: `docs/plan-m4-1.md` — D1~D7 (번들 위치·시드, 8KB 상한과 대형 22개 압축, 카탈로그 40줄 상한, 도구명 치환표, 스킬 화면 '기본' 배지·되돌리기, 큐레이터/중복 판정, 외부 CLI 준비물). **착수 전까지 코드 변경 없음.**
- 참고 실측: 39개 중 22개가 `SKILL_MAX_BYTES`(8KB) 초과, 18개가 references/templates/scripts 동봉, `SKILLS_INDEX_LIMIT` 40줄.

## UI 수정 5차 — 하단 블러를 입력창 위 끝(아래 70px) 안으로 완전히 가두고, 상단 블러는 더 약하고 긴 그라데이션으로 (2026-12-16, 사용자 피드백)

- **피드백**: (1) 하단 블러가 입력창 위 말풍선의 마지막 줄까지 흐리게 만든다("텍스트 박스 위쪽으로 블러 없애라고 했는데도 아직 그대로"). (2) 상단 툴바 블러 범위가 커서 말풍선 한 줄을 통째로 잡아먹고, 대화 세션에서 블러가 너무 강하며 그라데이션 느낌이 안 난다.
- **수정** (`tokens.css` · `style.css` · `tests/test_web.py`):
  - **하단 블러 = 입력창 높이(아래 70px) 안에서만**: `.composer-blur { height: var(--bottom-dock-h); overflow: hidden; }`(70px — 컴포저 top 16+54=70px 과 정확히 일치). 베일 `::before { inset: 0; mask to top: black 0, black calc(100%-14px), transparent 100% }`. 3겹은 모두 `bottom:0; height: var(--bottom-dock-h)` 로 같은 띠 안에서 `to top black 0 → black 34%/46%/60% → transparent 100%` 마스크(0.40·0.22·0.10 × 16px). **띠 자체가 입력창 위 끝에서 끝나고 overflow hidden 이라 그 위 콘텐츠에는 블러가 물리적으로 닿지 않는다.** `--bottom-clear: 84px`(마지막 말풍선은 아래 84px 위에서 끝남 — 입력창 위 끝 70px 보다 14px 위).
  - **상단 블러 약화·범위 축소·그라데이션**: `--topbar-blur` 22px → **16px**, `--topbar-veil` 불투명도 0.64/0.62 → **0.50**(라이트·다크 4곳), saturate 1.6 → 1.3(베일)·1.1(겹). `--topbar-feather` 14px, 층 비율 **0.40 / 0.22 / 0.10**, 높이 `feather+18` / `+38` / `+64` → 꼬리 끝 (56-14)+(14+64)=**120px**(4차 160px, 원래 196px). `--topbar-clear: 104px` — 화면 제목·첫 말풍선은 104px 에서 시작(꼬리 잔여 블러 ≈0.4px 이하로 사실상 선명).
  - `tests/test_web.py` 가드 갱신(saturate 1.3, 베일 알파 0.50, `--topbar-blur: 16px;`, `--bottom-dock-h: 70px;`, composer-blur `height: var(--bottom-dock-h); overflow: hidden;`, 하단 마스크 34/46/60%).
- **실측**(8783, 1603×676, 강력 새로고침): 컴포저 top = 아래에서 **70px**, `.composer-blur` 띠 top = 아래에서 **70px**·높이 70(띠가 입력창 위 끝에서 정확히 끝남). 짧은 대화: 첫 말풍선 top 104, 마지막 말풍선 bottom 에서 블러 띠 top 까지 199px 여유. 스크롤 중간: 입력창 바로 위 어시스턴트 말풍선 텍스트 선명, 입력창 뒤/아래로만 흐림. '내 자료' 화면: composer-blur `display:none`, 하단 블러 없음·제목 선명. 상단 베일 높이 70px, `backdrop-filter: blur(16px) saturate(1.3)`. 스크린샷 `docs/screenshots/ui-blur-scroll.png` · `ui-blur-rest.png` · `ui-blur-kb.png`.
- 테스트 298 passed.

## UI 수정 6차 — 블러 세기 절반으로 (2026-12-16, 사용자 지시 "블러 강도 지금의 절반으로 줄여")

- `web/tokens.css`: `--topbar-blur` **16px → 8px**, `--topbar-veil` 불투명도 **0.50 → 0.25**(라이트/다크 4곳 `rgba(246,246,250,0.25)` · `rgba(13,14,18,0.25)`). 상단·하단 블러 모두 이 토큰을 쓰므로 함께 절반.
- `web/style.css`: 베일 `saturate(1.3)` → **1.1**, 겹 layers `saturate(1.1)` → **1.05**. 층 비율(0.40/0.22/0.10)·높이·마스크·범위(`--topbar-clear: 104px`, `--bottom-dock-h: 70px`, `--bottom-clear: 84px`)는 그대로 — 실효 블러 반경 6.4/3.5/1.6px → **3.2/1.8/0.8px**.
- `tests/test_web.py`: 가드 값 갱신(`--topbar-blur: 8px;`, 베일 0.25, saturate 1.1).
- 실측(8783, 1603×676, 강력 새로고침): `getComputedStyle(::before)` → 상단·하단 모두 `blur(8px) saturate(1.1)`, 베일 `rgba(246,246,250,0.25)`, 첫 겹 `blur(3.2px) saturate(1.05)`. 스크롤 중간 화면에서 말풍선이 은은하게 비치고 입력창 위 말풍선은 선명. 스크린샷 `docs/screenshots/ui-blur-scroll.png`.
- 테스트 298 passed.

## UI 수정 7차 — 상단 블러를 '맨 위 최강 → 아래 0' 단조 그라데이션으로 (2026-12-16, 사용자 지시)

- 요구: "상단 블러만 수정 — 가장 최상단(가장 블러가 강하게)을 최대로 두고 하단은 블러 0으로, 그라데이션으로 이어지게".
- 기존(6차)은 툴바 아래(≈56px)에서 블러가 정점이고 위는 베지만 있어 '아래로 갔다가 다시 옅어지는' 형태였다 → 맨 위에서 가장 진하고 아래로 갈수록 단조 감소하도록 재구성(`tokens.css` · `style.css` · `test_web.py`):
  - `.topbar::before`: `top:0; height: calc(var(--topbar-h) + var(--topbar-feather))`(70px), `background: var(--topbar-veil)`(0.25), `backdrop-filter: blur(8px) saturate(1.1)`, 마스크 `linear-gradient(to bottom, black 0, transparent 100%)` — 맨 위가 가장 진하고 70px에서 0.
  - `.topbar-blur i` 3겹 모두 `top:0` 에 붙이고 같은 선형 마스크(`black 0 → transparent 100%`), 블러 반경·높이는 8px×104px / 4.8px×78px / 2.4px×56px(= `--topbar-blur`×1.0/0.6/0.3, 높이 `topbar-h+48` / `+22` / `topbar-h`) → 누적 블러가 y=0 최대(≈15px 상당)에서 y=104px 0 까지 위→아래 단조 감소.
  - `--topbar-clear: 108px`(띠 끝 104px + 여유 4px) — 화면 제목·첫 말풍선·본문은 108px 에서 시작해 평소엔 블러 0. 하단 블러(띠 70px, 대화 화면 전용)는 변경 없음.
- 실측(8783, 1603×676, 강력 새로고침): 3겹 top=0 · bottom 104/78/56 · 필터 blur(8/4.8/2.4px) · 마스크 linear-gradient(rgb(0,0,0) 0px → 투명 100%), 베일 높이 70px, `.view` padding-top 108px. 스크롤 중간 화면에서 말풍선이 맨 위에서 가장 진하게 번지고 아래로 사라지며 경계선 없음, 툴바 제목·모델 버튼은 선명. 스크린샷 `docs/screenshots/ui-blur-top-gradient.png`.
- 테스트 298 passed(가드 갱신: 선형 `to bottom` 마스크·겹 높이·`--topbar-clear: 108px`).

## M3-7 완료 — 추론 강도 슬라이더 · 이미지/파일 첨부 · 로컬 LLM 자동 감지 · 업데이트 확인 · 자율 목표 모드 (2026-12-16, 계획서 `docs/plan-m3-7.md`, 승인 D1~D14 모두 A)

- **범위 6종**: ① 추론 강도(6단계) ② 이미지 입력 ③ 파일 첨부 ④ 로컬 LLM 자동 감지 ⑤ 업데이트 확인 ⑥ 자율 목표 모드. **제외 유지**: 음성·코드 커널·tool_search·셸 훅. 헤르메스 기본 스킬 39개 번들은 M4 예약(`docs/plan-m4-1.md`) 유지. `docs/plan-m4-2.md`(이미지 단독 초안)는 이 문서로 흡수·삭제.
- **DB v8→v9** (`db/schema.sql`·`db/migrate.py`·`config.py`): `attachments` 테이블(id·session_id/message_id NULL 허용·kind image|file·filename·mime·bytes·width·height·sha256·text_content·chars·truncated·created_at + 인덱스 2) + `runs.reasoning_level TEXT`·`runs.goal_mode INTEGER DEFAULT 0`(ALTER 는 `_ensure_v9_columns` 가 PRAGMA 확인 후 — 멱등). 백업 후 마이그레이션. 기존 테스트 스키마 기대값 4곳(8→9) 갱신.
- **추론 강도** (`llm/reasoning.py` 신규·`llm/base.py`·`llm/openai_compat.py`·`llm/anthropic.py`·`llm/registry.py`·`runner.py`·`routes_chat.py`·`routes_settings.py`): 6단계 `auto/low/medium/high/ultra/max`(자동·낮음·보통·높음·울트라·맥스). Anthropic `thinking:{type:"enabled",budget_tokens:1024/2048/4096/8192/16384}` + `max_tokens=budget+4096`; OpenAI 호환 `reasoning_effort` low/medium/high/xhigh/max. 사다리 `max→ultra→high→medium→low→None` — 400 파라미터 오류(`is_param_error`)면 **한 단계만 낮춰 1회 재시도**, 또 400 이면 파라미터 없이 호출 + `ChatResult.notice`("… 지원하지 않아 자동으로 생략했어요"/"…로 낮춰 실행했어요")·`reasoning_dropped` → runner 가 notice 이벤트 + `llm.reasoning_unsupported` 캐시(모델별, 다음부터 바로 생략). `supports_hint` 모델 이름 추정(Claude 3.5 이하·gpt-4 → 미지원, claude 4+/gpt-5/o시리즈/reasoner/gemini 2.5+ → 지원). 슬라이더 값은 `llm.reasoning_level` 저장 + 메시지마다 POST `reasoning` → `runs.reasoning_level`(그 run 의 모든 스텝·재개에 적용, cron 은 기본값). `GET /api/settings` 에 `composer.reasoning {level, support, note}`.
- **이미지·파일 첨부** (`core/attachments.py` 신규·`api/routes_attachments.py` 신규·`routes_chat.py`·`backup.py`·`maintenance.py`):
  - `POST /api/attachments?filename=…` 원시 바이트(최대 100MB 본문 상한) → `{id, kind, filename, mime, bytes, width, height, chars, truncated, url}` (201). 이미지 PNG/JPEG/WebP/GIF 매직바이트·헤더 크기 파싱, 장당 10MB·메시지당 `attachments.max_images`(4). 파일은 텍스트/코드(UTF-8→CP949) · PDF(pypdf) · DOCX/XLSX/PPTX(zipfile+XML) 추출, 파일당 `attachments.max_file_chars`(20,000자)·초과 시 `truncated`+프롬프트에 "(나머지 생략)", 메시지당 `attachments.max_files`(5)·파일 최대 `attachments.max_file_mb`(20MB). 스캔 PDF(글자 0)는 `notice`. SVG·이미지 확장자 위장·바이너리 422. 저장 `attachments/<att_id>.<ext>`(원본 파일명은 경로에 미사용, filename 은 표시용만).
  - `GET /api/attachments/{id}` 인증 필수(Bearer), `nosniff`, `Cache-Control: private, max-age=86400`, 이미지 inline·파일 `attachment; filename*=UTF-8''…`.
  - 메시지 POST body 확장 `{content, attachment_ids?, reasoning?, goal_mode?}`: 업로드만 된 첨부 검증(존재·미사용·24h 만료·개수) → run→message→`bind_attachments` → 제목(텍스트 없으면 "이미지 N장"/"파일 N개"/"첨부 N개"). 이미지 전용 메시지 허용(goal 도 대체 문구, messages.content 는 ""). `GET messages` 각 메시지에 `attachments[]`. 세션 삭제 시 파일 삭제, 시작 시 `attachments.cleanup`(24h 미전송·고아 파일·깨진 행).
  - LLM 메시지: `attachments.history_messages` — 첨부 있는 user 메시지만 parts 리스트(`text` + `image(mime,data)` base64), **최근 `vision.replay_recent_images`(3)개** 메시지만 이미지 포함(이전은 "…생략됨" 안내), 파일은 `[첨부 파일 N: 이름 (크기, N자)]` 블록으로 텍스트에 붙임. OpenAI 호환 `image_url`(data URL)·Anthropic `image`(base64 블록)로 어댑터가 변환(`wire_messages`/`_content_blocks`). `base.estimate_content_tokens`(이미지 1장 1100 토큰). 시스템 프롬프트 `IMAGE_GUIDE`(이미지 첨부 run 에만). 이미지 포함 호출이 "image/vision/unsupported" 400 이면 "지금 모델(또는 공급자)이 이미지 입력을 지원하지 않아요…"로 번역. 비전 감지: `openai_compat.list_models` extra 에 `modalities`·`status` 저장 → `registry.supports_vision` True/False/None; `agent.image_input_mode` auto(미지원 명시 모델이면 컴포저 첨부 버튼 숨김, 메타 없으면 허용)/on/off.
  - 내보내기: md 에 `![이름](attachments/<id>.<ext>)`·`[첨부: 이름](…)`, zip 에 `attachments/` 동봉 + `manifest.attachment_count`.
- **로컬 LLM 자동 감지** (`core/local_runtime.py`·`api/routes_local.py`·`app.py`): `local_runtime.enabled`(true)·`detect_ports`("11434,1234,8000,8080" — 1~65535·최대 8개), 루프백(127.0.0.1)만 0.6s 타임아웃 — Ollama `/api/tags`·LM Studio/OpenAI 호환 `/v1/models`. 시작 뒤 백그라운드 1회(`Settings.local_runtime_enabled`, 테스트 기본 False)·`GET/POST /api/local/probe`·`POST /api/local/use`(루프백 http 만, `providers.local.base_url`·`models_cache` 채움·`llm.provider=local`·primary 비었을 때만 첫 모델 지정). 설정 › 내 PC 카드: 자동 감지·포트·[다시 감지]·감지 서버 목록·[이 서버 사용].
- **업데이트 확인** (`core/updates.py`·`api/routes_updates.py`): `updates.check`(true)·`updates.repo`("owner/repo", 기본 빈 값이면 네트워크 없이 "배포 저장소가 아직 설정되지 않았어요" 안내). GitHub `/repos/{repo}/releases/latest` 8s 타임아웃, semver 비교(접두 v 무시), 캐시 `updates.last_check` 24h, `GET /api/updates`(캐시)·`POST /api/updates/check`(강제). 실패 시 마지막 성공 결과 유지 + 오류 안내(404/403/네트워크 한국어). 새 버전이면 설정 '앱 정보'에 vX·릴리스 주소·[복사] + 사이드바 설정 메뉴 점 배지(`#nav-update-dot`, `app.js loadUpdateBadge`). 자동 다운로드·설치 없음.
- **자율 목표 모드** (`core/goals.py` 신규·`runner.py`·`prompts.py`·`routes_chat.py`): 메시지 POST `goal_mode:true` → run `goal_mode=1`·`max_steps=goals.max_turns`(기본 20, 3~50)·`cfg.mode="autonomy"`·`run_budget_seconds=goals.max_minutes*60`(기본 30, 1~120). 시작 전 월 한도 `used_pct>=100` 이면 422, 진행 중 매 스텝 전 재확인 → `failed/budget_exceeded`("이번 달 사용 한도를 넘어 자율 목표 모드를 멈췄어요…"). 턴 소진·시간 초과 문구 자율 모드용("최대 턴(N)을 다 써서…", "최대 시간(M분)을 넘어…"). 승인이 필요할 상황(보호 파일 쓰기·삭제 등)은 cron 과 같은 분기로 **승인 카드 없이 denied + error**("자율 목표 모드에서는 승인이 필요한 도구를 쓸 수 없어요"). `ask_user` 는 질문 카드로 대기·답이 오면 기존 재개(모드·예산 유지). `prompts.goal_mode_note`(남은 턴·남은 시간·이번 달 사용률·한도). `GET /api/runs/{id}` 에 goal_mode·max_steps·reasoning_level·created_at 추가.
- **설정 키 14개 (90→104)**: `llm.reasoning_level`(auto), `agent.image_input_mode`(auto), `vision.embed_target_bytes`(262144), `vision.replay_recent_images`(3), `attachments.max_images`(4), `attachments.max_files`(5), `attachments.max_file_mb`(20), `attachments.max_file_chars`(20000), `local_runtime.enabled`(true), `local_runtime.detect_ports`, `updates.check`(true), `updates.repo`(""), `goals.max_turns`(20), `goals.max_minutes`(30) + 검증(enum·정수 범위·owner/repo·포트). 내부 캐시 3개(`llm.reasoning_unsupported`·`local_runtime.last_probe`·`updates.last_check`)는 사용자 키 아님. `GET /api/settings` 에 계산 필드 `composer {reasoning, image, attach, goal}`. **HTTPException 한국어 detail 을 그대로 응답 메시지로**(`api/app.py` — 기본 영어 문구만 일반 메시지 유지).
- **화면** (`index.html`·`chat.js`·`style.css`·`settings.js`·`app.js`·`phosphor-sprite.svg`): 컴포저 왼쪽 도구 칩 `#btn-reasoning`(추론: 자동)·`#btn-attach`(종이클립)·`#btn-goal`(자율 목표) + 위로 뜨는 팝오버/칩(absolute, 하단 블러 띠 70px 구조 유지 실측: composerTop 606=blurTop, 도구줄 201×30). 추론 팝오버: 6단계 range·눈금·지원 안내, 변경 시 300ms 디바운스로 `llm.reasoning_level` 저장. 첨부: 파일 선택·Ctrl+V 붙여넣기·끌어다 놓기 → 브라우저 canvas 리사이즈(긴 변 1568px·PNG 우선→WebP 0.9~0.6→0.85배 축소) → 원시 업로드 → 칩(썸네일·이름·크기/글자수·×·실패). 말풍선 `.att-grid` 썸네일(Bearer fetch→blob URL, 클릭 라이트박스) · `.att-files` 파일 카드(클릭 다운로드). 자율 목표: 경고 모달(승인 없음·최대 턴/분·이번 달 사용률/한도, 1회성 자동 꺼짐) + 진행 중 상태 줄 "자율 목표 · N/20턴 · mm:ss / 30:00". 설정: `#m37-section`(이미지·파일 첨부 7항목·모델 이미지 지원 배지 / 자율 목표 2항목), `#m37b-section`(내 PC 자동 감지·[다시 감지]·[이 서버 사용] / 앱 정보·업데이트 확인·[복사]), 스키마 v9·버전 v0.1.0 · M3 표기. 아이콘 `ph-image`·`ph-paperclip`·`ph-target` 추가. `settings.js` 저장 후 `Hermes.state.settings` 동기화.
- **테스트 +71 → 369 passed**: `tests/m37_helpers.py`(PIL 이미지·최소 PDF·DOCX/XLSX/PPTX 바이트·업로드 도우미) + `test_m3_7_reasoning.py` 14 · `test_m3_7_attachments.py` 24(가짜 PNG·SVG/실행파일 422, 용량/장수 한도, UTF-8/CP949·PDF/스캔 PDF notice·오피스 3종 추출, 절단, 바인딩·재사용/만료 422, 파일명 경로 무시, 세션 삭제 파일 정리, cleanup, OpenAI/Anthropic 변환, replay 3→2 창, 파일 텍스트 주입, 이미지 미지원 오류 번역, 비전 캐시·모드 검증, 설정 검증, zip 첨부, v8→v9 마이그레이션) · `test_m3_7_local.py` 8(포트 파서·가짜 Ollama/OpenAI 서버 감지·닫힌 포트·루프백 전용·probe/use API·비활성·검증) · `test_m3_7_updates.py` 9(버전 비교·repo 검증·미설정 무네트워크·캐시 24h·실패 시 마지막 성공 유지·HTTP 오류 매핑·API) · `test_m3_7_goal.py` 8(설정·프롬프트 문구·월 한도 422·진행 중 초과 중지·턴/시간 상한·보호 파일 denied+승인카드 0·ask_user 재개·run 정보) · `test_m3_7_ui.py` 6 + DB·기존 테스트 기대값(v9).
- **실측**(8783 앱 재시작 · 실데이터 v8→v9 마이그레이션 + 백업 `hermes.db.bak-20261216-163948` 확인 · 실제 OpenGateway `deepseek/deepseek-v4.1-flash-eco`):
  - 추론: 팝오버 6단계·안내 표시 → '높음' 저장(`llm.reasoning_level`="high") → 실제 호출 성공(에러·생략 notice 없음, `runs.reasoning_level`="high") — eco 모델이 `reasoning_effort:"high"` 통과.
  - 이미지: '비밀 코드 4821 / 서류함 B-3 열쇠' PNG 첨부 → 칩 21.7KB → 전송 → 모델이 두 문구를 정확히 읽음(첨부 이미지 안내 "직접 봤다" 응답). 새로고침 후 세션 말풍선 썸네일(blob URL) 복원·라이트박스 열고 닫기 확인.
  - 파일: memo.md·report.pdf·plan.docx 3개 첨부 → 칩(124B·56자 / 601B·26자 / 492B·38자) → 모델이 세 파일 핵심(ABC-777, 4821 USD, 9,000원·12월 30일)을 요약. 세션 기록에 `.att-file` 3개 복원.
  - 로컬 감지: 가짜 Ollama(127.0.0.1:11434, llama3.2:3b·qwen2.5:7b) 띄움 → [다시 감지] → "● Ollama … 모델 2개" → [이 서버 사용] → `llm.provider`=local·모델 캐시 채움·연결 테스트 "모델 2개를 찾았어요" 확인 후 원래 공급자(opengateway/deepseek) 복원.
  - 업데이트: `updates.repo`="cli/cli" 임시 저장 → [업데이트 확인] → "새 버전 v2.107.0 가 나왔어요 (지금 v0.1.0)"·릴리스 URL·[복사]·설정 메뉴 점 배지 표시 → 빈 값 복원(점 사라짐).
  - 자율 목표: 경고 모달(20턴·30분·이번 달 사용률/한도) → 켜기(칩 활성) → 실제 실행 "문서 폴더에서 .md 개수" — 상태 줄 `자율 목표 · 0/20턴 · 00:00 / 30:00` 표시, 7스텝(fs_list·fs_search×2·shell_exec 3회), 승인 카드 0건(`approvals for run 0`), 마지막 명령 1건은 **승인 필요 → denied**("자율 목표 모드에서는 승인이 필요한 도구를 쓸 수 없어요")로 막고 모델이 정직하게 보고, 완료 후 토글 자동 꺼짐·상태 줄 숨김. (이전 실행 `한도 차단 테스트` 도 goal_mode=1·fs_list 승인 없이 성공.) 스크린샷 `docs/screenshots/m3-7-*.png` 11장.
- **메모(기존 동작)**: opengateway 실사용의 `llm_usage.cost_usd` 가 None 으로 기록돼 월 사용률이 0% 로 보인다(단가 매핑 이슈 — M3-7 이전부터). 이 때문에 실측에서 월 한도 차단은 `used_pct>=100` 이 되지 않아 발동하지 않았고(모달 표시 ₩0), 차단·중지 동작은 단위 테스트(가짜 usage)로 검증했다.

## UI 수정 8차 — 컴포저로 모델 선택기·추론 아이콘 이동, 자율 목표 툴바로, 첨부 +, 툴바 + 제거 (2026-12-16, 사용자 건의)

- **모델 선택기 입력창으로**: `#model-picker`·`#model-menu` 를 툴바에서 `<form id="composer">` 안 `#composer-model` 로 이동 — 입력창 오른쪽에서 모델 pill(최대 188px)을 누르면 모델 메뉴가 입력창 위(`bottom: calc(100% + 10px); right: 0`, 320px)로 뜬다. 채팅 화면 밖에서는 컴포저와 함께 숨겨진다.
- **추론 강도 = 아이콘 하나**: "추론: 자동" 글자 칩 제거. `#btn-reasoning` 은 `ph-gauge` 아이콘만 있는 30px 아이콘 버튼(모델 pill 바로 오른쪽). `aria-label`·툴팁에 현재 단계("추론 강도: 자동"), 자동이 아니면 `.has-level`(accent-soft 배경·accent-text). 누르면 자동~맥스 6단계 슬라이더 팝오버(`right: 52px; bottom: calc(100% + 10px)` — 추론 아이콘 위, 화면 밖 안 나감).
- **자율 목표 토글 툴바로**: `#btn-goal` 을 옛 모델 선택기 자리(`.topbar-right`, `.goal-chip`)로 이동. 채팅 화면에서만 보이고(showView), 켜지면 accent-fill·"자율 목표 모드 켜짐 — 눌러서 끄기" 툴팁. 클릭·경고 모달·자동 꺼짐 로직은 그대로.
- **첨부 버튼 + 모양**: `#btn-attach` 아이콘 `ph-paperclip` → `ph-plus`(컴포저 왼쪽 첫 버튼).
- **툴바 '+' 새 대화 버튼 제거**: `#topbar-action-slot` div 삭제, `app.js` 의 liquid-glass `makeGlassCircle`/`initLiquidGlass` 및 호출 제거(벤더 스크립트·CSS 링크 태그는 테스트·자산 유지). 새 대화는 사이드바 `+ 새 대화` 버튼만.
- **CSS**: `.composer` gap 6px·좌측 패딩 sp-2, `.composer-model`(relative), `.composer-model .model-picker`, `.model-menu` 위치 입력창 위 오른쪽 정렬, `.goal-chip`/`.goal-chip.active`/`[hidden]`, `.tool-chip.has-level`, `.topbar-action` 삭제.
- **테스트 가드 갱신(369 passed)**: `test_m3_7_ui.py`(reasoning-chip-label 제거·model-picker/menu/reasoning-pop 컴포저 안·btn-goal 툴바·attach ph-plus·topbar-action-slot/toolbar-glass-btn 없음·새 셀렉터) / `test_web.py::test_model_picker_lives_in_composer`(툴바가 아닌 컴포저에 모델 선택기).
- **실측**(8783, ignoreCache 새로고침): 구조 `{modelInComposer:true, modelInTopbar:false, reasoningInComposer:true, reasoningText:'', attachIcon:#ph-plus, goalInTopbar:true, glassBtn:false, actionSlot:false, topbarRightKids:[btn-export-session, btn-goal]}` · 레이아웃 컴포저 x528 w820 h54, `btn-attach` x537(30) → textarea x573 w510 → `model-picker` x1089 w188 → `btn-reasoning` x1263 w30 → `btn-send` x1299 w44, 겹침 없음 · 팝오버 x995~1295 y462~597(눈금 자동~맥스) · 모델 메뉴 x937~1257 y487~608(현재 모델 체크) · 자율 목표 모달 열림·활성(`rgb(0,113,236)`)·설정 화면에서 숨김 · 새 대화에서 실제 전송 "안녕하세요" 응답 정상. 스크린샷 `docs/screenshots/ui-m38-chat.png`·`ui-m38-reasoning-pop.png`·`ui-m38-model-menu.png`·`ui-m38-goal-modal.png`·`ui-m38-goal-active.png`·`ui-m38-chat-answer.png`.

## UI 수정 9차 — 추론 버튼 세로 중앙 정렬 · 설정 자율 목표 패널(최대 턴 수·최대 제한 시간·API 요금 경고) (2026-12-16, 사용자 건의)

- **추론 버튼 중앙 정렬**: `.composer > .tool-chip { align-self: center; }` — 입력창 높이 54px 기준 `+`(btn-attach)·모델 pill·추론 아이콘(btn-reasoning)·전송 버튼의 세로 중심이 모두 633px(dCenter 0)로 일치(이전 추론만 7px 아래).
- **설정 › 자율 목표 모드 패널 보강** (`settings.js paintM37`, `style.css .cost-warn`):
  - 제목 "자율 목표 모드 — 최대 턴 수 · 최대 제한 시간", 설명에 컴포저 오른쪽 위 [자율 목표] 버튼으로 켜고 끈다는 안내.
  - **API 요금 경고 박스** `#m37-goal-warn`(빨간 테두리 `rgb(215,0,21)`·`ph-warning-circle`): "API 요금 주의 — 자율 목표 모드는 목표를 이룰 때까지 모델을 여러 번 호출해요. 턴 수·시간을 크게 잡을수록 요금이 많이 나올 수 있어요. 최대 턴 수·최대 제한 시간·이번 달 사용 한도 중 먼저 닿는 쪽에서 자동으로 멈춰요."
  - 입력: 최대 턴 수(3~50, `#m37-goal-turns`) · 최대 제한 시간(분, 1~120, `#m37-goal-minutes`) → [자율 목표 설정 저장] → `goals.max_turns`·`goals.max_minutes` PUT. 저장 후 `paintM37` 재렌더 + `HermesChat.refreshTools()` 로 컴포저 경고 모달 숫자 즉시 반영.
  - 안내 줄: "지금 적용: 최대 N턴 · 최대 M분 · 이번 달 사용 X% (₩ / 한도 ₩) · 이번 달 사용 한도에 닿으면 자동으로 멈춰요." (`composer.goal` 값 사용, 한도 없으면 "이번 달 사용 한도 없음").
- **실측**: 입력창 중심 y=633 — btn-attach/model-picker/btn-reasoning/btn-send 모두 dCenter 0 · 설정 패널 값 20/30·경고 박스 표시 → 15/45 로 저장("자율 목표 설정을 저장했어요", state 15/45) → 채팅 자율 목표 모달 "15턴·45분" 반영 → 20/30 원복 후 모달 "20턴·30분" 확인. 스크린샷 `ui-m38-chat.png`·`ui-m38-goal-settings.png`·`ui-m38-goal-modal.png`.
- **테스트 369 passed**: `test_m3_7_ui.py` 가드에 `.cost-warn`, `.composer > .tool-chip`, `m37-goal-warn`, "API 요금 주의", "최대 턴 수", "최대 제한 시간", "이번 달 사용", `refreshTools` 추가.

## M3-8 완료 — 스킬 향상 알림 "스킬 향상됨 · 이름 — 사유" (2026-12-16, 승인 D1~D5 전부 A + D4 비차단 조건)

- **D1 사유 생성** (`core/reflection.py`): `SKILL_PROMPT` 에 `improved_reason` 지침 추가(기존 스킬 수정 시 한국어 한 문장 ≤80자, 새 스킬은 빈 문자열). `IMPROVED_REASON_MAX=120`·`DEFAULT_IMPROVED_REASON="이번 작업에서 더 나은 절차를 반영했어요"`. 정리 JSON 에서 사유를 공백 정리·120자 절단하고, 스킬을 쓴 실행인데 사유가 없으면 기본 문장으로 채운다. 판단 프롬프트 입력에 `[이번 실행에서 사용한 스킬]` 목록 추가.
- **D2 향상 판정**: `_used_skill_slugs(conn, run_id)` — 해당 run 의 `skill_used` 이벤트(fs_read `skills/<슬러그>.md`) 슬러그 집합. `update_slug` 가 그 스킬이면 `improved=True·used=True`, 아니면 `improved=False`(기존 "보강됨"). `skill_updated` 이벤트 payload 에 `improved`·`used`·`improved_reason` 추가(스키마 변경 없음).
- **D3 채팅 표시** (`web/chat.js`): `appendSkillUpdated(data, opts)` — improved 면 ✨ **스킬 향상됨 · 이름 vN** `— 사유` + [보기] 노트(토스트 "스킬 향상됨 · 슬러그"), 아니면 기존 "스킬 보강됨 · 이름 vN". CSS `.skill-reason`.
- **D4 실시간 + 재생, 비차단**:
  - `api/routes_chat.py`: `POST_RUN_GRACE_S=15.0`, `/api/runs/{id}/events?post_run=1` 이면 완료(completed) 뒤 남은 이벤트가 없어도 최대 15초까지 새 이벤트를 기다려 보낸다(기본 스트림은 기존처럼 즉시 종료 — 기존 테스트 영향 없음). `GET /api/sessions/{id}/notes` 신규 — 그 세션 실행들의 `skill_updated` 이벤트(오래된 순, 최대 100개). `repo.list_session_events`.
  - `chat.js`: `watchPostRun` 이 `post_run=1` 으로 붙고 17초까지 유지(`POST_RUN_WATCH_MS=17000`), 세션 가드. **메인 답변은 `finishRun` 에서 이미 완료 처리(run.busy=false·setBusy(false))된 뒤 관찰용 스트림만 열므로 입력이 잠기지 않는다.** 다음 메시지 전송 시 `onSubmit` 은 활성 실행 스트림(run.es)만 닫아 백그라운드 관찰 스트림을 유지한다(다른 대화로 이동하면 `resetRun→closeStreams` 로 닫힘). `loadMessages` 가 `replaySkillNotes(sid)` 로 저장된 향상 노트를 토스트 없이 재생(중복 없음).
- **D5 제안 카드**: `_suggest_candidate(improved, improved_reason)` 가 `skill_suggested` payload 에 `improved`·`improved_reason` 를 싣고, 카드에 "향상 사유: …" / "사유: …" 한 줄(`.card-reason`). 카드에서 [보강]을 누르면 같은 사유로 향상 노트.
- **테스트 6개 추가 → 375 passed** (`tests/test_m3_8.py`): ① 스킬을 fs_read 로 쓴 실행에서 보강 → `skill_updated` improved=True·used=True·사유 일치 + notes API 재생 + LLM 요청에 지침·사용 스킬 포함 ② 안 쓴 스킬 보강 → improved=False·사유 "" ③ 사유 누락 시 기본 문장 fallback ④ ask 모드 제안에 improved·사유 실림(파일 미변경) ⑤ `post_run=1` 스트림이 완료 뒤 백그라운드 이벤트를 기다렸다 받고 유예 후 종료(기본 스트림은 즉시 종료) ⑥ UI 가드(스킬 향상됨·skill-reason·/notes·post_run=1·card-reason·17000).
- **실측**(스크래치 인스턴스 8788 · 스크립트 가짜 LLM · 스킬 2개): 메시지 1회차 → fs_read(보조-읽기)·fs_read(메모-정리) 두 도구 사용 → 완료 답변 직후 ✨ "스킬 향상됨 · 메모 정리 v2 — 요약 전에 폴더 목록을 먼저 확인하는 단계를 넣었어요" 노트가 채팅에 실시간 표시(토스트). 완료 직후 입력창 활성 → 두 번째 메시지 즉시 전송·응답 정상(관찰 스트림 유지 중). 새로고침 후 같은 노트가 1번만 재생. 스크린샷 `docs/screenshots/m3-8-skill-improved.png`·`m3-8-skill-improved-reload.png`.

## M3-9 완료 — 예약 화면(새 예약/편집) 쉬운 개편: 시간 선택기·한국어 미리보기·세부 설정 접기·레이아웃 정리 (2026-12-16, 사용자 지시)

- **쉬운 시간 선택기** (`web/cron.js` openForm 전면 개편): 기본 폼은 `이름 · 시킬 일 · 언제 실행할지` 3가지만.
  - 반복 주기 세그먼트 `#cron-f-freq` — **매시 / 매일 / 매주 / 매월**(`data-freq`). 매시=`분`만, 매일=`시·분`, 매주=`시·분`+요일 체크 칩 `월화수목금토일`(`data-dow`, 1..6,0), 매월=`시·분`+날짜(1~31일).
  - 시 옵션은 한국어 라벨(오전 12시~오후 11시), 분 00~59분. 변경 즉시 `buildCron()` 으로 `분 시 일 월 요일` cron 식을 만들어 숨은 `#cron-f-schedule` 에 자동 기록(매시 `M * * * *`, 매일 `M H * * *`, 매주 `M H * * dow목록`, 매월 `M H D * *`). 요일 미선택 시 "요일을 하나 이상 골라 주세요." + 저장 차단.
  - **직접 입력(고급)**: `<details id="cron-f-advanced">` 접힘 안에 cron 식 입력. 직접 고치면 안내 문구 노출, 저장은 그 식 그대로. 기존 예약 편집 시 `parseCronToPicker()` 로 식을 선택기 상태로 역변환하고, 선택기로 표현 못 하는 식이면 고급 패널을 자동으로 펼쳐 보여 준다.
- **한국어 미리보기 + 다음 실행**: 선택/입력 바로 아래 `#cron-f-preview`(160ms 디바운스로 `POST /api/cron/preview`). 성공 시 "매일 오전 09:00에 실행돼요 · 다음 실행: 2026-12-17 09:00"처럼 즉시 표시, 잘못된 식은 빨간 글씨로 서버 검증 메시지("시 필드 범위(0~23)를 벗어났어요: 99"). 미리보기 갱신 중 기존 문구를 지우지 않아 깜빡임 없음.
- **백엔드** (`core/cron.py`, `api/routes_cron.py`): `preview_text(expr)` — 매일/매시 정각·N분/매주 요일·N요일/매월 N일/`*/N` N분마다/매분 한국어 문장, 복잡한 식은 `cron 식 '…' 으로 실행돼요` 로 fallback. `job_public` 에 `preview` 필드 추가(기존 `describe` 유지 — 기존 테스트 호환). `POST /api/cron/preview {schedule}` → `{ok, schedule, preview, describe, next_run_local}`(설정 시간대 기준, 오류 422). 예약 카드도 한국어 미리보기 + 다음 실행을 크게, 원본 cron 식은 메타 줄에 표시.
- **세부 설정 접기**: 실행 모드·최대 단계(1~20)·최대 실행 시간(초, 0=전역)을 `<details id="cron-f-details">` "세부 설정 (기본값 권장)" 안으로 이동(기본 접힘). 자율 모드 경고 문구는 기존처럼 모드 선택 시 표시. 실행 모드 드롭다운은 폼 전체 폭(`max-width:100%`) + 짧은 문구("읽기 전용 (파일 쓰기·삭제·터미널 도구 거부)" / "자율 (파일 쓰기·터미널 도구를 승인 없이 실행)")로 잘림 없음(실측 폭 786px·clientW 784·scrollW 784).
- **레이아웃**: `.page-title` line-height 1.25→1.5·padding-top 3px 로 "예약" 제목 윗부분 잘림 해소(실측 line-height 33px·top 108px). 제목 옆 `.page-head` 정렬 유지. 예약 폼 CSS(`.cron-builder`, `.cron-row`, `.cron-pick`, `.dow-list`, `.dow-chip`(체크 시 accent-fill), `.cron-preview`, `.cron-advanced`, `.cron-details`).
- **테스트 +3 → 378 passed** (`tests/test_cron.py`): `preview_text` 문장 16종(매일 오전/오후·자정/정오·매시 정각/N분·매주 요일/범위·매월·*/N·매분·복잡한 식 fallback·오류), `POST /api/cron/preview` 성공(다음 실행 시각이 선택 시각과 일치)·422(잘못된 식·빈 값), `job_public.preview` 노출 + 기존 `describe` 유지. UI 가드 갱신(`data-freq`, 매시/매일/매주/매월, `cron-f-preview`, `/api/cron/preview`, `data-dow`, `parseCronToPicker`, "직접 입력(고급)", "세부 설정 (기본값 권장)", cron 스타일 셀렉터).
- **실측**(8783): 매일 기본 "매일 오전 09:00에 실행돼요 · 다음 실행: 2026-12-17 09:00" · 매시 30분 → `30 * * * *` "매시 30분에 실행돼요" · 매주 수·금 08:30 → `30 8 * * 3,5` "매주 수·금요일 오전 08:30에 실행돼요 · 다음 실행: 2026-12-18 08:30" · 월 요일 전부 해제 시 안내 + 저장 차단 · 매월 15일 18:05 → `5 18 15 * *` "매월 15일 오후 06:05에 실행돼요" · 저장(이름 아침 요약·자율·8단계·120초) → 카드 "매일 오전 09:00에 실행돼요 · 다음 실행 …" + 메타 `0 9 * * * · … 최대 8단계 · 120초` · 편집 시 선택기·세부값 복원(세부 설정은 접힘) · 고급에 `0 99 * * *` → 빨간 오류, `*/15 * * * *` → "15분마다 실행돼요 · 다음 실행 …" 저장·재편집 시 고급 자동 펼침 확인. 스크린샷 `docs/screenshots/cron-form-easy-day.png`·`cron-form-easy-week.png`·`cron-form-easy-month.png`·`cron-form-details.png`·`cron-form-advanced.png`·`cron-form-edit.png`·`cron-list-job.png`.

## M3-10 완료 — 공급자 단가 매핑 수정 (비용이 ₩0·0%로 보이던 문제) (2026-12-16)

- **원인**: 모델 목록 캐시(`providers.<id>.models_cache`)의 `extra.pricing`(게이트웨이가 준 1토큰당 USD 단가)을 저장만 하고 사용하지 않아, 로컬이 아닌 모든 호출의 `llm_usage.cost_usd` 가 NULL 로 기록됐다 → `priced_calls=0`, 사용량 ₩0·월 한도 0%.
- **수정** (`llm/registry.py`): `_pricing_from_extra`·`model_pricing(conn, provider_id, model)`·`usage_cost(conn, provider, provider_id, model, prompt_tokens, completion_tokens, fallback_model=None)` 추가.
  - pricing 형식: `prompt`/`completion`(문자열 숫자 허용), `input`/`output`, `input_cost_per_token`/`output_cost_per_token`, 없으면 `list.{prompt,completion}`(할인 전 정가) 대체. 음수·비숫자·inf 무시, 0 단가는 무료 모델로 인정.
  - 모델 조회: 정확 일치 → 대소문자 무시 → 슬래시 없는 이름은 캐시 `회사/모델` 유일 매칭. 응답 모델명이 다르면 요청 모델명으로 폴백.
  - 로컬 공급자는 0.0, 단가를 모르는 공급자(Anthropic·OpenAI 등 /models 에 단가 없음)는 기존처럼 None(토큰만 집계).
- **호출 지점 3곳**: `core/runner.py` `call_llm`(chat/compress), `core/reflection.py` `_call_json`(memory/skill), `core/title.py`(title) — 토큰 수를 먼저 계산해 `registry.usage_cost` 로 비용을 넣고 `llm_usage` 에 저장.
- **테스트 +4 → 382 passed** (`tests/test_m3_10_pricing.py`): 모델 캐시 pricing 파싱·대소문자·공급자 분리·미존재, 공식(11·3e-8+7·1.2e-7=1.17e-6 USD)·로컬 0·미상 None·응답명 폴백·불량값 무시·`list` 정가 대체·무료 0단가, 실제 run 후 `llm_usage.cost_usd=0.0025`·`usage_summary`/`/api/usage` `priced_calls≥1`·`cost_krw=4`·한도 ₩10 대비 `used_pct=40.0`, 단가 없는 공급자는 cost_usd NULL 유지.
- 참고: 과거 NULL 행은 소급 계산하지 않는다(호출 시점 단가 저장 원칙). 기존 캐시에 이미 pricing 이 들어 있어 재시작만으로 새 호출부터 반영된다.

## M3-11 완료 — 자잘한 개선: 타이핑 지연 연출(B8) · 답변 표시 개선(S7) (2026-12-16)

- **설정 키 6개 추가(104→110)**: `human_delay.enabled`(기본 꺼짐)·`human_delay.min_ms`(800, 0~5000)·`human_delay.max_ms`(2500, 0~8000, 최소>최대 422)·`display.timestamps`(true)·`display.friendly_tool_labels`(true)·`display.show_cost`(false). `routes_settings.py` USER/NUMBER/BOOL 목록 + 검증.
- **타이핑 지연(B8)** (`chat.js`): `humanDelayMs()` — 켜져 있으면 토큰 스트리밍 조각은 숨기고(생각 중 표시 유지) 완성된 답을 최소~최대 사이 무작위 지연 뒤에 표시. `humanPending` 카운터로 지연 중 `hideTyping()` 이 스피너를 지우지 않고 타이머가 말풍선을 붙인 뒤 정리. 세션 전환 시 `clearHumanPending`. 실제 서버 처리·실행 완료 시각은 그대로(표시만 지연).
- **도구 이름 한국어(S7)**: `TOOL_LABELS` — fs_read→파일 읽기, fs_list→폴더 보기, fs_search→파일 검색, fs_write→파일 쓰기, fs_delete→파일 삭제, shell_exec→명령 실행, web_search→웹 검색, fetch_url→웹 페이지 읽기, http_request→HTTP 요청, kb_search→내 자료 검색, ask_user→질문. 끄면 원래 도구 이름.
- **말풍선 시각(S7)**: 사용자·어시스턴트 말풍선에 `HH:MM`(`.msg-time`, `created_at` 사용). 끄면 숨김.
- **답변 아래 토큰·예상 비용(S7)**: `display.show_cost` 켜면 어시스턴트 말풍선 도구줄에 `토큰 N · ≈₩X`(1원 미만은 소수 둘째 자리, 단가 모르면 "단가 정보 없음"). `repo.usage_for_run(conn, run_id)`(llm_usage 합계 — prompt/completion 토큰·비용·호출 수) → `GET /api/runs/{id}` 응답 `usage`, `GET /api/sessions/{id}/messages` 어시스턴트 메시지 `usage`. 완료 시 `attachRunUsage` 로 실시간 표시 + 새로고침 후에도 표시.
- **설정 화면**(`settings.js` paintBehavior): "화면 표시"(시각·도구 이름·토큰/비용 체크박스) + "타이핑 지연 연출"(켜기 + 최소/최대 ms 입력 + [지연 시간 저장]). `put()` 이 `Hermes.state.settings` 도 갱신해 채팅에 즉시 반영.
- **CSS**: `.msg-time`, `.msg-cost`, `.msg-user-wrap`(사용자 말풍선+시각 세로 정렬, 말풍선 최대 폭 유지), `.msg-meta.user-meta`.
- **테스트 +3 → 382+3=385 passed** (`tests/test_m3_11_display.py`): 설정 저장·타입/범위/최소>최대 422, 메시지·실행 응답의 `usage`(11+7토큰·0.0025 USD)·`created_at`(사용자 메시지 usage None), UI 가드(chat.js TOOL_LABELS·humanPending·attachRunUsage·표시 설정 키, settings.js 체크박스·지연 입력, style 셀렉터).
- **실측**(스크래치 8789 · 가짜 LLM 스크립트 · 지연 1200ms 고정): 전송→답 표시까지 2.18초(처리 ~1초 + 지연 1.2초), 단계 칩 "[1] 파일 읽기 · …note.txt 읽기", 어시스턴트 시각 18:22·`토큰 36 · ≈₩700`(2회 호출 11+7토큰 × 단가 0.01/0.02 USD·환율 1400), 사용자 시각 18:22, 새로고침 후에도 동일 표시. 스크린샷 `docs/screenshots/m3-11-display.png`·`m3-11-display-reload.png`.
- **남긴 S급(다음에)**: quick_commands(저장 프롬프트 단축어), 로그 로테이션, 긴 붙여넣기 접기, 단계 칩 묶기·턴 요약.

## M4-1 완료 — Hermes 기본 스킬 39개 번들(스킬 탑재) (2026-12-16)

- **결정 D1~D7 전부 A안** 으로 구현(사용자 "1-2-3 순으로 만들어줘" 승인).
  - D1 번들 소스: `src/hermes_kr/skills_bundled/<슬러그>.md` 39개 + `bundled_manifest.json` (버전 1). 새 데이터 폴더 부팅 시 `skills/` 로 자동 시드.
  - D2 형식: 단일 `.md`(허용 범위 유지) · frontmatter `source: builtin` · 본문 7,000자 이하(실측 최대 6,937자) · 파일 8KB 이하(최대 7,699바이트). Hermes 원문(MIT)에서 Windows 불가 5개(apple-notes·apple-reminders·findmy·imessage·xurl) 제외, 도구 이름 치환(terminal→shell_exec, read_file→fs_read, write_file/patch→fs_write, search_files→fs_search, web_extract→fetch_url, execute_code→shell_exec, 지원 안 하는 도구는 "(이 앱에서는 생략)", `~/.hermes/`→데이터 폴더) + 한국어 머리말("## 준비물", "## 브로콜리 도구 이름").
  - D3 카탈로그: `SKILLS_INDEX_LIMIT` 40→**60**, `skills_index` 정렬 사용자·자동 → 기본 순(그룹 안 사용 횟수·이름).
  - D4 보강: 모든 파일 앞머리에 도구 이름 안내.
  - D5 관리: 스킬 목록에 접이식 "기본 스킬 39개 · Hermes 원본 (편집·되돌리기 가능)" 섹션 + `기본` 배지. 편집 화면에서 기본 스킬은 삭제 버튼 대신 **기본값으로**(`POST /api/skills/{slug}/reset`). 기본 스킬 DELETE 는 422("기본 스킬은 삭제할 수 없어요 — '기본값으로 되돌리기'를 써 주세요.").
  - D6 충돌·정리 제외: 중복 검사(is_duplicate)는 39개 포함 전체 대상 그대로, 큐레이터 `maybe_run` 은 `source == builtin` 건너뜀(목록 상태도 기본 스킬은 항상 active).
  - D7 배포: `packaging/broccoli.spec` datas 에 `skills_bundled` 추가(EXE 재포장은 추후 사용자 지시).
- **구현 세부**
  - `scripts/build_skills_bundle.py --source <Hermes 설치의 hermes-agent/skills>` — 원문 변환·압축·매니페스트 생성 재현 스크립트.
  - `core/skills.py`: `seed_bundled` 3분기(파일 없음→복사 / 상태 해시와 같으면 무수정→새 번들로 교체 / 다르면 사용자 편집→보존), 상태 파일 `skills/.bundled_state.json`(설치 당시 해시), `reset_builtin`, `builtin_slugs`, `is_builtin_manifest_slug`. `render_skill_text` 가 `source: builtin` 보존(편집해도 기본 스킬임). DB `skills.source` CHECK(auto/user) 는 스키마 변경 없이 그대로 — DB 행은 user 로 저장하고 파일 frontmatter 가 진실 원천.
  - `config.py` `Settings.seed_builtin_skills`(기본 True; 기존 테스트 conftest 는 False 로 격리). `api/routes_memory.py` 목록 `builtin` 플래그·기본 스킬 상태 active·reset 라우트·삭제 가드.
  - `web/skills.js`+`style.css`: 기본 스킬 섹션, `기본` 배지, 편집 meta "기본 스킬 (Hermes 원본 · 편집 가능)", 기본값으로 버튼(확인 대화상자→POST→토스트 "기본값으로 되돌렸어요"→편집기·목록 새로고침).
- **테스트 +7 (385→392 passed 예정)** `tests/test_m4_1_bundle.py`: 번들 무결성(39·제외 5·7,000자·8KB·source builtin·준비물/도구 이름), 시드 39·DB 제약·카탈로그 40줄(사용자 먼저)·멱등, 시드 3분기(편집 보존·무수정 교체), reset·비기본 거부, 큐레이터 기본 스킬 제외, API(builtin 플래그·편집 후 유지·삭제 422·되돌리기·비기본 422), UI·패키징 가드. 기존 `tests/test_skills.py` 인덱스 테스트 40→60 갱신.
- **실측**(8790 · 새 데이터 폴더): 첫 부팅에 39개 시드·`/api/skills` 39개 모두 builtin 확인, 스킬 화면 "기본 스킬 39개 · Hermes 원본 (편집·되돌리기 가능)" 접힘 기본·펼침 39항목·기본 배지 39개, github 편집기 meta "기본 스킬 (Hermes 원본 · 편집 가능)"·기본값으로 버튼 있음·삭제 없음, 설명 수정 저장(v2, builtin 유지) → 기본값으로 되돌리기 → v1·원래 설명·토스트 확인. 스크린샷 `docs/screenshots/m4-1-skills.png`·`m4-1-skill-editor.png`·`m4-1-skill-reset.png`.
- **남긴 것·한계**: 스킬 39개 본문은 원문(영문)을 압축·도구명 치환·한국어 머리말로 옮긴 형태이며 전면 한국어 재작성은 후속 과제. 스펙 문서는 `docs/00-master-spec-v1.4.md` 로 분리(추가 절 "M4 기본 스킬"). EXE 재포장은 사용자 지시 대기.

## M4-2 완료 — Hermes 감사 S급 잔여 6종 마감 (2026-12-16, 계획서 `docs/plan-m4-2.md`, 승인 D1~D11 전부 A)

- **기준선 → 결과**: M4-1 커밋 `7550628`(**392 passed**, 스키마 v9, 설정 키 110) → **399 passed**, 스키마 **v10**, 설정 키 **118**. 감사 S급 8항목 중 남아 있던 S7(표시 5종)·S8(quick_commands)를 모두 마감 → **S급 8/8 완료**.
- **D1~D3 quick_commands** (`core/quick_commands.py`·`api/routes_quick.py`·`db/schema.sql` v10):
  - `quick_commands` 테이블(id, name UNIQUE NOCASE, body, description, use_count, created_at, updated_at) + `idx_quick_commands_order`. 마이그레이션 v9→v10 자동 백업. 이름 1~24자(`^[가-힣A-Za-z0-9_-]+$`, 앞 `/` 제거), 본문 1~4,000자, 설명 ≤80자, 최대 50개, 중복 422.
  - API: `GET/POST /api/quick-commands`, `PUT/DELETE /api/quick-commands/{id}`, `POST /api/quick-commands/{id}/used` (부분 수정 지원, 없는 id 404).
  - 입력창 `/` 팝오버(`#quick-pop`): 이름·설명 필터, ↑↓ 이동, Enter/Tab 선택, Esc 닫기, `e.isComposing`(한글 IME) 중 Enter는 선택하지 않음. `/이름`만 있으면 본문으로 교체, `/이름 추가 텍스트`면 본문 + 빈 줄 + 추가 텍스트로 교체(자동 전송 안 함). 선택 시 사용 횟수 +1. `app.js` 키다운이 `HermesChat.onKeyDown`(팝오버 열림 시 우선 처리)을 먼저 호출.
  - 설정 "자주 쓰는 프롬프트" 섹션(`renderQuickCommands`): 목록(이름·설명·사용 횟수·편집·삭제 confirm) + 추가/편집 폼(이름·설명·본문) + 오류 표시.
- **D4·D5 paste_collapse** (`chat.js`·`style.css`·`routes_settings.py`): 입력창 paste 후 결과가 `display.paste_collapse_lines`(기본 12, 4~60줄) **또는** `display.paste_collapse_chars`(기본 1500, 200~20000자)를 넘으면 입력창을 3줄 높이(84px — 첫 구현 68px에서 셋째 줄 하단이 살짝 잘려 실측 후 84px로 보정)로 접고 위에 "긴 텍스트 붙여넣음 · N줄 · M자 [펼치기/접기] [×]" 바 표시. 전체 텍스트는 그대로 유지·전송, 펼치기 시 최대 160px, 기준 아래로 줄면 자동 해제, 전송/세션 이동 시 초기화. 설정 키 `display.paste_collapse`(기본 true) 포함 3개.
- **D6·D7 tool_progress_grouping** (`chat.js`·`style.css`·`routes_chat.py`·`repo.list_session_tool_events`): 설정 `display.tool_progress_grouping`(기본 true) 켜짐이면 한 실행의 `step`·`skill_used` 칩을 `.activity-group[data-run-id]` 로 묶는다. 실행 중 최근 2개만 + "이전 N단계 ▸"(클릭 펼침), 완료 시 "도구 N단계 ▸"(실패 시 " · 실패 F") 접힘, 1단계면 낱개 칩 그대로, 세로 전환 시 낱개 `.activity`. 새 실행이 이전 그룹을 지우지 않음.
  - 재생: `GET /api/sessions/{id}/tool-steps` → run별 `{step(step_no, tool, ok, summary), skill_used(slug, use_count, step_no)}`(최대 500 이벤트, 404 세션 없음). 대화 불러오기 때 어시스턴트 말풍선(`data-run-id`) 바로 위에 그룹 삽입, `data-ev-key`(run:type:step_no…)로 실시간+재생 중복 방지, 진행 중 실행은 펼침 상태.
- **D8 turn_summary** (`core/turn_summary.py`·`routes_chat.py`): 서버가 `runs`·`run_events`(`step`·`done`)에서 구조화 `{duration_ms, steps, failures, by_tool}` 계산. `GET /api/sessions/{id}/messages` 어시스턴트 메시지에 `summary`(배치 조회, N+1 방지), `GET /api/runs/{id}` 에 `summary` 추가. 클라이언트 `turnSummaryText()` — `"3.2초 · 도구 4단계 (파일 읽기 2 · …)"`, 도구 0이면 `"1초 미만 · 답변만"`/`"1.2초 · 답변만"`, 4종 이상은 상위 3개 + "외 N", 실패 `" · 실패 F"`. DB 시각이 초 단위라 0ms 실행은 `"1초 미만"`으로 표기. 설정 `display.turn_summary`(기본 true), 실시간은 완료 후 `attachRunSummary`(이 실행의 말풍선이 있을 때만 — 다른 실행 말풍선 덮어쓰기 버그를 실측 중 발견·수정), 새로고침은 메시지 응답의 `summary`.
- **D9 tool_preview_length** (`chat.js`·`routes_settings.py`): `clipPreview()` 표시 전용 — 도구 칩 인자 미리보기(summary)만 앞 N자 + `…`(기본 80, 0=제한 없음, 20~300), 원문 전체는 칩 `title` 툴팁. 실시간·그룹·재생·낱개 공통, 저장 이벤트·승인 카드·턴 요약은 원문 유지.
- **D10·D11 bell_on_complete** (`web/bell.js` 신규, index에 chat.js보다 먼저 로드): Web Audio 합성 2음(880Hz → 1318.5Hz, 외부 자산 없음), 첫 사용자 제스처에서 AudioContext unlock, 마스터 게인 `0.25 × volume/100`. `finishRun` 에서 `status === "completed"` 일 때만 재생(실패·취소·새로고침 재생·예약 실행 제외). 설정 `display.bell_on_complete`(기본 false, 0~100 볼륨 `display.bell_volume` 기본 60) + 체크박스·볼륨 입력·[알림음 설정 저장]·[미리 듣기].
- **설정 UI** (`settings.js` paintBehavior): 화면 표시에 턴 요약·그룹 묶기 체크박스 + 미리보기 글자 수 저장, "긴 붙여넣기 접기" 묶음(켜기·줄 수·글자 수·저장), "완료 알림음" 묶음(켜기·볼륨·저장·미리 듣기). 스키마 표기 v10.
- **테스트 +7 → 399 passed** (`tests/test_m4_2.py`): quick_commands CRUD·검증·정렬·삭제·404, 코어 상한/대소문자 유일성, v9→v10 마이그레이션·백업·데이터 보존, 새 설정 8키 검증·경계값, tool-steps 재생+turn summary API(실제 fs_read·fs_list 실행), summary 헬퍼(0단계·실패·배치·None), UI·bell 가드. 기존 스키마 리터럴 v9→v10 갱신(`test_db`·`test_kb`·`test_m3_7_attachments`·`test_m3_7_ui`·`test_web`·`settings.js`).
- **브라우저 실측**(8791 · 가짜 LLM 두 차례 교체 · 1603×676):
  - quick_commands: `/` 입력 → 팝오버 `/번역·/요약`, `/번역 오늘 날씨` 필터 1개 → Enter → 입력창 `"다음 내용을 영어로 자연스럽게 번역해 줘:\n\n오늘 날씨"`·자동 전송 안 함·사용 횟수 1 증가. 설정 UI에서 `/인사` 추가·편집(설명 변경)·`/요약` 삭제 확인.
  - 붙여넣기 접기: 30줄 620자 → 바 "긴 텍스트 붙여넣음 · 30줄 · 620자", 84px 접힘 → 펼치기 160px·접기 84px → × 비움. 기준 8줄/800자 저장 후 10줄에서 접힘·5줄에선 안 접힘. 전송된 사용자 메시지 원문 620자 보존.
  - 도구 그룹·턴 요약·벨: 3단계(fs_read note.txt → fs_search 126자 패턴 → fs_list) 실행 중 "이전 1단계 ▸", 완료 "도구 3단계 ▸" 접힘·펼침 시 칩 3개(`[1] 파일 읽기 · note.txt 읽기`, `[2] 파일 검색 · '가나다…'(80자+…)` title 원문 143자, `[3] 폴더 보기 · (기본 폴더) 목록 보기`), 요약 `1.0초 · 도구 3단계 (파일 검색 1 · 파일 읽기 1 · 폴더 보기 1)`, AudioContext 스텁으로 완료 시 880Hz·1318.5Hz 2음 기록. 새로고침 후 그룹이 어시스턴트 말풍선 바로 위에 `도구 3단계 ▸`로 재생·요약 유지. 두 번째 실행(`/번역 안녕`) 응답 `"1초 미만 · 답변만"`, 앞 실행 요약 유지·벨 2음.
  - 설정: 새 컨트롤 전부 렌더, 미리 듣기 2음, 벨 끔/볼륨 35 저장(`false|35`), 미리보기 40·접기 8줄/800자 저장 후 채팅에 즉시 반영(재생 칩 40자+…), 스키마 v10.
  - 스크린샷 `docs/screenshots/m4-2-quick-popup.png`·`m4-2-paste-collapse.png`·`m4-2-chat.png`·`m4-2-group-expanded.png`·`m4-2-settings.png`.
- **남긴 것**: EXE 재포장·배포용 글꼴·Inno Setup 설치 파일은 사용자 지시로 보류. 다음 작업은 M4-3(기본 스킬 39개 한국어 재작성·원문 동봉 파일 선별), 그다음 문서 최신화.

## M4-3 완료 — 기본 스킬 39개 한국어 정본 + 원문 동봉 파일 선별·매니페스트 v2 (2026-12-16, 계획서 `docs/plan-m4-3.md`, 승인 D1~D10 전부 A)

- **기준선 → 결과**: M4-2 커밋 `525da28`(**399 passed**, 스키마 v10, 설정 키 118) → **407 passed**, 스키마 v10 유지, 설정 키 118 유지. `bundle_version` 1 → **2**, `SKILL_MAX_BYTES` 8,192 → **24,576**(본문 7,000자 상한 유지 — 한글 UTF-8 3바이트 때문에 8KB로는 7,000자를 담을 수 없음).
- **D1~D3 한국어 재작성**: 39개 전부 본문을 「~한다」체 간결한 지시문으로 번역(해요체 아님). 코드 펜스·인라인 코드·CLI 명령/플래그·도구 이름·경로·URL·환경변수·에러 문구는 원형 유지. `description` 한국어(180자 이하), `triggers` 원문 태그 + 한국어 대표어 1~2개(≤8), `name`·`version`·`enabled`·`created/updated`·`use_count`·`source: builtin` 유지. 원문에 없는 절차는 추가하지 않음.
- **검증 결과**(`scripts/check_skills_bundle.py`): 39개 전부 `RESULT OK errors=0`. 한글 비율 평균 **0.813**, 최소 **0.566**(humanizer), 최대 본문 6,999자, 최대 파일 14,201바이트. 경고 12건은 원문 인라인 토큰 누락(대부분 Hermes 전용 도구명을 브로콜리 도구명으로 의도적으로 치환했거나 미동봉 스크립트/문서 조각 — claude-code 압축 120개, pdf 26, grounded-citations 25, computer-use 11, microsoft-office 10, obsidian 8, systematic-debugging 4, dogfood 3, humanizer 3, document-to-action-items 2, meeting-action-items 1, youtube-content 1).
- **D5·D7 원문 동봉 파일 선별**: 18개 스킬의 `references/`·`templates/`·`scripts/` 원문 239개 2,056.6KB 중 **14개 스킬 82개 파일 306,657바이트(299.5KB ≤ 300KB 예산)** 를 동봉.
  - 포함: architecture-diagram(`templates/template.html` 1), baoyu-infographic(`references/` 45), blocked-page-recovery(`scripts/recover_page.py`), dogfood(2), github(`references/` 10 + `templates/` 4 = 14), grounded-citations(refs 2), himalaya(refs 2), youtube-content(ref 1), google-workspace(refs 2), maps(`scripts/maps_client.py`), microsoft-office(refs 5), pdf(refs 3 + `scripts/pdf_read.py` = 4), arxiv(`scripts/search_arxiv.py`), p5js(`templates/viewer.html`).
  - 제외(스킬 전체): `hermes-agent`(Hermes 내부 문서 22개 123.7KB), `ascii-video`(ffmpeg 심화 8개 284.1KB), `manim-video`(Manim 미설치 15개 85.5KB), `popular-web-designs`(디자인 카탈로그 54개 845.6KB). `humanizer` 는 LICENSE만 있어 제외.
  - 제외(선택 스킬의 일부): 제3자 패키지·Hermes 내부 의존 스크립트(pdf 나머지 14개, office 20개, google-workspace 5개, p5js 4개, github 2개, grounded-citations 2개), youtube `fetch_transcript.py`(youtube_transcript_api 의존), p5js references 10개(110KB) 등.
  - 표준 라이브러리만 쓰는 스크립트 4개(maps_client.py·search_arxiv.py·recover_page.py·pdf_read.py)는 `HermesAgent/1.0` User-Agent를 `BroccoliAgent/0.1` 로 정리하고 `py_compile` 통과. 모든 동봉 파일 UTF-8 텍스트, `__pycache__`·`.pyc`·`tests`·50KB 초과 파일 없음.
- **D6·D8 매니페스트 v2·시딩·정본 보호**:
  - 저장 구조 `skills_bundled/<slug>.md` + `skills_bundled/<slug>/<rel>`; 매니페스트 v2에 파일별 `files[{path, sha256, bytes}]`, `bundle_version: 2`.
  - `core/skills.py`: `seed_bundled` 가 본문과 동봉 파일을 각각 3분기(없으면 복사 / 설치 해시와 같으면 무수정→교체 / 다르면 사용자 편집→보존)로 시드. 상태 `.bundled_state.json` v2 `{main, files}` + M4-1 v1 문자열 상태 호환. `reset_builtin` 은 본문+동봉 파일을 원본으로 덮어쓰되 사용자가 `<slug>/` 에 직접 추가한 파일은 보존. 동봉 폴더는 `scan_skills` 대상이 아니라 스킬 목록은 39개 유지. 본문 참조는 `skills/<slug>/...` (기존 `fs_read` 허용 경로).
  - `scripts/build_skills_bundle.py` 는 **매니페스트 v2 전용(--check 지원)** 으로 바꾸고 원문 자동 변환은 `scripts/import_hermes_skills.py --source … --out <스테이징>` 으로 분리(한국어 정본 보호 — skills_bundled 직접 덮기 거부). `scripts/check_skills_bundle.py` 신규(한글 비율·크기·헤더·매니페스트 해시·동봉 파일 목록/스크립트·깨진 참조·토큰 보존 경고).
- **D9 번역 QA**: 9개 병렬 번역 배치(4~5개씩) + 원문 대비 토큰 보존 자동 비교 + 자동 검사(39/39 OK) + 전 파일 크기·참조 정합 검사. 기존 M4-1 테스트의 영문 description 기대값은 한국어 매니페스트 설명으로 동적 비교하게 갱신.
- **테스트 +8 → 407 passed**: `tests/test_m4_3_bundle.py` — 39개 한국어 품질(한글 비율·헤더·참조), 매니페스트 v2·24KB·7,000자, 동봉 14스킬·82파일·299KB·스크립트 4개 컴파일, 시드(본문+82파일·상태 v2·스킬 목록 39·멱등), 수정 보존/무수정 교체/v1 상태 호환, reset(본문+동봉 원복·사용자 추가 파일 보존), 번들 동봉 파일 `fs_read("skills/github/templates/bug-report.md")` 실행 확인, 문서 최신화 가드. `tests/test_m4_1_bundle.py` 기대값 갱신(번들 v2).
- **브라우저 실측**(8792 · 새 데이터 폴더): 첫 부팅에 본문 39개 + 동봉 82파일 시드(`.bundled_state.json` v2, `bundle_version: 2`), `skills/github/templates/bug-report.md`·`skills/maps/scripts/maps_client.py`·`skills/baoyu-infographic/references/layouts/bento-grid.md`·`skills/pdf/scripts/pdf_read.py` 데이터 폴더에 생성 확인. `/api/skills` 39개 모두 builtin·description 한국어, 스킬 화면 "기본 스킬 39개" 펼침 시 39항목 한국어 설명(예: architecture-diagram "짙은 테마의 SVG 아키텍처…"), `github` 편집기 설명·본문 머리말 한국어, `기본값으로` 버튼 있고 삭제 버튼 없음. 에이전트가 `fs_read("skills/github/templates/bug-report.md")` 로 동봉 파일을 읽는 통합 테스트 통과. 스크린샷 `docs/screenshots/m4-3-skills.png`·`m4-3-skill-editor.png`.
- **남긴 것**: 동봉 참고 문서 일부(예: github references)는 원문 영문 그대로이며 Hermes 환경 변수 안내가 포함될 수 있음(본문에서 필요한 대체 절차 안내). EXE 재포장·글꼴·설치 파일은 계속 보류.

## M4-4 완료 — 전역 속도 개선: 실행 단위 중복 차단 · 읽기/검색 병렬 호출 · 단순 질문 지름길/경로 고정 · maps 한국 대중교통 예외 (2026-12-16)

- **배경**: 실사용 길찾기 테스트에서 모델이 같은 파일·검색을 반복하며 12단계를 왕복해 느려지는 병목 확인 → 개별 스킬이 아닌 실행기·플래너·프롬프트 전역 수정.
- **① 실행(run) 단위 전역 중복 차단** (`core/runner.py`):
  - 한 실행에서 이미 **성공한** `fs_read`(정규화 경로+범위 `max_chars`, 기본 20,000자) · `fs_list`(정규화 경로) · `web_search`(공백 정리·소문자 쿼리)를 DB `tool_calls` 기록으로 판별. 중간에 다른 도구가 끼어도, 승인·질문 재개로 새 스레드가 이어도 차단된다.
  - 중복이면 도구를 실행하지 않고(핸들러 호출·tool_call·step 이벤트 없음) 관찰로 `"이번 실행에서 이미 확인했습니다: fs_read(…, 범위 20,000자). 같은 파일을 다시 읽지 않았습니다. 앞서 받은 [도구 결과]의 내용을 그대로 사용하세요."` 같은 안내를 돌려주고 다음 스텝으로 넘어간다. 단일 호출 경로와 `tool_batch` 안쪽 모두 적용, 배치 안 같은 호출도 1회만 실행.
  - 상대경로·절대경로·`max_chars` 생략/명시가 달라도 같은 파일·범위면 `fs.resolve_path` 기준으로 같은 키. 정규식/패턴이 달라도 같은 쿼리면 `web_search` 차단.
- **② 읽기·검색 도구 병렬 실행** (`core/planner.py`·`core/runner.py`·`db/repo.py`):
  - 플래너 JSON 프로토콜에 `{"action":"tool_batch","calls":[{"tool":"web_search","args":{"query":"…"}},…],"thought":"…"}` 추가(최대 6개, `planner.MAX_BATCH_CALLS=6`). 기존 `tool`/`respond`/`ask_user` 는 그대로.
  - 배치 도구는 **승인 없이 실행되는 읽기·검색 도구만**: 하나라도 정책상 승인/거부 대상이거나 없는 도구·잘못된 인자면 배치 전체를 실행하지 않고 한국어 안내를 돌려준다(`병렬 도구 호출은 승인 없이 실행되는 읽기·검색 도구만…`).
  - 고유 호출은 `ThreadPoolExecutor`(최대 6 워커)로 **동시 실행** — 워커는 도구별 새 SQLite 연결로 핸들러만 실행(DB 쓰기 없음), `tool_calls`·`run_events`·`_note_skill_read` 기록은 메인 스레드에서 처리. 배치 호출은 `tool_calls.idempotency_key` 에 `b0`·`b1`… 접미사(`repo.add_tool_call(..., key_suffix=…)`)를 붙여 같은 스텝에 같은 도구가 여러 번 와도 충돌하지 않는다.
  - 배치 하나가 모델 스텝 1개만 소비 → 예: 서로 다른 `web_search` 2개 + `fs_read` 1개를 한 왕복에서 처리. 웹 검색 상한(`loop_caps.max_web_searches`)은 배치에 포함된 신규 검색 수까지 합산해 초과 배치는 거부. `_steps_summary` 는 `tool_batch(web_search,web_search)` 처럼 표시.
- **③ 시스템 프롬프트 지침** (`core/prompts.py`):
  - `PARALLEL_GUIDANCE`("## 정보 모으기 — 병렬 호출"): "독립적인 검색·읽기는 한 턴에 모아서 `tool_batch`로 동시에 호출한다(예: 서로 다른 web_search 2~4개)… 최대 6개, 같은 파일·폴더·검색어는 한 실행에서 한 번만 확인, 질문은 ask_user 한 번으로 모은다."
  - `HARD_RULES`(항상 포함): "단순 정보·대중교통 길찾기(특히 한국 버스·지하철)·최신 소식은 skills/ 파일이나 shell_exec를 뒤지지 말고 web_search를 1~2회 바로 써서 끝낸다." / "번들 스킬 스크립트는 현재 브로콜리 데이터 폴더 기준 `skills/<슬러그>/...` 상대경로만 쓴다. `~/.hermes`·`HERMES_HOME`·다른 앱의 AppData 경로 같은 외부 옛 경로를 참조하거나 실행하지 않는다."
  - `JSON_RULES`·`planner.build_system_prompt`: `tool_batch` 응답 형식 예시 추가(기존 "한 번에 한 행동" 문구 교체).
- **④ `maps.md` 한국 대중교통 예외·경로 고정** (`src/hermes_kr/skills_bundled/maps.md`, 번들 v3):
  - "한국 대중교통(버스·지하철) 길찾기 — 예외" 절 추가: 한국 내 버스·지하철·대중교통 길찾기는 `skills/maps/scripts/maps_client.py`(OSM/OSRM)를 **실행하지 않는다**. OSRM이 대중교통을 지원하지 않으므로 바로 `web_search`로 조회(1~2회 + 필요 시 `fetch_url` 1회). 운전·도보·자전거·장소 검색·좌표 변환에만 스크립트 사용.
  - "번들 스크립트 경로 — 데이터 폴더 상대경로만" 절 추가: 모든 예제 `MAPS=skills/maps/scripts/maps_client.py`, 외부·옛 Hermes 홈 폴더 경로는 참조·실행하지 않는다(파일 안에 `AppData\Local\hermes`·`~/.hermes`·`HERMES_HOME` 문자열 없음 — 테스트로 고정).
  - `bundle_version` 2 → **3** (`scripts/build_skills_bundle.py`, 매니페스트 재생성, checker 기대값 갱신). 기존 설치도 무수정 기본 스킬은 다음 시작 때 v3 로 교체된다.
- **테스트 +7 → 414 passed** (`tests/test_m4_4_speed.py`): 실행 단위 중복 차단(fs_read 상대/절대·fs_list·web_search 공백 정규화, 다른 도구 끼워도 유지, tool_calls 1회만), `tool_batch` 병렬 실행(웹 검색 핸들러 0.25초 지연에서 동시 활성 ≥2 확인·배치 내/이전 스텝 중복 스킵·같은 스텝 번호), 승인 필요/없는 도구 배치 거부, 웹 검색 상한 초과 배치 거부, 플래너 파싱·오류 6종, 시스템 프롬프트 지침·불변 규칙·`guidance` 끄기 동작, maps.md 문구·금지 경로·번들 v3. 기존 `test_guardrails.py` 의 무진행 반복 가드 테스트는 중복 차단에 걸리지 않는 `fetch_url` 스텁으로 갱신.
- **브라우저 UI 변화 없음**(서버·프롬프트·스킬 문구만 변경). 도구 실행 결과는 기존 step/turn_summary UI 에 그대로 반영.

## M4-5 완료 — 일반 사용자/개발자 모드 분리 + API 입력 `?` 도움말 팝업 (2026-12-16)

- **배경**: 처음 쓰는 사람이 118개 세부 설정(수치 상한·로컬 포트·MCP·외부 스킬·cron 식·진단/로그)을 한 화면에서 마주해 헷갈리는 문제 → 기본은 일반 모드, 개발자 토글 시 전부 노출. API 입력 단계에서 "API가 뭔가요?"와 업체별 키 발급·공식 URL·주의사항을 바로 볼 수 있는 공통 도움말 팝업 추가.
- **D1~D10 전부 A안 승인대로 구현**.
- **화면 모드 (`ui.mode`, 기본 `simple`)**:
  - `routes_settings.py`: 118개 세부 설정과 별개인 모드 스위치 `ui.mode` 추가(총 **119키**). `simple`/`developer` 만 허용, 없으면 `simple`, 전체 백업에 함께 저장·복원. 일반 모드 숨김은 UI 단순화이며 API·승인·차단 정책은 그대로(보안 경계 아님), 숨긴 값은 삭제·초기화하지 않음.
  - `app.js`: `Hermes.uiMode()` 추가. 설정 화면 맨 위에 `개발자 모드` 스위치(`role="switch"`, `aria-checked`) + 안내 문구. 토글 시 `PUT /api/settings {"ui.mode": ...}` → 즉시 일반/개발자 화면 전환, 새로고침·재시작·백업 복원 후에도 유지.
  - 설정 화면 분류(전수표는 `docs/plan-m4-5.md` §1.5, 자동 대조로 11+107=118 확인): **일반 11키** = `llm.provider`, `llm.primary_model`, `soul_preset`, `theme`, `display.bell_on_complete`, `display.bell_volume`, `approval_mode`, `allowed_folders`, `budget.monthly_cap_krw`, `security.redact_phone_numbers`, `command_allowlist`. **개발자 107키**는 나머지 전부.
  - 일반 모드 구성: 모드 스위치 → 사용량 요약(오늘/이번 달 + 월 한도) → AI 연결(`paintAi` 전체 + `? API 도움말`) → 말투·성격(신규 `#simple-soul-section`, 프리셋 4종 바로 적용 + `기억·성격` 화면 열기) → 동작(승인 모드·테마·허용 폴더·완료 알림음만; 만료 시간·저장 방식·화면 표시 세부·붙여넣기 접기·타이핑 지연·로컬 주소 읽기는 `data-mode="dev"`로 숨김) → 자주 쓰는 프롬프트 → 백업·복원 → 안전·정리(영구 허용 목록·전화번호 가리기만; 차단 목록·금지 규칙·접두어·기억 상한·자동 정리·웹 캐시는 숨김) → 지금 이 앱(데이터 폴더·버전). 사용량 상세 표·외부 API 키·MCP·모델·도구(M34)·이미지·파일/자율 목표(M37)·로컬 LLM/업데이트(M37b)·서버 주소/스키마 행은 숨김.
  - 개발자 모드 추가: 위 숨김 영역 전부 + **기본 UI가 없던 42개 키 자동 생성 폼**(`#dev-extra-section`, `DEV_SETTINGS` 메타: 한국어 라벨·타입·min/max/step·키 이름·설명). 대상 42키: `agent.*` 11, `auxiliary.*` 3, `compression.*` 3, `curator.*` 8, `logging.*` 3, `sessions.min_interval_hours`, `streaming.*` 3, `tool_loop_guardrails.*` 7, `tool_output.*` 3 + 내부 상태 `onboarding_done` 읽기 전용 1. 바꾼 항목만 PUT 저장하고 원본 JSON 보기 `<details>` 제공.
  - `cron.js`: 일반 모드에서는 예약 폼의 `직접 입력(고급)` cron 식·`세부 설정`·`예약 공통 설정`을 숨기고(쉬운 예약 선택기·미리보기만), 개발자 모드에서는 셋 다 펼친 상태로 노출. 모드 전환 후 예약 화면 재진입 시 반영.
- **API 입력 `?` 도움말 팝업**:
  - 신규 `src/hermes_kr/web/api_help.js`(정적 데이터 `API_HELP`, `window.BroccoliApiHelp`, `window.Hermes.openApiHelp(providerId)`), `index.html`에 `app.js` 뒤 로드. 온보딩 1단계 헤더(`#onb-api-help`)와 설정 > AI 연결(`#ai-help-btn`)에 `? API 도움말` 버튼 → 현재 선택한 공급자 탭 자동 열림(기본 OpenGateway 등).
  - 모달: `role="dialog" aria-modal="true"`, Esc·바깥 클릭·닫기 버튼, 포커스 트랩·복귀, 내용 스크롤. **네트워크 호출 없음**(공식 링크 클릭만 새 탭, `rel="noopener noreferrer"`), **API 키를 읽거나 입력받지 않음**, URL 텍스트 표시 + `복사` 버튼.
  - 내용: ① "API가 뭔가요?" — 앱은 무료, AI 회사에 쓴 만큼 내는 방식, API 키=개인 열쇠, Windows DPAPI 암호화·직접 결제·월 한도·로컬 모델은 키/요금 없음(2열 카드) ② 업체별 6개 탭: OpenAI, Anthropic, Google Gemini, OpenGateway, 직접 입력(OpenAI 호환), 내 PC(Ollama·LM Studio) — 발급·연결 절차, 공식 URL, 충전·한도 주의사항 ③ 공통 보안 주의 5가지.
  - 공식 URL은 2026-12-16 실제 접속 확인(`curl -L`): OpenAI `platform.openai.com/api-keys`·billing, Anthropic은 `platform.claude.com/keys/api-keys`·spending/billing 로 리다이렉트되어 최종 주소 사용, Gemini `aistudio.google.com/app/apikey`·`ai.google.dev/gemini-api/docs/api-key`, OpenGateway `https://opengateway.ai/`·`https://opengateway.ai/docs`(API 주소 `https://apis.opengateway.ai/v1`), Ollama `ollama.com/download`, LM Studio `lmstudio.ai`. 추정 URL이나 옛 외부 경로(`AppData\Local\hermes`·`~/.hermes`·`HERMES_HOME`)는 코드·문서에 넣지 않음.
- **테스트 +7 → 421 passed** (`tests/test_m4_5.py`): `ui.mode` 기본 simple·저장·검증(잘못된 값 6종 422)·다른 키 보존, 설정 키 119 파티션(일반 11+개발자 107)과 계획서 분류표 일치, 전체 백업 zip DB에 `ui.mode` 포함, `settings.js` 모드 토글·래퍼·42+1 개발자 키 메타·`?` 버튼 정적 검증, `cron.js` 일반 숨김/개발자 펼침, `api_help.js` 6개 공급자 데이터·발급 절차·주의·공식 URL https·금지 경로·네트워크 호출 없음, 온보딩/설정/스크립트 연결·`Hermes.uiMode`·CSS 클래스. 기존 `test_m3_4.py` 의 `모델·도구` 그룹 라벨 검사는 `data-mode="dev"` 래퍼에 맞게 갱신.
- **브라우저 실측**(스크래치 8795, 새 데이터): 온보딩 1단계 `?` → 업체 탭 6개·현재 OpenGateway 탭·Esc 닫기 후 온보딩 유지 / 설정 일반 모드에서 숨김 29개·개발자 섹션 미노출(ai·soul·behavior 일반 항목·quick·backup·safety 기본 항목만) / `?` 팝업 OpenGateway 탭 자동 / 개발자 토글 켜기 → 외부 키·MCP·M34·M37·M37b·개발자 고급 폼·사용량 표·동작/안전 세부 모두 노출, 고급 입력 42개·읽기 전용 1개, `agent.api_max_retries` 2→3 저장 확인, 새로고침 후 개발자 모드·값 3 유지 / 끄면 다시 숨김 / 예약 화면 일반: 고급·세부·공통 설정 숨김(쉬운 미리보기 "매일 오전 09:00에 실행돼요"), 개발자: 고급 cron·세부·공통 설정 `open` 상태.
- **스크린샷**: `docs/screenshots/m4-5-settings-simple.png`, `m4-5-settings-developer.png`, `m4-5-settings-developer-extra.png`, `m4-5-api-help-onboarding.png`, `m4-5-api-help-settings.png`, `m4-5-cron-simple.png`, `m4-5-cron-developer.png`.
- **참고**: 제목 글꼴(REATIC Wide Bold) 가독성 지적은 기존 결정 사항(배포 전 OFL 교체 예정)으로 이번 범위에서 바꾸지 않았다. `hermes`→`broccoli` 정리(파일명·DB·폴더·문구, 데이터 마이그레이션)는 다음 작업.

## M4-6 완료 — 설정 홈 카테고리 목록 + 항목별 팝업 편집 · 개발자 고급 값 정리 · 시작 마법사 모드 선택 (2026-12-16)

- **배경**: 설정의 세부 항목(사용량·AI 연결·동작 등)이 한 페이지에 길게 이어져 원하는 분류를 찾기 어렵고, 개발자 고급 값 폼이 한 판 그리드로 지저분하며, 시작 마법사에서 화면 모드를 안내·선택할 곳이 없었음.
- **① 설정 홈 = 세부 설정 목록 + 항목별 팝업 (`settings.js`)**:
  - 설정 화면을 열면 모드 카드 아래에 **`세부 설정 목록` 카드**(2열 그리드)만 보인다. 일반 모드 7개: 사용량 · AI 연결 · 말투·성격 · 동작 · 자주 쓰는 프롬프트 · 안전·정리 · 백업·복원. 개발자 모드 6개 추가(점선 카드): 외부 API 키 · MCP 서버 · 모델·도구 · 이미지·파일 · 자율 목표 · 로컬 LLM · 업데이트 · 개발자 고급 값. 총 13개 분류.
  - 카드를 누르면 `#settings-modal-root` 팝업(`role="dialog" aria-modal="true"`, 제목·한 줄 설명·닫기 ✕, Esc·바깥 클릭 닫기, 포커스 트랩·복귀)이 열리고 해당 설정 DOM 노드만 팝업 본문으로 옮겨 보여 준다. 팝업은 설정 root 내부에 있어 기존 `paint*`/`render*` 함수(`root.querySelector("#ai-section")` 등)와 저장 버튼·토스트가 그대로 동작한다. 닫으면 노드를 숨김 저장소(`#settings-sections-store`)로 되돌리고 카드로 포커스를 복원한다.
  - 모드 전환 시 카테고리 카드·개수 배지(`7개 분류`/`13개 분류`)·안내 문구가 즉시 바뀐다. 일반 모드에서 "동작" 팝업은 승인 모드·테마·허용 폴더·완료 알림음만, "안전·정리" 팝업은 영구 허용 목록·전화번호 가리기만 보인다(개발자 필드는 `data-mode="dev"`로 계속 숨김). 상세 화면마다 기존 저장 버튼(키 저장·주소 저장·모델 설정 저장·안전 설정 저장·이미지/목표 저장 등)으로 팝업 안에서 저장.
  - 설정 하단의 `지금 이 앱`(데이터 폴더·버전)은 홈에 유지, 사이드바 버전 표기도 `M4-6`으로 통일.
- **② 개발자 고급 값 정리 (`renderDevExtra`)**:
  - 42개 세부 키 + 내부 상태 1개를 **6개 접이식 그룹 카드**(`<details class="dev-group-card">`, 제목·한 줄 설명·개수 배지·화살표)로 묶음: 에이전트 · 실행 안전(11) / 작업별 보조 모델 JSON(3) / 대화 압축 · 스트리밍(6) / 도구 루프 가드 · 출력 상한(10) / 세션 · 큐레이터(9) / 로깅 · 진단 · 내부 상태(4). 처음에는 모두 접힌 깔끔한 목록.
  - 상단에 **검색창**(라벨·키·설명으로 필터, 일치 그룹 자동 펼침·개수 `N / M개` 표시, 결과 없음 안내)과 **변경 저장** 버튼(변경한 키만 PUT, 기존 검증 오류 토스트). 각 행은 왼쪽에 한국어 라벨·키(`mono`)·설명, 오른쪽에 숫자 입력/선택/켜짐·꺼짐 체크박스/JSON 입력을 정렬하고, 저장 후에도 펼친 그룹을 유지한다. 기존 `layout` 그리드(`dev-grid`) 제거.
- **③ 시작 마법사 모드 소개·선택 (`onboarding.js`)**:
  - 온보딩을 5단계 → **6단계**로 확장: 1 AI 선택·연결, 2 모델, 3 말투, **4 화면 모드**, 5 언어·데이터 폴더·테마, 6 저장 방식·고지. 상단 진행 점 6개.
  - 4단계에서 `일반 사용자 모드(추천)`와 `개발자 모드` 카드로 각각의 설명·포함 설정 범위를 보여 주고 클릭으로 선택(선택됨 표시·현재 선택 요약). 처음 열 때 기존 `ui.mode` 값(없으면 `simple`)을 기본 선택으로 읽는다.
  - 마지막 `시작하기`의 설정 PUT에 `ui.mode`를 함께 저장(`onboarding_done` 등과 동일). 마법사를 건너뛰면 기본 일반 모드.
- **테스트 +3 → 424 passed** (`tests/test_m4_6.py`): 카테고리 13개(일반 7·개발자 6)와 노드 선택자·팝업 열기/닫기·포커스/Esc/Tab·root 내부 모달·저장소 복귀 정적 검증, 개발자 고급 값 그룹 6개·검색·행 구조·CSS·기존 42+1키 유지, 온보딩 6단계·모드 카드·`ui.mode` 저장 정적 검증. `tests/test_web.py`의 온보딩 단계 기대값을 6단계로 갱신.
- **브라우저 실측**(스크래치 8796, 새 데이터): 온보딩 1→6단계 진행, 4단계에서 개발자 모드 선택(선택 상태·요약 확인) 후 완료 → 설정 홈이 `개발자 모드 · 13개 분류`로 열림 / AI 연결 카드 → 팝업에 `#ai-section`·API 도움말 버튼 이동 확인, Esc 닫기 후 저장소 복귀·본문 비움 / 개발자 고급 값 팝업 → 6개 그룹 접힘(11·3·6·10·9·4개), 첫 그룹 펼침·행 정렬 확인, `로그` 검색 시 `로깅 · 진단 · 내부 상태` 그룹만 자동 펼침(로그 수준·파일 크기·보관 개수 3행) / 일반 모드 토글 → 카드 7개·개발자 카드 숨김·개수 `7개 분류`, 동작 팝업에서 일반 4개 필드만 보이고 만료 시간·표시 세부·붙여넣기·지연은 숨김.
- **스크린샷**: `docs/screenshots/m4-6-onboarding-mode.png`, `m4-6-settings-home-simple.png`, `m4-6-settings-home-developer.png`, `m4-6-settings-modal-ai.png`, `m4-6-dev-extra.png`.
- **참고**: 제목 글꼴(REATIC Wide Bold) 가독성 지적은 기존 결정 사항(배포 전 OFL 교체 예정)으로 유지. `hermes`→`broccoli` 정리(파일명·DB·폴더·문구, 데이터 마이그레이션)는 다음 작업.

## M4-7 완료 — 설정 팝업 가림·정렬·폰트 보정 + 시작 마법사 1단계 모드 선택·일반 모드 API 안내 박스 (2026-12-16)

- **배경(사용자 지적)**: ① 개발자 고급 값 그룹의 `N개` 배지 위치가 들쭉날쭉, ② 큰 설정 팝업 상단이 툴바 블러/그림자에 가리고 제목이 잘림, ③ 세부 설정 안쪽 예제/placeholder 폰트 미적용, ④ 모드 선택이 시작 마법사 4단계에 있어 늦음, ⑤ 일반 사용자가 API 키 입력 단계에서 뭐가 뭔지 모름.
- **① 개수 배지 정렬 (`style.css`)**: `.dev-group-card summary`를 `grid-template-columns: minmax(0,1fr) 64px 16px` 그리드로 바꿔 개수 배지 칸을 **고정 폭 64px**로 분리(배지 `width:100%`, 가운데 정렬), 화살표도 고정 16px 칸. 브라우저 실측에서 6개 그룹 배지 모두 `left=1004px · width=64px`, 화살표 모두 `left=1078px`로 동일.
- **② 팝업 상단 가림·제목 잘림 수정**:
  - 원인 1: `.view > *`의 `view-in` 애니메이션(투명도)이 `.page`에 스태킹 컨텍스트를 만들어, `position:fixed`인 설정 팝업이 `.topbar`(z-index 5) 아래로 갇힘 → 팝업 열 때 `.page.has-settings-modal`을 붙여 `animation: none !important`로 스태킹 컨텍스트를 풀고 `.settings-modal-root` z-index를 55 → **70**으로 올림. 닫을 때 클래스 제거.
  - 원인 2: 세로 flex 모달에서 `.settings-modal-head`/`.api-help-head`가 `flex-shrink`로 줄어들어 제목이 세로로 잘림 → 헤더 `flex: 0 0 auto`, 본문(`.settings-modal-body`/`.api-help-scroll`) `flex: 1 1 auto; min-height: 0; overflow: auto`, 모달 최대 높이 `calc(100vh - 48px)`, 모달 루트 위/아래 여백 보정.
  - 브라우저 실측(1440×700): 모달 top 26px, 제목 top 42px, `titleClipped=false`, 모달 최상단 `elementFromPoint`가 모달 내부(툴바 블러가 위를 덮지 않음) 확인.
- **③ 예제/코드 폰트 적용 (`style.css`)**: 모달 안 일반 input/select/textarea는 `var(--font)` 상속, `.mono` 입력·**플레이스홀더**(`::placeholder`, `::-webkit-input-placeholder`)와 `.field-hint code`·`.dev-hint code`·`.meta-line code`·`.dev-key`·`.dev-raw pre`·`.api-help-url`은 `var(--mono)`. 브라우저 실측: `#set-block-domains` textarea 및 `::placeholder` 둘 다 `ui-monospace, "SF Mono", "Cascadia Mono", Consolas, monospace` 적용 확인.
- **④ 시작 마법사 1단계로 모드 선택 이동 (`onboarding.js`)**: 단계 순서를 **1 화면 모드 → 2 AI 선택·연결 → 3 모델 → 4 말투 → 5 언어·데이터 폴더·테마 → 6 저장 방식·고지**로 재배치(함수 `stepMode`·`stepAI`·`stepModel`·`stepSoul`·`stepLang`·`stepSave`, `steps` 매핑 1→stepMode, 2→stepAI …). `next()`도 1단계는 검증 없이 2단계로, AI 저장은 2→3, 모델 저장은 3→4, 이후 4→5→6→시작하기. 선택한 `ui.mode`는 6단계 시작하기에서 함께 PUT.
- **⑤ 일반 모드 API 안내 박스 (`onboarding.js`)**: AI 단계(2단계)에서 `ob.uiMode !== "developer"`(일반 사용자 모드)일 때만 상단에 **"API 키가 뭔지 모르겠어요"** 안내 박스(`#onb-api-guide-box`)를 표시 — "API가 뭐고, 어디서 키를 발급받고, 요금은 어떻게 내는지 1분 만에 쉽게 알려 드릴게요." + **[친절한 설명 보기]** 버튼. 버튼을 누르면 기존 `api_help.js` 친절한 도움말 모달("API가 뭔가요?"·6개 업체별 발급·공식 URL·주의사항)이 온보딩 팝업 위에 열리고 닫으면 온보딩으로 복귀. 개발자 모드 선택 시에는 이 박스를 숨기고 기존 `? API 도움말` 버튼만 유지.
- **테스트**: `tests/test_m4_6.py`에 `test_m47_count_alignment_popup_stack_fonts_and_guide_box` 추가 및 온보딩 테스트를 새 단계 순서·안내 박스에 맞게 갱신 → **425 passed**.
- **브라우저 실측**(스크래치 8797, 새 데이터): 1단계 모드 카드(일반 추천/개발자)·"1단계 …" 제목 확인 → 다음 시 2단계 AI 화면 + "API 키가 뭔지 모르겠어요" 박스 + `친절한 설명 보기` 클릭 시 API 도움말 모달(온보딩 유지) / 1단계로 돌아가 개발자 선택 시 2단계에 안내 박스 미표시 / 1440×700에서 개발자 고급 값·안전·정리 팝업 제목 온전, 배지 정렬·placeholder 모노 폰트 확인.
- **스크린샷**: `docs/screenshots/m4-7-onboarding-step1-mode.png`, `m4-7-onboarding-step2-ai-guide.png`, `m4-7-onboarding-api-guide-popup.png`, `m4-7-dev-extra-fixed.png`, `m4-7-safety-modal.png`.

## M4-9 완료 — M4-8 되돌림 + 온보딩 AI 단계 정리·토글 즉시 반영·토큰 고정 (2026-12-16)

- **M4-8 되돌림**: `git revert 767eb90` — 정적 no-store 미들웨어와 `?v=` 캐시 쿼리 제거(사용자 요청). 정적 자산은 원래대로 평문 URL.
- **데이터가 사라진 것처럼 보인 원인**: 실제 데이터 손실 아님. 서버 재시작 때마다 실행 토큰이 새로 바뀌어 **옛 탭의 sessionStorage 토큰이 401**을 받았고, 그 결과 대화 목록·공급자 키 상태·설정이 빈 화면으로 표시됐다. DB 확인 결과 기존 대화 10개·메시지 69개·OpenGateway 키(••••7964) 모두 보존 확인.
  - `app.py` `build_settings`: 환경변수 `HERMES_KR_TOKEN` 이 있으면 그 토큰을 재사용하도록 개발·검증용 고정 토큰 지원(없으면 기존처럼 실행마다 새 토큰). 이번 세션 재시작부터 같은 토큰을 유지해 기존 탭·링크가 계속 동작한다.
  - `onboarding.js` `open()`: 설정 스냅샷이 비어 있으면(재시작 직후·옛 탭) `Hermes.loadSettings()`로 한 번 더 불러와 공급자·키 상태·모드를 채운 뒤 다시 그린다(`initFromSnapshot`).
- **온보딩 2단계(AI) 정리**:
  - 순서를 **DPAPI 보안 안내 → 일반 사용자용 "API 키가 뭔지 모르겠어요" 박스 → 공급자 선택 카드 6개 → 키/서버 주소/연결 테스트**로 변경(빨간 박스/노란 박스 위치 교체).
  - 중복이던 **`? API 도움말` 버튼 제거** — 일반 모드에서는 안내 박스의 **[친절한 설명 보기] 하나만** 남기고 같은 도움말 모달을 연다. 개발자 모드에서는 안내 박스를 표시하지 않는다.
  - 공급자 카드·API 키 입력·모델 선택(3단계)은 그대로 유지되며, 스냅샷 누락 시에도 재조회로 복구된다.
- **시작 마법사 모드 카드 클릭 색상 버그 수정**: 함수 개명 뒤 클릭 핸들러가 옛 이름(`step4()`/`step3()`/`step2()`)을 호출해 ReferenceError가 나고 재렌더가 안 되던 문제를 `stepMode()`/`stepSoul()`/`stepModel()`로 교체. 이제 모드 카드(일반↔개발자)와 말투 프리셋·모델 선택 클릭이 즉시 파란 테두리/배경으로 반영된다(브라우저 실측 확인).
- **개발자 모드 토글 즉시 색상 반영**: `.dev-switch`에 `is-on` 클래스를 change 이벤트·`applyUiMode`에서 즉시 토글하고 CSS를 `.dev-switch.is-on .dev-switch-track`로 매칭, 트랙 `transition: none`으로 변경 — 클릭 즉시 파란색/회색이 바뀐다(기존 `:checked` 스타일 지연 제거). 브라우저 실측: 클릭 직후 `rgb(0,113,236) → rgba(120,120,128,0.2)` 확인.
- **검증**: 온보딩 순서·중복 버튼 제거·토글 클래스 정적 테스트 갱신 → **425 passed**. 브라우저 실측(1440×1000): 세션 10개 표시, 설정 토글 클릭 즉시 색 변화, 온보딩 1단계 모드 선택 → 2단계에서 noticeTop 274 < guideTop 310 < gridTop 409 < boxTop 545, 공급자 6개(Anthropic·OpenAI·Google Gemini·OpenGateway·직접 입력·내 PC), API 키 입력·연결 테스트 표시, `친절한 설명 보기` 클릭 시 API 도움말 모달(온보딩 유지) 확인.
- **스크린샷**: `docs/screenshots/m4-9-onboarding-step2-fixed.png`.

## M4-10 완료 — 브로콜리 캐릭터 이미지 전부 제거 · 텍스트 정렬 (2026-12-16)

- **요청**: 브로콜리 캐릭터를 빼고 이미지를 전부 제거한 뒤 텍스트만 남겨 정렬을 정리.
- **제거한 이미지**: `web/assets/coli.png`·`coli-64.png` 파일 삭제(assets 폴더 제거). 사용처 전부 제거:
  - `index.html`: 파비콘 링크·사이드바 `.brand-slot`/`<img class="brand-char">` 제거 → `브로, 콜리` 텍스트만.
  - `chat.js`: 빈 채팅 `.chat-mark`(112px 캐릭터) 제거, assistant/streaming 메시지의 `<img class="msg-avatar">` 제거.
  - `onboarding.js`: 모달 헤더의 캐릭터 이미지 제거.
  - `app.js` 주석 갱신.
- **텍스트 정렬·여백 보정 (`style.css`)**:
  - 사이드바 `.brand`는 아이콘 없이 텍스트만 왼쪽 정렬(44px 높이 유지, `padding: 0 var(--sp-2)`, `.brand-name` 1.35rem·`text-align:left`). 빈 슬롯·캐릭터 그림자 규칙 제거.
  - 빈 채팅 `.chat-empty`는 제목·안내·예시 카드만 가운데 정렬, 이미지가 빠진 만큼 위 여백을 `clamp(28px, 8vh, 84px)`로 조정.
  - assistant 메시지는 아바타 들여쓰기 없이 말풍선 왼쪽 정렬, user 말풍선은 오른쪽 정렬 유지. `.msg-avatar` 규칙 제거, assistant 래퍼 `min-width:0; max-width:100%`.
  - 온보딩 `.modal-head`는 텍스트 제목만 남기고 `min-height:32px`, 본문과 같은 왼쪽 기준선(`titleLeft==bodyLeft`) 확인.
  - UI 아이콘(Phosphor SVG)은 기능 아이콘이라 유지.
- **앱 아이콘**: `scripts/make_icon.py`가 삭제된 `coli.png`를 참조하지 않도록 **Pillow로 그리는 단순 'B' 문자 아이콘**으로 교체(`ImageDraw` 라운드 사각형 + B, 7크기 ICO) → `assets/broccoli.ico` 재생성(22,338바이트). `scripts/build.ps1` 안내 문구, `tests/test_packaging.py` 갱신.
- **테스트**: `tests/test_web.py`의 캐릭터 검증을 `test_character_images_removed_and_text_only`로 교체 — index/chat/onboarding에 `<img>`·`/assets/coli` 없음, `/assets/coli.png`·`coli-64.png` 404, `.brand-char`/`.brand-slot`/`.chat-mark`/`.msg-avatar` CSS 없음, 브랜드 텍스트·`콜리에게 물어보세요` 문구 유지 확인. `STATIC_FILES`에서 캐릭터 PNG 제거 → **425 passed**.
- **브라우저 실측**(1440×920, 기존 데이터): 화면 내 `<img>` 0개, 사이드바 `브로, 콜리` left 20px·높이 44px 행, assistant 말풍선 컨테이너 왼쪽 정렬·user 말풍선 오른쪽 정렬, 온보딩 제목·본문 좌측 기준선 일치(360px), 이미지 없이 레이아웃 이상 없음.
- **캐시 갱신**: 정적 자산 URL에 `?v=20261216-m410` 버전 쿼리 부여(과거 탭이 옛 `chat.js`를 캐시에서 읽어 캐릭터가 남아 보이던 문제 방지). 서버 미들웨어 no-store/토큰 변경은 하지 않음.
- **스크린샷**: `docs/screenshots/m4-10-chat-empty-sidebar.png`, `m4-10-chat-messages.png`, `m4-10-onboarding-text.png`, `m4-10-chat-empty-text-only.png`.

## M4-11 완료 — 사이드바 상대 시간·hover 아이콘 교체·자동 갱신 + 커서/선택 정리 (2026-12-16)

- **사이드바 대화 목록 상대 시간**
  - 각 `.session-item` 오른쪽 끝에 `.s-time`을 작고 연하게(`--text-caption2`, `--label-2`, tabular-nums) 표시.
  - 기준은 마지막 대화 시각 `updated_at || created_at`: 1분 미만 `방금`, 60분 미만 `N분`, 24시간 미만 `N시간`, 7일 미만 `N일`, 7일 이상은 `M/D`(예: `12/9`).
  - `fmtRelativeTime(iso, nowMs)` 공용 헬퍼로 계산, `window.Hermes.fmtRelativeTime` 노출.
- **hover 시 아이콘과 겹치지 않게**
  - 제목(`s-title`, flex 1) 오른쪽에 고정 폭 56px `.s-meta` 슬롯을 두고 그 안에서 `.s-time`(평소)과 `.s-actions`(연필·휴지통, 절대 배치)를 **같은 자리에서 opacity 교체**.
  - `.session-item:hover` 또는 `:focus-within`일 때 시간 opacity 0 + pointer-events 없음, 아이콘 opacity 1 + 클릭 가능. 선택된 항목(`.active`)도 평소엔 시간이 보이고 hover 때만 아이콘 표시(기존 `.active .icon-btn` 항상 표시 규칙 제거). 슬롯 폭이 고정이라 hover 시 제목 폭이 흔들리지 않음.
- **주기 자동 갱신**
  - `refreshSessionTimes()`가 `#session-list [data-s-time]`의 글자만 다시 계산(목록 전체 재렌더 없음).
  - `setInterval(refreshSessionTimes, 30000)` 30초마다 + `visibilitychange`로 탭 복귀 시 즉시 갱신, `renderSessions()` 직후에도 1회 실행.
- **깜박이는 텍스트 커서 제거**
  - `body { caret-color: transparent; }`로 비입력 요소 클릭 시 캐럿 막대가 뜨지 않게 함.
  - `input, textarea, select, [contenteditable]:not([contenteditable="false"])`는 `caret-color: auto; user-select: text;`로 입력 커서 그대로 유지.
  - `.bubble, .bubble *, .preview, .preview *, pre, code, .dev-raw pre, .search-item-snippet`은 `user-select: text`로 채팅 답변·코드 블록 드래그 복사 유지.
- **UI 컨트롤 선택 방지**
  - `.sidebar`, `.topbar`, `.page-head`, `.modal-head`, `.btn`, `button`, `.icon-btn`, `.nav-item`, `.tab`, `.seg`, `.session-item`, `.group-label`, `.usage-widget`, `.model-picker`, `.goal-chip`, `.settings-cat-card`, `.dev-switch`, `.provider-card`, `.onb-mode-card`, `.preset-btn`, `.quick-item`, `.examples li`, `.api-help-tabs`, `.badge`, `.side-label`, `.page-title`, `.topbar-title`에 `user-select: none; -webkit-user-select: none;`.
- **캐시**: 정적 자산 버전 쿼리 `?v=20261216-m411`로 갱신, 버전 표기 `v0.1.0 · M4-11`.
- **테스트**: `tests/test_m4_11.py` 신규 3개(상대 시간 포맷·30초 갱신, hover 슬롯 교체 CSS·마크업, caret/user-select 규칙) → **428 passed**.
- **브라우저 실측**(1440×920, `?v=20261216-m411`): `fmtRelativeTime` → 방금/5분/10분/30분/2시간/1일/6일/`12/9`(7일) 확인. 목록 실제 표시 `1시간`·`4시간`·`5시간` 등 작고 연한 우측 정렬. hover 시 `timeOpacity:0`, `actionsOpacity:1`, 제목 오른쪽 172px ↔ 아이콘 시작 180px(간격 8px), 아이콘 끝 232px ≤ 행 끝 236px로 겹침 없음. `.bubble` `caret-color: rgba(0,0,0,0)`·`user-select:text`, `button`/`.sidebar` `user-select:none`, `input` `caret-color: rgb(16,16,16)`·`user-select:text` 확인. 스크린샷 `docs/screenshots/m4-11-sidebar-time-hover.png`.

## M4-12 완료 — broccoli 이름 일원화 + 기존 데이터 안전 자동 마이그레이션 (2026-12-16)

- **범위(사용자 승인)**: 사용자 노출·저장 경로뿐 아니라 내부 이름까지 전부 정리. 옛 이름은 자동 마이그레이션/호환 코드에만 최소한으로 남긴다.
- **패키지·실행**: `src/hermes_kr` → `src/broccoli` (`git mv`), 모든 import `broccoli.*`, `pyproject.toml` project name `broccoli`·packages `src/broccoli`, `python -m broccoli`, 패키징 스펙 데이터 경로·스크립트·README 명령 갱신.
- **DB**: `Settings.db_path` → `data/broccoli.db`(상수 `DB_FILENAME`). `db.migrate.migrate_legacy_db()`:
  - `init_db()`와 `create_app()`이 첫 연결 전에 실행. 새 DB가 없고 옛 `data/hermes.db`가 있으면 SQLite backup API로 WAL까지 포함한 일관 사본을 만들어 `PRAGMA quick_check` 통과 후 `broccoli.db`로 교체.
  - 옛 파일은 `legacy-db-backup-<시각>.db`(+`-wal`/`-shm`)로 이름만 바꿔 보관해 데이터 보존. 새 DB가 이미 있으면 옛 파일을 건드리지 않음(덮어쓰기 금지). 마이그레이션은 멱등.
  - `backup.build_backup_bytes()`는 `data/broccoli.db` 멤버로 저장. `validate_backup()`·`restore_backup()`은 옛 백업의 `data/hermes.db` 멤버도 그대로 받아 복원. `copy_data_to()`·`data_dir_info()`·`has_existing_db()`·보호 파일(`policy`)도 옛/새 DB 이름 모두 인식.
  - 옛 스키마 업그레이드 백업 파일 이름(`data/hermes.db.bak-*`)도 시동 시 `data/broccoli.db.bak-*` 로 자동 변경(내용·시각 보존). `legacy-db-backup-*.db` 는 옛 원본 보관용 중립 이름.
  - 번들에서 빠진 옛 기본 스킬(설치 당시 해시와 현재 파일이 같은 무수정 사본)은 `seed_bundled()`가 `skills/` 와 상태 파일에서 자동 정리.
- **환경변수**: `BROCCOLI_DATA_DIR`·`BROCCOLI_BASE_DIR`·`BROCCOLI_PORT`·`BROCCOLI_NO_BROWSER`·`BROCCOLI_WINDOW_DEBUG`·`BROCCOLI_TOKEN`로 일원화. `config.env_get()`이 새 변수가 비었을 때만 옛 `HERMES_KR_*`를 호환으로 읽는다(마이그레이션 코드 한 곳).
- **UI·JS**: 전역 `window.Hermes*` → `window.Broccoli*` (`BroccoliViews`, `BroccoliChat`, `BroccoliOnboarding`, `BroccoliBell`), `onboarding.js` 환경변수 안내 `BROCCOLI_DATA_DIR`, 세션 토큰 저장 키 `broccoli_token`, 버전 표기 `v0.1.0 · M4-14`.
- **프로젝트 지침 파일**: `.hermes.md` → `.broccoli.md`(`core/instructions.py`, 설정 안내, 테스트).
- **번들 기본 스킬**: 옛 `hermes-agent` 스킬 제외 → **38개**, 매니페스트 **v4**(동봉 82파일 306,679바이트). 번들 안의 `~/.hermes`·`HERMES_HOME`·`$HOME/.hermes`·`hermes` CLI/스킬 설치 안내·`HERMES_*` 환경변수를 브로콜리 데이터 폴더(`데이터 폴더`/`$BROCCOLI_DATA_DIR`/`BROCCOLI_*`) 기준으로 치환. `skills.js` 문구는 `브로콜리 기본 번들`.
- **출처 고지**: 루트 `THIRD_PARTY_NOTICES.md` 신규 — 기본 스킬 원본(Hermes Agent, MIT)·글꼴·화면 라이브러리·패키지 출처를 이 문서에만 남김. `scripts/import_hermes_skills.py` 삭제, `build_skills_bundle.py`는 매니페스트 전용(v4), `check_skills_bundle.py` 38개/v4 검증(`RESULT OK errors=0 warnings=0`).
- **역사 기록 예외(사용자 승인)**: 지난 `docs/PROGRESS.md` 기록과 고정 버전 `docs/00-master-spec-v*.md`, 업스트림 감사 문서(`docs/hermes-agent-*.md`, `docs/HANDOFF-hermes-audit.md`)는 역사 기록으로 보존.
- **테스트**: `tests/test_m4_12_rename.py` 신규 — DB 이름·환경변수 우선순위(새 이름 > 옛 이름)·옛 DB 자동 마이그레이션(데이터·WAL·백업 보존·멱등)·`create_app` 첫 요청 전 마이그레이션·새 DB와 옛 DB 공존 시 새 DB 우선·옛 `data/hermes.db` 멤버 백업 복원·`has_existing_db`·코드/번들/README 가드.
- **실데이터 검증**: `%LOCALAPPDATA%\Broccoli\data\hermes.db` 사본을 임시 폴더에서 `init_db` 로 마이그레이션 → `broccoli.db` 생성·`legacy-db-backup-*.db` 보관·settings 2건 보존 확인. 실행 중이던 8794 서버를 새 패키지(`python -m broccoli`)로 재시작(같은 `BROCCOLI_TOKEN`·데이터 폴더) → `/api/sessions` 11개 유지, 옛 업그레이드 백업이 `broccoli.db.bak-*` 로 변경, `/api/skills` 기본 38개(`hermes-agent` 제거)·전체 43개, 브라우저에서 `v0.1.0 · M4-14`·`기본 스킬 38개 · 브로콜리 기본 번들`·본문에 옛 이름 없음 확인. 스크린샷 `docs/screenshots/m4-14-skills-bundle.png`.
- **실행 확인**: `fs_disk_usage`·`fs_large_files` 는 `tools/test_m4_13`에서 실제 파일(3MB·2MB·1MB·`.git` 10MB)로, 기억 엄선·병합은 `test_m4_14`에서 실제 SQLite로 검증.

## M4-13 완료 — 디스크 용량·대용량 파일 내장 읽기 도구 (2026-12-16)

- **새 도구 2종**(`tools/fs.py`, 둘 다 `side_effect="read"` → 승인 카드 없음, `policy.READ_TOOLS` 자동 허용):
  - `fs_disk_usage`: `path` 생략 시 허용 폴더의 첫 드라이브, 드라이브 루트(`C:\`) 직접 조회 허용. `shutil.disk_usage`로 `total_bytes/used_bytes/free_bytes/total_gb/used_gb/free_gb/free_percent/*_human/drive` 반환. 허용 폴더 밖 일반 경로는 `policy` 오류.
  - `fs_large_files`: 허용 폴더 아래 재귀 스캔(`os.scandir`, 심볼릭 링크 미추적, `.git`·`node_modules`·`__pycache__`·`.venv` 등 제외, 최대 50,000파일 상한). `min_size_mb`(기본 10MB)·`limit`(기본 15, 최대 50)로 큰 파일을 크기 내림차순 반환 — `path/name/size/size_mb/size_human/modified_at`, `matched_count/count/truncated/scan_capped/errors`.
- **프롬프트 유도**(`core/prompts.py`): `HARD_RULES`·`EXECUTION_GUIDANCE`·`PARALLEL_GUIDANCE`에 디스크 남은 용량은 `fs_disk_usage`, 큰 파일은 `fs_large_files`를 쓰고 PowerShell/`Get-ChildItem`·`dir` 같은 `shell_exec`로 묻지 않는다고 명시(승인 카드·영구 허용 목록 누적 방지).
- **실행기**: `runner.DEDUPE_TOOLS`에 두 도구 추가 — 같은 실행에서 같은 조회 반복 시 중복 차단, `tool_batch` 병렬 읽기 가능. `chat.js` `TOOL_LABELS`에 `디스크 용량`·`큰 파일 찾기` 추가.
- **테스트**: `tests/test_m4_13_fs_tools.py` 신규 — 실제 디스크 숫자(합계=사용+남음, 사람 단위, 드라이브 루트), 재귀 탐색·정렬·제외 폴더·truncated·기본값·경계 거부, 정책 자동 허용·프롬프트 지침. `tests/test_tools.py` 도구 12종 목록 갱신.

## M4-14 완료 — reflection 기억 엄선·병합 (2026-12-16)

- **엄격한 기준**(`core/reflection.py` `MEMORY_PROMPT`): 다음 대화에서도 쓸 장기 사실·선호·규칙·연락처·실제 진행 프로젝트만 저장. `~를 물어봄/요청함/확인함/검색함` 같은 대화 이력, 길찾기·사행시·날씨·시간·환율·주가·뉴스·단순 계산·번역·요약·설치/존재 확인·개수 세기·인사·잡담·일회성 값은 저장 금지. 저장할 장기 정보가 없으면 `items: []`, `memory_md_patch: ""`.
- **하드 필터**(모델이 지시를 어겨도 차단): `is_one_off_memory()`가 대화 이력 동사·일회성 주제+요청/질문/확인 단서·'오늘/이번 대화/방금' 문장·`~요청/질문/조회/검색/인사` 명사형을 거른다. `_filter_memory_patch()`는 `MEMORY.md` 추가분의 일회성 줄을 제거하고 내용이 없으면 빈 문자열로 만든다.
- **유사 기억 병합·갱신**(`core/memory.py`): `add_item(..., update_id=...)`가 기존 항목을 고치고, 없으면 `_similarity()`(정규화 문자열 SequenceMatcher + 포함 관계 1.0 + 공통 접두 10자 이상 0.85)가 `SIMILAR_MERGE_RATIO=0.78` 이상인 가장 비슷한 기존 항목에 병합 — 더 길고 구체적인 문장을 남기고 `pinned`는 유지. 새 항목은 정말 다른 장기 정보일 때만 생성.
- **프롬프트 재료**: `_extract_memory`가 `[기존 기억 항목]`(id·kind·pinned·text)을 함께 주고 모델은 같은 내용이면 새 항목 대신 `update_id`에 기존 id를 적어 갱신한다. `'물어보고 저장'`(ask) 모드 후보·`memory.apply_candidates()`도 `update_id`를 전달한다.
- **테스트**: `tests/test_m4_14_reflection_strict.py` 신규 6개 — 프롬프트 계약, 일회성/장기 문장 필터, 일회성만 있을 때 빈 결과·MEMORY.md 무변경·이벤트 없음, 장기 항목 유지+섞인 patch 필터, `update_id` 갱신·유사 문장 병합·다른 정보 새 항목, ask 모드 후보와 적용 갱신.

## M5-1 완료 — 차별화 1단계: 윈도우 폴더 정리 비서 (2026-12-17, 계획서 `docs/plan-m5-1.md`, 승인 D1~D12 모두 A)

- **① 안전한 폴더·이동 내장 도구 4종(13 → 17종)** — 모두 `shell_exec`(PowerShell/cmd) 없이 허용 폴더 안에서만 동작한다. 모든 경로는 기존 `fs.resolve_path` 검증(밖이면 `policy` 오류).
  - `fs_mkdir(path)` — 폴더 생성(이미 폴더면 `created:false` 멱등 성공, 같은 이름 파일이면 오류).
  - `fs_move(from, to, on_conflict=rename)` — 파일·폴더 1개 이동. `to` 가 이미 있는 폴더면 그 안으로 원래 이름 유지. 허용 폴더 루트 자체·자기 하위·출발지=도착지 거부.
  - `fs_batch_move(moves=[{from,to}…≤300], on_conflict=rename)` — 한 번의 호출로 여러 파일 이동 → **승인 카드 1장**. 전체 사전 검증(하나라도 틀리면 아무것도 옮기지 않음), 항목 하나가 `OSError` 나면 그 항목만 `failed` 기록하고 나머지 계속. 목적지 폴더 자동 생성, 실행 직전 목적지 재확인.
  - `fs_plan_organize(folder, group_by=type|date|type_date, include_subfolders, include_other, categories)` — 읽기 전용 결정적 스캔·계획. 기본 카테고리 7종(문서·이미지·영상·음악·압축·설치파일·코드, 기타는 `include_other`), 숨김·시스템·임시(`.tmp`/`.part`/`.crdownload`/`~$*`)·0바이트·심볼릭 링크·분류 폴더 자신은 건너뜀, 최대 5,000파일·moves 300개 상한(`truncated` 표시), `runner.DEDUPE_TOOLS`에 추가(같은 실행 같은 계획 재사용). 결과 `moves` 를 그대로 `fs_batch_move` 에 넘기는 라운드트립.
- **② 승인 카드 1장 + 충돌 안전장치**
  - `ToolSpec.preview`(`_preview_fs_batch_move`)가 "파일 N개 정리(이동) — K개 폴더로 · 폴더별 개수/용량/대표 파일 ≤5개 · 이름 충돌 N건 → 번호 붙이기 · 건너뜀 · **삭제하는 파일은 없어요**" 요약을 카드에 표시한다(미리보기와 실행이 같은 `_plan_moves` 헬퍼).
  - **덮어쓰기 금지**: `on_conflict` = `rename`(기본 `이름 (1).ext` 첫 빈 번호, 같은 배치 안 중복 목적지·대소문자 무시 포함) / `skip` / `fail`(충돌 1건이라도 있으면 전체 미실행). `overwrite` 옵션 없음.
  - 이동 도구에는 '이번 대화 동안 허용'·'앞으로 항상 허용' 옵션 없음(항상 카드 1장). runner 구조 변경 없음 — 파일 20개 정리에도 승인 이벤트·approvals 행이 정확히 1개임을 통합 테스트로 확인.
- **③ 실행 취소(되돌리기) — 스키마 v10 → v11**
  - 새 테이블 `move_batches`·`move_ops`(경로 기록만, 파일 복사 없음 → 용량 0) + `repo` 헬퍼(`create_move_batch`·`add_move_op`·`update_move_op`·`list_move_ops`·`list_move_batches_for_run`·`move_restorable_count`·`mark_move_batch_undone`). 이동 직전 `pending` → 성공 후 `moved`, 건너뜀 `skipped`, 실패 `failed`(+error). v10→v11 업그레이드는 백업 후 새 테이블만 생성.
  - `checkpoints.undo_moves(settings, conn, run_id)` — 역순(seq DESC)으로 `dst → src`. 원래 자리에 같은 이름이 새로 생겼으면 덮어쓰지 않고 실패 목록, 옮긴 파일이 사라졌으면 실패, `pending` 은 디스크를 보고 판별(이동 전 중단이면 건너뜀), 남은 항목이 없으면 `undone_at` 기록(멱등).
  - API: `GET /api/runs/{id}` 에 `move_restorable` 추가 · `POST /api/runs/{id}/undo-moves`(종료된 실행만 — 진행 중 409, 없는 실행 404, 성공 시 `notice` 이벤트 "정리한 파일을 되돌렸어요: 원위치 N개").
  - UI: `chat.js` `showUndoMovesNote` — 턴 아래 `정리한 파일 N개를 원래대로 되돌릴 수 있어요 [정리 되돌리기]` 노트(기존 rollback 노트와 같은 패턴, `finishRun`·대화 다시 열기 양쪽, `undoShown` 중복 방지), `TOOL_LABELS` 4종 추가. 기존 `rollback`(파일 내용 복원)과 별개 버튼·별개 API.
- **④ 정책·안전** — `policy`: `fs_mkdir`·`fs_move`·`fs_batch_move` = `WRITE_TOOLS`(승인 모드 카드 1장 / 자율 모드 자동 허용 / 읽기 전용 거부), `fs_plan_organize` = `READ_TOOLS`. 보호 파일 검사를 `PATH_WRITE_TOOLS`·`protected_candidate_paths`(fs_move 의 from·to, 배치의 모든 항목 from·to)로 확장 — 보호 경로가 하나라도 걸리면 DENY. **삭제 없음**: 새 도구·계획 어디에도 삭제 옵션이 없고 `prompts.HARD_RULES` 에 "폴더 정리는 shell_exec 대신 fs_plan_organize로 계획하고 fs_batch_move로 승인 한 번에, 정리 중 삭제 금지" 추가. 새 설정 키 0개(119키 유지).
- **⑤ 기본 스킬 `folder-organizer`(폴더 정리 비서)** — 번들 **39개·매니페스트 v5**(동봉 82파일 306,948B 그대로). 절차: 대상 폴더 확인(허용 폴더 밖이면 안내 후 중단) → `fs_plan_organize` → **계획 표 보고**(폴더별 개수·대표 파일·충돌·건너뜀·"삭제하는 파일은 없어요") → 사용자 확인 → `fs_batch_move` 1회 → 결과 보고·[정리 되돌리기] 안내. `scripts/build_skills_bundle.py` v5·`check_skills_bundle.py` `EXPECTED_COUNT=39`, `RESULT OK errors=0 warnings=0`, 한글 비율 0.823. 기존 데이터에도 다음 시작 때 시드(무수정 기본만 교체, 사용자 편집 보존, 되돌리기 지원).
- **⑥ 스펙·문서** — `docs/00-master-spec-v1.5.md`(v1.4 복사 + §20 M5-1), `docs/plan-m5-1.md` 승인 상태, `설정 › 지금 이 앱` 스키마 v11, 이 절·재현 방법·README 최신화.
- **브라우저 실측**(가짜 OpenAI 호환 서버 18911 + 스크래치 데이터 폴더·허용 폴더 Downloads 20개 파일, 1440×900): 새 대화에서 "다운로드 폴더 정리해 줘" → `[1] 정리 계획` 칩 → **승인 카드 1장**(`파일 20개 정리(이동)`, 폴더별 `문서/ 8개 (10.8 KB) · 영상/ 3개 · 이미지/ 9개`, 대표 파일 5개+`… 외 N개`, `이름 충돌 1건 → 번호를 붙여 저장합니다: 보고서.pdf → 보고서 (1).pdf`, `삭제하는 파일은 없어요.`) → [실행] → 문서 9개(기존 `보고서.pdf` 보존 + `보고서 (1).pdf`)·이미지 9개·영상 3개로 이동, 턴 아래 노트 `정리한 파일 20개를 원래대로 되돌릴 수 있어요 [정리 되돌리기]` → 클릭 → `정리한 파일을 되돌렸어요 (원위치 20개)`·버튼 `되돌림`, 다운로드 루트 파일 20개 복원(기존 `문서/보고서.pdf`만 잔존, 빈 분류 폴더는 남음). 화면 버전 `v0.1.0 · M5-1`·자산 `?v=20261217-m51`. 스크린샷 `docs/screenshots/m5-1-approval-card.png`·`m5-1-chat-done.png`·`m5-1-undone.png`.
- **테스트**: `tests/test_m5_1_organize.py` 27개(도구 4종 단위 · 충돌 rename/skip/fail · 부분 실패 · 정책 등급/보호 경로 · 승인 카드 1장 runner 통합 · 되돌리기 단위/API/멱등/409/404 · 스킬 번들/시더/체커 · 정적 UI) + 기존 가드 갱신(`test_tools` 17종, `test_db` v11 마이그레이션 1개 추가, `스키마 v11` 리터럴, 번들 39/v5) → **491 passed**.

## M5-2 완료 — 차별화 2단계: 내 PC 브라우저 연동 (2026-12-17, 계획서 `docs/plan-m5-2.md`, 승인 D1~D16 모두 A)

- **① 브로콜리 전용 프로필 + PC 내장 브라우저(새 의존성 0)** — 무거운 브라우저를 새로 넣지 않고 PC에 이미 설치된 **Microsoft Edge**(없으면 Chrome)를 브로콜리 전용 프로필 폴더로 띄운다.
  - 탐지 `core/browser.py` `detect_browser()`: `BROCCOLI_BROWSER_PATH`(테스트용 `.py` 경로 허용) → Edge 표준 경로 → Chrome 표준 경로. 프로필 `<데이터 폴더>/browser/profile`(기본 `%LOCALAPPDATA%\Broccoli\browser\profile`) — 평소 개인 브라우저·로그인과 분리되고 한 번 로그인하면 세션이 유지된다.
  - CDP `core/cdp.py`: 표준 라이브러리만 쓰는 최소 WebSocket 클라이언트(`CDPClient`·RFC 6455 프레임 encode/decode·이벤트 큐). `--remote-debugging-port=0` + `<프로필>/DevToolsActivePort` 로 `127.0.0.1` 임시 포트만 사용. 기본 플래그 `--headless=new`(창 없음), 유휴 10분 자동 종료 · 앱 종료 시 종료 · 사용자가 창을 닫아도 다음 호출에 재기동.
  - 실측에서 찾은 두 문제 해결: (a) 헤드리스 Edge 가 WPAD 프록시 자동 감지에서 멈춤 → `_proxy_flags()` — `HTTP(S)_PROXY` 환경변수나 Windows `ProxyEnable=1` 이 있으면 `--proxy-server=…`, 없으면 `--no-proxy-server`. (b) CDP 수신 대기 `_fill()` 이 소켓 타임아웃 1회에 곧바로 포기하던 버그 → 기한까지 계속 대기.
- **② 브라우저 도구 7종(17 → 24종)** — `tools/browser.py`.
  - 읽기 자동 허용(`READ_TOOLS`): `browser_open(url)`(이동·안정화 뒤 텍스트·요소 목록 `ref` 반환, 요소 최대 40개) · `browser_read(max_chars)`(현재 페이지) · `browser_screenshot()`(PNG→`attachments` 저장 + `browser_shot` 이벤트로 채팅 썸네일, 모델엔 메타만) · `browser_close()`.
  - 조작(`WRITE_TOOLS` — 승인 모드 카드, 자율 모드 자동): `browser_click(ref=None, text=None, x=None, y=None)` · `browser_type(ref, text, clear=True, submit=False)`. 직접 조작 요청: `browser_takeover(reason, expect)`.
  - `browser.enabled=false`(설정 일반 › 브라우저)면 도구 카탈로그에서 제외 + 직접 호출 DENY. JS로 그리는 동적 사이트는 CDP `Runtime.evaluate` 로 DOM 상태를 읽으므로 그대로 대응.
- **③ 백그라운드 기본 + 필요할 때만 창(takeover)**
  - `browser_takeover` → 헤드리스 프로세스 종료 → **같은 프로필로 헤드풀 창** 기동(마지막 URL 복원) → run 은 `waiting_input`(대기 상한 10분, 질문 만료 90초와 별도) → 채팅에 전용 카드 **"브라우저에서 직접 해 주세요"**(`reason`·`할 일: expect`·`사이트: URL · 제목`·현재 화면 스크린샷 썸네일·버튼 **[조작 완료 · 계속 진행]** / **[취소]**).
  - 완료 → `POST /api/runs/{id}/input`(고정 문구) → **헤드리스로 복귀**(같은 URL) → 다음 스텝에서 `browser_read` 로 로그인 후 화면 확인. 취소 → 실행 취소 안내. 이벤트 `browser_takeover` 는 `EVENT_TYPES` 에 추가되어 다시 열 때도 카드가 복원된다.
- **④ 안전장치 — SSRF·되돌리기 어려운 조작·민감 입력**
  - `core/web_policy.py` `browser_url_error`: 스킴 `http`/`https` 만. `file:`·`chrome:`·`edge:`·`about:`·`javascript:`·`data:`·`blob:` 등 차단, localhost·`*.local`·`*.internal`·사설/루프백/링크로컬/예약 IP 차단, 이름 해석(`is_private_host`) 사설이면 차단, `security.website_blocklist` 적용.
  - 문서 이동마다 재검증 — CDP `Network.requestWillBeSent`(Document)·`Page.frameNavigated` 에서 최종 URL 확인, 위반 시 즉시 `Page.stopLoading` → `about:blank` + `policy` 오류("내 PC 안의 주소나 허용되지 않는 주소(file:// 등)로 이동하려 해서 막았어요").
  - 위험 조작(결제·제출·삭제·전송 등 버튼/링크) 클릭은 승인 카드로 세부 사유 표시, 민감 입력칸(`type=password`·OTP·주민번호·카드번호 등)은 `browser_type` 거부, 페이지 요소 목록·읽기 결과에 입력값·민감 필드 값은 넣지 않는다(`(민감 입력칸)` 표시, `sensitive: true`).
- **⑤ API·UI·설정**
  - `api/routes_browser.py`: `GET /api/browser/status`(켜짐 여부·설치 경로·실행 중/모드·마지막 URL·제목·프로필 폴더) · `POST /api/browser/reset`(실행 중이면 종료 → `browser/` 삭제 → "브라우저 데이터를 지웠어요").
  - 설정 일반 모드에 **'브라우저'** 카테고리(카드 8개): 토글 `browser.enabled`(기본 켜짐)·상태 문구(`실행 중 · 백그라운드(헤드리스) · URL` / `설치됨: msedge.exe · 지금은 꺼져 있음` / `설치된 Edge/Chrome을 찾지 못했어요`)·[브라우저 데이터 지우기]. 개발자 모드 '지금 이 앱'에 상태 줄. 새 설정 키 1개 → 총 **120개**(일반 12·개발자 107·`ui.mode` 1).
  - `web/chat.js`: `showTakeoverCard`·`browser_shot` 썸네일(라이트박스)·`TOOL_LABELS` 7종 추가. 화면 버전 `v0.1.0 · M5-2`·자산 `?v=20261217-m52`.
  - 백업·데이터 복사에서 `browser/` 제외(`core/backup.py`) — 로그인 세션·캐시는 백업 zip 에 넣지 않는다.
- **⑥ 스펙·문서·패키징** — `docs/00-master-spec-v1.6.md`(v1.5 복사 + §21 내 PC 브라우저 연동), `docs/plan-m5-2.md` 완료 상태, `packaging/broccoli.spec` 주석 39개/v5 갱신(추가 번들 0 — Edge/Chrome 은 PC 내장을 쓰므로 EXE 크기 변화 없음), 이 절·재현 방법·README 최신화.
- **⑦ 브라우저 실측**(가짜 OpenAI 18913 + 스크래치 데이터 폴더, 1440×900, 실제 Edge, 네트워크 사용):
  - **A · 창 없이 읽기** — "example.com 페이지 읽어 줘" → `✓ [1] 브라우저 열기 · 브라우저 열기: https://example.com/` 칩(초록) → 응답 버블 "예시 도메인 페이지를 읽었어요. 제목은 'Example Domain'이고 …" (`2.0초 · 도구 1단계 (브라우저 열기 1)`), 이 동안 보이는 Edge 창 0개(헤드리스). 스크린샷 `m5-2-headless-read.png`.
  - **B · 로그인 → 직접 조작 → 이어받기** — "깃허브 로그인 화면 열고 로그인 도와줘" → `[1] 브라우저 열기 (github.com/login)` → `[2] 직접 조작 요청 (깃허브 로그인이 필요해 보여요.)` → **takeover 카드**(요약·`할 일: 아이디와 비밀번호를 입력하고 Sign in 버튼을 눌러 주세요.`·`사이트: https://github.com/login · Sign in to GitHub · GitHub`·GitHub 로그인 화면 썸네일 1256×808·[취소]/[조작 완료 · 계속 진행]) 동시에 **바탕화면에 실제 Edge 창**(전용 프로필 — 기본 아바타·로그아웃 상태 GitHub 로그인 페이지, 작업표시줄 별도 창) 표시. 카드에서 [조작 완료 · 계속 진행] 클릭 → `브라우저 조작을 마쳤어요` 칩 → `[3] 페이지 읽기` → 최종 응답 "깃허브 로그인 후 화면을 확인했어요. 이제 로그인된 상태로 이어서 할 수 있어요."(`도구 3단계 (브라우저 열기 1 · 직접 조작 요청 1 · 페이지 읽기 1)`), Edge 창 닫힘·`/api/browser/status` `mode: headless` 복귀 확인. 스크린샷 `m5-2-takeover-card.png`·`m5-2-takeover-window.png`·`m5-2-after-takeover.png`.
  - **C · 설정** — 설정 › 브라우저: `실행 중 · 백그라운드(헤드리스) · https://github.com/login` 표시(`m5-2-settings-browser.png`) → [브라우저 데이터 지우기] → 토스트 "브라우저 데이터를 지웠어요" · 상태 `설치됨: msedge.exe · 지금은 꺼져 있음`, `browser/` 폴더 삭제·Edge 프로세스 0개 확인.
- **⑧ 테스트**: `tests/test_m5_2_browser.py` **31개** — 가짜 CDP 서버(`tests/fakes/fake_browser.py`)로 CDP 핸드셰이크/프레임/타임아웃, `BrowserManager` 기동·attach·헤드리스↔헤드풀 전환·유휴 종료, 프록시 플래그, 도구 7종(열기·읽기·요소/민감칸·클릭 ref/text/좌표·입력 setter/clear/submit/민감칸 거부·스크린샷 attachments+`browser_shot`·닫기), URL 정책(file:/localhost/사설망/차단목록/리다이렉트), 위험 조작 승인, takeover 대기/완료/취소/재개, API status·reset, 백업 제외, 꺼짐 상태 DENY, 정적 UI 가드. 기존 가드 갱신(`test_tools` 24종, `test_m4_5` 120키, `test_m4_6` 분류 8·노드 14, `test_audit_fixes` 자산 버전, 번들 39개 문구) → **522 passed**.

## M5-3 완료 — 차별화 3단계: 한글(.hwpx) 공문서·양식 비서 (2026-12-17, 계획서 `docs/plan-m5-3.md`, 승인 D1~D16 모두 A)

- **① 엔진 — `python-hwpx-automation==8.3.1` 단독(한컴오피스·Node 없이 순수 파이썬)** — 3안 실측 비교(automation / hwpx-kit / 동시 설치) 끝에 채택. 전이 의존성 `python-hwpx 7.3.2`·`lxml 6.2.1`, 언패킹 약 26MB. `hwpx-kit` 단독은 `generate`→Node kordoc, `.hwp` 읽기→한컴/kordoc 필요로 탈락, 동시 설치는 `python-hwpx` 버전 충돌(`>=2.24,<3` vs `>=7.3.1,<8`)로 해석 실패. 새 설정 키 0개(120 유지).
- **② 도구 5종(24 → 29종)** — `tools/hwpx.py`.
  - 읽기 자동: `hwpx_read`(문단·표·빈칸 좌표·`{{마커}}`·텍스트) · `hwpx_check`(8종 검수).
  - 쓰기(승인 카드 1장, 세션/항상 허용 없음): `hwpx_fill`(양식 채워 새 파일) · `hwpx_create`(표준 템플릿+값 / Markdown / document_plan) · `hwpx_convert`(.hwp→.hwpx 사본, 실험적).
  - 채우기 대상 3방식: `{{키}}` 마커(문단=placeholder, 표 셀=셀 좌표 치환) · 표 라벨 자동(label-path) · `cells` 좌표. `values` 에 없는 `{{키}}` 마커도 미해결로 잡아 **1개라도 남으면 저장 안 함**(`blocked`, `allow_partial=true` 로만 부분 저장). `output == 원본` 거부, 기존 출력은 `이름 (1).hwpx` 번호.
  - `.hwp`: 읽기·검수는 임시 변환으로 읽고(원본 불변), `hwpx_fill` 입력은 거부+안내, 저장은 `hwpx_convert`(실험적 안내).
- **③ 검수 8종** — `structure`·`official`(엔진 lint: 번호 위계·`끝.`·붙임·날짜/금액 표기, `doc_type="공문"`이면 두문·결문 구조 누락 error) + 자체 규칙 `core/hwpx_rules.py`(엔진 import 없음): `hierarchy`(□>○>- 위계·※ 참고) · `weekday`(실제 달력 대조) · `amount`(금액 한글 병기·재계산 비교) · `residue`(마커·○○○·(예시)) · `pii`(주민번호·휴대전화·이메일, 문맥 마스킹) · `blank`(빈 셀·라벨 뒤 빈칸).
- **④ 표준 템플릿 4종 + 기본 스킬 `hwpx-docs`(40번째) · 번들 v6** — `gongmun`(공문서, 마커 18)·`report`(보고서, 11)·`plan`(계획서, 11)·`minutes`(회의록, 11), 각 ≤30KB. `scripts/build_hwpx_templates.py` 가 엔진으로 **결정론 생성**(문단·표 id, 문서 일시, zip 타임스탬프 고정 → 재실행 동일 바이트, `--check` 검증). 샘플 값으로 채운 4종 모두 `hwpx_check` 통과(errors 0·warnings 0). 스킬 본문에 절차 A(양식 채우기)/B(새 문서), 행안부 공문 규약, 검수 항목, `.hwp` 안내, 예시 대화. 번들 **40개·매니페스트 v6·동봉 86파일(339,573B)·상한 400KB**. `core/skills.py` 시딩을 **바이너리 안전**(`.hwpx` bytes 복사·`sha256(bytes)` 해시, 수정 보존·`reset_builtin` 복원)으로 확장.
- **⑤ 정책·안전** — `PATH_WRITE_TOOLS` 에 쓰기 3종 추가, `protected_candidate_paths` 가 `output` 을 반환 → 보호 파일은 어떤 모드에서도 DENY. 승인 카드 미리보기(한국어 요약, 값 원문 없음). `HARD_RULES` 에 한글 문서 3줄(도구 사용·원본 보존·요일/금액 계산). 값 원문·문서 본문은 도구 결과·로그에 남기지 않는다(승인 카드 인자는 기존 승인 흐름과 동일).
- **⑥ UI·고지·패키징** — `chat.js` `TOOL_LABELS` 5종(`hwpx_read`·`hwpx_check`·`hwpx_fill`·`hwpx_create`·`hwpx_convert`), 자산 `?v=20261217-m53`, 푸터 `v0.1.0 · M5-3`. `THIRD_PARTY_NOTICES.md` 에 "한글(.hwpx) 문서 처리 (M5-3)" 절(python-hwpx-automation·python-hwpx·lxml + 아이디어 참고 hwpx-kit·kofic-form, 코드 미포함). `packaging/broccoli.spec` `collect_all` 로 엔진 포함(EXE 재포장은 보류, 폴더 +약 26MB 예상).
- **⑦ 실측**(가짜 OpenAI 18913 + 스크래치 데이터 폴더·허용 폴더 `work`, 1440×900, 실제 앱 화면): "신청서.hwpx 양식에 대항목1 '신청 개요' … 값을 넣어서 새 파일로 만들어 줘" → `[1] 한글 문서 읽기` 칩 → **승인 카드 1장**(`한글 양식 채우기: 신청서.hwpx → 신청서_채움.hwpx` · `채울 칸 5개 중 5칸 확인 · 미채움 0칸` · `원본 파일은 그대로 두고 새 파일로 저장해요.`) → [실행] → `[2] 한글 양식 채우기` → `[3] 한글 문서 검수` → 응답 "신청서_채움.hwpx 로 저장했어요. 5칸 모두 채웠고 검수도 통과했어요…" · 턴 요약 `도구 3단계 (한글 문서 검수 1 · 한글 문서 읽기 1 · 한글 양식 채우기 1)` — `docs/screenshots/m5-3-fill-approval.png`·`m5-3-fill-done.png`. 결과 파일: 문단 `□ 신청 개요` / `○ 하반기 프로그램 신청` / `- 신청 기간: 2026. 7. 1. ~ 7. 15.` · 표 `성명=홍길동, 소속=총무과` · 남은 마커 0 · 원본 신청서.hwpx 는 그대로(마커 3개 유지, 8,200B → 8,323B).
- **⑧ 문서** — `docs/00-master-spec-v1.7.md`(v1.6 복사 + §22), `docs/plan-m5-3.md` 완료 상태, 이 절, README, 재현 방법.
- **⑨ 테스트**: `tests/test_m5_3_hwpx.py` **62개** — 규칙(금액·날짜/요일·위계·잔존·PII·빈칸·공문 구조) 44 + 도구 5종·정책·보호 경로·승인 카드 1장 runner 통합 10 + 템플릿 결정론/샘플 검수/스킬·매니페스트 v6/바이너리 시딩·복원/템플릿 생성 end-to-end 8. 가드 갱신: 도구 29종(`test_tools`·`test_m5_2_browser`), 스킬 40개·번들 v6(`test_m4_1_bundle`·`test_m4_3_bundle`·`test_m4_4_speed`·`test_m5_1_organize`), 정적 UI(`test_m5_2_browser`·`test_audit_fixes`), 패키징·고지(`test_audit_fixes`).

## 제목 글꼴 교체 — 네모반듯체 NemoBandeut (SIL OFL 1.1) (2026-12-17, 사용자 지시)

- 보류였던 "배포용 제목 글꼴 OFL 교체"를 사용자가 고른 **네모반듯체(NemoBandeut Regular, Pear Type Foundry, OFL 1.1)** 로 마쳤다. 개인 사용 한정이던 `REATIC-WideBold.ttf`·`LICENSE-REATIC.txt` 는 `web/fonts/` 에서 제거했다.
- 파일: `NemoBandeut-Regular.ttf`(474,528B, 원본 무수정)·`OFL-NemoBandeut.txt`(라이선스 전문 — 저작권·예약 글꼴 이름 표기 포함). `tokens.css` `@font-face` `font-family: "NemoBandeut"`(title 규칙과 같은 700 으로 매핑 → 합성 볼드 없음)·`--font-title: "NemoBandeut", "Paperlogy", …`. 자산 `?v=20261217-font`.
- 커버리지(실측): 한글 음절 **2,780자**(전체 11,172자의 약 25%) — 앱 UI 문구 고유 음절 587자와 정적 제목 후보 전부 포함. 숫자·기호 포함, **로마자 없음** → 제목의 `API`·`MCP` 같은 영문과 드문 음절(세션 제목 등)은 다음 글꼴 Paperlogy(700)가 대신 그린다.
- 검증: `tests/test_web.py::test_fonts_bundled_with_licenses` 갱신(폰트 목록·라이선스·REATIC 404·`NemoBandeut` 토큰). 실제 브라우저에서 `document.fonts` → `NemoBandeut/700/loaded`, `CSS.getPlatformFontsForNode` → 사이드바 브랜드·페이지 제목("스킬") 글리프는 전부 `NemoBandeut`, 상단 제목의 영문 `hwpx`(4글자)만 `Paperlogy-7Bold` 로 렌더됨을 확인. 제목 선택자 7곳에 `font-synthesis-weight: none` 추가(합성 볼드 방지). 스크린샷 `docs/screenshots/font-nemobandeut-{empty,skills,topbar,settings}.png`. `THIRD_PARTY_NOTICES.md`·`web/fonts/README.md`·`web/vendor/README.md` 갱신, 자산 `?v=20261217-font`·가드(`test_audit_fixes`·`test_m5_2_browser`) 동기화.
- ⚠ `dist/Broccoli`(구 EXE 빌드, git 제외)에는 옛 REATIC 파일이 남아 있다 — 재포장 때 새 번들로 교체된다. (2026-12-17 재포장으로 해소)

## EXE 재포장 + Inno Setup 설치 파일 + 라이선스 고지 완성 (2026-12-17, 계획서 `docs/plan-packaging.md`, D1~D10 + L1·L2·L3·C1 모두 A)

- **사전 최종 검토(빌드 전 보고)**:
  - ① 낡은 `dist/`(M2-7 빌드: `_internal/hermes_kr`·REATIC 글꼴·스킬 없음·고지 없음) 확인 → 폐기. 새 spec 입력(web 33 · skills_bundled 127 · schema.sql · THIRD_PARTY_NOTICES.md · tzdata · hwpx 엔진)에는 `docs/screenshots/`·`docs/landing/`·로그·`__pycache__` 없음을 확인. `docs/landing/assets/shots/` 는 랜딩(`index.html`)이 실제 참조하는 이미지라 **보존**.
  - ② 글꼴 5종 원본 무수정·fsType 실측(NemoBandeut 0 · Paperlogy 8 · PixelKkwakchan13 0), 모두 OFL 1.1 + 전문 동봉 확인. 상업 배포 결함 3건 — Apache-2.0 NOTICE(python-hwpx 의 한글과컴퓨터 공개 문서 참고 문구 포함) 미전달, 상류 스킬 5개 프로젝트(Hermes Agent + architecture-diagram-generator·baoyu-skills·humanizer·get-shit-done) MIT 원문 미포함, 앱 자체 LICENSE 없음 → L1·L2 로 보완.
- **C1 정리**: 낡은 `dist/`·`build/`·`data_ui*/`·루트 `*.log`(19개)·`shots/`·`screen_url.txt`·`.pytest_cache`·`__pycache__` 삭제. `docs/landing/assets/shots/`(12장)는 유지. `web/fonts/README.md` 의 옛 제목 글꼴 언급 1줄 삭제.
- **L2 앱 라이선스**: 루트 `LICENSE` 신설 — 한글 본문 + English summary(© 2026 브로, 콜리, 사용 허가·판매/수정/재배포 제한·제3자 라이선스 우선·보증 부인·대한민국 법). UTF-8 BOM, 인스톨러 `LicenseFile=..\LICENSE` 로 설치 마법사 첫 화면에 표시.
- **L1 라이선스 원문**: `licenses/` **73파일** — `Apache-2.0.txt`, `fonts/OFL-*` 3, `web/`(html2canvas·phosphor·liquid-glass), `skills-upstream/`(Hermes Agent·Cocoon AI·baoyu-skills·humanizer·get-shit-done MIT 원문), `python/<패키지>/`(런타임 폐포 44개 dist-info 의 LICENSE/NOTICE 원문 + cryptography·setuptools), `python-runtime/LICENSE-Python-3.14.txt`. `THIRD_PARTY_NOTICES.md` 전면 개정(상류 5개 저작권·MIT 전문 위치, Apache NOTICE 그대로 전달, CPython PSF·OpenSSL·VC++ 런타임·PyInstaller GPLv2+예외 명시). `packaging/broccoli.spec` datas 에 `LICENSE`·`licenses/` 추가, `scripts/build.ps1` 이 `dist/Broccoli/` 최상위에도 복사(portable zip·설치본에 함께).
- **P1 EXE 재포장**: `scripts/build.ps1 -Installer` → `check_skills_bundle.py RESULT OK(40개·v6·86파일)` → PyInstaller 6.22.3. 산출: `dist/Broccoli/Broccoli.exe` **19.3MB(19,319KB)** · 폴더 **85.2MB** · `Broccoli-portable-0.1.0.zip` **43.5MB**(1,538항목) · `Broccoli-Setup-0.1.0.exe` **36.4MB**. dist 부산물 검사 0건(pycache·pyc·log·REATIC·screenshots·landing·hermes_kr·tests) · zip 최상위에 `Broccoli/LICENSE`·`Broccoli/THIRD_PARTY_NOTICES.md`·`Broccoli/licenses/`(73항목).
- **P2 EXE 스모크**(스크래치 데이터 폴더·`BROCCOLI_TOKEN` 고정·`--no-window`): `/api/health` 200 · `/api/skills` 40개 전부 builtin + `hwpx-docs` · `/fonts/NemoBandeut-Regular.ttf` 200(474,528B) · `/fonts/REATIC-WideBold.ttf` 404 · `_internal/broccoli/web/fonts/` NemoBandeut·OFL 3종 有 / REATIC 無 · `_internal/broccoli/skills_bundled/hwpx-docs/templates/*.hwpx` 4개 · `_internal/hermes_kr` 無 · 고지 3종이 최상위와 `_internal` 양쪽에 있음. **실제 `hwpx_read` 호출**(가짜 OpenAI 18931, `skills/hwpx-docs/templates/gongmun.hwpx`) → run completed · steps 1 · failures 0 · tool-step ok. 창 모드(`Broccoli.exe --port 8799`) → MainWindowTitle 「브로, 콜리」 · Responding True · health 200.
- **P3 Inno Setup 6.7.3**(`winget install --id JRSoftware.InnoSetup -e`): `packaging/installer.iss` — 사용자 단위(`PrivilegesRequired=lowest`, `{autopf}\Programs\Broccoli`), `AppVersion 0.1.0`(= `__version__`, 가드가 일치 확인), 고정 AppId, `Languages`: Korean.isl(우선)+English, `Compression=lzma2/max`·`SolidCompression=yes`·`WizardStyle=modern`, `LicenseFile=..\LICENSE`, 시작 메뉴(앱·제거)·바탕화면 체크박스(기본 켬)·설치 후 실행 체크박스(기본 켬), `[UninstallDelete]` 없음(데이터 보존). `scripts/build.ps1 -Installer` 스위치(ISCC 경로 3곳 탐색).
- **P4 설치·제거 검증**: 조용한 설치(`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=<스크래치>`) → exit 0 · 설치 폴더 1,540파일(`Broccoli.exe`·`unins000.exe`·`LICENSE`·`THIRD_PARTY_NOTICES.md`·`licenses/`) · 시작 메뉴 「브로, 콜리」·「브로, 콜리 제거」·바탕화면 「브로, 콜리.lnk」 생성. 설치본 `--no-window --port 8801` 스모크: health 200 · skills 40 · NemoBandeut 200 · REATIC 404 · 실제 `hwpx_read` run completed. 제거(`unins000.exe /VERYSILENT`) → exit 0 · 앱 폴더·바로가기 삭제 · `%LOCALAPPDATA%\Broccoli` 126파일 sha256 전후 동일(데이터 보존).
- **P5 가드·문서**: `tests/test_packaging.py` +2 (`test_license_and_third_party_license_texts_complete_and_bundled` · `test_inno_setup_installer_script_contract`), `tests/test_m4_3_bundle.py` 머리 수 584→586, README·`docs/plan-packaging.md` 완료 표시. 전체 **586 passed**. ⚠ 코드 서명 없음 → 다른 PC 에서 SmartScreen "알 수 없는 게시자" 경고가 뜰 수 있음([추가 정보] → [실행]). WebView2 런타임은 포함하지 않음(D7).

## 실행 로딩 화면(스플래시) + 상단 바 경계 제거 (2026-12-17, 사용자 요청)

- **스플래시**(`index.html` `#splash` · `style.css` `.splash*` · `app.js` `startSplash()`): 실행하면 `--bg-cell` 바탕 정중앙에 메인 제목 글꼴(`--font-title` = NemoBandeut, 700 · `font-synthesis-weight: none`)로 「브로, 콜리」가 한 글자씩(115ms 간격) 타이핑되고, 깜빡이는 캐럿(`@keyframes splash-caret`)이 끝에 따라온다. 부팅(설정·세션 로드)과 타이핑+여운(약 1.35s)이 끝나면 0.32s 페이드아웃 후 DOM 에서 제거. `sessionStorage["broccoli.splash.shown"]` 로 창(탭)당 한 번만 — 새 창/새 실행마다 보이고 새로고침(F5)에서는 생략. `prefers-reduced-motion` 은 타이핑 없이 0.45s 정지 화면, 8초 안전 타이머. 온보딩 모달은 스플래시가 걷힌 뒤에 연다.
- **상단 바 경계 제거**(`style.css`): 사이드바 위 `--topbar-h`(56px) 띠를 메인 툴바와 같은 `--content-bg` 로 칠하고(하드 스톱 그라디언트), 그 아래만 `--bg-grouped` 로 바꿨다. `border-right` 를 없애고 세로 헤어라인은 `.sidebar::after { top: var(--topbar-h) }` 로 상단 띠 아래에서만 시작한다. `.brand` 높이를 `--topbar-h` 에 맞춰 「브로, 콜리」와 「새 대화」 중심선이 같아졌다(실측 28.0px = 28.0px). 블러 미지원·투명도 줄이기 폴백에서도 `--bg-cell` 띠로 동일하게 이어지게 수정.
- **실측**(브라우저 1440×900): 스플래시 타이핑 `'' → 브 → 브로 → 브로, → 브로,  → 브로, 콜 → 브로, 콜리`(약 0.9s) → 1.34s `is-hidden` → 1.73s 제거. `CSS.getPlatformFontsForNode(.splash-ghost)` = `NemoBandeut-Regular` 1종(glyph 6). 상단 띠 픽셀 검사: y=10·28·54 의 x=266~279 가 전부 `(246,246,250)` — 경계선·색차 없음, y=58 부터 x=271 에만 헤어라인 `(220,220,225)`. 스크린샷 `docs/screenshots/ui-splash-typing.png`·`ui-topbar-seamless.png`.
- **가드·자산**: `tests/test_web.py` +2(`test_launch_splash_types_title_with_main_title_font` · `test_top_band_is_seamless_across_sidebar_and_toolbar`), 자산 쿼리 `?v=20261217-font` → `?v=20261217-splash`(index 18곳, `test_audit_fixes`·`test_m5_2_browser` needle 동기화). 전체 **588 passed**.
- **배포물 재빌드**: `scripts/build.ps1 -Installer` → `BUILD OK`(exe 19,319KB · 폴더 85.2MB · portable zip 43.5MB · Setup 36.4MB — 크기 동일). 재빌드 EXE 서빙 `/` 에 `id="splash"`·`app.js?v=20261217-splash` 확인, 설치 파일 조용한 설치→설치본 `web/index.html` 에 스플래시 포함 확인→제거 exit 0.

## 공개 배포 저장소 연결 준비 — KIMROTT/bro_coli (2026-12-17, 사용자 지시)

- **업데이트 기본 저장소**: `core/updates.py` `DEFAULT_REPO = "KIMROTT/bro_coli"` — `updates.repo` 설정이 없으면 이 값으로 GitHub Releases latest 를 확인한다. `/api/settings` 스냅샷이 `updates.repo` 기본값을 보여 주게 `routes_settings.py` `snapshot()` 에 setdefault 추가. 백그라운드 업데이트 확인은 `create_app` 이 아니라 실제 실행 진입(`app.main`)에서만 띄운다 — 테스트(TestClient)는 네트워크를 부르지 않는다.
- **소개 페이지 다운로드 연결**: `docs/landing/index.html` 상단 내비 `.hero-cta` · 히어로 주 버튼(`v0.1.0` 태그) · 하단 `.dl-card` 버튼 3곳 → `https://github.com/KIMROTT/bro_coli/releases/latest/download/Broccoli-Setup-0.1.0.exe` (새 탭, `rel="noopener noreferrer"`). '준비 중' 태그·`data-placeholder`·플레이스홀더 토스트 처리 제거, 하단 카드 문구를 설치 안내(SmartScreen 경고 포함)로 교체, 푸터에 GitHub 링크 추가. `docs/landing/README.md` 갱신.
- **설치 경로 버그 수정**: `packaging/installer.iss` `DefaultDirName={autopf}\Programs\Broccoli` → `{autopf}\Broccoli`. `PrivilegesRequired=lowest` 에서 `{autopf}` 가 이미 `{localappdata}\Programs` 라 기존 값은 `…\Programs\Programs\Broccoli` 로 두 번 중첩됐다(설치된 경로에서 확인). 이제 `%LOCALAPPDATA%\Programs\Broccoli`.
- **가드**: `tests/test_m3_7_updates.py` +1(`test_default_repo_is_public_release_repo` — 기본값·status·스냅샷, 기존 미설정 테스트는 repo 를 빈 값으로 명시), `tests/test_packaging.py` +1(`test_landing_download_buttons_point_to_github_release` — 링크 3곳·'준비 중'/placeholder 없음·`updates.DEFAULT_REPO` 와 저장소 일치·랜딩 폴더에 소스 없음). 전체 **590 passed**.
- **빌드**: `scripts/build.ps1 -Installer` 재실행 → exe·zip·`Broccoli-Setup-0.1.0.exe` 에 새 기본값·설치 경로 반영, 서빙 `/api/settings` 스냅샷에서 `updates.repo=KIMROTT/bro_coli` 확인.
- **업로드 완료(2026-12-17)**: GitHub 로그인(gh 기기 코드, 계정 KIMROTT) 후 — 임시 클론에 `index.html`·`assets/`(24파일, shots 12장 포함)만 커밋 `68b9936` 으로 `KIMROTT/bro_coli` `main` 루트에 푸시(공개 저장소 최상위 = `assets/`·`index.html` 뿐, 앱 소스·테스트 없음, 커밋 1개). `gh auth setup-git` 으로 git 자격증명을 연결해야 push 가 진행됐다(그 전엔 자격증명 대기로 멈춤).
  - GitHub Pages `main` / `/` 활성화 → 빌드 `built` → `https://kimrott.github.io/bro_coli/` **200**(https_enforced). 라이브 HTML: 제목 정상·다운로드 링크 3곳·'준비 중' 0건, `assets/landing.css`·`landing.js`·`fonts/NemoBandeut-Regular.ttf`·`shots/hwpx-approval.png`·`vendor/liquid-glass.js` 모두 200. 브라우저 실측: 보이는 다운로드 링크 3개 모두 `…/releases/latest/download/Broccoli-Setup-0.1.0.exe`.
  - Release **`v0.1.0`**("브로, 콜리 v0.1.0") 생성 + `Broccoli-Setup-0.1.0.exe`(38,189,901B) 업로드 → latest/download 링크로 실제 내려받기 **200 · 38,189,901B · sha256 `357bd199…d203` = 로컬 `dist/` 설치 파일과 동일**.
  - 재빌드 EXE 로 업데이트 확인 실측: `GET /api/updates` → `repo=KIMROTT/bro_coli` · `latest=0.1.0` · `has_update=false` · `message="최신 버전이에요 (v0.1.0)"` · `url=…/releases/tag/v0.1.0`.
  - 저장소 설명·홈페이지 메타: description "브로, 콜리 — 제품 소개 페이지(GitHub Pages)와 Windows 설치 파일 Release. 소스 코드 없음." · homepage `https://kimrott.github.io/bro_coli/`.

## 재현 방법

```powershell
cd <프로젝트 폴더>
uv run pytest -p no:warnings            # 1313 passed (브라우저 테스트는 가짜 CDP 서버 — 실제 Edge 불필요)
uv run python scripts/check_skills_bundle.py   # 기본 스킬 번들 자동 검사 (43개)
uv run python scripts/build_hwpx_templates.py --check   # 표준 한글 템플릿 4종 결정론 검증
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Installer   # EXE 재포장 + portable zip + 설치 파일(dist/ 는 git 제외)
# 수동 UI 확인(가짜 AI 서버):
uv run python scripts/fake_openai.py --port 18901
$env:BROCCOLI_DATA_DIR = ".\data_ui2"; uv run python -m broccoli --port 8766 --no-browser
# → 콘솔의 화면 주소 열고, 온보딩에서 "직접 입력(OpenAI 호환)" + 주소 http://127.0.0.1:18901/v1 로 연결 테스트
```

## M4-15 전수 감사 수정 + 실전 16종 검증 (2026-12-16)

- **감사 수정(H1~H3·M1~M10·L1~L7 전부)**:
  - H1 자율 모드 셸: 허용 폴더 밖 절대경로·환경변수 확장 경로는 승인 필요, 셸 기본 cwd 는 첫 허용 폴더. 자율 모드 HTTP 쓰기(POST/PUT/PATCH/DELETE)는 승인 필요.
  - H2 GET/HEAD 라도 금고 키(`key`)·사용자 `headers`를 붙이면 승인 필요(읽기 전용은 거부).
  - H3 리다이렉트 매 홉 `is_private_host` 재검사(`_SafeRedirectHandler`) + 다른 호스트로 Authorization/X-*/Cookie 헤더 제거.
  - M1 셸 하드 블록에 `ri`/`rd`/`rmdir`/`erase`/`del` + `-Recurse`·`/s`·`/q`, `-EncodedCommand`, `FromBase64String` 및 따옴표·`&` 난독화 정규화 추가.
  - M2 `decide_approval` 반환값 확인 + `/input` 조건부 `transition_run` 으로 동시 승인/답변 중복 실행 차단.
  - M3 쿼리 토큰은 SSE `/api/runs/<id>/events` 에서만 허용 · uvicorn 액세스 로그 `?token=` 마스킹 필터 · 페이지 로드 후 주소창 토큰 제거.
  - M4 백업 zip 상한(항목 2,000·단일 512MB·총 1GB·manifest 1MB)·ADS/`.`/`..`/중복/암호화/심볼릭 링크 거부 · 복원 스테이징·원자적 교체·실패 시 자동 롤백 · JSON 경로는 데이터 폴더 내부만 · 본문 512MB 상한.
  - M5 설정 PUT 전 키 검증 후 단일 트랜잭션 `set_settings_bulk` 로 저장(부분 저장 제거).
  - M6 오피스 zip 상한(항목 5,000·XML 20MB·총 100MB) + 첨부 파일 저장/DB 실패 시 고아 파일 정리.
  - M7 보호 파일·상위 폴더 보호 + `fs_delete` 모든 허용 루트 삭제 금지 · 보호 대상 파일 도구는 하드 거부(DENY) + 모델 프롬프트에 MEMORY.md/SOUL.md 직접 수정 금지 명시.
  - M8 LLM `provider.chat`·셸 실행을 취소 폴링 가능하게 해 [중지] 즉시 canceled 마감(느린 LLM 대기 제거)·취소 턴 경계 메시지 저장.
  - M9 `THIRD_PARTY_NOTICES.md` 스펙 datas 포함 · M10 금고 RLock+고유 임시 파일 · L1 docstring raw · L2 미사용 함수 3개 삭제 · L3 미사용 import 정리 · L4 빌드 전 pycache 삭제+번들 검증 · L5 미동봉 스크립트 참고용 표시 · L6 SSE 폴링 0.15초·프론트 재연결 backoff/10회 상한 · L7 내 자료 허용 폴더 별개 안내를 UI·README에 명시.
- **실전 16종 검증 중 발견·수정**:
  - `humanizer` 등 대화에서 "기억해 줘" 시 모델이 보호된 MEMORY.md를 fs_write 하려다 실패하던 문제 → 하드 규칙에 "장기 기억 저장은 자동 reflection" 명시 후 정상 저장(3개 기억) 확인.
  - `session_search` 도구 누락 → 읽기 전용 도구 추가(다른 대화방 기본 검색, 현재 방 제외) + 도구 13종.
  - OpenGateway `/models` 가 잘못된 키에도 200을 반환해 연결 테스트가 통과하던 문제 → 키 필요한 공급자는 가벼운 실제 채팅(max_tokens=1) 프로브로 인증 확인하고 친절한 한국어 오류 반환.
  - 병렬 `tool_batch` 두 호출이 같은 step 번호로 칩 key 가 겹쳐 두 번째 칩이 사라지던 문제 → step 이벤트에 `call_id`, 재생 API에 `event_id` 를 넣어 고유 key 로 변경(디스크 세션 두 칩·"도구 2단계 ▸" 확인).
  - 중지 후 다음 메시지에서 이전 취소 요청을 모델이 이어 답하던 문제 → 취소 턴 경계 assistant 메시지 저장, 재시도에서 정상 복구 확인.
  - favicon 404 콘솔 오류 → `web/favicon.ico` + `<link rel="icon">` 추가, 자산 버전 `?v=20261216-m416`.
- **실측 요약(실제 OpenGateway `deepseek/deepseek-v4.1-flash-eco`, 비용 합계 약 $0.022/144콜)**: 온보딩 6단계(잘못된 키 친절 오류→실키 연결 OK), 잡담·사행시 도구 0·기억 저장 0, 길찾기 도구 19단계(90.76s — 지침보다 과다), 디스크/큰 파일 도구 2단계 5.75s, 파일 생성·수정 승인 카드 각 1회, 없는 파일·승인 취소·중지 모두 정상 복구, 위험 요청은 모델이 먼저 거부(정책 하드 차단 유지), A방 기억 3개→B방 도구 0으로 회상+`session_search` 2회로 다른 방 조회, humanizer 읽고 적용·편집/초기화, RAG 출처 답변+PDF 직접 읽기 보완, 이미지(ORCHID-77)+docx(BLUEBIRD-9/2026-12-24) 첨부 정확, 추론 low/high 모두 성공·비용 계산, 단축어/붙여넣기 접기/칩 묶기/턴 요약/알림음 새로고침 유지, 자율 목표 경고·자동 꺼짐+예약 쉬운 화면 한국어 미리보기·저장, 모드 7↔13분류(일반 38/개발자 121 컨트롤)·API 도움말 6탭 3링크·상대시간·커서 정리, 전체 백업 131파일→복원 130파일(대화 21·메시지 43·기억 3·스킬 44·단축어 1·예약 1·SOUL·vault).

- **후속 개선(같은 날)**: 검색·탐색 예산(`web_search`+`fetch_url` 합계 4회, `kb_search` 3회) 런타임 강제 + 프롬프트 강화, `kb_search` `documents`(색인 문서 파일명·fs_read용 절대경로) 반환 + 잘못된 `source` 인자는 전체 자료로 폴백, 「간단한 암산은 shell_exec 없이 바로 답한다」 규칙 추가, 화면 버전 `v0.1.0 · M4-15`·자산 `?v=20261216-m417`.
  - 동일 실제 API 재측정(깨끗한 데이터 폴더·같은 모델/질문): 길찾기 **90.76초·19단계·9콜·$0.00282 → 42.67초·4단계·4콜·$0.00089**(시간 -53%, 단계 -79%, 비용 -68%), RAG **21.42초·15단계·9콜·$0.00198 → 18.12초·3단계·4콜·$0.00076**(단계 -80%, 비용 -62%, 정답·출처 유지), 17×23 low **승인 대기/도구 1단계·3콜·$0.00030 → 0.86초·도구 0단계·1콜·$0.00015**. 테스트 +3 → **463 passed**.

- **검증**: `pytest` **463 passed**, `compileall` OK, `node --check` 전체 OK, `check_skills_bundle.py` `RESULT OK`(38·82·306,948B).

## 제품 소개 랜딩 페이지 `docs/landing/` (2026-12-17)

- **범위**: 앱 본체(`src/broccoli/`)·테스트·EXE 패키징과 무관한 정적 소개 페이지. `docs/landing/index.html` + `assets/{landing.css, landing.js, fonts/, vendor/, shots/}` + `README.md`.
- **비주얼**: 앱과 같은 OFL 글꼴(제목 NemoBandeut 700 · 본문 Paperlogy 400~700)을 `assets/fonts/` 에 동봉해 오프라인에서도 동일 렌더. 다크/그린 팔레트, `word-break: keep-all` 로 한글 어절 줄바꿈.
- **히어로**: liquid-glass(MIT, `assets/vendor/liquid-glass.js` 사본 + 라이선스) `backdrop="aurora"` + `[glass]` 7개(내비·다운로드 CTA 2개·통계 카드 3개·내비 다운로드). CSS 폴백 = `--image` 오로라 그라디언트 + `backdrop-filter` 유리 + `liquid-glass:not(:defined)` 스타일. `landing.js` 는 의존성 0으로 `data-glass`(webgl/css) 기록, `<dialog>` 라이트박스, 플레이스홀더 토스트, 스크롤 등장 담당.
- **내용**: 3대 킬러 기능(한글 .hwpx · PC 브라우저 · 폴더 정리) / 40종 기본 스킬 6분류(실제 `bundled_manifest.json` v6 기준 40개 그대로) / 일반 모드(핵심 11 + `browser.enabled` + `ui.mode` = 13) vs 개발자 모드(총 120키·전용 107) 상세 카드 8개 / 안심 보안 Q&A 4개 + 추가 안전장치 / 실제 앱 스크린샷 12장 갤러리 / 시작 3단계 + 다운로드 플레이스홀더(토스트) / 출처·라이선스 푸터.
- **실측(브라우저 1440×900)**: `customElements.get('liquid-glass')` 정의·`dataset.renderer=webgl`·`frameCount` 증가로 캔버스 렌더 확인. `document.fonts` NemoBandeut/700 + Paperlogy 4종 loaded, h1 `NemoBandeut`·본문 `Paperlogy`. 가로 오버플로 0(모바일 390px 포함·내비 링크 숨김), 라이트박스 열기/배경 클릭 닫기/닫기 버튼, 다운로드 토스트, 앵커 이동 확인. 모듈 차단(오프라인 모사) 시 CSS 오로라 + `blur(16px)` 유리 폴백 확인.
- **실측 함정 메모**: ① 백그라운드 탭(`document.hidden`)에서는 컴포넌트 rAF 가 돌지 않아 캔버스가 검게 보임 → CDP `Page.bringToFront` 후 캡처. ② `scroll-behavior: smooth` 때문에 스크린샷은 `window.scrollTo({behavior:'instant'})` 로 고정 후 촬영. ③ 모바일 에뮬레이션 해제 후 창이 764×429 로 줄어드니 1440×900 override 를 다시 걸 것.
- **스크린샷**: `docs/screenshots/landing-page-{hero,killer,killer-hwpx,skills,modes,safe,gallery}.png`(1440×900).

### 랜딩 수정 (2026-12-17, 같은 날 후속)

- **상단 내비 고정**: `<nav class="hero-nav">` 를 `liquid-glass` 밖(BODY 최상단)으로 빼고 `position: fixed; top: 16px; z-index: 80` + 자체 유리 배경(`backdrop-filter: blur(20px) saturate(1.45)`, 1px 테두리, inset 하이라이트, `@supports not` 불투명 폴백). 다운로드 버튼 `.hero-cta` 는 그린 알약 단독 스타일. 히어로 WebGL 유리(`[glass]` 버튼·통계 카드)는 그대로. `html { scroll-padding-top: 96px }` 로 앵커 이동 시 제목이 내비(하단 78px)에 가리지 않게 함 — `#safe` 이동 시 `.sec-title` top 162 확인. 스크롤 중 내비 위치 16px 고정·`elementFromPoint` 로 내비 자식 히트 확인(모바일 390px 포함, 링크 숨김).
- **B 로고 제거**: 내비·푸터의 `.brand-mark`(B 사각 아이콘) 삭제 — 앱처럼 텍스트 「브로, 콜리」만 남김. `.brand-mark` CSS 삭제. `brandMark` 개수 0 확인.
- **「설치하면 보게 될 실제 화면」 섹션 삭제**: `#shots`(12장 갤러리) 섹션·내비/푸터의 `화면` 링크 제거. 킬러 기능 카드의 스크린샷(`.shot-btn`, 클릭 시 라이트박스)은 유지. 섹션 목록 `killer·skills·modes·safe·start`. `docs/screenshots/landing-page-gallery.png` 삭제.
- **푸터 오타**: 예시 폴더 경로의 이중 백슬래시를 단일 백슬래시로 수정(중립 경로 `Public/BroccoliDemo` 유지). 화면 크레딧 문구를 "기능 카드의 이미지는…"으로 조정.
- 스크린샷 갱신: `landing-page-{hero,killer,killer-hwpx,skills,modes,safe,sticky}.png` (1440×900, 고정 내비 포함).

### 랜딩 '쓰는 법' 안내 + 다음 세션 계획서 (2026-12-17)

- **쓰는 법 안내 추가**: 「40종 스킬」 섹션 아래 `.skills-how` 초록 테두리 박스 — "스킬 이름을 외울 필요 없어요. 채팅에 한국어로 말로 시키면 콜리가 관련 스킬을 스스로 골라 읽어요. 입력창 맨 앞의 `/` 는 설정 › 자주 쓰는 프롬프트에서 직접 만든 단축어 전용(한글 이름 가능, 기본 제공 0개)." 브라우저 확인: 1440×900 에서 `inView`·높이 87px·불투명도 1, 모바일 390px 가로 넘침 0, `landing-page-skills.png` 갱신.
- **다음 세션 계획서 `docs/plan-packaging.md` 작성**(대기): P1 EXE 재포장 → P2 EXE `--no-window` 스모크 → P3 Inno Setup(`winget install JRSoftware.InnoSetup`, `packaging/installer.iss`) → P4 조용한 설치·제거 검증 → P5 문서·가드. 결정 D1~D10(사용자 단위 설치·버전 0.1.0 유지·바로가기·데이터 보존·WebView2 미포함·`build.ps1 -Installer` 등). 실측 기준: `dist/Broccoli` 49MB(M2-7 빌드, 옛 패키지명), PyInstaller 6.22.3, Inno 미설치·winget 1.30.320, 한글 엔진 site-packages 약 30MB.

### 랜딩 30초 소개 영상 섹션 + 공개 저장소 반영 (2026-12-17)

- **영상 배치**: `promo-video/out/broccoli-teaser-16x9.mp4`(1920×1080·60fps·30초·약 13.8MB) → `docs/landing/assets/teaser.mp4` 복사, `promo-video/out/poster-16x9.png` → `docs/landing/assets/teaser-poster.jpg`(1280×720). `docs/landing/` 는 PyInstaller 스펙·zip 스크립트 어디에도 안 들어가므로 **EXE/설치 파일 무영향**(`packaging/broccoli.spec` datas 는 `src/broccoli/*`·licenses 만 수집).
- **페이지 삽입**: `<main>` 첫 섹션 `#teaser`(히어로 바로 아래, `#killer` 이전) — `30-SECOND TEASER / 30초면, 충분해요` + `<video id="teaser-video" src="assets/teaser.mp4" poster="assets/teaser-poster.jpg" autoplay muted loop playsinline controls preload="metadata">`. 프레임은 라운드 32px + 그린/블루 라디얼 글로우 테두리·그림자, 캡션에 구성 요약·조작 힌트. `landing.js` 는 `prefers-reduced-motion` 이면 자동재생 해제, 그 외 로드/가시성 전환 시 `play()` 재시도(사용자가 일시정지하면 재개 안 함).
- **공개 저장소 푸시**: 임시 클론에서 `KIMROTT/bro_coli` `main` 에 커밋 `2e70d73` 푸시(`index.html`·`assets/landing.css`·`assets/landing.js`·`assets/teaser.mp4`·`assets/teaser-poster.jpg`·`README.md`, +104줄). 공개 `index.html` 최신(v0.4.0 링크·122설정·31도구)과 로컬 `docs/landing` 이 동일함을 `diff --strip-trailing-cr` 로 확인 후 반영.
- **라이브 확인**: Pages 빌드 `built`(커밋 `2e70d73`) → `https://kimrott.github.io/bro_coli/` HTML 에 `#teaser`·`<video … autoplay muted loop playsinline controls>`·`hero → teaser → killer` 순서 확인. `assets/teaser.mp4` 는 `206 Partial Content`·`Content-Type: video/mp4`·`Accept-Ranges: bytes`·`Content-Range: bytes 0-1023/13846564`. 브라우저 실측: 섹션을 뷰포트로 올리면 `paused=false`·`muted=true`·`readyState=4`·`currentTime` 진행(6.08초)·`videoWidth=1920`·`duration=30.016`·`controls=true`·`requestFullscreen` 지원 확인.

### 링크 공유(OG/Twitter) 배너 + 메타태그 (2026-12-17)

- **배너**: `promo-video/src/OgImage.tsx` 새 컴포지션 `OgImage`(1200×630, `npm run og` → `promo-video/out/og-image.png`) — 다크 `#0A0D12` + 블루/그린 글로우·도트 그리드, 네모반듯체 워드마크 `브로, 콜리`, 그린→블루 액센트 라인, 태그라인 `내 PC에서 직접 일하는 한국형 AI 비서`, 배지 4개(`한글(.hwpx)`·`폴더 정리`·`브라우저 연동`·`100% 로컬`, `Icons.tsx` 라인 아이콘), 상단 아이브로우 `WINDOWS 전용 · 로컬 AI 에이전트 · BYOK`, 하단 `kimrott.github.io/bro_coli`. → `docs/landing/assets/og-image.png`(774,309 B) 복사.
- **메타태그**(`docs/landing/index.html` `<head>`): `og:type/site_name/locale/url/title/description/image/image:type/image:width/image:height/image:alt`, `twitter:card=summary_large_image` + `twitter:title/description/image/image:alt`. 이미지 절대 URL `https://kimrott.github.io/bro_coli/assets/og-image.png`.
- **공개 저장소**: 커밋 `ae38da6` (`index.html` +16/−2, `assets/og-image.png` 추가) → `main` 푸시 → Pages `built`. 라이브에서 메타 14종·이미지 `200 image/png`·774,309 B·1200×630·로컬과 sha256 일치, `#teaser`·v0.4.0 링크 유지 확인. (스레드·카톡은 캐시가 있어 카카오 공유 디버거 또는 `?v=` 쿼리로 재수집 필요할 수 있음)

## 확장 1차 — 파트 A: 내 자료(KB) 입력 형식 확장 (2026-12-17, `docs/plan-expansion-p1.md`)

- **형식**: `SUPPORTED_EXTS = .pdf .md .txt .docx .xlsx .pptx .html .htm .csv .hwpx` (구형 `.doc .xls .ppt .hwp`는 범위 밖 — 스캔 대상 아님).
- **공용 추출기 `core/docs_text.py` 신설**: `attachments.py`의 DOCX/XLSX/PPTX zip+XML 파서(`_docx_text` 등)를 옮겨 KB와 공용화. 엄격 모드 `extract_office_text`(손상 zip·필수 멤버 없음·암호 zip·zip 예산 초과 → `DocsTextError` 한국어 메시지), 관대 모드 `docx_text/xlsx_text/pptx_text`(첨부 호환 — 실패 시 `""`). `extract_html_text`(html.parser, script/style 제거·블록 태그 줄바꿈), `extract_csv_text`(utf-8-sig→utf-8→cp949), `extract_hwpx_text`(kordoc `paragraphs` + `tables` 행 단위·셀 탭 구분).
- **`core/kb.py`**: `extract_path(path)` 분기 추가, 빈 텍스트 스킵 사유 형식별(`이미지 PDF(글자층 없음)`·`빈 문서(글자 없음)`·`빈 문서(내용 없음)` 등), 30MB 초과 hwpx는 `30MB 가 넘는 한글 문서`로 스킵, `DocsTextError`는 파일별 `error`로 기록하고 계속.
- **DB 스키마 v11 → v12**: `knowledge_docs.ext` CHECK 제약이 `('pdf','md','txt')`만 허용해 새 형식 행 삽입이 실패 → CHECK 를 새 형식까지 넓히는 마이그레이션 `_migrate_v12_kb_exts`(표 재생성·외래키 일시 해제로 문단 CASCADE 삭제 방지·외래키 검사·백업) 추가. `SCHEMA_VERSION = 12`.
- **UI**: `web/kb.js` 형식 안내 2곳 갱신(`PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX`, 스캔 PDF(OCR 불가 시)·손상 오피스 문서 안내).
- **테스트**: `tests/test_kb_formats.py` 신규 8개(추출 4·KB 혼합 색인/검색 1·스킵/오류 사유 1·UI 문구 1·v11→v12 마이그레이션 1). 스키마 버전 단언을 12로 갱신(`test_db`, `test_kb`, `test_m3_7_attachments`, `test_m4_2`). 전체 `uv run pytest -q` → **659 collected, exit 0**.

## 확장 1차 — 파트 B: OCR (스캔 문서·이미지 글자 추출, 2026-12-17)

- **`core/ocr.py` 신설**: 백엔드 우선순위 ① Windows 내장 OCR(WinRT — PowerShell 스크립트를 임시 `.ps1` 로 실행, `CREATE_NO_WINDOW`, 이미지 20초·PDF 120초 타임아웃) ② 선택 설치된 `rapidocr`(+PDF 는 `pypdfium2` 있을 때만) ③ 없음 → `""`. `available()` 은 한 번 판정해 캐시, 실패·타임아웃은 예외 없이 `""`. 새 pip 의존성 0.
  - WinRT 스크립트: `Windows.Media.Ocr.OcrEngine`(ko 언어 우선, 없으면 사용자 프로필 언어), PDF 는 `Windows.Data.Pdf.PdfDocument` 로 앞 `max_pages` 쪽 렌더(`InMemoryRandomAccessStream`) 후 쪽마다 OCR·빈 줄로 합침. stdout 은 UTF-8 JSON 1줄. WinRT 에는 백슬래시 절대 경로(`Path.resolve()`)를 넘겨야 함(슬래시 경로는 "경로가 잘못되었습니다" 오류).
- **`core/attachments.py`**: `save_upload` 이미지 분기 — `ocr.enabled` 면 `ocr.image_to_text` 로 글자를 뽑아 `text_content`·`chars`·`truncated` 저장(비전 이미지 파트는 그대로). PDF 는 `extract_text(..., allow_ocr=False, ocr_max_pages=20)` 기본값 인자 추가 — 글자층이 40자 미만이면 `ocr.pdf_to_text` 시도, 성공하면 notice 없음·실패하면 기존 "PDF 에서 글자를 찾지 못했어요" 유지.
- **`core/kb.py`**: `extract_path(..., ocr_enabled, ocr_max_pages)` — 빈 PDF 면 `ocr.pdf_to_text(path, max_pages=…)`, 결과도 비면 기존 skipped "이미지 PDF(글자층 없음)". `index_source` 가 `ocr.config_from(conn)` 을 읽어 넘김.
- **설정**: `ocr.enabled`(bool, 기본 true) · `ocr.max_pages`(int, 기본 20, 1~100 밖·소수 → 422) 를 `USER_SETTING_KEYS`/`BOOL_SETTING_KEYS`/`NUMBER_SETTING_KEYS` 에 등록, `web/settings.js` 개발자 고급 값에 "이미지·스캔 문서 글자 추출(OCR)" 그룹 추가. 설정 키 합계 126개(일반 13·개발자 전용 113).
- **테스트**: `tests/test_ocr.py` 신규 14개(백엔드 판정·캐시, 이미지·PDF 첨부 OCR/미가용/비활성/상한/notice, KB 스캔 PDF OCR·max_pages 전달, 스크립트 정적 검사, 설정 API·UI). `conftest.py` autouse 픽스처로 테스트 중 실제 PowerShell 호출 차단. `test_m4_5.py` 키 파티션 테스트에 v0.5 키 4개 제외 반영. 전체 `uv run pytest -q` → **673 collected, exit 0**.
- **수동 확인(실제 Windows 11 한국어 OCR, 이 PC)**: `ocr.available() == "windows"`(프로브 0.22초) · 한글 문장이 든 PNG 첨부 → `chars 41`("브로콜리 스캔 문서 인식 테스트입니다 / 두 번째 줄. 예산 4200만원 확정") · 이미지 PDF 1쪽을 내 자료에 색인 → `status ok, chunk_count 1`, 검색 "브로콜리"·"4200만원" 모두 `스캔문서.pdf` 적중.

## 확장 1차 — 파트 C: 외부 도구(선택) 진단 (2026-12-17)

- **`core/doctor.py`**: `EXTERNAL_CLI_TOOLS`(gh·himalaya·gws·ffmpeg·pygount·claude·codex·soffice — `shutil.which`) + `EXTERNAL_PY_MODULES`(docx·pptx·openpyxl·reportlab·pdfplumber·pypdfium2·youtube_transcript_api·pygount·rapidocr — `importlib.util.find_spec`, import 안 함) 점검. 번들 kordoc·Node 는 제외.
- `local_checks` 끝에 `external_tools` 체크 추가 — 모두 있으면 `level=ok` "모두 있음", 일부 없으면 `level=warn` "설치됨 N/17 · 없음: … (최대 6개 + 외 N개)". **`ok` 는 항상 True** 라 전체 진단 `ok` 를 망치지 않음. 화면은 기존 진단 렌더러가 그대로 표시(새 화면 없음).
- **테스트**: `tests/test_doctor_tools.py` 신규 5개(부분 설치 warn·전부 설치 ok·아무것도 없어도 overall ok 유지·기존 체크 순서 유지·`/api/doctor` 응답과 렌더러). 전체 `uv run pytest -q` → **678 collected, exit 0**.

## v0.5.0 릴리스 (2026-12-17)

- **범위**: v0.5 핵심 4종(Google Gemini 무료 키 1분 시작 마법사·같은 키 안 자동 폴백 체인·첫 화면 '바로 시켜보기' 카드 4종·소개 페이지 모바일 안내) + 확장 1차 파트 A~C(KB 형식 확장, OCR, 외부 도구 진단). 지시서 `docs/plan-expansion-p1.md`, 기능 계획 `docs/plan-v0.5.md`, 릴리스 노트 `docs/RELEASE-0.5.0.md`.
- **버전·태그**: 9곳 `0.5.0` 일괄(`__init__`·`config.APP_VERSION`·`pyproject.toml`·`installer.iss` 2곳·`settings.js` 기본값 3곳) + `web/index.html` 화면 버전(`side-foot`), `?v=` 캐시 태그 전체 `20261217-v050` 통일. 랜딩 숫자 실측 반영: 내장 도구 **31개**, 세부 설정 **126개**(일반 13 · 개발자 전용 113), KB/OCR 안내 문장 추가, Setup 링크 3곳 `0.5.0`.
- **테스트**: 전체 `uv run pytest -q` → **678 collected, exit 0** (v0.5 신규 28 + 확장 1차 신규 27 = 55개 추가; 작성 시점 651 → 678).
- **산출물**:
  - onedir: `dist/Broccoli/` (154.5 MB, `Broccoli.exe` 13,490.5 KB)
  - portable zip: `dist/Broccoli-portable-0.5.0.zip` (67.4 MB · 70,621,717 바이트)
  - Setup: `dist/Broccoli-Setup-0.5.0.exe` (**49.7 MB · 52,165,723 바이트**, sha256 `6ef8c4aea11135b8fc48ab8ab9d42398eaafaf0261c2ad0663eb5f0a1c981e50`)
  - 빌드 명령: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1 -Installer` → BUILD_EXIT 0 (PyInstaller + Inno Setup 6 ISCC 성공)
- **EXE 스모크** (`BROCCOLI_TOKEN=smoke0v5`, 임시 데이터 폴더, `--no-window --port 8798`): `/api/health` 200 · `"version":"0.5.0"` · `/api/skills` 200 **40개** · `/api/doctor` 200 `external_tools` 존재(`설치됨 3/17 · 없음: …`, warn) · `ui.mode=developer` PUT 200 → `ocr.enabled=false`·`ocr.max_pages=10` PUT 200·GET 반영 확인 · `/fonts/NemoBandeut-Regular.ttf` 200(474,528바이트). 종료 후 프로세스·임시 폴더 정리.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.5.0 — 태그 `v0.5.0`, 이름 "브로, 콜리 v0.5.0", draft/pre false, 자산 1개 `Broccoli-Setup-0.5.0.exe`(52,165,723바이트), `releases/latest` 확인.
- **소개 페이지(공개 저장소 `KIMROTT/bro_coli`)**: 커밋 `6cc71e3` `landing: v0.5.0 다운로드 링크·설정 126개·도구 31개·KB 형식/OCR 안내 + 모바일 안내` (루트 `index.html` + `assets/landing.css`·`landing.js` 갱신, 앱 소스 없음). Pages 빌드 `built` · commit `6cc71e3ea7fbf50dc660a28d06c1bcce10bd72bb`. 공개 `index.html` 은 로컬 `docs/landing/index.html` 과 diff 동일.
- **라이브 검증(실측)**: `latest/download/Broccoli-Setup-0.5.0.exe` → 302 → 최종 **200**, `Content-Length: 52165723`; 내려받은 파일 sha256 == dist 파일 sha256; 라이브 HTML(`https://kimrott.github.io/bro_coli/`) — Setup 링크 href **3곳**(파일명 출현 5곳), `v0.5.0` 태그 1, `126개` 6, `31개` 2, `113개` 3, KB/OCR 문장 존재, 구 숫자(`122개`·`29개`·`0.4.0`) 0, 모바일 안내 마크업 존재; `assets/landing.js` 200(7,900바이트).
- **수동 확인(이 PC 실제 OCR)**: Windows 11 한국어 OCR 백엔드 `windows`, 한글 PNG 첨부 → 41자 저장, 스캔 PDF 1쪽 KB 색인 `ok`·검색 2건 적중("브로콜리", "4200만원").
- **남긴 것**: 설정 › 정보(개발자 모드)의 '데이터 저장' 행 문구가 아직 "스키마 v11"(표시용 문자열, 5개 테스트가 이 문자열을 단언하므로 이번 범위에서 미변경 — 실제 스키마는 v12).

## v0.5.1 릴리스 (2026-12-17) — 상단 스크롤 블러 복원

- **사용자 피드백**: 하단 입력 도크 블러는 있는데 상단 블러가 이전과 다르게 사라졌다. **원인**: v0.4.0 UI 정리(`docs/plan-v0.4-overhaul.md` 4.1)에서 `.topbar::before` 블러·`.topbar-blur` 3겹을 제거하고 `.topbar-blur { display: none !important; }` 로 막아 둔 상태였고, 가드 테스트(`test_topbar_blur_removed_and_bottom_dock_blur_kept`)가 그 상태를 고정하고 있었다(하단 `.composer-blur` 는 유지).
- **복원(`web/style.css`·`web/index.html`) — v0.4.0 직전 7차 최종형 그대로**:
  - `.topbar::before`: `height: calc(var(--topbar-h) + var(--topbar-feather))`(70px), `background: var(--topbar-veil)`(0.25), `backdrop-filter: blur(8px) saturate(1.1)`, 마스크 `to bottom black 0 → transparent 100%`, `z-index:-1`.
  - `.topbar-blur`: `position:absolute; top:0; z-index:4; height: var(--topbar-clear)`(108px); `pointer-events:none; overflow:hidden;` + `<i>` 3겹(현재 CSS 에 남아 있던 규칙 그대로: `--tb-blur` ×1.0/0.6/0.3 = 8/4.8/2.4px, 높이 `topbar-h+48`/`+22`/`topbar-h` = 104/78/56px, 같은 `to bottom` 마스크 → y=104px 에서 0).
  - `index.html` `<main>` 첫 자식으로 `<div class="topbar-blur" aria-hidden="true"><i></i><i></i><i></i></div>` 추가(툴바 z5 보다 아래 z4). `@supports not (backdrop-filter)`·`prefers-reduced-transparency` 대체 규칙(`.topbar-blur, .composer-blur { display: none; }` + 베일 불투명)은 이미 있어 그대로 동작. `--topbar-clear: 108px` 이라 첫 말풍선·화면 제목은 평소 블러 밖, 스크롤할 때만 지나간다.
- **테스트**: `tests/test_web.py` 의 `test_topbar_blur_removed_and_bottom_dock_blur_kept` → `test_scroll_edge_blur_top_and_bottom` 로 교체(상단 베일·3겹·띠·DOM 위치·대체 규칙 + 하단 블러 유지 + 상태 알약 없음 가드). `tests/test_v0_4_usability.py` 정적 가드: `topbar-blur` 미존재 → `<div class="topbar-blur"` 존재로 갱신. 전체 `uv run pytest -q` → **678 collected, exit 0**.
- **브라우저 실측(1280×900, 가짜 Gemini, 스크롤 300)**: `getComputedStyle` → 베일 `rgba(246,246,250,0.25) · blur(8px) saturate(1.1) · 70px`, 겹 `blur(8/4.8/2.4px) · 높이 104/78/56 · linear-gradient(black 0→transparent 100%)`, `.topbar-blur` `display:block · z 4 · height 108px`, `.view` padding-top 108 / bottom 84, `.composer-blur` 표시 유지. 스크린샷 육안 판정: 상단 툴바 뒤로 말풍선이 진하게→옅게 흐려지며 사라지고 제목·버튼 글자는 선명, 경계선 하드컷 없음, 하단 입력창 뒤 블러 유지. 스크린샷 `scratch/ui_topbar_blur_051.png`.
- **버전 0.5.1**: `__init__`·`config.APP_VERSION`·`pyproject.toml`·`installer.iss` 2곳·`settings.js` 기본값 3곳·`side-foot`, `?v=` 태그 전체 `20261217-v051` 통일. 랜딩: Setup 링크 3곳·파일명·태그 `0.5.1`, 모바일 안내 주석의 옛 버전 표기 제거. `docs/RELEASE-0.5.1.md` 신규.
- **산출물**: `dist/Broccoli/` 154.5 MB(`Broccoli.exe` 13,490.5 KB) · `Broccoli-portable-0.5.1.zip` 67.3 MB(70,621,388 B) · `Broccoli-Setup-0.5.1.exe` **49.7 MB(52,162,610 B, sha256 `7cb8ded9c0531ed04fea3ce1565d76914296cc3cd03b475da47958ba6198a286`)**. 빌드 `scripts\build.ps1 -Installer` → BUILD_EXIT 0.
- **EXE 스모크**(임시 데이터 폴더, `--no-window --port 8798`, 토큰 `smoke051exe`): `/api/health` 200 `"version":"0.5.1"` · `/api/skills` 40 · `/api/doctor` `external_tools` 존재 · `/` 200 에 `topbar-blur` div·`?v=20261217-v051`·`v0.5.1` 포함 · `/style.css` 200 에 복원된 `.topbar::before`·3겹 규칙·`.composer-blur` 포함 · `ui.mode=developer` PUT 200 · 폰트 200. 종료·정리.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.5.1 — `releases/latest` → `v0.5.1`, 자산 1개 `Broccoli-Setup-0.5.1.exe`(52,162,610 B), `latest/download` → 200, `Content-Length: 52162610`, 내려받은 파일 sha256 == dist sha256.
- **소개 페이지**: 공개 저장소 커밋 `1d6a7db`(다운로드 링크 `0.5.1`) → `640a064`(옛 버전 주석 제거). Pages `built` · commit `640a064`. 라이브 HTML 200: Setup 링크 href 3곳(파일명 5곳), `v0.5.1`, 구 `0.5.0` 0건, `126개`/`31개`/`113개`/KB·OCR 문장/모바일 안내 유지, 로컬 `docs/landing/index.html` 과 동일. `assets/landing.js` 200.

## v0.5.2 릴리스 (2026-12-17) — 브라우저 로그인 유지 · AI 비노출 보안 로그인 카드 · 상단 대기열 바

- **P0 브라우저 세션/Edge 안정화**: `core/browser_session.py` 신규 — CDP `Storage.getCookies`/`Storage.setCookies` 로 쿠키(세션 쿠키 포함)를 DPAPI 금고(`vault.dat`, 키 `browser.session.cookies`)에 암호화 백업·복원. 저장은 동의한 호스트(`browser.remember_hosts`)와 상위 도메인 쿠키로 한정, 동의 없으면 저장 안 함, 쿠키 값은 로그·응답·예외에 미기록(개수만). `core/browser.py` — Edge 설치 시 Chrome 대체 제거(Edge 1순위), 같은 프로필 잠금(실측 종료 코드 **21**) 해제 대기를 `_wait_profile_unlocked` 로, 시도 3회, Crashpad `settings.dat` 매직 `sdPC`·버전 7 불일치 시 `Crashpad` 폴더만 재생성(`repair_stale_crashpad`), `--disable-crash-reporter`.
- **P1 보안 로그인 카드(AI 비노출)**: `core/browser_login.py` 신규(DPAPI 금고 `browser.login.<host>` 에 아이디·비밀번호 암호화, `normalize_host`·`save_login`·`get_login`·`has_login`·`delete_login`·`saved_hosts`·`clear_all`). 도구 `browser_login_request`(카드 요청, cron/자율 목표에선 거부 → `waiting_input` + 이벤트 `browser_login`)·`browser_fill_secret(site, field)`(금고 복호화 → CDP `Input.insertText` 직접 입력, 결과엔 값 없음). `api/routes_browser.py` — `POST /api/browser/login`(비밀번호 없으면 422 "비밀번호를 입력해 주세요."), `GET /api/browser/login/status`, `POST /api/browser/remember|forget`, status 확장(`remembered_hosts`·`saved_login_hosts`·`has_saved_session`·`saved_cookie_count`), `reset` 이 로그인·기억 설정까지 삭제. 카드 제출 뒤 `note_login_consent(host)` 로 같은 턴 입력은 추가 승인 없이 허용. `web/chat.js`·`style.css` — 보안 로그인 카드(안내 문구 "입력한 비밀번호는 AI가 볼 수 없으며 내 PC에만 암호화 저장됩니다.")·동의 카드("이 사이트 로그인을 기억할까요?", 기억하기/이번만), 보고서에서 안내.
- **가드레일 3종**: ① 비밀번호 입력 뒤 화면에 남아 있는 동안 `browser_screenshot` 차단(`secret_present`)·스냅숏 비밀번호 칸 마스킹·`policy.vault_access_reason` 으로 `shell_exec`(type/copy/파이썬 win32crypt·ProtectedData·금고 키 문자열) 및 `fs_read`/`fs_search` 의 `vault.dat` 접근 모든 모드에서 거부 ② `browser_fill_secret` 은 현재 페이지 호스트 == 저장 사이트 호스트 정확 일치일 때만(서브도메인 포함 불일치 차단), 불일치 시 즉시 거부 ③ 설정 › 브라우저 **[브라우저 세션 초기화]** 버튼(문구·확인 모달 변경, 이름·쿠키·금고 로그인·기억 설정 일괄 삭제). `runner.py` 가 `SECRET_FILL_TOOLS` 에도 브라우저 정책 문맥을 넘기도록 수정(초기 누락으로 승인 카드가 뜨던 버그).
- **P2 상단 대기열 바**: `index.html` 의 `#queue-bar` 를 입력 도크에서 `<main>` 툴바 바로 아래로 이동, `style.css` 상단 오버레이(`top: calc(var(--topbar-h) + 6px)`, z 6, 표준 표면). `chat.js` `renderQueueBar` 재작성 — "대기 중인 요청 N건", 접기/펼치기(caret-down 회전), 펼치면 순번 배지·내용 미리보기(80자)·개별 [취소]·[모두 취소], 0건/비대화 화면에서 숨김. 기존 `enqueueCurrent`·`dispatchQueue`(완료 시 다음 요청 자동 실행) 유지, `app.js` 가 비대화 화면에서 바를 숨김.
- **테스트**: 신규 22개 — `tests/test_browser_session.py` 8, `tests/test_browser_login.py` 9(카드 API 값 비노출·금고 평문 없음·DB 덤프 평문 없음·도메인 불일치·스크린숏 차단·이동 후 캡처 허용·정책·실행기 통합·정적 가드), `tests/test_v0_5_2_queue_bar.py` 5. 기존 가드 갱신: `test_tools.py` ALL_NAMES 33개, `test_m5_3_hwpx.py` 33, `test_m5_2_browser.py` 도구 33개·버전 0.5.2·세션 초기화 문구, `test_v0_2_features.py` "대기 중인 요청", `test_audit_fixes.py` v0.5.2/v052. 전체 `uv run pytest -q` → **700 collected, exit 0**.
- **라이브 UI 검증(로컬 앱 + 가짜 LLM + 가짜 브라우저 페이지)**: 첫 메시지 → `browser_open` → 보안 로그인 카드(제목 "보안 로그인", 사이트 `mail.naver.com · 네이버 메일`, 아이디·비밀번호 칸, 안내 문구 정확히 표시) → 테스트 값 입력·저장 → AI 관찰 "로그인 정보를 안전하게 저장했어요 (AI 비노출)" → `browser_fill_secret` 아이디·비밀번호 2단계가 승인 카드 없이 실행 → 동의 카드 → [기억하기] → `/api/browser/status` `remembered_hosts ["mail.naver.com"]`, `saved_login_hosts ["mail.naver.com"]`. 금고 `vault.dat` 840 B 평문 없음, `fake_state.json` 평문 없음, `secret_inputs` 해시 2건 일치, DB 전 테이블 평문 없음. 대기열 바: 작업 중 2건 추가 → 상단 y=62px "대기 중인 요청 2건" 펼침(순번 1·2, 내용, 취소) → [취소] → 0건이면 숨김 → 첫 요청 완료 후 다음 요청 자동 실행·바 소멸. 스크린샷 육안 판정 통과(펼친 바 읽기 쉬움·겹침 없음).
- **버전 0.5.2**: `__init__`·`config.APP_VERSION`·`pyproject.toml`·`installer.iss` 2곳·`settings.js` 기본값 4곳·`side-foot`(10곳), `?v=` 태그 전체 `20261217-v052` 통일. 랜딩: Setup 링크 3곳·파일명·태그 `0.5.2`, 크기 문구 49.8 MB, 02 브라우저 절에 보안 로그인 카드·로그인 기억 동의 불릿 2개와 새 도구 칩 추가. `docs/RELEASE-0.5.2.md` 신규.
- **산출물**: `dist/Broccoli/` 158 MB(`Broccoli.exe` 13,843,951 B) · `Broccoli-portable-0.5.2.zip` 70,655,196 B · `Broccoli-Setup-0.5.2.exe` **52,191,044 B(49.8 MB), sha256 `3d5d125b6656625ef4452d8094c830565c41993b94c33a33ddea3cb1eefb7e76`**. 빌드 `scripts\build.ps1 -Installer` → BUILD_EXIT 0.
- **EXE 스모크**(임시 데이터 폴더, `--no-window --no-browser --port 8798`, 토큰 `smoke052exe`): `/api/health` `0.5.2` · 스킬 40 · `/api/doctor` `external_tools` · `/` 에 `queue-bar` div·`v0.5.2`·`?v=20261217-v052` · `/chat.js` 에 보안 로그인 카드·안내 문구·동의 카드·대기열 바 · `/style.css` 에 상단 블러·대기열 절대배치·`.login-guard` · `/settings.js` 에 "브라우저 세션 초기화" · `/api/browser/login` 비밀번호 누락 422 → 정상 200 → status `saved_login_hosts ["mail.naver.com"]` · 설정 PUT 200 · 폰트 200(474,528 B). 종료 확인(8798 LISTEN 없음).
- **정직 기록(미확인)**: 보안 로그인 카드의 실제 Edge + 실제 외부 로그인 사이트 입력은 자격증명 없이 확인하지 못해 가짜 브라우저 페이지로 검증함. Edge 기동 안정화는 P0 실측(종료 코드 21, Crashpad 매직 `sdPC`·버전 7) 근거이며 이번 라운드에서 실제 Edge 헤드리스 재실행 실측은 다시 하지 않음.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.5.2 — `releases/latest` → `v0.5.2`(draft/pre false), 자산 1개 `Broccoli-Setup-0.5.2.exe`(52,191,044 B), `latest/download` GET 200·52,191,044 B·sha256 `3d5d125b6656625ef4452d8094c830565c41993b94c33a33ddea3cb1eefb7e76` == dist 파일. 소스 커밋 `212d9ae`(이후 `0dc9787` 랜딩 문서).
- **소개 페이지(공개 저장소 `KIMROTT/bro_coli`)**: 커밋 `8a21889`(landing: v0.5.2 다운로드 링크·보안 로그인 카드/로그인 기억 안내) → `4dba83c`(내장 도구 33개). Pages `built` @ `4dba83c`. 라이브 HTML 200(54,608 B) 로컬과 정규화 동일: Setup 링크 3곳(파일명 5), `v0.5.2` 1, `49.8 MB` 1, `33개` 2(구 `31개` 0), `126개` 6, 새 불릿 2개·`browser_fill_secret`/`browser_login_request` 칩·모바일 안내 유지, 구 `0.5.1`/`49.7` 0건. `assets/landing.js` 200(7,900 B)·`landing.css` 200(34,244 B).

## v0.5.3 릴리스 (2026-12-18) — 입력창 위 대기열 바 · 상황별 알림 · SOUL 프리셋 4종 · 인앱 원클릭 자동 업데이트

- **대기열 바를 입력창 바로 위로**: `index.html` 의 `#queue-bar` 를 `<form class="composer">` 안(입력창 위)으로 이동. `style.css` `.queue-bar` 는 입력창과 같은 폭·좌우 정렬의 얇은 바(접힘 36px), 펼치면 아래(입력창)는 고정된 채 위로만 자란다(0.15초). `.view` 아래 여백과 토스트 `bottom` 을 `--queue-bar-h` 로 보정해 '답변 작성 중…' 표시·토스트·첨부 칩·단축어 팝오버·자율 목표 줄이 바와 겹치지 않는다. 0건·비대화 화면에서는 숨김(`body.has-queue`·`--queue-bar-h` 해제). `tests/test_v0_5_2_queue_bar.py` → `tests/test_v0_5_3_queue_bar.py`(6).
- **예약 완료 알림 반복 버그 수정**: `runner._finish` 가 `cron_info` 가 있으면 무조건 `_toast.show("done", "예약 작업이 끝났어요.")` 를 보내던 것을 제거. `cron.on_run_finished` 가 이번 호출에서 `cron_runs` 를 새로 닫았을 때(조건부 UPDATE rowcount 1 → `closed`)만 신규 `_notify_cron_finished` 가 1회 알림(존재하는 예약과 JOIN, kind `cron`/`cron_failed`/`cron_canceled`, nav `{view:"cron", job_id, run_id, session_id}`). `done` 이벤트의 `cron: True` 로 예약 실행에선 대화 화면 완료 토스트 생략. `cron.reconcile_startup` 이 예약이 사라진 고아 `cron_runs` 정리, `cron.tick` 은 `_claim_next`(next_run_at 조건부 CAS)로 선점한 인스턴스만 실행. 실측: `%LOCALAPPDATA%\Broccoli` 에 `cron_jobs` 0·`cron_runs` 0(미등록 예약 기록 없음).
- **상황별 알림 다양화**: `toast.compose` — 일반 완료('작업 완료'+마지막 답변 한 줄 요약), 예약 완료/실패/중단('예약 작업 완료/확인 필요/중단'+예약 이름), 승인('승인이 필요해요!'+도구명·요약), 입력('정보를 입력해 주세요!'+ask_user 질문 또는 '보안 로그인 · 사이트 — 로그인이 필요해요'), 오류('작업에 문제가 생겼어요'+사유), 중단('작업이 중단됐어요'). `chat.js` `desktopToastOnce(key, kind, detail, nav, name)` 로 중복 방지, 보고 있는 대상이면 생략(`viewingNavTarget`+`document.hasFocus()`). 신규 `core/presence.py` + `POST /api/system/presence` + `app.js reportPresence`(10초 하트비트·30초 TTL)로 백엔드 예약 알림은 `presence.is_viewing(session_id)` 면 생략. 알림 클릭 → 해당 대화방/예약 화면으로 이동. 아이콘 없는 텍스트 토스트 유지.
- **SOUL.md 프리셋 4종 + 직접 입력**: `secretary`(정중한 비서체·기본값) · `friend`(친근한 친구 반말) · `concise`(간결한 실무형) · `easy`(친절한 쉬운 설명·신규) · `custom`(직접 입력). `core/prompts.py` 본문 4종 지시서 원문 그대로, 카드 설명 갱신, 온보딩 기본 말투는 `default_preset`(secretary). 기본 SOUL.md 613자.
- **인앱 원클릭 자동 업데이트**: `api/routes_updates.py` 재작성 — `GET /api/updates`(캐시) · `POST /api/updates/check`(force) · `POST /api/updates/download`(`%TEMP%\broccoli-update` 로 내려받아 SHA-256 대조, 불일치 시 파일 삭제) · `POST /api/updates/install`(도우미 `broccoli-update-helper.ps1` 숨김·분리 실행 후 앱 종료 — `app.py` `set_exit_hook`). `core/updates.py` `build_helper_script` — 실행 중 `Broccoli.exe` 종료 → `Broccoli-Setup-*.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS /FORCECLOSEAPPLICATIONS /DIR="<현재 EXE 폴더>"` → 임시 설치 파일·스크립트 삭제 → 새 `Broccoli.exe` 실행(설치 실패 시 기존 EXE 재실행). `settings.js` `#m37-upd-install` [지금 업데이트](`can_self_update` 일 때만)·확인 대화상자·진행 문구. SHA-256 출처: GitHub 자산 `digest` → `.exe.sha256`/`SHA256SUMS.txt` 자산 → 릴리스 노트 hex. `packaging/installer.iss` `[InstallDelete]` `{app}\_internal` 정리(데이터 폴더 비포함, `[UninstallDelete]` 없음).
- **테스트**: 신규 `tests/test_v0_5_3_notifications.py` 17 · `tests/test_v0_5_3_auto_update.py` 12(1개는 `BROCCOLI_TEST_SETUP_EXE` 필요) · `tests/test_v0_5_3_queue_bar.py` 6 · `tests/test_soul.py` 5. 전체 `uv run pytest -q` → **730 passed, 1 skipped**. 실제 설치 파일 테스트(`BROCCOLI_TEST_SETUP_EXE=dist\Broccoli-Setup-0.5.3.exe … -k real_installer`) → 1 passed(이전 전용 `_internal\old-only.txt` 제거·새 EXE 덮어쓰기, 같은 폴더 옆 데이터 폴더 `broccoli.db`·`SOUL.md`·`MEMORY.md`·`vault.dat` SHA-256 바이트 동일).
- **원클릭 E2E**(동결 EXE 사본 + 로컬 HTTP 자산 서버 + DB 캐시에 가짜 'v9.9.9'): [지금 업데이트] 표시 → 클릭 → 확인 → 다운로드·SHA-256 일치 → '설치 도우미를 실행했어요' → 앱 종료(pid 20772) → 도우미 로그 `install start 00:54:10` / `install exit=0 00:54:14` / `start new app …\install\Broccoli.exe`(00:54:14, pid 17012) → `/api/health` 0.5.3 · 8801 응답. `_internal\old-only.txt` 제거, `%TEMP%\broccoli-update` 설치 파일·ps1 삭제(로그만), 데이터 `SOUL.md`·`MEMORY.md`·`vault.dat` SHA-256 동일, DB '보존 확인 대화' 2메시지·`soul_preset=concise` 유지(임시 설치는 `unins000.exe /VERYSILENT` 로 정리).
- **라이브 UI 검증**(1280×900, 로컬 앱 + 가짜 LLM): 대기열 2건 → 접힘 바 y 787~823(36px, 입력창 y 830 바로 위) · 펼침 y 686~823(138px, 입력창 고정) · '답변 작성 중…'·토스트가 바 위로 이동 · 개별/모두 취소 · 화면 전환 · 900×640 무넘침. 스크린샷 육안 판정 통과.
- **산출물**: `dist/Broccoli-Setup-0.5.3.exe` **52,220,611 B(49.8 MB), sha256 `c9eeb5945f5dc4f7c94ba6be2b97f30d6d59965b7685f7e7a662296bbf216ca6`** · `Broccoli-Setup-0.5.3.exe.sha256` 자산 · `Broccoli-portable-0.5.3.zip` 70,680,216 B(sha256 `ea51a9167314885754dee41ce365c42a05dd9bbe3da9bcd3085f268d017b4622`) · `dist/Broccoli/Broccoli.exe` 13,867,146 B. `scripts\build.ps1 -Installer` → BUILD_EXIT 0(2회차: 도우미 `/DIR=` 반영).
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.5.3 — `releases/latest` → `v0.5.3`, 자산 `Broccoli-Setup-0.5.3.exe`(digest `sha256:c9eeb594…`, 52,220,611 B) + `Broccoli-Setup-0.5.3.exe.sha256`(91 B). 소스 커밋 `cbdcd24`(release) → `bf15cee`(docs).
- **소개 페이지(공개 저장소 `KIMROTT/bro_coli`)**: 커밋 `28e5bd7`(landing: v0.5.3 다운로드 3곳·태그·파일명·[지금 업데이트]·프리셋 4종·대기열 바·상황별 알림 문구).
- **라이브 확인**: `releases/latest` → `v0.5.3`(자산 `Broccoli-Setup-0.5.3.exe` 52,220,611 B, digest `sha256:c9eeb594…` + `Broccoli-Setup-0.5.3.exe.sha256` 91 B). `releases/latest/download/Broccoli-Setup-0.5.3.exe` GET 200·52,220,611 B·sha256 `c9eeb594…` == dist, `.sha256` 자산 내용 일치. Pages `built` @ `28e5bd7` — 라이브 HTML 200(55,746 B) 로컬과 정규화 동일(`v0.5.3` 1 · `Broccoli-Setup-0.5.3.exe` 5 · `0.5.2` 0 · `49.8 MB` 1 · `지금 업데이트` 3 · 새 불릿 3개), `assets/landing.css` 200(34,244 B)·`landing.js` 200(7,900 B)·`teaser-poster.jpg` 200(55,910 B).
## v0.5.4 릴리스 (2026-12-18) — browser_open Edge exit 0 근본 수정 · 기본 브라우저 설정 · 대화 다이얼로그 UX · 자동 정리

- **browser_open 재발 근본 원인(실측)**: live 앱 프로세스가 부모로부터 `__COMPAT_LAYER=DetectorsAppHealth` 를 상속 → `msedge.exe` 에 그대로 전파되면 Windows 호환성 계층이 적용되어 0.2초 만에 exit 0(CDP 포트 안 열림). 잠금 파일·프로세스 0개 상태에서 `Default`·`Crashpad` 만 갱신되는 증상과 일치. 앱 argv 그대로 터미널 실행은 정상(0.27s CDP), PEB 환경 블록 덤프 후 변수 하나씩 제거로 단일 원인 확정. PyInstaller `--windowed` 프로브에서도 동일.
- **수정**: `main()` 첫 줄 `_drop_inherited_compat_layer()`(DetectorsAppHealth 토큰만 제거) + `browser_child_env()`(`__COMPAT_LAYER`·`CHROME_CRASHPAD_PIPE_NAME`·`CHROME_HEADLESS`·`CHROME_DESKTOP`·`CHROME_RESTART` 제거한 env 를 Popen 에 전달). 기존 자가 복구(잠금 파일·프로필 프로세스 정리 → exit 0 핸드오프 시 `profile-fresh-*` 로 Edge 1회 재시도 → 복구 불가일 때만 Chrome 폴백) 유지.
- **기본 브라우저 설정** `browser.default_browser`(edge|chrome, 기본 edge): `detect_browser(preferred)`, `BrowserManager._preferred_browser()`(app_settings 직접 읽기), `/api/settings` 422 검증, 설정 › 브라우저 세그먼트(`#set-default-browser`, 설치 상태 표시). 설정 127개(일반 14 · 개발자 113).
- **대화 내보내기 [다른 이름으로 저장]**: `/api/sessions/{id}/export?format=md`(JSON) → `window.pywebview.api.save_markdown_file`(pywebview SAVE_DIALOG, WinForms UI 스레드 BeginInvoke, `newline=""`, `.md` 강제, 취소 시 무저장) → 대화상자를 못 쓰는 환경에서는 기존 다운로드 폴백. **내 자료 폴더/허용 폴더 [폴더 찾기]**(FOLDER_DIALOG).
- **내 자료 정리**: 의미 검색(임베딩) 옵션을 설정 › 개발자 모드(내 자료 그룹)로 이동, kb.js 단순화. **시작 시 백그라운드 청소**(`background_cleanup_enabled`, 7일 이상 temp/cache/.trash/profile-fresh-*·오래된 로그, 실패해도 시작 안 막음).
- **스킬 정리**: `LEGACY_AUTO_SKILLS=("browser_open-실패-원인-진단",)` 퇴역(source=auto 만, `.trash/` 이동), HARD_RULES·reflection 금지 문구.
- **검증**: 테스트 **752개 통과 · 1개 스킵**(753 수집; `-q` 중복으로 요약 줄은 생략 — 0 F · 1 s · PYTEST_EXIT=0). `BROCCOLI_TEST_SETUP_EXE=dist/Broccoli-Setup-0.5.4.exe` 실제 설치 덮어쓰기·데이터 보존 테스트 통과. 오염 환경 소스 검증: Edge 0.68s CDP(port 53200) → youtube.com navigate 2.49s title YouTube → PNG 20,272B(육안 YouTube 홈). 동결 EXE E2E(오염 env 상속, `--no-window`, 새 데이터 폴더): health 0.5.4(0.6s), EXE 프로세스 env 에 `__COMPAT_LAYER` 없음, `browser_open(youtube)`+`browser_screenshot` ok(5.2s, msedge.exe 18개), 캡처 PNG 20,149B 육안 YouTube 홈 렌더링. `/api/updates/check`(0.5.3 로 가정) → latest 0.5.4 · has_update True · asset 52,238,831B · sha `cda9efa0…`.
- **라이브 데이터 정리**: `%LOCALAPPDATA%\Broccoli\skills\browser_open-실패-원인-진단.md` → `.trash/20261218T015327_…md` 이동, skills 행 삭제 확인.
- **산출물**: `dist/Broccoli-Setup-0.5.4.exe` **52,238,831 B(49.8 MB), sha256 `cda9efa0cc5e2b4e69f7726d506be944ce47f22c1092a590ee887632ea7af531`** · `Broccoli-Setup-0.5.4.exe.sha256` 91 B · `Broccoli-portable-0.5.4.zip` 70,694,652 B(sha256 `2c2f63b81a43b9d20483f78f5bc293fbe2c7003d4816fcbaf0e71ef95ed88a9f`) · `dist/Broccoli/Broccoli.exe` 13,882,963 B.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.5.4 — `releases/latest` → `v0.5.4`, 자산 digest `sha256:cda9efa0…`(52,238,831 B) + `.sha256`(91 B). `releases/latest/download/Broccoli-Setup-0.5.4.exe` GET 200 · 52,238,831 B · sha256 `cda9efa0…` == dist.
- **소개 페이지(공개 저장소 `KIMROTT/bro_coli`)**: 커밋 `53476b0` — v0.5.4 다운로드 5곳·태그·127개(일반 14)·기본 브라우저/자가 복구·[다른 이름으로 저장]/[폴더 찾기]·7일 자동 정리 문구, landing.css "45초" 주석 동기화. **라이브 확인**: Pages `built` @ `53476b0` — HTML 200(56,623 B) 로컬과 정규화 동일(`v0.5.4` 1 · `Broccoli-Setup-0.5.4.exe` 5 · `0.5.3` 0 · `126개` 0 · `49.8 MB` 1 · `지금 업데이트` 3), `assets/landing.css` 200(34,244 B) · `landing.js` 200(7,900 B) · `teaser-poster.jpg` 200(54,390 B).
- **로컬 커밋**: `c9767f7`(release v0.5.4) + 이 문서 커밋.

## v0.5.5 릴리스 (2026-12-18) — 온보딩·승인 카드 UX 대개편 · 채팅 첨부 한글(.hwpx) · 성능·토큰 효율

- **UX 대개편(첫 실행 감사 1~5위)**: 온보딩을 Google 계정 무료 시작 중심 단일 화면으로 축소(모드·말투·폴더·저장 방식 기본값 자동 세팅 후 설정 위임, 모달 위 모달 제거·단일 `1/3~3/3` 번호). 미연결 상태 전송 시 연결 마법사 + 연결 후 방금 문장 자동 전송(서버 `no_model` 코드 + `[무료로 AI 연결하기]`), 키 미입력 시 `[다음]` 비활성. `.modal-foot` sticky 고정, `loadSettings()` 완료 후 화면 전환·배너 동기화. 승인 카드 자연어 질문·짧은 파일명/경로·동작 버튼 이름, 원시 JSON·요청 해시·도구명은 고급 승인 옵션 안(옵션 없으면 숨김), 자동 취소 안내 문장화. 스마트 모드 실제 동작을 문구와 일치(허용 폴더 안 정리 이동만 자동, 새로 쓰기·삭제·외부 전송은 승인 카드; `SMART_AUTO_WRITE_TOOLS`, 보조 판정 대상에서 쓰기 제외).
- **채팅 첨부 `.hwpx`**: 파일 선택창·분류·추출에 HWPX 추가(kordoc `hwpx_engine.extract`로 문단·표 텍스트, `[첨부 파일]` 블록에 원본 경로 안내 → `hwpx_read`/`hwpx_fill` 연결). 구형 `.hwp`는 임시 변환 후 변환 안내, 형식 불량은 422.
- **성능·토큰 효율 Step 1~3**: `docs/plan-v0.5.5-perf.md` 그대로 적용. 프롬프트 정적/동적 분리 + Anthropic `system` 캐시 블록·`max_tokens` 8192·캐시 usage 계측, httpx 공유 keep-alive(+h2 HTTP/2), 러너 큐 즉시 전달·취소 워치독·`edit_interval` 0.12s·SSE 50ms·증분 파서(`partial_respond_delta`), 500자 초과 도구 인자 컨텍스트 요약(DB 원본 유지), 기억/스킬 추출 게이트(인사 스킵·도구 3회+신호), 압축 1회 재시도, KB 임베딩 FTS 3히트 미만 게이트. JSON 플래너 구조 유지.
- **랜딩/숫자 정리**: OpenRouter 제거, 6단계 마법사 설명 → 한 화면 Google 무료 시작, 127개 설정·33도구·40스킬·50.4 MB 실제 값 일치.
- **로컬 커밋**: `eee7230`(Step 1) · `55bb1ba`(Step 2) · `0b8a65e`(.hwpx 첨부) · `d4c1a7a`(Step 3) · `47549b4`(UX 대개편) + 릴리스 문서 커밋.
- **검증**: 전체 테스트 **768 passed · 1 skipped**. 동결 EXE 스모크: `/api/health` 0.5.5, `/onboarding.js` 새 화면 제공, `.hwpx` 첨부 `201`(25자 추출).
- **산출물**: `dist/Broccoli-Setup-0.5.5.exe` **52,851,593 B(50.4 MB), sha256 `47cdbe04566923f43981089a998d271ee2e6c8c6a27f606920c96d74c7dfb6d6`** · `.sha256` 91 B · `Broccoli-portable-0.5.5.zip` 71,326,219 B(68.0 MB) · `dist/Broccoli/Broccoli.exe` 14,397,944 B.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.5.5 — `releases/latest` → `v0.5.5`, 자산 digest `sha256:47cdbe04…`(52,851,593 B) + `.sha256`(91 B). `releases/latest/download/Broccoli-Setup-0.5.5.exe` GET 200 · 52,851,593 B · sha256 `47cdbe04…` == dist.
- **소개 페이지(공개 저장소 `KIMROTT/bro_coli`)**: 커밋 `adfda31` — v0.5.5 다운로드 5곳·태그·50.4 MB·한 화면 Google 무료 시작·스마트 모드 문구·OpenRouter 제거·hwpx 첨부. **라이브 확인**: Pages `built` @ `adfda31` — HTML 200(57,037 B) 로컬과 정규화 동일(`v0.5.5` 1 · `Broccoli-Setup-0.5.5.exe` 5 · `0.5.4` 0 · `50.4 MB` 1 · `127개` 6 · `OpenRouter` 0).
- **로컬 커밋**: `fbbf2b7`(release 문서) + 이 문서 커밋.

## v0.5.6 패치 (2026-12-18) — 승인 카드·이벤트 렌더링·경과 시간 버그 수정

- **승인 버튼 즉시 잠금/닫힘·멱등 승인**: `lockCard()`가 클릭 순간 모든 버튼·입력(체크박스 포함)을 disabled + `.approval-card.locked`(`pointer-events:none`)로 잠금. 성공 응답 즉시 `card.remove()`하고 도구 칩에 `승인됐어요` 배지를 승인 ID 당 1회(`approvalBadgeShown`)만 표시. `decide_run_approval`은 approval 레코드가 이미 `approved`/`rejected`면 `200 {"ok":true,"already_handled":true,"decision":…}`로 멱등 응답하고 안내 이벤트를 다시 쌓지 않음(동시 클릭 패자도 동일; `expired`는 409 유지). 실행 상세에 `approval_decisions` 맵 추가 → 방 재접속 시 처리된 승인 카드 replay 차단, 프론트는 409 문구를 노트로 쌓지 않음. 일시 오류 시 카드 잠금 해제.
- **승인 카드 즉시 표시 + 자동 스크롤**: runner가 approval/question/browser_login/browser_takeover 이벤트를 상태(`waiting_approval`/`waiting_input`) 전환보다 먼저 커밋(SSE가 이벤트 전에 스트림을 닫던 경쟁 제거), `/events` 폴링 50ms→20ms. `showApprovalCard`는 `requestAnimationFrame` + `setTimeout 0`으로 맨 아래 자동 스크롤, `[취소]` 포커스는 `focus({ preventScroll: true })`.
- **도구 단계·배지 중복 제거(이벤트 ID)**: SSE 리스너가 `lastEventId`로 중복 이벤트를 무시(`seenEventIds`)하고 eventId를 `handleEvent`로 전달. step 칩 키를 `run:step:step_no:이벤트ID`로 통일(재생 API `event_id`와 동일 키 → 재생+실시간 중복 방지), skill_used 키에도 이벤트 ID 포함, 평면(`grouping` off)·재생 칩도 `data-ev-key` 중복 시 건너뜀.
- **경과 시간 `started_at` 기준**: `/api/runs/{id}`에 `started_at`(= `runs.started_at or created_at`, ISO +09:00) 추가. 프론트 `parseStartedAt(st)`로 방을 다시 열 때 `run.startedAt`·`live.started` 복원, `setLive`/`showTyping`은 `live.started`가 0일 때만 시작 시각 설정(상태 전환·화면 전환으로 0초 리셋 제거), 완료·실패·중지 실행을 열면 `hideTyping(); clearLive(); setBusy(false)`로 작성 중 표시 제거.
- **버전**: pyproject/`__init__`/`config.APP_VERSION`/`installer.iss`/landing 다운로드 링크 0.5.6.
- **로컬 커밋**: `cec71cb`(fix 코드) + 릴리스 문서 커밋.
- **한글 양식 채우기 기본 규칙(번들 v7)**: `hwpx-docs` 스킬에 `## 양식 채우기 기본 규칙 (항상 지킨다)` 추가 — ① 원본 표 칸 기존 글자 수·줄 수 분량 파악 후 넘기지 않게 조절, 너비·여백 조정 불가 시 문장 간결화, 사용자 분량 확대 요청·페이지 맞춤으로 핵심/가독성 손상 예외 시 페이지 증가 허용 ② 불필요한 빈 줄·연속 공백·어색한 강제 줄바꿈 정리 ③ `hwpx_fill` 뒤 `hwpx_read` 전체 재읽기로 옛 지명·기관명·날짜 등 옛 값·누락 칸 0개 검증·보고 및 문제 칸 같은 output 덮어쓰기 재검증. 절차 A 2·3·5·6단계와 `HARD_RULES`에도 반영, `build/check_skills_bundle.py` v7, 매니페스트 재생성(번들 40개·동봉 86파일).
- **검증**: 전체 테스트 **779 passed · 1 skipped**. 밴들 검사기 `RESULT OK (40개·v7·86파일)`. 동결 EXE 스모크: `/api/health` 0.5.6, `/chat.js`에 2FA 대기·replay 필터·승인 카드 가드, `/` 자산 `20261218-v056`·`v0.5.6`, `/settings.js` `v0.5.6`, `/style.css` `.approval-card.locked`, 설치 폴더 `_internal/broccoli/skills_bundled/hwpx-docs.md`에 새 규칙·매니페스트 v7 포함.
- **산출물**: `dist/Broccoli-Setup-0.5.6.exe` **52,860,004 B(50.4 MB), sha256 `044a4b06c3a9f0068291f713a8f88cd7acdfb87f6c8dbb6e4e135a08e15fe6ec`** · `.sha256` 91 B · `Broccoli-portable-0.5.6.zip` 71,336,920 B(68.0 MB) · `dist/Broccoli/Broccoli.exe` 14,404,130 B.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.5.6 — `releases/latest` → `v0.5.6`, 자산 digest `sha256:044a4b06…`(52,860,004 B) + `.sha256`(91 B). `releases/latest/download/Broccoli-Setup-0.5.6.exe` GET 200 · 52,860,004 B · sha256 `044a4b06…` == dist.
- **소개 페이지(공개 저장소 `KIMROTT/bro_coli`)**: 커밋 `0d1622c` — v0.5.6 다운로드 링크·태그·파일명 갱신. **라이브 확인**: Pages `built` @ `0d1622c` — HTML 200(40,214 B) 로컬과 동일(`v0.5.6` 1 · `Broccoli-Setup-0.5.6.exe` 5 · `v0.5.5` 0 · `50.4 MB` 1).
- **휴대폰 2단계 인증 대기·조작 카드 replay·브라우저 명시**: `tools/browser.py`에 2FA 페이지 판별(`is_two_factor_wait_page`, `TWO_FACTOR_WAIT_TEXT`)과 세션 유지 takeover(`kind=browser_takeover_2fa`, 헤드리스→헤드풀 전환 없음, 동일 사이트 browser_open 차단), runner가 이벤트에 `kind`·`two_factor` 기록·`pending_question` 문장형, `/input`에서 2FA 관찰 문구, chat.js `takeover-2fa` 대기 카드(`인증 완료 · 계속 진행`). `/api/runs/{id}`에 `last_event_id`·`pending_input_event_id`·`pending_input_kind` 추가 + chat.js `isReplayedInputCard`·`handledInputCards`로 지난 조작 요청 카드 replay 차단. `core/browser.py` `normalize_browser_choice`·`ensure(browser=)`·`_launch(preferred=)`로 기존 Edge가 떠 있어도 Chrome 명시 시 전환, `browser_open`에 `browser` enum 추가, HARD_RULES·도구 설명 갱신. 웹 자산 버전 `v056`·푸터/설정 v0.5.6.
- **로컬 커밋**: `cec71cb`(fix) · `4bf1d21`(hwpx-docs 양식 채우기 규칙·번들 v7) · `0f5a96c`(2FA 대기·카드 replay·명시 브라우저) · `7ea2756`(release 문서) + 문서 커밋.
- **Release 자산 교체 확인**: `v0.5.6` 자산 재업로드 후 digest `sha256:044a4b06…`(52,860,004 B) + `.sha256`(91 B), 릴리스 본문에 2FA·양식 규칙 포함. `releases/latest/download/Broccoli-Setup-0.5.6.exe` GET 200 · 52,860,004 B · sha256 `044a4b06…` == dist. 소개 페이지 라이브 HTML 로컬과 동일(40,214 B).

## v0.5.7 — 보안 패치 (2026-12-18)

- **점검**: 보안 점검 보고서 [`docs/SECURITY-AUDIT-2026-12-18.md`](SECURITY-AUDIT-2026-12-18.md) — bandit(25,302 LOC) High 2·Medium 33·Low 192(실질 취약점 0), pip-audit 64 패키지 CVE 0, 모의 침투 4종(API 접근 제어 정상 / 허용 폴더 정션 탈출 High / 금고 정상·마스킹 커버리지 부족 Medium / 숫자형 IPv4 SSRF High·프롬프트 인젝션 Medium).
- **H-1 브라우저 SSRF 우회 차단**: `core/web_policy.py` 에 WHATWG IPv4 파서(`whatwg_ipv4`) 추가 — `127.1`·`2130706433`·`0x7f000001`·`0177.0.0.1`·`0` 을 브라우저와 같은 규칙으로 해석해 사설·루프백·링크로컬·CGNAT(`100.64.0.0/10`)이면 차단. authority 백슬래시·`%`·제어문자 호스트·숫자로 끝나는 비정상 호스트 거부. `BrowserManager.discard_blocked_page`(정책 위반 문서 즉시 `about:blank` 로 폐기) + `browser_read`/`browser_screenshot` 현재 페이지 재검사(`_ensure_current_page_allowed`).
- **H-2 정션 탈출 차단**: `tools/fs.py` 에 `sensitive_path_reason`·`_entry_is_link`(is_symlink+is_junction)·`iter_files_safe`(scandir 기반, 링크·정션·민감 경로 건너뛰고 resolve 결과가 허용 루트 안인지 재확인) 추가 → `fs_search`·`fs_large_files`·`fs_plan_organize` 적용, `core/kb.py:_scan_files` 도 정션 폴더·폴더 밖 파일 제외.
- **M-1 GET 반출 가드**: `core/policy.py` `untrusted_read_taint`·`outbound_exfil_reason` — 이번 실행에서 외부 콘텐츠(fetch_url·web_search·browser_*·http_request)를 읽은 뒤 나가는 `http_request`/`fetch_url` GET 의 쿼리 파라미터에 데이터(긴 문장·`변수=값`·64자 이상·16진/B64 덩어리·문장부호·키/토큰 모양)가 실린 경우에만 승인 카드(정상 날씨·뉴스·검색은 그대로, 인증 파라미터 이름은 제외). `runner._run_external_taint` 로 실행별 taint 계산, `smart_judge_eligible` 에서 제외.
- **M-2 마스킹 확장**: `secrets/redact.py` 에 GitHub/AWS/Stripe/HF/NVIDIA/Slack/OpenRouter/xAI/JWT/Basic/password=·client_secret=·Cookie/URL 자격증명 패턴 추가, `redact_obj` 키 이름 기반 마스킹(`password`·`api_key`·`access_token`·`authorization`·`cookie` 등, `prompt_tokens`·`has_key`·`last4` 는 유지).
- **M-3 민감 경로 보호**: `.ssh`·`.gnupg`·`.aws`·`.azure`·`.kube`·`.docker`·`.password-store`·`.1password` 폴더와 `.env`·`.env.*`·`.netrc`·`.npmrc`·`.pypirc`·`.pgpass`·`.git-credentials`·`.htpasswd`·`credentials`·`id_rsa*`·`id_ed25519*`·`vault.dat`·`*.pem`·`*.key`·`*.pfx`·`*.p12`·`*.jks`·`*.keystore`·`*.kdbx`·`*.ppk`·`*.p8` 는 파일 도구·검색·정리 계획·KB 색인에서 제외. 허용 폴더 기본값(사용자 홈)은 유지.
- **P2 Low 묶음**: Host 헤더 검증(127.0.0.1·localhost·::1 외 403) + 보안 응답 헤더(nosniff·X-Frame-Options DENY·Referrer-Policy no-referrer·COOP·CSP), `/api/system/open` 실행·스크립트·바로가기 확장자 403, `shell_exec` 하드 블록 보강(파이프 뒤 삭제·`iex`/`iwr`·서비스/보안 설정·`reg add`·`icacls`/`takeown`·`vssadmin`·시스템 폴더 쓰기·`.ssh`/`id_rsa`/`vault.dat`/`.env` 읽기·복사), SHA-1 `usedforsecurity=False`.
- **테스트**: 신규 `tests/test_v0_5_7_security.py` 16개. 전체 **795 passed · 1 skipped**. 기존 테스트 중 Host 검증 도입에 맞춰 TestClient 들에 `base_url="http://127.0.0.1"` 지정, 마스킹·URL 가드·차단 문서 폐기 기대값 갱신.
- **실측 재검증**: URL 정책 60종 중 54 차단(나머지 6 = 정상 주소 3 + userinfo 호스트가 `evil.example` 인 2 + 단일 라벨 `intranet` 1), 실제 Edge 로 숫자형 IPv4 5종 차단·로컬 히트 0·차단 뒤 `browser_read` 빈 about:blank. 정션 3종 탈출 0건.
- **버전**: pyproject/`__init__`/`config.APP_VERSION`/`installer.iss`/web 자산(`20261218-v057`, 사이드바·설정 v0.5.7)/landing 다운로드 링크 0.5.7.
- **동결 EXE 스모크**: `/api/health` 0.5.7, 보안 헤더 4종, `Host: evil.example` 403, 무토큰 401, Edge 헤드리스 DOM 에 사이드바 `v0.5.7`·CSP 위반 0.
- **산출물**: `dist/Broccoli-Setup-0.5.7.exe` **52,879,519 B(50.4 MB), sha256 `76813c25d6caa55fb3b764168f90ac5e96dfdb417e9cc802f9c688a0a8bc5961`** · `.sha256` 91 B · `Broccoli-portable-0.5.7.zip` 71,349,921 B · `Broccoli.exe` 14,419,976 B.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.5.7 — `releases/latest` → `v0.5.7`, 자산 digest `sha256:76813c25…`(52,879,519 B) + `.sha256`(91 B), 릴리스 본문은 `docs/RELEASE-0.5.7.md`.
- **소개 페이지(공개 저장소 `KIMROTT/bro_coli`)**: 커밋 `eafd6ad` — 다운로드 링크 3곳·태그·파일명 v0.5.7 갱신(이후 다른 작업의 소개 영상 자산 커밋 `195c968`·`3884d8c` 와 함께 Pages `built` @ `3884d8c`, 라이브 HTML 에 `Broccoli-Setup-0.5.7.exe` 3곳·태그 `v0.5.7` 확인).

## v0.5.6 소개 영상 2차 — 66초 · Motion Grid 120 BPM 비트 싱크 · 실제 앱 화면 재촬영 (2026-12-18)

- **영상**: `promo-video/out/broccoli-teaser-16x9.mp4` — **1920×1080 · 60fps · 66.0초(3960f) · H.264 yuv420p + AAC 48k 스테레오 · 23,581,090 B**, sha256 `d1ae02a622d094f960d358362a74d97081c6806ce23fd2b945ed132858f05b4c`. 자체 합성 비트(v0.5.3, 45초)에서 **사용자 지정 음원 Motion Grid(9jackjack8, 64.05s, 120 BPM)** 로 교체.
- **비트 분석**: `scripts/analyze_beat.py` → `analysis/motion-grid/` — 120.0 BPM, T=0.50001s, 다운비트 **t0=0.0408s**(kick 40–160Hz 히스토그램 최빈값, inlier 75). 구조: 앰비언트 인트로 b0–b40 → **드롭 1 b40(20.04s)** → 브레이크다운 b72–b88(36.04–44.04s) → **드롭 2 b88(44.04s)** → 그루브 종료 b120(60.04s) → 무음. 타임라인은 `src/timeline.json` **비트 번호 단일 소스**.
- **구성(7막)**: 인트로(다크) 「다운로드 폴더는, 늘 이 모양이다.」+정리 전 실제 사진 → 「한글 양식은, 손으로 채운다.」+hwpx 수정 전 → 「이제, 맡겨도 된다.」+워드마크·v0.5.6 → 드롭 1 「다운로드 폴더, 한 번에 정리.」+정리 후 7폴더 → **실제 승인 카드**(계획 13개) 커서로 [정리하기] 클릭(비트 49) → 완료·`정리 되돌리기` → 「마음에 안 들면, 되돌리기.」 → 「한글 양식도, 말로 채운다.」+hwpx 수정 후(수정 전 나란히) → 「Edge 1순위.」+**실제 Edge 세션 화면** → 드롭 2 「100% 로컬.」+내 PC에서 실행·내 API 키로 동작·BYOK·제작자 서버 없음 → 「비밀번호는, AI도 못 본다.」+**실제 보안 로그인 카드** → 「로그인도, API 키도, Windows DPAPI 금고에.」 → 엔딩 「내 PC의 새로운 일꾼.」+워드마크·주소·QR → 크레딧 **"해당 영상은 브로콜리 0.5.6을 사용하여 만들었습니다"**.
- **디자인**: 상단 알약 배지·섹션 태그·기능 칩 전부 제거(Apple 스타일 여백·타이포·실제 화면 중심), 타이틀 네모반듯체(숫자 1만 Paperlogy), 전체 프레임 임팩트는 드롭 1·드롭 2·마지막 타격 3회만.
- **실제 앱 화면 재촬영(v0.5.6)**: 동결 EXE(`dist/Broccoli/Broccoli.exe`, `--no-window --no-browser`, 데모 데이터 `C:\Users\Public\BroccoliPromo`, 데모 폴더 `C:\Users\Public\Downloads`) + 가짜 LLM(`scripts/fake_openai.py`) → 설정 API 시드 → 실제 UI 를 헤드리스 Chrome CDP(1920×1080 @2x=3840×2160) 촬영. `public/shots-v056/` 7장(승인 카드·승인 직후·완료·Edge 브라우저 세션·보안 로그인 카드·홈 2종). 사용자 제공 사례 4장은 `public/cases/`.
- **검증**: `scripts/audit_offset.py` — 전역 오디오 오프셋 **0.00f**, 7개 섹션 경계 = beatF 일치, 컷 6곳 최대 오차 **0.49f**(PASS ≤3f), 모든 큐가 정수/반 비트. QA 스틸 60여 장으로 겹침·잘림·빈 프레임 제거(전환 페이드 종료를 다음 큐 10~12f 전으로 당김). ffprobe 1920×1080 yuv420p 60/1 3960f 66.005s.
- **소개 페이지(공개 `KIMROTT/bro_coli`)**: 커밋 `195c968`(문구·테이프·CSS) + `3884d8c`(teaser.mp4·teaser-poster.jpg) → `main` 푸시, Pages `built @ 3884d8c`. 라이브 확인: HTML 200(57,729 B) 로컬과 정규화 동일(`66초` 7 · `45초` 0 · `v0.5.7`·`Broccoli-Setup-0.5.7.exe` 유지), `assets/teaser.mp4` 200·23,581,090 B·sha256 일치·Range 206(`0-1023/23581090`), poster 61,405 B 일치. 헤드리스 Chrome 실측: `#teaser` 로 스크롤 시 `paused=false`·`muted=true`·`readyState=4`·`currentTime` 진행·`duration=66.005`·`videoWidth=1920`·`controls`·`loop`·`playsinline`.

## v0.5.8 — AI Studio 신형 `AQ.` 키 긴급 패치 · 인앱 'API 발급 도우미' 이미지 가이드 (2026-12-18)

- **배경**: Google AI Studio가 2026년부터 표준 키(`AIza…`)와 함께 인증 키(`AQ.…`, 보통 53자)를 발급. 마법사가 `AIza`만 허용해 새 키를 인식·검증하지 못하던 제보를 긴급 패치.
- **AQ. 키 지원**: `registry.GEMINI_API_KEY_RE` = `AIza+35자 | AQ.+42~120자`, `GEMINI_AQ_KEY_RE`, `looks_like_truncated_gemini_key()`(목록의 줄임 표시 `…`·잘린 키 → "목록의 줄임 표시가 아닌 전체 키를 복사해 주세요" 클라·서버 양쪽), `app.py extract_gemini_key`/클립보드 브리지(`truncated: true`), `gemini_wizard.js KEY_RE`·`looksTruncated`·`TRUNCATED_MSG`, `POST /api/providers/gemini/key` 422 가드.
- **Vertex 판별 폴백**: `probe_vertex_express_key()` — `aiplatform.googleapis.com/v1/publishers/google/models/{model}:generateContent` + `x-goog-api-key`(모델 후보 3개) → 200이면 Vertex Express/Agent Platform 전용. 결과를 `providers.gemini.key_kind`(`standard`|`studio`|`vertex_express`)에 기록, Vertex 전용 키는 금고 미저장 + 안내.
- **활성화 지연**: `AQ.` 키 401 이면 `GEMINI_ACTIVATION_RETRY_DELAY_S`(3초) 뒤 1회 자동 재시도 → 계속 401이면 "방금 만든 키는 활성화까지 최대 1분 걸릴 수 있습니다" 안내.
- **문구·마스킹**: "AIza 또는 AQ.로 시작하는 키" (마법사·도움말), `AQ.` 키를 `secrets/redact.py`·`core/policy.py`·`core/memory.py` 패턴에 추가.
- **E2E에서 발견한 버그 수정**: `_pick_probe_model()` 의 'mini' 키워드가 'geMINI' 에 걸려 프로브가 `models/gemini-4-live`(Live API 전용)를 골라 `/chat/completions` 400 → auth 로 오분류되던 문제. `_probe_model_for(provider_id, models)` 추가 — Gemini 는 `pick_gemini_models()` 의 채팅 모델(보조 flash-lite 우선)로 프로브. `gemini_quick_setup`·`test_connection` 적용.
- **인앱 API 발급 도우미**: `api_help.js` Google Gemini 탭에 실제 AI Studio 캡처 6단계 이미지 가이드(탭 + 이전/다음). 캡처 6컷: 약관 동의→[계속] / [API 키 만들기] / [+ 프로젝트 만들기] / 새 프로젝트 이름(한글 기본값 오류→영문) → [프로젝트 만들기] → [키 만들기] / 상세 창 [키 복사] / 브로콜리 연결 성공(모델 칩). 이메일·프로젝트명/번호·키 문자열은 불투명 검은 박스로 가림, 빨간 번호·박스·화살표·배너 주석. WebP 6장(총 158 KB) `web/assets/api-guide/gemini-step1~6.webp`. 마법사 1단계 **[발급 가이드 보기]** 버튼.
- **실측(2026-12-18)**: 테스트 구글 계정 → AI Studio 로그인(2단계 인증 없음) → 약관 동의 → `broccoli-key-test` 프로젝트 → `AQ.` 키(53자) 발급 → 패치된 브로콜리 온보딩에 입력 → 검증 통과(`gemini-3.8-flash`/`gemini-3.5-flash-lite` 자동 설정) → 실제 Gemini 채팅 1회 응답 성공("안녕하세요, 저는 사용자님의 브로, 콜리에요!", 2분 9초) → 테스트 키 삭제(같은 키 호출 401 `API key not valid`) → 테스트 프로젝트 AI Studio에서 제거. 저장소 텍스트 2,649파일에서 키·이메일·프로젝트 번호 0건. 임시 Chrome 프로필·E2E 데이터·키 파일 삭제, 클립보드 비움. (헤드리스 자동화 브라우저는 Google 로그인 차단 → 실제 Chrome 창 + CDP 로 로그인·캡처.)
- **버전**: pyproject/`__init__`/`config.APP_VERSION`/`installer.iss`/web 자산(`?v=20261218-v058`, 사이드바·설정 v0.5.8)/landing 다운로드 링크 0.5.8.
- **테스트**: 신규 `tests/test_v0_5_8_aq_keys.py` 19개. 전체 **812 passed · 1 skipped**.
- **동결 EXE 스모크**: `/api/health` 0.5.8, 사이드바 `v0.5.8`, `/api_help.js` 6단계 이미지 경로, `/assets/api-guide/gemini-step1.webp`·`gemini-step6.webp` 200 `image/webp`.
- **산출물**: `dist/Broccoli-Setup-0.5.8.exe` **53,042,907 B(50.6 MB), sha256 `eb4bffcc447924e4d1237163323cc6a51d7c6f7a274de57e15b30c37c0f24fad`** · `.sha256` 91 B · `Broccoli-portable-0.5.8.zip` 71,515,283 B · `Broccoli/Broccoli.exe` 14,424,129 B.

## v0.6.3 — 핫픽스·UI 정리 (2026-12-19)

- **범위**: v0.6.2 실사용에서 확인된 버그 3건 + UI 정리 4건. 다른 세션의 `promo-video/` 작업과 소개 영상 자산은 건드리지 않음.
- **1) 취소된 브라우저 작업 잔존 루프**: 대기 입력 카드 취소 시 `cancel_run` 이 `pending_question`·`resume_kind`·`pending_tool_call_id`·`cancel_requested` 를 비우고, 대화 이력에 `사용자가 브라우저 작업을 취소했어요.` 턴 종료를 남기며 `tools.browser.cancel_takeover()` 로 헤드풀 창·스냅샷을 닫는다. runner 는 바로 앞 run 이 브라우저 대기 중 취소였으면 동적 컨텍스트에 `## 이전 작업 안내`(재개 금지·관련 있을 때만 브라우저 도구·취소된 작업 스킬 재실행 금지)를 추가한다. `prompts.SKILL_RULES` 에도 같은 원칙 추가.
- **2) 민감 파일 즉시 거절**: `policy.security_refusal(reason)` 추가 — 민감 파일·보안 금고 거부면 runner 가 단일 도구·병렬 도구·핸들러 정책 오류 모두에서 추가 모델 호출 없이 거절 답변(`_complete_with_refusal`)으로 끝낸다. 거부 사유·안내에서 내부 보안 파일 이름을 제거하고, 금고 폴더 검색은 "보안 금고가 들어 있는 폴더"로 안내. `HARD_RULES_CORE` 에 우회 금지 규칙 추가.
- **3) 승인 배지 타이밍**: `chat.js` 가 직접 조작·보안 로그인 카드가 뜨면 앞선 `승인됐어요...` 안내(`data-approval-note`)를 `deferredApprovalNotices` 로 거둬 두고 `[조작 완료 · 계속 진행]` 성공 뒤 `releaseApprovalNotices` 로 보여 준다. 취소 시 폐기. 단계 칩 배지 매칭은 호출 ID 일치로만 한정.
- **4) 생각 깊이 위치**: `index.html` 의 `#composer-reasoning`(버튼 `#btn-reasoning` + `#reasoning-pop`)을 `#composer-model` 바로 왼쪽으로 이동, 더보기 메뉴는 자율 목표·대화 내보내기만. `app.js closeMoreMenu` 에서 추론 팝오버 제어 제거, `style.css` 에 `.composer-reasoning` 추가.
- **5) 설정 › 앱 정보**: 일반 모드는 한 줄 상태(`현재 버전 v0.6.3 · 최신 버전이에요`) + [업데이트 확인] + [변경 내역 보기]만. 개발자 모드는 `.upd-dev-row` 두 줄(저장소 입력·기본값으로 / 자동 확인·저장) + `white-space: nowrap`.
- **6) 사용량 표기**: `요금 단위` → `토큰`(카드·표 헤더·각주·답변 아래·설정 문구). `usage._by_model` 이 `models/` 접두사를 제거하고 같은 모델 두 표기를 합산, `settings.js` 표에서도 `stripModelsPrefix` 방어 적용.
- **7) 개발자 고급 값 모달**: 본문 `<strong>개발자 고급 값</strong>` 제거, `#dev-extra-msg` 초기 문구 제거로 `바꾼 항목만 저장돼요.` 1회만.
- **테스트**: 신규 `tests/test_v063.py` 9개(취소→턴 종료·브라우저 정지·재개 가드, 민감 파일·금고 폴더·병렬 도구 즉시 거절, 거절 문구 일반화, 승인 배지 타이밍 가드, 설정·사용량 UI 가드, `models/` 합산). 고정 테스트 갱신: `test_m3_7_ui.py`, `test_v062_web.py`, `test_audit_fixes.py`, `test_m5_2_browser.py`(자산 토큰 `20261219-v063`). 전체 **924 passed, 1 skipped**, 종료코드 0.
- **소스 실행 실측**: 격리 복사 데이터로 `python -m broccoli` 실행 후 브라우저에서 생각 깊이 위치·팝오버, 더보기 메뉴 2항목, 일반/개발자 모드 앱 정보 카드, 개발자 고급 값 모달, 사용량 팝업(토큰·`models/` 제거), 대기 중 직접 조작 카드에서 승인 안내 숨김 → [조작 완료 · 계속 진행] 뒤 표시 확인.
- **버전**: pyproject/`__init__`/`config.APP_VERSION`/`installer.iss`/web 자산 토큰 `20261219-v063`/landing 링크 0.6.3.
- **빌드**: `scripts/build.ps1 -Installer` 성공 — `dist/Broccoli/Broccoli.exe` 14,468,577 B · `dist/Broccoli-portable-0.6.3.zip` 71,582,316 B · `dist/Broccoli-Setup-0.6.3.exe` **53,105,802 B(50.6 MB), sha256 `1b3ddaf7fbc152bd41be67c51995c2aa5720a7dd8ab877efc19d530bdf499c6f`** · `.sha256` 91 B.
- **동결 EXE 스모크**: `/api/health` → `0.6.3`, `/` → `chat.js?v=20261219-v063`, `/settings.js` → `토큰 (입력 / 출력)`, `/style.css` → `.upd-dev-row`.
- **로컬 커밋**: `3565f38` release(v0.6.3).
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.6.3 — `releases/latest` → `v0.6.3`, 자산 digest `sha256:1b3ddaf7…`(53,105,802 B) + `.sha256`(91 B). 내려받은 exe 의 크기·sha256 이 `dist` 와 일치.
- **소개 페이지(공개 `KIMROTT/bro_coli`)**: 커밋 `3c57f9a` — 다운로드 링크 5곳·태그 v0.6.3 갱신(다른 세션의 44초 영상 자산 `b30b60f` 는 그대로 유지). Pages `built @ 3c57f9a`, 라이브 HTML 200·58,368 B 이 로컬과 동일, `Broccoli-Setup-0.6.3.exe` 5곳 확인.

## v0.6.4 — 캐시 계측·프리픽스 고정·입력창·로그인 승인 (2026-12-19)

- **범위**: ① 캐시 적중 계측·비용 할인, ② 정적 프롬프트 프리픽스 고정, ③ 점 없는 `env` 검색 지연 방어, ④ 입력창 순서·모델명 표시, ⑤ 저장된 로그인 1회 묶음 승인·로그인 버튼 클릭 가드. 다른 세션의 `promo-video/` 파일과 공개 랜딩의 미커밋 영상 자산은 건드리지 않음.
- **1) 캐시 계측**: `db/schema.sql`·`db/migrate.py`(스키마 v13, `_ensure_v13_usage_cache_columns`, 기존 행 기본값 0)·`config.SCHEMA_VERSION=13`. `llm/openai_compat.py` `_cache_tokens()` 가 `prompt_tokens_details.cached_tokens`·`prompt_cache_hit_tokens`·`cachedContentTokenCount`(`usageMetadata` 포함)·Anthropic 게이트웨이 필드를 읽어 스트림·비스트림 `ChatResult` 에 전달. `llm/registry.py` `_pricing_from_extra` 가 `input_cache_read` 등 캐시 할인 단가를 읽고 `usage_cost(cache_read_tokens=)` 가 적중분에 할인 단가 적용(할인 단가 없으면 기존 공식). `db/repo.py` `record_usage`·`usage_for_run`, `usage.py` `_by_model`·`_totals` 에 캐시 토큰 합산. `core/runner.py`(본 호출·judge)·`core/reflection.py`·`core/title.py` 가 캐시 토큰을 cost·DB 기록으로 전달. `web/chat.js` 답변 아래 사용량에 캐시 적중>0일 때만 `캐시 적중 N (P%)`, `web/settings.js` `cacheHitText` 로 오늘·이번 달 카드·모델 표에 표시(0이면 생략), `web/style.css` `.usage-cache`.
- **2) 프리픽스 고정**: `core/skills.py` `skills_index` 고정 정렬(사용자 스킬 먼저·이름 casefold·슬러그순, goal·use_count 무시) + `related_skills(conn, settings, goal, limit=4)` 신설(최대 5줄, 관련도 0이면 빈 문자열). `core/prompts.py` `build_system_prompt(..., related_skills=)` — `HARD_RULES_HWP`·`HARD_RULES_BROWSER`·장기 기억 블록을 동적 꼬리로 이동(기억 → 조건부 규칙 → 관련 스킬 후보 → 대화 요약 → KB → … 순), `HARD_RULES_BROWSER` 에 로그인 버튼 클릭 규칙, `HARD_RULES_CORE` 에 민감 파일 홈 전체 검색 금지 규칙 추가. `llm/base.py` `SYSTEM_DYNAMIC_MARKER = "\n\n## 참고 정보\n"` 로 바꿔 `## 지금 상황` 제목 중복 제거. `core/runner.py` 가 `skills.related_skills(...)` 결과를 `build_system_prompt` 에 전달.
- **3) env 검색 상한**: `tools/fs.py` `FS_SEARCH_BUDGET_S=6.0`·`FS_SEARCH_MAX_FILES=4000`·`FS_SEARCH_MAX_BYTES=32MB`·`FS_SEARCH_CAPPED_NOTE`, `_fs_search` 가 상한에 걸리면 `capped: true`, `truncated: true`, `note` 반환. 정상 `env.md`·`environment.txt` 검색은 그대로.
- **4) 입력창**: `web/index.html` `#composer-model` 을 `#composer-reasoning` 왼쪽으로 이동, 자산 토큰 `20261219-v064`. `web/app.js` `displayModelName()` — `models/` 접두사 제거 후 마지막 `/` 뒤 모델 이름만 표시(입력창·모델 목록·토스트·title), `data-model` 과 API 호출 ID 는 원래 값 유지. `web/style.css` `.composer-model{max-width:188px}`·`.composer-model .model-picker{max-width:100%;min-width:0}` 로 좁은 창에서 버튼이 옆 버튼 위로 튀어나오던 겹침 수정.
- **5) 로그인 묶음 승인·클릭 가드**: `core/policy.py` `login_scope(host)`=`browser:login:<host>`, `session_scope_broad`/`session_scope` 가 `browser_fill_secret` 에 로그인 범위 키 반환, `_check_browser_secret`·`_check_browser`(비위험·확인된 대상·같은 호스트만)에서 세션 묶음 승인 허용, `forget_login_scopes_except` 로 다른 도메인 이동 시 해제, `session_scope_label` 에 라벨 추가. `api/routes_chat.py` 승인 처리에서 `browser_fill_secret` 승인 시 로그인 묶음 키 기억 + 카드 제출 뒤 관찰 문구에 로그인 버튼 클릭·실제 2단계 인증 화면 조건 명시. `core/runner.py` `_login_click_pending()`·`LOGIN_CLICK_NUDGE`(응답 1회 넛지)·`browser_takeover` 전 가드·`_refresh_login_scopes()`(브라우저 도구 성공 뒤 도메인 변경 시 해제)·승인 payload 의 `session_key` 계산에 `SECRET_FILL_TOOLS` 포함. `tools/browser.py` `current_page_is_two_factor(settings)` 공개 도우미.
- **테스트**: 신규 `tests/test_v064.py` 16개(캐시 파싱·스트림, v12→v13 마이그레이션, 할인 계산, 실행 기록·요약, Anthropic DB 저장, UI 캐시 표시 가드, 프리픽스 고정·동적 꼬리 순서, 스킬 고정 순서·관련 후보, env 검색 상한·정상 검색, 입력창 순서·CSS 폭 보정·모델명 표시, 로그인 범위 정책, 클릭 대기 판별, 가짜 브라우저 통합 흐름 2개 — 승인 1회→자동 입력·클릭 넛지, 클릭 전 대기 차단). 고정 테스트 갱신: `test_kb_formats.py`·`test_m3_7_ui.py`·`test_m4_1_bundle.py`·`test_skills.py`·`test_v062_tokens.py`·`test_v062_web.py`·`test_v063.py`·`test_kb.py`·`test_compression.py`·`test_m3_4.py`·`test_db.py`·`test_m3_7_attachments.py`·`test_m4_2.py`·`test_m5_1_organize.py`·`test_web.py`·`test_audit_fixes.py`·`test_m5_2_browser.py`·`tests/fakes/fake_llm.py`. 전체 **940 passed, 1 skipped**, 종료코드 0.
- **소스 실행 실측**: 가짜 LLM + 임시 데이터로 18932 포트 실행 → 입력창 버튼 x좌표 모델 460 < 생각 깊이 580 < 보내기 691, 입력창 표시 `deepseek-v4.1-flash-ultrafast`, 모델 목록 항목 표시 접두사 제거·`data-model` 원래 ID 유지, 좁은 창(764px)에서 버튼 겹침 없음(측정 + 스크린샷 확인) — 처음 확인 시 모델 버튼(188px)이 부모(114px)를 넘어 겹치던 문제를 찾아 CSS 보정.
- **버전**: pyproject/`__init__`/`config.APP_VERSION`/`installer.iss`/web 자산 토큰 `20261219-v064`.
- **빌드**: `scripts/build.ps1 -Installer` 성공 — `dist/Broccoli/Broccoli.exe` 14,477,519 B · `dist/Broccoli-portable-0.6.4.zip` 71,592,029 B(sha256 `6b3318c2…69e7e58`) · `dist/Broccoli-Setup-0.6.4.exe` **53,111,513 B(50.7 MB), sha256 `ba626675bfb4d57714c59bbf19c67385fe642d108e08abe6b99443ffeaca2982`** · `.sha256` 91 B.
- **동결 EXE 스모크**: `/api/health` → `0.6.4`, `/` → `20261219-v064`, `/app.js` → `displayModelName`, `/style.css` → `max-width: 100%; min-width: 0;`, `/chat.js` → `캐시 적중`, `/settings.js` → `cacheHitText`.
- **로컬 커밋**: `7bc1bc8` release(v0.6.4).
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.6.4 — `releases/latest` → `v0.6.4`, 자산 `Broccoli-Setup-0.6.4.exe` 53,111,513 B(digest `sha256:ba626675…aca2982`) + `.sha256` 91 B. 내려받은 exe 가 `dist` 와 바이트 동일·sha256 일치.
- **소개 페이지(공개 `KIMROTT/bro_coli`)**: 커밋 `d98b387` — 다운로드 링크 5곳·태그 v0.6.4·용량 50.7 MB 갱신(다른 세션의 44초 영상 자산은 그대로 유지). Pages `built @ d98b387`, 라이브 HTML 200·58,368 B 가 공개 클론과 동일(LF 비교), `v0.6.4` 1곳·`0.6.3` 0곳·`Broccoli-Setup-0.6.4.exe` 5곳 확인.

## v0.7.0 — 토큰 절감·리치 에디터·PII 가림·hangeul-gosu·진행률 바·친근한 비서형 (2026-12-19)

- **범위**: ① 도구 그룹 지연 로딩·스킬 인덱스 온디맨드(토큰 절감), ② `browser_type` 리치 에디터, ③ 한국형 PII 마스킹·복원, ④ hangeul-gosu(MIT) 이식·한국형 스킬 3종, ⑤ 진행률 바·「내 자료」 정리·Press Scale/Spring 모션, ⑥ 기본 SOUL 프리셋 '친근한 비서형'. 다른 세션의 `promo-video/` 파일과 공개 랜딩의 미커밋 영상 자산은 건드리지 않음.
- **A1 도구 지연 로딩**: `tools/base.py` `TOOL_GROUPS`(fs·shell·web·browser·hwpx·kb·sessions·system)·`tool_group_of`·`infer_tool_groups`·고정 그룹 인덱스, `tools/catalog.py` 메타 도구 `tool_load`(`group`/`query`)·`skill_search`, `policy.READ_TOOLS` 등록. `core/runner.py` `loaded_tool_groups`·`exposed_tools`·`static_tool_schemas` — 정적 프롬프트에는 메타 도구·그룹 인덱스만, 불러온 그룹 카탈로그는 `loaded_tool_schemas`로 동적 꼬리에 넣어 정적 프리픽스 캐시 유지. 실행 레지스트리는 전체 유지, 없는 도구 호출 시 쓸 수 있는 그룹·`tool_load` 복구 안내.
- **A2 스킬 온디맨드**: `core/prompts.py` 정적 스킬 카탈로그 제거·`SKILL_RULES` 갱신(`skill_search` → `fs_read`), `core/skills.py` `skill_search()` 신설, `related_skills`는 동적 꼬리 유지. 실측 전체 15,874→6,614자(-58.3%), 정적 12,931→6,390자(-50.6%), 추정 토큰 5,291→2,204.
- **A3 리치 에디터**: `core/browser.py` 스냅샷에 `[contenteditable]`(빈 값·plaintext-only)·`[role="textbox"]` 포함(중복 제거·민감 판정 유지), `rich_focus_script`·`rich_readback_script`·`type_text` 실제 마우스 클릭 포커스→Ctrl+A/Backspace 지우기→`Input.insertText`·실제 Enter 키 입력·적용 검증(실패 시 `browser_takeover` 안내). `tools/browser.py` `find_target`이 aria-label(`label`)·role 매칭, 결과에 `rich`·`verified`.
- **A4 PII 가림**: `secrets/pii.py` 신규 — 주민등록번호·전화번호·카드번호·계좌번호→`[PII_종류_N]`, `mask_messages` 깊은 복사, `StreamRestorer`(청크 경계 토큰 보류 복원). `llm/openai_compat.py`·`llm/anthropic.py` 전송 직전 마스킹·응답(스트림 포함) 복원, 매핑은 호출 동안 메모리에만 두고 DB·로그·파일 미저장.
- **B hangeul-gosu·스킬팩**: 옛 `skills_bundled/hwpx-docs/templates/*.hwpx` 4종 삭제, `skills_bundled/hwpx-docs/gosu/`에 업스트림(커밋 658db25) `engine/`·`tools/fill_form.py`·`tools/check_all.py`·점검 도구·`presets/`·`samples/`·`refs/`·`rules/`·`docs/`·`template/` 이식. `gosu/tools/broccoli_create.py` 다리로 `hwpx_engine.create_from_template/markdown/plan`을 gosu `Book` 생성+`check_all.py --no-render` 요약으로 교체(동결 앱에서는 같은 프로세스 실행). 새 기본 스킬 `expense-report`(지출결의서 .hwpx·엑셀 품의서 .xlsx), `korean-site-auth`(9개 사이트 바통터치), `korean-business-tone`(5×4 매트릭스). `THIRD_PARTY_NOTICES.md`·`licenses/hangeul-gosu/`·`licenses/python/` 추가, 번들 v8·43스킬·266지원파일.
- **C 화면·소셜**: `web/index.html`·`chat.js`·`app.js`·`style.css`·`tokens.css` 진행률 바(`progress-bar`, `step_start`/`step` SSE, 클릭 펼침, 완료 접힘), `kb.js` 상단·빈 화면 `자료 폴더 추가` 버튼·제목 카드, Press Scale(`:active scale(0.96~0.97)`·120ms)·Spring(`spring-pop` 220ms)·모션 줄이기 가드. `core/prompts.py` `friendly` 프리셋(743자)·`DEFAULT_PRESET='friendly'`·`PRESET_ORDER` 6종, `web/onboarding.js` 기본값 `friendly`.
- **D 버전·패키징**: 버전 0.7.0(pyproject/`__init__`/`config.APP_VERSION`/`installer.iss`), web 자산 토큰 `20261219-v070`, 의존성 Pillow·lxml·resvg-py·qrcode·numpy·olefile·xlrd·python-hwpx·openpyxl·xlsxwriter 추가(`uv add`·`uv.lock`), `packaging/broccoli.spec`에서 PIL·numpy 제외 해제·hiddenimports 추가, `licenses/README.md` 갱신.
- **테스트**: 신규 `tests/test_v070_tokens.py`·`test_v070_browser.py`·`test_v070_pii.py`·`test_v070_gosu.py`·`test_v070_web.py`·`test_v070_soul.py`. 병합 후 단언 정리(`test_m4_4_speed`·`test_m5_1_organize`·`test_m5_2_browser`·`test_m5_3_hwpx`·`test_reflection`·`test_audit_fixes`). 전체 **1001 passed, 1 skipped**(1002개, 실패 0).
- **소스 실행 실측**: 가짜 LLM+임시 데이터로 진행률 바 `1/60 · 2% · 폴더 보기 · work 목록 보기`→`2/60 · 3% · 파일 읽기 · note.txt 읽기`, 클릭 펼침·완료 후 숨김 확인. 「내 자료」 `자료 폴더 추가` 표시·임베딩 조작 요소 0. 팝오버 `spring-pop 0.22s`(scale 1.01 경유), 보내기 버튼 transform 120ms 전환·`:active scale(0.96)` 확인.
- **빌드**: `scripts/build.ps1 -Installer` 성공 — `dist/Broccoli/Broccoli.exe` 21,237,772 B · `dist/Broccoli-portable-0.7.0.zip` 102,740,027 B(sha256 `83728eaf…b7b490d`) · `dist/Broccoli-Setup-0.7.0.exe` **74,319,129 B(70.9 MB), sha256 `fe8d8a23321e3245354cccbd411f5fe3986030f8841e02b89deb5cc4c7bdb18c`** · `.sha256` 91 B.
- **동결 EXE 스모크**: `/api/health`→0.7.0, `/`→`20261219-v070` 22곳·`progress-bar`, `/chat.js`→`progressOnStepStart`, `/kb.js`→`kb-add-top`, `/style.css`→Press Scale·`spring-pop`, `/settings.js`→`내 자료 뜻으로 찾기`, `/api/skills`→43개(새 스킬 3종), `/api/soul`→`friendly`·743자, 번들 gosu·PIL·numpy·lxml 포함 확인.
- **로컬 커밋**: (이 커밋) release(v0.7.0) — 원격 저장소는 공개 배포 저장소 `KIMROTT/bro_coli` 만 사용(앱 소스 미푸시).
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.7.0 — `releases/latest` → v0.7.0. 자산 `Broccoli-Setup-0.7.0.exe` 74,319,129 B(digest `sha256:fe8d8a23…7bdb18c`) + `.sha256` 91 B. 내려받은 exe 바이트 동일·sha256 일치.
- **소개 페이지(공개 `KIMROTT/bro_coli`)**: 커밋 `c58e02b` — 다운로드 링크 5곳·태그 v0.7.0·용량 70.9 MB 갱신(다른 세션의 44초 영상 자산 유지). Pages `built @ c58e02b`, 라이브 HTML 200·58,368 B가 공개 클론과 바이트 동일, `v0.7.0` 1곳·`Broccoli-Setup-0.7.0.exe` 5곳·`0.6.4` 0곳 확인.

## v0.7.1 — 핫픽스: 지출결의서·품의서 내장 도구 · 맥락 이어받기 · Gmail 받는사람 · 제목 번호 · 진행률 문구 (2026-12-19)

- **범위**: 사용자가 v0.7.0을 직접 써 보며 잡은 버그 6가지. ① expense-report 외부 파이썬 호출 제거(내장 도구·동결 실행기), ② 턴 맥락 이어받기·스킬/도구 중복 로딩 가드, ③ Gmail 받는사람 입력·browser_read 반복 가드, ④ gosu 제목 번호 중복, ⑤ 진행률 문구 순화, ⑥ 단순 텍스트 정리·내부 도구 이름 순화. 다른 세션의 `promo-video/`·`docs/landing/` 로컬 변경은 커밋에 섞지 않음.
- **B1 지출결의서·품의서**: `core/embedded_python.py` 신규 — 동결 앱에서 `python "skills/<스킬>/…/script.py" 인자…` 명령을 같은 프로세스(runpy)에서 실행(파이프·`-c`·번들 스킬 밖 경로는 평소 셸로 넘김). `tools/shell.py`가 `maybe_run` 우선 호출. `core/hwpx_engine.py`에 `expense_scripts_dir`·`_load_expense_module`·`run_gosu_check`·`create_expense` 추가, `tools/hwpx.py`에 `hwpx_expense`(36번째 도구, write) 등록·`policy` 쓰기 목록·미리보기. `skills_bundled/expense-report.md` version 2(내장 도구 절차·pip 설치 금지 명시), `make_expense_xlsx.py` 반환에 `items`. gosu `utf8io.run`·`broccoli_create._run_check`에 동결 in-process 분기(runpy·sys.path·`sys.modules['hwpx']` 보관·`dont_write_bytecode`). `packaging/broccoli.spec`에서 서드파티 `python-hwpx`를 hiddenimports에서 빼고 excludes에 넣음(gosu `engine/hwpx.py` 이름 충돌 방지).
- **B2 맥락·캐시**: `core/carryover.py` 신규 — `short_affirmative`·`previous_turn_note`(직전 사용자 요청·도우미 답·확인한 내용 발췌·짧은 긍정 응답 해석)·`session_caches`·`session_cache_note`. `core/runner.py`가 실행 시작 때 두 메모를 동적 프롬프트(`previous_turn`·`session_cache`)로 넘기고, `tool_load`/`skill_search` 세션 캐시 가드·`DEDUPE_TOOLS` 확장·`_dedupe_key` 정규화·불러온 그룹 세션 누적. `core/prompts.py` `build_system_prompt`에 두 블록 추가, `HARD_RULES_HWP`에 `hwpx_expense`·`_HWP_HINT_RE`에 지출결의서·품의서·영수증 추가.
- **B3 브라우저**: `core/browser.py` 스냅샷이 입력칸(`input`·contenteditable·combobox·searchbox·textbox)을 먼저 수집(`fieldSel`/`isUsableField`), 조상 `aria-label` 별칭 화이트리스트(받는사람·참조·숨은참조·제목·메일 본문) 12홉, `label = "수신자 (받는사람)"` 형태. `tools/browser.py` `find_target`이 같은 라벨이 여러 개여도 입력칸이 하나면 그 칸 선택, `browser_type` combobox 키보드 경로, `browser_read` 같은 실행·같은 화면 `repeated: true`(화면 변경 순번 `_screen_seq` 비교). 지시문에 `browser_read` 연속 호출 금지.
- **B4 ~ B6**: gosu `strip_heading_number`(라틴·로마·아라비아·원문자·가. 제거, `1.5%` 유지). `api/routes_chat.py`·`core/runner.py`에 `plan_total`(자율 목표만 max_turns), `web/chat.js` `progressPlanOf`·`실행 중 · N단계`·indeterminate, `style.css` 모션 줄이기 대응. `core/runner.py` `is_plain_text_request`·`PLAIN_TEXT_BLOCKED_TOOLS`·`humanize_tool_names`·빈 응답 대체 답변 순화, `prompts.HARD_RULES_CORE` 규칙 추가.
- **테스트**: 신규 `tests/test_v071_hotfix.py`(21개). 기존 단언 갱신(`test_m4_1_bundle` v2, `test_m5_2_browser` 도구 36·자산 토큰, `test_m5_3_hwpx`, `test_tools`, `test_v070_browser`·`test_v070_tokens`·`test_v070_web`, `test_v0_2_features` 도구명 순화, `test_audit_fixes`). 전체 **1021 passed, 1 skipped**(1022개, 실패·오류 0, 364.9초).
- **빌드**: `scripts/build.ps1 -Installer` 성공 — `dist/Broccoli/Broccoli.exe` 18,136,765 B · `dist/Broccoli-portable-0.7.1.zip` 99,472,962 B(sha256 `9f696bd2d47fbcc7386623321c0ce902536c01d6784a7806e80605ff15980f65`) · `dist/Broccoli-Setup-0.7.1.exe` 71,078,128 B(67.8 MB, sha256 `4429c3667b012068b92eb14fd31f8ee7df70d115b4e60b0cc4159909bc74af1b`) · `.sha256` 91 B.
- **동결 EXE 스모크**: `/api/health`→0.7.1, 자산 토큰 `20261219-v071` 22곳, `/api/skills` 43개. 가짜 LLM으로 `hwpx_expense` hwpx(14,588 B, check `고칠 것 0 · 살펴볼 것 0`)·xlsx(5,773 B, `합계 확인` total 7080) → `shell_exec check_all`(`embedded: true`, `exit_code: 0`, `고칠 것 0 · 살펴볼 것 0`) → `hwpx_create`(12,524 B, check fix 0) → `hwpx_read` `1. 계약 당사자 / 2. 계약 목적 / 3. 계약 기간`, `plan_total: 0`.
- **실 로그인 브라우저 실측**: Gmail 편지쓰기 → 받는사람 `browser_type` `verified: true`·`임시보관함에 저장됨`, `browser_read` 두 번째 `repeated: true`. 테스트 초안은 버려 임시보관함 2→1(기존 초안 유지).
- **로컬 커밋**: `bac84d1` release(v0.7.1) · `5122db1` docs(v0.7.1).
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.7.1 — `releases/latest` → v0.7.1. 자산 `Broccoli-Setup-0.7.1.exe` 71,078,128 B(digest `sha256:4429c366…af1b`) + `.sha256` 91 B, `releases/latest/download/…` 내려받은 파일이 `dist`와 바이트 동일·`sha256sum -c` OK.
- **소개 페이지(공개 `KIMROTT/bro_coli`)**: 커밋 `8b52307` — 다운로드 링크 5곳·태그 v0.7.1·용량 67.8 MB 갱신(`0.7.0` 0곳). Pages `built @ 8b52307`, 라이브 HTML 200·58,368 B가 공개 클론과 바이트 동일.

## v0.7.2 — 멀티턴 첨부 맥락·Gmail 받는사람/2FA 오판·UI 문구·브랜드 v1.1·MIT (2026-12-20)

- **범위**: v0.7.1 동결 EXE 실측에서 재현된 회귀 버그 묶음 수정 + 로고 키트 v1.1 적용 + MIT 오픈소스 전환. 다른 세션의 `promo-video/`·`docs/landing/` 로컬 변경은 앱 커밋에 섞지 않음(공개 랜딩은 새 클론에서 별도 커밋).
- **P0 멀티턴 맥락·첨부**: `core/carryover.py` `previous_turn_note`가 직전 답변과 사용자 메시지에 붙은 이미지의 글자 추출(OCR)을 모두 `직전 턴 이어받기` 블록에 넣음. `core/attachments.py`가 원본 이미지가 후속 스텝에서 생략돼도 `[첨부 이미지 글자 추출 N: …]` 텍스트를 기록에 남김. `core/prompts.py` `FOLLOWUP_RULES`(동적 꼬리)에 기본 저장 폴더 `문서\브로콜리`, "임의로 생성" 시 `ask_user` 금지, 후속 턴 재탐색 금지, 스킬 영문 슬러그 금지 규칙 추가(정적 프리픽스 길이 유지). `skills_bundled/expense-report.md` 절차 보강. `runner.py` 완료 답변에서 생성 파일 확인.
- **P0 Gmail**: `core/browser.py` `is_two_factor_wait_page`가 받은편지함·편지쓰기 화면 본문의 "2단계 인증" 단어만으로 2FA로 오판하지 않도록 실제 인증 URL·짧은 인증 안내 화면 기준으로 고침. `tools/browser.py` `browser_open`·`browser_click`·`browser_type` 결과를 화면 캐시에 반영해 같은 화면 `browser_read` 반복 차단, `browser_type` 설명 복원.
- **P1 UI**: `web/chat.js` 진행률 바 중복 라벨 제거·도구 단계 수에 스킬 칩 제외(상단·하단 일치), 도구/스킬 이름 순화 표시. `runner.py` 경로 마크다운 이스케이프 정리.
- **브랜드 v1.1**: `assets/broccoli.ico`(369,214 B)·트레이 아이콘 2종(`assets/broccoli-tray-{white,ink}.ico`, `assets/tray/`)·`src/broccoli/web/` 파비콘/PWA 아이콘/manifest·`docs/assets/brand/` 락업·`scripts/make_icon.py`·`scripts/build.ps1` 반영. 소개 페이지 히어로 클레이 로고·OG 썸네일(204,069 B)은 공개 랜딩 커밋에 반영.
- **MIT**: 루트 `LICENSE` MIT 교체, `CONTRIBUTING.md`·`SECURITY.md`·`.github/ISSUE_TEMPLATE/{bug_report,feature_request,skill_request,config}.yml`·`.github/PULL_REQUEST_TEMPLATE.md` 추가, `THIRD_PARTY_NOTICES.md`·`licenses/` 원문 유지(배포 폴더·설치본 포함), 문서 개인 경로 중립화. 워킹트리·최근 커밋 스캔에서 실제 비밀값 0건(테스트용 가짜 키 문자열만 존재), DB·환경파일 추적 0건.
- **테스트**: 신규 `tests/test_v072_fixes.py`(9개 — 멀티턴 영수증 저장 통합, 이미지 OCR 유지, 2FA 오판 가드, 화면 캐시, UI/프롬프트, MIT·브랜드 자산). 전체 **1030 passed, 1 skipped**(1031개, 실패·오류 0, 351.70초).
- **동결 EXE 실측 — 영수증 멀티턴**: 가짜 OpenAI 호환 공급자+격리 데이터로 1턴 이미지 첨부("지출결의서랑 품의서 만들어 줘 / 채워야할 내용은 임의로 생성해") → 2턴 "다운로드에 저장해줘". 2턴 첫 요청에 직전 OCR(`GS25 편의점 7,080원 …`)·직전 답변·`직전 턴 이어받기`·`저장·후속 요청 규칙` 모두 포함, `hwpx_expense` 2회 성공으로 `지출결의서_2026-12-20.hwpx`(14,587 B)·`품의서_2026-12-20.xlsx`(5,769 B) 생성, 최종 답변에 Downloads 경로 표시, `skill_search`·`fs_list` 0회.
- **동결 EXE 실측 — Gmail**: 실제 로그인 프로필 사본으로 `browser_open` → `편지쓰기` 클릭 → 받는사람(21자, Enter 칩)·제목·본문 입력. 6단계 모두 성공, `browser_read` 0회, 2단계 인증 카드 0회, 수정 입력 3건 `verified: true`, 화면 캡처에서 세 필드 채워짐·보내기 전 상태 확인. 테스트 프로필 사본·데이터·스크린샷은 삭제.
- **빌드**: `scripts/build.ps1 -Installer` 성공 — `dist/Broccoli/Broccoli.exe` 18,488,955 B · `dist/Broccoli-portable-0.7.2.zip` 99,484,737 B(sha256 `88c2c7220e5dc16f8f86457ccf67b1eb76b097f70bad2c8f2add4e5e76221097`) · `dist/Broccoli-Setup-0.7.2.exe` **71,421,898 B(68.1 MB), sha256 `16d973ee4d172964bae96c678e901c23477514d17c5a273896d4f0a4b4cc5baf`** · `.sha256` 91 B. 배포 폴더 루트·`_internal`에 `LICENSE`·`THIRD_PARTY_NOTICES.md`·`licenses/`(OFL 3종·hangeul-gosu 등) 확인.
- **로컬 커밋**: `af05f98` release(v0.7.2), 이 `docs(v0.7.2)` 커밋.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.7.2 — `releases/latest` → v0.7.2. 자산 `Broccoli-Setup-0.7.2.exe` 71,421,898 B(digest `sha256:16d973ee…5baf`) + `.sha256` 91 B, 최신 다운로드 URL 내려받은 파일 sha256 일치.
- **소개 페이지(공개 `KIMROTT/bro_coli`)**: 커밋 `cd3ffa7` — 다운로드 링크·태그 v0.7.2·용량 68.1 MB, 브랜드 v1.1 파비콘/PWA·클레이 히어로·앱 아이콘·OG 반영(44초 영상 자산 유지). Pages `built @ cd3ffa7`, 라이브 HTML이 로컬과 일치, `0.7.2` 6곳·`0.7.1` 0곳·`68.1 MB` 1곳, 신규 자산 6개 모두 HTTP 200.
- **로고 누락 후속 수정(로컬 커밋 `61ca570`)**: 설치본·dist·Setup EXE 리소스 아이콘 9프레임이 브랜드 키트 v1.1과 픽셀 일치함을 확인. 원인은 앱이 실행 중 창 아이콘을 지우던 `ShowIcon=False`/`WM_SETICON 0` 코드였음. `native.Icon` 설정(번들 `assets/broccoli.ico` 데이터 추가)으로 교체, 인스톨러 바로가기 `IconFilename` 명시, 사이드바 헤더·네이티브/웹 스플래시에 새 앱 심볼 추가, 자산 캐시 토큰 `20261220-v072b`. 설치본 실화면에서 타이틀바·작업표시줄·사이드바·스플래시 새 로고 확인. 테스트 **1031 passed, 1 skipped**(335.60초).
- **재빌드(로고 수정 포함)**: `Broccoli.exe` 18,490,331 B · 포터블 99,499,239 B(sha256 `175b039b…27d63`) · **Setup 71,423,629 B(68.1 MB), sha256 `b7f788e10f4cbd3765b07c73f09a8b3aa23dfa95e191a7d62e26c037585778f3`** · `.sha256` 91 B. 재빌드 Setup으로 설치본을 갱신했고 설치된 EXE 해시가 dist와 일치.
- **공개 전환 준비**: `.gitignore`에 `.env*`·`*.sqlite*`·`browser/`·`profiles/`·`attachments/`·캐시/키 패턴 보강, README 공개 저장소 구조 안내 갱신(`93094e5`). 스캔 결과 현재 스냅샷 트랙 파일·이미지 247개에서 실제 키·비밀·DB·프로필·개인경로 0건(테스트 가짜 키/토큰만). 로컬 앱 이력에는 과거 개인경로·작성자와 dangling blob의 `AQ.` 키 문자열이 있어 이력을 푸시하지 않고, 공개 저장소는 루트 Pages 자산을 유지한 깨끗한 소스 스냅샷 단일 커밋으로 force push 예정.

## v0.8.0 — 정식 릴리즈 · 화면 흐름 63장 공개 · 45초 소개 영상 (2026-12-22)

- **v0.8.0 정식 릴리즈**: 승인 전 사전 검증·스마트 정책 정리·화면 한국화·첫 화면 지연 로드 (`docs/RELEASE-0.8.0.md`, `704a549`, 태그·GitHub Release `v0.8.0`).
- **화면 흐름 공개**: `wireflow.html` 63장(실제 v0.8.0 앱 캡처) 공개 및 소개 페이지 상단 「화면 흐름」 탭 연결 (`2e9b144`).
- **45초 v0.8.0 소개 영상**: 1920×1080·60fps·45.013초(16,895,349 B, sha256 `29d17d61…e943`)와 엔딩 포스터 제작, 공개 랜딩에 영상·포스터·티저 문구·v0.8.0 다운로드 링크 라이브 반영 (`aa025f2`, Pages built, 라이브 영상 sha256 일치).

## v0.8.1 — PTT 음성 제어 · 한국어 무료 즉시 명령 · 화면 조작(Drive) · 사이드바 개편 (2026-12-24)

- **범위**: ① PTT 음성 제어(전역 단축키·모드 모달·STT 선택), ② 한국어 무료 즉시 명령 80종 이상, ③ AI 화면 조작(Drive)과 안전 가드, ④ 우측 상단 말풍선, ⑤ 사이드바 테마·바로가기 개편, ⑥ 'API 키' 문구 통일, ⑦ 고급 경고 모달 z-index 수정.
- **새 파일**: `core/freefall.py`, `core/drive.py`, `core/win_input.py`, `core/win_hooks.py`, `core/win_audio.py`, `core/stt.py`, `core/voice.py`, `core/overlay.py`, `core/tray.py`, `core/keynames.py`, `tools/drive.py`, `api/routes_voice.py`, `web/voice.js`, `tests/test_v081_*.py` 4개(신규 222개).
- **PTT**: `WH_KEYBOARD_LL`·`WH_MOUSE_LL` 전역 훅. 허용 조합은 Ctrl+키 / Shift+키 / 마우스 측면·가운데 버튼 각각 단독(Windows 기본 단축키·알파벳 단독 차단). 켤 때 모드 모달(PTT 기본, 실시간 상시 작동은 API 요금 경고). waveIn 16kHz 녹음, OpenAI `gpt-4o-mini-transcribe`(실패 시 `whisper-1` 1회), 로컬 whisper.cpp(릴리스 b5907·`ggml-small.bin`·SHA256 고정, 127.0.0.1 직결·리다이렉트/프록시 거부), 테스트 버튼 강조.
- **즉시 명령**: 문구 약 118개(기능 80종 이상), `BROWSER_ONLY`·`EXPLORER_ONLY` 가드, 복합 문장 AI 전달, 15초 반복, 위험 명령 1초 확인(Esc 취소).
- **Drive**: 도구 5종(`drive_screenshot`·`drive_mouse`·`drive_keys`·`drive_type`·`drive_wait`), `run_events`의 `drive_mode` 표시, **스크린샷 직후 1회만 클릭·입력**(20초 만료·화면 지문 변화 거부), 사용자 입력 시 일시정지, Esc 2회 긴급 정지·실행 취소, 화면 전송 배지.
- **UI**: Win32 레이어드 말풍선, 사이드바 테마 전환(설정 위)·바로가기 최대 4개(기본 사용량·말투·성격, `ui.sidebar_shortcuts`), `.goal-modal` z-index 55→75·`.api-help-root` 60→75, 화면 문구 'API 키' 41곳 정정.
- **설정 키**: 127→138 (`voice.*` 9개, `drive.enabled`, `ui.sidebar_shortcuts`). 스키마 변경 없음(v13). 도구 37→42.
- **검증**: 전체 pytest **1313 passed, 1 skipped** (317초, 2026-12-24). 소스 앱 실측: 사이드바·테마 토글, 음성 설정 패널, 모드 모달, 단축키 검증·저장, STT 테스트 강조, 오버레이 창·전역 훅·트레이 생성, z-index 계산값(설정 70 < 경고 75). 실제 마이크 발화·466MB 모델 다운로드·물리 키 입력은 배포 후 사용자 확인 항목으로 남김.
- **버전**: `src/broccoli/__init__.py`·`pyproject.toml`·`packaging/installer.iss` 0.8.1. `uv.lock` 변경 없음.

## v0.8.2 — UX 완성도 개선 · 업데이트 10분 알림 · 마이크 테스트 · 무료 명령 예제 · Whisper 무음·환각 차단 · 말풍선 리디자인 (2026-12-25)

- **범위**: ① 10분 주기 업데이트 확인(ETag/304)과 우측 상단 종 배지·토스트·모달, ② 사이드바 구분선, ③ 입력창 마이크 버튼과 활성 애니메이션, ④ PC 마이크 선택·레벨 테스트·3초 녹음 들어보기, ⑤ 모델·생각 깊이 우측 상단 복귀, ⑥ 글래스모피즘 물방울 테마 전환, ⑦ 무료 명령어 예제 보기(카테고리·검색), ⑧ 첫 카드 "음성으로 내 PC 조작하기", ⑨ Whisper 무음·환각 차단과 소리 미달 안내, ⑩ 현재 대화 세션 통합, ⑪ freefall 확장·구어체 정규화·Win 조합키·Drive 실전 수정, ⑫ 말풍선 리디자인, ⑬ Drive 개입 기준 완화와 Esc 안내.
- **업데이트**: `updates.py` 10분 TTL·600초 반복 스레드·`ETag`/`If-None-Match`·304 시 캐시 유지와 확인 시각만 갱신. `app.js`·`bell.js`에 종 아이콘 배지, 버전당 1회 토스트, [지금 업데이트] 모달 추가. `voice.input_device` 설정이 늘어 138→139개.
- **음성·마이크**: `routes_voice.py`에 마이크 장치 목록·레벨·녹음 API 추가. `voice.js`에 마이크 드롭다운, 레벨 막대와 "조금만 더 크게 말씀해 주세요." 안내, 3초 WAV 녹음 재생, 실제 freefall 목록을 쓰는 무료 명령어 예제 모달(128개) 추가. 마이크 버튼은 꺼짐 클릭 시 모드 모달, 켜짐 클릭 시 끄기, 활성 시 회전 그라데이션(모션 줄이기 존중).
- **STT**: 0.25초 미만·RMS 420 미만이면 STT 생략과 말풍선 안내. whisper.cpp에 `--no-speech-thold 0.6`·`--suppress-nst`·Silero VAD `--vad` 적용(공식 `ggml-silero-v6.2.0.bin`, 885,098바이트, SHA-256 `2aa269b7…6987` 실제 다운로드 검증). 응답 `no_speech_prob`와 한국어 환각 문구 필터.
- **freefall**: 구어체 정규화(끝 구두점·공백, 군더더기 부사, 끝 어미 제거, `조금/많이`와 `한 번 더` 보존)와 단독 외마디("켜/해/닫아/닫아줘/열어") AI 전달 가드. 동사·앱·사이트·폴더·스크롤 구어체 확장, `hanja`를 `VK_HANGUL(0x15)`로 수정.
- **Drive**: Win+R 순차 입력 허용(Win+L 차단), Drive 중 직접 조작 요청 도구 제외, 2.5초 내 같은 화면 재캡처 중복 방지, 마우스 이동·휠을 일시정지에서 제외하고 클릭·키 입력만 반응, 실행 중 "멈추려면 Esc 두 번" 안내. 음성 실행은 현재 열린 대화가 있으면 그 대화에서 이어감.
- **말풍선·UI**: Pillow RGBA 둥근 반투명 말풍선과 `UpdateLayeredWindow` 픽셀 알파, 좌우 두 말풍선·타자기·TTL·46px 아래 배치. 사이드바 구분선, 모델·생각 깊이 우측 상단 복귀, View Transitions 물방울 테마 전환(유리 링·블러·프리즘, DWM 타이밍 연동), 첫 카드 교체와 마이크 하이라이트.
- **검증**: 전체 pytest **1361 passed, 1 skipped** (2026-12-25, 326.90초, 로컬). CI Release 워크플로 전체 테스트도 통과. 신규 `tests/test_v082.py` 48개. CI(UTC) 자정 경계에서 스킬 날짜가 어긋나던 문제를 KST 기준 `_today()`로 고쳐 릴리스 워크플로 테스트를 통과시켰습니다. 소스 앱 브라우저 실측(구분선·종 모달·마이크 목록/레벨/녹음·명령 128개/검색·테마 전환·모델 위치), 실제 레이어드 말풍선 창 캡처 실측, 실제 Win+R "실행" 창 열림·Esc 닫힘 실측.
- **버전**: `src/broccoli/__init__.py`·`pyproject.toml`·`packaging/installer.iss` 0.8.2, 웹 자산 캐시 토큰 `20261224-v082`. `uv.lock` 변경 없음.
- **추가 수정**: `core/skills.py::_today()`를 KST 기준으로 바꿔 UTC CI 자정 경계에서 `last_used` 날짜가 하루 어긋나던 릴리스 워크플로 실패를 해결했습니다(테스트 1개 추가).
- **로컬 커밋**: `ee3c271` release(v0.8.2) + `ad431b8` fix(release) KST 날짜·문서 수치 갱신.
- **Release 워크플로**: run 51650019976 성공(약 8분 30초). 첫 시도 run 51648575952는 CI UTC 날짜 경계에서 `tests/test_m3_3.py::test_mark_skill_used_records_last_used` 1건이 실패했고, `_today()` KST 기준 수정·테스트 추가 후 태그를 옮겨 재푸시해 통과했습니다.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.8.2 (정식 게시, draft 아님). 태그·main `ad431b8`. 자산 `Broccoli-Setup-0.8.2.exe` **70,038,495 B(66.8 MB)**, sha256 `37b8435256f4e8436d99a747b2da95b46fabbf61c3e89a2aaa2122c777d0a4da`(digest·`.sha256` 91 B·내려받아 재계산 모두 일치), `Broccoli-Setup-0.8.2.exe.sha256` 91 B. 기존 `v0.7.3-ci-check` Draft는 그대로입니다.
- **소개 페이지**: 루트 `index.html`과 `docs/landing/index.html` 동일하게 v0.8.2·`Broccoli-Setup-0.8.2.exe`·세부 설정 139개 반영. Pages `built @ ad431b8`, 라이브 HTML에서 v0.8.2 링크 5곳·139개 확인, `releases/latest/download/Broccoli-Setup-0.8.2.exe` HTTP 200·Content-Length 70,038,495.

## v0.8.3 — 핫픽스 7건 (2026-12-25)

- **범위**: ① 무료 열기 명령 우선 라우팅·말줄임표 정리, ② PTT 재발화 시 이전 작업 즉시 취소(선점), ③ 크롬·열린 탭에서 사이트 열기 안정화, ④ 짧게 누름/소리 작음 안내 문구 분리, ⑤ 실행 중 "콜리가 생각 중이에요" 스피너, ⑥ 새 PTT 시 이전 답변 초기화·배지 8px 간격, ⑦ PTT 종료·취소·Drive 종료 시 배지 즉시 숨김.
- **freefall**: `normalize()`가 `…`, `...`, `⋯`, 끝 구두점·따옴표를 제거하고 "크롬좀"처럼 붙은 군더더기와 `줘라/주라` 어미를 처리. "크롬 창" 별칭 추가. `_BROWSER_TAB_RE`로 "크롬 열린 탭에서 유튜브 실행"을 `open_tab` 로컬 명령으로 파싱하고, 명령 목록은 128→130개가 됐습니다.
- **Drive**: `LocalExecutor`의 `open_tab`은 앞 창이 브라우저면 `Ctrl+T` → URL 입력 → `Enter`, 아니면 기본 브라우저 URL 열기. `DriveController.clear_badge()`·`reset()`이 오버레이 `clear_badge()`까지 호출하도록 수정.
- **voice**: `VoiceEngine._preempt_previous()`가 새 PTT·새 명령 시 epoch 증가, 대기 확인 취소, 활성 Drive 취소, 배지·Esc 안내 제거. 전사 중 재발화는 `preempted`로 이전 결과를 폐기. `follow_run`에 `is_current`·`thinking_fn`을 추가해 오래된 결과가 새 말풍선을 덮지 않게 하고 단계 중에는 스피너를 유지. 0.25초 미만은 `SHORT_PRESS_MESSAGE`, 시간 충분·저음량은 `QUIET_MESSAGE`. `cancel_recording`·`VoiceRuntime.stop()`·`routes_voice` PTT 끄기가 배지를 즉시 지웁니다.
- **overlay**: `show_thinking("콜리가 생각 중이에요")`, 회전 각도(1초 360도)와 45ms 타이머 갱신, Pillow 스피너 렌더. `BADGE_GAP=8`으로 배지를 말풍선 위 바깥 8px에 배치. `show_listening()`은 이전 답변·생각 중·배지·Esc 안내를 초기화.
- **검증**: 전체 pytest **1398 passed, 1 skipped** (2026-12-25, 311.75초, 로컬 최종). CI Release 워크플로 전체 테스트도 통과. 신규 `tests/test_v083.py` 37개. 실제 네이티브 말풍선 창에서 배지 8px 분리와 "콜리가 생각 중이에요" 스피너를 화면 캡처로 확인.
- **버전**: `src/broccoli/__init__.py`·`pyproject.toml`·`packaging/installer.iss` 0.8.3. 웹 자산 변경이 없어 캐시 토큰 `20261224-v082` 유지. `uv.lock` 변경 없음.
- **로컬 커밋**: `a347469` release(v0.8.3).
- **Release 워크플로**: run 51656419598 성공. 전체 테스트·PyInstaller·Inno·attestation·게시 통과.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.8.3 (정식 게시, draft 아님). 태그·main `a347469`. 자산 `Broccoli-Setup-0.8.3.exe` **70,048,752 B(66.8 MB)**, sha256 `60f6577b8b583fd65d2efd5e00ab7608d0e2bd8155c9853ff550df0a5a7437ba`(digest·`.sha256` 91 B·내려받아 재계산 일치), `.sha256` 91 B.
- **소개 페이지**: 루트 `index.html`과 `docs/landing/index.html` 동일하게 v0.8.3·`Broccoli-Setup-0.8.3.exe`·업데이트 안내 반영. Pages `built @ a347469`, 라이브 HTML에서 v0.8.3 링크 5곳·139개 확인, `releases/latest/download/Broccoli-Setup-0.8.3.exe` HTTP 200·Content-Length 70,048,752.

## v0.8.4 — 음성 인식률 개선 · Drive 응답 속도 · 테마/단축키/복구 (2026-12-25)

- **범위**: ① 로컬 Whisper Small(CPU 전용) / Large-v3-turbo-q5_0(GPU 전용·CUDA) 선택과 NVIDIA 그래픽 카드 스캔·설치, ② 한·영 혼합 `initial_prompt` 힌트(서버 `--language auto`), ③ Large(GPU) 백그라운드 무음 워밍업, ④ Drive 스크린샷 WebP·좌표 역변환·원본 PNG 안전장치, ⑤ 음성·Drive 전용 빠른 모델 분리와 키 없음 폴백, ⑥ Drive 연속 스크린샷 최신 1장 예산·빈 응답 복구·브라우저 검색창 Ctrl+L 우선, ⑦ 테마 원형 전환 애니메이션 수정, ⑧ 전역 단축키 모달 클릭 후 대기·문구 수정.
- **Whisper 모델·GPU**: `voice.local_model`(기본 small)과 `drive.fast_model` 설정 키 추가(139→141개). 공식 Large 모델(574,041,195 B, SHA-256 `394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2`)과 CUDA b5907 zip(735,571,214 B, SHA-256 `34f872ce724ca1ff0a4afca481853e5ee74250f8cb22153e499f953562846039`)을 코드에 고정하고 실제 전체 다운로드 해시 일치를 확인했습니다. `nvidia-smi`·`nvcuda.dll` 확인, 설치 전 스캔 강제, CUDA zip `Release/` 안전 압축 해제, small·large 매니페스트 병합·캐시 분리. Large 설치 진행률이 100을 넘던 버그를 `55 + p*0.44` 로 고쳤습니다.
- **프롬프트·인식**: 로컬 전사 요청은 `language` 필드 없이 `prompt`(한국어 명령·영문 앱/기능 용어) 힌트를 싣고, whisper-server 기본 언어가 `en`이라 한국어가 영어로 번역되던 문제를 서버 시작 인자 `--language auto`로 보정했습니다. Silero VAD·`no_speech_thold`·환각 필터·freefall 정규화 회귀 테스트 유지.
- **워밍업**: Large 서버 준비 직후 백그라운드 스레드에서 0.5초 무음 WAV를 `vad=false`로 1회 전송하고, 시작·추론 락으로 동시 발화를 안전하게 대기시킵니다. 예열 결과는 채팅·말풍선에 표시하지 않고 실패 시 warning 로그만 남깁니다. RTX 5060 Ti 실측: 예열 4.855초(서버 기동 포함, 드라이버 캐시 데워진 상태), 예열 후 첫 실제 요청 0.197·0.205·0.193초(예열 전 첫 요청 29.43초).
- **Drive WebP·좌표**: WebP quality 80 method 6, 미지원 공급자/모델은 PNG 폴백, 축소 캡처 좌표 역변환과 `format="png"` 원본 재시도·연속 2회 실패 시 자동 PNG. 실제 화면 캡처 1920x1080→1600x900에서 WebP 69,998 B vs PNG 1,158,485 B(94.0% 절감), PSNR 39.18 dB.
- **Drive 복구·Ctrl+L**: Drive 컨텍스트의 이전 `drive_screenshot` 이미지는 `[이전 화면 캡처 생략됨]` 텍스트로 바꿔 최신 1장만 유지합니다. 이미지 포함 빈 응답은 PNG↔WebP 변환·축소와 복구 힌트로 재시도하고 `chat_result`의 `finish_reason`·`response_chars`·`http_status`를 로그에 남깁니다. "현재 브라우저 검색창에 ~ 검색해줘"·"주소창에 ~ 쳐줘"는 freefall `address_input`으로 브라우저 포커스 확인 후 `Ctrl+L` → 입력 → `Enter` 처리하며 Drive 프롬프트에도 명시했습니다.
- **UI**: 테마 전환은 `.theme-drop`·유리 링을 제거하고 클릭 버튼 중심 `clip-path: circle()` 500ms ease-in-out으로 교체, DWM 타이틀바 동기화·잔상 정리·연속 클릭 가드·`focus-visible`만 유지. 단축키 모달은 박스를 클릭한 뒤 대기 시작, 왼쪽 클릭 오류 제거, 예시를 `Ctrl+Space, Shift+F9, 마우스 측면 버튼`으로 통일.
- **검증**: 전체 pytest **1470 passed, 1 skipped** (2026-12-25, 321.28초, 네트워크 없이). 기준선 1398개에서 신규 72개(`tests/test_v084_*.py` 7개 파일) 추가. 실제 브라우저 실화면에서 모델 선택·GPU 스캔(RTX 5060 Ti)·최초 설정 모달·단축키 세 흐름·테마 양방향 프레임·PTT 0.2초대 응답을 확인했습니다.
- **버전**: `src/broccoli/__init__.py`·`pyproject.toml`·`packaging/installer.iss` 0.8.4, 웹 자산 캐시 토큰 `20261225-v084`. `uv.lock` 변경 없음.
- **로컬 커밋**: `78bcc74` release(v0.8.4).
- **Release 워크플로**: run 51703157938 성공(약 8분 40초). 전체 테스트·PyInstaller·Inno·attestation·게시 통과.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.8.4 (정식 게시, draft 아님). 태그·main `78bcc74`. 자산 `Broccoli-Setup-0.8.4.exe` **70,078,719 B(66.8 MB)**, sha256 `a86ebc462aa12d94bc360dbfa9b81b452870664a3b4bb90167f841ef2f09f49f`(digest·`.sha256` 91 B·내려받아 재계산 일치), `.sha256` 91 B.
- **소개 페이지**: 루트 `index.html`과 `docs/landing/index.html` 바이트 동일(sha256 `3286949b…3fa6`), v0.8.4·`Broccoli-Setup-0.8.4.exe`·세부 설정 141개 반영. Pages `built @ 78bcc74`, 라이브 HTML 200(59,207 B)이 로컬과 동일, v0.8.4 3곳·Setup 링크 href 3곳(파일명 5곳)·141개 2곳·구 0.8.3 0곳 확인. `releases/latest` → v0.8.4, `releases/latest/download/Broccoli-Setup-0.8.4.exe` HTTP 200·Content-Length 70,078,719.

## v0.8.4.1 — Drive 마지막 빈 응답 실패 핫픽스 (2026-12-25)

- **원인**: `src/broccoli/core/runner.py`의 빈 응답 복구 분기가 `not last_has_img and not drive_ctx` 조건 때문에 Drive/스크린샷 직후에는 `recover_empty_final_summary()`를 타지 않고 `empty_response_guard` 실패 배너로 끝났습니다. 실제 실패 2건(`r_673decb8dc2b` 7단계·`r_14e64b9c2ab6` 3단계) 모두 도구 단계는 `succeeded`였고 마지막이 `drive_screenshot`이었습니다.
- **수정**: 도구 결과 뒤 빈 응답 재시도가 소진되면 Drive/이미지 여부와 관계없이 이미지 없는 최종 요약 요청으로 정상 완료합니다. 최종 요약 요청도 비어 있으면 완료된 도구 목록 기반 텍스트로 마무리합니다.
- **진단**: 빈 응답마다 `empty_response` 실행 이벤트에 `finish_reason`·`response_chars`·`http_status`·`model`·`completion_tokens`를 저장하고, 재시도 소진 시 `empty_response_recovery` 이벤트와 warning 로그를 남깁니다. 기존 0.8.4 일반 창 모드에서는 warning 로그 파일이 생성되지 않아 과거 실패 실행의 `finish_reason`·`http_status`는 복구할 수 없었고, DB `llm_usage`의 실제 기록은 provider `opengateway`, model `deepseek/deepseek-v4.1-flash-ultrafast`, 마지막 3회 `completion_tokens` 43/87/241(화면 내용 0자)이었습니다.
- **테스트**: `tests/test_v0841_drive_summary.py` 2개 추가(Drive 7단계 뒤 빈 응답 3회 정상 완료, 최종 요약까지 비어도 완료 도구 텍스트로 정상 완료). 기존 빈 응답 3회 테스트를 새 동작에 맞게 갱신. 전체 **1472 passed, 1 skipped** (2026-12-25, 337.52초, 네트워크 없이). 가짜 공급자에 `finish_reason` 응답 필드 추가.
- **추가 수정**: 4단계 버전(`0.8.4.1`)을 업데이트 확인이 `None`으로 해석해 새 버전을 놓치던 문제를 `src/broccoli/core/updates.py`의 `parse_version`·`is_newer`에서 고쳤습니다. `tests/test_m3_7_updates.py`에 4단계 버전 비교 검증을 추가했습니다.
- **버전**: `src/broccoli/__init__.py`·`pyproject.toml` 0.8.4.1, `packaging/installer.iss` AppVersion 0.8.4.1·VersionInfoVersion 0.8.4.1. `uv.lock` 변경 없음.
- **로컬 커밋**: `15dd5f0` release(v0.8.4.1).
- **Release 워크플로**: run 51711053813 성공(약 13분, 대기 포함). 전체 테스트·PyInstaller·Inno·attestation·게시 통과.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.8.4.1 (정식 게시, draft 아님, 2026-12-25T02:53:42Z). 태그·main `15dd5f0`. 자산 `Broccoli-Setup-0.8.4.1.exe` **70,071,425 B(66.8 MB)**, sha256 `4348e746d871638ae211dfd0851b39e4baecab0678f28f0f9dd2c6a89fa1aa26`(digest·`.sha256` 93 B·내려받아 재계산 일치).
- **소개 페이지**: 루트 `index.html`과 `docs/landing/index.html` 바이트 동일(sha256 `b321ede6…9aaf`), v0.8.4.1·`Broccoli-Setup-0.8.4.1.exe`·세부 설정 141개 반영. Pages `built @ 15dd5f0`(run 51711049113 성공), 라이브 HTML HTTP 200(59,157 B)이 로컬과 동일, v0.8.4.1 3곳·Setup 링크 href 3곳(파일명 5곳)·141개 2곳·구 0.8.4 0곳 확인. `releases/latest` → v0.8.4.1, `releases/latest/download/Broccoli-Setup-0.8.4.1.exe` HTTP 200·Content-Length 70,071,425·`.sha256` HTTP 200.


## v0.8.5 — v0.8.4.1 동일 내용 3자리 버전 재릴리스 (2026-12-25)

- **이유**: 기존 `v0.8.4` 앱의 `core/updates.py` `parse_version()`은 3자리 버전(`X.Y.Z`)만 해석해 `v0.8.4.1` 업데이트 알림이 뜨지 않았습니다. 기능 코드는 그대로 두고 같은 내용을 3자리 버전 `v0.8.5`로 재릴리스해 v0.8.4 사용자도 인앱 업데이트 알림을 받게 했습니다.
- **변경**: 버전 표기만 갱신 — `src/broccoli/__init__.py`·`pyproject.toml` 0.8.5, `packaging/installer.iss` AppVersion·VersionInfoVersion 0.8.5. `README.md`·`docs/PROGRESS.md`·`docs/RELEASE-0.8.5.md`·루트 `index.html`·`docs/landing/index.html`(바이트 동일) v0.8.5·`Broccoli-Setup-0.8.5.exe`. 기능 코드·`uv.lock` 변경 없음. `docs/RELEASE-0.8.4.1.md`는 이력으로 유지.
- **테스트**: 현재 버전 가드 `tests/test_m4_3_bundle.py`의 `v0.8.4.1` → `v0.8.5`만 갱신(과거 이력 테스트 `test_m3_7_updates.py`·`test_v0841_drive_summary.py` 유지). 전체 **1472 passed, 1 skipped**.
- **로컬 커밋**: `319f5a1` release(v0.8.5).
- **Release 워크플로**: run 51713549822 성공(약 12분 30초). 전체 테스트·PyInstaller·Inno·attestation·게시 통과.
- **GitHub Release**: https://github.com/KIMROTT/bro_coli/releases/tag/v0.8.5 (정식 게시, draft 아님, prerelease 아님, 2026-12-25T03:12:49Z). 태그·main `319f5a1`. 자산 `Broccoli-Setup-0.8.5.exe` **70,071,325 B(66.8 MB)**, sha256 `f646c4385744b7c10599326e8f2855c9193ecd3ddb229fdd3e01e9a3e1591134`(digest·`.sha256` 91 B·내려받아 재계산 일치), `.sha256` 91 B. v0.8.4.1 릴리스는 그대로 유지.
- **소개 페이지**: 루트 `index.html`과 `docs/landing/index.html` 바이트 동일(sha256 `0da642c9…3e1c`), v0.8.5·`Broccoli-Setup-0.8.5.exe`·세부 설정 141개 반영. Pages `built @ 319f5a1`(run 51713546336 성공), 라이브 HTML HTTP 200(59,141 B)이 로컬과 동일, v0.8.5 3곳·Setup 링크 href 3곳(파일명 5곳)·141개 2곳·구 0.8.4.1 0곳 확인. `releases/latest` → v0.8.5, `releases/latest/download/Broccoli-Setup-0.8.5.exe` HTTP 200·Content-Length 70,071,325·`.sha256` HTTP 200.
