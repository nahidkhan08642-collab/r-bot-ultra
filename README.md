# R-Bot Ultra

Private AI Assistant: a FastAPI server, multi-provider model router, model catalog, agent (tools + skills + memory), and mobile-friendly chat UI.

## Features
- **Multi-Provider Support:** Groq, Gemini, OpenRouter, Cerebras, Mistral, GitHub Models, Hugging Face, Pollinations + custom providers.
- **Smart LLM Router:** Automatic fallback on rate limits or failures with cooldown tracking.
- **Model Catalog:** Catalog from Hugging Face / OpenRouter (up to 10,000 models).
- **Autonomous Agent Loop:** Works with any chat model supporting JSON tool protocols.
- **Built-in Tools:** web_search, fetch_url (SSRF-protected), calculator, remember/recall, load_skill, propose_skill, python_exec.
- **File-based Skills & Memory:** Agent-proposed skills require your approval before activation.
- **Security:** Secure login, signed tokens, rate limiting.
- **Team Mode (Multi-Agent):** Planner delegates tasks (researcher, coder, analyst, writer) sequentially with shared context.
- **Voice Support:** Speech-to-text / text-to-speech built right into the browser UI.
- **Telegram & Discord Bots:** Restrict access to allowed user IDs with `/new` reset commands.
- **MCP Connectors:** Connect external MCP servers via HTTP.
- **Scheduler:** Run automated background tasks on a timer.
- **Workflow Builder:** Visual node-based workflow editor.

## Getting Started
1. Set environment variables (`SECRET_KEY`, `ADMIN_PASSWORD`, `GROQ_API_KEY`).
2. Run `python app.py` or deploy to Render (Docker).
