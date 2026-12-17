---
lang: en
home_url: /en.html
image: /assets/ogp/ogp-en.png
title: Local OCR
eyebrow: macOS · Windows
lead: Reads the characters in an image on your own computer. Nothing is sent anywhere. Handles kuzushiji, classical Chinese and Tibetan too.
alternate: { title: 日本語, url: ./, lang: ja }
nav:
  - { title: News, url: news-en.html }
  - { title: Guide (Japanese), url: guide.html }
  - { title: Changelog, url: changelog-en.html }
  - { title: GitHub, url: "https://github.com/nakamura196/local-ocr" }
quick_links:
  - { title: Download, text: "Mac, Windows, iPhone and iPad", url: "#download", mark: "↓" }
  - { title: How to use, text: Videos and step-by-step pages (Japanese), url: guide.html, mark: "▶" }
footer: "Contact: nakamura.satoru@mail.u-tokyo.ac.jp"
---

Images in, characters out — nothing else.
Recognition happens entirely on your computer; your images never leave it.

It reads Japanese (from modern print to pre-modern cursive, kuzushiji),
Chinese (classical and modern), English and Tibetan.
Choose the recognition engine to match the material.

![Local OCR window](images/screenshot-en.png)

### News

- 16 Dec 2026 [TongGuOCR added for classical Chinese manuscripts, with extended CJK font support](news/2026-12-16-v0114-en.html) (with video)
- 15 Dec 2026 [Direct PDF input, searchable PDF and new export formats, and NDLOCR Lite v2.0.0](news/2026-12-15-v0113-en.html) (with video)
- 16 Oct 2026 [The compare screen now highlights where engines disagree](news/2026-10-16-compare-diff-en.html) (with video)

[All news](news-en.html)

### Download

| | |
| --- | --- |
| Windows | [Microsoft Store](https://apps.microsoft.com/detail/9N07ZD1ZPKBZ) (free; the Store signs it, so no SmartScreen warning) |
| macOS | [App Store](https://apps.apple.com/app/id6829376468) (free; updates automatically) or [Releases](https://github.com/nakamura196/local-ocr/releases/latest) (signed and notarised `.dmg`; macOS 12 or later) |
| iPhone / iPad | [App Store](https://apps.apple.com/app/id6829376468) (free; iOS 17 or later) |

The iPhone / iPad version is for taking a photo and reading it on the spot.
Its engines are NDL Kotenseki OCR-Lite, NDLOCR-Lite, PP-OCRv6 and Apple Vision — partly different from the desktop version (no PaddleOCR-VL).

What's new in each version is in the [changelog](changelog-en.html). The Mac version downloaded from Releases doesn't update itself, so check it now and then (the App Store version updates automatically).

Nothing else to install. `llama-server`, which runs the PaddleOCR-VL model,
is bundled with the application; recognition models are fetched on first use.

### Watch

Four short videos play in a row: installing, basic use, more ways to use it, and using it from the TEI/IIIF editor.
The narration and captions are in Japanese.

<iframe src="https://www.youtube-nocookie.com/embed/DUlKilClRgM?playlist=DUlKilClRgM,qaLAR2l7FPI,SSWMVJbkjf8,O56_yGbKBVI&rel=0" title="How to use Local OCR" style="width:100%;aspect-ratio:16/10;border:0" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen loading="lazy"></iframe>

### What it does

- **Input**: image files, PDF files (multi-page supported), the clipboard, a folder (images and PDFs), or a [IIIF](https://iiif.io/) manifest URL
- **Output**: plain text (`.txt`), TEI/XML (`.xml`), searchable PDF (`.pdf`), JSON (`.json`), NDL XML (`.xml`), or visualized images (`.png`)
- **Compare**: run two engines over the same page and read the results side by side, with the characters where they disagree highlighted
- Japanese and English interface, light and dark

### Try it without installing

[IIIF Kasane](https://kasane.ldas.jp/en/viewer/) also opens images from your computer in the browser and reads their text.
Use it on a computer where you can't install apps, or to try things out first.
The images are not sent anywhere there either.
It has fewer engines than Local OCR: NDLOCR-Lite, NDL Kotenseki OCR-Lite, PP-OCR and a few others.

### Links

- [How to use](guide.md) (in Japanese)
- [Source code](https://github.com/nakamura196/local-ocr) (MIT)
- [Privacy policy](privacy-policy.md)

### Credits

- Satoru Nakamura (The University of Tokyo)
- Tensho Miyazaki (Tsurumi University; proposed and evaluated PaddleOCR-VL)
- Yoshimitsu Aitani (Toyo Bunko; testing and feature proposals)

Contact: nakamura.satoru@mail.u-tokyo.ac.jp
