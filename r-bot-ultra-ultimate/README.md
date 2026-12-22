# R-Bot Ultra Ultimate — Zero-API-Key Multi-Agent AI Operating System

A unified, production-ready Personal & Creator AI Command Center combining:
1. **Octron / Atlas Multi-Agent Crew & `@mention` Group Chat:** `@atlas`, `@coder`, `@researcher`, `@writer`, `@jarvis`, `@youtube` (plus custom user-created agents).
2. **Jarvis Holographic Voice HUD & Visual Workflow Pipeline:** Live CPU/RAM/Uptime telemetry, Bengali/English Web Speech voice commands, and multi-step workflow execution.
3. **23 Modular Hermes & YouTube Creator Skills + Built-in Tools:** 16 core productivity/coding/Bangla skills + 7 YouTube creator skills (`yt-script`, `yt-seo`, `yt-shorts`, `yt-viral`, `yt-package`, `yt-chapters`, `yt-plan`) + sandboxed Workspace file tools & YouTube Hook/Title analyzer.
4. **Zero-API-Key Multi-Provider Router:** Native local **Ollama** (`http://localhost:11434/v1`), OpenAI-compatible `CUSTOM_PROVIDERS` auto-fallback, and zero-dependency offline fallback mode.
5. **Desktop, Mobile PWA & Cloud Ready:** Responsive 3-column desktop UI + mobile bottom drawer switcher + Render/Docker deployment configs.

## Quick Start
```bash
pip install -r requirements.txt
# Optional local model (Zero API Key):
# ollama run qwen3:8b
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Open `http://localhost:8000` on Desktop or `http://<YOUR-PC-IP>:8000` on Mobile (default password: `admin1234`).
