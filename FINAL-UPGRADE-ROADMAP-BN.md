# R-Bot Ultra — Final Upgrade Roadmap (বাংলা)

## লক্ষ্য
একটি Local-first Personal AI Assistant: Web UI, Windows companion, Android companion,
multi-agent orchestration, skills, memory, tools, voice, workflows, integrations এবং
ঐচ্ছিক keyless cloud inference। কোনো paid API key বাধ্যতামূলক হবে না।

## স্থাপত্য
1. **Core API (বর্তমান FastAPI):** auth, conversations, tool registry, approvals, skills,
   memory, workflow engine।
2. **Model Gateway:** local Ollama/OpenAI-compatible endpoint প্রথম পছন্দ; এরপর
   যাচাইকৃত keyless provider; ব্যর্থ হলে পরবর্তী provider। Provider-কে `unlimited` বলা যাবে না।
3. **Agent Runtime:** planner → specialist agents → verifier → response; step/time/token
   budget, cancellation, audit log এবং approval gate আবশ্যক।
4. **Skill Registry:** signed/approved skill packages; untrusted skill default inactive;
   capability allowlist এবং version pinning।
5. **Device Bridge:** Windows ও Android-এ আলাদা local companion; cloud server সরাসরি
   user's device নিয়ন্ত্রণ করবে না। প্রতিটি sensitive action-এ explicit approval।
6. **Storage:** SQLite/local files for single-device; optional user-selected object storage
   or sync provider. কোনো public "unlimited storage" repo-কে unlimited ধরে নেওয়া যাবে না।
7. **Voice:** browser speech as basic mode; optional local STT/TTS engines; realtime mode
   আলাদা milestone।
8. **Integrations:** MCP stdio/HTTP, Telegram/Discord, YouTube/social connectors; secrets
   encrypted at rest and never committed to repository।

## পর্যায়
- P0: fix configuration/documentation drift, health checks, dependency pinning, backup/restore.
- P1: local Ollama provider + provider health/status UI + privacy labels.
- P2: agent planner/verifier, durable job queue, resumable tasks, approval audit.
- P3: RAG (document ingestion, chunking, local vector index, citations).
- P4: Windows companion with signed pairing and permission-scoped actions.
- P5: Android companion with Android permission model and foreground service.
- P6: local STT/TTS and optional realtime voice.
- P7: sync adapter with conflict resolution, export/import, encryption.
- P8: integration test matrix and reproducible release builds.

## Acceptance criteria
- Fresh install works from documented commands on Windows, Android/Termux, and Linux.
- Tests cover core logic, API routes, provider fallback, permissions, backup/restore.
- Local mode works with network disabled after model download.
- Cloud provider failure never blocks local mode.
- Every write, code execution, device action, social post, and external MCP call is
  permission-gated and logged.
- No feature is marked complete until its end-to-end test passes.
