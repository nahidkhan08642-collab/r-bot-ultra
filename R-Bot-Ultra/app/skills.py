"""File-based skills (Hermes-style). A skill is a markdown file with simple frontmatter:

---
name: web-research
description: when to use this skill
---
instructions...

Skills the agent proposes for itself go to skills/pending/ and are inactive
until the admin approves them.
"""
import re
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,40}$")


class SkillError(Exception):
    pass


def _check_name(name):
    if not NAME_RE.match(name or ""):
        raise SkillError("skill name must be 2-41 chars: lowercase letters, digits, dashes")


def _parse(path):
    text = path.read_text(encoding="utf-8")
    meta, body = {}, text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
            body = parts[2].strip()
    return {"name": meta.get("name", path.stem), "description": meta.get("description", ""),
            "body": body}


def _list(directory):
    directory = Path(directory)
    if not directory.is_dir():
        return []
    out = []
    for p in sorted(directory.glob("*.md")):
        try:
            s = _parse(p)
        except (OSError, UnicodeDecodeError):
            continue
        out.append({"name": s["name"], "description": s["description"]})
    return out


def list_skills(skills_dir):
    return _list(skills_dir)


def list_pending(skills_dir):
    return _list(Path(skills_dir) / "pending")


def get_skill(skills_dir, name):
    _check_name(name)
    path = Path(skills_dir) / f"{name}.md"
    if not path.is_file():
        raise SkillError(f"skill '{name}' not found")
    return _parse(path)["body"]


def get_pending(skills_dir, name):
    _check_name(name)
    path = Path(skills_dir) / "pending" / f"{name}.md"
    if not path.is_file():
        raise SkillError(f"pending skill '{name}' not found")
    return _parse(path)


def write_pending(skills_dir, name, description, body):
    _check_name(name)
    if len(body) > 8000 or len(description) > 300:
        raise SkillError("skill too long")
    if (Path(skills_dir) / f"{name}.md").exists():
        raise SkillError("a skill with this name already exists")
    pending = Path(skills_dir) / "pending"
    pending.mkdir(parents=True, exist_ok=True)
    description = description.replace("\n", " ").replace("---", "-")
    body = body.replace("\n---\n", "\n- - -\n")
    (pending / f"{name}.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n{body}\n", encoding="utf-8")


def approve_pending(skills_dir, name):
    _check_name(name)
    src = Path(skills_dir) / "pending" / f"{name}.md"
    dst = Path(skills_dir) / f"{name}.md"
    if not src.is_file():
        raise SkillError("pending skill not found")
    if dst.exists():
        raise SkillError("a skill with this name already exists")
    src.rename(dst)


def reject_pending(skills_dir, name):
    _check_name(name)
    src = Path(skills_dir) / "pending" / f"{name}.md"
    if not src.is_file():
        raise SkillError("pending skill not found")
    src.unlink()
