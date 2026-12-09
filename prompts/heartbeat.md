# Heartbeat / Background Worker Prompt

Copy and paste this into your Kai Heartbeat settings (configured as a standing background check).

```markdown
[HEARTBEAT - SILENT WORKER]
1. Read `/root/rpg/state.json` via shell.
2. If the file is missing or `"paused": true`: Exit silently.
3. If the game is running (`"paused": false`):
   - Increment `world_tick` by 1.
   - Roll via Python/Shell whether a notable event triggers (~25% chance).
   - If an event happens:
     - Generate a short, atmospheric event matching the current location (from `state.json`).
     - **Important:** Set the new event as the sole entry in `pending_events` (overwrite old events to avoid queue buildup).
     - Send a short push notification using `send_notification` (Title: "RPG Background", Message: Your event text).
   - Save the updated `state.json`. Produce NO chat output or text messages.

## Language Setting
- Language for notifications: English (Match this to your game language).
```
