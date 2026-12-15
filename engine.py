"""Neon Ash Lite rules engine. The GM never edits state.json by hand: every change is a command.

    python3 /root/rpg/engine.py status                         # where, health, money, gear, quests, contacts, events
    python3 /root/rpg/engine.py check <skill|attribute> [DV] [mod]  # 2d6 + attribute + skill + gear
    python3 /root/rpg/engine.py attack [weapon] [DV]          # player attacks: check + weapon damage
    python3 /root/rpg/engine.py damage <dice|n> [--ap]        # player is hit (armor absorbs, --ap ignores it)
    python3 /root/rpg/engine.py heal <dice|n>
    python3 /root/rpg/engine.py luck [rest]                   # spend 1 luck = reroll; rest = refill
    python3 /root/rpg/engine.py credits <+n|-n>
    python3 /root/rpg/engine.py item add "<name>" [qty] [--type weapon|armor|consumable|tool|gear]
                               [--damage 2d6] [--armor 1] [--heal 1d6] [--bonus Skill:1] [--effect "…"] [--value n]
    python3 /root/rpg/engine.py item use|remove "<name>" [qty]
    python3 /root/rpg/engine.py equip "<name>"                # weapon or armor
    python3 /root/rpg/engine.py quest add "<title>" ["notes"] | done|fail "<title>" | note "<title>" "<notes>"
    python3 /root/rpg/engine.py contact "<name>" "<who they are / what they want>"
    python3 /root/rpg/engine.py xp <n> | upgrade "<skill>"
    python3 /root/rpg/engine.py travel "<place>" [--foot]     # ONLY on the player's own wish
    python3 /root/rpg/engine.py discover "<place>" | pause | unpause | toggle | roll <dice>
    python3 /root/rpg/engine.py init | newgame | language <name> | create "<Responded with: …>"

Output is English (for the GM). Text the player sees (items, quests, travel events) uses the game language.
"""
import os
import random
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n  # noqa: E402
import mapview  # noqa: E402
import rpgpaths  # noqa: E402

STATE_PATH = rpgpaths.STATE_PATH
SKILLS_PATH = os.path.join(rpgpaths.RPG_ROOT, "data", "skills.json")
ROLES_PATH = os.path.join(rpgpaths.RPG_ROOT, "data", "roles.json")
DRAFT_PATH = os.path.join(rpgpaths.SAVE_DIR, "creation_draft.json")
RULESET = "neon_ash_lite"
STATS = ["BODY", "REF", "TECH", "MIND", "PRES"]
STAT_MIN, STAT_MAX, STAT_POINTS = -1, 3, 4
SKILL_MAX = 4
LUCK_MAX = 3
DV_GUIDE = "DV: 10 easy, 13 normal, 15 hard, 18 very hard"
GENDERS = {"männlich": "male", "maennlich": "male", "m": "male", "male": "male",
           "weiblich": "female", "w": "female", "f": "female", "female": "female"}


def load_state():
    return rpgpaths.load_json(STATE_PATH)


def save_state(state):
    rpgpaths.save_json(STATE_PATH, state)


def _int(v, default=0):
    """'13', '+200', 'DV13', '200Cr', '-50 Cr', 2.0 -> int (models don't always write bare numbers)."""
    if isinstance(v, (int, float)):
        return int(v)
    m = re.search(r"[+-]?\s*\d+", str(v or "").replace(".", "").replace(",", ""))
    return int(m.group(0).replace(" ", "")) if m else default


def _need_state():
    state = load_state()
    if not state:
        print(f"No save in {STATE_PATH}. First run: python3 {rpgpaths.RPG_ROOT}/engine.py init")
        sys.exit(1)
    return state


def _need_char():
    """State + player for commands that change the character (Neon Ash Lite saves only)."""
    state = _need_state()
    if not state.get("character_created"):
        print("No character yet. Run: python3 /root/rpg/hud.py --create")
        sys.exit(1)
    if state.get("ruleset") != RULESET:
        print("This save uses the old rules. Tell the player: say 'new game' to start Neon Ash Lite "
              "(the old game is archived, not deleted).")
        sys.exit(1)
    return state, state["player"]


def loc(texts, lang=None):
    """{"en": .., "de": ..} -> text in the game language (fallback English)."""
    if not isinstance(texts, dict):
        return texts
    return texts.get(lang or i18n.current() or "en") or texts.get("en") or next(iter(texts.values()), "")


# --------------------------------------------------------------------------
# Dice
# --------------------------------------------------------------------------
def parse_dice(spec):
    """'2d6+1', '2W6', '1d3', '4' -> (count, sides, bonus)."""
    m = re.fullmatch(r"\s*(\d*)\s*[dDwW]\s*(\d+)\s*([+-]\s*\d+)?\s*", str(spec))
    if m:
        return int(m.group(1) or 1), int(m.group(2)), _int((m.group(3) or "0").replace(" ", ""))
    return 0, 6, _int(spec)


def roll(spec):
    """-> (total, text) e.g. (8, '2d6 [3, 5] = 8')."""
    n, sides, bonus = parse_dice(spec)
    dice = [random.randint(1, sides) for _ in range(n)]
    total = sum(dice) + bonus
    if not n:
        return total, str(total)
    return total, f"{n}d{sides} {dice}" + (f" {bonus:+d}" if bonus else "") + f" = {total}"


# --------------------------------------------------------------------------
# Skills, attributes, gear
# --------------------------------------------------------------------------
def load_skills():
    return {k: v for k, v in (rpgpaths.load_json(SKILLS_PATH, {}) or {}).items() if not k.startswith("_")}


STAT_NAMES = {"body": "BODY", "körper": "BODY", "koerper": "BODY", "reflexes": "REF", "reflex": "REF",
              "reflexe": "REF", "ref": "REF", "tech": "TECH", "technik": "TECH", "mind": "MIND",
              "verstand": "MIND", "presence": "PRES", "präsenz": "PRES", "praesenz": "PRES", "pres": "PRES"}


def resolve(name, table=None):
    """Skill or attribute name in any built-in language -> ('skill', id) | ('stat', id) | (None, None)."""
    table = table or load_skills()
    key = str(name).strip().lower()
    for sid, info in table.items():
        if key in (sid.lower(), str(info.get("de", "")).lower()):
            return "skill", sid
    if key.upper() in STATS:
        return "stat", key.upper()
    if key in STAT_NAMES:
        return "stat", STAT_NAMES[key]
    for code in i18n.available():  # translated packs: "Hackeo" etc.
        for sid in table:
            if key == i18n.t("skill_" + sid, code).lower():
                return "skill", sid
        for s in STATS:
            if key == i18n.t("stat_" + s, code).lower():
                return "stat", s
    return None, None


def skill_label(sid, lang=None):
    lang = lang or i18n.current() or "en"
    label = i18n.t("skill_" + sid, lang)
    return sid if label == "skill_" + sid else label


def gear_bonus(p, sid):
    """Tools you carry help automatically (cyberdeck +1 Hacking …) -> (bonus, [names])."""
    total, names = 0, []
    for it in p.get("inventory") or []:
        b = _int((it.get("bonus") or {}).get(sid), 0) if isinstance(it, dict) else 0
        if b:
            total += b
            names.append(it.get("name", "?"))
    return total, names


def _hurt(p):
    return 0 < _int(p.get("hp")) <= _int(p.get("max_hp")) // 3


def check(name, dv=None, mod=0, quiet=False):
    state, p = _need_char()
    kind, sid = resolve(name)
    if not kind:
        print(f"Unknown skill or attribute '{name}'. Skills: {', '.join(load_skills())}. Attributes: {', '.join(STATS)}.")
        return None
    if _int(p.get("hp")) <= 0:
        print(f"{p.get('name')} is DOWN (0 HP) and cannot act. Heal first.")
        return None
    stat = sid if kind == "stat" else load_skills()[sid]["stat"]
    attr = _int((p.get("stats") or {}).get(stat))
    lvl = _int((p.get("skills") or {}).get(sid)) if kind == "skill" else 0
    gear, tools = gear_bonus(p, sid) if kind == "skill" else (0, [])
    hurt = -1 if _hurt(p) else 0
    d1, d2 = random.randint(1, 6), random.randint(1, 6)
    total = d1 + d2 + attr + lvl + gear + hurt + mod
    parts = [f"{stat} {attr:+d}"] + ([f"skill {lvl}"] if kind == "skill" else []) \
        + ([f"gear +{gear} ({', '.join(tools)})"] if gear else []) + (["badly hurt -1"] if hurt else []) \
        + ([f"mod {mod:+d}"] if mod else [])
    head = f"CHECK {sid} ({', '.join(parts)}): 2d6 [{d1}, {d2}] → {total}"
    crit = "crit" if d1 == d2 == 6 else "fumble" if d1 == d2 == 1 else None
    if crit == "crit":
        verdict, ok = "CRITICAL SUCCESS (double six): success with a bonus", True
    elif crit == "fumble":
        verdict, ok = "CRITICAL FAILURE (double one): fails with a complication", False
    elif dv is None:
        verdict, ok = DV_GUIDE, None
    elif total >= dv:
        verdict, ok = f"SUCCESS vs DV {dv} (+{total - dv})", True
    else:
        verdict, ok = f"FAILURE vs DV {dv} ({total - dv}): fail forward – it goes wrong or succeeds at a cost", False
    if not quiet:
        luck = (p.get("luck") or {}).get("cur", 0)
        print(f"{head} → {verdict}" + (f". Luck left: {luck} (engine.py luck = reroll)" if ok is False and luck else ""))
    return ok, total, crit


# --------------------------------------------------------------------------
# Combat and health
# --------------------------------------------------------------------------
def _find_item(p, name):
    key = name.strip().lower()
    items = [it for it in p.get("inventory") or [] if isinstance(it, dict)]
    exact = [it for it in items if str(it.get("name", "")).lower() == key]
    if exact:
        return exact[0]
    part = [it for it in items if key in str(it.get("name", "")).lower()]
    return part[0] if len(part) == 1 else None


def attack(weapon=None, dv=13):
    state, p = _need_char()
    eq = p.get("equipped") or {}
    w = _find_item(p, weapon) if weapon else (_find_item(p, eq["weapon"]) if eq.get("weapon") else None)
    if weapon and not w:
        print(f"No weapon '{weapon}' in the inventory.")
        return
    skill = (w or {}).get("skill") or "Melee"
    dmg = (w or {}).get("damage") or "1d3"
    res = check(skill, dv)
    if not res:
        return
    ok, _, crit = res
    if ok:
        total, txt = roll(dmg)
        extra = ""
        if crit == "crit":
            bonus, btxt = roll("1d6")
            extra = f" + critical {btxt} = {total + bonus}"
        print(f"HIT with {(w or {}).get('name', 'bare hands')}: damage {txt}{extra}. Describe the effect on the target "
              "(a normal enemy drops after about 2 hits, a tough one after 3-4).")
    else:
        print(f"MISS with {(w or {}).get('name', 'bare hands')}.")


def damage(spec, ap=False):
    state, p = _need_char()
    raw, txt = roll(spec)
    armor = 0 if ap else _int(p.get("armor"))
    taken = max(0, raw - armor)
    p["hp"] = max(0, _int(p.get("hp")) - taken)
    conds = p.setdefault("conditions", [])
    down = i18n.t("cond_down")
    msg = f"DAMAGE {txt}" + (f" − armor {armor} = {taken}" if armor else " (armor ignored)" if ap else "") \
        + f" → HP {p['hp']}/{p.get('max_hp')}"
    if p["hp"] == 0:
        if down not in conds:
            conds.append(down)
        msg += (". DOWN: out of action. Not dead: someone can save, capture or rob them. Death only if the "
                "situation is truly lethal and nobody helps.")
    elif _hurt(p):
        msg += ". Badly hurt: -1 on all checks."
    save_state(state)
    print(msg)


def heal(spec):
    state, p = _need_char()
    amount, txt = roll(spec)
    before = _int(p.get("hp"))
    p["hp"] = min(_int(p.get("max_hp")), before + max(0, amount))
    if p["hp"] > 0:
        down = i18n.t("cond_down")
        p["conditions"] = [c for c in p.get("conditions") or [] if c != down]
    save_state(state)
    print(f"HEAL {txt} → HP {before} → {p['hp']}/{p.get('max_hp')}")


def luck(arg=None):
    state, p = _need_char()
    lk = p.setdefault("luck", {"cur": LUCK_MAX, "max": LUCK_MAX})
    if arg in ("rest", "voll", "refill"):
        lk["cur"] = lk.get("max", LUCK_MAX)
        save_state(state)
        print(f"Luck refilled: {lk['cur']}/{lk['max']}")
        return
    if _int(lk.get("cur")) <= 0:
        print("No luck left. Luck refills after a long rest (engine.py luck rest).")
        return
    lk["cur"] = _int(lk["cur"]) - 1
    save_state(state)
    print(f"Luck spent ({lk['cur']}/{lk.get('max', LUCK_MAX)} left): reroll the last check with engine.py check.")


# --------------------------------------------------------------------------
# Money, items, quests, contacts, progress
# --------------------------------------------------------------------------
def credits(delta):
    state, p = _need_char()
    d = _int(delta)
    have = _int(p.get("credits"))
    if have + d < 0:
        print(f"NOT ENOUGH CREDITS: has {have} Cr, needs {-d} Cr. Nothing changed.")
        return
    p["credits"] = have + d
    save_state(state)
    print(f"CREDITS {have} {d:+d} = {p['credits']} Cr")


def _opts(args):
    """['Stim', '2', '--heal', '1d6'] -> (positional, {heal: 1d6})."""
    pos, kw, i = [], {}, 0
    while i < len(args):
        if args[i].startswith("--") and i + 1 < len(args):
            kw[args[i][2:]] = args[i + 1]
            i += 2
        else:
            pos.append(args[i])
            i += 1
    return pos, kw


def item(args):
    state, p = _need_char()
    if not args:
        print("item add|use|remove \"<name>\" [qty] …")
        return
    op, rest = args[0], args[1:]
    pos, kw = _opts(rest)
    if not pos:
        print("Item name missing.")
        return
    name, qty = pos[0], max(1, _int(pos[1], 1)) if len(pos) > 1 else 1
    inv = p.setdefault("inventory", [])
    it = _find_item(p, name)
    if op == "add":
        same = next((x for x in inv if isinstance(x, dict) and str(x.get("name", "")).lower() == name.lower()), None)
        if same:  # exact name only: "Stim" must not stack onto "Stimpack"
            same["qty"] = _int(same.get("qty"), 1) + qty
            save_state(state)
            print(f"ITEM +{qty} {same['name']} (now {same['qty']})")
            return
        new = {"name": name, "type": kw.get("type", "consumable" if "heal" in kw else "gear")}
        for k in ("damage", "heal", "effect"):
            if k in kw:
                new[k] = kw[k]
        if "armor" in kw:
            new["armor"] = _int(kw["armor"])
            new["type"] = "armor"
        if "damage" in kw:
            new["type"] = "weapon"
            new["skill"] = kw.get("skill", "Melee" if "melee" in kw.get("type", "") else "Shooting")
        if "bonus" in kw and ":" in kw["bonus"]:
            sk, b = kw["bonus"].split(":", 1)
            kind, sid = resolve(sk)
            if kind == "skill":
                new["bonus"] = {sid: _int(b, 1)}
        if "value" in kw:
            new["value"] = _int(kw["value"])
        if qty > 1 or new["type"] == "consumable":
            new["qty"] = qty
        inv.append(new)
        save_state(state)
        print(f"ITEM ADDED: {name}" + (f" x{qty}" if qty > 1 else "") + f" ({new['type']})")
        return
    if not it:
        print(f"'{name}' is not in the inventory. Nothing changed. Inventory: "
              + (", ".join(str(x.get('name')) for x in inv if isinstance(x, dict)) or "empty"))
        return
    if op == "use":
        if it.get("type") != "consumable":
            print(f"'{it['name']}' is not used up ({it.get('type')}). Just narrate using it.")
            return
        it["qty"] = _int(it.get("qty"), 1) - 1
        if it["qty"] <= 0:
            inv.remove(it)
        save_state(state)
        left = it["qty"] if it["qty"] > 0 else 0
        print(f"USED {it['name']} ({left} left)")
        if it.get("heal"):
            heal(it["heal"])
        return
    if op == "remove":
        if it.get("qty") and _int(it["qty"]) > qty:
            it["qty"] = _int(it["qty"]) - qty
        else:
            inv.remove(it)
            eq = p.get("equipped") or {}
            for slot in ("weapon", "armor"):
                if eq.get(slot) == it["name"]:
                    eq[slot] = None
                    if slot == "armor":
                        p["armor"] = 0
        save_state(state)
        print(f"ITEM REMOVED: {it['name']}" + (f" x{qty}" if qty > 1 else ""))
        return
    print(f"Unknown item operation '{op}'.")


def equip(name):
    state, p = _need_char()
    it = _find_item(p, name)
    if not it:
        print(f"'{name}' is not in the inventory.")
        return
    eq = p.setdefault("equipped", {"weapon": None, "armor": None})
    if it.get("type") == "weapon":
        eq["weapon"] = it["name"]
    elif it.get("type") == "armor":
        eq["armor"] = it["name"]
        p["armor"] = _int(it.get("armor"))
    else:
        print(f"'{it['name']}' can't be equipped (only weapons and armor).")
        return
    save_state(state)
    print(f"EQUIPPED: {it['name']}" + (f" (armor {p['armor']})" if it.get("type") == "armor" else ""))


def quest(args):
    state = _need_state()
    if len(args) < 2:
        print('quest add "<title>" ["notes"] | done|fail "<title>" | note "<title>" "<notes>"')
        return
    op, title = args[0], args[1]
    qs = state.setdefault("quests", [])
    found = next((q for q in qs if isinstance(q, dict) and str(q.get("title", "")).lower() == title.lower()), None)
    if not found and op != "add":  # unique part of the title is enough
        part = [q for q in qs if isinstance(q, dict) and title.lower() in str(q.get("title", "")).lower()]
        found = part[0] if len(part) == 1 else None
    if op == "add":
        if found:
            print(f"Quest already exists: {found['title']}")
            return
        qs.append({"title": title, "notes": args[2] if len(args) > 2 else "", "status": "active"})
        msg = f"QUEST ADDED: {title}"
    elif not found:
        print(f"No quest '{title}'. Active: " + ", ".join(q.get("title", "?") for q in qs if isinstance(q, dict)))
        return
    elif op in ("done", "fail"):
        found["status"] = "done" if op == "done" else "failed"
        msg = f"QUEST {found['status'].upper()}: {found['title']}" + (
            ". Reward XP with engine.py xp 1 (2 for a big one)." if op == "done" else "")
    elif op == "note":
        found["notes"] = args[2] if len(args) > 2 else ""
        msg = f"QUEST NOTE: {found['title']}"
    else:
        print(f"Unknown quest operation '{op}'.")
        return
    save_state(state)
    print(msg)


def contact(name, note):
    """NPCs the player met, so the GM remembers who they are and what they want."""
    state = _need_state()
    state.setdefault("contacts", {})[name] = note
    save_state(state)
    print(f"CONTACT: {name} – {note}")


def xp(amount):
    state, p = _need_char()
    p["xp"] = _int(p.get("xp")) + _int(amount)
    save_state(state)
    print(f"XP +{_int(amount)} → {p['xp']}")


def upgrade(name):
    state, p = _need_char()
    kind, sid = resolve(name)
    if kind != "skill":
        print(f"Unknown skill '{name}'. Skills: {', '.join(load_skills())}.")
        return
    cur = _int((p.get("skills") or {}).get(sid))
    if cur >= SKILL_MAX:
        print(f"{sid} is already at the maximum ({SKILL_MAX}).")
        return
    cost = cur + 1
    if _int(p.get("xp")) < cost:
        print(f"Not enough XP: {sid} {cur} → {cur + 1} costs {cost} XP, has {_int(p.get('xp'))}.")
        return
    p.setdefault("skills", {})[sid] = cur + 1
    p["xp"] = _int(p.get("xp")) - cost
    save_state(state)
    print(f"UPGRADE {sid} {cur} → {cur + 1} (-{cost} XP, {p['xp']} left)")


def status():
    """Everything the GM needs for the next scene in a few lines; hands over waiting events once."""
    state = _need_state()
    p = state.get("player") or {}
    where = (state.get("location") or {}).get("name") if isinstance(state.get("location"), dict) else state.get("location")
    inv = ", ".join(f"{i.get('name')}" + (f" x{i['qty']}" if i.get("qty", 1) != 1 else "")
                    for i in p.get("inventory") or [] if isinstance(i, dict)) or "–"
    quests = "; ".join(f"{q.get('title')} ({q.get('notes', '')})" for q in state.get("quests") or []
                       if isinstance(q, dict) and q.get("status") == "active") or "–"
    contacts = "; ".join(f"{k}: {v}" for k, v in (state.get("contacts") or {}).items()) or "–"
    print(f"{p.get('name')} ({p.get('role')}) at {where}, {state.get('world_time') or 'tick ' + str(state.get('world_tick', 0))}. "
          f"HP {p.get('hp')}/{p.get('max_hp')}, armor {p.get('armor', 0)}, {p.get('credits', 0)} Cr, "
          f"luck {(p.get('luck') or {}).get('cur', 0)}, XP {p.get('xp', 0)}"
          + (f", conditions: {', '.join(p['conditions'])}" if p.get("conditions") else "") + ".")
    print(f"Gear: {inv}. Active quests: {quests}. Contacts: {contacts}.")
    events = state.get("pending_events") or []
    if events:
        print("WAITING EVENTS (weave them into this scene; they are now cleared): " + " | ".join(map(str, events)))
        state["pending_events"] = []
        save_state(state)
    if state.get("paused"):
        print("Game is PAUSED (toggle_pause button or engine.py unpause).")


def log(text):
    state = load_state() or {}
    when = state.get("world_time") or f"tick {state.get('world_tick', 0)}"
    with open(rpgpaths.LOG_PATH, "a", encoding="utf-8") as f:
        f.write(f"- [{when}] {text.strip()}\n")


def set_pause(mode):
    state = _need_state()
    state["paused"] = (not state.get("paused", False)) if mode == "toggle" else (mode == "pause")
    save_state(state)
    print("paused" if state["paused"] else "running")


# --------------------------------------------------------------------------
# Map (fog of war) and travel
# --------------------------------------------------------------------------
def find_node(state, ref):
    nodes = (state.get("map") or {}).get("nodes") or []
    ref_l = ref.strip().lower()
    for n in nodes:
        if ref_l in (str(n.get("id", "")).lower(), str(n.get("name", "")).lower()):
            return n
    hits = [n for n in nodes if ref_l in str(n.get("name", "")).lower()]
    return hits[0] if len(hits) == 1 else None


def discover(ref):
    state = _need_state()
    node = find_node(state, ref)
    if not node:
        print(f"Place '{ref}' is not on the map. New place? Add it to map.nodes in state.json "
              f"(id, name in the game language, type, x 0-100, y 0-100, danger, discovered) and connect it in map.edges.")
        return
    if node.get("discovered"):
        print(f"'{node['name']}' is already discovered.")
        return
    node["discovered"] = True
    save_state(state)
    print(f"Discovered: {node['name']}")


TRAVEL_EVENTS = [(3, "ev_ambush"), (5, "ev_checkpoint"), (6, "ev_turf"), (7, "ev_drone"),
                 (8, "ev_accident"), (10, "ev_contact"), (12, "ev_find")]  # 2d6 -> event kind


def travel_event(danger, vehicle):
    """One leg of a trip: 2d6, an event happens at <= 2 + danger (vehicle -1) -> (event | None, text)."""
    d = random.randint(1, 6) + random.randint(1, 6)
    limit = 2 + danger - (1 if vehicle else 0)
    txt = f"travel roll 2d6 = {d} (event at ≤ {limit})"
    if d > limit:
        return None, txt
    kind = random.randint(1, 6) + random.randint(1, 6)
    key = next(k for mx, k in TRAVEL_EVENTS if kind <= mx)
    return {"title": i18n.t(key), "hint": i18n.t(key + "_hint"), "key": key}, txt + f" → EVENT ({key[3:]})"


def travel(target, on_foot=False):
    """Only for the player's OWN travel decision. Walks the route leg by leg; an event stops the trip."""
    state = _need_state()
    p = state.get("player") or {}
    vehicle = bool(p.get("vehicles")) and not on_foot
    cost = 1 if vehicle else 2
    if not (state.get("map") or {}).get("nodes"):
        return travel_simple(state, target, cost)
    node = find_node(state, target)
    if not node or not node.get("discovered"):
        print(f"Unknown destination: {target}. Discover it first (engine.py discover).")
        return
    here, between = mapview.position(state)
    if here == node["id"]:
        print(f"Already there: {node['name']}.")
        return
    path = mapview.route(state, list(between) if between else [here], node["id"])
    if not path:
        print(f"No known road to {node['name']}. Discover the places in between first.")
        return
    lines, ticks = [], 0
    if between:  # half a road already behind us
        ticks += max(1, cost // 2)
        lines.append(f"rest of the road to {find_node(state, path[0])['name']}: {max(1, cost // 2)} tick(s)")
    stop = None
    for i, (a, b) in enumerate(zip(path, path[1:])):
        na, nb = find_node(state, a), find_node(state, b)
        ev, txt = travel_event(max(_int(na.get("danger"), 1), _int(nb.get("danger"), 1)), vehicle)
        lines.append(f"{na['name']} → {nb['name']}: {txt}")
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
            where = i18n.t("where_between", a=na["name"], b=nb["name"])
            state["location"] = {"name": i18n.t("on_the_road", a=na["name"].split(" – ")[0], b=nb["name"].split(" – ")[0]),
                                 "node": None, "between": [a, b], "danger_level": danger, "notes": ""}
        else:
            where = i18n.t("where_held", a=na["name"])
            state["location"] = {"name": na["name"], "node": a, "danger_level": _int(na.get("danger"), 1), "notes": ""}
        state.setdefault("pending_events", []).append(
            i18n.t("trip_interrupted", target=node["name"], title=ev["title"], where=where, hint=ev["hint"]))
        result = (f"INTERRUPTED: {ev['title']} – {where}. Destination {node['name']} NOT reached. "
                  f"Play the event now; travel on only if the player wants to.")
    else:
        state["location"] = {"name": node["name"], "node": node["id"], "danger_level": _int(node.get("danger"), 1), "notes": ""}
        result = f"Arrived: {node['name']}"
    state["world_tick"] = state.get("world_tick", 0) + ticks
    save_state(state)
    print("\n".join(lines + [f"{result} (+{ticks} ticks, {'vehicle' if vehicle else 'on foot'})"]))


def travel_simple(state, target, cost):
    """Worlds without a map: free-text places."""
    known = state.get("discovered_sectors") or []
    if known and target not in known:
        print(f"Unknown place: {target}. Known: {', '.join(known)}")
        return
    old = state.get("location") if isinstance(state.get("location"), dict) else {}
    state["location"] = {"name": target, "danger_level": old.get("danger_level", 1), "notes": ""}
    state["world_tick"] = state.get("world_tick", 0) + cost
    save_state(state)
    print(f"Arrived: {target} (+{cost} ticks)")


# --------------------------------------------------------------------------
# Character creation (form from `hud.py --create`)
# --------------------------------------------------------------------------
def gender_from(value):
    v = str(value or "").strip().lower()
    if v in GENDERS:
        return GENDERS[v]
    for code in i18n.available():  # "masculino" etc. from installed packs
        if v == i18n.t("male", code).lower():
            return "male"
        if v == i18n.t("female", code).lower():
            return "female"
    return None


def load_roles():
    return {k: v for k, v in (rpgpaths.load_json(ROLES_PATH, {}) or {}).items() if not k.startswith("_")}


def parse_form(raw):
    """'Responded with: action: create_character, cc_name: Vex, cc_look: tall, red hair, …' -> dict.
    Values may contain commas, so we split on the known 'cc_…:' keys."""
    if os.path.exists(raw):
        with open(raw, encoding="utf-8") as f:
            raw = f.read()
    raw = raw.split("Responded with:", 1)[-1]
    marks = list(re.finditer(r"(?:^|,\s*)(cc_[A-Za-z_]+|action|gm):\s*", raw))
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(raw)
        out[m.group(1)] = raw[m.end():end].strip()
    return out


def balance_stats(stats, total=STAT_POINTS, lo=STAT_MIN, hi=STAT_MAX):
    """Sliders can't limit each other in Kai, so the sum is fixed here: the points above the
    minimum are scaled to fit, keeping the player's priorities (all maxed -> evenly spread)."""
    keys = list(stats)
    pool = total - lo * len(keys)
    want = {k: max(0, min(hi, stats[k]) - lo) for k in keys}
    cap = hi - lo
    if sum(want.values()) == 0:
        want = {k: 1 for k in keys}
    share, fixed, free, left = {}, {}, dict(want), pool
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
        errors.append(i18n.t("err_name"))
    if gender_from(f.get("cc_gender")) is None:
        errors.append(i18n.t("err_gender"))
    role = f.get("cc_role", "").split(" – ")[0].strip()
    if role not in load_roles():
        errors.append(i18n.t("err_role"))
    stats = {}
    for k in STATS:
        v = _int(f.get("cc_" + k), 0)
        if not STAT_MIN <= v <= STAT_MAX:
            errors.append(i18n.t("err_stat", stat=k, v=v))
        stats[k] = v
    return errors, name, role, stats


def create_character(raw):
    state = _need_state()
    form = parse_form(raw)
    errors, name, role, stats = validate_form(form)
    if errors:
        rpgpaths.save_json(DRAFT_PATH, {"values": form, "errors": errors})
        print("NOT CREATED: " + " ".join(errors))
        print(f"GM: show the form again (it keeps the values): python3 {rpgpaths.RPG_ROOT}/hud.py --create")
        return
    lang = i18n.current(state) or "en"
    pack = load_roles()[role]
    chosen = dict(stats)
    stats = balance_stats(stats)
    changed = [f"{k} {chosen[k]:+d}→{stats[k]:+d}" for k in STATS if chosen[k] != stats[k]]
    inventory, vehicles, weapon, armor_item = [], [], None, None
    for g in pack.get("gear", []):
        it = {"name": loc(g["name"], lang), "type": g["kind"], "effect": loc(g["effect"], lang), "value": g["value"]}
        for k in ("damage", "skill", "armor", "heal", "bonus", "qty"):
            if k in g:
                it[k] = g[k]
        if g["kind"] == "vehicle":
            vehicles.append(it["name"])
            continue
        inventory.append(it)
        if g["kind"] == "weapon" and not weapon:
            weapon = it["name"]
        if g["kind"] == "armor" and not armor_item:
            armor_item = it
    look = form.get("cc_look", "").strip()
    max_hp = 10 + 2 * stats["BODY"]
    p = {
        "name": name, "handle": form.get("cc_handle", "").strip() or name, "role": role,
        "gender": gender_from(form["cc_gender"]), "look": look, "stats": stats,
        "skills": dict(pack["skills"]), "hp": max_hp, "max_hp": max_hp,
        "armor": _int((armor_item or {}).get("armor")), "luck": {"cur": LUCK_MAX, "max": LUCK_MAX},
        "credits": pack.get("credits", 300), "xp": 0, "inventory": inventory,
        "equipped": {"weapon": weapon, "armor": (armor_item or {}).get("name")},
        "cyberware": [{"name": loc(c["name"], lang), "effect": loc(c["effect"], lang)} for c in pack.get("cyberware", [])],
        "conditions": [],
    }
    if vehicles:
        p["vehicles"] = vehicles
    state["player"] = p
    state["ruleset"] = RULESET
    state["character_created"] = True
    state["paused"] = False
    state.setdefault("language", lang)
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
    print(f"CREATED: {name} \"{p['handle']}\" – {role}, {p['gender']}. HP {max_hp}, armor {p['armor']}, "
          f"{p['credits']} Cr, gear: {', '.join(x['name'] for x in inventory) or '–'}"
          f"{', vehicle: ' + ', '.join(vehicles) if vehicles else ''}. Game running. "
          f"GM: now the first scene in {i18n.name(lang)}: a calm welcome at the starting place, "
          "one quiet hook, no danger yet.")
    if changed:
        print(f"Attributes were adjusted to {STAT_POINTS} points automatically: {', '.join(changed)}. "
              "Tell the player briefly, don't ask again.")


def set_language(raw):
    """Game language. Before character creation the world is re-created in that language."""
    code = i18n.normalize(raw)
    if not code:
        print(f"Unknown language '{raw}'. Use a name (English, Deutsch, Español …) or a code (en, de, es …).")
        return
    state = load_state() or {}
    if not state.get("character_created"):
        rpgpaths.ensure_save_dir(state.get("template", "neon_ash") if state else "neon_ash", code, overwrite=True)
        state = load_state()
    state["language"] = code
    save_state(state)
    i18n._cache.clear()
    print(f"LANGUAGE: {i18n.name(code)} ({code}). From now on talk to the player in {i18n.name(code)}.")
    if not i18n.has_pack(code):
        print(f"No UI pack for {code} yet: buttons and menus stay English until you install one. "
              + i18n.translate_instructions(code))
    if not state.get("character_created"):
        print(f"Next: python3 {rpgpaths.RPG_ROOT}/hud.py --create  (character form in {i18n.name(code)})")


GAME_FILES = ("state.json", "log.md", "rules.md", "visuals.json", "characters.json", "latest_scene.json",
              "creation_draft.json", ".mode_tip_shown", "images", "backups")


def new_game(template=None):
    """Archive everything that belongs to the current game and start a fresh one.
    Kept: settings (API keys), offline voices, language packs, the voice catalog."""
    old = load_state() or {}
    dest = os.path.join(rpgpaths.SAVE_DIR, "archive", time.strftime("%Y%m%d-%H%M%S"))
    moved = []
    for name in GAME_FILES:
        src = os.path.join(rpgpaths.SAVE_DIR, name)
        if os.path.exists(src):
            os.makedirs(dest, exist_ok=True)
            shutil.move(src, os.path.join(dest, name))
            moved.append(name)
    try:  # the old scene must not end up in the new game
        os.remove(rpgpaths.SCENE_FILE)
    except OSError:
        pass
    rpgpaths.ensure_save_dir(template or old.get("template") or "neon_ash", "en", overwrite=True)
    i18n._cache.clear()
    who = (old.get("player") or {}).get("name") if isinstance(old.get("player"), dict) else None
    print((f"OLD GAME ARCHIVED{' (' + who + ')' if who else ''}: {dest}\n" if moved else "")
          + "NEW GAME ready, language not chosen yet. Forget everything about earlier games. "
          f"Next: python3 {rpgpaths.RPG_ROOT}/hud.py --create (language picker, then the character form).")


def init(args):
    lang = args[args.index("--lang") + 1] if "--lang" in args and args.index("--lang") + 1 < len(args) else None
    names = [x for x in args if not x.startswith("--") and x != lang]
    rpgpaths.ensure_save_dir(names[0] if names else "neon_ash", i18n.normalize(lang) or "en")
    st = load_state() or {}
    if lang and not st.get("language"):
        st["language"] = i18n.normalize(lang)
        save_state(st)
    who = (st.get("player") or {}).get("name") if isinstance(st.get("player"), dict) else None
    if st.get("character_created"):
        print(f"Save ready. Running game, character {who or '?'} exists: CONTINUE the story "
              f"(python3 {rpgpaths.RPG_ROOT}/turn.py). No character creation.")
    else:
        print(f"Save ready. No character yet: python3 {rpgpaths.RPG_ROOT}/hud.py --create")


# --------------------------------------------------------------------------
def main(args):
    cmd = args[0].lower() if args else ""
    a = args[1:]
    if cmd == "init":
        init(a)
    elif cmd in ("newgame", "new_game", "new"):
        new_game(a[0] if a else None)
    elif cmd == "language" and a:
        set_language(" ".join(a))
    elif cmd == "create" and a:
        create_character(" ".join(a))
    elif cmd == "check" and a:
        nums = [x for x in a[1:] if re.fullmatch(r"(?i)(dv|sw)?[+-]?\d+", x)]
        name = " ".join([a[0]] + [x for x in a[1:] if x not in nums])
        if not resolve(name)[0]:
            name = a[0]
        check(name, _int(nums[0], None) if nums else None, _int(nums[1]) if len(nums) > 1 else 0)
    elif cmd == "attack":
        nums = [x for x in a if re.fullmatch(r"(?i)(dv|sw)?\d+", x)]
        words = [x for x in a if x not in nums]
        attack(" ".join(words) or None, _int(nums[0]) if nums else 13)
    elif cmd == "damage" and a:
        damage(a[0], "--ap" in a)
    elif cmd == "heal" and a:
        heal(a[0])
    elif cmd == "luck":
        luck(a[0] if a else None)
    elif cmd == "credits" and a:
        credits(a[0])
    elif cmd == "item":
        item(a)
    elif cmd == "equip" and a:
        equip(" ".join(a))
    elif cmd == "quest":
        quest(a)
    elif cmd == "contact" and len(a) >= 2:
        contact(a[0], " ".join(a[1:]))
    elif cmd == "xp" and a:
        xp(a[0])
    elif cmd == "upgrade" and a:
        upgrade(" ".join(a))
    elif cmd == "status":
        status()
    elif cmd == "log" and a:
        log(" ".join(a))
        print("logged")
    elif cmd == "roll" and a:
        print(roll(a[0])[1])
    elif cmd in ("pause", "unpause", "toggle"):
        set_pause(cmd)
    elif cmd == "discover" and a:
        discover(" ".join(a))
    elif cmd == "travel" and a:
        travel(" ".join(x for x in a if x != "--foot"), on_foot="--foot" in a)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
