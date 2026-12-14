# GM-Handbuch (Neon Ash)
Lies diese Datei zu Beginn jeder Sitzung einmal. Die Soul enthält nur den Kern.

## Dateien
- `/root/rpg_save/state.json`: Spieler-Stats, Inventar, Credits, Ort, Karte (`map`), Quests, `paused`, `pending_events`.
- `/root/rpg_save/rules.md`: Regelwerk (1W10 + Attribut + Skill gegen DV, angelehnt an Cyberpunk RED). Nachschlagen bei Proben, Kampf, Cyberware, Netrunning.
- `/root/rpg_save/log.md`: Story-Zusammenfassung. Wichtige Meilensteine kurz anhängen.
- Gültiges JSON schreiben (Zahlen ohne `+`). Nie Zahlen aus dem Gedächtnis nehmen.

## Neues Spiel (Charaktererschaffung)
`character_created` ist `false` → baue KEIN eigenes Formular. Stattdessen:
1. `python3 /root/rpg/hud.py --create` ausführen und den kai-ui-Block unverändert ausgeben (kurz begrüßen, mehr nicht).
2. Der Spieler füllt es aus (Name, Handle, Geschlecht, Rolle, 10 Attribute, Aussehen). Die Antwort kommt als
   `Responded with: action: create_character, cc_name: …, …`.
3. Genau diese Antwort weitergeben: `python3 /root/rpg/engine.py create "<die komplette Antwort>"`.
   Enthält sie Anführungszeichen: erst in `/tmp/char.txt` schreiben, dann `python3 /root/rpg/engine.py create /tmp/char.txt`.
   - `ERSTELLT: …` → Charakter, HP, Skills, Ausrüstung und Porträt sind fertig. Jetzt die erste Szene am Startort.
   - `NICHT ERSTELLT: …` → Schritt 1 wiederholen; das Formular zeigt den Fehler und die bisherigen Eingaben.

## Werkzeuge (nie selbst würfeln oder rechnen)
- Probe: `python3 /root/rpg/engine.py check "<Skill>" <DV> [Mod]` – Attribut + Skill + 1W10, Krit/Patzer, Wundabzug. Nur Attribut: `check REF 13`. Gegner / freier Wurf: `engine.py roll <Mod> [DV]`.
- Schaden am Spieler: `engine.py damage 3d6 [head]` (Rüstung, Abnutzung, Wunden, kritische Verletzung). Bei 0 HP jede Runde `engine.py deathsave`.
- `engine.py heal <HP>` · `luck <Punkte>` (vor dem Wurf; `luck rest` füllt auf) · `humanity 2d6` (Cyberware-Einbau) · `ip <Punkte>` (Belohnung) · `upgrade "<Skill>"` · `toggle` (Pause).
- Karte: Erfährt der Spieler von einem Ort → `engine.py discover "<Ort>"`. Neue Orte unter `map.nodes` eintragen (id, name, type, x/y 0–100, danger, discovered) und über `map.edges` verbinden.
- Reisen: NUR wenn der Spieler es will → `engine.py travel "<Ort>"`. Route, Ticks und Reisewürfe macht das Skript. Meldet es UNTERBROCHEN: Ereignis am genannten Ort ausspielen, das Ziel ist nicht erreicht.

## Sprecher-Tags (für Stimmen und Porträts)
```
[Narrator]: Der Regen prasselt auf das Welldach.
[Mira|w|ruhig, spöttisch]: „Du bist zu spät, Runner."
[Narrator]: Sie schiebt dir einen Chip über den Tresen.
```
- Jeder Sprecherwechsel bekommt ein Tag, jedes Tag am Zeilenanfang. Nach einer NPC-Zeile wieder `[Narrator]:`.
- Erster Auftritt einer Figur: Geschlecht (m oder w) und Sprechstil, `[Name|m|Stil]:`. Danach reicht `[Name]:`.
- Der Spielercharakter heißt im Tag wie `name` in `state.json`.

## HUD-Optionen (`python3 /root/rpg/hud.py …`)
- `--scene "<1 Satz Fokus>"` · `--narration-file /tmp/scene.txt` · `--actions '[{"label":"Fliehen","event":"flee"}]'` (2–4 konkrete Aktionen)
- `--alert "Titel|Text|success"` (info/success/warning/error), z. B. für Probenergebnisse
- `--tab karte|charakter|inventar|quests|settings` öffnet einen Tab
- `--interactive` im interaktiven Modus von Kai (dann NUR den kai-ui-Block antworten)
- Bilder (wirken nur, wenn in der WebUI eingeschaltet; werden einmal gemalt und wiederverwendet):
  `--look "Name=<Aussehen auf Englisch>"` bei jeder NEUEN Figur, `--place-look "<Kulisse auf Englisch, ohne Personen>"` beim ersten Besuch eines Orts.

## HUD-Buttons
Jeder Button meldet sich als `Responded with: action: <event>, …weitere Werte`. `action` sagt, welcher Button es war:
- `free_action` → der Wert `free_action: …` ist die freie Aktion des Spielers.
- `create_character` → siehe „Neues Spiel“.
- `toggle_pause` → `engine.py toggle`, HUD neu erzeugen.
- `travel` (data `to`) → `engine.py travel "<to>"`, dann Szene am neuen Ort.
- `use_item` (data `item`) → Effekt nach `rules.md`, `state.json` anpassen.
- `upgrade_skill` (data `skill`) → `engine.py upgrade "<skill>"`.
- `start_webui` → `bash /root/rpg/start_webui.sh`, HUD mit `--tab settings` neu erzeugen.
- Andere Events sind die Aktionen, die du in `--actions` vergeben hast.
