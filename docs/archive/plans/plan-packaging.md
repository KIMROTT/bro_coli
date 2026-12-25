# 다음 세션 계획서 — EXE 재포장 + Inno Setup 설치 파일 (`plan-packaging`)

상태: **완료(2026-12-17)** — D1~D10 + L1·L2·L3·C1 모두 A안으로 실행, 결과는 이 문서 끝 `## 7. 완료 결과` 참고 · 작성 2026-12-17 · 마지막 커밋 기준선: 랜딩 정리 후 `main`(584 passed, 도구 29종, 기본 스킬 40개·번들 v6, 설정 키 120개, DB 스키마 v11, 스펙 v1.7, 앱 버전 `0.1.0`).

> 이 문서 하나로 다음 세션을 시작할 수 있게 "지금 실측한 사실 → 할 일 → 결정 D1~D10 → 검증 → 위험" 순서로 적었다.

## 0. 지금 상태 (실측, 2026-12-17)

| 항목 | 실측값 | 비고 |
|---|---|---|
| `dist/Broccoli` | **49 MB, 2026-12-16 01:38 빌드 = M2-7 시점** | `_internal/hermes_kr/...` (M4-12 이름 변경 이전!), 옛 제목 글꼴(REATIC), `skills_bundled` 없음 → **그냥 다시 빌드해야 함** |
| `dist/Broccoli-portable-0.1.0.zip` | 23.5 MB, 같은 시점 | 위 옛 폴더를 묶은 것 |
| PyInstaller | 6.22.3 설치됨 (`uv run pyinstaller`) | `packaging/broccoli.spec` 에 이미 반영: web·schema·**skills_bundled(40개·v6·템플릿 4종)**·`THIRD_PARTY_NOTICES.md`·tzdata·uvicorn hiddenimports·webview·`collect_all("hwpx_automation"·"hwpx")` |
| 패키지된 글꼴 | `src/broccoli/web/fonts/`: **NemoBandeut-Regular.ttf**(제목, OFL) + Paperlogy 4종 + PixelKkwakchan13 + OFL 3종 + README | REATIC 파일 제거 완료(2026-12-17) |
| 한글 엔진 | `hwpx_automation` 7 MB · `hwpx` 13 MB · `lxml` 10 MB (site-packages 실측) | 폴더 **+약 26~30 MB 예상**(빌드 후 실제 측정해 기록) |
| Inno Setup | **미설치** (`ISCC.exe` 없음) | `winget` 1.30.320 사용 가능 → `winget install --id JRSoftware.InnoSetup -e` |
| 빌드 스크립트 | `scripts/build.ps1` (아이콘 → 번들 검증 → pyinstaller → zip_portable) · `scripts/zip_portable.py` (`dist/Broccoli-portable-<version>.zip`) | `packaging/installer.iss` 없음 |
| 앱 진입점 | `packaging/entry.py` → `broccoli.app.main()` — 인자 `--port`·`--window`·`--no-window`·`--restore` 그대로 | EXE 도 `--no-window` 로 서버 모드 스모크 가능, `BROCCOLI_DATA_DIR` 지원 |
| 기본 데이터 폴더 | `%LOCALAPPDATA%\Broccoli` (`config.default_data_dir()`, DB 는 그 안 `data/broccoli.db`) | 설치 프로그램이 아니라 앱이 만든다 |
| 가드 테스트 | `tests/test_packaging.py` — spec·entry·build.ps1·zip_portable 문구 pin (Inno 항목은 아직 없음) | 패키징 변경 시 여기에 새 가드 추가 |

## 1. 이번 세션(패키징)에서 할 일

| 단계 | 내용 | 예상 |
|---|---|---|
| **P1. EXE 재포장** | `dist/Broccoli`·옛 zip 정리 → `scripts/build.ps1` 실행(아이콘 → `check_skills_bundle.py` → PyInstaller clean → portable zip). 빌드 로그에서 번들 검증 `RESULT OK`·`BUILD OK` 확인 | 5~10분(빌드) |
| **P2. EXE 스모크 검증** | `dist/Broccoli/Broccoli.exe --no-window --port 8798` (스크래치 `BROCCOLI_DATA_DIR`) → 토큰 로그에서 읽어 `/api/health` 200, `/api/skills` 에 기본 40개(builtin) + `hwpx-docs`, `/fonts/NemoBandeut-Regular.ttf` 200·`/fonts/REATIC-WideBold.ttf` 404, `/api/tools`(또는 설정 스냅샷)에 도구 29종·`hwpx_fill` 포함, `_internal/` 안 `skills_bundled/hwpx-docs/templates/*.hwpx` 4개·`THIRD_PARTY_NOTICES.md` 존재, `_internal/hermes_kr` 없음, 폴더 크기·exe 크기 기록. 창 모드(`Broccoli.exe` 인자 없음)도 한 번 실행해 창이 뜨는지 확인(가능하면 스크린샷) | 10분 |
| **P3. Inno Setup 설치 파일** | `winget install --id JRSoftware.InnoSetup -e` → `packaging/installer.iss` 작성 → 빌드 스크립트에 단계 추가(아래 D 결정대로) → `ISCC.exe packaging\installer.iss` → `dist/Broccoli-Setup-0.1.0.exe` 생성 | 15분 |
| **P4. 설치 파일 검증** | 설치 파일을 **조용히** 실행(`/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=<스크래치 폴더>` — 또는 실제 `%LOCALAPPDATA%\Programs\Broccoli` 에 설치) → 설치된 `Broccoli.exe --no-window` 로 P2 와 같은 스모크(health·skills 40·font 200·hwpx 도구·start menu/바탕화면 바로가기 생성 확인) → 제거(`unins000.exe /VERYSILENT`) 후 앱 파일 삭제·데이터 폴더(`%LOCALAPPDATA%\Broccoli`) **보존** 확인 | 15분 |
| **P5. 문서·가드** | `tests/test_packaging.py` 에 Inno 가드 추가(iss 존재·AppName·AppVersion=__version__·`Broccoli.exe`·아이콘·바로가기 항목·installer 빌드 스크립트 문구), `docs/PROGRESS.md`·`README.md` 최신화(다시 포장 완료·설치 파일 경로·크기), `docs/plan-packaging.md` 완료 표시, 스킬/메모리 갱신 | 10분 |

**범위 밖(하지 않음)**: 코드 서명(인증서 없음), 자동 업데이트, WebView2 런타임 번들 포함, MSI/MSIX, 앱 기능 변경, 버전 번호 올리기(별도 지시 없으면 `0.1.0` 유지).

## 2. 결정 D1~D10 — 승인 받을 것

| # | 결정 | A (추천) | B (대안) | 왜 A |
|---|---|---|---|---|
| **D1** | 설치 범위·경로 | **사용자 단위**: `{autopf}\Programs\Broccoli` → 실제 `%LOCALAPPDATA%\Programs\Broccoli` (`PrivilegesRequired=lowest`, 관리자 창 없음) | Program Files(관리자 권한 UAC 필요) | 이 앱은 데이터·자료를 전부 `%LOCALAPPDATA%\Broccoli` 에 쓰는 사용자 단위 앱. 권한 상승 없이 설치/제거가 되고 바로가기도 사용자 범위로 깔끔 |
| **D2** | 버전·파일 이름 | **`0.1.0` 유지** → `Broccoli-Setup-0.1.0.exe` (`AppVersion={#AppVersion}`, `zip_portable.py` 와 같은 `__version__`) | `0.2.0` 로 올리기 | 버전을 올리면 푸터(`v0.1.0 · M5-3`)·문서·가드 여러 곳을 같이 바꿔야 함. 이번은 포장만 |
| **D3** | 설치 대상 파일 | `dist\Broccoli\*` 전체(onedir 트리) + `THIRD_PARTY_NOTICES.md`(이미 폴더 안에 있음) + `web/fonts/OFL-*.txt`(폴더 안) | — | `dist\Broccoli` 가 자체 완결적 |
| **D4** | 바로가기 | **시작 메뉴 + 바탕화면 체크박스(기본 켜짐)** `[Tasks] desktopicon`, `[Icons]` 시작 메뉴 「브로, 콜리」·바탕화면 「브로, 콜리」 | 시작 메뉴만 | 일반 사용자 기준. 체크박스라 원치 않으면 해제 |
| **D5** | 제거 시 사용자 데이터 | **보존**(대화·기억·스킬·API 키 금고·허용 폴더 설정 그대로) — 제거 마지막 안내에 "대화·기억은 `%LOCALAPPDATA%\Broccoli` 에 남습니다. 지우려면 그 폴더를 직접 삭제" 문구. 데이터 삭제 옵션은 넣지 않음 | 제거 시 데이터 삭제 체크박스 | 실수로 대화·기억을 날리는 사고가 더 위험. 금고 키도 사용자 계정 전용이라 남겨도 안전 |
| **D6** | 설치 직후 실행 | `[Run] Filename: "{app}\Broccoli.exe"; Description: "브로, 콜리 실행"; Flags: nowait postinstall skipifsilent` (마지막 화면 체크박스, 기본 켜짐) | 실행 안 함 | 첫 실행 마법사로 바로 안내 |
| **D7** | WebView2 런타임 | **포함하지 않음**(Windows 11 기본 포함·Win10 대부분 설치됨). 설치 실패 시 앱이 기존처럼 기본 브라우저로 여는 폴백 유지 | 오프라인 부트스트랩 포함(약 +1.8MB, 설치 시 네트워크/재배포 조건 있음) | 용량·라이선스 단순화. 필요하면 설치 안내 문구만 |
| **D8** | Inno 설치 위치 | winget(`JRSoftware.InnoSetup`, 6.x) → `ISCC.exe` 경로 자동 탐색(`%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe`, `C:\Program Files (x86)\Inno Setup 6\ISCC.exe`) 후 없으면 안내 | 사용자가 수동 설치 | winget 1.30.320 확인됨. 스크립트가 두 경로를 모두 찾게 함 |
| **D9** | 빌드 스크립트 구조 | `scripts/build.ps1` 에 `-Installer` 스위치 추가(없으면 기존 EXE+zip, 있으면 추가로 `ISCC` 실행) + 필요하면 `scripts/build_installer.ps1` 은 만들지 않음 | 별도 스크립트 분리 | 한 명령으로 재현 가능. 기본 동작은 그대로라 기존 가드 문구 유지 |
| **D10** | Inno 출력·언어·압축 | `OutputDir=dist`, `OutputBaseFilename=Broccoli-Setup-{#AppVersion}`, `Languages: Korean, English`(한국어 기본), `Compression=lzma2/max`, `SolidCompression=yes`, `WizardStyle=modern`, `ArchitecturesAllowed=x64compatible`, `SetupIconFile=assets\broccoli.ico`, `UninstallDisplayIcon={app}\Broccoli.exe`, `AppId={{고정 GUID}}` | 압축 기본값·영어만 | 한국 사용자 대상. 고정 AppId 는 재설치·업그레이드에 필요 |

> D 표에 대해 "승인, D1~D10 모두 A로" 처럼 답하면 그대로 착수.

## 3. `packaging/installer.iss` 초안(승인 후 이대로 작성)

```ini
; 브로콜리 설치 파일 — Inno Setup 6 (사용자 단위 설치)
#define AppName "브로, 콜리"
#define AppExe "Broccoli.exe"
#define AppVersion "0.1.0"          ; ! __version__ 과 같게 유지 (sync 주석)
#define SourceDir "..\dist\Broccoli"

[Setup]
AppId={{7E4C2F0A-…고정 GUID…}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=브로, 콜리
DefaultDirName={autopf}\Programs\Broccoli
DefaultGroupName=브로, 콜리
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\dist
OutputBaseFilename=Broccoli-Setup-{#AppVersion}
SetupIconFile=..\assets\broccoli.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
Languages: ; Korean, English (compiler:Languages\Korean.isl 등 실제 파일명은 설치 후 확인)

[Tasks]
Name: "desktopicon"; Description: "바탕화면에 바로가기 만들기"; GroupDescription: "추가 작업:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\브로, 콜리"; Filename: "{app}\{#AppExe}"
Name: "{group}\브로, 콜리 제거"; Filename: "{uninstallexe}"
Name: "{autodesktop}\브로, 콜리"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "브로, 콜리 실행"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; nothing — 사용자 데이터(%LOCALAPPDATA%\Broccoli)는 건드리지 않는다
```

주의: `Languages` 줄은 Inno Setup 6 설치 폴더의 `Languages\*.isl` 실제 파일명을 먼저 확인하고(`Korean.isl` 존재 여부) 쓴다. AppId GUID 는 한 번 정한 뒤 고정한다.

## 4. 검증 체크리스트(실행 결과를 표로 보고)

- [ ] `scripts/build.ps1` → `BUILD OK`, `check_skills_bundle.py` `RESULT OK (40개·v6·86파일)`
- [ ] `dist/Broccoli` 폴더 크기·`Broccoli.exe` 크기·`Broccoli-portable-0.1.0.zip` 크기 (새 수치)
- [ ] `_internal/broccoli/web/fonts/` → NemoBandeut 有, REATIC 無 / `_internal/hermes_kr` 無
- [ ] `_internal/broccoli/skills_bundled/` → 40 스킬 + `hwpx-docs/templates/*.hwpx` 4개
- [ ] `Broccoli.exe --no-window --port 8798` 스모크: `/api/health` 200, `/api/skills` builtin 40, `/fonts/NemoBandeut-Regular.ttf` 200, `/fonts/REATIC-WideBold.ttf` 404, 도구 29종·`hwpx_fill` 존재
- [ ] 창 모드 실행 확인(창 제목 「브로, 콜리」, 첫 화면) — 스크린샷 `docs/screenshots/`(선택)
- [ ] `Broccoli-Setup-0.1.0.exe` 생성·크기, 조용한 설치 → 설치 폴더·바로가기·`unins000.exe` 확인 → 설치본 스모크 통과
- [ ] 제거 후 앱 폴더 삭제·`%LOCALAPPDATA%\Broccoli` 데이터 보존 확인
- [ ] `uv run pytest -p no:warnings` 전체 통과(새 Inno 가드 포함한 수치), `git status` clean, 커밋

## 5. 위험·완화

| 위험 | 완화 |
|---|---|
| PyInstaller 빌드에서 `hwpx_automation` 의 데이터 파일(템플릿·리소스)이 빠짐 | `collect_all` 이미 적용. 빌드 후 `--no-window` 스모크에서 `hwpx_read`·`hwpx_fill` 실제 호출(샘플 `.hwpx` 로) 1회 해보고 결과 확인 |
| `compileall`/실행이 `skills_bundled` 안에 `__pycache__` 를 만들어 번들 검증 실패 | `build.ps1` 이 이미 빌드 전에 `__pycache__` 삭제. 작업 후에도 `git status` 확인 |
| Inno `Languages\Korean.isl` 파일명이 다름 | 설치 후 `Languages` 폴더를 확인하고 실제 파일명 사용(없으면 `compiler:` 없이 English Only 후 한국어 문구는 직접) |
| SmartScreen "알 수 없는 게시자" 경고 | 코드 서명 안 함(D 기본). README/PROGRESS 에 "서명 없음 → 경고 시 [추가 정보] → [실행]" 안내 한 줄 |
| 설치 파일 실행이 자동화 환경에서 창을 띄워 멈춤 | `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=...` 로 조용히 설치, 제거도 `/VERYSILENT` |
| 오래된 `dist/` 가 섞임 | 빌드 전 `dist/Broccoli`·옛 zip 을 지우거나 PyInstaller `--clean` 로 새로 만든다(이미 `--clean`) |
| 랜딩·앱 문서 숫자와 어긋남 | 버전 `0.1.0` 유지(D2)라 푸터·가드 변경 없음. 크기 숫자만 PROGRESS/README 에 실측 기록 |

## 6. 다음 세션 시작 방법 (복붙용)

```powershell
cd C:\Users\...\hermes-kr
git log --oneline -3
uv run pytest -p no:warnings -o addopts="" -q --color=no   # 기준선 584 passed 확인
# 이 계획서의 D1~D10 표를 사용자에게 다시 보여 주고 승인 받은 뒤 P1 부터
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build.ps1
```

- 승인 없이 시작할 때: 이 문서의 A 안(D1~D10)이 승인된 것으로 보고 착수.
- 작업 전에 `docs/PROGRESS.md` 의 이 절과 `## 랜딩 수정` 절, `docs/landing/README.md` 를 다시 읽고 시작.
- 랜딩 소개 페이지(`docs/landing/`)는 패키징에 포함하지 않는다(사용자 지시).

## 7. 완료 결과 (2026-12-17, D1~D10 + L1·L2·L3·C1 모두 A)

| 항목 | 실측 결과 |
|---|---|
| Inno Setup | 6.7.3 (`winget install --id JRSoftware.InnoSetup -e`), `ISCC.exe` = `%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe`, `Languages\Korean.isl` 존재 확인 |
| 빌드 | `scripts/build.ps1 -Installer` → `check_skills_bundle.py RESULT OK` → PyInstaller 6.22.3 → zip → ISCC. `BUILD OK`, `EXIT=0` |
| 산출물 | `dist/Broccoli/Broccoli.exe` 19.3MB(19,319KB) · `dist/Broccoli/` **85.2MB** · `dist/Broccoli-portable-0.1.0.zip` **43.5MB**(1,538항목) · `dist/Broccoli-Setup-0.1.0.exe` **36.4MB** |
| 고지 파일 | `LICENSE`·`THIRD_PARTY_NOTICES.md`·`licenses/`(73파일) 가 `dist/Broccoli/` 최상위와 `_internal/` 양쪽, portable zip, 설치 폴더(`{app}`)에 모두 포함. 설치 마법사 첫 화면에 `LICENSE` 표시(`LicenseFile=..\LICENSE`, UTF-8 BOM) |
| dist 부산물 | `__pycache__`·`*.pyc`·`*.log`·REATIC·screenshots·landing·`hermes_kr`·tests **0건** |
| EXE 스모크 | `--no-window --port 8798`: health 200 · skills 40(builtin)+`hwpx-docs` · NemoBandeut 200(474,528B) · REATIC 404 · `hwpx_read` 실제 호출 run completed(steps 1·failures 0) · 창 모드 `--port 8799` MainWindowTitle 「브로, 콜리」·Responding True |
| 설치 검증 | `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=<스크래치>` exit 0 · 1,540파일 · `unins000.exe` · 시작 메뉴 「브로, 콜리」/「브로, 콜리 제거」·바탕화면 「브로, 콜리.lnk」 · 설치본 스모크(port 8801) health 200·skills 40·실제 `hwpx_read` ok |
| 제거 검증 | `unins000.exe /VERYSILENT` exit 0 · 앱 폴더·바로가기 삭제 · `%LOCALAPPDATA%\Broccoli` 126파일 sha256 전후 동일(데이터 보존) |
| 테스트 | **586 passed** (`tests/test_packaging.py` +2: 라이선스 원문·스펙·빌드 복사 가드, `installer.iss` 계약 가드) |
| 서명 | 없음(D 기본) → 다른 PC 에서 SmartScreen "알 수 없는 게시자" 경고 시 [추가 정보] → [실행] 안내 필요 |
| 라이선스 보강(L1·L2) | 루트 `LICENSE`(앱 자체 독점 라이선스, 한글+English summary) 신설 · `licenses/` 73파일(Apache-2.0, OFL 3, web 3, skills-upstream 5 MIT, python 런타임 폐포 44개+2, CPython PSF) · `THIRD_PARTY_NOTICES.md` 전면 개정 · spec datas + build.ps1 최상위 복사 |
| 정리(C1) | 낡은 `dist/`·`build/`·`data_ui*/`·루트 `*.log`·`shots/`·`screen_url.txt`·`.pytest_cache`·`__pycache__` 삭제. `docs/landing/assets/shots/`(12장)는 랜딩이 참조하므로 보존. `web/fonts/README.md` 옛 폰트 언급 삭제 |
