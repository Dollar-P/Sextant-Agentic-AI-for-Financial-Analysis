"""Exclusive OS lock shared by the managed server and the real CLI."""
from contextlib import contextmanager
import os

from core.store import db_path


class ExecutionBusy(RuntimeError):
    pass


@contextmanager
def execution_owner():
    database = db_path().resolve()
    path = database.with_name(f"{database.name}.execution.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as file:
        file.seek(0, os.SEEK_END)
        if file.tell() == 0:
            file.write(b"0")
            file.flush()
        file.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ExecutionBusy("Another process owns real execution for this database.") from exc
        yield
