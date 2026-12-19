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
