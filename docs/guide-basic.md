---
layout: guide
lang: ja
title: ② 基本の使い方
eyebrow: Local OCR の使い方
lead: 画像を読み、結果を確かめて、保存する。動画は約 3 分です。
nav:
  - { title: トップ, url: ./ }
  - { title: 使い方の一覧, url: guide.html }
  - { title: GitHub, url: "https://github.com/nakamura196/local-ocr" }
footer: "お問い合わせ: nakamura.satoru@mail.u-tokyo.ac.jp"
---

<div style="position:relative;padding-bottom:62.5%;height:0;overflow:hidden;margin:1em 0"><iframe src="https://www.youtube-nocookie.com/embed/qaLAR2l7FPI" title="基本の使い方" style="position:absolute;top:0;left:0;width:100%;height:100%;border:0" allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div>

## 1. 画像・PDF を開いて読む

最初の画面で「画像を選ぶ」を押し、読みたい画像や PDF ファイルを開きます。開くとすぐに読み始めます（複数ページの PDF は、自動でページの束として開きます）。
アプリを開いて最初に読むときだけ、準備に少し時間がかかります。

左に画像、右に読み取った文字が 1 行ずつ出ます。いちばん下には、行の数・文字の数・かかった時間が出ます。

## 2. 確かめて、コピーする

1 行だけ使いたいときは、行の右にあるボタンを押します。その行がコピーされ、ほかのソフトに貼り付けられます。

![1 行ずつのコピー](images/guide/line-copy.jpg)

右上の「まとめて」を押すと、全体を 1 つの文章として見られます。この表示では、文字を直接直せます。
上の「コピー」を押すと、全体がコピーされます。直した文字も、そのままコピーされます。

![まとめての表示](images/guide/whole.jpg)

## 3. 保存する

「保存」を押すと、保存する形を選べます。

- **テキスト（.txt）**: 文字だけ
- **TEI/XML（.xml）**: 画像とのつながりも残す。翻刻の編集に使う形式です
- **透明テキスト付き PDF（.pdf）**: 元の画像に、見えない文字の層を重ねた検索できる PDF（縦書き・横書き両対応）
- **JSON（.json）**: 行ごとの文字と位置・読み順のデータ（NDLOCR-Lite と同じ形式）
- **NDL 形式 XML（.xml）**: 国立国会図書館の OCR 形式（`<OCRDATASET>`）の XML
- **可視化画像（.png）**: 元の画像に認識枠と行番号を重ねた確認用の画像

![保存の一覧](images/guide/save-menu.jpg)

保存する場所と名前を決めて、「保存」を押します。

## 4. 前回の続きから開く

左上の矢印で、最初の画面に戻ります。前に読んだものは「前回の続き」に残っていて、「開く」で再開できます。

![前回の続き](images/guide/resume.jpg)

次は [③ いろいろな使い方](guide-more.md) です。
