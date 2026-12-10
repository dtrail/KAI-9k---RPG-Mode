# Kai 9000 Text-RPG Engine ("Neon Ash" & World Generator)

> *Warning: Installing this turns your entire Kai app into a fully interactive, turn-based dark cyberpunk text-RPG!* 🎲✨

---

## 🌟 Introduction

Welcome to the **Kai 9000 Text-RPG Engine**, a complete framework that transforms your Kai sandbox environment into a persistent, turn-based roleplaying game. Powered by local JSON states (`state.json`), a robust Python rules engine (`engine.py`), and interactive `kai-ui` components, this system supports continuous storytelling, background heartbeat events, skill progression, and custom world templates.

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

## 🌍 Cyberpunk RED Lite & Custom Worlds

- **Default Setting:** Out of the box, the engine runs **"Neon Ash"**, a gritty, turn-based cyberpunk setting inspired by *Cyberpunk RED Lite* (attributes, skills, combat ticks, hacking, and inventory management).
- **Custom Worlds:** Want fantasy, horror, or post-apocalypse? Use the included template in `templates/empty_world/` or simply **prompt your Kai AI** directly in the chat to generate a brand new world, rules, and starting location based on your custom prompt!

---

## 📁 Save Isolation & Updates (Important!)

To keep your game saves safe and never overwrite them with `git pull`, the engine strictly separates code from save data:

### 🏠 Repository vs. Save Directory
- **`/root/rpg/`** — The clean Git repository containing code, templates, prompts, and documentation.
- **`/root/rpg_save/`** — Your private save directory containing `state.json`, `log.md`, and `rules.md`.

On first start, the AI automatically copies the templates from `templates/empty_world/` into `/root/rpg_save/` if the folder doesn't exist yet. All gameplay changes and saves happen **exclusively** in `/root/rpg_save/`.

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
- Local image generation via `llama.cpp` / small diffusion models.
