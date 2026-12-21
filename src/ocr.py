"""OCR text extraction using RapidOCR with small-image upscaling."""

from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

_OCR_ENGINE = None


def _get_ocr() -> RapidOCR:
    """Lazily initialize the RapidOCR engine once per process."""
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        _OCR_ENGINE = RapidOCR()
    return _OCR_ENGINE


def _read_image(path: Path):
    """Read an image via OpenCV, falling back to Pillow for formats like WebP."""
    img = cv2.imread(str(path))
    if img is not None:
        return img
    try:
        with Image.open(path) as pil_img:
            rgb = pil_img.convert("RGB")
            return cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)
    except Exception:
        return None


def get_text_v2(path: str | Path, max_chars: int = 2000) -> str:
    """Extract text from an image file, upscaling small images 2x first."""
    img = _read_image(Path(path))
    if img is None:
        return ""
    h, w = img.shape[:2]
    if max(h, w) < 1000:
        img = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    result, _ = _get_ocr()(img)
    if not result:
        return ""
    return " ".join(item[1] for item in result)[:max_chars]

