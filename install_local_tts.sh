#!/bin/sh
# Installs the free voice options into the SAVE dir (never into the repo):
#   - venv with sherpa-onnx (offline Piper voices) + edge-tts (free online voices, no key)
#   - Piper voices for the game language (default: the save's language)
#
#   sh /root/rpg/install_local_tts.sh            # 2 voices (m + f) for the game language
#   sh /root/rpg/install_local_tts.sh en         # English pair: en_US-ryan-medium + en_US-amy-low
#   sh /root/rpg/install_local_tts.sh de         # German pair: thorsten-medium + kerstin-low
#   sh /root/rpg/install_local_tts.sh thorsten_emotional-medium en_GB-alan-medium   # single voices
#
# German: thorsten-medium thorsten-high thorsten_emotional-medium karlsson-low pavoque-low
#         kerstin-low eva_k-x_low ramona-low
# English: en_US-ryan-medium en_US-joe-medium en_GB-alan-medium en_GB-northern_english_male-medium
#          en_US-amy-low en_US-lessac-medium en_US-kristin-medium en_GB-jenny_dioco-medium
# (~20-80 MB each). Other languages: use the edge engine (free, online).
set -e
SAVE="${RPG_SAVE_DIR:-/root/rpg_save}"
TTS="$SAVE/tts"
VENV="$TTS/venv"
MODELS="$TTS/models"
BASE="https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"
HERE="$(cd "$(dirname "$0")" && pwd)"
ARGS="$*"
if [ -z "$ARGS" ]; then
  ARGS="$(RPG_SAVE_DIR="$SAVE" python3 -c "import sys; sys.path.insert(0, '$HERE'); import i18n; print(i18n.current() or 'en')" 2>/dev/null || echo en)"
fi
VOICES=""
for a in $ARGS; do
  case "$a" in
    de) VOICES="$VOICES thorsten-medium kerstin-low" ;;
    en) VOICES="$VOICES en_US-ryan-medium en_US-amy-low" ;;
    ??) echo "No offline voices for '$a' - use the free edge engine in the WebUI." ;;
    *) VOICES="$VOICES $a" ;;
  esac
done

mkdir -p "$MODELS"
if ! python3 -c "import ensurepip" 2>/dev/null; then
  echo "Installing python3-venv (apt)..."
  apt-get update -q >/dev/null 2>&1 || true
  apt-get install -y -q --no-install-recommends python3-venv python3-pip >/dev/null
fi
if ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then  # missing or half-created
  echo "Creating venv in $VENV ..."
  python3 -m venv --clear "$VENV"
fi
echo "Installing sherpa-onnx + edge-tts (once, ~80 MB)..."
# sherpa-onnx 2.x needs extra phoneme config for Piper voices -> stay on 1.x
"$VENV/bin/pip" install -q --upgrade "sherpa-onnx<2" edge-tts

for v in $VOICES; do
  case "$v" in
    [a-z][a-z]_[A-Z][A-Z]-*) stem="$v" ;;
    *) stem="de_DE-$v" ;;
  esac
  dir="$MODELS/vits-piper-$stem"
  if [ -f "$dir/$stem.onnx" ]; then echo "✓ $v already installed"; continue; fi
  echo "Downloading voice $v ..."
  rm -rf "$MODELS"/.unpack-* "$dir"
  tmp="$MODELS/$v.tar.bz2"
  new="$MODELS/.unpack-$$"
  mkdir -p "$new"
  curl -fsSL -o "$tmp" "$BASE/vits-piper-$stem.tar.bz2"
  # no bzip2 binary in Kai's sandbox -> unpack with Python (with path check)
  python3 -I - "$tmp" "$new" <<'EOF'
import sys, tarfile, os
src, dst = sys.argv[1], sys.argv[2]
with tarfile.open(src, "r:bz2") as t:
    for m in t.getmembers():
        if m.name.startswith("/") or ".." in m.name.split("/") or m.issym() or m.islnk():
            sys.exit(f"unsafe path in archive: {m.name}")
    t.extractall(dst)
EOF
  mv "$new/vits-piper-$stem" "$dir"  # only a completely unpacked voice gets its final name
  rm -rf "$tmp" "$new"
  echo "✓ $v installed"
done

echo
RPG_SAVE_DIR="$SAVE" "$VENV/bin/python" "$(dirname "$0")/local_tts.py" list
echo "Done. WebUI → TTS engine: 'local' (offline) or 'edge' (free, online)."
