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


def ensure_save_dir(template="neon_ash"):
    """Create the save dir and copy missing files from a template (never overwrites).

    neon_ash    -> templates/neon_ash/ + the Neon Ash rulebook (rules.md in the repo root)
    empty_world -> templates/empty_world/ (placeholders for a custom world)
    """
    os.makedirs(SAVE_DIR, exist_ok=True)
    tdir = os.path.join(RPG_ROOT, "templates", template)
    if not os.path.isdir(tdir):
        tdir = TEMPLATE_DIR
    sources = {name: os.path.join(tdir, name) for name in ("state.json", "rules.md", "log.md")}
    if not os.path.exists(sources["rules.md"]):
        sources["rules.md"] = os.path.join(RPG_ROOT, "rules.md")
    for name, src in sources.items():
        dst = os.path.join(SAVE_DIR, name)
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
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp",
                               dir=os.path.dirname(path) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)  # unique temp name: parallel writers never clobber each other
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
