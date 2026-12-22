"""R-Bot Ultra - FastAPI application."""
import json
import os
import time
import ipaddress
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import browser, catalog, discord_bot, mcp, telegram, workflow, workspace
from . import skills as skills_mod
from .storage import Storage, StorageError
from .agent import Agent
from .config import Settings
from .db import Database
from .jobs import Jobs
from .llm import LLMError, Router
from .orchestrator import Orchestrator
from .providers import load_providers
from .scheduler import Scheduler
from .security import RateLimiter, check_credentials, make_token, verify_token
from .tools import PAGE_CSP, ToolContext, ToolError, build_tools

settings = Settings()
_problems = settings.problems()
if _problems:
    raise RuntimeError("Configuration error: " + "; ".join(_problems))

db = Database(settings.data_dir / "nexus.db")
providers = load_providers(settings)
router = Router(providers, timeout=settings.llm_timeout)
tools = build_tools(ToolContext(db=db, settings=settings))
tools.update(mcp.load_tools(settings.mcp_servers))
ws = workspace.Workspace(settings.data_dir / "workspace")
storage = Storage(settings.storage_dir)
tools.update(workspace.build_tools(ws))
if settings.allow_browser:
    tools.update(browser.build_tools())
agent = Agent(db, router, settings, tools)
scheduler = Scheduler(db, agent)
scheduler.start()
orchestrator = Orchestrator(agent, router)
telegram.start(agent, db, settings)
discord_bot.start(agent, db, settings)
jobs = Jobs()
login_limiter = RateLimiter(limit=8, window=300)
# Discover what each enabled provider serves right now (Render's disk is wiped on every deploy)
catalog.start_sync(db, settings, providers, "providers")

app = FastAPI(title="R-Bot Ultra", docs_url=None, redoc_url=None, openapi_url=None)
if settings.cors_origins:
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                       allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=str(settings.static_dir)), name="static")


# --- auth ----------------------------------------------------------------
def require_auth(request: Request, authorization: str = Header(default="")):
    # Password-free mode is strictly loopback-only, even if the server was accidentally
    # bound to 0.0.0.0. This prevents other LAN clients from using the local instance.
    if settings.auth_mode == "local":
        try:
            peer = ipaddress.ip_address(request.client.host if request.client else "")
            host = (request.url.hostname or "").lower()
            host_is_loopback = host == "localhost"
            if not host_is_loopback:
                host_is_loopback = ipaddress.ip_address(host.strip("[]")).is_loopback
            if not peer.is_loopback or not host_is_loopback:
                raise ValueError("not loopback")
        except ValueError:
            raise HTTPException(status_code=403, detail="local mode only accepts localhost connections; use AUTH_MODE=required for network access")
        return "local"
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="login required")
    user = verify_token(settings.secret_key, authorization[7:].strip())
    if not user:
        raise HTTPException(status_code=401, detail="invalid or expired token")
    return user


class LoginBody(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    conversation_id: Optional[int] = None
    model: str = Field(default="auto", max_length=200)
    use_tools: bool = True
    bot_id: Optional[int] = None


class SyncBody(BaseModel):
    source: str = Field(pattern="^(huggingface|openrouter|providers)$")
    limit: int = Field(default=10000, ge=1, le=20000)
    task: str = Field(default="text-generation", max_length=60)


class WorkflowBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    graph: dict


class RunBody(BaseModel):
    input: str = Field(default="", max_length=8000)


class ScheduleBody(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    every_minutes: int = Field(default=60, ge=5, le=10080)


class ApprovalBody(BaseModel):
    model: str = "auto"


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def public_config():
    # Deliberately expose no secrets or provider credentials.
    return {"app_name": "R-Bot Ultra", "auth_mode": settings.auth_mode,
            "local_no_login": settings.auth_mode == "local"}


@app.get("/")
def index():
    return FileResponse(str(settings.static_dir / "index.html"))


@app.post("/api/login")
def login(body: LoginBody, request: Request):
    if settings.auth_mode == "local":
        raise HTTPException(status_code=404, detail="Login is disabled in local mode")
    ip = request.client.host if request.client else "unknown"
    # X-Forwarded-For is client-controlled, so the limit is global (single-admin app), not per IP
    if not login_limiter.allow("login"):
        raise HTTPException(status_code=429, detail="too many attempts, try later")
    if not check_credentials(settings, body.username, body.password):
        db.audit("login_failed", ip)
        raise HTTPException(status_code=401, detail="wrong username or password")
    db.audit("login_ok", ip)
    return {"token": make_token(settings.secret_key, body.username, settings.token_ttl)}


# --- providers & models ----------------------------------------------------
@app.get("/api/providers")
def list_providers(_: str = Depends(require_auth)):
    return [{"name": p.name, "enabled": p.enabled(), "keyless": p.keyless,
             "models": p.active_models(), "priority": p.priority}
            for p in sorted(providers.values(), key=lambda p: p.priority)]


@app.post("/api/providers/check")
def check_providers(_: str = Depends(require_auth)):
    return router.check()


@app.get("/api/models")
def list_models(q: str = "", task: str = "", status: str = "", provider: str = "",
                limit: int = 50, offset: int = 0, _: str = Depends(require_auth)):
    return {"stats": catalog.stats(db),
            "items": catalog.search(db, q, task, status, provider, limit, offset)}


@app.post("/api/models/sync")
def sync_models(body: SyncBody, _: str = Depends(require_auth)):
    started = catalog.start_sync(db, settings, providers, body.source, body.limit, body.task)
    if not started:
        raise HTTPException(status_code=409, detail="a sync is already running")
    return {"started": True}


@app.get("/api/models/sync/status")
def sync_status(_: str = Depends(require_auth)):
    return catalog.SYNC_STATE


# --- conversations & chat --------------------------------------------------
@app.get("/api/conversations")
def list_conversations(_: str = Depends(require_auth)):
    return db.query("SELECT id, title, created, bot_id FROM conversations ORDER BY id DESC LIMIT 100")


@app.get("/api/conversations/{conv_id}/messages")
def conversation_messages(conv_id: int, _: str = Depends(require_auth)):
    if not db.one("SELECT id FROM conversations WHERE id=?", (conv_id,)):
        raise HTTPException(status_code=404, detail="conversation not found")
    return db.messages(conv_id)


@app.delete("/api/conversations/{conv_id}")
def delete_conversation(conv_id: int, _: str = Depends(require_auth)):
    db.delete_conversation(conv_id)
    return {"ok": True}


def _open_conversation(body: ChatBody):
    text = body.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="message is empty")
    conv_id = body.conversation_id
    created = conv_id is None
    if created:
        conv_id = db.new_conversation(text.splitlines()[0], body.bot_id)
    elif not db.one("SELECT id FROM conversations WHERE id=?", (conv_id,)):
        raise HTTPException(status_code=404, detail="conversation not found")
    return conv_id, created, text


def _converse(body: ChatBody, run):
    conv_id, created, text = _open_conversation(body)
    try:
        result = run(conv_id, text)
    except LLMError as e:
        if created:
            db.delete_conversation(conv_id)
        raise HTTPException(status_code=502, detail=str(e))
    result["conversation_id"] = conv_id
    return result


def _sse(job_id, start=0):
    def gen():
        for i, ev in jobs.events(job_id, start):
            yield f"id: {i}\ndata: {json.dumps(ev)}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/chat/stream")
def chat_stream(body: ChatBody, _: str = Depends(require_auth)):
    conv_id, created, text = _open_conversation(body)

    def work(emit):
        try:
            out = agent.run(conv_id, text, body.model, body.use_tools, on_event=emit)
        except LLMError:
            if created:
                db.delete_conversation(conv_id)
            raise
        return {"conversation_id": conv_id, "pending_approval": out["pending_approval"],
                "pending_question": out.get("pending_question"),
                "provider": out["provider"], "model": out["model"]}
    return _sse(jobs.start(work))


@app.get("/api/jobs/{job_id}/stream")
def job_stream(job_id: str, start: int = 0, _: str = Depends(require_auth)):
    """Reconnect to a running or finished generation and continue from event number `start`."""
    return _sse(job_id, max(0, start))


@app.post("/api/chat")
def chat(body: ChatBody, _: str = Depends(require_auth)):
    return _converse(body, lambda c, t: agent.run(c, t, body.model, body.use_tools))


@app.post("/api/team")
def team(body: ChatBody, _: str = Depends(require_auth)):
    return _converse(body, lambda c, t: orchestrator.run(c, t, body.model))


STARTED = time.time()


def _mem_percent():
    """Memory use of this server (Linux /proc); None where unavailable."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as meminfo:
            info = {l.split(":")[0]: int(l.split()[1]) for l in meminfo if ":" in l}
        return round(100 * (1 - info["MemAvailable"] / info["MemTotal"]))
    except (OSError, KeyError, ValueError, IndexError):
        return None


@app.get("/api/status")
def status(_: str = Depends(require_auth)):
    """Server health for the dashboard: it shows the cloud server, not the user's phone or PC."""
    try:
        load = round(os.getloadavg()[0], 2)
    except (OSError, AttributeError):
        load = None
    count = lambda t: db.one(f"SELECT COUNT(*) AS n FROM {t}")["n"]  # noqa: E731 (fixed table names only)
    return {"uptime_seconds": int(time.time() - STARTED), "load": load, "cpus": os.cpu_count(),
            "memory_percent": _mem_percent(),
            "providers_enabled": sum(p.enabled() for p in router.providers.values()),
            "providers_total": len(router.providers),
            "counts": {t: count(t) for t in ("conversations", "bots", "pages", "schedules", "workflows", "memories")},
            # booleans only (never tokens): which channels have credentials configured
            "channels": {"telegram": bool(settings.telegram_token), "discord": bool(settings.discord_token),
                         "facebook": bool(settings.fb_pages), "youtube": bool(settings.yt_api_key),
                         "mcp": bool(settings.mcp_servers)}}


class BotBody(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    role: str = Field(min_length=1, max_length=1000)
    model: str = Field(default="auto", max_length=200)


@app.get("/api/bots")
def list_bots(_: str = Depends(require_auth)):
    return db.query("SELECT id, name, role, model FROM bots ORDER BY id")


@app.post("/api/bots")
def create_bot(body: BotBody, _: str = Depends(require_auth)):
    if db.one("SELECT COUNT(*) AS n FROM bots")["n"] >= 20:
        raise HTTPException(status_code=400, detail="at most 20 bots")
    bid = db.execute("INSERT INTO bots(name, role, model, created) VALUES(?,?,?,?)",
                     (body.name.strip(), body.role.strip(), body.model, time.time()))
    return {"id": bid}


@app.delete("/api/bots/{bot_id}")
def delete_bot(bot_id: int, _: str = Depends(require_auth)):
    db.execute("UPDATE conversations SET bot_id=NULL WHERE bot_id=?", (bot_id,))
    db.execute("DELETE FROM bots WHERE id=?", (bot_id,))
    return {"ok": True}


@app.post("/api/group")
def group_chat(body: ChatBody, _: str = Depends(require_auth)):
    """Every bot answers in turn in one shared conversation; each sees what the others said."""
    bots = db.query("SELECT id, name FROM bots ORDER BY id LIMIT 4")
    if len(bots) < 2:
        raise HTTPException(status_code=400, detail="create at least 2 bots first")

    def run(conv_id, text):
        replies = []
        for i, b in enumerate(bots):
            prompt = text if i == 0 else f"(Group chat) {b['name']}, it is your turn. Answer the user's last message."
            out = agent.run(conv_id, prompt, body.model, body.use_tools, bot_id=b["id"], group=True)
            if out.get("pending_question") or out["pending_approval"]:
                return {"reply": "", "replies": replies, **{k: out.get(k) for k in ("pending_question", "pending_approval")}}
            replies.append({"bot": b["name"], "reply": out["reply"]})
        return {"reply": "\n\n".join(r["reply"] for r in replies), "replies": replies, "pending_approval": None}
    return _converse(body, run)


@app.get("/api/pages")
def list_pages(_: str = Depends(require_auth)):
    return db.query("SELECT id, title, created FROM pages ORDER BY id DESC LIMIT 100")


@app.get("/api/pages/{page_id}")
def get_page(page_id: int, _: str = Depends(require_auth)):
    row = db.one("SELECT id, title, html FROM pages WHERE id=?", (page_id,))
    if not row:
        raise HTTPException(status_code=404, detail="page not found")
    return {"id": row["id"], "title": row["title"], "html": PAGE_CSP + row["html"]}


@app.delete("/api/pages/{page_id}")
def delete_page(page_id: int, _: str = Depends(require_auth)):
    db.execute("DELETE FROM pages WHERE id=?", (page_id,))
    return {"ok": True}


# --- approvals -------------------------------------------------------------
@app.get("/api/approvals")
def list_approvals(_: str = Depends(require_auth)):
    return db.query("SELECT id, conv_id, tool, args, status, created FROM approvals "
                    "WHERE status='pending' ORDER BY id DESC")


def _decide(approval_id, approve, model):
    try:
        return agent.execute_approval(approval_id, approve, model)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except LLMError as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.post("/api/approvals/{approval_id}/approve")
def approve(approval_id: int, body: ApprovalBody = ApprovalBody(), _: str = Depends(require_auth)):
    return _decide(approval_id, True, body.model)


@app.post("/api/approvals/{approval_id}/deny")
def deny(approval_id: int, body: ApprovalBody = ApprovalBody(), _: str = Depends(require_auth)):
    return _decide(approval_id, False, body.model)


# --- workspace files ---------------------------------------------------------
@app.get("/api/workspace")
def workspace_list(path: str = ".", _: str = Depends(require_auth)):
    try:
        return {"files": ws.list(path).splitlines()}
    except ToolError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/workspace/file")
def workspace_file(path: str, _: str = Depends(require_auth)):
    try:
        return {"path": path, "content": ws.read(path)}
    except ToolError as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- storage ------------------------------------------------------------------
class StorageWriteBody(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    content: str = Field(max_length=50_000_000)


class StorageCompressBody(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    algorithm: str = Field(default="gzip", pattern="^(gzip|snappy)$")


@app.get("/api/storage")
def storage_list(path: str = ".", _: str = Depends(require_auth)):
    try:
        return {"path": path, "items": storage.list(path)}
    except StorageError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/storage/file")
def storage_read(path: str, _: str = Depends(require_auth)):
    try:
        return {"path": path, "content": storage.read_text(path)}
    except StorageError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.put("/api/storage/file")
def storage_write(body: StorageWriteBody, _: str = Depends(require_auth)):
    try:
        return {"ok": True, "path": storage.write_text(body.path, body.content)}
    except StorageError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/storage/file")
def storage_delete(path: str, _: str = Depends(require_auth)):
    try:
        storage.delete(path)
        return {"ok": True}
    except StorageError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/storage/compress")
def storage_compress(body: StorageCompressBody, _: str = Depends(require_auth)):
    try:
        return {"ok": True, "path": storage.compress(body.path, body.algorithm)}
    except StorageError as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- workflows ---------------------------------------------------------------
@app.get("/api/tools")
def list_tools(_: str = Depends(require_auth)):
    return [{"name": t.name, "params": t.params, "dangerous": t.dangerous} for t in tools.values()]


def _wf(wid):
    row = db.one("SELECT id, name, graph FROM workflows WHERE id=?", (wid,))
    if not row:
        raise HTTPException(status_code=404, detail="workflow not found")
    row["graph"] = json.loads(row["graph"])
    return row


def _checked(body: WorkflowBody):
    try:
        return json.dumps(workflow.validate(body.graph))
    except workflow.WorkflowError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/workflows")
def list_workflows(_: str = Depends(require_auth)):
    return db.query("SELECT id, name FROM workflows ORDER BY id DESC")


@app.get("/api/workflows/{wid}")
def get_workflow(wid: int, _: str = Depends(require_auth)):
    return _wf(wid)


@app.post("/api/workflows")
def create_workflow(body: WorkflowBody, _: str = Depends(require_auth)):
    return {"id": db.execute("INSERT INTO workflows(name, graph, updated) VALUES(?,?,?)",
                             (body.name, _checked(body), time.time()))}


@app.put("/api/workflows/{wid}")
def update_workflow(wid: int, body: WorkflowBody, _: str = Depends(require_auth)):
    _wf(wid)
    db.execute("UPDATE workflows SET name=?, graph=?, updated=? WHERE id=?",
               (body.name, _checked(body), time.time(), wid))
    return {"ok": True}


@app.delete("/api/workflows/{wid}")
def delete_workflow(wid: int, _: str = Depends(require_auth)):
    db.execute("DELETE FROM workflows WHERE id=?", (wid,))
    return {"ok": True}


@app.post("/api/workflows/{wid}/run")
def run_workflow(wid: int, body: RunBody, _: str = Depends(require_auth)):
    try:
        out = workflow.run(_wf(wid)["graph"], body.input, router, tools)
    except workflow.WorkflowError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.audit("workflow_run", f"#{wid}")
    return out


# --- schedules -------------------------------------------------------------
@app.get("/api/schedules")
def list_schedules(_: str = Depends(require_auth)):
    return db.query("SELECT id, prompt, every_minutes, last_run FROM schedules ORDER BY id")


@app.post("/api/schedules")
def add_schedule(body: ScheduleBody, _: str = Depends(require_auth)):
    try:
        return {"id": scheduler.add(body.prompt.strip(), body.every_minutes)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/schedules/{schedule_id}")
def delete_schedule(schedule_id: int, _: str = Depends(require_auth)):
    db.execute("DELETE FROM schedules WHERE id=?", (schedule_id,))
    return {"ok": True}


# --- skills & memory -------------------------------------------------------
@app.get("/api/skills")
def get_skills(_: str = Depends(require_auth)):
    return {"active": skills_mod.list_skills(settings.skills_dir),
            "pending": skills_mod.list_pending(settings.skills_dir)}


@app.get("/api/skills/pending/{name}")
def get_pending_skill(name: str, _: str = Depends(require_auth)):
    try:
        return skills_mod.get_pending(settings.skills_dir, name)
    except skills_mod.SkillError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/skills/pending/{name}/approve")
def approve_skill(name: str, _: str = Depends(require_auth)):
    try:
        skills_mod.approve_pending(settings.skills_dir, name)
    except skills_mod.SkillError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.audit("skill_approved", name)
    return {"ok": True}


@app.post("/api/skills/pending/{name}/reject")
def reject_skill(name: str, _: str = Depends(require_auth)):
    try:
        skills_mod.reject_pending(settings.skills_dir, name)
    except skills_mod.SkillError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.audit("skill_rejected", name)
    return {"ok": True}


@app.get("/api/memory")
def list_memory(_: str = Depends(require_auth)):
    return db.query("SELECT id, key, text, created FROM memories ORDER BY id DESC LIMIT 200")


@app.delete("/api/memory/{memory_id}")
def delete_memory(memory_id: int, _: str = Depends(require_auth)):
    db.execute("DELETE FROM memories WHERE id=?", (memory_id,))
    return {"ok": True}


# --- backup ----------------------------------------------------------------
@app.get("/api/export")
def export_all(_: str = Depends(require_auth)):
    """Download everything that matters. Use this regularly on hosts with ephemeral disks."""
    return {
        "exported": time.time(),
        "conversations": db.query("SELECT * FROM conversations"),
        "messages": db.query("SELECT * FROM messages"),
        "memories": db.query("SELECT * FROM memories"),
        "skills": skills_mod.list_skills(settings.skills_dir),
    }


@app.get("/api/audit")
def audit_log(_: str = Depends(require_auth)):
    return db.query("SELECT ts, action, detail FROM audit ORDER BY id DESC LIMIT 200")
