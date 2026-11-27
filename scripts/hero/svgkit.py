"""Shared SVG helpers: embedded font, palette, text."""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

FONTS = Path(__file__).resolve().parent / "fonts"
FAMILY = "'JBM','JetBrains Mono','SFMono-Regular',Menlo,Consolas,'Liberation Mono',monospace"


def _subset(name: str, chars: str) -> bytes:
    """Per-SVG glyph subset when fontTools is available; otherwise the full ~6 KB subset.

    The fallback keeps the stdlib-only refresh workflow working: it simply embeds
    a slightly larger font, never a wrong one.
    """
    data = (FONTS / f"jbm-{name}.woff2").read_bytes()
    if chars is None:
        return data
    try:
        from io import BytesIO

        from fontTools import subset
        from fontTools.ttLib import TTFont
    except ImportError:
        return data
    font = TTFont(BytesIO(data))
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = []
    opts.hinting = False
    sub = subset.Subsetter(opts)
    sub.populate(text=chars + " \u00a0")
    sub.subset(font)
    out = BytesIO()
    font.flavor = "woff2"
    font.save(out)
    return out.getvalue()


@lru_cache(maxsize=256)
def font_style(chars: str | None = None, weights: tuple = (400, 700)) -> str:
    """@font-face rules (JetBrains Mono, OFL-1.1). Pass the SVG's text to embed only used glyphs."""
    rules = []
    for weight, name in ((400, "Regular"), (700, "Bold")):
        if weight not in weights:
            continue
        b64 = base64.b64encode(_subset(name, chars)).decode()
        rules.append(f"@font-face{{font-family:'JBM';font-weight:{weight};"
                     f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return "<style>" + "".join(rules) + "</style>"


def used_chars(svg_body: str) -> str:
    """Characters inside text nodes (cheap superset: everything between > and <)."""
    import re
    from html import unescape

    return "".join(sorted(set(unescape("".join(re.findall(r">([^<]+)<", svg_body))))))


def num(v: float) -> str:
    s = f"{v:.1f}"
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return "0" if s in ("-0", "") else s


def text_len(s: str, size: float) -> float:
    return len(s) * size * 0.6


def T(x, y, s, size, fill, anchor="start", weight=400, extra="", fixed=True, opacity=None):
    tl = f' textLength="{num(text_len(s, size))}" lengthAdjust="spacingAndGlyphs"' if fixed else ""
    op = f' opacity="{opacity}"' if opacity is not None else ""
    return (f'<text x="{num(x)}" y="{num(y)}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}"{tl}{op}{extra}>{escape(s)}</text>')
