"""One command per turn: the scene goes in as plain text, the finished HUD comes out.

    python3 /root/rpg/turn.py <<'EOF'
    [Narrator]: Rain drums on the window. The datapad blinks.
    [Mira|f|calm, mocking]: "You're late, runner."
    [Narrator]: She slides a chip across the table.
    ACTIONS: Take the chip | Haggle for more [Persuasion 13] | Leave
    DO: contact "Mira" "offers a job in the Dataflow bar" | item add "Data chip"
    LOG: Met Mira in the Dataflow bar, she offers a job.
    AT: Dataflow bar
    PLACE: smoky bar, neon signs, rain on the windows
    EOF

Lines starting with ACTIONS:, DO:, LOG:, AT:, PLACE: or ALERT: (Title|Text|success) are instructions.
[<skill> <DV>] behind an option: the button shows the chance, the script rolls when it is pressed.
(LOOK: and TAB: from older souls are ignored); everything else is the scene. AT is where the player is at the end of the
scene: it moves the circle on the map. PLACE describes a new place in English for its picture, painted once on arrival. The script runs the engine commands
in DO (so the HUD already shows the new numbers), stores the scene for the WebUI (voices), writes LOG to the story
log and prints the kai-ui HUD. The GM answers with exactly that block. Waiting events
(heartbeat) are shown in this HUD once, then cleared. The same call twice changes nothing twice: to correct
a DO line the script refused, run it again with the same scene.

Without a heredoc: write the same text to a file and run  python3 /root/rpg/turn.py /tmp/turn.txt
Menus without a new scene: python3 /root/rpg/hud.py --tab <character|inventory|quests|map|settings>
"""
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import i18n  # noqa: E402
import rpgpaths  # noqa: E402
import scene_tags  # noqa: E402

KEYS = ("ACTIONS", "DO", "LOG", "AT", "PLACE", "ALERT", "LOOK", "TAB")
ALIASES = {"ACTION": "ACTIONS", "AKTIONEN": "ACTIONS", "OPTIONS": "ACTIONS", "OPTIONEN": "ACTIONS", "CHANGES": "DO", "ORT": "AT", "LOCATION": "AT"}
MARKUP = r"[*_`#>\s]*"  # models like **ACTIONS:** or "- ACTIONS:"
KEY_RE = re.compile(rf"\s*(?:-\s+)?{MARKUP}({'|'.join(KEYS + tuple(ALIASES))}){MARKUP}:{MARKUP}(.*)$", re.I)
BULLET_RE = re.compile(r"\s*(?:[-*•]|\d+[.)])\s+(.+)$")


def parse(raw):
    scene, opts = [], {k: [] for k in KEYS}
    in_list = None  # after an empty "ACTIONS:" or "DO:" the entries may follow as a list
    for line in raw.splitlines():
        m = KEY_RE.match(line)
        if m:
            key, val = m.group(1).upper(), m.group(2).strip().rstrip("*_`").strip()
            key = ALIASES.get(key, key)
            in_list = key if key in ("ACTIONS", "DO") and not val else None
            if val:
                opts[key].append(val)
            continue
        b = BULLET_RE.match(line) if in_list else None
        if in_list and not line.strip():
            continue
        if b or (in_list and "|" in line and not line.lstrip().startswith("[")):
            opts[in_list].append((b.group(1) if b else line).strip().strip("*_`").strip())
            continue
        in_list = None
        scene.append(line)
    return "\n".join(scene).strip(), opts


def slug(label):
    s = re.sub(r"[\W_]+", "_", label.strip().lower()).strip("_")
    return s[:40] or "action"


CHECK_RE = re.compile(r"\s*[\[(]([^\[\]()]+)[\])]\W*$")


def option(label):
    """'Hack the drone [Hacking 13]' -> {"label": "Hack the drone", "event": …, "check": ["Hacking", 13]}."""
    import engine
    m = CHECK_RE.search(label)
    check = engine.option_check(m[1]) if m else None
    if check or m and "<" in m[1]:  # "[<skill> <DV>]": copied from the template
        label = label[:m.start()].strip()
    return {"label": label, "event": slug(label)} | ({"check": check} if check else {})


def build_args(scene, opts):
    argv = []
    if scene:
        with open(rpgpaths.SCENE_FILE, "w", encoding="utf-8") as f:
            f.write(scene + "\n")
        argv += ["--narration-file", rpgpaths.SCENE_FILE]
    labels = [x.strip() for line in opts["ACTIONS"] for x in line.split("|") if x.strip()]
    if labels:
        import json
        argv += ["--actions", json.dumps([option(x) for x in labels[:4]], ensure_ascii=False)]
    # --name=value: a text like "-3HP|Hit|error" would otherwise be read as an option and end the turn
    argv += [f"--place-look={x}" for x in opts["PLACE"][-1:]] + [f"--alert={x}" for x in opts["ALERT"]]
    return argv


def corrected(old, new):
    """The last scene once more with a better text. A new scene shares only tags and small words with it."""
    import difflib
    return difflib.SequenceMatcher(None, old.split()[:300], new.split()[:300], autojunk=False).ratio() > 0.5


def main(argv=None):
    argv = list(argv if argv is not None else sys.argv[1:])
    if argv[:1] in (["-h"], ["--help"]):  # not hud.py's options: models then try to pass the scene as arguments
        print(__doc__.split("\n\nLines starting")[0] + "\n\nNo other arguments. Run it like this, once per turn.")
        return 0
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
    import engine
    last, turn = rpgpaths.load_dict(rpgpaths.LATEST_SCENE_PATH), rpgpaths.load_dict(rpgpaths.OPEN_TURN_PATH)
    text, old = scene_tags.normalize_scene(scene), str(last.get("text") or "")
    repeated = bool(text) and (text == old or not turn and corrected(old, text))
    book, path = (last, rpgpaths.LATEST_SCENE_PATH) if repeated or not (text or turn) else (
        turn or {"action": "", "at": int(time.time()), "did": last.get("late"), "rolls": last.get("late_rolls")},
        rpgpaths.OPEN_TURN_PATH)
    did, unpaid = engine.do(opts["DO"], book.get("did") or [])
    for place in opts["AT"][-1:] if scene else []:
        engine.at(place)
    if book:  # at once: a call that is stopped halfway and repeated must not book twice
        rpgpaths.save_json(path, book | {"did": did})
    argv += [x for done in did for x in ("--did", done)]
    if unpaid:  # the scene may tell of a purchase that never happened: player and next turn get the truth
        opts["ALERT"].append(f"{i18n.t('unpaid_title')}|{unpaid}|warning")
        opts["LOG"].append(unpaid)
    logged = "\n".join(engine.last_log(5)) if repeated else ""
    for x in opts["LOG"]:
        if x not in logged:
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
