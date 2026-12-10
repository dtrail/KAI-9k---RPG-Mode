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

---

## ⚙️ Kai App Configuration (Heartbeat & Background Mode)

To get the full autonomous RPG experience, configure Kai's built-in features:

1. **Heartbeat Settings:** Enable Heartbeat in Kai's agent settings. Set it to run the Silent Worker prompt (found in [`prompts/heartbeat.md`](prompts/heartbeat.md)). This periodically checks `state.json`, advances time, and sends push notifications on critical events without interrupting your chat flow.
2. **Background / Persistent Shell:** The engine leverages Debian sandbox tools (`execute_shell_command`, background processes) to keep state persistent across turns and sessions.
3. **Dynamic UI (`kai-ui`):** The Game Master outputs structured JSON blocks (```kai-ui```) that render native interactive buttons, tabs, badges, and stats inside your mobile app.

---

## 🌍 Cyberpunk RED Lite & Custom Worlds (AI-Powered Generation)

- **Default Setting:** Out of the box, the engine runs **"Neon Ash"**, a gritty, turn-based cyberpunk setting inspired by *Cyberpunk RED Lite* (attributes, skills, combat ticks, hacking, and inventory management).
- **Custom Worlds:** Want fantasy, horror, or post-apocalypse? Use the included template in `templates/empty_world/` or simply **prompt your Kai AI** directly in the chat to generate a brand new world, rules, and starting location based on your custom prompt!

---

## 📁 Save Isolation & Updates (Important!)

To keep your game saves safe and never overwrite them with `git pull`, the engine strictly separates code from save data:

### 🏠 Repository vs. Spielstand
- **`/root/rpg/`** — Der saubere Git-Ordner mit Code, Templates, Prompts und Readme.
- **`/root/rpg_save/`** — Dein privater Spielstand-Ordner mit `state.json`, `log.md` und `rules.md`.

Beim ersten Start kopiert die KI die Templates aus dem Repo (`templates/empty_world/`) automatisch in `/root/rpg_save/`, falls der Ordner noch nicht existiert. Alle späteren Änderungen am Spielstand geschehen **ausschließlich** in `/root/rpg_save/`.

### 🔄 Einspielen von Updates
Wenn du neue Features aus dem Repo ziehen möchtest:

```bash
cd /root/rpg
git pull origin master
```

Dein Spielstand unter `/root/rpg_save/` bleibt dabei völlig unberührt und wird nie von Git überschrieben.

---

## ▶️ How to Start the Game

1. **Configure System Prompt (Soul):** Copy the Game Master prompt from [`prompts/soul.txt`](prompts/soul.txt) and paste it into your Kai System/Soul instructions.
2. **Configure your Heartbeat:** Use [`prompts/heartbeat.md`](prompts/heartbeat.md) in Kai's settings. It runs silently, updates `world_tick`, checks for random events (~25%), and sends push notifications when something happens.
3. **Unpause the Game:** Open `/root/rpg_save/state.json` and ensure `"paused": false`.
4. **Send a Start Prompt in Chat:** Type a welcoming message to your Kai agent:
   > *"Wake up Runner, let's start the adventure in Neon Ash. Give me my first status and scene!"*

---

### 🚀 Quick Installation Guide (Even for Beginners!)

1. Get Kai 9000 here: https://kai9000.com
2. **Clone the repository directly into your sandbox root:**
   ```bash
   git clone https://github.com/dtrail/KAI-9k---RPG-Mode.git /root/rpg
   ```
3. **Configure your System Prompt (Soul)** using `prompts/soul.txt`.
4. **Configure your Heartbeat** using `prompts/heartbeat.md`.
5. **Start Playing:** Ensure `"paused": false` in `/root/rpg_save/state.json`, open your chat, and enjoy!

---

### 🔮 Things to come later
- Multiplayer via self-hosted local server (FastAPI / WebSockets) in Kai's Alpine environment, shareable over LAN or exposed via SSH tunnel / secured internet access.
- Dynamic audio system (`/music/ambient/` and `/music/combat/`).
- Local image generation via `llama.cpp` / small diffusion models.

