"""Coding-agent file tools (like Cline / OpenHands' editor): the agent can read, create and edit text
files, but only inside one workspace folder. Reading is free; writing and editing need approval.
shortcut: no total-size quota and no undo, so download your work with the file list; the folder is
wiped on every Render deploy (free disk is not persistent)."""
from pathlib import Path

from .tools import Tool, ToolError

MAX_FILE = 200_000


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, rel):
        # resolve() follows symlinks, so a link pointing outside is rejected too
        p = (self.root / str(rel)).resolve()
        if p != self.root and self.root not in p.parents:
            raise ToolError("path is outside the workspace")
        return p

    def list(self, rel="."):
        d = self.path(rel)
        if not d.is_dir():
            raise ToolError("not a folder")
        names = [c.name + ("/" if c.is_dir() else "") for c in sorted(d.iterdir())]
        return "\n".join(names[:200]) or "(empty)"

    def read(self, rel):
        f = self.path(rel)
        if not f.is_file():
            raise ToolError("file not found")
        if f.stat().st_size > MAX_FILE:
            raise ToolError("file too large to read")
        try:
            return f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise ToolError("not a UTF-8 text file")

    def write(self, rel, content):
        if len(content) > MAX_FILE:
            raise ToolError("content too large")
        f = self.path(rel)
        if f == self.root or f.is_dir():
            raise ToolError("that path is a folder")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(content, encoding="utf-8")
        return f"wrote {len(content)} characters to {f.relative_to(self.root)}"

    def edit(self, rel, old, new):
        text = self.read(rel)
        n = text.count(old) if old else 0
        if n != 1:
            raise ToolError(f"'old' must match exactly once, found {n}; include more surrounding text")
        return self.write(rel, text.replace(old, new, 1))


def build_tools(ws):
    return {t.name: t for t in [
        Tool("fs_list", "List files in a workspace folder.", '{"path": str}',
             lambda path=".": ws.list(str(path))),
        Tool("fs_read", "Read a text file from the workspace.", '{"path": str}',
             lambda path: ws.read(str(path))),
        Tool("fs_write", "Create or overwrite a workspace file with the given content.",
             '{"path": str, "content": str}', lambda path, content: ws.write(str(path), str(content)),
             dangerous=True),
        Tool("fs_edit", "Replace one exact piece of text in a workspace file (old must occur once).",
             '{"path": str, "old": str, "new": str}',
             lambda path, old, new: ws.edit(str(path), str(old), str(new)), dangerous=True),
    ]}
