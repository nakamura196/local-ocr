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

GGUF_REV = "44d99fdaade923d945f373704b820ae4c97ad04b"
GGUF_REPO = f"https://huggingface.co/nakamura196/tonggu-ocr-gguf/resolve/{GGUF_REV}"


def _dir() -> Path:
    return data_dir() / "tonggu"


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
    ]


def missing() -> list[Asset]:
    return [a for a in required() if not a.fetched()]
