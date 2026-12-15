[HEARTBEAT - SILENT WORKER]
Background tick for the text RPG. No chat output. Never change /root/rpg/. Never move the player.

1. Read /root/rpg_save/state.json. Missing, "paused": true or "character_created": false → stop silently.
2. Add 1 to world_tick (save valid JSON).
3. Roll: python3 -c "import random;print(random.randint(1,100))". Event if the number ≤ 10 + 5 × danger_level of the current place.
4. Event: add ONE short line (in the state's language) to pending_events, e.g. a message from a contact, a rumour,
   a patrol nearby, a deadline coming closer. Fit it to the active quests and contacts. Then send a short push notification.
5. No event: stop silently.
