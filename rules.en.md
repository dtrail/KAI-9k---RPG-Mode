# Rulebook: NEON ASH
*Standalone rulebook inspired by the mechanics of Cyberpunk RED (R. Talsorian Games). Not official material.*

> **For the GM:** ALWAYS roll via script. `engine.py` knows every skill, its stat and the rules below:
> - `python3 /root/rpg/engine.py check "<Skill>" [DV] [Mod]` – stat + skill + 1d10 (incl. crit/fumble)
> - `python3 /root/rpg/engine.py roll <Mod> [DV]` – free roll 1d10 + mod
> - `python3 /root/rpg/engine.py damage <dice> [location]` – damage against the player (armor, ablation, wounds)
> - `python3 /root/rpg/engine.py deathsave` – death save
> - `python3 /root/rpg/engine.py heal <HP>` · `luck <points>` · `upgrade "<Skill>"` · `humanity <loss>`
> - `python3 /root/rpg/engine.py travel "<place>" [--foot]` – ONLY when the player wants it: route, ticks, travel rolls

## 1. Stats (2–8, starting values usually 4–7)
| Code | Stat | Used for |
|---|---|---|
| INT | Intelligence | Perception, knowledge, research, netrunning |
| REF | Reflexes | Ranged combat, driving, initiative |
| DEX | Dexterity | Melee, evasion, athletics, stealth |
| TECH | Technique | Repair, hardware hacking, medicine, forgery |
| COOL | Cool | Persuasion, intimidation, bluffing, keeping your nerve |
| WILL | Willpower | Concentration, resistance, endurance |
| LUCK | Luck | Pool of luck points (see 3) |
| MOVE | Move | Metres per round ÷ 2 (MOVE 6 = 12 m) |
| BODY | Body | Hit points, death save, strength |
| EMP | Empathy | Reading people, conversation; sets humanity |

## 2. Checks
**Check = stat + skill + 1d10 (+ modifiers) against a difficulty value (DV).** Ties go to the defender or the environment.

| DV | Difficulty |
|---|---|
| 9 | Simple – any professional can do it |
| 13 | Everyday – needs practice |
| 15 | Difficult – experienced only |
| 17 | Professional – experts |
| 21 | Heroic – legends |
| 24 | Incredible |
| 29 | Superhuman |

- **Crit (rolled 10):** roll another 1d10 and add it (once only).
- **Fumble (rolled 1):** roll another 1d10 and **subtract** it.
- **Opposed check:** both roll, highest total wins (e.g. Stealth vs Perception).
- **Common modifiers:** good tools +1 to +2, time pressure −2, wounded (seriously wounded) −2, several tries or lots of time +1 to +4.
- Without a fitting skill: stat + 1d10 only.

## 3. Luck (LUCK)
The pool has as many points as the LUCK value. **Before** a check the player may spend any number of points: each point = +1 on the roll. The pool refills after a **safe rest** (see 8).

## 4. Hit points, wounds & death
- **Max HP = 10 + 5 × ⌈(BODY + WILL) ÷ 2⌉.**
- **Seriously wounded** at HP ≤ half: −2 on ALL checks.
- **Mortally wounded** at 0 HP: −4 on everything. At the start of each round a **death save**: 1d10 ≥ BODY → dead. Each save makes the next one 1 harder. Stabilise: First Aid / Medicine DV 13 (then 1 HP).
- **Critical injury:** if **two or more dice show a 6** on a damage roll, +5 bonus damage and a lasting injury (e.g. broken arm, −2 on actions with that arm until treated). The GM describes it and adds it to `conditions`.
- **Headshot** (aimed shot, −8 to hit): double damage after armor.

## 5. Armor (SP)
- Armor has **Stopping Power (SP)** for head and body separately. Incoming damage **minus SP** = damage to HP.
- **Ablation:** if a hit gets through (damage > SP), that armor's SP drops by 1. Repair: Basic Tech / Weaponstech.
- Examples: Kevlar jacket SP 7 (body) · light armorjack SP 11 (body, REF/DEX/MOVE −0) · medium armorjack SP 12 (−2 REF/DEX/MOVE) · helmet SP 11 (head) · subdermal armor SP 11 (cyberware).

## 6. Combat
- **Initiative:** REF + 1d10. Per round (3 seconds): **one move** (up to MOVE × 2 m) **and one action**.
- **Ranged:** REF + weapon skill + 1d10 against a DV by range (handgun: up to 6 m DV 13, up to 12 m DV 15, up to 25 m DV 20, up to 50 m DV 25). A target with REF ≥ 8 may dodge instead (Evasion check).
- **Melee:** DEX + skill + 1d10 against the target's DEX + Evasion + 1d10.
- **Damage** (dice = d6): light pistol 1d6 · medium pistol 2d6 · heavy pistol 3d6 · very heavy pistol 4d6 · SMG 2d6 (autofire possible) · assault rifle 5d6 · shotgun 5d6 · sniper rifle 5d6 · knife 1d6 · heavy melee weapon 3d6 · fists by BODY (≤4: 1d6, 5–6: 2d6, 7–10: 3d6).
- **Autofire** (skill Autofire, SMG/assault rifle only): attack against DV; damage 2d6 × (roll − DV, max 3 for SMG / 4 for assault rifle).
- **Cover:** someone behind cover can't be hit directly; the cover has its own HP (wooden door 5, steel door 20, concrete wall 40).

## 7. Humanity & cyberware
- **Humanity = EMP × 10.** Every piece of cyberware costs humanity (dice, rolled on installation): e.g. neural link 1d6, cybereye option 1d6, cyberarm 2d6, reflex booster 3d6.
- **For every full 10 points lost, EMP drops by 1** (effective EMP = ⌊humanity ÷ 10⌋).
- **Below 20 humanity:** risk of cyberpsychosis. In stressful situations the GM asks for WILL + Concentration DV 15, otherwise the character loses control for one scene.
- **Therapy** (500 Cr, 1 week) restores 2d6 humanity (not above the maximum, which drops by 2 per piece of cyberware).
- Examples: *neural link* (500 Cr) – required for a cyberdeck · *interface plugs* (500 Cr) · *cybereye* (100–1000 Cr, options: infrared, teleoptics +1 Perception at range) · *reflex booster* (5000 Cr, +1 initiative) · *subdermal armor* (1000 Cr, SP 11 body).

## 8. Healing & rest
- **Natural healing:** BODY HP per day of full rest.
- **First Aid** (TECH + First Aid DV 13): restores 1d6 HP (once per injury).
- **Stimpack** (50 Cr): restores 2d6 HP at once; more than 2 per day → WILL + Resist Torture/Drugs DV 15 or dazed for 1 round.
- **Safe rest** (capsule hotel 30 Cr / safehouse, 6 h): luck refilled, 1 HP per hour.
- **Ripperdoc:** 100 Cr per HP, removes critical injuries.

## 9. Netrunning
- Netrunners have the role skill **Interface** (rank 1–10) and need a neural link + cyberdeck.
- **Actions per round = 1 + Interface ÷ 4** (rounded up from 4, so 2 actions from rank 4).
- **Netrunning check:** Interface + 1d10 against the architecture's DV (basic 6, standard 8, uncommon 10, advanced 12).
- Actions: *Scan* (see architecture and floors), *Access* (one floor deeper), *Password/Control* (take over door, camera, turret), *Search* (find data), *Jack out* (log out safely).
- **ICE** attacks the netrunner (attack ICE strength + 1d10 vs Interface + 1d10): damage goes straight to HP (armor doesn't count), black ICE 3d6, killer ICE 5d6. Whoever hits 0 HP in the Net dies.
- **Programs** on the deck (slots = deck quality: basic 7, good 9, excellent 11): attackers (Sword 3d6 vs ICE), defenders (Armor: −4 damage), boosters (Eraser +2 stealth).

## 10. Experience (Improvement Points, IP)
- IP are awarded for overcome challenges and jobs (typically 10–40 IP per session, bonus for clever ideas).
- **Raise a skill:** new level × 20 IP (x2 skills: × 40). Example Handgun 4 → 5 costs 100 IP. Maximum 10.
- **Raise Interface:** new level × 60 IP.
- Stats don't rise through IP (only through cyberware or story events).

## 11. Movement, travel & time
- **Combat round:** 3 seconds. **Scene:** one continuous situation. **Tick:** the world's time unit (travel, heartbeat).
- **GOLDEN RULE: the player character is NEVER moved to another place automatically.** Not by the GM, not by the heartbeat, not by events. A change of place only happens when the player decides it (travel button in the HUD or an explicit wish). NPCs may ask, push or threaten – the player has to go themselves.
- **Travel cost per leg** (one connection on the map): **on foot 2 ticks, by vehicle 1 tick** (vehicle: higher risk of being scanned).
- **Route:** you can travel to every **discovered** place that can be reached via discovered places; the route goes leg by leg through the places in between.
- **Travel roll per leg:** 1d10 + ⌊LUCK ÷ 2⌋. If the result is **≤ danger + 3** (danger = the higher danger level of both places, +1 by vehicle), something happens on the way. More luck = less trouble.
- **Kind of event:** 1d10 + ⌊LUCK ÷ 2⌋ — **≤3** ambush · **4–5** police/corp checkpoint · **6–7** gang turf · **8** drone scan / roadblock (+1 tick) · **9** accident / obstacle · **10–11** street contact / rumour (maybe a new place) · **12+** lucky find.
- **An event interrupts the trip:** on the first leg the character is **on the road** between two places; later they are held up at the **last place reached**. The destination is NOT reached. The GM plays out the event; the trip only continues if the player wants to travel again (from the road: half a leg).
- **Escape / chase:** Athletics or Drive against the pursuer (opposed check).

## 12. Economy
- **Cost of living:** capsule hotel 30 Cr/night · conapt 500 Cr/month · food (kibble) 10 Cr/day.
- **Selling loot:** 50 % of the new price, with Trading (COOL + Trading DV 15) up to 75 %.
- **Price categories:** cheap 10 · everyday 20 · costly 50 · premium 100 · expensive 500 · very expensive 1000 · luxury 5000+.
- **Dealers:** ripperdoc (cyberware, healing) · fixer (jobs, contacts) · black market (weapons, decks, programs) · kiosk (stims, small stuff).

## 13. Living world (heartbeat)
While `"paused": false`, the heartbeat checks deadlines and rolls random events by the place's danger level (`danger_level` 1–5). Events go to `pending_events` and are woven into the next scene.

## 14. Map (fog of war)
Places are in `state.json` under `map.nodes` (name, type, position x/y, `discovered`, `visited`), connections under `map.edges`. Undiscovered places are hidden in the HUD. A place is **discovered** when the player learns about it (rumour, job, bought map, in sight) → `engine.py discover "<place>"`. Travel only goes via discovered places → `engine.py travel "<place>"` (see §11).
