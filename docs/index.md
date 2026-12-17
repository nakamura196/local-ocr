---
title: Local OCR
eyebrow: macOS · Windows
lead: 画像に写っている文字を、手元のパソコンの中だけで読み取るアプリです。くずし字・漢籍・チベット語にも対応します。
alternate: { title: English, url: en.html, lang: en }
nav:
  - { title: お知らせ, url: news.html }
  - { title: 使い方, url: guide.html }
  - { title: 更新履歴, url: changelog.html }
  - { title: GitHub, url: "https://github.com/nakamura196/local-ocr" }
quick_links:
  - { title: ダウンロード, text: Mac・Windows・iPhone・iPad, url: "#download", mark: "↓" }
  - { title: 使い方, text: 動画と、写真つきの手順, url: guide.html, mark: "▶" }
---

画像を入れると、文字が出てきます。
文字の認識は、すべて手元のパソコンの中で行います。画像はどこへも送りません。

日本語（現代の活字から古典籍のくずし字まで）、中国語（漢文・現代文）、英語、チベット語を読めます。
資料に合わせて、読む道具（認識エンジン）を選べます。

![Local OCR の画面](images/screenshot-ja.png)

### お知らせ

- 2026年12月16日 [読む道具に TongGuOCR（漢籍・写本）を加え、拡張漢字の表示に対応しました](news/2026-12-16-v0114.html)（動画あり）
- 2026年12月15日 [PDF の読み取りと透明テキスト付き PDF などの保存に対応し、NDLOCR Lite を 2.0 モデルに更新しました](news/2026-12-15-v0113.html)（動画あり）
- 2026年10月16日 [くらべる画面で、読みの異同に色が付くようになりました](news/2026-10-16-compare-diff.html)（動画あり）

[お知らせの一覧](news.html)

### ダウンロード
{: #download }

| | |
| --- | --- |
| Windows | [Microsoft ストア](https://apps.microsoft.com/detail/9N07ZD1ZPKBZ)（無料。ストアが署名するので警告は出ません） |
| macOS | [App Store](https://apps.apple.com/app/id6829376468)（無料。自動更新されます）または [Releases](https://github.com/nakamura196/local-ocr/releases/latest)（署名・公証済みの `.dmg`。macOS 12 以降） |
| iPhone・iPad | [App Store](https://apps.apple.com/app/id6829376468)（無料。iOS 17 以降） |

iPhone・iPad 版は、カメラで撮ってその場で読み取るためのアプリです。
読む道具は NDL古典籍OCR-Lite・NDLOCR-Lite・PP-OCRv6・Apple Vision で、パソコン版とは一部異なります（PaddleOCR-VL は使えません）。

最新版の変更点は [更新履歴](changelog.html) にあります。Releases（`.dmg`）から入れた Mac 版は自動では新しい版に替わらないので、ときどきご確認ください（App Store 版は自動更新されます）。

導入作業は要りません。PaddleOCR-VL のモデルを動かす `llama-server` はアプリに同梱しています。
読む道具（認識モデル）は、初めて使うときに取得します。

### 動画で見る

インストール、基本の使い方、いろいろな使い方、校正の画面（TEI/IIIF エディタ）で使う、の 4 本が続けて流れます。声と字幕で説明しています。

<iframe src="https://www.youtube-nocookie.com/embed/DUlKilClRgM?playlist=DUlKilClRgM,qaLAR2l7FPI,SSWMVJbkjf8,O56_yGbKBVI&rel=0" title="Local OCR の使い方" style="width:100%;aspect-ratio:16/10;border:0" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen loading="lazy"></iframe>

*同じ内容を、写真つきの手順でも読めます: [使い方](guide.md)*

### できること

- **入力**: 画像ファイル、PDF ファイル（複数ページ対応）、クリップボード、フォルダ（画像と PDF の混在可）、[IIIF](https://iiif.io/) マニフェストの URL
- **出力**: プレーンテキスト（`.txt`）、TEI/XML（`.xml`）、透明テキスト付き PDF（`.pdf`）、JSON（`.json`）、NDL 形式 XML（`.xml`）、可視化画像（`.png`）
- **比較**: 同じページを 2 つの読む道具で読ませて、結果を並べて確かめる
- 日本語・英語の画面、ライト・ダーク両対応

### インストールせずに試すなら

[IIIF Kasane](https://kasane.ldas.jp/ja/viewer/) でも、手元の画像をブラウザで開いて文字を読み取れます。
アプリを入れられないパソコンや、まず試してみたいときに使えます。
こちらも画像はどこへも送りません。
読む道具は NDLOCR-Lite・NDL古典籍OCR-Lite・PP-OCR などで、Local OCR より少なめです。

### リンク

- [使い方](guide.md) — 動画と、写真つきの手順
- [スクリプトから使う](guide-more.md#script) — たくさんの画像をまとめて読む
- [ソースコード](https://github.com/nakamura196/local-ocr)（MIT）
- [プライバシーポリシー](privacy-policy.md)

### 開発

- 中村 覚（東京大学）
- 宮崎 展昌（鶴見大学。PaddleOCR-VL の提案と検証）
- 會谷 佳光（東洋文庫。試用と改善の提案）

連絡先: nakamura.satoru@mail.u-tokyo.ac.jp
