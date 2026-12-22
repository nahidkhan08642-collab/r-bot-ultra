"""Local-first file storage with traversal protection and optional compression.

This is the reliable default backend. Cloud providers can be added behind the same
interface later; no third-party service is assumed to be unlimited or permanently free.
"""
import gzip
import os
from pathlib import Path

MAX_FILE_BYTES = 50 * 1024 * 1024


class StorageError(Exception):
    pass


class Storage:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, rel):
        raw = str(rel or ".")
        target = (self.root / raw).resolve()
        if target != self.root and self.root not in target.parents:
            raise StorageError("path is outside the storage folder")
        return target

    def list(self, rel="."):
        folder = self._path(rel)
        if not folder.is_dir():
            raise StorageError("folder not found")
        items = []
        for p in sorted(folder.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))[:500]:
            items.append({"name": p.name, "type": "folder" if p.is_dir() else "file",
                          "size": p.stat().st_size if p.is_file() else None})
        return items

    def read_text(self, rel):
        p = self._path(rel)
        if not p.is_file():
            raise StorageError("file not found")
        if p.stat().st_size > MAX_FILE_BYTES:
            raise StorageError("file exceeds the 50 MB limit")
        try:
            return p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise StorageError("file is not UTF-8 text")

    def write_text(self, rel, content):
        p = self._path(rel)
        if p == self.root or p.exists() and p.is_dir():
            raise StorageError("path must point to a file")
        data = str(content).encode("utf-8")
        if len(data) > MAX_FILE_BYTES:
            raise StorageError("file exceeds the 50 MB limit")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, p)
        finally:
            if tmp.exists():
                tmp.unlink()
        return str(p.relative_to(self.root))

    def delete(self, rel):
        p = self._path(rel)
        if p == self.root or not p.exists() or not p.is_file():
            raise StorageError("file not found")
        p.unlink()

    def compress(self, rel, algorithm="gzip"):
        src = self._path(rel)
        if not src.is_file():
            raise StorageError("file not found")
        if src.stat().st_size > MAX_FILE_BYTES:
            raise StorageError("file exceeds the 50 MB limit")
        data = src.read_bytes()
        if algorithm == "gzip":
            out = gzip.compress(data, compresslevel=6, mtime=0)
            suffix = ".gz"
        elif algorithm == "snappy":
            try:
                import snappy
            except ImportError:
                raise StorageError("Snappy is optional. Install requirements-storage-snappy.txt first.")
            out = snappy.compress(data)
            suffix = ".snappy"
        else:
            raise StorageError("unsupported compression algorithm")
        dest = src.with_name(src.name + suffix)
        if dest == src:
            raise StorageError("invalid output path")
        tmp = dest.with_name(dest.name + ".tmp")
        try:
            tmp.write_bytes(out)
            os.replace(tmp, dest)
        finally:
            if tmp.exists():
                tmp.unlink()
        return str(dest.relative_to(self.root))
