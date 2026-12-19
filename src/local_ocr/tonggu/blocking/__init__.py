"""Splitting a page into blocks of lines, as the released TongGuOCR pipeline does."""

from .config import CONFIG
from .dp_solver import segment_page
from .models import BlockResult, TextLine

__all__ = ["CONFIG", "BlockResult", "TextLine", "segment_page"]
