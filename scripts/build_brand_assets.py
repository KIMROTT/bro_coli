"""브랜드 로고(A. 오디오 파형) 에셋 생성기.

기준 도형(100 그리드)
  · 타일  : 100×100, rx 22, #0A0F0C (다크) / #F5F7F5 (라이트)
  · 파형  : 막대 5개, 폭 9, rx 4.5, #22C55E (전부 같은 색)

100 그리드 원본은 큰 크기(64px 이상)에, 16~48px 작은 크기는 막대 사이 간격이
뭉개지지 않도록 정수 픽셀 기준으로 다시 그린 '작은 크기 컷'(CUTS)을 쓴다.
여기서 만든 파일을 앱·소개 페이지·README 가 그대로 쓴다(다시 그리지 않는다).

사용: .venv/Scripts/python.exe scripts/build_brand_assets.py
"""
from __future__ import annotations

import io
import re
from pathlib import Path

import resvg_py
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]

GREEN = "#22C55E"
INK = "#101A14"
TILE_DARK = "#0A0F0C"
TILE_LIGHT = "#F5F7F5"
WHITE = "#FFFFFF"

# 100 그리드 기준 막대 (x, y, 폭, 높이, rx) — 기준 SVG 그대로
BARS = [
    (17.5, 36, 9, 19, 4.5),
    (31.5, 25, 9, 32, 4.5),
    (45.5, 19, 9, 62, 4.5),
    (59.5, 25, 9, 32, 4.5),
    (73.5, 36, 9, 19, 4.5),
]
TILE_RX = 22  # 100 그리드 기준 타일 모서리

# 작은 크기 컷: 정수 픽셀 좌표로 5개 막대의 간격을 1px(16px) / 2px(20~32px) 확보
CUTS = {
    16: dict(w=2, rx=1, x=[1, 4, 7, 10, 13], y=[6, 4, 3, 4, 6], h=[3, 5, 10, 5, 3]),
    20: dict(w=2, rx=1, x=[1, 5, 9, 13, 17], y=[7, 5, 4, 5, 7], h=[4, 6, 12, 6, 4]),
    24: dict(w=2, rx=1, x=[3, 7, 11, 15, 19], y=[9, 6, 4, 6, 9], h=[5, 8, 15, 8, 5]),
    32: dict(w=4, rx=2, x=[2, 8, 14, 20, 26], y=[12, 8, 6, 8, 12], h=[6, 10, 20, 10, 6]),
}

# 가로·세로 락업: 기존 심볼이 차지하던 자리(중심·높이)에 새 파형을 맞춘다
LOCKUPS = [
    ("broccoli-lockup-horizontal-ko.svg", GREEN, 123.9, 127.75, 3.2),
    ("broccoli-lockup-horizontal-ko-white.svg", WHITE, 123.9, 127.75, 3.2),
    ("broccoli-lockup-vertical-ko.svg", GREEN, 289.3, 140.85, 3.7),
]

# 소개 페이지 OG 배너: 기존 흰 타일 자리를 라이트 타일로 바꾼다(같은 자리·크기)
OG_TILE = (105, 146, 308)

ICON_SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]  # assets/broccoli.ico
TRAY_SIZES = [16, 20, 24, 32]
FAVICON_SIZES = [16, 32, 48]


# ── SVG 조각 ────────────────────────────────────────────────────────────────
def _rect(x: float, y: float, w: float, h: float, rx: float, fill: str) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"/>'


def _bars_indent(fill: str, indent: str = "  ") -> str:
    return ("\n" + indent).join(_rect(x, y, w, h, rx, fill) for x, y, w, h, rx in BARS)


def _doc(body: str, title: str = "브로콜리 앱 아이콘", box: int = 100) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {box} {box}" '
        f'width="{box}" height="{box}" role="img" aria-labelledby="t">\n'
        f'  <title id="t">{title}</title>\n'
        f"{body}\n</svg>\n"
    )


def master_svg(tile: str | None, bars: str, title: str = "브로콜리 앱 아이콘") -> str:
    body = [
        f'  <rect width="100" height="100" rx="{TILE_RX}" fill="{tile}"/>' if tile else "",
        f"  {_bars_indent(bars)}",
    ]
    return _doc("\n".join(b for b in body if b), title)


def cut_body(size: int, bars: str, tile: str | None = None) -> str:
    c = CUTS[size]
    parts = []
    if tile:
        parts.append(f'  <rect width="{size}" height="{size}" rx="{round(size * TILE_RX / 100, 2)}" fill="{tile}"/>')
    for x, y, h in zip(c["x"], c["y"], c["h"]):
        parts.append("  " + _rect(x, y, c["w"], h, c["rx"], bars))
    return "\n".join(parts)


def cut_svg(cut_size: int, bars: str, tile: str | None, title: str = "브로콜리") -> str:
    return _doc(cut_body(cut_size, bars, tile), title, box=cut_size)


def maskable_svg() -> str:
    """Android maskable: 바탕을 꽉 채우고 파형은 80% 안전 원 안에 들어가게 0.8배."""
    return _doc(
        f'  <rect width="100" height="100" fill="{TILE_DARK}"/>\n'
        f'  <g transform="translate(50 50) scale(0.8) translate(-50 -50)">\n'
        f"    {_bars_indent(GREEN, '    ')}\n"
        f"  </g>",
        "브로콜리 앱 아이콘",
    )


def square_svg() -> str:
    """apple-touch-icon: 꽉 찬 정사각형 바탕(iOS 가 알아서 둥글게 깎는다)."""
    return _doc(
        f'  <rect width="100" height="100" fill="{TILE_DARK}"/>\n  {_bars_indent(GREEN)}',
        "브로콜리 앱 아이콘",
    )


# ── 래스터·ICO ──────────────────────────────────────────────────────────────
def render(svg: str, size: int, background: str | None = None) -> Image.Image:
    raw = resvg_py.svg_to_bytes(svg_string=svg, width=size, height=size, background=background)
    return Image.open(io.BytesIO(bytes(raw))).convert("RGBA")


def write_png(img: Image.Image, path: Path, rgb: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    (img.convert("RGB") if rgb else img).save(path, format="PNG", optimize=True)


def write_ico(frames: dict[int, Image.Image], path: Path) -> None:
    sizes = sorted(frames)
    frames[sizes[-1]].save(
        path,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=[frames[s] for s in sizes[:-1]],
        bitmap_format="bmp",
    )


def icon_frame_svg(size: int) -> str:
    """앱 아이콘 프레임: 32px 이하·40·48 은 작은 크기 컷, 64px 이상은 100 그리드."""
    if size <= 32:
        return cut_svg(size, GREEN, TILE_DARK, "브로콜리 앱 아이콘")
    if size <= 48:
        return cut_svg(32, GREEN, TILE_DARK, "브로콜리 앱 아이콘")
    return master_svg(TILE_DARK, GREEN)


def tray_svg(size: int, fill: str) -> str:
    return cut_svg(size, fill, None, "브로콜리 트레이 아이콘")


# ── 락업(가로·세로) ─────────────────────────────────────────────────────────
def rewrite_lockup(path: Path, fill: str, cx: float, cy: float, scale: float) -> None:
    text = path.read_text(encoding="utf-8")
    rects = []
    for x, y, w, h, rx in BARS:
        rx0 = cx + scale * (x - 50)
        ry0 = cy + scale * (y - 50)
        rects.append(
            "    " + _rect(round(rx0, 1), round(ry0, 1), round(scale * w, 1), round(scale * h, 1),
                           round(scale * rx, 1), fill)
        )
    group = '  <g id="symbol">\n' + "\n".join(rects) + "\n  </g>"
    new_text, n = re.subn(r'  <g id="symbol">.*?</g>', lambda _m: group, text, count=1, flags=re.S)
    if n != 1:
        raise SystemExit(f"심볼 그룹을 찾지 못했습니다: {path}")
    path.write_text(new_text, encoding="utf-8", newline="\n")


# ── OG 배너 타일 교체 ───────────────────────────────────────────────────────
def refresh_og_tile(path: Path) -> None:
    base = Image.open(path).convert("RGB")
    x0, y0, side = OG_TILE
    # 바깥 2px 까지 덮어 기존 흰 타일의 테두리가 남지 않게 한다
    pad = 2
    tile = render(master_svg(TILE_LIGHT, GREEN, "브로콜리 앱 아이콘"), side + pad * 2)
    base.paste(tile, (x0 - pad, y0 - pad), tile.split()[-1])
    base.save(path, format="PNG", optimize=True)


# ── 메인 ────────────────────────────────────────────────────────────────────
def main() -> None:
    brand = ROOT / "docs" / "assets" / "brand"
    web_brand = ROOT / "src" / "broccoli" / "web" / "brand"
    web = ROOT / "src" / "broccoli" / "web"
    assets = ROOT / "assets"
    landing_assets = ROOT / "docs" / "landing" / "assets"

    # 1) SVG 원본
    files = {
        brand / "broccoli-app-icon.svg": master_svg(TILE_DARK, GREEN, "브로콜리 앱 아이콘"),
        brand / "broccoli-app-icon-light.svg": master_svg(TILE_LIGHT, INK, "브로콜리 앱 아이콘 (라이트)"),
        brand / "broccoli-app-icon-light-green.svg": master_svg(TILE_LIGHT, GREEN, "브로콜리 앱 아이콘 (라이트)"),
        brand / "broccoli-symbol.svg": master_svg(None, GREEN, "브로콜리 심볼"),
        brand / "broccoli-symbol-currentcolor.svg": master_svg(None, "currentColor", "브로콜리 심볼"),
        web_brand / "broccoli-app-icon.svg": master_svg(TILE_DARK, GREEN, "브로콜리 앱 아이콘"),
        web_brand / "broccoli-symbol.svg": master_svg(None, GREEN, "브로콜리 심볼"),
        web / "favicon.svg": _doc(f"  {_bars_indent(GREEN)}", "브로콜리", box=100),
        assets / "favicon.svg": _doc(f"  {_bars_indent(GREEN)}", "브로콜리", box=100),
        landing_assets / "favicon.svg": _doc(f"  {_bars_indent(GREEN)}", "브로콜리", box=100),
    }
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    # 2) 락업 3종: 심볼 자리만 새 파형으로
    for name, fill, cx, cy, scale in LOCKUPS:
        rewrite_lockup(brand / name, fill, cx, cy, scale)

    # 3) 앱 아이콘 .ico (9프레임) + 64px PNG
    write_ico({s: render(icon_frame_svg(s), s) for s in ICON_SIZES}, assets / "broccoli.ico")
    write_png(render(master_svg(TILE_DARK, GREEN), 64), assets / "app-icon-64.png")
    # 소개 페이지(어두운 배경)의 헤더·푸터 마크: 라이트 타일 + 그린 파형
    for folder in (assets, landing_assets):
        write_png(render(master_svg(TILE_LIGHT, GREEN, "브로콜리 앱 아이콘 (라이트)"), 64), folder / "brand-mark-64.png")

    # 4) PWA·애플 아이콘
    for folder in (assets, landing_assets, web):
        write_png(render(master_svg(TILE_DARK, GREEN), 192), folder / "icon-192.png")
        write_png(render(master_svg(TILE_DARK, GREEN), 512), folder / "icon-512.png")
        write_png(render(square_svg(), 180), folder / "apple-touch-icon.png", rgb=True)
    write_png(render(maskable_svg(), 512), web / "icon-maskable-512.png", rgb=True)

    # 5) 파비콘 (투명 바탕, 파형만)
    fav_frames = {s: render(cut_svg(16 if s == 16 else 32, GREEN, None), s) for s in FAVICON_SIZES}
    for folder in (assets, landing_assets):
        write_ico(dict(fav_frames), folder / "favicon.ico")
        write_png(render(cut_svg(32, GREEN, None), 32), folder / "favicon-32.png")
    write_ico(dict(fav_frames), web / "favicon.ico")
    for s in FAVICON_SIZES:
        write_png(fav_frames[s], web / f"favicon-{s}.png")

    # 6) 트레이(모노크롬 파형만): 흰색 = 어두운 작업표시줄, 먹색 = 밝은 작업표시줄
    for fill, name in ((WHITE, "white"), (INK, "ink")):
        frames = {s: render(tray_svg(s, fill), s) for s in TRAY_SIZES}
        for s, img in frames.items():
            write_png(img, assets / "tray" / f"tray-mono-{name}-{s}.png")
        write_ico(dict(frames), assets / f"broccoli-tray-{name}.ico")

    # 7) 소개 페이지 히어로 그림(어두운 배경 → 라이트 타일). 기존 파일 이름 유지
    for folder in (assets, landing_assets):
        write_png(render(master_svg(TILE_LIGHT, GREEN, "브로콜리 앱 아이콘 (라이트)"), 1024), folder / "broccoli-clay-tile-1024.png")
        write_png(render(master_svg(TILE_LIGHT, GREEN, "브로콜리 앱 아이콘 (라이트)"), 256), folder / "broccoli-clay-tile-256.png")
        write_png(render(master_svg(None, GREEN, "브로콜리 심볼"), 1024), folder / "broccoli-clay-symbol-1024.png")

    # 8) OG 배너: 흰 타일 자리에 라이트 타일 로고
    refresh_og_tile(assets / "og-image.png")
    refresh_og_tile(landing_assets / "og-image.png")

    print("brand assets rebuilt")


if __name__ == "__main__":
    main()
