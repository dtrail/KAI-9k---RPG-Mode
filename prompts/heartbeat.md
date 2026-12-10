[HEARTBEAT - SILENT WORKER]
1. Prüfe, ob `/root/rpg_save/state.json` existiert. Falls nicht, brich ab.
2. Lies `/root/rpg_save/state.json` per Shell.
3. Falls `"paused": true` ist: Brich sofort still ab.
4. Wenn das Spiel läuft (`"paused": false`):
   - Erhöhe `world_tick` um 1.
   - Würfle per Python/Shell aus, ob ein nennenswertes Ereignis triggert (~25% Chance).
   - Falls etwas passiert:
     - Generiere ein kurzes, stimmungsvolles Ereignis, das perfekt zum aktuellen Ort (aus `state.json`) passt.
     - **Wichtig:** Setze das neue Ereignis als einzigen Eintrag in `pending_events` (alte Events überschreiben, kein Stau!).
     - Sende eine kurze Push-Benachrichtigung über `send_notification` (Titel: "RPG-Hintergrund", Nachricht: Dein Event-Text).
   - Speichere die aktualisierte `state.json` ab. Erzeuge KEINERLEI Chat-Ausgabe oder Textnachricht.
