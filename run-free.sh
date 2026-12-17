#!/bin/sh
# Run R-Bot Ultra with zero API keys (free mode) and zero required setup.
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
  RAND_KEY=$(python3 -c "import secrets;print(secrets.token_urlsafe(24))")
  RAND_PW=$(python3 -c "import secrets;print(secrets.token_urlsafe(9))")
  printf 'SECRET_KEY=%s\nADMIN_USER=admin\nADMIN_PASSWORD=%s\nALLOW_CODE_EXEC=0\nALLOW_BROWSER=0\n' "$RAND_KEY" "$RAND_PW" > .env
  echo "First run: generated a random admin password, saved to .env (change it there anytime)."
fi
set -a; . ./.env; set +a

echo "Login: user=${ADMIN_USER:-admin}  password=$ADMIN_PASSWORD"
echo "Open:  http://127.0.0.1:7860"
echo "Tip:   Models tab -> Provider check (no API key needed)"
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"
