from app.agents import run_agent_turn


async def run_pipeline_workflow(session_id: str, goal: str, skill_slug: str = "") -> list[dict]:
    """Executes a structured 3-stage multi-agent pipeline: Researcher -> Coder/YouTube -> Atlas Summary."""
    stages = [
        ("researcher", f"[Stage 1 — Research & Breakdown] Goal: {goal}"),
        ("coder", f"[Stage 2 — Implementation Plan] Goal: {goal}"),
        ("atlas", f"[Stage 3 — Final Action Checklist] Goal: {goal}"),
    ]
    all_outputs = []
    for agent_id, prompt in stages:
        reps = await run_agent_turn(session_id, agent_id, prompt, skill_slug)
        all_outputs.extend(reps)
    return all_outputs
