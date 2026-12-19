"""TongGuOCR（漢籍・写本 OCR）が要るものの定義。

PaddleOCR-VL と同じ形（GGUF ペア: テキスト本体 + 画像エンコーダ mmproj）。

  - GGUF (model / mmproj): jzzh2004/TongGuOCR（Apache-2.0、土台は GLM-OCR MIT）を、
    このプロジェクトが自分で GGUF に変換したもの（元モデルは safetensors のみ配布。
    詳しい経緯は NOTICE）。**上げるときはここの URL を差し替える。**
"""

from __future__ import annotations

from pathlib import Path

from .assets import Asset
from .paths import data_dir

GGUF_REV = "ad4d1be93245ab59d7d1a91612b8fb5ca0dbaeee"
GGUF_REPO = f"https://huggingface.co/nakamura196/tonggu-ocr-gguf/resolve/{GGUF_REV}"


def _dir() -> Path:
    return data_dir() / "tonggu"


def font_path() -> Path:
    """拡張漢字（Unicode Plane 2: Ext-B〜F, I）を表示するためのフォールバックフォント。"""
    return _dir() / "Jigmo2.ttf"


def required() -> list[Asset]:
    d = _dir()
    return [
        Asset(
            key="model",
            label="文字を読む部分",
            url=f"{GGUF_REPO}/TongGuOCR-Q8_0.gguf",
            dest=d / "TongGuOCR-Q8_0.gguf",
            approx_bytes=799_901_152,
        ),
        Asset(
            key="mmproj",
            label="画像を見る部分",
            url=f"{GGUF_REPO}/TongGuOCR-mmproj-f16.gguf",
            dest=d / "TongGuOCR-mmproj-f16.gguf",
            approx_bytes=869_018_336,
        ),
        Asset(
            key="font",
            label="拡張漢字フォント",
            url=f"{GGUF_REPO}/Jigmo2.ttf",
            dest=font_path(),
            approx_bytes=35_661_996,
        ),
    ]


def missing() -> list[Asset]:
    return [a for a in required() if not a.fetched()]


# --- Line positions (optional) ----------------------------------------------
#
# The line detector of TongGuOCR (Apache-2.0), converted to ONNX by this project. Only
# fetched by people who choose "With line positions", so it is not part of `required()`.

LAYOUT_REPO = "https://huggingface.co/nakamura196/tonggu-ocr-layout-onnx"
# The commit to fetch. If it were None the mode would be offered only where the files are
# already in place (see `layout_offered`).
LAYOUT_REV: str | None = "8c457b76f57d21f4edffb97c1a185be8f43f0b67"


def layout_dir() -> Path:
    return _dir() / "layout"


def layout() -> list[Asset]:
    d = layout_dir()
    return [
        Asset(
            key=f"layout-{name}",
            label="行を探す部分",
            url=f"{LAYOUT_REPO}/resolve/{LAYOUT_REV}/{name}.onnx",
            dest=d / f"{name}.onnx",
            approx_bytes=size,
        )
        for name, size in (
            ("features", 103_822_306),
            ("box", 8_949_117),
            ("mask", 10_494_202),
        )
    ]


def layout_missing() -> list[Asset]:
    return [a for a in layout() if not a.fetched()]


def layout_offered() -> bool:
    """Whether the files can be had: published, or already here."""
    return LAYOUT_REV is not None or not layout_missing()
