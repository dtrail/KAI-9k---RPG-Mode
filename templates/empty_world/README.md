# Empty World Template

A blank world for your own setting (fantasy, horror, post-apocalypse …). It uses the same engine and
character sheet as Neon Ash Lite (5 attributes, 10 skills, 2d6 checks).

1. Start it: `python3 /root/rpg/engine.py newgame empty_world` (archives a running game first),
   or `python3 /root/rpg/engine.py init empty_world` for a fresh install. The files are copied to `/root/rpg_save/`;
   the code in `/root/rpg/` is never changed.
2. Ask the GM in the chat, for example:
   > *"Turn this empty world into a dark medieval fantasy setting where magic costs life force.
   > Fill in the world, the starting place and the rules in /root/rpg_save/, then start the game."*
3. The GM rewrites `/root/rpg_save/state.json` (world, places) and `/root/rpg_save/rules.md` once,
   then shows the character form. From then on every change goes through `engine.py`, as in Neon Ash.
