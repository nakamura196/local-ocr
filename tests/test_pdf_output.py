"""透明テキスト付き PDF（core/pdf_output.py, cli.py）のテスト。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pytest
from PIL import Image

from local_ocr import cli
from local_ocr.core import pdf_input, pdf_output
from local_ocr.engines.base import Line, Result


def _extract_texts(pdf_path: Path) -> list[str]:
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        out: list[str] = []
        for i in range(len(doc)):
            page = doc[i]
            try:
                tp = page.get_textpage()
                try:
                    out.append(tp.get_text_bounded())
                finally:
                    tp.close()
            finally:
                page.close()
        return out
    finally:
        doc.close()


def test_searchable_pdf_embeds_horizontal_and_vertical_text(tmp_path: Path):
    img1 = Image.new("RGB", (600, 800), (255, 255, 255))
    img2 = Image.new("RGB", (400, 500), (255, 255, 255))
    dest = tmp_path / "searchable.pdf"

    pdf_output.write_searchable_pdf(
        dest,
        [
            pdf_output.PdfPage(
                image=img1,
                lines=[
                    Line(text="横書きのテスト", box=(40, 60, 400, 40)),
                    Line(text="縦書き行", box=(500, 120, 40, 300)),
                    Line(text="枠なしは無視", box=None),
                    Line(text="", box=(10, 10, 50, 20)),
                ],
            ),
            pdf_output.PdfPage(
                image=img2,
                lines=[Line(text="二頁目の本文", box=(30, 50, 300, 36))],
            ),
        ],
        visible_text=False,
    )

    assert dest.is_file()
    assert not dest.with_name(dest.name + ".part").exists()
    texts = _extract_texts(dest)
    assert len(texts) == 2
    assert "横書きのテスト" in texts[0]
    assert "縦書き行" in texts[0]
    assert "枠なしは無視" not in texts[0]
    assert "二頁目の本文" in texts[1]

    # 透明テキストモードでは白い画像上に青い文字が描かれないこと。
    rendered = np.asarray(pdf_input.render_page(dest, 0, dpi=72.0))
    blue_pixels = int(
        np.sum((rendered[:, :, 2] > 200) & (rendered[:, :, 0] < 50) & (rendered[:, :, 1] < 50))
    )
    assert blue_pixels == 0


def test_searchable_pdf_visible_text_draws_blue_overlay(tmp_path: Path):
    img = Image.new("RGB", (400, 200), (255, 255, 255))
    dest = tmp_path / "visible.pdf"
    pdf_output.write_searchable_pdf(
        dest,
        [pdf_output.PdfPage(image=img, lines=[Line(text="確認用テキスト", box=(20, 40, 340, 60))])],
        visible_text=True,
    )
    rendered = np.asarray(pdf_input.render_page(dest, 0, dpi=144.0))
    blue_pixels = int(
        np.sum((rendered[:, :, 2] > 180) & (rendered[:, :, 0] < 80) & (rendered[:, :, 1] < 80))
    )
    assert blue_pixels > 50


def test_searchable_pdf_validation_errors(tmp_path: Path):
    with pytest.raises(ValueError):
        pdf_output.write_searchable_pdf(tmp_path / "empty.pdf", [])
    with pytest.raises(ValueError):
        pdf_output.write_searchable_pdf(
            tmp_path / "bad_dpi.pdf",
            [pdf_output.PdfPage(image=Image.new("RGB", (50, 50)), lines=[])],
            dpi=0,
        )


class _DummyEngine:
    id = "dummy"
    label = "Dummy"
    note = ""
    assets: tuple = ()
    platforms = frozenset({"darwin", "win32", "linux"})

    def available(self) -> bool:
        return True

    def prepare(self, on_progress) -> None:
        return None

    def shutdown(self) -> None:
        return None

    def recognize(self, image: Image.Image) -> Result:
        return Result(
            text="検索可能な行",
            lines=[Line(text="検索可能な行", box=(20, 30, 200, 36))],
        )


def test_cli_pdf_export_and_missing_out(monkeypatch, tmp_path: Path):
    img = tmp_path / "p1.png"
    Image.new("RGB", (300, 200), (255, 255, 255)).save(img)
    monkeypatch.setattr(cli, "_engine", lambda _id: _DummyEngine())

    # --out 無しはエラー
    assert cli.main([str(img), "--format", "pdf", "--quiet"]) == 1

    # --out 指定で透明テキスト付き PDF 出力
    out_pdf = tmp_path / "out.pdf"
    assert cli.main([str(img), "--format", "pdf", "--out", str(out_pdf), "--quiet"]) == 0
    assert "検索可能な行" in _extract_texts(out_pdf)[0]
