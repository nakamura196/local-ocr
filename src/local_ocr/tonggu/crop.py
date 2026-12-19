# Ported from TongGuOCR (https://github.com/jzzh2004/TongGuOCR), tongguocr/crop.py and
# tongguocr/ocr/preprocess.py. Apache License 2.0. Changed: returns the image instead of
# writing files, and keeps only the settings of the released pipeline.
"""Cut one block out of the page the way the recognition model expects it."""

from __future__ import annotations

import math

import numpy as np
from PIL import Image

Box = tuple[float, float, float, float]

PADDING = 8
SCALE = 1.1
MAX_PIXELS = 1_048_576


def _area(box: Box, left: int, top: int, right: int, bottom: int) -> tuple[slice, slice] | None:
    """The part of `box` inside the cut, as slices of the cut."""
    x0, y0 = max(round(box[0]), left), max(round(box[1]), top)
    x1, y1 = min(round(box[2]), right), min(round(box[3]), bottom)
    if x1 <= x0 or y1 <= y0:
        return None
    return slice(y0 - top, y1 - top), slice(x0 - left, x1 - left)


def block_image(page: np.ndarray, block: Box, own: list[Box], others: list[Box]) -> Image.Image:
    """The block on a square of paper colour, with lines of other blocks painted over."""
    height, width = page.shape[:2]
    left, top = max(0, round(block[0]) - PADDING), max(0, round(block[1]) - PADDING)
    right = max(left + 1, min(width, round(block[2]) + PADDING))
    bottom = max(top + 1, min(height, round(block[3]) + PADDING))
    cut = page[top:bottom, left:right].copy()

    mine, foreign = np.zeros(cut.shape[:2], bool), np.zeros(cut.shape[:2], bool)
    for boxes, mask in ((own, mine), (others, foreign)):
        for box in boxes:
            area = _area(box, left, top, right, bottom)
            if area is not None:
                mask[area] = True
    paper = ~(mine | foreign)
    colour = (cut[paper] if paper.any() else cut.reshape(-1, 3)).mean(axis=0).astype(np.uint8)
    cut[foreign & ~mine] = colour

    h, w = cut.shape[:2]
    side = math.ceil(SCALE * max(w, h))
    canvas = np.full((side, side, 3), colour, np.uint8)
    x, y = (side - w) // 2, (side - h) // 2
    canvas[y : y + h, x : x + w] = cut
    img = Image.fromarray(canvas)
    if side * side > MAX_PIXELS:
        shrunk = int(math.sqrt(MAX_PIXELS))
        img = img.resize((shrunk, shrunk))
    return img


def line_image(page: Image.Image, box: Box) -> Image.Image:
    """One line with a margin. Without it the model misreads large glyphs."""
    # 6 pixels on a page 4000 pixels long, where this was tuned.
    margin = max(1, round(6 * max(page.size) / 4000))
    cut = page.crop(
        (
            max(0, int(box[0]) - margin),
            max(0, int(box[1]) - margin),
            min(page.width, int(box[2]) + margin),
            min(page.height, int(box[3]) + margin),
        )
    )
    colour = cut.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    size = (max(cut.width + 60, 160), max(cut.height + 60, 160))
    canvas = Image.new("RGB", size, colour)
    canvas.paste(cut, ((size[0] - cut.width) // 2, (size[1] - cut.height) // 2))
    return canvas
