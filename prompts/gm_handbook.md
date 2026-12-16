# GM handbook (reference – read the part you need)

## Commands (`python3 /root/rpg/engine.py …`)
| Situation | Command |
|---|---|
| Start of every story turn | `act "<what the player does>"` (story so far, where things stand, waiting events, next steps) |
| The player uses an item | `act --use "<item>"` (starts the turn and does it) |
| Only look up where things stand | `status` |
| Risky action the script has not rolled yet | `check <skill or attribute> <DV> [+1/-1]` (DV 10 easy, 13 normal, 15 hard, 18 very hard). The HUD shows every roll above the scene by itself: no numbers in the text, they would be voiced |
| Player attacks | `attack [weapon] [DV]` (equipped weapon by default, DV 13) |
| Player is hit | `damage <dice>` (`--ap` ignores armor) |
| Healing | `heal <dice>` · stimpack: `item use "Stimpack"` heals by itself |
| Wounds and trouble that last | `condition add "broken arm"` · `condition remove "broken arm"` (the HUD always shows them) |
| Reroll with luck | `luck`, then `check` again · after a long rest: `luck rest` |
| Money | `credits +200` / `credits -50` (refuses if there is not enough) |
| Items | `item add "<name>" [qty] [--damage 2d6 [--skill Melee]] [--armor 1] [--heal 1d6] [--bonus Hacking:1] [--effect "…"]` · `item use "<name>" [qty]` · `item remove "<name>" [qty]` · `equip "<name>"` |
| Jobs | `quest add "<title>" "<notes>"` · `quest note "<title>" "<notes>"` · `quest done "<title>"` · `quest fail "<title>"` |
| People the player met | `contact "<name>" "<who they are, what they want>"` |
| Experience | `xp 1` (finished job; 2 for a big one) · `upgrade "<skill>"` |
| Where the player is | the `AT:` line of turn.py, every turn · the player only hears of a place: `discover "<place>"` |
| Pause | `toggle` (a new action of the player ends it by itself) |

Skills: Melee, Athletics, Shooting, Stealth, Hacking, Tech, Medicine, Perception, Persuasion, Streetwise (German names work too).
Attributes: BODY, REF, TECH, MIND, PRES.

## turn.py (one per turn)
```
python3 /root/rpg/turn.py <<'EOF'
[Narrator]: Rain drums on the window.
[Mira|f|calm, mocking]: "You're late, runner."
[Narrator]: She slides a chip across the table.
ACTIONS: Take the chip | Haggle for more [Persuasion 13] | Leave
DO: item add "Data chip" | contact "Mira" "offers a job in the Dataflow bar"
LOG: Met Mira in the Dataflow bar, she offers a job.
AT: Dataflow bar
PLACE: smoky bar, neon signs, rain on the windows
ALERT: Hacking|Success, the door opens|success
EOF
```
- Speaker tags: `[Narrator]:` for narration, `[Name|m or f|style]:` the first time a character speaks, later `[Name]:`.
  After each spoken line go back to `[Narrator]:`. The player sees "Narrator:" and names, never the tags; the WebUI voices every speaker.
- ACTIONS: 2–4 concrete options of 2–6 words. The player can always type a free action too. Behind every option that could fail put
  the check: `[<skill> <DV>]`, in a fight `[attack <DV>]`. The button then shows the chance roughly (🟢 🟡 🔴), worked out from the
  character, and `act` rolls when it is pressed: `ROLLED` stands in its output, that result counts. Mix safe and risky options.
- DO: what this scene changes, engine commands separated by `|`: damage, heal, credits, item, equip, quest, contact,
  condition, xp, luck, discover. They run before the HUD is made, so it already shows the new numbers.
  What you ran as a command of its own in this turn is not repeated here. `DO failed` / `DO skipped` in the output = that one
  change was not made: correct the line and run turn.py again with the same scene, nothing is booked or voiced twice.
  `NOT ENOUGH CREDITS`: nothing was paid, so the items in this DO line were not handed over either; the HUD tells the player.
- Your memory is not the save. A wound, money, an item, a job or a person that stands only in the text is gone in the next chat.
- AT: where the player is at the end of the scene, in every scene. `act` lists the places of the map: copy the name if the player is
  there (a place not found yet appears on the map with it). Anywhere else, e.g. on the way or in a side street: a short name of your own.
- Going somewhere is part of the story, there are no travel buttons. Calm: tell the way in a sentence or two. With a threat in the scene
  (pursuers, a fight, an alarm) roll first; a failure means: stopped on the way, hurt or followed. AT is then where the player really is.
- PLACE in English, only when the player reaches a new place: its picture is painted once and shown whenever they come back.
- Answer with exactly the kai-ui block turn.py prints. A `GM NOTE` on stderr is a reminder: still answer with the block.
- No heredoc possible: write the same text to /tmp/turn.txt and run `python3 /root/rpg/turn.py /tmp/turn.txt`.
- Waiting events (heartbeat) show up in this HUD once and are cleared afterwards.
- Every HUD carries the story and the quests; the player switches them without you. `hud.py` without a new scene shows the last one again:
  `python3 /root/rpg/hud.py --tab <action|quests>` opens that tab first. Pages of their own: `--tab character` (with the inventory),
  `--tab map`, `--tab settings` and, with every entry plus the rare actions (equip, spend XP), `--tab <character|inventory|quests> --all`.

## Buttons
They arrive as `Responded with: run: <command>, gm: <what to do with it>, …`. Run exactly that command first, every time, then:
- `gm: story turn: …` → the command is `engine.py act …`: do the steps it prints, the scene goes through turn.py. A scene you only
  write into the chat is neither saved nor voiced. `MISSED TURN` = that has happened: make up for it in DO and LOG.
- `put the chosen entry in for <inv_use>` → a dropdown: the chosen entry follows in the message
  (`inv_use: Stimpack`). Put it into the command in place of `<inv_use>`. `NOT DONE` = you left the placeholder in.
- `gm: menu, …` → no story turn: the command prints the finished block, answer with it.
- `act --pick "…"` is a button of the last scene. What the player typed goes into `act "…"` without `--pick`.
- `free_action: …` is what the player typed. Resolve it like any action.
- `action: set_language` / `action: create_character` → see "New game".
- `Pressed: …` or a button without `run:` comes from a block you wrote yourself: treat its text as the player's action, start with `act`.

## New game
1. `engine.py newgame` (only when the player asks; the old game is archived, not deleted).
   It prints the language picker: answer with that block. Lost it? `python3 /root/rpg/hud.py --create` shows the current step.
2. Its answer → the command in `run:` (typed language: `action: set_language` → `engine.py language "<language>"`).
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
The player sees JSON instead of the HUD = the block was not marked ```` ```kai-ui ````: run `python3 /root/rpg/hud.py --tab action` and copy
its block with both fence lines. Raw `[Narrator]:` tags, empty cards, no status bar = you wrote the block yourself. Redo the turn with turn.py.
If the player writes "HUD": redo the last turn properly.

## Never
Edit state.json by hand (except new map places) · move the player · change /root/rpg/ · build your own UI · roll dice yourself.
