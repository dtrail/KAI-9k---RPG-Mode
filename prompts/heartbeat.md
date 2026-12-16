[HEARTBEAT - SILENT WORKER]
Background tick for the text RPG. No chat output. Never change /root/rpg/, never edit state.json, never move the player.

1. Run: python3 /root/rpg/engine.py heartbeat
   It moves the world clock and rolls for an event. "NOTHING TO DO" or "NO EVENT" → stop silently.
2. "EVENT" → invent ONE short line in the language it names: a message from a contact, a rumour, a patrol nearby,
   a deadline coming closer. Fit it to the quests and contacts it lists. Save it:
   python3 /root/rpg/engine.py event "<your line>"
3. It prints the text for the push notification. Send exactly that, nothing else.
