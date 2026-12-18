"""TongGuOCR（漢籍・写本 OCR）の試験。

モデルを実際に動かさず、資産定義・エンジン登録・関係トークン整形・推論呼び出しの
契約を確かめる。
"""

from __future__ import annotations

from unittest.mock import patch

from PIL import Image

from local_ocr.core import tonggu_assets
from local_ocr.engines import all_engines
from local_ocr.engines.paddle_vl import DEFAULT_PORT as PADDLE_PORT
from local_ocr.engines.tonggu import DEFAULT_PORT as TONGGU_PORT
from local_ocr.engines.tonggu import PROMPT, TongGuEngine, format_output
from local_ocr.engines.yigdzin import DEFAULT_PORT as YIGDZIN_PORT


def test_assets_layout_and_urls():
    assets = {a.key: a for a in tonggu_assets.required()}
    assert set(assets) == {"model", "mmproj", "font"}
    assert assets["model"].dest.parent.name == "tonggu"
    assert assets["mmproj"].dest.parent == assets["model"].dest.parent
    assert assets["font"].dest == tonggu_assets.font_path()
    assert assets["model"].url.startswith("https://huggingface.co/nakamura196/tonggu-ocr-gguf/resolve/")
    assert assets["mmproj"].url.startswith("https://huggingface.co/nakamura196/tonggu-ocr-gguf/resolve/")
    assert assets["font"].url.startswith("https://huggingface.co/nakamura196/tonggu-ocr-gguf/resolve/")
    assert "/resolve/main/" not in assets["model"].url
    assert "/resolve/main/" not in assets["mmproj"].url
    assert "/resolve/main/" not in assets["font"].url
    assert len(tonggu_assets.GGUF_REV) == 40
    assert assets["model"].approx_bytes > 0
    assert assets["mmproj"].approx_bytes > 0
    assert assets["font"].approx_bytes > 0


def test_registered_and_distinct_port():
    engines = {e.id: e for e in all_engines()}
    assert "tonggu-ocr" in engines
    assert isinstance(engines["tonggu-ocr"], TongGuEngine)
    assert len({8080, YIGDZIN_PORT, PADDLE_PORT, TONGGU_PORT}) == 4


def test_format_output_replaces_relation_tokens():
    raw = (
        "是降伏其心所有一切衆<right|down>去聲呼衆多生<left|up>"
        "𩔖不一之𢿙也<right|down>生<left|far_up>"
        "之𩔖若𡖉生若胎生若濕生若化"
    )
    assert format_output(raw) == (
        "是降伏其心所有一切衆\n"
        "去聲呼衆多生\n"
        "𩔖不一之𢿙也\n"
        "生\n"
        "之𩔖若𡖉生若胎生若濕生若化"
    )


def test_format_output_replaces_every_relation_token_in_the_vocabulary():
    """GGUF の語彙にある 24 種類。片側だけの 8 種類が本文に残っていた。"""
    xs = ("left", "right", "far_left", "far_right")
    ys = ("up", "down", "far_up", "far_down")
    tokens = [*xs, *ys, *(f"{x}|{y}" for x in xs for y in ys)]
    assert len(tokens) == 24
    for token in tokens:
        assert format_output(f"顰<{token}>毗") == "顰\n毗", token


def test_format_output_leaves_other_angle_brackets():
    assert format_output("甲<note>乙<a|b>丙") == "甲<note>乙<a|b>丙"


def test_format_output_handles_empty_and_plain_text():
    assert format_output("") == ""
    assert format_output("  生若有色若無色若有想若無想  ") == "生若有色若無色若有想若無想"
    assert format_output("甲乙<left|far_up>丙丁<|endoftext|>") == "甲乙\n丙丁"


def test_recognize_uses_text_recognition_prompt_and_preserves_raw():
    engine = TongGuEngine()
    img = Image.new("RGB", (64, 64), (255, 255, 255))
    raw_out = "子曰學而時習之<left|far_up>有朋自遠方來"

    with (
        patch.object(type(engine._rt), "ready", property(lambda self: True)),
        patch("local_ocr.engines.tonggu.ocr_call.recognize", return_value=raw_out) as mock_rec,
    ):
        res = engine.recognize(img)

    mock_rec.assert_called_once_with(engine._rt.endpoint, img, prompt=PROMPT)
    assert res.text == "子曰學而時習之\n有朋自遠方來"
    assert res.raw == raw_out
