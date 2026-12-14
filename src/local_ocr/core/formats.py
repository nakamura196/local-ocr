"""JSON・NDL 形式 XML・可視化画像の組み立て。

TEI/XML（`core/tei.py`）と同じ `tei.Page` を入力に受け取り、画面と端末の両方から
同じ結果を書き出せるようにする。追加の依存ライブラリは使わない。
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from ..engines.base import Line
from . import tei


def _image_name(url: str) -> str:
    if not url:
        return ""
    return Path(url.split("?", 1)[0]).name or url


def _page_dict(page: tei.Page) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for idx, line in enumerate(page.lines):
        if line.box is not None:
            x, y, w, h = line.box
            bbox = [[x, y], [x, y + h], [x + w, y], [x + w, y + h]]
            is_vertical = "true" if h > w else "false"
        else:
            bbox = []
            is_vertical = "false"
        items.append(
            {
                "boundingBox": bbox,
                "id": idx,
                "isVertical": is_vertical,
                "text": line.text,
                "isTextline": "true",
            }
        )
    return {
        "contents": [items],
        "imginfo": {
            "img_width": page.width,
            "img_height": page.height,
            "img_path": page.image_url,
            "img_name": _image_name(page.image_url),
        },
    }


def build_json(pages: Sequence[tei.Page]) -> str:
    """NDLOCR-Lite 互換の JSON を返す。

    1 ページなら本家と同じトップレベル形式（`contents` + `imginfo`）、
    複数ページなら `{"pages": [...]}` で包む。
    """
    if len(pages) == 1:
        payload: Any = _page_dict(pages[0])
    else:
        payload = {"pages": [_page_dict(p) for p in pages]}
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def build_ndl_xml(pages: Sequence[tei.Page]) -> str:
    """NDLOCR 互換の `<OCRDATASET>` XML を返す。"""
    root = ET.Element("OCRDATASET")
    for idx, page in enumerate(pages, start=1):
        name = _image_name(page.image_url) or f"page_{idx:04d}"
        page_el = ET.SubElement(
            root,
            "PAGE",
            {
                "IMAGENAME": name,
                "WIDTH": str(page.width),
                "HEIGHT": str(page.height),
            },
        )
        for line in page.lines:
            x, y, w, h = line.box if line.box is not None else (0, 0, 0, 0)
            ET.SubElement(
                page_el,
                "LINE",
                {
                    "TYPE": "本文",
                    "X": str(x),
                    "Y": str(y),
                    "WIDTH": str(w),
                    "HEIGHT": str(h),
                    "STRING": line.text,
                },
            )
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def draw_viz(image: Image.Image, lines: Sequence[Line]) -> Image.Image:
    """版面画像に行の認識枠を重ねた可視化画像を返す（元画像は変更しない）。"""
    canvas = image.convert("RGB").copy()
    draw = ImageDraw.Draw(canvas)
    stroke = max(2, min(canvas.width, canvas.height) // 400)
    for line in lines:
        if line.box is None:
            continue
        x, y, w, h = line.box
        if w <= 0 or h <= 0:
            continue
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(canvas.width - 1, x + w)
        y1 = min(canvas.height - 1, y + h)
        if x1 > x0 and y1 > y0:
            draw.rectangle((x0, y0, x1, y1), outline=(220, 40, 40), width=stroke)
    return canvas


__all__ = ["build_json", "build_ndl_xml", "draw_viz"]
