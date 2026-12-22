#!/data/data/com.termux/files/usr/bin/bash
# Start R-Bot Ultra privately on this Android device.
set -e
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  cat > .env <<'EOF'
AUTH_MODE=local
ALLOW_CODE_EXEC=0
ALLOW_BROWSER=0
EOF
  echo "Created private local configuration; no admin password is required."
fi
set -a; source .env; set +a

command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock
export DATA_DIR="${DATA_DIR:-$PWD/data}"
mkdir -p "$DATA_DIR"
AUTH_MODE="${AUTH_MODE:-local}"
if [ "$AUTH_MODE" = "local" ]; then HOST=127.0.0.1; else HOST="${HOST:-0.0.0.0}"; fi
exec python -m uvicorn app.main:app --host "$HOST" --port "${PORT:-7860}"
