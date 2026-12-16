# Kai 9000 Text-RPG Engine ("Neon Ash" & World Generator)

## ✅ Status: *Stable*

**************************************************************************************************************************************
🚀 **There is a much better version: PLEASE READ!** 

Inside Kai this game is rather slow, because the model has to run the commands and copy the whole screen in every turn. [Neon Ash](https://github.com/dtrail/Neon-Ash) is
the same game without Kai: it runs in the browser on Android, Windows, macOS and Linux, and a turn takes a few seconds. 

I was sick of all the paywalls that apps like Voyage, etc. are dropping in our faces! 
I get it. One wants to make money - but we can very easily have the same kind of fun FOR F*CKING FREE!

*In fact, this is the first AI RPG GM that runs fast, is entirely free to use (with several free providers) and provides similar 
features and quality compared to apps like Voyage, AI Dungeon, and so on! Visit my other repo and enjoy the game blazingly fast and
stable! And it's well optimized to even run on your phone (if you wish)!*

*It does NOT take millions of tokens just to set it up and generate your world! It won't eat up your free tier limits within minutes!
It just works and is fun!*

**Here you go:  [Neon Ash](https://github.com/dtrail/Neon-Ash).**

*This repository here stays as it is. No further updates, since it works so much better within its own environment.*
**************************************************************************************************************************************

> ⚠️ **Play in Kai's normal chat. Do NOT use Kai's interactive mode.** Kai's own prompt in interactive mode makes the model build
> its own UI instead of the game's HUD; you get a few buttons, no free-action field and no voice. In the normal chat every turn
> is a complete HUD with the whole scene as a visual novel.

> 🌐 **New: English and German built in, any other language on demand.** The game asks for your language first; HUD, forms,
> WebUI, rulebook and voices follow it. Internal prompts are English now: **paste the new [`prompts/soul.txt`](prompts/soul.txt)
> and [`prompts/heartbeat.md`](prompts/heartbeat.md) into Kai again** and start a new chat.

> 🛠️ **Neon Ash Lite (Dec 2026):** smaller rules (5 attributes, 10 skills, 2d6), a much shorter soul and heartbeat, and
> **one command per turn** (`turn.py`). Fast models like Gemini Flash Lite keep the game running instead of drowning in rules.
> Paste the new soul and heartbeat, start a new chat and say "new game" (old saves are archived, not deleted).

---

## 🌟 Introduction

The **Kai 9000 Text-RPG Engine** turns your Kai sandbox into a persistent, turn-based roleplaying game with voiced scenes.
The AI model is the Game Master (GM); scripts do everything that must be exact:

- `engine.py` rolls the dice and keeps every number (HP, credits, items, quests): the GM never edits the save by hand,
- `turn.py` takes the scene as plain text and prints the finished in-chat HUD (`kai-ui`, built by `hud.py`),
- `server.py` runs an optional WebUI for voices, pictures and settings.


The save (`state.json`) lives outside the code, so updates never touch your game.

---

## 💡 Low-cost / free-tier AI setup

Configure **at least two AI providers** in Kai (e.g. a free Gemini key plus a free OpenRouter key). If one hits a rate limit,
Kai falls back to the other.

**Models that worked well:**

| Model | Why |
|---|---|
| **Gemini 3.5 Flash Lite** (Gemini API) | Fast and the most reliable GM in our tests. 1 million tokens of context. Can be overloaded at busy hours, so keep a second provider. |
| **Nemotron 3.5 Super VL** (OpenRouter, also free) | Follows the commands well: HUD, pictures and voices all arrived. 1 million tokens of context. |
| **Deepseek V4 Flash Free** (OpenCode) | Worked as a free fallback. |

**What a model needs for this game:**
- **Tool calls.** The GM has to run shell commands. A model that can't (or garbles them) makes the scene up: nothing is saved or voiced.
- **A big context window.** Every turn adds a few thousand tokens to the chat (the commands, their output and the HUD the model copies).
  With 1 million tokens you can play for a long time; with 32,000 the chat is full after a few turns and Kai has to shorten it. Your
  save is safe either way, it lives in files. A new chat and "continue" empties the context.
- **Exact copying.** The HUD is several thousand characters of JSON. Weak models change it or mark it wrongly, and you see raw text.
- **Speed.** Copying the HUD is most of the waiting time, so a fast model matters more than a clever one. Long thinking only costs time.

**Not recommended:**
- **Routers that pick a random model** (e.g. OpenRouter's automatic choice): sooner or later you get one that is too weak. Pick a fixed model.
- **Small models on the phone** (e.g. Gemma 4 E2B): Kai gives it 4,096 tokens of context by default, less than one turn may need.
- **Gemma 4 26B free** (OpenRouter): big enough on paper, but every request was refused when we tried it (December 2026).

---

## 🚀 Installation

### Easy way: let Kai install it

Get Kai 9000 (https://kai9000.com), open a normal chat and paste this prompt (also in [`prompts/install.md`](prompts/install.md)).
The model clones the repo, installs what is missing, starts the WebUI and then walks you through the steps only you can do
(pasting the soul and heartbeat, WebUI settings):

```text
Install the "Neon Ash" text RPG from https://github.com/dtrail/KAI-9k---RPG-Mode into my sandbox and guide me through the setup.
Talk to me in my language. Run the commands yourself with the shell tool; show me only short results, no long logs.

1. Code: if `/root/rpg` exists, run `cd /root/rpg && git pull`. Otherwise
   `git clone -b stable https://github.com/dtrail/KAI-9k---RPG-Mode.git /root/rpg`.
   If git fails with a link/rename error, run `git config --global core.createObject rename` and try again.
2. Packages: check `python3 -c "import fastapi, uvicorn, pydantic"`. If that fails:
   `pip install -r /root/rpg/requirements.txt` (if pip refuses: add `--break-system-packages`),
   or `apt-get install -y python3-fastapi python3-uvicorn python3-pydantic`.
3. Save: `python3 /root/rpg/engine.py init` (never overwrites an existing game in `/root/rpg_save/`).
4. WebUI: `bash /root/rpg/start_webui.sh`, then check `python3 /root/rpg/hud.py --check` (should print OK).
5. Now explain what I must do by hand, step by step:
   a) Show the full content of `/root/rpg/prompts/soul.txt` in ONE code block and tell me to paste it into Kai's Soul / system instructions (replacing the old one).
   b) Show the full content of `/root/rpg/prompts/heartbeat.md` in ONE code block and tell me to enable the Heartbeat in Kai's agent settings and paste it there.
   c) Tell me to open http://127.0.0.1:8000 in the browser, tick "Enable pictures" (keep Pollinations) and "Enable voice narration" (Gemini TTS with an API key from a second Google account is best; offline voices: `sh /root/rpg/install_local_tts.sh`), save, and set the browser's battery usage to "Unrestricted" in Android's settings.
   d) Tell me to open Kai's settings, tab "General", and to switch OFF "Dynamic UI" (it makes the model invent its own buttons; the game's HUD is shown anyway) and to switch ON "Daemon Mode" (Android then closes Kai less often).
   e) Tell me to play ONLY in Kai's normal chat, never in interactive mode, and to start a NEW chat after pasting the soul, then write "new game". Whenever Kai was closed or restarted, or I opened another chat in between (tapping a heartbeat message does that too): a new chat again, and write "continue".
Rules: do not change any file in `/root/rpg/`; never put API keys into the repo; do not start the game in this chat.
```

### Manual way

1. Get Kai 9000: https://kai9000.com
2. Clone the repository into the sandbox:
   ```bash
   git clone -b stable https://github.com/dtrail/KAI-9k---RPG-Mode.git /root/rpg
   ```
   This is the **stable** build. The development branch is `master` (`-b master`).
3. **Soul:** paste [`prompts/soul.txt`](prompts/soul.txt) into Kai's Soul / system instructions.
4. **Heartbeat:** enable it in Kai's agent settings and paste [`prompts/heartbeat.md`](prompts/heartbeat.md).
   It runs silently, advances world time, rolls background events and sends a push notification when something happens.
5. **Kai's settings, tab *General*:** switch *Dynamic UI* **off** and *Daemon Mode* **on**.
   Dynamic UI tells the model to invent buttons and forms of its own; the game's HUD is shown anyway. The switch counts for
   new chats. Daemon Mode makes Android close Kai less often while you are in the browser.
6. Open Kai's **normal chat** (not interactive mode) and say something like:
   > *"Wake up, Runner. Let's start the adventure in Neon Ash."*

The GM creates the save, starts the WebUI and shows the language picker, then the character form.

> ⏳ **The first start takes a moment.** The model creates the save and starts the WebUI before the first
> HUD appears, and the first pictures are painted in the background. Give it a minute; later turns are faster.

---

## 🆓 Recommended setup: every feature, high quality, free

1. **Start the game** in Kai's normal chat (see Installation). The GM starts the WebUI for you.
2. **Open the WebUI**: *⚙️ Settings* button in the HUD → *Open WebUI* (or `http://127.0.0.1:8000` in the browser).
3. **Pictures:** tick *"Enable pictures"* and keep the preset engine (**Pollinations**: free, no key).
   Every place on the map then gets one picture, shown when you arrive there.
4. **Voices:** tick *"Enable voice narration"*, engine **Gemini TTS**, keep the preset cheap model.
   - **Use a Gemini API key from a second Google account** for the voices
     ([Google AI Studio](https://aistudio.google.com/apikey)). If your GM also runs on Gemini, both would otherwise share
     one free quota and the voices eat the GM's requests. Two accounts = two free quotas.
5. **Fallbacks for when the voice quota is used up** (switch the engine in the WebUI):
   1. **ElevenLabs** free tier (10k credits per month, best quality): add the key, *"Load ElevenLabs voices via API"*.
   2. **Offline voices** on the phone: no key, no limit, no internet (`sh /root/rpg/install_local_tts.sh`).
      Or **Edge voices** (free, no key, but an unofficial endpoint).
6. **Save settings**, then tap *"Voice the last scene"* once (browsers block autoplay until the first tap).
   From then on every new scene is voiced automatically. Keep the WebUI open and exclude the browser from battery optimisation.
7. **Tip: pin the WebUI tab** in your browser, so it stays open and you find it again with one tap after switching back to Kai.

> ⏳ **Voices need a few seconds.** The WebUI waits until the whole scene is synthesized before it plays, so expect a short
> pause after each turn, longer on the very first scene (voices are assigned, free tiers warm up, offline voices load the model).

Why Gemini first: its free tier resets **every day**, while ElevenLabs' 10k credits (about 10k characters) are a **monthly**
budget, which a few evenings of play use up. Exact free limits change often; check them in AI Studio and on elevenlabs.io.

---

## ▶️ How a turn works

1. You press an action button or type a free action in the HUD.
2. Options that can fail show your chance on the button: *Hack the drone · 🟡 Hacking* (🟢 good, 🟡 open, 🔴 risky). The GM only names
   skill and difficulty when it writes the option (`[Hacking 13]`); the script works out the chance from your character and rolls when
   you press it. For actions you type yourself the GM rolls: `engine.py check <skill> <DV>`. The HUD shows the roll above the scene (skill, dice, bonuses, needed
   number, result). The dice come from the script, not from the model, and are never voiced.
3. The GM writes the scene with speaker tags and passes it to **one command**:
   ```
   python3 /root/rpg/turn.py <<'EOF'
   [Narrator]: Rain drums on the window.
   [Mira|f|calm]: "You're late, runner."
   ACTIONS: Take the chip | Ask about the job | Leave
   DO: item add "Data chip" | contact "Mira" "offers a job"
   LOG: Met Mira, she offers a job.
   EOF
   ```
   `DO:` lists what the scene changes: damage, money, items, quests, people, injuries. The scripts write it into the save before
   the HUD is built. Nothing depends on the model's memory: every turn starts with the facts and the last scene from the files.
4. The answer in the chat is **only the HUD block** turn.py printed. The scene is inside it as a visual novel:
   - the dice rolls of this turn, then a picture of the place if you have just arrived there,
   - narrator text labelled **Narrator:** (in German **Erzähler:**),
   - every spoken line as a quote with the speaker's name,
   - then the actions and the free-action field.

   The tabs ⚡ Action and 📜 Quests come with every answer. *🧬 Character & inventory* opens both on one page, with the options of the
   scene below them, so you can compare and choose right there. That page, *🗺️ Map*, *⚙️ Settings* and the complete lists (*Show all*,
   *Upgrade*, *Equip*) are fetched on demand, because Kai has to ask the model for them; *↩ Back to the scene* leads back.
5. The WebUI voices exactly that scene; the story log is written automatically.

If the GM forgets the scene text or reuses the old one, the scripts remind it (`GM NOTE`), and an old scene is never voiced twice.

**Pause / resume:** the button in *⚙️ Settings*, or type "pause" / "resume". Your next action resumes the game by itself.
The heartbeat does nothing while paused.

> ⏱️ **Why a turn takes a while:** the scripts need about 0.1 seconds each. The time goes into the model, which types the scene
> and then the whole HUD, and into Kai, which shows every command for at least 2 seconds. So the HUD is kept as short as Kai
> allows, and one command does as much as possible.

---

## 🌍 Rules: Neon Ash Lite & custom worlds

Story first: the rules are short ([`rules.en.md`](rules.en.md) · [`rules.de.md`](rules.de.md), about 3 KB each).

- **Checks:** **2d6 + attribute + skill (+ gear)** vs. DV **10** easy · **13** normal · **15** hard · **18** very hard.
  Double six = critical success, double one = fumble. Roll only when failure is interesting; failure moves the story on.
- **5 attributes** (−1 to +3): Body, Reflexes, Tech, Mind, Presence.
- **10 skills** (0–4): Melee, Athletics, Shooting, Stealth, Hacking, Tech, Medicine, Perception, Persuasion, Streetwise.
  Tools help automatically (cyberdeck +1 Hacking, medkit +1 Medicine …).
- **6 roles:** Netrunner, Solo, Techie, Medtech, Fixer, Nomad, each with skills, gear, credits and a bit of cyberware.
- **HP** = 10 + 2 × Body; armor subtracts from damage; at a third or less −1 on checks; at 0 HP you're down, not dead.
- **Weapons:** light 1d6, medium/heavy 2d6, very heavy 3d6. **Luck:** 3 points for rerolls.
- **XP:** 1 per job (2 for a big one); a skill to level N costs N XP (*Upgrade* under 🧬 Character).
- **The GM never does the maths or edits the save.** `engine.py` has a short command for everything:
  `status`, `check`, `attack`, `damage`, `heal`, `luck`, `credits`, `item add|use|remove`, `equip`, `quest`, `contact`,
  `condition`, `xp`, `upgrade`, `at`, `discover`. It refuses what can't happen (not enough money, item not there).
- **Custom worlds:** `engine.py init empty_world`, or ask the GM to generate a new world, rules and starting place.
- Saves from the older rule sets: start a new game (the engine says so; the old game is archived).

### 🧑‍🎤 Character creation

The GM shows a language picker (English, Deutsch, or type any other language), then a fixed form (`hud.py --create`):
name, street name, gender, role, the 5 attributes as sliders and your look (the GM describes you that way).
`engine.py create` builds the character: HP, luck, skills, gear (weapon and armor equipped) and cyberware.

> **Good to know:** Kai's in-chat UI is static. Fields can't react to each other and nothing is calculated live,
> so a slider can't stop you from going over the 4 attribute points. **When you submit, the attributes are adjusted to
> exactly 4** and your priorities are kept. No extra step; the GM just tells you what changed.

### 🌐 Languages

- **Built in:** English and German: HUD, character form, WebUI, map, rulebook, world (place names, gear) and skills.
- **Any other language:** pick "Other language" and type it (e.g. *Español*). The GM translates the English UI pack
  **once**; `i18n.py install` checks every key and placeholder and stores it in `/root/rpg_save/lang/`. Until then the menus
  stay English, the story is already in your language. Broken or missing keys fall back to English, so a pack can't break the HUD.
- **Switch later:** *⚙️ Settings* in the HUD → language buttons (the world keeps its place names).
- **Internals are English:** soul, handbook, heartbeat and the engine's messages to the GM, so every model reads the same thing.
- **Voices follow the language** (see below).

### 🗺️ Fog-of-war map

The **🗺️ Map** button opens a large city map that reveals itself as you play:

- A circle shows where you are. Unknown places stay hidden; places next to a known one show up as **?**.
- Places live in `state.json` → `map.nodes` (position, type, danger, `discovered`, `visited`), roads in `map.edges`.
- With the WebUI running the map is a picture (`/map.svg`), otherwise an emoji map with a list of places.
- **It is only for orientation.** There are no travel buttons, so nobody can slip out of a dangerous scene through the map.

### 🚶 Going somewhere

- You travel **in the story**: pick a button or type where you want to go. With a threat around, the GM has to roll first;
  a failure stops you on the way or has its price.
- With every scene the GM states where you are at its end (`AT:`). The script then moves the circle, the status line and the clock:
  **2 ticks per road on foot, 1 tick by vehicle** (1 tick = 30 minutes). A new place the story leads to appears on the map.
- **The player character is never moved automatically**: not by the heartbeat, not by events.

---

## 📁 Save isolation & updates

- **`/root/rpg/`**: the Git repository (code, templates, prompts, docs).
- **`/root/rpg_save/`**: your save (`state.json`, `log.md`, `rules.md`, settings, pictures, voices). Never in the repo.

`engine.py init` copies the world template into `/root/rpg_save/` and never overwrites existing files.
A save guard checks `state.json` before every HUD: broken JSON or impossible values are repaired, and the last good
version is kept in `backups/`.

**New game:**

1. Say "new game" in the chat (any language). The GM runs `engine.py newgame`: the old game (state, log, pictures,
   character voices) moves to `/root/rpg_save/archive/<date-time>/`, and the game starts over with the language picker.
   Your settings, API keys and offline voices stay.
2. **Clean up Kai too:** delete Kai's memories about the old game and start a **new chat**. Otherwise the model
   remembers old characters, places and the old language and mixes them into the new game.

**Update:**

```bash
cd /root/rpg && git pull
bash /root/rpg/start_webui.sh restart
```

This updates the branch you installed. To move to the other one: `cd /root/rpg && git fetch && git switch stable` (or `master`).

Your save is never touched by Git. If the Soul or Heartbeat prompt changed, paste them into Kai again.

---

## 🔊 Voices & WebUI

The WebUI (`server.py`, FastAPI on port 8000, `http://127.0.0.1:8000`) voices every new scene with a voice per character.
It also holds all settings: TTS engine and models, API keys, pictures, character voices.

```bash
bash /root/rpg/start_webui.sh            # start if not running (the GM does this once per session)
bash /root/rpg/start_webui.sh restart    # after updates; log: /root/rpg_save/webui.log
bash /root/rpg/start_webui.sh stop       # also a button in the HUD (Settings) and in the WebUI (Settings)
```

*⚙️ Settings* in the HUD shows whether the WebUI runs and has *Open* / *Start* / *Restart* / *Stop WebUI* buttons.

**First time:** tick *"Enable voice narration"*, pick an engine, save, then tap *"Voice the last scene"* once.
Browsers block autoplay until the page got one tap; after that new scenes play automatically.
Keep the WebUI open in the browser while you play; **pin the tab** so it doesn't get lost among other tabs.
**In the background:** Android freezes silent browser pages, so the WebUI plays an inaudible tone while *"Voice new scenes
automatically"* is on. It shows up like a music player in the notification bar (pause/play holds the voice) and pauses other
music apps. After every (re)load of the page, tap it once: the line under the last scene says whether it stays awake.
Each scene takes a few seconds to load before it plays, the first one a bit longer.

### 🔋 Android battery optimisation: important!

> **Exclude your browser from battery optimisation** (Android: *Settings → Apps → [Browser] → Battery → "Unrestricted"*).
> Otherwise Android may stop the browser in the background and narration stops mid-scene.
> The same applies to the Kai app if heartbeat events stop arriving.

### 🐢 The model thinks forever

The game needs no reasoning ("thinking"): the scripts do the rules and print the exact next command. Kai 3.3.0 has no switch for it, so the
soul and the output of every turn tell the model to act at once. That is a request, not a switch: some models think anyway. If a model still
broods or tries out arguments, stop it and take another one (see *Models that worked well*); don't let a router pick a random model.

### 🧯 The story goes on in the chat, but the WebUI shows an old scene

No voice and no picture either? Then the GM wrote the scene into the chat itself instead of running the game's commands, and nothing
of it was saved. The line above the scene in the WebUI tells when the last real one came in.

1. Press the next button in the chat. It carries the command, and the GM is told to make up for what it missed.
2. If it happens again: open a **new chat** in Kai and write "continue". The game goes on from the last saved scene.

**Start a new chat and write "continue" whenever you come back to the game:** after Kai was closed or restarted, and after you opened
another chat in Kai (tapping a heartbeat message does that too). Kai (3.3.0) keeps the text of a chat, but not the commands the GM ran in it.
The model then sees only finished HUDs, copies them and makes up scenes; Gemini may refuse such a chat altogether, and another
configured service answers instead (*"Answered by …"* below the message). After a restart the HUD and the WebUI remind you until the
next scene is saved. Every saved scene is still there, and a short new chat also answers faster.

Check that *Dynamic UI* is off (Kai's settings, tab *General*).

### 🗣️ Speaker tags

The GM writes every scene with speaker tags. You never see the tags themselves, only who speaks:

```
[Narrator]: Rain drums on the corrugated roof.
[Mira|f|calm, mocking]: "You're late, runner."
[Narrator]: She slides a chip across the counter.
```

- After every character line the GM goes back to `[Narrator]:`; untagged text counts as narrator.
- A new character gets gender and speaking style once: `[Name|m|style]` or `[Name|f|style]`. After that `[Name]` is enough.
- `[Narrator]`, `[Erzähler]` and `[GM]` are the same speaker.

### 🎭 Character voices & gender

- **Every character has a fixed gender** in `/root/rpg_save/characters.json`, set on the first appearance (or in the WebUI
  character editor). It can't silently flip, so a male NPC never suddenly gets a female voice.
- **New speakers get a voice automatically** from the gender-matching pool of the engine, plus a small fixed pitch/speed
  offset per character. Same character → same voice in every scene. Two NPCs sharing a base voice still sound different.
- **Gemini:** prebuilt voices; the speaking style is sent as a short direction ("Say in this tone (calm, mocking): …").
- **ElevenLabs:** voices from your account (*"Load ElevenLabs voices via API"* in the WebUI); stability/style/speed per character.
- Minor NPCs can share a base voice; that is cheaper than a custom voice per one-line character.

### 🎚️ Models & cost

Defaults favour the **cheapest adequate model**. *"Load available models via API"* asks the providers which TTS models your
key can use. Built-in fallbacks:

| Provider | Cheap / default | High-end |
|---|---|---|
| Gemini | `gemini-2.5-flash-preview-tts` | `gemini-2.5-pro-preview-tts` |
| ElevenLabs | `eleven_flash_v2_5`, `eleven_turbo_v2_5`, `eleven_multilingual_v2` | `eleven_v3` |

A stored model name that is not a TTS model falls back to the cheap default.

> 💡 **Using Gemini for voices? Create a second API key with a different Google account.**
> Free-tier limits count per Google account/project. If the GM (chat model) and the voices share a key, the voices can use up
> the quota your game needs, or the other way round.

### 🆓 Free voice options

| Engine (WebUI) | Cost | Key | Notes |
|---|---|---|---|
| **Offline on the phone** (Piper via sherpa-onnx) | free, offline | none | German (Thorsten, Kerstin, Thorsten-emotional with 8 moods, …) and English (Ryan, Amy, Alan, Jenny, …). ~4× faster than real time on a Galaxy S22. |
| **Edge voices** (`edge-tts`) | free | none | Microsoft neural voices in 140+ locales, picked for your game language. Unofficial endpoint, can break without notice. |
| **Azure Speech F0** | free tier (~500k chars/month) | Azure key + region | Same neural voices (+ extra German ones), supports moods (`[Name\|m\|angry]`). |
| Gemini TTS | free tier (limits vary) | Gemini key | every language |
| ElevenLabs | 10k credits/month free | xi-api-key | best quality, every language |

Install the offline voices and edge-tts once (into `/root/rpg_save/tts/`, never into the repo):

```bash
sh /root/rpg/install_local_tts.sh                                       # 2 voices (m + f) for your game language
sh /root/rpg/install_local_tts.sh en                                    # English: Ryan + Amy
sh /root/rpg/install_local_tts.sh thorsten_emotional-medium en_GB-alan-medium   # single extra voices
```

With the emotional Thorsten voice the style in the speaker tag (whispering, angry, tired, …) picks the matching mood.
Other languages than German and English: use Edge, Azure, Gemini or ElevenLabs.

### 💸 How narration is billed

- **ElevenLabs, Azure:** billed per character, so one request or one per speaker costs the same.
- **Gemini:** billed per token, but the free tier also limits **requests per day**. So the server voices up to
  **two speakers per request**, and **Azure** the whole scene in one request.
- **Offline voices** cost nothing.

---

## 🖼️ Pictures: one per place

Pictures are **optional**: switch them on in the WebUI (*"Enable pictures"*) and pick an engine.

- **A picture is only painted when you reach a place on the map for the first time.** It is stored and shown again whenever you come
  back. While you stay somewhere, and for side streets or the way in between, there is none: that keeps the turns fast.
- The GM may describe a new place (`PLACE: smoky bar, neon signs`), otherwise its name and kind are used.
- Descriptions are stored in `/root/rpg_save/visuals.json`, pictures in `/root/rpg_save/images/`.
  A background worker paints them and retries busy providers.

| Engine | Cost | Key | Notes |
|---|---|---|---|
| **Pollinations** | free | none (optional token) | about 1 picture / 45 s without a token, small watermark |
| **Cloudflare Workers AI** (FLUX.1 schnell) | free daily allowance | account ID + API token | fast, no watermark |
| **Gemini image** | uses your Gemini key | Gemini key | free tier not guaranteed |

---

## 🔑 API keys & security

- Keys are entered in the WebUI and stored **only locally** in `/root/rpg_save/settings.json`, never in the repo.
- Key fields are password fields.
- The GM may write only to `/root/rpg_save/` and `/tmp/`. A code guard restores the game code if something in the chat changed it.

---

## 🧩 For developers

- **Turn:** `turn.py` reads the scene plus `ACTIONS:`/`DO:`/`LOG:`/`AT:`/`PLACE:`/`ALERT:` lines from stdin, runs the `DO:` line
  through `engine.py`, writes the scene for the WebUI and the log, and calls `hud.py`, which builds the whole HUD from `state.json`.
  The same call twice changes nothing twice; if the GM only corrects its text, the `DO:` line is not booked again.
- **The model copies every HUD** a script prints, and that typing is most of the waiting time. `dump()` therefore prints the shortest
  spelling Kai's parser accepts, lists show the newest entries (`--all` has the rest), and several choices
  become one dropdown. `tests/kai_ui.py` is a port of that parser: the tests read every HUD the way the phone does.
- **Pages on demand:** `python3 /root/rpg/hud.py --tab character` (with the inventory), `--tab map`, `--tab settings`, `--tab inventory --all`; back to the last scene: `--tab action`.
- **Size limit:** Kai cuts a command's output in the middle at 15,000 characters and the packed tool result at 20,000; half a HUD
  makes the model invent the rest. `fitted_hud()` keeps every block below that.
- **Buttons** carry `run` (the exact command) and `gm` (what to do with it, in full: "run it, …, answer ONLY with the kai-ui block …").
  Story buttons run `engine.py act --pick "<choice>"`, items `act --use`: it prints the story so far, where
  things stand and the next steps including the `turn.py` template. **Do not shorten either half:** a reminder without a command
  made Gemini write scene and HUD itself, and a bare "story turn" relies on a soul that may be an old one. Cost: about one second per turn.
- **Skipped turns:** `act` tells the GM when the last action never reached `turn.py`, and when a pressed button belongs to no saved
  scene. `latest_scene.json` also remembers the process number of the Kai app (`rpgpaths.app_run()`), so HUD and WebUI notice a restart.
- Extra values from extended rule sets show up automatically under Character.
- **Scene tags:** `scene_tags.py` normalises them and `hud.py` stores the scene in `/root/rpg_save/latest_scene.json` for the WebUI.
- **Texts:** every player-facing text is in `lang/en.json` and `lang/de.json`; the WebUI page is `webui.html` with `{{keys}}`.
- **Prompts:** `prompts/soul.txt` (about 2 KB, story and turn flow), `prompts/heartbeat.md` (under 1 KB),
  `prompts/gm_handbook.md` (reference the GM reads only when needed: commands, buttons, new game).
- **Tests:** `python3 -m unittest discover -s tests`.
- **Branches:** development happens on `master`; a build that has proven itself goes to `stable`.

---

## 🔮 Roadmap

- Multiplayer via a self-hosted local server (FastAPI / WebSockets), shared over LAN or a secured tunnel.
- Ambient and combat music.
- Fully local picture generation on the phone (small diffusion models), if fast enough.

---

## 📸 Screenshots

Taken in Kai's normal chat with Gemini 3.5 Flash Lite as GM (German game language). They show an earlier version: portraits are gone;
character, inventory and map have pages of their own.

<p align="center"><img src="screenshots/visual_novel.jpg" width="350" alt="Visual novel: narrator text and a dialogue card with the speaker's portrait"><br><em>Visual novel: narrator text and a dialogue card with the speaker's portrait</em></p>
<p align="center"><img src="screenshots/storyflow.jpg" width="350" alt="A turn in the chat: place picture, narrator, the player's own line on the right"><br><em>A turn in the chat: place picture, narrator, the player's own line on the right</em></p>
<p align="center"><img src="screenshots/scenery.jpg" width="350" alt="HUD header with status badges, tabs and the backdrop of the current place"><br><em>HUD header with status badges, tabs and the backdrop of the current place</em></p>
<p align="center"><img src="screenshots/actions.jpg" width="350" alt="Action buttons, free-action field and pause"><br><em>Action buttons, free-action field and pause</em></p>
<p align="center"><img src="screenshots/character.jpg" width="350" alt="Character tab with the player's portrait, street name, role and stats"><br><em>Character tab with the player's portrait, street name, role and stats</em></p>
<p align="center"><img src="screenshots/inventory.jpg" width="350" alt="Inventory: equipped slots, gear with Equip / Use buttons"><br><em>Inventory: equipped slots, gear with Equip / Use buttons</em></p>
<p align="center"><img src="screenshots/map.jpg" width="350" alt="Fog-of-war map: known places, roads and unexplored spots (?)"><br><em>Fog-of-war map: known places, roads and unexplored spots (?)</em></p>
<p align="center"><img src="screenshots/ui_heartbeat_events.png" width="350" alt="Heartbeat event arriving while you are away"><br><em>Heartbeat event arriving while you are away</em></p>
<p align="center"><img src="screenshots/background_shell.png" width="350" alt="The scripts running in Kai's sandbox shell"><br><em>The scripts running in Kai's sandbox shell</em></p>
