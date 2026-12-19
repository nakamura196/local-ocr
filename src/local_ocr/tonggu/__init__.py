"""TongGuOCR with line positions: find the lines, read them in blocks, join the two.

The recognition model returns text only. The authors' own pipeline finds the lines with
a separate detector, cuts the page into blocks of lines and reads block by block. This
package does the same without PyTorch, MMCV, shapely or SciPy:

- `detect.py`    the line detector on ONNX Runtime (CPU)
- `blocking/`    grouping the lines into blocks
- `crop.py`      cutting one block out, with the lines of other blocks painted over
- `align.py`     deciding which box each line of text belongs to (ours, not upstream's)
- `pipeline.py`  the whole page

Most of it is ported from TongGuOCR (Apache-2.0). See NOTICE in the repository root.
"""
