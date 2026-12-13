#!/usr/bin/env python3
"""Render the YoruSig profile README as SVG "components" that mirror https://yorusig.github.io.

Every component is written twice: ``-light`` (Sakura palette, GitHub light mode) and
``-dark`` (Yoru palette, GitHub dark mode). Headings use Shippori Mincho, embedded as a
per-image subset ``data:`` font so it renders inside GitHub's ``<img>`` sandbox.

Usage:
  python3 scripts/build_profile.py --static                       # UI components -> assets/ui/
  python3 scripts/build_profile.py --dynamic --out dist [--user X] # stats + haiku (GITHUB_TOKEN)

Requires ``fonttools[woff]`` (for subsetting); everything else is the standard library.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import os
import pathlib
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
FONTS = ROOT / "assets" / "fonts"
UI_OUT = ROOT / "assets" / "ui"
W = 1200

PALETTES = {
    "light": {  # 桜 Sakura
        "name": "Sakura", "canvas": "#FFF6F7", "surface": "#FCEAEE", "surface2": "#FFFFFF",
        "hairline": "#EBCBD3", "strong": "#B8909C", "text": "#33232F", "text2": "#5E4654",
        "accent1": "#A8325B", "accent2": "#74428A", "ink": "#FFF6F7", "seal": "#A8325B",
        "seal_ink": "#FFF6F7", "petal": "#D65C87", "glitch": False, "shadow": "#A8325B",
        "letterbox": "#33232F", "letterbox_ink": "#FFF6F7", "letterbox_accent": "#F8DDE4",
    },
    "dark": {  # 夜 Yoru
        "name": "Yoru", "canvas": "#0B0E1A", "surface": "#13182B", "surface2": "#171D33",
        "hairline": "#262F4D", "strong": "#4A5B8C", "text": "#EDF2FF", "text2": "#A9B4D0",
        "accent1": "#F48FB1", "accent2": "#38BDF8", "ink": "#0B0E1A", "seal": "#B83B2A",
        "seal_ink": "#FAF7F2", "petal": "#F48FB1", "glitch": True, "shadow": "#000000",
        "letterbox": "#05070F", "letterbox_ink": "#A9B4D0", "letterbox_accent": "#38BDF8",
    },
}

SANS = ('-apple-system, BlinkMacSystemFont, "Segoe UI", "Hiragino Sans", "Hiragino Kaku Gothic ProN", '
        '"Yu Gothic", "Noto Sans JP", system-ui, sans-serif')
MONO = 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace'
MINCHO_FALLBACK = '"Hiragino Mincho ProN", "Yu Mincho", "Noto Serif JP", Georgia, serif'

BRUSH = ("M2 12.5C24 6.2 70 3.6 118 4.4c30 .5 56 2.4 72 4.6 4 .6 7 1.6 8 2.8-9 .9-30 1.5-52 2.4"
         "-34 1.4-72 2.6-104 4.2-15 .8-32 .4-40-5.9Z")
PETAL = "c -6 -4, -6 -12, -2 -16 l 2 4 l 2 -4 c 4 4, 4 12, -2 16 Z"
MOMIJI = ("M0 6 C-4 2 -11 3 -14 0 C-10 -2 -7 -3 -5 -2 C-9 -6 -12 -12 -11 -16 C-7 -12 -4 -9 -2 -6 "
          "C-3 -12 -2 -18 0 -22 C2 -18 3 -12 2 -6 C4 -9 7 -12 11 -16 C12 -12 9 -6 5 -2 "
          "C7 -3 10 -2 14 0 C11 3 4 2 0 6 Z")
ENSO = ("M 72 -44 C 46 -78, -14 -86, -54 -56 C -92 -26, -96 36, -62 68 C -28 100, 36 96, 68 62 "
        "C 88 40, 96 8, 86 -20 C 78 -6, 72 24, 54 46 C 28 76, -24 80, -50 52 C -76 24, -72 -24, "
        "-40 -48 C -10 -70, 40 -66, 62 -36 C 67 -30, 76 -38, 72 -44 Z")


def sakura_blossom(cx: float, cy: float, r: float, fill: str, core: str, opacity: float = 0.88) -> str:
    """Render a 5-petal notched sakura flower centered at (cx, cy)."""
    petals_svg = []
    for deg in (0, 72, 144, 216, 288):
        petals_svg.append(
            f'<path d="M0 0 C{-r * 0.42:.1f} {-r * 0.34:.1f}, {-r * 0.38:.1f} {-r * 0.9:.1f}, {-r * 0.14:.1f} {-r:.1f} '
            f'L0 {-r * 0.78:.1f} L{r * 0.14:.1f} {-r:.1f} '
            f'C{r * 0.38:.1f} {-r * 0.9:.1f}, {r * 0.42:.1f} {-r * 0.34:.1f}, 0 0 Z" '
            f'transform="rotate({deg})"/>'
        )
    return (
        f'<g transform="translate({cx:.1f} {cy:.1f})" opacity="{opacity:.2f}">'
        f'<g fill="{fill}">{"".join(petals_svg)}</g>'
        f'<circle cx="0" cy="0" r="{r * 0.18:.1f}" fill="{core}"/>'
        f'<circle cx="{-r * 0.22:.1f}" cy="{-r * 0.16:.1f}" r="{r * 0.06:.1f}" fill="{core}" opacity="0.8"/>'
        f'<circle cx="{r * 0.22:.1f}" cy="{-r * 0.14:.1f}" r="{r * 0.06:.1f}" fill="{core}" opacity="0.8"/>'
        f'</g>'
    )


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def x(s: str) -> str:
    return escape(str(s), {'"': "&quot;"})


# --------------------------------------------------------------------------- text metrics
def text_width(s: str, size: float, kind: str = "sans", bold: bool = False) -> float:
    """Rough advance-width estimate, good enough for chips, buttons and centring."""
    total = 0.0
    for ch in s:
        if ord(ch) >= 0x2E80:
            total += 1.0
        elif kind == "mono":
            total += 0.6
        elif ch in "il.,:;|!'·":
            total += 0.28
        elif ch in "fjtrI()[]":
            total += 0.36
        elif ch == " ":
            total += 0.28
        elif ch in "mwMW—":
            total += 0.86
        elif ch.isupper():
            total += 0.68
        elif ch.isdigit():
            total += 0.58
        else:
            total += 0.54
    return total * size * (1.06 if bold and kind != "mono" else 1.0)


# --------------------------------------------------------------------------- fonts
class Mincho:
    """Collects the Mincho characters used by one SVG and emits subset @font-face rules."""

    def __init__(self) -> None:
        self.chars: dict[int, set[str]] = {400: set(), 700: set()}

    def use(self, s: str, weight: int = 700) -> str:
        self.chars[weight].update(s)
        return s

    def css(self) -> str:
        from fontTools import subset
        from fontTools.ttLib import TTFont

        rules = []
        for weight, chars in self.chars.items():
            if not chars:
                continue
            font = TTFont(FONTS / f"shippori-mincho-{weight}.woff2")
            options = subset.Options()
            options.flavor = "woff2"
            options.layout_features = ["kern", "liga", "palt", "vert", "vrt2", "vkrn"]
            options.name_IDs = []
            options.notdef_outline = True
            sub = subset.Subsetter(options)
            sub.populate(text="".join(sorted(chars)))
            sub.subset(font)
            font.flavor = "woff2"
            buf = io.BytesIO()
            font.save(buf)
            data = base64.b64encode(buf.getvalue()).decode("ascii")
            rules.append(
                f'@font-face{{font-family:"Shippori Mincho";font-weight:{weight};'
                f'src:url(data:font/woff2;base64,{data}) format("woff2");}}'
            )
        return "\n".join(rules)


# --------------------------------------------------------------------------- svg document
class Svg:
    def __init__(self, width: int, height: int, title: str, desc: str, p: dict) -> None:
        self.w, self.h, self.title, self.desc, self.p = width, height, title, desc, p
        self.font = Mincho()
        self.defs: list[str] = []
        self.body: list[str] = []
        self.css_static: list[str] = []
        self.css_motion: list[str] = []
        self.motion_classes: set[str] = set()

    def add(self, s: str) -> None:
        self.body.append(s)

    def m(self, s: str, weight: int = 700) -> str:
        """Mark text as Mincho (collect glyphs) and return it escaped."""
        return x(self.font.use(s, weight))

    def render(self) -> str:
        p = self.p
        base_css = f"""
    .sans {{ font-family: {SANS}; }}
    .mono {{ font-family: {MONO}; }}
    .min {{ font-family: "Shippori Mincho", {MINCHO_FALLBACK}; }}
    .vert {{ writing-mode: vertical-rl; text-orientation: upright; }}
"""
        motion = ""
        if self.css_motion:
            motion = (
                "    @media (prefers-reduced-motion: no-preference) {\n"
                + "\n".join(self.css_motion)
                + "\n    }\n"
                + "    @media (prefers-reduced-motion: reduce) {\n      "
                + ", ".join(sorted(self.motion_classes))
                + " { animation: none !important; }\n    }\n"
            )
        fonts = self.font.css()
        defs = f"<defs>{''.join(self.defs)}</defs>" if self.defs else ""
        uid = abs(hash((self.title, p["name"]))) % 10**6
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" '
            f'height="{self.h}" role="img" aria-labelledby="t{uid} d{uid}">\n'
            f'  <title id="t{uid}">{x(self.title)}</title>\n'
            f'  <desc id="d{uid}">{x(self.desc)}</desc>\n'
            f"  <style>\n{fonts}\n{base_css}{''.join(self.css_static)}{motion}  </style>\n"
            f"  {defs}\n" + "\n".join(self.body) + "\n</svg>\n"
        )


_WATERMARK_FONT = None


def kanji_watermark_path(ch: str) -> tuple[str, int] | None:
    """Extract a vector outline of a single kanji from Shippori Mincho 700 (decorative silhouette)."""
    global _WATERMARK_FONT
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.ttLib import TTFont

    if _WATERMARK_FONT is None:
        _WATERMARK_FONT = TTFont(FONTS / "shippori-mincho-700.woff2")
    cmap = _WATERMARK_FONT.getBestCmap()
    gname = cmap.get(ord(ch))
    if not gname:
        return None
    gs = _WATERMARK_FONT.getGlyphSet()
    pen = SVGPathPen(gs)
    gs[gname].draw(pen)
    return pen.getCommands(), _WATERMARK_FONT["head"].unitsPerEm


def add_watermark(svg: Svg, ch: str, x0: float, y0: float, size: float = 230.0) -> None:
    """Place a giant ghost Mincho kanji vector silhouette behind the section (clipped to sheet)."""
    res = kanji_watermark_path(ch)
    if not res:
        return
    d, upem = res
    sc = size / upem
    p = svg.p
    op = "0.055" if p is PALETTES["dark"] else "0.05"
    svg.add(
        f'  <g clip-path="url(#sheetclip)" aria-hidden="true">'
        f'<path d="{d}" fill="{p["accent1"]}" fill-opacity="{op}" '
        f'transform="translate({x0:.1f} {y0:.1f}) scale({sc:.5f} {-sc:.5f})"/></g>'
    )


# --------------------------------------------------------------------------- shared pieces
def sheet(svg: Svg, grain: bool = True) -> None:
    """The cinema-framed washi 'page' every section sits on."""
    p = svg.p
    is_dark = p is PALETTES["dark"]
    svg.defs.append(f'<clipPath id="sheetclip"><rect x="0" y="0" width="{svg.w}" height="{svg.h}" rx="18"/></clipPath>')
    svg.defs.append(
        f'<radialGradient id="sheetglow" cx="50%" cy="50%" r="50%">'
        f'<stop offset="0%" stop-color="{p["accent2"]}" stop-opacity="{"0.14" if is_dark else "0.08"}"/>'
        f'<stop offset="55%" stop-color="{p["accent1"]}" stop-opacity="{"0.06" if is_dark else "0.035"}"/>'
        f'<stop offset="100%" stop-color="{p["canvas"]}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="sheetglow2" cx="50%" cy="50%" r="50%">'
        f'<stop offset="0%" stop-color="{p["accent1"]}" stop-opacity="{"0.11" if is_dark else "0.06"}"/>'
        f'<stop offset="100%" stop-color="{p["canvas"]}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="toprim" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{p["accent2"]}" stop-opacity="0"/>'
        f'<stop offset="35%" stop-color="{p["accent2"]}" stop-opacity="{"0.55" if is_dark else "0.38"}"/>'
        f'<stop offset="65%" stop-color="{p["accent1"]}" stop-opacity="{"0.55" if is_dark else "0.38"}"/>'
        f'<stop offset="100%" stop-color="{p["accent1"]}" stop-opacity="0"/></linearGradient>'
    )
    svg.add(f'  <rect x="0" y="0" width="{svg.w}" height="{svg.h}" rx="18" fill="{p["canvas"]}" '
            f'stroke="{p["hairline"]}" stroke-width="1.5"/>')
    # Ambient cinema moonlight + sakura blooms & bokeh (drawn as <circle>/<path> so WCAG rect detection stays exact)
    bokeh = (
        f'<circle cx="{svg.w * 0.14:.0f}" cy="{svg.h * 0.28:.0f}" r="26" fill="{p["accent1"]}" fill-opacity="{"0.055" if is_dark else "0.04"}"/>'
        f'<circle cx="{svg.w * 0.72:.0f}" cy="{svg.h * 0.78:.0f}" r="34" fill="{p["accent2"]}" fill-opacity="{"0.05" if is_dark else "0.035"}"/>'
        f'<circle cx="{svg.w * 0.91:.0f}" cy="{svg.h * 0.56:.0f}" r="18" fill="{p["accent1"]}" fill-opacity="{"0.06" if is_dark else "0.045"}"/>'
    )
    svg.add(f'  <g clip-path="url(#sheetclip)" aria-hidden="true">'
            f'<circle cx="{svg.w * 0.86:.0f}" cy="{min(svg.h * 0.25, 160):.0f}" r="{max(svg.w * 0.48, 420):.0f}" fill="url(#sheetglow)"/>'
            f'<circle cx="{svg.w * 0.12:.0f}" cy="{svg.h * 0.88:.0f}" r="{max(svg.w * 0.36, 300):.0f}" fill="url(#sheetglow2)"/>'
            f'{bokeh}'
            f'<path d="M24 1 H{svg.w - 24}" stroke="url(#toprim)" stroke-width="2" fill="none"/>'
            f'<path d="M18 32 V18 H32 M{svg.w - 32} 18 H{svg.w - 18} V32 '
            f'M18 {svg.h - 32} V{svg.h - 18} H32 M{svg.w - 32} {svg.h - 18} H{svg.w - 18} V{svg.h - 32}" '
            f'fill="none" stroke="{p["accent2"]}" stroke-opacity="0.38" stroke-width="1.4"/></g>')
    if grain:
        svg.defs.append(
            '<filter id="grain" x="0" y="0" width="100%" height="100%">'
            '<feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" stitchTiles="stitch"/>'
            '<feColorMatrix values="0 0 0 0 0.5 0 0 0 0 0.45 0 0 0 0 0.4 0 0 0 0.9 0"/></filter>'
        )
        op = "0.05" if p is PALETTES["light"] else "0.035"
        svg.add(f'  <g fill="none" opacity="{op}"><rect x="2" y="2" width="{svg.w - 4}" height="{svg.h - 4}" '
                f'rx="16" fill="none" filter="url(#grain)"/></g>')


def card(svg: Svg, cx: float, cy: float, w: float, h: float, fill: str | None = None, rx: int = 12) -> None:
    p = svg.p
    is_dark = p is PALETTES["dark"]
    svg.add(f'  <rect x="{cx}" y="{cy + 5}" width="{w}" height="{h}" rx="{rx}" fill="{p["shadow"]}" '
            f'fill-opacity="{"0.22" if is_dark else "0.06"}"/>')
    svg.add(f'  <rect x="{cx}" y="{cy}" width="{w}" height="{h}" rx="{rx}" fill="{fill or p["surface"]}" '
            f'stroke="{p["hairline"]}" stroke-width="1.25"/>')
    svg.add(f'  <path d="M{cx + rx} {cy + 0.8} H{cx + w - rx}" stroke="{p["strong"]}" '
            f'stroke-opacity="{"0.35" if is_dark else "0.22"}" stroke-width="1" fill="none"/>')


def chip(svg: Svg, cx: float, cy: float, label: str, size: int = 14) -> float:
    p = svg.p
    w = text_width(label, size, "mono") + 22
    svg.add(f'  <rect x="{cx:.1f}" y="{cy}" width="{w:.1f}" height="28" rx="5" fill="{p["canvas"]}" '
            f'stroke="{p["hairline"]}" stroke-width="1"/>')
    svg.add(f'  <text x="{cx + 11:.1f}" y="{cy + 19}" class="mono" font-size="{size}" '
            f'fill="{p["text"]}">{x(label)}</text>')
    return w


def brush(svg: Svg, bx: float, by: float, width: float, color: str) -> None:
    sx = width / 200
    svg.add(f'  <path class="brush" transform="translate({bx:.1f} {by:.1f}) scale({sx:.3f} 0.7)" '
            f'fill="{color}" fill-opacity="0.85" d="{BRUSH}"/>')
    svg.motion_classes.add(".brush")
    svg.css_motion.append(
        "      .brush { animation: brush-draw 1s cubic-bezier(0.6, 0, 0.2, 1) 0.2s both; }\n"
        "      @keyframes brush-draw { from { clip-path: inset(0 100% 0 0); } to { clip-path: inset(0 0 0 0); } }"
    )


def seal_box(svg: Svg, sx: float, sy: float, size: float, kanji: str, sub: str | None = None) -> None:
    p = svg.p
    svg.add(f'  <rect x="{sx}" y="{sy}" width="{size}" height="{size}" rx="{size * 0.12:.1f}" fill="{p["seal"]}"/>')
    svg.add(f'  <rect x="{sx + 3}" y="{sy + 3}" width="{size - 6}" height="{size - 6}" rx="{size * 0.08:.1f}" '
            f'fill="none" stroke="{p["seal_ink"]}" stroke-opacity="0.6" stroke-width="1.2"/>')
    ky = sy + size * (0.6 if sub else 0.68)
    svg.add(f'  <text x="{sx + size / 2}" y="{ky:.1f}" text-anchor="middle" class="min" font-weight="700" '
            f'font-size="{size * (0.46 if sub else 0.5):.1f}" fill="{p["seal_ink"]}">{svg.m(kanji)}</text>')
    if sub:
        svg.add(f'  <text x="{sx + size / 2}" y="{sy + size * 0.86:.1f}" text-anchor="middle" class="sans" '
                f'font-size="{size * 0.15:.1f}" font-weight="800" letter-spacing="1" '
                f'fill="{p["seal_ink"]}">{x(sub)}</text>')


def section_header(svg: Svg, sec: dict) -> None:
    """Cinema Act chapter header: ghost kanji watermark · stamp · act kicker · Mincho title · brush · vertical text."""
    p = svg.p
    add_watermark(svg, sec["kanji"], W - 260, min(svg.h - 32, 232), 220.0)
    svg.add(f'  <rect x="48" y="36" width="58" height="58" rx="7" fill="{p["canvas"]}" '
            f'stroke="{p["accent1"]}" stroke-width="1.6"/>')
    svg.add(f'  <text x="77" y="76" text-anchor="middle" class="min" font-weight="700" font-size="28" '
            f'fill="{p["accent1"]}">{svg.m(sec["kanji"])}</text>')
    svg.add(f'  <text x="128" y="54" class="mono" font-size="13" letter-spacing="1.6" '
            f'fill="{p["text2"]}">{x(sec["kicker"].upper())}</text>')
    svg.add(f'  <text x="126" y="94" class="min" font-weight="700" font-size="36" letter-spacing="0.6" '
            f'fill="{p["text"]}">{svg.m(sec["title"])}</text>')
    brush(svg, 124, 101, min(250, text_width(sec["title"], 36, bold=True) * 0.62), p["accent1"])
    svg.add(f'  <text x="1146" y="34" class="min vert" font-weight="400" font-size="15" letter-spacing="5" '
            f'fill="{p["text2"]}">{svg.m(sec["vertical"], 400)}</text>')
    svg.add(f'  <rect x="48" y="128" width="1076" height="1" fill="{p["hairline"]}"/>')


def petals(svg: Svg, points: list[tuple[float, float]], clip_id: str | None = None) -> None:
    p = svg.p
    clip = f' clip-path="url(#{clip_id})"' if clip_id else ""
    parts = [f'  <g fill="{p["petal"]}" fill-opacity="0.75"{clip}>']
    for i, (px, py) in enumerate(points):
        parts.append(f'    <path class="petal p{i % 3}" d="M {px} {py} {PETAL}"/>')
    parts.append("  </g>")
    svg.add("\n".join(parts))
    svg.motion_classes.update({".petal"})
    svg.css_motion.append(
        "      .p0 { animation: fall-a 11s linear infinite; }\n"
        "      .p1 { animation: fall-b 14s linear -5s infinite; }\n"
        "      .p2 { animation: fall-c 12s linear -8s infinite; }\n"
        "      @keyframes fall-a { 0% { transform: translate(0, -20px) rotate(0deg); opacity: 0; } 15% { opacity: .9; }"
        " 85% { opacity: .8; } 100% { transform: translate(-50px, 220px) rotate(130deg); opacity: 0; } }\n"
        "      @keyframes fall-b { 0% { transform: translate(0, -16px) rotate(20deg); opacity: 0; } 18% { opacity: .85; }"
        " 82% { opacity: .75; } 100% { transform: translate(-64px, 240px) rotate(175deg); opacity: 0; } }\n"
        "      @keyframes fall-c { 0% { transform: translate(0, -12px) rotate(-15deg); opacity: 0; } 20% { opacity: .8; }"
        " 85% { opacity: .7; } 100% { transform: translate(-36px, 200px) rotate(110deg); opacity: 0; } }"
    )


def seigaiha_defs(svg: Svg, color: str) -> None:
    svg.defs.append(
        f'<pattern id="sg" width="64" height="32" patternUnits="userSpaceOnUse">'
        f'<g fill="none" stroke="{color}" stroke-width="1.4">'
        '<path d="M0 32a32 32 0 0 1 64 0M8 32a24 24 0 0 1 48 0M16 32a16 16 0 0 1 32 0M24 32a8 8 0 0 1 16 0"/>'
        '<path d="M-32 16a32 32 0 0 1 64 0M-24 16a24 24 0 0 1 48 0M-16 16a16 16 0 0 1 32 0M-8 16a8 8 0 0 1 16 0" opacity="0.6"/>'
        '<path d="M32 16a32 32 0 0 1 64 0M40 16a24 24 0 0 1 48 0M48 16a16 16 0 0 1 32 0M56 16a8 8 0 0 1 16 0" opacity="0.6"/>'
        '</g></pattern>'
        '<linearGradient id="sgfade" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0.35" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff" stop-opacity="1"/>'
        '</linearGradient><mask id="sgmask"><rect width="100%" height="100%" fill="url(#sgfade)"/></mask>'
    )


# --------------------------------------------------------------------------- components
def hero(p: dict, prof: dict) -> Svg:
    h = prof["hero"]
    svg = Svg(W, 650, f"{prof['handle']} — {h['phrases'][0]}",
              f"Japanese cinema hero poster for {prof['handle']} in the {p['name']} theme: {h['badge']}, "
              f"{h['availability']}. Headline cycles through: {', '.join(h['phrases'])}. "
              f"{' '.join(h['pitch'])} Moonlit Mount Fuji, vermilion torii gate, ukiyo-e waves, anamorphic lens flare, bokeh, and petals.", p)
    sheet(svg)
    seigaiha_defs(svg, p["accent2"])
    svg.defs.append(
        f'<radialGradient id="moonbloom" cx="50%" cy="38%" r="48%">'
        f'<stop offset="0%" stop-color="{p["accent2"]}" stop-opacity="0.34"/>'
        f'<stop offset="52%" stop-color="{p["accent1"]}" stop-opacity="0.14"/>'
        f'<stop offset="100%" stop-color="{p["surface"]}" stop-opacity="0"/></radialGradient>'
        f'<linearGradient id="flare" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{p["accent2"]}" stop-opacity="0"/>'
        f'<stop offset="50%" stop-color="{p["accent2"]}" stop-opacity="0.9"/>'
        f'<stop offset="100%" stop-color="{p["accent2"]}" stop-opacity="0"/></linearGradient>'
        f'<linearGradient id="sweepgrad" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{p["accent2"]}" stop-opacity="0"/>'
        f'<stop offset="50%" stop-color="{p["accent2"]}" stop-opacity="0.10"/>'
        f'<stop offset="100%" stop-color="{p["accent2"]}" stop-opacity="0"/></linearGradient>'
        f'<linearGradient id="lakegrad" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{p["accent2"]}" stop-opacity="0.18"/>'
        f'<stop offset="55%" stop-color="{p["accent1"]}" stop-opacity="0.08"/>'
        f'<stop offset="100%" stop-color="{p["canvas"]}" stop-opacity="0"/></linearGradient>'
        f'<clipPath id="lakemirror"><rect x="10" y="246" width="340" height="122"/></clipPath>'
    )
    svg.add(f'  <g clip-path="url(#sheetclip)">'
            f'<path d="M0 98 H{W} V620 H0 Z" fill="url(#sg)" opacity="0.08" mask="url(#sgmask)"/></g>')
    add_watermark(svg, "夜", 520, 480, 320.0)

    # Top 2.39:1 cinema letterbox bar
    svg.add(f'  <g clip-path="url(#sheetclip)">'
            f'<rect x="0" y="0" width="{W}" height="30" fill="{p["letterbox"]}"/></g>')
    svg.add(f'  <text x="40" y="19" class="mono" font-size="11" letter-spacing="1.8" '
            f'fill="{p["letterbox_ink"]}">{x(h["credits_left"])}</text>')
    svg.add(f'  <text x="{W - 40}" y="19" text-anchor="end" class="mono" font-size="11" letter-spacing="1.4" '
            f'fill="{p["letterbox_accent"]}">{x(h["credits_right"])}</text>')

    # Header bar (brand · nav · theme pill)
    svg.add(f'  <rect x="40" y="45" width="38" height="38" rx="5" fill="{p["seal"]}"/>')
    svg.add(f'  <text x="59" y="72" text-anchor="middle" class="min" font-weight="700" font-size="21" '
            f'fill="{p["seal_ink"]}">{svg.m("夜")}</text>')
    svg.add(f'  <text x="90" y="65" class="sans" font-size="20" font-weight="700" fill="{p["text"]}">{x(prof["handle"])}</text>')
    svg.add(f'  <text x="90" y="83" class="sans" font-size="12" letter-spacing="2" fill="{p["text2"]}">ヨルシグ</text>')
    nav = ["Overview", "Projects", "Lab", "Stack", "Opportunities", "Connect"]
    nx = 384
    for i, item in enumerate(nav):
        color = p["accent1"] if i == 2 else p["text"]
        svg.add(f'  <text x="{nx:.0f}" y="71" class="sans" font-size="14.5" font-weight="500" fill="{color}">{item}</text>')
        if i == 2:
            svg.add(f'  <rect x="{nx:.0f}" y="81" width="{text_width(item, 14.5):.0f}" height="2" fill="{p["accent1"]}"/>')
        nx += text_width(item, 14.5) + 28
    pill_w = text_width(p["name"], 14, bold=True) + 46
    px0 = W - 40 - pill_w
    svg.add(f'  <rect x="{px0:.0f}" y="44" width="{pill_w:.0f}" height="40" rx="5" fill="{p["surface"]}" '
            f'stroke="{p["strong"]}" stroke-width="1"/>')
    svg.add(f'  <circle cx="{px0 + 20:.0f}" cy="64" r="6" fill="{p["accent1"]}" stroke="{p["surface"]}" stroke-width="2"/>')
    svg.add(f'  <text x="{px0 + 34:.0f}" y="69" class="sans" font-size="14" font-weight="700" fill="{p["text"]}">{p["name"]}</text>')
    svg.add(f'  <rect x="0" y="98" width="{W}" height="1" fill="{p["hairline"]}"/>')

    # Eyebrow
    bw = text_width(h["badge"], 13, bold=True) + len(h["badge"]) + 24
    svg.add(f'  <rect x="64" y="132" width="{bw:.0f}" height="28" rx="4" fill="{p["seal"]}"/>')
    svg.add(f'  <text x="75" y="151" class="sans" font-size="13" font-weight="700" letter-spacing="1" '
            f'fill="{p["seal_ink"]}">{x(h["badge"])}</text>')
    tx = 64 + bw + 10
    tw = text_width(h["tag"], 12, "mono") + len(h["tag"]) + 22
    svg.add(f'  <rect x="{tx:.0f}" y="132" width="{tw:.0f}" height="28" rx="4" fill="{p["canvas"]}" '
            f'stroke="{p["hairline"]}" stroke-width="1"/>')
    svg.add(f'  <text x="{tx + 10:.0f}" y="150" class="mono" font-size="12" letter-spacing="1" '
            f'fill="{p["accent2"]}">{x(h["tag"])}</text>')
    svg.add(f'  <text x="{tx + tw + 12:.0f}" y="151" class="sans" font-size="14" font-weight="600" '
            f'fill="{p["text2"]}">{x(h["availability"])}</text>')

    # Handle (+ subtle glitch in Yoru)
    svg.add(f'  <text x="62" y="250" class="min" font-weight="700" font-size="92" fill="{p["text"]}">{svg.m(prof["handle"])}</text>')
    if p["glitch"]:
        for cls, col in (("glitch-a", "#FF2E97"), ("glitch-b", "#00E5FF")):
            svg.add(f'  <text x="62" y="250" class="min {cls}" font-weight="700" font-size="92" fill="{col}" '
                    f'aria-hidden="true">{svg.m(prof["handle"])}</text>')
        svg.css_static.append("    .glitch-a, .glitch-b { opacity: 0; }\n")
        svg.motion_classes.update({".glitch-a", ".glitch-b"})
        svg.css_motion.append(
            "      .glitch-a { animation: glitch-a 7s steps(1) 2.5s infinite; }\n"
            "      .glitch-b { animation: glitch-b 7s steps(1) 2.65s infinite; }\n"
            "      @keyframes glitch-a { 0%, 86%, 100% { opacity: 0; transform: none; clip-path: inset(0 0 0 0); }"
            " 87% { opacity: .9; transform: translate(-3px, 1px); clip-path: inset(12% 0 58% 0); }"
            " 89% { opacity: .9; transform: translate(3px, -1px); clip-path: inset(62% 0 8% 0); }"
            " 91% { opacity: .8; transform: translate(-2px, 0); clip-path: inset(34% 0 40% 0); } 93% { opacity: 0; } }\n"
            "      @keyframes glitch-b { 0%, 87%, 100% { opacity: 0; transform: none; clip-path: inset(0 0 0 0); }"
            " 88% { opacity: .85; transform: translate(3px, -1px); clip-path: inset(48% 0 22% 0); }"
            " 90% { opacity: .85; transform: translate(-3px, 1px); clip-path: inset(5% 0 70% 0); }"
            " 92% { opacity: .75; transform: translate(2px, 0); clip-path: inset(70% 0 4% 0); } 94% { opacity: 0; } }"
        )

    # Typing role line: three phrases in a 12 s loop (first phrase stays static under reduced motion)
    for i, phrase in enumerate(h["phrases"]):
        svg.add(f'  <text x="64" y="304" class="sans type t{i}" font-size="29" font-weight="600" '
                f'fill="{p["accent1"]}">{x(phrase)}<tspan class="caret">▍</tspan></text>')
    svg.css_static.append("    .t1, .t2, .caret { opacity: 0; }\n")
    svg.motion_classes.update({".type", ".caret"})
    n = max(len(s) for s in h["phrases"])
    svg.css_motion.append(
        f"      .type {{ animation: 12s steps({n}, end) infinite both; }}\n"
        "      .t0 { animation-name: type-0; } .t1 { animation-name: type-1; } .t2 { animation-name: type-2; }\n"
        "      .caret { animation: caret 1s steps(1) infinite; }\n"
        "      @keyframes caret { 0%, 49% { opacity: 1; } 50%, 100% { opacity: 0; } }\n"
        "      @keyframes type-0 { 0% { opacity: 1; clip-path: inset(0 100% 0 0); } 10%, 28% { opacity: 1; clip-path: inset(0 0 0 0); }"
        " 32.9% { opacity: 1; clip-path: inset(0 100% 0 0); } 33%, 100% { opacity: 0; clip-path: inset(0 100% 0 0); } }\n"
        "      @keyframes type-1 { 0%, 33.2% { opacity: 0; clip-path: inset(0 100% 0 0); } 33.3% { opacity: 1; clip-path: inset(0 100% 0 0); }"
        " 43%, 61% { opacity: 1; clip-path: inset(0 0 0 0); } 66.2% { opacity: 1; clip-path: inset(0 100% 0 0); }"
        " 66.3%, 100% { opacity: 0; clip-path: inset(0 100% 0 0); } }\n"
        "      @keyframes type-2 { 0%, 66.5% { opacity: 0; clip-path: inset(0 100% 0 0); } 66.6% { opacity: 1; clip-path: inset(0 100% 0 0); }"
        " 76%, 94% { opacity: 1; clip-path: inset(0 0 0 0); } 99.9% { opacity: 1; clip-path: inset(0 100% 0 0); }"
        " 100% { opacity: 0; clip-path: inset(0 100% 0 0); } }"
    )

    for i, line in enumerate(h["pitch"]):
        svg.add(f'  <text x="64" y="{354 + i * 30}" class="sans" font-size="19" fill="{p["text2"]}">{x(line)}</text>')

    # Identity / Focus box
    card(svg, 64, 422, 650, 94, fill=p["surface"], rx=10)
    for col, (label, value) in enumerate((("IDENTITY", h["identity"]), ("FOCUS", h["focus"]))):
        cx = 92 + col * 282
        svg.add(f'  <text x="{cx}" y="456" class="mono" font-size="12" letter-spacing="1.4" fill="{p["text2"]}">{label}</text>')
        svg.add(f'  <text x="{cx}" y="488" class="sans" font-size="18.5" font-weight="700" fill="{p["text"]}">{x(value)}</text>')
    svg.add(f'  <text x="64" y="564" class="mono" font-size="14" fill="{p["text2"]}">'
            f'{x(prof["site"].replace("https://", ""))}  ·  {x(prof["github"].replace("https://", ""))}</text>')

    # Painted Japanese Shinkai + Sumi-e Poster Frame
    # (Overhanging Sakura branch + Moonlit Fuji & mist + Vermilion Torii + True Mirrored Lake Reflection + Momiji leaf)
    fx, fy, fw, fh = 756, 124, 384, 468
    is_dark = p is PALETTES["dark"]
    branch_ink = "#3D2B38" if is_dark else "#4E3440"
    blossom_core = "#FFD1DC" if is_dark else "#FFF6F7"

    # Subtle outer overhanging sakura twig sweeping from right edge below header pill
    svg.add(
        f'  <g clip-path="url(#sheetclip)" aria-hidden="true" opacity="{"0.68" if is_dark else "0.78"}">'
        f'<path d="M1212 96 C1180 112, 1148 128, 1106 140 C1136 134, 1172 118, 1212 108 Z" fill="{branch_ink}" opacity="0.72"/>'
        f'<path d="M1168 120 C1148 140, 1130 152, 1104 162" fill="none" stroke="{branch_ink}" stroke-width="2.2" stroke-linecap="round" opacity="0.62"/>'
        f'{sakura_blossom(1176, 112, 11.5, p["petal"], blossom_core, 0.85)}'
        f'{sakura_blossom(1148, 134, 9.5, p["petal"], blossom_core, 0.78)}'
        f'{sakura_blossom(1174, 154, 8, p["accent1"], blossom_core, 0.72)}'
        f'</g>'
    )

    card(svg, fx, fy, fw, fh, fill=p["surface"], rx=16)
    svg.defs.append(f'<clipPath id="frame"><rect x="{fx}" y="{fy}" width="{fw}" height="{fh}" rx="16"/></clipPath>')
    svg.add(f'  <g clip-path="url(#frame)" aria-hidden="true">'
            f'<circle cx="{fx + fw / 2:.0f}" cy="{fy + 148}" r="168" fill="url(#moonbloom)"/></g>')
    svg.add(f'  <text x="{fx + fw - 26}" y="{fy + 28}" class="min vert" font-weight="400" font-size="13.5" letter-spacing="4" '
            f'fill="{p["text2"]}">{svg.m(h["marginalia"], 400)}</text>')
    s, ex, ey = 0.92, fx + fw / 2 - 165, fy + 18
    svg.add(
        f'  <g clip-path="url(#frame)" aria-hidden="true">'
        f'<g transform="translate({ex:.0f} {ey}) scale({s})">'
        # Celestial orbital circles + crescent moon + anamorphic flare
        f'<circle cx="180" cy="146" r="134" fill="none" stroke="{p["accent2"]}" stroke-opacity="0.28" stroke-width="1.1" stroke-dasharray="6 8"/>'
        f'<circle cx="180" cy="146" r="106" fill="none" stroke="{p["accent1"]}" stroke-opacity="0.30" stroke-width="1"/>'
        f'<path d="M206 66a68 68 0 1 0 52 110 56 56 0 0 1-52-110Z" fill="{p["text"]}" fill-opacity="0.16" stroke="{p["accent2"]}" stroke-width="2"/>'
        f'<path class="flare-beam" d="M12 134 H348 V138 H12 Z" fill="url(#flare)"/>'
        # Distant sumi-e ink-wash mountain ridge + Mount Fuji silhouette + mist ribbon
        f'<path d="M8 246 Q 62 198, 118 214 T 242 204 T 352 246 Z" fill="{p["text2"]}" fill-opacity="{"0.14" if is_dark else "0.10"}"/>'
        f'<path d="M22 246 L112 184 L154 196 L180 174 L206 196 L248 184 L338 246 Z" fill="{p["accent2"]}" fill-opacity="0.18" stroke="{p["accent2"]}" stroke-opacity="0.45" stroke-width="1.2"/>'
        f'<path d="M168 186 L180 174 L192 186 Q180 183 168 186 Z" fill="{p["text"]}" fill-opacity="0.38"/>'
        f'<path d="M14 238 Q 96 226, 180 236 T 346 234 L346 246 L14 246 Z" fill="{p["accent1"]}" fill-opacity="0.10"/>'
        # Vermilion Torii gate on the shoreline
        f'<g fill="{p["seal"]}" fill-opacity="0.94">'
        f'<path d="M126 198 Q180 190 234 198 L230 205 Q180 199 130 205 Z"/>'
        f'<path d="M139 213 H221 V218 H139 Z M150 203 H156.5 V246 H150 Z M203.5 203 H210 V246 H203.5 Z M177 202 H183 V214 H177 Z"/></g>'
        # Water shoreline & True Mirrored Lake Reflection (inverted Torii, Fuji & Moon + shimmering ripples)
        f'<line x1="16" y1="246" x2="344" y2="246" stroke="{p["accent2"]}" stroke-opacity="0.58" stroke-width="1.4"/>'
        f'<g clip-path="url(#lakemirror)">'
        f'<path d="M10 246 H350 V368 H10 Z" fill="url(#lakegrad)"/>'
        f'<g transform="translate(0 423) scale(1 -0.72)" opacity="{"0.54" if is_dark else "0.44"}">'
        f'<path d="M206 66a68 68 0 1 0 52 110 56 56 0 0 1-52-110Z" fill="{p["accent2"]}" fill-opacity="0.24"/>'
        f'<path d="M22 246 L112 184 L154 196 L180 174 L206 196 L248 184 L338 246 Z" fill="{p["accent2"]}" fill-opacity="0.24"/>'
        f'<g fill="{p["seal"]}" fill-opacity="0.72">'
        f'<path d="M126 198 Q180 190 234 198 L230 205 Q180 199 130 205 Z"/>'
        f'<path d="M139 213 H221 V218 H139 Z M150 203 H156.5 V246 H150 Z M203.5 203 H210 V246 H203.5 Z M177 202 H183 V214 H177 Z"/></g>'
        f'</g>'
        # Animated horizontal shimmer ripples slicing across the water mirror
        f'<g fill="none" stroke-linecap="round">'
        f'<line class="water-ripple wr1" x1="88" y1="258" x2="272" y2="258" stroke="{p["accent2"]}" stroke-opacity="0.56" stroke-width="1.7"/>'
        f'<line class="water-ripple wr2" x1="112" y1="270" x2="248" y2="270" stroke="{p["accent1"]}" stroke-opacity="0.54" stroke-width="1.6"/>'
        f'<line class="water-ripple wr1" x1="126" y1="283" x2="234" y2="283" stroke="{p["seal"]}" stroke-opacity="0.48" stroke-width="1.8"/>'
        f'<line class="water-ripple wr3" x1="142" y1="296" x2="218" y2="296" stroke="{p["accent2"]}" stroke-opacity="0.46" stroke-width="1.5"/>'
        f'<line class="water-ripple wr2" x1="154" y1="309" x2="206" y2="309" stroke="{p["accent1"]}" stroke-opacity="0.42" stroke-width="1.4"/>'
        f'<line class="water-ripple wr1" x1="164" y1="322" x2="196" y2="322" stroke="{p["accent2"]}" stroke-opacity="0.34" stroke-width="1.2"/>'
        f'<ellipse cx="104" cy="294" rx="28" ry="6" stroke="{p["accent2"]}" stroke-opacity="0.30" stroke-width="1"/>'
        f'<ellipse cx="104" cy="294" rx="14" ry="3" stroke="{p["accent1"]}" stroke-opacity="0.32" stroke-width="0.9"/>'
        f'</g></g>'
        # Overhanging painted Sakura branch entering upper-left of the poster frame
        f'<g class="bough-sway">'
        f'<path d="M-24 18 C34 36, 86 58, 152 68 C118 68, 66 52, -24 30 Z" fill="{branch_ink}" opacity="0.88"/>'
        f'<path d="M44 46 C72 68, 96 86, 126 102" fill="none" stroke="{branch_ink}" stroke-width="2.6" stroke-linecap="round" opacity="0.82"/>'
        f'<path d="M88 60 C114 48, 134 44, 158 38" fill="none" stroke="{branch_ink}" stroke-width="2" stroke-linecap="round" opacity="0.76"/>'
        f'{sakura_blossom(54, 48, 13.5, p["petal"], blossom_core, 0.92)}'
        f'{sakura_blossom(96, 62, 11.5, p["petal"], blossom_core, 0.90)}'
        f'{sakura_blossom(138, 66, 9.5, p["accent1"], blossom_core, 0.86)}'
        f'{sakura_blossom(122, 98, 9.0, p["petal"], blossom_core, 0.84)}'
        f'{sakura_blossom(154, 40, 8.2, p["petal"], blossom_core, 0.82)}'
        f'</g>'
        # Drifting crimson momiji maple leaf & subtle moonlit bokeh + stars
        f'<g transform="translate(274 206) rotate(28) scale(0.76)" fill="{p["seal"]}" fill-opacity="0.84">'
        f'<path d="{MOMIJI}"/></g>'
        f'<g class="bokeh" fill="{p["accent1"]}" fill-opacity="0.16" stroke="{p["accent2"]}" stroke-opacity="0.22" stroke-width="0.8">'
        f'<circle cx="84" cy="126" r="10"/><circle cx="278" cy="124" r="13"/><circle cx="258" cy="222" r="9"/></g>'
        f'<circle cx="248" cy="84" r="2.6" fill="{p["accent2"]}"/><circle cx="104" cy="142" r="2" fill="{p["accent1"]}"/>'
        f'<circle cx="282" cy="184" r="2.2" fill="{p["accent2"]}"/><circle cx="164" cy="72" r="1.8" fill="{p["accent2"]}"/>'
        f'</g></g>'
    )
    petals(svg, [(fx + 96, fy + 64), (fx + 252, fy + 44), (fx + 174, fy + 114), (fx + 302, fy + 148), (fx + 66, fy + 196)], "frame")
    seal_box(svg, fx + fw - 92, fy + fh - 150, 64, "夜", "YORU")
    svg.add(f'  <rect x="{fx + 24}" y="{fy + fh - 66}" width="{fw - 48}" height="1" fill="{p["hairline"]}"/>')
    cap_jp, cap = h["caption_jp"], h["caption"]
    total = text_width(cap_jp, 14, bold=True) + 10 + text_width(cap, 14)
    cx0 = fx + (fw - total) / 2
    svg.add(f'  <text x="{cx0:.0f}" y="{fy + fh - 32}" class="min" font-weight="700" font-size="14" fill="{p["accent1"]}">{svg.m(cap_jp)}</text>')
    svg.add(f'  <text x="{cx0 + text_width(cap_jp, 14, bold=True) + 10:.0f}" y="{fy + fh - 32}" class="sans" '
            f'font-size="14" fill="{p["text2"]}">{x(cap)}</text>')

    # Slow cinematic anamorphic light sweep across hero canvas
    svg.add(f'  <g clip-path="url(#sheetclip)" aria-hidden="true">'
            f'<path class="cinema-sweep" d="M-260 98 L-60 98 L-180 620 L-380 620 Z" fill="url(#sweepgrad)"/></g>')
    svg.motion_classes.update({".flare-beam", ".bokeh", ".cinema-sweep", ".water-ripple", ".bough-sway"})
    svg.css_motion.append(
        "      .flare-beam { transform-box: fill-box; transform-origin: center; animation: flare 8s ease-in-out infinite; }\n"
        "      .bokeh { animation: bokeh 10s ease-in-out infinite; }\n"
        "      .cinema-sweep { animation: sweep 11s ease-in-out infinite; }\n"
        "      .bough-sway { transform-box: fill-box; transform-origin: left top; animation: bough 9s ease-in-out infinite; }\n"
        "      .wr1 { animation: ripple-x 6.5s ease-in-out infinite; }\n"
        "      .wr2 { animation: ripple-x 8s ease-in-out -2.4s infinite; }\n"
        "      .wr3 { animation: ripple-x 7.2s ease-in-out -4.1s infinite; }\n"
        "      @keyframes flare { 0%, 100% { opacity: 0.48; transform: scaleX(0.86); } 50% { opacity: 0.96; transform: scaleX(1.06); } }\n"
        "      @keyframes bokeh { 0%, 100% { transform: translateY(0px); } 50% { transform: translateY(-9px); } }\n"
        "      @keyframes bough { 0%, 100% { transform: rotate(0deg); } 50% { transform: rotate(1.6deg); } }\n"
        "      @keyframes ripple-x { 0%, 100% { transform: translateX(-4px); opacity: 0.42; } 50% { transform: translateX(4px); opacity: 0.85; } }\n"
        "      @keyframes sweep { 0%, 60% { transform: translateX(0px); opacity: 0; } 70% { opacity: 1; }"
        " 94% { opacity: 1; } 100% { transform: translateX(1650px); opacity: 0; } }"
    )

    # Bottom 2.39:1 cinema letterbox bar
    svg.add(f'  <g clip-path="url(#sheetclip)">'
            f'<rect x="0" y="620" width="{W}" height="30" fill="{p["letterbox"]}"/></g>')
    svg.add(f'  <text x="40" y="639" class="mono" font-size="10.5" letter-spacing="1.6" '
            f'fill="{p["letterbox_ink"]}">{x(h["bottom_left"])}</text>')
    svg.add(f'  <text x="{W - 40}" y="639" text-anchor="end" class="mono" font-size="10.5" letter-spacing="1.8" '
            f'fill="{p["letterbox_accent"]}">{x(h["bottom_right"])}</text>')
    return svg


def section_sheet(p: dict, sec: dict, height: int, title: str, desc: str) -> Svg:
    svg = Svg(W, height, title, desc, p)
    sheet(svg)
    section_header(svg, sec)
    return svg


def overview(p: dict, prof: dict) -> Svg:
    sec = prof["sections"]["overview"]
    prose_h = 44 + sum(31 if line else 16 for line in prof["about"])
    height = 156 + max(prose_h, 3 * 104 - 12) + 44
    svg = section_sheet(p, sec, height, f"{sec['title']}",
                        " ".join(l for l in prof["about"] if l) + " Principles: "
                        + "; ".join(f"{q['title']} — {' '.join(q['lines'])}" for q in prof["principles"]), )
    card(svg, 48, 156, 560, prose_h)
    y = 200
    for line in prof["about"]:
        if line:
            svg.add(f'  <text x="76" y="{y}" class="sans" font-size="18" fill="{p["text"]}">{x(line)}</text>')
        y += 31 if line else 16
    for i, pr in enumerate(prof["principles"]):
        cy = 156 + i * 104
        card(svg, 632, cy, 492, 92)
        svg.add(f'  <text x="658" y="{cy + 38}" class="sans" font-size="18" font-weight="700" fill="{p["accent1"]}">{x(pr["title"])}</text>')
        for j, line in enumerate(pr["lines"]):
            svg.add(f'  <text x="658" y="{cy + 66 + j * 22}" class="sans" font-size="16" fill="{p["text2"]}">{x(line)}</text>')
    return svg


MOTIFS = {
    # faint terminal window with a prompt chevron
    "terminal": ('<rect x="0" y="0" width="120" height="86" rx="10" fill="none" stroke-width="3"/>'
                 '<path d="M0 18 H120" stroke-width="3"/><path d="M22 40 L40 54 L22 68" fill="none" stroke-width="5" '
                 'stroke-linecap="round" stroke-linejoin="round"/><path d="M50 68 H78" stroke-width="5" stroke-linecap="round"/>'),
    # hitogata paper charm (a shikigami's paper body)
    "charm": ('<circle cx="60" cy="16" r="13" stroke-width="3" fill="none"/>'
              '<path d="M38 36 H82 L104 58 L84 62 L80 116 H40 L36 62 L16 58 Z" fill="none" stroke-width="3" stroke-linejoin="round"/>'
              '<path d="M52 56 V100 M68 56 V100" stroke-width="2"/>'),
}


def flagship(p: dict, prof: dict) -> Svg:
    sec = prof["sections"]["flagship"]
    items = prof["flagship"]
    cw, ch = 544, 440
    desc = " ".join(
        f"{f['name']} ({f['jp']}): {f['tagline']} {f['status']}. "
        + "; ".join(f"{a} — {b}" for a, b in f["features"]) + "." for f in items)
    svg = section_sheet(p, sec, 156 + ch + 44, sec["title"], desc)
    svg.defs.append(
        f'<linearGradient id="cardsheen" x1="0" y1="0" x2="1" y2="0">'
        f'<stop offset="0%" stop-color="{p["accent2"]}" stop-opacity="0"/>'
        f'<stop offset="50%" stop-color="{p["accent2"]}" stop-opacity="0.11"/>'
        f'<stop offset="100%" stop-color="{p["accent2"]}" stop-opacity="0"/></linearGradient>'
    )
    svg.motion_classes.add(".flag-sheen")
    svg.css_motion.append(
        "      .flag-sheen { animation: fsheen 12s ease-in-out infinite; }\n"
        "      .flag-sheen-2 { animation-delay: 2.2s; }\n"
        "      @keyframes fsheen { 0%, 62% { transform: translateX(0px); opacity: 0; } 72% { opacity: 1; }"
        " 94% { opacity: 1; } 100% { transform: translateX(820px); opacity: 0; } }"
    )
    for i, f in enumerate(items):
        cx, cy = 48 + i * (cw + 16), 156
        card(svg, cx, cy, cw, ch, rx=14)
        svg.defs.append(f'<clipPath id="fc{i}"><rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="14"/></clipPath>')
        svg.add(f'  <g clip-path="url(#fc{i})" aria-hidden="true">'
                f'<path d="M{cx} {cy + 2} H{cx + cw}" stroke="{p["accent1"] if i == 0 else p["accent2"]}" stroke-opacity="0.65" stroke-width="2.5"/>'
                f'<path class="flag-sheen{" flag-sheen-2" if i == 1 else ""}" d="M{cx - 180} {cy} L{cx - 60} {cy} L{cx - 140} {cy + ch} L{cx - 260} {cy + ch} Z" fill="url(#cardsheen)"/></g>')
        svg.add(f'  <g stroke="{p["accent2"]}" fill="{p["accent2"]}" fill-opacity="0" stroke-opacity="0.15" '
                f'transform="translate({cx + cw - 150} {cy + ch - 150})">{MOTIFS[f["motif"]]}</g>')
        seal_box(svg, cx + 28, cy + 28, 72, f["kanji"])
        svg.add(f'  <text x="{cx + 120}" y="{cy + 68}" class="min" font-weight="700" font-size="40" fill="{p["text"]}">{svg.m(f["name"])}</text>')
        if f["jp"] != f["name"]:
            jx = cx + 120 + text_width(f["name"], 40, bold=True) * 1.1 + 16
            svg.add(f'  <text x="{jx:.0f}" y="{cy + 66}" class="min" font-weight="400" font-size="20" fill="{p["text2"]}">{svg.m(f["jp"], 400)}</text>')
        svg.add(f'  <text x="{cx + 120}" y="{cy + 98}" class="sans" font-size="17" font-weight="600" fill="{p["accent1"]}">{x(f["tagline"])}</text>')
        label = f["status"].upper()
        pw = text_width(label, 11, "mono") + len(label) + 20
        svg.add(f'  <rect x="{cx + cw - 24 - pw:.0f}" y="{cy + 24}" width="{pw:.0f}" height="24" rx="12" fill="{p["canvas"]}" '
                f'stroke="{p["accent2"]}" stroke-width="1.2"/>')
        svg.add(f'  <text x="{cx + cw - 24 - pw / 2:.0f}" y="{cy + 40}" text-anchor="middle" class="mono" font-size="11" '
                f'font-weight="700" letter-spacing="1" fill="{p["accent2"]}">{x(label)}</text>')
        svg.add(f'  <rect x="{cx + 28}" y="{cy + 126}" width="{cw - 56}" height="1" fill="{p["hairline"]}"/>')
        for j, (title, body) in enumerate(f["features"]):
            fy = cy + 166 + j * 54
            svg.add(f'  <circle cx="{cx + 38}" cy="{fy - 6}" r="5" fill="{p["accent1"]}"/>')
            svg.add(f'  <text x="{cx + 56}" y="{fy}" class="sans" font-size="18" font-weight="700" fill="{p["text"]}">{x(title)}</text>')
            svg.add(f'  <text x="{cx + 56}" y="{fy + 24}" class="sans" font-size="15.5" fill="{p["text2"]}">{x(body)}</text>')
        tx = cx + 28
        for tag in f["tags"]:
            tx += chip(svg, tx, cy + ch - 52, tag) + 8
    return svg


def marquee(p: dict, prof: dict) -> Svg:
    items = prof["marquee"]
    desc = "Core capabilities: " + " · ".join(items)
    svg = Svg(W, 54, "Core research and engineering capabilities", desc, p)
    svg.defs.append(
        '<clipPath id="mqclip"><rect x="1" y="1" width="1198" height="52" rx="12"/></clipPath>'
        '<linearGradient id="mqfade" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0%" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset="5%" stop-color="#fff" stop-opacity="1"/>'
        '<stop offset="95%" stop-color="#fff" stop-opacity="1"/>'
        '<stop offset="100%" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        '<mask id="mqmask"><rect x="0" y="0" width="1200" height="54" fill="url(#mqfade)"/></mask>'
    )
    svg.add(f'  <rect x="0.75" y="0.75" width="{W - 1.5}" height="52.5" rx="12" fill="{p["surface"]}" '
            f'stroke="{p["hairline"]}" stroke-width="1.4"/>')
    cursor = 0.0
    offsets = []
    for item in items:
        label = item.upper()
        lw = text_width(label, 12.5, "mono") + len(label) * 1.45
        offsets.append((label, cursor, lw))
        cursor += lw + 58
    track_w = cursor
    parts = ['  <g clip-path="url(#mqclip)" mask="url(#mqmask)"><g class="mq-track">']
    for rep in (0, 1):
        base = 24.0 + rep * track_w
        for label, ox, lw in offsets:
            tx = base + ox
            parts.append(
                f'    <text x="{tx:.1f}" y="31" class="mono" font-size="12.5" font-weight="700" '
                f'letter-spacing="1.3" fill="{p["text2"]}">{x(label)}</text>'
            )
            dx = tx + lw + 29
            parts.append(
                f'    <text x="{dx:.1f}" y="31" text-anchor="middle" class="sans" font-size="10" '
                f'fill="{p["accent1"]}" aria-hidden="true">◆</text>'
            )
    parts.append("  </g></g>")
    svg.add("\n".join(parts))
    svg.motion_classes.add(".mq-track")
    svg.css_motion.append(
        f"      .mq-track {{ animation: mq-glide 30s linear infinite; }}\n"
        f"      @keyframes mq-glide {{ from {{ transform: translateX(0); }} to {{ transform: translateX(-{track_w:.1f}px); }} }}"
    )
    return svg


def live_lab(p: dict, prof: dict) -> Svg:
    sec = prof["sections"]["lab"]
    svg = section_sheet(
        p, sec, 506, sec["title"],
        "Animated preview of the interactive Live Lab at yorusig.github.io/#lab: "
        "Yoru AI-native terminal, GAN synthetic market-regime simulator, and Shikigami local cognitive memory graph."
    )
    cw, gap, cy, ch = 356, 18, 156, 276

    # Panel 01: Yoru Terminal Preview
    x1 = 48
    card(svg, x1, cy, cw, ch)
    svg.add(f'  <circle cx="{x1 + 22}" cy="{cy + 21}" r="4.5" fill="{p["seal"]}"/>')
    svg.add(f'  <circle cx="{x1 + 36}" cy="{cy + 21}" r="4.5" fill="{p["accent1"]}"/>')
    svg.add(f'  <circle cx="{x1 + 50}" cy="{cy + 21}" r="4.5" fill="{p["accent2"]}"/>')
    svg.add(f'  <text x="{x1 + 66}" y="{cy + 25}" class="mono" font-size="12" font-weight="700" letter-spacing="1" fill="{p["text"]}">01 · YORU TERMINAL</text>')
    svg.add(f'  <rect x="{x1 + 16}" y="{cy + 40}" width="{cw - 32}" height="176" rx="8" fill="{p["canvas"]}" stroke="{p["hairline"]}" stroke-width="1"/>')
    svg.add(f'  <text x="{x1 + 28}" y="{cy + 64}" class="mono" font-size="12" font-weight="700" fill="{p["accent2"]}">yoru@local ❯ yoru plot --regime</text>')
    svg.add(f'  <text x="{x1 + 28}" y="{cy + 84}" class="mono" font-size="11" fill="{p["accent1"]}">[conceptual GAN stress curve]</text>')
    svg.add(
        f'  <path d="M{x1 + 30} {cy + 128} L{x1 + 68} {cy + 114} L{x1 + 106} {cy + 124} L{x1 + 148} {cy + 100} '
        f'L{x1 + 190} {cy + 118} L{x1 + 236} {cy + 96} L{x1 + 284} {cy + 112} L{x1 + 324} {cy + 104}" '
        f'fill="none" stroke="{p["accent2"]}" stroke-width="2" stroke-linecap="round"/>'
        f'  <path d="M{x1 + 30} {cy + 138} L{x1 + 68} {cy + 126} L{x1 + 106} {cy + 136} L{x1 + 148} {cy + 116} '
        f'L{x1 + 190} {cy + 132} L{x1 + 236} {cy + 112} L{x1 + 284} {cy + 126} L{x1 + 324} {cy + 120}" '
        f'fill="none" stroke="{p["accent1"]}" stroke-opacity="0.6" stroke-width="1.3" stroke-dasharray="4 3"/>'
    )
    svg.add(f'  <text x="{x1 + 28}" y="{cy + 158}" class="mono" font-size="11.5" fill="{p["text2"]}">vol: ▁▂▃▂▄▆█▇▅▃▂▁ (preview)</text>')
    svg.add(f'  <text x="{x1 + 28}" y="{cy + 182}" class="mono" font-size="12" font-weight="700" fill="{p["accent2"]}">yoru@local ❯ shikigami recall</text>')
    svg.add(f'  <text x="{x1 + 28}" y="{cy + 202}" class="mono" font-size="11.5" fill="{p["text"]}">0 ms cloud · local vector graph <tspan class="lab-caret">▍</tspan></text>')
    svg.add(f'  <text x="{x1 + 18}" y="{cy + 240}" class="sans" font-size="14" font-weight="700" fill="{p["text"]}">Playable AI-native shell</text>')
    svg.add(f'  <text x="{x1 + 18}" y="{cy + 260}" class="sans" font-size="12.5" fill="{p["text2"]}">History · Tab complete · Live themes</text>')

    # Panel 02: GAN Synthetic Market Regime Visualizer Preview
    x2 = x1 + cw + gap
    card(svg, x2, cy, cw, ch)
    svg.add(f'  <text x="{x2 + 18}" y="{cy + 25}" class="mono" font-size="12" font-weight="700" letter-spacing="1" fill="{p["text"]}">02 · GAN REGIME SIM</text>')
    svg.add(f'  <text x="{x2 + cw - 18}" y="{cy + 25}" text-anchor="end" class="mono" font-size="11" font-weight="700" fill="{p["accent1"]}">TAIL SHOCK</text>')
    px, py, pw, ph = x2 + 16, cy + 40, cw - 32, 176
    svg.add(f'  <rect x="{px}" y="{py}" width="{pw}" height="{ph}" rx="8" fill="{p["canvas"]}" stroke="{p["hairline"]}" stroke-width="1"/>')
    for gy in (py + 36, py + 82, py + 128):
        svg.add(f'  <path d="M{px + 12} {gy} H{px + pw - 12}" stroke="{p["hairline"]}" stroke-opacity="0.7" stroke-width="1"/>')
    # Quantile 10-90% envelope polygon
    svg.add(
        f'  <polygon points="{px + 16},{py + 82} {px + 64},{py + 62} {px + 118},{py + 52} {px + 168},{py + 66} '
        f'{px + 218},{py + 46} {px + 268},{py + 42} {px + 308},{py + 34} '
        f'{px + 308},{py + 126} {px + 268},{py + 132} {px + 218},{py + 142} {px + 168},{py + 150} '
        f'{px + 118},{py + 124} {px + 64},{py + 106} {px + 16},{py + 82}" '
        f'fill="{p["accent2"]}" fill-opacity="0.16"/>'
    )
    # Conceptual synthetic ensemble paths
    ensemble = [
        [(16, 82), (64, 70), (118, 60), (168, 92), (218, 76), (268, 58), (308, 48)],
        [(16, 82), (64, 94), (118, 108), (168, 142), (218, 128), (268, 118), (308, 106)],
        [(16, 82), (64, 66), (118, 78), (168, 114), (218, 96), (268, 82), (308, 72)],
        [(16, 82), (64, 88), (118, 72), (168, 126), (218, 118), (268, 98), (308, 114)],
        [(16, 82), (64, 76), (118, 98), (168, 134), (218, 106), (268, 90), (308, 86)],
        [(16, 82), (64, 60), (118, 54), (168, 78), (218, 64), (268, 50), (308, 40)],
    ]
    for pts in ensemble:
        d = " ".join(f"{'M' if i == 0 else 'L'}{px + ox} {py + oy}" for i, (ox, oy) in enumerate(pts))
        svg.add(f'  <path d="{d}" fill="none" stroke="{p["accent1"]}" stroke-opacity="0.52" stroke-width="1.25"/>')
    med_d = (f"M{px + 16} {py + 82} L{px + 64} {py + 78} L{px + 118} {py + 82} L{px + 168} {py + 108} "
             f"L{px + 218} {py + 94} L{px + 268} {py + 84} L{px + 308} {py + 76}")
    svg.add(f'  <path class="gan-median" d="{med_d}" fill="none" stroke="{p["accent2"]}" stroke-width="2.5" stroke-linecap="round"/>')
    svg.add(f'  <text x="{px + 14}" y="{py + ph - 10}" class="mono" font-size="11" fill="{p["accent2"]}">24 synthetic paths · 10–90% quantile band</text>')
    svg.add(f'  <text x="{x2 + 18}" y="{cy + 240}" class="sans" font-size="14" font-weight="700" fill="{p["text"]}">Synthetic regime visualizer</text>')
    svg.add(f'  <text x="{x2 + 18}" y="{cy + 260}" class="sans" font-size="12.5" fill="{p["text2"]}">Calm · Vol Cluster · Tail Shock · Revert</text>')

    # Panel 03: Shikigami Cognitive Memory Graph Preview
    x3 = x2 + cw + gap
    card(svg, x3, cy, cw, ch)
    svg.add(f'  <text x="{x3 + 18}" y="{cy + 25}" class="mono" font-size="12" font-weight="700" letter-spacing="1" fill="{p["text"]}">03 · SHIKIGAMI GRAPH</text>')
    svg.add(f'  <text x="{x3 + cw - 18}" y="{cy + 25}" text-anchor="end" class="mono" font-size="11" font-weight="700" fill="{p["accent2"]}">LOCAL MCP</text>')
    gx, gy0, gw, gh = x3 + 16, cy + 40, cw - 32, 176
    svg.add(f'  <rect x="{gx}" y="{gy0}" width="{gw}" height="{gh}" rx="8" fill="{p["canvas"]}" stroke="{p["hairline"]}" stroke-width="1"/>')
    nodes = {
        "core": (gx + 162, gy0 + 84, "Core", p["accent1"], 9, 14),
        "kfold": (gx + 54, gy0 + 34, "K-Fold", p["accent1"], 6.5, 13),
        "gan": (gx + 44, gy0 + 86, "WGAN", p["accent1"], 6.5, 13),
        "pty": (gx + 58, gy0 + 136, "Yoru PTY", p["accent1"], 6.5, 13),
        "regime": (gx + 266, gy0 + 34, "Regime", p["accent2"], 6.5, -11),
        "cog": (gx + 276, gy0 + 86, "Cognition", p["accent2"], 8, 15),
        "mcp": (gx + 262, gy0 + 136, "MCP", p["text"], 6.5, 13),
    }
    edges = [
        ("core", "kfold", False), ("core", "gan", False), ("core", "pty", False),
        ("core", "regime", False), ("core", "cog", True), ("core", "mcp", False),
        ("kfold", "regime", False), ("regime", "cog", True), ("cog", "mcp", True),
    ]
    for a_k, b_k, hi in edges:
        ax, ay = nodes[a_k][0], nodes[a_k][1]
        bx, by = nodes[b_k][0], nodes[b_k][1]
        svg.add(f'  <line x1="{ax}" y1="{ay}" x2="{bx}" y2="{by}" stroke="{p["accent1"] if hi else p["hairline"]}" '
                f'stroke-opacity="{"0.88" if hi else "0.8"}" stroke-width="{"2" if hi else "1.2"}"/>')
    cx_cog, cy_cog = nodes["cog"][0], nodes["cog"][1]
    svg.add(f'  <circle class="node-pulse" cx="{cx_cog}" cy="{cy_cog}" r="14" fill="{p["accent1"]}" fill-opacity="0.25"/>')
    for k, (nx, ny, lbl, col, rad, dy) in nodes.items():
        fill = col if k == "cog" else p["canvas"]
        svg.add(f'  <circle cx="{nx}" cy="{ny}" r="{rad}" fill="{fill}" stroke="{col}" stroke-width="2"/>')
        ly = ny + (dy - rad if dy < 0 else rad + dy)
        svg.add(f'  <text x="{nx}" y="{ly}" text-anchor="middle" class="mono" font-size="10.5" '
                f'font-weight="{"700" if k in ("core", "cog") else "600"}" fill="{p["text"] if k in ("core", "cog") else p["text2"]}">{lbl}</text>')
    svg.add(f'  <text x="{x3 + 18}" y="{cy + 240}" class="sans" font-size="14" font-weight="700" fill="{p["text"]}">Cognitive memory loop</text>')
    svg.add(f'  <text x="{x3 + 18}" y="{cy + 260}" class="sans" font-size="12.5" fill="{p["text2"]}">100% on-device · llama.cpp + Whisper</text>')

    # Bottom interactive launch bar
    svg.add(f'  <rect x="48" y="450" width="{W - 96}" height="34" rx="8" fill="{p["surface"]}" stroke="{p["accent2"]}" stroke-opacity="0.65" stroke-width="1.2"/>')
    svg.add(f'  <text x="{W / 2:.0f}" y="472" text-anchor="middle" class="mono" font-size="13" font-weight="700" letter-spacing="0.8" '
            f'fill="{p["accent2"]}">CONCEPTUAL PREVIEWS · CLICK ANYWHERE TO LAUNCH INTERACTIVE LIVE LAB AT YORUSIG.GITHUB.IO/#LAB →</text>')

    svg.motion_classes.update({".lab-caret", ".gan-median", ".node-pulse"})
    svg.css_motion.append(
        "      .lab-caret { animation: lab-blink 1.1s steps(1) infinite; }\n"
        "      @keyframes lab-blink { 0%, 49% { opacity: 1; } 50%, 100% { opacity: 0; } }\n"
        "      .gan-median { stroke-dasharray: 420; animation: gan-draw 2.4s ease-out both; }\n"
        "      @keyframes gan-draw { from { stroke-dashoffset: 420; } to { stroke-dashoffset: 0; } }\n"
        "      .node-pulse { animation: cog-pulse 2.8s ease-in-out infinite; transform-box: fill-box; transform-origin: center; }\n"
        "      @keyframes cog-pulse { 0%, 100% { opacity: 0.22; transform: scale(1); } 50% { opacity: 0.45; transform: scale(1.22); } }"
    )
    return svg


def opportunities_head(p: dict, prof: dict) -> Svg:
    sec = prof["sections"]["opportunities"]
    svg = section_sheet(
        p, sec, 194, sec["title"],
        "Opportunities & Edge: Quant Research & ML Roles, PhD Collaborations, Yoru & Shikigami Early Access, and Local-AI Systems Advisory."
    )
    svg.add(
        f'  <text x="48" y="168" class="sans" font-size="17" fill="{p["text2"]}">Bridging PhD-level generative &amp; cognitive ML with bare-metal Rust '
        f'and local AI. Tap any card below to open a pre-filled GitHub thread.</text>'
    )
    return svg


def opportunity_card(p: dict, track: dict) -> Svg:
    cw, ch = 590, 224
    svg = Svg(cw, ch, track["title"], f"{track['audience']}: {track['title']} — {' '.join(track['lines'])} ({track['cta']})", p)
    sheet(svg, grain=False)
    svg.add(f'  <rect x="{cw - 72}" y="22" width="46" height="46" rx="8" fill="{p["surface"]}" stroke="{p["hairline"]}" stroke-width="1.2"/>')
    svg.add(f'  <text x="{cw - 49}" y="53" text-anchor="middle" class="min" font-weight="700" font-size="23" fill="{p["accent1"]}">{svg.m(track["kanji"])}</text>')
    svg.add(f'  <text x="32" y="42" class="mono" font-size="12" font-weight="700" letter-spacing="1.2" fill="{p["accent2"]}">{x(track["audience"])}</text>')
    svg.add(f'  <text x="32" y="82" class="min" font-weight="700" font-size="25" fill="{p["text"]}">{svg.m(track["title"])}</text>')
    for i, line in enumerate(track["lines"]):
        svg.add(f'  <text x="32" y="{118 + i * 25}" class="sans" font-size="16" fill="{p["text2"]}">{x(line)}</text>')
    cta_text = f"{track['cta']} →"
    svg.add(f'  <text x="32" y="190" class="sans" font-size="16" font-weight="700" fill="{p["accent1"]}">{x(cta_text)}</text>')
    svg.add(f'  <path d="M32 196 H{32 + text_width(cta_text, 16, bold=True):.0f}" stroke="{p["accent1"]}" stroke-width="1.5" fill="none"/>')
    svg.add(f'  <text x="{cw - 30}" y="190" text-anchor="end" class="mono" font-size="11.5" fill="{p["text2"]}">PRE-FILLED ISSUE ↗</text>')
    return svg


def opportunities_edge(p: dict, prof: dict) -> Svg:
    edges = prof["edge"]
    svg = Svg(W, 224, "Why Work With Yoru", "; ".join(f"{e['title']}: {' '.join(e['lines'])}" for e in edges), p)
    sheet(svg, grain=False)
    svg.add(f'  <rect x="48" y="22" width="32" height="32" rx="6" fill="{p["surface"]}" stroke="{p["accent1"]}" stroke-width="1.3"/>')
    svg.add(f'  <text x="64" y="45" text-anchor="middle" class="min" font-weight="700" font-size="18" fill="{p["accent1"]}">{svg.m("鋒")}</text>')
    svg.add(f'  <text x="94" y="45" class="min" font-weight="700" font-size="22" fill="{p["text"]}">{svg.m("Why Work With Yoru")}</text>')
    svg.add(f'  <text x="{W - 48}" y="43" text-anchor="end" class="mono" font-size="12" font-weight="700" fill="{p["accent2"]}">QUICK BRIEF &amp; PRINT CV AT YORUSIG.GITHUB.IO/#OPPORTUNITIES ↗</text>')
    cw, gap, cy, ch = 356, 18, 68, 132
    for i, e in enumerate(edges):
        cx = 48 + i * (cw + gap)
        card(svg, cx, cy, cw, ch)
        svg.add(f'  <path d="M{cx + 1.5} {cy + 10} V{cy + ch - 10}" stroke="{p["accent1"]}" stroke-width="3.5" stroke-linecap="round"/>')
        svg.add(f'  <text x="{cx + 22}" y="{cy + 34}" class="sans" font-size="16.5" font-weight="700" fill="{p["text"]}">{x(e["title"])}</text>')
        for j, line in enumerate(e["lines"]):
            svg.add(f'  <text x="{cx + 22}" y="{cy + 62 + j * 22}" class="sans" font-size="14.5" fill="{p["text2"]}">{x(line)}</text>')
    return svg


def workshop(p: dict, prof: dict) -> Svg:
    sec = prof["sections"]["workshop"]
    items = prof["workshop"]
    cw, ch = 544, 232
    rows = (len(items) + 1) // 2
    svg = section_sheet(p, sec, 192 + rows * (ch + 18) + 26, sec["title"],
                        "Research themes being built in the open: " + "; ".join(
                            f"{c['name']} ({c['status']}) — {' '.join(c['lines'])}" for c in items))
    svg.add(f'  <text x="48" y="168" class="sans" font-size="17" fill="{p["text2"]}">PhD &amp; quant ML research tracks — '
            f'from adversarial market generation to computational cognitive modeling.</text>')
    for i, c in enumerate(items):
        cx, cy = 48 + (i % 2) * (cw + 16), 192 + (i // 2) * (ch + 18)
        card(svg, cx, cy, cw, ch)
        svg.add(f'  <text x="{cx + 24}" y="{cy + 34}" class="mono" font-size="14" font-weight="700" fill="{p["accent1"]}">{c["index"]}</text>')
        svg.add(f'  <text x="{cx + cw - 24}" y="{cy + 34}" text-anchor="end" class="mono" font-size="12" letter-spacing="1.4" fill="{p["text2"]}">{x(c["category"])}</text>')
        svg.add(f'  <rect x="{cx + 24}" y="{cy + 48}" width="{cw - 48}" height="1" fill="{p["hairline"]}"/>')
        svg.add(f'  <text x="{cx + 24}" y="{cy + 84}" class="sans" font-size="23" font-weight="700" fill="{p["text"]}">{x(c["name"])}</text>')
        for j, line in enumerate(c["lines"]):
            svg.add(f'  <text x="{cx + 24}" y="{cy + 114 + j * 24}" class="sans" font-size="17" fill="{p["text2"]}">{x(line)}</text>')
        svg.add(f'  <text x="{cx + 24}" y="{cy + 176}" class="sans" font-size="15" fill="{p["text"]}">'
                f'<tspan font-weight="700">Status:</tspan> {x(c["status"])}</text>')
        tx = cx + 24
        for tag in c["tags"]:
            tx += chip(svg, tx, cy + 190, tag) + 8
    return svg


def stack(p: dict, prof: dict) -> Svg:
    sec = prof["sections"]["stack"]
    groups = prof["stack"]
    cols, gap = 3, 16
    cw = (W - 96 - (cols - 1) * gap) / cols

    def layout(tags: list[str]) -> list[tuple[str, float, int]]:
        placed, tx, row = [], 0.0, 0
        for tag in tags:
            w = text_width(tag, 14, "mono") + 22
            if tx and tx + w > cw - 44:
                tx, row = 0.0, row + 1
            placed.append((tag, tx, row))
            tx += w + 8
        return placed

    layouts = [layout(g["tags"]) for g in groups]
    heights = [70 + (max(r for _, _, r in lay) + 1) * 38 + 14 for lay in layouts]
    row_h = [max(heights[i:i + cols]) for i in range(0, len(groups), cols)]
    total = 156 + sum(row_h) + gap * (len(row_h) - 1) + 44
    svg = section_sheet(p, sec, total, sec["title"],
                        "; ".join(f"{g['title']}: {', '.join(g['tags'])}" for g in groups))
    y0 = 156
    for r, h in enumerate(row_h):
        for c in range(cols):
            i = r * cols + c
            if i >= len(groups):
                break
            cx = 48 + c * (cw + gap)
            card(svg, cx, y0, cw, h)
            svg.add(f'  <text x="{cx + 24:.0f}" y="{y0 + 40}" class="sans" font-size="19" font-weight="700" fill="{p["accent1"]}">{x(groups[i]["title"])}</text>')
            for tag, tx, row in layouts[i]:
                chip(svg, cx + 24 + tx, y0 + 60 + row * 38, tag)
        y0 += h + gap
    return svg


def now_card(p: dict, prof: dict, now: dict) -> Svg:
    sec = prof["sections"]["now"]
    rows = now["items"]
    height = 156 + len(rows) * 50 + 70
    svg = section_sheet(p, sec, height, sec["title"],
                        "; ".join(f"{r['label']}: {r['value']}" for r in rows) + f". Updated {now['updated']}.")
    ch = len(rows) * 50 + 30
    card(svg, 48, 156, W - 96, ch)
    for i, r in enumerate(rows):
        y = 194 + i * 50
        svg.add(f'  <text x="76" y="{y}" class="mono" font-size="13" font-weight="700" letter-spacing="1.6" fill="{p["accent1"]}">{x(r["label"].upper())}</text>')
        svg.add(f'  <text x="220" y="{y}" class="sans" font-size="19" fill="{p["text"]}">{x(r["value"])}</text>')
        if i < len(rows) - 1:
            svg.add(f'  <rect x="76" y="{y + 18}" width="880" height="1" fill="{p["hairline"]}" opacity="0.7"/>')
    seal_box(svg, W - 48 - 96, 180, 72, "今")
    svg.add(f'  <text x="{W - 72}" y="{156 + ch - 22}" text-anchor="end" class="mono" font-size="12" fill="{p["text2"]}">updated {x(now["updated"])}</text>')
    return svg


def focus(p: dict, prof: dict) -> Svg:
    sec = prof["sections"]["focus"]
    svg = section_sheet(p, sec, 380, sec["title"],
                        "; ".join(f"{f['title']} — {' '.join(f['lines'])}" for f in prof["focus"]))
    cw = (W - 96 - 2 * 16) / 3
    for i, f in enumerate(prof["focus"]):
        cx = 48 + i * (cw + 16)
        card(svg, cx, 156, cw, 180)
        svg.add(f'  <text x="{cx + cw / 2:.0f}" y="216" text-anchor="middle" class="min" font-weight="700" font-size="36" fill="{p["accent1"]}">{svg.m(f["title"])}</text>')
        for j, line in enumerate(f["lines"]):
            svg.add(f'  <text x="{cx + cw / 2:.0f}" y="{254 + j * 24}" text-anchor="middle" class="sans" font-size="16" fill="{p["text2"]}">{x(line)}</text>')
    return svg


def connect(p: dict, prof: dict) -> Svg:
    sec = prof["sections"]["connect"]
    c = prof["connect"]
    svg = section_sheet(p, sec, 340, sec["title"], f"{c['lead']} {c['lead2']} {c['sub']}")
    card(svg, 48, 156, W - 96, 140)
    svg.add(f'  <text x="76" y="204" class="sans" font-size="22" font-weight="700" fill="{p["text"]}">{x(c["lead"])}</text>')
    svg.add(f'  <text x="76" y="236" class="sans" font-size="22" font-weight="700" fill="{p["text"]}">{x(c["lead2"])}</text>')
    svg.add(f'  <text x="76" y="270" class="sans" font-size="16" fill="{p["text2"]}">{x(c["sub"])}</text>')
    seal_box(svg, W - 48 - 100, 186, 76, "縁")
    return svg


def footer(p: dict, prof: dict) -> Svg:
    svg = Svg(W, 96, f"{prof['handle']} footer", f"{prof['handle']} · Crafted with Washi & Yoru design tokens · {prof['footer']}", p)
    sheet(svg, grain=False)
    seigaiha_defs(svg, p["accent2"])
    svg.add(f'  <rect x="0" y="0" width="{W}" height="96" rx="18" fill="url(#sg)" opacity="0.06"/>')
    seal_box(svg, 40, 26, 44, "印")
    svg.add(f'  <text x="100" y="55" class="sans" font-size="15" fill="{p["text2"]}"><tspan font-weight="700" fill="{p["text"]}">'
            f'{x(prof["handle"])}</tspan> · Crafted with Washi &amp; Yoru design tokens · {x(prof["footer"])}</text>')
    svg.add(f'  <text x="{W - 40}" y="55" text-anchor="end" class="mono" font-size="14" fill="{p["accent2"]}">'
            f'{x(prof["site"].replace("https://", ""))}</text>')
    return svg


def divider(p: dict) -> Svg:
    svg = Svg(W, 84, "Sumi-e ink-wash water divider", "Painted sumi-e mountain ridge, mirrored water ripples, sakura petal, and maple leaf divider.", p)
    is_dark = p is PALETTES["dark"]
    svg.defs.append(
        f'<linearGradient id="div-ridge" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{p["accent2"]}" stop-opacity="{"0.28" if is_dark else "0.22"}"/>'
        f'<stop offset="100%" stop-color="{p["accent2"]}" stop-opacity="0"/></linearGradient>'
        f'<linearGradient id="div-refl" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0%" stop-color="{p["accent1"]}" stop-opacity="{"0.22" if is_dark else "0.16"}"/>'
        f'<stop offset="100%" stop-color="{p["accent1"]}" stop-opacity="0"/></linearGradient>'
    )
    svg.add(
        f'  <g aria-hidden="true">'
        # Distant sumi-e mountain wash
        f'<path d="M0 50 Q 150 18, 310 38 T 620 22 T 910 36 T 1200 46 L1200 52 L0 52 Z" fill="url(#div-ridge)"/>'
        f'<path d="M120 52 L280 28 L390 42 L530 16 L670 40 L840 24 L1060 52 Z" fill="{p["text2"]}" fill-opacity="{"0.12" if is_dark else "0.09"}"/>'
        # Calligraphic wet-brush water horizon
        f'<path d="M24 52 C260 49, 540 54, 860 50 C1020 49, 1110 52, 1176 52" fill="none" stroke="{p["accent2"]}" stroke-opacity="0.58" stroke-width="1.6" stroke-linecap="round"/>'
        # Inverted mountain reflection wash & water ripples
        f'<path d="M120 53 L280 71 L390 61 L530 78 L670 62 L840 73 L1060 53 Z" fill="url(#div-refl)"/>'
        f'<g fill="none" stroke-linecap="round">'
        f'<line x1="210" y1="60" x2="360" y2="60" stroke="{p["accent2"]}" stroke-opacity="0.44" stroke-width="1.4"/>'
        f'<line x1="450" y1="65" x2="635" y2="65" stroke="{p["accent1"]}" stroke-opacity="0.52" stroke-width="1.5"/>'
        f'<line x1="760" y1="61" x2="925" y2="61" stroke="{p["accent2"]}" stroke-opacity="0.40" stroke-width="1.3"/>'
        f'<line x1="505" y1="73" x2="585" y2="73" stroke="{p["accent2"]}" stroke-opacity="0.34" stroke-width="1.2"/>'
        f'<ellipse cx="320" cy="68" rx="34" ry="5" stroke="{p["accent1"]}" stroke-opacity="0.32" stroke-width="1"/>'
        f'</g>'
        # Drifting notched sakura petal & crimson momiji leaf accents
        f'<path d="M 192 40 {PETAL}" fill="{p["petal"]}" fill-opacity="0.82"/>'
        f'<g transform="translate(996 38) rotate(24) scale(0.72)" fill="{p["seal"]}" fill-opacity="0.84">'
        f'<path d="{MOMIJI}"/></g>'
        f'</g>'
    )
    return svg


def button(p: dict, label: str, style: str) -> Svg:
    size = 18
    w = int(text_width(label, size, bold=True) + 56)
    svg = Svg(w + 8, 60, f"{label} button", f"Link button: {label}", p)
    if style == "primary":
        fill, stroke, color = p["accent2"], p["accent2"], p["ink"]
    elif style == "secondary":
        fill, stroke, color = p["surface"], p["strong"], p["text"]
    else:
        fill, stroke, color = p["canvas"], p["hairline"], p["text"]
    svg.add(f'  <rect x="4" y="6" width="{w}" height="48" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>')
    svg.add(f'  <text x="{4 + w / 2:.0f}" y="36" text-anchor="middle" class="sans" font-size="{size}" font-weight="700" '
            f'fill="{color}">{x(label)}</text>')
    return svg


def theme_seal(p: dict, t: dict) -> Svg:
    svg = Svg(112, 124, f"{t['name']} theme", f"Open the website in the {t['name']} theme.", p)
    svg.add(f'  <rect x="22" y="8" width="68" height="68" rx="10" fill="{t["bg"]}" stroke="{t["accent"]}" stroke-width="2.5"/>')
    svg.add(f'  <path d="M90 40 L90 66 Q90 76 80 76 L54 76 Z" fill="{t["accent"]}"/>')
    svg.add(f'  <text x="56" y="54" text-anchor="middle" class="min" font-weight="700" font-size="32" fill="{t["ink"]}">{svg.m(t["kanji"])}</text>')
    svg.add(f'  <text x="56" y="106" text-anchor="middle" class="sans" font-size="15" font-weight="700" fill="{p["text"]}">{x(t["name"])}</text>')
    return svg


# --------------------------------------------------------------------------- dynamic cards
QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes { stargazerCount languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } } }
    }
    contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } }
  }
}
"""


def fetch_stats(user: str, token: str) -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "yorusig-profile"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    if "errors" in payload:
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def summarize(data: dict, today: dt.date) -> dict:
    days = [d for w in data["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    days = sorted(((dt.date.fromisoformat(d["date"]), d["contributionCount"]) for d in days), key=lambda t: t[0])
    days = [d for d in days if d[0] <= today]
    longest = run = 0
    for _, count in days:
        run = run + 1 if count > 0 else 0
        longest = max(longest, run)
    current = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx][1] == 0:  # today may not have contributions yet
        idx -= 1
    while idx >= 0 and days[idx][1] > 0:
        current += 1
        idx -= 1
    repos = data["repositories"]
    langs: dict[str, list] = {}
    for node in repos["nodes"]:
        for edge in node["languages"]["edges"]:
            entry = langs.setdefault(edge["node"]["name"], [0, edge["node"]["color"] or "#888888"])
            entry[0] += edge["size"]
    total = sum(v[0] for v in langs.values()) or 1
    top = sorted(((k, v[0] / total, v[1]) for k, v in langs.items()), key=lambda t: -t[1])[:6]
    return {
        "contributions": data["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "current_streak": current, "longest_streak": longest,
        "repos": repos["totalCount"], "stars": sum(n["stargazerCount"] for n in repos["nodes"]),
        "languages": top, "updated": today.isoformat(),
    }


def stats_card(p: dict, prof: dict, s: dict) -> Svg:
    sec = prof["sections"]["activity"]
    tiles = [("Contributions", s["contributions"], "this year"), ("Current streak", s["current_streak"], "days"),
             ("Longest streak", s["longest_streak"], "days"), ("Public repos", s["repos"], "owned"),
             ("Stars", s["stars"], "earned")]
    desc = "; ".join(f"{a}: {b} {c}" for a, b, c in tiles) + ". Top languages: " + ", ".join(
        f"{n} {v * 100:.0f}%" for n, v, _ in s["languages"]) + f". Updated {s['updated']}."
    svg = section_sheet(p, sec, 470, sec["title"], desc)
    tw = (W - 96 - 4 * 14) / 5
    for i, (label, value, unit) in enumerate(tiles):
        cx = 48 + i * (tw + 14)
        card(svg, cx, 156, tw, 120)
        svg.add(f'  <text x="{cx + tw / 2:.0f}" y="210" text-anchor="middle" class="min" font-weight="700" font-size="40" fill="{p["accent1"]}">{svg.m(str(value))}</text>')
        svg.add(f'  <text x="{cx + tw / 2:.0f}" y="238" text-anchor="middle" class="sans" font-size="15" font-weight="700" fill="{p["text"]}">{x(label)}</text>')
        svg.add(f'  <text x="{cx + tw / 2:.0f}" y="258" text-anchor="middle" class="mono" font-size="12" fill="{p["text2"]}">{x(unit)}</text>')
    card(svg, 48, 296, W - 96, 130)
    svg.add(f'  <text x="76" y="330" class="mono" font-size="13" font-weight="700" letter-spacing="1.6" fill="{p["accent1"]}">TOP LANGUAGES</text>')
    bx, bw = 76, W - 152
    svg.defs.append(f'<clipPath id="bar"><rect x="{bx}" y="346" width="{bw}" height="14" rx="7"/></clipPath>')
    parts = [f'  <g clip-path="url(#bar)"><rect x="{bx}" y="346" width="{bw}" height="14" fill="{p["hairline"]}"/>']
    cur = bx
    for name, share, color in s["languages"]:
        parts.append(f'<rect x="{cur:.1f}" y="346" width="{bw * share:.1f}" height="14" fill="{color}"/>')
        cur += bw * share
    parts.append("</g>")
    svg.add("".join(parts))
    lx = 76
    for name, share, color in s["languages"]:
        label = f"{name} {share * 100:.0f}%"
        svg.add(f'  <circle cx="{lx + 6}" cy="393" r="6" fill="{color}"/>')
        svg.add(f'  <text x="{lx + 18}" y="398" class="sans" font-size="15" fill="{p["text"]}">{x(label)}</text>')
        lx += text_width(label, 15) + 46
    svg.add(f'  <text x="{W - 76}" y="330" text-anchor="end" class="mono" font-size="12" fill="{p["text2"]}">updated {x(s["updated"])}</text>')
    return svg


def pick_haiku(haiku: list, day: dt.date) -> dict:
    return haiku[day.toordinal() % len(haiku)]


def haiku_card(p: dict, prof: dict, hk: dict, day: dt.date) -> Svg:
    sec = prof["sections"]["haiku"]
    svg = section_sheet(p, sec, 520, sec["title"],
                        f"Haiku by {hk['poet']}: {' / '.join(hk['jp'])} ({hk['romaji']}) — {' '.join(hk['en'])}")
    is_dark = p is PALETTES["dark"]
    branch_ink = "#3D2B38" if is_dark else "#4E3440"
    blossom_core = "#FFD1DC" if is_dark else "#FFF6F7"
    card(svg, 48, 156, W - 96, 320)
    svg.defs.append(f'<clipPath id="haikucard"><rect x="48" y="156" width="{W - 96}" height="320" rx="12"/></clipPath>')
    # Ghost zen enso brush ring behind the 句 seal + delicate overhanging sakura twig on top-left
    svg.add(
        f'  <g clip-path="url(#haikucard)" aria-hidden="true">'
        f'<g transform="translate(1078 242) scale(1.18)" fill="{p["accent1"]}" fill-opacity="{"0.11" if is_dark else "0.09"}">'
        f'<path d="{ENSO}"/>'
        f'<circle cx="94" cy="-34" r="3.4"/><circle cx="102" cy="-22" r="2.1"/><circle cx="88" cy="-48" r="1.8"/>'
        f'</g>'
        f'<path d="M40 170 C74 184, 108 196, 146 204 C118 206, 80 194, 40 180 Z" fill="{branch_ink}" opacity="0.72"/>'
        f'<path d="M74 188 C94 206, 108 222, 126 238" fill="none" stroke="{branch_ink}" stroke-width="2" stroke-linecap="round" opacity="0.65"/>'
        f'{sakura_blossom(88, 194, 10.5, p["petal"], blossom_core, 0.85)}'
        f'{sakura_blossom(132, 204, 8.8, p["accent1"], blossom_core, 0.80)}'
        f'{sakura_blossom(118, 232, 8.0, p["petal"], blossom_core, 0.78)}'
        f'<path d="M 104 398 {PETAL}" fill="{p["petal"]}" fill-opacity="0.64"/>'
        f'<line x1="76" y1="458" x2="348" y2="458" stroke="{p["accent2"]}" stroke-opacity="0.28" stroke-width="1.2" stroke-linecap="round"/>'
        f'<line x1="126" y1="464" x2="296" y2="464" stroke="{p["accent1"]}" stroke-opacity="0.22" stroke-width="1" stroke-linecap="round"/>'
        f'</g>'
    )
    # Vertical Japanese, read right to left
    for i, line in enumerate(hk["jp"]):
        cx = 300 - i * 64
        svg.add(f'  <text x="{cx}" y="190" class="min vert haiku-jp" font-weight="400" font-size="32" letter-spacing="6" '
                f'fill="{p["text"]}">{svg.m(line, 400)}</text>')
    svg.add(f'  <rect x="380" y="186" width="1" height="260" fill="{p["hairline"]}"/>')
    for i, line in enumerate(hk["en"]):
        svg.add(f'  <text x="430" y="{246 + i * 40}" class="min haiku-en" font-weight="400" font-size="27" font-style="italic" '
                f'fill="{p["text"]}">{svg.m(line, 400)}</text>')
    svg.add(f'  <text x="430" y="{246 + 3 * 40 + 6}" class="mono" font-size="14" fill="{p["text2"]}">{x(hk["romaji"])}</text>')
    svg.add(f'  <text x="430" y="{246 + 3 * 40 + 44}" class="sans" font-size="17" font-weight="700" fill="{p["accent1"]}">— {x(hk["poet"])}</text>')
    seal_box(svg, W - 48 - 104, 196, 72, "句")
    svg.add(f'  <text x="{W - 76}" y="452" text-anchor="end" class="mono" font-size="12" fill="{p["text2"]}">{day.isoformat()}</text>')
    svg.motion_classes.update({".haiku-jp", ".haiku-en"})
    svg.css_motion.append(
        "      .haiku-jp, .haiku-en { animation: ink-in 1.6s ease-out both; }\n"
        "      .haiku-en { animation-delay: 0.6s; }\n"
        "      @keyframes ink-in { from { opacity: 0; } to { opacity: 1; } }"
    )
    return svg


# --------------------------------------------------------------------------- main
def write(svg: Svg, out: pathlib.Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg.render(), encoding="utf-8")


def build_static() -> list[pathlib.Path]:
    prof, now = load("profile.json"), load("now.json")
    written = []
    buttons = {"btn-lab": ("Launch Live Lab", "primary"), "btn-opportunities": ("Work With Me", "secondary"),
               "btn-site": ("Visit Portfolio", "ghost")}
    for mode, p in PALETTES.items():
        comps = {
            "hero": hero(p, prof), "marquee": marquee(p, prof), "overview": overview(p, prof),
            "flagship": flagship(p, prof), "lab": live_lab(p, prof), "workshop": workshop(p, prof),
            "stack": stack(p, prof), "opp-head": opportunities_head(p, prof),
            "opp-edge": opportunities_edge(p, prof), "now": now_card(p, prof, now),
            "focus": focus(p, prof), "connect": connect(p, prof), "footer": footer(p, prof),
            "divider": divider(p),
        }
        for track in prof["opportunities"]:
            comps[f"opp-{track['id']}"] = opportunity_card(p, track)
        for key, (label, style) in buttons.items():
            comps[key] = button(p, label, style)
        for t in prof["themes"]:
            comps[f"seal-{t['id']}"] = theme_seal(p, t)
        for name, svg in comps.items():
            path = UI_OUT / f"{name}-{mode}.svg"
            write(svg, path)
            written.append(path)
    return written


def build_dynamic(user: str, out: pathlib.Path, today: dt.date | None = None) -> list[pathlib.Path]:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is required for --dynamic")
    prof, haiku = load("profile.json"), load("haiku.json")["haiku"]
    today = today or dt.datetime.now(dt.timezone.utc).date()
    stats = summarize(fetch_stats(user, token), today)
    hk = pick_haiku(haiku, today)
    written = []
    for mode, p in PALETTES.items():
        for name, svg in (("stats", stats_card(p, prof, stats)), ("haiku", haiku_card(p, prof, hk, today))):
            path = out / f"{name}-{mode}.svg"
            write(svg, path)
            written.append(path)
    return written


RAW = "https://raw.githubusercontent.com/YoruSig/YoruSig/output"


def build_readme() -> pathlib.Path:
    """Write README.md: picture-tag layout of the components plus a plain-text version."""
    prof, now = load("profile.json"), load("now.json")
    site, gh, h = prof["site"], prof["github"], prof["hero"]

    def pic(light: str, dark: str, alt: str, width: str = "100%", height: int | None = None) -> str:
        size = f'height="{height}"' if height else f'width="{width}"'
        return (f'<picture>\n  <source media="(prefers-color-scheme: dark)" srcset="{dark}">\n'
                f'  <img src="{light}" {size} alt="{x(alt)}">\n</picture>')

    def link(block: str, href: str | None) -> str:
        return f'<a href="{x(href)}">\n{block}\n</a>' if href else block

    def ui(name: str, alt: str, href: str | None = None, **kw) -> str:
        return link(pic(f"assets/ui/{name}-light.svg", f"assets/ui/{name}-dark.svg", alt, **kw), href)

    def dyn(name: str, alt: str) -> str:
        return pic(f"{RAW}/{name}-light.svg", f"{RAW}/{name}-dark.svg", alt)

    def sec(key: str) -> str:
        s = prof["sections"][key]
        return f"{s['kanji']} {s['title']}"

    about = " ".join(line for line in prof["about"] if line)
    buttons = "\n".join([
        ui("btn-lab", "Launch Live Lab", f"{site}/#lab", height=46),
        ui("btn-opportunities", "Work With Me", f"{site}/#opportunities", height=46),
        ui("btn-site", "Visit Portfolio", site, height=46),
    ])
    seals = "\n".join(ui(f"seal-{t['id']}", f"{t['name']} theme", f"{site}/?theme={t['id']}", width="72")
                      for t in prof["themes"])

    def opp_issue_url(track: dict) -> str:
        q = urllib.parse.urlencode({"title": track["issue_title"], "body": track["issue_body"]})
        return f"{gh}/YoruSig/issues/new?{q}"

    opp_cards = [
        ui(f"opp-{t['id']}", f"{t['title']} — {t['cta']}", opp_issue_url(t), width="49%")
        for t in prof["opportunities"]
    ]
    opp_row1 = "\n".join(opp_cards[:2])
    opp_row2 = "\n".join(opp_cards[2:4])
    def tags_html(tags: list[str]) -> str:
        return " ".join(f"<code>{x(t)}</code>" for t in tags)

    def li(items: list[str]) -> str:
        return "<ul>\n" + "\n".join(f"  <li>{i}</li>" for i in items) + "\n</ul>"

    text_version = "\n".join([
        "<details>",
        "<summary><strong>Text version</strong> (plain text of everything above)</summary>",
        f"<h3>{x(prof['name'])} ({x(prof['handle'])}): {x(' · '.join(h['phrases'][:2]))}</h3>",
        f"<p>{x(' '.join(h['pitch']))} {x(h['availability'])}.</p>",
        f"<p><strong>Overview.</strong> {x(about)}</p>",
        "<p><strong>Principles.</strong></p>",
        li([f"<strong>{x(q['title'])}</strong>: {x(' '.join(q['lines']))}" for q in prof["principles"]]),
        "<p><strong>Flagship projects.</strong></p>",
        li([f"<strong>{x(f['name'])} ({x(f['jp'])})</strong>: {x(f['tagline'])} <em>{x(f['status'])}</em>. "
            + "; ".join(f"{x(a)}: {x(b)}" for a, b in f["features"]) + f". {tags_html(f['tags'])}" for f in prof["flagship"]]),
        "<p><strong>Research workshop.</strong></p>",
        li([f"<strong>{x(c['name'])}</strong> ({x(c['status'])}): {x(' '.join(c['lines']))} {tags_html(c['tags'])}"
            for c in prof["workshop"]]),
        "<p><strong>Technical Stack.</strong></p>",
        li([f"<strong>{x(g['title'])}</strong>: {tags_html(g['tags'])}" for g in prof["stack"]]),
        f"<p><strong>Now</strong> (updated {x(now['updated'])}).</p>",
        li([f"<strong>{x(i['label'])}</strong>: {x(i['value'])}" for i in now["items"]]),
        "<p><strong>Focus Areas.</strong></p>",
        li([f"<strong>{x(f['title'])}</strong>: {x(' '.join(f['lines']))}" for f in prof["focus"]]),
        "<p><strong>Interactive Showcase.</strong> Try the playable Yoru terminal, GAN regime simulator, and Shikigami memory graph in the "
        f'<a href="{site}/#lab">Live Lab</a>, or explore <a href="{site}/#opportunities">Opportunities &amp; Edge</a>.</p>',
        "<p><strong>Opportunities &amp; Edge.</strong></p>",
        li([f'<strong>{x(t["title"])}</strong> ({x(t["audience"].title())}): {x(" ".join(t["lines"]))} '
            f'<a href="{x(opp_issue_url(t))}">{x(t["cta"])}</a>' for t in prof["opportunities"]]),
        li([f'<strong>{x(e["title"])}</strong>: {x(" ".join(e["lines"]))}' for e in prof["edge"]]),
        f"<p><strong>Connect.</strong> {x(prof['connect']['lead'])} {x(prof['connect']['lead2'])} "
        f'<a href="{site}">Website</a> · <a href="{site}/#opportunities">Work With Me</a> · <a href="{gh}">GitHub</a></p>',
        "</details>",
    ])
    blocks = [
        "<!-- Generated by scripts/build_profile.py --readme. Components live in assets/ui (--static);\n"
        "     haiku and snake are rebuilt daily by .github/workflows/profile-cards.yml on the `output` branch. -->",
        ui("hero", f"{prof['handle']}, {' and '.join(h['phrases'][:2])}. {' '.join(h['pitch'])} {h['availability']}.", site),
        f'<p align="center">\n{buttons}\n</p>',
        f'<p align="center">\n{seals}\n</p>\n<p align="center"><sub>Tap a seal to open '
        f'<a href="{site}">yorusig.github.io</a> in that colour theme.</sub></p>',
        ui("marquee", "Core capabilities: " + " · ".join(prof["marquee"]), f"{site}/#lab"),
        ui("divider", "Seigaiha wave divider"),
        ui("overview", f"{sec('overview')}: {about}"),
        ui("flagship", f"{sec('flagship')}: " + " ".join(
            f"{f['name']} ({f['jp']}) — {f['tagline']} {f['status']}: " + "; ".join(a for a, _ in f["features"]) + "."
            for f in prof["flagship"]), f"{site}/#projects"),
        ui("lab", f"{sec('lab')}: interactive browser previews of Yoru Terminal, GAN Regime Sim, and Shikigami Memory Graph",
           f"{site}/#lab"),
        ui("workshop", f"{sec('workshop')}: " + "; ".join(f"{c['name']} ({c['status']})" for c in prof["workshop"]),
           f"{site}/#projects"),
        ui("stack", f"{sec('stack')}: " + "; ".join(f"{g['title']}: {', '.join(g['tags'])}" for g in prof["stack"])),
        ui("opp-head", f"{sec('opportunities')}: Quant ML roles, PhD collaborations, Yoru & Shikigami early access, and Local-AI advisory",
           f"{site}/#opportunities"),
        f'<p align="center">\n{opp_row1}\n</p>',
        f'<p align="center">\n{opp_row2}\n</p>',
        ui("opp-edge", "Why Work With Yoru: " + "; ".join(e["title"] for e in prof["edge"]), f"{site}/#opportunities"),
        ui("now", f"{sec('now')}: " + "; ".join(f"{i['label']}: {i['value']}" for i in now["items"])),
        dyn("snake", "Contribution graph being eaten by a sakura snake"),
        dyn("haiku", f"{sec('haiku')}: a daily Kaizen haiku on self-improvement in Japanese, romaji and English, changes daily"),
        ui("focus", f"{sec('focus')}: " + "; ".join(f"{f['title']}: {' '.join(f['lines'])}" for f in prof["focus"])),
        ui("divider", "Seigaiha wave divider"),
        ui("connect", f"{sec('connect')}: {prof['connect']['lead']} {prof['connect']['lead2']}", f"{site}/#opportunities"),
        f'<p align="center">\n{buttons}\n</p>',
        ui("footer", f"{prof['handle']} · {prof['footer']}", site),
        text_version,
    ]
    out = ROOT / "README.md"
    out.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--readme", action="store_true", help="regenerate README.md from data/*.json")
    ap.add_argument("--static", action="store_true", help="render UI components into assets/ui/")
    ap.add_argument("--dynamic", action="store_true", help="render stats + haiku cards (needs GITHUB_TOKEN)")
    ap.add_argument("--user", default="YoruSig")
    ap.add_argument("--out", default="dist")
    args = ap.parse_args()
    if not (args.static or args.dynamic or args.readme):
        ap.error("choose --static, --dynamic and/or --readme")
    if args.readme:
        print(f"wrote {build_readme().relative_to(ROOT)}")
    if args.static:
        for path in build_static():
            print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KB)")
    if args.dynamic:
        for path in build_dynamic(args.user, pathlib.Path(args.out)):
            print(f"wrote {path} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
