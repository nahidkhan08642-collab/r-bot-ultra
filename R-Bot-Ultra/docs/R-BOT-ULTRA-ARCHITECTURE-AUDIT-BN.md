# R-Bot Ultra — Architecture Audit ও উন্নয়ন পরিকল্পনা

## ১. প্রকল্পের পরিচয় ও লক্ষ্য
এটি আগের `nexus-ai.zip` আর্কাইভেরই ধারাবাহিক সংস্করণ। প্রকল্পের পরিচিতি এখন **R-Bot Ultra**।
লক্ষ্য: ব্যক্তিগত ও private AI workspace; একাধিক model/provider, specialist agent, skills,
memory, workflow, browser tools এবং পরে Windows desktop/computer-control সুবিধা।

## ২. মূল সোর্সে যা পাওয়া গেছে
নিচের তথ্য ZIP-এর source tree দেখে শনাক্ত:
- Backend: FastAPI (`app/main.py`), Python.
- Frontend: একক HTML/CSS/JavaScript (`app/static/index.html`); responsive sidebar, chat,
  crew panel ও dashboard-ধাঁচের panel-এর ভিত্তি আছে।
- Model routing: `app/providers.py`, `app/llm.py`; OpenAI-compatible provider routing ও fallback।
- Model catalog: `app/catalog.py`; Hugging Face/OpenRouter/provider metadata sync।
- Agent loop/tools: `app/agent.py`, `app/tools.py`; tool calling, approval flow-এর ভিত্তি।
- Multi-agent: `app/orchestrator.py`; researcher/coder/analyst/writer role-এ sequential delegation।
- Skills: `skills/` ও `app/skills.py`; skill listing/loading/proposal workflow।
- Memory/history: SQLite `app/db.py`, conversation history ও memory table।
- Workflow, MCP, browser integration, scheduler, Telegram/Discord modules আছে।
- Deployment: `Dockerfile`, `render.yaml`; health endpoint `/health` আছে।

## ৩. গুরুত্বপূর্ণ সীমাবদ্ধতা — যা এখনো সম্পূর্ণ নয়
- বর্তমান multi-agent orchestrator sequential; parallel crew execution ও robust manager delegation নয়।
- Model catalog metadata দেখায়; এটি নিজে model weights download/install/serve করে না।
- মূল provider list-এ Ollama first-class provider হিসেবে ছিল না; এই সংস্করণে optional Ollama endpoint যোগ করা হয়েছে।
- Ollama default `127.0.0.1` কেবল একই মেশিনে backend চললে কাজ করবে। Render-এর localhost
  Render container; ব্যবহারকারীর Windows PC নয়।
- বর্তমান UI একটি HTML frontend; Tauri desktop app এখনো নেই।
- Windows OS/computer control, safe local PC bridge, voice pipeline, model download manager
  এবং robust agent-to-agent group chat সম্পূর্ণ বাস্তবায়িত বলে source থেকে প্রমাণ পাওয়া যায় না।
- Resource monitor-এর বাস্তব CPU/RAM/GPU telemetry, end-to-end browser session এবং Windows
  execution এই archive দিয়ে এখানে live যাচাই করা হয়নি।

## ৪. এই সংস্করণে করা পরিবর্তন
1. Provider loader-এ Ollama যোগ: `OLLAMA_BASE_URL`, `OLLAMA_MODELS`; API key লাগে না।
2. `.env.example`-এ local Ollama configuration ও cloud/local পার্থক্য ব্যাখ্যা।
3. UI/API/README/Render service-এর দৃশ্যমান নাম R-Bot Ultra করা।
4. UI-তে deep-space navy/blue dashboard styling শক্তিশালী করা; বিদ্যমান frontend behaviour
   ইচ্ছাকৃতভাবে নতুন করে লিখে ভাঙা হয়নি।
5. এই audit ও roadmap ডকুমেন্ট যোগ।

## ৫. প্রস্তাবিত চূড়ান্ত স্থাপত্য
### Local-first core
- Windows PC-তে FastAPI backend + Ollama; browser UI একই PC-তে।
- Model adapters: Ollama (প্রথম), LM Studio, llama.cpp server; পরে cloud provider optional।
- Model Catalog-এ আলাদা status: `catalog_only`, `downloaded`, `running`, `runnable`, `unavailable`।
- SQLite metadata + persistent data directory; পরে vector memory প্রয়োজন হলে ChromaDB/SQLite extension।

### Agent & Crew
- Atlas: প্রধান coordinator ও user-facing assistant।
- Scout: research ও source verification।
- Coder: code, tests ও debugging।
- Analyst: data/logic review।
- Writer: document ও communication।
- Crew room-এ task, agent, model, status, output এবং approval দৃশ্যমান হবে।
- প্রথমে sequential delegation স্থিতিশীল; পরে bounded parallel execution, retry, cancellation,
  per-agent context ও final synthesis।

### Skills & Memory
- প্রতিটি skill-এর `SKILL.md`, metadata, allowed tools ও version।
- Skill install/update-এর আগে review; untrusted skill সরাসরি execute নয়।
- Memory-তে user-approved facts, project notes, conversation summaries আলাদা।
- Search, edit, export ও delete control; secret/API key memory-তে রাখা নয়।

### Windows control & browser
- Local PC Agent আলাদা process/service হবে; cloud server সরাসরি PC control করবে না।
- Allowlist-based actions; file delete, shell command, install, payment বা external send-এর আগে
  explicit approval।
- Browser automation isolated profile/context-এ; credentials log বা model prompt-এ প্রকাশ নয়।
- Audit log, timeout, cancellation, least privilege ও emergency stop বাধ্যতামূলক।

### UI direction
- Reference image 1: luminous blue dashboard, agent cards, system status, workflow canvas,
  model catalog ও templates।
- Reference image 2: central multi-agent group chat, right crew roster, status/news panel,
  left workspace navigation।
- Responsive desktop-first layout; mobile-এ panels stacked/drawer হবে।
- Visual inspiration নেওয়া হবে; reference image-এর অস্পষ্ট/পড়তে না-পারা text অনুকরণ নয়।

## ৬. ধাপে ধাপে কাজের ক্রম
1. **Baseline verification:** Windows-এ install, login, `/health`, chat, database persistence।
2. **Local model:** Ollama install, `ollama pull qwen2.5:3b`, provider check, chat test।
3. **Model catalog:** local installed models বনাম remote metadata পৃথকভাবে দেখানো।
4. **Agent crew:** agent profiles, group room, task routing, sequential reliability; তারপর parallel।
5. **Skills & memory:** permissions, approvals, search/edit/export/delete।
6. **Dashboard:** screenshot অনুযায়ী agents, model status, workflow, templates, activity।
7. **Browser tools:** safe browsing, citations, isolated sessions।
8. **Windows desktop:** Tauri shell + local PC bridge; signed/approved actions only।
9. **Voice:** speech-to-text ও text-to-speech local options।
10. **Release hardening:** automated tests, backup/restore, logs, update strategy, security review।

## ৭. Deployment সিদ্ধান্ত
- **Private/local use:** Windows PC-তে চালানোই সবচেয়ে উপযুক্ত; Ollama-তে API key লাগে না।
- **Render:** demo/cloud access-এর জন্য ঐচ্ছিক। Free instance sleep/storage limitations থাকতে পারে;
  persistent disk ছাড়া database data হারানোর ঝুঁকি আছে।
- Render-এ deploy করলেই local Windows control বা PC-র Ollama পাওয়া যাবে না।
- Remote access দরকার হলে private VPN/tunnel ও authentication; public unauthenticated endpoint নয়।

## ৮. নিরাপত্তা ও গুণগত মানের বাধ্যতামূলক নিয়ম
- `SECRET_KEY`, admin password, bot token কখনো source code-এ commit নয়।
- Strong unique password, HTTPS, rate limiting, restricted CORS।
- Shell/code execution default বন্ধ; approval + sandbox ছাড়া চালানো নয়।
- Tool input validation, SSRF protection, path traversal protection।
- Backups ও database migration ছাড়া destructive changes নয়।
- প্রতিটি feature-এর unit test + integration test; test না হওয়া feature-কে “সম্পূর্ণ” বলা যাবে না।

## ৯. যাচাইয়ের অবস্থা
এই কাজের সময় ZIP-এর source tree ও মূল module-গুলো পর্যালোচনা করা হয়েছে। Python full test suite
সময়-সীমার মধ্যে সম্পন্ন হয়নি; Windows, real Ollama runtime, Render deployment এবং browser
end-to-end test এখানে চালানো হয়নি। তাই এই archive-কে **পরীক্ষিত production release** বলা হচ্ছে না।
পরবর্তী ধাপ হবে Windows-এ baseline test এবং Ollama connection verification।
