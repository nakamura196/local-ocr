"""PDF 直接入力（core/pdf_input.py, source.py, ui/state.py, cli.py）のテスト。"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from local_ocr import cli
from local_ocr.core import pdf_input, source
from local_ocr.engines.base import Line, Result
from local_ocr.ui.state import Job


def _make_pdf(path: Path, colors: list[tuple[int, int, int]], size: tuple[int, int] = (72, 108)) -> Path:
    """Pillow で本物の PDF（単ページまたは複数ページ）を作る。"""
    pages = [Image.new("RGB", size, color) for color in colors]
    pages[0].save(
        path,
        format="PDF",
        resolution=72.0,
        save_all=len(pages) > 1,
        append_images=pages[1:],
    )
    return path


def test_pdf_page_count_and_render_single_and_multi(tmp_path: Path):
    pdf = _make_pdf(tmp_path / "book.pdf", [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
    assert pdf_input.is_pdf(pdf) is True
    assert pdf_input.page_count(pdf) == 3

    bundle = source.expand(str(pdf))
    assert bundle.title == "book"
    assert bundle.origin == "book.pdf"
    assert [i.label for i in bundle.items] == ["book.pdf p.1", "book.pdf p.2", "book.pdf p.3"]
    assert [i.page_index for i in bundle.items] == [0, 1, 2]

    # 72x108 pt を 144 DPI (2x) で描くと 144x216 px になる。
    p0 = pdf_input.render_page(pdf, 0, dpi=144.0)
    assert p0.size == (144, 216)
    r, g, b = p0.getpixel((10, 10))
    assert r > 240 and g < 15 and b < 15

    # source.open_image 経由でも各ページが正しい色で開く。
    p1 = source.open_image(bundle.items[1])
    r1, g1, b1 = p1.getpixel((10, 10))
    assert g1 > 240 and r1 < 15 and b1 < 15

    p2 = source.open_image(bundle.items[2])
    r2, g2, b2 = p2.getpixel((10, 10))
    assert b2 > 240 and r2 < 15 and g2 < 15


def test_folder_expands_mixed_images_and_pdfs_in_natural_order(tmp_path: Path):
    Image.new("RGB", (20, 20), (255, 255, 255)).save(tmp_path / "1.png")
    _make_pdf(tmp_path / "2.pdf", [(255, 0, 0), (0, 255, 0)])
    Image.new("RGB", (20, 20), (255, 255, 255)).save(tmp_path / "10.png")

    bundle = source.expand(str(tmp_path))
    assert [i.label for i in bundle.items] == ["1.png", "2.pdf p.1", "2.pdf p.2", "10.png"]
    assert [i.page_index for i in bundle.items] == [None, 0, 1, None]


def test_job_load_release_and_reload_for_pdf_page(tmp_path: Path):
    pdf = _make_pdf(tmp_path / "doc.pdf", [(255, 0, 0), (0, 0, 255)])
    bundle = source.expand(str(pdf))
    job = Job.of(bundle.items[1])
    assert job.page_index == 1

    img1 = job.load()
    assert img1.width > 0 and job.width == img1.width
    job.release()
    assert job.image is None

    img2 = job.load()
    r, g, b = img2.getpixel((10, 10))
    assert b > 240 and r < 15 and g < 15


def test_corrupt_pdf_and_out_of_range_errors(tmp_path: Path):
    bad = tmp_path / "broken.pdf"
    bad.write_text("not a pdf", encoding="utf-8")
    with pytest.raises(ValueError):
        pdf_input.page_count(bad)
    with pytest.raises(ValueError):
        pdf_input.render_page(bad, 0)

    good = _make_pdf(tmp_path / "one.pdf", [(255, 255, 255)])
    with pytest.raises(IndexError):
        pdf_input.render_page(good, 1)
    with pytest.raises(IndexError):
        pdf_input.render_page(good, -1)
    with pytest.raises(ValueError):
        pdf_input.render_page(good, 0, dpi=0)


class _DummyEngine:
    id = "dummy"
    label = "Dummy"
    note = ""
    assets: tuple = ()
    platforms = frozenset({"darwin", "win32", "linux"})

    def __init__(self) -> None:
        self.count = 0

    def available(self) -> bool:
        return True

    def prepare(self, on_progress) -> None:
        return None

    def shutdown(self) -> None:
        return None

    def recognize(self, image: Image.Image) -> Result:
        self.count += 1
        return Result(
            text=f"page-{self.count}",
            lines=[Line(text=f"page-{self.count}", box=(0, 0, 10, 10))],
        )


def test_cli_reads_multipage_pdf_and_handles_corrupt_pdf(monkeypatch, tmp_path: Path, capsys):
    pdf = _make_pdf(tmp_path / "multi.pdf", [(255, 0, 0), (0, 255, 0)])
    monkeypatch.setattr(cli, "_engine", lambda _id: _DummyEngine())

    rc = cli.main([str(pdf), "--quiet"])
    assert rc == 0
    assert capsys.readouterr().out == "page-1\n\npage-2\n"

    bad = tmp_path / "bad.pdf"
    bad.write_text("corrupt", encoding="utf-8")
    rc_bad = cli.main([str(bad), "--quiet"])
    assert rc_bad == 1
