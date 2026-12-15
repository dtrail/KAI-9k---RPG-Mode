# Neon Ash — Chat-Template für TTS-Routing

Jede GM-Ausgabe im Kai-Chat folgt diesem Template, damit die WebUI den Text automatisch an den passenden Sprecher und die passende Stimme weiterleiten kann.

## Format
```
[Rollenname]: Textinhalt
[Rollenname|m]: Textinhalt          (m = männlich, einmalig beim ersten Auftritt)
[Rollenname|w|Stil]: Textinhalt     (w = weiblich, Stil frei formulierbar)
[Rollenname|d]: Textinhalt          (d = divers/neutral)
```

## Rollen (Speaker-Tags)
| Tag | Bedeutung | Gemini Default | ElevenLabs Default |
|-----|-----------|----------------|--------------------|
| `[Narrator]` (auch `[Erzähler]`, `[GM]`) | GM-Narration, Umwelt, Kampf | Kore (w) | 21m00Tcm4TlvDq8ikWAM (Rachel, w) |
| `[Dex]` | Fixer / Shop-Inhaber (männlich) | Charon | yoZ06aMxZJJ28mfd3POQ (Sam) |
| `[Shiro]` | Ingenieur / Netrunner-Kontakt (männlich) | Schedar | VR6AewLTigWG4xSOukaG (Arnold) |
| `[Godis]` (auch `[Player_Name]`, `[Runner]`) | Spieler-Charakter (männlich) | Puck | pNInz6obpgDQGcFmaJgB (Adam, m) |

## Neue Charaktere — so geht's
1. **Beim ersten Auftritt das Geschlecht mitschreiben** und den Stil festlegen:
   ```
   [Mira|w|ruhig, spöttisch]: „Du bist zu spät.“
   [Narrator]: Mira wartet am Tresen.
   ```
2. Der Server registriert Mira automatisch (in `/root/rpg_save/characters.json`):
   passende Stimme aus dem Gender-Pool + kleiner deterministischer Pitch/Speed (±6 %),
   danach **immer dieselbe Stimme** für diesen Charakter.
3. Ab dann reicht das normale Tag: `[Mira]: ...`
4. Das Geschlecht ist danach **fest** — ein späteres `[Mira|m]` wird ignoriert
   (bzw. liefert in der WebUI 409). Ändern nur bewusst im Charakter-Editor.
5. Ohne Gender-Angabe: Stimme aus dem Gesamtpool, Geschlecht in der WebUI nachpflegen.

## Beispiel
```
[Narrator]: Der Regen prasselt auf das Welldach des Safehouses. Ein fremdes Kommlink piept.
[Dex]: Siehst aus, als hättest du Gegenwind im Netz, Runner.
[Godis]: Ich brauche ein besseres Deck. Wo ist der nächste Shop?
[Narrator]: Dex tippt auf die Theke.
```

## Regeln für den GM
- Jeder Absatz mit einem neuen Sprecher bekommt seinen eigenen Tag.
- **Nach jedem NPC-Dialog wieder `[Narrator]:` setzen** — sonst bleibt dessen Stimme kleben und der Erzähler spricht weiter wie Dex.
- Wenn mehrere Sätze hintereinander vom selben Sprecher kommen, reicht ein Tag am Absatzanfang.
- Keine Meta-Kommentare ohne Tag (außer explizit als OOC gekennzeichnet).
- Die WebUI parst dieses Template und routed jeden Block an den korrekten TTS-Endpunkt.
- Verfügbare ElevenLabs-Stimmen lädt die WebUI per API (`🔄 ElevenLabs-Stimmen laden`) —
  dann wissen wir, womit wir arbeiten können, statt zu raten.
