"""Portrait point extraction from the owner's ASCII portrait.

The ASCII file is already a dither: every non-space character is one "lit"
cell of a 192x150 grid whose cells are ~1.555x taller than wide. We offer
three strategies so densities can be compared visually, not assumed:

  raw      every character becomes one point at its cell centre (faithful,
           ~7.7k points, visible row banding)
  redither the character map is turned into a smooth density field and
           re-dithered with Floyd-Steinberg at a finer lattice
  glyph    the characters themselves (used by the ASCII-glyph proposal)

Originals are never modified; this module only reads them.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

ROOT = Path(__file__).resolve().parents[2]
ASCII_SOURCE = ROOT / "assets/portraits/ascii-original.txt"
CELL_ASPECT = 13.96 / 8.98  # measured from the owner's 1725x2094 PNG render


def load_grid(path: Path = ASCII_SOURCE) -> list[str]:
    lines = path.read_text(encoding="utf-8").rstrip("\n").split("\n")
    width = max(len(line) for line in lines)
    return [line.ljust(width) for line in lines]


def raw_points(grid: list[str]) -> np.ndarray:
    """(x, y) in grid-cell units with y stretched by the cell aspect."""
    pts = [
        (c + 0.5, (r + 0.5) * CELL_ASPECT)
        for r, line in enumerate(grid)
        for c, ch in enumerate(line)
        if ch != " "
    ]
    return np.asarray(pts, dtype=np.float32)


def density_field(grid: list[str], scale: int = 4, blur: float = 2.2) -> np.ndarray:
    """Smooth 0..1 density in a lattice of `scale` px per grid column."""
    rows, cols = len(grid), len(grid[0])
    w, h = cols * scale, int(round(rows * CELL_ASPECT * scale))
    field = np.zeros((h, w), dtype=np.float32)
    for x, y in raw_points(grid):
        field[min(h - 1, int(y * scale)), min(w - 1, int(x * scale))] += 1.0
    out = gaussian_filter(field, sigma=blur * scale)
    return (out / out.max()).astype(np.float32)


def floyd_steinberg(gray: np.ndarray) -> np.ndarray:
    """Serpentine error diffusion on a 0..1 field. True = lit."""
    work = gray.astype(np.float32).copy()
    h, w = work.shape
    out = np.zeros((h, w), dtype=bool)
    for y in range(h):
        xs = range(w) if y % 2 == 0 else range(w - 1, -1, -1)
        d = 1 if y % 2 == 0 else -1
        for x in xs:
            old = work[y, x]
            new = 1.0 if old >= 0.5 else 0.0
            out[y, x] = new > 0
            err = old - new
            if 0 <= x + d < w:
                work[y, x + d] += err * 7 / 16
            if y + 1 < h:
                if 0 <= x - d < w:
                    work[y + 1, x - d] += err * 3 / 16
                work[y + 1, x] += err * 5 / 16
                if 0 <= x + d < w:
                    work[y + 1, x + d] += err * 1 / 16
    return out


def redither_points(
    grid: list[str],
    width_px: int,
    gamma: float = 1.0,
    gain: float = 1.0,
    floor: float = 0.0,
) -> np.ndarray:
    """Re-dither the density field into a lattice `width_px` wide.

    gamma>1 deepens shadows, gain scales overall ink, floor removes the
    faint background speckle below that density. Returned coordinates are in
    lattice pixels (1 unit = 1 output px before placement).
    """
    field = density_field(grid)
    h = int(round(width_px * field.shape[0] / field.shape[1]))
    img = Image.fromarray(field).resize((width_px, h), Image.Resampling.LANCZOS)
    f = np.clip(np.asarray(img, dtype=np.float32), 0, 1)
    f = np.where(f < floor, 0.0, f)
    f = np.clip(gain * f ** gamma, 0, 1)
    bits = floyd_steinberg(f)
    ys, xs = np.nonzero(bits)
    return np.column_stack((xs + 0.5, ys + 0.5)).astype(np.float32)


def place(points: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    """Fit points (any units) into box=(x, y, w, h) keeping aspect, centred."""
    x, y, w, h = box
    lo, hi = points.min(axis=0), points.max(axis=0)
    span = np.maximum(hi - lo, 1e-6)
    s = min(w / span[0], h / span[1])
    off = np.array([x + (w - span[0] * s) / 2, y + (h - span[1] * s) / 2])
    return (points - lo) * s + off
