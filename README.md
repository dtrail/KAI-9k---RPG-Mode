# Kai 9000 Text-RPG Engine ("Neon Ash" & World Generator)

> *Warning: Installing this turns your entire Kai app into a fully interactive, turn-based dark cyberpunk text-RPG!* 🎲✨

---

## English Overview

Welcome to the **Kai 9000 Text-RPG Engine**, a complete framework that transforms your Kai sandbox environment into a persistent, turn-based roleplaying game. Powered by local JSON states (`state.json`), a robust Python rules engine (`engine.py`), and interactive `kai-ui` components, this system supports continuous storytelling, background heartbeat events, skill progression, and custom world templates.

### 💡 Low-Cost / Free-Tier Setup Recommendation
To ensure seamless gameplay and prevent rate limits or downtime, **we strongly recommend configuring at least two different AI providers** (e.g., your free Gemini API key combined with a free OpenRouter API key, or OpenCode). If one provider hits a rate limit or encounters an error, Kai or your background system can seamlessly fall back to the secondary model, keeping the game world alive and responsive.

Recommended models:

- Gemini 3.5 Flash Lite (Via Gemini API. blazingly fast and reliable. High free tier usage limits!)
- Nemotron 3.5 Super VL (Via OpenRouter. Similarly fast and reliable. Good alternative to Gemini)
- Deepseek V4 Flash Free (via OpenCode. Works great, too.)


### ⚙️ Kai App Configuration (Heartbeat & Background Mode)
To get the full autonomous RPG experience, configure Kai's built-in features:
1. **Heartbeat Settings:** Enable Heartbeat in Kai's agent settings. Set it to run the Silent Worker prompt (found in [`prompts/heartbeat.md`](prompts/heartbeat.md)). This periodically checks `state.json`, advances time, and sends push notifications on critical events without interrupting your chat flow.
2. **Background / Persistent Shell:** The engine leverages Debian sandbox tools (`execute_shell_command`, background processes) to keep state persistent across turns and sessions.
3. **Dynamic UI (`kai-ui`):** The Game Master outputs structured JSON blocks (` ```kai-ui `) that render native interactive buttons, tabs, badges, and stats inside your mobile app.


### 🌍 Cyberpunk RED Lite & Custom Worlds (AI-Powered Generation)
- **Default Setting:** Out of the box, the engine runs **"Neon Ash"**, a gritty, turn-based cyberpunk setting inspired by *Cyberpunk RED Lite* (attributes, skills, combat ticks, hacking, and inventory management).
- **Custom Worlds:** Want fantasy, horror, or post-apocalypse? Use the included template in `templates/empty_world/` or simply **prompt your Kai AI** directly in the chat to generate a brand new world, rules, and starting location based on your custom prompt!

### ▶️ How to Start the Game
1. **Configure System Prompt & Heartbeat** (as shown above).
2. **Unpause the Game:** Open `/root/rpg/state.json` and ensure `"paused": false`.
3. **Send a Start Prompt in Chat:** Type a welcoming message to your Kai agent in a new chat to kick off the Game Master and render your first interactive UI block. For example:
   > *"Wake up Runner, let's start the adventure in Neon Ash. Give me my first status and scene!"*


### 🚀 Quick Installation Guide (Even for Beginners!)
Since this might run on popular GitHub profiles, here is the foolproof setup guide:

1. Get Kai 9000 here: https://kai9000.com
2. **Clone the repository directly into your sandbox root:**
   ```bash
   git clone https://github.com/dtrail/KAI-9k---RPG-Mode.git /root/rpg
   ```
3. **Configure your System Prompt (Soul):**
   Copy the Game Master prompt from [`prompts/game_master.md`](prompts/game_master.md) and paste it into your Kai System/Soul instructions. *(Note: You can change the language setting inside the prompt to English, German, or any other language!)*
4. **Configure your Heartbeat:**
   In Kai's settings, set up your Heartbeat task using the Silent Worker prompt found in [`prompts/heartbeat.md`](prompts/heartbeat.md). This runs quietly in the background, updates time, and sends push notifications when events occur.
5. **Start Playing:**
   Ensure `"paused": false` in `state.json`, open your chat, and enjoy!

---

### ▶️ Things to come later
- Multiplayer! Should be possible by implementing a self-hosted local server directly in Kai's Apline environment. It then could be shared inside a LAN or otherwise even made public with secured access. For example, using an SSH tunnel or a Python Backend Server (FastAPI / WebSockets) could do it.
- The point above could even solve another problem I'm thinking about - image generation! Since the app doesn't support direct use of image generating models, we could call them from the backend and provide the images via our custom backend server to send them directly into the chat! Even the use of small image models that can be run on a phone (Stable Diffusion Tiny, LCM or LoRa) would be possible. We could expose a small WebUI and at the same time, which basically runs the game inside aa browser window, but still in the app's chat. And if we use a custom server anyway, it could also handle the game logics more efficiently - all still running on the device.
- If somehow possible (maybe now, maybe with future app versions), including sounds and music would be great as well. I'm looking for ways to make it real.
- For now, if you want some ambient music, you can always play some playlists via Youtube or Spotify while playing.
So stay tuned! It's just the beginning :-)




## 📸 Interface Preview (Kai-UI)

Here is a glimpse of how the RPG looks and runs inside the Kai app:

### Story View
<p align="center"><img src="screenshots/ui_story.png" width="350" alt="Story View"></p>

### Actions & UI
<p align="center"><img src="screenshots/ui_actions.png" width="350" alt="Actions & UI"></p>

### Character Stats
<p align="center"><img src="screenshots/ui_character.png" width="350" alt="Character Stats"></p>

### Inventory
<p align="center"><img src="screenshots/ui_imventory.png" width="350" alt="Inventory"></p>

### Questboard
<p align="center"><img src="screenshots/ui_questboard.png" width="350" alt="Questboard"></p>

### Heartbeat Events
<p align="center"><img src="screenshots/ui_heartbeat_events.png" width="350" alt="Heartbeat Events"></p>

### Background Shell
<p align="center"><img src="screenshots/background_shell.png" width="350" alt="Background Shell"></p>


## Deutsche Anleitung



> *Achtung: Hiermit verwandelst du deine gesamte Kai-App in ein interaktives, rundenbasiertes Text-RPG!*

Dieses Repository enthält die vollständige Engine für textbasierte Rollenspiele in Kai 9000. Im Ordner `/root/rpg/` läuft die Welt von **Neon Ash** (Cyberpunk). Fertige Prompt-Vorlagen findest du unter [`prompts/`](prompts/).

### 💡 Empfohlenes Setup für minimale Kosten & maximale Zuverlässigkeit
Konfiguriere am besten **mindestens zwei verschiedene KI-Provider** (z. B. einen kostenlosen Gemini API Key und einen kostenlosen OpenRouter Key oder OpenCode). Sollte ein Modell ausfallen oder ein Rate-Limit erreichen, springt das andere nahtlos ein.

### 🛠️ Einrichtungsschritte
1. Klone das Repository direkt in das Root-Verzeichnis deiner Sandbox:
   ```bash
   git clone https://github.com/dtrail/KAI-9k---RPG-Mode.git /root/rpg
   ```
2. Trage den GM-Systemprompt aus [`prompts/game_master.md`](prompts/game_master.md) in deine Kai-Systemanweisungen ein (die Sprache lässt sich dort direkt anpassen).
3. Trage den Heartbeat-Prompt aus [`prompts/heartbeat.md`](prompts/heartbeat.md) in die Heartbeat-Einstellungen von Kai ein.
4. Starte das Spiel in `state.json` (`"paused": false`) und los geht's!
