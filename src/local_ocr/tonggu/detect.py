# Ported from TongGuOCR (https://github.com/jzzh2004/TongGuOCR), tongguocr/layout/.
# Apache License 2.0. Changed: rewritten from PyTorch, MMCV and MMRotate to ONNX Runtime,
# numpy and OpenCV. The preprocessing that flattens curved paper is not ported.
"""Find the text lines of a page, in reading order.

The network is three ONNX files: `features` (image to feature maps and proposals), `box`
(class and box for one region) and `mask` (outline for one region). What sits between them
in the original (anchors, box decoding, rotated pooling, suppression) is numpy here.
Checked against the original on 35 pages: 1,323 of 1,325 lines overlap by IoU 0.9 or more.
"""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

from .rulebase import get_order
from .seg2line import Seg2Line

FILES = ("features", "box", "mask")
SIDE = 1600
# Narrow or small crops (e.g. a single interlinear note column) get stretched far past
# page scale when resized directly to SIDE, causing the detector to miss every line.
# Pad them onto a paper-coloured canvas before detection, leaving full pages untouched.
MIN_SIDE = 1000
MIN_ASPECT = 0.45
PAD_ASPECT = 0.5
PAD_EDGE = 16
MEAN = np.array([123.675, 116.28, 103.53], np.float32)
STD = np.array([58.395, 57.12, 57.375], np.float32)
RATIOS = np.array([0.03125, 0.0625, 0.0125, 0.25, 0.5, 1, 2, 4, 8, 16, 32], np.float32)
STRIDES = (4, 8, 16, 32, 64)
MAX_LOG_RATIO = abs(math.log(16 / 1000))
PROPOSALS = 1000
MAX_LINES = 450
STAGES = 3
# Regions pooled at once. Only bounds the memory used.
CHUNK = 64


def _norm_angle(a: np.ndarray) -> np.ndarray:
    return (a + np.pi / 2) % np.pi - np.pi / 2


def _anchors(level: int, fh: int, fw: int) -> np.ndarray:
    stride = STRIDES[level]
    root = np.sqrt(RATIOS)
    w, h = stride * 8 / root, stride * 8 * root
    base = np.stack([-w / 2, -h / 2, w / 2, h / 2], -1)
    y, x = np.mgrid[:fh, :fw].astype(np.float32) * stride
    shift = np.stack([x, y, x, y], -1).reshape(-1, 1, 4)
    return (base[None] + shift).reshape(-1, 4)


def _decode_proposals(anchors: np.ndarray, deltas: np.ndarray) -> np.ndarray:
    """Anchors and midpoint offsets to rotated boxes (cx, cy, long side, short side, angle)."""
    dx, dy, dw, dh, da, db = (deltas * np.array([1, 1, 1, 1, 0.5, 0.5], np.float32)).T
    w, h = anchors[:, 2] - anchors[:, 0], anchors[:, 3] - anchors[:, 1]
    cx = (anchors[:, 0] + anchors[:, 2]) / 2 + w * dx
    cy = (anchors[:, 1] + anchors[:, 3]) / 2 + h * dy
    gw = w * np.exp(dw.clip(-MAX_LOG_RATIO, MAX_LOG_RATIO))
    gh = h * np.exp(dh.clip(-MAX_LOG_RATIO, MAX_LOG_RATIO))
    da, db = da.clip(-0.5, 0.5) * gw, db.clip(-0.5, 0.5) * gh
    corners = np.stack(
        [
            np.stack([da, -gh / 2], -1),
            np.stack([gw / 2, db], -1),
            np.stack([-da, gh / 2], -1),
            np.stack([-gw / 2, -db], -1),
        ],
        1,
    )
    length = np.sqrt((corners**2).sum(-1))
    p = corners * (length.max(1, keepdims=True) / length)[..., None]
    edge1 = np.linalg.norm(p[:, 0] - p[:, 1], axis=1)
    edge2 = np.linalg.norm(p[:, 1] - p[:, 2], axis=1)
    v1, v2 = p[:, 1] - p[:, 0], p[:, 3] - p[:, 0]
    angle = np.where(edge1 > edge2, np.arctan2(v1[:, 1], v1[:, 0]), np.arctan2(v2[:, 1], v2[:, 0]))
    return np.stack(
        [cx, cy, np.maximum(edge1, edge2), np.minimum(edge1, edge2), _norm_angle(angle)], 1
    )


def _refine(rois: np.ndarray, deltas: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    dx, dy, dw, dh, da = (deltas * np.array([0.1, 0.1, 0.2, 0.2, 0.1], np.float32)).T
    px, py, pw, ph, pa = rois.T
    gw = pw * np.exp(dw.clip(-MAX_LOG_RATIO, MAX_LOG_RATIO))
    gh = ph * np.exp(dh.clip(-MAX_LOG_RATIO, MAX_LOG_RATIO))
    c, s = np.cos(pa), np.sin(pa)
    gx = (dx * pw * c - dy * ph * s + px).clip(0, shape[1] - 1)
    gy = (dx * pw * s + dy * ph * c + py).clip(0, shape[0] - 1)
    ga = _norm_angle(pa + da)
    wide = gw > gh
    return np.stack(
        [
            gx,
            gy,
            np.where(wide, gw, gh),
            np.where(wide, gh, gw),
            _norm_angle(np.where(wide, ga, ga + np.pi / 2)),
        ],
        1,
    )


def _upright(boxes: np.ndarray) -> np.ndarray:
    """The upright rectangles around rotated boxes."""
    c, s = np.abs(np.cos(boxes[:, 4])), np.abs(np.sin(boxes[:, 4]))
    half_w = boxes[:, 2] / 2 * c + boxes[:, 3] / 2 * s
    half_h = boxes[:, 2] / 2 * s + boxes[:, 3] / 2 * c
    return np.stack(
        [boxes[:, 0] - half_w, boxes[:, 1] - half_h, boxes[:, 0] + half_w, boxes[:, 1] + half_h],
        1,
    )


def _cv_rect(box: np.ndarray, origin: np.ndarray) -> tuple:
    # Relative to one of the two boxes: the intersection loses precision far from 0.
    return (
        (float(box[0] - origin[0]), float(box[1] - origin[1])),
        (float(box[2]), float(box[3])),
        math.degrees(box[4]),
    )


def _suppress(upright: np.ndarray, limit: float, rotated: np.ndarray | None = None) -> np.ndarray:
    """Drop boxes that overlap a better one. Boxes come best first.

    With `rotated`, the upright boxes only preselect and the overlap is that of the
    rotated ones.
    """
    area = (upright[:, 2] - upright[:, 0]) * (upright[:, 3] - upright[:, 1])
    alive = np.ones(len(upright), bool)
    keep = []
    for i in range(len(upright)):
        if not alive[i]:
            continue
        keep.append(i)
        rest = np.flatnonzero(alive[i + 1 :]) + i + 1
        wh = (
            np.minimum(upright[i, 2:], upright[rest, 2:])
            - np.maximum(upright[i, :2], upright[rest, :2])
        ).clip(0)
        inter = wh[:, 0] * wh[:, 1]
        if rotated is None:
            alive[rest[inter / (area[i] + area[rest] - inter) > limit]] = False
            continue
        size = rotated[:, 2] * rotated[:, 3]
        possible = np.minimum(size[i], size[rest]) > limit * np.maximum(size[i], size[rest])
        for k in rest[(inter > 0) & possible]:
            kind, pts = cv2.rotatedRectangleIntersection(
                _cv_rect(rotated[i], rotated[i]), _cv_rect(rotated[k], rotated[i])
            )
            if kind and pts is not None and len(pts) > 2:
                common = cv2.contourArea(cv2.convexHull(pts))
                if common / (size[i] + size[k] - common) > limit:
                    alive[k] = False
    return np.array(keep, int)


def _pool(
    flat: np.ndarray, fh: int, fw: int, rois: np.ndarray, scale: float, out: int, nh: int, nw: int
) -> np.ndarray:
    """Rotated RoI pooling, sampled as MMCV does (aligned, clockwise). `flat` is (fh*fw, C)."""
    cx, cy, w, h, theta = (rois * np.array([scale] * 4 + [1], np.float32)).T[..., None, None]
    yy = (((np.arange(out * nh) + 0.5) / (out * nh)).astype(np.float32) - 0.5)[None, :, None] * h
    xx = (((np.arange(out * nw) + 0.5) / (out * nw)).astype(np.float32) - 0.5)[None, None, :] * w
    c, s = np.cos(-theta), np.sin(-theta)
    y, x = yy * c - xx * s + cy - 0.5, yy * s + xx * c + cx - 0.5
    inside = (y >= -1) & (y <= fh) & (x >= -1) & (x <= fw)
    y, x = y.clip(0, fh - 1), x.clip(0, fw - 1)
    y0, x0 = y.astype(int), x.astype(int)
    y1, x1 = np.minimum(y0 + 1, fh - 1), np.minimum(x0 + 1, fw - 1)
    ly, lx = y - y0, x - x0
    n, channels = len(rois), flat.shape[1]
    total = np.zeros((n, out, out, channels), np.float32)

    def cells(q: np.ndarray) -> np.ndarray:
        q = q.reshape(n, out, nh, out, nw).transpose(0, 1, 3, 2, 4)
        return q.reshape(n * out * out, 1, nh * nw)

    for iy, ix, weight in (
        (y0, x0, (1 - ly) * (1 - lx)),
        (y0, x1, (1 - ly) * lx),
        (y1, x0, ly * (1 - lx)),
        (y1, x1, ly * lx),
    ):
        values = flat[cells(iy * fw + ix)[:, 0]]
        total += (cells((weight * inside).astype(np.float32)) @ values)[:, 0].reshape(total.shape)
    return total.transpose(0, 3, 1, 2) / (nh * nw)


def _roi_features(
    maps: list[tuple[np.ndarray, int, int]], rois: np.ndarray, out: int, ratio: int
) -> np.ndarray:
    """Pool every region from all four maps and average.

    The usual way picks one map by the size of the region, and the names and docstrings of
    the original still describe that. What its code does is sum all four maps and divide by
    four. This has to do the same: picking one map moves the boxes.
    """
    result = np.zeros((len(rois), 256, out, out), np.float32)
    for level, (flat, fh, fw) in enumerate(maps):
        scale = 1 / STRIDES[level]
        if ratio:
            groups = [
                (np.arange(i, min(i + CHUNK, len(rois))), ratio, ratio)
                for i in range(0, len(rois), CHUNK)
            ]
        else:
            groups = [
                (
                    np.array([i]),
                    max(math.ceil(roi[3] * scale / out), 1),
                    max(math.ceil(roi[2] * scale / out), 1),
                )
                for i, roi in enumerate(rois)
            ]
        for idx, nh, nw in groups:
            result[idx] += _pool(flat, fh, fw, rois[idx], scale, out, nh, nw)
    return result / len(maps)


def _paste_weights(lo: float, hi: float, start: int, stop: int, n: int) -> np.ndarray:
    """Weights reading pixels [start, stop) from an n-cell mask stretched over lo..hi."""
    pixels = np.arange(start, stop)
    p = (pixels + 0.5 - lo) / (hi - lo) * n - 0.5
    i = np.floor(p).astype(int)
    f = p - i
    weights = np.zeros((stop - start, n + 2), np.float32)
    rows = np.arange(stop - start)
    for k, w in ((i, 1 - f), (i + 1, f)):
        weights[rows, (k + 1).clip(0, n + 1)] += w
    weights = weights[:, 1:-1]
    weights[(pixels < math.floor(lo) - 1) | (pixels >= math.ceil(hi) + 1)] = 0
    return weights


def _paper_colour(rgb: np.ndarray) -> np.ndarray:
    """Median RGB along the image borders, so padding blends into the page."""
    h, w = rgb.shape[:2]
    e = min(PAD_EDGE, h, w)
    border = np.concatenate(
        [
            rgb[:e, :].reshape(-1, 3),
            rgb[h - e :, :].reshape(-1, 3),
            rgb[:, :e].reshape(-1, 3),
            rgb[:, w - e :].reshape(-1, 3),
        ],
        axis=0,
    )
    return np.round(np.median(border, axis=0)).astype(np.uint8)


def pad_for_detection(rgb: np.ndarray) -> tuple[np.ndarray, int, int]:
    """Pad narrow or small crops with paper-coloured margins before layout detection.

    Full-page images (long side >= MIN_SIDE and short/long >= MIN_ASPECT) are returned
    unchanged with zero padding so normal page detection is unaffected.
    """
    h, w = rgb.shape[:2]
    if h == 0 or w == 0:
        return rgb, 0, 0
    long_side, short_side = max(h, w), min(h, w)
    if long_side >= MIN_SIDE and short_side >= MIN_ASPECT * long_side:
        return rgb, 0, 0

    target_long = max(long_side, SIDE)
    target_short = max(short_side, round(target_long * PAD_ASPECT))
    target_h, target_w = (target_long, target_short) if h >= w else (target_short, target_long)
    pad_x = (target_w - w) // 2
    pad_y = (target_h - h) // 2
    canvas = np.full((target_h, target_w, 3), _paper_colour(rgb), dtype=np.uint8)
    canvas[pad_y : pad_y + h, pad_x : pad_x + w] = rgb
    return canvas, pad_x, pad_y


def unpad_outlines(
    outlines: list[list[int]],
    pad_x: int,
    pad_y: int,
    width: int,
    height: int,
) -> list[list[int]]:
    """Shift outlines from padded-canvas coordinates back to the original crop and clip."""
    if not pad_x and not pad_y:
        return outlines
    restored: list[list[int]] = []
    for outline in outlines:
        xs = [min(max(x - pad_x, 0), width) for x in outline[0::2]]
        ys = [min(max(y - pad_y, 0), height) for y in outline[1::2]]
        if not xs or max(xs) <= min(xs) or max(ys) <= min(ys):
            continue
        pts: list[int] = []
        for x, y in zip(xs, ys, strict=True):
            pts.extend((x, y))
        restored.append(pts)
    return restored


class LayoutDetector:
    """Callable: RGB page as a uint8 array to a list of outlines [x0, y0, x1, y1, ...]."""

    def __init__(self, folder: Path, score: float = 0.5) -> None:
        self._features, self._box, self._mask = (
            ort.InferenceSession(str(folder / f"{name}.onnx"), providers=["CPUExecutionProvider"])
            for name in FILES
        )
        self._score = score
        self._seg2line = Seg2Line()

    def __call__(self, rgb: np.ndarray) -> list[list[float]]:
        orig_h, orig_w = rgb.shape[:2]
        work, pad_x, pad_y = pad_for_detection(rgb)
        height, width = work.shape[:2]
        k = SIDE / max(height, width)
        nw, nh = int(width * k + 0.5), int(height * k + 0.5)
        resized = cv2.resize(work, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x = np.zeros((1, 3, -(-nh // 32) * 32, -(-nw // 32) * 32), np.float32)
        x[0, :, :nh, :nw] = ((resized.astype(np.float32) - MEAN) / STD).transpose(2, 0, 1)
        out = self._features.run(None, {"image": x})
        # out: four feature maps, then scores and offsets for five levels.
        rois = self._propose(out[4:9], out[9:14])
        if not len(rois):
            return []
        maps = [(f[0].reshape(256, -1).T.copy(), f.shape[2], f.shape[3]) for f in out[:4]]

        to_input = np.array([nw / width, nh / height, nw / width, nh / height, 1], np.float32)
        boxes = self._classify(maps, rois, (nh, nw), to_input)
        if not len(boxes):
            return []
        outlines = self._outline(maps, boxes, to_input, (height, width))
        if pad_x or pad_y:
            outlines = unpad_outlines(outlines, pad_x, pad_y, orig_w, orig_h)
        if not outlines:
            return []
        # The original handles lines in strides of 16 and the ordering depends on it.
        n = math.ceil(len(outlines) / 16)
        outlines = [o for i in range(n) for o in outlines[i::n]]
        ordered = get_order(outlines, [""] * len(outlines), (orig_h, orig_w))
        return [[float(v) for v in line[:-1]] for line in ordered]

    def _propose(self, scores: list[np.ndarray], offsets: list[np.ndarray]) -> np.ndarray:
        boxes, probs, levels = [], [], []
        for level, (score, offset) in enumerate(zip(scores, offsets, strict=True)):
            fh, fw = score.shape[2:]
            p = 1 / (1 + np.exp(-score[0].transpose(1, 2, 0).reshape(-1)))
            d = offset[0].transpose(1, 2, 0).reshape(-1, 6)
            best = np.argsort(-p, kind="stable")[:PROPOSALS]
            boxes.append(_decode_proposals(_anchors(level, fh, fw)[best], d[best]))
            probs.append(p[best])
            levels.append(np.full(len(best), level))
        order = np.argsort(-np.concatenate(probs), kind="stable")
        merged, level_of = np.concatenate(boxes)[order], np.concatenate(levels)[order]
        upright = _upright(merged)
        # Moved apart by level, so that only boxes of one level suppress each other.
        apart = upright + (level_of * (upright.max() + 1))[:, None]
        return merged[_suppress(apart, 0.7)][:PROPOSALS].astype(np.float32)

    def _classify(
        self, maps: list, rois: np.ndarray, shape: tuple[int, int], to_input: np.ndarray
    ) -> np.ndarray:
        total = np.zeros(1, np.float32)
        for _ in range(STAGES):
            logits, deltas = self._box.run(None, {"roi": _roi_features(maps, rois, 7, 2)})
            total = total + logits / STAGES
            rois = _refine(rois, deltas, shape).astype(np.float32)
        p = np.exp(total - total.max(1, keepdims=True))
        p = (p / p.sum(1, keepdims=True))[:, 0]
        idx = np.flatnonzero(p > 0.05)
        idx = idx[np.argsort(-p[idx], kind="stable")]
        boxes, p = rois[idx] / to_input, p[idx]
        keep = _suppress(_upright(boxes), 0.5, boxes)[:MAX_LINES]
        return boxes[keep[p[keep] > self._score]]

    def _outline(
        self, maps: list, boxes: np.ndarray, to_input: np.ndarray, shape: tuple[int, int]
    ) -> list[list[int]]:
        rois = (boxes * to_input).astype(np.float32)
        masks = np.concatenate(
            [
                self._mask.run(None, {"roi": _roi_features(maps, rois[i : i + CHUNK], 14, 0)})[0]
                for i in range(0, len(rois), CHUNK)
            ]
        )
        masks = 1 / (1 + np.exp(-masks[:, 0]))
        outlines = []
        for box, around, mask in zip(boxes, _upright(boxes), masks, strict=True):
            c, s = math.cos(box[4]), math.sin(box[4])
            along, across = np.array([c, s]) * box[2] / 2, np.array([-s, c]) * box[3] / 2
            corners = np.concatenate(
                [
                    box[:2] - along - across,
                    box[:2] + along - across,
                    box[:2] + along + across,
                    box[:2] - along + across,
                ]
            )

            def crop(x0: int, y0: int, x1: int, y1: int, a=around, m=mask) -> np.ndarray:
                rows = _paste_weights(a[1], a[3], y0, y1, 28)
                return rows @ m @ _paste_weights(a[0], a[2], x0, x1, 28).T >= 0.5

            try:
                left, right = self._seg2line.seg2bbox(corners, crop, *shape)
            except (IndexError, ValueError):
                continue  # Nothing of the mask was left.
            outlines.append(
                np.intp(np.concatenate([left[-1:], right, left[:-1]]).reshape(-1)).tolist()
            )
        return outlines
