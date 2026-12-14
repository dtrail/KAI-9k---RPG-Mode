"""Save guard: runs inside hud.py on every turn (pure Python, costs no model tokens).

- state.json unreadable  -> lenient repair, else restore the newest good backup
- obviously broken values -> repaired (hp clamped, numbers as numbers, lists as lists, ...)
- every good, changed state -> rotating backup in <save>/backups/ (last 30 kept)

Every fix is reported back so the HUD can show it as an alert.
    python3 /root/rpg/savecheck.py      # manual check
"""
import glob
import hashlib
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpgpaths  # noqa: E402

BACKUP_DIR = os.path.join(rpgpaths.SAVE_DIR, "backups")
KEEP = 30


def _num(v, default=None):
    """'1.200 Cr' -> 1200, '7 (verbessert)' -> 7, '+2' -> 2, '5,5' -> 5.5; no number -> default."""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return v
    m = re.search(r"[-+]?\d+(?:[.,]\d+)*", str(v))
    if not m:
        return default
    t = m.group(0).lstrip("+")
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):  # German thousands: 1.200
        t = t.replace(".", "")
    t = t.replace(",", ".")
    try:
        f = float(t)
    except ValueError:
        return default
    return int(f) if f.is_integer() else f


def _backups():
    return sorted(glob.glob(os.path.join(BACKUP_DIR, "state-*.json")))


def backup(state):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    raw = json.dumps(state, sort_keys=True, ensure_ascii=False)
    files = _backups()
    if files:
        with open(files[-1], encoding="utf-8") as f:
            try:
                if json.dumps(json.load(f), sort_keys=True, ensure_ascii=False) == raw:
                    return
            except ValueError:
                pass
    stamp = time.strftime("%Y%m%d-%H%M%S") + "-" + hashlib.sha1(raw.encode()).hexdigest()[:6]
    rpgpaths.save_json(os.path.join(BACKUP_DIR, f"state-{stamp}.json"), state)
    for old in _backups()[:-KEEP]:
        os.remove(old)


def restore_latest():
    for path in reversed(_backups()):
        try:
            with open(path, encoding="utf-8") as f:
                state = json.load(f)
            if isinstance(state, dict):
                return state, os.path.basename(path)
        except ValueError:
            continue
    return None, None


def repair(state):
    """Fix values in place -> list of human-readable fixes."""
    fixes = []
    p = state["player"] if isinstance(state.get("player"), dict) else state

    for key in ("hp", "max_hp", "credits", "xp", "ip", "humanity", "max_humanity", "world_tick"):
        target = state if key == "world_tick" else p
        # only strings are coerced: dicts/lists ({"cur":..,"max":..}) are structure, not typos
        if key in target and isinstance(target[key], str):
            new = _num(target[key])
            if new is None:
                continue
            fixes.append(f"{key} '{target[key]}' → {new}")
            target[key] = new
    if isinstance(p.get("hp"), (int, float)) and isinstance(p.get("max_hp"), (int, float)) and p["max_hp"] > 0:
        if p["hp"] > p["max_hp"] or p["hp"] < 0:
            new = max(0, min(p["hp"], p["max_hp"]))
            fixes.append(f"HP {p['hp']} → {new} (0…{p['max_hp']})")
            p["hp"] = new
    if isinstance(p.get("credits"), (int, float)) and p["credits"] < 0:
        fixes.append(f"Credits {p['credits']} → 0")
        p["credits"] = 0
    for key in ("stats", "attributes", "skills"):
        d = p.get(key)
        if isinstance(d, dict):
            for k, v in list(d.items()):
                if isinstance(v, str) and not v.lstrip("+-").isdigit():
                    if _num(v) is None:
                        continue
                    d[k] = _num(v)
                    fixes.append(f"{key}.{k} '{v}' → {d[k]}")
    luck = p.get("luck")
    if isinstance(luck, dict) and (_num(luck.get("cur"), 0) or 0) > (_num(luck.get("max"), 0) or 0):
        fixes.append(f"Glück {luck.get('cur')} → {luck.get('max')}")
        luck["cur"] = luck.get("max")
    for key in ("inventory", "cyberware", "conditions"):
        if key in p and p[key] is not None and not isinstance(p[key], (list, dict)):
            fixes.append(f"{key} war kein Liste → [{p[key]!r}]")
            p[key] = [p[key]]
    for key in ("pending_events", "log_entries"):
        if key in state and not isinstance(state[key], list):
            state[key] = [] if state[key] in (None, "", {}) else [state[key]]
            fixes.append(f"{key} → Liste")
    if "paused" in state and not isinstance(state["paused"], bool):
        state["paused"] = str(state["paused"]).lower() in ("true", "1", "ja", "yes")
        fixes.append("paused → true/false")
    m = state.get("map")
    if isinstance(m, dict):
        nodes = m.get("nodes") or []
        good = [n for n in nodes if isinstance(n, dict) and n.get("id")]
        if len(good) != len(nodes):
            fixes.append(f"{len(nodes) - len(good)} kaputte Kartenorte entfernt")
            m["nodes"] = good
        ids = {n["id"] for n in good}
        edges = m.get("edges") or []
        ok = [e for e in edges if isinstance(e, list) and len(e) == 2 and e[0] in ids and e[1] in ids]
        if len(ok) != len(edges):
            fixes.append(f"{len(edges) - len(ok)} Kartenwege ohne gültige Orte entfernt")
            m["edges"] = ok
    return fixes


def check(path=None):
    """-> (state | None, [messages]). Writes repairs back and keeps backups."""
    path = path or rpgpaths.STATE_PATH
    msgs = []
    raw_ok = True
    try:
        with open(path, encoding="utf-8") as f:
            json.load(f)
    except FileNotFoundError:
        return None, []
    except ValueError:
        raw_ok = False
    state = rpgpaths.load_json(path)  # lenient: '+1' numbers, trailing commas
    if not isinstance(state, dict):
        os.makedirs(BACKUP_DIR, exist_ok=True)
        broken = os.path.join(BACKUP_DIR, f"broken-{time.strftime('%Y%m%d-%H%M%S')}.json")
        shutil.copyfile(path, broken)
        state, name = restore_latest()
        if state is None:
            return None, [f"state.json ist kaputt und es gibt kein Backup (kaputte Datei: {broken})"]
        msgs.append(f"state.json war kaputt → letztes gutes Backup {name} wiederhergestellt "
                    f"(kaputte Datei aufgehoben: backups/{os.path.basename(broken)})")
    elif not raw_ok:
        msgs.append("state.json hatte ungültiges JSON (z. B. '+1' oder Komma zu viel) → repariert")
    fixes = repair(state)
    if fixes:
        msgs.append("Werte repariert: " + "; ".join(fixes[:6]) + (" …" if len(fixes) > 6 else ""))
    if msgs:
        rpgpaths.save_json(path, state)
    backup(state)
    return state, msgs


if __name__ == "__main__":
    st, messages = check()
    print("\n".join(messages) or ("OK" if st is not None else "Kein Spielstand"))
