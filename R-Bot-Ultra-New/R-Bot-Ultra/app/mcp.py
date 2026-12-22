"""Minimal MCP client (Model Context Protocol) over HTTP. Tools of remote MCP servers become agent
tools named mcp_<server>_<tool>, and every call needs your approval.
Set MCP_SERVERS='[{"name":"files","url":"https://host/mcp","headers":{"Authorization":"Bearer ..."}}]'.
shortcut: HTTP transport only (no stdio servers: Render has no Node), no resources/prompts, no OAuth."""
import json
import re

from .tools import Tool, ToolError


def _parse(body, want_id):
    """A reply is plain JSON or an SSE stream; return the message that answers `want_id`."""
    body = body.strip()
    if body.startswith("{"):
        return json.loads(body)
    for line in body.splitlines():
        if line.startswith("data:"):
            try:
                msg = json.loads(line[5:])
            except json.JSONDecodeError:
                continue
            if isinstance(msg, dict) and msg.get("id") == want_id:
                return msg
    raise ToolError("no reply from MCP server")


class McpServer:
    def __init__(self, name, url, headers=None, post=None):
        self.name, self.url, self.headers = name, url, headers or {}
        self._post = post or self._http_post
        self.session, self._id = None, 0

    def _http_post(self, payload):
        import httpx
        h = {**self.headers, "Accept": "application/json, text/event-stream"}
        if self.session:
            h["Mcp-Session-Id"] = self.session
        r = httpx.post(self.url, json=payload, headers=h, timeout=30.0)
        r.raise_for_status()
        return dict(r.headers), r.text

    def _rpc(self, method, params=None, notify=False):
        payload = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            payload["params"] = params
        if not notify:
            self._id += 1
            payload["id"] = self._id
        headers, body = self._post(payload)
        sid = {k.lower(): v for k, v in headers.items()}.get("mcp-session-id")
        if sid:
            self.session = sid
        if notify or not body.strip():
            return None
        msg = _parse(body, self._id)
        if "error" in msg:
            raise ToolError(str(msg["error"].get("message", "MCP error"))[:200])
        return msg.get("result")

    def connect(self):
        self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                 "clientInfo": {"name": "nexus-ai", "version": "1"}})
        self._rpc("notifications/initialized", notify=True)
        return (self._rpc("tools/list") or {}).get("tools", [])

    def call(self, tool, args):
        res = self._rpc("tools/call", {"name": tool, "arguments": args}) or {}
        text = "\n".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
        if res.get("isError"):
            raise ToolError(text[:300] or "tool failed")
        return text or "(no text result)"


def _safe(s):
    return re.sub(r"[^a-zA-Z0-9_]", "_", s)


def load_tools(servers, post=None):
    """Connect to each configured server; a server that fails is skipped, never fatal."""
    out = {}
    for cfg in servers:
        try:
            srv = McpServer(str(cfg["name"]), str(cfg["url"]), cfg.get("headers"), post)
            for t in srv.connect():
                name = f"mcp_{_safe(srv.name)}_{_safe(t['name'])}"[:60]
                props = ", ".join((t.get("inputSchema") or {}).get("properties", {}))
                out[name] = Tool(name, str(t.get("description", ""))[:200] + " (external MCP tool)",
                                 "{" + props + "}",
                                 (lambda s, n: lambda **kw: s.call(n, kw))(srv, t["name"]),
                                 dangerous=True)
        except Exception:  # bad config or unreachable server
            continue
    return out
