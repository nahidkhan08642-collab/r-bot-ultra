"""Multi-agent team, modelled on crewAI's sequential process: a planner splits the goal into
subtasks, specialist roles run one after another (each sees the earlier results because they
share one conversation), and a final pass combines everything.
shortcut: sequential only, no parallel or manager-delegation mode; add it if plans get long."""
import json

ROLES = {
    "researcher": "Find facts with web_search and fetch_url, and cite the URLs you used.",
    "coder": "Write complete, runnable code and say how to run it.",
    "analyst": "Reason step by step, use the calculator for numbers, and state assumptions.",
    "writer": "Write clear, well-structured text for the final reader.",
}
PLAN_PROMPT = (
    "Split the user's goal into 1 to {n} subtasks. Reply with ONLY a JSON list like "
    '[{{"role": "researcher", "task": "..."}}]. Allowed roles: {roles}. '
    "Use as few subtasks as the goal needs."
)


def parse_plan(text, goal, max_steps):
    decoder = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch != "[":
            continue
        try:
            obj, _ = decoder.raw_decode(text[i:])
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, list):
            continue
        steps = [{"role": s["role"], "task": str(s["task"])[:500]} for s in obj
                 if isinstance(s, dict) and s.get("role") in ROLES and s.get("task")]
        if steps:
            return steps[:max_steps]
    return [{"role": "writer", "task": goal}]  # planner gave no usable plan: do it in one step


class Orchestrator:
    def __init__(self, agent, router, max_steps=4):
        self.agent, self.router, self.max_steps = agent, router, max_steps

    def run(self, conv_id, goal, model="auto"):
        system = PLAN_PROMPT.format(n=self.max_steps, roles=", ".join(ROLES))
        plan_text = self.router.chat([{"role": "system", "content": system},
                                      {"role": "user", "content": goal}], model)["text"]
        plan = parse_plan(plan_text, goal, self.max_steps)
        steps = []
        for s in plan:
            prompt = f"(Role: {s['role']}. {ROLES[s['role']]})\nGoal: {goal}\nYour subtask: {s['task']}"
            out = self.agent.run(conv_id, prompt, model)
            if out.get("pending_question"):
                return {"reply": "", "plan": plan, "steps": steps, "pending_approval": None,
                        "pending_question": out["pending_question"]}
            if out["pending_approval"]:  # shortcut: after approval only this agent resumes, not the rest of the plan
                return {"reply": "", "plan": plan, "steps": steps,
                        "pending_approval": out["pending_approval"]}
            steps.append({**s, "reply": out["reply"]})
        final = self.agent.run(
            conv_id, "Combine the results above into one final answer to the original goal.",
            model, use_tools=False)
        return {"reply": final["reply"], "plan": plan, "steps": steps, "pending_approval": None,
                "provider": final["provider"], "model": final["model"]}
