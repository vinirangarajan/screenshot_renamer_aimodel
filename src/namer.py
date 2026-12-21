"""Clean, collision-safe filename builder from category label and extracted fields."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

CATEGORY_PREFIX = {
    "movie": "movie",
    "ticket": "ticket",
    "utility": "utility",
    "chatapp": "chat",
}

_WIN_FORBIDDEN = re.compile(r'[/\\:*?"<>|]')


def sanitize_slug(value: str, max_len: int = 32) -> str:
    """Lowercase, convert spaces/underscores to hyphens, strip Windows-forbidden chars."""
    s = value.lower().strip()
    s = _WIN_FORBIDDEN.sub("", s)
    s = re.sub(r"[\s_]+", "-", s)
    s = re.sub(r"[^a-z0-9\-]", "", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s[:max_len].strip("-")


def build_name(
    label: str,
    fields: dict[str, Any],
    ext: str,
    target_dir: str | Path | None = None,
    max_stem_len: int = 80,
) -> str:
    """Build a clean, unique filename from a label, extracted fields, and extension.

    Drops any missing fields rather than inventing placeholders, caps the stem
    length, preserves the original extension, and appends _2, _3, ... if a
    collision exists in target_dir.
    """
    prefix = CATEGORY_PREFIX.get(label, sanitize_slug(label) or "file")
    parts: list[str] = [prefix]

    if label == "movie":
        ordered_keys = ("movie_name", "date")
    elif label == "ticket":
        ordered_keys = ("mode", "route", "operator", "date")
    elif label == "utility":
        ordered_keys = ("provider", "date")
    elif label == "chatapp":
        ordered_keys = ("app", "date")
    else:
        ordered_keys = ("date",)

    for key in ordered_keys:
        val = fields.get(key)
        if not val:
            continue
        slug = sanitize_slug(str(val), max_len=36)
        if slug and slug not in parts:
            parts.append(slug)

    stem = "_".join(parts)
    if len(stem) > max_stem_len:
        stem = stem[:max_stem_len].rstrip("_-")

    norm_ext = ext if ext.startswith(".") or not ext else f".{ext}"
    norm_ext = norm_ext.lower()
    candidate = f"{stem}{norm_ext}"

    if target_dir is not None:
        dest_dir = Path(target_dir)
        counter = 2
        while (dest_dir / candidate).exists():
            candidate = f"{stem}_{counter}{norm_ext}"
            counter += 1

    return candidate

