"""Text normalization for the screenshot category classifier."""

import re


def clean_text(text: str) -> str:
    """Normalize OCR text for character n-gram classification.

    Lowercases, preserves movie-format tokens (2D/3D), strips digits and
    punctuation so dates/years do not leak labels, and collapses whitespace.
    """
    t = text.lower()
    t = re.sub(r"\b2d\b", " twod ", t)
    t = re.sub(r"\b3d\b", " threed ", t)
    t = re.sub(r"\d+", " ", t)
    t = re.sub(r"[^a-z\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()

