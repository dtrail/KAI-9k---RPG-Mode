# Regelwerk: NEON ASH
*Eigenständiges Regelwerk, angelehnt an die Mechaniken von Cyberpunk RED (R. Talsorian Games). Kein offizielles Material.*

> **Für den GM:** Würfle IMMER per Skript. `engine.py` kennt alle Skills, ihre Attribute und die Regeln unten:
> - `python3 /root/rpg/engine.py check "<Skill>" [DV] [Mod]` – Attribut + Skill + 1W10 (inkl. Krit/Patzer)
> - `python3 /root/rpg/engine.py roll <Mod> [DV]` – freier Wurf 1W10 + Mod
> - `python3 /root/rpg/engine.py damage <Würfel> [Ort]` – Schaden gegen den Spieler (Rüstung, Abnutzung, Wunden)
> - `python3 /root/rpg/engine.py deathsave` – Todesrettungswurf
> - `python3 /root/rpg/engine.py heal <HP>` · `luck <Punkte>` · `upgrade "<Skill>"` · `humanity <Verlust>`
> - `python3 /root/rpg/engine.py travel "<Ort>" [--foot]` – NUR auf Wunsch des Spielers: Route, Ticks, Reisewürfe

## 1. Attribute (2–8, Startwerte typischerweise 4–7)
| Kürzel | Attribut | Wofür |
|---|---|---|
| INT | Intelligenz | Wahrnehmung, Wissen, Recherche, Netrunning |
| REF | Reflexe | Fernkampf, Fahren, Initiative |
| DEX | Geschick | Nahkampf, Ausweichen, Athletik, Heimlichkeit |
| TECH | Technik | Reparieren, Hacken von Hardware, Medizin, Fälschen |
| COOL | Coolness | Überreden, Einschüchtern, Bluffen, Nerven behalten |
| WILL | Willenskraft | Konzentration, Widerstand, Durchhalten |
| LUCK | Glück | Pool an Glückspunkten (siehe 3) |
| MOVE | Bewegung | Meter pro Runde ÷ 2 (MOVE 6 = 12 m) |
| BODY | Konstitution | Trefferpunkte, Todesrettungswurf, Kraft |
| EMP | Empathie | Menschenkenntnis, Gespräche; bestimmt die Menschlichkeit |

## 2. Proben
**Probe = Attribut + Skill + 1W10 (+ Modifikatoren) gegen eine Schwierigkeit (DV).** Gleichstand: der Verteidiger bzw. die Umwelt gewinnt.

| DV | Schwierigkeit |
|---|---|
| 9 | Einfach – jeder Profi schafft das |
| 13 | Normal – erfordert Übung |
| 15 | Schwierig – nur Erfahrene |
| 17 | Sehr schwierig – Experten |
| 21 | Fast unmöglich – Legenden |
| 24 | Heldentat |
| 29 | Übermenschlich |

- **Krit (10 gewürfelt):** Würfle noch einmal 1W10 und addiere ihn (nur einmal).
- **Patzer (1 gewürfelt):** Würfle noch einmal 1W10 und **ziehe** ihn ab.
- **Vergleichende Probe:** Beide würfeln, höchstes Ergebnis gewinnt (z. B. Heimlichkeit gegen Wahrnehmung).
- **Häufige Modifikatoren:** gutes Werkzeug +1 bis +2, Zeitdruck −2, verletzt (Schwer verwundet) −2, mehrere Versuche oder viel Zeit +1 bis +4.
- Ohne passenden Skill: nur Attribut + 1W10.

## 3. Glück (LUCK)
Der Pool hat so viele Punkte wie der LUCK-Wert. **Vor** einer Probe kann der Spieler beliebig viele Punkte ausgeben: jeder Punkt = +1 auf den Wurf. Der Pool füllt sich nach einer **sicheren Rast** (siehe 8) wieder auf.

## 4. Trefferpunkte, Wunden & Tod
- **Max HP = 10 + 5 × ⌈(BODY + WILL) ÷ 2⌉.**
- **Schwer verwundet** bei HP ≤ der Hälfte: −2 auf ALLE Proben.
- **Sterbend** bei 0 HP: −4 auf alles. Zu Beginn jeder Runde ein **Todesrettungswurf**: 1W10 ≥ BODY → gestorben. Jeder Rettungswurf macht den nächsten um +1 schwerer. Stabilisieren: Erste Hilfe / Medizin DV 13 (danach 1 HP).
- **Kritische Verletzung:** Zeigen bei einem Schadenswurf **zwei oder mehr Würfel eine 6**, gibt es +5 Bonusschaden und eine bleibende Verletzung (z. B. gebrochener Arm −2 auf Aktionen mit dem Arm, bis sie behandelt ist). Der GM beschreibt sie und trägt sie unter `conditions` ein.
- **Kopftreffer** (gezielter Schuss, −8 auf den Angriff): doppelter Schaden nach Rüstung.

## 5. Rüstung (SP)
- Rüstung hat **Stopping Power (SP)** für Kopf und Körper getrennt. Eingehender Schaden **minus SP** = Schaden an den HP.
- **Abnutzung:** Durchdringt ein Treffer die Rüstung (Schaden > SP), sinkt das SP dieser Rüstung um 1. Reparatur: Basistechnik / Waffentechnik.
- Beispiele: Kevlar-Jacke SP 7 (Körper) · Leichte Panzerweste SP 11 (Körper, REF/DEX/MOVE −0) · Mittlere Panzerung SP 12 (−2 REF/DEX/MOVE) · Helm SP 11 (Kopf) · Subdermale Panzerung SP 11 (Cyberware).

## 6. Kampf
- **Initiative:** REF + 1W10. Pro Runde (3 Sekunden): **eine Bewegung** (bis MOVE × 2 m) **und eine Aktion**.
- **Fernkampf:** REF + Waffen-Skill + 1W10 gegen DV nach Entfernung (Pistole: bis 6 m DV 13, bis 12 m DV 15, bis 25 m DV 20, bis 50 m DV 25). Ziel kann statt dessen ausweichen, wenn REF ≥ 8 (Ausweichen-Probe).
- **Nahkampf:** DEX + Skill + 1W10 gegen DEX + Ausweichen + 1W10 des Ziels.
- **Schaden** (Würfel = W6): Leichte Pistole 1W6 · Mittlere Pistole 2W6 · Schwere Pistole 3W6 · Sehr schwere Pistole 4W6 · MP 2W6 (Autofeuer möglich) · Sturmgewehr 5W6 · Schrotflinte 5W6 · Scharfschützengewehr 5W6 · Messer 1W6 · Schwere Nahkampfwaffe 3W6 · Faust nach BODY (≤4: 1W6, 5–6: 2W6, 7–10: 3W6).
- **Autofeuer** (Skill Autofeuer, nur MP/Sturmgewehr): Angriff gegen DV; Schaden 2W6 × (Wurf − DV, max. 3 bei MP / 4 bei Sturmgewehr).
- **Deckung:** Wer hinter Deckung steht, kann nicht direkt getroffen werden; die Deckung hat eigene HP (Holztür 5, Stahltür 20, Betonwand 40).

## 7. Menschlichkeit & Cyberware
- **Menschlichkeit = EMP × 10.** Jede Cyberware kostet Menschlichkeit (Würfel, bei Einbau gewürfelt): z. B. Neural-Link 1W6, Cyberaugen-Option 1W6, Cyberarm 2W6, Reflex-Booster 3W6.
- **Je volle 10 Punkte Verlust sinkt EMP um 1** (effektiver EMP = ⌊Menschlichkeit ÷ 10⌋).
- **Unter 20 Menschlichkeit:** Gefahr der Cyberpsychose. Der GM verlangt in Stresssituationen WILL + Konzentration DV 15, sonst verliert der Charakter die Kontrolle für eine Szene.
- **Therapie** (500 Cr, 1 Woche) stellt 2W6 Menschlichkeit wieder her (nicht über das Maximum, das je Cyberware um 2 sinkt).
- Beispiele: *Neural-Link* (500 Cr) – Voraussetzung für Cyberdeck · *Interface-Stecker* (500 Cr) · *Cyberauge* (100–1000 Cr, Optionen: Infrarot, Teleoptik +1 Wahrnehmung auf Distanz) · *Reflex-Booster* (5000 Cr, +1 Initiative) · *Subdermale Panzerung* (1000 Cr, SP 11 Körper).

## 8. Heilung & Rast
- **Natürliche Heilung:** BODY HP pro Tag voller Ruhe.
- **Erste Hilfe** (TECH + Erste Hilfe DV 13): stellt 1W6 HP wieder her (einmal pro Verletzung).
- **Stimpack** (50 Cr): stellt 2W6 HP sofort wieder her; mehr als 2 pro Tag → WILL + Widerstand DV 15 oder 1 Runde benommen.
- **Sichere Rast** (Kapselhotel 30 Cr / Safehouse, 6 h): Glückspunkte voll, 1 HP pro Stunde.
- **Ripperdoc:** 100 Cr pro HP, entfernt kritische Verletzungen.

## 9. Netrunning
- Netrunner haben den Rollen-Skill **Interface** (Rang 1–10) und brauchen Neural-Link + Cyberdeck.
- **Pro Runde: Aktionen = 1 + Interface ÷ 4** (aufgerundet ab 4, also 2 Aktionen ab Rang 4).
- **Netrunning-Probe:** Interface + 1W10 gegen das DV der Architektur (einfach 6, normal 8, gut 10, hervorragend 12).
- Aktionen: *Scannen* (Architektur und Ebenen sehen), *Zugang* (eine Ebene tiefer), *Passwort/Kontrolle* (Tür, Kamera, Geschütz übernehmen), *Durchsuchen* (Daten finden), *Rückzug* (sicher ausloggen).
- **ICE** greift den Netrunner an (Angriff ICE-Stärke + 1W10 gegen Interface + 1W10): Schaden geht direkt auf die HP (Rüstung zählt nicht), schwarzes ICE 3W6, Killer-ICE 5W6. Wer bei 0 HP im Netz ist, stirbt.
- **Programme** auf dem Deck (Slots = Deck-Qualität: einfach 7, gut 9, exzellent 11): Angriffsprogramme (Sword 3W6 gegen ICE), Verteidigung (Armor: −4 Schaden), Booster (Eraser +2 Tarnung).

## 10. Erfahrung (Improvement Points, IP)
- IP gibt es für bestandene Herausforderungen und Aufträge (typisch 10–40 IP pro Sitzung, Bonus für clevere Ideen).
- **Skill steigern:** neue Stufe × 20 IP (x2-Skills: × 40). Beispiel Pistole 4 → 5 kostet 100 IP. Maximum 10.
- **Interface steigern:** neue Stufe × 60 IP.
- Attribute steigen nicht durch IP (nur durch Cyberware oder Story-Ereignisse).

## 11. Bewegung, Reisen & Zeit
- **Kampfrunde:** 3 Sekunden. **Szene:** eine zusammenhängende Situation. **Tick:** Zeiteinheit der Welt (Reisen, Heartbeat).
- **GOLDENE REGEL: Der Spielercharakter wird NIEMALS automatisch an einen anderen Ort bewegt.** Weder vom GM noch vom Heartbeat noch durch Ereignisse. Ortswechsel passieren nur, wenn der Spieler es selbst entscheidet (Reise-Button im HUD oder ausdrücklicher Wunsch). NPCs können den Spieler bitten, drängen oder bedrohen – gehen muss er selbst.
- **Reisekosten pro Etappe** (eine Verbindung auf der Karte): **zu Fuß 2 Ticks, mit Fahrzeug 1 Tick** (Fahrzeug: höheres Risiko, gescannt zu werden).
- **Route:** Reisen geht zu jedem **entdeckten** Ort, der über entdeckte Orte erreichbar ist; die Route führt Etappe für Etappe über die Zwischenorte.
- **Reisewurf pro Etappe:** 1W10 + ⌊LUCK ÷ 2⌋. Ist das Ergebnis **≤ Gefahr + 3** (Gefahr = höhere Gefahrenstufe der beiden Orte, +1 mit Fahrzeug), passiert unterwegs etwas. Viel Glück = seltener Ärger.
- **Art des Ereignisses:** 1W10 + ⌊LUCK ÷ 2⌋ — **≤3** Hinterhalt · **4–5** Polizei-/Konzernkontrolle · **6–7** Gang-Revier · **8** Drohnen-Scan / Sperre (+1 Tick) · **9** Unfall / Hindernis · **10–11** Straßenkontakt / Gerücht (evtl. neuer Ort) · **12+** Glücksfund.
- **Ein Ereignis unterbricht die Reise:** Auf der ersten Etappe steht der Charakter **unterwegs** zwischen zwei Orten; später wird er am **zuletzt erreichten Zwischenort** aufgehalten. Das Ziel ist NICHT erreicht. Der GM spielt das Ereignis aus; weiter geht es nur, wenn der Spieler wieder reisen will (von unterwegs: halbe Etappe).
- **Flucht / Verfolgung:** Athletik bzw. Fahren gegen den Verfolger (vergleichende Probe).

## 12. Wirtschaft
- **Lebenshaltung:** Kapselhotel 30 Cr/Nacht · Konapartment 500 Cr/Monat · Essen (Kibble) 10 Cr/Tag.
- **Verkauf von Beute:** 50 % des Neupreises, mit Feilschen (COOL + Feilschen DV 15) bis 75 %.
- **Preisklassen:** billig 10 · alltäglich 20 · teuer 50 · sehr teuer 100 · Luxus 500 · Super-Luxus 1000 · unbezahlbar 5000+.
- **Händler:** Ripperdoc (Cyberware, Heilung) · Fixer (Jobs, Kontakte) · Schwarzmarkt (Waffen, Decks, Programme) · Kiosk (Stims, Kleinkram).

## 13. Lebende Welt (Heartbeat)
Solange `"paused": false`, prüft der Heartbeat Fristen und würfelt Zufallsereignisse nach der Gefahrenstufe des Orts (`danger_level` 1–5). Ereignisse landen in `pending_events` und werden in die nächste Szene eingewoben.

## 14. Karte (Fog of War)
Orte stehen in `state.json` unter `map.nodes` (Name, Typ, Position x/y, `discovered`, `visited`), Verbindungen unter `map.edges`. Unentdeckte Orte sind im HUD verborgen. Ein Ort wird **entdeckt**, wenn der Spieler davon erfährt (Gerücht, Job, Karte gekauft, in Sichtweite) → `engine.py discover "<Ort>"`. Reisen geht nur über entdeckte Orte → `engine.py travel "<Ort>"` (siehe §11).
