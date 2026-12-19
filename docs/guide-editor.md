---
layout: guide
lang: ja
title: ④ 校正の画面（TEI/IIIF エディタ）で使う
eyebrow: Local OCR の使い方
lead: TEI/IIIF エディタの中で、選んだ枠だけを PaddleOCR-VL で読む方法。動画は約 2 分半です。
nav:
  - { title: トップ, url: ./ }
  - { title: 使い方の一覧, url: guide.html }
  - { title: GitHub, url: "https://github.com/nakamura196/local-ocr" }
footer: "お問い合わせ: nakamura.satoru@mail.u-tokyo.ac.jp"
---

<div style="position:relative;padding-bottom:62.5%;height:0;overflow:hidden;margin:1em 0"><iframe src="https://www.youtube-nocookie.com/embed/O56_yGbKBVI" title="校正の画面で使う" style="position:absolute;top:0;left:0;width:100%;height:100%;border:0" allow="encrypted-media; picture-in-picture" allowfullscreen></iframe></div>

[TEI/IIIF エディタ Utsushi](https://utsushi.ldas.jp)は、画像を見ながら翻刻を直すための画面です。
Local OCR を開いておくと、エディタから PaddleOCR-VL を使えます。
エディタで選んだ枠の中だけを読めます。1 行分でも、行の一部でもかまいません。[ページ全体を読む](#page)こともできます。

> 読み取りはすべて、このパソコンの中で行われます。画像は外に出ません。
{: .point }

## Local OCR で、使えるようにする

Local OCR の「設定」を開き、「ほかの道具から使えるようにする」をオンにします。
「開いています。ほかの道具から使えます。」と出れば準備完了です。初めてのときは 1 分ほどかかります。

![設定の「ほかの道具から使えるようにする」をオンにしたところ](images/guide/editor-share.jpg)

「許可する相手」には、公開しているエディタ Utsushi（`https://utsushi.ldas.jp`）が最初から入っています。
以前の URL（`https://tei-editor.ldas.jp` と `https://tei-iiif-editor.vercel.app`）も並んで入っています。前の版から使っている方にも、新しい URL が自動で足されます。
ほかの画面から使うときは、ここに足してください。

PaddleOCR-VL を取得していなければ、先に取得しておきます（[① インストールと、読む道具の取得](guide-install.md)）。

## エディタで、PaddleOCR-VL を選ぶ

エディタで TEI/XML を開き、左端の「OCR」を押します。
「OCR エンジン」で「PaddleOCR-VL（このパソコンで実行）」を選び、左端の「本文」に戻ります。

![エディタの OCR エンジンの選択](images/guide/editor-engine.jpg)

## 枠ごとに読む

行の右にある「この領域に OCR を実行」を押すと、その行の枠の中だけを読み、行の文字が読んだ結果に置き換わります。
画像の上の赤い枠は、まだ文字が入っていない行です。

初めてのときだけ、ブラウザ（Chrome など）が「このデバイス上の他のアプリやサービスにアクセスする」の許可を求めます。
「許可する」を押してください。

![ブラウザの許可のお尋ね](images/guide/editor-allow.jpg)

![7 行目に文字が入ったところ](images/guide/editor-line.jpg)

## 自分で囲んだ範囲だけを読む

行の一部など、好きな範囲だけを読むこともできます。
右上の「領域を追加」を押し、画像の上で 2 か所（左上と右下）をクリックして囲みます。
囲んだ範囲が新しい行になるので、その行の「この領域に OCR を実行」を押します。

![列の下半分を囲んだところ](images/guide/editor-draw.jpg)

![囲んだ部分だけを読んだ結果](images/guide/editor-result.jpg)

## ページ全体を読む {#page}

左端の「OCR」を押し、「ページ全体」で「OCR を実行」を押すと、行の枠と文字をまとめて作れます。
すでに行のあるページでは、読んだ結果に差し替わります（エディタの「元に戻す」で戻せます）。
行の位置を探すものと、文字を読むものは、エディタで選ぶ OCR によって変わります。

| エディタで選ぶ OCR | 行の位置を探すもの | 文字を読むもの |
| --- | --- | --- |
| PaddleOCR-VL | Local OCR | Local OCR |
| TongGuOCR（行を探す部品があるとき） | Local OCR | Local OCR |
| TongGuOCR（部品が無いとき） | Local OCR の PaddleOCR-VL。使えなければ、エディタの NDL古典籍OCR | Local OCR |
| NDL古典籍OCR | エディタ（ブラウザの中） | エディタ（ブラウザの中） |

行を探す部品は、0.1.16 以降で使えます。「設定」で TongGuOCR の読み方を「行の位置も付ける」にすると取得します（123MB）。
TongGuOCR の使い方は、[エディタの説明](https://utsushi.ldas.jp/ja/docs/modes/ocr/tonggu-ocr)にあります。

## うまくいかないとき

- 「OCR が起動していません」と出る: Local OCR が開いているか、設定のスイッチがオンかを確かめてください
- 許可を「ブロック」してしまったとき: アドレス欄の左のアイコンを押し、「このデバイス上の他のアプリやサービスにアクセスする」を「許可する」に変えてください
