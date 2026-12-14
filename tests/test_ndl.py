"""NDL の 2 つ（ndl-lite / ndl-koten-lite）のうち、モデルが無くても見られるところ。

**モデルは CI に無い**（合わせて 230MB）。ここで見るのは、版面の組み立て・読み順・
取得先の決め方といった、こちらが書いた部分。モデルを通した結果が上流と合うことは、
`src/local_ocr/ndl/__init__.py` に書いたとおり手元で突き合わせて確かめてある。
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from local_ocr.core import ndl_assets
from local_ocr.engines import all_engines
from local_ocr.ndl import classes, order
from local_ocr.ndl.detect import DEIM, Detection, suppress_overlapping_regions
from local_ocr.ndl.layout import build_page
from local_ocr.ndl.recognize import (
    Parseq,
    clean_ja_punctuation_spaces,
    load_charset,
    read_cascade,
)

DATA = Path(__file__).parent / "data"


# --- 取得するもの -------------------------------------------------------------

def test_models_are_pinned_to_a_commit():
    """枝の名前で指していると、上流が差し替えた日に別のモデルが降ってくる。"""
    for asset in ndl_assets.koten() + ndl_assets.lite():
        commit = asset.url.split("/")[5]
        assert re.fullmatch(r"[0-9a-f]{40}", commit), asset.url
        assert asset.url.startswith("https://raw.githubusercontent.com/ndl-lab/")


def test_each_model_has_its_own_place():
    assets = ndl_assets.koten() + ndl_assets.lite()
    assert len({a.key for a in assets}) == len(assets)
    assert len({a.dest for a in assets}) == len(assets)


def test_paths_match_what_the_pipelines_ask_for():
    assert set(ndl_assets.paths(ndl_assets.koten())) == {"detector", "recognizer"}
    assert set(ndl_assets.paths(ndl_assets.lite())) == {
        "detector", "short", "medium", "long"
    }


def test_both_engines_are_on_the_list():
    engines = {e.id: e for e in all_engines()}
    assert {"ndl-lite", "ndl-koten-lite"} <= set(engines)
    for engine in (engines["ndl-lite"], engines["ndl-koten-lite"]):
        # 取得するものがあり、無いうちは使えない、と答えること。
        assert engine.assets
        assert engine.available() == all(a.fetched() for a in engine.assets)


# --- 文字の一覧 ---------------------------------------------------------------

@pytest.mark.parametrize("name", ["koten", "lite"])
def test_charset_matches_the_models(name: str):
    """モデルの出口は 7142 通り。0 が行の終わりなので、文字は 7141 個。"""
    charset = load_charset(name)
    assert len(charset) == 7141
    # **先頭は半角スペース。** 両端を削る書き方を入れると、以後 1 字ずつずれる。
    assert charset[0] == " "
    assert "\n" not in charset


def test_the_two_charsets_are_not_interchangeable():
    assert load_charset("koten") != load_charset("lite")


# --- 種類の一覧 ---------------------------------------------------------------

def test_taxonomies_differ_where_they_should():
    assert len(classes.KOTEN.names) == 16
    assert len(classes.LITE.names) == 17
    # 4 番の日本語名が違う。取り違えると、割注が注として出る。
    assert classes.KOTEN.org_name(4) == "注"
    assert classes.LITE.org_name(4) == "割注"
    # 古典籍には表組の種類が無い。
    assert classes.KOTEN.index("block_table") == -1
    assert classes.LITE.index("block_table") == 15


# --- 版面の組み立て -----------------------------------------------------------

def _line(taxonomy, name, box, conf=0.9, count=2.0):
    return Detection(taxonomy.index(name), conf, box, count)


def test_lines_go_inside_the_text_block_that_holds_them():
    t = classes.LITE
    page = build_page(
        1000, 1000, "x", t,
        [
            _line(t, "text_block", (100, 100, 400, 900)),
            _line(t, "line_main", (110, 120, 150, 880)),
            _line(t, "line_main", (160, 120, 200, 880)),
            _line(t, "line_main", (700, 120, 740, 880)),  # ブロックの外
        ],
        score_thr=0.1, use_block_ad=True,
    )
    block = page.find("TEXTBLOCK")
    assert block is not None
    assert len(block.findall("LINE")) == 2
    # ブロックに入らなかった行は、ページ直下に置かれる。
    assert len(page.findall("LINE")) == 1


def test_blocks_other_than_lines_are_kept_as_blocks():
    t = classes.LITE
    page = build_page(
        1000, 1000, "x", t,
        [_line(t, "block_fig", (10, 10, 90, 90)), _line(t, "line_main", (200, 10, 240, 900))],
        score_thr=0.1, use_block_ad=True,
    )
    assert [b.get("TYPE") for b in page.findall("BLOCK")] == ["図版"]
    assert len(page.findall(".//LINE")) == 1


def test_low_confidence_lines_are_dropped():
    t = classes.KOTEN
    page = build_page(
        1000, 1000, "x", t,
        [_line(t, "line_main", (10, 10, 50, 900), conf=0.2)],
        score_thr=0.3, use_block_ad=False,
    )
    assert page.findall(".//LINE") == []


# --- 読み順 -------------------------------------------------------------------

def _page_with(boxes, conf=0.9):
    page = ET.Element("PAGE", {"WIDTH": "1000", "HEIGHT": "1000"})
    for x, y, w, h in boxes:
        ET.SubElement(page, "LINE", {
            "TYPE": "本文", "X": str(x), "Y": str(y), "WIDTH": str(w), "HEIGHT": str(h),
            "CONF": f"{conf:0.3f}",
        })
    return page


def test_vertical_text_reads_right_to_left():
    page = _page_with([(100, 50, 40, 800), (200, 50, 40, 800), (300, 50, 40, 800)])
    order.apply(page, smoothing=False)
    assert [e.get("X") for e in page.findall("LINE")] == ["300", "200", "100"]


def test_horizontal_text_reads_top_to_bottom():
    page = _page_with([(50, 300, 800, 40), (50, 100, 800, 40), (50, 200, 800, 40)])
    order.apply(page, smoothing=False)
    assert [e.get("Y") for e in page.findall("LINE")] == ["100", "200", "300"]


def test_a_line_found_twice_is_kept_once():
    """同じ行が二重に見つかることがある。確からしさの高い方を残す。"""
    page = ET.Element("PAGE", {"WIDTH": "1000", "HEIGHT": "1000"})
    for x, y, w, h, conf in [(100, 50, 40, 800, 0.4), (101, 52, 39, 796, 0.9)]:
        ET.SubElement(page, "LINE", {
            "TYPE": "本文", "X": str(x), "Y": str(y), "WIDTH": str(w), "HEIGHT": str(h),
            "CONF": f"{conf:0.3f}",
        })
    order.apply(page, smoothing=False)
    kept = page.findall("LINE")
    assert len(kept) == 1
    assert kept[0].get("CONF") == "0.900"


def test_an_empty_page_does_not_fall_over():
    page = _page_with([])
    order.apply(page, smoothing=True)
    assert page.findall("LINE") == []


def test_one_line_does_not_fall_over():
    page = _page_with([(100, 50, 40, 800)])
    order.apply(page, smoothing=True)
    assert len(page.findall("LINE")) == 1


def test_a_real_page_keeps_its_reading_order():
    """上流の試し画像（表のあるページ）の版面を、そのまま並べ直してみる。

    入力は上流が組み立てたものをそのまま置いてある。期待する並びはこちらの出力。
    **読み順に手を入れたら、ここが必ず動く。** 動いたときは、直したのか
    壊したのかを、版面を見て確かめてから期待値を更新する。
    """
    page = ET.parse(DATA / "ndl_lite_layout.xml").getroot()
    order.apply(page, smoothing=True)
    got = [
        f"{e.get('X')},{e.get('Y')},{e.get('WIDTH')},{e.get('HEIGHT')}"
        for e in page.findall(".//LINE")
    ]
    want = (DATA / "ndl_lite_order.txt").read_text(encoding="utf-8").split()
    assert got == want


# --- v2.0.0 モデル定義・DEIM 6 出力・重複抑制 ---------------------------------

def test_lite_models_match_v2_release():
    """NDLOCR-Lite は v2.0.0 (261124) の 4 モデルを指している。"""
    assets = ndl_assets.lite()
    assert ndl_assets.LITE_COMMIT == "1f3adc7af311af1ce4cbbd4d9089f30781d01313"
    names = [a.dest.name for a in assets]
    assert all("261124" in name for name in names), names


@pytest.mark.parametrize("num_outputs, expected_count", [(3, 100.0), (4, 3.0), (6, 2.0)])
def test_deim_reads_char_counts_across_output_variants(
    monkeypatch, tmp_path, num_outputs: int, expected_count: float
):
    """3 出力 / 4 出力 / 6 出力 (v2.0.0) のいずれでも DEIM.detect が正しく動く。"""

    class _FakeSession:
        def get_inputs(self):
            return [
                SimpleNamespace(name="images", shape=[1, 3, 1024, 1024]),
                SimpleNamespace(name="orig_target_sizes", shape=[1, 2]),
            ]

        def get_outputs(self):
            return [SimpleNamespace(name=f"out{i}") for i in range(num_outputs)]

        def run(self, _names, _feeds):
            labels = np.array([[2, 2]], dtype=np.int64)  # 1-based → class_index=1 (line_main)
            boxes = np.array([[[100, 100, 300, 200], [500, 500, 600, 600]]], dtype=np.float32)
            scores = np.array([[0.9, 0.1]], dtype=np.float32)  # 2 件目は閾値 0.25 未満で落ちる
            outs = [labels, boxes, scores]
            if num_outputs >= 4:
                outs.append(np.array([[expected_count, 1.0]], dtype=np.float32))
            if num_outputs == 6:
                outs.append(np.array([[1.0, 0.0]], dtype=np.float32))  # markdown_style
                outs.append(np.array([[0.0, 0.0]], dtype=np.float32))  # extra
            return outs

    monkeypatch.setattr("local_ocr.ndl.detect._session", lambda *_a, **_k: _FakeSession())
    detector = DEIM(tmp_path / "dummy.onnx", classes.LITE)
    dets = detector.detect(Image.new("RGB", (1024, 1024)))
    assert len(dets) == 1
    assert dets[0].class_index == 1
    assert dets[0].pred_char_count == pytest.approx(expected_count)
    assert dets[0].box == (100, 100, 300, 200)


def test_deim_rejects_invalid_overlap_threshold(tmp_path):
    with pytest.raises(ValueError):
        DEIM(tmp_path / "dummy.onnx", classes.LITE, overlap_threshold=1.5)
    with pytest.raises(ValueError):
        DEIM(tmp_path / "dummy.onnx", classes.LITE, overlap_threshold=-0.1)


def test_suppress_overlapping_regions_drops_contained_same_class():
    big = Detection(1, 0.9, (0, 0, 100, 100), 3.0)
    small_inside = Detection(1, 0.8, (10, 10, 50, 50), 3.0)  # 100% 包含
    kept = suppress_overlapping_regions([big, small_inside], overlap_threshold=0.9)
    assert kept == [big]


def test_suppress_overlapping_regions_keeps_below_threshold():
    big = Detection(1, 0.9, (0, 0, 100, 100), 3.0)
    partial = Detection(1, 0.8, (80, 0, 120, 100), 3.0)  # 50% のみ重なり
    kept = suppress_overlapping_regions([big, partial], overlap_threshold=0.9)
    assert kept == [big, partial]


def test_suppress_overlapping_regions_keeps_different_classes():
    """text_block (0) とその中の line_main (1) は別クラスなので両方残る。"""
    block = Detection(0, 0.95, (0, 0, 200, 200), 100.0)
    line = Detection(1, 0.9, (10, 10, 50, 190), 3.0)
    kept = suppress_overlapping_regions([block, line], overlap_threshold=0.9)
    assert kept == [block, line]


def test_suppress_overlapping_regions_disabled_and_edge_cases():
    big = Detection(1, 0.9, (0, 0, 100, 100), 3.0)
    small = Detection(1, 0.8, (10, 10, 50, 50), 3.0)
    zero = Detection(1, 0.8, (10, 10, 10, 50), 3.0)
    same = Detection(1, 0.85, (0, 0, 100, 100), 3.0)
    assert suppress_overlapping_regions([big, small], overlap_threshold=0.0) == [big, small]
    kept = suppress_overlapping_regions([big, zero, same], overlap_threshold=0.9)
    assert kept == [big, zero, same]


# --- PARSeq 縦書き回転・句読点スペース除去・カスケード ------------------------

def test_clean_ja_punctuation_spaces():
    assert clean_ja_punctuation_spaces("今日 は 、 晴れ 。 ") == "今日 は、晴れ。"
    assert clean_ja_punctuation_spaces("Hello world、 テスト 。A B") == "Hello world、テスト。A B"


@pytest.mark.parametrize(
    "vertical_ratio, expect_rotated",
    [(0.8, True), (1.0, False)],
)
def test_parseq_vertical_ratio_rotates_near_square_crops(
    monkeypatch, tmp_path, vertical_ratio: float, expect_rotated: bool
):
    """w=100, h=85 は vertical_ratio=0.8 で左 90 度回転し、1.0 では回転しない。"""
    seen_tensors: list[np.ndarray] = []

    class _FakeParseqSession:
        def __init__(self, *_a, **_k):
            pass

        def get_inputs(self):
            return [SimpleNamespace(name="x", shape=[1, 3, 24, 64])]

        def get_outputs(self):
            return [SimpleNamespace(name="y")]

        def run(self, _names, feeds):
            seen_tensors.append(feeds["x"])
            # charset = " あ、。" → indices [2, 1, 3, 1, 4, 0] = "あ 、 。"
            logits = np.full((1, 6, 5), -10.0, dtype=np.float32)
            for step, idx in enumerate([2, 1, 3, 1, 4, 0]):
                logits[0, step, idx] = 10.0
            return [logits]

    monkeypatch.setattr("local_ocr.ndl.recognize.onnxruntime.InferenceSession", _FakeParseqSession)
    rec = Parseq(
        tmp_path / "dummy.onnx",
        " あ、。",
        resample=Image.Resampling.BILINEAR,
        vertical_ratio=vertical_ratio,
        strip_punctuation_spaces=True,
    )
    # 上半分を赤 (255,0,0)、下半分を青 (0,0,255) にした w=100, h=85 画像。
    # 左 90 度回転すると左半分が赤・右半分が青になり、上端の左右で色が変わる。
    img = Image.new("RGB", (100, 85), (0, 0, 255))
    img.paste((255, 0, 0), (0, 0, 100, 42))

    text = rec.read(img)
    assert text == "あ、。"
    tensor = seen_tensors[0][0]  # (3, 24, 64), BGR
    top_left_r = tensor[2, 2, 2]
    top_right_r = tensor[2, 2, 61]
    if expect_rotated:
        assert top_left_r > 0.5 and top_right_r < -0.5
    else:
        assert top_left_r > 0.5 and top_right_r > 0.5


def test_read_cascade_promotes_and_splits_long_horizontal():
    """short(>=25) → medium(>=45) → long(>=98 かつ横長) → 左右分割結合が動く。"""

    class _StubRec:
        def __init__(self, fn):
            self.fn = fn

        def read(self, crop: Image.Image) -> str:
            return self.fn(crop)

    short = _StubRec(lambda c: "A" * 10 if c.width == 50 else "B" * 25)
    medium = _StubRec(lambda c: "M" * 30 if c.width == 60 else "C" * 45)
    long_rec = _StubRec(
        lambda c: "L" * 98 if c.width == 200 else ("X" if c.width == 100 else "Z")
    )
    crops = [
        Image.new("RGB", (50, 20)),   # hint=3 → short で完結 (10字)
        Image.new("RGB", (60, 20)),   # hint=3 → short(25字) → medium で完結 (30字)
        Image.new("RGB", (200, 20)),  # hint=2 → medium(45字) → long(98字, 横長) → 左右分割 (100px×2)
    ]
    out = read_cascade(short, medium, long_rec, crops, [3.0, 3.0, 2.0])
    assert out == ["A" * 10, "M" * 30, "XX"]
