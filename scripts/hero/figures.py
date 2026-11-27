"""Target silhouettes for the particle morph, rendered to boolean masks.

* Omarchy: the official square icon plus the official wordmark, both copied
  unmodified from the installed Omarchy package (MIT, basecamp/omarchy) into
  scripts/hero/source/.
* Code: a geometric "</>" drawn from strokes, so no font is needed in CI.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SRC = Path(__file__).resolve().parent / "source"


def _alpha_mask(img: Image.Image) -> np.ndarray:
    img = img.convert("RGBA")
    a = np.asarray(img.getchannel("A"), dtype=np.uint8)
    if a.min() == 255:  # opaque art: use darkness/colour instead of alpha
        g = np.asarray(img.convert("L"), dtype=np.uint8)
        return g < 200
    return a > 127


def _wordmark(width: int) -> np.ndarray:
    png = subprocess.run(
        ["rsvg-convert", "-w", str(width), str(SRC / "omarchy-wordmark.svg")],
        check=True,
        capture_output=True,
    ).stdout
    from io import BytesIO

    return _alpha_mask(Image.open(BytesIO(png)))


def omarchy_mask(size: int = 600) -> np.ndarray:
    """Icon on top, wordmark below, centred in a size x size canvas."""
    icon_w = int(size * 0.56)
    icon = Image.open(SRC / "omarchy-icon.png").resize((icon_w, icon_w), Image.Resampling.NEAREST)
    icon_m = _alpha_mask(icon)
    word_m = _wordmark(int(size * 0.86))
    gap = int(size * 0.07)
    total_h = icon_m.shape[0] + gap + word_m.shape[0]
    canvas = np.zeros((size, size), dtype=bool)
    y0 = (size - total_h) // 2
    x0 = (size - icon_m.shape[1]) // 2
    canvas[y0 : y0 + icon_m.shape[0], x0 : x0 + icon_m.shape[1]] |= icon_m
    y1 = y0 + icon_m.shape[0] + gap
    x1 = (size - word_m.shape[1]) // 2
    canvas[y1 : y1 + word_m.shape[0], x1 : x1 + word_m.shape[1]] |= word_m
    return canvas


def code_mask(size: int = 600) -> np.ndarray:
    """A bold geometric </> with square caps."""
    img = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(img)
    s = size / 600
    w = int(46 * s)
    cy = size / 2
    h = 150 * s
    # "<"
    d.line([(205 * s, cy - h), (85 * s, cy), (205 * s, cy + h)], fill=255, width=w, joint="curve")
    # ">"
    d.line([(395 * s, cy - h), (515 * s, cy), (395 * s, cy + h)], fill=255, width=w, joint="curve")
    # "/"
    d.line([(345 * s, cy - h - 25 * s), (255 * s, cy + h + 25 * s)], fill=255, width=w)
    return np.asarray(img) > 127


def sample_mask(mask: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    """Spread n points evenly over a mask (jittered-grid stratification).

    Returned in mask pixel units. A uniform spread keeps thin strokes (the
    wordmark) as legible as filled areas instead of clumping randomly.
    """
    ys, xs = np.nonzero(mask)
    area = len(xs)
    step = max(1.0, np.sqrt(area / (n * 1.15)))
    cells: dict[tuple[int, int], list[int]] = {}
    for i, (x, y) in enumerate(zip(xs, ys)):
        cells.setdefault((int(x // step), int(y // step)), []).append(i)
    picks = [members[rng.integers(len(members))] for members in cells.values()]
    picks = np.asarray(picks)
    if len(picks) >= n:
        picks = rng.choice(picks, n, replace=False)
    else:
        extra = rng.choice(area, n - len(picks), replace=False)
        picks = np.concatenate([picks, extra])
    pts = np.column_stack((xs[picks], ys[picks])).astype(np.float32)
    return pts + rng.uniform(0, 1, pts.shape).astype(np.float32)
