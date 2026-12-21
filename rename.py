"""CLI entry point for Smart Screenshot Renamer.

Usage:
  python rename.py <folder> --dry-run
  python rename.py <folder>
  python rename.py undo
  python rename.py watch <folder> [--dry-run]
  python rename.py train [--csv ocr_text_v2.csv]
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from src.classify import DEFAULT_MODEL_PATH, IMAGE_EXTENSIONS, load_model, predict_file, train_from_csv
from src.export_nano import DEFAULT_NANO_PATH, export_nano_model
from src.undo import DEFAULT_LOG_PATH, record_and_rename, undo_last_batch
from src.watcher import watch_folder


def _iter_images(folder: Path, recursive: bool = False) -> list[Path]:
    it = folder.rglob("*") if recursive else folder.iterdir()
    return sorted(p for p in it if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)


def run_batch(
    folder: Path,
    dry_run: bool,
    recursive: bool,
    model_path: Path,
    log_path: Path,
) -> int:
    if not folder.is_dir():
        print(f"Error: folder not found: {folder}", file=sys.stderr)
        return 1

    files = _iter_images(folder, recursive=recursive)
    if not files:
        print(f"No images found in {folder}")
        return 0

    bundle = load_model(model_path)
    batch_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    renamed_count = 0
    review_count = 0

    for f in files:
        pred = predict_file(f, bundle=bundle, check_collisions=True)
        if not pred.auto_rename or not pred.proposed_name:
            review_count += 1
            print(f"{pred.old_name:35} -> {'needs review':32} (conf {pred.confidence:.2f})", flush=True)
            continue

        new_path = f.parent / pred.proposed_name
        if dry_run:
            print(f"{pred.old_name:35} -> {pred.proposed_name:32} (conf {pred.confidence:.2f})", flush=True)
        else:
            if new_path != f:
                record_and_rename(f, new_path, batch_id=batch_id, log_path=log_path)
                renamed_count += 1
            print(f"{pred.old_name:35} -> {pred.proposed_name:32} (conf {pred.confidence:.2f}) [renamed]", flush=True)

    print(
        f"\nSummary: {len(files)} file(s) | "
        f"{'would rename' if dry_run else 'renamed'}: "
        f"{len(files) - review_count if dry_run else renamed_count} | "
        f"needs review: {review_count}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)

    # Support both `python rename.py <folder> [--dry-run]` and subcommands (`undo`, `watch`, `train`)
    if args_list and args_list[0] == "undo":
        parser = argparse.ArgumentParser(prog="rename.py undo")
        parser.add_argument("--log", type=Path, default=DEFAULT_LOG_PATH, help="Undo log path")
        ns = parser.parse_args(args_list[1:])
        results = undo_last_batch(log_path=ns.log)
        if not results:
            print("Nothing to undo.")
            return 0
        for src, dst, status in results:
            print(f"{src.name:35} -> {dst.name:35} [{status}]")
        return 0

    if args_list and args_list[0] == "watch":
        parser = argparse.ArgumentParser(prog="rename.py watch")
        parser.add_argument("folder", type=Path, help="Folder to watch")
        parser.add_argument("--dry-run", action="store_true", help="Print proposed names without renaming")
        parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to classifier.joblib")
        parser.add_argument("--log", type=Path, default=DEFAULT_LOG_PATH, help="Undo log path")
        ns = parser.parse_args(args_list[1:])
        watch_folder(ns.folder, model_path=ns.model, dry_run=ns.dry_run, log_path=ns.log)
        return 0

    if args_list and args_list[0] == "train":
        parser = argparse.ArgumentParser(prog="rename.py train")
        parser.add_argument("--csv", type=Path, default=Path("ocr_text_v2.csv"), help="Training OCR CSV")
        parser.add_argument("--out", type=Path, default=DEFAULT_MODEL_PATH, help="Output joblib path")
        ns = parser.parse_args(args_list[1:])
        train_from_csv(ns.csv, output_path=ns.out)
        print(f"Trained and saved model to {ns.out}")
        return 0

    if args_list and args_list[0] == "export-nano":
        parser = argparse.ArgumentParser(prog="rename.py export-nano")
        parser.add_argument("--csv", type=Path, default=Path("ocr_text_v2.csv"), help="Training OCR CSV")
        parser.add_argument("--out", type=Path, default=DEFAULT_NANO_PATH, help="Output nano JSON path")
        parser.add_argument("--max-features", type=int, default=4000, help="Max vocabulary n-grams")
        ns = parser.parse_args(args_list[1:])
        export_nano_model(ns.csv, output_path=ns.out, max_features=ns.max_features)
        size_kb = ns.out.stat().st_size / 1024.0
        print(f"Exported nano model to {ns.out} ({size_kb:.1f} KB)")
        return 0

    parser = argparse.ArgumentParser(description="Smart Screenshot Renamer CLI")
    parser.add_argument("folder", type=Path, help="Folder containing screenshots to classify/rename")
    parser.add_argument("--dry-run", action="store_true", help="Preview renames without modifying files")
    parser.add_argument("--recursive", action="store_true", help="Include subfolders")
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL_PATH, help="Path to classifier.joblib")
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG_PATH, help="Undo log path")
    ns = parser.parse_args(args_list)
    return run_batch(
        folder=ns.folder,
        dry_run=ns.dry_run,
        recursive=ns.recursive,
        model_path=ns.model,
        log_path=ns.log,
    )


if __name__ == "__main__":
    raise SystemExit(main())

