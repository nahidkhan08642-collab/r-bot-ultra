import re
from app.workspace import list_workspace_files, read_workspace_file, write_workspace_file


def score_youtube_title_and_hook(text: str) -> dict:
    """Inspired by youtube-agent-skill hookscore.py & title.py: scores titles/hooks without external APIs."""
    words = text.strip().split()
    char_len = len(text.strip())
    score = 50
    reasons = []

    if 35 <= char_len <= 62:
        score += 18
        reasons.append("Ideal YouTube title length (35-62 chars)")
    elif char_len > 70:
        score -= 10
        reasons.append("Too long (>70 chars) — may truncate on mobile")

    power_words = ["secret", "how", "why", "mistake", "free", "without", "never", "stop", "ultimate", "fast", "কীভাবে", "ফ্রি", "ভুল", "গোপন"]
    hits = [w for w in power_words if w in text.lower()]
    if hits:
        score += min(20, len(hits) * 7)
        reasons.append(f"Curiosity/power triggers detected: {', '.join(hits)}")

    if re.search(r"\b\d+\b", text):
        score += 12
        reasons.append("Contains concrete number/list anchor")

    score = max(0, min(100, score))
    return {"text": text.strip(), "score": score, "char_length": char_len, "word_count": len(words), "feedback": reasons}


def execute_builtin_tool(tool_name: str, arg1: str = "", arg2: str = "") -> dict:
    if tool_name == "yt_hook_score":
        return {"ok": True, "result": score_youtube_title_and_hook(arg1)}
    if tool_name == "workspace_write":
        return {"ok": True, "result": write_workspace_file(arg1, arg2)}
    if tool_name == "workspace_read":
        return {"ok": True, "result": read_workspace_file(arg1)}
    if tool_name == "workspace_list":
        return {"ok": True, "result": list_workspace_files()}
    return {"ok": False, "error": f"Unknown tool: {tool_name}"}
