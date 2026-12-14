"""透明テキスト付き PDF（検索可能 PDF）の書き出し（reportlab）。

本家 ndlocr-lite v2.0.0 の `_draw_text_layer_line` の工夫をそのまま取り込んでいる:
- 透明テキストには PDF 標準の `setTextRenderMode(3)`（Invisible）を使う
- 横書きは `HeiseiKakuGo-W5` + `setHorizScale` で bbox 幅に一致させる
- 縦書きは `HeiseiMin-W3`（`isVertical=True`）+ `setCharSpace` で縦ピッチを一致させる
- `visible_text=True` で青色の確認用テキストを重ね描きできる
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

from ..engines.base import Line

PDF_SUFFIX = ".pdf"
DEFAULT_DPI = 200.0
_VERTICAL_FONT = "HeiseiMin-W3"
_HORIZONTAL_FONT = "HeiseiKakuGo-W5"
_FONTS_REGISTERED = False


@dataclass
class PdfPage:
    image: Image.Image
    lines: Sequence[Line]


def _ensure_fonts() -> None:
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return
    pdfmetrics.registerFont(UnicodeCIDFont(_VERTICAL_FONT, isVertical=True))
    pdfmetrics.registerFont(UnicodeCIDFont(_HORIZONTAL_FONT, isVertical=False))
    _FONTS_REGISTERED = True


def _font_size(width: float, height: float, is_vertical: bool) -> float:
    cross_size = width if is_vertical else height
    return max(1.0, cross_size * 0.95)


def _draw_line(
    c: canvas.Canvas,
    line: Line,
    img_w: int,
    img_h: int,
    page_w: float,
    page_h: float,
    *,
    visible: bool,
) -> None:
    if not line.text or line.box is None:
        return
    bx, by, bw, bh = line.box
    if bw <= 0 or bh <= 0:
        return

    scale_x = page_w / max(img_w, 1)
    scale_y = page_h / max(img_h, 1)
    x = bx * scale_x
    y_top = page_h - by * scale_y
    width = bw * scale_x
    height = bh * scale_y
    if width <= 0 or height <= 0:
        return

    is_vertical = bh > bw
    font_name = _VERTICAL_FONT if is_vertical else _HORIZONTAL_FONT
    fontsize = _font_size(width, height, is_vertical)

    c.saveState()
    try:
        if visible:
            c.setFillColorRGB(0, 0, 1)
        text_obj = c.beginText()
        text_obj.setFont(font_name, fontsize)
        text_obj.setTextRenderMode(0 if visible else 3)

        if is_vertical:
            text_obj.setTextOrigin(x + width * 0.5, y_top)
            text_len = len(line.text)
            if text_len > 1:
                target_pitch = height / text_len
                text_obj.setCharSpace(fontsize - target_pitch)
            text_obj.textOut(line.text)
        else:
            draw_y = y_top - height + max((height - fontsize) * 0.5, 0.0)
            text_obj.setTextOrigin(x, draw_y)
            natural_width = pdfmetrics.stringWidth(line.text, font_name, fontsize)
            if natural_width > 1e-6:
                text_obj.setHorizScale(100.0 * width / natural_width)
            text_obj.textOut(line.text)

        c.drawText(text_obj)
    finally:
        c.restoreState()


def write_searchable_pdf(
    dest: Path,
    pages: Sequence[PdfPage],
    *,
    visible_text: bool = False,
    dpi: float = DEFAULT_DPI,
) -> None:
    """複数ページの透明テキスト付き PDF をアトミックに書き出す。"""
    if not pages:
        raise ValueError("書き出すページがありません")
    if dpi <= 0:
        raise ValueError("dpi must be positive")
    _ensure_fonts()
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")

    first_w, first_h = pages[0].image.size
    c = canvas.Canvas(str(tmp), pagesize=(first_w * 72.0 / dpi, first_h * 72.0 / dpi))
    for page in pages:
        img = page.image.convert("RGB")
        img_w, img_h = img.size
        page_w = img_w * 72.0 / dpi
        page_h = img_h * 72.0 / dpi
        c.setPageSize((page_w, page_h))

        buf = io.BytesIO()
        try:
            img.save(buf, format="JPEG", quality=92)
        except Exception:  # noqa: BLE001
            buf = io.BytesIO()
            img.save(buf, format="PNG")
        buf.seek(0)
        c.drawImage(
            ImageReader(buf),
            0,
            0,
            width=page_w,
            height=page_h,
            preserveAspectRatio=False,
            mask=None,
        )
        for line in page.lines:
            _draw_line(c, line, img_w, img_h, page_w, page_h, visible=visible_text)
        c.showPage()

    c.save()
    tmp.replace(dest)


__all__ = ["DEFAULT_DPI", "PDF_SUFFIX", "PdfPage", "write_searchable_pdf"]
