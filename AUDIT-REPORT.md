# R-Bot Ultra — Upgrade Build Audit

Build basis: `R-Bot-Ultra-NexusUI.zip`, plus imported YouTube skill prompt files from
`youtube-agent-skill-main.zip`, and a quarantined reference copy of
`rea-reverse-engineer-main.zip`.

## Verified locally
- Python standard-library test suite: 76 passed, 1 skipped.
- The skipped test requires a browser executable.
- Existing app includes FastAPI, model routing, tools, skills, memory/database,
  sequential team orchestration, workflows, scheduler, Telegram/Discord adapters,
  browser automation (optional), HTTP MCP client, and responsive web UI.
- Existing model catalog includes several keyless/public endpoints. These are
  third-party services and may impose rate limits, change availability, or stop
  accepting anonymous requests.

## Not verified / not complete
- No live cloud deployment or external provider canary was performed here.
- No native Android APK or Windows desktop companion exists in this build.
- No guaranteed persistent cloud storage or multi-device sync is implemented.
- No realtime duplex voice engine is included; browser speech APIs are not equivalent.
- The reverse-engineering C# bridge is only a reference stub, not a working MCP server.
- No model is bundled. Local inference requires installing a runtime (for example,
  Ollama) and downloading a model compatible with the device's RAM/VRAM.
- YouTube skills are imported as instruction files. Their referenced scripts and
  integrations must be wired and tested before claiming end-to-end automation.

## API-key-free operation
The project already contains keyless provider entries in `app/data/providers.toml`.
They are optional public services, not guaranteed unlimited services. They can fail,
rate-limit, change model names, or have privacy/retention policies outside this project.
For confidential work, prefer a local model. To use Ollama, start Ollama on the same
machine and configure it as a custom OpenAI-compatible provider using its local
endpoint (commonly `http://127.0.0.1:11434/v1`) and the model name installed locally.
The server must be able to reach that endpoint. A cloud-hosted R-Bot instance cannot
reach the user's localhost; use a local R-Bot process or a secure device bridge.

## Security
Keep `ALLOW_CODE_EXEC=0` unless running in a disposable, isolated environment.
Do not expose local-mode auth to a network. For public deployment set `AUTH_MODE=required`,
a strong `ADMIN_PASSWORD`, and a stable random `SECRET_KEY`. Do not place secrets in
GitHub. External free inference services may receive prompts; do not send secrets.

## Release status
This is an **Upgrade Build / source package**, not a 100%-complete release. The
roadmap is explicit in `FINAL-UPGRADE-ROADMAP-BN.md`. Do not describe native device
control, guaranteed unlimited cloud AI, or cloud sync as implemented.
