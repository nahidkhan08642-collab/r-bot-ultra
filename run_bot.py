import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

from app.config import Settings
from app.db import Database
from app.providers import load_providers
from app.llm import Router
from app.tools import ToolContext, build_tools
from app.workspace import Workspace
from app import workspace
from app.agent import Agent
from app import telegram

print("Starting R-Bot Ultra Telegram Intelligence Engine...")
settings = Settings()
db = Database(settings.data_dir / "nexus.db")
providers = load_providers(settings)
router = Router(providers, timeout=settings.llm_timeout)
tools = build_tools(ToolContext(db=db, settings=settings))
ws = Workspace(settings.data_dir / "workspace")
tools.update(workspace.build_tools(ws))
agent = Agent(db, router, settings, tools)

bot = telegram.start(agent, db, settings)
if bot:
    print("Telegram bot is running live with full AI Intelligence!")
else:
    print("Failed to start Telegram bot. Check token and allowed IDs.")

while True:
    time.sleep(3600)
