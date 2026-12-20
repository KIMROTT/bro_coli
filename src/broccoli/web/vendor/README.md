# vendor/ — 화면에 쓰는 외부 오픈소스 (오프라인 벤더링)

로컬 앱이므로 CDN을 쓰지 않고 파일을 저장소에 포함한다. 라이선스는 항목별로 아래 표에 적는다.
글꼴 파일은 `web/fonts/` 에 따로 두었다(`web/fonts/README.md` 참고 — Paperlogy·NemoBandeut·PixelKkwakchan13 모두 OFL 1.1).

| 파일 | 출처 | 라이선스 | 기록 시점 커밋 |
|---|---|---|---|
| `html2canvas.min.js` (1.4.1) | https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js — https://html2canvas.hertzen.com | MIT © 2022 Niklas von Hertzen (파일 헤더에 고지) | 1.4.1 |
| `liquid-glass/container.js`, `button.js`, `glass.css`, `LICENSE` | https://github.com/dashersw/liquid-glass-js | MIT © 2025 Armagan Amcalar | `78cb6ccb0b9987bb60a88b14ccbd13a9e6e8ab2a` |
| `phosphor/phosphor-sprite.svg`, `LICENSE` | https://github.com/phosphor-icons/core (`@phosphor-icons/core` 2.1.1, regular) | MIT © 2023 Phosphor Icons | 2.1.1 |

- `liquid-glass-js`는 페이지 스냅샷(`html2canvas`)을 WebGL로 굴절·블러 처리해 리퀴드 글래스 효과를 낸다. 그래서 `html2canvas`가 함께 필요하다.
- 적용 위치: 사이드바 브랜드 마크(원형)와 툴바의 `+` 버튼(원형)만. 나머지 유리 표면(사이드바·툴바·입력 도크·하단 탭바)은 CSS `backdrop-filter`로 만든다 (리퀴드 글래스는 기능 레이어의 중요한 컨트롤 몇 개에만 — `liquid-glass.md › Restraint`).
- WebGL·html2canvas를 못 쓰는 환경에서는 JS 버튼이 자동으로 CSS 폴백(그라디언트 원)으로 대체된다.
- `phosphor-sprite.svg`는 아이콘 23종을 `<symbol id="ph-…">`로 묶은 스프라이트다. 화면 코드는 `icons.js`의 `phIcon("이름")`으로 `<svg><use href="…/phosphor-sprite.svg#ph-이름">`을 만든다. 아이콘을 추가할 때는 `@phosphor-icons/core/assets/regular/<이름>.svg`를 받아 같은 형식의 symbol로 덧붙인다.
