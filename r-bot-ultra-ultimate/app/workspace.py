import os
from app.config import settings


def _safe_path(filename: str) -> str:
    os.makedirs(settings.workspace_dir, exist_ok=True)
    clean = os.path.basename(filename.strip())
    if not clean:
        raise ValueError("Invalid filename")
    return os.path.join(settings.workspace_dir, clean)


def list_workspace_files() -> list[dict]:
    os.makedirs(settings.workspace_dir, exist_ok=True)
    out = []
    for fn in sorted(os.listdir(settings.workspace_dir)):
        if fn == ".gitkeep":
            continue
        fp = os.path.join(settings.workspace_dir, fn)
        if os.path.isfile(fp):
            out.append({"name": fn, "size": os.path.getsize(fp)})
    return out


def write_workspace_file(filename: str, content: str) -> dict:
    fp = _safe_path(filename)
    with open(fp, "w", encoding="utf-8") as f:
        f.write(content)
    return {"name": os.path.basename(fp), "size": os.path.getsize(fp)}


def read_workspace_file(filename: str) -> str:
    fp = _safe_path(filename)
    if not os.path.isfile(fp):
        raise FileNotFoundError("File not found")
    with open(fp, "r", encoding="utf-8") as f:
        return f.read()
