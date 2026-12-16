# Neon Ash Lite – Regeln

Die Geschichte steht im Mittelpunkt. Regeln sorgen für Spannung und Fairness, nicht für Buchhaltung.
Alle Zahlen verwaltet `engine.py`: Der GM rechnet nie selbst und bearbeitet `state.json` nie von Hand.

## 1. Proben
**2W6 + Attribut + Fertigkeit (+ Ausrüstung)** gegen eine Schwierigkeit (SW):
10 leicht · 13 normal · 15 schwer · 18 sehr schwer.
- Gewürfelt wird nur, wenn ein Fehlschlag spannend ist. Alltägliches gelingt einfach.
- **Doppel-6:** kritischer Erfolg, mit Bonus. **Doppel-1:** Patzer, mit Komplikation.
- **Fehlschläge treiben die Geschichte voran:** Es geht schief, oder es gelingt mit einem Preis (Lärm, Zeit, Schaden, Schulden).
- Befehl: `engine.py check <Fertigkeit|Attribut> <SW>`

## 2. Attribute (−1 bis +3, zusammen 4 Punkte)
Körper (Kraft, Zähigkeit, Nahkampf) · Reflexe (Schießen, Tempo, Schleichen) · Technik (Hacken, Maschinen) ·
Verstand (Medizin, Bemerken) · Präsenz (Reden, die Straße)

## 3. Fertigkeiten (0–4)
Nahkampf, Athletik (Körper) · Schießen, Schleichen (Reflexe) · Hacken, Technik (Technik) ·
Medizin, Wahrnehmung (Verstand) · Überreden, Straßenwissen (Präsenz).
Werkzeuge helfen automatisch (Cyberdeck +1 Hacken, Medkit +1 Medizin …).

## 4. Rollen
Netrunner, Solo, Techie, Medtech, Fixer, Nomad. Jede bringt Fertigkeiten, Ausrüstung, Credits und etwas Cyberware mit.

## 5. Kampf
- Angriff: `engine.py attack [Waffe] [SW]`. Treffer würfeln Waffenschaden: leicht 1W6, mittel/schwer 2W6, sehr schwer 3W6.
  Gegner haben keine Trefferpunkte-Buchhaltung: Ein normaler Gegner fällt nach etwa 2 Treffern, ein harter nach 3–4.
- Der Spieler wird getroffen: `engine.py damage <Würfel>`. Rüstung zieht ihren Wert vom Schaden ab.
- **Trefferpunkte:** 10 + 2 × Körper. Bei einem Drittel oder weniger: −1 auf alle Proben.
- **Bei 0 TP:** außer Gefecht, nicht automatisch tot. Jemand kann retten, gefangen nehmen oder ausrauben.
  Tod nur, wenn die Lage wirklich tödlich ist und niemand hilft.
- Heilen: `engine.py heal <Würfel>`, Stimpack 1W6, Ruhe und ein Medtech mehr.

## 6. Glück
3 Glückspunkte: einen Punkt ausgeben = eine Probe wiederholen (`engine.py luck`). Nach langer Ruhe wieder voll (`engine.py luck rest`).

## 7. Geld, Ausrüstung, Aufträge
- `engine.py credits -50` · `engine.py item add|use|remove "<Name>"` · `engine.py equip "<Name>"`.
  Das Skript lehnt ab, was nicht geht: zu wenig Geld, Gegenstand nicht vorhanden.
- Aufträge: `engine.py quest add|done|fail "<Titel>"` · Kontakte: `engine.py contact "<Name>" "<wer, was will er>"`.

## 8. Erfahrung
1 EP für einen erledigten Auftrag, 2 für einen großen. Eine Fertigkeit auf Stufe N zu heben kostet N EP (`engine.py upgrade "<Fertigkeit>"`).

## 9. Zeit und Reisen
- Jede Strecke kostet 2 Ticks zu Fuß, 1 Tick mit Fahrzeug (1 Tick = 30 Minuten).
- Der Weg gehört zur Szene. Mit einer Bedrohung im Nacken braucht er eine Probe; ein Fehlschlag hält auf oder hat seinen Preis.
- Der Spieler wird nie automatisch bewegt.
