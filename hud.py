"""Deterministic kai-ui HUD generator for the Kai 9000 RPG.

The HUD is built from state.json by this script, never improvised by the
model, so it looks the same no matter which model/provider is active.

Normal turns go through turn.py (scene as plain text -> this script). Direct use:
    python3 /root/rpg/hud.py --scene "Ein-Satz-Fokus" \
        --actions '[{"label":"Fliehen","event":"flee"},{"label":"Hacken (TEC)","event":"hack"}]' \
        [--narration-file /tmp/scene.txt | --narration "[Narrator]: ..."] \
        [--alert "Titel|Text|info"] [--tab inventar]

--narration / --narration-file  tagged scene text; normalised and stored in
                                latest_scene.json for the TTS WebUI.
                                The scene is always rendered inside the HUD as a
                                visual novel (narrator text, dialogue cards with
                                portraits): the GM answers with the HUD block only.
                                Without a new scene the last one is shown again.
--alert                         extra alert, "title|message|severity"
                                (severity: info, success, warning, error). Repeatable.
--tab                           tab that is open first: character, inventory, quests, map
                                (German names work too). settings = only the settings.
--all                           only the area named by --tab, with its complete lists.

Every HUD carries the story and all tabs; Kai switches them on the phone, without the model.
The model has to type the whole block again each turn, so its length is most of the waiting time:
lists are short here (--all shows the rest) and dump() prints the shortest spelling Kai understands.
--create                        language picker (new game) or character-creation form.

All player-facing text comes from lang/<code>.json via i18n.t() in the game language.
--check                         print a short validation report instead of the HUD.

Both save layouts are supported: the Neon Ash layout ({"player": {...},
"location": {"name": ...}, "world_time": ...}) and the flat template layout.
"""
import argparse
import json
import re
import shlex
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402
import i18n  # noqa: E402
import mapview  # noqa: E402
import savecheck  # noqa: E402
import rpgpaths  # noqa: E402
import scene_tags  # noqa: E402

LOCAL_TABS = ["action", "character", "inventory", "quests", "map"]  # in every HUD; Kai switches them without the model
TAB_KEYS = LOCAL_TABS + ["settings"]
TAB_ALIASES = {"aktion": "action", "charakter": "character", "inventar": "inventory", "karte": "map",
               "audio": "settings", "tts": "settings", "einstellungen": "settings"}
SLOT_KEYS = {"armor": "slot_armor", "head": "slot_head", "body": "slot_body", "torso": "slot_body", "hands": "slot_hands",
             "hands_weapon": "slot_hands", "weapon": "slot_weapon", "deck": "slot_deck", "cyberdeck": "slot_deck"}
NARRATOR_TAGS = scene_tags.NARRATOR_ALIASES
t = i18n.t


def slot_label(slot):
    return t(SLOT_KEYS[slot]) if slot in SLOT_KEYS else slot
DEFAULT_SLOTS = ["head", "body", "hands", "deck"]
# Extra stats important enough for the status bar (shown there, not repeated in "Weitere Stats").
BADGE_EXTRAS = {"humanity", "menschlichkeit", "heat", "fahndung", "ram", "stamina", "ausdauer", "luck", "glueck", "glück"}

# Keys the view model understands; anything else that is a plain value or a
# flat dict is shown under "Weitere Stats" (extended rule sets).
PLAYER_KEYS = {
    "name", "archetype", "gender", "hp", "max_hp", "essence", "essenz", "max_essence", "credits",
    "xp", "edge", "max_edge", "armor", "stats", "attributes", "skills", "conditions", "cyberware",
    "inventory", "equipped", "equipment", "vehicles", "ip", "luck", "humanity", "max_humanity",
    "programs", "handle", "role", "role_rank", "death_saves",
}
STATE_KEYS = PLAYER_KEYS | {
    "player", "campaign", "paused", "character_created", "world_tick", "world_time", "datetime",
    "game_time", "date", "time", "location", "quests", "factions", "pending_events", "log_entries",
    "available_jobs", "discovered_sectors", "ruleset", "map",
}


# --------------------------------------------------------------------------
# State -> view model (one place that knows both save layouts)
# --------------------------------------------------------------------------
def _num(v, default=0):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v
    try:
        return float(str(v).replace("+", "").split("/")[0])
    except ValueError:
        return default


def view(st):
    p = st.get("player") if isinstance(st.get("player"), dict) else st
    loc = st.get("location")
    loc_name, danger, loc_notes = loc, None, None
    if isinstance(loc, dict):
        loc_name, danger, loc_notes = loc.get("name"), loc.get("danger_level"), loc.get("notes")

    quests = st.get("quests")
    qlist = []
    if isinstance(quests, list):
        qlist = [q if isinstance(q, dict) else {"title": str(q)} for q in quests]
    elif isinstance(quests, dict) and ("active" in quests or "target" in quests):
        qlist = [{"title": quests.get("active"), "notes": quests.get("target"), "status": "active"}]
        danger = danger or quests.get("danger")
    elif isinstance(quests, dict):
        qlist = [{"title": k, "notes": str(v)} for k, v in quests.items()]

    extras = {}
    for src, known in ((st, STATE_KEYS), (p, PLAYER_KEYS)):
        if src is st and src is p and known is PLAYER_KEYS:
            continue
        for k, v in src.items():
            if k not in known and not isinstance(v, list):
                extras[k] = v

    return {
        "name": p.get("name", "Runner"), "archetype": p.get("archetype") or p.get("role"),
        "hp": p.get("hp"), "max_hp": p.get("max_hp", p.get("hp")),
        "essence": p.get("essence", p.get("essenz")), "max_essence": p.get("max_essence"),
        "credits": p.get("credits"), "xp": p.get("xp"),
        "edge": p.get("edge"), "max_edge": p.get("max_edge"), "armor": p.get("armor"),
        "stats": p.get("stats") or p.get("attributes") or {},
        "skills": p.get("skills") or {}, "conditions": p.get("conditions") or [],
        "cyberware": p.get("cyberware") or [], "inventory": p.get("inventory") or [],
        "equipped": p.get("equipped") or p.get("equipment") or {},
        "vehicles": p.get("vehicles") or st.get("vehicles") or [],
        "location": loc_name, "danger": danger, "location_notes": loc_notes,
        "time": st.get("world_time") or st.get("datetime") or st.get("game_time") or st.get("date"),
        "tick": st.get("world_tick"), "paused": bool(st.get("paused")),
        "pending_events": st.get("pending_events") or [],
        "quests": qlist, "factions": st.get("factions") or {},
        "jobs": st.get("available_jobs") or [], "sectors": st.get("discovered_sectors") or [],
        "extras": extras,
        "ip": p.get("ip"), "luck": p.get("luck"), "humanity": p.get("humanity"),
        "max_humanity": p.get("max_humanity"), "programs": p.get("programs") or [],
        "role": p.get("role") or p.get("archetype"), "role_rank": p.get("role_rank"),
        "handle": p.get("handle"), "red": str(st.get("ruleset", "")).startswith("neon_ash_red"),
        "lite": st.get("ruleset") == "neon_ash_lite", "contacts": st.get("contacts") or {},
        "state": st,
    }


# --------------------------------------------------------------------------
# kai-ui node helpers (schema: Kai composeApp/.../ui/dynamicui/KaiUiNode.kt)
# --------------------------------------------------------------------------
def text(value, style=None, bold=None, color=None):
    n = {"type": "text", "value": str(value)}
    if style:
        n["style"] = style
    if bold:
        n["bold"] = True
    if color:
        n["color"] = color
    return n


# Kai puts a button's data into the model's next message: "Responded with: run: <command>, gm: <what to do with it>".
# Every button says all of it by itself, although the model types it again in every turn: buttons with a reminder but no
# command made Gemini write scene and HUD itself (2026-12-15: nothing saved, no voice, no picture). Nothing else is certain
# to help: the pasted soul may be an old one, Kai's own prompt after it wants "Responded with: …" answered with text or UI,
# and a chat that Kai loads again after a restart holds no tool call any more, only finished HUDs to imitate.
ENGINE = "python3 /root/rpg/engine.py "
HUD_CMD = "python3 /root/rpg/hud.py --tab "
STORY = "story turn: run it, do the steps it prints, answer ONLY with the kai-ui block turn.py prints, never your own"
MENU = "menu, no story turn: run it, answer ONLY with the kai-ui block it prints"
# Kai draws a HUD only from a block marked kai-ui. Marked json or without its fence it stays a wall of text (a weak
# substitute model did that on 2026-12-16, with Kai's own explanation of the format switched off).
FENCE = " The first line of your answer is ```kai-ui (never ```json), the last one is ```."
GM_BLOCK = "GM: answer ONLY with this kai-ui block, unchanged." + FENCE
GM_MENU = "GM: a menu, no story turn. Answer ONLY with this kai-ui block, unchanged." + FENCE
# Two forms go to engine.py as a whole; it prints the next screen itself.
# Typed text travels through a quoted heredoc: quotes, $ and backticks in a name or look stay text.
FORM_LANGUAGE = "run engine.py language <<'EOF' + this whole message + EOF; answer ONLY with the kai-ui block it prints"
FORM_CHARACTER = ("run engine.py create <<'EOF' + this whole message + EOF; "
                  "CREATED = first scene with turn.py; otherwise answer ONLY with the kai-ui block it prints")


def arg(value):
    """One shell argument for a button's run: command (item and place names can contain quotes or $)."""
    value = str(value)
    return f'"{value}"' if not re.search(r'["$`\\!\n]', value) else shlex.quote(value)


def button(label, variant, data, collect=None, enabled=True):
    action = {"type": "callback", "data": data}
    if collect:
        action["collectFrom"] = collect
    n = {"type": "button", "label": label, "action": action, "variant": variant}
    if not enabled:
        n["enabled"] = False
    return n


def act_button(label, variant="outlined", words=None, collect=None):
    """Starts a story turn: `engine.py act <words>` (default: what stands on the button, "" = the typed text)."""
    words = arg(label) if words is None else words
    return button(label, variant, {"run": f"{ENGINE}act {words}".strip(), "gm": STORY}, collect)


def menu_button(label, area, cmd="", variant="outlined", enabled=True):
    """No story turn: run the command, then show the HUD with this tab open."""
    return button(label, variant, {"run": (cmd + "; " if cmd else "") + HUD_CMD + area, "gm": MENU}, enabled=enabled)


def each_button(v, entries, cmd, area=None):
    """One button per entry = (button text, value for the command, …), each with its exact command. cmd = engine command
    without its value, area = a menu action that comes back to this tab, otherwise it starts a story turn."""
    after, gm = (f"; {HUD_CMD}{area}", MENU) if area else ("", STORY)
    return [{"type": "row", "children": [
        button(x[0], "outlined", {"run": f"{ENGINE}{cmd} {arg(x[1])}{after}", "gm": gm}) for x in entries[:v["most"]]]}] if entries else []


def picked(sid):
    """The story turn of a dropdown or text field: the choice follows in the message as "<sid>: <entry>";
    engine.py notices a <sid> that nobody filled in."""
    return STORY.replace("run it", f"put the chosen entry in for <{sid}> and run it")


def choices(v, sid, entries, label, cmd):
    """A story turn with one of several things: a few buttons, or one dropdown that is shorter than many buttons.
    entries = [(button text, value for the command, name in the dropdown)]."""
    if v["alone"] or len(entries) <= 2:
        return each_button(v, entries, cmd)
    names = list(dict.fromkeys(name for _, _, name in entries))[:60]
    return [{"type": "select", "id": sid, "options": names, "selected": names[0]},
            button(label, "tonal", {"run": f'{ENGINE}{cmd} "<{sid}>"', "gm": picked(sid)}, [sid])]


# Kai's own defaults (KaiUiRenderer.kt): left out, the screen stays the same.
DEFAULTS = {"button": ("variant", "filled"), "badge": ("color", "primary"), "alert": ("severity", "info"),
            "text": ("style", "body")}


def squeeze(n):
    """The shortest spelling Kai reads as the same screen (KaiUiNodeBuilders.kt): a plain string is a text,
    {"children": …} a column, {"data": …} a callback. The code here stays readable, the model types half."""
    if isinstance(n, list):
        return [squeeze(x) for x in n]
    if not isinstance(n, dict):
        return n
    kind = n.get("type")
    out = {k: squeeze(v) for k, v in n.items() if (k, v) != DEFAULTS.get(kind)}
    if kind in ("text", "column", "callback", "open_url"):
        del out["type"]
    if kind == "text" and len(out) == 1:
        return out["value"]
    if kind == "text" and len(out) == 2 and out.get("style") == "title":
        return {"title": out["value"]}
    return out


# Kai cuts a command's output at 15000 characters and the packed tool result (JSON: every quote counts
# twice) at 20000, both times IN THE MIDDLE. The model then holds half a HUD and invents the rest. So every
# HUD stays below that, with room for the lines of another command in the same call.
MAX_HUD, MAX_PACKED = 12500, 16000
# (entries per list, characters per note), the first that fits: for the tabs of every turn, for one area with --all
SIZES = [(6, 60), (4, 50), (2, 40)]
SIZES_ALL = [(60, 160), (25, 100), (10, 60), (5, 40)]


def utf16(s):
    """Length as Kai counts it (an emoji is two)."""
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def dump(hud):
    return json.dumps(squeeze(hud), ensure_ascii=False, separators=(",", ":"))


def fits(hud):
    raw = dump(hud)
    return utf16(raw) <= MAX_HUD and utf16(raw) + raw.count('"') + raw.count("\\") <= MAX_PACKED


def clip(s, n):
    s = str(s)
    return s if len(s) <= n else s[:max(1, n - 1)].rstrip() + "…"


def note(v, s):
    """A text of the save, shortened for the tabs. v["more"] = label of the button that leads to the whole area."""
    short = clip(s, v["chars"])
    if short != str(s):
        v["more"] = v["more"] or t("show_all")
    return short


def few(v, entries):
    """The newest entries that fit here."""
    entries = list(entries)
    if len(entries) > v["most"]:
        v["more"] = v["more"] or t("show_all")
    return entries[-v["most"]:]


def bullets(lines):
    return {"type": "list", "items": [text(x) for x in lines]}


def alert(message, title=None, severity="info"):
    n = {"type": "alert", "message": str(message), "severity": severity}
    if title:
        n["title"] = title
    return n


def badge(value, color="secondary"):
    return {"type": "badge", "value": value, "color": color}


def fmt(v):
    if isinstance(v, bool):
        return t("yes") if v else t("no")
    if isinstance(v, float):
        return f"{v:g}"
    if isinstance(v, dict):
        if "name" in v:
            return str(v["name"]) + (f" ({v['bonus']})" if v.get("bonus") else "")
        if "max" in v and ("cur" in v or "current" in v):
            return f"{v.get('cur', v.get('current'))}/{v['max']}"
        return ", ".join(f"{k}: {fmt(x)}" for k, x in v.items())
    if isinstance(v, list):
        return ", ".join(fmt(x) for x in v)
    return str(v)


def signed(v):
    n = _num(v, None)
    if n is None:
        return str(v)
    n = int(n) if n == int(n) else n
    return f"+{n}" if n > 0 else str(n)


def webui_running():
    try:
        with socket.create_connection(("127.0.0.1", rpgpaths.WEBUI_PORT), timeout=0.3):
            return True
    except OSError:
        return False


VISUALS_PATH = os.path.join(rpgpaths.SAVE_DIR, "visuals.json")
GENDER_WORDS = {"m": "man", "male": "man", "mann": "man", "w": "woman", "f": "woman", "female": "woman",
                "frau": "woman", "männlich": "man", "maennlich": "man", "weiblich": "woman",
                "d": "androgynous person", "n": "androgynous person"}


def subject_key(name):
    """Key for pictures. Letters of every script count, or all Cyrillic/Chinese names would share one face."""
    return re.sub(r"[\W_]+", "_", str(name).strip().lower()).strip("_") or "unknown"


def load_visuals():
    vis = rpgpaths.load_json(VISUALS_PATH, {}) or {}
    vis.setdefault("characters", {})
    vis.setdefault("locations", {})
    return vis


def remember_looks(looks, place_look, st):
    """--look "Name=description" / --place-look "description" -> visuals.json (kept forever)."""
    if not looks and not place_look:
        return
    vis = load_visuals()
    for spec in looks:
        if "=" in spec:
            name, desc = spec.split("=", 1)
            if name.strip() and desc.strip():
                vis["characters"].setdefault(subject_key(name), {})
                vis["characters"][subject_key(name)].update(name=name.strip(), look=desc.strip())
    if place_look and place_look.strip():
        loc = st.get("location") if isinstance(st.get("location"), dict) else {"name": st.get("location")}
        key = subject_key(str(loc.get("node") or loc.get("name") or "ort"))
        vis["locations"].setdefault(key, {})["look"] = place_look.strip()
    rpgpaths.save_json(VISUALS_PATH, vis)


def images_wanted():
    sett = rpgpaths.load_json(rpgpaths.SETTINGS_PATH, {}) or {}
    return bool(sett.get("images_enabled")) and sett.get("image_engine", "pollinations") != "off"


def request_visuals(items):
    """Register pictures with the WebUI -> ({key: url}, error|None). Returns at once; the
    server paints in the background, one at a time, each subject only once."""
    if not items or not images_wanted():
        return {}, None
    if not webui_running():
        return {}, t("img_no_webui")
    import urllib.error
    import urllib.request
    req = urllib.request.Request(f"{rpgpaths.WEBUI_URL}api/visuals", data=json.dumps({"items": items}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read()).get("urls", {}), None
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("detail")
        except ValueError:
            detail = f"HTTP {e.code}"
        return {}, t("img_skipped", detail=detail)
    except (OSError, ValueError) as e:
        return {}, t("img_skipped", detail=e)


def location_item(st):
    loc = st.get("location") if isinstance(st.get("location"), dict) else {"name": st.get("location")}
    if not loc.get("name"):
        return None
    key = subject_key(str(loc.get("node") or loc["name"]))
    look = load_visuals()["locations"].get(key, {}).get("look")
    if not look:
        m = st.get("map") if isinstance(st.get("map"), dict) else {}
        nodes = m.get("nodes") if isinstance(m.get("nodes"), list) else []
        node = next((n for n in nodes if isinstance(n, dict) and n.get("id") == loc.get("node")), {})
        notes = loc.get("notes")
        notes = ", ".join(map(str, notes)) if isinstance(notes, list) else notes
        look = ", ".join(str(x) for x in (str(loc["name"]).split(" – ")[0], node.get("type"), notes) if x)
    return {"kind": "location", "key": "loc:" + key, "prompt": look}


GENDER_HINT = re.compile(r"\b(man|woman|male|female|guy|girl|boy|lady|gentleman|androgynous|"
                         r"mann|frau|männlich|weiblich|junge|mädchen)\b", re.I)


GENDER_LEAD = {"man": "a man, masculine face, male", "woman": "a woman, feminine face, female"}


def known_gender(key, name, tag_parts, player=None):
    """Gender for a portrait: the player's own choice, then the speaker tag, then the voice registry (characters.json)."""
    g = str(player.get("gender") or "") if player else ""
    if not g and len(tag_parts) > 1:
        g = tag_parts[1].strip()
    if not g:
        reg = rpgpaths.load_json(os.path.join(rpgpaths.SAVE_DIR, "characters.json"), {}) or {}
        rec = reg.get(key) or next((r for r in reg.values() if isinstance(r, dict)
                                    and subject_key(str(r.get("name", ""))) == key), {})
        g = str((rec or {}).get("gender", ""))
    return GENDER_WORDS.get(g.lower())


def portrait_item(name, tag_parts, player=None):
    key = subject_key(name)
    vis = load_visuals()["characters"].get(key, {})
    look = vis.get("look") or (player or {}).get("look")
    gender = known_gender(key, name, tag_parts, player)
    if not look:
        style = tag_parts[2].strip() if len(tag_parts) > 2 else ""
        look = ", ".join(x for x in (GENDER_LEAD.get(gender, gender or "person"), style) if x)
    elif gender in GENDER_LEAD:
        # Free picture models drift to androgynous/female faces in neon styles, even with "male" in the
        # middle of the prompt. The gender must lead, stated plainly and with the face it implies.
        look = f"{GENDER_LEAD[gender]}, {look}"
    elif gender and not GENDER_HINT.search(look):
        look = f"{gender}, {look}"
    return {"kind": "portrait", "key": "char:" + key, "prompt": look}


# --------------------------------------------------------------------------
# HUD sections
# --------------------------------------------------------------------------
def status_card(v):
    badges = []
    if v["hp"] is not None:
        low = _num(v["hp"]) <= max(3, _num(v["max_hp"]) // 3) if not v["red"] else _num(v["hp"]) <= _num(v["max_hp"]) / 2
        badges.append(badge(f"HP {v['hp']}/{v['max_hp']}", "error" if low else "primary"))
    armor = v["armor"]
    if isinstance(armor, dict):
        sp = lambda loc: _num((armor.get(loc) or {}).get("sp", 0)) if isinstance(armor.get(loc), dict) else 0
        badges.append(badge(f"SP {sp('head'):g}/{sp('body'):g}"))
    if v["luck"] is not None:
        badges.append(badge(t("badge_luck", v=fmt(v["luck"])), "primary"))
    if v["humanity"] is not None:
        badges.append(badge(t("badge_humanity", v=v["humanity"]), "error" if _num(v["humanity"]) < 20 else "secondary"))
    if v["essence"] is not None:
        badges.append(badge(t("badge_essence", v=fmt(v["essence"]))))
    if v["credits"] is not None:
        badges.append(badge(f"{v['credits']} Cr"))
    if v["ip"] is not None:
        badges.append(badge(f"IP {v['ip']}", "primary"))
    if v["xp"] is not None:
        badges.append(badge(f"XP {v['xp']}", "primary"))
    if v["edge"] is not None:
        badges.append(badge(f"Edge {v['edge']}/{v['max_edge']}" if v["max_edge"] is not None else f"Edge {v['edge']}", "primary"))
    if not isinstance(armor, dict) and armor and _num(armor) > 0:
        badges.append(badge(t("badge_armor", v=armor)))
    for k, val in v["extras"].items():
        if k.lower() in BADGE_EXTRAS:
            badges.append(badge(f"{k.capitalize()} {fmt(val)}"))
    if v["paused"]:
        badges.append(badge(t("badge_paused"), "error"))
    who = v["name"] + (f" „{v['handle']}“" if v["handle"] and v["handle"] != v["name"] else "")
    role = v["archetype"] + (f" {v['role_rank']}" if v["role_rank"] else "") if v["archetype"] else None
    line = " • ".join(str(x) for x in (
        f"{who} ({role})" if role else who,
        v["location"], v["time"] or (t("tick", n=v["tick"]) if v["tick"] is not None else None),
    ) if x)
    return {"type": "card", "children": [{"type": "row", "children": badges}, text(line, "caption", color="secondary")] + (
        [text(t("conditions", list=clip(fmt(v["conditions"]), 200)), "caption", color="error")] if v["conditions"] else [])}


def vn_blocks(narration, v, urls):
    """Visual-novel view of a tagged scene: narrator text plain, every spoken line
    as a card with the speaker's portrait (player right, NPCs alternate left/right)."""
    out, sides = [], {}
    player_key = subject_key(v["name"])
    for tag, body in scene_tags.parse_segments(narration):
        parts = tag.split("|")
        name = parts[0].strip()
        if name.lower() in NARRATOR_TAGS:
            # who speaks stays visible (the WebUI voices this part as the narrator); control parts never are
            out.append(text(t("narrator") + ": " + body, "body"))
            continue
        key = subject_key(name)
        if key not in sides:
            npcs = sum(1 for k in sides if k != player_key)
            sides[key] = "right" if key == player_key else ("left" if npcs % 2 == 0 else "right")
        avatar = {"type": "avatar", "name": name, "size": 64}
        if urls.get("char:" + key):
            avatar["imageUrl"] = urls["char:" + key]
        if sides[key] == "right":  # left is where a card puts it anyway
            avatar = {"type": "box", "contentAlignment": "center_end", "children": [avatar]}
        out.append({"type": "card", "children": [avatar, {"type": "quote", "text": body, "source": name}]})
    return out


def scene_visual_items(st, v, narration):
    items = []
    loc = location_item(st)
    if loc:
        items.append(loc)
    seen = set()
    for tag, _ in scene_tags.parse_segments(narration or ""):
        parts = tag.split("|")
        name = parts[0].strip()
        if name.lower() in NARRATOR_TAGS or subject_key(name) in seen:
            continue
        seen.add(subject_key(name))
        items.append(portrait_item(name, parts, st.get("player") if subject_key(name) == subject_key(v["name"]) else None))
    # the player's portrait is painted as soon as pictures are on (character tab), not only when they speak
    if st.get("character_created", True) and isinstance(st.get("player"), dict) and subject_key(v["name"]) not in seen:
        items.append(portrait_item(v["name"], [v["name"]], st["player"]))
    return items


MAX_ROLLS = 4


def roll_cards(rolls):
    """The dice of this scene as engine.py rolled them: what was tested, how the number came about, what came out."""
    cards = []
    for r in rolls or []:
        if "hit" in r:
            if cards:
                cards[-1]["message"] += " · " + t("roll_hit", weapon=r["hit"] or t("roll_fists"), n=r["damage"])
            continue
        ok, dv = r.get("ok"), r.get("dv")
        plus = [(t("stat_" + r["stat"]), r["attr"]), (t("roll_skill"), r["level"]), (clip(r["gear"][1], 40), r["gear"][0]),
                (t("roll_hurt"), r["hurt"]), (t("roll_mod"), r["mod"])]
        name = t("stat_" + r["on"]) if r["on"] == r["stat"] else t("skill_" + r["on"])
        result = t({"crit": "roll_crit", "fumble": "roll_fumble"}.get(r.get("crit"), "roll_ok" if ok else "roll_open" if ok is None else "roll_fail"))
        line = " ".join([t("roll_dice", a=r["dice"][0], b=r["dice"][1])] + [f"{signed(n)} {what}" for what, n in plus if n])
        cards.append(alert(f"{line} = {r['total']}" + (" · " + t("roll_dv", dv=dv) if dv is not None else ""),
                           f"🎲 {name}: {result}", "success" if ok else "info" if ok is None else "error"))
    return cards[-MAX_ROLLS:]


def tab_action(v, scene, actions, narration, image=None, urls=None, rolls=()):
    urls = urls or {}
    try:
        ch = roll_cards(rolls)
    except Exception:  # an odd entry costs the dice, never the scene
        ch = []
    backdrop = next((u for k, u in urls.items() if k.startswith("loc:")), None)
    if backdrop:
        ch.append({"type": "image", "url": backdrop, "aspectRatio": 1.5})
    if image:
        ch.append(image)
    if narration:
        ch.extend(vn_blocks(narration, v, urls))
    if scene:
        ch.append(text(scene, "body", bold=bool(narration)))
    for i, a in enumerate(actions):
        label = str(a.get("label") or a.get("event") or "?") if isinstance(a, dict) else str(a)
        ch.append(act_button(label, "filled" if i == 0 else "tonal" if i == 1 else "outlined", "--pick " + arg(label)))
    ch.append({"type": "text_input", "id": "free_action", "label": t("free_action"),
               "placeholder": t("free_action_hint", name=v["name"])})
    ch.append(act_button(t("do_it"), "filled", "", ["free_action"]))
    return ch


def tab_character(v, urls=None):
    ch = []
    portrait = (urls or {}).get("char:" + subject_key(v["name"]))
    who = " · ".join(str(x) for x in (v["handle"] if v["handle"] != v["name"] else None, v["role"]) if x)
    avatar = {"type": "avatar", "name": v["name"], "size": 72}
    if portrait:
        avatar["imageUrl"] = portrait
    ch.append({"type": "row", "children": [avatar, {"type": "column", "children": [
        text(v["name"], "title")] + ([text(who, "caption")] if who else [])}]})
    if v["lite"]:
        return ch + lite_character(v)
    if v["stats"]:
        ch.append({"type": "table", "headers": [t("h_stat"), t("h_value")],
                   "rows": [[k, str(x) if v["red"] else signed(x)] for k, x in v["stats"].items()]})
    ch.append(text(t("skills"), "title"))
    ch.append({"type": "list", "items": [text(f"{k}: {signed(x)}") for k, x in v["skills"].items()]
               or [text(t("no_skills"))]})
    if v["humanity"] is not None:
        ch.append(text(t("humanity_line", cur=v["humanity"], max=v["max_humanity"] or "?",
                         emp=int(_num(v["humanity"]) // 10)), "caption",
                       color="error" if _num(v["humanity"]) < 20 else "secondary"))
    extra_rows = []
    for k, val in v["extras"].items():
        if k.lower() in BADGE_EXTRAS:
            continue
        if isinstance(val, dict):
            ch.append(text(k.replace("_", " ").title(), "title"))
            ch.append({"type": "table", "headers": [t("h_stat"), t("h_value")],
                       "rows": [[kk, fmt(vv)] for kk, vv in val.items()]})
        else:
            extra_rows.append([k.replace("_", " "), fmt(val)])
    if extra_rows:
        ch.append(text(t("more_stats"), "title"))
        ch.append({"type": "table", "headers": [t("h_stat"), t("h_value")], "rows": extra_rows})
    points, label, need = (v["ip"], "IP", 20) if v["ip"] is not None else (v["xp"], "XP", 3)
    if points is not None and _num(points) >= need:
        ch.append(act_button(t("invest", label=label, points=points), "tonal"))
    elif points is not None:
        ch.append(text(t("next_upgrade", label=label, points=points, need=need), "caption", color="secondary"))
    return ch


def lite_character(v):
    """Neon Ash Lite: 5 attributes, 10 skills with the value you roll, upgrades."""
    import engine
    stats, p = v["stats"], v["state"].get("player") or {}
    ch = [text(" · ".join(f"{t('stat_' + k)} {signed(stats.get(k, 0))}" for k in engine.STATS))]
    rows, ups = [], []
    xp = int(_num(v["xp"]) or 0)
    for sid, info in engine.load_skills().items():
        name, lvl = engine.skill_label(sid), int(_num(v["skills"].get(sid, 0)))
        rows.append([f"{name} {lvl}", signed(int(_num(stats.get(info["stat"], 0))) + lvl + engine.gear_bonus(p, sid)[0])])
        if lvl < engine.SKILL_MAX and xp > lvl:
            ups.append((t("upgrade_to", skill=name, lvl=lvl + 1, cost=lvl + 1), sid))
    ch.append({"type": "table", "headers": [f"{t('h_skill')} ({t('h_level')})", t("h_roll")], "rows": rows})
    ch.append(text(t("sheet_hint"), "caption", color="secondary"))
    if v["alone"]:
        return ch + each_button(v, ups, "upgrade", "character")
    if ups:  # seldom needed: in the tab only the way there
        v["more"] = f"{t('upgrade')} ({xp} XP)"
    return ch


def item_info(item):
    """-> (name, line for the player, what the engine can do with it: use | equip | other)."""
    if isinstance(item, dict):
        name = item.get("name", t("item"))
        itype = item.get("type", "gear")
        effect = item.get("effect") or item.get("desc") or item.get("damage") or (
            f"+{item['heal']} HP" if item.get("heal") else "") or (t("badge_armor", v=item["armor"]) if item.get("armor") else "")
        if isinstance(effect, dict):
            effect = fmt(effect)
        price = item.get("value", item.get("price"))
        details = " • ".join(str(x) for x in (effect, f"{price} Cr" if price is not None else None) if x)
        qty = f"{item['qty']}x " if item.get("qty") else ""
        desc = f"{qty}{name}" + (f" ({details})" if details else "")
        slot = item.get("slot")
    else:
        name, desc = str(item).split(" (")[0], str(item)
        itype, slot = ("consumable" if "stim" in str(item).lower() else "gear"), None
    return name, desc, "use" if itype == "consumable" else "equip" if slot or itype in ("weapon", "armor") else "other"


def tab_inventory(v):
    eq = v["equipped"]
    slots = list(dict.fromkeys((DEFAULT_SLOTS if "body" in eq or not eq else []) + list(eq)))
    items = [item_info(it) for it in v["inventory"]]
    ch = [text(t("equipped_slots"), "title"),
          bullets(f"{slot_label(s)}: {fmt(eq[s]) if eq.get(s) else t('empty_slot')}" for s in slots),
          text(t("backpack"), "title"),
          bullets(note(v, line) for _, line, _ in few(v, items)) if items else text(t("backpack_empty"), "caption")]
    worn = {str(x.get("name")) if isinstance(x, dict) else str(x) for x in eq.values() if x}
    use, wear = ([(f"{label}: {n}", n, n) for n in dict.fromkeys(str(n) for n, _, k in items[::-1] if k == kind)
                  if n not in worn] for kind, label in (("use", t("use")), ("equip", t("equip"))))  # newest first
    ch += choices(v, "inv_use", use, t("use"), "act --use")
    if v["alone"]:
        ch += each_button(v, wear, "equip", "inventory")
    elif wear:  # seldom needed: in the tab only the way there
        v["more"] = " · ".join(x for x in (v["more"], t("equip")) if x)
    if v["essence"] is not None:
        ess = t("essence_paren", v=fmt(v["essence"]) + (f" / {fmt(v['max_essence'])}" if v["max_essence"] else ""))
    elif v["humanity"] is not None:
        ess = t("humanity_paren", v=v["humanity"])
    else:
        ess = ""
    cyber = []
    for c in v["cyberware"]:
        if isinstance(c, dict) and ("essence_cost" in c or "humanity_cost" in c):
            cost = t("essence_cost", v=c["essence_cost"]) if "essence_cost" in c else t("humanity_cost", v=c.get("humanity_cost", 0))
            cyber.append(text(f"{c.get('name')} ({cost} | {c.get('effect', '')})"))
        elif isinstance(c, dict):
            cyber.append(text(f"{c.get('name')}" + (f" – {c['effect']}" if c.get("effect") else "")))
        else:
            cyber.append(text(str(c)))
    if cyber or ess:
        ch += [text(t("cyberware") + ess, "title"), {"type": "list", "items": cyber or [text(t("no_cyberware"))]}]
    if isinstance(v["armor"], dict):
        rows = [[slot_label(loc), a.get("name", "?"), f"{a.get('sp', 0)}/{a.get('max_sp', a.get('sp', 0))}"]
                for loc, a in v["armor"].items() if isinstance(a, dict)]
        if rows:
            ch.append(text(t("armor_title"), "title"))
            ch.append({"type": "table", "headers": [t("h_location"), t("h_armor"), "SP"], "rows": rows})
    if v["programs"]:
        ch.append(text(t("programs"), "title"))
        ch.append({"type": "list", "items": [text(fmt(x)) for x in v["programs"]]})
    if v["vehicles"]:
        ch.append(text(t("vehicles", list=fmt(v["vehicles"])), "caption"))
    return ch


CLOSED = {"completed": "✅", "done": "✅", "erledigt": "✅", "failed": "❌"}


def tab_quests(v):
    title = lambda q: note(v, q.get("title") or q.get("name") or t("quest"))  # noqa: E731
    mark = lambda q: CLOSED.get(str(q.get("status", "")).lower())  # noqa: E731
    ch = [alert(note(v, q.get("notes") or q.get("desc") or q.get("target") or ""), title(q))
          for q in few(v, (q for q in v["quests"] if not mark(q)))] or [text(t("no_quests"))]
    for job in few(v, v["jobs"]):
        job = job if isinstance(job, dict) else {"title": job}
        name = str(job.get("title", t("quest")))
        ch.append({"type": "card", "children": [text(name, bold=True), text(note(v, job.get("notes", "")), "caption"),
                                                act_button(t("accept"), "tonal", arg(f'{t("accept")}: {name}'))]})
    closed = [q for q in v["quests"] if mark(q)]
    if closed and v["alone"]:
        ch.append(text(" · ".join(f"{mark(q)} {title(q)}" for q in few(v, closed)[::-1]), "caption"))
    elif closed:
        marks = [mark(q) for q in closed]
        ch.append(text(" · ".join(f"{m} {marks.count(m)}" for m in dict.fromkeys(marks)), "caption"))
        v["more"] = t("show_all")
    if v["contacts"]:
        ch += [text(t("contacts"), "title"), bullets(note(v, f"{k}: {fmt(x)}") for k, x in few(v, v["contacts"].items()))]
    factions = " · ".join(f"{k.replace('_', ' ')} {signed(x)}" for k, x in v["factions"].items() if _num(x, 1))
    info = [t("danger", v=v["danger"] if "/" in str(v["danger"]) else f"{v['danger']}/5") if v["danger"] is not None else None,
            t("factions", v=factions) if factions else None]
    return ch + [text(x, "caption", color="secondary") for x in info if x]


def tab_map(v):
    st = v["state"]
    cost = 1 if v["vehicles"] else 2
    info = text(t("travel_info", mode=t("by_vehicle") if cost == 1 else t("on_foot"), cost=cost), "caption")
    ch = [text(note(v, fmt(v["location_notes"])))] if v["location_notes"] else []
    if not mapview.has_map(st):  # worlds without a map: the sectors found so far, or any name
        sectors = [(str(s),) * 3 for s in few(v, v["sectors"]) if s != v["location"]]
        return ch + [info] + choices(v, "travel_to", sectors, t("travel"), "act --travel") + ([] if sectors else [
            {"type": "text_input", "id": "travel_to", "placeholder": t("travel_target")},
            button(t("travel"), "tonal", {"run": ENGINE + 'act --travel "<travel_to>"', "gm": picked("travel_to")},
                   ["travel_to"])])
    nodes, _, here = mapview.map_data(st)
    if webui_running():
        ch.append({"type": "image", "url": f"{rpgpaths.WEBUI_URL}map.svg?v={mapview.version(st)}",
                   "height": 300, "aspectRatio": round(mapview.W / mapview.H, 2)})
    else:  # no picture: the places as a list, the emoji map on demand (as long as ten buttons)
        cells, legend = mapview.grid(st)
        if v["alone"]:
            ch.append({"type": "table", "headers": [chr(65 + i) for i in range(mapview.GRID_COLS)], "rows": cells})
        ch.append(bullets(few(v, legend[::-1])[::-1]))  # the first ones: where the player is, then what is known
        v["more"] = v["more"] or t("show_all")
    between = mapview.position(st)[1]
    short = [str(n["name"]).split(" – ")[0] for n in nodes]
    targets = []
    for n in nodes:
        path = mapview.route(st, list(between) if between else [here], n["id"]) if n.get("discovered") and n["id"] != here else None
        if path:
            legs = len(path) - 1
            ticks = legs * cost + (max(1, cost // 2) if between else 0)
            name = str(n["name"]).split(" – ")[0]  # as on the map, unless two places share it
            targets.append((ticks, t("travel_button", name=name if short.count(name) == 1 else n["name"], ticks=ticks), n["id"]))
    ch.append(info if targets else text(t("no_route"), "caption"))
    return ch + choices(v, "travel_to", [(label, nid, label) for _, label, nid in sorted(targets)], t("travel"), "act --travel")


def area_key(tab):
    key = re.sub(r"\W", "", (tab or "").lower())
    key = TAB_ALIASES.get(key, key)
    return key if key in TAB_KEYS else "action"


def tab_settings(v):
    """⚙️ On demand only: pause, WebUI, language. All other settings live in the WebUI."""
    sett = rpgpaths.load_json(rpgpaths.SETTINGS_PATH, {}) or {}
    running = webui_running()
    lang = i18n.current() or i18n.DEFAULT
    onoff = lambda x: t("on") if x else t("off")  # noqa: E731
    return [
        alert(t("webui_running", url=rpgpaths.WEBUI_URL) if running else t("webui_stopped"),
              t("webui_title", state="online" if running else "offline"), "success" if running else "warning"),
        text(t("voice_status", state=onoff(sett.get("audio_enabled")), engine=sett.get("tts_engine", "gemini")), "caption"),
        text(t("image_status", state=onoff(sett.get("images_enabled")))
             + (t("engine_suffix", engine=sett.get("image_engine", "pollinations")) if sett.get("images_enabled") else ""),
             "caption"),
        {"type": "row", "children": [
            {"type": "button", "label": t("open_webui"), "variant": "filled",
             "action": {"type": "open_url", "url": rpgpaths.WEBUI_URL}},
            menu_button(t("start_webui"), "settings", "bash /root/rpg/start_webui.sh", enabled=not running),
            menu_button(t("restart_webui"), "settings", "bash /root/rpg/start_webui.sh restart", enabled=running),
            menu_button(t("stop_webui"), "settings", "bash /root/rpg/start_webui.sh stop", "text", enabled=running),
        ]},
        text(t("webui_hint"), "caption"),
        {"type": "divider"},
        menu_button(t("resume") if v["paused"] else t("pause"), "settings", ENGINE + "toggle"),
        {"type": "divider"},
        text(t("language_line", name=i18n.name(lang)), "body"),
        text(t("change_language"), "caption"),
        {"type": "row", "children": [button(n, "outlined", {"run": f"{ENGINE}language {c}", "gm": MENU})
                                     for c, n in i18n.available().items() if c != lang]},
    ]


# --------------------------------------------------------------------------
def scene_warning(narration):
    """Tell the GM (stderr, the player never sees it) when the scene text is missing or stale:
    then the HUD shows the last story again and the WebUI has nothing new to voice."""
    msg = None
    if not (narration or "").strip():
        msg = ("no new scene, the last one is shown again (fine for a menu). A new scene goes through turn.py, "
               "otherwise nothing is voiced. Still answer with this HUD.")
    else:
        last = rpgpaths.load_dict(rpgpaths.LATEST_SCENE_PATH)
        if last.get("text") and scene_tags.normalize_scene(narration) == last["text"]:
            msg = ("same scene text as before, not voiced again (fine if you only re-created the HUD). "
                   "Next turn, pass the NEW scene to turn.py. Still answer with this HUD.")
    if msg:
        print("GM NOTE: " + msg, file=sys.stderr)
    return msg and ("stale" if msg.startswith("same scene text") else "missing")


def write_latest_scene(narration, v, actions=(), focus="", did=()):
    tagged = scene_tags.normalize_scene(narration)
    if not tagged:
        return None
    turn, last = rpgpaths.load_dict(rpgpaths.OPEN_TURN_PATH), rpgpaths.load_dict(rpgpaths.LATEST_SCENE_PATH)
    scene = {
        "id": f"{int(time.time() * 1000)}",
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "tick": v["tick"], "location": v["location"],
        "speakers": scene_tags.speakers(tagged), "text": tagged,
        "actions": list(actions), "focus": focus,  # to show the scene again after a menu
        "did": list(did),  # what its DO line changed: a repeated turn.py must not do it twice
        "after": str((turn.get("action") if turn else last.get("after")) or ""),  # what led to it (no turn = a correction)
        "app": rpgpaths.app_run(),  # the WebUI notices when Kai was restarted since then
        # what was rolled for it: shown in the HUD, not part of the text and so never voiced
        "rolls": (turn.get("rolls") if turn else (last.get("rolls") or []) + (last.get("late_rolls") or [])) or [],
    }
    os.makedirs(rpgpaths.SAVE_DIR, exist_ok=True)
    rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, scene)
    try:
        os.remove(rpgpaths.OPEN_TURN_PATH)  # the player's action has its scene
    except OSError:
        pass
    return scene


MAX_EVENTS = 5


def build_hud(st, scene="", actions=None, narration="", alerts=(), tab=None, image=None, urls=None,
              size=SIZES[0], alone=False, rolls=()):
    """Status and alerts, below them all tabs (or `alone`: one area with the way back to the story)."""
    v, area = view(st), area_key(tab)
    v["alone"], (v["most"], v["chars"]) = alone, size
    build = {"action": lambda v: tab_action(v, scene, actions or [], narration, image, urls, rolls),
             "character": lambda v: tab_character(v, urls), "inventory": tab_inventory, "quests": tab_quests,
             "map": tab_map, "settings": tab_settings}

    def content(name):
        v["more"] = None
        try:
            ch = build[name](v)
        except Exception as e:  # an odd value in the save may cost the player one tab, never the turn
            if name == "action":
                raise
            return [alert(t("tab_error", err=f"{type(e).__name__}: {e}"), severity="warning")]
        if v["more"] and not alone:
            ch.append(menu_button(v["more"], name + " --all", variant="text"))
        return ch

    root = [status_card(v)]
    events = v["pending_events"]  # days without playing can pile up dozens; `engine.py act` hands over all
    if len(events) > MAX_EVENTS:
        root.append(text(t("more_entries", n=len(events) - MAX_EVENTS), "caption", color="secondary"))
    root += [alert(clip(fmt(ev), 300), t("bg_event"), "warning") for ev in events[-MAX_EVENTS:]]
    root += [{**a, "message": clip(a.get("message", ""), 500)} for a in alerts]
    if alone:
        root += [text(t("tab_" + area), "headline"), *content(area), {"type": "divider"},
                 menu_button(t("back_to_scene"), "action", variant="filled")]
    else:
        tabs = {"type": "tabs", "tabs": [{"label": t("tab_" + k), "children": content(k)} for k in LOCAL_TABS]}
        if area != "action":
            tabs["selectedIndex"] = LOCAL_TABS.index(area)
        root += [tabs, menu_button(t("tab_settings"), "settings", variant="text")]
    return {"type": "column", "children": root}


def fitted_hud(st, scene="", actions=None, narration="", alerts=(), tab=None, image=None, urls=None, alone=False, rolls=()):
    """The fullest HUD Kai can hand to the model in one piece."""
    for size in SIZES_ALL if alone else SIZES:
        hud = build_hud(st, scene, actions, narration, alerts, tab, image, urls, size, alone, rolls)
        if fits(hud):
            return hud
    keep = min(len(narration or ""), MAX_HUD)
    while not alone and keep > 200:  # a very long scene: the end is missing on screen, the WebUI still voices all of it
        keep = keep * 4 // 5
        shown = (narration[:keep].rsplit(None, 1) or [""])[0] + " …"  # never inside a word or tag
        hud = build_hud(st, scene, actions, shown, alerts, tab, image, urls, SIZES[-1], rolls=rolls)
        if fits(hud):
            print("GM NOTE: the scene was too long for one screen, its end is cut off there. Keep scenes to "
                  "2-3 short paragraphs. Still answer with this HUD.", file=sys.stderr)
            return hud
    return fallback_hud([status_card(view(st))] + list(alerts)[-3:], clip(scene or narration, 3000), actions)


def parse_alert(spec):
    parts = [p.strip() for p in spec.split("|")]
    if len(parts) == 1:
        return alert(parts[0])
    sev = parts[2] if len(parts) > 2 and parts[2] in ("info", "success", "warning", "error") else "info"
    return alert(parts[1], parts[0], sev)


NO_CHARACTER_NOTE = ("GM NOTE: there is NO character yet, so the scene was not used. Answer ONLY with the kai-ui "
                     "block below; its button tells you what to run next.")


def no_character(st):
    """A save whose character form was never completed."""
    return isinstance(st, dict) and not rpgpaths.has_character(st)


def main(argv=None):
    p = argparse.ArgumentParser(description="Kai RPG HUD generator")
    p.add_argument("--scene", default="")
    p.add_argument("--actions", default="[]")
    p.add_argument("--narration", default="")
    p.add_argument("--narration-file", default="")
    p.add_argument("--alert", action="append", default=[])
    p.add_argument("--tab", default=None)
    p.add_argument("--all", action="store_true", help="only the area named by --tab, with its complete lists")
    p.add_argument("--interactive", action="store_true", help=argparse.SUPPRESS)  # old souls: ignored
    p.add_argument("--image", default="", help="extra scene picture (short English description)")
    p.add_argument("--look", action="append", default=[], help='"Name=English appearance" (portrait, saved once)')
    p.add_argument("--place-look", default="", help="English description of the current place (backdrop, saved once)")
    p.add_argument("--did", action="append", default=[], help=argparse.SUPPRESS)  # turn.py: changes of its DO line
    p.add_argument("--check", action="store_true")
    p.add_argument("--create", action="store_true", help="character-creation form")
    a = p.parse_args(argv)
    if a.create:
        try:
            savecheck.check()  # repair a gutted save before showing the form
        except Exception:
            pass
        st0 = rpgpaths.load_json(rpgpaths.STATE_PATH, {}) or {}
        if no_character(st0):
            return emit(creation_form(), a.check)
        # A character exists: never offer the form (submitting it would overwrite the running game).
        who = (st0.get("player") or {}).get("name", "?") if isinstance(st0.get("player"), dict) else "?"
        print(f"GM NOTE: character {who} already exists, the game is running. No character creation: "
              "continue the story with a normal turn (turn.py with the new scene). New game only if the "
              "player asks: engine.py newgame.", file=sys.stderr)
        a.create = False

    try:
        guard_findings = guard.check()
    except Exception as e:  # the guard must never break the HUD
        guard_findings = [f"guard error: {e}"]

    try:
        st, save_msgs = savecheck.check()
    except Exception as e:  # the save guard must never break the HUD either
        st, save_msgs = rpgpaths.load_json(rpgpaths.STATE_PATH), [t("save_check_failed", err=e)]
    try:
        actions = json.loads(a.actions) if a.actions.strip() else []
        if not isinstance(actions, list):
            raise ValueError("--actions must be a JSON list")
    except ValueError as e:
        print(f"ERROR in --actions: {e}", file=sys.stderr)
        actions = []

    if no_character(st):  # no turn without a character: the HUD would show an empty sheet (all zeros)
        print(NO_CHARACTER_NOTE, file=sys.stderr)
        form = creation_form()  # a repaired save or restored code is reported here too
        form["children"][1:1] = [alert(m, t("save_guard"), "warning") for m in save_msgs] + (
            [alert(t("code_changed", list="; ".join(guard_findings)), t("code_guard"), "error")] if guard_findings else [])
        return emit(form, a.check)

    alerts = [parse_alert(x) for x in a.alert]
    alerts += [alert(m, t("save_guard"), "warning") for m in save_msgs]
    if not isinstance(st, dict):
        alerts.append(alert(t("no_save", path=rpgpaths.STATE_PATH, root=rpgpaths.RPG_ROOT), t("no_save_title"), "error"))
        return emit(fallback_hud(alerts, a.scene), a.check)

    narration, fresh = a.narration, bool(a.narration or a.narration_file or a.scene or actions)
    area = "action" if fresh else area_key(a.tab)  # a new scene is always shown
    alone = area not in LOCAL_TABS or a.all and area != "action"
    try:
        if a.narration_file:
            if a.narration_file == "-":
                narration = rpgpaths.read_stdin()
            else:
                with open(a.narration_file, encoding="utf-8") as f:
                    narration = f.read()
        # Only a note to the GM: re-creating the HUD in the same turn (tab, pause, WebUI start) legitimately
        # repeats or leaves out the scene, so this must never block the answer.
        problem = None if a.check or a.tab and not fresh else scene_warning(narration)
        if narration and problem != "stale":  # never re-send an old scene to the WebUI (it would be voiced again)
            write_latest_scene(narration, view(st), actions, a.scene, a.did)
        elif not narration and not alone:
            last = rpgpaths.load_dict(rpgpaths.LATEST_SCENE_PATH)
            narration = str(last.get("text") or "")
            if not actions and isinstance(last.get("actions"), list):
                actions = last["actions"]
            a.scene = a.scene or str(last.get("focus") or "")
    except Exception as e:  # missing scene file etc.: show it, keep the HUD
        alerts.append(alert(t("scene_error", err=f"{type(e).__name__}: {e}"), t("scene"), "warning"))

    urls, image, image_err = {}, None, None
    try:
        remember_looks(a.look, a.place_look, st)
        items = scene_visual_items(st, view(st), narration)
        if a.image.strip():
            items.append({"kind": "scene", "key": a.image.strip()[:600], "prompt": a.image.strip()})
        urls, image_err = request_visuals(items)
        if a.image.strip() and urls.get(a.image.strip()[:600]):
            image = {"type": "image", "url": urls[a.image.strip()[:600]], "alt": a.image.strip()[:120], "aspectRatio": 1.5}
    except Exception as e:  # pictures are optional: never let them break the HUD
        image_err = t("img_skipped", detail=f"{type(e).__name__}: {e}")
    if image_err and fresh:
        alerts.append(alert(image_err, t("pictures"), "info"))
    if guard_findings:
        alerts.append(alert(t("code_changed", list="; ".join(guard_findings)), t("code_guard"), "error"))
    if not fresh and rpgpaths.app_restarted(rpgpaths.load_dict(rpgpaths.LATEST_SCENE_PATH)):
        alerts.append(alert(t("kai_restarted"), t("kai_restarted_title"), "warning"))
    try:
        rolls = rpgpaths.load_dict(rpgpaths.LATEST_SCENE_PATH).get("rolls") if narration else ()
        hud = fitted_hud(st, a.scene, actions, narration, alerts, area, image, urls, alone, rolls)
    except Exception as e:  # an odd save must never cost the player the HUD
        alerts.append(alert(t("hud_error", err=f"{type(e).__name__}: {e}"), t("hud"), "error"))
        hud = fallback_hud(alerts, a.scene, actions)
    return emit(hud, a.check, GM_BLOCK if fresh else GM_MENU)


def language_picker():
    """First screen of a new game: bilingual, so everyone can read it."""
    ch = [text("🌐 " + t("lang_title", "en") + " · " + t("lang_title", "de"), "headline"),
          text(t("lang_hint", "en") + "\n" + t("lang_hint", "de"), "caption"),
          {"type": "column", "children": [button(n, "filled" if c == "en" else "tonal", {"run": f"{ENGINE}language {c}", "gm": MENU})
                                          for c, n in i18n.available().items()]},
          {"type": "divider"},
          {"type": "text_input", "id": "lang_other", "label": t("lang_other", "en")},
          button(t("lang_other_button", "en"), "outlined", {"action": "set_language", "gm": FORM_LANGUAGE}, ["lang_other"])]
    return {"type": "column", "children": ch}


def creation_form():
    """Fixed character-creation form (the model never has to build UI itself).
    The answer goes to `engine.py create "<Responded with: …>"`."""
    sys.path.insert(0, rpgpaths.RPG_ROOT)
    import engine
    st = rpgpaths.load_json(rpgpaths.STATE_PATH, {}) or {}
    if not st.get("language") and no_character(st):
        return language_picker()
    draft = rpgpaths.load_json(engine.DRAFT_PATH, {}) or {}
    val = draft.get("values", {})
    roles = engine.load_roles()
    role_opts = [f"{r} – {engine.loc(d['desc'])}" for r, d in roles.items()]
    sel_role = next((o for o in role_opts if o.startswith(val.get("cc_role", "").split(" – ")[0] + " – ")), role_opts[0])
    genders = [t("male"), t("female")]
    sel_gender = {"male": genders[0], "female": genders[1]}.get(engine.gender_from(val.get("cc_gender")), genders[0])
    ch = [text(t("new_character"), "headline")]
    if draft.get("errors") and any(val.values()):  # an empty draft is the GM's mistake, not the player's
        ch.append(alert(" ".join(draft["errors"]), t("fix_errors"), "error"))
    ids = ["cc_name", "cc_handle", "cc_gender", "cc_role"] + ["cc_" + k for k in engine.STATS] + ["cc_look"]
    ch.append({"type": "card", "children": [
        {"type": "text_input", "id": "cc_name", "label": t("f_name"), "value": val.get("cc_name", "")},
        {"type": "text_input", "id": "cc_handle", "label": t("f_handle"), "value": val.get("cc_handle", "")},
        {"type": "radio_group", "id": "cc_gender", "label": t("f_gender"), "options": genders,
         "selected": sel_gender},
        {"type": "select", "id": "cc_role", "label": t("f_role"), "options": role_opts, "selected": sel_role},
    ]})
    sliders = [text(t("stats_title"), "title"),
               alert(t("stats_hint", total=engine.STAT_POINTS), t("stats_points"), "info")]
    start = engine.STAT_START
    for k in engine.STATS:
        sliders.append({"type": "slider", "id": "cc_" + k, "label": t("stat_" + k) + " · " + t("stat_" + k + "_hint"),
                        "min": engine.STAT_MIN, "max": engine.STAT_MAX, "step": 1,
                        "value": int(_num(val.get("cc_" + k, start[k]), start[k]))})
    ch.append({"type": "card", "children": sliders})
    ch.append({"type": "card", "children": [
        {"type": "text_input", "id": "cc_look", "label": t("f_look"), "placeholder": t("f_look_hint"),
         "value": val.get("cc_look", ""), "multiline": True},
    ]})
    ch.append(button(t("create"), "filled", {"action": "create_character", "gm": FORM_CHARACTER}, ids))
    return {"type": "column", "children": ch}


def fallback_hud(alerts, scene="", actions=None):
    """Minimal HUD that always renders: alerts, scene, actions, free input."""
    ch = list(alerts)
    if scene:
        ch.append(text(scene, "body"))
    ch += [act_button(str(x.get("label") or "?")) for x in actions or [] if isinstance(x, dict)]
    ch += [{"type": "text_input", "id": "free_action", "label": t("free_action")},
           act_button(t("do_it"), "filled", "", ["free_action"])]
    return {"type": "column", "children": ch}


def emit(hud, check_only=False, gm=GM_BLOCK):
    if check_only:
        print(f"OK: {utf16(dump(hud))} characters, WebUI {'online' if webui_running() else 'offline'}")
        return 0
    print(f"{gm}\n```kai-ui\n{dump(hud)}\n```")
    return 0


if __name__ == "__main__":
    sys.exit(main())
