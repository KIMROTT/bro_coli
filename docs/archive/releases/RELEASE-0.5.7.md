# 브로, 콜리 v0.5.7 — 보안 패치

v0.5.6 코드베이스·로컬 서버를 대상으로 한 보안 점검(정적 스캔 + 모의 침투)에서 확인된 항목을 고친 보안 패치 릴리스입니다. 점검 보고서: [`docs/SECURITY-AUDIT-2026-12-18.md`](../../SECURITY-AUDIT-2026-12-18.md)

## 1. 브라우저 도구 SSRF 우회 차단 (높음)
- **숫자형 IPv4 우회 막음**: `http://127.1:PORT/`, `http://2130706433:PORT/`, `http://0x7f000001:PORT/`, `http://0177.0.0.1:PORT/` 같은 WHATWG 축약·정수·16진·8진 표기를 브라우저와 같은 규칙으로 먼저 IPv4 로 해석해 사설·루프백·링크로컬·CGNAT(`100.64.0.0/10`)이면 차단합니다(`core/web_policy.py`). Windows `getaddrinfo` 가 이 표기를 IPv4 로 보지 못해 가드를 통과하던 문제를 없앴습니다.
- **파서 불일치 주소 거부**: authority 에 백슬래시가 있거나(`http://127.0.0.1\@evil.example`), `%`·공백·제어문자가 든 호스트, 숫자로 끝나지만 유효한 IPv4 가 아닌 호스트는 차단합니다.
- **차단 문서 즉시 폐기**: 이동 이벤트에서 정책 위반이 확인되면 로딩 중지 + `about:blank` 이동 + 마지막 스냅샷·URL 기록 삭제(`BrowserManager.discard_blocked_page`). 사후 차단이라도 페이지 내용이 남지 않습니다.
- **`browser_read`·`browser_screenshot` 현재 페이지 재검사**: 읽기·캡처 직전에 지금 열린 페이지 주소를 다시 검사하고, 사설망·차단 사이트면 내용을 돌려주지 않고 페이지를 비웁니다. 우회 후 이어서 읽어 가던 내부 페이지 본문 유출을 막습니다.

## 2. 허용 폴더 탈출 — 정션(junction) 추적 차단 (높음)
- `fs_search` 가 `Path.rglob` 으로 NTFS 정션을 따라 내려가 허용 폴더 밖 파일 내용을 돌려주던 문제를 고쳤습니다. 이제 `os.scandir` 기반 안전 순회(`iter_files_safe`)로 **심볼릭 링크·정션·민감 경로를 건너뛰고**, 각 후보의 `resolve()` 결과가 허용 루트 안인지 다시 확인합니다.
- 같은 순회를 `fs_large_files`·`fs_plan_organize` 에도 적용하고, 지식(KB) 폴더 색인(`kb._scan_files`)도 정션 폴더를 건너뛰고 폴더 밖으로 풀리는 파일은 색인하지 않습니다.
- 개별 경로 접근(`fs_read`·`fs_write`·`fs_delete`·`fs_move` 등)의 기존 차단은 그대로입니다.

## 3. 프롬프트 인젝션 대응 — 의심스러운 외부 GET 반출만 승인 카드 (주의)
- 이번 실행에서 **외부 콘텐츠(웹 페이지·검색 결과·외부 API 응답)를 읽은 뒤** 나가는 `http_request`/`fetch_url` GET 의 **쿼리 파라미터에 읽은 내용·비밀값처럼 보이는 데이터가 실린 경우에만** 승인 카드를 띄웁니다(`core/policy.py: outbound_exfil_reason`).
  - 대상: 줄바꿈·문장 부호·코드가 든 값, 32자 이상의 여러 단어 문장, 24자 이상의 `변수=값`, 64자 이상 긴 값, 24자 이상 16진수 덩어리, 32자 이상 혼합 인코딩 문자열, 키·토큰 모양 값.
  - 제외: `api_key`·`token`·`appid` 같은 인증 파라미터 이름의 값, 짧은 검색어·지역·언어·정렬 같은 일반 파라미터, 외부 콘텐츠를 아직 읽지 않은 평소 조회.
- 날씨·뉴스·검색 같은 정상 조회는 이전과 똑같이 승인 없이 동작합니다(회귀 테스트로 고정). 반출 의심 카드는 스마트 보조 판정으로 자동 통과시키지 않습니다.

## 4. 민감정보 마스킹 확장 (주의)
- `secrets/redact.py` 가 다음 모양을 추가로 가립니다: GitHub 토큰(`ghp_`·`github_pat_` 등), AWS 키 ID(`AKIA…`), Stripe(`sk_live_` 등), Hugging Face(`hf_`), NVIDIA(`nvapi-`), Slack(`xox…`), OpenRouter(`sk-or-`), xAI(`xai-`), JWT(`eyJ….….…`), `Authorization: Basic …`, `password=`/`비밀번호:`/`client_secret=` 같은 이름=값, `Cookie`/`Set-Cookie` 헤더, URL 안의 `user:pass@`.
- `redact_obj` 는 딕셔너리 **키 이름**이 비밀값 자리(`password`·`api_key`·`access_token`·`authorization`·`cookie` 등)면 값을 통째로 `[KEY]` 로 바꿉니다. `prompt_tokens`·`has_key`·`last4` 같은 값은 건드리지 않습니다.

## 5. 민감 폴더·파일 보호 (주의)
- 허용 폴더 기본값(사용자 홈)은 그대로 두되, 파일 도구가 **비밀번호·인증서·키가 모이는 경로**는 읽기·검색·쓰기·삭제·이동 모두 거부합니다: `.ssh`·`.gnupg`·`.aws`·`.azure`·`.kube`·`.docker`·`.password-store`·`.1password` 폴더, `.env`·`.env.*`·`.netrc`·`.npmrc`·`.pypirc`·`.pgpass`·`.git-credentials`·`.htpasswd`·`credentials`·`id_rsa`·`id_ed25519`·`vault.dat`, `*.pem`·`*.key`·`*.pfx`·`*.p12`·`*.jks`·`*.keystore`·`*.kdbx`·`*.ppk`·`*.p8`.
- 재귀 검색·대용량 파일 찾기·정리 계획·KB 색인에서도 이 경로는 건너뜁니다. 평범한 문서·코드·폴더는 이전처럼 그대로 다룹니다.

## 6. 기타 강화 (참고)
- **Host 헤더 검증**: `Host` 가 `127.0.0.1`·`localhost`·`[::1]` 가 아니면 API·정적 파일 모두 403(DNS 리바인딩 방어).
- **보안 응답 헤더**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin`, CSP(`default-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'` 등).
- **`shell_exec` 하드 블록 보강**: 파이프·연결 뒤 삭제/변조 명령, `iex`/`iwr`/`Invoke-Expression` 류 다운로드 실행, `Stop-Service`·보안 설정 변경, `reg add`, `icacls`/`takeown`, `vssadmin`, 시스템 폴더 쓰기, `.ssh`/`id_rsa`/`vault.dat`/`.env` 를 읽거나 복사하는 명령.
- **`/api/system/open`**: 실행 파일·스크립트·바로가기(`.exe`·`.ps1`·`.bat`·`.lnk`·`.py` 등)는 열지 않고 403.
- bandit B324(SHA-1) 2건은 규격(WebSocket accept)·요약용이라 `usedforsecurity=False` 로 표시했습니다.

## 검증
- 전체 테스트 **795 passed · 1 skipped** (`python -m pytest`, 네트워크 없이). v0.5.7 신규 회귀 테스트 `tests/test_v0_5_7_security.py` 16개: WHATWG IPv4 파서·URL 가드·차단 페이지 폐기·`browser_read`/`browser_screenshot` 재검사·정션 탈출(fs_search/fs_large_files/fs_plan_organize/KB)·GET 반출 승인 규칙·마스킹 확장·민감 경로 보호·Host 검증·보안 헤더·`/api/system/open` 확장자 차단·shell 하드 블록.
- **공격 재현 재실행(실측)**: URL 정책 60종 → 54종 차단(남은 6종은 `example.com` 등 정상 주소와 userinfo 가 `evil.example` 인 주소뿐). 실제 Edge 로 `127.1`·`2130706433`·`0x7f000001`·`0177.0.0.1`·`0` 을 열면 **사전 차단·로컬 히트 0**, 차단 후 `browser_read` 는 `about:blank`(빈 본문). 정션 3종을 만든 뒤 `fs_search` hit 0·`fs_large_files`/`fs_plan_organize` 결과에 `C:\Windows` 경로 없음, 바깥 파일 변경 0.
- **동결 EXE 스모크(실측)**: `dist/Broccoli/Broccoli.exe --no-window` 실행 → `/api/health` **0.5.7**, 응답 헤더에 `X-Content-Type-Options: nosniff`·`X-Frame-Options: DENY`·`Referrer-Policy: no-referrer`·CSP 포함, `Host: evil.example` → **403**, `Host: localhost` → 200, 무토큰 `/api/settings` → 401. Edge 헤드리스로 화면을 열어 사이드바 `v0.5.7` 렌더 확인, CSP 위반 0건.
- **산출물**: `dist/Broccoli-Setup-0.5.7.exe` **52,879,519 B(50.4 MB)** · SHA-256 `76813c25d6caa55fb3b764168f90ac5e96dfdb417e9cc802f9c688a0a8bc5961` · `dist/Broccoli-Setup-0.5.7.exe.sha256` 91 B · `dist/Broccoli-portable-0.5.7.zip` 71,349,921 B(68.0 MB) · `dist/Broccoli/Broccoli.exe` 14,419,976 B.
