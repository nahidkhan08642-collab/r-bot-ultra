# R-Bot Ultra — সম্মিলিত Source Audit ও Release Notes

**পর্যালোচিত উৎস**
1. `nexus-ai.zip` — মূল, সবচেয়ে feature-complete backend ভিত্তি।
2. `R-Bot-Ultra-Professional.zip` — আগের আপডেটেড সংস্করণ।
3. `r-bot-ultra-v2 (1).zip` — আলাদা v2 implementation ও নতুন UI।
4. চ্যাটে দেওয়া FastAPI + React + Ollama prototype code।
5. দেওয়া দুইটি UI reference image।

> `new_nid_form_2.pdf` এই সফটওয়্যার প্রকল্পের সঙ্গে সম্পর্কিত নয়; ব্যক্তিগত পরিচয়-সংক্রান্ত ফাইল হওয়ায় এটি পর্যালোচনা বা প্যাকেজে অন্তর্ভুক্ত করা হয়নি।

## ১. চূড়ান্ত সিদ্ধান্ত: কোন কোডকে ভিত্তি করা হয়েছে

এই release-এ **Professional archive-এর backend** রাখা হয়েছে, কারণ এতে v2-এর তুলনায় বেশি সম্পূর্ণ module ও workflow রয়েছে। v2-কে সরাসরি কপি করে জোড়া হয়নি: দুই সংস্করণের API route, database schema, agent contract ও frontend endpoint এক নয়। সরাসরি মেশালে UI-এর button/API call ভেঙে যাওয়ার ঝুঁকি থাকত।

### তুলনামূলক মূল্যায়ন

| অংশ | Original / Professional | v2 | সিদ্ধান্ত |
|---|---|---|---|
| Backend | FastAPI, router, tools, jobs, approvals, workflows | FastAPI, ছোট API surface | Professional ভিত্তি |
| Agents | Agent loop + sequential orchestrator | Atlas/Coder/Researcher/Writer/Jarvis profile, @mention group | v2-এর agent role ধারণা roadmap-এ রাখা |
| Model providers | Provider catalog, key-based providers, custom provider; Professional-এ Ollama adapter | Ollama + custom OpenAI-compatible providers | Professional router রাখা; Ollama config audit |
| Memory | SQLite conversation memory, summarization/condenser | SQLite notes + history | Professional memory ভিত্তি |
| Skills | Skills loader, pending skill approval | ১৫টি skill file | Professional approval flow রাখা |
| UI | বড় single-page UI, existing backend API-এর সঙ্গে সংযুক্ত | নতুন holographic UI, আলাদা API contract | Professional UI-ই রাখা; v2-এর visual concept পরবর্তী UI iteration-এ |
| System monitor | Backend status endpoint | psutil CPU/RAM endpoint | বাস্তব telemetry পরে যুক্ত করতে হবে |
| Security | SECRET_KEY/ADMIN_PASSWORD বাধ্যতামূলক, expiring signed token, rate limit | default admin1234 ও static default secret | v2-এর default credential pattern গ্রহণ করা হয়নি |
| Tests | বিস্তৃত unittest suite | একটি end-to-end pytest test | Professional tests রাখা |

## ২. চ্যাটে দেওয়া prototype code-এর audit

প্রোটোটাইপটি শেখা/ধারণা যাচাইয়ের জন্য ভালো, কিন্তু production assistant হিসেবে সরাসরি ব্যবহার করা নিরাপদ বা যথেষ্ট নয়।

### যেসব সমস্যা পাওয়া গেছে
- `/chat` endpoint-এ authentication নেই; নেটওয়ার্কে প্রকাশ করলে যে কেউ local model ব্যবহার করতে পারবে।
- `requests.post()` একটি `async def` route-এর মধ্যে synchronous call; এতে event loop আটকে যেতে পারে।
- `chat_memory.json`-এ কোনো file lock, size limit, retention বা database transaction নেই; concurrent request-এ data overwrite/corruption হতে পারে।
- `except Exception` দিয়ে raw exception client-কে ফেরত দেওয়া হয়; অভ্যন্তরীণ URL/path তথ্য ফাঁস হতে পারে।
- `llama3` hardcoded; মডেল ইনস্টল না থাকলে কাজ করবে না।
- `agent` ও `skill` input validation/allowlist নেই; prompt injection ও অনির্ভরযোগ্য skill content-এর ঝুঁকি।
- memory-তে conversation history পড়া/মুছা/রপ্তানির API নেই।
- `0.0.0.0`-এ server bind করা হয়েছে; অথচ authentication/CORS/TLS deployment নীতিমালা নেই।
- React development CDN + Babel browser-এ load হচ্ছে; production build নয়, CDN নির্ভরতা আছে।
- `overflow:hidden` ও fixed three-column layout ছোট মোবাইল স্ক্রিনে ব্যবহারযোগ্যতা কমায়।
- UI-তে agent load 85/60/75/40 ও system load bars hardcoded demo সংখ্যা; এগুলো প্রকৃত CPU/GPU/agent telemetry নয়।
- UI-তে `100% Local / 100% Free` লেখা হলেও code শুধু local Ollama request করে; model download, runtime health, hardware compatibility বা OS automation করে না।

### এই release-এ prototype-এর কোন ধারণা নেওয়া হয়েছে
- Local Ollama-কে no-key model runtime হিসেবে সমর্থন।
- Agent ও skill নির্বাচন করার UX ধারণা।
- Persistent memory, কিন্তু JSON file নয়—বিদ্যমান SQLite architecture।
- Futuristic dark-blue dashboard styling-এর দিকনির্দেশ।

### কেন prototype-এর code হুবহু কপি করা হয়নি
Professional backend-এ ইতিমধ্যে login, expiring token, rate limiting, SQLite, provider router,
tool approval, agent loop, job streaming, workflow ও skills approval আছে। prototype-এর সরল
`/chat` route এগুলোর বিকল্প নয়; বরং নিরাপত্তা ও স্থায়িত্ব কমিয়ে দিত।

## ৩. মূল backend-এর বর্তমান সক্ষমতা

Source tree-তে পাওয়া module:
- `app/main.py`: FastAPI routes ও application wiring।
- `app/config.py`, `app/security.py`: environment settings, credential validation, expiring signed token, rate limiting।
- `app/providers.py`, `app/llm.py`, `app/catalog.py`: model provider routing, LLM request ও catalog sync।
- `app/agent.py`, `app/orchestrator.py`: agent loop ও sequential specialist delegation।
- `app/db.py`: SQLite conversations/messages/memory/approvals/workflows data।
- `app/skills.py` + `skills/`: skill discovery/loading এবং pending skill approval।
- `app/tools.py`, `app/browser.py`, `app/mcp.py`, `app/workspace.py`: tools, optional browser, MCP ও workspace access।
- `app/jobs.py`: long-running job/event streaming।
- `app/workflow.py`, `app/scheduler.py`: workflow graph ও scheduled tasks।
- `app/telegram.py`, `app/discord_bot.py`, `app/bridge.py`: optional messaging integrations।
- `tests/test_core.py`: core modules, tools, workflows, database, job streaming ইত্যাদির test suite।

## ৪. Local Ollama: সঠিক ব্যবহার

Professional code-এ Ollama OpenAI-compatible endpoint ব্যবহার করে:
- Base URL: `http://127.0.0.1:11434/v1`
- Model list: `OLLAMA_MODELS` (comma-separated)
- Default model tag: `qwen2.5:3b`

PowerShell:
```powershell
ollama pull qwen2.5:3b
ollama list
```

তারপর R-Bot Ultra backend একই Windows PC-তে চালাতে হবে। `localhost` মানে backend যে মেশিনে চলছে সেই মেশিন।

**Render সতর্কতা:** Render-এর `127.0.0.1` Render container-কে বোঝায়, ব্যবহারকারীর Windows PC-কে নয়। তাই Render-এ deploy করলেই PC-র Ollama বা Desktop Control পাওয়া যাবে না। Local model চালাতে local backend ব্যবহার করাই সহজ ও private পদ্ধতি।

## ৫. UI reference অনুযায়ী নকশার লক্ষ্য

- ছবি ১: dark navy/black background, electric-blue glow, agent status cards, model/AI panel,
  system monitor, workflow builder ও template cards।
- ছবি ২: বাম দিকে workspace/session navigation, মাঝখানে group chat, ডান পাশে Crew roster,
  agent status ও updates/news panel।
- Mobile: sidebar drawer/stacked panels; desktop: 3-column workspace।
- Demo percentage বা fake CPU/GPU data-কে real telemetry হিসেবে দেখানো যাবে না।
- এই release-এ existing functional UI-এর theme উন্নত করা হয়েছে; reference image-এর সব panel
  এবং pixel-perfect layout এখনো সম্পূর্ণ বাস্তবায়িত নয়।

## ৬. এখনো যা অসম্পূর্ণ

এগুলোকে completed feature বলা হচ্ছে না:
- Tauri Windows desktop installer।
- Windows PC local-control bridge ও allowlisted command execution।
- Parallel multi-agent crew with manager delegation, cancellation ও per-agent logs।
- Model download/install manager; catalog metadata আর installed model এক জিনিস নয়।
- Real CPU/RAM/GPU telemetry ও historical monitoring।
- Local voice STT/TTS।
- Full browser automation hardening, isolated browser profile ও credential protection।
- Mobile-first redesign ও screenshot-এর সম্পূর্ণ dashboard composition।
- Render live deployment এবং real Windows/Ollama end-to-end verification।

## ৭. নিরাপত্তার বাধ্যতামূলক নিয়ম

- `SECRET_KEY` ও `ADMIN_PASSWORD` শক্তিশালী environment secret হিসেবে সেট করতে হবে।
- `.env`/secret কখনো GitHub-এ commit নয়।
- `ALLOW_CODE_EXEC=0` ডিফল্ট রাখুন; enable করলে প্রতিটি execution approval ও sandbox দরকার।
- Public internet-এ সরাসরি unauthenticated FastAPI/Ollama port খুলবেন না।
- MCP/browser/skills untrusted input; allowlist, timeout, audit log ও approval আবশ্যক।
- Database backup ও restore পরীক্ষা ছাড়া migration বা destructive update নয়।

## ৮. যাচাইয়ের অবস্থা

- Original, Professional ও v2 ZIP-এর inventory এবং প্রধান source module পর্যালোচনা করা হয়েছে।
- Professional archive-এর ২৩টি Python file syntax compile check পাস করেছে।
- সম্পূর্ণ unittest suite ৬০ সেকেন্ডের মধ্যে শেষ হয়নি; তাই test suite pass দাবি করা হচ্ছে না।
- Windows, live Ollama, Render, Discord/Telegram ও browser end-to-end test এখানে সম্পন্ন হয়নি।
- Python syntax pass মানে runtime বা production readiness pass নয়।

## ৯. প্রস্তাবিত পরবর্তী ধাপ

1. Windows local baseline: login, chat, DB persistence, `/health`।
2. Ollama connection: model list, one-turn chat, timeout ও offline error handling।
3. Model catalog-এ local model status আলাদা করা: catalog-only / installed / running / unavailable।
4. Agent crew UI ও group chat: real agent outputs, role-specific prompt, task history।
5. Memory controls: search, edit, delete, export, user approval।
6. Screenshot-based dashboard redesign এবং responsive mobile layout।
7. Local Windows bridge: allowlisted actions + explicit approval + emergency stop।
8. Voice, installer, update/backup strategy ও release testing।
