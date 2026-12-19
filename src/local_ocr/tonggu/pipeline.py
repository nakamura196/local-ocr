"""Read a page line by line with positions. See the package docstring for the steps."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from PIL import Image

from . import align, crop
from .blocking import CONFIG, TextLine, segment_page

Box = tuple[float, float, float, float]
# Image and longest answer in tokens to lines of text.
ReadLines = Callable[[Image.Image, int], list[str]]

BLOCK_TOKENS = 4096
LINE_TOKENS = 64


@dataclass
class Read:
    text: str
    # (x0, y0, x1, y1) in pixels of the page. None when no box fitted.
    box: Box | None


def read_page(
    img: Image.Image,
    detect: Callable[[np.ndarray], list[list[float]]],
    read_lines: ReadLines,
) -> list[Read]:
    """The lines of the page in reading order. Empty when no line was found."""
    page = img.convert("RGB")
    pixels = np.asarray(page)
    boxes: list[Box] = []
    for outline in detect(pixels):
        xs, ys = outline[0::2], outline[1::2]
        boxes.append((min(xs), min(ys), max(xs), max(ys)))
    if not boxes:
        return []

    lines = [TextLine(line_id=i, text="", bbox=b) for i, b in enumerate(boxes)]
    out: list[Read] = []
    for block in segment_page(lines, page.size, CONFIG).blocks:
        ids = block.line_ids
        own = [boxes[i] for i in ids]
        inside = set(ids)
        others = [b for i, b in enumerate(boxes) if i not in inside]
        texts = read_lines(crop.block_image(pixels, block.bbox, own, others), BLOCK_TOKENS)
        if len(texts) == len(own) == 1:
            out.append(Read(texts[0], own[0]))
            continue
        alone = ["".join(read_lines(crop.line_image(page, b), LINE_TOKENS)) for b in own]
        if not texts:
            # The block gave nothing. The separate readings are better than a gap.
            out += [Read(t, b) for t, b in zip(alone, own, strict=True) if t]
            continue
        for text, j in zip(texts, align.pair(texts, own, alone), strict=True):
            out.append(Read(text, None if j is None else own[j]))
    return out
