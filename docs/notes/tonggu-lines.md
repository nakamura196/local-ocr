# TongGuOCR: line positions

Lab notes. Entries are appended under dated headings and earlier ones are not rewritten; a
mistake is put right under a new date.

## 2026-12-19

**What.** TongGuOCR's recognition model returns text without positions. The authors' own
pipeline finds the lines with a separate detector, cuts the page into blocks and reads block
by block. The detector needs PyTorch, MMCV and MMRotate, which we do not want to ship. It
was converted to ONNX and the parts around the network were rewritten with numpy and OpenCV
(`src/local_ocr/tonggu/`).

**Detector against the original.** 35 pages, 1,325 lines: IoU 0.9 or more for 1,323, all four
sides within 2 px for 1,313, no change of reading order. One small line is missing and one is
off; why is not known. About 2.7 s per page on the CPU of an Apple silicon Mac (median).

**Non-obvious.** The original means to pick one feature map by the size of a region but
overwrites its own loop variable, and so averages all four maps. Doing it the intended way
lowers the median IoU to 0.897. The weights were trained with the averaging, so it has to be
kept.

**Matching text to boxes.** The text of a block and the boxes of a block often differ in
number. Every box is also read alone, and text, size and order are weighed together
(`align.py`). 20 pages with interlinear notes, 763 lines read, 766 in the proofread text:

| | lines |
| --- | --- |
| box and text both agree with the proofread line | 708 |
| box agrees, text less than half alike | 28 |
| no box | 7 |
| box overlaps no proofread line (IoU below 0.5) | 20 |

The same numbers as the prototype that used SciPy, so the replacement solver and the JPEG
encoding of the app cost nothing.

**Time.** Two to three times "text only": 5 pages, 10.9 to 11.6 s against 24.1 to 32.2 s. The
machine was busy with other work, so the ratio says more than the seconds.

**Rejected.**

- Pairing by count alone (first text to first box). One extra or missing line shifts the rest.
- Reading only the separate boxes. Short notes lose their context and are misread.
- Making the files part of the engine's required download. Everyone who already has
  TongGuOCR would be told it is not downloaded.

**Limits.** The weights of the matching were chosen on the same 20 pages. Most boxes of the
proofread text came from another OCR engine, so agreement there favours that engine's way of
drawing boxes. On a page of sound glosses with 210 lines, 19 got no box. The step that
flattens curved paper is not ported. Windows is not tested.

## 2026-12-19, later: correction and publication

**Correction.** The entry above says that the original "overwrites its own loop variable" and
that the weights "were trained with the averaging". Neither was established. The code adds up
the maps with `+=`, divides by their number and keeps the former assignment as a comment, so
the averaging looks intended; the names and docstrings still describe picking one map. How the
model was trained was not checked. What was measured stands: picking one map gives a median IoU
of 0.897 against the original, averaging gives 1.0.

**Published.** The three ONNX files are at `nakamura196/tonggu-ocr-layout-onnx` on Hugging Face
and `LAYOUT_REV` is set, so the mode is now offered to everyone.

## 2026-12-19, later still: the built app, and App Nap

**Checked.** A signed build of main (7f9eec4) with an empty settings folder fetched the three files from Hugging Face by
itself, read a page with positions, and served the production site of Utsushi: six pages of 039-03 (34, 36, 46, 48, 49,
50), one call per page, nothing to check on any of them. The way used until now had left 34, 46 and 48 out, and 36 at first.

**Found: 3 to 5 times slower once the window is behind another one.** The same 10-line page took 7 s right after the
start and 26 to 32 s half a minute later; the priority of the process had dropped from 47 to 4 (App Nap). Utsushi runs in
the browser, so this is the normal case. Reading the text alone hardly suffers, as llama-server is a process of its own;
the line detector runs in ours.

**Change.** `core/awake.py` tells macOS that the user is waiting for as long as `reading.read` runs. From priority 4 the
same page then takes 7 to 9 s, and the six pages 24 s each instead of 48 s.

**Against the way used until now** (text, then PaddleOCR-VL for the positions), four pages in turn on a busy machine:
66.8 s against 95.4 s on the first reading, 28.8 s against 52.1 s on the second, when llama-server has the images in its cache.
So a page takes about 1.4 times as long.

**Rejected for now.** Reading the single lines four at a time, as llama-server allows: the same result on three
pages, but only 10 to 18 % faster. Passing `-NSAppSleepDisabled YES` to the app: it does not open its endpoint then.

**Not checked.** Windows, which has its own way of slowing down background programs. The settings screen by hand.

## 2026-12-20: correction of the IoU for picking one map

**Correction.** The median IoU of 0.897 given twice above, for picking one feature map by the size of a region, could not
be reproduced, and its log was not kept. Measured again on 2026-12-19, with one map picked for both the boxes and the
masks: median 0.893, and 588 of 1,325 lines at 0.9 or more. Use these figures. The conclusion is the same: averaging the
four maps, as the original does, gives a median of 1.0 and 1,323 of 1,325 lines.

## 2026-12-22: the memory of llama-server grows with every page

**Report.** Reading a whole book "with line positions" from Utsushi on Windows (i9-14900, 32 GB, integrated graphics only)
ended with an app closing after about three hours and just over 50 pages. Which of the two, Local OCR or the browser, is
not known.

**Measured** on an M4 Max, pages of 117_10 at 2400 px, one block and then every line alone (11 or 21 calls per page).
Resident memory of llama-server b10776, in MB:

| | start | page 1 | page 2 | page 3 | page 4 |
| --- | --- | --- | --- | --- | --- |
| as started until now | 2273 | 2578 | 3156 | 3685 | 4216 |
| `--cache-ram 0` | 2289 | 2376 | 2390 | | |

llama-server keeps past prompts in memory, up to 8192 MiB by default. They only help when a prompt comes again.
The app itself stayed at 1.7 to 2.0 GB.

**Change.** `--cache-ram 0` for every engine that runs on llama-server.

**Time.** The same two pages one run after the other: 14.4 and 29.1 s without the store, 19.8 and 26.9 s with it. The
machine was busy (load around 50), so this only shows that there is no large loss. Reading the very same image
again may get slower, as that is what the store is for; not measured.

**Not checked.** Windows. That this was the cause of the report. Whether the store really stops at 8 GB. A whole book.
