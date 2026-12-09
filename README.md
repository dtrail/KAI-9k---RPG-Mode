# Kai 9000 Text-RPG Engine ("Neon Ash" & World Generator)

> *Warning: Installing this turns your entire Kai app into a fully interactive, turn-based dark cyberpunk text-RPG!* 🎲✨

---

## English Overview

Welcome to the **Kai 9000 Text-RPG Engine**, a complete framework that transforms your Kai sandbox environment into a persistent, turn-based roleplaying game. Powered by local JSON states (`state.json`), a robust Python rules engine (`engine.py`), and interactive `kai-ui` components, this system supports continuous storytelling, background heartbeat events, skill progression, and custom world templates.

### 💡 Low-Cost / Free-Tier Setup Recommendation
To ensure seamless gameplay and prevent rate limits or downtime, **we strongly recommend configuring at least two different AI providers** (e.g., your free Gemini API key combined with a free OpenRouter API key, or OpenCode). If one provider hits a rate limit or encounters an error, Kai or your background system can seamlessly fall back to the secondary model, keeping the game world alive and responsive.

### 🚀 Quick Installation Guide (Even for Beginners!)
Since this might run on popular GitHub profiles, here is the foolproof setup guide:

1. **Clone or Copy** the `rpg` directory into your sandbox `/root/rpg/`.
2. **Configure your System Prompt (Soul):**
   Copy the Game Master prompt from [`prompts/game_master.md`](prompts/game_master.md) and paste it into your Kai System/Soul instructions. *(Note: You can change the language setting inside the prompt to English, German, or any other language!)*
3. **Configure your Heartbeat:**
   In Kai's settings, set up your Heartbeat task using the Silent Worker prompt found in [`prompts/heartbeat.md`](prompts/heartbeat.md). This runs quietly in the background, updates time, and sends push notifications when events occur.
4. **Start Playing:**
   Ensure `"paused": false` in `state.json`, open your chat, and enjoy!

---

## Deutsche Anleitung

> *Achtung: Hiermit verwandelst du deine gesamte Kai-App in ein interaktives, rundenbasiertes Text-RPG!*

Dieses Repository enthält die vollständige Engine für textbasierte Rollenspiele in Kai 9000. Im Ordner `/root/rpg/` läuft die Welt von **Neon Ash** (Cyberpunk). Fertige Prompt-Vorlagen findest du unter [`prompts/`](prompts/).

### 💡 Empfohlenes Setup für minimale Kosten & maximale Zuverlässigkeit
Konfiguriere am besten **mindestens zwei verschiedene KI-Provider** (z. B. einen kostenlosen Gemini API Key und einen kostenlosen OpenRouter Key oder OpenCode). Sollte ein Modell ausfallen oder ein Rate-Limit erreichen, springt das andere nahtlos ein.

### 🛠️ Einrichtungsschritte
1. Kopiere das `rpg`-Verzeichnis in dein `/root/`-Verzeichnis der Sandbox.
2. Trage den GM-Systemprompt aus [`prompts/game_master.md`](prompts/game_master.md) in deine Kai-Systemanweisungen ein (die Sprache lässt sich dort direkt anpassen).
3. Trage den Heartbeat-Prompt aus [`prompts/heartbeat.md`](prompts/heartbeat.md) in die Heartbeat-Einstellungen von Kai ein.
4. Starte das Spiel in `state.json` (`"paused": false`) und los geht's!
