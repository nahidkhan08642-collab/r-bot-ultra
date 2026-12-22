import json
import os
from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "R-Bot Ultra Ultimate"
    app_password: str = os.getenv("APP_PASSWORD", "admin1234")
    app_secret: str = os.getenv("APP_SECRET", "r-bot-ultra-ultimate-secret")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    db_path: str = os.getenv("DB_PATH", "rbot_ultimate.db")
    skills_dir: str = os.getenv("SKILLS_DIR", "skills")
    workspace_dir: str = os.getenv("WORKSPACE_DIR", "workspace")
    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    discord_bot_token: str = os.getenv("DISCORD_BOT_TOKEN", "")

    def get_custom_providers(self) -> list[dict]:
        raw = os.getenv("CUSTOM_PROVIDERS", "[]")
        try:
            data = json.loads(raw)
            return data if isinstance(data, list) else []
        except Exception:
            return []


settings = Settings()
