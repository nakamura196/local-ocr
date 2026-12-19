"""日本語 / 英語。画面に出る文字はすべてここを通す。

**画面の中に文字を直接書かない。** 書いた瞬間に片方の言語だけ直し忘れる。
足すときは `_STRINGS` に 1 行足す。訳が無い鍵は日本語のまま出す(落とさない)。
"""

from __future__ import annotations

import locale
import os
import re
import sys

from ..core import prefs

LANGUAGES = {"ja": "日本語", "en": "English"}

# 鍵: (日本語, English)
_STRINGS: dict[str, tuple[str, str]] = {
    # --- 共通 ---
    "app.lead": ("画像の文字を、このパソコンの中で読みます。", "Read text out of images, entirely on this computer."),
    "common.back": ("戻る", "Back"),
    "common.settings": ("設定", "Settings"),
    "common.open": ("開く", "Open"),
    "common.cancel": ("やめる", "Cancel"),
    "common.delete": ("削除", "Delete"),
    "common.engine": ("読む道具", "OCR engine"),
    # --- ランディング ---
    "landing.drop.title": ("読みたい画像を、ここから渡してください", "Give me the image you want read"),
    "landing.drop.hint": ("枠の中をクリックしても、画像を選べます", "Click anywhere in this area to choose an image"),
    "landing.pick": ("画像を選ぶ", "Choose image"),
    "landing.paste": ("貼り付け", "Paste"),
    "landing.folder": ("フォルダ", "Folder"),
    "landing.iiif": ("IIIF マニフェスト", "IIIF manifest"),
    "landing.capture_hint.mac": (
        "画面の一部を切り取って読む: ⌘⇧⌃4 でコピーして、⌘V で貼り付け",
        "Capture part of the screen: copy with ⌘⇧⌃4, then paste with ⌘V",
    ),
    "landing.capture_hint.other": (
        "画面の一部を切り取って読む: Win+Shift+S でコピーして、Ctrl+V で貼り付け",
        "Capture part of the screen: copy with Win+Shift+S, then paste with Ctrl+V",
    ),
    "landing.privacy": ("画像はこのパソコンから出ません", "Images never leave this computer"),
    "landing.resume": ("前回の続き: {source}", "Last time: {source}"),
    "landing.resume.forget": ("この記録を消す", "Forget this"),
    "landing.not_fetched": ("未取得（{size}）", "Not downloaded ({size})"),
    # --- 作業画面 ---
    "work.mode.one": ("1 つで読む", "One engine"),
    "work.mode.compare": ("くらべる", "Compare"),
    "work.run": ("読む", "Read"),
    "work.run.compare": ("くらべて読む", "Read with each"),
    "work.copy": ("コピー", "Copy"),
    "work.save": ("保存", "Save"),
    "work.save.text": ("テキスト（.txt）", "Text (.txt)"),
    "work.save.tei": ("TEI/XML（.xml）", "TEI/XML (.xml)"),
    "work.save.json": ("JSON（.json）", "JSON (.json)"),
    "work.save.ndl_xml": ("NDL XML（.xml）", "NDL XML (.xml)"),
    "work.save.pdf": ("透明テキスト付き PDF（.pdf）", "Searchable PDF (.pdf)"),
    "work.save.viz": ("可視化画像（.png）", "Visualized image (.png)"),
    "work.save.text.page": ("テキスト（このページ）", "Text — this page"),
    "work.save.text.all": ("テキスト（すべてのページ）", "Text — all pages"),
    "work.save.tei.page": ("TEI/XML（このページ）", "TEI/XML — this page"),
    "work.save.tei.all": ("TEI/XML（すべてのページ）", "TEI/XML — all pages"),
    "work.save.json.page": ("JSON（このページ）", "JSON — this page"),
    "work.save.json.all": ("JSON（すべてのページ）", "JSON — all pages"),
    "work.save.ndl_xml.page": ("NDL XML（このページ）", "NDL XML — this page"),
    "work.save.ndl_xml.all": ("NDL XML（すべてのページ）", "NDL XML — all pages"),
    "work.save.pdf.page": ("透明テキスト付き PDF（このページ）", "Searchable PDF — this page"),
    "work.save.pdf.all": ("透明テキスト付き PDF（すべてのページ）", "Searchable PDF — all pages"),
    "work.save.viz.page": ("可視化画像（このページ）", "Visualized image — this page"),
    "work.save.empty": ("保存できる文字がまだありません", "There is no text to save yet"),
    "work.save.none_read": (
        "まだ読み終えたページがありません。「すべて読む」を押してください。",
        "No pages have been read yet. Press Read all.",
    ),
    "work.save.done": ("保存しました: {name}", "Saved: {name}"),
    "work.save.done.pages": (
        "保存しました: {name}（{pages} ページ）",
        "Saved: {name} ({pages} pages)",
    ),
    "work.save.done.with_image": (
        "保存しました: {name}（版面を {image} として隣に置きました）",
        "Saved: {name} (the page image went next to it as {image})",
    ),
    "work.save.no_image": (
        "版面がないので TEI/XML では保存できません",
        "TEI/XML needs the page image",
    ),
    "work.save.no_image.detail": (
        "TEI/XML は行の枠を版面の座標で書くので、画像が要ります。テキストでは保存できます。",
        "TEI/XML records each line's box in page coordinates, so it needs the image. You can still save as text.",
    ),
    "save.dialog.text": ("テキストの保存先を選びます", "Where to save the text"),
    "save.dialog.tei": ("TEI/XML の保存先を選びます", "Where to save the TEI/XML"),
    "save.dialog.json": ("JSON の保存先を選びます", "Where to save the JSON"),
    "save.dialog.ndl_xml": ("NDL XML の保存先を選びます", "Where to save the NDL XML"),
    "save.dialog.pdf": ("透明テキスト付き PDF の保存先を選びます", "Where to save the searchable PDF"),
    "save.dialog.viz": ("可視化画像の保存先を選びます", "Where to save the visualized image"),
    "work.lines": ("読んだ行", "Lines"),
    "work.lines.count": ("{count} 行", "{count} lines"),
    "work.view.lines": ("行ごと", "By line"),
    "work.view.whole": ("まとめて", "All text"),
    "work.empty.lines": (
        "まだ読んでいません。上の「読む」を押してください。",
        "Nothing read yet. Press Read above.",
    ),
    "work.no_image": ("画像がありません", "No image"),
    "work.text_only": ("画像がありません（文字だけを持ち帰りました）", "No image (text only)"),
    "work.no_image.title": ("読む画像がありません", "There is no image to read"),
    "work.no_image.detail": (
        "最初の画面に戻って、画像を選ぶか貼り付けてください。",
        "Go back to the first screen and choose or paste an image.",
    ),
    "work.no_image.action": ("最初の画面へ", "Back to start"),
    "work.preparing": ("読む準備をしています", "Getting ready"),
    "work.reading": ("読んでいます…", "Reading…"),
    "work.reading.with": ("{engine} で読んでいます…", "Reading with {engine}…"),
    "work.reading.many": ("{count} つの道具で読んでいます…", "Reading with {count} engines…"),
    "work.waiting": ("待っています", "Waiting"),
    "work.done": ("読み終わりました（{count} 行 / {chars} 文字{timing}）", "Done ({count} lines / {chars} characters{timing})"),
    # --- 読み方(設定画面で道具ごとに選ぶ) ---
    "settings.mode": ("読み方", "How to read"),
    "mode.text": ("文字だけ", "Text only"),
    "mode.text.detail": ("速く読みます。行の位置は付きません。", "Fast. Lines get no positions."),
    "mode.lines": ("行の位置も付ける", "With line positions"),
    "mode.lines.detail": (
        "行ごとの枠と読む順を付けます。文字だけでも読んでくらべ、抜けがあれば知らせます（時間は 2 倍ほど）。",
        "Adds a box and reading order to each line. Also reads text only to compare, and tells you if lines went missing (about twice as long).",
    ),
    "mode.lines.detail.tonggu-ocr": (
        "行を探してから読み、行ごとの枠を付けます。はじめに {size} を取得します（時間は 2〜3 倍）。",
        "Finds the lines first, then adds a box to each. Downloads {size} once (takes two to three times as long).",
    ),
    "mode.layout": ("版面から行を探して読む", "Find the lines, then read"),
    "mode.layout.detail": ("ページ全体を読むときはこちらです。", "Use this for whole pages."),
    "mode.line": ("1 行として読む", "Read as one line"),
    "mode.line.detail": (
        "行を探す段を飛ばします。1 行だけを囲んで読むときに向きます。",
        "Skips finding lines. Meant for when you have drawn a box around a single line.",
    ),
    # --- 範囲を囲んで読む ---
    "work.region.hint": (
        "版面をドラッグすると、その範囲だけを読めます",
        "Drag on the page to read just that area",
    ),
    "work.region.set": (
        "範囲を選びました。「読む」でこの範囲だけを読み、前の結果のその部分を入れ替えます",
        "Area selected. Read replaces just that part of the earlier result",
    ),
    "work.region.clear": ("範囲を消す", "Clear the area"),
    "work.run.region": ("範囲を読む", "Read area"),
    # --- 位置付きの読みの点検 ---
    "check.stopped_early": (
        "位置付きで読めたのは {placed} 行でした（文字だけだと {plain} 行）。途中で読むのをやめたようです。範囲を狭めて読み直すか、読み方を「文字だけ」にしてください",
        "Only {placed} lines came back with positions ({plain} without). The reading stopped partway. Read a smaller area, or switch to Text only",
    ),
    "check.repeat": (
        "同じ字を繰り返す読みがありました。範囲を狭めて読み直してください",
        "Some lines repeat the same character. Read a smaller area",
    ),
    "check.runaway": (
        "行の位置を付けられませんでした。文字だけの結果を出しています。範囲を狭めて読み直してください",
        "Could not place the lines, so this is the text-only result. Read a smaller area",
    ),
    "check.unplaced": (
        "{count} 行は位置が付きませんでした（一覧には残しています）",
        "{count} lines got no position (kept in the list)",
    ),
    "work.nothing_found": ("文字が見つかりませんでした", "No text found"),
    "work.nothing_found.detail": (
        "別の読む道具を選ぶか、画像を大きく切り直してみてください。",
        "Try another engine, or crop the image larger.",
    ),
    "work.copy.empty": ("コピーできる文字がまだありません", "There is no text to copy yet"),
    "work.copy.done": ("{chars} 文字をコピーしました", "Copied {chars} characters"),
    "work.copy.line": ("この行をコピー", "Copy this line"),
    "work.copy.line.done": (
        "この行をコピーしました（{chars} 文字）",
        "Copied this line ({chars} characters)",
    ),
    "work.engine.changed": (
        "読む道具を {engine} にしました。「読む」を押してください。",
        "Engine set to {engine}. Press Read.",
    ),
    "work.consent.title": (
        "{engine} は、はじめに {size} の取得が必要です",
        "{engine} needs a {size} download first",
    ),
    "work.consent.detail": (
        "取得は 1 回だけです。設定画面からいつでも削除できます。",
        "It downloads once. You can remove it anytime in Settings.",
    ),
    "work.consent.action": ("{size} を取得して読む", "Download {size} and read"),
    # --- ページの束(フォルダ・IIIF) ---
    "work.page": ("{index} / {total} ページ", "Page {index} of {total}"),
    "work.page.prev": ("前のページ", "Previous page"),
    "work.page.next": ("次のページ", "Next page"),
    "work.loading.page": ("版面を読み込んでいます…", "Opening the page image…"),
    "work.opened": (
        "{count} ページを開きました。「読む」でこのページ、「すべて読む」で全部を読みます。",
        "Opened {count} pages. Read does this page; Read all does every page.",
    ),
    "work.read.all": ("すべて読む", "Read all"),
    "work.read.stop": ("中止", "Stop"),
    "work.read.stopping": (
        "いま読んでいるページまでで止めます",
        "Stopping after the page being read",
    ),
    "work.read.done.count": ("読み終わり {done} / {total}", "{done} of {total} read"),
    "work.read.progress": (
        "{index} / {total} ページ目を読んでいます…（{name}）",
        "Reading page {index} of {total} ({name})…",
    ),
    "work.read.all.done": ("{count} ページを読み終わりました", "Read {count} pages"),
    "work.read.all.done.failed": (
        "{count} ページを読み終わりました（{failed} ページは読めませんでした）",
        "Read {count} pages ({failed} could not be read)",
    ),
    "work.read.all.stopped": (
        "{count} ページまで読んで止めました",
        "Stopped after {count} pages",
    ),
    # --- くらべる ---
    "compare.pick": ("くらべる道具を 1 つ以上選んでください", "Choose at least one engine to compare"),
    "compare.showing": ("使用中", "In use"),
    # 使用中の結果に行の位置が無いとき(画像に枠が出ない)。札だと誤解されるので添える
    "compare.showing.nopos": ("使用中（位置なし）", "In use (no positions)"),
    "compare.use": ("これを使う", "Use this"),
    "compare.not_fetched": ("まだ取得していません", "Not downloaded yet"),
    "compare.not_fetched.detail": (
        "設定で取得すると、くらべられます。",
        "Download it in Settings to include it.",
    ),
    "compare.empty": ("まだ読んでいません", "Nothing read yet"),
    "compare.stats": ("{count} 行 / {chars} 文字 / {timing}", "{count} lines / {chars} chars / {timing}"),
    "compare.match": ("一致 {rate}%", "{rate}% match"),
    "compare.disputed": ("異同 {n} 字", "{n} differ"),
    "compare.diff": ("異同に色を付ける", "Highlight differences"),
    "compare.summary": ("{engine} {count} 行 / {timing}", "{engine} {count} lines / {timing}"),
    # --- 設定 ---
    "settings.engines": ("読む道具", "OCR engines"),
    "settings.engines.note": ("使うものだけ取得すれば足ります。", "Download only the ones you use."),
    "settings.look": ("見た目", "Appearance"),
    "settings.look.note": ("画面の明るさを選べます。", "Choose how the app looks."),
    "settings.theme.system": ("システムに合わせる", "Match system"),
    "settings.theme.light": ("ライト", "Light"),
    "settings.theme.dark": ("ダーク", "Dark"),
    "settings.language": ("言語 / Language", "Language / 言語"),
    "settings.language.note": ("画面の言葉を選べます。", "Choose the language of the app."),
    "settings.storage": ("置き場所", "Where files go"),
    "settings.storage.note": ("取得したものはここに入ります。", "Downloads are kept here."),
    "settings.storage.used": ("いま使っている大きさ: {size}", "Currently using {size}"),
    "settings.storage.iiif": (
        "IIIF で取り寄せた版面: {size}",
        "Page images fetched over IIIF: {size}",
    ),
    "settings.storage.iiif.removed": (
        "取り寄せた版面を削除しました",
        "Removed the fetched page images",
    ),
    "settings.storage.empty": ("まだ何も取得していません", "Nothing downloaded yet"),
    "settings.fetch": ("取得", "Download"),
    "settings.state.none_needed": ("取得はいりません", "Nothing to download"),
    "settings.state.fetched": ("取得済み（{size}）", "Downloaded ({size})"),
    "settings.state.not_fetched": ("未取得（{size}）", "Not downloaded ({size})"),
    "settings.state.unsupported": ("この機械では使えません（{names} 用）", "Not available on this machine ({names} only)"),
    "settings.fetch.start": ("取得を始めます", "Starting download"),
    "settings.fetch.done": ("取得できました。すぐ使えます。", "Downloaded. Ready to use."),
    "settings.fetch.failed": ("取得できませんでした: {error}", "Download failed: {error}"),
    "settings.fetch.failed.detail": (
        "ネットにつながっているかを確かめて、もう一度お試しください。途中まで取得した分は残っているので、続きから進みます。",
        "Check your internet connection and try again. Whatever finished is kept, so it resumes.",
    ),
    "settings.remove.title": ("取得したものを削除しますか", "Remove the downloaded files?"),
    "settings.remove.body": (
        "{engine} の {size} を消します。\nあとでいつでも取り直せます。",
        "This removes {size} for {engine}.\nYou can download it again anytime.",
    ),
    "settings.remove.done": ("削除しました", "Removed"),
    "settings.remove.failed": ("削除できませんでした: {error}", "Could not remove: {error}"),
    "settings.remove.failed.detail": (
        "ほかのアプリがファイルを使っていないか確かめてください。",
        "Check that no other app is using these files.",
    ),
    # --- ほかの道具から使えるようにする ---
    "settings.share": ("ほかの道具から使えるようにする", "Let other tools use this"),
    "settings.share.note": (
        "このパソコンの中の別の道具（校正の画面など）から、この OCR を呼べるようにします。",
        "Let another tool on this computer (a proofreading page, say) call this OCR.",
    ),
    "share.switch": ("窓口を開ける", "Open it"),
    "share.endpoint": ("接続先", "Address"),
    "share.endpoint.copy": ("接続先をコピー", "Copy the address"),
    "share.endpoint.copied": ("接続先をコピーしました", "Copied the address"),
    "share.privacy": (
        "開いている間も、画像はこのパソコンから出ません。",
        "Even while this is open, images never leave this computer.",
    ),
    "share.engines": (
        "取得済みの読む道具は、どれでも外から使えます。",
        "Any engine you have fetched can be used from outside.",
    ),
    "share.origins": ("許可する相手", "Pages allowed to connect"),
    "share.origins.note": (
        "ここに書いた頁からしか繋げません。",
        "Only the pages listed here can connect.",
    ),
    "share.origins.browser": (
        "はじめて繋ぐとき、ブラウザが「ローカルネットワークへの接続を許可しますか」と一度だけ聞きます。",
        "The first time, the browser asks once whether to allow a local network connection.",
    ),
    "share.origins.empty": (
        "まだ誰も許可していないので、どの頁からも繋げません。",
        "Nobody is allowed yet, so no page can connect.",
    ),
    "share.origin.hint": ("https://…", "https://…"),
    "share.origin.add": ("追加", "Add"),
    "share.origin.remove": ("この相手を外す", "Remove this one"),
    "share.origin.bad.empty": (
        "相手の住所を入れてください。",
        "Type the address of the page.",
    ),
    "share.origin.bad.wildcard": (
        "* は使えません。繋いでよい相手を 1 つずつ足してください。",
        "* is not allowed. Add each page you trust, one at a time.",
    ),
    "share.origin.bad.scheme": (
        "https://example.com の形で入れてください。",
        "Enter it like https://example.com.",
    ),
    "share.origin.bad.path": (
        "頁までではなく、その手前まで（例: https://example.com）を入れてください。",
        "Leave off the path — just https://example.com.",
    ),
    "share.state.opening": (
        "開いています。初めて開くときは 1 分ほどかかります。",
        "Opening. The first time takes about a minute.",
    ),
    "share.state.closing": ("閉じています。", "Closing."),
    "share.state.open": (
        "開いています。ほかの道具から使えます。",
        "Open. Other tools can use it now.",
    ),
    "share.state.down": ("開いていません", "It is not open"),
    "share.state.down.detail": (
        "いちど切ってから、もう一度入れ直してください。",
        "Switch it off and on again.",
    ),
    "share.state.other": (
        "閉じましたが、ほかのプログラムが同じポート（{port}）を使っています。",
        "Closed, but another program is using port {port}.",
    ),
    # --- 入口 ---
    "pick.dialog": ("読みたい画像を選びます", "Choose an image to read"),
    "pick.failed": ("画像を開けませんでした: {error}", "Could not open the image: {error}"),
    "pick.folder.dialog": ("読みたい画像の入ったフォルダを選びます", "Choose a folder of images"),
    "pick.folder.empty": (
        "このフォルダに画像がありません（中のフォルダまでは見ません）",
        "No images in that folder (sub-folders are not searched)",
    ),
    # --- IIIF マニフェスト ---
    "iiif.title": ("IIIF マニフェストから開く", "Open a IIIF manifest"),
    "iiif.url": ("マニフェストの URL", "Manifest URL"),
    "iiif.note": (
        "マニフェストと版面は、その配信元から取り寄せます。読むのはこのパソコンの中だけです。",
        (
            "The manifest and its page images come from their server."
            " The reading itself stays on this computer."
        ),
    ),
    "iiif.loading": ("マニフェストを読んでいます…", "Reading the manifest…"),
    "iiif.opened": ("{label}（{count} ページ）", "{label} ({count} pages)"),
    "iiif.error.detail": (
        "URL がマニフェスト（JSON）のものか、開ける状態かを確かめてください。",
        "Check that the URL points at a manifest (JSON) and that it is reachable.",
    ),
    "iiif.error.fetch": (
        "マニフェストを取り寄せられませんでした: {error}",
        "Could not fetch the manifest: {error}",
    ),
    "iiif.error.parse": (
        "マニフェストとして読めませんでした（JSON ではありません）",
        "That is not a manifest (it is not JSON)",
    ),
    "iiif.error.collection": (
        "これはコレクションです。中のマニフェストの URL を渡してください。",
        "That is a collection. Give the URL of one of its manifests.",
    ),
    "iiif.error.empty": (
        "このマニフェストには版面が 1 枚もありませんでした",
        "That manifest has no page images",
    ),
    "iiif.error.image": (
        "版面を取り寄せられませんでした: {error}",
        "Could not fetch the page image: {error}",
    ),
    "paste.empty": (
        "クリップボードに画像がありません。画像をコピーしてからお試しください。",
        "There is no image on the clipboard. Copy an image first.",
    ),
    "source.pasted": ("貼り付けた画像", "Pasted image"),
    "source.last": ("前回の画像", "Last image"),
    # --- 端末から使う(CLI) ---
    "cli.description": (
        "画像の文字を、このパソコンの中で読みます。",
        "Read text out of images, entirely on this computer.",
    ),
    "cli.help.paths": (
        "読む画像。フォルダなら中の画像すべて、IIIF マニフェストの URL なら全カンバスを読みます。",
        "Images to read. A folder reads every image in it; a IIIF manifest URL reads every canvas.",
    ),
    "cli.help.engine": (
        "読む道具の id（--list-engines で一覧が出ます）",
        "Which engine to use (--list-engines lists them)",
    ),
    "cli.help.format": (
        "出し方。text / tei / json / ndl-xml / pdf（透明テキスト付き PDF）。",
        "Output format: text, tei, json, ndl-xml, or pdf (searchable PDF).",
    ),
    "cli.help.pdf_visible": (
        "PDF に青い文字を重ねて確認用に書き出す。",
        "Draw visible blue text over the PDF for verification.",
    ),
    "cli.pdf_needs_out": (
        "--format pdf では --out で保存先のファイル名を指定してください。",
        "--format pdf requires --out PATH.",
    ),
    "cli.help.mode": (
        "読み方。PaddleOCR-VL は text(文字だけ・既定)か lines(行の位置も付ける)、NDL は layout(既定)か line(1 行として読む)。",
        "How to read. PaddleOCR-VL: text (default) or lines (with line positions). NDL: layout (default) or line (read as one line).",
    ),
    "cli.help.region": (
        "この範囲だけを読む(元の画像の画素で X,Y,W,H)。枠は元の画像の座標で書く。",
        "Read only this area (X,Y,W,H in image pixels). Boxes stay in image coordinates.",
    ),
    "cli.bad_option": (
        "--mode か --region の形が違います(この道具の読み方: {modes})",
        "Bad --mode or --region (modes for this engine: {modes})",
    ),
    "cli.help.out": (
        "書き出し先。省くと標準出力に出します。",
        "Where to write. Prints to standard output when omitted.",
    ),
    "cli.help.viz": (
        "認識枠を重ねた可視化画像の書き出し先（1 枚ならファイルかフォルダ、複数枚ならフォルダ）。",
        "Where to write visualized images with line boxes (file or folder for one image, folder for multiple).",
    ),
    "cli.help.title": (
        "TEI の題。省くとファイル名から作ります。",
        "Title for the TEI. Taken from the file name when omitted.",
    ),
    "cli.help.fetch": (
        "読む道具がまだ手元に無ければ取得します。",
        "Download the engine first if it is not here yet.",
    ),
    "cli.help.quiet": ("進みぐあいを出しません。", "Do not print progress."),
    "cli.help.list": ("読む道具の一覧を出して終わります。", "List the engines and stop."),
    "cli.no_images": ("読む画像がありません。", "No images to read."),
    "cli.not_found": ("見つかりません", "not found"),
    "cli.unknown_engine": (
        "{engine} という読む道具はありません。--list-engines で一覧が出ます。",
        "There is no engine called {engine}. Use --list-engines to see them.",
    ),
    "cli.unsupported": (
        "{engine} はこの機械では使えません。",
        "{engine} does not run on this machine.",
    ),
    "cli.not_fetched": (
        "{engine} は、はじめに {size} の取得が必要です。--fetch を付けると取得します。",
        "{engine} needs a {size} download first. Add --fetch to download it.",
    ),
    "cli.read": (
        "{name}: {count} 行 / {chars} 文字 / {seconds} 秒",
        "{name}: {count} lines / {chars} chars / {seconds}s",
    ),
    "cli.wrote": (
        "{name} に書きました（{pages} ページ）",
        "Wrote {name} ({pages} pages)",
    ),
    "cli.failed": (
        "{name} を読めませんでした: {error}",
        "Could not read {name}: {error}",
    ),
    "cli.source.many": ("{count} 枚の画像", "{count} images"),
    "cli.manifest": (
        "マニフェストを読みました: {label}（{count} ページ）",
        "Read the manifest: {label} ({count} pages)",
    ),
    # --- 時間 ---
    "timing.plain": ("{seconds} 秒", "{seconds}s"),
    "timing.with_prepare": ("{seconds} 秒（準備 {prepare} 秒）", "{seconds}s (setup {prepare}s)"),
    # --- 読む道具の名前(訳が無ければ engines/ 側の日本語をそのまま出す。
    #     道具が label_en / note_en を持っていれば、英語の画面ではそれを出す) ---
    "engine.apple-vision.label": ("Apple Vision（macOS 標準）", "Apple Vision (macOS built-in)"),
    "engine.apple-vision.note": (
        "取得するものはありません。現代の活字・手書きに向きます。",
        "Nothing to download. Good for modern print and handwriting.",
    ),
    "engine.ndl-koten-lite.label": (
        "NDL古典籍OCR Lite（くずし字）",
        "NDL Koten OCR Lite (kuzushiji)",
    ),
    "engine.ndl-koten-lite.note": (
        "初回だけ 83MB ほど取得します。古典籍・くずし字に向きます。",
        "Downloads about 83MB the first time. Good for pre-modern Japanese books.",
    ),
    "engine.ndl-lite.label": ("NDLOCR Lite（近代の活字）", "NDL OCR Lite (modern print)"),
    "engine.ndl-lite.note": (
        "初回だけ 157MB ほど取得します。近代資料の活字・手書きに向きます。",
        "Downloads about 157MB the first time. Good for modern print and handwriting.",
    ),
    "engine.paddle-vl.label": ("PaddleOCR-VL（漢籍・多言語）", "PaddleOCR-VL (multilingual)"),
    "engine.paddle-vl.note": (
        "初回だけ 1.8GB ほど取得します。版面ごと読み、縦書きにも向きます。",
        "Downloads about 1.8GB the first time. Reads a whole page, including vertical text.",
    ),
    "engine.tonggu-ocr.label": (
        "TongGuOCR（漢籍・写本）",
        "TongGuOCR (historical Chinese)",
    ),
    "engine.tonggu-ocr.note": (
        "初回だけ 1.7GB ほど取得します。写本や異体字に強く、縦書き・割注も読みます。",
        "Downloads about 1.7GB the first time. Strong on manuscripts, variant glyphs, and vertical text.",
    ),
    "engine.yigdzin.label": ("Yigdzin-1（チベット語）", "Yigdzin-1 (Tibetan)"),
    "engine.yigdzin.note": (
        "初回だけ 1.7GB ほど取得します。行を見つけてから読みます。",
        "Downloads about 1.7GB the first time. Finds each line, then reads it.",
    ),
    # --- うまくいかないとき ---
    "error.server.title": ("OCR を起動できませんでした", "Could not start the OCR engine"),
    "error.server.detail": (
        "設定を開き、「OCR の本体」を削除してから取り直すと直ることがあります。",
        "In Settings, remove the engine's files and download them again.",
    ),
    "error.file.title": ("ファイルを扱えませんでした: {error}", "Could not use the file: {error}"),
    "error.file.detail": (
        "ファイルが移動・削除されていないかを確かめてください。",
        "Check that the file has not been moved or deleted.",
    ),
    "error.not_fetched.title": (
        "この読む道具は、まだ取得が済んでいません",
        "This engine has not been downloaded yet",
    ),
    "error.not_fetched.detail": (
        "設定を開いて取得してください。取得が済むまでは別の読む道具を選べます。",
        "Download it in Settings. Until then, you can pick another engine.",
    ),
    "error.other.title": ("うまくいきませんでした: {error}", "Something went wrong: {error}"),
    "error.other.detail": (
        "同じ画像で別の読む道具を試すか、画像を開き直してください。",
        "Try another engine with the same image, or open the image again.",
    ),
}


def _system_language() -> str:
    """OS の言語。分からなければ英語にしておく。

    **環境変数 (LANG) を頼りにしない。** 端末から起動すると LANG が入っているが、
    Finder やスタートメニューから起動したアプリには入らない。v0.1.0 はこれを
    頼りにしていたため、日本語の Mac でも初回は英語の画面になっていた
    (2026-09-22、デモ動画の収録で発覚。開発中は端末から起動していて気づかなかった)。
    OS の「言語と地域」の設定を直接読む。
    """
    code = _os_ui_language()
    if not code:
        try:
            code = locale.getlocale()[0] or ""
        except (TypeError, ValueError):
            code = ""
        code = code or os.environ.get("LANG", "")
    return "ja" if code.lower().startswith("ja") else "en"


def _os_ui_language() -> str:
    """OS の画面の言語 ("ja-JP" など)。取れなければ空文字。"""
    try:
        if sys.platform == "darwin":
            # システム設定 → 言語と地域 の「優先する言語」の先頭
            from Foundation import NSLocale

            langs = NSLocale.preferredLanguages()
            return str(langs[0]) if langs else ""
        if sys.platform == "win32":
            import ctypes

            # 下位 10 ビットが主言語。0x11 が日本語 (LANG_JAPANESE)
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "ja" if lang_id & 0x3FF == 0x11 else "en"
    except Exception:  # noqa: BLE001 — 取れなければ従来の方法に任せる
        return ""
    return ""


def current() -> str:
    saved = str(prefs.get("lang") or "")
    return saved if saved in LANGUAGES else _system_language()


def set_current(code: str) -> None:
    prefs.save(lang=code if code in LANGUAGES else "ja")


def t(key: str, **kw: object) -> str:
    """鍵から文字を引く。鍵が無ければ鍵そのものを返す(気づけるように)。"""
    pair = _STRINGS.get(key)
    if pair is None:
        return key
    text = pair[1] if current() == "en" else pair[0]
    return text.format(**kw) if kw else text


def engine_label(engine) -> str:
    """読む道具の名前。訳が無ければ、道具が持っている日本語をそのまま出す。"""
    return _lookup(f"engine.{engine.id}.label", engine.label, getattr(engine, "label_en", None))


def engine_note(engine) -> str:
    return _lookup(f"engine.{engine.id}.note", engine.note, getattr(engine, "note_en", None))


def engine_short(engine) -> str:
    """括弧より前だけの短い名前。くらべる画面の見出しに使う。"""
    return re.split(r"[（(]", engine_label(engine))[0].strip()


def _lookup(key: str, fallback: str, fallback_en: str | None = None) -> str:
    """鍵の訳を引く。鍵が無いときは、道具が自分で持っている文字を出す。

    道具が英語を持っている（`label_en` / `note_en`）なら、英語の画面ではそれを出す。
    PP-OCR の仲間のように、足すたびに i18n.py を直さずに済ませるため。
    """
    pair = _STRINGS.get(key)
    if pair is None:
        return fallback_en if fallback_en and current() == "en" else fallback
    return pair[1] if current() == "en" else pair[0]
