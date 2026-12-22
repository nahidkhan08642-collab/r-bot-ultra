import os
from app.config import settings


def list_skills() -> list[dict]:
    base = settings.skills_dir
    if not os.path.isdir(base):
        return []
    result = []
    for root, _, fnames in os.walk(base):
        rel_dir = os.path.relpath(root, base)
        category = "General" if rel_dir == "." else rel_dir.capitalize()
        for fname in sorted(fnames):
            if fname.endswith(".md"):
                slug = fname[:-3] if rel_dir == "." else f"{rel_dir}/{fname[:-3]}"
                full_path = os.path.join(root, fname)
                with open(full_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                first_line = content.splitlines()[0].lstrip("# ").strip() if content else slug
                result.append({
                    "slug": slug,
                    "title": f"[{category}] {first_line}",
                    "category": category,
                    "content": content,
                })
    return sorted(result, key=lambda x: (x["category"], x["title"]))


def get_skill_content(slug: str) -> str:
    if not slug:
        return ""
    norm = os.path.normpath(slug).lstrip("/\\")
    if norm.startswith(".."):
        return ""
    path = os.path.join(settings.skills_dir, f"{norm}.md")
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""
