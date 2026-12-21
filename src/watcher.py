"""Watchdog folder watcher that waits for file completion before classifying/renaming."""

from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from src.classify import IMAGE_EXTENSIONS, load_model, predict_file
from src.undo import DEFAULT_LOG_PATH, record_and_rename

IGNORED_SUFFIXES = {".tmp", ".crdownload", ".part", ".partial"}


def wait_for_file_ready(path: Path, timeout: float = 15.0, interval: float = 0.5) -> bool:
    """Wait until a newly created file stops growing and can be opened."""
    deadline = time.monotonic() + timeout
    last_size = -1
    while time.monotonic() < deadline:
        if not path.exists():
            return False
        try:
            size = path.stat().st_size
            if size > 0 and size == last_size:
                with open(path, "rb"):
                    return True
            last_size = size
        except OSError:
            pass
        time.sleep(interval)
    return False


class ScreenshotHandler(FileSystemEventHandler):
    """Handle newly created/moved image files in the watched directory."""

    def __init__(
        self,
        bundle: dict,
        dry_run: bool = False,
        log_path: Path = DEFAULT_LOG_PATH,
    ) -> None:
        self.bundle = bundle
        self.dry_run = dry_run
        self.log_path = log_path
        self._seen_targets: set[Path] = set()

    def _process(self, src_path: str) -> None:
        p = Path(src_path)
        if p.suffix.lower() in IGNORED_SUFFIXES:
            return
        if p.suffix.lower() not in IMAGE_EXTENSIONS:
            return
        if p.resolve() in self._seen_targets:
            return
        if not wait_for_file_ready(p):
            return

        pred = predict_file(p, bundle=self.bundle, check_collisions=True)
        if not pred.auto_rename or not pred.proposed_name:
            print(f"{pred.old_name:35} -> needs review                 (conf {pred.confidence:.2f})")
            return

        new_path = p.parent / pred.proposed_name
        if new_path == p:
            return

        if self.dry_run:
            print(f"{pred.old_name:35} -> {pred.proposed_name:32} (conf {pred.confidence:.2f}) [dry-run]")
            return

        batch_id = f"watch-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        self._seen_targets.add(new_path.resolve())
        record_and_rename(p, new_path, batch_id=batch_id, log_path=self.log_path)
        print(f"{pred.old_name:35} -> {pred.proposed_name:32} (conf {pred.confidence:.2f}) [renamed]")

    def on_created(self, event) -> None:
        if not event.is_directory:
            self._process(event.src_path)

    def on_moved(self, event) -> None:
        if not event.is_directory:
            self._process(event.dest_path)


def watch_folder(
    folder: str | Path,
    model_path: str | Path | None = None,
    dry_run: bool = False,
    log_path: Path = DEFAULT_LOG_PATH,
) -> None:
    """Start watching a folder for new screenshots until Ctrl+C."""
    target = Path(folder)
    if not target.is_dir():
        raise NotADirectoryError(f"Not a directory: {target}")

    bundle = load_model(model_path) if model_path else load_model()
    handler = ScreenshotHandler(bundle=bundle, dry_run=dry_run, log_path=log_path)
    observer = Observer()
    observer.schedule(handler, str(target), recursive=False)
    observer.start()
    mode = "DRY-RUN" if dry_run else "LIVE"
    print(f"Watching {target.resolve()} ({mode}). Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        observer.stop()
    observer.join()

