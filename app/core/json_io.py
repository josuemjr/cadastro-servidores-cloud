"""Escrita/leitura JSON com arquivo temporário + rename e file lock."""

from __future__ import annotations

import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

try:
    import msvcrt
except ImportError:  # pragma: no cover
    msvcrt = None  # type: ignore

try:
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None  # type: ignore


def _lock_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + ".lock")


@contextmanager
def file_lock(path: Path) -> Iterator[None]:
    """Lock exclusivo por arquivo irmão `.lock` (Windows/Unix)."""
    lock_file = _lock_path(path)
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_file, "a+b")
    try:
        if msvcrt is not None:
            fh.seek(0)
            if fh.read(1) == b"":
                fh.write(b"0")
                fh.flush()
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
        elif fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        try:
            if msvcrt is not None:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            elif fcntl is not None:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        fh.close()


def atomic_json_write(
    path: Path,
    data: Any,
    *,
    indent: int | None = 2,
    default: Any = None,
    trailing_newline: bool = False,
    ensure_ascii: bool = False,
) -> None:
    """Serializa JSON em arquivo temporário no mesmo diretório e faz replace atômico."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=ensure_ascii, indent=indent, default=default)
    if trailing_newline and not payload.endswith("\n"):
        payload += "\n"

    with file_lock(path):
        fd, tmp_name = tempfile.mkstemp(
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp:
                tmp.write(payload)
                tmp.flush()
                os.fsync(tmp.fileno())
            Path(tmp_name).replace(path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise


def atomic_text_append(path: Path, line: str) -> None:
    """Append de uma linha com lock (ex.: NDJSON)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = line if line.endswith("\n") else line + "\n"
    with file_lock(path):
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
