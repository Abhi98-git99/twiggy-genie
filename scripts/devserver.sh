#!/usr/bin/env bash
# Start or restart the local development server on port 8765 (Git Bash on Windows).
cd "$(dirname "$0")/.." || exit 1
[ -f .devserver.pid ] && kill "$(cat .devserver.pid)" 2>/dev/null && sleep 2
PORT=8765 BASE_URL=http://127.0.0.1:8765 DATABASE_URL=postgresql://twiggy@127.0.0.1:55432/twiggy \
  .venv312/Scripts/python.exe -u -m app > server-dev.log 2>&1 &
echo $! > .devserver.pid
for _ in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:8765/api/health >/dev/null && echo up && exit 0; sleep 1; done
echo "server did not start"; tail -20 server-dev.log; exit 1
