# licenses/ — 제3자 라이선스 원문 모음

이 폴더는 브로콜리에 포함된 제3자 구성요소의 라이선스 원문과 고지입니다. 요약·목록은 루트의 `THIRD_PARTY_NOTICES.md` 에 있습니다.
앱 자체의 라이선스는 루트의 `LICENSE` (MIT License) 파일입니다. 브랜드 로고·심볼·클레이 에셋은 브로콜리 프로젝트 소유이며, 워드마크 글꼴 NemoBandeut(네모반듯체)는 SIL OFL 1.1을 따릅니다(원문: `fonts/OFL-NemoBandeut.txt`).

| 폴더/파일 | 내용 |
|---|---|
| `Apache-2.0.txt` | Apache License 2.0 표준 전문 (python-hwpx-automation·python-hwpx·python-multipart·tzdata·opentelemetry-api 등) |
| `fonts/` | OFL 1.1 전문 3종 — NemoBandeut(제목)·Paperlogy(본문)·PixelKkwakchan13(상태 표시) |
| `web/` | html2canvas(MIT), Phosphor Icons(MIT), liquid-glass-js(MIT) |
| `skills-upstream/` | 기본 스킬의 원저작물 MIT 라이선스 — Hermes Agent, architecture-diagram-generator, baoyu-skills, humanizer, get-shit-done |
| `hangeul-gosu/` | hangeul-gosu (https://github.com/yoorrard/hangeul-gosu) — MIT License, Copyright (c) 2026 유영재 (yoorrard) |
| `python/<패키지>/` | 런타임에 포함되는 Python 패키지별 라이선스 파일 원문 (배포 패키지의 METADATA 기준으로 그대로 복사) |
| `python-runtime/` | 이 앱이 번들하는 CPython 3.14 런타임(PSF License). OpenSSL 3(libcrypto/libssl)은 Apache-2.0 (`Apache-2.0.txt`)을 따릅니다. |

참고:
- `python-hwpx`·`python-hwpx-automation` 의 `NOTICE` 파일에는 한글과컴퓨터 공개 문서 참고 문구와 clean-room 참고 목록이 들어 있으며, Apache-2.0 제4조에 따라 원문 그대로 전달합니다.
- PyInstaller(빌드 도구)의 부트로더는 GPLv2+예외 조항이며, 그 예외가 번들 실행 파일을 GPL로 전염시키지 않습니다. 빌드 도구 자체는 배포물에 포함되지 않습니다.
- Microsoft Visual C++ 런타임 DLL(VCRUNTIME140)은 Microsoft 재배포 가능 목록에 따라 포함됩니다.
- 각 패키지가 우연히 동봉하는 `*.dist-info/licenses/` 폴더(click·opentelemetry_api·pydantic 등)는 PyInstaller가 메타데이터를 복사한 것이며, 이 폴더의 사본과 같은 내용입니다.
