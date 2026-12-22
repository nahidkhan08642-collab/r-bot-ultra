#!/bin/sh
# Start a private, password-free local instance. It is intentionally loopback-only.
set -e
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  python3 -m venv .venv
  . .venv/bin/activate
  pip install -r requirements.txt
else
  . .venv/bin/activate
fi

if [ ! -f .env ]; then
  cat > .env <<'EOF'
AUTH_MODE=local
ALLOW_CODE_EXEC=0
ALLOW_BROWSER=0
EOF
  echo "Created private local configuration (.env); no admin password is required."
fi
set -a; . ./.env; set +a
AUTH_MODE="${AUTH_MODE:-local}"
if [ "$AUTH_MODE" = "local" ]; then
  HOST=127.0.0.1
else
  HOST="${HOST:-0.0.0.0}"
fi

echo "Auth mode: $AUTH_MODE"
echo "Open: http://127.0.0.1:${PORT:-7860}"
if [ "$AUTH_MODE" = "local" ]; then
  echo "Private local mode: other devices cannot connect. Use AUTH_MODE=required for LAN/public access."
fi
exec uvicorn app.main:app --host "$HOST" --port "${PORT:-7860}"
