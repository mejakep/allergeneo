"""SQLite backups to DATA_PATH/backups using the online backup API."""
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path


def backup_database(db_path: Path, backup_dir: Path, keep_days: int, label: str = "nightly") -> Path | None:
    if not db_path.exists():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"allergeneo-{stamp}-{label}.db"
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    prune(backup_dir, keep_days)
    return target


def prune(backup_dir: Path, keep_days: int) -> None:
    cutoff = datetime.now() - timedelta(days=keep_days)
    for f in backup_dir.glob("allergeneo-*.db"):
        if datetime.fromtimestamp(f.stat().st_mtime) < cutoff:
            f.unlink()
