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
    "image": {"url", "alt", "height", "aspectRatio"},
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
        self.assertIn("Menschl. 48", dumped)  # humanity -> status badge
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
        with open(os.path.join(guard_dir, evidence[0], "changes.diff")) as f:
            diff = f.read()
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


def red_state():
    """Fresh copy of the Neon Ash RED template (1d10 rules + map)."""
    with open(os.path.join(ROOT, "templates", "neon_ash", "state.json"), encoding="utf-8") as f:
        return json.load(f)


class RedRulesTests(unittest.TestCase):
    def setUp(self):
        import engine
        self.engine = engine
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())

    def run_engine(self, *args):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.engine.main(list(args))
        return out.getvalue()

    def p(self):
        return rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]

    def test_check_uses_stat_plus_skill_and_crit(self):
        # INT 6 + Interface 4 ; die 10 -> crit adds second die 3
        with mock.patch("random.randint", side_effect=[10, 3]):
            out = self.run_engine("check", "interface", "15")
        self.assertIn("INT 6 + Interface 4", out)
        self.assertIn("= 23", out)
        self.assertIn("ERFOLG", out)
        with mock.patch("random.randint", side_effect=[1, 4]):
            out = self.run_engine("check", "Pistole", "13")
        self.assertIn("PATZER", out)
        self.assertIn("= 6", out)  # REF 6 + Pistole 3 + 1 - 4

    def test_tie_goes_to_defender_and_wound_penalty(self):
        with mock.patch("random.randint", return_value=5):
            self.assertIn("FEHLSCHLAG", self.run_engine("check", "Pistole", "14"))  # 6+3+5 = 14
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        st["player"]["hp"] = 10
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        with mock.patch("random.randint", return_value=5):
            out = self.run_engine("check", "Pistole")
        self.assertIn("Schwer verwundet -2", out)
        self.assertIn("= 12", out)

    def test_damage_armor_ablation_and_crit(self):
        with mock.patch("random.randint", side_effect=[6, 6, 2]):  # 14 +5 crit = 19, SP 7 -> 12
            out = self.run_engine("damage", "3d6")
        self.assertIn("kritische Verletzung", out)
        p = self.p()
        self.assertEqual(p["hp"], 28)
        self.assertEqual(p["armor"]["body"]["sp"], 6)
        with mock.patch("random.randint", side_effect=[6, 6, 6, 6, 6]):
            self.run_engine("damage", "5d6", "head")  # no helmet: (30+5)*2
        self.assertEqual(self.p()["hp"], 0)
        self.assertIn("Sterbend", self.p()["conditions"])

    def test_upgrade_costs_ip(self):
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        st["player"]["ip"] = 100
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        self.assertIn("-80 IP", self.run_engine("upgrade", "Pistole"))       # 3 -> 4: 4 x 20
        self.assertIn("Nicht genug IP", self.run_engine("upgrade", "Medizin"))  # x2 skill: 40
        self.assertEqual(self.p()["skills"]["Pistole"], 4)
        self.assertEqual(self.p()["ip"], 20)

    def test_fog_of_war_travel(self):
        self.assertIn("Erst entdecken", self.run_engine("travel", "markt"))
        self.assertIn("Entdeckt", self.run_engine("discover", "Schwarzmarkt"))
        self.assertIn("Keine direkte Verbindung", self.run_engine("travel", "markt"))
        self.assertIn("Gereist", self.run_engine("travel", "datenfluss"))
        self.assertIn("Gereist", self.run_engine("travel", "markt"))
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["location"]["node"], "markt")
        self.assertEqual(st["location"]["danger_level"], 3)
        self.assertEqual(st["world_tick"], 4)

    def test_init_from_template_never_overwrites(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, {"mine": True})
        rpgpaths.ensure_save_dir("neon_ash")
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH), {"mine": True})


class MapTests(unittest.TestCase):
    def setUp(self):
        import mapview
        self.mapview = mapview
        self.st = red_state()

    def test_svg_hides_undiscovered_places(self):
        svg = self.mapview.svg(self.st)
        self.assertIn("Safehouse", svg)
        self.assertNotIn("Kurogane", svg)
        self.assertIn("Entdeckt: 3/10", svg)
        import xml.dom.minidom
        xml.dom.minidom.parseString(svg)  # well-formed

    def test_grid_and_legend(self):
        cells, legend = self.mapview.grid(self.st)
        flat = [c for row in cells for c in row]
        self.assertEqual(flat.count("📍"), 1)
        self.assertIn("❔", flat)
        self.assertTrue(any("im Nebel" in x for x in legend))

    def test_hud_map_tab_with_and_without_server(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, self.st)
        with mock.patch.object(hud, "webui_running", return_value=False):
            tab = hud.build_hud(self.st)["children"][-1]["tabs"][4]["children"]
        self.assertEqual(tab[1]["type"], "table")
        buttons = [b["label"] for c in tab if c["type"] == "column" for b in c["children"]]
        self.assertEqual(sorted(buttons), ["Bar 'Datenfluss' – Sektor 3", "Kiosk 24/7 – Sektor 1"])
        with mock.patch.object(hud, "webui_running", return_value=True):
            tab = hud.build_hud(self.st)["children"][-1]["tabs"][4]["children"]
        self.assertEqual(tab[1]["type"], "image")
        self.assertIn("/map.svg?v=", tab[1]["url"])

    def test_red_hud_badges_and_skill_totals(self):
        with mock.patch.object(hud, "webui_running", return_value=False):
            h = hud.build_hud(self.st)
        badges = [b["value"] for b in h["children"][0]["children"][0]["children"]]
        self.assertEqual(badges, ["HP 40/40", "SP 0/7", "Glück 5/5", "Menschl. 58", "500 Cr", "IP 0", "PAUSIERT"])
        dumped = json.dumps(h, ensure_ascii=False)
        self.assertIn('["Interface", "4", "INT → 10"]', dumped)
        errors = []
        walk(h, errors)
        self.assertEqual(errors, [])


class ProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        import server
        import providers
        cls.server, cls.providers = server, providers
        cls.client = TestClient(server.app)

    def setUp(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
        rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, {"id": "2", "text": '[Erzähler]: Regen.\n[Mira|w]: "Hallo."'})
        self.client.post("/api/settings", json={"audio_enabled": True, "azure_api_key": "az", "azure_region": "westeurope"})

    def test_map_svg_endpoint(self):
        r = self.client.get("/map.svg")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"].split(";")[0], "image/svg+xml")

    def test_azure_ssml_and_gendered_voices(self):
        sent = []
        def fake(req, timeout=0):
            sent.append(req)
            buf = io.BytesIO()
            import wave
            with wave.open(buf, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x01\x00" * 100)
            return mock.MagicMock(__enter__=lambda s: mock.MagicMock(read=lambda: buf.getvalue()), __exit__=lambda *a: False)
        with mock.patch("urllib.request.urlopen", fake):
            r = self.client.post("/api/tts_scene", json={"engine": "azure"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.content[:4], b"RIFF")
        self.assertEqual(sent[0].full_url, "https://westeurope.tts.speech.microsoft.com/cognitiveservices/v1")
        self.assertEqual(sent[0].headers["Ocp-apim-subscription-key"], "az")
        mira = sent[1].data.decode()
        voice = mira.split('voice name="')[1].split('"')[0]
        self.assertEqual(self.providers.neural_voices("azure")[voice], "female")

    def test_local_and_edge_without_install_give_hint(self):
        with mock.patch.object(self.providers, "VENV_DIR", "/nonexistent"):
            for engine in ("local", "edge"):
                r = self.client.post("/api/tts_scene", json={"engine": engine})
                self.assertEqual(r.status_code, 400, r.text)
                self.assertIn("install_local_tts.sh", r.json()["detail"])

    def test_image_register_and_lazy_fetch(self):
        self.client.post("/api/settings", json={"image_engine": "off"})
        self.assertEqual(self.client.post("/api/image", json={"prompt": "x"}).status_code, 400)
        self.client.post("/api/settings", json={"image_engine": "pollinations"})
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
        with mock.patch.dict(self.providers.GENERATORS, {"pollinations": lambda p, s: png}), \
                mock.patch.object(self.providers, "prefetch_image", lambda *a: None):
            res = self.client.post("/api/image", json={"prompt": "neon bar"}).json()
            self.assertTrue(res["url"].endswith("/img/" + res["id"]))
            r = self.client.get("/img/" + res["id"])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "image/png")
        self.assertEqual(self.client.get("/img/../../etc").status_code, 404)

    def test_pollinations_retries_after_rate_limit(self):
        err = self.providers.ProviderError(402, "Pollinations: HTTP 402 Free limit reached. Retry after 3s")
        with mock.patch.object(self.providers, "_http", side_effect=[err, b"img"]) as h, \
                mock.patch("time.sleep") as sl:
            self.assertEqual(self.providers.gen_pollinations("x", {}), b"img")
        self.assertEqual(h.call_count, 2)
        sl.assert_called_once_with(5)


class SaveGuardTests(unittest.TestCase):
    def setUp(self):
        import savecheck
        self.sc = savecheck
        shutil.rmtree(savecheck.BACKUP_DIR, ignore_errors=True)
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())

    def test_values_repaired_and_backed_up(self):
        st = red_state()
        st["player"].update(hp=99, credits="1.200 Cr")
        st["player"]["stats"]["REF"] = "7 (verbessert)"
        st["paused"] = "false"
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        fixed, msgs = self.sc.check()
        self.assertEqual((fixed["player"]["hp"], fixed["player"]["credits"]), (40, 1200))
        self.assertEqual(fixed["player"]["stats"]["REF"], 7)
        self.assertIs(fixed["paused"], False)
        self.assertTrue(msgs)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]["hp"], 40)
        self.assertEqual(len(self.sc._backups()), 1)
        self.sc.check()  # unchanged -> no extra backup
        self.assertEqual(len(self.sc._backups()), 1)

    def test_broken_file_restored_from_backup(self):
        self.sc.check()
        with open(rpgpaths.STATE_PATH, "w") as f:
            f.write('{"player": {"hp": 3')
        st, msgs = self.sc.check()
        self.assertEqual(st["player"]["hp"], 40)
        self.assertIn("wiederhergestellt", msgs[0])

    def test_hud_never_breaks(self):
        with open(rpgpaths.STATE_PATH, "w") as f:
            f.write("{kaputt")
        out = subprocess.run([sys.executable, os.path.join(ROOT, "hud.py"), "--scene", "x"],
                             capture_output=True, text=True, env=dict(os.environ)).stdout.split("\n")
        ui = json.loads(out[1])
        errors = []
        walk(ui, errors)
        self.assertEqual(errors, [])
        self.assertIn("Spielstand", json.dumps(ui, ensure_ascii=False))
        with mock.patch.object(hud, "build_hud", side_effect=KeyError("boom")), \
                mock.patch("sys.stdout", io.StringIO()) as o:
            rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
            hud.main(["--scene", "y"])
        self.assertIn("Notfall-HUD", o.getvalue())
