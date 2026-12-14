#!/bin/sh
# Installs the free voice options into the SAVE dir (never into the repo):
#   - venv with sherpa-onnx (offline Piper voices) + edge-tts (free online voices, no key)
#   - German Piper voices (default: thorsten-medium = male, kerstin-low = female)
#
#   sh /root/rpg/install_local_tts.sh                       # default voices
#   sh /root/rpg/install_local_tts.sh thorsten_emotional-medium ramona-low   # extra voices
#
# Voices: thorsten-medium thorsten-high thorsten_emotional-medium karlsson-low pavoque-low
#         kerstin-low eva_k-x_low ramona-low   (~20-80 MB each)
set -e
SAVE="${RPG_SAVE_DIR:-/root/rpg_save}"
TTS="$SAVE/tts"
VENV="$TTS/venv"
MODELS="$TTS/models"
BASE="https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"
VOICES="${*:-thorsten-medium kerstin-low}"

mkdir -p "$MODELS"
if ! python3 -c "import ensurepip" 2>/dev/null; then
  echo "Installiere python3-venv (apt)..."
  apt-get update -q >/dev/null 2>&1 || true
  apt-get install -y -q --no-install-recommends python3-venv python3-pip >/dev/null
fi
if [ ! -x "$VENV/bin/python" ]; then
  echo "Erzeuge venv in $VENV ..."
  python3 -m venv "$VENV"
fi
echo "Installiere sherpa-onnx + edge-tts (einmalig ~80 MB)..."
# sherpa-onnx 2.x needs extra phoneme config for Piper voices -> stay on 1.x
"$VENV/bin/pip" install -q --upgrade "sherpa-onnx<2" edge-tts

for v in $VOICES; do
  dir="$MODELS/vits-piper-de_DE-$v"
  if [ -f "$dir/de_DE-$v.onnx" ]; then echo "✓ $v schon da"; continue; fi
  echo "Lade Stimme $v ..."
  tmp="$MODELS/$v.tar.bz2"
  curl -fsSL -o "$tmp" "$BASE/vits-piper-de_DE-$v.tar.bz2"
  # no bzip2 binary in Kai's sandbox -> unpack with Python (with path check)
  python3 -I - "$tmp" "$MODELS" <<'EOF'
import sys, tarfile, os
src, dst = sys.argv[1], sys.argv[2]
with tarfile.open(src, "r:bz2") as t:
    for m in t.getmembers():
        if m.name.startswith("/") or ".." in m.name.split("/") or m.issym() or m.islnk():
            sys.exit(f"unsicherer Pfad im Archiv: {m.name}")
    t.extractall(dst)
EOF
  rm -f "$tmp"
  echo "✓ $v installiert"
done

echo
RPG_SAVE_DIR="$SAVE" "$VENV/bin/python" "$(dirname "$0")/local_tts.py" list
echo "Fertig. WebUI → TTS Engine: 'Lokal auf dem Handy' oder 'Edge-Stimmen'."
