#!/bin/bash
# 在服务器上运行：部署 / 重启 auth-server
set -e
APP_DIR=/opt/web-repo/auth-server
PORT=5001

echo "=== stopping old process ==="
pkill -f "gunicorn.*--bind 127.0.0.1:$PORT" 2>/dev/null || true
sleep 2

echo "=== starting gunicorn ==="
cd "$APP_DIR"
export AUTH_DATA_DIR=/opt/web-repo/auth-data
mkdir -p "$AUTH_DATA_DIR"
nohup gunicorn --bind 127.0.0.1:$PORT --workers 2 --timeout 60 wsgi:app > /opt/web-repo/auth-server.log 2>&1 &

sleep 2
echo "=== health check ==="
curl -s http://127.0.0.1:$PORT/api/health && echo ""
echo "=== process ==="
ps aux | grep "gunicorn.*$PORT" | grep -v grep | head -5
