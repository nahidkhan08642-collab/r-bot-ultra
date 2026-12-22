# R-Bot Ultra — Integration Roadmap

This file records how the supplied projects should influence R-Bot Ultra. It is a design/reuse map, not a claim that every repository has been merged or fully audited. Reuse architecture and compatible components; do not copy large projects wholesale. Before importing code, verify its current license, maintenance state, dependency footprint and security model.

## Current upgrade delivered in this archive

- Password-free **local mode** (`AUTH_MODE=local`) for a loopback-only installation.
- Protected deployment mode (`AUTH_MODE=required`); Render Blueprint explicitly enables it.
- Local Ollama provider (`ollama-local`) with no API key; configurable URL and model list.
- Local file-storage API with path traversal checks, atomic writes, listing, deletion and file compression.
- Built-in gzip compression; optional Google Snappy support via `requirements-storage-snappy.txt`.
- E2E tests for login mode, storage endpoints, chat, tools, streaming and workflows.

## Architecture and agent runtime

| Sources | Planned use |
|---|---|
| Hermes-Agent, AutoGPT, crewAI, Dify, Goose, DeerFlow, MiroFish | Skills, agent planning, tool routing, workflows and multi-agent coordination. Prefer a small native orchestrator first; add framework adapters only where needed. |
| OpenHands, Cline, OpenInterpreter, gstack, ECC, ponytail, caveman | Coding workspace, approval gates, command execution boundaries, developer workflows and concise output modes. Keep execution disabled by default and isolate it before enabling. |
| LibreChat, Leon, OpenUltron, DostBot, MuseBot, OpenMausBot | Chat UX, personal-assistant interaction, voice and desktop/WhatsApp integration patterns. |
| Google ARTEMIS, AppAgent | Android UI automation. This must run on/near the user's device; a cloud server cannot directly control a private phone. |
| browser-use | Browser navigation and automation. Keep domain/network guards, user approval for state-changing actions, and a separate browser runtime for deployment. |
| grok-1 | Research reference only; its model size and compute needs make it unsuitable for a free/local entry-level deployment. |

## Skills, memory and user interface

| Sources | Planned use |
|---|---|
| anthropics/skills, skill-creator, agent-skills, skill-builder, skill-generation topics, arena-skill, engineererick/ai-skill-generator | Skill format, skill authoring and validation. Imported skills remain pending until reviewed and approved. |
| claude-mem, human-replay (both repositories), self-learning-agents topic | Memory summaries, retrieval and learning from user-approved feedback. Do not silently store secrets or sensitive data. |
| UI UX Pro Max, archify, code-editor topic | UI review rules, architecture diagrams and editor experience. |
| ppt-master, hyperframes | Optional presentation/video generation module; not part of the lightweight core because media rendering adds dependencies and compute cost. |

## Storage, files and compression

| Sources | Decision |
|---|---|
| norangeflame/infinite-cloud-storage | **Do not use as a production backend.** The supplied project is archived/outdated and stores files through Discord webhooks; that is not a durable, guaranteed-unlimited storage contract. |
| unlimited-storage topic | Discovery list only; each candidate needs a separate quota, terms, reliability and security review. |
| MangoDisk | Evaluate as a possible optional storage integration; do not treat it as a guaranteed free unlimited drive. |
| google/snappy | Optional compression codec. Snappy compresses data; it is not a storage provider or archive format. |
| file-compression topic, compress-decompress marketplace actions | Inspiration for future archive/restore workflows. Preserve originals until checksums verify the restored copy. |

Default storage remains the user's local disk. Future cloud adapters should be optional, encrypted before upload, quota-aware, provider-neutral and support export/backup. No provider should be described as unlimited unless its published terms explicitly guarantee that.

## Models and free APIs

| Sources | Decision |
|---|---|
| Puter free DeepSeek API tutorial, OuterSpacee/free-ai-apis, awesome-freellm-apis, freellmpool, free-api-key/free-llm-api topics, public-api/free-apis topics | Maintain a provider catalog and adapters. Free tiers can change, rate-limit, require sign-in or stop at any time. |
| ZeroKey, laravel-ai-router, awesome-free-ai-coding | Study routing/catalog patterns; integrate only if the implementation and license fit this Python app. |
| Ollama | First-choice local model path. It avoids per-request cloud API charges but still uses the user's hardware, electricity and disk. |
| CAPTCHA-solver and “free API” proxy repositories | Do not use to bypass third-party access controls, quotas, account restrictions or service terms. |

A free cloud model is not guaranteed to be available at all times. R-Bot Ultra must keep local models as the durable option and show provider health/failures clearly.

## Media, social, jobs and productivity modules

| Sources | Planned use |
|---|---|
| langchain social-media-agent, livingfeed, social-media-management topic | Optional content planning, draft creation and user-approved publishing. |
| VidBee, AIO-Video-Downloader, save-videos, YouTube-downloader and Instagram-downloader topics | Optional media import for content the user owns or is authorized to download. Respect platform terms and copyright. |
| MoneyPrinter, MoneyPrinterTurbo | Optional original-video generation pipeline; verify dependencies and licensing before integration. |
| Aditya1066/DataEntryAutonoma, Jayrr-Dev/DataEntryAutonoma, ReEmployCT, H1B jobs, JobRadar-AI, LinkedIn profile optimizer | Optional job-search and data-entry helpers; require human review before submissions or messages. |
| Microsoft AI Agents for Beginners, agent_learning, AI-agents topic | Learning/reference material for tests, evaluation and agent design. |

## Restricted or unsuitable integrations

- CAPTCHA solving/bypass is not part of the assistant's core.
- Vulnerability/security tools such as VulnClaw may only be considered for defensive, authorized testing in a separate, sandboxed module.
- No credential harvesting, account takeover, quota evasion, spam, or unauthorized social-media actions.
- AI companion/romance projects (girl-agent, AI_Girlfriend and gift-collection repositories) are not relevant to the stated personal productivity assistant and are not included in the core.
- Third-party content downloads and generated media must respect copyright and platform terms.

## Implementation order

1. Stabilize local mode, local Ollama, file storage and backup/export (implemented; continue regression testing).
2. Add a proper Storage UI and restore/checksum workflow; then evaluate user-owned cloud providers one by one.
3. Improve agent planning, parallel workers, task state and per-agent memory.
4. Add skill import/validation, versioning and a permissions manifest.
5. Run browser automation in an isolated worker; add device automation as a separate Windows/Android companion.
6. Add optional media, social and job modules behind explicit permissions and user approval.
7. Expand automated tests, dependency/license checks, security review and documented setup for every new module.
