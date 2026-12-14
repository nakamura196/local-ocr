"""PDF をページ画像として開く入口（pypdfium2）。

本家 ndlocr-lite v2.0.0 と同じ方針で、**PDFium のオブジェクトをスレッド間で共有しない**。
ページ数を数えるときも 1 ページを描くときも、その都度 `PdfDocument` を開いて閉じる。
"""

from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

PDF_SUFFIX = "pdf"
DEFAULT_DPI = 200.0


def is_pdf(path: Path) -> bool:
    return path.suffix.lower().lstrip(".") == PDF_SUFFIX


def page_count(path: Path) -> int:
    """PDF のページ数を返す。壊れたファイルや PDF でないものは ValueError。"""
    try:
        doc = pdfium.PdfDocument(str(path))
    except Exception as exc:
        raise ValueError(f"PDF を開けませんでした: {path.name}") from exc
    try:
        return len(doc)
    finally:
        doc.close()


def render_page(path: Path, page_index: int, *, dpi: float = DEFAULT_DPI) -> Image.Image:
    """指定した 0 始まりの 1 ページだけを RGB の PIL Image として返す。"""
    if dpi <= 0:
        raise ValueError("dpi must be positive")
    try:
        doc = pdfium.PdfDocument(str(path))
    except Exception as exc:
        raise ValueError(f"PDF を開けませんでした: {path.name}") from exc
    try:
        total = len(doc)
        if page_index < 0 or page_index >= total:
            raise IndexError(f"page_index {page_index} out of range (0..{total - 1})")
        page = doc[page_index]
        try:
            bitmap = page.render(scale=dpi / 72.0)
            try:
                return bitmap.to_pil().convert("RGB")
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        doc.close()


__all__ = ["DEFAULT_DPI", "PDF_SUFFIX", "is_pdf", "page_count", "render_page"]
