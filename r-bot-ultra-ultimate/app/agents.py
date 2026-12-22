import re
from app.db import get_messages, list_custom_bots, list_memories
from app.providers import generate_completion
from app.skills import get_skill_content

DEFAULT_AGENTS = {
    "atlas": {
        "id": "atlas",
        "name": "Atlas",
        "handle": "@atlas",
        "role": "Lead Orchestrator & Planner",
        "color": "#ef4444",
        "system_prompt": "You are Atlas, the primary AI orchestrator in R-Bot Ultra Ultimate. Break down goals, delegate cleanly, and answer in Bangla or English matching the user.",
    },
    "coder": {
        "id": "coder",
        "name": "Coder",
        "handle": "@coder",
        "role": "Software Architect & Debugger",
        "color": "#3b82f6",
        "system_prompt": "You are Coder in R-Bot Ultra Ultimate. Write clean, modular, bug-free code and provide concrete technical steps.",
    },
    "researcher": {
        "id": "researcher",
        "name": "Researcher",
        "handle": "@researcher",
        "role": "Analyst & Knowledge Synthesizer",
        "color": "#10b981",
        "system_prompt": "You are Researcher in R-Bot Ultra Ultimate. Analyze problems systematically with pros, cons, and structured takeaways.",
    },
    "writer": {
        "id": "writer",
        "name": "Writer",
        "handle": "@writer",
        "role": "Bangla & English Content Creator",
        "color": "#a855f7",
        "system_prompt": "You are Writer in R-Bot Ultra Ultimate. Write natural, engaging Bengali and English content, scripts, and emails.",
    },
    "youtube": {
        "id": "youtube",
        "name": "YouTube Studio",
        "handle": "@youtube",
        "role": "Viral Hooks, SEO, Scripts & Shorts",
        "color": "#f43f5e",
        "system_prompt": "You are YouTube Studio Agent in R-Bot Ultra Ultimate. Craft high-retention hooks, SEO titles, tags, chapters, and Shorts scripts.",
    },
    "jarvis": {
        "id": "jarvis",
        "name": "Jarvis HUD",
        "handle": "@jarvis",
        "role": "Voice & Telemetry Copilot",
        "color": "#06b6d4",
        "system_prompt": "You are Jarvis, a sharp voice-oriented assistant in R-Bot Ultra Ultimate. Keep responses crisp, direct, and easy to speak aloud.",
    },
}


def get_all_agents() -> dict[str, dict]:
    merged = dict(DEFAULT_AGENTS)
    for b in list_custom_bots():
        merged[b["id"]] = b
    return merged


def detect_mentioned_agents(text: str, channel: str) -> list[str]:
    all_agents = get_all_agents()
    if channel != "group":
        return [channel if channel in all_agents else "atlas"]
    found = []
    for key in all_agents:
        if re.search(rf"@{re.escape(key)}\b", text, flags=re.IGNORECASE):
            found.append(key)
    return found if found else ["atlas", "coder"]


async def run_agent_turn(session_id: str, channel: str, user_text: str, skill_slug: str = "") -> list[dict]:
    all_agents = get_all_agents()
    target_ids = detect_mentioned_agents(user_text, channel)
    memories = list_memories(limit=8)
    memory_block = "\n".join([f"- {m['note']}" for m in memories]) if memories else "No saved memory notes yet."
    skill_block = get_skill_content(skill_slug)
    history = get_messages(session_id, limit=10)

    responses = []
    prior_group_turn = []
    for agent_id in target_ids:
        agent = all_agents[agent_id]
        sys_msg = (
            f"{agent['system_prompt']}\n\n"
            f"### User Memory Notes:\n{memory_block}\n"
        )
        if skill_block:
            sys_msg += f"\n### Active Skill ({skill_slug}):\n{skill_block}\n"

        llm_messages = [{"role": "system", "content": sys_msg}]
        for h in history[-6:]:
            role = "user" if h["role"] == "user" else "assistant"
            llm_messages.append({"role": role, "content": f"[{h['sender']}]: {h['content']}"})
        llm_messages.append({"role": "user", "content": user_text})
        for prev in prior_group_turn:
            llm_messages.append({"role": "assistant", "content": f"[{prev['sender']}]: {prev['content']}"})

        reply_text, provider_used = await generate_completion(llm_messages, agent["name"], skill_slug)
        item = {
            "agent_id": agent_id,
            "sender": agent["name"],
            "content": reply_text,
            "provider": provider_used,
        }
        prior_group_turn.append(item)
        responses.append(item)
    return responses
