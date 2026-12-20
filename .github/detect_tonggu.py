"""Run only the line detector on one image: folder, image, output. Temporary check."""
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

from local_ocr.tonggu.detect import LayoutDetector

folder, image, out = sys.argv[1:]
detector = LayoutDetector(Path(folder))
page = np.asarray(Image.open(image).convert("RGB"))
start = time.time()
lines = detector(page)
print(f"{len(lines)} lines in {time.time() - start:.1f}s, image {page.shape}")
Path(out).write_text(json.dumps([[float(v) for v in ln] for ln in lines]))
if not lines:
    sys.exit("no line found")
