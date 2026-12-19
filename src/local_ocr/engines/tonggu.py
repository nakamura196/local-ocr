"""TongGuOCR（漢籍・写本 OCR、llama.cpp 経由）。

GLM-OCR（0.9B）を土台に 84,083 語彙へ拡張した視覚言語モデル。敦煌写本などの
手書きや異体字に強く、縦書き・双行割注の読み順を空間関係トークンで出力する。
常駐の llama-server を内側で立ち上げ、OpenAI 互換の窓口に投げる仕組みは
PaddleOCR-VL や Yigdzin-1 と同じ。**別の GGUF を別のポートで動かすので、
自分の `Runtime` を持つ**（`core/runtime.py`）。

読み方は 2 つ。"text" は画像をそのまま 1 回で読み、文字だけを返す（既定）。"lines" は
公式と同じく、行を探す部品（`local_ocr/tonggu/`、ONNX）で行を見つけ、塊ごとに読んで、
行の位置も付ける。部品は選んだ人だけが取得する（`tonggu_assets.layout()`）。
"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image

from ..core import assets as core_assets
from ..core import ocr as ocr_call
from ..core import tonggu_assets
from ..core.assets import Asset
from ..core.runtime import Runtime
from ..tonggu.detect import LayoutDetector
from ..tonggu.pipeline import read_page
from .base import Check, Line, Progress, Result

# 8080: gateway、8081: Yigdzin、8082: PaddleOCR-VL。衝突しない別ポートを使う。
PORT_PREF_KEY = "port_tonggu"
DEFAULT_PORT = 8083
PROMPT = "Text Recognition:"

# TongGuOCR が出力する 24 種類の行間関係トークン。左右と上下の組（`<left|far_up>` 等）が
# 16 種類、片側だけ（`<left>`, `<far_down>` 等）が 8 種類で、GGUF の語彙と 1 対 1 で合う。
# どれも改行に置き換えて読みやすく整える。
_RELATION_TOKEN = re.compile(
    r"<(?:far_)?(?:(?:left|right)(?:\|(?:far_)?(?:up|down))?|up|down)>"
)
# `--special` 有効時に末尾等へ混ざり得る制御トークン（`<|endoftext|>` 等）は落とす。
_CONTROL_TOKEN = re.compile(r"<\|[^|>]*\|>")


def _dest(key: str) -> Path:
    """必要なファイルの置き場所を `tonggu_assets.required()` の定義から引く。

    ここで別にファイル名を書かない。1 か所（`core/tonggu_assets.py`）だけを
    直せば済む。
    """
    return next(a.dest for a in tonggu_assets.required() if a.key == key)


def format_output(raw: str) -> str:
    """関係トークンを改行に置き換え、制御トークンと余分な空白を落とす。"""
    if not raw:
        return ""
    cleaned = _CONTROL_TOKEN.sub("", raw)
    lines = [line.strip() for line in _RELATION_TOKEN.sub("\n", cleaned).splitlines()]
    return "\n".join(line for line in lines if line)


class TongGuEngine:
    id = "tonggu-ocr"
    label = "TongGuOCR（漢籍・写本）"
    note = "初回だけ 1.7GB ほど取得します。写本や異体字に強く、縦書き・割注も読みます。"
    platforms = frozenset({"darwin", "win32"})

    def __init__(self) -> None:
        self._rt = Runtime(
            model_path=_dest("model"),
            mmproj_path=_dest("mmproj"),
            missing=tonggu_assets.missing,
            port_pref_key=PORT_PREF_KEY,
            default_port=DEFAULT_PORT,
            # 関係トークン（`<left|far_up>` 等）はトークナイザ上で特殊トークン扱いのため、
            # 既定の `/v1/chat/completions` では除去されて 1 行に繋がってしまう。
            extra_args=("--special",),
        )
        self._detector: LayoutDetector | None = None

    @property
    def modes(self) -> tuple[str, ...]:
        return ("text", "lines") if tonggu_assets.layout_offered() else ("text",)

    def mode_assets(self, mode: str) -> list[Asset]:
        """What a mode needs on top of `assets`."""
        return tonggu_assets.layout() if mode == "lines" else []

    @property
    def assets(self) -> list[Asset]:
        return tonggu_assets.required()

    def available(self) -> bool:
        return not tonggu_assets.missing()

    def prepare(self, on_progress: Progress) -> None:
        # **取得より先に見る。** 同梱漏れに 1.7GB 落とし終わってから気づくのは遅い。
        if core_assets.server_path() is None:
            raise RuntimeError(
                "OCR の本体（llama-server）が同梱されていません。"
                "開発中は ./scripts/fetch-binaries.zsh を実行してください"
            )
        if tonggu_assets.missing():
            self._rt.fetch_missing(on_progress)
        if not self._rt.ready:
            on_progress("OCR を起動しています（初回は少し待ちます）", None)
            self._rt.start()
            if not self._rt.wait_ready():
                raise RuntimeError(f"OCR を起動できませんでした\n{self._rt.failure()}".rstrip())

    def recognize(self, img: Image.Image) -> Result:
        if not self._rt.ready:
            raise RuntimeError("先に準備を済ませてください")
        raw = ocr_call.recognize(self._rt.endpoint, img, prompt=PROMPT)
        return Result(text=format_output(raw), raw=raw)

    def recognize_placed(self, img: Image.Image) -> Result:
        """The lines in reading order, each with its box where one could be told."""
        if not self._rt.ready:
            raise RuntimeError("先に準備を済ませてください")
        if self._detector is None:
            self._detector = LayoutDetector(tonggu_assets.layout_dir())

        def read_lines(piece: Image.Image, max_tokens: int) -> list[str]:
            raw, _ = ocr_call.complete(
                self._rt.endpoint, piece, prompt=PROMPT, max_tokens=max_tokens
            )
            return format_output(raw).splitlines()

        reads = read_page(img, self._detector, read_lines)
        if not reads:
            # No line found. Read the image as it is, as in "text".
            return self.recognize(img)
        lines = [Line(text=r.text, box=_xywh(r.box)) for r in reads]
        placed = sum(1 for ln in lines if ln.box is not None)
        return Result(
            text="\n".join(ln.text for ln in lines),
            lines=lines,
            check=Check(placed=placed, unplaced=len(lines) - placed),
        )

    def shutdown(self) -> None:
        self._detector = None
        self._rt.stop()


def _xywh(box: tuple[float, float, float, float] | None) -> tuple[int, int, int, int] | None:
    if box is None:
        return None
    x0, y0, x1, y1 = (round(v) for v in box)
    return x0, y0, x1 - x0, y1 - y0
