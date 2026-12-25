"""Core-logic tests using only the standard library:  python -m unittest discover -s tests -v

They cover everything except the FastAPI layer (app/main.py), which needs `pip install -r requirements.txt`.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import catalog, skills as skills_mod  # noqa: E402
from app.agent import Agent, parse_tool_call  # noqa: E402
from app.config import Settings  # noqa: E402
from app.db import Database  # noqa: E402
from app.llm import LLMError, Router  # noqa: E402
from app.providers import Provider  # noqa: E402
from app.security import RateLimiter, check_credentials, make_token, verify_token  # noqa: E402
from app.tools import ToolContext, ToolError, build_tools, check_public_url, run_tool  # noqa: E402,F401


def make_settings(**over):
    os.environ.setdefault("SECRET_KEY", "x" * 20)
    os.environ.setdefault("ADMIN_PASSWORD", "password123")
    # Security validation tests must not depend on the developer's shell env.
    os.environ["AUTH_MODE"] = "required"
    s = Settings()
    s.skills_dir = Path(tempfile.mkdtemp())
    for k, v in over.items():
        setattr(s, k, v)
    return s


class SecurityTests(unittest.TestCase):
    def test_token_roundtrip_and_tamper(self):
        t = make_token("secret-secret-secret", "admin", 60)
        self.assertEqual(verify_token("secret-secret-secret", t), "admin")
        self.assertIsNone(verify_token("other-secret-key-xx", t))
        self.assertIsNone(verify_token("secret-secret-secret", t[:-2] + "aa"))
        self.assertIsNone(verify_token("secret-secret-secret", "garbage"))

    def test_token_expiry(self):
        t = make_token("secret-secret-secret", "admin", -1)
        self.assertIsNone(verify_token("secret-secret-secret", t))

    def test_credentials(self):
        s = make_settings(admin_user="admin", admin_password="password123")
        self.assertTrue(check_credentials(s, "admin", "password123"))
        self.assertFalse(check_credentials(s, "admin", "nope"))
        self.assertFalse(check_credentials(s, "root", "password123"))

    def test_rate_limiter(self):
        rl = RateLimiter(limit=2, window=60)
        self.assertTrue(rl.allow("a"))
        self.assertTrue(rl.allow("a"))
        self.assertFalse(rl.allow("a"))
        self.assertTrue(rl.allow("b"))

    def test_settings_validation(self):
        s = make_settings(secret_key="short", admin_password="")
        self.assertEqual(len(s.problems()), 2)


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.settings = make_settings()
        self.tools = build_tools(ToolContext(self.db, self.settings))

    def test_calculator(self):
        self.assertEqual(run_tool(self.tools, "calculator", {"expression": "2+3*4"}), "14")
        self.assertTrue(run_tool(self.tools, "calculator", {"expression": "__import__('os')"})
                        .startswith("Error"))
        self.assertTrue(run_tool(self.tools, "calculator", {"expression": "9**9**9"})
                        .startswith("Error"))
        self.assertTrue(run_tool(self.tools, "calculator", {"expression": "1/0"}).startswith("Error"))

    def test_unknown_tool_and_bad_args(self):
        self.assertIn("unknown tool", run_tool(self.tools, "nope", {}))
        self.assertIn("bad arguments", run_tool(self.tools, "calculator", {"wrong": 1}))

    def test_ssrf_blocked(self):
        for url in ("http://127.0.0.1/", "http://localhost:8000/", "http://169.254.169.254/latest",
                    "http://10.0.0.5/", "file:///etc/passwd", "ftp://example.com/"):
            with self.assertRaises(ToolError, msg=url):
                check_public_url(url)

    def test_memory(self):
        self.assertEqual(run_tool(self.tools, "remember", {"key": "city", "text": "lives in Dhaka"}), "saved")
        run_tool(self.tools, "remember", {"key": "pet", "text": "has a cat"})
        self.assertIn("Dhaka", run_tool(self.tools, "recall", {"query": "city dhaka"}))
        self.assertEqual(run_tool(self.tools, "recall", {"query": "zzzz"}), "nothing found")

    def test_skill_proposal_flow(self):
        out = run_tool(self.tools, "propose_skill",
                       {"name": "my-skill", "description": "d", "body": "do things"})
        self.assertIn("PENDING", out)
        self.assertEqual([s["name"] for s in skills_mod.list_pending(self.settings.skills_dir)], ["my-skill"])
        self.assertEqual(skills_mod.list_skills(self.settings.skills_dir), [])
        skills_mod.approve_pending(self.settings.skills_dir, "my-skill")
        self.assertEqual(skills_mod.get_skill(self.settings.skills_dir, "my-skill"), "do things")

    def test_skill_name_traversal_rejected(self):
        self.assertTrue(run_tool(self.tools, "propose_skill",
                                 {"name": "../evil", "description": "d", "body": "b"}).startswith("Error"))
        self.assertTrue(run_tool(self.tools, "load_skill", {"name": "../../etc/passwd"}).startswith("Error"))

    def test_python_exec_hidden_by_default(self):
        self.assertNotIn("python_exec", self.tools)

    @unittest.skipUnless(sys.platform.startswith("linux"), "needs Linux resource limits")
    def test_python_exec_when_enabled(self):
        os.environ["SECRET_KEY"] = "x" * 20
        s = make_settings(allow_code_exec=True)
        tools = build_tools(ToolContext(self.db, s))
        self.assertTrue(tools["python_exec"].dangerous)
        out = run_tool(tools, "python_exec", {"code": "print(2+2)"})
        self.assertIn("exit code 0", out)
        self.assertIn("4", out)
        # secrets must not leak into the child process
        out = run_tool(tools, "python_exec", {"code": "import os; print(os.environ.get('SECRET_KEY'))"})
        self.assertIn("None", out)


class FakeRouter:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages, model="auto", **kw):
        self.calls.append(messages)
        return {"text": self.replies.pop(0), "provider": "fake", "model": "fake-1"}

    def chat_stream(self, messages, model="auto", **kw):
        text = self.chat(messages, model)["text"]
        yield {"delta": text[:3]}
        yield {"delta": text[3:]}
        yield {"done": True, "provider": "fake", "model": "fake-1"}


class ParseTests(unittest.TestCase):
    def test_variants(self):
        self.assertEqual(parse_tool_call('{"tool":"calculator","args":{"expression":"1+1"}}')["tool"], "calculator")
        fenced = 'Let me check.\n```json\n{"tool": "recall", "args": {"query": "x"}}\n```'
        self.assertEqual(parse_tool_call(fenced)["args"], {"query": "x"})
        self.assertIsNone(parse_tool_call("The answer is {not json} and 42."))
        self.assertIsNone(parse_tool_call('{"other": 1}'))


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.settings = make_settings()

    def agent(self, replies, settings=None):
        s = settings or self.settings
        tools = build_tools(ToolContext(self.db, s))
        return Agent(self.db, FakeRouter(replies), s, tools)

    def test_tool_loop(self):
        a = self.agent(['{"tool":"calculator","args":{"expression":"6*7"}}', "The answer is 42."])
        conv = self.db.new_conversation("t")
        out = a.run(conv, "what is 6*7?")
        self.assertEqual(out["reply"], "The answer is 42.")
        self.assertEqual(out["steps"], 1)
        kinds = [m["kind"] for m in self.db.messages(conv)]
        self.assertEqual(kinds, ["message", "tool_call", "tool_result", "message"])
        # the tool result is fed back to the model on the second call
        second_call = a.router.calls[1]
        self.assertTrue(any("[tool_result:calculator]" in m["content"] and "42" in m["content"]
                            for m in second_call))

    def test_plain_chat_without_tools(self):
        a = self.agent(['{"tool":"calculator","args":{"expression":"1+1"}}'])
        conv = self.db.new_conversation("t")
        out = a.run(conv, "hi", use_tools=False)
        self.assertEqual(out["steps"], 0)  # JSON is treated as plain text

    def test_llm_failure_leaves_no_dangling_user_message(self):
        class Failing:
            def chat(self, *a, **k):
                raise LLMError("all down")
        a = self.agent([])
        a.router = Failing()
        conv = self.db.new_conversation("t")
        with self.assertRaises(LLMError):
            a.run(conv, "hello")
        self.assertEqual(self.db.messages(conv), [])

    def test_step_limit(self):
        call = '{"tool":"calculator","args":{"expression":"1+1"}}'
        a = self.agent([call] * 10, make_settings(max_agent_steps=3))
        conv = self.db.new_conversation("t")
        out = a.run(conv, "loop")
        self.assertEqual(out["steps"], 3)
        self.assertIn("step limit", out["reply"])

    @unittest.skipUnless(sys.platform.startswith("linux"), "needs Linux resource limits")
    def test_dangerous_tool_requires_approval(self):
        s = make_settings(allow_code_exec=True)
        a = self.agent(['{"tool":"python_exec","args":{"code":"print(5*5)"}}', "It printed 25."], s)
        conv = self.db.new_conversation("t")
        out = a.run(conv, "run code")
        self.assertIsNotNone(out["pending_approval"])
        self.assertEqual(len(a.router.calls), 1)  # nothing ran, model not called again
        aid = out["pending_approval"]["id"]
        done = a.execute_approval(aid, True)
        self.assertEqual(done["reply"], "It printed 25.")
        result_msgs = [m for m in self.db.messages(conv) if m["kind"] == "tool_result"]
        self.assertIn("25", result_msgs[0]["content"])
        with self.assertRaises(ValueError):  # cannot be decided twice
            a.execute_approval(aid, True)

    def test_denied_approval_runs_nothing(self):
        s = make_settings(allow_code_exec=True)
        a = self.agent(['{"tool":"python_exec","args":{"code":"print(1)"}}', "Okay, I will not run it."], s)
        conv = self.db.new_conversation("t")
        out = a.run(conv, "run code")
        done = a.execute_approval(out["pending_approval"]["id"], False)
        result = [m for m in self.db.messages(conv) if m["kind"] == "tool_result"][0]["content"]
        self.assertIn("Denied", result)
        self.assertEqual(done["reply"], "Okay, I will not run it.")


class RouterTests(unittest.TestCase):
    def make_router(self, handler):
        providers = {
            "a": Provider("a", "http://a.test/v1", keyless=True, models=["a1", "a2"], priority=1),
            "b": Provider("b", "http://b.test/v1", keyless=True, models=["b1"], priority=2),
            "c": Provider("c", "http://c.test/v1", key_env="C_KEY_NOT_SET", models=["c1"], priority=3),
        }
        r = Router(providers)
        r._post = handler
        return r

    @staticmethod
    def ok(text):
        return 200, {"choices": [{"message": {"content": text}}]}, None

    def test_fallback_on_429_and_cooldown(self):
        seen = []

        def handler(url, headers, payload):
            seen.append((url, payload["model"]))
            if "a.test" in url:
                return 429, {"error": "rate limited"}, 30
            return self.ok("hello from b")

        r = self.make_router(handler)
        out = r.chat([{"role": "user", "content": "hi"}])
        self.assertEqual((out["provider"], out["model"]), ("b", "b1"))
        self.assertEqual([m for _, m in seen], ["a1", "a2", "b1"])
        seen.clear()
        r.chat([{"role": "user", "content": "again"}])
        self.assertEqual([m for _, m in seen], ["b1"])  # a1/a2 are cooling down

    def test_auth_error_disables_provider(self):
        calls = []

        def handler(url, headers, payload):
            calls.append(payload["model"])
            if "a.test" in url:
                return 401, {"error": "bad key"}, None
            return self.ok("ok")

        r = self.make_router(handler)
        r.chat([{"role": "user", "content": "x"}])
        self.assertEqual(calls, ["a1", "b1"])  # a2 skipped: whole provider cooled after 401

    def test_requested_model_first_and_disabled_provider_skipped(self):
        order = []

        def handler(url, headers, payload):
            order.append((url, payload["model"]))
            return self.ok("x")

        r = self.make_router(handler)
        r.chat([{"role": "user", "content": "x"}], model="b:custom-model")
        self.assertEqual(order[0][1], "custom-model")
        # provider "c" has no key, so it is never a candidate
        self.assertNotIn("c1", [model for _, model in r.candidates("auto")])

    def test_same_model_by_name_uses_every_provider(self):
        from app.providers import canon
        self.assertEqual(canon("Meta-Llama-3_3-70B-Instruct"), canon("llama-3.3-70b-versatile"))
        self.assertEqual(canon("meta-llama/llama-3.3-70b-instruct:free"), canon("llama-3.3-70b"))
        self.assertNotEqual(canon("llama-3.3-70b"), canon("llama-3.1-8b"))
        order = []

        def handler(url, headers, payload):
            order.append((url.split("/")[2], payload["model"]))
            return (429, "limit", 5) if "a.test" in url else self.ok("x")

        r = self.make_router(handler)
        r.providers["a"].discovered = ["Meta-Llama-3_3-70B-Instruct"]
        r.providers["b"].discovered = ["llama-3.3-70b-versatile"]
        out = r.chat([{"role": "user", "content": "x"}], model="llama-3.3-70b")
        self.assertEqual(order[:2], [("a.test", "Meta-Llama-3_3-70B-Instruct"),
                                     ("b.test", "llama-3.3-70b-versatile")])
        self.assertEqual(out["model"], "llama-3.3-70b-versatile")  # a hit its quota, b served it

    def test_hf_prefix_routes_to_huggingface_provider(self):
        seen = []

        def handler(url, headers, payload):
            seen.append((url.split("/")[2], payload["model"]))
            return self.ok("x")

        r = self.make_router(handler)
        r.providers["huggingface"] = Provider("huggingface", "http://hf.test/v1", keyless=True)
        r.chat([{"role": "user", "content": "x"}], model="hf:org/some-model")
        self.assertEqual(seen[0], ("hf.test", "org/some-model"))

    def test_check_reports_each_working_and_broken_provider(self):
        def handler(url, headers, payload):
            return (401, "bad key", None) if "a.test" in url else self.ok("OK")
        r = self.make_router(handler)
        res = {x["provider"]: x for x in r.check()}
        self.assertEqual(set(res), {"a", "b"})  # c has no key, so it is not checked
        self.assertTrue(res["b"]["ok"] and "ms" in res["b"])
        self.assertFalse(res["a"]["ok"])
        self.assertIn("401", res["a"]["error"])

    def test_all_fail(self):
        r = self.make_router(lambda *a: (500, "boom", None))
        with self.assertRaises(LLMError):
            r.chat([{"role": "user", "content": "x"}])

    def test_no_providers(self):
        r = Router({"c": Provider("c", "http://c.test", key_env="C_KEY_NOT_SET", models=["c1"])})
        with self.assertRaises(LLMError) as ctx:
            r.chat([{"role": "user", "content": "x"}])
        self.assertIn("API key", str(ctx.exception))


class CatalogTests(unittest.TestCase):
    def test_huggingface_pagination_and_limit(self):
        db = Database(":memory:")
        pages = {
            "page1": ([{"id": "org/m1", "downloads": 100, "likes": 5, "pipeline_tag": "text-generation",
                        "tags": ["license:apache-2.0", "bn", "en", "transformers"]},
                       {"id": "org/m2", "downloads": 50, "private": True}], "page2"),
            "page2": ([{"id": "org/m3", "downloads": 10, "tags": []},
                       {"id": "org/m4", "downloads": 5, "tags": []}], None),
        }

        def get(url, params, headers):
            return pages["page1" if url == catalog.HF_API else url]

        n = catalog.sync_huggingface(db, limit=3, get=get, sleep=lambda s: None)
        self.assertEqual(n, 3)  # org/m2 is private and skipped; limit=3 stops after m1, m3, m4
        rows = catalog.search(db, q="org/")
        self.assertEqual([r["model_id"] for r in rows], ["hf:org/m1", "hf:org/m3", "hf:org/m4"])
        first = rows[0]
        self.assertEqual(first["license"], "apache-2.0")
        self.assertEqual(first["status"], "catalog_only")
        self.assertIn("bn", first["meta"]["languages"])

    def test_runnable_status_is_not_downgraded(self):
        db = Database(":memory:")
        catalog.upsert_models(db, [{"model_id": "groq:x", "provider": "groq", "source": "groq",
                                    "status": "runnable"}])
        catalog.upsert_models(db, [{"model_id": "groq:x", "provider": "groq", "source": "groq",
                                    "status": "catalog_only"}])
        self.assertEqual(catalog.search(db)[0]["status"], "runnable")

    def test_openrouter_free_detection(self):
        db = Database(":memory:")
        data = {"data": [
            {"id": "vendor/free-model:free", "name": "Free", "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "vendor/paid", "name": "Paid", "pricing": {"prompt": "0.001", "completion": "0.002"}},
        ]}
        catalog.sync_openrouter(db, provider_enabled=True, get=lambda *a: (data, None))
        by_id = {r["model_id"]: r["status"] for r in catalog.search(db)}
        self.assertEqual(by_id["openrouter:vendor/free-model:free"], "runnable")
        self.assertEqual(by_id["openrouter:vendor/paid"], "catalog_only")
        stats = catalog.stats(db)
        self.assertEqual(stats["total"], 2)

    def test_refresh_provider_strips_models_prefix(self):
        db = Database(":memory:")
        p = Provider("gemini", "http://g.test/v1", keyless=True)
        catalog.refresh_provider(db, p, get=lambda *a: ({"data": [{"id": "models/gemini-x"}]}, None))
        self.assertEqual(catalog.search(db)[0]["model_id"], "gemini:gemini-x")


class DiscoveryTests(unittest.TestCase):
    def test_paid_models_not_runnable_and_non_chat_skipped(self):
        db = Database(":memory:")
        p = Provider("openrouter", "http://o.test/v1", keyless=True, models=["default-m"])
        data = {"data": [
            {"id": "a/free:free", "pricing": {"prompt": "0", "completion": "0"}},
            {"id": "a/paid", "pricing": {"prompt": "0.5", "completion": "1"}},
            {"id": "whisper-large"},
        ]}
        catalog.refresh_provider(db, p, get=lambda *a: (data, None))
        catalog.apply_discovered(db, {"openrouter": p})
        self.assertEqual(p.models, ["default-m", "a/free:free"])  # no paid, no whisper

    def test_apply_discovered_is_idempotent_and_capped(self):
        db = Database(":memory:")
        p = Provider("x", "http://x.test", keyless=True, models=["d"])
        catalog.upsert_models(db, [{"model_id": f"x:m{i}", "provider": "x", "source": "x",
                                    "status": "runnable"} for i in range(20)])
        catalog.apply_discovered(db, {"x": p}, per_provider=3)
        catalog.apply_discovered(db, {"x": p}, per_provider=3)
        self.assertEqual(len(p.models), 4)

    def test_keyless_providers_enabled_with_no_keys(self):
        from app.providers import load_providers
        names = {n for n, pr in load_providers(make_settings()).items() if pr.enabled()}
        self.assertTrue({"ovh", "pollinations"} <= names)


class TeamAndTelegramTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.settings = make_settings()

    def agent(self, replies):
        tools = build_tools(ToolContext(self.db, self.settings))
        return Agent(self.db, FakeRouter(replies), self.settings, tools)

    def test_parse_plan(self):
        from app.orchestrator import parse_plan
        good = 'Plan: [{"role":"researcher","task":"find x"},{"role":"hacker","task":"bad"},{"role":"writer","task":"write"}]'
        self.assertEqual([s["role"] for s in parse_plan(good, "g", 4)], ["researcher", "writer"])
        self.assertEqual(parse_plan("no json", "my goal", 4), [{"role": "writer", "task": "my goal"}])
        many = "[" + ",".join('{"role":"coder","task":"t"}' for _ in range(9)) + "]"
        self.assertEqual(len(parse_plan(many, "g", 3)), 3)

    def test_team_runs_steps_in_order_and_combines(self):
        from app.orchestrator import Orchestrator
        a = self.agent(["step-1 result", "step-2 result", "FINAL"])
        plan = FakeRouter(['[{"role":"researcher","task":"a"},{"role":"writer","task":"b"}]'])
        out = Orchestrator(a, plan).run(self.db.new_conversation("t"), "big goal")
        self.assertEqual(out["reply"], "FINAL")
        self.assertEqual([s["reply"] for s in out["steps"]], ["step-1 result", "step-2 result"])
        last_call = a.router.calls[-1]  # the final pass sees both earlier results
        text = " ".join(m["content"] for m in last_call)
        self.assertIn("step-1 result", text)
        self.assertIn("step-2 result", text)

    def test_telegram_only_allowed_chats(self):
        from app.telegram import TelegramBot
        bot = TelegramBot(self.agent(["hello back"]), self.db, "tok", ["42"])
        update = lambda cid, t: {"update_id": 1, "message": {"text": t, "chat": {"id": cid}}}
        self.assertIsNone(bot.handle_update(update(99, "hi")))  # stranger is ignored
        self.assertEqual(bot.handle_update(update(42, "hi")), ("42", "hello back"))
        self.assertEqual(len(self.db.query("SELECT id FROM conversations")), 1)
        bot.handle_update(update(42, "/new"))
        self.assertNotIn("42", bot.chats)


class McpTests(unittest.TestCase):
    @staticmethod
    def fake_server(sse=False):
        calls = []

        def post(payload):
            calls.append(payload["method"])
            m, i = payload["method"], payload.get("id")
            if m == "initialize":
                res = {"protocolVersion": "2025-03-26"}
            elif m == "tools/list":
                res = {"tools": [{"name": "add-numbers", "description": "adds",
                                  "inputSchema": {"properties": {"a": {}, "b": {}}}}]}
            elif m == "tools/call":
                a = payload["params"]["arguments"]
                res = {"content": [{"type": "text", "text": str(a["a"] + a["b"])}]}
            else:
                return {}, ""
            body = json.dumps({"jsonrpc": "2.0", "id": i, "result": res})
            return {"Mcp-Session-Id": "s1"}, (f"event: message\ndata: {body}\n\n" if sse else body)
        return post, calls

    def test_tools_load_and_run_json_and_sse(self):
        from app import mcp
        for sse in (False, True):
            post, calls = self.fake_server(sse)
            tools = mcp.load_tools([{"name": "calc srv", "url": "http://x"}], post=post)
            self.assertEqual(list(tools), ["mcp_calc_srv_add_numbers"])
            t = tools["mcp_calc_srv_add_numbers"]
            self.assertTrue(t.dangerous)  # external tools always need approval
            self.assertEqual(t.func(a=2, b=3), "5")
            self.assertEqual(calls[:3], ["initialize", "notifications/initialized", "tools/list"])

    def test_broken_server_is_skipped(self):
        from app import mcp

        def boom(payload):
            raise OSError("down")
        self.assertEqual(mcp.load_tools([{"name": "x", "url": "http://x"}, {"bad": 1}], post=boom), {})


class SchedulerTests(unittest.TestCase):
    def test_runs_when_due_and_survives_failure(self):
        from app.scheduler import Scheduler
        db = Database(":memory:")
        now = [1000.0]
        settings = make_settings()
        a = Agent(db, FakeRouter(["done once"]), settings, build_tools(ToolContext(db, settings)))
        sch = Scheduler(db, a, clock=lambda: now[0])
        sch.add("daily report", 5)
        self.assertEqual(sch.tick(), 0)  # not due yet
        now[0] += 301
        self.assertEqual(sch.tick(), 1)
        self.assertEqual(sch.tick(), 0)  # last_run was updated
        self.assertIn("done once", [m["content"] for m in db.messages(1)])
        now[0] += 301
        a.router = FakeRouter([])  # next run fails (no replies left): must not raise
        self.assertEqual(sch.tick(), 1)
        self.assertEqual(db.query("SELECT action FROM audit ORDER BY id DESC LIMIT 1")[0]["action"],
                         "schedule_failed")

    def test_minimum_interval_and_limit(self):
        from app.scheduler import Scheduler
        db = Database(":memory:")
        sch = Scheduler(db, None)
        sch.add("x", 1)
        self.assertEqual(db.one("SELECT every_minutes AS m FROM schedules")["m"], 5)
        for _ in range(19):
            sch.add("x", 5)
        with self.assertRaises(ValueError):
            sch.add("x", 5)


class BrowserTests(unittest.TestCase):
    def test_open_click_type_against_local_page(self):
        import http.server
        import threading
        try:
            from app.browser import Browser
            import playwright.sync_api  # noqa: F401
        except ImportError:
            self.skipTest("playwright not installed")
        pages = {
            "/": b"<title>Home</title><body>Hello world<a href='/next'>Go next</a>"
                 b"<input id=q><button onclick=\"document.title='typed:'+q.value\">Send</button></body>",
            "/next": b"<title>Next page</title><body>You arrived</body>",
        }

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = pages.get(self.path, b"nope")
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_port}/"
        b = Browser(allow_private=True)
        try:
            out = b.open(url)
        except Exception as e:  # no chromium in this environment
            self.skipTest(f"browser unavailable: {e}")
        self.assertIn("Hello world", out)
        self.assertIn("/next", out)
        self.assertIn("You arrived", b.click("Go next"))
        b.open(url)
        self.assertIn("typed:abc", b.type_text("#q", "abc") and b.click("Send"))
        srv.shutdown()

    def test_private_addresses_blocked_by_default(self):
        from app.browser import Browser
        with self.assertRaises(ToolError):
            Browser().open("http://127.0.0.1:9/")


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        from app.workspace import Workspace
        self.root = Path(tempfile.mkdtemp())
        self.ws = Workspace(self.root / "ws")

    def test_escape_attempts_rejected(self):
        (self.root / "secret.txt").write_text("top secret")
        (self.root / "ws" / "link").symlink_to(self.root / "secret.txt")
        for bad in ("../secret.txt", "/etc/passwd", "a/../../secret.txt", "link"):
            with self.assertRaises(ToolError, msg=bad):
                self.ws.read(bad)
        with self.assertRaises(ToolError):
            self.ws.write("../evil.txt", "x")
        self.assertFalse((self.root / "evil.txt").exists())

    def test_write_read_edit_list(self):
        self.ws.write("src/app.py", "print('a')\nprint('b')\n")
        self.assertEqual(self.ws.list("."), "src/")
        self.assertIn("print('b')", self.ws.read("src/app.py"))
        self.ws.edit("src/app.py", "print('b')", "print('c')")
        self.assertIn("print('c')", self.ws.read("src/app.py"))
        with self.assertRaises(ToolError):  # ambiguous or missing match changes nothing
            self.ws.edit("src/app.py", "print(", "x(")
        with self.assertRaises(ToolError):
            self.ws.edit("src/app.py", "nope", "x")
        with self.assertRaises(ToolError):
            self.ws.write("big.txt", "x" * 300_000)

    def test_write_tools_need_approval_read_tools_do_not(self):
        from app.workspace import build_tools as ws_tools
        t = ws_tools(self.ws)
        self.assertFalse(t["fs_read"].dangerous or t["fs_list"].dangerous)
        self.assertTrue(t["fs_write"].dangerous and t["fs_edit"].dangerous)
        self.assertTrue(run_tool(t, "fs_read", {"path": "../x"}).startswith("Error"))


class CodingAgentTests(unittest.TestCase):
    def test_file_write_waits_for_approval_then_creates_file(self):
        from app.workspace import Workspace, build_tools as ws_tools
        db, settings = Database(":memory:"), make_settings()
        ws = Workspace(Path(tempfile.mkdtemp()) / "w")
        tools = {**build_tools(ToolContext(db, settings)), **ws_tools(ws)}
        call = '{"tool":"fs_write","args":{"path":"hello.py","content":"print(1)"}}'
        a = Agent(db, FakeRouter([call, "Created hello.py"]), settings, tools)
        conv = db.new_conversation("t")
        out = a.run(conv, "make hello.py")
        self.assertIsNotNone(out["pending_approval"])
        self.assertEqual(ws.list("."), "(empty)")  # nothing written before approval
        done = a.execute_approval(out["pending_approval"]["id"], True)
        self.assertEqual(ws.read("hello.py"), "print(1)")
        self.assertEqual(done["reply"], "Created hello.py")


class StreamingTests(unittest.TestCase):
    def sse(self, *texts):
        return ["data: " + json.dumps({"choices": [{"delta": {"content": t}}]}) for t in texts] + ["data: [DONE]"]

    def make_router(self, opener):
        providers = {"a": Provider("a", "http://a.test/v1", keyless=True, models=["a1"], priority=1),
                     "b": Provider("b", "http://b.test/v1", keyless=True, models=["b1"], priority=2)}
        r = Router(providers)
        r._open_stream = lambda url, h, p: opener(url)
        return r

    def test_stream_deltas_and_fallback_before_first_token(self):
        def opener(url):
            if "a.test" in url:
                yield 429, 10
                yield "slow down"
            else:
                yield 200, None
                yield from self.sse("Hel", "lo", " world")
        r = self.make_router(opener)
        events = list(r.chat_stream([{"role": "user", "content": "x"}]))
        self.assertEqual("".join(e["delta"] for e in events if "delta" in e), "Hello world")
        self.assertEqual(events[-1], {"done": True, "provider": "b", "model": "b1"})

    def test_stream_breaking_midway_raises_not_switches(self):
        def opener(url):
            yield 200, None
            yield from self.sse("part")[:1]
            raise OSError("connection reset")
        r = self.make_router(opener)
        got = []
        with self.assertRaises(LLMError):
            for e in r.chat_stream([{"role": "user", "content": "x"}]):
                got.append(e)
        self.assertEqual(got, [{"delta": "part"}])

    def test_agent_streams_text_but_not_tool_json(self):
        db, settings = Database(":memory:"), make_settings()
        tools = build_tools(ToolContext(db, settings))
        a = Agent(db, FakeRouter(['{"tool":"calculator","args":{"expression":"2+2"}}', "The answer is 4."]),
                  settings, tools)
        events = []
        out = a.run(db.new_conversation("t"), "2+2?", on_event=events.append)
        text = "".join(e["delta"] for e in events if "delta" in e)
        self.assertEqual(text, "The answer is 4.")  # tool JSON never reached the user
        self.assertIn({"status": "tool: calculator"}, events)
        self.assertEqual(out["reply"], "The answer is 4.")

    def test_agent_streams_code_with_braces_completely(self):
        db, settings = Database(":memory:"), make_settings()
        a = Agent(db, FakeRouter(["Use `d = {1: 2}` here."]), settings, build_tools(ToolContext(db, settings)))
        events = []
        a.run(db.new_conversation("t"), "hi", on_event=events.append)
        self.assertEqual("".join(e["delta"] for e in events if "delta" in e), "Use `d = {1: 2}` here.")


class JobsAndBridgeTests(unittest.TestCase):
    def test_job_events_can_be_resumed(self):
        from app.jobs import Jobs
        jobs = Jobs()
        jid = jobs.start(lambda emit: (emit({"delta": "a"}), emit({"delta": "b"}), {"x": 1})[2])
        all_events = [ev for _, ev in jobs.events(jid)]
        self.assertEqual(all_events[0], {"job": jid})
        self.assertEqual([e["delta"] for e in all_events if "delta" in e], ["a", "b"])
        self.assertEqual(all_events[-1], {"done": True, "x": 1})
        resumed = list(jobs.events(jid, start=2))  # a reconnecting client that already saw events 0 and 1
        self.assertEqual([i for i, _ in resumed], [2, 3])
        self.assertEqual(list(jobs.events("unknown")), [])

    def test_job_error_is_reported(self):
        from app.jobs import Jobs
        jobs = Jobs()

        def boom(emit):
            raise ValueError("bad")
        evs = [ev for _, ev in jobs.events(jobs.start(boom))]
        self.assertEqual(evs[-1], {"error": "bad"})

    def test_bridge_allow_list_and_new(self):
        from app.bridge import Bridge
        db, settings = Database(":memory:"), make_settings()
        a = Agent(db, FakeRouter(["hi there"]), settings, build_tools(ToolContext(db, settings)))
        b = Bridge(a, db, [7], "discord")
        self.assertIsNone(b.reply(8, "hello"))  # not allowed
        self.assertEqual(b.reply(7, "hello"), "hi there")
        self.assertIn("New conversation", b.reply(7, "/new"))
        self.assertEqual(b.chats, {})


class WorkflowTests(unittest.TestCase):
    def graph(self):
        return {"nodes": [
            {"id": "start", "type": "start"},
            {"id": "calc", "type": "tool", "data": {"tool": "calculator", "args": {"expression": "{{start}}"}}},
            {"id": "big", "type": "if-else", "data": {"left": "{{calc}}", "op": "contains", "right": "4"}},
            {"id": "yes", "type": "llm", "data": {"prompt": "Explain {{calc}}"}},
            {"id": "no", "type": "template", "data": {"template": "small: {{calc}}"}},
            {"id": "end", "type": "end", "data": {"template": "FINAL {{yes}}{{no}}"}},
        ], "edges": [
            {"source": "start", "target": "calc"}, {"source": "calc", "target": "big"},
            {"source": "big", "target": "yes", "handle": "true"}, {"source": "big", "target": "no", "handle": "false"},
            {"source": "yes", "target": "end"}, {"source": "no", "target": "end"}]}

    def setUp(self):
        self.tools = build_tools(ToolContext(Database(":memory:"), make_settings()))

    def test_true_branch_runs_llm_and_skips_false_branch(self):
        from app import workflow
        router = FakeRouter(["it is four"])
        out = workflow.run(self.graph(), "2+2", router, self.tools)
        self.assertEqual(out["result"], "FINAL it is four")
        skipped = [e["node"] for e in out["log"] if e.get("skipped")]
        self.assertEqual(skipped, ["no"])
        self.assertEqual(router.calls[0][-1]["content"], "Explain 4")  # variables were substituted

    def test_false_branch(self):
        from app import workflow
        router = FakeRouter([])
        out = workflow.run(self.graph(), "1+1", router, self.tools)
        self.assertEqual(out["result"], "FINAL small: 2")
        self.assertEqual(router.calls, [])  # the llm node never ran

    def test_map_node_loops_over_lines(self):
        from app import workflow
        g = {"nodes": [{"id": "s", "type": "start"},
                       {"id": "m", "type": "map", "data": {"items": "{{s}}", "prompt": "Translate {{item}}"}},
                       {"id": "e", "type": "end", "data": {"template": "{{m}}"}}],
             "edges": [{"source": "s", "target": "m"}, {"source": "m", "target": "e"}]}
        router = FakeRouter(["uno", "dos", "tres"])
        out = workflow.run(g, "one\n\ntwo\nthree", router, self.tools)
        self.assertEqual(out["result"], "uno\ndos\ntres")
        self.assertEqual([c[-1]["content"] for c in router.calls], ["Translate one", "Translate two", "Translate three"])

    def test_call_budget_stops_runaway_maps(self):
        from app import workflow
        g = {"nodes": [{"id": "s", "type": "start"},
                       {"id": "a", "type": "map", "data": {"items": "{{s}}", "prompt": "x"}},
                       {"id": "b", "type": "map", "data": {"items": "{{s}}", "prompt": "x"}},
                       {"id": "c", "type": "map", "data": {"items": "{{s}}", "prompt": "x"}},
                       {"id": "e", "type": "end"}],
             "edges": [{"source": "s", "target": "a"}, {"source": "s", "target": "b"},
                       {"source": "s", "target": "c"}, {"source": "c", "target": "e"}]}

        class Echo:
            def chat(self, m, model="auto", **kw):
                return {"text": "ok"}
        out = workflow.run(g, "\n".join(str(i) for i in range(20)), Echo(), self.tools)
        self.assertIn("model calls", out["error"])  # 3 maps x 20 items = 60 > 40

    def test_independent_branches_run_in_parallel(self):
        import time as _t
        from app import workflow
        g = {"nodes": [{"id": "s", "type": "start"},
                       {"id": "a", "type": "llm", "data": {"prompt": "a"}},
                       {"id": "b", "type": "llm", "data": {"prompt": "b"}},
                       {"id": "c", "type": "llm", "data": {"prompt": "c"}},
                       {"id": "e", "type": "end", "data": {"template": "{{a}}{{b}}{{c}}"}}],
             "edges": [{"source": "s", "target": "a"}, {"source": "s", "target": "b"}, {"source": "s", "target": "c"},
                       {"source": "a", "target": "e"}, {"source": "b", "target": "e"}, {"source": "c", "target": "e"}]}

        class Slow:
            def chat(self, m, model="auto", **kw):
                _t.sleep(0.3)
                return {"text": m[-1]["content"].upper()}
        t0 = _t.time()
        out = workflow.run(g, "", Slow(), self.tools)
        self.assertEqual(out["result"], "ABC")  # results stay in graph order
        self.assertLess(_t.time() - t0, 0.8)  # three 0.3s calls would take 0.9s one after another

    def test_validation_errors(self):
        from app import workflow
        g = self.graph()
        g["edges"].append({"source": "end", "target": "calc"})
        with self.assertRaises(workflow.WorkflowError):  # cycle
            workflow.validate(g)
        for bad in ({"nodes": []}, {"nodes": [{"id": "a", "type": "start"}, {"id": "a", "type": "end"}]},
                    {"nodes": [{"id": "s", "type": "start"}, {"id": "e", "type": "bogus"}]},
                    {"nodes": [{"id": "s", "type": "start"}, {"id": "e", "type": "end"}],
                     "edges": [{"source": "s", "target": "missing"}]},
                    {"nodes": [{"id": "e", "type": "end"}]}):
            with self.assertRaises(workflow.WorkflowError):
                workflow.validate(bad)

    def test_dangerous_tool_and_errors_stop_the_run(self):
        from app import workflow
        s = make_settings(allow_code_exec=True)
        tools = build_tools(ToolContext(Database(":memory:"), s))
        g = {"nodes": [{"id": "s", "type": "start"},
                       {"id": "t", "type": "tool", "data": {"tool": "python_exec", "args": {"code": "print(1)"}}},
                       {"id": "e", "type": "end", "data": {"template": "{{t}}"}}],
             "edges": [{"source": "s", "target": "t"}, {"source": "t", "target": "e"}]}
        out = workflow.run(g, "", FakeRouter([]), tools)
        self.assertIn("needs approval", out["error"])
        self.assertEqual(out["result"], "")


class CondenserTests(unittest.TestCase):
    def test_old_messages_are_summarised_and_kept_part_starts_at_user_message(self):
        db = Database(":memory:")
        settings = make_settings(condense_chars=300, condense_keep=4)
        conv = db.new_conversation("long")
        for i in range(6):
            db.add_message(conv, "user", f"question {i} " + "x" * 60)
            db.add_message(conv, "assistant", f"answer {i} " + "y" * 60)
        router = FakeRouter(["SUMMARY: user asked six questions", "final answer"])
        a = Agent(db, router, settings, build_tools(ToolContext(db, settings)))
        out = a.run(conv, "one more question")
        self.assertEqual(out["reply"], "final answer")
        sent = router.calls[1]  # the real chat call, after the summary call
        text = " | ".join(m["content"] for m in sent)
        self.assertIn("SUMMARY: user asked six questions", text)
        self.assertNotIn("question 0", text)  # old turns are no longer in the prompt
        self.assertIn("one more question", text)
        self.assertEqual(sent[1]["role"], "user")  # kept part starts with a user turn
        self.assertEqual(len([m for m in db.messages(conv) if m["kind"] == "message"]), 14)  # nothing deleted

    def test_short_chats_and_summary_failure_are_left_alone(self):
        db = Database(":memory:")
        settings = make_settings(condense_chars=300, condense_keep=4)
        a = Agent(db, FakeRouter(["hi"]), settings, build_tools(ToolContext(db, settings)))
        a.run(db.new_conversation("short"), "hello")
        self.assertEqual([m["kind"] for m in db.messages(1)], ["message", "message"])

        conv = db.new_conversation("long2")
        for i in range(8):
            db.add_message(conv, "user", "u" * 100)
            db.add_message(conv, "assistant", "a" * 100)

        class Flaky:
            def __init__(self):
                self.n = 0

            def chat(self, messages, model="auto", **kw):
                self.n += 1
                if self.n == 1:
                    raise LLMError("summary failed")
                return {"text": "still answered", "provider": "f", "model": "f"}
        a.router = Flaky()
        self.assertEqual(a.run(conv, "next")["reply"], "still answered")


class DbTests(unittest.TestCase):
    def test_conversation_roundtrip_and_delete(self):
        db = Database(":memory:")
        c = db.new_conversation("hello")
        db.add_message(c, "user", "hi")
        db.add_message(c, "assistant", "yo")
        self.assertEqual([m["content"] for m in db.messages(c)], ["hi", "yo"])
        db.delete_conversation(c)
        self.assertEqual(db.messages(c), [])


class BotsAskPagesTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.settings = make_settings()
        self.tools = build_tools(ToolContext(self.db, self.settings))

    def agent(self, replies):
        self.router = FakeRouter(replies)
        return Agent(self.db, self.router, self.settings, self.tools)

    def test_bot_persona_is_in_the_prompt_and_stays_with_the_conversation(self):
        bid = self.db.execute("INSERT INTO bots(name, role, model, created) VALUES('Atlas','API expert','auto',0)")
        conv = self.db.new_conversation("x", bid)
        a = self.agent(["hi", "again"])
        a.run(conv, "hello")
        a.run(conv, "more")
        for call in self.router.calls:
            self.assertIn("Your name is Atlas", call[0]["content"])

    def test_group_mode_asks_for_name_prefix(self):
        bid = self.db.execute("INSERT INTO bots(name, role, model, created) VALUES('Pixel','designer','auto',0)")
        a = self.agent(["[Pixel] ok"])
        a.run(self.db.new_conversation("g"), "hi", bot_id=bid, group=True)
        self.assertIn("Start your reply with [Pixel]", self.router.calls[0][0]["content"])

    def test_ask_user_pauses_and_the_answer_continues(self):
        a = self.agent(['{"tool":"ask_user","args":{"question":"Which city?","options":["Tokyo","Berlin"]}}',
                        "Weather in Tokyo is fine."])
        conv = self.db.new_conversation("q")
        out = a.run(conv, "weather?")
        self.assertEqual(out["pending_question"], {"question": "Which city?", "options": ["Tokyo", "Berlin"]})
        self.assertEqual(self.db.messages(conv)[-1]["kind"], "question")
        out = a.run(conv, "Tokyo")
        self.assertEqual(out["reply"], "Weather in Tokyo is fine.")
        self.assertIn("Which city?", [m["content"] for m in self.router.calls[-1]])

    def test_make_page_saves_and_limits_size(self):
        self.assertIn("page #1", run_tool(self.tools, "make_page", {"title": "T", "html": "<p>hi</p>"}))
        self.assertEqual(self.db.one("SELECT title FROM pages")["title"], "T")
        self.assertIn("too big", run_tool(self.tools, "make_page", {"title": "T", "html": "x" * 200000}))


if __name__ == "__main__":
    unittest.main()
