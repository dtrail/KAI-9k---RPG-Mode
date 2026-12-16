"""Shared paths for engine.py, hud.py and server.py.

Code lives in the repo (RPG_ROOT), all save data in RPG_SAVE_DIR so that
`git pull` never touches a running game. Both can be overridden via
environment variables (useful for testing on another machine).
"""
import json
import os
import re
import select
import shutil
import sys

RPG_ROOT = os.environ.get("RPG_ROOT", os.path.dirname(os.path.abspath(__file__)))
SAVE_DIR = os.environ.get("RPG_SAVE_DIR", "/root/rpg_save")
TEMPLATE_DIR = os.path.join(RPG_ROOT, "templates", "empty_world")

STATE_PATH = os.path.join(SAVE_DIR, "state.json")
LOG_PATH = os.path.join(SAVE_DIR, "log.md")
RULES_PATH = os.path.join(SAVE_DIR, "rules.md")
SETTINGS_PATH = os.path.join(SAVE_DIR, "settings.json")
LATEST_SCENE_PATH = os.path.join(SAVE_DIR, "latest_scene.json")
OPEN_TURN_PATH = os.path.join(SAVE_DIR, "open_turn.json")  # the player acted, the new scene is still missing
SCENE_FILE = os.environ.get("RPG_SCENE_FILE", "/tmp/scene.txt")  # the GM writes each scene here
CHARACTERS_PATH = os.path.join(SAVE_DIR, "characters.json")
VOICE_CATALOG_PATH = os.path.join(SAVE_DIR, "voice_catalog.json")

WEBUI_PORT = int(os.environ.get("RPG_WEBUI_PORT", "8000"))
WEBUI_URL = os.environ.get("RPG_WEBUI_URL", f"http://127.0.0.1:{WEBUI_PORT}/")


def _pick(*paths):
    return next((p for p in paths if os.path.exists(p)), None)


def ensure_save_dir(template="neon_ash", lang="en", overwrite=False):
    """Create the save dir and copy the world template in the game language.

    neon_ash    -> templates/neon_ash/state.<lang>.json + log.<lang>.md + rules.<lang>.md (repo root)
    empty_world -> templates/empty_world/ (placeholders for a custom world)
    Languages without their own template get the English one. Existing files are kept
    unless overwrite=True (used when the language is chosen before character creation).
    """
    os.makedirs(SAVE_DIR, exist_ok=True)
    tdir = os.path.join(RPG_ROOT, "templates", template)
    if not os.path.isdir(tdir):
        tdir = TEMPLATE_DIR
    lang = lang or "en"
    sources = {}
    for name, stem, ext in (("state.json", "state", "json"), ("log.md", "log", "md")):
        sources[name] = _pick(os.path.join(tdir, f"{stem}.{lang}.{ext}"), os.path.join(tdir, f"{stem}.en.{ext}"),
                              os.path.join(tdir, name))
    sources["rules.md"] = _pick(os.path.join(tdir, f"rules.{lang}.md"), os.path.join(tdir, "rules.md"),
                                os.path.join(RPG_ROOT, f"rules.{lang}.md"), os.path.join(RPG_ROOT, "rules.en.md"))
    for name, src in sources.items():
        dst = os.path.join(SAVE_DIR, name)
        if src and (overwrite or not os.path.exists(dst)):
            shutil.copyfile(src, dst)


def _lenient(raw):
    """Repair what models typically break in hand-written JSON: '+1' numbers and trailing commas."""
    raw = re.sub(r'(:\s*|\[\s*|,\s*)\+(\d)', r'\1\2', raw)
    return re.sub(r',(\s*[}\]])', r'\1', raw)


def app_run(proc="/proc"):
    """The process number of the Kai app we run in, 0 = unknown. Another number = the app was restarted.
    Kai starts proot and proot traces everything in the sandbox, so the parent of our tracer is the app itself,
    also for a server in the background whose own parent is long gone."""
    def status(pid):
        with open(f"{proc}/{pid}/status", encoding="utf-8", errors="replace") as f:
            return dict(line.split(":\t", 1) for line in f.read().splitlines() if ":\t" in line)
    try:
        proot = status(int(status("self")["TracerPid"]))
        app = int(proot["PPid"]) if "proot" in proot["Name"] else 0
        return app if app > 1 else 0  # 1 = the app is gone, this proot has outlived it
    except (OSError, KeyError, ValueError):
        return 0


def app_restarted(scene):
    """Was Kai restarted since this scene was saved? A chat that Kai loads again has lost every tool call: the model
    then sees only finished HUDs, copies them and makes up scenes instead of running the commands."""
    then, now = scene.get("app"), app_run()
    return bool(then and now and then != now)


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except (OSError, UnicodeDecodeError):  # a model saved it in another encoding / cut a character in half
        return default
    for candidate in (raw, _lenient(raw)):
        try:
            return json.loads(candidate)
        except ValueError:
            continue
    return default


def load_dict(path):
    """For the small files of a turn: the JSON object in it, {} if the file is missing, broken or holds something else."""
    data = load_json(path)
    return data if isinstance(data, dict) else {}


def read_stdin(wait=2.0):
    """Text from a heredoc or pipe, '' if there is none. Kai's shell keeps stdin open without ever sending
    anything: a plain read() would hang there until the 30 s tool limit."""
    try:
        if sys.stdin is None or sys.stdin.closed or sys.stdin.isatty():
            return ""
        try:
            if not select.select([sys.stdin], [], [], wait)[0]:
                return ""
        except (OSError, ValueError):
            pass  # not a real file (tests) -> just read
        return sys.stdin.read()
    except (OSError, ValueError):
        return ""


def number(v):
    """First number in a text -> float | None. '1.200 Cr' / '1,200' -> 1200, '5,5' / '5.5' -> 5.5, '−50' -> -50."""
    m = re.search(r"[-+]?\s*\d+(?:[.,]\d+)*", str(v if v is not None else "").replace("\u2212", "-"))
    if not m:
        return None
    txt = re.sub(r"\s", "", m.group(0))
    # groups of exactly three digits are thousands (1.200 / 1,200,000), anything else is a decimal part
    txt = re.sub(r"^([-+]?[1-9]\d{0,2})((?:[.,]\d{3})+)(?!\d)",
                 lambda g: g.group(1) + re.sub(r"[.,]", "", g.group(2)), txt)
    parts = re.split(r"[.,]", txt)
    return float(".".join(parts[:2]))


def has_character(state):
    """Is a game running in this save? Saves from before the flag existed count as running."""
    if not isinstance(state, dict):
        return False
    flag = state.get("character_created")
    if flag is None:
        return bool(state.get("player")) or "hp" in state or "name" in state
    return bool(flag)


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
