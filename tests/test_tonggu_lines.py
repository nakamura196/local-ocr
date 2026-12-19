"""TongGuOCR with line positions. No model is run: the detector and the reader are fakes."""

from __future__ import annotations

from itertools import permutations

import numpy as np
import pytest
from PIL import Image

from local_ocr.core import fetch, reading, tonggu_assets
from local_ocr.engines.base import Result
from local_ocr.engines.tonggu import TongGuEngine
from local_ocr.tonggu import align, crop
from local_ocr.tonggu.pipeline import read_page


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_OCR_DATA_DIR", str(tmp_path))
    return tmp_path


def _put(assets) -> None:
    for a in assets:
        a.dest.parent.mkdir(parents=True, exist_ok=True)
        a.dest.write_bytes(b"x")


def _outline(x0: int, y0: int, x1: int, y1: int) -> list[float]:
    return [x0, y0, x1, y0, x1, y1, x0, y1]


# --- which box belongs to which text ---


def test_assign_finds_the_cheapest_pairing():
    rng = np.random.default_rng(0)
    for _ in range(50):
        cost = rng.random((4, 6))
        found = align.assign(cost)
        assert len(set(found)) == 4
        best = min(sum(cost[i, j] for i, j in enumerate(p)) for p in permutations(range(6), 4))
        assert sum(cost[i, j] for i, j in enumerate(found)) == pytest.approx(best)


def test_assign_refuses_more_rows_than_columns():
    with pytest.raises(ValueError, match="rows"):
        align.assign(np.zeros((2, 1)))


def test_a_line_the_detector_missed_gets_no_box_and_shifts_nobody():
    boxes = [(300, 0, 340, 200), (200, 0, 240, 200), (100, 0, 140, 200)]
    texts = ["甲乙丙丁戊", "子丑寅卯辰", "天地玄黃宇", "日月盈昃辰"]
    assert align.pair(texts, boxes, [texts[0], texts[2], texts[3]]) == [0, None, 1, 2]


def test_pair_handles_empty_input():
    assert align.pair([], [(0, 0, 1, 1)], [""]) == []
    assert align.pair(["甲"], [], []) == [None]


# --- cutting out a block ---


def test_lines_of_other_blocks_are_painted_over():
    page = np.full((200, 200, 3), 250, np.uint8)
    page[50:150, 60:80] = 0  # ours
    page[50:150, 100:120] = 0  # a neighbour reaching into the cut
    img = crop.block_image(page, (60, 50, 110, 150), [(60, 50, 80, 150)], [(100, 50, 120, 150)])
    assert img.width == img.height
    assert (np.asarray(img)[:, :, 0] == 0).sum() == 20 * 100


def test_a_large_block_is_shrunk_to_the_pixel_budget():
    page = np.zeros((3000, 3000, 3), np.uint8)
    img = crop.block_image(page, (0, 0, 3000, 3000), [(0, 0, 3000, 3000)], [])
    assert img.width * img.height <= crop.MAX_PIXELS


# --- a whole page ---


def test_a_page_is_read_in_blocks_and_every_line_gets_its_box():
    texts = ["甲乙丙丁", "子丑寅卯", "天地玄黃"]
    outlines = [_outline(x, 100, x + 40, 260) for x in (500, 440, 380)]
    calls: list[int] = []

    def read_lines(img: Image.Image, max_tokens: int) -> list[str]:
        calls.append(max_tokens)
        # The block first, then its lines one by one.
        return list(texts) if len(calls) == 1 else [texts[len(calls) - 2]]

    reads = read_page(Image.new("RGB", (600, 400), "white"), lambda _: outlines, read_lines)
    assert [r.text for r in reads] == texts
    assert [r.box for r in reads] == [(500, 100, 540, 260), (440, 100, 480, 260), (380, 100, 420, 260)]


def test_a_block_that_came_back_empty_falls_back_to_its_lines():
    outlines = [_outline(500, 100, 540, 260), _outline(440, 100, 480, 260)]
    answers = iter([[], ["甲乙"], ["丙丁"]])
    reads = read_page(
        Image.new("RGB", (600, 400), "white"), lambda _: outlines, lambda *_: next(answers)
    )
    assert [r.text for r in reads] == ["甲乙", "丙丁"]
    assert all(r.box for r in reads)


def test_no_lines_means_nothing_is_read():
    def read_lines(*_):
        raise AssertionError

    assert read_page(Image.new("RGB", (60, 40)), lambda _: [], read_lines) == []


# --- the engine ---


def test_the_mode_is_offered_only_when_its_files_can_be_had(monkeypatch):
    engine = TongGuEngine()
    monkeypatch.setattr(tonggu_assets, "LAYOUT_REV", None)
    assert engine.modes == ("text",)
    _put(tonggu_assets.layout())
    assert engine.modes == ("text", "lines")
    for a in tonggu_assets.layout():
        a.dest.unlink()
    monkeypatch.setattr(tonggu_assets, "LAYOUT_REV", "0" * 40)
    assert engine.modes == ("text", "lines")


def test_people_who_only_want_text_are_not_asked_for_more_files(monkeypatch):
    monkeypatch.setattr(tonggu_assets, "LAYOUT_REV", "0" * 40)
    engine = TongGuEngine()
    _put(engine.assets)
    assert engine.available()
    assert reading.mode_ready(engine, "text")
    assert not reading.mode_ready(engine, "lines")
    assert len(reading.all_assets(engine)) == len(engine.assets) + 3


def test_prepare_fetches_what_the_mode_needs(monkeypatch):
    monkeypatch.setattr(tonggu_assets, "LAYOUT_REV", "0" * 40)
    engine = TongGuEngine()
    fetched: list[str] = []
    monkeypatch.setattr(fetch, "download", lambda a, _p: fetched.append(a.dest.name))
    monkeypatch.setattr(engine, "prepare", lambda _p: None)
    reading.prepare(engine, "text", lambda *_: None)
    assert fetched == []
    reading.prepare(engine, "lines", lambda *_: None)
    assert fetched == ["features.onnx", "box.onnx", "mask.onnx"]


def _ready_engine(monkeypatch, outlines, answers) -> TongGuEngine:
    _put(tonggu_assets.layout())
    engine = TongGuEngine()
    monkeypatch.setattr(type(engine._rt), "ready", property(lambda _self: True))
    engine._detector = lambda _pixels: outlines
    left = iter(answers)
    monkeypatch.setattr(
        "local_ocr.engines.tonggu.ocr_call.complete", lambda *_a, **_k: (next(left), True)
    )
    return engine


def test_a_region_comes_back_in_page_coordinates(monkeypatch):
    engine = _ready_engine(
        monkeypatch,
        [_outline(60, 10, 90, 110), _outline(10, 10, 40, 110)],
        ["甲乙丙<left|far_up>丁戊己", "甲乙丙", "丁戊己"],
    )
    result = reading.read(
        engine, Image.new("RGB", (800, 600)), region=reading.Region(100, 200, 300, 300), mode="lines"
    )
    assert [(ln.text, ln.box) for ln in result.lines] == [
        ("甲乙丙", (160, 210, 30, 100)),
        ("丁戊己", (110, 210, 30, 100)),
    ]
    assert (result.check.placed, result.check.unplaced, result.check.problems) == (2, 0, [])


def test_a_page_without_lines_is_read_as_it_is(monkeypatch):
    engine = _ready_engine(monkeypatch, [], [])
    monkeypatch.setattr(engine, "recognize", lambda _img: Result(text="甲"))
    assert reading.read(engine, Image.new("RGB", (80, 60)), mode="lines").text == "甲"
