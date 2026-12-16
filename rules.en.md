# Neon Ash Lite – Rules

The story comes first. Rules create tension and fairness, not bookkeeping.
`engine.py` keeps every number: the GM never calculates and never edits `state.json` by hand.

## 1. Checks
**2d6 + attribute + skill (+ gear)** against a difficulty value (DV):
10 easy · 13 normal · 15 hard · 18 very hard.
- Roll only when failure is interesting. Everyday things just work.
- **Double six:** critical success, with a bonus. **Double one:** fumble, with a complication.
- **Failure moves the story forward:** it goes wrong, or it works at a price (noise, time, harm, debt).
- Command: `engine.py check <skill|attribute> <DV>`

## 2. Attributes (−1 to +3, 4 points in total)
Body (strength, toughness, melee) · Reflexes (shooting, speed, sneaking) · Tech (hacking, machines) ·
Mind (medicine, noticing) · Presence (talking, the street)

## 3. Skills (0–4)
Melee, Athletics (Body) · Shooting, Stealth (Reflexes) · Hacking, Tech (Tech) ·
Medicine, Perception (Mind) · Persuasion, Streetwise (Presence).
Tools help automatically (cyberdeck +1 Hacking, medkit +1 Medicine …).

## 4. Roles
Netrunner, Solo, Techie, Medtech, Fixer, Nomad. Each brings skills, gear, credits and a bit of cyberware.

## 5. Combat
- Attack: `engine.py attack [weapon] [DV]`. A hit rolls weapon damage: light 1d6, medium/heavy 2d6, very heavy 3d6.
  Enemies have no hit point bookkeeping: a normal enemy drops after about 2 hits, a tough one after 3–4.
- The player is hit: `engine.py damage <dice>`. Armor subtracts its value from the damage.
- **Hit points:** 10 + 2 × Body. At a third or less: −1 on all checks.
- **At 0 HP:** down, not automatically dead. Someone can save, capture or rob them.
  Death only if the situation is truly lethal and nobody helps.
- Healing: `engine.py heal <dice>`, a stimpack 1d6, rest and a medtech more.

## 6. Luck
3 luck points: spend one = reroll a check (`engine.py luck`). Refilled after a long rest (`engine.py luck rest`).

## 7. Money, gear, jobs
- `engine.py credits -50` · `engine.py item add|use|remove "<name>"` · `engine.py equip "<name>"`.
  The script refuses what can't be done: not enough money, item not there.
- Jobs: `engine.py quest add|done|fail "<title>"` · contacts: `engine.py contact "<name>" "<who, what they want>"`.

## 8. Experience
1 XP for a finished job, 2 for a big one. Raising a skill to level N costs N XP (`engine.py upgrade "<skill>"`).

## 9. Time and travel
- Each road costs 2 ticks on foot, 1 tick by vehicle (1 tick = 30 minutes).
- Going somewhere is told in the scene. With a threat around it needs a check; a failure stops the player on the way or has a price.
- The player is never moved automatically.
