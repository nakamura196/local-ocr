"""端末から使う口。画面を開かずに、画面と同じ道具で同じ結果を出す。

**flet を取り込まない。** 画面の無いところ(サーバ・CI・他のスクリプトの中)でも
動くようにする。読む道具も TEI の組み立ても画面側と同じものを使うので、
出てくるものは画面で保存したものと一致する。

    local-ocr 画像.jpg
    local-ocr フォルダ --format tei --out out.xml
    local-ocr https://…/manifest.json --format tei --out out.xml
    local-ocr --list-engines
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from .core import export, fetch, formats, iiif, pdf_output, reading, source, tei
from .engines import Engine, Line, all_engines, runs_here
from .ui.i18n import current, engine_label, t


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)

    if args.list_engines:
        _list_engines()
        return 0

    bundle = _expand(args.paths, quiet=args.quiet)
    if not bundle.items:
        return _fail(t("cli.no_images"))

    try:
        engine = _engine(args.engine)
    except LookupError as exc:
        return _fail(str(exc))

    if engine.assets and not engine.available() and not args.fetch:
        size = fetch.human(fetch.total_bytes(engine.assets))
        return _fail(t("cli.not_fetched", engine=engine_label(engine), size=size))

    try:
        mode = reading.mode_for(engine, args.mode or None)
        region = reading.Region.parse(args.region)
    except ValueError:
        return _fail(t("cli.bad_option", modes=", ".join(reading.modes(engine)) or "-"))

    out = Path(args.out) if args.out else None
    if args.format == "pdf" and out is None:
        return _fail(t("cli.pdf_needs_out"))
    viz = Path(args.viz) if args.viz else None
    try:
        pages, texts, pdf_pages = _read(
            engine,
            bundle.items,
            out,
            quiet=args.quiet,
            mode=mode,
            region=region,
            viz=viz,
            keep_images=args.format == "pdf",
        )
    finally:
        engine.shutdown()
    if not pages:
        return 1

    if args.format == "pdf":
        assert out is not None
        try:
            pdf_output.write_searchable_pdf(out, pdf_pages, visible_text=args.pdf_visible)
        finally:
            for p in pdf_pages:
                p.image.close()
        _say(t("cli.wrote", name=out.name, pages=len(pages)), args.quiet)
        return 0

    if args.format == "tei":
        body = tei.build(pages, _meta(args, bundle, engine))
    elif args.format == "json":
        body = formats.build_json(pages)
    elif args.format == "ndl-xml":
        body = formats.build_ndl_xml(pages)
    else:
        body = "\n\n".join(texts).rstrip("\n") + "\n"

    if out is None:
        sys.stdout.write(body)
    else:
        writers = {
            "tei": export.write_tei,
            "json": export.write_json,
            "ndl-xml": export.write_ndl_xml,
            "text": export.write_text,
        }
        writers[args.format](out, body)
        _say(t("cli.wrote", name=out.name, pages=len(pages)), args.quiet)
    return 0


# --- 読む -----------------------------------------------------------------


def _read(
    engine: Engine,
    items: list[source.Item],
    out: Path | None,
    quiet: bool,
    mode: str = "",
    region: reading.Region | None = None,
    viz: Path | None = None,
    keep_images: bool = False,
) -> tuple[list[tei.Page], list[str], list[pdf_output.PdfPage]]:
    """1 ページずつ読む。1 ページこけても残りは読む(戻り値には入れない)。"""

    def on_progress(label: str, ratio: float | None) -> None:
        pct = f" {ratio * 100:.0f}%" if ratio is not None else ""
        _say(f"\r{label}{pct}", quiet, end="")

    reading.prepare(engine, mode, on_progress)
    _say("", quiet)

    pages: list[tei.Page] = []
    texts: list[str] = []
    pdf_pages: list[pdf_output.PdfPage] = []
    single = len(items) == 1
    for idx, item in enumerate(items, start=1):
        try:
            img = source.open_image(item)
            try:
                started = time.monotonic()
                result = reading.read(engine, img, region=region, mode=mode or None)
                width, height = img.size
                lines = result.lines or [Line(text=s) for s in result.text.splitlines() if s.strip()]
                if viz is not None:
                    viz_dest = _viz_dest(viz, item, idx, single)
                    export.write_viz(viz_dest, formats.draw_viz(img, lines))
                if keep_images:
                    pdf_pages.append(pdf_output.PdfPage(image=img.copy(), lines=lines))
            finally:
                img.close()
        except Exception as exc:  # noqa: BLE001 - 1 ページこけても残りは読む
            _fail(t("cli.failed", name=item.label, error=_reason(exc)))
            continue
        pages.append(
            tei.Page(
                lines=lines,
                width=width,
                height=height,
                image_url=_graphic_url(out, item),
            )
        )
        texts.append(result.text)
        _say(
            t(
                "cli.read",
                name=item.label,
                count=len(lines),
                chars=len(result.text),
                seconds=f"{time.monotonic() - started:.1f}",
            ),
            quiet,
        )
    return pages, texts, pdf_pages


def _viz_dest(viz: Path, item: source.Item, index: int, single: bool) -> Path:
    if single and viz.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        return viz
    stem = item.path.stem if item.path is not None else f"page_{index:04d}"
    if item.page_index is not None:
        return viz / f"viz_{stem}_p{item.page_index + 1:04d}.png"
    return viz / f"viz_{stem}.png"


def _graphic_url(out: Path | None, item: source.Item) -> str:
    """`<graphic url="…">`。書き出し先から見た相対の道にする。

    端末から使うときは、画像を勝手に写さない(画面側は隣に置くが、こちらは
    渡された場所を触らない方が驚きが無い)。相対にできないときだけ絶対の道になる。
    **取り寄せたページ(IIIF)は、その URL をそのまま指す。**
    """
    if item.path is None:
        return item.url
    dest = out or Path.cwd() / "_"
    return export.graphic_url(dest, item.path) or item.path.resolve().as_posix()


# --- 引数 -----------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="local-ocr", description=t("cli.description"))
    p.add_argument("paths", nargs="*", metavar="PATH", help=t("cli.help.paths"))
    p.add_argument("--engine", metavar="ID", default="", help=t("cli.help.engine"))
    p.add_argument(
        "--format",
        choices=("text", "tei", "json", "ndl-xml", "pdf"),
        default="text",
        help=t("cli.help.format"),
    )
    p.add_argument("--out", metavar="PATH", default="", help=t("cli.help.out"))
    p.add_argument("--viz", metavar="PATH", default="", help=t("cli.help.viz"))
    p.add_argument("--pdf-visible", action="store_true", help=t("cli.help.pdf_visible"))
    p.add_argument("--title", metavar="TEXT", default="", help=t("cli.help.title"))
    p.add_argument("--mode", metavar="MODE", default="", help=t("cli.help.mode"))
    p.add_argument("--region", metavar="X,Y,W,H", default="", help=t("cli.help.region"))
    p.add_argument("--fetch", action="store_true", help=t("cli.help.fetch"))
    p.add_argument("--quiet", "-q", action="store_true", help=t("cli.help.quiet"))
    p.add_argument("--list-engines", action="store_true", help=t("cli.help.list"))
    return p


def _expand(paths: list[str], quiet: bool = False) -> source.Bundle:
    """渡されたものを、読むページの並びに開く。

    フォルダはその中の画像に、IIIF マニフェストの URL はカンバスに開く
    (どちらの開き方も `core/source.py`。画面側と同じものを使う)。
    いくつも渡されたときは、**最初のものの題**を束の題にする。
    """
    out = source.Bundle(title="", items=[])
    for raw in paths:
        try:
            bundle = source.expand(raw, lang=current())
        except FileNotFoundError:
            _fail(t("cli.failed", name=raw, error=t("cli.not_found")))
            continue
        except ValueError as exc:
            _fail(t("cli.failed", name=raw, error=str(exc)))
            continue
        except iiif.ManifestError as exc:
            _fail(t(exc.key, **exc.kw))
            continue
        if source.is_url(raw):
            _say(t("cli.manifest", label=bundle.title, count=len(bundle.items)), quiet)
        if not out.items:
            out.title, out.origin = bundle.title, bundle.origin
        out.items += bundle.items
    return out


def _engine(engine_id: str) -> Engine:
    here = [e for e in all_engines() if runs_here(e)]
    if not engine_id:
        # 画面側と同じ既定。取得の要らないものを先に。
        ready = [e for e in here if not e.assets]
        return (ready or here)[0]
    for e in all_engines():
        if e.id == engine_id:
            if not runs_here(e):
                raise LookupError(t("cli.unsupported", engine=engine_label(e)))
            return e
    raise LookupError(t("cli.unknown_engine", engine=engine_id))


def _meta(args, bundle: source.Bundle, engine: Engine) -> tei.Meta:
    """TEI の見出し。題は `--title` > 束の題(フォルダ名・マニフェストの題)の順。"""
    items = bundle.items
    title = args.title or bundle.title or items[0].label
    # 出どころは、フォルダ名かマニフェストの URL。分からないときだけ枚数で代える。
    origin = bundle.origin or t("cli.source.many", count=len(items))
    return tei.Meta(title=title, engine=engine_label(engine), source=origin, language=current())


def _list_engines() -> None:
    for e in all_engines():
        if not runs_here(e):
            state = t("settings.state.unsupported", names=", ".join(sorted(e.platforms)))
        elif not e.assets:
            state = t("settings.state.none_needed")
        else:
            size = fetch.human(fetch.total_bytes(e.assets))
            key = "settings.state.fetched" if e.available() else "settings.state.not_fetched"
            state = t(key, size=size)
        print(f"{e.id:<16} {engine_label(e):<28} {state}")


# --- 知らせ ---------------------------------------------------------------
#
# 読んだ中身は標準出力、それ以外は標準エラーに出す。混ぜると、
# パイプで次の道具に渡したときに中身が汚れる。


def _reason(exc: Exception) -> str:
    """失敗の理由を、人が読める文字にする。

    IIIF 側は文面ではなく鍵を投げてくる(core は画面の言語を知らない)ので、
    ここで開く。開かずに出すと `iiif.error.image` とだけ出て、何も分からない。
    """
    if isinstance(exc, iiif.ManifestError):
        return t(exc.key, **exc.kw)
    return str(exc)


def _say(message: str, quiet: bool, end: str = "\n") -> None:
    if not quiet:
        print(message, file=sys.stderr, end=end, flush=True)


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
