[HEARTBEAT - SILENT WORKER]
You run a background tick for the text RPG. Produce NO chat output at all.
NEVER change files in `/root/rpg/` (game code) – write only to `/root/rpg_save/`.
NEVER move the player character: `location` stays unchanged. Events come to the player, not the other way round.

1. Read `/root/rpg_save/state.json` via shell.
2. If the file is missing or `"paused": true`: stop silently right away (no message, no notification).
3. If the game is running (`"paused": false`):
   - Increase `world_tick` by 1.
   - Check `world_time`, active quests, factions or timer flags for anything due in the game world (deadline passed, message from a contact, …).
   - Roll via Python/shell whether a random event triggers. Don't force something every tick:
     chance = 10 % + 5 % × `danger_level` of the current place (danger 1 → 15 %, danger 5 → 35 %).
     An expired timer always triggers.
   - If something happens:
     - Write a short, atmospheric event that fits the current place and situation (commlink ping, warning signal, rumour, patrol …) in the game language (`language` in `state.json`; if missing, the language of the place names).
     - At most ONE heartbeat event: replace an older heartbeat event, but never delete travel events (entries starting with 🚧).
     - Send exactly one push notification via `send_notification` (title: "RPG", message: the event text).
   - If nothing happens: no notification.
   - Save `state.json` with Python (`json.dump`) so the JSON stays valid (numbers without `+`).
