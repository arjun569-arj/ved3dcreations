#!/usr/bin/env bash
# Pull the latest code, install dependencies, restart the API and check health.
# Run on the VPS as the ved3d user:  ~/ved3dcreations/backend/deploy/deploy.sh
set -euo pipefail

APP_DIR="$HOME/ved3dcreations"
cd "$APP_DIR"
git pull --ff-only

cd backend
.venv/bin/pip install --quiet -r requirements.txt

sudo systemctl restart ved3d-api
echo "Waiting for the API to start..."
for i in $(seq 1 15); do
  # -s keeps it quiet while the app is still booting (connection refused is expected for a few seconds)
  if curl -fs http://127.0.0.1:8000/api/health >/dev/null; then
    echo "✓ API is up"
    exit 0
  fi
  sleep 1
done
echo "✗ API did not come up. Recent logs:"
sudo journalctl -u ved3d-api -n 40 --no-pager
exit 1
