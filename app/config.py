"""Central settings, read from environment variables."""
import json
import os
import secrets
from pathlib import Path


def _env(name, default=""):
    return os.environ.get(name, default).strip()


class Settings:
    def __init__(self):
        base = Path(__file__).resolve().parent.parent
        self.data_dir = Path(_env("DATA_DIR", str(base / "data")))
        self.storage_dir = Path(_env("STORAGE_DIR", str(self.data_dir / "files")))
        self.skills_dir = Path(_env("SKILLS_DIR", str(base / "skills")))
        self.static_dir = Path(__file__).resolve().parent / "static"
        self.auth_mode = _env("AUTH_MODE", "local").lower()  # local = no-login, for localhost only; required = protected deployment
        self.secret_key = _env("SECRET_KEY") or secrets.token_urlsafe(32)
        self.admin_user = _env("ADMIN_USER", "admin")
        self.admin_password = _env("ADMIN_PASSWORD")
        self.token_ttl = int(_env("TOKEN_TTL_SECONDS", str(7 * 86400)))
        self.allow_code_exec = _env("ALLOW_CODE_EXEC", "0") == "1"
        self.allow_browser = _env("ALLOW_BROWSER", "0") == "1"
        self.condense_chars = int(_env("CONDENSE_CHARS", "12000"))
        self.condense_keep = int(_env("CONDENSE_KEEP", "8"))
        self.max_agent_steps = int(_env("MAX_AGENT_STEPS", "6"))
        self.llm_timeout = float(_env("LLM_TIMEOUT_SECONDS", "60"))
        self.hf_token = _env("HF_TOKEN")
        self.telegram_token = _env("TELEGRAM_BOT_TOKEN")
        self.telegram_allowed = [i.strip() for i in _env("TELEGRAM_ALLOWED_IDS").split(",") if i.strip()]
        self.discord_token = _env("DISCORD_BOT_TOKEN")
        self.discord_allowed = [i.strip() for i in _env("DISCORD_ALLOWED_IDS").split(",") if i.strip()]
        self.cors_origins = [o.strip() for o in _env("CORS_ORIGINS").split(",") if o.strip()]
        self.custom_providers = self._json("CUSTOM_PROVIDERS")
        self.mcp_servers = self._json("MCP_SERVERS")
        self.fb_pages = self._json("FB_PAGES")  # [{"name","page_id","access_token"}]
        self.fb_graph_version = _env("FB_GRAPH_VERSION")  # empty = unversioned
        self.yt_api_key = _env("YT_API_KEY")
        self.yt_client_id = _env("YT_CLIENT_ID")
        self.yt_client_secret = _env("YT_CLIENT_SECRET")
        self.yt_refresh_token = _env("YT_REFRESH_TOKEN")

    @staticmethod
    def _json(name):
        try:
            val = json.loads(_env(name, "[]") or "[]")
        except json.JSONDecodeError:
            return []
        return val if isinstance(val, list) else []

    def problems(self):
        out = []
        if self.auth_mode not in ("local", "required"):
            out.append("AUTH_MODE must be 'local' or 'required'")
        if self.auth_mode == "required":
            if len(self.secret_key) < 16:
                out.append("SECRET_KEY must be set (at least 16 characters)")
            if len(self.admin_password) < 8:
                out.append("ADMIN_PASSWORD must be set (at least 8 characters)")
        return out
