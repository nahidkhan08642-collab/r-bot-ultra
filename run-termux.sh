#!/data/data/com.termux/files/usr/bin/bash
# Small helper script to run this on-phone via Termux. Details: TERMUX-SETUP.md
set -e
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "First: cp .env.example .env    (then set SECRET_KEY/ADMIN_PASSWORD in it)"
  exit 1
fi
set -a; source .env; set +a

command -v termux-wake-lock >/dev/null 2>&1 && termux-wake-lock

export DATA_DIR="${DATA_DIR:-$PWD/data}"
mkdir -p "$DATA_DIR"

exec python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"
