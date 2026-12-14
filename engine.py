"""Rules engine for the GM. All commands read/write the save dir (rpgpaths.SAVE_DIR).

    python3 /root/rpg/engine.py init [neon_ash|empty_world]  # create save from a template (never overwrites)
    python3 /root/rpg/engine.py check "<Skill>" [DV] [Mod]   # attribute + skill + 1d10 (crit/fumble)
    python3 /root/rpg/engine.py roll <Mod> [DV]              # free roll
    python3 /root/rpg/engine.py damage <dice> [head|body] [--ap] # damage vs player: armor SP, ablation, wounds
    python3 /root/rpg/engine.py deathsave                    # death save (1d10 >= BODY = dead)
    python3 /root/rpg/engine.py heal <HP> | luck <points> | humanity <loss> | ip <gain>
    python3 /root/rpg/engine.py upgrade "<Skill>"            # spend IP (rules.md §10)
    python3 /root/rpg/engine.py pause|unpause|toggle         # HUD event toggle_pause
    python3 /root/rpg/engine.py create "<Responded with: …>"  # character from the hud.py --create form
    python3 /root/rpg/engine.py discover "<Ort>"             # reveal a map node (fog of war)
    python3 /root/rpg/engine.py travel "<Ort>" [--foot]      # ONLY on the player's own wish: route over
                                                             # known places, travel events (LUCK helps)

Saves with "ruleset": "neon_ash_red" use 1d10 (Cyberpunk-RED-style); older saves keep 2d6.
"""
import math
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mapview  # noqa: E402
import rpgpaths  # noqa: E402

STATE_PATH = rpgpaths.STATE_PATH
SKILLS_PATH = os.path.join(rpgpaths.RPG_ROOT, "data", "skills.json")


def load_state():
    return rpgpaths.load_json(STATE_PATH)


def save_state(state):
    rpgpaths.save_json(STATE_PATH, state)


def _player(state):
    """Neon Ash saves keep character values under "player"; flat saves at top level."""
    return state["player"] if isinstance(state.get("player"), dict) else state


def _is_red(state):
    return bool(state) and str(state.get("ruleset", "")).startswith("neon_ash_red")


def _int(v, default=0):
    try:
        return int(float(str(v).replace("+", "")))
    except (TypeError, ValueError):
        return default


def _need_state():
    state = load_state()
    if not state:
        print(f"Kein Spielstand in {STATE_PATH}. Erst: python3 {rpgpaths.RPG_ROOT}/engine.py init")
        sys.exit(1)
    return state


# --------------------------------------------------------------------------
# Dice
# --------------------------------------------------------------------------
def d10_check(base, dv=None, label=""):
    """1d10 + base; a 10 adds another d10, a 1 subtracts another d10 (rules.md §2)."""
    die = random.randint(1, 10)
    extra, note = 0, ""
    if die == 10:
        extra = random.randint(1, 10)
        note = f" KRIT! +{extra}"
    elif die == 1:
        extra = -random.randint(1, 10)
        note = f" PATZER! {extra}"
    total = base + die + extra
    if dv is None:
        verdict = ""
    elif total > dv:
        verdict = f" -> ERFOLG (DV {dv}, +{total - dv})"
    elif total == dv:
        verdict = f" -> FEHLSCHLAG (DV {dv}, Gleichstand gewinnt der Verteidiger)"
    else:
        verdict = f" -> FEHLSCHLAG (DV {dv}, {total - dv})"
    print(f"{label}1W10: [{die}]{note} + {base} = {total}{verdict}")
    return total


def roll_2d6(modifier=0, dv=None):
    d1, d2 = random.randint(1, 6), random.randint(1, 6)
    total = d1 + d2 + modifier
    if d1 + d2 == 12:
        result = "KRITISCHER ERFOLG (natürliche 12)"
    elif d1 + d2 == 2:
        result = "KRITISCHER PATZER (natürliche 2)"
    elif dv is not None:
        result = f"ERFOLG (DV {dv})" if total >= dv else f"FEHLSCHLAG (DV {dv})"
    elif total >= 10:
        result = "VOLLER ERFOLG (10+)"
    elif total >= 7:
        result = "TEILERFOLG (7-9)"
    else:
        result = "FEHLSCHLAG (6-)"
    print(f"2d6: [{d1}, {d2}] + ({modifier}) = {total} -> {result}")
    return total


def roll_dice(modifier=0, dv=None):
    state = load_state()
    if _is_red(state):
        return d10_check(modifier, dv)
    return roll_2d6(modifier, dv)


def parse_dice(spec):
    """'3d6+2', '3W6', '2' -> (count, sides, bonus)."""
    m = re.fullmatch(r"\s*(\d+)\s*[dDwW]\s*(\d+)\s*([+-]\s*\d+)?\s*", spec)
    if m:
        return int(m.group(1)), int(m.group(2)), _int((m.group(3) or "0").replace(" ", ""))
    return 0, 6, _int(spec)


# --------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------
def load_skills():
    data = rpgpaths.load_json(SKILLS_PATH, {}) or {}
    return {k: v for k, v in data.items() if not k.startswith("_")}


def wound_penalty(p):
    hp, mx = _int(p.get("hp")), _int(p.get("max_hp"), 1)
    if hp <= 0:
        return -4, "Sterbend"
    if hp <= mx / 2:
        return -2, "Schwer verwundet"
    return 0, ""


def skill_check(skill, dv=None, mod=0):
    state = _need_state()
    p = _player(state)
    if not _is_red(state):
        return roll_dice(_int(p.get("skills", {}).get(skill, 0)) + mod, dv)
    table = load_skills()
    key = next((k for k in table if k.lower() == skill.lower()), None)
    stat = (table.get(key) or {}).get("stat")
    stats = p.get("stats", {})
    if not stat:  # an attribute itself ("check REF") or an unknown skill
        if skill.upper() in stats:
            stat, key = skill.upper(), None
        else:
            print(f"Unbekannter Skill '{skill}'. Bekannte Skills: {', '.join(table)}")
            return None
    stat_val = _int(stats.get(stat))
    skill_val = _int(p.get("skills", {}).get(key, 0)) if key else 0
    wp, wlabel = wound_penalty(p)
    parts = [f"{stat} {stat_val}"] + ([f"{key} {skill_val}"] if key else []) + \
            ([f"Mod {mod:+d}"] if mod else []) + ([f"{wlabel} {wp}"] if wp else [])
    if key and skill_val == 0:
        parts.append("(ungeübt)")
    return d10_check(stat_val + skill_val + mod + wp, dv, label=" + ".join(parts) + " | ")


def damage(dice, location="body", armor_piercing=False):
    state = _need_state()
    p = _player(state)
    n, sides, bonus = parse_dice(dice)
    rolls = [random.randint(1, sides) for _ in range(n)]
    raw = sum(rolls) + bonus
    crit = sum(1 for r in rolls if r == 6) >= 2 if sides == 6 else False
    if crit:
        raw += 5
    raw_armor = p.get("armor")
    if isinstance(raw_armor, dict):
        armor = raw_armor.get(location) or {}
    elif location == "body" and _int(raw_armor) > 0:  # flat saves: "armor": 2 = body SP
        armor = {"sp": _int(raw_armor)}
    else:
        armor = {}
    sp = _int(armor.get("sp")) if isinstance(armor, dict) else 0
    if armor_piercing:
        sp = sp // 2
    through = max(0, raw - sp)
    if location == "head":
        through *= 2
    msg = [f"Schaden {dice}: {rolls}{f' {bonus:+d}' if bonus else ''}{' +5 (kritische Verletzung!)' if crit else ''} = {raw}",
           f"Rüstung {location} SP {sp}" + (" (halbiert, panzerbrechend)" if armor_piercing else "")]
    if through > 0 and isinstance(armor, dict) and armor.get("sp"):
        armor["sp"] = max(0, _int(armor["sp"]) - 1)
        if not isinstance(raw_armor, dict):
            p["armor"] = armor["sp"]
        msg.append(f"Rüstung abgenutzt -> SP {armor['sp']}")
    before = _int(p.get("hp"))
    p["hp"] = max(0, before - through)
    msg.append(f"HP {before} -> {p['hp']} (-{through}{', Kopftreffer x2' if location == 'head' and through else ''})")
    conds = p.setdefault("conditions", [])
    _, wlabel = wound_penalty(p)
    for label in ("Schwer verwundet", "Sterbend"):
        if label in conds and label != wlabel:
            conds.remove(label)
    if wlabel and wlabel not in conds:
        conds.append(wlabel)
    if crit:
        msg.append("KRITISCHE VERLETZUNG: GM beschreibt sie und trägt sie unter conditions ein.")
    if p["hp"] == 0:
        msg.append("STERBEND: ab jetzt jede Runde 'engine.py deathsave'.")
    save_state(state)
    print(" | ".join(msg))


def death_save():
    state = _need_state()
    p = _player(state)
    body = _int(p.get("stats", {}).get("BODY"), 5)
    penalty = _int(p.get("death_saves"))
    die = random.randint(1, 10)
    total = die + penalty
    p["death_saves"] = penalty + 1
    save_state(state)
    if total >= body:
        print(f"Todesrettungswurf: [{die}] + {penalty} = {total} >= BODY {body} -> TOT.")
    else:
        print(f"Todesrettungswurf: [{die}] + {penalty} = {total} < BODY {body} -> überlebt diese Runde "
              f"(nächster Wurf +{penalty + 1}). Stabilisieren: Erste Hilfe/Medizin DV 13.")


def heal(amount):
    state = _need_state()
    p = _player(state)
    before = _int(p.get("hp"))
    p["hp"] = min(_int(p.get("max_hp"), before), before + amount)
    if p["hp"] > 0:
        p["death_saves"] = 0
    _, wlabel = wound_penalty(p)
    conds = p.setdefault("conditions", [])
    for label in ("Schwer verwundet", "Sterbend"):
        if label in conds and label != wlabel:
            conds.remove(label)
    save_state(state)
    print(f"HP {before} -> {p['hp']} / {p.get('max_hp')}")


def spend_luck(points):
    state = _need_state()
    p = _player(state)
    luck = p.get("luck")
    if not isinstance(luck, dict):
        print("Dieser Spielstand hat keinen Glückspool.")
        return
    if points < 0:  # refill (rest)
        luck["cur"] = luck.get("max", 0)
    elif points > _int(luck.get("cur")):
        print(f"Nicht genug Glück: {luck.get('cur')} übrig.")
        return
    else:
        luck["cur"] = _int(luck.get("cur")) - points
    save_state(state)
    print(f"Glück: {luck['cur']}/{luck.get('max')}" + (f" (+{points} auf den nächsten Wurf)" if points > 0 else ""))


def lose_humanity(spec):
    state = _need_state()
    p = _player(state)
    n, sides, bonus = parse_dice(spec)
    loss = sum(random.randint(1, sides) for _ in range(n)) + bonus
    p["humanity"] = max(0, _int(p.get("humanity")) - loss)
    emp = p["humanity"] // 10
    save_state(state)
    warn = " WARNUNG: unter 20 – Cyberpsychose-Gefahr!" if p["humanity"] < 20 else ""
    print(f"Menschlichkeit -{loss} -> {p['humanity']} (effektiver EMP {emp}){warn}")


def gain_ip(amount):
    state = _need_state()
    p = _player(state)
    key = "ip" if _is_red(state) or "ip" in p else "xp"
    p[key] = _int(p.get(key)) + amount
    save_state(state)
    print(f"{key.upper()} +{amount} -> {p[key]}")


SKILL_COSTS_2D6 = {0: 3, 1: 4, 2: 6}  # old Neon Ash rules: new skill 3 XP, +2 4 XP, +3 6 XP


def upgrade_skill(skill_name):
    state = _need_state()
    p = _player(state)
    skills = p.setdefault("skills", {})
    # use the name as it is already stored (or the rulebook spelling): "athletik" -> "Athletik"
    existing = next((k for k in skills if k.lower() == skill_name.lower()), None)
    canonical = next((k for k in load_skills() if k.lower() == skill_name.lower()), None) if _is_red(state) else None
    skill_name = existing or canonical or skill_name
    current = _int(skills.get(skill_name, 0))
    if _is_red(state):
        table = load_skills()
        info = next((v for k, v in table.items() if k.lower() == skill_name.lower()), {})
        if current >= 10:
            print(f"{skill_name} ist bereits auf 10 (Maximum).")
            return
        mult = 60 if info.get("role") else (40 if info.get("x2") else 20)
        cost, pool = (current + 1) * mult, "ip"
    else:
        if current >= 3:
            print(f"{skill_name} ist bereits auf +3 (Maximum).")
            return
        cost, pool = SKILL_COSTS_2D6[current], "xp"
    have = _int(p.get(pool))
    if have < cost:
        print(f"Nicht genug {pool.upper()}: {skill_name} {current} -> {current + 1} kostet {cost}, vorhanden {have}.")
        return
    p[pool] = have - cost
    skills[skill_name] = current + 1 if isinstance(skills.get(skill_name, 0), int) else f"+{current + 1}"
    save_state(state)
    print(f"{skill_name} {current} -> {current + 1} (-{cost} {pool.upper()}). {pool.upper()} übrig: {p[pool]}")


def set_pause(mode):
    state = _need_state()
    state["paused"] = (not state.get("paused", False)) if mode == "toggle" else (mode == "pause")
    save_state(state)
    print("paused" if state["paused"] else "running")


# --------------------------------------------------------------------------
# Map (fog of war)
# --------------------------------------------------------------------------
def find_node(state, ref):
    nodes = (state.get("map") or {}).get("nodes") or []
    ref_l = ref.strip().lower()
    for n in nodes:
        if ref_l in (str(n.get("id", "")).lower(), str(n.get("name", "")).lower()):
            return n
    hits = [n for n in nodes if ref_l in str(n.get("name", "")).lower()]
    return hits[0] if len(hits) == 1 else None


def neighbours(state, node_id):
    out = []
    for a, b in (state.get("map") or {}).get("edges") or []:
        if a == node_id:
            out.append(b)
        elif b == node_id:
            out.append(a)
    return out


def discover(ref):
    state = _need_state()
    node = find_node(state, ref)
    if not node:
        print(f"Ort '{ref}' steht nicht auf der Karte. Neuer Ort? In state.json unter map.nodes anlegen "
              f"(id, name, type, x 0-100, y 0-100, danger, discovered) und mit map.edges verbinden.")
        return
    if node.get("discovered"):
        print(f"'{node['name']}' ist bereits entdeckt.")
        return
    node["discovered"] = True
    save_state(state)
    print(f"Entdeckt: {node['name']}")


TRAVEL_EVENTS = [  # (max total, title, hint for the GM) ; total = 1d10 + LUCK/2
    (3, "Hinterhalt", "Scavs oder Gang wollen Beute – Kampf oder Flucht (Athletik/Fahren)."),
    (5, "Kontrolle", "Polizei- oder Konzern-Checkpoint: ID, Bestechen, Überreden oder Ärger."),
    (7, "Gang-Revier", "Man kreuzt fremdes Revier: Wegzoll, Einschüchtern oder Umweg."),
    (8, "Drohnen-Scan / Sperre", "Verzögerung: +1 Tick, Heimlichkeit oder warten."),
    (9, "Unfall / Hindernis", "Einsturz, Stau, Feuer: Umweg, Athletik oder Fahren."),
    (11, "Straßenkontakt", "Gerücht oder Kontakt: evtl. neuen Ort entdecken (engine.py discover)."),
    (99, "Glücksfund", "Etwas Nützliches: Credits, Item oder eine wertvolle Info."),
]


def travel_event(p, danger, vehicle):
    """Roll whether something happens on one leg -> (event | None, roll text)."""
    luck = _int((p.get("stats") or {}).get("LUCK"), 0)
    bonus = luck // 2
    die = random.randint(1, 10)
    limit = danger + 3 + (1 if vehicle else 0)
    txt = f"Reisewurf 1W10 [{die}] + Glück {bonus} = {die + bonus} (Ereignis bei ≤ {limit})"
    if die + bonus > limit:
        return None, txt
    kind = random.randint(1, 10) + bonus
    title, hint = next((t, h) for mx, t, h in TRAVEL_EVENTS if kind <= mx)
    return {"title": title, "hint": hint, "roll": kind}, txt + f" → EREIGNIS (Art {kind}: {title})"


def travel(target, on_foot=False):
    """Only ever called for the player's OWN travel decision (rules.md: never move the
    player automatically). Walks the route leg by leg; an event stops the trip."""
    state = _need_state()
    p = _player(state)
    vehicle = bool(p.get("vehicles") or state.get("vehicles")) and not on_foot
    cost = 1 if vehicle else 2
    if not (state.get("map") or {}).get("nodes"):
        return travel_simple(state, target, cost)
    node = find_node(state, target)
    if not node or not node.get("discovered"):
        print(f"Unbekanntes Ziel: {target}. Erst entdecken (engine.py discover).")
        return
    here, between = mapview.position(state)
    if here == node["id"]:
        print(f"Schon da: {node['name']}.")
        return
    path = mapview.route(state, list(between) if between else [here], node["id"])
    if not path:
        print(f"Kein bekannter Weg nach {node['name']}. Erst Zwischenorte entdecken.")
        return
    lines, ticks = [], 0
    start = path[0]
    if between:  # half a road already behind us
        ticks += max(1, cost // 2)
        lines.append(f"Restweg bis {find_node(state, start)['name']}: {max(1, cost // 2)} Tick(s)")
    legs = list(zip(path, path[1:]))
    stop = None
    for i, (a, b) in enumerate(legs):
        na, nb = find_node(state, a), find_node(state, b)
        ev, roll = travel_event(p, max(_int(na.get("danger"), 1), _int(nb.get("danger"), 1)), vehicle)
        lines.append(f"{na['name']} → {nb['name']}: {roll}")
        if ev:
            stop = (i, a, b, ev)
            break
        ticks += cost
        nb["visited"] = True
    if stop:
        i, a, b, ev = stop
        na, nb = find_node(state, a), find_node(state, b)
        danger = max(_int(na.get("danger"), 1), _int(nb.get("danger"), 1))
        if i == 0:
            ticks += max(1, cost // 2)
            where = f"unterwegs zwischen {na['name']} und {nb['name']}"
            state["location"] = {"name": f"Unterwegs: {na['name'].split(' – ')[0]} ↔ {nb['name'].split(' – ')[0]}",
                                 "node": None, "between": [a, b], "danger_level": danger, "notes": ""}
        else:
            where = f"aufgehalten in {na['name']}"
            state["location"] = {"name": na["name"], "node": a, "danger_level": _int(na.get("danger"), 1), "notes": ""}
        state.setdefault("pending_events", []).append(
            f"Reise nach {node['name']} unterbrochen – {ev['title']} ({where}). {ev['hint']}")
        result = (f"UNTERBROCHEN: {ev['title']} – {where}. Ziel {node['name']} NICHT erreicht. "
                  f"Weiterreise nur, wenn der Spieler es will.")
    else:
        state["location"] = {"name": node["name"], "node": node["id"], "danger_level": _int(node.get("danger"), 1), "notes": ""}
        result = f"Angekommen: {node['name']}"
    state["world_tick"] = state.get("world_tick", 0) + ticks
    save_state(state)
    print("\n".join(lines + [f"{result} (+{ticks} Ticks, jetzt Tick {state['world_tick']}, "
                              f"{'Fahrzeug' if vehicle else 'zu Fuß'})"]))


def travel_simple(state, target, cost):
    """Old saves without a map: free-text sectors."""
    known = state.get("discovered_sectors") or []
    if known and target not in known:
        print(f"Unbekannter Sektor: {target}")
        return
    if isinstance(state.get("location"), dict):
        state["location"] = {"name": target, "danger_level": state["location"].get("danger_level", 1), "notes": ""}
    else:
        state["location"] = target
    state["world_tick"] = state.get("world_tick", 0) + cost
    save_state(state)
    print(f"Gereist nach {target} (+{cost} Ticks, jetzt Tick {state['world_tick']})")


# --------------------------------------------------------------------------
# Character creation (form from `hud.py --create`)
# --------------------------------------------------------------------------
STAT_KEYS = ["INT", "REF", "DEX", "TECH", "COOL", "WILL", "LUCK", "MOVE", "BODY", "EMP"]
STAT_POINTS = 60
GENDERS = {"männlich": "male", "maennlich": "male", "m": "male", "male": "male",
           "weiblich": "female", "w": "female", "f": "female", "female": "female"}
DRAFT_PATH = os.path.join(rpgpaths.SAVE_DIR, "creation_draft.json")
ROLES_PATH = os.path.join(rpgpaths.RPG_ROOT, "data", "roles.json")


def load_roles():
    return {k: v for k, v in (rpgpaths.load_json(ROLES_PATH, {}) or {}).items() if not k.startswith("_")}


def parse_form(raw):
    """'Responded with: action: create_character, cc_name: Vex, cc_look: tall, red hair, …' -> dict.
    Values may contain commas, so we split on the known 'cc_…:' keys."""
    if os.path.exists(raw):
        with open(raw, encoding="utf-8") as f:
            raw = f.read()
    raw = raw.split("Responded with:", 1)[-1]
    marks = list(re.finditer(r"(?:^|,\s*)(cc_[A-Za-z_]+|action):\s*", raw))
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(raw)
        out[m.group(1)] = raw[m.end():end].strip()
    return out


def balance_stats(stats, total=STAT_POINTS, lo=2, hi=8):
    """Sliders can't limit each other in Kai, so the sum is fixed here: the points above the
    minimum are scaled to fit, keeping the player's priorities (all maxed -> all 6)."""
    keys = list(stats)
    pool = total - lo * len(keys)
    want = {k: max(0, min(hi, stats[k]) - lo) for k in keys}
    cap = hi - lo
    if sum(want.values()) == 0:
        want = {k: 1 for k in keys}
    share, fixed = {}, {}
    free = dict(want)
    left = pool
    while free:  # water-filling: scale, pin stats that hit the cap, repeat with the rest
        scale = left / sum(free.values()) if sum(free.values()) else 0
        over = [k for k in free if free[k] * scale >= cap]
        if not over:
            share.update({k: free[k] * scale for k in free})
            break
        for k in over:
            fixed[k] = cap
            left -= cap
            free.pop(k)
    share.update(fixed)
    base = {k: int(share.get(k, 0)) for k in keys}
    rest = pool - sum(base.values())
    for k in sorted(keys, key=lambda k: (share.get(k, 0) - base[k], want[k]), reverse=True):
        if rest <= 0:
            break
        if base[k] < cap:
            base[k] += 1
            rest -= 1
    return {k: lo + base[k] for k in keys}


def validate_form(f):
    errors = []
    name = f.get("cc_name", "").strip()
    if not name:
        errors.append("Name fehlt.")
    if GENDERS.get(f.get("cc_gender", "").strip().lower()) is None:
        errors.append("Geschlecht wählen (männlich oder weiblich).")
    role = f.get("cc_role", "").split(" – ")[0].strip()
    if role not in load_roles():
        errors.append("Rolle wählen.")
    stats = {}
    for k in STAT_KEYS:
        v = _int(f.get("cc_" + k), 0)
        if not 2 <= v <= 8:
            errors.append(f"{k} muss zwischen 2 und 8 liegen (ist {v}).")
        stats[k] = v
    return errors, name, role, stats


def create_character(raw):
    state = _need_state()
    form = parse_form(raw)
    errors, name, role, stats = validate_form(form)
    if errors:
        rpgpaths.save_json(DRAFT_PATH, {"values": form, "errors": errors})
        print("NICHT ERSTELLT: " + " ".join(errors))
        print(f"GM: Formular mit den Werten erneut zeigen: python3 {rpgpaths.RPG_ROOT}/hud.py --create")
        return
    pack = load_roles()[role]
    chosen = dict(stats)
    stats = balance_stats(stats)
    changed = [f"{k} {chosen[k]}→{stats[k]}" for k in STAT_KEYS if chosen[k] != stats[k]]
    gender = GENDERS[form["cc_gender"].strip().lower()]
    max_hp = 10 + 5 * math.ceil((stats["BODY"] + stats["WILL"]) / 2)
    cyber = [{"name": n, "humanity_cost": c, "effect": e} for n, c, e in pack.get("cyberware", [])]
    max_hum = stats["EMP"] * 10
    credits = 500
    inventory, vehicles, deck = [], [], None
    for item_name, kind, effect, value in pack.get("gear", []):
        if kind == "vehicle":
            vehicles.append(item_name)
        elif kind == "deck":
            deck = {"name": item_name, "bonus": effect}
        elif item_name.endswith("Credstick") or item_name == "Credsticks":
            credits += value
        else:
            item = {"name": item_name, "type": kind, "effect": effect, "value": value}
            if kind == "weapon":
                item["slot"] = "hands"
            inventory.append(item)
    look = form.get("cc_look", "").strip()
    p = {
        "name": name, "handle": form.get("cc_handle", "").strip() or name, "role": role, "role_rank": 4,
        "gender": gender, "look": look, "stats": stats,
        "hp": max_hp, "max_hp": max_hp, "luck": {"cur": stats["LUCK"], "max": stats["LUCK"]},
        "humanity": max_hum - sum(c["humanity_cost"] for c in cyber), "max_humanity": max_hum,
        "ip": 0, "credits": credits,
        "armor": {"head": None, "body": {"name": "Kevlar-Jacke", "sp": 7, "max_sp": 7}},
        "skills": dict(pack["skills"]), "cyberware": cyber, "inventory": inventory,
        "equipped": {"head": None, "body": {"name": "Kevlar-Jacke", "bonus": "SP 7"}, "hands": None, "deck": deck},
        "conditions": [], "death_saves": 0,
    }
    if vehicles:
        p["vehicles"] = vehicles
    if role == "Netrunner":
        p["programs"] = ["Sword (3W6 gegen ICE)", "Armor (-4 Schaden)", "Eraser (+2 Tarnung)"]
    state["player"] = p
    state["character_created"] = True
    state["paused"] = False
    save_state(state)
    if look:  # portrait description for the picture library (hud.py)
        vpath = os.path.join(rpgpaths.SAVE_DIR, "visuals.json")
        vis = rpgpaths.load_json(vpath, {}) or {}
        key = re.sub(r"[^0-9a-zäöüß]+", "_", name.lower()).strip("_")
        vis.setdefault("characters", {})[key] = {"name": name, "look": look}
        vis.setdefault("locations", {})
        rpgpaths.save_json(vpath, vis)
    if os.path.exists(DRAFT_PATH):
        os.remove(DRAFT_PATH)
    print(f"ERSTELLT: {name} „{p['handle']}“ – {role}, {form['cc_gender'].strip()}. "
          f"HP {max_hp}, Menschlichkeit {p['humanity']}, Glück {stats['LUCK']}, {credits} Cr, "
          f"{len(p['skills'])} Skills, Ausrüstung: {', '.join(x['name'] for x in inventory) or '–'}"
          f"{', Fahrzeug: ' + ', '.join(vehicles) if vehicles else ''}. "
          f"Spiel läuft (paused=false). GM: jetzt die erste Szene am Startort erzählen.")
    if changed:
        print(f"Attribute automatisch anteilig auf {STAT_POINTS} Punkte ausgeglichen (Summe war "
              f"{sum(chosen.values())}): {', '.join(changed)}. Dem Spieler kurz mitteilen, nicht neu fragen.")


# --------------------------------------------------------------------------
def main(args):
    cmd = args[0] if args else ""
    a = args[1:]
    if cmd == "init":
        rpgpaths.ensure_save_dir(a[0] if a else "neon_ash")
        print(f"Spielstand bereit: {rpgpaths.SAVE_DIR}")
    elif cmd == "check" and a:
        skill_check(a[0], _int(a[1]) if len(a) > 1 else None, _int(a[2]) if len(a) > 2 else 0)
    elif cmd == "roll":
        roll_dice(_int(a[0]) if a else 0, _int(a[1]) if len(a) > 1 else None)
    elif cmd == "damage" and a:
        loc = next((x for x in a[1:] if x in ("head", "body", "kopf", "körper")), "body")
        damage(a[0], "head" if loc in ("head", "kopf") else "body", "--ap" in a)
    elif cmd == "deathsave":
        death_save()
    elif cmd == "heal" and a:
        heal(_int(a[0]))
    elif cmd == "luck" and a:
        spend_luck(-1 if a[0] in ("rest", "voll") else _int(a[0]))
    elif cmd == "humanity" and a:
        lose_humanity(a[0])
    elif cmd in ("ip", "xp") and a:
        gain_ip(_int(a[0]))
    elif cmd == "upgrade" and a:
        upgrade_skill(a[0])
    elif cmd in ("pause", "unpause", "toggle"):
        set_pause(cmd)
    elif cmd == "create" and a:
        create_character(" ".join(a))
    elif cmd == "discover" and a:
        discover(a[0])
    elif cmd == "travel" and a:
        travel(a[0], on_foot="--foot" in a)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
