"""Comparing two pictures: how far apart they are, and one image that shows where."""
from __future__ import annotations

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy otherwise reserves about 30 MB per processor thread
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

VISIBLE = 24  # a colour step of 24 of 255 on a pixel is seen as different


def difference(a, b):
    """dict(mean, visible, worst) in percent: average colour distance, share of clearly different pixels, largest step."""
    if a.size != b.size:
        raise ValueError("Pictures of different size: %s and %s." % (a.size, b.size))
    delta = np.abs(np.asarray(a.convert("RGB"), dtype=np.int16) - np.asarray(b.convert("RGB"), dtype=np.int16))
    return dict(mean=round(float(delta.mean()) / 2.55, 3), visible=round(float((delta.max(axis=2) > VISIBLE).mean()) * 100, 3),
                worst=round(float(delta.max()) / 2.55, 1))


def sheet(a, b, path, width=640):
    """Save first picture | second picture | difference made four times stronger."""
    first, second = np.asarray(a.convert("RGB"), dtype=np.int16), np.asarray(b.convert("RGB"), dtype=np.int16)
    apart = Image.fromarray(np.clip(np.abs(first - second) * 4, 0, 255).astype(np.uint8))
    height = max(1, round(a.height * width / a.width))
    out = Image.new("RGB", (width * 3 + 16, height), (128, 128, 128))
    for i, picture in enumerate((a.convert("RGB"), b.convert("RGB"), apart)):
        out.paste(picture.resize((width, height), Image.Resampling.LANCZOS), (i * (width + 8), 0))
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path)
