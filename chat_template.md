# Neon Ash — Chat-Template für TTS-Routing

Jede GM-Ausgabe im Kai-Chat folgt diesem Template, damit die WebUI den Text automatisch an den passenden Sprecher und die passende Stimme weiterleiten kann.

## Format
```
[Rollenname]: Textinhalt
```

## Rollen (Speaker-Tags)
| Tag | Bedeutung | TTS-Stimme (Gemini Default) | TTS-Stimme (ElevenLabs) |
|-----|-----------|----------------------------|-------------------------|
| `[Erzähler]` | GM-Narration, Umwelt, Kampf | Kore | 21m00Tcm4TlvDq8ikWAM (Adam) |
| `[Dex]` | Fixer / Shop-Inhaber | Charon | yoZ06aMxZJJ28mfd3POQ (Sam) |
| `[Shiro]` | Ingenieur / Netrunner-Kontakt | Zephyr | VR6AewLTigWG4xSOukaG (Arnold) |
| `[Godis]` | Spieler-Charakter (wenn vom GM gesprochen) | Puck | AZnzlk1XvdvUeBnXmlld (Domi) |

## Beispiel
```
[Erzähler]: Der Regen prasselt auf das Welldach des Safehouses. Ein fremdes Kommlink piept.
[Dex]: Siehst aus, als hättest du Gegenwind im Netz, Runner.
[Godis]: Ich brauche ein besseres Deck. Wo ist der nächste Shop?
```

## Regeln für den GM
- Jeder Absatz mit einem neuen Sprecher bekommt seinen eigenen Tag.
- Wenn mehrere Sätze hintereinander vom selben Sprecher kommen, reicht ein Tag am Absatzanfang.
- Keine Meta-Kommentare ohne Tag (außer explizit als OOC gekennzeichnet).
- Die WebUI parst dieses Template und routed jeden Block an den korrekten TTS-Endpunkt.
