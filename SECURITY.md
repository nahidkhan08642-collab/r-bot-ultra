# Security policy

## Safe deployment

- Use `AUTH_MODE=local` only for a private, same-device installation.
- Use `AUTH_MODE=required` for LAN, Docker-hosted, or public deployments and configure a strong `ADMIN_PASSWORD` and `SECRET_KEY`.
- Keep `.env`, API keys, bot tokens, OAuth refresh tokens and database backups out of source control.
- Keep `ALLOW_CODE_EXEC=0` and `ALLOW_BROWSER=0` unless you understand the risks and explicitly need those tools.
- Do not expose the Ollama port directly to the public internet.

## Reporting a vulnerability

Please do not publish credentials, tokens, personal data, or an exploitable vulnerability in a public issue. If GitHub private vulnerability reporting is enabled for this repository, use that channel. Otherwise contact the repository owner privately through a trusted channel and include the affected version, impact and safe reproduction steps.

## Scope

This is a personal assistant project, not a hardened multi-tenant service. Review the deployment configuration, dependencies and enabled integrations before exposing it to untrusted users.
