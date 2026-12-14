# Kai 9000 Text-RPG Engine ("Neon Ash" & World Generator)

> 🌐 **New: English and German built in, any other language on demand.** The game asks for your language first; HUD, forms, WebUI, rulebook and voices follow it. Internal prompts are English now: **paste the new [`prompts/soul.txt`](prompts/soul.txt) and [`prompts/heartbeat.md`](prompts/heartbeat.md) into Kai again.**
>
> 🛠️ **Big update (Dec 2026):** HUD and voices are fixed. New: a Cyberpunk-RED-style rulebook, a fog-of-war map, free voice options, portraits and backdrops, and a visual-novel view. Real-device testing in Kai is in progress, so please report anything odd as an issue.


> *Warning: Installing this turns your entire Kai app into a fully interactive, turn-based dark cyberpunk text-RPG!* 🎲✨

---

## 🌟 Introduction

Welcome to the **Kai 9000 Text-RPG Engine**, a complete framework that transforms your Kai sandbox environment into a persistent, turn-based roleplaying game with AI TTS integration. Powered by local JSON states (`state.json`), a robust Python rules engine (`engine.py`), and interactive `kai-ui` components, this system supports continuous storytelling, background heartbeat events, skill progression, and custom world templates.

---

## 💡 Low-Cost / Free-Tier AI Setup

To ensure seamless gameplay and prevent rate limits or downtime, **we strongly recommend configuring at least two different AI providers** (e.g., your free Gemini API key combined with a free OpenRouter API key, or OpenCode). If one provider hits a rate limit, Kai or your background system can seamlessly fall back to the secondary model.

**Recommended models:**
- **Gemini 3.5 Flash Lite** (Via Gemini API — blazingly fast and reliable, high free limits!)
- **Nemotron 3.5 Super VL** (Via OpenRouter — great alternative to Gemini)
- **Deepseek V4 Flash Free** (Via OpenCode — works great too)

---

## ⚙️ Kai App Configuration (Heartbeat & Background Mode)

To get the full autonomous RPG experience, configure Kai's built-in features:

1. **Heartbeat Settings:** Enable Heartbeat in Kai's agent settings. Set it to run the Silent Worker prompt found in [`prompts/heartbeat.md`](prompts/heartbeat.md). This periodically checks your save state, advances time, and sends push notifications on critical events without interrupting your chat flow.
2. **Background / Persistent Shell:** The engine leverages Debian sandbox tools (`execute_shell_command`, background processes) to keep state persistent across turns and sessions.
3. **Dynamic UI (`kai-ui`):** The Game Master outputs structured JSON blocks (` ```kai-ui ``` `) that render native interactive buttons, tabs, badges, and stats inside your mobile app.

---

## 🌍 Rules: Neon Ash (Cyberpunk-RED-style) & Custom Worlds

- **Default setting: "Neon Ash"**, a gritty cyberpunk city with its own rulebook ([`rules.en.md`](rules.en.md) · [`rules.de.md`](rules.de.md)) based on the mechanics of *Cyberpunk RED* (written in our own words, not official material):
  - **1d10 + STAT + skill vs. DV** (9 easy … 29 superhuman). A 10 explodes (+1d10), a 1 fumbles (−1d10).
  - **10 stats** (INT, REF, DEX, TECH, COOL, WILL, LUCK, MOVE, BODY, EMP) and ~50 skills ([`data/skills.json`](data/skills.json)).
  - **HP, wounds and death saves**, **armor SP with ablation**, critical injuries, head shots.
  - **Humanity & cyberware**: every implant costs humanity, and EMP drops with it (cyberpsychosis below 20).
  - **Luck pool**, **netrunning** (Interface, ICE, programs), **improvement points (IP)**, economy.
- **The GM never does the maths.** `engine.py` handles every rule: `check "<Skill>" <DV>`, `damage 3d6 [head]`, `deathsave`, `heal`, `luck`, `humanity`, `ip`, `upgrade`, `discover`, `travel`.
- **Custom worlds:** use `templates/empty_world/` (`engine.py init empty_world`) or ask your Kai AI to generate a new world, rules and starting location.
- Old saves without `"ruleset": "neon_ash_red"` keep working with the old 2d6 rules.

### 🧑‍🎤 Character creation

The GM first shows a language picker (English, Deutsch, or type any other language), then a fixed form (`hud.py --create`): name, street name, gender, role, the 10 stats as sliders, and your look (for the portrait).
`engine.py create` then builds the character: HP, humanity, luck, the role's skills, gear and cyberware.

> **Good to know:** Kai's in-chat UI is static. Fields can't react to each other and nothing is calculated live,
> so a slider can't stop you from going over the 60 stat points. Instead, **when you submit, the stats are scaled
> to exactly 60 automatically** and your priorities are kept (all maxed → all 6). No extra step, and the GM just tells you what changed.

### 💬 Interactive mode or normal chat?

Both work; the GM adds `--interactive` when Kai runs in interactive mode.

| | Interactive mode | Normal chat |
|---|---|---|
| Looks | Visual-novel view: portraits left/right, dialogue cards with names, place picture on top | Scene text, HUD below |
| Pictures | shown at their best | shown, but smaller in the HUD |
| History | only the current screen | every turn stays to read back |
| Model needs to | answer with exactly one valid kai-ui block | write text + copy the HUD block |
| Best for | playing, especially with pictures | weaker models, reading back, finding problems |

**Recommendation:** play in interactive mode with a reliable model (Gemini 3.5 Flash Lite worked best in tests). Switch to the normal chat
when the view breaks or you want to read earlier turns. The game shows this tip once after character creation and in the ⚙️ Settings tab.

### 🌐 Languages

- **Built in:** English and German: HUD, character form, WebUI, map, rulebook, world (place names, gear) and skills.
- **Any other language:** pick "Other language" and type it (e.g. *Español*). The GM model translates the English UI pack
  **once**; `i18n.py install` checks every key and placeholder and stores it in `/root/rpg_save/lang/`. Until then menus
  stay English, the story is already in your language. Broken or missing keys fall back to English, so a pack can't break the HUD.
- **Switch later:** ⚙️ Settings tab in the HUD → language buttons (the world keeps its place names).
- **Internals are English:** soul, handbook, heartbeat and the engine's messages to the GM. That keeps every model on the same page.
- **Voices follow the language:** Gemini and ElevenLabs speak every language; Edge/Azure pick voices of your language
  (multilingual voices for rare ones); offline Piper voices exist for German and English (`sh install_local_tts.sh en`).

### 🗺️ Fog-of-war map

The **🗺️ Karte** tab in the in-chat HUD shows a city map that reveals itself as you play:

- Places live in `state.json` → `map.nodes` (position, type, danger, `discovered`, `visited`), roads in `map.edges`.
- Unknown places stay hidden; places next to a known one show up as **?**.
- With the WebUI running, the HUD shows the map as an **image** (`/map.svg`, drawn by the server). Without it, an **emoji grid** is shown instead. Either way, the map stays inside the Kai chat; you never have to switch apps.
- Travel buttons list every known place you can reach over known roads, with the tick cost.

### 🚶 Travel rules

- **The player character is never moved automatically**: not by the GM, not by the heartbeat, not by events. Only the player decides to travel.
- Each leg of a route costs **2 ticks on foot, 1 tick by vehicle**.
- Every leg gets a **travel roll** (1d10 + LUCK/2). If it fails, something happens on the way: ambush, police or corp checkpoint, gang turf, drone scan, accident, a street contact or a lucky find.
- An event **interrupts the trip**: you're stuck on the road or at a place in between, and the GM plays the event out. You continue only if you choose to.

---

## 📁 Save Isolation & Updates (Important!)

To keep your game saves safe and never overwrite them with `git pull`, the engine strictly separates code from save data:

### 🏠 Repository vs. Save Directory
- **`/root/rpg/`** — The clean Git repository containing code, templates, prompts, and documentation.
- **`/root/rpg_save/`** — Your private save directory containing `state.json`, `log.md`, and `rules.md`.

On first start, `engine.py init` copies the Neon Ash template (`templates/neon_ash/`, incl. map and rulebook) into `/root/rpg_save/`, but never overwrites existing files. **Starting a new game:** rename the old folder first (e.g. `mv /root/rpg_save /root/rpg_save_old`), then run `python3 /root/rpg/engine.py init`. All gameplay changes and saves happen **exclusively** in `/root/rpg_save/`.

### 🔄 Updating the Game
When you want to pull new features from the repository:

```bash
cd /root/rpg
git pull origin master
```

Your save files under `/root/rpg_save/` remain completely untouched and are never overwritten by Git.

---

## ▶️ How to Start the Game

1. **Configure System Prompt (Soul):** Copy the Game Master prompt from [`prompts/soul.txt`](prompts/soul.txt) and paste it into your Kai System/Soul instructions.
2. **Configure your Heartbeat:** Use [`prompts/heartbeat.md`](prompts/heartbeat.md) in Kai's settings. It runs silently, updates `world_tick`, checks for random events (~25%), and sends push notifications when something happens.
3. **Unpause / Pause the Game:** Use the **Pause/Unpause button** in the Kai-UI interface, or simply type "pause" or "unpause" in the chat. No shell editing needed.
4. **Send a Start Prompt in Chat:** Type a welcoming message to your Kai agent:
   > *"Wake up Runner, let's start the adventure in Neon Ash. Give me my first status and scene!"*

---

### 🚀 Quick Installation Guide

1. Get Kai 9000 here: https://kai9000.com
2. **Clone the repository directly into your sandbox root:**
   ```bash
   git clone https://github.com/dtrail/KAI-9k---RPG-Mode.git /root/rpg
   ```
3. **Configure your System Prompt (Soul)** using `prompts/soul.txt`.
4. **Configure your Heartbeat** using `prompts/heartbeat.md`.
5. **Start Playing:** Use the **Pause/Unpause button** in the Kai-UI interface (or type "unpause" in chat) to start the game, then open your chat and enjoy!

---

### 🔮 Future Roadmap
- Multiplayer via self-hosted local server (FastAPI / WebSockets) in Kai's Alpine environment, shareable over LAN or exposed via SSH tunnel / secured internet access.
- Dynamic audio system (`/music/ambient/` and `/music/combat/`).
- Fully local image generation on the phone (small diffusion models), if fast enough.

---

## 🔊 TTS Voice Audio (Web-UI)

The optional web front-end (`server.py`, FastAPI on port 8000) can narrate the latest
in-chat scene with per-character voices. The in-chat HUD (`kai-ui`) remains the primary
interface — the Web-UI is only needed for audio/settings.

### 🔋 Android battery optimisation — important!

> **Exclude your browser app from battery optimisation** (Android: *Settings → Apps →
> [Browser] → Battery → "Unrestricted"*). Otherwise Android may kill the browser /
> background process while the Web-UI is running, and TTS playback, the heartbeat
> scene check and the poll-based auto-narration will silently stop mid-scene.
> Same applies to the Kai app itself if heartbeat events seem to stop arriving.

### 🗣️ Speaker-tag scene format

Every GM scene stored for narration uses explicit speaker tags:

```
[Narrator]: Godis lays 400 credits on the scratched counter of Glitch & Co.
[Dex]: "Good choice, runner. The Mk.III has serious punch in the subnet."
[Narrator]: He slides the new cyberdeck across the counter.
```

Rules that matter:

1. **After every NPC line, set `[Narrator]:` again.** Without it the parser keeps
   narrating in the NPC's voice — the narrator "stays Dex".
2. **Untagged text before the first tag** is narrated as `[Narrator]`.
3. Recognised tags: `[Narrator]` / `[GM]`, `[Player_Name]` / `[Runner]`, plus any NPC name
   (e.g. `[Dex]`, `[Shiro]`) that has a voice mapping. Unknown tags are
   auto-registered with a gender-matching voice (see "Character voices & gender").
4. The Web-UI narrates the **latest** scene (`/root/rpg_save/latest_scene.json`), not an
   older buffer. If you hear an old shop-entry text, the scene file has not been
   updated yet — trigger a fresh scene first, then press *"Letzte Szene vertonen"*.

### 🎭 Character voices & gender

- The player character's `gender` is stored in `state.json` (set during character
  setup, e.g. `"gender": "männlich"`). When the GM speaks *for* the player character
  (`[Godis]` / `[Player_Name]`), the matching male/female voice for that engine is used.
- **Every character has a fixed gender** (male/female) in the character
  registry (`/root/rpg_save/characters.json`). It is set once — at the character's
  first appearance via the tag (`[Mira|w|ruhig, spöttisch]: ...`) or in the WebUI
  character editor — and cannot silently flip afterwards (the API answers `409`
  unless you force it). This prevents the classic bug of a male NPC suddenly
  speaking with a female voice because a stale default mapping survived.
- **Automatic voice assignment for new speakers:** on first sight the server picks
  a base voice from the gender-matching pool — Gemini's known prebuilt voices, or
  ElevenLabs voices loaded live from your account (`GET /v2/voices`, button
  "🔄 ElevenLabs-Stimmen laden" in the WebUI; cached in `voice_catalog.json`) —
  plus a small *deterministic* per-character pitch/speed/stability offset
  (hash of the speaker key, pitch clamped to ±6 %). Same character → same voice
  and same offsets in every scene, never re-rolled. Two NPCs sharing one base
  voice still sound like different people thanks to the pitch/style offsets.
- Each speaker key can have its own voice:
  - **Gemini:** prebuilt voice names (`voices` in settings, defaults:
    narrator `Kore`, Dex `Charon`, Shiro `Schedar`, Godis `Puck`). Gemini has
    no style/pitch parameter, so the delivery style is sent as a short spoken
    direction in front of the line ("Say in this tone (calm, mocking): ...");
    pitch is nudged with a tiny PCM resample.
  - **ElevenLabs:** voice IDs (`elevenlabs_voices`); `voice_settings`
    (stability / similarity_boost / style / speed) come from the character
    record. ElevenLabs has no native pitch parameter, so the small pitch
    offset is intentional and clamped.
- **Gender guard:** an explicit voice whose known gender contradicts the
  character's fixed gender is ignored in favour of the gender pool — no more
  female Dex / male narrator mix-ups from outdated settings.
- Voice IDs are finite (especially without a subscription). For minor NPCs it is
  perfectly fine — and much cheaper — to **reuse a base voice** and differentiate via
  the deterministic pitch offset and narration style instead of burning a custom voice slot
  per one-line character.
- Speaker-tag forms: `[Name]`, `[Name|m]`, `[Name|w|style text]`, `[Name|d]`
  (`m`/`male`/`männlich`, `w`/`female`/`weiblich`).
  `[Narrator]` ≡ `[Erzähler]` ≡ `[GM]`; `[Player_Name]` ≡ `[Godis]` ≡ `[Runner]`.
  Unknown speakers without a gender get any-pool voice and show as `unknown`
  in the WebUI editor until you fix it.

### 🎚️ Model selection & cost control

Defaults always favour the **cheapest adequate model**. Model names change often, so
the Web-UI asks the providers which TTS models your key can actually use
(**"🔄 Verfügbare Modelle per API laden"** → `GET /api/models`). Built-in fallbacks:

| Provider | Cheap / default | High-end (more $$$) |
|----------|-----------------|----------------------|
| Gemini | `gemini-2.5-flash-preview-tts` | `gemini-2.5-pro-preview-tts` |
| ElevenLabs | `eleven_flash_v2_5`, `eleven_turbo_v2_5`, `eleven_multilingual_v2` | `eleven_v3` |

Pick per scene/budget in the Web-UI settings. A stored model name that is not a
TTS model (e.g. an old `gemini-1.5-flash` setting) falls back to the cheap default.

> 💡 **Using Gemini for voices? Create a second API key with a different Google account.**
> Free-tier limits are counted per Google Cloud project/account. If the game master (chat model)
> and the voices use the same key, both draw from the same quota, and the voices can use up the
> quota your game needs (or the other way round). A separate key from another account keeps them apart.

### 🆓 Free voice options (no or free-tier keys)

| Engine (WebUI) | Cost | Key | Notes |
|---|---|---|---|
| **Offline on the phone** (Piper via sherpa-onnx) | free, offline | none | German (Thorsten, Kerstin, Thorsten-emotional with 8 moods, …) and English (Ryan, Amy, Alan, Jenny, …). ~4× faster than real time on a Galaxy S22. |
| **Edge voices** (`edge-tts`) | free | none | Microsoft neural voices in 140+ locales, picked for your game language. Unofficial endpoint, so it can break without notice. |
| **Azure Speech F0** | free tier (~500k chars/month) | Azure key + region | Same neural voices (+ extra German ones), supports moods (`[Name\|m\|angry]`). |
| Gemini TTS | free tier (limits vary) | Gemini key | see above |
| ElevenLabs | 10k credits/month free | xi-api-key | best quality, smallest free tier |

Install the local voices and edge-tts once (they go into `/root/rpg_save/tts/`, never into the repo):

```bash
sh /root/rpg/install_local_tts.sh                           # 2 voices (m + f) for your game language
sh /root/rpg/install_local_tts.sh en                        # English: Ryan + Amy
sh /root/rpg/install_local_tts.sh thorsten_emotional-medium ramona-low   # more voices
```

Voices are assigned by gender just like with the cloud engines. With the emotional Thorsten voice,
the style in the speaker tag (`flüsternd`, `wütend`, `müde`, …) picks the matching mood.

### 🖼️ Pictures: portraits, backdrops & visual-novel view

Pictures are **optional**: switch them on in the WebUI ("Bilder aktivieren") and pick an engine.

- **Portraits:** every character that speaks gets a portrait, painted **once** and reused.
  The GM describes a new character once (`hud.py ... --look "Mira=young woman, silver undercut, red jacket"`).
- **Backdrops:** every place gets a backdrop (scenery only) the first time you are there, also painted once
  (`--place-look "..."`, otherwise the map entry is used).
- **Visual-novel view** (Kai's interactive mode, `hud.py --interactive`): the whole turn is shown and you scroll.
  - The backdrop is at the top.
  - Narration is plain text.
  - Every spoken line is a card with the speaker's round portrait and name. The player is on the right, and NPCs alternate left and right.
- Descriptions are stored in `/root/rpg_save/visuals.json`, pictures in `/root/rpg_save/images/`.
  A background worker paints one picture at a time. Free tiers dislike parallel requests, and busy providers are retried automatically.
  On the very first appearance a picture may still be missing (initials are shown instead). It is there on the next turn.

| Engine | Cost | Key | Notes |
|---|---|---|---|
| **Pollinations** | free | none (optional token) | about 1 picture / 45 s without a token, small watermark |
| **Cloudflare Workers AI** (FLUX.1 schnell) | free daily allowance | account ID + API token | fast, no watermark |
| **Gemini image** | uses your Gemini key | Gemini key | free tier not guaranteed |

### 💸 How narration is billed (and why requests are batched)

- **Does it matter whether a scene is voiced in one call or one call per speaker?**
  - **ElevenLabs, Azure:** billed per character, so split or not, the credits are the same.
  - **Gemini:** billed per token, but the free tier also limits **requests per day**.
- **So the server keeps requests low:**
  - **Gemini** voices up to **two speakers in one request** (e.g. narrator + NPC).
  - **Azure** voices the **whole scene in a single request** (SSML switches voices mid-text).
  - **Local voices** cost nothing.

### 💳 Subscription checkbox

Tick **"ElevenLabs Creator / Pro subscription active"** if you have a paid plan:
custom voices are then available and rate limits are higher. Without a subscription,
stick to the built-in library voices. The checkbox is purely informational for
rate-limit/voice planning — the actual entitlement is enforced by the provider.

### 🔑 API keys & security

- Keys are entered in the Web-UI settings and stored **only locally** in
  `/root/rpg_save/settings.json` — never in the repo (`settings.json` is gitignored).
- Key inputs are password fields, not plain text.
- Save isolation: code lives in `/root/rpg`, all save data (state, keys, latest scene)
  in `/root/rpg_save`. `git pull` never touches your save.

### ▶️ Playing audio without double playback

`playLatest()` stops any currently playing `Audio` instance before starting a new one.
If you ever hear echo/delayed double narration, hard-reload the Web-UI. After a
`git pull` or any code change, restart the server (the frontend is served inline
from `server.py`):

```bash
bash /root/rpg/start_webui.sh            # start if not running (the GM does this once per session)
bash /root/rpg/start_webui.sh restart    # after updates; log: /root/rpg_save/webui.log
```

Auto-narration only plays scenes that appear **after** the page was opened (no replay
of old scenes on reload). Browsers block autoplay until the page got one tap — tap
*"Letzte Szene vertonen"* once, after that new scenes play automatically.

### 🧩 HUD generator (`hud.py`) — why the HUD no longer depends on the model

The in-chat HUD is built **by `hud.py` from `state.json`**, not improvised by the
model. Earlier versions of `hud.py` were a stub that only printed `HUD SCRIPT READY`,
so every model drew its own HUD — after an automatic model switch (rate limits) the
HUD came out incomplete. Now the GM just pastes the script output:

```bash
python3 /root/rpg/hud.py --scene "Mira wartet." --narration-file /tmp/scene.txt \
  --actions '[{"label":"Chip nehmen","event":"take_chip"}]' [--interactive] [--tab inventar]
```

- Tabs: ⚡ Aktion · 🧬 Charakter · 🎒 Inventar · 📜 Quests · 🗺️ Karte · ⚙️ Settings (open/start the WebUI)
  (WebUI status, *WebUI öffnen* / *WebUI starten* buttons).
- Extra stats from extended rule sets (any additional value or flat group in
  `state.json`) show up automatically in the Charakter tab.
- `--narration-file` normalises the speaker tags (`scene_tags.py`: missing
  `[Narrator]` added, narrator reset after quoted NPC lines, `[Erzähler]`/`[GM]`
  → `[Narrator]`) and writes `/root/rpg_save/latest_scene.json` for the WebUI.
- `--interactive` also renders the narration inside the HUD for Kai's interactive
  mode, where only kai-ui is visible.
- Offline tests: `python3 -m unittest discover -s tests`.

Note: the map intentionally lives **only** in the in-chat `kai-ui` HUD
— there is no map tab in the Web-UI.

---

## 📸 Screenshots

> The in-chat HUD below is generated by `hud.py`. Since the TTS update it also has a **🗺️ Karte** and a **⚙️ Settings** tab (WebUI status, open/start buttons).

<p align="center"><img src="screenshots/ui_story.png" width="350" alt="Story view"></p>
<p align="center"><img src="screenshots/ui_actions.png" width="350" alt="Actions tab"></p>
<p align="center"><img src="screenshots/ui_character.png" width="350" alt="Character tab"></p>
<p align="center"><img src="screenshots/ui_imventory.png" width="350" alt="Inventory tab"></p>
<p align="center"><img src="screenshots/ui_questboard.png" width="350" alt="Quest tab"></p>
<p align="center"><img src="screenshots/ui_heartbeat_events.png" width="350" alt="Heartbeat event"></p>
<p align="center"><img src="screenshots/background_shell.png" width="350" alt="Background shell"></p>
