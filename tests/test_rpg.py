"""Offline tests: python3 -m unittest discover -s tests   (no API keys / network needed)."""
import base64
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE = tempfile.mkdtemp(prefix="rpg_test_save_")
os.environ["RPG_SAVE_DIR"] = SAVE
sys.path.insert(0, ROOT)

import rpgpaths  # noqa: E402
import scene_tags  # noqa: E402
import hud  # noqa: E402

KAI_TYPES = {
    "column": {"children"}, "row": {"children"}, "card": {"children"}, "divider": set(),
    "text": {"value", "style", "bold", "italic", "color"},
    "button": {"label", "action", "variant", "enabled"},
    "text_input": {"label", "placeholder", "value", "multiline"},
    "alert": {"message", "title", "severity"}, "chip_group": {"chips", "selection"},
    "tabs": {"tabs", "selectedIndex"}, "quote": {"text", "source"},
    "list": {"items", "ordered"}, "table": {"headers", "rows"}, "badge": {"value", "color"},
}
ACTIONS = {"callback": {"event", "data", "collectFrom"}, "open_url": {"url"}, "copy_to_clipboard": {"text"}}

STATE = {
    "name": "Godis", "archetype": "Netrunner", "hp": 9, "max_hp": 11, "essenz": 5.5,
    "credits": 150, "xp": 3, "edge": "2/2", "location": "Sektor 4 – Rostgasse",
    "world_tick": 6, "paused": False, "pending_events": ["Drohnen über Sektor 4."],
    "inventory": ["Stimpack (Heilt 1d6+2 HP)", {"name": "Kommlink", "price": 40}],
    "equipment": {"head": "Leer", "cyberdeck": "Mk.II"},
    "skills": {"Icebreaking": "+1"}, "attributes": {"KOER": "-1", "TEC": "+2"},
    "quests": {"active": "Der kalte Datenkern", "target": "Daten zu Mirek bringen", "danger": "2/5"},
    "factions": {"Kurogane Corp": 0}, "discovered_sectors": ["Sektor 4 – Rostgasse", "Sektor 3"],
    "vehicles": [], "humanity": 48, "conditions": {"Stress": 1},
}


# Real Neon Ash save layout (nested "player"/"location", see /root/rpg_save/state.json)
NEON = {
    "campaign": "Neon Ash", "paused": True, "world_tick": 22, "world_time": "2089-11-14 14:30",
    "player": {
        "name": "Godis", "archetype": "Netrunner", "hp": 3, "max_hp": 11, "essence": 5.5,
        "max_essence": 6.0, "edge": 2, "max_edge": 2, "armor": 0, "credits": 2370, "xp": 3,
        "stats": {"KOER": -1, "TEC": 2}, "skills": {"Icebreaking": 1}, "conditions": ["Blutung"],
        "cyberware": [{"name": "Neural-Link", "essence_cost": 0.5, "effect": "Deck-Interface"}],
        "inventory": [
            {"name": "Stimpack", "type": "consumable", "qty": 1, "effect": "Heilt 1d6+2 HP", "value": 60},
            {"name": "Kommlink", "type": "gear", "slot": None, "bonus": "Kommunikation", "value": 40},
            {"name": "Smartlink-Brille", "type": "gear", "slot": "head", "value": 250}],
        "equipped": {"head": None, "body": {"name": "Regenmantel", "bonus": "+0 Rüstung"}, "hands": None,
                     "deck": {"name": "Cyberdeck Mk.I", "bonus": "+0 Hacking"}},
    },
    "location": {"name": "Bar 'Datenfluss' – Sektor 3", "danger_level": 2, "notes": "Sicher."},
    "quests": [{"title": "Arasaka-Server-Raid", "status": "completed", "notes": "2.000 Cr erhalten."}],
    "factions": {"Kurogane_Corp": 0}, "pending_events": [], "log_entries": [], "available_jobs": [],
}


def walk(node, errors, path="root"):
    t = node.get("type")
    if t not in KAI_TYPES:
        errors.append(f"{path}: unknown type {t}")
        return
    extra = set(node) - KAI_TYPES[t] - {"type", "id"}
    if extra:
        errors.append(f"{path}: unknown fields {extra}")
    act = node.get("action")
    if act and set(act) - ACTIONS.get(act.get("type"), set()) - {"type"}:
        errors.append(f"{path}: bad action {act}")
    for key in ("children", "items"):
        for i, c in enumerate(node.get(key, [])):
            walk(c, errors, f"{path}.{key}[{i}]")
    for i, tab in enumerate(node.get("tabs", [])):
        for j, c in enumerate(tab["children"]):
            walk(c, errors, f"{path}.tabs[{i}][{j}]")


class SceneTagTests(unittest.TestCase):
    def test_narrator_reset_and_aliases(self):
        text = 'Regen.\n\n[Dex|m]: "Hallo."\n\nEr geht.\n[Erzähler]: Stille.\n```kai-ui\n{}\n```'
        self.assertEqual(scene_tags.parse_segments(text), [
            ("Narrator", "Regen."), ("Dex|m", '"Hallo."'), ("Narrator", "Er geht.\nStille.")])

    def test_unquoted_line_after_npc_quote_is_narrator(self):
        self.assertEqual(scene_tags.parse_segments('[Dex]: „Gute Wahl."\n„Noch was?"\nEr grinst.'), [
            ("Dex", '„Gute Wahl."\n„Noch was?"'), ("Narrator", "Er grinst.")])

    def test_speakers(self):
        self.assertEqual(scene_tags.speakers("[Mira|w|ruhig]: a\n[GM]: b"), ["Mira", "Narrator"])


class HudTests(unittest.TestCase):
    def setUp(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, STATE)

    def run_hud(self, *args):
        out = subprocess.run([sys.executable, os.path.join(ROOT, "hud.py"), *args],
                             capture_output=True, text=True, env=dict(os.environ), check=True).stdout
        lines = out.strip().split("\n")
        self.assertEqual(lines[0], "```kai-ui")
        self.assertEqual(lines[-1], "```")
        return json.loads(lines[1])

    def test_hud_is_valid_kai_ui(self):
        ui = self.run_hud("--scene", "Test", "--actions", '[{"label":"A","event":"a"}]',
                          "--narration", "Text.\n[Dex]: Hi.", "--interactive", "--alert", "T|M|success")
        errors = []
        walk(ui, errors)
        self.assertEqual(errors, [])
        tabs = ui["children"][-1]["tabs"]
        self.assertEqual([t["label"].split(" ", 1)[1] for t in tabs],
                         ["Aktion", "Charakter", "Inventar", "Quests", "Karte", "TTS & Audio"])
        self.assertIn("Drohnen", json.dumps(ui, ensure_ascii=False))
        dumped = json.dumps(ui, ensure_ascii=False)
        self.assertIn("Humanity 48", dumped)  # known extra stat -> status badge
        self.assertNotIn('["humanity", "48"]', dumped)  # ...and not repeated in Weitere Stats

    def test_neon_ash_nested_save(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, NEON)
        ui = self.run_hud("--scene", "Viktor wartet.")
        errors = []
        walk(ui, errors)
        self.assertEqual(errors, [])
        badges = [b["value"] for b in ui["children"][0]["children"][0]["children"]]
        self.assertEqual(badges, ["HP 3/11", "Essenz 5.5", "2370 Cr", "XP 3", "Edge 2/2", "PAUSIERT"])
        self.assertEqual(ui["children"][0]["children"][0]["children"][0]["color"], "error")  # low HP
        dumped = json.dumps(ui, ensure_ascii=False)
        for expected in ("Datenfluss", "2089-11-14 14:30", "Regenmantel", "Ausrüsten", "Nutzen",
                         "Neural-Link", "Arasaka-Server-Raid", "Gefahr: 2/5", "Kurogane Corp",
                         "Zustände: Blutung", "XP investieren"):
            self.assertIn(expected, dumped)

    def test_engine_on_nested_save(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, NEON)
        run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, "engine.py"), *a],
                                        capture_output=True, text=True, env=dict(os.environ)).stdout
        self.assertIn("Nicht genug XP", run("upgrade", "Icebreaking"))  # +2 costs 4
        run("upgrade", "Feilschen")                                       # new skill costs 3
        run("toggle")
        run("travel", "Sektor 4")
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual((st["player"]["xp"], st["player"]["skills"]["Feilschen"]), (0, 1))
        self.assertEqual((st["paused"], st["location"]["name"], st["world_tick"]), (False, "Sektor 4", 24))

    def test_narration_written_for_webui(self):
        self.run_hud("--narration", "Nur Erzähltext.")
        scene = rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)
        self.assertEqual(scene["text"], "[Narrator]: Nur Erzähltext.")

    def test_lenient_state(self):
        with open(rpgpaths.STATE_PATH, "w") as f:
            f.write('{"name": "X", "factions": {"A": +1,}, "hp": 3,}')
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["factions"]["A"], 1)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        import server
        cls.server = server
        cls.client = TestClient(server.app)

    def setUp(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, STATE)
        rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, {"id": "1", "text": 'Regen.\n[Mira|w]: "Hallo."\nSie geht.'})
        self.client.post("/api/settings", json={"gemini_api_key": "g-key", "elevenlabs_api_key": "e-key",
                                                "audio_enabled": True})

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_webui_javascript_parses(self):
        # The page script lives in a Python string: a stray "\n" or a duplicate
        # `let` silently breaks every button (see commit be70215).
        import re
        html = self.client.get("/").text
        script = re.findall(r"<script>(.*?)</script>", html, re.S)[0]
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(script)
        res = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        os.unlink(f.name)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_index_and_state(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/state").json()["name"], "Godis")

    def test_settings_keep_keys(self):
        self.client.post("/api/settings", json={"gemini_api_key": "", "tts_engine": "elevenlabs"})
        s = self.client.get("/api/settings").json()
        self.assertEqual((s["gemini_api_key"], s["tts_engine"]), ("g-key", "elevenlabs"))

    def test_gemini_scene_request_and_wav(self):
        sent = []
        pcm = b"\x01\x00" * 2400

        def fake_urlopen(req, timeout=0):
            sent.append(req)
            body = json.dumps({"candidates": [{"content": {"parts": [{"inlineData": {
                "mimeType": "audio/L16;codec=pcm;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}]})
            r = mock.MagicMock()
            r.__enter__.return_value = r
            r.read.return_value = body.encode()
            r.headers = {}
            return r

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            res = self.client.post("/api/tts_scene", json={"engine": "gemini"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertEqual(res.content[:4], b"RIFF")
        self.assertEqual(len(sent), 3)  # narrator, Mira, narrator again
        payload = json.loads(sent[0].data)
        self.assertEqual(set(payload["generationConfig"]), {"responseModalities", "speechConfig"})
        self.assertNotIn("speech_metadata", json.dumps(payload))
        self.assertIn("preview-tts", sent[0].full_url)
        chars = self.client.get("/api/characters").json()
        self.assertEqual(chars["mira"]["gender"], "female")

    def test_elevenlabs_scene_request(self):
        sent = []

        def fake_urlopen(req, timeout=0):
            sent.append(req)
            r = mock.MagicMock()
            r.__enter__.return_value = r
            r.read.return_value = b"ID3fake"
            r.headers = {}
            return r

        with mock.patch("urllib.request.urlopen", fake_urlopen):
            res = self.client.post("/api/tts_scene", json={"engine": "elevenlabs"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertIn("output_format=mp3_44100_128", sent[0].full_url)
        self.assertNotIn("output_format", json.loads(sent[0].data))

    def test_provider_error_is_readable(self):
        import urllib.error

        def boom(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many", {}, io.BytesIO(b'{"error":"quota"}'))

        with mock.patch("urllib.request.urlopen", boom):
            res = self.client.post("/api/tts_scene", json={"engine": "gemini"})
        self.assertEqual(res.status_code, 502)
        self.assertIn("429", res.json()["detail"])


class GuardTests(unittest.TestCase):
    """Simulates a model in the Kai chat editing / committing in the runtime copy."""

    def setUp(self):
        # Local push/clone between repos is not possible in Kai's proot sandbox, so the
        # runtime copy is built directly and its upstream ref is set by hand.
        self.tmp = tempfile.mkdtemp(prefix="rpg_guard_")  # not under /root/projects: hooks do not run there
        self.runtime = os.path.join(self.tmp, "rpg")
        self.env = dict(os.environ, RPG_RUNTIME_DIR=self.runtime, RPG_SAVE_DIR=os.path.join(self.tmp, "save"),
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
                        GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.createObject", GIT_CONFIG_VALUE_0="rename")
        self.git = lambda *a, cwd=None: subprocess.run(["git", *a], cwd=cwd or self.runtime,
                                                        capture_output=True, text=True, env=self.env)
        os.makedirs(self.runtime)
        for name in ("guard.py", "rpgpaths.py"):
            shutil.copy(os.path.join(ROOT, name), self.runtime)
        with open(os.path.join(self.runtime, "hud.py"), "w") as f:
            f.write("print('original')\n")
        with open(os.path.join(self.runtime, ".gitignore"), "w") as f:
            f.write("__pycache__/\n")
        for args in (("init", "-q", "-b", "master"), ("add", "-A"), ("commit", "-qm", "init"),
                     ("remote", "add", "origin", "https://example.invalid/rpg.git"),
                     ("update-ref", "refs/remotes/origin/master", "HEAD"),
                     ("config", "branch.master.remote", "origin"),
                     ("config", "branch.master.merge", "refs/heads/master")):
            res = self.git(*args)
            self.assertEqual(res.returncode, 0, res.stderr)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_guard(self, *args):
        return subprocess.run([sys.executable, os.path.join(self.runtime, "guard.py"), *args],
                              capture_output=True, text=True, env=self.env).stdout

    def test_edits_new_files_and_commits_are_reverted_and_archived(self):
        self.run_guard()  # installs hooks
        with open(os.path.join(self.runtime, "hud.py"), "w") as f:
            f.write("print('broken by a model')\n")
        with open(os.path.join(self.runtime, "hack.py"), "w") as f:
            f.write("x = 1\n")
        out = self.run_guard()
        self.assertIn("repariert", out)
        with open(os.path.join(self.runtime, "hud.py")) as f:
            self.assertEqual(f.read(), "print('original')\n")
        self.assertFalse(os.path.exists(os.path.join(self.runtime, "hack.py")))
        guard_dir = os.path.join(self.env["RPG_SAVE_DIR"], "guard")
        evidence = [d for d in os.listdir(guard_dir) if d != "guard.log"]
        diff = open(os.path.join(guard_dir, evidence[0], "changes.diff")).read()
        self.assertIn("broken by a model", diff)
        self.assertTrue(os.path.exists(os.path.join(guard_dir, evidence[0], "untracked", "hack.py")))

    def test_commit_is_blocked_by_hook_and_forced_commit_is_reset(self):
        self.run_guard()
        with open(os.path.join(self.runtime, "hud.py"), "w") as f:
            f.write("print('x')\n")
        self.git("add", "-A", cwd=self.runtime)
        blocked = self.git("commit", "-qm", "model commit", cwd=self.runtime)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertIn("BLOCKIERT", blocked.stderr)
        self.git("commit", "-qm", "forced", "--no-verify", cwd=self.runtime)  # a model working around it
        self.assertIn("lokale(r) Commit", self.run_guard())
        with open(os.path.join(self.runtime, "hud.py")) as f:
            self.assertEqual(f.read(), "print('original')\n")

    def test_dev_copy_is_never_touched(self):
        env = dict(self.env, RPG_RUNTIME_DIR="/nonexistent")
        out = subprocess.run([sys.executable, os.path.join(self.runtime, "guard.py")],
                             capture_output=True, text=True, env=env).stdout
        self.assertIn("inaktiv", out)


def tearDownModule():
    shutil.rmtree(SAVE, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
