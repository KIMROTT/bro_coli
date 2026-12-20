---
name: blocked-page-recovery
description: 페이지 수집이 403/429·페이월·WAF로 막혔을 때 대체 경로로 복구한다.
triggers: ["blocked page recovery", "blocked-page-recovery", "Wayback", "Archives", "Paywall", "WAF", "차단 페이지", "아카이브"]
version: 1
enabled: true
created: 2026-12-16
updated: 2026-12-16
use_count: 0
source: builtin
---

## 준비물
- `skills/blocked-page-recovery/scripts/recover_page.py` 스크립트(표준 라이브러리만) — 3단계 Jina Reader는 `JINA_API_KEY` 필요
- 준비물이 없으면 이 스킬 대신 다른 방법으로 시도하고, 사용자에게 무엇이 필요한지 알려 준다.
- 브로콜리 기본 스킬(MIT)을 브로콜리용으로 옮긴 스킬이에요. 도구 이름은 브로콜리 도구로 바꿨어요.

## 브로콜리 도구 이름
- 셸 명령: shell_exec · 파일 읽기: fs_read · 폴더 목록: fs_list · 파일 검색: fs_search
- 파일 쓰기: fs_write · 파일 삭제: fs_delete · 웹 검색: web_search · 페이지 읽기: fetch_url
- 내 자료 검색: kb_search · 질문: ask_user · 이 앱에 없는 도구는 '(이 앱에서는 생략)'으로 표시했어요.

# 막힌 페이지 복구

페이지를 가져오지 못할 때 — 403/429, Cloudflare "Just a moment...", 페이월, 봇 차단 중간 페이지 — 포기하거나 같은 URL을 반복 요청하지 않는다. 제3자 서비스가 페이지의 **사본**을 갖고 있는 경우가 많다. 비용이 적은 순서로 아래 사다리를 내려간다.

## 사다리

```
1. Wayback Machine  — archive.org "available" API  (snapshot + timestamp)
2. archive.today    — domain rotation: archive.ph → .md → .li → .is
3. Jina Reader      — only if JINA_API_KEY is set  (live server-side render)
4. API-first pivot  — look for /api/, /graphql, .json, or RSS on the same host
5. Real browser     — browser tool as the last, most expensive resort
```

이 앱에는 `browser` 도구가 없어 5단계는 (이 앱에서는 생략)한다.

번들 스크립트로 한 번에 실행한다(`shell_exec`):

```bash
python3 skills/blocked-page-recovery/scripts/recover_page.py "https://example.com/blocked-article" --json
```

스크립트는 각 경로를 순서대로 시도하고 모든 본문을 검증하며(아래 "가짜 성공" 참고), 처음으로 진짜 성공한 결과와 출처를 출력한다.

## 출처(provenance) 원칙 (양보 불가)

복구한 사본마다 출처가 따라붙으며, 인용할 때 반드시 보존한다:

| 경로 | 출처 구분 | 인용 방법 |
|-------|-----------|-------------|
| Wayback / archive.today | `snapshot` | 스냅샷 날짜와 함께 인용: "as archived 2026-08-06". 스냅샷을 현재 페이지처럼 제시하지 않는다 — 오래된 내용일 수 있다. |
| Jina Reader | `live` | 라이브 페이지의 서버 측 재렌더링. 평소처럼 인용한다. |
| 라이브 가져오기 / 브라우저 | `live` | 평소처럼 인용한다. |

사용자가 *현재* 데이터(가격, 재고, 속보)를 원하면 스냅샷은 답이 아니라 맥락이다 — 이를 명시하고 스냅샷의 나이를 밝힌다.

## 수동 경로

### 1. Wayback Machine (출처가 가장 좋음, 먼저 시도)

```bash
# 탐색: 가장 가까운 스냅샷 URL + 타임스탬프를 JSON으로 반환
curl -sL "https://archive.org/wayback/available?url={URL}"
# 그다음 archived_snapshots.closest.url을 가져온다
```

스냅샷을 많이 열거하거나 삭제된 페이지를 복구할 때는 CDX 인덱스를 쓴다:

```bash
curl -sL "https://web.archive.org/cdx/search/cdx?url={URL}&output=json&limit=10"
```

CDX는 부하 시 간헐적으로 503을 반환한다. 그럴 때는 `available` API로 폴백하고 연타하지 않는다.

적용: 공개적으로 크롤링된 모든 URL. 실패: robots로 막힌 사이트, 한 번도 크롤링되지 않은 URL, JS 전용 SPA(스냅샷은 렌더링하지 않음).

### 2. archive.today (페이월, 삭제된 콘텐츠)

사용자 제출 아카이브 — Wayback에 없는 페이월 뉴스 기사가 자주 있다. 속도 제한이 공격적(429)이고 도메인을 순환하므로 반복한다:

```bash
for d in archive.ph archive.md archive.li archive.is; do
  curl -sL --max-time 20 "https://$d/newest/{URL}" -o 데이터 폴더/cache/scratch/page.html \
    -w "%{http_code}" && break
done
```

**상태 코드가 아니라 본문을 검증한다** — 429도 크기만 보면 성공처럼 보이는 수 KB의 속도 제한 HTML을 보낸다.

### 3. Jina Reader (`JINA_API_KEY` 필요)

`r.jina.ai`는 실제 브라우저로 라이브 페이지를 서버 측에서 재렌더링해 마크다운으로 반환한다. 익명 접근은 종료됐고(401 → Turnstile) 키가 필요하다:

```bash
curl -s -H "Authorization: Bearer ***" "https://r.jina.ai/{URL}"
```

아카이브가 못 하는 JS SPA를 처리한다. 환경 변수가 없으면 이 경로는 건너뛴다.

### 4. API 우선 전환

WAF는 HTML 표면을 뒤의 데이터 엔드포인트보다 훨씬 공격적으로 보호한다. 한 사이트에서 2~3번 막히면 HTML과 싸우지 말고 다음을 찾는다:

- 페이지 URL의 `/api/...`, `/graphql`, `.json` 변형
- RSS/Atom 피드(`/feed`, `/rss`, 복구한 사본의 `<link rel="alternate">`)
- 게이트되지 않은 정규 URL을 드러내는 사이트맵(`/sitemap.xml`)

## 가짜 성공 — 거짓말하는 경로

이들은 페이지가 아닌 그럴듯한 본문과 함께 HTTP 200을 반환한다. 스크립트가 자동으로 거부하고, 수동으로도 거부한다:

- **Google Cache는 죽었다**(2024년 중반 이후). `webcache.googleusercontent.com`은 200과 수십 KB를 반환하지만 캐시가 아니라 JS 리다이렉트가 있는 Google Search 중간 페이지다. 절대 쓰지 않는다.
- **AMP 캐시**(`*.cdn.ampproject.org`)는 대부분 원래(차단된) URL을 가리키는 ~300바이트 `<title>Redirecting</title>` 메타 리프레시 스텁을 반환한다. 이를 성공으로 취급하면 가져오기 루프가 생긴다.
- **속도 제한 본문**: archive.today의 429 페이지는 수 KB HTML이다. 크기가 아니라 대상의 실제 콘텐츠(제목 단어, 기대 문자열)를 확인한다.

스크립트가 적용하는 탐지 휴리스틱: 경로별 바이트 하한 미만 본문, 원래 호스트를 가리키는 메타 리프레시/JS 리다이렉트 스텁, 중간 페이지 제목("Just a moment", "Redirecting", "Google Search", "Attention Required").

## 프록시 릴레이: 쓰지 않는다

일반 "web proxy" 릴레이는 구조상 중간자다. 쿠키나 Authorization 헤더를 절대 보내지 말고, 사용자가 의지할 작업에 쓰지 않는다 — 출처를 검증할 수 없다. 최소한 사본에 타임스탬프를 남기는 아카이브를 선호한다.
