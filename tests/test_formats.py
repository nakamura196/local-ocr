"""JSON・NDL 形式 XML・可視化画像（core/formats.py, export.py, cli.py）のテスト。"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from local_ocr import cli
from local_ocr.core import export, formats, tei
from local_ocr.engines.base import Line, Result


def _sample_page(url: str = "dir/p001.jpg") -> tei.Page:
    return tei.Page(
        lines=[
            Line(text="縦書き行", box=(100, 20, 40, 300)),
            Line(text="横書き行 <A&B>", box=(10, 400, 250, 30)),
            Line(text="枠なし行", box=None),
        ],
        width=600,
        height=800,
        image_url=url,
    )


# --- JSON ---------------------------------------------------------------------

def test_build_json_single_page_matches_ndl_schema():
    raw = formats.build_json([_sample_page()])
    assert "縦書き行" in raw  # ensure_ascii=False
    data = json.loads(raw)
    assert data["imginfo"] == {
        "img_width": 600,
        "img_height": 800,
        "img_path": "dir/p001.jpg",
        "img_name": "p001.jpg",
    }
    lines = data["contents"][0]
    assert len(lines) == 3
    assert lines[0] == {
        "boundingBox": [[100, 20], [100, 320], [140, 20], [140, 320]],
        "id": 0,
        "isVertical": "true",
        "text": "縦書き行",
        "isTextline": "true",
    }
    assert lines[1]["isVertical"] == "false"
    assert lines[2]["boundingBox"] == []
    assert lines[2]["isVertical"] == "false"


def test_build_json_multiple_pages_wrapped():
    raw = formats.build_json([_sample_page("a.jpg"), _sample_page("b.jpg")])
    data = json.loads(raw)
    assert "pages" in data
    assert [p["imginfo"]["img_name"] for p in data["pages"]] == ["a.jpg", "b.jpg"]


# --- NDL XML ------------------------------------------------------------------

def test_build_ndl_xml_structure_and_escaping():
    xml_text = formats.build_ndl_xml([_sample_page("sub/page1.jpg"), _sample_page("")])
    assert xml_text.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    root = ET.fromstring(xml_text)
    assert root.tag == "OCRDATASET"
    pages = root.findall("PAGE")
    assert len(pages) == 2
    assert pages[0].attrib == {"IMAGENAME": "page1.jpg", "WIDTH": "600", "HEIGHT": "800"}
    assert pages[1].get("IMAGENAME") == "page_0002"

    lines = pages[0].findall("LINE")
    assert len(lines) == 3
    assert lines[0].attrib == {
        "TYPE": "本文",
        "X": "100",
        "Y": "20",
        "WIDTH": "40",
        "HEIGHT": "300",
        "STRING": "縦書き行",
    }
    assert lines[1].get("STRING") == "横書き行 <A&B>"
    assert lines[2].get("X") == "0" and lines[2].get("WIDTH") == "0"


# --- 可視化画像 ---------------------------------------------------------------

def test_draw_viz_draws_boxes_without_mutating_source():
    src = Image.new("RGB", (200, 200), (255, 255, 255))
    lines = [
        Line(text="ok", box=(20, 30, 60, 80)),
        Line(text="no-box", box=None),
        Line(text="empty", box=(10, 10, 0, 20)),
        Line(text="clamped", box=(-10, -10, 500, 500)),
    ]
    out = formats.draw_viz(src, lines)
    assert src.getpixel((20, 30)) == (255, 255, 255)  # 元画像は不変
    assert out.getpixel((20, 30)) == (220, 40, 40)    # 枠の左上が赤く描かれる
    assert out.getpixel((50, 70)) == (255, 255, 255)  # 枠の内側は白のまま


def test_write_viz_png_and_jpeg_atomic(tmp_path: Path):
    img = Image.new("RGB", (40, 40), (10, 20, 30))
    for name in ("nested/viz_a.png", "viz_b.jpg"):
        dest = tmp_path / name
        export.write_viz(dest, img)
        assert dest.is_file()
        assert not dest.with_name(dest.name + ".part").exists()
        with Image.open(dest) as reopened:
            assert reopened.size == (40, 40)


# --- CLI 統合 -----------------------------------------------------------------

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
            text="一行目\n二行目",
            lines=[
                Line(text="一行目", box=(10, 10, 80, 20)),
                Line(text="二行目", box=(10, 40, 80, 20)),
            ],
        )


def test_cli_json_ndl_xml_and_viz(monkeypatch, tmp_path: Path, capsys):
    img1 = tmp_path / "p1.png"
    img2 = tmp_path / "p2.png"
    Image.new("RGB", (120, 100), (255, 255, 255)).save(img1)
    Image.new("RGB", (120, 100), (255, 255, 255)).save(img2)

    monkeypatch.setattr(cli, "_engine", lambda _id: _DummyEngine())

    # 1 枚 JSON → 標準出力 + 可視化画像を単一ファイルで出力
    viz_file = tmp_path / "out_viz.png"
    rc = cli.main([str(img1), "--format", "json", "--viz", str(viz_file), "--quiet"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["contents"][0][0]["text"] == "一行目"
    assert viz_file.is_file()

    # 複数枚 NDL XML → ファイル出力 + 可視化画像をフォルダ出力
    xml_out = tmp_path / "bundle.xml"
    viz_dir = tmp_path / "viz_dir"
    rc = cli.main([
        str(img1), str(img2), "--format", "ndl-xml", "--out", str(xml_out),
        "--viz", str(viz_dir), "--quiet",
    ])
    assert rc == 0
    root = ET.fromstring(xml_out.read_text(encoding="utf-8"))
    assert len(root.findall("PAGE")) == 2
    assert (viz_dir / "viz_p1.png").is_file()
    assert (viz_dir / "viz_p2.png").is_file()


def test_cli_viz_multipage_pdf_keeps_every_page(monkeypatch, tmp_path: Path):
    """複数ページの PDF に --viz を指定しても、各ページが上書きされずに保存される。"""
    pdf = tmp_path / "book.pdf"
    pages = [Image.new("RGB", (100, 100), c) for c in ((255, 0, 0), (0, 255, 0))]
    pages[0].save(pdf, format="PDF", resolution=72.0, save_all=True, append_images=pages[1:])

    monkeypatch.setattr(cli, "_engine", lambda _id: _DummyEngine())
    viz_dir = tmp_path / "viz_pdf"
    rc = cli.main([str(pdf), "--viz", str(viz_dir), "--quiet"])
    assert rc == 0
    assert sorted(p.name for p in viz_dir.iterdir()) == [
        "viz_book_p0001.png",
        "viz_book_p0002.png",
    ]
