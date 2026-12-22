"""Visual workflows (Dify-style graph, AutoGPT-style typed blocks). A graph is
{"nodes": [{"id","type","x","y","data":{...}}], "edges": [{"source","target","handle"}]}.
Node types: start, llm, map (runs a prompt for every line of a text: a loop), tool, template, if-else, end. Reference earlier outputs with {{node_id}}
({{start}} is the run input). if-else edges carry handle "true" or "false"; nodes only reachable
through the other branch are skipped. Tools that need approval are refused inside workflows.
Nodes with no dependency between them (same level of the graph) run in parallel threads.
shortcut: the only loop is the map node (max 20 items); no while-loops or cycles."""
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from .tools import run_tool

TYPES = ("start", "llm", "map", "tool", "template", "if-else", "end")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
VAR_RE = re.compile(r"\{\{\s*([A-Za-z0-9_-]+)\s*\}\}")
MAX_NODES, MAX_LLM, MAX_ITEMS, MAX_CALLS, WORKERS = 30, 10, 20, 40, 4


class WorkflowError(Exception):
    pass


def validate(graph):
    """Return the graph (nodes/edges only) or raise WorkflowError with a readable reason."""
    if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list):
        raise WorkflowError("graph must have a nodes list")
    nodes, edges = graph["nodes"], graph.get("edges") or []
    if not 1 <= len(nodes) <= MAX_NODES:
        raise WorkflowError(f"a workflow needs 1 to {MAX_NODES} nodes")
    ids = set()
    for n in nodes:
        if not isinstance(n, dict) or not ID_RE.match(str(n.get("id", ""))) or n["id"] in ids:
            raise WorkflowError("every node needs a unique id (letters, digits, - and _)")
        if n.get("type") not in TYPES:
            raise WorkflowError(f"unknown node type: {n.get('type')}")
        ids.add(n["id"])
    if sum(n["type"] == "start" for n in nodes) != 1:
        raise WorkflowError("exactly one start node is required")
    if not any(n["type"] == "end" for n in nodes):
        raise WorkflowError("at least one end node is required")
    if sum(n["type"] in ("llm", "map") for n in nodes) > MAX_LLM:
        raise WorkflowError(f"at most {MAX_LLM} llm nodes")
    for e in edges:
        if not isinstance(e, dict) or e.get("source") not in ids or e.get("target") not in ids:
            raise WorkflowError("an edge points to a node that does not exist")
    if sum(len(level) for level in _levels(nodes, edges)) != len(nodes):
        raise WorkflowError("the graph has a cycle")
    return {"nodes": nodes, "edges": edges}


def _levels(nodes, edges):
    """Group node ids into levels: everything in a level only depends on earlier levels."""
    indeg = {n["id"]: 0 for n in nodes}
    for e in edges:
        indeg[e["target"]] += 1
    level, out = [i for i, d in indeg.items() if d == 0], []
    while level:
        out.append(level)
        nxt = []
        for cur in level:
            for e in edges:
                if e["source"] == cur:
                    indeg[e["target"]] -= 1
                    if indeg[e["target"]] == 0:
                        nxt.append(e["target"])
        level = nxt
    return out


def _render(text, values):
    return VAR_RE.sub(lambda m: values.get(m.group(1), ""), str(text or ""))


def _condition(data, values):
    left, right = _render(data.get("left"), values), _render(data.get("right"), values)
    op = data.get("op", "contains")
    if op == "equals":
        return left.strip() == right.strip()
    if op == "not_empty":
        return bool(left.strip())
    return right.lower() in left.lower()


class _Budget:
    """Caps the number of model calls in one run (a map node can make many)."""
    def __init__(self):
        self.n, self.lock = 0, threading.Lock()

    def use(self):
        with self.lock:
            self.n += 1
            if self.n > MAX_CALLS:
                raise WorkflowError(f"more than {MAX_CALLS} model calls in one run")


def _ask(router, budget, prompt, system, model):
    budget.use()
    msgs = [{"role": "user", "content": prompt}]
    if system:
        msgs.insert(0, {"role": "system", "content": system})
    return router.chat(msgs, model or "auto")["text"]


def _execute(node, values, text, router, tools, budget):
    """Run one node. Returns (output, branch) where branch is "true"/"false" for if-else, else None."""
    data, kind = node.get("data") or {}, node["type"]
    if kind == "start":
        return text, None
    if kind in ("template", "end"):
        return _render(data.get("template", ""), values), None
    if kind == "llm":
        return _ask(router, budget, _render(data.get("prompt"), values),
                    _render(data.get("system"), values), data.get("model")), None
    if kind == "map":
        items = [i.strip() for i in _render(data.get("items"), values).splitlines() if i.strip()][:MAX_ITEMS]
        outs = [_ask(router, budget, _render(data.get("prompt"), {**values, "item": it}),
                     _render(data.get("system"), values), data.get("model")) for it in items]
        return "\n".join(outs), None
    if kind == "tool":
        tool = tools.get(data.get("tool", ""))
        if tool is None:
            raise WorkflowError(f"unknown tool: {data.get('tool')}")
        if tool.dangerous:
            raise WorkflowError(f"{tool.name} needs approval, so it cannot run inside a workflow")
        return run_tool(tools, tool.name, {k: _render(v, values) for k, v in (data.get("args") or {}).items()}), None
    branch = "true" if _condition(data, values) else "false"  # if-else
    return branch, branch


def run(graph, text, router, tools):
    """Execute a validated graph. Returns {"result", "outputs", "log"}; log has one entry per node."""
    graph = validate(graph)
    by_id = {n["id"]: n for n in graph["nodes"]}
    values, branch, log, budget = {}, {}, [], _Budget()
    for level in _levels(graph["nodes"], graph["edges"]):
        active = []
        for nid in level:
            incoming = [e for e in graph["edges"] if e["target"] == nid]
            if by_id[nid]["type"] == "start" or any(
                    e["source"] in values and (e["source"] not in branch or str(e.get("handle")) == branch[e["source"]])
                    for e in incoming):
                active.append(nid)
            else:
                log.append({"node": nid, "type": by_id[nid]["type"], "skipped": True})

        def job(nid):
            try:
                return _execute(by_id[nid], values, text, router, tools, budget)
            except Exception as e:
                return e
        if len(active) > 1:
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                results = list(pool.map(job, active))
        else:
            results = [job(nid) for nid in active]
        for nid, res in zip(active, results):
            if isinstance(res, Exception):
                log.append({"node": nid, "type": by_id[nid]["type"], "error": str(res)[:300]})
                return {"result": "", "outputs": values, "log": log, "error": f"{nid}: {str(res)[:300]}"}
            out, br = res
            values[nid] = out
            if br:
                branch[nid] = br
            log.append({"node": nid, "type": by_id[nid]["type"], "output": out[:2000]})
    ends = [e for e in log if e["type"] == "end" and "output" in e]
    return {"result": values.get(ends[-1]["node"], "") if ends else "", "outputs": values, "log": log}
