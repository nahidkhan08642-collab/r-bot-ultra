# R-Bot Ultra final update notes

## Changes in this package

1. **Local login:** `AUTH_MODE=local` needs no admin password and only accepts loopback requests (`127.0.0.1`, `::1`, or `localhost`).
2. **Protected hosting:** `AUTH_MODE=required` is used by Render and both Dockerfiles. Set a strong `ADMIN_PASSWORD`; the generated `SECRET_KEY` is configured by Render.
3. **Run scripts:** Windows setup and the Termux helper use private local mode by default. They no longer generate or print a confusing admin password. Network/LAN access requires required authentication.
4. **Ollama:** Added `ollama-local`, which uses a local Ollama server without an API key. The default model is `llama3.2:3b`.
5. **Storage API:** Added local list/read/write/delete/compress endpoints with traversal protection, atomic writes and a 50 MB text-file limit. gzip is built in; Snappy is optional.
6. **Browser reliability:** Browser startup errors are now returned to the caller instead of leaving requests waiting for a 60-second timeout.
7. **Tests:** Settings tests no longer depend on an inherited `AUTH_MODE`; `/proc/meminfo` is closed correctly.
8. **Project guidance:** Updated Windows/Termux setup, README, roadmap and update notes.

## Validation

- Core/social suite: **75 passed, 1 skipped**. The skipped browser integration test requires a working Playwright Chromium installation; this environment did not provide a usable browser runtime.
- HTTP end-to-end suite: **11 passed**.
- Python compile check: passed.
- Frontend JavaScript syntax check: passed (2 script blocks).
- Local no-password mode and storage API: covered by HTTP tests.

## Still not implemented or not verified

- No cloud storage provider, unlimited storage guarantee, or full storage UI.
- No direct Windows desktop or Android device-control companion yet.
- No live external model-provider, Render deployment, or real device test was performed.
- The ZIP is a deliverable only; it has not been pushed to GitHub.
- A root project license still needs to be selected after checking the licensing of all included and adapted source material.

## Security notes

- Keep local mode on the same device. It rejects non-loopback clients even if the process is accidentally bound to a network interface.
- For Render, Docker servers, or LAN access, use `AUTH_MODE=required` and a strong admin password.
- Keep `.env` and all provider/bot tokens out of GitHub.
- Code execution and browser automation remain disabled by default. Code execution is not a hardened sandbox.
