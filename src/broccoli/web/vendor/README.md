# vendor/ — 화면에 쓰는 외부 오픈소스 (오프라인 벤더링)

로컬 앱이므로 CDN을 쓰지 않고 파일을 저장소에 포함한다. 라이선스는 항목별로 아래 표에 적는다.
글꼴 파일은 `web/fonts/` 에 따로 두었다(`web/fonts/README.md` 참고 — Paperlogy·NemoBandeut·PixelKkwakchan13 모두 OFL 1.1).

| 파일 | 출처 | 라이선스 | 기록 시점 커밋 |
|---|---|---|---|
| `phosphor/phosphor-sprite.svg`, `LICENSE` | https://github.com/phosphor-icons/core (`@phosphor-icons/core` 2.1.1, regular) | MIT © 2023 Phosphor Icons | 2.1.1 |

- `phosphor-sprite.svg`는 아이콘 23종을 `<symbol id="ph-…">`로 묶은 스프라이트다. 화면 코드는 `icons.js`의 `phIcon("이름")`으로 `<svg><use href="…/phosphor-sprite.svg#ph-이름">`을 만든다. 아이콘을 추가할 때는 `@phosphor-icons/core/assets/regular/<이름>.svg`를 받아 같은 형식의 symbol로 덧붙인다.
