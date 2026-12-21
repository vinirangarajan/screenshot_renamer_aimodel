"""Undo log management: record renames before execution and reverse the last batch."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_LOG_PATH = Path(__file__).resolve().parent.parent / ".rename_undo_log.json"


def _read_log(log_path: Path) -> list[dict[str, Any]]:
    if not log_path.exists():
        return []
    try:
        data = json.loads(log_path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_log(log_path: Path, batches: list[dict[str, Any]]) -> None:
    log_path.write_text(json.dumps(batches, indent=2), encoding="utf-8")


def record_and_rename(
    old_path: Path,
    new_path: Path,
    batch_id: str,
    log_path: Path = DEFAULT_LOG_PATH,
) -> Path:
    """Record a rename in the undo log BEFORE executing the file rename."""
    batches = _read_log(log_path)
    batch = next((b for b in batches if b.get("batch_id") == batch_id), None)
    if batch is None:
        batch = {
            "batch_id": batch_id,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "renames": [],
        }
        batches.append(batch)

    entry = {"old": str(old_path.resolve()), "new": str(new_path.resolve())}
    batch["renames"].append(entry)
    _write_log(log_path, batches)

    old_path.rename(new_path)
    return new_path


def undo_last_batch(log_path: Path = DEFAULT_LOG_PATH) -> list[tuple[Path, Path, str]]:
    """Reverse the most recent rename batch. Returns list of (src, dst, status)."""
    batches = _read_log(log_path)
    if not batches:
        return []

    last_batch = batches.pop()
    results: list[tuple[Path, Path, str]] = []

    for item in reversed(last_batch.get("renames", [])):
        new_p = Path(item["new"])
        old_p = Path(item["old"])
        if not new_p.exists():
            results.append((new_p, old_p, "skipped (target missing)"))
            continue
        if old_p.exists():
            results.append((new_p, old_p, "skipped (original name already exists)"))
            continue
        new_p.rename(old_p)
        results.append((new_p, old_p, "restored"))

    _write_log(log_path, batches)
    return results

