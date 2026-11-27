"""Self-hosted typing banner: fixed identity line + rotating typed phrases.

Original SMIL implementation (no external service). Each phrase is revealed
by a clip rectangle whose width steps one monospace cell at a time, holds,
erases faster, then the next phrase starts. The loop begins on phrase 1 fully
typed so static renderers (first frame) still show a complete sentence.
"""
from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate import MONO, PALETTES, ROOT, kt, num  # noqa: E402
from svgkit import font_style, used_chars  # noqa: E402

NAME = "Tomás Sotz"
TITLE = "AI & Automation Builder"
PHRASES = [
    "Building here since forever",
    "Running on Omarchy",
    "Building things that think",
    "Making autonomous systems reliable",
    "Fail closed. Fail loudly.",
    "Always learning. Always building.",
]
W, H = 1200, 132
FS = 25
CW = FS * 0.6
TYPE, ERASE, HOLD, GAP = 0.075, 0.032, 1.9, 0.35


def build(palette: str, theme: str) -> str:
    c = PALETTES[palette][theme]
    prompt = "> "
    # timeline: phrase0 hold, erase0, [type_i, hold_i, erase_i]..., type0
    events = []  # (phrase, kind, t0, t1)
    t = 0.0
    events.append((0, "hold", t, t + HOLD)); t += HOLD
    events.append((0, "erase", t, t + ERASE * len(PHRASES[0]))); t += ERASE * len(PHRASES[0]) + GAP
    for i, ph in enumerate(PHRASES[1:], 1):
        events.append((i, "type", t, t + TYPE * len(ph))); t += TYPE * len(ph)
        events.append((i, "hold", t, t + HOLD)); t += HOLD
        events.append((i, "erase", t, t + ERASE * len(ph))); t += ERASE * len(ph) + GAP
    events.append((0, "type", t, t + TYPE * len(PHRASES[0]))); t += TYPE * len(PHRASES[0])
    L = round(t, 3)

    y2 = 104
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'role="img" aria-labelledby="t" font-family="{MONO}">',
        f'<title id="t">{escape(NAME)} — {escape(TITLE)}. ' + escape(" / ".join(PHRASES)) + "</title>",
        "<defs>", "@@FONT@@",
    ]
    bodies = []
    cursor_times, cursor_vals = [], []
    for i, ph in enumerate(PHRASES):
        n = len(ph)
        longest = max(len(p_) for p_ in PHRASES)
        x0 = W / 2 - (len(prompt) + longest) * CW / 2 + len(prompt) * CW  # same x for every phrase
        times, vals = [0.0], []
        # width timeline for this phrase
        state0 = n if i == 0 else 0
        vals.append(state0)
        for (pi, kind, a, b) in events:
            if pi != i:
                continue
            if kind == "type":
                for k in range(1, n + 1):
                    times.append(a + TYPE * k); vals.append(k)
            elif kind == "erase":
                for k in range(n - 1, -1, -1):
                    times.append(a + ERASE * (n - k)); vals.append(k)
        times.append(L); vals.append(vals[-1])
        # dedupe times monotonic
        tt, vv = [], []
        for a, b in zip(times, vals):
            if tt and a <= tt[-1]:
                a = tt[-1] + 1e-4
            tt.append(min(a, L)); vv.append(b)
        tt[-1] = L
        parts.append(
            f'<clipPath id="c{i}"><rect x="{num(x0)}" y="{y2-FS}" height="{FS+10}" width="{num(state0*CW)}">'
            f'<animate attributeName="width" dur="{L}s" repeatCount="indefinite" calcMode="discrete" '
            f'keyTimes="{";".join(kt(x/L) for x in tt)}" values="{";".join(num(v*CW) for v in vv)}"/></rect></clipPath>')
        bodies.append(
            f'<text x="{num(x0)}" y="{y2}" font-size="{FS}" font-weight="700" fill="{c["accent"]}" '
            f'textLength="{num(n*CW)}" lengthAdjust="spacingAndGlyphs" clip-path="url(#c{i})">{escape(ph)}</text>')
        # prompt for this phrase visible while it owns the line
        owns = [(a, b) for (pi, kind, a, b) in events if pi == i]
        start, end = min(a for a, _ in owns), max(b for _, b in owns)
        cursor_times.append((i, start, end, x0, tt, vv))

    parts.append("</defs>")
    parts.append(f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="12" fill="{c["win"]}" stroke="{c["line"]}"/>')
    # fixed identity line
    name_w = len(NAME) * 34 * 0.6
    sep = "  —  "
    t_w = len(sep + TITLE) * 20 * 0.6
    x = W / 2 - (name_w + t_w) / 2
    parts.append(f'<text x="{num(x)}" y="46" font-size="34" font-weight="700" fill="{c["text"]}" '
                 f'textLength="{num(name_w)}" lengthAdjust="spacingAndGlyphs">{escape(NAME)}</text>')
    parts.append(f'<text x="{num(x+name_w)}" y="46" font-size="20" font-weight="400" fill="{c["muted"]}" '
                 f'textLength="{num(t_w)}" lengthAdjust="spacingAndGlyphs" xml:space="preserve">{escape(sep+TITLE)}</text>')
    parts += bodies

    # prompt "> " and cursor follow the active phrase (discrete global timeline)
    ct, cx, px = [0.0], [], []
    segs = []
    for (i, s, e, x0, tt, vv) in cursor_times:
        for a, b in zip(tt, vv):
            if s - 1e-3 <= a <= e + GAP:
                segs.append((a, x0 + b * CW, x0 - len(prompt) * CW))
    segs.sort()
    first = cursor_times[0]
    cx_vals = [first[3] + len(PHRASES[0]) * CW]
    px_vals = [first[3] - len(prompt) * CW]
    for a, xx, pxx in segs:
        if a <= ct[-1]:
            cx_vals[-1], px_vals[-1] = xx, pxx
            continue
        ct.append(a); cx_vals.append(xx); px_vals.append(pxx)
    ct.append(L); cx_vals.append(cx_vals[-1]); px_vals.append(px_vals[-1])
    ktimes = ";".join(kt(x / L) for x in ct)
    parts.append(
        f'<text x="{num(px_vals[0])}" y="{y2}" font-size="{FS}" font-weight="700" fill="{c["chrome"]}" '
        f'textLength="{num(len(prompt.strip())*CW)}" lengthAdjust="spacingAndGlyphs">&gt;</text>')  # never moves
    parts.append(
        f'<rect x="{num(cx_vals[0]+2)}" y="{y2-FS+3}" width="{num(CW*.62)}" height="{FS}" fill="{c["accent"]}">'
        f'<animate attributeName="x" dur="{L}s" repeatCount="indefinite" calcMode="discrete" '
        f'keyTimes="{ktimes}" values="{";".join(num(v+2) for v in cx_vals)}"/>'
        f'<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;.55;.55;1" dur="1s" repeatCount="indefinite"/></rect>')
    parts.append("</svg>")
    svg = "".join(parts)
    return svg.replace("@@FONT@@", font_style(used_chars(svg)), 1), L


def main():
    out = ROOT / "assets/hero"
    out.mkdir(parents=True, exist_ok=True)
    for key, pal in (("A", "midnight"), ("B", "carbon"), ("C", "slate"), ("V1", "carbon"), ("V3", "ferrari")):
        for theme in ("dark", "light"):
            svg, L = build(pal, theme)
            p = out / f"typing-{key}-{theme}.svg"
            p.write_text(svg, encoding="utf-8")
            print(f"{p.relative_to(ROOT)}: {len(svg)/1024:.1f} KiB, loop {L}s")


if __name__ == "__main__":
    main()
