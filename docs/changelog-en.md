---
lang: en
home_url: /en.html
image: /assets/ogp/ogp-en.png
title: Changelog
eyebrow: Local OCR
lead: What changed in each version. Newest first.
alternate: { title: 日本語, url: changelog.html, lang: ja }
nav:
  - { title: Home, url: en.html }
  - { title: News, url: news-en.html }
  - { title: Guide (Japanese), url: guide.html }
  - { title: GitHub, url: "https://github.com/nakamura196/local-ocr" }
footer: "Contact: nakamura.satoru@mail.u-tokyo.ac.jp"
---

The Windows version (Microsoft Store) and the Mac [App Store](https://apps.apple.com/app/id6829376468) version are updated automatically by the store.
The Mac version downloaded from [Releases](https://github.com/nakamura196/local-ocr/releases/latest) (`.dmg`) is not. Download the new version and replace the old one in your Applications folder.
Downloaded recognition models are kept, so you don't need to fetch them again.
{: .point }

Dates are in Japan time.

### 0.1.16 (20 December 2026)

- TongGuOCR (historical Chinese) can now give the position of each line, including each line of double-column interlinear notes. To use it, choose "With line positions" for TongGuOCR in Settings. The part that finds the lines (about 123 MB) is downloaded once. Reading takes two to three times as long as "Text only", which remains the default.
- On a Mac, reading could become slow while the Local OCR window was hidden behind another window, for example when using it from Utsushi in a browser. This is fixed.

### 0.1.15 (19 December 2026)

- Fixed TongGuOCR (historical Chinese) results sometimes containing leftover position marks such as `<left>` and `<down>`. They are now turned into line breaks, like the other position marks.
- The new address of the TEI/IIIF editor Utsushi (`https://utsushi.ldas.jp`) is now included by default under "Pages allowed to connect" in "Let other tools use this". If you had allowed one of its former addresses, the new one is added automatically.

### 0.1.14 (17 December 2026)

- Added "TongGuOCR (historical Chinese)" as a recognition engine. It excels at historical manuscripts, variant glyphs, vertical text, and interlinear annotations. Download it in Settings (about 1.7 GB).
- Added automatic fallback font rendering (Jigmo2) downloaded alongside TongGuOCR so Unicode CJK Extension B–F variant glyphs display properly instead of placeholder boxes.
- Added an OS-native screen capture shortcut hint on the landing screen.

### 0.1.13 (15 December 2026)

- Updated "NDLOCR Lite (modern print)" to the latest v2.0.0 models (released November 2026), improving handwritten text and tatechuyoko recognition. If you downloaded NDLOCR Lite in 0.1.12 or earlier, download it again in Settings (about 157 MB).
- PDF files can now be opened directly. Multi-page PDFs open as a page bundle, and PDFs inside folders are included automatically.
- Added four new export formats: Searchable PDF (.pdf) with a transparent text layer, JSON (.json), NDL XML (.xml), and visualized images (.png) with line boxes overlaid. All formats are also available from the command line (`--format`, `--viz`, `--pdf-visible`).

### 0.1.12 (17 October 2026)

- PP-OCRv6 (print, multilingual) now uses a larger, more accurate model (medium instead of small). On 28 pages of classical Chinese woodblock prints, the characters that differ from PaddleOCR-VL fell from 167 to 148. In exchange, a page takes about 6 seconds instead of about 3.
- If you downloaded PP-OCRv6 in 0.1.11, download it again in Settings (about 140 MB).

### 0.1.11 (16 October 2026)

- New engine: PP-OCRv6 (print, multilingual). It reads print line by line — Chinese, English, Japanese, and Latin-script languages. Download it in Settings (about 30 MB). Vertical pages are read with columns in right-to-left order.
- On the compare screen, characters that the engines read differently are now highlighted. Each column also shows its match rate and the number of differing characters. Turn the colours off with "Highlight differences".
- On the compare screen, the result used for copying and saving is now labelled "In use". A result without line positions (no boxes on the image) is labelled "In use (no positions)".
- The Mac version now needs macOS 12 (Monterey) or later. It no longer runs on macOS 11 (Big Sur).

### 0.1.10 (4 October 2026)

- Yigdzin-1 (Tibetan) could fail with "Could not start the OCR engine" and read nothing. This happened on computers where another app was already using the port its reading engine listens on (8081). If the port is taken, it now moves to a free one. PaddleOCR-VL is fixed in the same way.
- If the engine still cannot start, the reason (in English) is now shown under the error. Please include it when you contact us.

### 0.1.9 (4 October 2026)

- When the app was force-quit or crashed, the reading engine it uses (llama-server) could keep running in the background, holding about 800 MB of memory. It now stops however the app ends. Closing the window stops it as before.

### 0.1.8 (4 October 2026)

- With Yigdzin-1 (Tibetan), a ruler in the photo could make the whole page end with "No text found". Lines that cannot be read are now skipped, and the other lines are still returned.
- When reading fails, the app no longer shows "No text found"; it reports the failure instead.
- Re-reading a line no longer replaces the text with just a short mark such as ༄༅། །.

### 0.1.7 (2 October 2026)

- Yigdzin-1 (Tibetan) no longer keeps repeating the same words after the end of a manuscript line. A page used to take several minutes and the result was buried in repetition; now only each line's reading is kept, and a page takes about 20 seconds to a minute.
- When a ruler or the edge of the paper is mistaken for a line, that line is left out of the result.

### 0.1.6 (28 September 2026)

- Draw a box on the image to read only that area.
- Choose how each engine reads, in Settings.
  - PaddleOCR-VL: "Text only" (as before) or "With line positions"
  - The two NDL engines: "Find the lines, then read" (as before) or "Read as one line"
- With "With line positions", PaddleOCR-VL lines are re-sorted into vertical reading order. Interlinear notes (warichū) come out right column first, then left.
- The app tells you when lines went missing or the same character was repeated.

### 0.1.5 (26 September 2026)

- The TEI/IIIF Editor's "Page OCR" can use PaddleOCR-VL, with a position (box) for each line.
- Fixed PaddleOCR-VL breaking down on images with a ruler in them.
- The editor's new URL (tei-editor.ldas.jp) can connect without changing any settings.

### 0.1.4 (25 September 2026)

- Darker, thicker scrollbars that are easier to find.
- On the Compare screen, the engine checkboxes wrap instead of running off the screen.
- Large page images are shrunk before display, so the app stays responsive.

### 0.1.3 (24 September 2026)

- Added Yigdzin-1, an engine for Tibetan.

### 0.1.2 (23 September 2026)

- On a Japanese Mac, the open and save dialogs are in Japanese.
- The menu shows each engine's full name.
- Download sizes use one unit.

### 0.1.1 (23 September 2026)

- Fixed a Japanese Mac showing the English screen on first launch.
- The model folder can be moved with the `LOCAL_OCR_DATA_DIR` environment variable (for advanced users).

### 0.1.0 (22 September 2026)

First release, for Mac, followed by Windows on the Microsoft Store.

- Read an image, check the result, and save it as text or TEI/XML.
- Engines: NDLOCR-Lite (modern Japanese print), NDL Kotenseki OCR-Lite (pre-modern Japanese, cursive), PaddleOCR-VL (classical Chinese, multilingual), Apple Vision (Mac only).
- The Compare screen shows two engines' results side by side.
