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
