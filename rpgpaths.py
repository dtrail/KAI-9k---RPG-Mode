"""Shared paths for engine.py, hud.py and server.py.

Code lives in the repo (RPG_ROOT), all save data in RPG_SAVE_DIR so that
`git pull` never touches a running game. Both can be overridden via
environment variables (useful for testing on another machine).
"""
import json
import os
import re
import shutil

RPG_ROOT = os.environ.get("RPG_ROOT", os.path.dirname(os.path.abspath(__file__)))
SAVE_DIR = os.environ.get("RPG_SAVE_DIR", "/root/rpg_save")
TEMPLATE_DIR = os.path.join(RPG_ROOT, "templates", "empty_world")

STATE_PATH = os.path.join(SAVE_DIR, "state.json")
LOG_PATH = os.path.join(SAVE_DIR, "log.md")
RULES_PATH = os.path.join(SAVE_DIR, "rules.md")
SETTINGS_PATH = os.path.join(SAVE_DIR, "settings.json")
LATEST_SCENE_PATH = os.path.join(SAVE_DIR, "latest_scene.json")
CHARACTERS_PATH = os.path.join(SAVE_DIR, "characters.json")
VOICE_CATALOG_PATH = os.path.join(SAVE_DIR, "voice_catalog.json")

WEBUI_PORT = int(os.environ.get("RPG_WEBUI_PORT", "8000"))
WEBUI_URL = os.environ.get("RPG_WEBUI_URL", f"http://127.0.0.1:{WEBUI_PORT}/")


def ensure_save_dir():
    """Create the save dir and copy missing template files into it (never overwrites)."""
    os.makedirs(SAVE_DIR, exist_ok=True)
    if os.path.isdir(TEMPLATE_DIR):
        for name in ("state.json", "rules.md", "log.md"):
            dst = os.path.join(SAVE_DIR, name)
            src = os.path.join(TEMPLATE_DIR, name)
            if not os.path.exists(dst) and os.path.exists(src):
                shutil.copyfile(src, dst)


def _lenient(raw):
    """Repair what models typically break in hand-written JSON: '+1' numbers and trailing commas."""
    raw = re.sub(r'(:\s*|\[\s*|,\s*)\+(\d)', r'\1\2', raw)
    return re.sub(r',(\s*[}\]])', r'\1', raw)


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except OSError:
        return default
    for candidate in (raw, _lenient(raw)):
        try:
            return json.loads(candidate)
        except ValueError:
            continue
    return default


def save_json(path, data):
    """Atomic write: a crash mid-write can never leave a half-written save."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)
