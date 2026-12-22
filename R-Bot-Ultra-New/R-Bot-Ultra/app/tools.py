"""Agent tools. Every tool takes keyword arguments and returns a string.

Safety rules:
- fetch_url blocks non-public addresses (SSRF protection).
- python_exec is disabled unless ALLOW_CODE_EXEC=1, and every call needs admin approval.
- Tool output is untrusted data and is never treated as instructions (see agent.py).
"""
import ast
import html as htmllib
import ipaddress
import operator
import re
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Callable
from urllib.parse import parse_qs, urljoin, urlparse

from . import skills as skills_mod

UA = "Mozilla/5.0 (compatible; NexusAI/1.0)"
MAX_RESULT_CHARS = 8000


class ToolError(Exception):
    pass


@dataclass
class ToolContext:
    db: object
    settings: object


@dataclass
class Tool:
    name: str
    description: str
    params: str
    func: Callable
    dangerous: bool = False


# --- web ---------------------------------------------------------------
def check_public_url(url):
    # shortcut: DNS is resolved again by httpx (rebinding race), pin the resolved IP if this ever faces untrusted users
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ToolError("only http/https URLs are allowed")
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise ToolError("could not resolve host")
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ToolError("blocked: address is not public")


def _html_to_text(raw):
    raw = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", htmllib.unescape(raw)).strip()


def _fetch_url(url):
    import httpx
    max_bytes = 300_000
    current = url
    with httpx.Client(timeout=20.0, follow_redirects=False, headers={"User-Agent": UA}) as client:
        for _ in range(5):
            check_public_url(current)
            with client.stream("GET", current) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    current = urljoin(current, r.headers["location"])
                    continue
                if r.status_code >= 400:
                    raise ToolError(f"HTTP {r.status_code}")
                ctype = r.headers.get("content-type", "").lower()
                chunks, size = [], 0
                for chunk in r.iter_bytes():
                    chunks.append(chunk)
                    size += len(chunk)
                    if size >= max_bytes:
                        break
                text = b"".join(chunks)[:max_bytes].decode(r.encoding or "utf-8", errors="replace")
                if "html" in ctype or text.lstrip().lower().startswith(("<!doctype", "<html")):
                    text = _html_to_text(text)
                return text[:6000]
    raise ToolError("too many redirects")


def _web_search(query):
    import httpx
    if not query.strip():
        raise ToolError("empty query")
    r = httpx.post("https://html.duckduckgo.com/html/", data={"q": query},
                   headers={"User-Agent": UA}, timeout=20.0)
    if r.status_code != 200:
        raise ToolError(f"search engine returned HTTP {r.status_code}")
    page = r.text
    titles = []
    for m in re.finditer(r"(<a\s[^>]*result__a[^>]*>)(.*?)</a>", page, re.S):
        href = re.search(r'href="([^"]+)"', m.group(1))
        if not href:
            continue
        link = htmllib.unescape(href.group(1))
        uddg = parse_qs(urlparse(link).query).get("uddg")
        titles.append((_html_to_text(m.group(2)), uddg[0] if uddg else link))
    snippets = [_html_to_text(m.group(1)) for m in
                re.finditer(r"<a[^>]*result__snippet[^>]*>(.*?)</a>", page, re.S)]
    if not titles:
        return "No results (the search engine may have blocked this request)."
    lines = []
    for i, (title, link) in enumerate(titles[:6]):
        snippet = snippets[i] if i < len(snippets) else ""
        lines.append(f"{i + 1}. {title}\n   {link}\n   {snippet}")
    return "\n".join(lines)


# --- calculator --------------------------------------------------------
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod, ast.Pow: operator.pow}


def _calculator(expression):
    if len(expression) > 200:
        raise ToolError("expression too long")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) \
                and not isinstance(n.value, bool):
            return n.value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.UAdd, ast.USub)):
            v = ev(n.operand)
            return v if isinstance(n.op, ast.UAdd) else -v
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Pow) and (abs(b) > 100 or abs(a) > 1e6):
                raise ToolError("exponent too large")
            return _OPS[type(n.op)](a, b)
        raise ToolError("unsupported expression")

    try:
        tree = ast.parse(expression, mode="eval")
    except SyntaxError:
        raise ToolError("invalid expression")
    try:
        return str(ev(tree))
    except ZeroDivisionError:
        raise ToolError("division by zero")


# --- code execution (approval required) ----------------------------------
_WRAPPER = r'''
import resource, sys
resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
resource.setrlimit(resource.RLIMIT_AS, (536870912, 536870912))
resource.setrlimit(resource.RLIMIT_FSIZE, (5242880, 5242880))
resource.setrlimit(resource.RLIMIT_NPROC, (64, 64))
src = sys.stdin.read()
exec(compile(src, "<agent>", "exec"), {"__name__": "__main__"})
'''


def _python_exec(ctx, code):
    if not ctx.settings.allow_code_exec:
        raise ToolError("code execution is disabled (set ALLOW_CODE_EXEC=1 to enable)")
    if len(code) > 8000:
        raise ToolError("code too long")
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", _WRAPPER], input=code, cwd=tmp,
                env={"PATH": "/usr/bin:/bin"},  # no secrets are passed to the child
                capture_output=True, text=True, timeout=15, start_new_session=True)
        except subprocess.TimeoutExpired:
            raise ToolError("timed out after 15s")
    out = (proc.stdout or "")[:3000]
    err = (proc.stderr or "")[-1500:]
    return f"exit code {proc.returncode}\nstdout:\n{out}\nstderr:\n{err}"


# --- memory & skills -----------------------------------------------------
def _remember(ctx, key, text):
    key, text = str(key).strip()[:80], str(text).strip()[:1000]
    if not key or not text:
        raise ToolError("key and text are required")
    ctx.db.execute("INSERT INTO memories(key, text, created) VALUES(?,?,?)",
                   (key, text, time.time()))
    return "saved"


PAGE_CSP = ('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            'script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data:">')


def _make_page(ctx, title, html):
    title, html = str(title).strip()[:80], str(html)
    if not title or not html.strip():
        raise ToolError("title and html are required")
    if len(html) > 100_000:
        raise ToolError("page is too big (max 100 KB)")
    pid = ctx.db.execute("INSERT INTO pages(title, html, created) VALUES(?,?,?)", (title, html, time.time()))
    return f"page #{pid} saved; the user can open it in the Pages tab"


def _ask_user(*_a, **_k):
    raise ToolError("ask_user only works inside a chat")  # the agent loop handles it before this runs


def _recall(ctx, query=""):
    tokens = [t for t in re.split(r"\W+", str(query).lower()) if t]
    rows = ctx.db.query("SELECT id, key, text FROM memories ORDER BY id DESC LIMIT 500")
    if tokens:
        scored = []
        for r in rows:
            hay = (r["key"] + " " + r["text"]).lower()
            score = sum(1 for t in tokens if t in hay)
            if score:
                scored.append((score, r))
        scored.sort(key=lambda x: (-x[0], -x[1]["id"]))
        rows = [r for _, r in scored]
    rows = rows[:5]
    return "\n".join(f"- {r['key']}: {r['text']}" for r in rows) or "nothing found"


def _load_skill(ctx, name):
    try:
        return skills_mod.get_skill(ctx.settings.skills_dir, str(name))[:6000]
    except skills_mod.SkillError as e:
        raise ToolError(str(e))


def _propose_skill(ctx, name, description, body):
    try:
        skills_mod.write_pending(ctx.settings.skills_dir, str(name), str(description), str(body))
    except skills_mod.SkillError as e:
        raise ToolError(str(e))
    ctx.db.audit("skill_proposed", name)
    return "skill saved as PENDING; it becomes active only after the admin approves it"


# --- registry ------------------------------------------------------------
def build_tools(ctx):
    tools = [
        Tool("web_search", "Search the web (DuckDuckGo). Returns titles, links, snippets.",
             '{"query": str}', lambda query: _web_search(str(query))),
        Tool("fetch_url", "Download a public web page and return its text.",
             '{"url": str}', lambda url: _fetch_url(str(url))),
        Tool("calculator", "Evaluate an arithmetic expression exactly.",
             '{"expression": str}', lambda expression: _calculator(str(expression))),
        Tool("remember", "Save a durable note about the user or task.",
             '{"key": str, "text": str}', lambda key, text: _remember(ctx, key, text)),
        Tool("recall", "Search saved notes by keywords.",
             '{"query": str}', lambda query="": _recall(ctx, query)),
        Tool("load_skill", "Load the full instructions of a skill listed in the system prompt.",
             '{"name": str}', lambda name: _load_skill(ctx, name)),
        Tool("propose_skill", "Propose a new reusable skill. Needs admin approval before use.",
             '{"name": str, "description": str, "body": str}',
             lambda name, description, body: _propose_skill(ctx, name, description, body)),
        Tool("ask_user", "Stop and ask the user a question when you need a decision. options is optional.",
             '{"question": str, "options": [str]}', _ask_user),
        Tool("make_page", "Create a self-contained interactive HTML page (inline CSS/JS, no network) to explain or show something.",
             '{"title": str, "html": str}', lambda title, html: _make_page(ctx, title, html)),
    ]
    if ctx.settings.allow_code_exec:
        tools.append(Tool("python_exec", "Run Python 3 code in a restricted subprocess.",
                          '{"code": str}', lambda code: _python_exec(ctx, str(code)),
                          dangerous=True))
    from .social import social_tools
    tools += social_tools(ctx.settings)
    return {t.name: t for t in tools}


def tools_prompt(tools):
    lines = []
    for t in tools.values():
        flag = " [needs user approval]" if t.dangerous else ""
        lines.append(f"- {t.name} {t.params}: {t.description}{flag}")
    return "\n".join(lines)


def run_tool(tools, name, args):
    tool = tools.get(name)
    if tool is None:
        return f"Error: unknown tool '{name}'"
    if not isinstance(args, dict):
        return "Error: args must be a JSON object"
    try:
        result = tool.func(**args)
    except ToolError as e:
        return f"Error: {e}"
    except TypeError:
        return f"Error: bad arguments, expected {tool.params}"
    except Exception as e:  # network errors etc.
        return f"Error: {type(e).__name__}: {str(e)[:200]}"
    return str(result)[:MAX_RESULT_CHARS]
