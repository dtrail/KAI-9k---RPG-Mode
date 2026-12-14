import json
import random
import sys
import os

STATE_PATH = "/root/rpg_save/state.json"

def load_state():
    if not os.path.exists(STATE_PATH):
        return None
    with open(STATE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)

def save_state(state):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)

def roll_dice(modifier=0):
    d1 = random.randint(1, 6)
    d2 = random.randint(1, 6)
    total = d1 + d2 + modifier
    if total >= 10:
        result = "VOLLER ERFOLG (10+)"
    elif total >= 7:
        result = "TEILERFOLG (7-9)"
    else:
        result = "FEHLSCHLAG (6-)"
    print(f"2d6: [{d1}, {d2}] + ({modifier}) = {total} -> {result}")
    return total, result

def upgrade_skill(skill_name):
    state = load_state()
    if not state:
        print("State not found.")
        return
    if state["player"].get("xp", 0) < 3:
        print("Not enough XP (need 3).")
        return
    
    state["player"]["xp"] -= 3
    if "skills" not in state["player"]:
        state["player"]["skills"] = {}
    
    current = state["player"]["skills"].get(skill_name, 0)
    state["player"]["skills"][skill_name] = current + 1
    save_state(state)
    print(f"Successfully upgraded {skill_name} to +{current + 1}. XP remaining: {state['player']['xp']}")

if __name__ == "__main__":
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "roll":
            mod = int(sys.argv[2]) if len(sys.argv) > 2 else 0
            roll_dice(mod)
        elif cmd == "upgrade" and len(sys.argv) > 2:
            upgrade_skill(sys.argv[2])
