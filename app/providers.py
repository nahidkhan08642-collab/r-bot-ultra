"""Free LLM providers that expose an OpenAI-compatible /chat/completions API.

You supply free API keys through environment variables. Providers without a
key are skipped automatically. Default model IDs change over time: override
them with <NAME>_MODELS (comma separated), e.g. GROQ_MODELS=llama-3.3-70b-versatile
or discover current ones with the "refresh provider" button / API.
"""
import os
import re
import tomllib
from pathlib import Path
from dataclasses import dataclass, field


DATA = Path(__file__).resolve().parent / "data"


def canon(name):
    """Same model, different spelling per provider -> one key
    ('Meta-Llama-3_3-70B-Instruct' and 'llama-3.3-70b-versatile' both -> 'llama3370b')."""
    n = name.lower().split("/")[-1].replace(":free", "")
    n = re.sub(r"\b(meta|instruct|versatile|chat)\b", "", n)
    return re.sub(r"[^a-z0-9]", "", n)


@dataclass
class Provider:
    name: str
    base_url: str
    key_env: str = ""
    keyless: bool = False
    models: list = field(default_factory=list)
    priority: int = 100  # lower = tried first
    discovered: list = field(default_factory=list)  # every chat model the provider listed

    def all_models(self):
        return list(dict.fromkeys(self.active_models() + self.discovered))

    def api_key(self):
        return os.environ.get(self.key_env, "").strip() if self.key_env else ""

    def enabled(self):
        return self.keyless or bool(self.api_key())

    def active_models(self):
        env_name = re.sub(r"[^A-Z0-9]", "_", self.name.upper()) + "_MODELS"
        override = os.environ.get(env_name, "").strip()
        if override:
            return [m.strip() for m in override.split(",") if m.strip()]
        return list(self.models)


def _builtin():
    """Provider list = freellmpool's catalog (MIT, app/data/providers.toml) + a few of our own.
    shortcut: only OpenAI-compatible providers are loaded; Cloudflare needs an account id, add via CUSTOM_PROVIDERS."""
    with open(DATA / "providers.toml", "rb") as f:
        entries = tomllib.load(f)["provider"]
    items = []
    for i, e in enumerate(entries):
        if e.get("adapter") != "openai":
            continue
        keyless = e.get("auth") == "none" or bool(e.get("key_optional"))
        models = [m["name"] for m in e.get("models", []) if m.get("enabled", True)]
        # Known-good free endpoints get tried first so zero-key installs work well.
        keyless_boost = {"pollinations": 20, "llm7": 25, "kilo": 30, "ovh": 35, "opencode": 40}
        priority = keyless_boost.get(e["id"], 80 + i) if keyless else 10 + i
        items.append(Provider(e["id"], e["base_url"].rstrip("/"), e.get("key_env", ""),
                              keyless=keyless, models=models, priority=priority))
    # Local Ollama: no API key and no cloud account. Only useful when this process
    # can reach the user's Ollama server; on cloud hosting 127.0.0.1 is the cloud container.
    local_ollama_url = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").strip().rstrip("/")
    local_ollama_models = [m.strip() for m in os.environ.get("OLLAMA_MODELS", "llama3.2:3b").split(",") if m.strip()]
    items += [
        Provider("ollama-local", local_ollama_url, keyless=True,
                 models=local_ollama_models, priority=1),
        Provider("gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
                 "GEMINI_API_KEY", models=["gemini-2.5-flash"], priority=5),
        Provider("github", "https://models.github.ai/inference", "GITHUB_MODELS_TOKEN",
                 models=["openai/gpt-4o-mini"], priority=60),
    ]
    return items


def load_providers(settings):
    items = _builtin()
    for c in settings.custom_providers:
        try:
            items.append(Provider(
                name=str(c["name"]).lower(),
                base_url=str(c["base_url"]).rstrip("/"),
                key_env=str(c.get("api_key_env", "")),
                keyless=bool(c.get("keyless", False)),
                models=[str(m) for m in c.get("models", [])],
                priority=int(c.get("priority", 90)),
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return {p.name: p for p in items}
