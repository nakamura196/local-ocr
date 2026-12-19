"""作業画面。左に版面(枠の重ね描きつき)、右に読んだ行。

行を選ぶと対応する枠が光る(tei-scanner と同じ操作感)。枠を返さないエンジンでも
右側の並びは同じにして、画面の作りが読む道具によって変わらないようにする。

**「くらべる」に切り替えると、読む道具ごとの結果を横に並べる。** どれを版面に
重ねるかは利用者が選ぶ(`Job.primary`)。

**版面をドラッグすると範囲を選べる。** 「読む」はその範囲だけを読み、前の結果の
その部分(枠の中心が範囲に入る行)を入れ替える。読み方は設定画面で道具ごとに決める
(`AppState.mode_of`)。読むのは画面も端末も窓口も同じ芯(`core/reading.py`)。
"""

from __future__ import annotations

import asyncio
import io
import re
import time
import traceback
from pathlib import Path
from typing import TYPE_CHECKING

import flet as ft
from PIL import Image

from ..core import agree, export, fetch, formats, pdf_output, prefs, reading, source, tei
from ..core.reading import Region
from ..engines import Result
from . import status, theme
from .compare import COLUMN, ResultColumn
from .i18n import current, engine_label, engine_short, t
from .state import Doc, Job, Run

if TYPE_CHECKING:
    from ..app import App
    from ..engines import Engine

# 版面の拡大の上限。小さな切り抜きを無闇に引き伸ばしても粗くなるだけ。
MAX_ZOOM = 2.0
# 版面を画面へ送るときの細かさ。出す寸法の 2 倍(Retina の画面)まであれば粗く見えない。
PREVIEW_DENSITY = 2
# ページを行き来する帯の高さ。2 ページ以上のときだけ、版面の下に出す。
PAGER = 44


class WorkView:
    def __init__(self, ctx: App) -> None:
        self.ctx = ctx
        self.page = ctx.page
        self.state = ctx.state
        self.selected = -1
        # 版面を画面に送る分。**縮めてから送る**(`_preview`)。どの寸法で作ったかも持つ。
        self._picture: bytes | None = None
        self._picture_for = (0, 0)
        self._boxes: list[ft.Container] = []
        # 束を読んでいる途中で「中止」が押されたか。次のページに移る前に見る。
        self._cancel = False
        # いま束を読んでいる最中か。「くらべる」で読んでいるだけのときに
        # 帯のボタンが「中止」になってしまわないよう、別に持つ。
        self._reading_doc = False
        # ページを行き来する帯。1 枚だけのときは作らない。
        self.pager: ft.Container | None = None
        # 版面をどれだけ縮めて(拡げて)出しているか。枠の線の太さに使う。
        self._scale = 1.0
        self._rows: list[ft.Container] = []
        # 囲んだ範囲(元の画像の画素)。ページを移ると消す。
        self.region: Region | None = None
        self._drag_from: tuple[float, float] | None = None
        self._sel = ft.Container(
            visible=False,
            border=ft.Border.all(2, ft.Colors.TERTIARY),
            bgcolor=ft.Colors.with_opacity(0.12, ft.Colors.TERTIARY),
        )

        self.strip = status.Strip()
        self.panel = status.Panel()
        # 版面に重ねるので、下の絵が透けて文字が読みにくくならないよう幕を敷く。
        self.panel.control.bgcolor = ft.Colors.with_opacity(0.88, ft.Colors.SURFACE)
        self.stage = ft.Container(expand=True, alignment=ft.Alignment.CENTER, padding=16)
        self.body = ft.Container(expand=True)

        # 単独で読むときの右側。
        self.lines_list = ft.ListView(expand=True, spacing=2, padding=ft.Padding.all(8))
        # **「まとめて」は読みながら直す場所なので、行の一覧より広く取る。**
        # 枠を消しただけだと文字が縁にぴたりと付いて読みにくい。
        # 余白は content_padding で内側に入れる(外の Container だけだと、
        # 文字の折り返しが縁に触れる)。行間は 1.7 まで開ける。
        self.whole_text = ft.TextField(
            multiline=True,
            expand=True,
            border=ft.InputBorder.NONE,
            text_size=14,
            text_style=ft.TextStyle(height=1.7, font_family_fallback=theme.OCR_FONT_FALLBACK),
            content_padding=ft.Padding.symmetric(horizontal=16, vertical=12),
            on_change=self._on_text_edit,
        )
        self.count = theme.muted("")
        self.text_mode = ft.SegmentedButton(
            segments=[
                ft.Segment(value="lines", label=ft.Text(t("work.view.lines"), size=12)),
                ft.Segment(value="whole", label=ft.Text(t("work.view.whole"), size=12)),
            ],
            selected=["lines"],
            show_selected_icon=False,
            on_change=self._on_text_mode,
        )

        self.columns: list[ResultColumn] = []
        # 異同に色を付けるか。くらべる画面で切り替え、次の起動にも覚えておく。
        self.highlight = bool(prefs.get("compare_diff", True))
        self._agree_key: object = None
        self._agree: dict[str, tuple[set[int], float | None]] = {}

    @property
    def doc(self) -> Doc | None:
        return self.state.doc

    @property
    def many(self) -> bool:
        """2 ページ以上の束か。ページを行き来する帯を出すかどうかが、これで決まる。"""
        return bool(self.doc and self.doc.many)

    @property
    def compare(self) -> bool:
        return self.state.compare

    @property
    def compare_ids(self) -> set[str]:
        return self.state.compare_ids

    # --- 組み立て ---------------------------------------------------------
    def build(self) -> ft.Control:
        job = self.state.job
        doc = self.doc
        self.title = ft.Text(
            # 束のときは束の名前(フォルダ名・マニフェストの題)。
            # 1 ページごとの名前は、下の帯に出す。
            (doc.title if doc and doc.many else (job.source if job else "")),
            size=13,
            weight=ft.FontWeight.W_500,
            no_wrap=True,
            overflow=ft.TextOverflow.ELLIPSIS,
            max_lines=1,
        )
        self.engine_dd = self.ctx.engine_dropdown(width=300, on_change=self._on_engine)
        self.mode = ft.SegmentedButton(
            segments=[
                ft.Segment(value="one", label=ft.Text(t("work.mode.one"), size=12)),
                ft.Segment(value="compare", label=ft.Text(t("work.mode.compare"), size=12)),
            ],
            selected=["compare" if self.compare else "one"],
            show_selected_icon=False,
            on_change=self._on_mode,
        )
        self.engine_dd.visible = not self.compare
        self.run_button = ft.FilledButton(
            self._run_label(),
            icon=ft.Icons.PLAY_ARROW,
            on_click=(lambda _: self.start_compare()) if self.compare else (lambda _: self.start()),
        )
        self.clear_region_button = ft.IconButton(
            ft.Icons.HIGHLIGHT_OFF,
            tooltip=t("work.region.clear"),
            visible=self.region is not None,
            on_click=lambda _: self.clear_region(),
        )
        self.copy_button = ft.OutlinedButton(
            t("work.copy"), icon=ft.Icons.CONTENT_COPY, on_click=lambda _: self.copy()
        )

        self._build_body()
        if job is not None and job.image is None and (job.path is not None or job.url):
            # 前回の続きや、版面を手放したページ。画面が出てから開きに行く。
            self.page.run_task(self._ensure_image)
        return ft.Column(
            [
                theme.top_bar(
                    [
                        theme.back_button(lambda _: self.ctx.go("landing")),
                        ft.Container(content=self.title, width=170),
                        self.mode,
                        self.engine_dd,
                    ],
                    [
                        self.clear_region_button,
                        self.run_button,
                        self.copy_button,
                        theme.menu_button(
                            t("work.save"), ft.Icons.SAVE_OUTLINED, self._save_items()
                        ),
                        ft.IconButton(
                            ft.Icons.SETTINGS_OUTLINED,
                            tooltip=t("common.settings"),
                            on_click=lambda _: self.ctx.go("settings"),
                        ),
                    ],
                ),
                self.body,
                self.strip.control,
            ],
            spacing=0,
            expand=True,
        )

    def _save_items(self) -> list[ft.PopupMenuItem]:
        """保存の選び方。束のときだけ「このページ / すべてのページ」に分ける。

        **枚数を品書きに書かない。** 読み進めるたびに数が変わるので、
        作ったときの数が残っていると嘘になる。
        """
        if not self.many:
            return [
                ft.PopupMenuItem(
                    content=t("work.save.text"),
                    icon=ft.Icons.DESCRIPTION_OUTLINED,
                    on_click=lambda _: self.save("text"),
                ),
                ft.PopupMenuItem(
                    content=t("work.save.tei"),
                    icon=ft.Icons.CODE,
                    on_click=lambda _: self.save("tei"),
                ),
                ft.PopupMenuItem(
                    content=t("work.save.json"),
                    icon=ft.Icons.DATA_OBJECT,
                    on_click=lambda _: self.save("json"),
                ),
                ft.PopupMenuItem(
                    content=t("work.save.ndl_xml"),
                    icon=ft.Icons.CODE,
                    on_click=lambda _: self.save("ndl_xml"),
                ),
                ft.PopupMenuItem(
                    content=t("work.save.pdf"),
                    icon=ft.Icons.PICTURE_AS_PDF_OUTLINED,
                    on_click=lambda _: self.save("pdf"),
                ),
                ft.PopupMenuItem(
                    content=t("work.save.viz"),
                    icon=ft.Icons.IMAGE_OUTLINED,
                    on_click=lambda _: self.save("viz"),
                ),
            ]
        return [
            ft.PopupMenuItem(
                content=t("work.save.text.page"),
                icon=ft.Icons.DESCRIPTION_OUTLINED,
                on_click=lambda _: self.save("text", "page"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.text.all"),
                icon=ft.Icons.LIBRARY_BOOKS_OUTLINED,
                on_click=lambda _: self.save("text", "all"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.tei.page"),
                icon=ft.Icons.CODE,
                on_click=lambda _: self.save("tei", "page"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.tei.all"),
                icon=ft.Icons.CODE,
                on_click=lambda _: self.save("tei", "all"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.json.page"),
                icon=ft.Icons.DATA_OBJECT,
                on_click=lambda _: self.save("json", "page"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.json.all"),
                icon=ft.Icons.DATA_OBJECT,
                on_click=lambda _: self.save("json", "all"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.ndl_xml.page"),
                icon=ft.Icons.CODE,
                on_click=lambda _: self.save("ndl_xml", "page"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.ndl_xml.all"),
                icon=ft.Icons.CODE,
                on_click=lambda _: self.save("ndl_xml", "all"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.pdf.page"),
                icon=ft.Icons.PICTURE_AS_PDF_OUTLINED,
                on_click=lambda _: self.save("pdf", "page"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.pdf.all"),
                icon=ft.Icons.PICTURE_AS_PDF_OUTLINED,
                on_click=lambda _: self.save("pdf", "all"),
            ),
            ft.PopupMenuItem(
                content=t("work.save.viz.page"),
                icon=ft.Icons.IMAGE_OUTLINED,
                on_click=lambda _: self.save("viz", "page"),
            ),
        ]

    def _build_body(self) -> None:
        """左(版面)と右(結果)を組み立てる。束のときは版面の下にページの帯。"""
        right = self._compare_pane() if self.compare else self._single_pane()
        stage = ft.Stack([self.stage, self.panel.control], expand=True)
        self.pager = None
        left: ft.Control = (
            ft.Column([stage, self._pager()], spacing=0, expand=True) if self.many else stage
        )
        self.body.content = ft.Row(
            [left, ft.VerticalDivider(width=1), right],
            spacing=0,
            expand=True,
        )
        self._render()

    def _single_pane(self) -> ft.Control:
        self.pane_body = ft.Container(content=self.lines_list, expand=True)
        self.whole_pane = ft.Container(
            content=self.whole_text,
            expand=True,
            padding=ft.Padding.only(top=4, bottom=8),
        )
        return ft.Container(
            width=theme.RIGHT_PANE,
            content=ft.Column(
                [
                    _pane_header(
                        [
                            ft.Text(t("work.lines"), size=13, weight=ft.FontWeight.W_600),
                            self.count,
                            ft.Container(expand=True),
                            self.text_mode,
                        ]
                    ),
                    self.pane_body,
                ],
                spacing=0,
                expand=True,
            ),
        )

    def _compare_pane(self) -> ft.Control:
        self.columns = [
            ResultColumn(self, e) for e in self.state.usable if e.id in self.compare_ids
        ]
        picks: list[ft.Control] = []
        for engine in self.state.usable:
            ready = self._ready(engine)
            box = ft.Checkbox(
                label=engine_short(engine),
                # 字を小さく詰めて、道具 2 つ分の幅(602)に 5 つを 1 段で収める。
                label_style=ft.TextStyle(size=12),
                visual_density=ft.VisualDensity.COMPACT,
                value=engine.id in self.compare_ids and ready,
                disabled=not ready,
                tooltip=None if ready else t("compare.not_fetched.detail"),
                data=engine.id,
                on_change=self._on_pick,
            )
            # 札つきの Checkbox は、幅の上限をもらうと横いっぱいに伸びる。
            # 折り返す並びに直に置くと 1 行に 1 つになるので、名前の幅に縮めておく。
            picks.append(ft.Row([box], spacing=0, tight=True))
        columns: list[ft.Control] = []
        for i, col in enumerate(self.columns):
            if i:
                columns.append(ft.VerticalDivider(width=1))
            columns.append(col.build())
        if not columns:
            columns = [
                ft.Container(
                    content=theme.muted(t("compare.pick")),
                    padding=ft.Padding.all(16),
                )
            ]
        return ft.Container(
            width=self._right_width(),
            content=ft.Column(
                [
                    # **題名とスイッチを 1 段目、道具の選択を 2 段目に分ける。** 同じ段に
                    # 並べると、スイッチの札が幅を取り、道具 2 つ分の幅(602)では
                    # チェック欄が 3 段に折り返した。
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Row(
                                    [
                                        ft.Text(
                                            t("work.mode.compare"),
                                            size=13,
                                            weight=ft.FontWeight.W_600,
                                            expand=True,
                                        ),
                                        ft.Switch(
                                            label=t("compare.diff"),
                                            value=self.highlight,
                                            on_change=self._on_highlight,
                                        ),
                                    ],
                                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                ),
                                # 縦並びの中なら幅の上限が渡るので、wrap で折り返す。
                                ft.Row(picks, spacing=0, wrap=True),
                            ],
                            spacing=2,
                        ),
                        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
                        border=ft.Border.only(
                            bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)
                        ),
                    ),
                    # **横のスクロールバーは常に出す。** 列が窓に収まらないとき、
                    # 右の列は隠れる。バーが出ていないと、隠れていることに気づけない。
                    ft.Row(columns, spacing=0, expand=True, scroll=ft.ScrollMode.ALWAYS),
                ],
                spacing=0,
                expand=True,
            ),
        )

    # --- ページの帯(束のときだけ) -----------------------------------------
    #
    # **版面の下に置く。** 上帯に足すと、狭い窓(920px)で読む・コピー・保存が
    # 押し出される。ページの行き来は版面に付いている方が、目も動かさずに済む。

    def _pager(self) -> ft.Container:
        self.page_label = ft.Text("", size=12, weight=ft.FontWeight.W_500)
        self.page_name = theme.muted("", 11)
        self.page_name.no_wrap = True
        self.page_name.overflow = ft.TextOverflow.ELLIPSIS
        self.prev_button = ft.IconButton(
            ft.Icons.CHEVRON_LEFT,
            icon_size=20,
            tooltip=t("work.page.prev"),
            on_click=lambda _: self.show_page(self.doc.index - 1 if self.doc else 0),
        )
        self.next_button = ft.IconButton(
            ft.Icons.CHEVRON_RIGHT,
            icon_size=20,
            tooltip=t("work.page.next"),
            on_click=lambda _: self.show_page(self.doc.index + 1 if self.doc else 0),
        )
        self.done_chip = ft.Container()
        self.all_button = ft.FilledTonalButton(
            t("work.read.all"),
            icon=ft.Icons.PLAYLIST_PLAY,
            on_click=lambda _: self.toggle_all(),
        )
        bar = ft.Container(
            content=ft.Row(
                [
                    self.prev_button,
                    self.page_label,
                    self.next_button,
                    ft.Container(content=self.page_name, expand=True),
                    self.done_chip,
                    self.all_button,
                ],
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=6,
            ),
            height=PAGER,
            padding=ft.Padding.only(left=6, right=12),
            border=ft.Border.only(top=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        )
        # **先に持たせてから同期する。** `_sync_pager` は帯が無いときに何もしない
        # 作りなので、順を逆にすると、出来たての帯が空のまま画面に出る。
        self.pager = bar
        self._sync_pager()
        return bar

    def _sync_pager(self) -> None:
        """帯の表示を、いまのページと読み終えた数に合わせる。"""
        doc = self.doc
        if self.pager is None or doc is None:
            return
        self.page_label.value = t("work.page", index=doc.index + 1, total=doc.total)
        self.page_name.value = doc.current.source if doc.current else ""
        self.prev_button.disabled = doc.index <= 0 or self.state.busy
        self.next_button.disabled = doc.index >= doc.total - 1 or self.state.busy
        done = len(doc.read())
        self.done_chip.content = (
            theme.chip(
                ft.Icons.CHECK_CIRCLE_OUTLINE,
                t("work.read.done.count", done=done, total=doc.total),
                ft.Colors.PRIMARY if done >= doc.total else ft.Colors.ON_SURFACE_VARIANT,
            )
            if done
            else None
        )
        # 束を読んでいる間は「中止」になる。押せないボタンにすると、
        # 200 ページの途中で止める手立てが無くなる。
        running = self._reading_doc
        self.all_button.content = t("work.read.stop") if running else t("work.read.all")
        self.all_button.icon = ft.Icons.STOP if running else ft.Icons.PLAYLIST_PLAY
        # ほかの読み取り(1 つで読む・くらべる)の最中は、押せなくしておく。
        self.all_button.disabled = self.state.busy and not running

    def show_page(self, index: int) -> None:
        """ページを移る。版面が手元に無ければ、移ってから開きに行く。"""
        doc = self.doc
        if doc is None or self.state.busy or not 0 <= index < doc.total or index == doc.index:
            return
        doc.go(index)
        self.selected = -1
        self._picture = None
        self._set_region(None)
        self._render()
        self._sync_pager()
        self.page.update()
        self.page.run_task(self._ensure_image)

    async def _ensure_image(self) -> None:
        """いま出ているページの版面を用意する。取り寄せ(IIIF)もここを通る。

        **移った先で待たせない。** 版面が来るまでは「読み込んでいます」を出し、
        来たら描き直す。待っている間に別のページへ移られたら、その結果は捨てる。
        """
        job = self.state.job
        doc = self.doc
        if job is None or doc is None or job.image is not None:
            return
        if job.path is None and not job.url:
            return  # 貼り付けた画像を手放したあと。開き直す当てが無い
        index = doc.index
        self.panel.show(status.loading(t("work.loading.page")))
        self.page.update()
        try:
            await asyncio.to_thread(job.load)
        except Exception as exc:  # noqa: BLE001 - 画面に出して続けられるようにする
            traceback.print_exc()
            if self.doc is doc and doc.index == index:
                self.panel.show(status.explain(exc))
                self.page.update()
            return
        if self.doc is not doc or doc.index != index:
            # 待っている間に別のページへ移っている。いまの画面は触らない。
            job.release()
            return
        doc.keep_only(index)
        self._picture = None
        self._render()
        self.panel.hide()
        self.page.update()

    def _right_width(self) -> int:
        if not self.compare:
            return theme.RIGHT_PANE
        window = int(self.page.window.width or 1180)
        wanted = max(1, len(self.compare_ids)) * (COLUMN + 1)
        # 版面が細切れにならないよう、右側は窓の 6 割までに抑える。
        return max(COLUMN, min(wanted, int(window * 0.62)))

    # --- 描き直し ---------------------------------------------------------
    def _render(self) -> None:
        """job の中身から、版面・行・件数を作り直す。"""
        job = self.state.job
        self.stage.content = self._stage_content(job)
        lines = job.lines if job else []
        self.count.value = t("work.lines.count", count=len(lines)) if lines else ""
        self.whole_text.value = job.text if job else ""
        self._rows = [self._row(i, ln.text) for i, ln in enumerate(lines)]
        self.lines_list.controls = self._rows or [
            ft.Container(
                content=theme.muted(t("work.empty.lines")),
                padding=ft.Padding.all(12),
            )
        ]
        for col in self.columns:
            col.sync()

    def _stage_content(self, job: Job | None) -> ft.Control:
        self._boxes = []
        if job is None or job.image is None:
            if job is not None and (job.path is not None or job.url):
                # 開き直す当てがある。`_ensure_image` が持ってくるまでの受け皿。
                message = t("work.loading.page")
            else:
                message = t("work.text_only") if job is not None else t("work.no_image")
            return ft.Container(
                content=theme.muted(message),
                alignment=ft.Alignment.CENTER,
            )

        img = job.image
        bw, bh = self._budget()
        scale = min(bw / img.width, bh / img.height, MAX_ZOOM)
        self._scale = scale
        sw, sh = max(1, round(img.width * scale)), max(1, round(img.height * scale))

        if self._picture is None or self._picture_for != (sw, sh):
            self._picture = _preview(img, sw, sh)
            self._picture_for = (sw, sh)

        for i, line in enumerate(job.lines):
            if not line.box:
                continue
            x, y, w, h = line.box
            self._boxes.append(
                ft.Container(
                    left=x * scale,
                    top=y * scale,
                    width=max(2.0, w * scale),
                    height=max(2.0, h * scale),
                    border_radius=ft.BorderRadius.all(2),
                    tooltip=line.text,
                    on_click=self._select_handler(i),
                    data=i,
                )
            )
        self._paint_boxes()
        self._place_selection()

        return ft.Container(
            # ドラッグで範囲を選ぶ。枠のクリック(行を選ぶ)はそのまま効く。
            content=ft.GestureDetector(
                content=ft.Stack(
                    [
                        ft.Image(
                            src=self._picture,
                            width=sw,
                            height=sh,
                            fit=ft.BoxFit.FILL,
                            border_radius=ft.BorderRadius.all(6),
                        ),
                        *self._boxes,
                        self._sel,
                    ],
                    width=sw,
                    height=sh,
                ),
                on_pan_start=self._on_drag_start,
                on_pan_update=self._on_drag,
                on_pan_end=self._on_drag_end,
                drag_interval=30,
                mouse_cursor=ft.MouseCursor.PRECISE,
            ),
            alignment=ft.Alignment.CENTER,
        )

    # --- 範囲を囲む -------------------------------------------------------
    def _run_label(self) -> str:
        if self.compare:
            return t("work.run.compare")
        return t("work.run.region") if self.region is not None else t("work.run")

    def _on_drag_start(self, event) -> None:
        if self.state.busy:
            return
        pos = event.local_position
        self._drag_from = (pos.x, pos.y)
        self._drag_to((pos.x, pos.y))

    def _on_drag(self, event) -> None:
        if self._drag_from is None:
            return
        pos = event.local_position
        self._drag_to((pos.x, pos.y))

    def _drag_to(self, to: tuple[float, float]) -> None:
        (x0, y0), (x1, y1) = self._drag_from, to  # type: ignore[misc]
        s = self._scale or 1.0
        region = Region(
            round(min(x0, x1) / s), round(min(y0, y1) / s),
            round(abs(x1 - x0) / s), round(abs(y1 - y0) / s),
        )
        self.region = region
        self._place_selection()
        self.page.update()

    def _on_drag_end(self, _event=None) -> None:
        if self._drag_from is None:
            return
        self._drag_from = None
        job = self.state.job
        region = self.region
        # 小さすぎる範囲は、クリックのつもりの揺れとみなして捨てる。
        if region is not None and job is not None and job.image is not None:
            region = region.clip(*job.image.size)
        if region is None or region.w * self._scale < 8 or region.h * self._scale < 8:
            self._set_region(None)
        else:
            self._set_region(region)
            self.strip.plain(t("work.region.set"))
        self.page.update()

    def _place_selection(self) -> None:
        r, s = self.region, self._scale or 1.0
        self._sel.visible = r is not None
        if r is not None:
            self._sel.left, self._sel.top = r.x * s, r.y * s
            self._sel.width, self._sel.height = max(1.0, r.w * s), max(1.0, r.h * s)

    def _set_region(self, region: Region | None) -> None:
        self.region = region
        self._place_selection()
        self.clear_region_button.visible = region is not None
        self.run_button.content = self._run_label()

    def clear_region(self) -> None:
        self._set_region(None)
        self.strip.plain(t("work.region.hint"))
        self.page.update()

    def _budget(self) -> tuple[int, int]:
        """版面に使える大きさ。窓の寸法から引き算して決める。

        Flet 0.86 には「置かれた後の実寸」を教わる手立てが無いので、
        こちらで決めた寸法に版面を合わせる。少なめに見積もって、はみ出させない。
        """
        w = (self.page.window.width or 1180) - self._right_width() - 1 - 40
        h = (self.page.window.height or 780) - theme.TOP_BAR - 40 - 40 - 28
        if self.many:
            h -= PAGER  # ページを行き来する帯のぶん
        return max(260, int(w)), max(220, int(h))

    def _row(self, index: int, text: str) -> ft.Container:
        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        content=ft.Text(
                            str(index + 1), size=11, color=ft.Colors.ON_SURFACE_VARIANT
                        ),
                        width=26,
                    ),
                    ft.Text(
                        text,
                        size=13,
                        expand=True,
                        selectable=True,
                        font_family_fallback=theme.OCR_FONT_FALLBACK,
                    ),
                    # **1 行だけ持ち出せるようにする。** 校正は 1 行ずつ直すので、
                    # 全文をコピーして要る所を探す手間をここで省く。
                    ft.IconButton(
                        ft.Icons.CONTENT_COPY,
                        icon_size=14,
                        icon_color=ft.Colors.ON_SURFACE_VARIANT,
                        tooltip=t("work.copy.line"),
                        padding=ft.Padding.all(4),
                        on_click=self._copy_line_handler(text),
                    ),
                ],
                vertical_alignment=ft.CrossAxisAlignment.START,
            ),
            padding=ft.Padding.symmetric(horizontal=8, vertical=6),
            border_radius=ft.BorderRadius.all(8),
            bgcolor=self._row_color(index),
            on_click=self._select_handler(index),
            data=index,
        )

    def _row_color(self, index: int) -> str | None:
        return ft.Colors.with_opacity(0.14, ft.Colors.PRIMARY) if index == self.selected else None

    def _stroke(self) -> float:
        """枠の線の太さ。

        **線の太さは画面の点で決まるので、元画像の画素数では変わらない。**
        細く見えるのは、版面を縮めて出しているぶん枠が小さく詰まるため。
        大きく引き伸ばしているとき(小さな切り抜き)は、逆に線が頼りなくなるので、
        縮尺に合わせて少しだけ太くする。
        """
        return min(3.0, max(2.0, self._scale * 2.0))

    def _paint_boxes(self) -> None:
        stroke = self._stroke()
        for box in self._boxes:
            on = box.data == self.selected
            box.border = ft.Border.all(
                stroke + 1.5 if on else stroke,
                ft.Colors.PRIMARY if on else ft.Colors.with_opacity(0.75, ft.Colors.PRIMARY),
            )
            box.bgcolor = ft.Colors.with_opacity(0.22 if on else 0.06, ft.Colors.PRIMARY)

    # --- 操作 -------------------------------------------------------------
    def _select_handler(self, index: int):
        def handler(_event=None) -> None:
            self.select(index)

        return handler

    def select(self, index: int) -> None:
        self.selected = -1 if self.selected == index else index
        for i, row in enumerate(self._rows):
            row.bgcolor = self._row_color(i)
        self._paint_boxes()
        for col in self.columns:
            col.paint()
        self.page.update()

    def _on_mode(self, _event=None) -> None:
        self.state.compare = "compare" in (self.mode.selected or ["one"])
        # **画面ごと作り直す。** 同じ部品を別の親に入れ直すと、
        # それ以降の書き換えが画面に届かなくなる(Flet 0.86 で実測)。
        self.ctx.go("work")

    def _on_pick(self, event) -> None:
        engine_id = event.control.data
        if event.control.value:
            self.compare_ids.add(engine_id)
        else:
            self.compare_ids.discard(engine_id)
        self.ctx.go("work")

    def _on_text_mode(self, _event=None) -> None:
        whole = "whole" in (self.text_mode.selected or ["lines"])
        self.pane_body.content = self.whole_pane if whole else self.lines_list
        # 「まとめて」で直した分を、行の一覧にも映す。
        self._render()
        self.page.update()

    def _on_text_edit(self, _event=None) -> None:
        """まとめて直した文字を、コピーの元に反映する。"""
        result = self.state.job.result if self.state.job else None
        if result is not None:
            result.text = self.whole_text.value or ""

    def _on_engine(self, _event=None) -> None:
        self.strip.plain(t("work.engine.changed", engine=engine_label(self.state.engine)))
        self.page.update()

    # --- 異同の色 -------------------------------------------------------
    #
    # 版面に出している結果(primary)を基準にする。版面の列は「他の道具のどれかと
    # 合わない文字」(校正で見る所)、ほかの列は「版面の結果と合わない文字」。
    # 読めなかった列・まだ読んでいない列は、数に入れない。

    def agreement(self, engine_id: str) -> tuple[set[int], float | None]:
        """その列で色を付ける文字の位置と、版面の結果との一致率(版面の列と、比べる相手が無いときは None)。"""
        job = self.state.job
        texts = {}
        if self.highlight and job is not None:
            for eid in self.compare_ids:
                run = job.runs.get(eid)
                if run is not None and run.result is not None:
                    # 画面に並べる行を改行でつないだものを比べる(位置が行に戻せる)。
                    texts[eid] = "\n".join(ln.text for ln in run.lines)
        primary = job.primary if job else ""
        key = (primary, tuple(sorted(texts.items())))
        if key != self._agree_key:
            self._agree_key = key
            self._agree = self._compute_agreement(primary, texts)
        return self._agree.get(engine_id, (set(), None))

    @staticmethod
    def _compute_agreement(
        primary: str, texts: dict[str, str]
    ) -> dict[str, tuple[set[int], float | None]]:
        if primary not in texts or len(texts) < 2:
            return {}
        out: dict[str, tuple[set[int], float | None]] = {}
        others = {eid: text for eid, text in texts.items() if eid != primary}
        for eid, text in others.items():
            out[eid] = agree.compare(text, texts[primary])
        out[primary] = (agree.disputed(texts[primary], list(others.values())), None)
        return out

    def refresh_columns(self) -> None:
        """色の基準が変わったので、全部の列を描き直す(読み終えた・版面を替えた・切り替えた)。"""
        for col in self.columns:
            col.sync()

    def _on_highlight(self, event) -> None:
        self.highlight = bool(event.control.value)
        prefs.save(compare_diff=self.highlight)
        self.refresh_columns()
        self.page.update()

    def use_result(self, engine_id: str) -> None:
        """くらべた中から、版面に重ねる 1 つを選ぶ。"""
        job = self.state.job
        if job is None or engine_id not in job.runs:
            return
        job.primary = engine_id
        self.selected = -1
        self._render()  # 列も描き直す(色の基準が替わる)
        self.state.remember(job)
        self.page.update()

    def copy(self) -> None:
        job = self.state.job
        text = (job.text if job else "").strip()
        if not text:
            self.strip.plain(t("work.copy.empty"))
            self.page.update()
            return
        self.page.run_task(self._copy_async, text)

    def _copy_line_handler(self, text: str):
        def handler(_event=None) -> None:
            self.page.run_task(self._copy_line, text)

        return handler

    async def _copy_line(self, text: str) -> None:
        await self.page.clipboard.set(text)
        self.strip.plain(t("work.copy.line.done", chars=len(text)))
        self.page.update()

    async def _copy_async(self, text: str) -> None:
        await self.page.clipboard.set(text)
        self.strip.plain(t("work.copy.done", chars=len(text)))
        self.page.update()

    # --- 保存 -------------------------------------------------------------
    #
    # 対象は **いま版面に出ている結果**(`Job.primary`)。くらべているときは、
    # 「これを使う」で選んだものが保存される。コピーと同じ決まりにしてある。

    def save(self, kind: str, scope: str = "page") -> None:
        """`kind` は "text" / "tei" / "json" / "ndl_xml" / "viz"、`scope` は "page" か "all"。

        **書き出すのは読み終えたページだけ。** まだ読んでいないページを
        空のまま並べると、「読んだが何も無かった」ページと見分けが付かない。
        """
        doc = self.doc
        if scope == "all" and doc is not None:
            jobs = [job for job in doc.read() if job.text.strip()]
            empty_note = t("work.save.none_read")
        else:
            job = self.state.job
            jobs = [job] if job is not None and job.text.strip() else []
            empty_note = t("work.save.empty")
        if not jobs:
            self.strip.plain(empty_note)
            self.page.update()
            return
        if kind in ("tei", "json", "ndl_xml", "pdf", "viz"):
            # 版面の座標や画像そのものを使う形式は、版面の寸法が要る。
            jobs = [job for job in jobs if job.width and job.height]
            if kind == "viz":
                jobs = [job for job in jobs if job.image is not None or (job.path and job.path.is_file())]
            if not jobs:
                self.strip.show(
                    status.failed(t("work.save.no_image"), t("work.save.no_image.detail"))
                )
                self.page.update()
                return
        self.page.run_task(self._save_async, kind, jobs)

    async def _save_async(self, kind: str, jobs: list[Job]) -> None:
        suffixes = {
            "text": export.TEXT_SUFFIX,
            "tei": export.TEI_SUFFIX,
            "json": export.JSON_SUFFIX,
            "ndl_xml": export.NDL_XML_SUFFIX,
            "pdf": pdf_output.PDF_SUFFIX,
            "viz": export.VIZ_SUFFIX,
        }
        suffix = suffixes[kind]
        doc = self.doc
        if len(jobs) > 1 and doc is not None:
            stem = doc.title or "ocr"
        else:
            stem = jobs[0].path.stem if jobs[0].path else (jobs[0].source or "ocr")
        prefix = "viz_" if kind == "viz" else ""
        chosen = await self.ctx.picker.save_file(
            dialog_title=t(f"save.dialog.{kind}"),
            file_name=prefix + _safe_name(stem) + suffix,
            initial_directory=export.last_dir(),
        )
        if not chosen:
            return
        dest = Path(chosen)
        if dest.suffix.lower() != suffix and not (kind == "viz" and dest.suffix.lower() in {".jpg", ".jpeg"}):
            # 拡張子を選ばずに閉じられることがある。こちらで揃える。
            dest = dest.with_suffix(suffix)
        try:
            note = await asyncio.to_thread(self._write, kind, dest, jobs)
        except Exception as exc:  # noqa: BLE001 - 画面に出して続けられるようにする
            traceback.print_exc()
            self.strip.show(status.explain(exc))
            self.page.update()
            return
        export.remember_dir(dest)
        self.strip.plain(note)
        self.page.update()

    def _write(self, kind: str, dest: Path, jobs: list[Job]) -> str:
        """糸(スレッド)の中で書く。返すのは、画面の下に出す一言。"""
        many = len(jobs) > 1
        if kind == "text":
            # ページの切れ目は空行 1 つ。端末から使ったときと同じ形にする。
            export.write_text(dest, "\n\n".join(job.text.rstrip("\n") for job in jobs))
            return self._saved_note(dest, len(jobs), None)

        if kind == "pdf":
            opened: list[Image.Image] = []
            pdf_pages: list[pdf_output.PdfPage] = []
            try:
                for job in jobs:
                    if job.image is not None:
                        img = job.image
                    else:
                        img = source.open_image(
                            source.Item(job.source, job.path, job.url, job.page_index)
                        )
                        opened.append(img)
                    pdf_pages.append(pdf_output.PdfPage(image=img, lines=job.lines))
                pdf_output.write_searchable_pdf(dest, pdf_pages)
            finally:
                for img in opened:
                    img.close()
            return self._saved_note(dest, len(jobs), None)

        if kind == "viz":
            job = jobs[0]
            if job.image is not None:
                viz_img = formats.draw_viz(job.image, job.lines)
            else:
                raw = source.open_image(source.Item(job.source, job.path, job.url, job.page_index))
                try:
                    viz_img = formats.draw_viz(raw, job.lines)
                finally:
                    raw.close()
            export.write_viz(dest, viz_img)
            return self._saved_note(dest, 1, None)

        if kind in ("json", "ndl_xml"):
            pages = [
                tei.Page(
                    lines=job.lines,
                    width=job.width,
                    height=job.height,
                    image_url=job.url or (job.path.name if job.path else job.source),
                )
                for job in jobs
            ]
            if kind == "json":
                export.write_json(dest, formats.build_json(pages))
            else:
                export.write_ndl_xml(dest, formats.build_ndl_xml(pages))
            return self._saved_note(dest, len(jobs), None)

        beside = None
        pages_with_url: list[tuple[Job, str]] = []
        for job in jobs:
            url, made = self._graphic(dest, job, many)
            beside = beside or made
            pages_with_url.append((job, url))
        doc = self.doc
        export.write_tei(
            dest,
            self.state.tei(
                pages_with_url,
                title=doc.title if doc and doc.many else "",
                origin=doc.origin if doc else "",
            ),
        )
        return self._saved_note(dest, len(jobs), beside)

    def _graphic(self, dest: Path, job: Job, many: bool) -> tuple[str, Path | None]:
        """`<graphic url="…">` に書く道と、隣に置いた版面(置いたときだけ)。

        - 取り寄せたページ(IIIF)は、**その URL をそのまま指す**。どのパソコンでも開ける
        - 手元のファイルは、TEI から見た相対の道
        - 相対にできない(遠い・別のドライブ)ときは、1 枚なら隣に写す。
          **束のときは写さない**(何百枚も増やさない)。端末から使ったときと同じく、
          そのままの道を書く
        """
        if job.url:
            return job.url, None
        source = job.path if job.path is not None and job.path.is_file() else None
        if source is not None:
            url = export.graphic_url(dest, source)
            if url is not None:
                return url, None
            if many:
                return source.resolve().as_posix(), None
        if job.image is None:
            # 版面を手放したあと。隣に写せないので、道だけでも書く
            # (`<graphic>` の無い TEI より、開ける当てのある道の方がまし)。
            return (source.resolve().as_posix() if source is not None else ""), None
        made = export.image_beside(dest, job.image, source)
        return made.name, made

    def _saved_note(self, dest: Path, pages: int, beside: Path | None) -> str:
        if beside is not None:
            return t("work.save.done.with_image", name=dest.name, image=beside.name)
        if pages > 1:
            return t("work.save.done.pages", name=dest.name, pages=pages)
        return t("work.save.done", name=dest.name)

    def opened(self) -> None:
        """束(フォルダ・IIIF)を開いた直後。1 ページ目を出して、次にすることを言う。

        **黙って全部を読み始めない。** 何百ページの取り寄せと読み取りは、
        押してから始まる方がよい。1 枚だけのときは、これまでどおりすぐ読む。
        """
        doc = self.doc
        if doc is None:
            return
        # 版面を開きに行くのは `build()` が済ませている。ここで二重に頼まない
        # (IIIF では同じページを二度取り寄せることになる)。
        self.strip.plain(t("work.opened", count=doc.total))
        self.page.update()

    # --- 読み取り(1 つで読む) ---------------------------------------------
    def start(self, allow_fetch: bool = False) -> None:
        job = self._runnable_job()
        if job is None or self.state.busy:
            return
        engine = self.state.engine
        if not allow_fetch and self._needs_consent(engine):
            self._ask_consent(engine, lambda: self.start(allow_fetch=True))
            return
        self.page.run_task(self._run_all, job, [engine])

    # --- 読み取り(束をまとめて) -------------------------------------------
    #
    # **黙って始めない・途中で止められる・見ているページから先に出す。**
    # 200 ページの束では、この 3 つが無いと使い物にならない。

    def toggle_all(self) -> None:
        if self._reading_doc:
            self.stop()
        elif not self.state.busy:
            self.start_all()

    def stop(self) -> None:
        """いま読んでいるページまでで止める。押した 1 枚は最後まで読む。"""
        self._cancel = True
        self.strip.plain(t("work.read.stopping"))
        self.page.update()

    def start_all(self, allow_fetch: bool = False) -> None:
        doc = self.doc
        if doc is None or not doc.jobs or self.state.busy:
            return
        engine = self.state.engine
        if not allow_fetch and self._needs_consent(engine):
            self._ask_consent(engine, lambda: self.start_all(allow_fetch=True))
            return
        self.page.run_task(self._run_doc, doc, engine)

    async def _run_doc(self, doc: Doc, engine: Engine) -> None:
        # まだこの道具で読んでいないページだけを読む。読み直したいときのために、
        # 全部が読み終わっているときは、もう一度ぜんぶ読む。
        targets = [(i, job) for i, job in enumerate(doc.jobs) if engine.id not in job.runs]
        if not targets:
            targets = list(enumerate(doc.jobs))

        def on_progress(label: str, ratio: float | None) -> None:
            # 糸の中から呼ばれる。run_task は糸をまたいでも安全。
            self.page.run_task(self._show, engine.id, status.fetching(label, ratio), False)

        self.state.busy = True
        self._reading_doc = True
        self._cancel = False
        self.run_button.disabled = True
        self._sync_pager()
        self.panel.show(status.loading(t("work.preparing")))
        self.strip.show(status.loading(t("work.preparing")))
        self.page.update()

        done = failed = 0
        try:
            try:
                await asyncio.to_thread(
                    reading.prepare, engine, self.state.mode_of(engine), on_progress
                )
            except Exception as exc:  # noqa: BLE001 - 画面に出して続けられるようにする
                traceback.print_exc()
                report = status.explain(exc)
                self.panel.show(report)
                self.strip.show(report)
                return
            self.panel.hide()

            for index, job in targets:
                if self._cancel:
                    break
                self.strip.show(
                    status.loading(
                        t(
                            "work.read.progress",
                            index=index + 1,
                            total=doc.total,
                            name=job.source,
                        )
                    )
                )
                self.page.update()
                try:
                    image = await asyncio.to_thread(job.load)
                    started = time.monotonic()
                    result = await asyncio.to_thread(
                        reading.read, engine, image, mode=self.state.mode_of(engine)
                    )
                except Exception as exc:  # noqa: BLE001 - 1 ページこけても残りは読む
                    traceback.print_exc()
                    job.record(Run(engine_id=engine.id, error=status.explain(exc).message))
                    failed += 1
                    continue
                job.record(
                    Run(engine.id, result=result, seconds=time.monotonic() - started),
                    prefer=True,
                )
                done += 1
                if index == doc.index:
                    # 見ているページが読み終わったら、その場で出す。待たせない。
                    self.selected = -1
                    self._render()
                    self.panel.hide()
                else:
                    # 見ていないページの版面は抱えない(読んだ文字と枠は残る)。
                    job.release()
                self._sync_pager()
                self.page.update()
        finally:
            stopped = self._cancel
            self.state.busy = False
            self._reading_doc = False
            self._cancel = False
            self.run_button.disabled = False
            self._sync_pager()
            self.strip.plain(self._doc_report(done, failed, stopped))
            if self.state.job is not None and self.state.job.result is not None:
                self.state.remember(self.state.job)
            self.page.update()

    def _doc_report(self, done: int, failed: int, stopped: bool) -> str:
        if stopped:
            return t("work.read.all.stopped", count=done)
        if failed:
            return t("work.read.all.done.failed", count=done, failed=failed)
        return t("work.read.all.done", count=done)

    # --- 読み取り(くらべる) -----------------------------------------------
    def start_compare(self) -> None:
        job = self._runnable_job()
        if job is None or self.state.busy:
            return
        engines = [e for e in self.state.usable if e.id in self.compare_ids]
        if not engines:
            self.strip.plain(t("compare.pick"))
            self.page.update()
            return
        for col in self.columns:
            col.set_status(status.loading(t("work.waiting")))
        self.page.run_task(self._run_all, job, engines)

    def _runnable_job(self) -> Job | None:
        """読ませられるページ。**版面はまだ手元に無くてよい**(開く当てがあればよい)。

        束のページは、見ていない間は版面を手放してある。ここで「画像がありません」と
        突き放すと、戻ってきたページが読めなくなる。
        """
        job = self.state.job
        if job is not None and (job.image is not None or job.path is not None or job.url):
            return job
        self.panel.show(
            status.empty(
                t("work.no_image.title"),
                t("work.no_image.detail"),
                action=(t("work.no_image.action"), lambda: self.ctx.go("landing")),
            )
        )
        self.page.update()
        return None

    def _ready(self, engine: Engine) -> bool:
        return not engine.assets or engine.available()

    def _needs_consent(self, engine: Engine) -> bool:
        return bool(engine.assets) and not engine.available()

    def _ask_consent(self, engine: Engine, proceed) -> None:
        size = fetch.human(fetch.total_bytes(engine.assets))
        self.panel.show(
            status.empty(
                t("work.consent.title", engine=engine_label(engine), size=size),
                t("work.consent.detail"),
                action=(t("work.consent.action", size=size), proceed),
            )
        )
        self.page.update()

    # --- 動かす -----------------------------------------------------------
    #
    # **重い処理は糸(スレッド)へ、画面の書き換えはこのコルーチンの中で行う。**
    # 自前の糸から page.update() を呼ぶと、画面が途中の姿で止まる(0.86 で実測)。
    # 道具どうしは待ち合わせない。速い道具の結果は、遅い道具を待たずに出る。

    async def _run_all(self, job: Job, engines: list[Engine]) -> None:
        many = len(engines) > 1
        self.state.busy = True
        self.run_button.disabled = True
        opening = status.loading(
            t("work.reading.many", count=len(engines)) if many else t("work.preparing")
        )
        self.panel.show(opening)
        self.strip.show(opening)
        self.page.update()
        try:
            # **版面はここで 1 回だけ用意する。** 道具ごとに開きに行かせると、
            # くらべるときに同じページを人数ぶん取り寄せることになる。
            if job.image is None:
                try:
                    await asyncio.to_thread(job.load)
                    self._picture = None
                except Exception as exc:  # noqa: BLE001 - 画面に出して続けられるようにする
                    traceback.print_exc()
                    report = status.explain(exc)
                    self.panel.show(report)
                    self.strip.show(report)
                    return
            await asyncio.gather(*(self._run_one(job, e, many) for e in engines))
            self.selected = -1
            self._render()
            self.panel.hide()
            self._report(job, engines)
        finally:
            self.state.busy = False
            self.run_button.disabled = False
            self.page.update()

    async def _run_one(self, job: Job, engine: Engine, many: bool) -> None:
        col = self._column(engine.id)

        def on_progress(label: str, ratio: float | None) -> None:
            # 糸の中から呼ばれる。run_task は糸をまたいでも安全。
            self.page.run_task(self._show, engine.id, status.fetching(label, ratio), many)

        if many and self._needs_consent(engine):
            # くらべるときに 1.8GB を黙って落とし始めない。
            note = status.failed(t("compare.not_fetched"), t("compare.not_fetched.detail"))
            job.record(Run(engine_id=engine.id, error=note.message))
            if col:
                col.set_status(note)
                col.sync()
            self.page.update()
            return

        working = status.loading(
            t("work.reading.with", engine=engine_label(engine)) if many else t("work.reading")
        )
        await self._show(engine.id, working, many)

        started = time.monotonic()
        try:
            await asyncio.to_thread(
                reading.prepare, engine, self.state.mode_of(engine), on_progress
            )
            # 下ごしらえの分は読んだ時間に混ぜない(1 回目だけ何十秒もかかるため)。
            prepared = time.monotonic()
            region = self.region
            result = await asyncio.to_thread(
                reading.read,
                engine,
                job.image,
                region=region,
                mode=self.state.mode_of(engine),
            )
            if region is not None:
                result = _merged(job, engine.id, result, region)
        except Exception as exc:  # noqa: BLE001 - 1 つ失敗しても残りは読む
            report = status.explain(exc)
            job.record(Run(engine_id=engine.id, error=report.message))
            traceback.print_exc()
            if col:
                col.set_status(report)
                col.sync()
            else:
                self.panel.show(report)
            self.strip.show(report)
            self.page.update()
            return

        job.record(
            Run(
                engine.id,
                result=result,
                seconds=time.monotonic() - prepared,
                prepare_seconds=prepared - started,
            ),
            # 1 つで読んだときは、いま読んだ道具の結果を版面に出す。
            prefer=not many,
        )
        # 結果が入れば、その列の状態表示は sync が引っ込める。
        # 読み終えた列が増えると、ほかの列の色も変わるので全部描き直す。
        self.refresh_columns()
        if not job.primary or job.primary == engine.id:
            # 最初に読み終えた道具を版面に出す。待たせない。
            self._render()
            self.panel.hide()
        self.page.update()

    async def _show(self, engine_id: str, report: status.Report, many: bool) -> None:
        """状態を、その道具の列(くらべるとき)か、画面ぜんたい(1 つで読むとき)に出す。"""
        col = self._column(engine_id)
        if col:
            col.set_status(report)
        if not many:
            self.panel.show(report)
        self.strip.show(report)
        self.page.update()

    def _column(self, engine_id: str) -> ResultColumn | None:
        return next((c for c in self.columns if c.engine.id == engine_id), None)

    def _report(self, job: Job, engines: list[Engine]) -> None:
        """読み終わりの一言。くらべたときは道具ごとの行数を並べる。"""
        if len(engines) > 1:
            parts = []
            for engine in engines:
                run = job.runs.get(engine.id)
                short = engine_short(engine)
                if run and run.result is not None:
                    parts.append(
                        t("compare.summary", engine=short, count=len(run.lines), timing=run.timing)
                    )
                else:
                    parts.append(f"{short} ―")
            self.strip.plain("　".join(parts))
            if job.result is not None:
                self.state.remember(job)
            return

        count = len(job.lines)
        run = job.run
        if count:
            timing = f" / {run.timing}" if run else ""
            done = t("work.done", count=count, chars=len(job.text), timing=timing)
            warning = _check_note(job.result)
            if warning:
                self.strip.show(status.failed(done, warning))
            else:
                self.strip.plain(done)
            self.state.remember(job)
        elif run and run.error:
            # 失敗の知らせは `_run_one` が出している。「文字が見つかりませんでした」で
            # 上書きすると、読めなかったのか文字が無いのか区別が付かない(2026-10-03、
            # Yigdzin-1 の失敗がこの表示に化けて「文字が無い」と報告された)
            return
        else:
            self.strip.show(
                status.empty(t("work.nothing_found"), t("work.nothing_found.detail"))
            )


def _merged(job: Job, engine_id: str, result: Result, region: Region) -> Result:
    """範囲を読んだ結果を、同じ道具の前の結果に差し込む。前が無ければ範囲の結果だけ。"""
    old = job.runs.get(engine_id)
    if old is None or old.result is None:
        return result
    lines = reading.merge(old.lines, result.lines, region)
    return Result(
        text="\n".join(ln.text for ln in lines),
        lines=lines,
        plain=result.plain,
        check=result.check,
    )


def _check_note(result: Result | None) -> str:
    """位置付きの読みで見つけた崩れを、次にすることの一言にする。無ければ ""。"""
    check = result.check if result is not None else None
    if check is None:
        return ""
    notes = []
    if "runaway" in check.problems:
        notes.append(t("check.runaway"))
    if "stopped_early" in check.problems:
        notes.append(t("check.stopped_early", placed=check.placed, plain=check.plain_lines))
    if "repeat" in check.problems:
        notes.append(t("check.repeat"))
    if check.unplaced and "runaway" not in check.problems:
        notes.append(t("check.unplaced", count=check.unplaced))
    return ("。" if current() == "ja" else ". ").join(notes)


def _preview(img: Image.Image, width: int, height: int) -> bytes:
    """版面を、画面に出す寸法まで縮めて JPEG にする。

    **元の画像をそのまま送らない。** 描き直すたびに版面ごと画面へ送り直すので、
    8000 画素の撮影画像を PNG にすると 1 回 80MB になり、画面が止まる
    (枠も版面も出ないまま固まる)。枠の位置は元の画像の座標から計算するので、
    送る絵を縮めても枠はずれない。
    """
    small = img.convert("RGB")
    small.thumbnail(
        (max(1, width * PREVIEW_DENSITY), max(1, height * PREVIEW_DENSITY)),
        Image.Resampling.LANCZOS,
    )
    buf = io.BytesIO()
    small.save(buf, format="JPEG", quality=88)
    return buf.getvalue()


def _safe_name(stem: str) -> str:
    """保存ダイアログに出す既定の名前。

    フォルダ名やマニフェストの題をそのまま使うので、ファイル名に使えない字
    (`/` など)が混ざる。OS に断られる前にこちらで落とす。
    """
    cleaned = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", stem).strip(" .")
    return (cleaned or "ocr")[:80]


def _pane_header(controls: list[ft.Control]) -> ft.Control:
    return ft.Container(
        content=ft.Row(controls, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        border=ft.Border.only(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
    )
