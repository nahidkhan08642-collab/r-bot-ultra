import re
import time
import uuid
import psutil
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.agents import get_all_agents, run_agent_turn
from app.config import settings
from app.db import (
    add_memory,
    clear_messages,
    create_session,
    delete_memory,
    get_messages,
    init_db,
    list_memories,
    list_sessions,
    save_custom_bot,
    save_message,
)
from app.providers import test_all_providers
from app.security import check_rate_limit, create_session_token, require_auth, verify_password
from app.skills import list_skills

START_TIME = time.time()
app = FastAPI(title=settings.app_name)

@app.on_event("startup")
def on_startup() -> None:
    init_db()

app.mount("/static", StaticFiles(directory="app/static"), name="static")

class LoginRequest(BaseModel):
    password: str

class SessionCreateRequest(BaseModel):
    title: str
    channel: str = "group"

class ChatRequest(BaseModel):
    session_id: str = "default-crew"
    channel: str = "group"
    message: str
    skill: str = ""

class MemoryRequest(BaseModel):
    note: str
    tag: str = "general"

class BotCreateRequest(BaseModel):
    name: str
    role: str
    color: str = "#0ea5e9"
    system_prompt: str

@app.get("/")
def serve_home():
    return FileResponse("app/static/index.html")

@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name, "version": "2.0"}

@app.post("/api/login")
def login(payload: LoginRequest, request: Request, response: Response):
    client_ip = request.client.host if request.client else "unknown"
    check_rate_limit(client_ip)
    if not verify_password(payload.password):
        raise HTTPException(status_code=401, detail="ভুল পাসওয়ার্ড দেওয়া হয়েছে।")
    token = create_session_token()
    response.set_cookie("rbot_token", token, httponly=True, samesite="lax", max_age=86400 * 7)
    return {"token": token, "app": settings.app_name}

@app.get("/api/bootstrap", dependencies=[Depends(require_auth)])
def bootstrap():
    return {
        "app": settings.app_name,
        "agents": list(get_all_agents().values()),
        "sessions": list_sessions(),
        "skills": list_skills(),
        "memories": list_memories(),
    }

@app.post("/api/sessions", dependencies=[Depends(require_auth)])
def new_session(payload: SessionCreateRequest):
    sid = f"sess-{uuid.uuid4().hex[:8]}"
    return create_session(sid, payload.title.strip() or "New Session", payload.channel)

@app.post("/api/bots", dependencies=[Depends(require_auth)])
def create_bot(payload: BotCreateRequest):
    slug = re.sub(r"[^a-z0-9_]", "", payload.name.lower().replace(" ", "_")) or f"bot_{uuid.uuid4().hex[:4]}"
    return save_custom_bot(
        bot_id=slug,
        name=payload.name.strip(),
        handle=f"@{slug}",
        role=payload.role.strip(),
        color=payload.color,
        system_prompt=payload.system_prompt.strip(),
    )

@app.get("/api/messages/{session_id}", dependencies=[Depends(require_auth)])
def fetch_messages(session_id: str):
    return {"session_id": session_id, "messages": get_messages(session_id)}

@app.delete("/api/messages/{session_id}", dependencies=[Depends(require_auth)])
def reset_session(session_id: str):
    clear_messages(session_id)
    return {"ok": True}

@app.post("/api/chat", dependencies=[Depends(require_auth)])
async def chat(payload: ChatRequest):
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Empty message")
    user_saved = save_message(payload.session_id, payload.channel, "You", "user", text)
    agent_replies = await run_agent_turn(payload.session_id, payload.channel, text, payload.skill)
    saved_replies = []
    for rep in agent_replies:
        saved = save_message(payload.session_id, payload.channel, rep["sender"], "assistant", rep["content"], rep["provider"])
        saved_replies.append(saved)
    return {"user_message": user_saved, "replies": saved_replies}

@app.get("/api/system/status", dependencies=[Depends(require_auth)])
def system_status():
    mem = psutil.virtual_memory()
    uptime_sec = int(time.time() - START_TIME)
    hours, rem = divmod(uptime_sec, 3600)
    mins, secs = divmod(rem, 60)
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.05),
        "ram_percent": mem.percent,
        "ram_used_mb": round(mem.used / (1024 * 1024)),
        "ram_total_mb": round(mem.total / (1024 * 1024)),
        "uptime": f"{hours:02d}:{mins:02d}:{secs:02d}",
        "ollama_url": settings.ollama_base_url,
        "ollama_model": settings.ollama_model,
    }

@app.get("/api/providers/test", dependencies=[Depends(require_auth)])
async def providers_test():
    return {"providers": await test_all_providers()}

@app.post("/api/memories", dependencies=[Depends(require_auth)])
def create_memory(payload: MemoryRequest):
    if not payload.note.strip():
        raise HTTPException(status_code=400, detail="Memory note cannot be empty")
    return add_memory(payload.note.strip(), payload.tag)

@app.delete("/api/memories/{mem_id}", dependencies=[Depends(require_auth)])
def remove_memory(mem_id: int):
    delete_memory(mem_id)
    return {"ok": True}
