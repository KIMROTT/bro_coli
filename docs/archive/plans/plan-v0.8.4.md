# 브로콜리 v0.8.4 계획서: 한국어 인식률 개선 + 음성·Drive 응답 속도

- 상태: **구현·검증 완료, 승인 대기(로컬 변경만 존재)**. commit / push / tag / release 는 승인 전까지 하지 않았습니다.
- 기준선: `main` `6b3e1ff` (v0.8.3, 최신 릴리스), 버전 0.8.3(릴리스 단계에서 0.8.4 로 올릴 예정, 아직 미변경).
- 기준선 테스트 실측(2026-12-25, 이 PC): `.venv/Scripts/python.exe -m pytest -p no:warnings -o addopts="" -q --color=no` → **1398 passed, 1 skipped in 327.77s**. 최종 변경 후 같은 명령 재실행 → **1470 passed, 1 skipped in 321.28s**.
- 공통 유지: `uv.lock` 변경 없음, 새 외부 의존성 없음, API 키 원문은 응답·로그·화면에 넣지 않음.

## 1. 현황 실측 (코드·자산 확인 결과)

| 항목 | 현재 코드/사실 | 근거 |
|---|---|---|
| 로컬 Whisper 모델 | `ggml-small.bin` 하나만 고정. `MODEL_NAME/MODEL_URL/MODEL_SHA256/MODEL_SIZE` 상수 하나뿐 | `src/broccoli/core/stt.py:35-38`, `:80-81` |
| 설치 흐름 | `_install_worker`가 CPU용 `whisper-bin-x64.zip` → small 모델 → VAD 순서로 내려받고 SHA-256 검증·`Release/`만 안전 압축 해제 | `stt.py:461-538` |
| 설치 API | `POST /api/voice/stt/install`이 모델 인자 없이 `start_install(settings)` 호출, 상태에 `installed`는 small 기준 하나 | `api/routes_voice.py:200-213`, `stt.py:556-563` |
| 로컬 모델 실행 | `LocalWhisperServer`가 `whisper/bin/whisper-server.exe`(CPU 빌드)와 small 모델만 실행 | `stt.py:254-300` |
| 전사 요청 | 멀티파트에 `language=ko` 고정, `initial_prompt`/`prompt` 힌트 없음 | `stt.py:304-308` |
| whisper.cpp b5907 서버 | 멀티파트 힌트 필드 이름은 `initial_prompt`가 아니라 **`prompt`** (`req.has_file("prompt")` → `params.prompt`). `carry_initial_prompt`, `vad`, `no_speech_thold`, `suppress_non_speech` 지원. CUDA 빌드 GPU 사용은 기본 켜짐이고 `-ng/--no-gpu`로 끔 | GitHub `ggml-org/whisper.cpp` 태그 `b5907` `examples/server/server.cpp:531-601`, `examples/server/README.md:42-56,82-83` |
| Large 모델 자산 실측 | HuggingFace `ggerganov/whisper.cpp` `ggml-large-v3-turbo-q5_0.bin`: 크기 **574,041,195 B**, SHA-256 **`394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2`**. small은 기존 값(487,601,967 B, `1be3a9b2…`)과 일치 | HuggingFace tree API, HTTP HEAD(2026-12-25) |
| CUDA 실행 파일 자산 실측 | 공식 릴리스 b5907 `whisper-bin-win-cuda-12.4.0-x64.zip`: **735,571,214 B**, GitHub digest `sha256:34f872ce724ca1ff0a4afca481853e5ee74250f8cb22153e499f953562846039`. 기존 `whisper-bin-x64.zip`(9,168,428 B)은 CPU DLL만 들어 있어 CUDA 실행 불가 | GitHub Releases API b5907 assets, 로컬 `whisper/bin` 파일 목록 확인 |
| 이 PC GPU 실측 | `nvidia-smi` 실행 가능, **NVIDIA GeForce RTX 5060 Ti**, 드라이버 621.40, VRAM 16,311 MiB, compute capability 12.0, `C:\Windows\System32\nvcuda.dll` 존재 | 이 PC에서 `nvidia-smi --query-gpu=...` 실측 |
| GPU 스캔 기능 | 없음. 상태 응답에 GPU 정보 없음 | `core/voice.py:802-841` |
| Drive 스크린샷 | `take_screenshot`은 `max_width` 초과 시 축소 후 항상 PNG 저장. 촬영 원본 크기/축소 배율은 저장하지 않음. 축소본을 보내고도 모델이 준 좌표를 그대로 화면 좌표로 사용해 축소 시 클릭 위치가 어긋남 | `core/drive.py:313-346`, `:385-432`, `tools/drive.py:44-88` |
| 이미지 전송 | 첨부 `image/webp` 저장·읽기·전송 경로는 이미 지원(공급자 어댑터가 `mime`을 그대로 data URL/블록에 실음) | `core/attachments.py:25-31,110-160`, `llm/openai_compat.py:142-145`, `llm/anthropic.py:100-102` |
| WebP 지원 판별 | 없음. 공급자/모델별 이미지 포맷 지원 여부를 묻는 함수 없음 | `llm/registry.py` |
| 모델 선택 | 실행마다 `fallback.resolve_chain` 결과(1순위 + 폴백)를 그대로 사용. Drive 전용 모델 설정 없음 | `core/runner.py:2061-2067`, `llm/fallback.py:175-217` |
| 도구 컨텍스트 | `ToolContext`에 현재 실행 모델 정보가 없음 | `tools/base.py:19-34`, `core/runner.py:938-949` |
| 음성 UI | 설정 화면(`voice.js`)에 OpenAI/로컬 whisper.cpp 선택과 설치 버튼만 있음. 음성 켤 때 모드 선택 모달은 있으나 모델 선택/GPU 스캔 없음 | `web/voice.js:82-89,322-354` |
| 온보딩 | `onboarding.js`는 AI 연결만 다룸. 음성 설정 단계 없음 | `web/onboarding.js:195-333` |
| 설정 키 | `USER_SETTING_KEYS` 137개 + 목록/숫자/불리언 합계 139개 고정 테스트 있음 | `api/routes_settings.py:26-93`, `tests/test_m4_5.py:72-84` |
| 보존해야 할 기존 테스트 | 스크린샷 PNG 매직 검사(`test_v081_drive_overlay.py:188-190`), 로컬 서버 인자·전사 필드 검사(`test_v082.py:376-420`), `whisper_installed` 1인자 monkeypatch(`test_v082.py:396`), 설정 키 수 139(`test_m4_5.py:84`), `voice.js?v=20261224-v082` 캐시 문자열(`test_v081_web.py:116`) | 각 파일 |

## 2. 설계안

### A. 로컬 Whisper 모델 선택(Small / Large) + GPU 스캔

1. **모델 정의표** (`core/stt.py`)
   - `WHISPER_MODELS` 딕셔너리로 분리.
     - `small`: `ggml-small.bin`, 기존 URL/해시/크기, 실행 `cpu`, 라벨 "Small (CPU 전용)".
     - `large`: `ggml-large-v3-turbo-q5_0.bin`, `https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin`, SHA-256 `394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2`, 574,041,195 B, 실행 `cuda`, 라벨 "Large-v3-turbo-q5_0 (GPU 전용)".
   - `WHISPER_CUDA_ZIP_URL/SHA256/SIZE` 추가: 공식 b5907 CUDA 12.4.0 x64 zip(위 실측값). Large는 CPU 빌드로 실행할 수 없으므로 CUDA 실행 파일을 같은 해시 검증·압축 해제 흐름으로 내려받아 `whisper/bin-cuda/`에 둔다. small은 기존 CPU zip과 기존 파일 레이아웃을 그대로 써서 기존 설치를 재사용한다.
   - 기존 상수 이름(`MODEL_NAME/MODEL_URL/MODEL_SHA256/MODEL_SIZE`)은 small 값으로 유지해 기존 테스트와 호환한다.

2. **설치 상태·매니페스트**
   - 매니페스트 `installed.json`에 `models: {small: {...}, large: {...}}`를 추가하되, 기존 소유자의 파일(최상위 `model`, `model_sha256`, `model_size`)도 small 설치로 인정한다.
   - `whisper_model_installed(settings, model)` 신규. large는 모델 파일 크기/해시 + `bin-cuda/whisper-server.exe` 존재 + 매니페스트의 `cuda_zip_sha256` 일치까지 확인.
   - `whisper_installed(settings)`는 "지금 선택된 모델(`voice.local_model`, 기본 `small`)이 설치됐는가"로 유지한다. 1인자 시그니처를 유지해 기존 테스트 monkeypatch와 호환.
   - 기존 small 설치 사용자가 Large를 고르면 small 파일은 유지하고 large 자산만 추가 내려받는다.

3. **GPU 스캔** (`stt.scan_gpu()`)
   - `nvidia-smi`(PATH 또는 `C:\Windows\System32\nvidia-smi.exe`)를 숨김 창으로 실행해 GPU 이름·드라이버·VRAM·compute capability를 읽고, `nvcuda.dll` 존재를 함께 확인.
   - 반환: `{ok, gpus:[{name, driver, memory_mb, compute_cap}], reason, message}`.
     - GPU 없음/명령 없음: `ok=False`, "NVIDIA 그래픽 카드(CUDA)를 찾지 못했어요. Small 모델을 사용해 주세요."
     - 드라이버/CUDA DLL 없음: 이유를 적고 Small 안내.
     - 성공: "NVIDIA 그래픽 카드(CUDA)를 찾았어요: RTX ...".
   - 새 API `POST /api/voice/stt/gpu-scan` (인증 필수). 스캔은 버튼을 눌렀을 때만 실행하고 1.5초 상태 폴링에서는 호출하지 않는다.

4. **설치 API·진행률**
   - `POST /api/voice/stt/install` 요청 본문 `{model: "small"|"large"}` 지원(기본은 선택된 모델).
   - Large 설치 요청 시 서버에서 GPU 스캔을 다시 확인하고 불가하면 422로 이유+Small 안내를 반환한다.
   - `start_install(settings, model="small", background=True)`로 확장. Large 진행률은 CUDA zip 0~55%, 모델 55~99%, VAD 99~100%로 나눠 기존 로딩바(`progress`)를 그대로 쓴다. VAD 모델은 small/large 공용 1개만 받는다.
   - CUDA zip도 기존 `_safe_extract_zip`를 재사용한다(zip 내부 `Release/` 경로 확인, 필요 시 CUDA zip 구조에 맞게 허용 접두어만 추가).

5. **실행 고정**
   - `LocalWhisperServer`가 선택 모델을 읽어 small이면 기존 CPU exe(`whisper/bin/whisper-server.exe`), large면 `whisper/bin-cuda/whisper-server.exe`를 실행한다. large 실행 인자에 `-m <large>`를 넘기고 GPU를 기본 사용한다(CPU 고정 small은 기존 인자 유지).
   - 캐시 키를 `data_dir|model`로 분리하고, 설정에서 모델을 바꾸면 `stop_local_servers()`로 기존 서버를 내린다.
   - GPU 빌드 실행 파일이 없거나 실행 직후 종료되면 "Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요" 안내와 함께 Small 사용을 권한다.

6. **설정·상태**
   - 새 설정 키 `voice.local_model` (기본 `"small"`, `"small"|"large"`만 허용) 추가.
   - `PUT /api/voice/config`에 `local_model` 필드 추가. `stt_backend="local"` 검증은 "선택 모델 설치 여부"로 바꾼다. Large로 바꿀 때 설치는 아직 안 됐어도 선택 저장은 허용하고, backend를 local로 켜는 시점에 설치를 요구한다.
   - `/api/voice/status`에 `local_model`, `small_installed`, `large_installed`, `local_installed`(선택 모델 기준), `cuda_ready`(최근 스캔 캐시 없이 bool 아님, 별도 스캔 API 결과 사용), `install.model`을 추가한다.

7. **UI**
   - 설정 › 음성 · PTT의 로컬 whisper.cpp 박스에 Small / Large 두 선택지(라디오) 추가.
   - Large 선택 시(신규 설치·기존 Small 사용자 변경 모두) "Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요" 문구와 **[그래픽 카드 스캔하기]** 버튼 표시. 스캔 성공 전에는 [설치] 비활성화, 실패 시 이유 표시와 "Small 모델을 사용해 주세요" 안내. 스캔 성공 시 [설치] 활성화.
   - 최초 음성 설정 모달: 음성 제어를 처음 켤 때(로컬 저장소 1회 표시) 같은 두 선택지와 GPU 스캔·설치 안내를 담은 `음성 인식 준비` 모달을 띄우고 [나중에]로 닫을 수 있다. 모달과 설정 화면은 같은 렌더/핸들러를 공유한다.

### B. 한국어·영어 혼합 인식률 개선 (initial_prompt)

- whisper.cpp 서버의 실제 필드는 `prompt`이므로 로컬 `/inference` 멀티파트에 `prompt=<한국어 기본 명령어 + 영문 앱/기능 용어 힌트>`를 싣는다.
- `language=ko` 고정 필드는 로컬 요청에서 넣지 않는다(영어 명령어·한영 혼합 발화 유지). OpenAI STT 경로는 기존 동작을 건드리지 않는다.
- **실측 보정**: b5907 `whisper-server.exe --help` 확인 결과 서버 기본 `-l LANG`이 `en`이라 language 를 아예 빼면 한국어 TTS 발화("현재 브라우저 검색창에…")가 영어로 번역돼 나왔다("Currently, the best trend…"). 고정 언어 대신 서버 시작 인자에 `--language auto`를 넘겨 자동 감지하게 하고, 요청 멀티파트에는 여전히 `language` 필드를 넣지 않는다. 같은 한국어 TTS 로 재시험해 "현재 브라우저 검색창의 최신 유행 음악 장르 검색해줘."로 한국어 인식됨을 확인했다.
- `KOREAN_INITIAL_PROMPT` 상수 예: "한국어 음성 명령: 크롬 열어줘, 유튜브 검색해줘, 아래로 스크롤, 화면 캡처, 클릭해줘, 복사해줘. 앱과 기능 용어: Chrome, Edge, YouTube, Google, Gmail, Notion, Slack, Discord, Spotify, VS Code, GitHub, Ctrl+C, Ctrl+V, Ctrl+S, Ctrl+Z, Alt+Tab, Enter, Escape, Drive, screenshot, click, scroll, type, open tab, browser."
- Silero VAD(`--vad`, `vad=true`)와 `no_speech_thold=0.6`, `suppress_non_speech=true`, `drop_hallucination`, `freefall.normalize`는 그대로 유지하고 회귀 테스트를 추가한다.

### C. Drive 스크린샷 WebP 전송 + 좌표 역변환 + PNG 안전장치

1. **포맷 선택**
   - `registry.supports_webp(provider_id, model)` 추가: openai·gemini·anthropic은 WebP 지원으로 판단, custom·local·opengateway(모델별 보장 없음)는 미지원으로 보수 판단해 PNG로 폴백.
   - `ToolContext`에 `provider`, `model` 필드를 추가하고 `_tool_context`가 현재 실행 대상(fast 모델 쓰는 Drive 실행이면 fast 모델)을 채운다. `drive_screenshot`은 이 값으로 WebP 지원 여부를 판별한다. 모델 정보가 없으면 PNG로 폴백한다.
   - `take_screenshot(..., fmt="auto", allow_webp=True, force_png=False)`:
     - WebP: 축소본(`max_width`, 기본 1600)을 RGB로 `WEBP quality=80, method=6` 저장.
     - PNG 폴백: 기존처럼 축소본 PNG.
     - `fmt="png"`(정밀 재시도): 축소하지 않은 **원본 해상도 PNG**.
   - 반환/첨부 파일명은 실제 포맷에 맞춰 `.webp` 또는 `.png` 사용. 첨부 저장은 기존 `attachments.save_upload` 흐름 재사용(WebP 이미 지원).

2. **좌표 역변환**
   - 캡처 시 원본 크기(`orig_w`, `orig_h`), 전송 크기(`out_w`, `out_h`), 화면 원점(`origin_x`, `origin_y`)을 계산해 `last_shot["coord"]`에 저장.
     - 화면 캡처: `screen_size_fn()`의 좌표가 이미지 크기와 일치하면 그 left/top을 원점으로 사용, 아니면 0,0.
     - 창 캡처: `foreground_rect()`가 이미지 크기와 일치하면 그 left/top을 원점으로 사용.
   - `mouse_action`의 click/double/right/drag 좌표는 "스크린샷 픽셀 좌표"로 해석해 `screen_x = origin_x + x * (orig_w / out_w)`(y 동일)로 변환한 뒤 기존 `_check_point`(화면 경계 검사)를 적용한다. 축소하지 않은 캡처이면 배율 1.0이라 기존 동작과 같다.
   - `shots` 응답에 `format`, `mime`, `original_width`, `original_height`를 추가하고 도구 설명에 "좌표는 스크린샷 픽셀 기준이며 서버가 원본 화면 좌표로 변환한다"를 명시한다.

3. **정밀 클릭·연속 실패 안전장치**
   - `drive_screenshot` 인자에 `format: "auto"|"webp"|"png"` 추가(기본 auto). `png`는 원본 해상도 PNG로 재시도하는 용도.
   - 컨트롤러가 `failure_streak`를 관리한다: 조작 후 다음 캡처에서 화면 지문 변화가 임계값 이하이면 +1, 화면이 바뀌면 0. `failure_streak >= 2`이면 `auto`여도 자동으로 원본 해상도 PNG를 보내고 응답 note에 "연속으로 화면이 바뀌지 않아 원본 PNG로 다시 보냅니다"를 적는다. 새 Drive 실행 시작·reset·긴급 정지에서 0으로 초기화.
   - 스크린샷 범위 밖 좌표로 클릭하려 하면 기존 화면 경계 오류에 더해 "drive_screenshot(format='png')로 다시 캡처" 안내를 넣는다.

### D. Drive·음성 명령 전용 초고속 모델 분리

- 새 설정 키 `drive.fast_model`: null 또는 `{provider, model}`. 기본 null이면 기존 대화 모델을 그대로 사용한다.
- `PUT /api/settings` 검증은 `AUX_SETTING_KEYS`와 같은 `{provider, model}` 규칙을 적용한다. 스냅샷 기본값은 null.
- `runner.execute_run`:
  - `drive_mode` 실행이고 `drive.fast_model`이 있으면 `fallback.target_registered`로 키/등록 여부 확인.
  - 사용 가능하면 1순위 대상을 fast 모델로 바꾸고 뒤에 기존 체인(중복 제외)을 폴백으로 붙인다.
  - 키가 없으면 기존 대화 모델 체인을 그대로 쓰고 `notice` 이벤트 "음성·화면 조작 전용 빠른 모델의 API 키가 없어 일반 대화 모델로 진행해요."를 남긴다.
  - 일반 대화 실행은 fast_model을 무시한다.
- `/api/voice/status`에 `fast_model`(설정값), `fast_model_ready`(키/등록 여부), `fast_model_note`(없으면 폴백 안내)를 추가한다.
- 설정 › 음성 · PTT에 "음성·화면 조작 전용 빠른 모델" AI 회사 선택 + 모델 ID 입력(비우면 일반 대화 모델)과 안내 문구 추가. 저장은 `/api/settings`의 `drive.fast_model` 사용.

### E. 다크/라이트 테마 전환 애니메이션 수정 (추가 요구사항)

**현재 문제(실측 근거)**
- `web/app.js:578-645` `switchThemeWithBubble`: `setTheme(next)`가 `applyTheme()`를 즉시 호출해 화면 전체가 바로 바뀌고, 그 위에 `.theme-drop` 레이어(`style.css:2019-2027`의 radial-gradient + backdrop-filter)와 `::view-transition-new(root)`의 유리 링·프리즘 box-shadow(`style.css:2009-2017`)가 따로 얹혀 파란 빛줄기/잔상처럼 보임.
- `style.css:2011-2017` `::view-transition-new(root)`에 inset 3px·90px·160px 광택/프리즘과 `backdrop-filter`가 있어 전환 뒤에도 레이어가 남아 보임.
- 원 중심 계산은 `getBoundingClientRect` 중심을 쓰지만 `Math.round` 후 620ms 애니메이션 + `setTimeout(syncWindowTheme, 620*0.76)`이 있어 타이틀바가 늦게 바뀜.
- 전역 `:focus-visible` 외에 `.nav-item:focus` 정리 규칙이 없고 클릭 후 버튼에 포커스가 남음.

**수정 설계**
- `.theme-drop`과 `::view-transition-new(root)`의 유리 링/프리즘/backdrop-filter를 완전히 제거. `::view-transition-old(root)`는 정지, `::view-transition-new(root)`만 클릭 지점 원형 `clip-path: circle()`로 펼침.
- 클릭한 버튼의 `getBoundingClientRect()` 중심 `(left + width/2, top + height/2)`을 원점으로, 화면 네 모서리까지 닿는 반지름을 계산해 View Transitions API의 `document.documentElement.animate(..., { pseudoElement: "::view-transition-new(root)" })`로 500ms `ease-in-out` 실행.
- 전환이 끝나면(`anim.finished`/`transition.finished`/안전 타임아웃) 즉시 busy 가드 해제와 잔상 레이어 정리(`_cleanupThemeLayers`). View Transitions 미지원 또는 `prefers-reduced-motion: reduce`면 이전 배경색 레이어를 260ms 페이드아웃하는 폴백.
- Windows 타이틀바(DWM): 전환 시작 전 `applyTheme(..., {deferWindowTheme:true})`로 DOM만 바꾸고, `transition.ready`에서 원형 애니메이션을 시작하는 같은 시점에 `syncWindowTheme()`을 한 번 호출한다. 기존 620ms 지연 호출 제거.
- 빠른 연속 클릭: `_themeSwitching` 플래그로 전환 중 클릭을 무시하고, 타임아웃으로도 반드시 해제.
- 포커스 테두리: `.nav-item:focus { outline:none }`, `.nav-item:focus-visible`만 아웃라인 유지, `#btn-theme-toggle:focus:not(:focus-visible){outline:none}`. 마우스 클릭(`e.detail > 0`) 뒤에는 `themeBtn.blur()`로 포커스 정리(키보드 포커스는 유지).
- 검증: 다크→라이트·라이트→다크 양방향을 실제 브라우저 화면에서 클릭 후 프레임 캡처(0/100/250/500ms)로 확인하고, 전환 후 잔상 레이어 0개·포커스 outline 없음·타이틀바 동기화 호출을 확인한다.

### F. 전역 단축키 지정 모달 UX 수정 (추가 요구사항)

**현재 문제(코드 근거)**
- `web/voice.js:439-499` `openHotkeyModal`이 모달을 열자마자 전역 `keydown`/`mousedown` 리스너를 켜고, 안내 박스를 왼쪽 클릭하면 `mouse:left`를 검증해 "마우스 왼쪽·오른쪽 버튼은 일상 동작과 겹쳐서…" 오류가 뜸.
- `win_hooks.py:42` 문구가 "예: Ctrl+Shift+Space"라 Ctrl과 Shift를 둘 다 눌러야 하는 것처럼 보임.

**수정 설계**
- 모달을 열면 녹음 대기 상태는 꺼짐(`hotkeyArmed=false`). 안내 박스를 클릭하면 그때부터 녹음 대기(`is-recording` 스타일 + "지금 바로 단축키나 마우스 측면·가운데 버튼을 눌러 주세요"). 왼쪽/오른쪽 클릭은 대기 전환 또는 무시만 하고 절대 `mouse:left` 오류를 내지 않는다.
- 대기 중 Ctrl/Space, Shift/F9 같은 키 조합과 마우스 측면(x1/x2)·가운데 버튼을 검증한다. 접근성을 위해 박스에 포커스 후 Enter/Space로도 대기 시작.
- 안내·오류 예시를 "예: Ctrl+Space, Shift+F9, 마우스 측면 버튼"으로 통일하고, 실제 검증 로직에서 Ctrl+키, Shift+키, mouse:x1, mouse:x2, mouse:middle 각각 단독 허용을 테스트로 고정한다.
- 검증: 모달 열기 → 박스 왼쪽 클릭(오류 없음) → Ctrl+Space / Shift+F9 / 마우스 측면 버튼 지정 흐름을 실화면에서 확인.

### G. Drive 연속 스크린샷 빈 응답 방지 + 브라우저 검색창 Ctrl+L 우선 (추가 요구사항)

**현재 문제(실사용 관찰 + 코드 근거)**
- Drive 실행 중 `drive_screenshot → drive_mouse → drive_screenshot …` 처럼 캡처가 반복되면 모델 요청 `messages`에 이미지가 여러 장 누적될 수 있고, 이미지 포함 요청 뒤 모델이 빈 응답을 보내면 `planner.parse_plan("")` 예외가 나는데 이전 `tool_ctx` 판정이 `str(list_content).startswith("[도구 결과]")`라 이미지 메시지를 도구 결과로 알아보지 못해 같은 요청을 3번 그대로 재시도하다 `empty_response_guard`로 멈춤.
- `ChatResult`에 `finish_reason`·응답 길이·HTTP 상태가 없어 빈 응답 원인을 로그로 남길 수 없음.
- freefall에는 `주소창` 단독(Ctrl+L)만 있고 "현재 브라우저 검색창에 ~ 검색해줘" 같은 문장은 AI로 넘어가 Drive가 좌표 클릭으로 주소창을 찍는 경로뿐이었음.

**수정 설계**
- **Drive 이미지 예산 1장**: `_append_step(..., image_source=)`로 도구별 이미지 출처를 태그하고, `drive_screenshot` 이미지를 추가하기 전 `_strip_old_drive_images()`로 이전 drive 캡처 이미지 파트를 `{"type":"text","text":"[이전 화면 캡처 생략됨]"}`으로 치환한다. `fs_read` 이미지 등 다른 출처는 건드리지 않으며 기존 최근 2개 도구 결과 요약(`_compact_step_observations`)은 유지한다. 결과적으로 모델 payload의 drive 캡처 이미지는 항상 최신 1장.
- **빈 응답 복구**:
  - `ChatResult`에 `finish_reason`, `response_chars`, `http_status` 추가(OpenAI 호환 비스트림·스트림, Anthropic 비스트림·스트림 모두 채움).
  - 빈 응답이면 `broccoli.runner` 로거에 `finish_reason`·`response_chars`·`http_status`·모델·토큰을 warning으로 남기고, 같은 요청을 그대로 반복하지 않는다.
  - 이미지 포함 마지막 메시지가 있으면 `_shrink_last_image()`로 1024px 초과분을 축소하고 PNG↔WebP를 전환한 뒤 `좌표 클릭 대신 단축키(drive_keys)·텍스트(drive_type) 안내를 사용하세요` 힌트를 붙여 재시도한다. Drive 모드(이미지 없음)에도 같은 짧은 복구 힌트를 붙인다. 최대 3회(가드 꺼짐 2회) 후 실패하며 최종 로그에 원인 진단을 남긴다. 이미지 없는 일반 도구 결과 뒤 빈 응답의 기존 3단계 최종 요약 복구와 폴백 모델 경로는 유지하되 폴백에도 같은 힌트를 적용한다.
- **브라우저 검색창/주소창 Ctrl+L 우선**:
  - freefall에 `_ADDRESS_INPUT_RE`·`_parse_address_input()` 추가: "현재 브라우저 검색창에 ~ 검색해줘", "주소창에 ~ 쳐줘", "브라우저 주소창에 ~ 입력해줘" → `kind="address_input"`, `guard=BROWSER_GUARD`, `args.text`.
  - `LocalExecutor`에 `address_input` 처리: `foreground_kind()`가 `browser`인지 확인한 뒤 `send_keys(["ctrl","l"]) → type_text(text) → send_keys(["enter"])`. 브라우저가 앞에 없으면 dispatch가 AI로 보내고, 직접 실행 시도 시에는 입력 없이 guard 오류.
  - `DRIVE_MODE_NOTE`에도 "브라우저 검색창·주소창 요청은 마우스로 클릭하지 말고 drive_keys Ctrl+L → drive_type → drive_keys Enter 우선"을 명시한다.

### H. Large(GPU) 백그라운드 워밍업 (추가 요구사항)

- **예열 시점**: `LocalWhisperServer.start()`가 Large 서버 포트에 연결되면 `_schedule_warmup()`으로 백그라운드 스레드 1회 예열. 또한 `VoiceRuntime.reload()`(앱 시작·PTT 활성 시)에서 `voice.stt_backend=local` + `voice.local_model=large` + Large 설치 상태면 `stt.warm_up_local_server()`로 서버 시작·예열을 백그라운드에서 미리 시작한다.
- **예열 요청**: `_warmup_silence_wav()`로 만든 0.5초 무음 WAV(16kHz 모노 16비트)를 `/inference`에 전송. 서버 CLI에 VAD가 켜져 있어 무음이 건너뛰지 않도록 예열 요청에만 `vad=false`를 명시해 CUDA 모델 로딩을 실제로 유도한다. `vad=true`인 실제 전사 동작은 달라지지 않는다.
- **충돌 방지**: `start()`에 `_start_lock`, 모든 `/inference` 요청(예열·실전사·미리보기)에 `_infer_lock`을 둔다. 예열 중 사용자가 말하면 실제 요청은 락을 기다렸다가 예열 종료 후 전송한다. 서버당 예열은 1회(`_warm_started`/`_warmed`).
- **표시·실패 처리**: 예열 응답 텍스트는 읽지도 않고 저장·반환하지 않으며 채팅·말풍선·오버레이와 연결하지 않는다. 성공은 `broccoli.stt` info 로그(소요 시간), 실패는 warning 로그만 남기고 삼킨다. 실패 후 다음 실제 `transcribe()`는 서버 재사용·재기동 경로로 정상 동작한다.
- **검증**: 단위 테스트(무음 WAV 0.5초, 예열 1회·vad=false, 동시 발화 대기·비충돌, 실패 로그 후 정상 전사, small 미예열, PTT reload 트리거) + RTX 5060 Ti에서 예열 완료 후 첫 실제 요청 시간 실측.

## 3. 변경 파일

**수정(예정)**
- `src/broccoli/core/stt.py`: 모델 표, GPU 스캔, CUDA zip, 모델별 설치/상태, prompt 필드, language 제거, Large 백그라운드 워밍업·추론 락
- `src/broccoli/core/drive.py`: WebP/PNG 인코딩, 좌표 메타·역변환, failure_streak, 원본 PNG 재시도, 브라우저 주소창 Ctrl+L 실행기
- `src/broccoli/core/voice.py`: 상태 필드(local_model, fast_model 등), PTT 활성·앱 시작 시 Large 로컬 서버 예열 예약
- `src/broccoli/core/runner.py`: Drive fast 모델 체인 선택·폴백 안내, ToolContext 모델 전달, Drive 이미지 1장 예산·빈 응답 복구·원인 로그, Drive 프롬프트 Ctrl+L 안내
- `src/broccoli/core/freefall.py`: 브라우저 검색창·주소창 입력(`address_input`) 파싱과 명령 카탈로그
- `src/broccoli/llm/base.py`, `src/broccoli/llm/openai_compat.py`, `src/broccoli/llm/anthropic.py`: `ChatResult` 빈 응답 진단 필드(finish_reason·response_chars·http_status)
- `src/broccoli/tools/base.py`: ToolContext provider/model 필드
- `src/broccoli/tools/drive.py`: format 인자, WebP 지원 판별, 첨부 파일명·응답 메타
- `src/broccoli/llm/registry.py`: `supports_webp`, fast 모델 파싱 도우미
- `src/broccoli/llm/fallback.py` (필요 시 fast 대상 등록 확인 재사용)
- `src/broccoli/api/routes_voice.py`: config local_model, GPU 스캔 API, 설치 model 인자, 상태
- `src/broccoli/api/routes_settings.py`: `voice.local_model`, `drive.fast_model` 키·검증·스냅샷
- `src/broccoli/web/index.html`, `src/broccoli/web/style.css`: 캐시 버전 문자열(v084), 새 UI 모델 선택·GPU 스캔·빠른 모델 스타일, 테마 전환 스타일(빛줄기 제거·원형 clip-path·폴백 페이드·포커스 정리)
- `src/broccoli/web/app.js`: 테마 전환 재구현(클릭 지점 원형, 500ms ease-in-out, busy 가드, 잔상 정리, DWM 동기화, 클릭 후 blur)
- `src/broccoli/web/voice.js`: 모델 선택·GPU 스캔·최초 설정 모달·빠른 모델 UI, 단축키 모달 클릭 후 녹음 대기 수정
- `src/broccoli/core/win_hooks.py`: 단축키 오류/안내 예시 문구 수정
- `tests/test_m4_5.py`, `tests/test_v081_drive_overlay.py`, `tests/test_v081_web.py`, `tests/test_v081_hotkey_voice.py` 등 기존 고정값 갱신(아래 테스트 계획 참고)

**신규**
- `tests/test_v084_whisper_models.py`
- `tests/test_v084_prompt_regression.py`
- `tests/test_v084_drive_webp.py`
- `tests/test_v084_fast_model.py`
- `tests/test_v084_web.py`
- `tests/test_v084_drive_recovery.py` (연속 스크린샷 이미지 1장·빈 응답 복구·Ctrl+L 흐름)
- `tests/test_v084_warmup.py` (Large 무음 예열 1회·동시 발화 락 대기·실패 로그 후 정상 전사·small 미예열·PTT reload 트리거)
- `docs/plan-v0.8.4.md` (이 문서)

## 4. 테스트 계획

- **기준선 회귀**: 기존 1398 passed + 1 skipped 전체 재실행. 새 기능 때문에 의미가 바뀌는 기존 고정값(PNG 매직 검사, 설정 키 수 139→141, `voice.js` 캐시 문자열)은 기능에 맞게 갱신하고 이유를 보고서에 적는다.
- **모델 선택/GPU**: small/large 상수 URL·SHA·크기 고정, `whisper_model_installed`가 large에 CUDA exe와 해시를 요구, 기존 small 매니페스트 호환, `scan_gpu` 성공/명령 없음/GPU 없음/드라이버 없음 분기(가짜 subprocess), GPU 스캔 API 인증, Large 설치 시 서버측 GPU 재확인 422, large 설치 흐름(가짜 다운로더로 CUDA zip·모델·VAD URL 순서, 해시 불일치 중단, 압축 해제 경로, manifest 갱신, 진행률 단계), `local_model` 설정 검증·상태 응답, 모델 바꿀 때 로컬 서버 캐시 분리/종료, large 서버 인자에 `bin-cuda` exe와 GPU 기본 실행(small은 기존 인자 유지).
- **initial_prompt/회귀**: 로컬 요청 멀티파트에 `prompt` 포함·`language` 미포함, 프롬프트에 한국어 명령어/영어 앱·기능 용어 포함, VAD 필드·no_speech_thold 유지, 환각 문구 폐기 유지, freefall 구어체/어미 정규화 대표 입력 회귀.
- **Drive WebP/좌표**: `supports_webp` 공급자별 판별, WebP 바이트 매직(RIFF....WEBP)과 PNG 대비 용량 절감(가짜 화면), 미지원 모델 자동 PNG 폴백, `format=png` 원본 해상도 PNG, 축소 캡처 좌표 역변환(예: 2560x1440→1600x900, 이미지 좌표 400,225 → 화면 640,360), 창 캡처 원점(offset) 포함 변환, drag 양끝 변환, 화면 밖 좌표 거부, 조작 후 화면 무변화 2회 연속 시 자동 원본 PNG와 안내, 화면 변경 시 streak 초기화, 첨부 파일명·mime 일치.
- **fast 모델**: `drive.fast_model` 설정 검증(잘못된 형식 422, null 허용), Drive 실행이 fast 모델을 실제 호출(fake LLM 서버 수신 모델 확인), fast 키 없음 시 일반 체인 폴백 + notice 이벤트/안내, 일반 대화는 fast 모델 미사용, 상태 응답 필드.
- **UI/API**: voice.js에 Small/Large 선택지·"Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요"·[그래픽 카드 스캔하기]·스캔 전 설치 비활성·실패 이유 표시·최초 설정 모달·fast 모델 입력, `/api/voice/stt/gpu-scan`·config/status 계약, 정적 가드 유지.
- **테마 전환**: 기존 `.theme-drop`·유리 링/프리즘/backdrop-filter 부재, 클릭 버튼 중심 `getBoundingClientRect` 원형 clip-path, 500ms ease-in-out, 260ms 페이드 폴백, `_themeSwitching` 연속 클릭 가드, 잔상 정리, ready 시점 DWM 동기화, `:focus-visible` 유지·마우스 클릭 후 blur.
- **단축키 모달**: 열자마자 armed 아님, 박스 왼쪽 클릭은 대기만 전환(오류 없음), 예시 문구 "Ctrl+Space, Shift+F9, 마우스 측면 버튼", Ctrl+Space·Shift+F9·mouse:x1/x2/middle 각각 단독 허용과 mouse:left 거부 메시지 검증.
- **스크린샷 이미지 예산·빈 응답 복구**: 실제 fake LLM 요청 payload로 drive_screenshot 3회 연속 시 매 요청 이미지 1장·이전 캡처 `[이전 화면 캡처 생략됨]` 치환 확인, 빈 응답 후 PNG↔WebP 전환·복구 힌트 포함 재시도, 재시도 요청이 동일하지 않음, 실패 시 finish_reason·response_chars·http_status 로그와 `empty_response_guard` 확인.
- **브라우저 Ctrl+L 흐름**: "현재 브라우저 검색창에 ~ 검색해줘"/"주소창에 ~ 쳐줘"/"주소창에 ~ 입력해줘" 파싱(`address_input`, browser guard), 브라우저 앞일 때 `ctrl+l → type_text → enter` 순서, 브라우저가 앞에 없으면 AI 위임·입력 없음, Drive 프롬프트 문구 확인.
- **Large 워밍업**: 0.5초 무음 WAV 규격, 예열 요청 `vad=false`·1회·응답 텍스트 미노출, 예열 중 실제 전사가 락 대기 후 성공(동시 요청 없음), 예열 실패 warning 로그 후 다음 전사 성공, small 모델 미예열, PTT reload가 local+large+설치 상태에서만 `warm_up_local_server` 호출, RTX 5060 Ti 실측.
- **실화면·실측**: 로컬 앱 서버를 임시 데이터 폴더로 띄워 설정 › 음성 · PTT에서 두 선택지·Large 안내·실제 GPU 스캔(이 PC RTX 5060 Ti) 결과·설치 버튼 활성/비활성·최초 설정 모달을 브라우저 화면으로 확인. Drive WebP 스크린샷은 실제 화면 캡처로 WebP/PNG 용량과 좌표 역변환을 확인.
- **실대용량/GPU 추론**: 공식 CUDA zip(약 736MB)과 Large 모델(약 574MB)을 임시 데이터 폴더에 실제 다운로드·SHA 검증·압축 해제하고, 가능하면 합성 음성으로 CUDA whisper-server 추론까지 시도한다. 이 PC는 RTX 5060 Ti(compute capability 12.0)이고 공식 빌드는 CUDA 12.4.0이라 실제 GPU 커널 호환이 안 될 수 있다. 성공/실패 결과와 실측하지 못한 항목은 보고서에 분리해 적는다.

## 5. 위험과 미검증 범위

| 위험/한계 | 대응 |
|---|---|
| 공식 CUDA 12.4.0 빌드가 RTX 5060 Ti(sm_120)에서 커널 미지원일 가능성 | 실제 다운로드 후 실행해 결과를 그대로 보고. 실패 시 이유(드라이버/CUDA)를 안내 문구로 보여 주고 Small 사용을 권함. 테스트는 가짜 프로세스로 인자·경로를 검증. |
| CUDA zip 내부 경로가 기존 `Release/`와 다를 수 있음 | 실제 zip 다운로드 후 중앙 디렉터리/압축 해제 결과를 확인해 `_safe_extract_zip` 허용 규칙을 맞춤. |
| 대용량 다운로드 시간(약 1.3GB, 이 PC 실측 약 5MB/s) | 임시 데이터 폴더에서만 진행하며 앱 기본 데이터는 건드리지 않음. 시간이 초과되면 실제로 확인된 범위까지만 보고. |
| WebP 손실 압축으로 작은 글자/테두리 흐림 | quality=80으로 시작하고 실제 캡처로 PNG 대비 용량·가독성을 비교. 문제 시 정밀 재시도(`format="png"`)와 연속 실패 자동 PNG 안전장치로 보완. |
| 축소 캡처 좌표 변환 회귀 | 기존 테스트의 축소 없는 캡처는 배율 1.0으로 동일 동작. 변환 전용 단위 테스트 다수 추가. |
| 새 설정 키 2개로 키 수 고정 테스트 깨짐 | `tests/test_m4_5.py`와 관련 문서/테스트 수치를 함께 갱신. |
| fast 모델이 도구 호출을 잘 못할 가능성 | 기본값은 꺼짐(대화 모델 유지). 사용자가 직접 지정할 때만 쓰고, 키가 없으면 자동 폴백. |
| whisper-server 기본 언어가 `en` | v0.8.4: 요청 `language` 필드는 넣지 않되 서버 시작 인자에 `--language auto`를 넘겨 한국어·영어 자동 감지. 실제 한국어 TTS 로 회귀 확인. |

## 6. 구현·검증 결과 (승인 전 보고)

### 6.1 자동 테스트 실측

- 최종 전체 스위트: **1470 passed, 1 skipped in 321.28s** (기준선 1398 passed + 신규 72개, 기존 실패 0).
- 신규 테스트 파일 7개(72 tests):
  - `tests/test_v084_whisper_models.py` 14개: 상수 고정, GPU 스캔 분기, Large 설치 URL 순서·해시·압축 해제·매니페스트, 진행률 0~100 범위, small 유지 + large 추가, 모델 선택·상태·서버 캐시, large 서버 `--language auto`·`--prompt`·CUDA exe, 다운로드 허용 호스트(HF CDN 포함·https만) 등.
  - `tests/test_v084_prompt_regression.py` 15개(파라미터 포함): `prompt` 필드·`language` 필드 미포함·VAD/no_speech_thold 유지, 환각 문구 폐기, freefall 정규화·라우팅.
  - `tests/test_v084_drive_webp.py` 9개: WebP/PNG 폴백·매직·용량 절감, 좌표 역변환(화면·창 원점·drag·범위 밖), failure_streak 자동 PNG, 첨부 mime/파일명.
  - `tests/test_v084_fast_model.py` 6개: fast 모델 실제 호출·키 없을 때 폴백/안내·일반 대화 미사용·설정 검증·ToolContext 모델.
  - `tests/test_v084_web.py` 12개(파라미터 포함): 음성 모델 선택/GPU 스캔/최초 설정 모달/fast UI, 테마 원형 전환·포커스 정리, 단축키 모달 클릭 후 대기·검증 조합·문구.
  - `tests/test_v084_warmup.py` 8개: 0.5초 무음 WAV 규격, 예열 1회·`vad=false`·응답 텍스트 미노출, 예열 중 실제 전사 락 대기·비충돌, 예열 실패(요청 실패·서버 시작 실패) warning 로그 후 다음 전사 성공, small 미예열, PTT reload가 local+large+설치 상태에서만 예열 예약.
  - `tests/test_v084_drive_recovery.py` 8개: drive_screenshot 3회 연속 payload 이미지 1장·이전 캡처 텍스트 치환, 빈 응답 후 PNG↔WebP 전환·힌트 재시도·비동일 요청·진단 로그·가드, 브라우저 검색창/주소창 Ctrl+L 흐름·포커스 가드·Drive 프롬프트.
- 기존 테스트 갱신: WebP 기본화에 맞춰 PNG 매직 검사 1건, 설정 키 수(139→141), `voice.js` 캐시 버전, Drive 프롬프트 문구 검사, 기존 Drive/브라우저 관련 기대값(총 6개 파일, 동작 의미 변경 없이 새 계약 반영).

### 6.2 실화면(로컬 서버 + 브라우저) 확인

- 설정 › 음성 · PTT: Small/Large 선택지 표시, Large 선택 시 "Large 모델은 NVIDIA 그래픽 카드(CUDA)가 필요해요" 안내와 [그래픽 카드 스캔하기] 표시, 스캔 전 설치 비활성 → 실제 스캔 결과 `NVIDIA GeForce RTX 5060 Ti` 확인 후 [Large 모델 설치] 활성화.
- 최초 음성 설정 모달(`음성 인식 준비`): PTT 첫 저장 후 표시, 모델 Small 선택→Large 전환 시 스캔 결과 초기화·설치 버튼 다시 비활성 확인, 스캔 성공 시 활성화, [나중에] 닫기 동작.
- 전역 단축키 모달: 열자마자 대기 아님 확인 → 안내 박스 왼쪽 클릭 시 "왼쪽 버튼 사용 불가" 오류 없이 대기 시작 → `Ctrl+Space` 저장, `Shift+F9` 저장, 마우스 측면 버튼(`button=3`→뒤로 버튼) 저장 모두 성공하고 표시 문구 갱신 확인.
- 테마 전환(실제 headless Chrome + CDP 마우스 클릭, 1280x800):
  - 검정/밝기 픽셀 실측: 다크→라이트 215ms 프레임은 왼쪽 아래(버튼 주변)만 밝고 중앙·오른쪽 위는 아직 어두움(원형 확장), 이후 중앙→오른쪽 위 순서로 밝아짐. 라이트→다크는 반대로 왼쪽 아래부터 어두워짐.
  - 클릭 후 `activeElement`가 버튼이 아니고 outline-style `none`, `.theme-drop`/`.theme-fade-layer` 0개, `::view-transition-new(root)` 애니메이션 잔존 0개.
  - 타이틀바 동기화: 가짜 pywebview 브리지로 측정한 `set_window_theme` 호출이 클릭 후 약 14~15ms(전환 ready 시점)에 1회.
  - 빠른 2연속 클릭: 1회만 전환(다크→라이트), 동기화 1회, 잔상 0.

### 6.3 실제 대용량 자산·GPU 추론 실측

- 공식 Large 모델 전체 다운로드(고정 URL): 574,041,195 B, SHA-256 `394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2` → 코드 상수와 **일치**.
- 공식 CUDA b5907 zip 전체 다운로드: 735,571,214 B, SHA-256 `34f872ce724ca1ff0a4afca481853e5ee74250f8cb22153e499f953562846039` → 코드 상수와 **일치**. 내부는 `Release/` 48개 파일(압축 해제 약 1.3GB)이며 `Release/whisper-server.exe`·`ggml-cuda.dll`·CUDA DLL 포함 확인.
- 실제 `stt.start_install(settings, model="large")`를 임시 데이터 폴더에서 실행: CUDA zip(진행률 0→55%) → Large 모델(55→99%) → VAD → `status=done`, `whisper_model_installed(..., "large")=True`, `bin-cuda/whisper-server.exe` 추출 확인. (이때 진행률이 100을 넘던 버그를 발견해 `55 + p*0.44` 로 고치고 회귀 테스트 추가.)
- 실제 GPU 추론(같은 임시 데이터 폴더, RTX 5060 Ti·드라이버 621.40·CUDA 12.0, `--language auto`):
  - 서버 기동 1.4초. 첫 요청 29.43초(CUDA 첫 로딩/JIT 추정), 다음 요청부터 **0.19~0.21초**.
  - 한국어 TTS("마이크로소프트 Heami") 3문장 비교:
    - "현재 브라우저 검색창에 최신 유행 음악 장르 검색해줘" → Large "현재 브라우저 검색창에 최신 유행 음악 장르 검색해줘." (Small 2.15초, "현재 브라우저 검색창의 최신 유행 음악 장르 검색해줘.")
    - "크롬 열어서 유튜브에서 재즈 음악 검색해줘" → Large "크롬 열어서 유튜브에서 재즈음악 검색해줘." (Small "그럼 열어서 유튜브에서 재즈 음악 검색해줘.")
    - "크롬 열어서 YouTube에서 jazz music 검색해줘" → Large "크롬 열어서 유튜브에서 재즈음 뮤직 검색해줘." (Small "그럼 열어서 유튜브에서 재즈음유직 검색해줘.")
  - 참고: 서버 기본 `-l`이 `en`이라 language 를 빼면 같은 한국어 TTS 가 영어로 번역되던 문제를 실측으로 발견 → `--language auto` 로 보정(요청에 language 필드는 여전히 없음).
- 실제 Large(GPU) 백그라운드 워밍업 실측(RTX 5060 Ti, 임시 데이터 폴더):
  - `srv.warm_up_async()` → 서버 기동 포함 **4.855초**에 예열 완료(`warmup_status`: done=true, error=""), 전체 벽시계 5.007초. 이전 실험으로 드라이버 CUDA/PTX 캐시가 데워진 상태라 예열이 짧았고, 캐시가 차가운 첫 실행에서는 같은 예열 단계에 약 29초가 걸릴 수 있음(이전 실측 첫 요청 29.43초).
  - 예열 완료 직후 첫 실제 요청: `ko_search.wav` **0.197초**, `ko_mixed.wav` **0.205초**, `ko_mixed_en.wav` **0.193초** (예열 전 첫 요청 29.43초 대비 첫 발화 지연 제거). 예열 응답 텍스트는 로그·채팅·말풍선 어디에도 남지 않음.
- Drive WebP 실제 화면 캡처(1920x1080 → 1600x900): WebP(q80, method6) 69,998 B vs PNG 1,158,485 B → **94.0% 절감**, 원본 대비 PSNR 39.18 dB. (화면 내용에 따라 수치 변동; 같은 PC 이전 캡처 63KB vs 366KB·38.8KB vs 817KB.)

### 6.4 실측하지 못했거나 남은 위험

- 실제 사람의 한·영 혼합 발화 인식률(정확도 %)은 측정하지 않았습니다. TTS 3문장 비교만 수행했고, 영어 단어 `jazz music` 은 Large 에서도 `재즈음 뮤직`처럼 한글로 들리는 한계가 관찰됐습니다.
- Drive 연속 스크린샷 빈 응답 재현은 fake LLM 요청 payload 로 검증했으며, 실제 외부 AI 공급자와의 장시간 Drive 실행은 API 키·화면 조작 영향 때문에 실시하지 않았습니다.
- 브라우저 검색창 Ctrl+L 실제 입력은 FakeBackend 이벤트 순서 테스트로 확인했고, 실제 브라우저 창에 키를 보내는 실화면 입력은 하지 않았습니다.
- Large 첫 추론의 긴 로딩은 백그라운드 워밍업으로 옮겼습니다. 이 PC 실측은 드라이버 CUDA 캐시가 데워진 상태라 예열 4.86초였고, 캐시가 차가운 환경에서는 예열이 약 29초 걸릴 수 있으며 그동안 사용자가 바로 말하면 락 대기 후 처리됩니다.
- 0.8.4 버전 문자열·릴리스 노트·설치 파일 빌드는 승인 전이라 하지 않았습니다. `uv.lock` 변경 없음, commit/push/tag/release 없음.
