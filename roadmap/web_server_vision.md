# Roadmap: Web-Server & Multiplayer Addon

Geplante Features für die nächste Evolutionsstufe des KAI-RPG:

1. **FastAPI & WebSockets Backend (`server.py`)**:
   - Zentrale Spielwelt-Logik, Rundenberechnung und Zustandsspeicherung.
   - Ermöglicht browserbasiertes Spielen neben der Kai-App.

2. **Multiplayer & Networking**:
   - LAN-Modus für lokale Koop-Sessions.
   - SSH-Reverse-Tunnel / Ngrok Integration für gezielten Remote-Zugriff.

3. **Dynamischer Audio-Manager (`/music/`)**:
   - `/music/ambient/` für Hintergrundmusik beim Erkunden.
   - `/music/combat/` für epische Battle-Tracks, die bei Statuswechsel nahtlos ein- und ausffade (Crossfading).

4. **Lokale KI & Bildgenerierung (`llama.cpp` / Diffuser)**:
   - Einbindung kleiner, lokaler Modelle für dynamische Illustrationen bei Szenenwechseln und Kämpfen.
