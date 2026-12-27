# 브로, 콜리(Broccoli) — 제품 소개 랜딩 페이지

`docs/landing/index.html` 은 **제품 소개용 정적 페이지**예요. 앱 본체(`src/broccoli/`), 테스트, EXE 패키징에는 포함되지 않습니다.

## 여는 법

가장 좋은 방법은 로컬 서버로 여는 것이에요(히어로의 WebGL 리퀴드 글래스가 동작).

```powershell
cd docs\landing
python -m http.server 8795 --bind 127.0.0.1
# 브라우저에서 http://127.0.0.1:8795/ 열기
```

`index.html` 을 더블클릭(`file://`)해도 열립니다. 다만 브라우저 보안 규칙 때문에 ES 모듈(`liquid-glass.js`)이 로드되지 않아
히어로가 **순수 CSS 폴백 유리 질감**으로 표시돼요(디자인·레이아웃은 그대로). WebGL이 없는 PC에서도 컴포넌트가 자동으로 CSS 유리로 대체합니다.

## 구성

| 경로 | 내용 |
|---|---|
| `index.html` | 랜딩 본문(상단 고정 내비 · 히어로 · **30초 소개 영상** · 킬러 기능 3종 · 40종 스킬 · 일반 vs 개발자 모드 · 안심 보안 · 시작하기) |
| `assets/landing.css` | 스타일(@font-face, 다크 테마 토큰, 유리 폴백, 소개 영상 프레임, 반응형) |
| `assets/landing.js` | 라이트박스 · 소개 영상 음소거 자동재생 보정 · 스크롤 등장 · 주요 기능 Before/After 슬라이더(마우스·터치·키보드) · 숫자 Count Up · 다운로드 자석 호버(±4px) · 더보기 화살표 호버(의존성 없음) |
| `assets/teaser.mp4` | **30초 소개 영상**(1920×1080 · 60fps · H.264/AAC · 약 13.8MB) — `promo-video/out/broccoli-teaser-16x9.mp4` 를 복사한 파일. 앱/EXE 패키징에는 포함되지 않음 |
| `assets/teaser-poster.jpg` | 소개 영상 포스터(1280×720, 로딩 전 표시) — `promo-video/out/poster-16x9.png` 에서 변환 |
| `assets/og-image.png` | 링크 공유(Open Graph · Twitter/X · 스레드·카톡) 배너 1200×630 — 원래 `promo-video` 의 `OgImage` 컴포지션으로 렌더했고, 로고 교체 뒤에는 `scripts/build_brand_assets.py` 가 왼쪽 타일 자리만 새 라이트 타일 로고로 바꿉니다. `<head>` 의 `og:image`·`twitter:image` 가 이 파일(절대 URL)을 가리킴 |
| `assets/fonts/` | `NemoBandeut-Regular.ttf`(OFL 1.1, 제목) · `Paperlogy-*.ttf`(OFL 1.1, 본문) + 라이선스 전문 — 앱과 같은 파일 |
| `assets/vendor/liquid-glass.js` | [liquid-glass](https://github.com/MuhammadaliMS/liquid-glass) (MIT, © 2026 zerowing) + `LICENSE-liquid-glass.txt` |
| `assets/shots/` | 주요 기능 Before/After 슬라이더 이미지 3쌍 — `hwpx-before/after.png`(한글 양식 수정 전·후), `folder-before/after.png`(폴더 정리 전·후), `brows-search-before/after.png`(요청·답신, 산타 카리나 직캠 검색). 두 장은 같은 캔버스 크기로 맞추고, 슬라이더는 `clip-path`로 전 이미지를 가리며 후 이미지를 드러냅니다. 한글 문서 이미지의 계좌번호 줄은 불투명 검은 박스로 가렸습니다. |

## 30초 소개 영상 (`#teaser`)

- 히어로 바로 아래, 킬러 기능 섹션 이전에 `<video id="teaser-video" src="assets/teaser.mp4" autoplay muted loop playsinline controls preload="metadata" poster="assets/teaser-poster.jpg">` 로 들어갑니다.
- 음소거 상태로 자동 재생되고(스크롤로 화면에 들어올 때 시작), 사용자가 네이티브 컨트롤의 스피커 아이콘으로 소리를 켜거나 전체화면 버튼으로 크게 볼 수 있어요.
- `prefers-reduced-motion: reduce` 설정이면 자동재생하지 않고 포스터만 보여 줍니다(`landing.js`).
- 다시 렌더해서 바꿀 때: `promo-video` 에서 `npm run render` → `promo-video/out/broccoli-teaser-16x9.mp4` 를 `docs/landing/assets/teaser.mp4` 로 복사(포스터는 `poster-16x9.png` → `teaser-poster.jpg` 1280×720 변환) → 공개 저장소 `KIMROTT/bro_coli` 에 `index.html`·`assets/` 반영.

## 링크 공유 메타 (`<head>`)

- `og:type/site_name/locale/url/title/description/image(+type·width·height·alt)` 와 `twitter:card=summary_large_image` · `twitter:title/description/image/image:alt` 를 넣었습니다. 이미지 주소는 `https://kimrott.github.io/bro_coli/assets/og-image.png`(절대 URL)입니다.
- 배너 다시 만들기: 레이아웃을 새로 그릴 때는 `cd promo-video && npm run og` → `promo-video/out/og-image.png`(1200×630) → `docs/landing/assets/og-image.png` 로 복사. 로고만 바뀌었을 때는 `python scripts/build_brand_assets.py` 가 타일 자리만 갱신합니다.
- 카톡·스레드는 캐시가 있어서, 이미지를 바꾼 뒤에는 공유 디버거(카카오 Developers → 도구 → 공유 디버거)나 `?v=2` 같은 쿼리를 붙여 새로 긁히게 해야 바로 반영될 수 있습니다.

## 브랜드 로고 (A. 오디오 파형)

- 기준 도형은 100 그리드예요. 타일 100×100 · 둥글기 22 · `#0A0F0C`, 파형 막대 5개(폭 9 · 둥글기 4.5 · `#22C55E`), 라이트 타일은 `#F5F7F5` 입니다.
- 어두운 배경(헤더·히어로·공유 배너)에는 **라이트 타일** 로고(`assets/brand-mark-64.png` · `assets/broccoli-clay-tile-1024.png`), 앱과 파비콘은 **다크 타일 / 투명 파형**을 씁니다.
- 아이콘·파비콘·트레이 아이콘·락업·공유 배너를 한 번에 다시 만들 때는 저장소 루트에서 `python scripts/build_brand_assets.py` 를 실행하세요. 작은 크기(16~48px)는 막대 사이 간격이 뭉개지지 않도록 정수 픽셀 기준으로 따로 그립니다.

## 숫자·목록의 출처 (바뀌면 이 페이지도 갱신)

- **기본 스킬 40종**: `src/broccoli/skills_bundled/bundled_manifest.json`(번들 v6)의 40개 슬러그·설명을 분야별로 묶었습니다.
- **설정 127개**: `src/broccoli/api/routes_settings.py` 의 `USER_SETTING_KEYS ∪ LIST_SETTING_KEYS ∪ NUMBER_SETTING_KEYS ∪ BOOL_SETTING_KEYS` = 127키.
  일반 화면에서 다루는 키 14개, 개발자 모드 전용 113개(v0.5.0 에서 자동 폴백 2키 + OCR 2키, v0.5.4 에서 기본 브라우저 1키 추가).
- **내장 도구 33개**, **검수 8종**, **표준 템플릿 4종**: M5-3 구현 기준.
- **내 자료 형식·OCR**: v0.5.0 확장 1차 — KB 는 PDF·MD·TXT·DOCX·XLSX·PPTX·HTML·CSV·HWPX, 이미지·글자층 없는 PDF 는 Windows 내장 OCR.
- 다운로드 버튼(상단 내비 · 히어로 · 하단 카드)은 GitHub Releases 최신 설치 파일 직통 주소
  `https://github.com/KIMROTT/bro_coli/releases/latest/download/Broccoli-Setup-0.9.4.exe` 로 연결됩니다.
  버전을 올리면 설치 파일명·이 주소를 함께 갱신하세요.
- 공개 배포 저장소는 `KIMROTT/bro_coli` — 이 페이지는 GitHub Pages(`main` 브랜치 `/` 루트, https://kimrott.github.io/bro_coli/)로 열리고,
  저장소 루트의 `index.html`·`assets/` 가 소개 페이지이고, 앱 소스(`src/`·`tests/`·`packaging/`·`scripts/`)와 문서(`docs/`), `licenses/` 도 MIT 라이선스로 함께 공개합니다. `docs/landing/` 은 같은 소개 페이지의 사본입니다.

## 라이선스 고지

- 글꼴: **NemoBandeut(네모반듯체)** Regular — SIL OFL 1.1, © 2026 Lee Heebae (Pear Type Foundry), 예약 글꼴 이름 `NemoBandeut`/`네모반듯체` · **Paperlogy** — SIL OFL 1.1. 전문은 `assets/fonts/OFL-*.txt`.
- liquid-glass — MIT License, © 2026 zerowing (`assets/vendor/LICENSE-liquid-glass.txt`).
- 스크린샷: 브로콜리 실제 앱 화면(가짜 AI 서버로 실측).
