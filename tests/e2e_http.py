"""End-to-end test against the REAL app over HTTP (needs fastapi, uvicorn, pydantic installed):
    python -m unittest tests.e2e_http -v
Providers are faked, everything else (FastAPI routing, auth, SSE, SQLite, workflows) is real."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from starlette.requests import Request

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
try:
    import fastapi  # noqa: F401
    import uvicorn
except ImportError:
    uvicorn = None


@unittest.skipIf(uvicorn is None, "fastapi/uvicorn not installed")
class RealServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.update(AUTH_MODE="required", SECRET_KEY="k" * 24, ADMIN_PASSWORD="password123",
                          DATA_DIR=tempfile.mkdtemp(), SKILLS_DIR=str(Path(__file__).resolve().parent.parent / "skills"))
        from app import main
        cls.main = main
        cls.replies = []
        main.router._post = lambda url, h, p: (200, {"choices": [{"message": {"content": cls.replies.pop(0) if cls.replies else "OK"}}]}, None)

        def stream(url, h, p):
            yield 200, None
            for t in ("Hel", "lo", "!"):
                yield "data: " + json.dumps({"choices": [{"delta": {"content": t}}]})
            yield "data: [DONE]"
        main.router._open_stream = stream
        cls.server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=0, log_level="error"))
        threading.Thread(target=cls.server.run, daemon=True).start()
        for _ in range(100):
            if cls.server.started:
                break
            time.sleep(0.1)
        cls.base = f"http://127.0.0.1:{cls.server.servers[0].sockets[0].getsockname()[1]}"
        cls.token = cls.call("POST", "/api/login", {"username": "admin", "password": "password123"}, token=False)[1]["token"]

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True

    @classmethod
    def call(cls, method, path, body=None, token=True):
        req = urllib.request.Request(cls.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", "Bearer " + cls.token)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if r.headers.get_content_type() == "application/json" else raw.decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def sse(self, path, body=None, method="POST"):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None)
        req.add_header("Content-Type", "application/json")
        req.add_header("Authorization", "Bearer " + self.token)
        with urllib.request.urlopen(req, timeout=20) as r:
            self.assertEqual(r.headers.get_content_type(), "text/event-stream")
            return [json.loads(line[5:]) for line in r.read().decode().splitlines() if line.startswith("data:")]

    def test_public_and_auth(self):
        self.assertEqual(self.call("GET", "/health", token=False)[1], {"ok": True})
        self.assertIn("R-Bot Ultra", self.call("GET", "/", token=False)[1])
        self.assertEqual(self.call("GET", "/api/providers", token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/login", {"username": "admin", "password": "wrong"}, token=False)[0], 401)
        self.assertEqual(self.call("POST", "/api/login", {"username": "admin"}, token=False)[0], 422)

    def test_chat_with_tool_and_validation(self):
        self.replies[:] = ['{"tool":"calculator","args":{"expression":"6*7"}}', "It is 42."]
        code, out = self.call("POST", "/api/chat", {"message": "6*7?"})
        self.assertEqual((code, out["reply"], out["steps"]), (200, "It is 42.", 1))
        code, msgs = self.call("GET", f"/api/conversations/{out['conversation_id']}/messages")
        self.assertEqual([m["kind"] for m in msgs], ["message", "tool_call", "tool_result", "message"])
        self.assertEqual(self.call("POST", "/api/chat", {"message": "   "})[0], 400)
        self.assertEqual(self.call("POST", "/api/chat", {"message": "x", "conversation_id": 9999})[0], 404)
        self.assertEqual(self.call("POST", "/api/chat", {})[0], 422)

    def test_streaming_and_resume(self):
        evs = self.sse("/api/chat/stream", {"message": "stream please", "use_tools": False})
        self.assertEqual("".join(e.get("delta", "") for e in evs), "Hello!")
        self.assertTrue(evs[-1]["done"] and evs[-1]["conversation_id"])
        again = self.sse(f"/api/jobs/{evs[0]['job']}/stream?start=2", method="GET")
        self.assertEqual(len(again), len(evs) - 2)

    def test_workflow_crud_and_run(self):
        g = {"nodes": [{"id": "s", "type": "start"},
                       {"id": "t", "type": "template", "data": {"template": "echo {{s}}"}},
                       {"id": "e", "type": "end", "data": {"template": "{{t}}!"}}],
             "edges": [{"source": "s", "target": "t"}, {"source": "t", "target": "e"}]}
        code, out = self.call("POST", "/api/workflows", {"name": "w", "graph": g})
        self.assertEqual(code, 200)
        wid = out["id"]
        self.assertEqual(self.call("POST", f"/api/workflows/{wid}/run", {"input": "yo"})[1]["result"], "echo yo!")
        self.assertEqual(self.call("PUT", f"/api/workflows/{wid}", {"name": "w2", "graph": g})[0], 200)
        self.assertEqual(self.call("POST", "/api/workflows", {"name": "bad", "graph": {"nodes": []}})[0], 400)
        self.assertEqual(self.call("GET", "/api/workflows/99999")[0], 404)
        self.call("DELETE", f"/api/workflows/{wid}")

    def test_schedules_skills_workspace_memory_export(self):
        sid = self.call("POST", "/api/schedules", {"prompt": "daily", "every_minutes": 60})[1]["id"]
        self.assertEqual(self.call("POST", "/api/schedules", {"prompt": "x", "every_minutes": 1})[0], 422)
        self.assertTrue(any(s["id"] == sid for s in self.call("GET", "/api/schedules")[1]))
        self.call("DELETE", f"/api/schedules/{sid}")
        self.assertIn("web-research", [s["name"] for s in self.call("GET", "/api/skills")[1]["active"]])
        self.main.ws.write("a/b.txt", "hello")
        self.assertEqual(self.call("GET", "/api/workspace/file?path=a/b.txt")[1]["content"], "hello")
        self.assertEqual(self.call("GET", "/api/workspace/file?path=../../etc/passwd")[0], 400)
        self.assertEqual(self.call("GET", "/api/models")[0], 200)
        self.assertIn("conversations", self.call("GET", "/api/export")[1])
        self.assertTrue(self.call("GET", "/api/audit")[1])
        self.assertTrue(any(t["name"] == "calculator" for t in self.call("GET", "/api/tools")[1]))

    def test_provider_check_endpoint(self):
        code, out = self.call("POST", "/api/providers/check")
        self.assertEqual(code, 200)
        self.assertTrue(all("provider" in x and "ok" in x for x in out))
        self.assertEqual(self.call("POST", "/api/providers/check", token=False)[0], 401)

    def test_bots_group_and_pages(self):
        self.assertEqual(self.call("POST", "/api/group", {"message": "hi"})[0], 400)  # needs 2 bots
        for n in ("Atlas", "Pixel"):
            self.assertEqual(self.call("POST", "/api/bots", {"name": n, "role": "helper"})[0], 200)
        code, out = self.call("POST", "/api/group", {"message": "hello team"})
        self.assertEqual(code, 200)
        self.assertEqual([r["bot"] for r in out["replies"]], ["Atlas", "Pixel"])
        code, bots = self.call("GET", "/api/bots")
        code, out = self.call("POST", "/api/chat", {"message": "hi atlas", "bot_id": bots[0]["id"]})
        convs = self.call("GET", "/api/conversations")[1]
        self.assertEqual([c["bot_id"] for c in convs if c["id"] == out["conversation_id"]], [bots[0]["id"]])
        self.assertEqual(self.call("GET", "/api/pages/999")[0], 404)
        self.assertEqual(self.call("GET", "/api/pages", token=False)[0], 401)

    def test_status_endpoint(self):
        code, out = self.call("GET", "/api/status")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(out["uptime_seconds"], 0)
        self.assertIn("conversations", out["counts"])
        self.assertIn("telegram", out["channels"])  # booleans only, never a token
        self.assertEqual(self.call("GET", "/api/status", token=False)[0], 401)

    def test_local_mode_without_password(self):
        old_mode = self.main.settings.auth_mode
        try:
            self.main.settings.auth_mode = "local"
            self.assertEqual(self.call("GET", "/api/config", token=False)[1]["auth_mode"], "local")
            self.assertEqual(self.call("GET", "/api/providers", token=False)[0], 200)
            self.assertEqual(self.call("GET", "/api/status", token=False)[0], 200)
            self.assertEqual(self.call("POST", "/api/login", {"username": "x", "password": "x"}, token=False)[0], 404)
            remote_scope = {
                "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                "method": "GET", "scheme": "http", "path": "/api/providers",
                "raw_path": b"/api/providers", "query_string": b"",
                "headers": [(b"host", b"192.168.1.10:8000")],
                "client": ("192.168.1.20", 12345), "server": ("192.168.1.10", 8000),
            }
            with self.assertRaises(self.main.HTTPException) as err:
                self.main.require_auth(Request(remote_scope))
            self.assertEqual(err.exception.status_code, 403)
        finally:
            self.main.settings.auth_mode = old_mode

    def test_storage_file_api(self):
        code, out = self.call("PUT", "/api/storage/file", {"path": "notes/test.txt", "content": "R-Bot Ultra"})
        self.assertEqual(code, 200)
        self.assertEqual(self.call("GET", "/api/storage/file?path=notes/test.txt")[1]["content"], "R-Bot Ultra")
        self.assertEqual(self.call("GET", "/api/storage?path=notes")[1]["items"][0]["name"], "test.txt")
        self.assertEqual(self.call("GET", "/api/storage/file?path=../../outside.txt")[0], 400)
        code, out = self.call("POST", "/api/storage/compress", {"path": "notes/test.txt", "algorithm": "gzip"})
        self.assertEqual(code, 200)
        self.assertTrue(out["path"].endswith(".gz"))
        self.assertEqual(self.call("DELETE", "/api/storage/file?path=notes/test.txt")[0], 200)

    def test_approval_endpoints_exist(self):
        self.assertEqual(self.call("GET", "/api/approvals")[1], [])
        self.assertEqual(self.call("POST", "/api/approvals/999/approve", {})[0], 404)
        self.assertEqual(self.call("POST", "/api/approvals/999/deny")[0], 404)


if __name__ == "__main__":
    unittest.main()
