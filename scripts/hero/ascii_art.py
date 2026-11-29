"""Character-based figures for the ASCII hero (no particles).

Everything is drawn with the same 14 characters the owner's ASCII portrait
uses ($&4569AEFGOPSU). Tone comes from two things, exactly like the original:
whether a cell holds a character at all (error-diffusion dither) and how much
ink that character has (light 4/5/9 ... heavy $/&/G).

Grids share one geometry so the three figures (portrait, Omarchy, </>) can
swap cell-by-cell during the decode transitions.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

from figures import code_mask, omarchy_mask
from portrait import floyd_steinberg

ROOT = Path(__file__).resolve().parents[2]
CHARSET = "$&4569AEFGOPSU"
CELL_ASPECT = 1.6  # the owner's render uses 15x24 px cells
FONT = Path(__file__).resolve().parent / "fonts/jbm-Regular.woff2"


def ink_ramp() -> list[str]:
    """CHARSET sorted from least to most ink, measured with the embedded font."""
    from fontTools.ttLib import TTFont

    tt = TTFont(str(FONT))
    buf = BytesIO()
    tt.flavor = None
    tt.save(buf)
    font = ImageFont.truetype(BytesIO(buf.getvalue()), 64)
    inks = []
    for ch in CHARSET:
        im = Image.new("L", (48, 80), 0)
        ImageDraw.Draw(im).text((4, 2), ch, fill=255, font=font)
        inks.append((np.asarray(im).mean(), ch))
    return [ch for _, ch in sorted(inks)]


RAMP = ink_ramp()


def pick_chars(tone: np.ndarray, lit: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Heavier glyphs where tone is brighter, with jitter so it reads organic."""
    n = len(RAMP)
    idx = np.clip(tone * (n - 1) + rng.normal(0, 1.4, tone.shape), 0, n - 1).round().astype(int)
    out = np.full(tone.shape, " ", dtype="<U1")
    out[lit] = np.asarray(RAMP)[idx[lit]]
    return out


def portrait_grid(cols: int, rows: int, rng, gamma=0.8, gain=1.25, sharp=1.8, dens=0.95) -> np.ndarray:
    """Re-sample the owner's PNG (which already encodes glyph ink) to cols x rows."""
    png = np.asarray(Image.open(ROOT / "assets/portraits/ascii-original.png").convert("L"), np.float32) / 255.0
    # blur ~ one source cell so glyph shapes become tone, then area-average
    tone = gaussian_filter(png, sigma=(14, 9))
    tone = np.asarray(Image.fromarray(tone).resize((cols, rows), Image.Resampling.BOX), np.float32)
    tone = np.clip(tone / np.percentile(tone, 99.0), 0, 1)
    # local contrast (unsharp) brings back eyes, nose and hands at 92 columns
    tone = np.clip(tone + sharp * (tone - gaussian_filter(tone, 1.5)), 0, 1)
    tone = np.clip(gain * tone ** gamma, 0, 1)
    lit = floyd_steinberg(np.clip(tone * dens, 0, 1))
    return pick_chars(tone, lit, rng)


def mask_grid(mask: np.ndarray, cols: int, rows: int, rng, fill=0.78, noise=0.022) -> np.ndarray:
    """Render a silhouette into the cell grid, respecting the tall cell aspect."""
    cw = 12
    ch = int(round(cw * CELL_ASPECT))
    W, H = cols * cw, rows * ch
    side = int(min(W, H) * fill)
    m = Image.fromarray((mask * 255).astype(np.uint8)).resize((side, side), Image.Resampling.LANCZOS)
    canvas = Image.new("L", (W, H), 0)
    canvas.paste(m, ((W - side) // 2, (H - side) // 2))
    cover = np.asarray(canvas.resize((cols, rows), Image.Resampling.BOX), np.float32) / 255.0
    lit = cover > 0.32
    tone = np.clip(0.55 + 0.45 * cover, 0, 1)
    grid = pick_chars(tone, lit, rng)
    # sparse background characters, like the rain in the portrait
    bg = (~lit) & (rng.random(lit.shape) < noise)
    grid[bg] = np.asarray(RAMP)[rng.integers(0, 5, bg.sum())]
    return grid


def scramble_grid(shape, presence: np.ndarray, rng) -> np.ndarray:
    g = np.asarray(RAMP)[rng.integers(0, len(RAMP), shape)]
    g[~presence] = " "
    return g


def exact_portrait() -> np.ndarray:
    """The owner's ASCII portrait, character for character (192 x 150)."""
    lines = (ROOT / "assets/portraits/ascii-original.txt").read_text(encoding="utf-8").rstrip("\n").split("\n")
    width = max(len(l) for l in lines)
    return np.array([list(l.ljust(width)) for l in lines], dtype="<U1")


def figures(cols: int, rows: int, seed: int = 7, exact: bool = False):
    rng = np.random.default_rng(seed)
    p = exact_portrait() if exact else portrait_grid(cols, rows, rng)
    rows, cols = p.shape
    noise = 0.028 if exact else 0.022  # match the background rain of the source
    o = mask_grid(omarchy_mask(600), cols, rows, rng, fill=0.86, noise=noise)
    c = mask_grid(code_mask(600), cols, rows, rng, fill=0.92, noise=noise)
    union = (p != " ") | (o != " ") | (c != " ")
    s1 = scramble_grid(p.shape, union & (rng.random(p.shape) < .8), rng)
    s2 = scramble_grid(p.shape, union & (rng.random(p.shape) < .8), rng)
    return p, o, c, s1, s2
