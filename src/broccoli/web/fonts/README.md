# fonts/ — 앱에 넣은 글꼴 (오프라인 번들)

| 파일 | 용도 | 출처 | 라이선스 |
|---|---|---|---|
| `Paperlogy-4Regular.ttf` · `5Medium` · `6SemiBold` · `7Bold` | 본문·UI·채팅 (400/500/600/700) | Paperlogy 1.001 — https://github.com/Freesentation/paperlogy (계획 김도균, 디자인 이주임) | **SIL OFL 1.1** — `OFL-Paperlogy.txt` (앱에 포함·재배포 가능, 폰트 단독 판매만 금지) |
| `PixelKkwakchan13.ttf` | **상태 표시 전용**: "콜리가 생각하고 있어요…"·작업 단계 칩(픽셀꽉찬체13, 원본 13px에서만 또렷) | 픽셀꽉찬체13 1.000 © 2026 Hajin Yoon (사용자 제공 파일) | **SIL OFL 1.1**(글꼴 name 테이블 표기) — `OFL-PixelKkwakchan13.txt` |
| `NemoBandeut-Regular.ttf` | **메인 제목 전용** (브랜드 이름·세션 제목·페이지/모달/빈 채팅 제목) | 네모반듯체(NemoBandeut) Regular — Pear Type Foundry 2026, © 이희배 (https://peartype.kr) | **SIL OFL 1.1** — `OFL-NemoBandeut.txt` (예약 글꼴 이름 `NemoBandeut`/`네모반듯체`, 원본 무수정 번들). 한글 2,780자 + 숫자·기호, **로마자 없음** → 제목의 영문·드문 음절은 Paperlogy 로 대체 |

## 바꾸는 방법
- 글꼴 지정은 `../tokens.css` 의 `--font`(본문·채팅) · `--font-title`(제목) · `--font-pixel`/`--text-pixel`(상태 표시) · `--chat-weight`(채팅 굵기, 700=Bold / 500=Medium) 만 바꾸면 된다.
- 제목 글꼴은 NemoBandeut(OFL 1.1)다. 다른 제목 글꼴로 바꾸려면 이 폴더에 파일 + 라이선스 전문을 넣고 `tokens.css` 의 `@font-face` 와 `--font-title` 만 고치면 된다.
- `NemoBandeut-Regular.ttf` 는 OFL 의 예약 글꼴 이름(RFN)이 있어 수정·파생 금지가 아니라 **파생본에 같은 이름을 쓰지 못한다** — 파일을 고치지 않고 그대로 번들하므로 문제없다.
