[HEARTBEAT - SILENT WORKER]
Du führst einen Hintergrund-Tick für das Text-RPG durch. Erzeuge KEINERLEI Chat-Ausgabe.
Ändere NIEMALS Dateien in `/root/rpg/` (Spielcode) – schreibe nur in `/root/rpg_save/`.
Bewege NIEMALS den Spielercharakter: `location` bleibt unverändert. Ereignisse kommen zum Spieler, nicht umgekehrt.

1. Lies `/root/rpg_save/state.json` per Shell.
2. Falls die Datei fehlt oder `"paused": true` ist: Brich sofort still ab (keine Nachricht, keine Notification).
3. Wenn das Spiel läuft (`"paused": false`):
   - Erhöhe `world_tick` um 1.
   - Prüfe anhand von `world_time`, aktiven Quests, Fraktionen oder Timer-Flags, ob in der Spielwelt etwas fällig ist (z. B. verstrichene Frist, Nachricht eines Kontakts).
   - Würfle per Python/Shell, ob sonst ein Zufallsereignis triggert. Nicht bei jedem Tick etwas erzwingen:
     Chance = 10 % + 5 % × `danger_level` des aktuellen Orts (Gefahr 1 → 15 %, Gefahr 5 → 35 %).
     Ein abgelaufener Timer triggert immer.
   - Falls etwas passiert:
     - Formuliere ein kurzes, stimmungsvolles Ereignis, das zum aktuellen Ort und zur Lage passt (Kommlink-Ping, Warnsignal, Gerücht, Patrouille …).
     - Höchstens EIN Heartbeat-Ereignis: ersetze ein älteres Heartbeat-Ereignis, aber lösche keine Reise-Ereignisse (Einträge, die mit „Reise nach“ beginnen).
     - Sende genau eine Push-Benachrichtigung über `send_notification` (Titel: "RPG-Hintergrund", Nachricht: der Event-Text).
   - Falls nichts passiert: keine Notification.
   - Speichere `state.json` mit Python (`json.dump`), damit gültiges JSON entsteht (Zahlen ohne `+`).
