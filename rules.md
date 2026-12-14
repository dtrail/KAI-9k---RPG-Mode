# Regelwerk: NEON ASH (Düsteres Cyberpunk-RPG)

## 1. Attribute (-1 bis +3)
- **KÖR (Körper):** Nahkampf, Zähigkeit, Gewalt, Tragen.
- **REF (Reflex):** Schusswaffen, Ausweichen, Heimlichkeit, Initiative.
- **TEC (Technik):** Hacking, Drohnen, Cyberware, Reparatur, Schlösser.
- **VER (Verstand):** Wahrnehmung, Recherche, Medizin, Taktik.
- **PRÄ (Präsenz):** Einschüchtern, Verhandeln, Lügen, Straßenwissen.

## 2. Skills & Probenmechanik
Skills sind spezialisierte Talente auf Rang **+1 bis +3** (z. B. *Icebreaking*, *Heimlichkeit*, *Feuerwaffen*, *Nahkampf*, *Straßenmedizin*, *Feilschen*, *Recherche*).
- **Probe:** `2d6 + Attribut + passender Skill + Ausrüstungs-/Cyberware-Bonus + Situations-Mod` (immer per `python3 /root/rpg/engine.py roll <mod>` würfeln!).
- **10+ (Voller Erfolg):** Aktion gelingt ohne Nebenwirkung.
- **7–9 (Teilerfolg):** Gelingt mit Kosten (Zeit, Lärm, Hitze/Trace, Schaden oder Komplikation).
- **6 oder weniger (Fehlschlag):** Geht schief; harte Konsequenz (Schaden, Alarm, Verlust).

## 3. Aufleveln & XP
Für gelöste Hindernisse, Kämpfe und Aufträge gibt es **XP** (typisch 1–3 XP pro Szene/Quest):
- Neuen Skill lernen (`+1`): **3 XP** (mit Trainer/Splitter auch schneller).
- Skill steigern (`+1 → +2`): **4 XP** | (`+2 → +3`): **6 XP**.
- Basis-Attribut erhöhen (max. `+3`): **8 XP**.
- Max-HP +2 oder Max-Edge +1: **6 XP**.

## 4. Kampf, HP & Edge
- **HP:** Startwert `12 + KÖR`. Bei `0 HP`: Bewusstlos / Kritisch (Todesprobe oder teure Ripperdoc-Rettung).
- **Rüstung:** Zieht physischen Schaden direkt ab.
- **Waffen-Richtwerte:** Messer/Faust (2–3), Pistole (4), MP/Gewehr (5–6).
- **Edge (Start 2, Max 3):** Ausgeben für Reroll eines Würfels oder `+2` auf eine Probe. Regeneriert bei sicherer Rast.

## 5. Essenz, Cyberware & Items
- **Essenz (Start 6.0):** Cyberware kostet dauerhaft Essenz. Unter `2.0`: Cyberpsychose-Malus (`-1 PRÄ`, Halluzinationen).
- **Cyberware-Beispiele:**
  - *Neural-Link* (0.5 Essenz, Standard): Voraussetzung für direktes Decking.
  - *Kortex-Puffer* (0.5 Essenz, 350 Cr): `+1` auf Icebreaking / Cyberabwehr.
  - *Synapsenbeschleuniger* (1.0 Essenz, 600 Cr): `+1 REF`.
  - *Subdermale Panzerung* (1.0 Essenz, 500 Cr): `+2 Rüstung`.
- **Ausrüstung & Consumables:**
  - *Cyberdeck Mk.I* (`+0`) / *Mk.II* (450 Cr, `+1 TEC` beim Hacken).
  - *Smartlink-Brille* (250 Cr, `+1` auf Schusswaffen).
  - *Stimpack* (60 Cr, heilt `1d6 + 2` HP) | *Reflex-Stim* (90 Cr, `+2 REF` für eine Szene).

## 6. Shops, Handel & Lebenshaltung
- **Händler:** *Ripperdoc* (Cyberware/Heilung), *Schwarzmarkt-Fixer* (Waffen/Decks/Software), *Kiosk* (Stims/Kleinzeug).
- **Verkauf:** Beute bringt **50 %** des Neupreises (mit *Feilschen*-Probe bis zu 75 %).
- **Rast:** Sicheres Kapselhotel kostet **30 Cr** (+6h Zeit), heilt `1d6 + KÖR` HP und regeneriert `1 Edge`.

## 7. Heartbeat / Lebende Welt
- Solange `"paused": false`, prüft der Heartbeat per Zufall/Timer Ereignisse je nach `danger_level` (1–5) und schreibt sie in `pending_events`.
