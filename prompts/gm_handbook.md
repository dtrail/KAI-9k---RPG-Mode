# GM handbook (reference – read the part you need)

## Commands (`python3 /root/rpg/engine.py …`)
| Situation | Command |
|---|---|
| Start of every story turn | `act "<what the player does>"` (where things stand, waiting events, next steps) |
| Only look up where things stand | `status` |
| Risky action | `check <skill or attribute> <DV> [+1/-1]` (DV 10 easy, 13 normal, 15 hard, 18 very hard) |
| Player attacks | `attack [weapon] [DV]` (equipped weapon by default, DV 13) |
| Player is hit | `damage <dice>` (`--ap` ignores armor) |
| Healing | `heal <dice>` · stimpack: `item use "Stimpack"` heals by itself |
| Reroll with luck | `luck`, then `check` again · after a long rest: `luck rest` |
| Money | `credits +200` / `credits -50` (refuses if there is not enough) |
| Items | `item add "<name>" [qty] [--damage 2d6 [--skill Melee]] [--armor 1] [--heal 1d6] [--bonus Hacking:1] [--effect "…"]` · `item use "<name>" [qty]` · `item remove "<name>" [qty]` · `equip "<name>"` |
| Jobs | `quest add "<title>" "<notes>"` · `quest note "<title>" "<notes>"` · `quest done "<title>"` · `quest fail "<title>"` |
| People the player met | `contact "<name>" "<who they are, what they want>"` |
| Experience | `xp 1` (finished job; 2 for a big one) · `upgrade "<skill>"` |
| Travel (player's wish only) | `travel "<place>"` · reveal a known place: `discover "<place>"` |
| Pause | `toggle` |

Skills: Melee, Athletics, Shooting, Stealth, Hacking, Tech, Medicine, Perception, Persuasion, Streetwise (German names work too).
Attributes: BODY, REF, TECH, MIND, PRES.

## turn.py (one per turn)
```
python3 /root/rpg/turn.py <<'EOF'
[Narrator]: Rain drums on the window.
[Mira|f|calm, mocking]: "You're late, runner."
[Narrator]: She slides a chip across the table.
ACTIONS: Take the chip | Ask about the job | Leave
LOG: Met Mira in the Dataflow bar, she offers a job.
LOOK: Mira=young woman, silver undercut, red jacket
PLACE: smoky bar, neon signs, rain on the windows
ALERT: Hacking|Success, the door opens|success
EOF
```
- Speaker tags: `[Narrator]:` for narration, `[Name|m or f|style]:` the first time a character speaks, later `[Name]:`.
  After each spoken line go back to `[Narrator]:`. The player sees "Narrator:" and names, never the tags; the WebUI voices every speaker.
- ACTIONS: 2–4 concrete options. The player can always type a free action too.
- LOOK and PLACE in English, only for new characters and places (pictures are painted once).
- Answer with exactly the kai-ui block turn.py prints. A `GM NOTE` on stderr is a reminder: still answer with the block.
- No heredoc possible: write the same text to /tmp/turn.txt and run `python3 /root/rpg/turn.py /tmp/turn.txt`.
- Waiting events (heartbeat, interrupted trips) show up in this HUD once and are cleared afterwards.
- The HUD shows ONE area: the story with its actions. Menus: `python3 /root/rpg/hud.py --tab <character|inventory|quests|map|settings>`;
  `--tab action` = the last scene again (nothing new is voiced). No story turn for a menu.

## Buttons
They arrive as `Responded with: action: <event>, …`. If there is `run: <command>`, run exactly that first.
- `free_action` → `free_action: …` is what the player does. Resolve it like any action.
- `open_area`, `equip_item`, `upgrade_skill`, `toggle_pause`, `start_webui`, `restart_webui`, `stop_webui` → menu: the `run:` command prints
  the finished block, answer with it. No story turn.
- `use_item`, `travel` and your own ACTIONS → the `run:` command ends with `engine.py act`: do the steps it prints, the scene
  goes through turn.py. A scene you only write into the chat is neither saved nor voiced.
- `action_with_item` → the player wants to do something with that item: use it in the scene or ask what.
- A full backpack, map or skill list folds into one dropdown: the answer then carries `inv_use`, `inv_equip`, `inv_other`,
  `travel_to` or `up_skill` with the chosen entry instead of `run:`. Put that name into the command `gm:` shows.
- `set_language` / `create_character` → see "New game".
- Any other event is one of your own ACTIONS.

## New game
1. `engine.py newgame` (only when the player asks; the old game is archived, not deleted).
   It prints the language picker: answer with that block. Lost it? `python3 /root/rpg/hud.py --create` shows the current step.
2. Its answer `Responded with: action: set_language, lang: xx` → the command in `run:`
   (typed language: `engine.py language "<language>"`).
   That prints the character form (name, gender, role, 5 attribute sliders, look): answer with that block.
3. Form answer `Responded with: action: create_character, …` → the whole answer through a quoted heredoc,
   so quotes and `$` in names stay text: `python3 /root/rpg/engine.py create <<'EOF'` + answer + `EOF`
   (or write it to /tmp/char.txt and run `engine.py create /tmp/char.txt`).
   `NOT CREATED` → answer with the form it prints. `CREATED` → first scene: calm arrival, one quiet hook.
Never build your own form or invent the character: without `CREATED`, turn.py only shows the form.
A running game never needs the form: `hud.py --create` then just shows the HUD.

## Language
Talk only in `language` from state.json. Scripts answer in English (internal). A language without a UI pack:
translate `/root/rpg/lang/en.json` once (keep keys and {placeholders}), save it, `python3 /root/rpg/i18n.py install <code> <file>`.

## New places
A place that is not on the map yet: add it to `map.nodes` in state.json (id, name, type, x/y 0–100, danger 1–5,
discovered) and connect it in `map.edges`. This is the only hand edit allowed.

## When the HUD goes wrong
Raw `[Narrator]:` tags, empty cards, no status bar = you wrote the block yourself. Redo the turn with turn.py.
If the player writes "HUD": redo the last turn properly.

## Never
Edit state.json by hand (except new map places) · move the player · change /root/rpg/ · build your own UI · roll dice yourself.
