# R-Bot Ultra v2 — Zero-API-Key Multi-Agent AI Command Center

A complete, self-tested, responsive Desktop & Mobile AI Assistant combining:
1. **Atlas & Crew Multi-Agent Workspace** (`@atlas`, `@coder`, `@researcher`, `@writer`, `@jarvis`) with `@mention` routing and multi-session threads.
2. **Jarvis Holographic Voice HUD & Workflow Canvas** (live telemetry, voice input, visual workflow pipeline builder, and 15 Hermes-style modular skills).
3. **Zero-API-Key Architecture:** Works directly with local **Ollama** (`http://localhost:11434/v1`), custom OpenAI-compatible endpoints (`CUSTOM_PROVIDERS`), or built-in offline smart fallback without requiring paid API keys.

## Local Run (Desktop & Phone)
1. `pip install -r requirements.txt`
2. (Optional) `ollama run qwen3:8b`
3. `uvicorn app.main:app --host 0.0.0.0 --port 8000`
4. Open `http://localhost:8000` on PC or `http://<PC-LOCAL-IP>:8000` on your phone browser (default password: `admin1234`).
