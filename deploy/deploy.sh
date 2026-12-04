#!/usr/bin/env bash
# First install or update on a Linux host, run from the repo root as the service user:
#   ./deploy/deploy.sh
# Needs: git, Node 20+ with npm, uv (curl -LsSf https://astral.sh/uv/install.sh | sh).
set -euo pipefail
cd "$(dirname "$0")/.."

git pull --ff-only

(cd frontend && npm ci --no-audit --no-fund && npm run build)   # Django serves frontend/dist
(cd backend && uv python install 3.12 && uv sync --no-dev --frozen && mkdir -p staticfiles)

if [ ! -f "$HOME/.config/weather-routing/app.env" ]; then
  mkdir -p "$HOME/.config/weather-routing"
  cp deploy/app.env.example "$HOME/.config/weather-routing/app.env"
  chmod 600 "$HOME/.config/weather-routing/app.env"
  echo "Created ~/.config/weather-routing/app.env: fill in the keys, then run this again."
  exit 1
fi

mkdir -p "$HOME/.config/systemd/user"
cp deploy/weather-routing.service "$HOME/.config/systemd/user/"
systemctl --user daemon-reload
systemctl --user enable weather-routing >/dev/null
systemctl --user restart weather-routing

port=$(grep -E '^PORT=' "$HOME/.config/weather-routing/app.env" | cut -d= -f2)
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${port}/api/health" >/dev/null 2>&1; then
    echo "Up on 127.0.0.1:${port}"; exit 0
  fi
  sleep 1
done
echo "Service did not answer on :${port}; see: journalctl --user -u weather-routing -n 50" >&2
exit 1
