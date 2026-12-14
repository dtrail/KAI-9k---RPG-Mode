"""Deterministic kai-ui HUD generator for the Kai 9000 RPG.

The HUD is built from state.json by this script, never improvised by the
model, so it looks the same no matter which model/provider is active.

Usage (the GM copies stdout verbatim into its answer):
    python3 /root/rpg/hud.py --scene "Ein-Satz-Fokus" \
        --actions '[{"label":"Fliehen","event":"flee"},{"label":"Hacken (TEC)","event":"hack"}]' \
        [--narration-file /tmp/scene.txt | --narration "[Narrator]: ..."] \
        [--alert "Titel|Text|info"] [--tab inventar] [--interactive]

--narration / --narration-file  tagged scene text; normalised and stored in
                                latest_scene.json for the TTS WebUI.
--interactive                   also render the narration inside the HUD
                                (Kai interactive mode shows only kai-ui).
--alert                         extra alert, "title|message|severity"
                                (severity: info, success, warning, error). Repeatable.
--tab                           tab to open: aktion, charakter, inventar,
                                quests, karte, audio.
--check                         print a short validation report instead of the HUD.

Both save layouts are supported: the Neon Ash layout ({"player": {...},
"location": {"name": ...}, "world_time": ...}) and the flat template layout.
"""
import argparse
import json
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402
import rpgpaths  # noqa: E402
import scene_tags  # noqa: E402

TAB_KEYS = ["aktion", "charakter", "inventar", "quests", "karte", "audio"]
SLOT_LABELS = {
    "head": "Kopf", "body": "Körper/Torso", "torso": "Körper/Torso", "hands": "Hände/Waffe",
    "hands_weapon": "Hände/Waffe", "weapon": "Waffe", "deck": "Cyberdeck-Slot", "cyberdeck": "Cyberdeck-Slot",
}
DEFAULT_SLOTS = ["head", "body", "hands", "deck"]
# Extra stats important enough for the status bar (shown there, not repeated in "Weitere Stats").
BADGE_EXTRAS = {"humanity", "menschlichkeit", "heat", "fahndung", "ram", "stamina", "ausdauer", "luck", "glueck", "glück"}

# Keys the view model understands; anything else that is a plain value or a
# flat dict is shown under "Weitere Stats" (extended rule sets).
PLAYER_KEYS = {
    "name", "archetype", "gender", "hp", "max_hp", "essence", "essenz", "max_essence", "credits",
    "xp", "edge", "max_edge", "armor", "stats", "attributes", "skills", "conditions", "cyberware",
    "inventory", "equipped", "equipment", "vehicles",
}
STATE_KEYS = PLAYER_KEYS | {
    "player", "campaign", "paused", "character_created", "world_tick", "world_time", "datetime",
    "game_time", "date", "time", "location", "quests", "factions", "pending_events", "log_entries",
    "available_jobs", "discovered_sectors",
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
        "name": p.get("name", "Runner"), "archetype": p.get("archetype"),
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


def button(label, event, variant="outlined", data=None, collect=None, enabled=True):
    action = {"type": "callback", "event": event}
    if data:
        action["data"] = data
    if collect:
        action["collectFrom"] = collect
    n = {"type": "button", "label": label, "action": action, "variant": variant}
    if not enabled:
        n["enabled"] = False
    return n


def alert(message, title=None, severity="info"):
    n = {"type": "alert", "message": str(message), "severity": severity}
    if title:
        n["title"] = title
    return n


def badge(value, color="secondary"):
    return {"type": "badge", "value": value, "color": color}


def fmt(v):
    if isinstance(v, bool):
        return "ja" if v else "nein"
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


# --------------------------------------------------------------------------
# HUD sections
# --------------------------------------------------------------------------
def status_card(v):
    badges = []
    if v["hp"] is not None:
        low = _num(v["hp"]) <= max(3, _num(v["max_hp"]) // 3)
        badges.append(badge(f"HP {v['hp']}/{v['max_hp']}", "error" if low else "primary"))
    if v["essence"] is not None:
        badges.append(badge(f"Essenz {fmt(v['essence'])}"))
    if v["credits"] is not None:
        badges.append(badge(f"{v['credits']} Cr"))
    if v["xp"] is not None:
        badges.append(badge(f"XP {v['xp']}", "primary"))
    if v["edge"] is not None:
        badges.append(badge(f"Edge {v['edge']}/{v['max_edge']}" if v["max_edge"] is not None else f"Edge {v['edge']}", "primary"))
    if v["armor"] and _num(v["armor"]) > 0:
        badges.append(badge(f"Rüst {v['armor']}"))
    for k, val in v["extras"].items():
        if k.lower() in BADGE_EXTRAS:
            badges.append(badge(f"{k.capitalize()} {fmt(val)}"))
    if v["paused"]:
        badges.append(badge("PAUSIERT", "error"))
    line = " • ".join(str(x) for x in (
        f"{v['name']} ({v['archetype']})" if v["archetype"] else v["name"],
        v["location"], v["time"] or (f"Tick {v['tick']}" if v["tick"] is not None else None),
    ) if x)
    return {"type": "card", "children": [
        {"type": "row", "children": badges},
        text(line, "caption", color="secondary"),
    ]}


def tab_action(v, scene, actions, narration, interactive):
    ch = []
    if interactive and narration:
        for tag, body in scene_tags.parse_segments(narration):
            name = tag.split("|")[0]
            if name.lower() == "narrator":
                ch.append(text(body, "body"))
            else:
                ch.append({"type": "quote", "text": body, "source": name})
    if scene:
        ch.append(text(scene, "body", bold=bool(interactive and narration)))
    row = []
    for i, a in enumerate(actions):
        label = a.get("label") or a.get("event") or "?"
        event = a.get("event") or label.lower().replace(" ", "_")
        variant = a.get("variant") or ("filled" if i == 0 else "tonal" if i == 1 else "outlined")
        row.append(button(label, event, variant, data=a.get("data")))
    if row:
        ch.append({"type": "column", "children": row})
    ch.append({"type": "text_input", "id": "free_action", "label": "Freie Aktion",
               "placeholder": f"Was tut {v['name']}?"})
    ch.append({"type": "row", "children": [
        button("Ausführen", "free_action", "filled", collect=["free_action"]),
        button("Spiel fortsetzen" if v["paused"] else "Spiel pausieren", "toggle_pause", "text"),
    ]})
    return ch


def tab_character(v):
    ch = []
    if v["stats"]:
        ch.append({"type": "table", "headers": ["Attribut", "Wert"],
                   "rows": [[k, signed(x)] for k, x in v["stats"].items()]})
    ch.append(text("Skills", "title"))
    ch.append({"type": "list", "items": [text(f"{k}: {signed(x)}") for k, x in v["skills"].items()]
               or [text("Keine Skills gelernt")]})
    if v["conditions"]:
        ch.append(text("Zustände: " + fmt(v["conditions"]), "caption", color="error"))
    extra_rows = []
    for k, val in v["extras"].items():
        if k.lower() in BADGE_EXTRAS:
            continue
        if isinstance(val, dict):
            ch.append(text(k.replace("_", " ").title(), "title"))
            ch.append({"type": "table", "headers": ["Stat", "Wert"],
                       "rows": [[kk, fmt(vv)] for kk, vv in val.items()]})
        else:
            extra_rows.append([k.replace("_", " "), fmt(val)])
    if extra_rows:
        ch.append(text("Weitere Stats", "title"))
        ch.append({"type": "table", "headers": ["Stat", "Wert"], "rows": extra_rows})
    xp = v["xp"]
    if xp is not None and _num(xp) >= 3:
        ch.append(button(f"XP investieren ({xp} XP)", "open_levelup", "tonal"))
    elif xp is not None:
        ch.append(text(f"XP: {xp} (Nächstes Upgrade ab 3 XP)", "caption", color="secondary"))
    return ch


def item_card(item):
    if isinstance(item, dict):
        name = item.get("name", "Item")
        itype = item.get("type", "gear")
        effect = item.get("effect") or item.get("bonus") or item.get("desc") or ""
        price = item.get("value", item.get("price"))
        details = " • ".join(str(x) for x in (effect, f"{price} Cr" if price is not None else None) if x)
        qty = f"{item['qty']}x " if item.get("qty") else ""
        desc = f"{qty}{name}" + (f" ({details})" if details else "")
        slot = item.get("slot")
    else:
        name, desc = str(item).split(" (")[0], str(item)
        itype, slot = ("consumable" if "stim" in str(item).lower() else "gear"), None
    if itype == "consumable":
        main = button("Nutzen", "use_item", "filled", data={"item": name})
    elif slot:
        main = button("Ausrüsten", "equip_item", "tonal", data={"item": name})
    else:
        main = button("Aktion", "action_with_item", "outlined", data={"item": name})
    copy = {"type": "button", "label": "Kopieren", "variant": "text",
            "action": {"type": "copy_to_clipboard", "text": f"Nutze {name}: "}}
    return {"type": "card", "children": [text(desc, "body"), {"type": "row", "children": [main, copy]}]}


def tab_inventory(v):
    eq = v["equipped"]
    slots = list(dict.fromkeys((DEFAULT_SLOTS if "body" in eq or not eq else []) + list(eq)))
    lines = [text(f"{SLOT_LABELS.get(s, s)}: {fmt(eq[s]) if eq.get(s) else '[Leer]'}") for s in slots]
    ch = [text("Ausgerüstete Slots", "title"), {"type": "list", "items": lines}, {"type": "divider"},
          text("Rucksack & Vorräte", "title")]
    if not v["inventory"]:
        ch.append(text("Rucksack ist leer.", "caption", color="secondary"))
    ch.extend(item_card(it) for it in v["inventory"])
    ch.append({"type": "divider"})
    ess = f"Essenz {fmt(v['essence'])}" + (f" / {fmt(v['max_essence'])}" if v["max_essence"] else "")
    ch.append(text(f"Cyberware ({ess})", "title"))
    cyber = []
    for c in v["cyberware"]:
        if isinstance(c, dict):
            cyber.append(text(f"{c.get('name')} (-{c.get('essence_cost', 0)} Essenz | {c.get('effect', '')})"))
        else:
            cyber.append(text(str(c)))
    ch.append({"type": "list", "items": cyber or [text("Keine Cyberware implantiert")]})
    if v["vehicles"]:
        ch.append(text("Fahrzeuge: " + fmt(v["vehicles"]), "caption"))
    return ch


def tab_quests(v):
    ch = []
    for q in v["quests"]:
        status = str(q.get("status", "")).lower()
        sev = "success" if status in ("completed", "done", "erledigt") else "warning" if status == "failed" else "info"
        ch.append(alert(q.get("notes") or q.get("desc") or q.get("target") or "",
                        q.get("title") or q.get("name") or "Auftrag", sev))
    if not v["quests"]:
        ch.append(text("Keine aktiven Aufträge.", "body"))
    for job in v["jobs"]:
        title = job.get("title", "Job") if isinstance(job, dict) else str(job)
        ch.append({"type": "card", "children": [
            text(title, "body", bold=True),
            text(job.get("notes", "") if isinstance(job, dict) else "", "caption"),
            button("Annehmen", "accept_job", "tonal", data={"job": title})]})
    fac = " • ".join(f"{k.replace('_', ' ')} ({signed(x)})" for k, x in v["factions"].items())
    info = [f"Gefahr: {v['danger']}/5" if v["danger"] is not None and "/" not in str(v["danger"])
            else f"Gefahr: {v['danger']}" if v["danger"] else None,
            f"Fraktionen: {fac}" if fac else None]
    if any(info):
        ch.append(text(" • ".join(x for x in info if x), "caption", color="secondary"))
    return ch


def tab_map(v):
    cost = 1 if v["vehicles"] else 2
    ch = [text(f"Standort: {v['location'] or '?'}", "title")]
    if v["location_notes"]:
        ch.append(text(v["location_notes"], "body"))
    ch.append(text(f"Reise kostet {cost} Tick{'s' if cost > 1 else ''} ({'Fahrzeug' if cost == 1 else 'zu Fuß'}).", "caption"))
    if v["sectors"]:
        ch.append({"type": "column", "children": [
            button(s, "travel", "filled" if s == v["location"] else "outlined", data={"to": s}, enabled=s != v["location"])
            for s in v["sectors"]]})
    ch.append({"type": "text_input", "id": "travel_to", "placeholder": "Ziel (z. B. Sektor 4)"})
    ch.append(button("Reisen", "travel", "tonal", collect=["travel_to"]))
    return ch


def tab_audio():
    sett = rpgpaths.load_json(rpgpaths.SETTINGS_PATH, {}) or {}
    running = webui_running()
    return [
        alert(f"WebUI läuft auf {rpgpaths.WEBUI_URL}" if running else
              "WebUI ist nicht gestartet. Starte sie mit dem Button oder: bash /root/rpg/start_webui.sh",
              "TTS-Server " + ("online" if running else "offline"), "success" if running else "warning"),
        text(f"Vertonung: {'an' if sett.get('audio_enabled') else 'aus'} • Engine: {sett.get('tts_engine', 'gemini')}", "caption"),
        {"type": "row", "children": [
            {"type": "button", "label": "WebUI öffnen", "variant": "filled",
             "action": {"type": "open_url", "url": rpgpaths.WEBUI_URL}},
            button("WebUI starten", "start_webui", "outlined", enabled=not running),
        ]},
        text("Die WebUI prüft alle 3 Sekunden auf eine neue Szene und vertont sie automatisch "
             "(Stimmen, Modelle und API-Keys stellst du dort ein).", "caption"),
    ]


# --------------------------------------------------------------------------
def write_latest_scene(narration, v):
    tagged = scene_tags.normalize_scene(narration)
    if not tagged:
        return None
    scene = {
        "id": f"{int(time.time() * 1000)}",
        "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "tick": v["tick"], "location": v["location"],
        "speakers": scene_tags.speakers(tagged), "text": tagged,
    }
    os.makedirs(rpgpaths.SAVE_DIR, exist_ok=True)
    rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, scene)
    return scene


def build_hud(st, scene="", actions=None, narration="", alerts=(), tab=None, interactive=False):
    v = view(st)
    tabs = [
        ("⚡ Aktion", tab_action(v, scene, actions or [], narration, interactive)),
        ("🧬 Charakter", tab_character(v)),
        ("🎒 Inventar", tab_inventory(v)),
        ("📜 Quests", tab_quests(v)),
        ("🗺️ Karte", tab_map(v)),
        ("🔊 TTS & Audio", tab_audio()),
    ]
    root = [status_card(v)]
    for ev in v["pending_events"]:
        root.append(alert(fmt(ev), "Hintergrund-Ereignis", "warning"))
    root.extend(alerts)
    tabs_node = {"type": "tabs", "tabs": [{"label": l, "children": c} for l, c in tabs],
                 "selectedIndex": TAB_KEYS.index(tab.lower()) if tab and tab.lower() in TAB_KEYS else 0}
    root.append(tabs_node)
    return {"type": "column", "children": root}


def parse_alert(spec):
    parts = [p.strip() for p in spec.split("|")]
    if len(parts) == 1:
        return alert(parts[0])
    sev = parts[2] if len(parts) > 2 and parts[2] in ("info", "success", "warning", "error") else "info"
    return alert(parts[1], parts[0], sev)


def main(argv=None):
    p = argparse.ArgumentParser(description="Kai RPG HUD generator")
    p.add_argument("--scene", default="")
    p.add_argument("--actions", default="[]")
    p.add_argument("--narration", default="")
    p.add_argument("--narration-file", default="")
    p.add_argument("--alert", action="append", default=[])
    p.add_argument("--tab", default=None)
    p.add_argument("--interactive", action="store_true")
    p.add_argument("--check", action="store_true")
    a = p.parse_args(argv)

    try:
        guard_findings = guard.check()
    except Exception as e:  # the guard must never break the HUD
        guard_findings = [f"Guard-Fehler: {e}"]

    st = rpgpaths.load_json(rpgpaths.STATE_PATH)
    if not isinstance(st, dict):
        print(f"FEHLER: {rpgpaths.STATE_PATH} fehlt oder ist kein gültiges JSON. "
              f"Erst `python3 {rpgpaths.RPG_ROOT}/engine.py init` ausführen.", file=sys.stderr)
        return 1
    try:
        actions = json.loads(a.actions) if a.actions.strip() else []
        if not isinstance(actions, list):
            raise ValueError("--actions muss eine JSON-Liste sein")
    except ValueError as e:
        print(f"FEHLER in --actions: {e}", file=sys.stderr)
        actions = []

    narration = a.narration
    if a.narration_file:
        with (sys.stdin if a.narration_file == "-" else open(a.narration_file, encoding="utf-8")) as f:
            narration = f.read()
    if narration:
        write_latest_scene(narration, view(st))

    alerts = [parse_alert(x) for x in a.alert]
    if guard_findings:
        alerts.append(alert("Der Spielcode wurde während des Spiels verändert und automatisch "
                            "wiederhergestellt: " + "; ".join(guard_findings),
                            "Code-Schutz", "error"))
    hud = build_hud(st, a.scene, actions, narration, alerts, a.tab, a.interactive)
    if a.check:
        print(f"OK: {len(json.dumps(hud))} Bytes, {len(hud['children'][-1]['tabs'])} Tabs, "
              f"WebUI {'online' if webui_running() else 'offline'}")
        return 0
    print("```kai-ui")
    print(json.dumps(hud, ensure_ascii=False, separators=(",", ":")))
    print("```")
    return 0


if __name__ == "__main__":
    sys.exit(main())
