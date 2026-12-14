"""Rules helper for the GM. All commands read/write the save dir (rpgpaths.SAVE_DIR).

    python3 /root/rpg/engine.py init                 # create save dir from templates (never overwrites)
    python3 /root/rpg/engine.py roll <mod> [DV]      # 2d6 + mod, optional difficulty value
    python3 /root/rpg/engine.py upgrade <skill>      # +1 skill (3/4/6 XP, see rules.md)
    python3 /root/rpg/engine.py pause|unpause|toggle # pause state (HUD event toggle_pause)
    python3 /root/rpg/engine.py travel "<sector>"    # move + tick cost (HUD event travel)
"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpgpaths  # noqa: E402

STATE_PATH = rpgpaths.STATE_PATH


def load_state():
    return rpgpaths.load_json(STATE_PATH)


def save_state(state):
    rpgpaths.save_json(STATE_PATH, state)


def roll_dice(modifier=0, dv=None):
    d1 = random.randint(1, 6)
    d2 = random.randint(1, 6)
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
    return total, result


def _player(state):
    """Neon Ash saves keep character values under "player"; flat saves at top level."""
    return state["player"] if isinstance(state.get("player"), dict) else state


SKILL_COSTS = {0: 3, 1: 4, 2: 6}  # rules.md: new skill 3 XP, +1->+2 4 XP, +2->+3 6 XP


def upgrade_skill(skill_name):
    state = load_state()
    if not state:
        print("State not found.")
        return
    p = _player(state)
    skills = p.setdefault("skills", {})
    current = int(float(str(skills.get(skill_name, 0)).replace("+", "") or 0))
    if current >= 3:
        print(f"{skill_name} ist bereits auf +3 (Maximum).")
        return
    cost = SKILL_COSTS[current]
    if p.get("xp", 0) < cost:
        print(f"Nicht genug XP: {skill_name} +{current + 1} kostet {cost} XP, vorhanden {p.get('xp', 0)}.")
        return
    p["xp"] -= cost
    # keep the save's number style (Neon Ash: ints, old saves: "+1" strings)
    skills[skill_name] = current + 1 if isinstance(skills.get(skill_name, 0), int) else f"+{current + 1}"
    save_state(state)
    print(f"{skill_name} auf +{current + 1} gesteigert (-{cost} XP). XP übrig: {p['xp']}")


def set_pause(mode):
    state = load_state()
    if not state:
        print("State not found.")
        return
    state["paused"] = (not state.get("paused", False)) if mode == "toggle" else (mode == "pause")
    save_state(state)
    print("paused" if state["paused"] else "running")


def travel(target):
    state = load_state()
    if not state:
        print("State not found.")
        return
    known = state.get("discovered_sectors") or []
    if known and target not in known:
        print(f"Unbekannter Sektor: {target}")
        return
    cost = 1 if _player(state).get("vehicles") or state.get("vehicles") else 2
    if isinstance(state.get("location"), dict):
        state["location"] = {"name": target, "danger_level": state["location"].get("danger_level", 1), "notes": ""}
    else:
        state["location"] = target
    state["world_tick"] = state.get("world_tick", 0) + cost
    save_state(state)
    print(f"Gereist nach {target} (+{cost} Ticks, jetzt Tick {state['world_tick']})")


if __name__ == "__main__":
    args = sys.argv[1:]
    cmd = args[0] if args else ""
    if cmd == "init":
        rpgpaths.ensure_save_dir()
        print(f"Save dir ready: {rpgpaths.SAVE_DIR}")
    elif cmd == "roll":
        mod = int(args[1]) if len(args) > 1 else 0
        dv = int(args[2]) if len(args) > 2 else None
        roll_dice(mod, dv)
    elif cmd == "upgrade" and len(args) > 1:
        upgrade_skill(args[1])
    elif cmd in ("pause", "unpause", "toggle"):
        set_pause(cmd)
    elif cmd == "travel" and len(args) > 1:
        travel(args[1])
    else:
        print(__doc__)
