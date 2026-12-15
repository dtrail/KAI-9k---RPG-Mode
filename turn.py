"""One command per turn: the scene goes in as plain text, the finished HUD comes out.

    python3 /root/rpg/turn.py <<'EOF'
    [Narrator]: Rain drums on the window. The datapad blinks.
    [Mira|f|calm, mocking]: "You're late, runner."
    [Narrator]: She slides a chip across the table.
    ACTIONS: Take the chip | Ask about the job | Leave
    LOG: Met Mira in the Dataflow bar, she offers a job.
    LOOK: Mira=young woman, silver undercut, red jacket
    PLACE: smoky bar, neon signs, rain on the windows
    EOF

Lines starting with ACTIONS:, LOG:, LOOK:, PLACE:, ALERT: (Title|Text|success) or TAB: are
instructions (TAB is ignored: a new scene is always shown); everything else is the scene. The script stores the scene for the WebUI (voices),
writes LOG to the story log, requests pictures and prints the kai-ui HUD. The GM answers with
exactly that block. Waiting events (heartbeat, travel) are shown in this HUD once, then cleared.

Without a heredoc: write the same text to a file and run  python3 /root/rpg/turn.py /tmp/turn.txt
Menus without a new scene: python3 /root/rpg/hud.py --tab <character|inventory|quests|map|settings>
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rpgpaths  # noqa: E402

KEYS = ("ACTIONS", "LOG", "LOOK", "PLACE", "ALERT", "TAB")
ALIASES = {"ACTION": "ACTIONS", "AKTIONEN": "ACTIONS", "OPTIONS": "ACTIONS", "OPTIONEN": "ACTIONS"}
MARKUP = r"[*_`#>\s]*"  # models like **ACTIONS:** or "- ACTIONS:"
KEY_RE = re.compile(rf"\s*(?:-\s+)?{MARKUP}({'|'.join(KEYS + tuple(ALIASES))}){MARKUP}:{MARKUP}(.*)$", re.I)
BULLET_RE = re.compile(r"\s*(?:[-*•]|\d+[.)])\s+(.+)$")


def parse(raw):
    scene, opts = [], {k: [] for k in KEYS}
    in_list = False  # after an empty "ACTIONS:" the options may follow as a list
    for line in raw.splitlines():
        m = KEY_RE.match(line)
        if m:
            key, val = m.group(1).upper(), m.group(2).strip().rstrip("*_`").strip()
            key = ALIASES.get(key, key)
            in_list = key == "ACTIONS" and not val
            if val:
                opts[key].append(val)
            continue
        b = BULLET_RE.match(line) if in_list else None
        if in_list and not line.strip():
            continue
        if b or (in_list and "|" in line and not line.lstrip().startswith("[")):
            opts["ACTIONS"].append((b.group(1) if b else line).strip().strip("*_`").strip())
            continue
        in_list = False
        scene.append(line)
    return "\n".join(scene).strip(), opts


def slug(label):
    s = re.sub(r"[\W_]+", "_", label.strip().lower()).strip("_")
    return s[:40] or "action"


def build_args(scene, opts):
    argv = []
    if scene:
        with open(rpgpaths.SCENE_FILE, "w", encoding="utf-8") as f:
            f.write(scene + "\n")
        argv += ["--narration-file", rpgpaths.SCENE_FILE]
    labels = [x.strip() for line in opts["ACTIONS"] for x in line.split("|") if x.strip()]
    if labels:
        import json
        argv += ["--actions", json.dumps([{"label": x, "event": slug(x)} for x in labels[:4]], ensure_ascii=False)]
    for x in opts["LOOK"]:
        argv += ["--look", x]
    if opts["PLACE"]:
        argv += ["--place-look", opts["PLACE"][-1]]
    for x in opts["ALERT"]:
        argv += ["--alert", x]
    if opts["TAB"]:
        argv += ["--tab", opts["TAB"][-1]]
    return argv


def main(argv=None):
    argv = list(argv if argv is not None else sys.argv[1:])
    if argv and not argv[0].startswith("-") and os.path.isfile(argv[0]):
        with open(argv.pop(0), encoding="utf-8") as f:
            raw = f.read()
    else:
        raw = rpgpaths.read_stdin()
    scene, opts = parse(raw)
    if not scene:
        print("GM NOTE: turn.py got no scene text. Pass the scene lines ([Narrator]: …) via the heredoc or a file.",
              file=sys.stderr)
    import hud
    before = rpgpaths.load_json(rpgpaths.STATE_PATH)
    if hud.no_character(before):
        return hud.main([])  # shows the setup screen; nothing is logged, painted or voiced
    if opts["LOG"]:
        import engine
        for x in opts["LOG"]:
            engine.log(x)
    code = hud.main(build_args(scene, opts) + argv)
    if scene:  # the player has seen the waiting events in this HUD
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        seen = before.get("pending_events") if isinstance(before, dict) else None
        if isinstance(st, dict) and isinstance(st.get("pending_events"), list) and st["pending_events"]:
            # only those: the heartbeat may have added one while this HUD was being made
            rest = [e for e in st["pending_events"] if e not in seen] if isinstance(seen, list) else []
            st["pending_events"] = rest
            rpgpaths.save_json(rpgpaths.STATE_PATH, st)
    return code


if __name__ == "__main__":
    sys.exit(main())
