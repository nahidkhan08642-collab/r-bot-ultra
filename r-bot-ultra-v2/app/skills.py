import os
from app.config import settings

def list_skills() -> list[dict]:
    skills_path = settings.skills_dir
    if not os.path.isdir(skills_path):
        return []
    result = []
    for fname in sorted(os.listdir(skills_path)):
        if fname.endswith(".md"):
            slug = fname[:-3]
            full_path = os.path.join(skills_path, fname)
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
            first_line = content.splitlines()[0].lstrip("# ").strip() if content else slug
            result.append({"slug": slug, "title": first_line, "content": content})
    return result

def get_skill_content(slug: str) -> str:
    if not slug:
        return ""
    safe_slug = os.path.basename(slug)
    path = os.path.join(settings.skills_dir, f"{safe_slug}.md")
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    return ""
