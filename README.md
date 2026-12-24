---
title: R-Bot Ultra
emoji: 🤖
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# R-Bot Ultra (Step 1)

A private AI assistant: a FastAPI server, a router over free model providers, a model catalog, an agent (tools + skills + memory), and a mobile-friendly chat UI.

## What's here

| File | Job |
|---|---|
| `app/providers.py` | Free provider list (Groq, Gemini, OpenRouter, Cerebras, Mistral, GitHub Models, Hugging Face, Pollinations) + your own custom providers |
| `app/llm.py` | Router: auto-falls through to the next model when one fails or hits its limit, remembers cooldowns |
| `app/catalog.py` | Model catalog from Hugging Face / OpenRouter (up to 10,000), splits `catalog_only` from `runnable` |
| `app/agent.py` | The agent loop. Runs on any chat model (JSON tool protocol) |
| `app/tools.py` | web_search, fetch_url (SSRF-protected), calculator, remember/recall, load_skill, propose_skill, python_exec |
| `app/skills.py` + `skills/` | File-based skills. A skill the agent proposes doesn't activate without your approval |
| `app/security.py` | Login, signed tokens, rate limiting |
| `app/static/index.html` | Chat, Models, Skills/Memory, Approvals tabs |

The provider and model list comes from `app/data/providers.toml`, a vetted catalog from [freellmpool](https://github.com/0xzr/freellmpool) (MIT, license at `app/data/freellmpool-LICENSE`). Needs Python 3.11+. The built-in Ollama route is keyless (`OLLAMA_BASE_URL`, `OLLAMA_MODELS`); public keyless routes are optional and subject to provider limits.

## New features

- **Team mode (multi-agent):** check "Team mode" in chat. A planner splits the work across a researcher, coder, analyst and writer; each runs in turn, seeing the previous one's output, and their results are merged into one final answer. Written around crewAI's sequential-process idea.
- **Voice:** tap the 🎤 button and speak in Bengali; check "Read answers aloud" to have replies read back. Uses the browser's own speech features — free, no key needed. Works well in Chrome/Edge, not every browser.
- **Telegram bot:** create a bot with @BotFather, then set `TELEGRAM_BOT_TOKEN` and your own chat id in `TELEGRAM_ALLOWED_IDS` on the server's environment. No one outside that list can make the bot do anything. Send `/new` for a fresh conversation.

- **MCP connectors:** set `MCP_SERVERS='[{"name":"files","url":"https://host/mcp","headers":{"Authorization":"Bearer ..."}}]'` and the agent gets that MCP server's tools. Every call still needs your approval. Only HTTP servers work (not stdio, since Render has no Node process).
- **Browser agent:** set `ALLOW_BROWSER=1` and build with `Dockerfile.browser`. Reading a page needs no approval; clicking/typing does. Needs 1GB+ RAM for Chromium, so it won't run on Render's free tier (512MB).
- **Scheduler:** give a prompt and a time (minimum 5 minutes) in the "Skills & memory" tab. Only runs while the server is awake. Render's free tier sleeps after 15 minutes idle, and schedules don't run while asleep.

- **Coding agent:** the agent can read files in its own workspace folder (`fs_list`, `fs_read`). Writing or editing files (`fs_write`, `fs_edit`) needs your approval. It can't leave the folder (`../`, absolute paths, symlinks are blocked). Download files from the "Skills & memory" tab. On Render's free tier, files are lost on redeploy.

- **Streaming replies:** answers arrive a bit at a time. The job runs on the server, so if a phone loses signal the UI reconnects on its own and picks up from where it stopped (the idea behind LibreChat's GenerationJobManager). Tool-call JSON isn't shown to the user — only "⏳ tool: name". Team mode doesn't stream.
- **Discord bot:** set `DISCORD_BOT_TOKEN` and your user id in `DISCORD_ALLOWED_IDS`, and turn on the bot's "Message Content Intent" in the Discord developer portal. Replies in DMs or when mentioned, only for listed users.
- **Visual workflow builder (the "Workflows" tab):** add nodes (start, AI, tool, template, condition, end), drag them into place, turn on "Connect" and tap two nodes. An earlier node's output is available as `{{node_id}}`, the input as `{{start}}`. A condition node has true/false branches. A tool that needs approval can't run inside a workflow. Up to 30 nodes, 10 AI nodes.

## What reading the source taught us

| Repo | What we took from it | What it became in our code |
|---|---|---|
| Dify | Graph JSON with `nodes` and `edges` (`source`/`target`), node types: llm, agent, condition, etc. | The same kind of graph for workflows |
| AutoGPT | 149 "blocks", each with defined inputs/outputs | Node types and tool nodes |
| OpenHands | The main repo is now frontend-only. The agent code moved to `OpenHands/software-agent-sdk` (events, security analysis, confirmation policy, context condenser) | Approval-gated tools (the confirmation idea) |
| Goose | `streamable_http` extension, tool confirmation, schedule tool, sub-agents | HTTP MCP connector, approvals, scheduler |
| LibreChat | Background generation jobs and reconnection | Streaming jobs |

| Cline | CLI/IDE/desktop coding agent, human-in-the-loop approval, MCP, scheduling | Approvals + MCP + scheduler (same idea) |
| Leon | Personal assistant that remembers things about you | Memory notes |
| Open Interpreter | A Codex fork with harness emulation for cheap models (Rust, desktop terminal) | A limited, approval-gated code-execution tool; did not copy the harness emulation |
| Grok-1 | A JAX example of 314B MoE weights, needs huge GPUs to run | Nothing usable; impossible on free hosting |

## What this step added
- **Condenser (OpenHands' idea):** once a conversation passes `CONDENSE_CHARS` (default 12,000 characters), older parts get summarized, keeping the last `CONDENSE_KEEP` (8) messages intact. Nothing is deleted — only the history sent to the model shrinks.
- **Workflow loop:** a `map` node runs its prompt once per line of text (up to 20), using `{{item}}`.
- **Parallel branches:** nodes that don't depend on each other run together (4 threads). Up to 40 model calls per run.
- **Provider check:** a "Provider check" button in the Models tab (`POST /api/providers/check`) pings every provider with a small request to show which ones actually work. **Run this first after deploying** — I couldn't verify real providers from here.
- **Real FastAPI tests:** `tests/e2e_http.py` runs a real FastAPI+uvicorn server and tests login, SSE streaming, workflows and more over HTTP. To run: `pip install -r requirements.txt` then `python -m unittest discover -s tests -p "e2e_http.py"`.

**What I honestly couldn't verify:** real calls to providers (network is closed here), real Discord/Telegram bots, Docker builds, Render deploys, real MCP servers. The code is written and tested with mocks for these, but I can't say they're "100% working". For the rest of the repos (DostBot, OpenMausBot, Artemis, etc.) I only took README-level ideas, not a full code read.

**Still missing:** sub-agents, a RAG node in workflows, while-loops/cycles.


## New link analysis (step 9)
| Link | What we took | Decision |
|---|---|---|
| 500-AI-Agents-Projects | Framework-based usage examples (email, meeting notes, data analysis, news, etc.) | 4 new skills: `email-drafting`, `meeting-notes`, `data-analysis`, `news-summary` |
| public-apis | LLM-related entries: Mistral, OpenRouter, Eden AI, Opper, onomeo (all need keys) | Mistral and OpenRouter are already in the catalog. Couldn't verify Eden AI's, Opper's or onomeo's base URLs (site access was blocked), so didn't add them. Use `CUSTOM_PROVIDERS` to add them yourself |
| topics/free-apikey, free-api | Mostly repos that turn DeepSeek/Grok/Doubao web chat into a "free API" by proxying it; also nejib1/Free-LLM (directory + router), ollamafreeapi | **Skipped** the web-proxy repos: they break those sites' terms, risking account bans and sudden shutdowns. The directory/router repos are the same idea as our own router |
| (step 11) OpenUltron, ponytail, caveman, ui-ux-pro-max-skill, archify, claude-mem, ECC, gstack, anthropics/skills | All Apache-2.0/MIT. Didn't copy code — wrote 5 skills of our own based on the ideas | `lazy-coding` (ponytail), `short-answers` (caveman), `ui-ux-review`, `architecture-diagram` (archify), `session-notes` (claude-mem). ECC/gstack are slash-command sets for coding agents, don't map directly to our chat; ppt-master/hyperframes render slides/video (heavy tools, not for a free server); artemis runs a real phone, OpenUltron is a local voice assistant, dostbot/OpenMausBot are desktop/WhatsApp clients: none of these work on a free cloud server, so skipped |
| fingerprintjs | A browser-fingerprinting library | **Skipped**: not useful for the agent's job; using it to dodge free-API limits would break those services' terms |

## Step 10: named bots, group chat, ask_user, pages
- **Bots tab:** create bots with a name, job description and model (up to 20). A bot's chat always runs in that bot's persona. Bots don't have their own skills/memory — all bots share the same skills and notes.
- **Group chat:** check "Group chat" in chat and the first 4 bots reply in turn, each seeing what came before. Replies start with `[Name]`. No streaming — shown once everyone's done.
- **ask_user:** the agent pauses to ask a question, shown as option buttons. A button click or typed answer goes in as the next message.
- **Pages:** the agent builds an interactive HTML page with `make_page` (up to 100 KB). Opens in a `sandbox` iframe in the Pages tab: the page can't read your login token, and CSP stops it sending anything over the network.
- **Server tab:** memory, CPU load, uptime, enabled providers and record counts (`/api/status`). This is the cloud server's own stats, not your phone's.
- **Not included:** running apps on your phone/PC (a cloud server can't do that), real-time voice.
- **Dashboard tab (first page after login):** a glowing blue panel with agents (how many chats per bot), system meters, recent chats, skill templates. Click through from the panel straight into chat.
- **New design:** messenger-style on large screens — menu on the left, chat in the middle, a "Crew" list on the right (bots with colored avatars; click one to select it). Messages show the sender's name. On phones, tabs stay on top like before. Dark blue theme, lighter if your phone/PC is in light mode.

## Step 11: managing Facebook and YouTube (social tools)
The AI agent can now use these tools: `fb_post` (text/link/image/video posts), `fb_posts`, `fb_comments`, `fb_reply`, `yt_comments`, `yt_reply`, `social_status`.
- **Security:** posting and replying both need your approval every time (Approvals tab), to avoid a bad post or a spam ban. Reading tools need no approval.
- **Setup (Render → Environment):** `FB_PAGES=[{"name":"MyPage","page_id":"123","access_token":"..."}]`. For reading YouTube comments, `YT_API_KEY` (free). For replying on YouTube, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` (Google OAuth, more setup work).
- **Never put tokens in GitHub or in chat.** Tokens are never shown to the AI and never appear in error messages.
- **Limits:** reading/replying to Facebook comments needs `pages_read_engagement` and `pages_manage_engagement` permissions on the token; while the app is in developer mode, a lot of this only works for the app's own role-holders. No YouTube video upload (do that yourself in YouTube Studio). Video posts need a direct public `.mp4` https link.
- **Building its own skills:** the agent can search the web and propose new skills with `skill-builder`; they only activate once you approve them in the Skills tab (intentional, so a bad instruction found on the web can't quietly become a permanent skill).
- New skills: `social-posting`, `comment-manager`, `youtube-seo`, `content-calendar`, `skill-builder`.
- **Don't re-upload someone else's content:** it causes copyright strikes, can cost you monetization, and can get a page shut down.

## 1. Run locally (optional)

```bash
pip install -r requirements.txt
# No .env, admin password, or API key is required for private local mode.
AUTH_MODE=local uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Local mode rejects non-loopback clients even if the process is accidentally bound to a network interface. For LAN/public access, use `AUTH_MODE=required` with a strong `SECRET_KEY` and `ADMIN_PASSWORD`.

Tests (only needs Python): `python -m unittest discover -s tests -v`

## 2. Deploy on Render

1. Push this folder to a **private** GitHub repo.
2. Render → New → Blueprint → pick the repo (it reads `render.yaml` on its own).
3. Keep `AUTH_MODE=required` (set by the Blueprint), then set `ADMIN_PASSWORD` and **at least one** free provider key.
4. Once deployed, open the URL and log in as `admin` with your chosen password.
5. In the "Models" tab, hit **Refresh providers**, then sync the catalog.

## 3. Not just Render — two more free options

**a) On your own phone (Termux)** — no risk of losing data at all, because the database lives on your own phone's storage; nothing wipes it on a redeploy or a sleep cycle. Works the same way Hermes runs on Termux. Full steps: **`TERMUX-SETUP.md`**.

**b) Hugging Face Spaces (Docker Space)** — no code changes needed, the same `Dockerfile` works.
1. huggingface.co/new-space → pick SDK: **Docker**, give it a name.
2. Push this folder to that Space's git remote (`git remote add space <space-git-url>`).
3. In the Space's Settings → Variables and secrets, set `SECRET_KEY`, `ADMIN_PASSWORD`, and at least one provider key.
4. Once it builds, log in at the Space's URL.

Honestly: HF Spaces also sleeps when idle on the free tier (same as Render), but its small free "Storage Bucket" survives a restart — only the Space's default disk (like Render's) gets wiped on restart. The free quota should be enough for this bot's small SQLite database, with no extra cost — but Hugging Face doesn't clearly state how many GB that is, so check it yourself once.

## Use your own local AI model (Ollama)

1. Install Ollama on the same computer that runs R-Bot Ultra.
2. Run `ollama pull llama3.2:3b`.
3. Set `OLLAMA_BASE_URL=http://127.0.0.1:11434/v1` and `OLLAMA_MODELS=llama3.2:3b`.
4. Start R-Bot Ultra in `AUTH_MODE=local` and open `http://127.0.0.1:8000`.

The `ollama-local` provider is tried first and needs no API key. If it is unavailable, the router can fall back to other enabled providers. A cloud deployment's `127.0.0.1` points to the cloud container, **not** your home PC; for private remote access, use a secure tunnel/VPN rather than exposing Ollama directly to the internet.

## Running without keys (default)

Works with no key at all. Local no-login mode is limited to localhost; for remote access, configure required authentication. Keyless providers: **OVHcloud AI Endpoints** (per OVH's docs, there's an anonymous tier), **Pollinations**, and **LLM7**, **Kilo** (these two are reported keyless by a third party; I haven't verified it myself). On startup, the app asks every provider which models are available, and `auto` routing uses those.

## For higher limits (optional, free keys)

Groq (console.groq.com), Google AI Studio (aistudio.google.com), OpenRouter (openrouter.ai), Cerebras, Mistral, GitHub Models, Hugging Face. Adding a key makes that provider get tried first and raises your limits. Free limits and model names change often. Use `GROQ_MODELS=...` to change the model names.

## Picking a model (type it in chat's model box)

| Type this | What happens |
|---|---|
| `auto` | Tries providers in order, moves to the next on failure or quota |
| `llama-3.3-70b` (name only) | Tries every provider that serves this model as a separate route, moving on once one runs out of quota |
| `groq:llama-3.3-70b-versatile` | A specific model on a specific provider |
| `hf:org/model-name` | Tries any Hugging Face model in the catalog through the Hugging Face router (needs `HF_TOKEN`, and only works if some provider actually hosts that model) |

## Limitations (honestly)

- **10,000 models = a catalog, not a guarantee.** 10,000 entries get added and anything can be tried with `hf:`, but no one can guarantee all 10,000 actually run: most models aren't hosted by any free provider.
- **No key-rotation trick across multiple accounts to raise quotas.** That breaks providers' terms and can get accounts banned.
- **What actually runs:** only the models served by the providers whose keys you've set. The UI shows `runnable` separately from `catalog_only`.
- **There's no such thing as "unlimited".** Keyless providers rate-limit by the server's IP (roughly 60-200 requests/hour, and it varies). Once a limit is hit, the app moves to another provider; once they're all exhausted, it errors out. These models are mid-tier, not comparable to the big ones.
- **Didn't add Puter.js.** It bills usage to each user's own Puter account (needs sign-in) and, per its docs, only runs in the browser. A third-party script like that could also read your login token.
- **Render's free disk isn't persistent.** SQLite (chats, memory) is wiped on redeploy. Back up with `/api/export`. A Supabase/Postgres option is planned for a later step. The app sleeps after 15 minutes idle, so the first request after that will be slow.
- Skills approved at runtime are also wiped on redeploy on Render's free tier. For a skill you want to keep, add it to the `skills/` folder in the repo.
- **Code execution is off by default.** Set `ALLOW_CODE_EXEC=1` to turn it on, and even then every run still needs your approval. It's a restricted subprocess, not a full sandbox — it runs in the same container as your app, so understand the risk before turning it on.
- **Still missing:** a Slack bot, RAG (answering from documents). In team mode, if a step needs approval only that agent is blocked — the rest of the plan doesn't proceed on its own.

## On reusing other projects' code

The supplied repositories were reviewed as design references; their code is not merged wholesale (licensing, dependency and security risks). The patterns were rewritten in our own words: Hermes' skill-and-memory loop, Goose/Cline's tool-and-approval model, OpenHands' separation of the runtime, LibreChat's chat-UI ideas.

## Next steps

1. A durable cloud-storage adapter with provider quotas and encryption.
2. Streaming + multi-agent (planner/worker).
3. MCP tool connectors.
4. A browser agent (as a separate service, since Render's free tier is short on RAM).
5. A Telegram bot.
