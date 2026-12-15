#!/bin/sh
# Start the TTS WebUI in the background if it is not already running.
#   bash /root/rpg/start_webui.sh          (start if needed)
#   bash /root/rpg/start_webui.sh restart  (after a git pull / code change)
#   bash /root/rpg/start_webui.sh stop
cd "$(dirname "$0")" || exit 1
PORT="${RPG_WEBUI_PORT:-8000}"
SAVE="${RPG_SAVE_DIR:-/root/rpg_save}"
LOG="$SAVE/webui.log"
PIDFILE="$SAVE/webui.pid"
mkdir -p "$SAVE"

# Restore the game code first if something in the Kai chat modified it.
python3 guard.py

up() { python3 -c "import socket,sys; s=socket.socket(); s.settimeout(0.5); sys.exit(s.connect_ex(('127.0.0.1', $PORT)))"; }

# Only ever stop this server: after a reboot the number in webui.pid can belong to another program.
cmdline() { tr '\0' ' ' 2>/dev/null <"/proc/$1/cmdline"; }
is_ours() { case "$(cmdline "$1")" in *"server:app"*"--port $PORT "*) return 0 ;; esac; return 1; }

if [ "$1" = "stop" ] && ! up; then
    echo "WebUI is not running."
    exit 0
fi
if [ "$1" = "restart" ] || [ "$1" = "stop" ]; then
    for p in $(cat "$PIDFILE" 2>/dev/null) $(ls /proc 2>/dev/null | grep '^[0-9]*$'); do
        is_ours "$p" && kill "$p" 2>/dev/null
    done
    i=0  # wait until the old server has released the port (shutdown can take a few seconds)
    while up && [ $i -lt 20 ]; do sleep 0.5; i=$((i + 1)); done
    if up; then
        echo "Port $PORT is still in use by another program. Nothing $1ed there."
        exit 1
    fi
    if [ "$1" = "stop" ]; then
        rm -f "$PIDFILE"
        echo "WebUI stopped."
        exit 0
    fi
elif up; then
    echo "WebUI already running: http://127.0.0.1:$PORT/"
    exit 0
fi

if ! python3 -c "import fastapi, uvicorn" 2>/dev/null; then
    echo "Missing packages. Install with: pip install -r requirements.txt  (or apk/apt: py3-fastapi py3-uvicorn)"
    exit 1
fi

nohup python3 -m uvicorn server:app --host 127.0.0.1 --port "$PORT" >"$LOG" 2>&1 &
PID=$!
echo $PID >"$PIDFILE"
i=0
while [ $i -lt 20 ]; do
    kill -0 $PID 2>/dev/null || break
    if up; then echo "WebUI started: http://127.0.0.1:$PORT/"; exit 0; fi
    sleep 0.5; i=$((i + 1))
done
echo "WebUI does not start, see $LOG:"
tail -n 20 "$LOG"
exit 1
