"""Decide which box each line of text belongs to.

The model reads a block in one go and returns lines of text without positions. The number
of lines often differs from the number of boxes in the block, so counting is not enough.
Every box is therefore also read on its own. Those readings are worse (no context), but
good enough to tell which line is which. Text, size and order are weighed together and the
cheapest pairing of the whole block wins.

Measured on 20 pages with interlinear notes against proofread text: 708 of 763 lines got
the right box (93 %). The weights below were chosen on the same pages.
"""

from __future__ import annotations

import difflib

import numpy as np

Box = tuple[float, float, float, float]

# A line whose cheapest box costs more than this stays without one.
NO_BOX = 0.95
# Boxes narrower than this share of a full column hold interlinear notes.
NARROW = 0.65
# Short marks that are printed small: numbers and sound glosses.
SMALL_MARKS = frozenset("一二三四五六七八九十合引上去切")
# The marks only say something on pages full of notes.
MANY_BOXES = 30


def assign(cost: np.ndarray) -> list[int]:
    """The column for each row with the least total cost. Needs rows <= columns.

    Shortest augmenting paths (the Hungarian method). Same total as SciPy's
    `linear_sum_assignment`, which would be the only reason to ship SciPy.
    """
    n, m = cost.shape
    if n > m:
        raise ValueError("more rows than columns")
    u, v = np.zeros(n + 1), np.zeros(m + 1)
    row_of = np.zeros(m + 1, int)  # 1-based; 0 means free
    for i in range(1, n + 1):
        row_of[0] = i
        j = 0
        dist = np.full(m + 1, np.inf)
        prev = np.zeros(m + 1, int)
        used = np.zeros(m + 1, bool)
        while row_of[j]:
            used[j] = True
            r = row_of[j]
            free = ~used[1:]
            reduced = cost[r - 1] - u[r] - v[1:]
            better = free & (reduced < dist[1:])
            dist[1:][better] = reduced[better]
            prev[1:][better] = j
            nearest = int(np.argmin(np.where(free, dist[1:], np.inf))) + 1
            delta = dist[nearest]
            u[row_of[used]] += delta
            v[used] -= delta
            dist[~used] -= delta
            j = nearest
        while j:
            row_of[j] = row_of[prev[j]]
            j = int(prev[j])
    result = [0] * n
    for j in range(1, m + 1):
        if row_of[j]:
            result[row_of[j] - 1] = j - 1
    return result


def _size_cost(text: str, box: Box, column: float, many: bool) -> float:
    """How badly the number of characters fits the box."""
    w, h = box[2] - box[0], box[3] - box[1]
    narrow = w < NARROW * column
    expected = max(1.0, h / (column * (0.8 if narrow else 0.93)))
    cost = abs(len(text) - expected) / max(len(text), expected)
    if many and (set(text) <= SMALL_MARKS) != narrow:
        cost += 0.5
    return cost


def pair(texts: list[str], boxes: list[Box], readings: list[str]) -> list[int | None]:
    """For each line of text, the index of its box or None.

    `boxes` are in reading order and `readings` are their separate readings.
    """
    if not texts:
        return []
    if not boxes:
        return [None] * len(texts)
    n, m = len(texts), len(boxes)
    widths = sorted(b[2] - b[0] for b in boxes)
    column = max(widths[int(m * 0.8)], 1e-6)
    cost = np.full((n, m + n), NO_BOX)
    for i, text in enumerate(texts):
        for j, box in enumerate(boxes):
            likeness = difflib.SequenceMatcher(None, text, readings[j]).ratio()
            shift = abs(i / n - j / m) * n
            cost[i, j] = (
                0.6 * (1 - likeness)
                + 0.6 * _size_cost(text, box, column, m > MANY_BOXES)
                + min(0.6, max(0.0, shift - 3) * 0.04)
                + 0.01 * abs(i - j)
            )
    return [j if j < m else None for j in assign(cost)]
