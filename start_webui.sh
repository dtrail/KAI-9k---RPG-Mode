#!/bin/sh
# Start the TTS WebUI in the background if it is not already running.
#   bash /root/rpg/start_webui.sh          (start if needed)
#   bash /root/rpg/start_webui.sh restart  (after a git pull / code change)
cd "$(dirname "$0")" || exit 1
PORT="${RPG_WEBUI_PORT:-8000}"
SAVE="${RPG_SAVE_DIR:-/root/rpg_save}"
LOG="$SAVE/webui.log"
PIDFILE="$SAVE/webui.pid"
mkdir -p "$SAVE"

# Restore the game code first if something in the Kai chat modified it.
python3 guard.py

up() { python3 -c "import socket,sys; s=socket.socket(); s.settimeout(0.5); sys.exit(s.connect_ex(('127.0.0.1', $PORT)))"; }

if [ "$1" = "restart" ]; then
    [ -f "$PIDFILE" ] && kill "$(cat "$PIDFILE")" 2>/dev/null
    i=0  # wait until the old server has released the port (shutdown can take a few seconds)
    while up && [ $i -lt 20 ]; do sleep 0.5; i=$((i + 1)); done
elif up; then
    echo "WebUI already running: http://127.0.0.1:$PORT/"
    exit 0
fi

if ! python3 -c "import fastapi, uvicorn" 2>/dev/null; then
    echo "Missing packages. Install with: pip install -r requirements.txt  (or apk/apt: py3-fastapi py3-uvicorn)"
    exit 1
fi

nohup python3 -m uvicorn server:app --host 127.0.0.1 --port "$PORT" >"$LOG" 2>&1 &
echo $! >"$PIDFILE"
i=0
while [ $i -lt 20 ]; do
    if up; then echo "WebUI started: http://127.0.0.1:$PORT/"; exit 0; fi
    sleep 0.5; i=$((i + 1))
done
echo "WebUI does not start, see $LOG:"
tail -n 20 "$LOG"
exit 1
