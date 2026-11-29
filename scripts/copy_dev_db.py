r"""Copy a Sextant DB to a development DB with the SQLite backup API.

    python scripts/copy_dev_db.py D:/sextant/data/sextant.db data/dev.db

The source is opened read-only (`mode=ro`); the backup API takes a consistent snapshot even while another
process writes to it. The target must not exist (never overwritten). Then run the API with SEXTANT_DB=data/dev.db.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path


def copy(src: Path, dst: Path) -> dict:
    if dst.exists():
        raise SystemExit(f"{dst} exists; delete it first if you really want a fresh copy")
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(f"file:{src.resolve().as_posix()}?mode=ro", uri=True)
    d = sqlite3.connect(dst)
    try:
        s.backup(d)
        counts = {t: d.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                  for (t,) in d.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    finally:
        d.close()
        s.close()
    return counts


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print(copy(Path(sys.argv[1]), Path(sys.argv[2])))
