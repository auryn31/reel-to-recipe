#!/bin/bash
# Upload the project to the server and rebuild the Docker container.
set -euo pipefail

cd "$(dirname "$0")"

REMOTE=root@v2202006124118121202.bestsrv.de
REMOTE_DIR=/root/reel-to-recipe

# Server-side data (.env, recipes, images, videos, logs) lives on the server: never upload or delete it.
rsync -avz --delete \
  --exclude '.git/' \
  --exclude '.env' \
  --exclude 'cookies.txt' \
  --exclude 'venv/' --exclude '.venv/' \
  --exclude '__pycache__/' \
  --exclude 'tmp/' \
  --exclude 'logs/' \
  --exclude '.DS_Store' \
  --exclude 'frontend/public/' \
  --exclude 'frontend/resources/' \
  --exclude 'frontend/.hugo_build.lock' \
  --exclude 'frontend/content/recipes/' \
  --exclude 'frontend/static/images/' \
  ./ "$REMOTE:$REMOTE_DIR/"

# Run under bash explicitly: the server's login shell is zsh, which doesn't word-split variables.
ssh "$REMOTE" "bash -s" <<EOF
set -euo pipefail
cd $REMOTE_DIR
if docker compose version >/dev/null 2>&1; then
  docker compose up -d --build
  docker image prune -f >/dev/null
  docker compose ps
else
  docker-compose up -d --build
  docker image prune -f >/dev/null
  docker-compose ps
fi
EOF
