"""Generate the animated `profile.sh --live` hero for cookiecodespy.

Original implementation (no third-party generator code). Technique, in short:

1. The portrait is the owner's ASCII art: each character is one lit cell.
2. A dense portrait layer is drawn as banded SVG paths. When a phase starts
   the bands drift and fade while ~1.5k "traveller" particles, sitting exactly
   on portrait points, take over.
3. Travellers fly to the Omarchy logo, then to </>, then home. Assignments
   between figures use optimal transport (Hungarian algorithm) so every
   particle takes a short path and shapes morph instead of cross-fading.
4. Each traveller gets its own keyTimes offset (scan / sweep / radial waves)
   and spline easing, so motion reads organic rather than mechanical.
5. Everything is SMIL inside one SVG: it animates inside GitHub's <img>
   sandbox, needs no JavaScript, and its first frame is a complete static
   portrait for renderers that do not animate.

Usage: python scripts/hero/generate.py [--variant A|B|C|all] [--out DIR]
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist

sys.path.insert(0, str(Path(__file__).resolve().parent))
from figures import code_mask, omarchy_mask, sample_mask  # noqa: E402
from portrait import CELL_ASPECT, density_field, load_grid, raw_points  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261126
W, H = 1200, 660
from svgkit import FAMILY as MONO, font_style, used_chars  # noqa: E402

# --------------------------------------------------------------------------
# Identity rows: only facts already published in the owner's public README.
# --------------------------------------------------------------------------
ROWS = [
    ("Subject", "Tomás Sotz"),
    ("Role", "AI Systems · Technical Direction @ BlueBox"),
    ("Origin", "Santiago, Chile"),
    ("Education", "Ing. Civil Informática · U. San Sebastián"),
    ("OS", "Omarchy · Arch Linux · Hyprland"),
    ("Focus", "Agent systems · Applied AI · Security"),
    ("Core.Lang", "Python · TypeScript · JavaScript · Bash"),
    ("Core.Apps", "Next.js · Node.js · React"),
    ("Core.Data", "PostgreSQL · SQLite"),
    ("Core.Infra", "Docker · GitHub Actions · Linux"),
    ("Core.AI", "Ollama · local LLMs · multi-agent harnesses"),
    ("Doctrine", "Fail closed. Fail loudly."),
    ("Languages", "English · Español"),
    ("Grid.Web", "cookiecodespy.github.io"),
    ("Grid.LinkedIn", "/in/tomas-sotz-a38a11340"),
    ("Grid.GitHub", "cookiecodespy"),
]
STATUS_CYCLE = ["Building + Verifying + Shipping", "Running on Omarchy", "Making agents reliable"]

from palettes import PALETTES  # noqa: E402


@dataclass
class Variant:
    key: str
    name: str
    palette: str
    portrait_mode: str  # "dots" (jittered stipple) | "grid" (exact ASCII cells, CRT)
    info_mode: str  # "neofetch" | "session" | "hud"
    travellers: int = 1500
    loop: float = 21.0
    # (start, end) of each move phase; holds fill the gaps
    moves: tuple = ((7.6, 9.2), (13.0, 14.4), (18.0, 19.6))
    stagger: float = 0.5
    rings: bool = False
    height: int = 660
    left_w: int = 452
    exact: bool = False  # ascii mode: use the owner's portrait character for character
    notes: list[str] = field(default_factory=list)


VARIANTS = {
    "A": Variant("A", "LIVE TERMINAL", "midnight", "dots", "neofetch",
                 notes=["Closest to the reference", "Dithered dot portrait", "Neofetch rows"]),
    "B": Variant("B", "ASCII SOURCE", "carbon", "grid", "session",
                 notes=["Exact ASCII cells, CRT scanlines", "True black + mint", "Shell session panel"]),
    "C": Variant("C", "MISSION CONTROL", "slate", "dots", "hud", travellers=1700, rings=True,
                 notes=["HUD frame + rotating rings", "Steel cyan", "Project status telemetry"]),
    # V1 — the chosen combination: B's CRT grid + carbon palette, C's rings and
    # telemetry, A's neofetch block folded into the shell session.
    # V2 — characters only (no particles): portrait, Omarchy and </> drawn with the
    # owner's 14 ASCII characters; transitions are a terminal "decode" wave.
    "V2": Variant("V2", "ASCII SOURCE // CHARACTERS", "carbon", "ascii", "terminal",
                  rings=True, height=800, left_w=500,
                  notes=["Characters, not particles", "Decode transitions", "B base + C telemetry"]),
    # V3 — the owner's exact ASCII portrait (192x150, every character in place);
    # Omarchy and </> built from the same characters at the same resolution.
    "V3": Variant("V3", "ASCII SOURCE // EXACT", "ferrari", "ascii", "terminal",
                  rings=True, height=800, left_w=540, exact=True,
                  notes=["Exact 192x150 portrait", "Black/white + Ferrari red", "Decode transitions"]),
    # V4 — V3's exact characters, but the portrait breaks apart into its own
    # glyphs, which fly (optimal transport) to form Omarchy and </> and return.
    "V4": Variant("V4", "ASCII SOURCE // GLYPH FLOW", "ferrari", "glyphflow", "terminal",
                  travellers=1100, rings=True, height=800, left_w=540, exact=True,
                  notes=["Exact portrait", "Characters travel like particles", "Black/white + Ferrari red"]),
    "V1": Variant("V1", "ASCII SOURCE // COMBINED", "carbon", "grid", "terminal", travellers=1600,
                  rings=True, notes=["B base", "C rings + telemetry", "A identity block"]),
}


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def num(v: float) -> str:
    s = f"{v:.1f}"
    s = s.rstrip("0").rstrip(".") if "." in s else s
    return "0" if s in ("-0", "") else s


def kt(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return s or "0"


def text_len(s: str, size: float) -> float:
    return len(s) * size * 0.6


def T(x, y, s, size, fill, anchor="start", weight=400, extra="", fixed=True, opacity=None):
    tl = f' textLength="{num(text_len(s, size))}" lengthAdjust="spacingAndGlyphs"' if fixed else ""
    op = f' opacity="{opacity}"' if opacity is not None else ""
    return (f'<text x="{num(x)}" y="{num(y)}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}"{tl}{op}{extra}>{escape(s)}</text>')


def transport(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    r, c = linear_sum_assignment(cdist(src, dst, "sqeuclidean"))
    out = np.empty_like(dst)
    out[r] = dst[c]
    return out


def fit(points: np.ndarray, box) -> np.ndarray:
    x, y, w, h = box
    lo, hi = points.min(0), points.max(0)
    span = np.maximum(hi - lo, 1e-6)
    s = min(w / span[0], h / span[1])
    return (points - lo) * s + np.array([x + (w - span[0] * s) / 2, y + (h - span[1] * s) / 2])


def dot_runs(points: np.ndarray, size: float) -> str:
    """Compact path: one tiny horizontal stroke per point, relative moves."""
    if not len(points):
        return ""
    q = np.round(points * 10).astype(int)
    order = np.lexsort((q[:, 0], q[:, 1]))
    q = q[order]
    parts = [f"M{num(q[0,0]/10)} {num(q[0,1]/10)}h{num(size)}"]
    px, py = q[0, 0] + int(size * 10), q[0, 1]
    for x, y in q[1:]:
        parts.append(f"m{num((x-px)/10)} {num((y-py)/10)}h{num(size)}")
        px, py = x + int(size * 10), y
    return "".join(parts).replace(" -", "-")


# --------------------------------------------------------------------------
# geometry for the three figures
# --------------------------------------------------------------------------
def build_points(v: Variant, vis_box, rng):
    grid = load_grid()
    raw = raw_points(grid)
    jamp = 0.0 if v.portrait_mode == "grid" else 1.0
    jitter = jamp * np.column_stack((rng.uniform(-.28, .28, len(raw)),
                                     rng.uniform(-.3, .3, len(raw)) * CELL_ASPECT)).astype(np.float32)
    pts_cells = raw + jitter
    F = density_field(grid, scale=2, blur=2.5)
    ys = np.clip((raw[:, 1] * 2).astype(int), 0, F.shape[0] - 1)
    xs = np.clip((raw[:, 0] * 2).astype(int), 0, F.shape[1] - 1)
    is_core = F[ys, xs] >= 0.22

    # Tone: ink coverage of each character cell, measured on the owner's PNG
    # render (2880x3600 = 192x150 cells of 15x24 px). Glyphs carry the shading.
    from PIL import Image as _I
    png = np.asarray(_I.open(ROOT / "assets/portraits/ascii-original.png").convert("L"), np.float32)
    ink_grid = png.reshape(150, 24, 192, 15).mean(axis=(1, 3))
    ink_grid /= np.percentile(ink_grid[ink_grid > 0], 99)
    cols = np.clip((raw[:, 0] - .5).round().astype(int), 0, 191)
    rws = np.clip((raw[:, 1] / CELL_ASPECT - .5).round().astype(int), 0, 149)
    ink = np.clip(ink_grid[rws, cols], 0, 1)
    portrait = fit(pts_cells, vis_box)
    # Character cell geometry in output px (for glyph mode)
    lo, hi = pts_cells.min(0), pts_cells.max(0)
    scale = min(vis_box[2] / (hi - lo)[0], vis_box[3] / (hi - lo)[1])

    cx, cy = vis_box[0] + vis_box[2] / 2, vis_box[1] + vis_box[3] / 2
    logo_size = min(vis_box[2], vis_box[3]) * 0.86
    n = v.travellers

    def place_mask(mask):
        p = sample_mask(mask, n, rng) * (logo_size / mask.shape[0])
        return p + np.array([cx - logo_size / 2, cy - logo_size / 2])

    om_m, code_m = omarchy_mask(600), code_mask(600)
    om = place_mask(om_m)
    code = place_mask(code_m)

    def dense(mask, spacing=2.3):
        k = logo_size / mask.shape[0]
        ys, xs = np.nonzero(mask[:: max(1, int(spacing / k)), :: max(1, int(spacing / k))])
        stepm = max(1, int(spacing / k))
        p = np.column_stack((xs * stepm, ys * stepm)).astype(np.float32) * k
        p += rng.uniform(-.35, .35, p.shape)
        return p + np.array([cx - logo_size / 2, cy - logo_size / 2])
    # travellers start on core portrait points (spread evenly)
    core_idx = np.nonzero(is_core)[0]
    src = portrait[rng.choice(core_idx, n, replace=len(core_idx) < n)]
    om = transport(src, om)
    code = transport(om, code)
    return dict(grid=grid, raw=raw, portrait=portrait, is_core=is_core, src=src, om=om,
                code=code, cell_scale=scale, origin=lo, ink=ink, om_dense=dense(om_m), code_dense=dense(code_m))


# --------------------------------------------------------------------------
# SVG pieces
# --------------------------------------------------------------------------
def visual_layer(v: Variant, P, c, vis_box) -> list[str]:
    L = v.loop
    (m1a, m1b), (m2a, m2b), (m3a, m3b) = v.moves
    out: list[str] = []
    cx, cy = vis_box[0] + vis_box[2] / 2, vis_box[1] + vis_box[3] / 2
    rng = np.random.default_rng(SEED + 7)

    # ---- dense portrait (bands drift + fade) ----
    fade_out_end = m1a + 0.55
    back_start, back_end = m3b + 0.15, min(L - 0.05, m3b + 0.95)
    times = [0, m1a, fade_out_end, back_start, back_end, L]
    keyt = ";".join(kt(t / L) for t in times)
    op_vals = "1;1;0;0;1;1"

    def band_anim(dx, dy):
        return (f'<animateTransform attributeName="transform" type="translate" dur="{L}s" '
                f'repeatCount="indefinite" keyTimes="{keyt}" calcMode="spline" '
                f'keySplines="0 0 1 1;.5 0 .9 .6;0 0 1 1;.1 .4 .4 1;0 0 1 1" '
                f'values="0 0;0 0;{num(dx)} {num(dy)};{num(dx*.35)} {num(dy*.35)};0 0;0 0"/>'
                f'<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" '
                f'keyTimes="{keyt}" values="{op_vals}"/>')

    om_c = P["om"].mean(0)
    if v.portrait_mode in ("dots", "grid"):
        cs = 1.75 if v.portrait_mode == "grid" else 1.35
        sw = 1.25 if v.portrait_mode == "grid" else cs
        for layer, mask, color, op, size, nb in (("core", P["is_core"], c["dot"], 1, cs, 40),
                                                  ("rain", ~P["is_core"], c["rain"], .38, cs * .9, 10)):
            pts = P["portrait"][mask]
            inks = P["ink"][mask]
            # four halftone sizes by ink; dots narrower than the cell keep the grid visible
            levels = ((0, .25, .7), (.25, .5, 1.15), (.5, .75, 1.6), (.75, 1.01, 2.05)) \
                if v.portrait_mode == "grid" else ((0, 1.01, sw),)
            for lo_i, hi_i, wdt in levels:
                sel = (inks >= lo_i) & (inks < hi_i)
                lp = pts[sel]
                if not len(lp):
                    continue
                band = rng.integers(0, max(4, nb // len(levels)), len(lp))
                out.append(f'<g stroke="{color}" stroke-width="{wdt}" opacity="{op}" fill="none">')
                for b in np.unique(band):
                    bp = lp[band == b]
                    d = (om_c - bp.mean(0)) * 0.16 + rng.normal(0, 5, 2)
                    out.append(f'<path d="{dot_runs(bp, min(size, wdt))}">{band_anim(*d)}</path>')
                out.append("</g>")

    # ---- travellers ----
    src, om, code = P["src"], P["om"], P["code"]
    n = len(src)
    st = v.stagger

    def norm(a):
        return (a - a.min()) / max(np.ptp(a), 1e-6)

    d1 = norm(src[:, 1]) * st                       # top-to-bottom scan out of the portrait
    d2 = norm(om[:, 0]) * st                        # left-to-right sweep into </>
    d3 = norm(np.hypot(code[:, 0] - cx, code[:, 1] - cy)) * st  # radial reassembly
    hold, ease = "0 0 1 1", ".65 0 .35 1"
    splines = ";".join([hold, ease, hold, ease, hold, ease, hold])
    grp_t = [0, m1a - .02, m1a + .12, back_start + .1, back_end - .05, L]
    out.append(f'<g stroke="{c["dot"]}" stroke-width="1.6" fill="none" opacity="0">'
               f'<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" '
               f'keyTimes="{";".join(kt(t/L) for t in grp_t)}" values="0;0;1;1;0;0"/>')
    for i in range(n):
        ts = [0, m1a + d1[i], m1b + d1[i], m2a + d2[i], m2b + d2[i], m3a + d3[i], m3b + d3[i], L]
        vals = [src[i], src[i], om[i], om[i], code[i], code[i], src[i], src[i]]
        out.append(
            '<path d="M-.8 0h1.6"><animateTransform attributeName="transform" type="translate" '
            f'dur="{L}s" repeatCount="indefinite" calcMode="spline" keySplines="{splines}" '
            f'keyTimes="{";".join(kt(t/L) for t in ts)}" '
            f'values="{";".join(num(p[0])+" "+num(p[1]) for p in vals)}"/></path>')
    out.append("</g>")

    # ---- crisp logo layers: fade in once travellers have landed ----
    for pts, (a, b) in ((P["om_dense"], (m1b + st, m2a)), (P["code_dense"], (m2b + st, m3a))):
        ts = [0, a - .05, a + .45, b - .05, b + .2, L]
        out.append(f'<path d="{dot_runs(pts, 1.25)}" stroke="{c["dot"]}" stroke-width="1.25" fill="none" opacity="0">'
                   f'<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" '
                   f'keyTimes="{";".join(kt(t/L) for t in ts)}" values="0;0;.9;.9;0;0"/></path>')

    # ---- scanline sweep over the portrait at the start of each loop ----
    x, y, w, h = vis_box
    out.append(f'<rect x="{num(x)}" y="{num(y)}" width="{num(w)}" height="2" fill="{c["accent"]}" opacity="0">'
               f'<animate attributeName="y" dur="{L}s" repeatCount="indefinite" '
               f'keyTimes="0;{kt(.3/L)};{kt(2.6/L)};1" values="{num(y)};{num(y)};{num(y+h)};{num(y+h)}"/>'
               f'<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" '
               f'keyTimes="0;{kt(.3/L)};{kt(.5/L)};{kt(2.4/L)};{kt(2.6/L)};1" values="0;0;.55;.55;0;0"/></rect>')
    return out


def ascii_layer(v: Variant, c, vis_box) -> list[str]:
    """Three character figures that swap chunk-by-chunk through two scramble frames."""
    from ascii_art import CELL_ASPECT as CA, figures

    x, y, w, h = vis_box
    if v.exact:
        cols, rows = 192, 150
        cw = min(w / cols, h / (rows * CA))
        ch = cw * CA
    else:
        cols = 92
        cw = w / cols
        ch = cw * CA
        rows = int(h // ch)
    oy = y + (h - rows * ch) / 2
    x = x + (w - cols * cw) / 2
    grids = figures(cols, rows, exact=v.exact)  # portrait, omarchy, code, scramble1, scramble2
    fs = cw / 0.6
    L = v.loop
    starts = [m[0] for m in v.moves]  # transition start times
    CH = 64 if v.exact else 16  # chunk width in cells
    nch = (cols + CH - 1) // CH
    rng = np.random.default_rng(SEED + 11)
    # per-chunk delay for each transition: wave + jitter (0..~1.3 s)
    rr, kk = np.meshgrid(np.arange(rows), np.arange(nch), indexing="ij")
    dist = np.hypot((kk + .5) / nch - .5, (rr + .5) / rows - .5)
    waves = [rr / rows, kk / max(nch - 1, 1), dist / dist.max()]
    delays = [wv * 1.0 + rng.uniform(0, .3, rr.shape) for wv in waves]
    STEP = .11  # duration of each scramble frame

    out = [f'<g fill="{c["dot"]}" font-size="{num(fs)}" font-weight="400" style="white-space:pre">']
    for layer, g in enumerate(grids):
        for r in range(rows):
            ty = oy + r * ch + ch * 0.78
            for k in range(nch):
                seg = "".join(g[r, k * CH:(k + 1) * CH])
                if not seg.strip():
                    continue
                lead = len(seg) - len(seg.lstrip(" "))
                seg = seg.strip(" ")
                d = [dl[r, k] for dl in delays]
                t = [starts[i] + d[i] for i in range(3)]
                if layer == 0:      # portrait: on, off at t0, back on after t2
                    first, ev = "1", [(t[0], "0"), (t[2] + 2 * STEP, "1")]
                elif layer == 1:    # omarchy
                    first, ev = "0", [(t[0] + 2 * STEP, "1"), (t[1], "0")]
                elif layer == 2:    # </>
                    first, ev = "0", [(t[1] + 2 * STEP, "1"), (t[2], "0")]
                else:               # scramble frames
                    off = 0 if layer == 3 else STEP
                    first, ev = "0", []
                    for ti in t:
                        ev += [(ti + off, "1"), (ti + off + STEP, "0")]
                kt_ = ["0"] + [kt(a / L) for a, _ in ev]
                vs = [first] + [b for _, b in ev]
                xx = x + (k * CH + lead) * cw
                op = "" if first == "1" else ' opacity="0"'
                out.append(f'<text x="{num(xx)}" y="{num(ty)}" textLength="{num(len(seg)*cw)}" '
                           f'lengthAdjust="spacing"{op}>{escape(seg).replace(" ", "\u00a0")}'
                           f'<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" '
                           f'calcMode="discrete" keyTimes="{";".join(kt_)}" values="{";".join(vs)}"/></text>')
    out.append("</g>")
    # faint CRT scanlines
    out.append(f'<path d="{"".join(f"M{num(x-12)} {num(yy)}h{num(w+24)}" for yy in np.arange(y-8, y+h+8, 3))}" '
               f'stroke="{c["win"]}" stroke-width="1" opacity=".35"/>')
    return out


def glyph_flow_layer(v: Variant, c, vis_box) -> list[str]:
    """Exact ASCII portrait whose own characters travel to form Omarchy and </>."""
    from ascii_art import CELL_ASPECT as CA, figures

    x, y, w, h = vis_box
    cols, rows = 192, 150
    cw = min(w / cols, h / (rows * CA))
    ch = cw * CA
    x0 = x + (w - cols * cw) / 2
    oy = y + (h - rows * ch) / 2
    fs = cw / 0.6
    port, omg, codeg, _, _ = figures(cols, rows, exact=True)
    L = v.loop
    (m1a, m1b), (m2a, m2b), (m3a, m3b) = v.moves
    st = v.stagger
    rng = np.random.default_rng(SEED + 21)
    cx, cy = x + w / 2, y + h / 2

    def cell_xy(r, k):
        return np.column_stack((x0 + k * cw, oy + r * ch + ch * .78)).astype(np.float32)

    def row_texts(g, rr):
        out = []
        for r in rr:
            line = "".join(g[r]).rstrip()
            lead = len(line) - len(line.lstrip(" "))
            seg = line.strip(" ")
            if not seg:
                continue
            out.append(f'<text x="{num(x0 + lead*cw)}" y="{num(oy + r*ch + ch*.78)}" '
                       f'textLength="{num(len(seg)*cw)}" lengthAdjust="spacing">'
                       f'{escape(seg).replace(" ", chr(160))}</text>')
        return "".join(out)

    out = [f'<g fill="{c["dot"]}" font-size="{num(fs)}" font-weight="700">']
    # ---- exact portrait in row bands: drift toward Omarchy + fade, return at the end ----
    back_start, back_end = m3b + st + .1, min(L - .05, m3b + st + .9)
    times = [0, m1a, m1a + .55, back_start, back_end, L]
    keyt = ";".join(kt(t / L) for t in times)
    om_r, om_k = np.nonzero(omg != " ")
    om_c = np.array([x0 + om_k.mean() * cw, oy + om_r.mean() * ch])
    BAND = 6
    for b0 in range(0, rows, BAND):
        body = row_texts(port, range(b0, min(rows, b0 + BAND)))
        if not body:
            continue
        mid = np.array([cx, oy + (b0 + BAND / 2) * ch])
        d = (om_c - mid) * .16 + rng.normal(0, 5, 2)
        out.append(
            f'<g>{body}<animateTransform attributeName="transform" type="translate" dur="{L}s" '
            f'repeatCount="indefinite" keyTimes="{keyt}" calcMode="spline" '
            f'keySplines="0 0 1 1;.5 0 .9 .6;0 0 1 1;.1 .4 .4 1;0 0 1 1" '
            f'values="0 0;0 0;{num(d[0])} {num(d[1])};{num(d[0]*.35)} {num(d[1]*.35)};0 0;0 0"/>'
            f'<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" keyTimes="{keyt}" '
            f'values="1;1;0;0;1;1"/></g>')

    # ---- crisp character logos once the travellers have landed ----
    for g, (a, b) in ((omg, (m1b + st, m2a)), (codeg, (m2b + st, m3a))):
        ts = [0, a - .05, a + .45, b - .05, b + .2, L]
        out.append(f'<g opacity="0">{row_texts(g, range(rows))}'
                   f'<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" '
                   f'keyTimes="{";".join(kt(t/L) for t in ts)}" values="0;0;1;1;0;0"/></g>')

    # ---- travellers: the portrait's own characters ----
    pr, pk = np.nonzero(port != " ")
    # prefer the figure over the background rain: weight by local density
    dens = np.zeros(port.shape, np.float32)
    dens[pr, pk] = 1
    from scipy.ndimage import uniform_filter
    loc = uniform_filter(dens, size=7)[pr, pk]
    n = min(v.travellers, len(pr))
    pick = rng.choice(len(pr), n, replace=False, p=loc / loc.sum())
    src = cell_xy(pr[pick], pk[pick])
    glyphs = port[pr[pick], pk[pick]]

    def targets(g):
        r_, k_ = np.nonzero(g != " ")
        core = uniform_filter((g != " ").astype(np.float32), size=3)[r_, k_] > .4  # skip background rain
        r_, k_ = r_[core], k_[core]
        idx = rng.choice(len(r_), n, replace=len(r_) < n)
        return cell_xy(r_[idx], k_[idx]) + rng.uniform(-.3, .3, (n, 2)).astype(np.float32)

    om = transport(src, targets(omg))
    code = transport(om, targets(codeg))

    def norm(a):
        return (a - a.min()) / max(np.ptp(a), 1e-6)

    d1 = norm(src[:, 1]) * st
    d2 = norm(om[:, 0]) * st
    d3 = norm(np.hypot(code[:, 0] - cx, code[:, 1] - cy)) * st
    hold, ease = "0 0 1 1", ".65 0 .35 1"
    splines = ";".join([hold, ease, hold, ease, hold, ease, hold])
    grp_t = [0, m1a - .02, m1a + .12, back_start + .1, back_end - .05, L]
    out.append(f'<g opacity="0"><animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" '
               f'keyTimes="{";".join(kt(t/L) for t in grp_t)}" values="0;0;1;1;0;0"/>')
    for i in range(n):
        ts = [0, m1a + d1[i], m1b + d1[i], m2a + d2[i], m2b + d2[i], m3a + d3[i], m3b + d3[i], L]
        vals = [src[i], src[i], om[i], om[i], code[i], code[i], src[i], src[i]]
        out.append(
            f'<text>{escape(glyphs[i])}<animateTransform attributeName="transform" type="translate" '
            f'dur="{L}s" repeatCount="indefinite" calcMode="spline" keySplines="{splines}" '
            f'keyTimes="{";".join(f"{t/L:.3f}".rstrip("0").rstrip(".") for t in ts)}" '
            f'values="{";".join(f"{p[0]:.0f} {p[1]:.0f}" for p in vals)}"/></text>')
    out.append("</g></g>")
    return out


def phase_indicator(v: Variant, c, x, y, w) -> list[str]:
    """01 PORTRAIT · 02 OMARCHY · 03 </>, the live phase lit in accent."""
    L = v.loop
    (m1a, m1b), (m2a, m2b), (m3a, m3b) = v.moves
    windows = [[(0, m1a + .4), (m3b, L)], [(m1a + .4, m2a + .4)], [(m2a + .4, m3a + .4)]]
    labels = ["01 PORTRAIT", "02 OMARCHY", "03 </>"]
    out = []
    seg = w / 3
    for i, (lab, win) in enumerate(zip(labels, windows)):
        tx = x + i * seg
        # opacity timeline: on inside windows
        pts = []
        for a, b in win:
            pts += [(a, 1), (b, 1)]
        pts.sort()
        times, vals = [0.0], ["1" if win[0][0] == 0 else ".28"]
        for a, b in win:
            if a > 0:
                times += [a - .01, a]
                vals += [".28", "1"]
            if b < L:
                times += [b, b + .01]
                vals += ["1", ".28"]
        if times[-1] < L:
            times.append(L)
            vals.append(vals[-1])
        anim = (f'<animate attributeName="opacity" dur="{L}s" repeatCount="indefinite" calcMode="linear" '
                f'keyTimes="{";".join(kt(t/L) for t in times)}" values="{";".join(vals)}"/>')
        out.append(f'<g opacity="{vals[0]}">'
                   f'<rect x="{num(tx)}" y="{num(y-11)}" width="7" height="7" rx="1" fill="{c["accent"]}"/>'
                   f'{T(tx+13, y-3, lab, 10.5, c["text"], weight=600)}{anim}</g>')
    return out


def info_neofetch(v, c, box, rows=None) -> list[str]:
    x, y, w, h = box
    out = []
    size = 13.5
    step = 26.6 if rows is None else 24.5
    ty = y + 66
    for i, (k, val) in enumerate(rows or ROWS):
        ry = ty + i * step
        out.append(T(x + 22, ry, k, size, c["muted"]))
        vw = text_len(val, size)
        vx = x + w - 22
        color = c["accent"] if k == "Doctrine" else c["text"]
        out.append(T(vx, ry, val, size, color, anchor="end", weight=600 if k in ("Subject", "Doctrine") else 400))
        lx1 = x + 22 + text_len(k, size) + 10
        lx2 = vx - vw - 10
        if lx2 > lx1:
            d = "".join(f"M{num(xx)} {num(ry-4)}h1.2" for xx in np.arange(lx1, lx2, 6))
            out.append(f'<path d="{d}" stroke="{c["line"]}" stroke-width="1.2"/>')
    return out


def info_session(v, c, box) -> list[str]:
    """A shell session: prompt lines + fastfetch-like key/value block."""
    x, y, w, h = box
    out = []
    size = 13.5
    ty = y + 64
    prompt = "tomas@omarchy"
    out.append(T(x + 22, ty, prompt, size, c["accent"], weight=700) +
               T(x + 22 + text_len(prompt, size), ty, ":~$ ", size, c["muted"]) +
               T(x + 22 + text_len(prompt + ":~$ ", size), ty, "fastfetch --profile", size, c["text"]))
    ty += 30
    for i, (k, val) in enumerate(ROWS):
        ry = ty + i * 23.2
        key = f"{k.lower():<14}"
        out.append(T(x + 22, ry, key, size, c["chrome"], weight=600, fixed=False,
                     extra=' xml:space="preserve"'))
        out.append(T(x + 22 + text_len(key, size), ry, val, size,
                     c["accent"] if k == "Doctrine" else c["text"]))
    ry = ty + len(ROWS) * 23.2 + 8
    out.append(T(x + 22, ry, prompt, size, c["accent"], weight=700) +
               T(x + 22 + text_len(prompt, size), ry, ":~$ ", size, c["muted"]))
    cx = x + 22 + text_len(prompt + ":~$ ", size)
    out.append(f'<rect x="{num(cx)}" y="{num(ry-12)}" width="8" height="15" fill="{c["accent"]}">'
               '<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;.5;.5;1" dur="1.1s" '
               'repeatCount="indefinite"/></rect>')
    return out


TERM_ROWS = [
    ("subject", "Tomás Sotz"),
    ("role", "Lead AI & automation builder @ BlueBox"),
    ("origin", "Santiago, Chile  ·  EN / ES"),
    ("education", "Ing. Civil Informática · U. San Sebastián"),
    ("os", "Omarchy · Arch Linux · Hyprland"),
    ("focus", "Agent systems · Applied AI · Security"),
    ("core.lang", "Python · TypeScript · JavaScript · Bash"),
    ("core.stack", "Next.js · React · PostgreSQL · Docker"),
    ("core.ai", "Claude Code · Codex · Ollama · local LLMs"),
    ("doctrine", "Fail closed. Fail loudly."),
]
TERM_ROWS_EXTRA = [
    ("grid.web", "cookiecodespy.github.io"),
    ("grid.linkedin", "/in/tomas-sotz-a38a11340"),
    ("grid.github", "cookiecodespy"),
]
SERVICES = [
    ("agentos", "multi-agent kernel", "14/14 acceptance checks"),
    ("donna", "local AI · containment", "boundary fails closed"),
    ("nlp-pipeline", "reproducible NLP", "CI · tests · MIT"),
    ("lifeos", "offline-first PWA", "CSP, no unsafe-eval"),
]


def _prompt(x, y, cmd, c, size=13.5):
    p = "tomas@omarchy"
    return (T(x, y, p, size, c["accent"], weight=700) +
            T(x + text_len(p, size), y, ":~$ ", size, c["muted"]) +
            (T(x + text_len(p + ":~$ ", size), y, cmd, size, c["text"]) if cmd else ""))


def info_terminal(v, c, box) -> list[str]:
    """fastfetch identity block + a services table, then a live cursor."""
    x, y, w, h = box
    size = 13.2
    X = x + 22
    out = [_prompt(X, y + 62, "fastfetch --profile", c)]
    ty = y + 88
    tall = h > 600
    rows = TERM_ROWS + (TERM_ROWS_EXTRA if tall else [])
    step = 24 if tall else 21
    for i, (k, val) in enumerate(rows):
        ry = ty + i * step
        out.append(T(X, ry, k, size, c["chrome"], weight=700))
        out.append(T(X + 118, ry, val, size, c["accent"] if k == "doctrine" else c["text"],
                     weight=700 if k in ("subject", "doctrine") else 400))
    ty = ty + len(rows) * step + 16
    out.append(_prompt(X, ty, "systemctl --user list-units 'systems@*'", c))
    ty += 26
    sstep = 26 if tall else 22
    for i, (name, sub, ev) in enumerate(SERVICES):
        ry = ty + i * sstep
        out.append(f'<circle cx="{num(X+4)}" cy="{num(ry-4.5)}" r="3.6" fill="{c["ok"]}">'
                   f'<animate attributeName="opacity" values="1;.3;1" dur="{2+i*.45:.2f}s" repeatCount="indefinite"/></circle>')
        out.append(T(X + 16, ry, name, size, c["text"], weight=700))
        out.append(T(X + 140, ry, sub, 12, c["muted"]))
        out.append(T(x + w - 22, ry, ev, 12, c["accent"], anchor="end"))
    ry = ty + len(SERVICES) * sstep + 14
    out.append(_prompt(X, ry, None, c))
    cx = X + text_len("tomas@omarchy:~$ ", 13.5)
    out.append(f'<rect x="{num(cx)}" y="{num(ry-12)}" width="8" height="15" fill="{c["accent"]}">'
               '<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;.5;.5;1" dur="1.1s" '
               'repeatCount="indefinite"/></rect>')
    return out


PROJECTS = [
    ("AgentOS", "multi-agent orchestration", "14/14 acceptance checks"),
    ("DONNA", "local AI · fail-closed boundary", "containment audited"),
    ("NLP Pipeline", "reproducible Spanish NLP", "CI · tests · MIT"),
    ("LifeOS", "offline-first PWA", "CSP without unsafe-eval"),
]


def info_hud(v, c, box) -> list[str]:
    x, y, w, h = box
    hud_rows = [r for r in ROWS if r[0] in ("Subject","Role","Origin","Education","OS","Focus","Core.Lang","Core.AI","Doctrine")]
    out = info_neofetch(v, c, box, hud_rows)
    size = 12
    ty = y + 66 + 9 * 24.5 + 14
    out.append(f'<path d="M{num(x+22)} {num(ty-14)}H{num(x+w-22)}" stroke="{c["line"]}"/>')
    out.append(T(x + 22, ty + 4, "PROJECT.TELEMETRY", 11, c["chrome"], weight=700))
    for i, (name, sub, ev) in enumerate(PROJECTS):
        ry = ty + 30 + i * 30
        out.append(f'<circle cx="{num(x+28)}" cy="{num(ry-4)}" r="3.5" fill="{c["ok"]}">'
                   f'<animate attributeName="opacity" values="1;.35;1" dur="{2.2+i*.4}s" repeatCount="indefinite"/></circle>')
        out.append(T(x + 42, ry, name, 13.5, c["text"], weight=700))
        out.append(T(x + 150, ry, sub, size, c["muted"]))
        out.append(T(x + w - 22, ry, ev, size, c["accent"], anchor="end"))
        # thin progress line that sweeps
        out.append(f'<rect x="{num(x+42)}" y="{num(ry+7)}" width="0" height="1.5" fill="{c["chrome"]}" opacity=".7">'
                   f'<animate attributeName="width" values="0;{num(w-64)};{num(w-64)}" keyTimes="0;.6;1" '
                   f'dur="{5+i}s" repeatCount="indefinite"/></rect>')
    return out


def render(v: Variant, theme: str) -> str:
    c = PALETTES[v.palette][theme]
    rng = np.random.default_rng(SEED)
    L = v.loop

    H = v.height
    left = (34, 74, v.left_w, H - 110)
    right = (34 + v.left_w + 18, 74, W - 34 - (34 + v.left_w + 18), H - 110)
    vis_box = (left[0] + 26, left[1] + 44, left[2] - 52, left[3] - 98)
    P = None if v.portrait_mode in ("ascii", "glyphflow") else build_points(v, vis_box, rng)

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'role="img" aria-labelledby="t d" font-family="{MONO}">',
         "<title id=\"t\">Tomás Sotz — profile.sh --live</title>",
         '<desc id="d">Animated terminal profile: Tomás\'s ASCII portrait breaks into its own characters, which '
         'fly to form the Omarchy logo and a code symbol, next to a fastfetch-style system panel.</desc>',
         "<defs>", "@@FONT@@",
         f'<filter id="sh" x="-10%" y="-10%" width="120%" height="130%"><feDropShadow dx="0" dy="14" '
         f'stdDeviation="18" flood-color="{c["shadow"]}" flood-opacity=".35"/></filter>',
         f'<filter id="gl" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="2.4"/></filter>',
         f'<clipPath id="vc"><rect x="{left[0]+12}" y="{left[1]+34}" width="{left[2]-24}" height="{left[3]-80}" rx="4"/></clipPath>',
         "</defs>",
         f'<rect width="{W}" height="{H}" rx="18" fill="{c["bg"]}"/>',
         f'<rect x="12" y="12" width="{W-24}" height="{H-24}" rx="14" fill="{c["win"]}" '
         f'stroke="{c["line"]}" filter="url(#sh)"/>',
         '<circle cx="38" cy="40" r="6" fill="#FF5F57"/><circle cx="59" cy="40" r="6" fill="#FEBC2E"/>'
         '<circle cx="80" cy="40" r="6" fill="#28C840"/>',
         T(W / 2, 44, "tomas@omarchy: ~/profile.sh --live", 12, c["muted"], anchor="middle"),
         f'<path d="M12 62H{W-12}" stroke="{c["line"]}"/>']

    # panels
    for (x, y, w, h) in (left, right):
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{c["panel"]}" stroke="{c["line"]}"/>')
        o.append(f'<path d="M{x} {y+32}H{x+w}" stroke="{c["line"]}"/>')
        o.append(f'<path d="M{x} {y+h-34}H{x+w}" stroke="{c["line"]}"/>')

    # left header/footer
    x, y, w, h = left
    o.append(T(x + 16, y + 21, "VISUAL.MAP", 12, c["chrome"], weight=700))
    o.append(T(x + w - 16, y + 21, ("192×150 · $&4569AEFGOPSU" if v.exact else "ASCII · $&4569AEFGOPSU")
               if v.portrait_mode in ("ascii", "glyphflow") else "192×150 · 1-BIT",
               10.5, c["muted"], anchor="end"))
    # corner brackets
    bx, by, bw, bh = vis_box[0] - 10, vis_box[1] - 8, vis_box[2] + 20, vis_box[3] + 16
    k = 12
    o.append(f'<path d="M{bx} {by+k}V{by}H{bx+k}M{bx+bw-k} {by}H{bx+bw}V{by+k}M{bx+bw} {by+bh-k}V{by+bh}H{bx+bw-k}'
             f'M{bx+k} {by+bh}H{bx}V{by+bh-k}" stroke="{c["chrome"]}" stroke-width="1.5" fill="none" opacity=".8"/>')
    if v.rings:
        # rotating HUD rings behind the figure
        cx, cy = vis_box[0] + vis_box[2] / 2, vis_box[1] + vis_box[3] / 2
        for r, dash, dur, op in ((198, "2 10", 60, .25), (176, "40 14 6 14", 90, .18)):
            o.append(f'<circle cx="{num(cx)}" cy="{num(cy)}" r="{r}" fill="none" stroke="{c["chrome"]}" '
                     f'stroke-dasharray="{dash}" opacity="{op}"><animateTransform attributeName="transform" '
                     f'type="rotate" from="0 {num(cx)} {num(cy)}" to="{360 if r > 180 else -360} {num(cx)} {num(cy)}" '
                     f'dur="{dur}s" repeatCount="indefinite"/></circle>')
    o.append('<g clip-path="url(#vc)">')
    if v.portrait_mode == "ascii":
        o += ascii_layer(v, c, vis_box)
    elif v.portrait_mode == "glyphflow":
        o += glyph_flow_layer(v, c, vis_box)
    else:
        o += visual_layer(v, P, c, vis_box)
    if v.portrait_mode == "grid":
        vx, vy, vw, vh = vis_box
        o.append(f'<path d="{"".join(f"M{num(vx-12)} {num(yy)}h{num(vw+24)}" for yy in np.arange(vy-8, vy+vh+8, 3))}" '
                 f'stroke="{c["win"]}" stroke-width="1" opacity=".55"/>')
    o.append("</g>")
    o += phase_indicator(v, c, x + 16, y + h - 11, w - 32)

    # right header/footer
    x, y, w, h = right
    o.append(T(x + 16, y + 21, "SYSTEM.INFO", 12, c["chrome"], weight=700))
    o.append(f'<circle cx="{x+w-170}" cy="{y+17}" r="4" fill="{c["live"]}">'
             '<animate attributeName="opacity" values="1;.25;1" dur="1.6s" repeatCount="indefinite"/></circle>')
    o.append(T(x + w - 160, y + 21, "LIVE", 10.5, c["live"], weight=700))
    o.append(f'<rect x="{x+w-122}" y="{y+7}" width="108" height="20" rx="10" fill="{c["chrome"]}" opacity=".14"/>')
    o.append(T(x + w - 68, y + 21, "@cookiecodespy", 10.5, c["accent"], anchor="middle", weight=600))
    if v.info_mode == "neofetch":
        o += info_neofetch(v, c, right)
    elif v.info_mode == "session":
        o += info_session(v, c, right)
    elif v.info_mode == "terminal":
        o += info_terminal(v, c, right)
    else:
        o += info_hud(v, c, right)
    o.append(f'<circle cx="{x+20}" cy="{y+h-17}" r="3.5" fill="{c["ok"]}"/>')
    o.append(T(x + 30, y + h - 13, "ALL SYSTEMS NOMINAL", 10.5, c["ok"], weight=700))
    o.append(T(x + w - 16, y + h - 13, "SANTIAGO, CL", 10.5, c["muted"], anchor="end"))
    o.append("</svg>")
    svg = "".join(o)
    return svg.replace("@@FONT@@", font_style(used_chars(svg)), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="all")
    ap.add_argument("--out", default=str(ROOT / "assets/hero"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    keys = list(VARIANTS) if a.variant == "all" else [a.variant]
    for k in keys:
        for theme in ("dark", "light"):
            svg = render(VARIANTS[k], theme)
            p = out / f"hero-{k}-{theme}.svg"
            p.write_text(svg, encoding="utf-8")
            print(f"{p.relative_to(ROOT) if p.is_relative_to(ROOT) else p}: {len(svg.encode())/1024:.0f} KiB")


if __name__ == "__main__":
    main()
