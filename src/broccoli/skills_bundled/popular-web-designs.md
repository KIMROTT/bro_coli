---
name: popular-web-designs
description: 실제 디자인 시스템 54종(Stripe, Linear, Vercel)을 참고해 HTML/CSS 페이지를 만든다.
triggers: ["popular-web-designs", "popular web designs", "design", "css", "html", "ui", "웹 디자인", "디자인 시스템"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- 외부 CLI·패키지 없음 — 단일 HTML/CSS 작성. 브라우저 스크린샷 검증 도구는 이 앱에서 생략
- 원문 `templates/<site>.md` 54개 템플릿은 동봉되지 않았어요 — 이 앱 번들에 없다. 아래 카탈로그의 사이트별 스타일 설명, 폰트 대체표, HTML 패턴으로 직접 설계한다
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# 인기 웹 디자인

HTML/CSS 생성에 바로 쓰는 실제 디자인 시스템 54종. 원문 템플릿은 사이트의 색 팔레트, 활자 위계, 컴포넌트 스타일, 간격 체계, 그림자, 반응형 동작과 정확한 CSS 값이 담긴 에이전트 프롬프트를 제공했다. 이 앱에는 템플릿 파일이 동봉되지 않았으므로 아래 카탈로그·폰트 표·패턴을 시각 어휘로 쓴다.

## 관련 디자인 스킬

- **`claude-design`** — 디자인 *과정과 취향*(브리프 범위, 변형 제작, 로컬 HTML 검증, AI slop 회피). 알려진 브랜드 스타일의 페이지를 원할 때 함께 쓴다: `claude-design`이 워크플로를 주도하고 이 스킬이 시각 어휘를 공급한다.
- **`design-md`** — 선택. 산출물이 렌더된 아티팩트가 아니라 공식 DESIGN.md 토큰 스펙 파일일 때 쓴다. 원문 설치 명령은 원문 전용 설치 명령이며 이 앱에는 동봉되지 않았다.

## 사용법

1. 아래 카탈로그에서 디자인을 고른다.
2. 원문은 `skill_view(name="popular-web-designs", file_path="templates/<site>.md")`로 템플릿을 로드했다. 이 앱에서는 템플릿이 미동봉이므로, 해당 사이트의 스타일 설명과 아래 폰트 대체·HTML 패턴으로 대체 구현한다.
3. 디자인 토큰과 컴포넌트 스펙에 맞춰 HTML을 생성한다.
4. `generative-widgets` 스킬로 cloudflared 터널을 통해 결과를 서빙하는 단계는 이 앱에서 생략한다.

각 템플릿의 상단 **브로콜리 Implementation Notes**에는 CDN 폰트 대체와 Google Fonts `<link>` 태그, 주요/고정폭 CSS font-family 스택, HTML 작성에 `write_file`(→ `fs_write`), 검증에 `browser_exec`(`capture_screenshot()`)를 쓰라는 안내가 있었다. 이 앱에서 브라우저 도구는 생략한다.

## HTML 생성 패턴

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Page Title</title>
  <!-- Paste the Google Fonts <link> from the template's 브로콜리 notes -->
  <link href="https://fonts.googleapis.com/css2?family=..." rel="stylesheet">
  <style>
    /* Apply the template's color palette as CSS custom properties */
    :root {
      --color-bg: #ffffff;
      --color-text: #171717;
      --color-accent: #533afd;
      /* ... more from template Section 2 */
    }
    /* Apply typography from template Section 3 */
    body {
      font-family: 'Inter', system-ui, sans-serif;
      color: var(--color-text);
      background: var(--color-bg);
    }
    /* Apply component styles from template Section 4 */
    /* Apply layout from template Section 5 */
    /* Apply shadows from template Section 6 */
  </style>
</head>
<body>
  <!-- Build using component specs from the template -->
</body>
</html>
```

파일은 `fs_write`로 쓰고, 서빙은 `generative-widgets` 워크플로(cloudflared 터널)로 하며, 검증은 `browser_exec`로 페이지를 열어 `capture_screenshot()`을 찍고 이미지를 확인한다. 이 앱에서는 서빙·브라우저 검증을 생략하고 HTML/CSS 정적 검토와 가능한 파일 확인으로 검증한다.

## 폰트 대체 참고

대부분의 사이트는 CDN으로 구할 수 없는 독점 폰트를 쓴다. 원문 템플릿은 디자인 성격을 살리는 Google Fonts 대체를 매핑했다.

| 독점 폰트 | CDN 대체 | 성격 |
|---|---|---|
| Geist / Geist Sans | Geist (Google Fonts) | 기하학적, 좁은 자간 |
| Geist Mono | Geist Mono (Google Fonts) | 깔끔한 고정폭, 합자 |
| sohne-var (Stripe) | Source Sans 3 | 가벼운 굵기, 우아함 |
| Berkeley Mono | JetBrains Mono | 기술적 고정폭 |
| Airbnb Cereal VF | DM Sans | 둥글고 친근한 기하 |
| Circular (Spotify) | DM Sans | 기하학적, 따뜻함 |
| figmaSans | Inter | 깔끔한 휴머니스트 |
| Pin Sans (Pinterest) | DM Sans | 친근하고 둥근 |
| NVIDIA-EMEA | Inter (or Arial system) | 산업적, 깔끔함 |
| CoinbaseDisplay/Sans | DM Sans | 기하학적, 신뢰감 |
| UberMove | DM Sans | 굵고 타이트 |
| HashiCorp Sans | Inter | 엔터프라이즈, 중립 |
| waldenburgNormal (Sanity) | Space Grotesk | 기하학적, 약간 좁음 |
| IBM Plex Sans/Mono | IBM Plex Sans/Mono | Google Fonts에서 제공 |
| Rubik (Sentry) | Rubik | Google Fonts에서 제공 |

CDN 폰트가 원본과 같으면(Inter, IBM Plex, Rubik, Geist) 손실이 없다. 대체 폰트(DM Sans, Source Sans 3 등)를 쓰면 굵기·크기·자간 값을 원문 계승 그대로 맞춘다 — 폰트 얼굴보다 이 값들이 시각 정체성을 더 크게 좌우한다.

## 디자인 카탈로그

**AI·ML:** `claude.md`(따뜻한 테라코타·편집 레이아웃) · `cohere.md`(선명한 그라디언트·데이터 대시보드) · `elevenlabs.md`(다크 시네마틱·오디오 파형) · `minimax.md`(강한 다크·네온) · `mistral.ai.md`(프랑스풍 미니멀·보라) · `ollama.md`(터미널 우선·모노크롬) · `opencode.ai.md`(개발자 다크·전체 모노) · `replicate.md`(깨끗한 흰 캔버스·코드 중심) · `runwayml.md`(시네마틱 다크·미디어 풍부) · `together.ai.md`(기술적 청사진) · `voltagent.md`(보이드 블랙·에메랄드·터미널) · `x.ai.md`(단호한 모노크롬·미래적 미니멀·전체 모노)

**개발 도구·플랫폼:** `cursor.md`(매끈한 다크·그라디언트) · `expo.md`(다크·좁은 자간·코드 중심) · `linear.app.md`(초미니멀 다크·정밀·보라) · `lovable.md`(장난스러운 그라디언트) · `mintlify.md`(깔끔한 녹색·읽기 최적화) · `posthog.md`(장난스러운 브랜드·개발자 다크) · `raycast.md`(매끈한 다크 크롬·선명한 그라디언트) · `resend.md`(미니멀 다크·모노 강조) · `sentry.md`(다크 대시보드·데이터 밀집·분홍보라) · `supabase.md`(다크 에메랄드·코드 우선) · `superhuman.md`(프리미엄 다크·키보드 우선·보라 글로우) · `vercel.md`(흑백 정밀·Geist 폰트) · `warp.md`(다크 IDE풍·블록 명령 UI) · `zapier.md`(따뜻한 오렌지·친근한 일러스트)

**인프라·클라우드:** `clickhouse.md`(노랑 강조·기술 문서) · `composio.md`(모던 다크·컬러 통합 아이콘) · `hashicorp.md`(엔터프라이즈 깔끔·흑백) · `mongodb.md`(초록 잎 브랜드·개발자 문서) · `sanity.md`(빨강 강조·콘텐츠 우선 편집) · `stripe.md`(시그니처 보라 그라디언트·굵기 300 우아함)

**디자인·생산성:** `airtable.md`(컬러풀·친근·구조화 데이터) · `cal.md`(깔끔한 중립 UI·개발자 지향) · `clay.md`(유기적 형태·부드러운 그라디언트·아트 디렉션) · `figma.md`(선명한 멀티컬러·장난스럽고 프로페셔널) · `framer.md`(강한 흑청·모션 우선·디자인 지향) · `intercom.md`(친근한 파랑·대화형 UI) · `miro.md`(밝은 노랑·무한 캔버스) · `notion.md`(따뜻한 미니멀·세리프 제목·부드러운 표면) · `pinterest.md`(빨강 강조·메이슨리 그리드·이미지 우선) · `webflow.md`(파랑 강조·세련된 마케팅 사이트)

**핀테크·크립토:** `coinbase.md`(깔끔한 파랑·신뢰·기관풍) · `kraken.md`(보라 강조 다크·데이터 밀집 대시보드) · `revolut.md`(매끈한 다크·그라디언트 카드·핀테크 정밀) · `wise.md`(밝은 초록·친근하고 명료)

**엔터프라이즈·소비자:** `airbnb.md`(따뜻한 코랄·사진 중심·둥근 UI) · `apple.md`(프리미엄 여백·SF Pro·시네마틱 이미지) · `bmw.md`(다크 프리미엄·정밀 공학) · `ibm.md`(Carbon 디자인 시스템·구조화된 파랑) · `nvidia.md`(초록-검정 에너지·기술적 힘) · `spacex.md`(단호한 흑백·풀블리드 이미지·미래적) · `spotify.md`(다크 위 선명한 초록·굵은 활자·앨범 아트 중심) · `uber.md`(강한 흑백·타이트 활자·도시적 에너지)

## 디자인 선택 기준

콘텐츠에 맞춰 고른다.
- **개발자 도구/대시보드:** Linear, Vercel, Supabase, Raycast, Sentry
- **문서/콘텐츠 사이트:** Mintlify, Notion, Sanity, MongoDB
- **마케팅/랜딩:** Stripe, Framer, Apple, SpaceX
- **다크 모드 UI:** Linear, Cursor, ElevenLabs, Warp, Superhuman
- **밝고 깔끔한 UI:** Vercel, Stripe, Notion, Cal.com, Replicate
- **장난스럽고 친근함:** PostHog, Figma, Lovable, Zapier, Miro
- **프리미엄/럭셔리:** Apple, BMW, Stripe, Superhuman, Revolut
- **데이터 밀집/대시보드:** Sentry, Kraken, Cohere, ClickHouse
- **고정폭/터미널 미학:** Ollama, OpenCode, x.ai, VoltAgent

원문이 길어 핵심 절차만 담았다.
