"""Offline tests: python3 -m unittest discover -s tests   (no API keys / network needed)."""
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE = tempfile.mkdtemp(prefix="rpg_test_save_")
os.environ["RPG_SAVE_DIR"] = SAVE
os.environ["RPG_SCENE_FILE"] = os.path.join(SAVE, "scene.txt")  # never touch the real /tmp/scene.txt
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
    "box": {"children", "contentAlignment"}, "avatar": {"name", "imageUrl", "size"},
    "slider": {"label", "value", "min", "max", "step"}, "radio_group": {"label", "options", "selected"},
    "select": {"label", "options", "selected"},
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
                          "--narration", "Text.\n[Dex]: Hi.", "--alert", "T|M|success")
        errors = []
        walk(ui, errors)
        self.assertEqual(errors, [])
        tabs = ui["children"][-1]["tabs"]
        self.assertEqual([t["label"].split(" ", 1)[1] for t in tabs],
                         ["Aktion", "Charakter", "Inventar", "Quests", "Karte", "Settings"])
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
        self.assertIn("Not enough XP", run("upgrade", "Icebreaking"))  # +2 costs 4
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
        self.assertEqual(len(sent), 1)  # narrator + Mira + narrator = one 2-speaker request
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
        self.assertIn("repaired", out)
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
        self.assertIn("inactive", out)


def tearDownModule():
    shutil.rmtree(SAVE, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


def red_state(lang="de"):
    """Fresh copy of the Neon Ash RED template (1d10 rules + map) in a game language."""
    with open(os.path.join(ROOT, "templates", "neon_ash", f"state.{lang}.json"), encoding="utf-8") as f:
        st = json.load(f)
    st["language"] = lang
    return st


class RedRulesTests(unittest.TestCase):
    def setUp(self):
        import engine
        import i18n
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
        self.assertIn("SUCCESS", out)
        with mock.patch("random.randint", side_effect=[1, 4]):
            out = self.run_engine("check", "Pistole", "13")
        self.assertIn("FUMBLE", out)
        self.assertIn("= 6", out)  # REF 6 + Pistole 3 + 1 - 4

    def test_tie_goes_to_defender_and_wound_penalty(self):
        with mock.patch("random.randint", return_value=5):
            self.assertIn("FAILURE", self.run_engine("check", "Pistole", "14"))  # 6+3+5 = 14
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
        self.assertIn("critical injury", out)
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
        self.assertIn("Not enough IP", self.run_engine("upgrade", "Medizin"))  # x2 skill: 40
        self.assertEqual(self.p()["skills"]["Pistole"], 4)
        self.assertEqual(self.p()["ip"], 20)

    def test_fog_of_war_travel_over_known_places(self):
        self.assertIn("Discover it first", self.run_engine("travel", "markt"))
        self.assertIn("Discovered", self.run_engine("discover", "Schwarzmarkt"))
        with mock.patch("random.randint", return_value=10):  # no travel events
            out = self.run_engine("travel", "markt")
        self.assertIn("Arrived", out)
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["location"]["node"], "markt")
        self.assertEqual(st["world_tick"], 4)  # 2 legs on foot

    def test_travel_event_stops_at_place_between(self):
        self.run_engine("discover", "Schwarzmarkt")
        # leg 1: 9+2 > 4 no event; leg 2: 1+2 <= 6 event, kind 3+2=5 -> Kontrolle
        with mock.patch("random.randint", side_effect=[9, 1, 3]):
            out = self.run_engine("travel", "markt")
        self.assertIn("INTERRUPTED: Kontrolle", out)
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["location"]["node"], "datenfluss")
        self.assertTrue(any("Kontrolle" in e for e in st["pending_events"]))

    def test_travel_event_on_first_leg_leaves_player_on_the_road(self):
        with mock.patch("random.randint", side_effect=[1, 10]):  # event, kind 12 -> Glücksfund
            out = self.run_engine("travel", "datenfluss")
        self.assertIn("Glücksfund", out)
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["location"]["between"], ["safehouse", "datenfluss"])
        self.assertEqual(st["world_tick"], 1)
        with mock.patch("random.randint", return_value=10):
            self.assertIn("Arrived", self.run_engine("travel", "datenfluss"))
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["world_tick"], 2)

    def test_luck_lowers_event_chance(self):
        p = {"stats": {"LUCK": 8}}
        with mock.patch("random.randint", return_value=1):
            self.assertIsNone(self.engine.travel_event(p, 1, False)[0])  # 1+4 > 4
        with mock.patch("random.randint", return_value=1):
            self.assertIsNotNone(self.engine.travel_event({"stats": {"LUCK": 2}}, 1, False)[0])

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
        self.assertTrue(any("im Nebel" in x for x in legend))  # German save

    def test_hud_map_tab_with_and_without_server(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, self.st)
        with mock.patch.object(hud, "webui_running", return_value=False):
            tab = hud.build_hud(self.st)["children"][-1]["tabs"][4]["children"]
        self.assertEqual(tab[1]["type"], "table")
        buttons = [b["label"] for c in tab if c["type"] == "column" for b in c["children"]]
        self.assertEqual(sorted(buttons), ["Bar 'Datenfluss' – Sektor 3 · 2 Ticks", "Kiosk 24/7 – Sektor 1 · 2 Ticks"])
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
        self.assertEqual(len(sent), 1)  # whole scene in one SSML request
        voice = sent[0].data.decode().split('voice name="')[2].split('"')[0]  # 2nd voice = Mira
        self.assertEqual(self.providers.neural_voices("azure")[voice], "female")

    def test_local_and_edge_without_install_give_hint(self):
        with mock.patch.object(self.providers, "VENV_DIR", "/nonexistent"):
            for engine in ("local", "edge"):
                r = self.client.post("/api/tts_scene", json={"engine": engine})
                self.assertEqual(r.status_code, 400, r.text)
                self.assertIn("install_local_tts.sh", r.json()["detail"])

    def test_bad_image_ids_rejected(self):
        self.assertEqual(self.client.get("/img/../../etc").status_code, 404)
        self.assertEqual(self.client.get("/img/0123456789abcdef").status_code, 404)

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
        self.assertIn("wiederhergestellt", msgs[0])  # German save

    def test_hud_never_breaks(self):
        with open(rpgpaths.STATE_PATH, "w") as f:
            f.write("{kaputt")
        out = subprocess.run([sys.executable, os.path.join(ROOT, "hud.py"), "--scene", "x"],
                             capture_output=True, text=True, env=dict(os.environ)).stdout.split("\n")
        ui = json.loads(out[1])
        errors = []
        walk(ui, errors)
        self.assertEqual(errors, [])
        self.assertIn("Save missing", json.dumps(ui, ensure_ascii=False))  # no save -> English
        with mock.patch.object(hud, "build_hud", side_effect=KeyError("boom")), \
                mock.patch("sys.stdout", io.StringIO()) as o:
            rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
            hud.main(["--scene", "y"])
        self.assertIn("Notfall-HUD", o.getvalue())  # German save


class VisualNovelTests(unittest.TestCase):
    NARR = ('[Erzähler]: Regen trommelt.\n[Mira|w|kühl]: "Du bist spät."\n[Name]: "Stau."\n'
            '[Dex|m]: "Ruhe."\n[Erzähler]: Stille.')

    def setUp(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
        for f in (hud.VISUALS_PATH, rpgpaths.SETTINGS_PATH):
            if os.path.exists(f):
                os.remove(f)

    def test_vn_cards_sides_and_portraits(self):
        v = hud.view(red_state())
        urls = {"char:mira": "http://x/img/1"}
        blocks = hud.vn_blocks(self.NARR, v, urls)
        kinds = [b["type"] for b in blocks]
        self.assertEqual(kinds, ["text", "card", "card", "card", "text"])
        side = lambda b: b["children"][0]["contentAlignment"]
        self.assertEqual([side(b) for b in blocks[1:4]], ["center_start", "center_end", "center_end"])
        self.assertEqual(blocks[1]["children"][0]["children"][0]["imageUrl"], "http://x/img/1")
        self.assertNotIn("imageUrl", blocks[3]["children"][0]["children"][0])  # no picture -> initials
        self.assertEqual(blocks[1]["children"][1]["source"], "Mira")

    def test_visual_items_reuse_looks(self):
        st = red_state()
        hud.remember_looks(["Mira=woman, silver undercut"], "rusty safehouse, bunk bed", st)
        items = hud.scene_visual_items(st, hud.view(st), self.NARR)
        by = {i["key"]: i for i in items}
        self.assertEqual(by["loc:safehouse"]["prompt"], "rusty safehouse, bunk bed")
        self.assertEqual(by["char:mira"]["prompt"], "a woman, feminine face, female, woman, silver undercut")
        self.assertEqual(by["char:dex"]["prompt"], "a man, masculine face, male")
        self.assertEqual(len(items), 4)  # place + Mira + player + Dex

    def test_images_off_means_no_requests(self):
        with mock.patch.object(hud, "webui_running", return_value=True), \
                mock.patch("urllib.request.urlopen") as op:
            self.assertEqual(hud.request_visuals([{"kind": "portrait", "key": "a", "prompt": "b"}]), ({}, None))
        op.assert_not_called()


class ImageLibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        import server
        import providers
        cls.providers = providers
        cls.client = TestClient(server.app)

    def test_subject_painted_once_and_reused(self):
        shutil.rmtree(self.providers.IMAGE_DIR, ignore_errors=True)
        self.client.post("/api/settings", json={"images_enabled": True, "image_engine": "pollinations"})
        png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
        calls = []
        gen = lambda p, s, w, h: calls.append((p, w, h)) or png
        with mock.patch.dict(self.providers.GENERATORS, {"pollinations": gen}):
            items = [{"kind": "portrait", "key": "char:mira", "prompt": "woman"}]
            u1 = self.client.post("/api/visuals", json={"items": items}).json()["urls"]["char:mira"]
            self.assertEqual(self.client.get(u1.split("8000")[-1] if "8000" in u1 else "/img/" + u1.rsplit("/", 1)[1]).status_code, 200)
            items[0]["prompt"] = "a woman described differently"
            u2 = self.client.post("/api/visuals", json={"items": items}).json()["urls"]["char:mira"]
            self.client.get("/img/" + u2.rsplit("/", 1)[1])
        self.assertEqual(u1, u2)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1:], (512, 512))
        # new game: same subject, new picture -> new URL, so Kai's image cache can't show the old one
        shutil.rmtree(self.providers.IMAGE_DIR, ignore_errors=True)
        with mock.patch("time.strftime", return_value="2099-01-01T00:00:00"):
            u3 = self.client.post("/api/visuals", json={"items": items}).json()["urls"]["char:mira"]
        self.assertNotEqual(u1, u3)
        self.assertEqual(u1.split("?")[0], u3.split("?")[0])
        self.assertIn("portrait", calls[0][0])

    def test_switch_off(self):
        self.client.post("/api/settings", json={"images_enabled": False})
        r = self.client.post("/api/visuals", json={"items": [{"kind": "portrait", "key": "x", "prompt": "y"}]})
        self.assertEqual(r.status_code, 400)


class CheapTtsTests(unittest.TestCase):
    def test_gemini_groups_max_two_speakers(self):
        import server
        items = [("Narrator", "Kore", "", "a"), ("Mira", "Zephyr", "", "b"), ("Narrator", "Kore", "", "c"),
                 ("Dex", "Charon", "", "d"), ("Narrator", "Kore", "", "e")]
        groups = server.gemini_groups(items)
        self.assertEqual([[g[0] for g in grp] for grp in groups], [["Narrator", "Mira", "Narrator"], ["Dex", "Narrator"]])

    def test_gemini_multi_speaker_payload(self):
        import server
        sent = []
        pcm = base64.b64encode(b"\x00\x01" * 10).decode()
        def fake(req, timeout=60):
            sent.append(json.loads(req.data))
            return json.dumps({"candidates": [{"content": {"parts": [{"inlineData": {
                "mimeType": "audio/L16;codec=pcm;rate=24000", "data": pcm}}]}}]}).encode(), "application/json"
        with mock.patch.object(server, "_http_json", fake):
            server.call_gemini_multi([("Narrator", "Kore", "", "a"), ("Mira", "Zephyr", "kühl", "b")], "k")
        cfg = sent[0]["generationConfig"]["speechConfig"]["multiSpeakerVoiceConfig"]["speakerVoiceConfigs"]
        self.assertEqual([c["speaker"] for c in cfg], ["Narrator", "Mira"])
        self.assertIn("Mira: (kühl) b", sent[0]["contents"][0]["parts"][0]["text"])

    def test_azure_scene_is_one_request(self):
        import providers
        import wave
        sent = []
        def fake(req, label, timeout=120):
            sent.append(req.data.decode())
            buf = io.BytesIO()
            with wave.open(buf, "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\x00\x00" * 10)
            return buf.getvalue()
        with mock.patch.object(providers, "_http", fake):
            providers.azure_tts_scene([("a", "de-DE-ConradNeural", 1.0, ""), ("b", "de-DE-KatjaNeural", 1.03, "wütend")], "k", "r")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0].count("<voice "), 2)
        self.assertIn('style="angry"', sent[0])


class ImageRetryTests(unittest.TestCase):
    def test_busy_provider_is_retried_by_worker(self):
        import providers
        shutil.rmtree(providers.IMAGE_DIR, ignore_errors=True)
        sett = {"images_enabled": True, "image_engine": "pollinations"}
        png = b"\x89PNG\r\n\x1a\n" + b"1" * 20
        busy = providers.ProviderError(503, "busy")
        gen = mock.Mock(side_effect=[busy, png])
        with mock.patch.dict(providers.GENERATORS, {"pollinations": gen}), \
                mock.patch.object(providers, "RETRY_PAUSE", 0), \
                mock.patch.object(providers, "_settings_loader", lambda: sett):
            iid = providers.register("location", "loc:test", "alley", sett)
            providers.enqueue(iid)
            got = providers.wait_for(iid, timeout=10)
        self.assertIsNotNone(got)
        self.assertEqual(gen.call_count, 2)


class ReviewRegressionTests(unittest.TestCase):
    """One test per finding of the 2026-12-14 code review."""

    def setUp(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())

    def test_local_tts_mixed_sample_rates(self):
        import local_tts
        import wave
        audio = lambda rate: mock.Mock(sample_rate=rate, samples=[0.1] * rate)  # 1 s each
        engines = {"thorsten-medium": mock.Mock(generate=mock.Mock(return_value=audio(22050))),
                   "kerstin-low": mock.Mock(generate=mock.Mock(return_value=audio(16000)))}
        with mock.patch.object(local_tts, "installed", return_value={k: {} for k in engines}), \
                mock.patch.object(local_tts, "engine", side_effect=lambda v: engines[v]):
            wav = local_tts.synth({"segments": [{"text": "a", "voice": "thorsten-medium"},
                                                {"text": "b", "voice": "kerstin-low"}], "pause_ms": 0})
        with wave.open(io.BytesIO(wav)) as w:
            self.assertEqual(w.getframerate(), 22050)
            self.assertAlmostEqual(w.getnframes() / 22050, 2.0, delta=0.05)  # both still 1 s long

    def test_savecheck_keeps_structured_values(self):
        import savecheck
        st = red_state()
        st["player"]["stats"]["REF"] = {"cur": 6, "max": 8}
        st["player"]["hp"] = {"cur": 30, "max": 40}
        savecheck.repair(st)
        self.assertEqual(st["player"]["stats"]["REF"], {"cur": 6, "max": 8})
        self.assertEqual(st["player"]["hp"], {"cur": 30, "max": 40})

    def test_parallel_save_json(self):
        import threading
        path = os.path.join(SAVE, "parallel.json")
        errors = []
        def w(i):
            try:
                for _ in range(20):
                    rpgpaths.save_json(path, {"i": i})
            except Exception as e:
                errors.append(e)
        ts = [threading.Thread(target=w, args=(i,)) for i in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(errors, [])
        self.assertIn(rpgpaths.load_json(path)["i"], range(4))
        self.assertFalse([f for f in os.listdir(SAVE) if f.startswith("parallel.json.") and f.endswith(".tmp")])

    def test_webui_poll_keeps_settings_form_and_queues_narration(self):
        import server
        html = server.get_index().body.decode() if hasattr(server.get_index(), "body") else server.get_index()
        poll = html.split("async function checkNewScene")[1].split("setInterval")[0]
        self.assertNotIn("loadData()", poll)
        self.assertIn("loadStatus()", poll)
        self.assertIn("narratePending = true", poll)
        self.assertIn("lastSceneId = ''", poll)

    def test_http_timeout_is_readable(self):
        import server
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError("read timed out")):
            with self.assertRaises(server.HTTPException) as cm:
                server._http_json(urllib_request())
        self.assertEqual(cm.exception.status_code, 504)
        with self.assertRaises(server.HTTPException) as cm:
            server._json_or_502(b"<html>", "X")
        self.assertEqual(cm.exception.status_code, 502)

    def test_azure_break_inside_voice(self):
        import providers
        import xml.dom.minidom
        parts = [("a", "de-DE-ConradNeural", 1.0, ""), ("b", "de-DE-KatjaNeural", 1.0, "")]
        body = "".join(providers._azure_voice_xml(*p, pause=i == 0) for i, p in enumerate(parts))
        dom = xml.dom.minidom.parseString(f"<speak>{body}</speak>")
        for br in dom.getElementsByTagName("break"):
            self.assertEqual(br.parentNode.tagName, "voice")

    def test_upgrade_uses_stored_skill_name(self):
        import engine
        import i18n
        st = red_state()
        st["player"]["ip"] = 200
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        with mock.patch("sys.stdout", io.StringIO()):
            engine.main(["upgrade", "pistole"])
        skills = rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]["skills"]
        self.assertEqual(skills["Pistole"], 4)
        self.assertNotIn("pistole", skills)

    def test_damage_with_numeric_armor(self):
        import engine
        import i18n
        rpgpaths.save_json(rpgpaths.STATE_PATH, dict(STATE, armor=2, hp=11, max_hp=11))
        with mock.patch("random.randint", side_effect=[3, 4]), mock.patch("sys.stdout", io.StringIO()):
            engine.main(["damage", "2d6"])
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual((st["hp"], st["armor"]), (6, 1))  # 7 - SP 2 = 5 damage, armor ablated

    def test_hud_survives_odd_location_and_map(self):
        st = red_state()
        st["location"]["notes"] = ["verregnet", "Polizei"]
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        rpgpaths.save_json(rpgpaths.SETTINGS_PATH, {"images_enabled": True, "image_engine": "pollinations"})
        with mock.patch.object(hud, "webui_running", return_value=False), mock.patch("sys.stdout", io.StringIO()) as o:
            self.assertEqual(hud.main(["--scene", "x", "--narration-file", "/nonexistent.txt"]), 0)
        self.assertIn("Szene konnte nicht", o.getvalue())
        st["map"] = ["kaputt"]
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        with mock.patch.object(hud, "webui_running", return_value=False), mock.patch("sys.stdout", io.StringIO()) as o:
            self.assertEqual(hud.main(["--scene", "x"]), 0)
        self.assertTrue(o.getvalue().startswith("```kai-ui"))
        os.remove(rpgpaths.SETTINGS_PATH)

    def test_inline_speaker_tags(self):
        self.assertEqual(scene_tags.parse_segments('[Narrator]: Er dreht sich um. [Dex|m]: "Was?"'),
                         [("Narrator", "Er dreht sich um."), ("Dex|m", '"Was?"')])

    def test_stale_model_names_fall_back(self):
        import server
        self.assertEqual(server._gemini_model({"gemini_model": "gemini-3.8-flash-tts"}), server.GEMINI_TTS_MODELS[0])
        self.assertEqual(server._eleven_model({"eleven_model": "eleven_v4"}), "eleven_multilingual_v2")
        self.assertEqual(server._gemini_model({"gemini_model": "gemini-x-tts", "available_gemini_models": ["gemini-x-tts"]}),
                         "gemini-x-tts")

    def test_gemini_labels_stay_unique(self):
        import server
        keys = [server.speaker_key_from_name(n)[0] for n in ("Jörg|m", "Jürg|m")]
        labels = ["".join(w.capitalize() for w in re.split(r"[^a-z0-9]+", k) if w) for k in keys]
        self.assertEqual(len(set(labels)), 2)

    def test_edge_text_starting_with_dash(self):
        import providers
        with mock.patch.object(providers, "venv_ready", return_value=True), \
                mock.patch.object(providers, "_run") as run, \
                mock.patch("builtins.open", mock.mock_open(read_data=b"mp3")):
            providers.edge_tts("- Verschwinde.", "de-DE-ConradNeural")
        self.assertIn("--text=- Verschwinde.", run.call_args[0][0])


def urllib_request():
    import urllib.request
    return urllib.request.Request("http://127.0.0.1:9/")


class PromptLimitTests(unittest.TestCase):
    """Kai's Soul and Heartbeat editors accept at most 4000 characters (AgentSettings.kt / HeartbeatSection.kt)."""

    def test_prompts_fit_into_kai(self):
        for name in ("soul.txt", "heartbeat.md"):
            with open(os.path.join(ROOT, "prompts", name), encoding="utf-8") as f:
                n = len(f.read())
            self.assertLessEqual(n, 3900, f"{name} has {n} characters, Kai allows 4000")

    def test_handbook_covers_every_hud_event_and_command(self):
        with open(os.path.join(ROOT, "prompts", "gm_handbook.md"), encoding="utf-8") as f:
            book = f.read()
        for word in ("set_language", "engine.py language", "free_action", "create_character", "hud.py --create", "engine.py create", "toggle_pause", "travel", "use_item", "upgrade_skill", "start_webui",
                     "check", "damage", "deathsave", "heal", "luck", "humanity", "ip <", "upgrade", "discover",
                     "--look", "--place-look", "GM NOTE", "--tab"):
            self.assertIn(word, book)


class CharacterCreationTests(unittest.TestCase):
    FORM = ("Responded with: action: create_character, cc_name: Vex, cc_handle: Glitch, cc_gender: weiblich, "
            "cc_role: Netrunner – Hackt sich durchs Netz und durch Sicherheitssysteme., cc_INT: 8, cc_REF: 7, "
            "cc_DEX: 6, cc_TECH: 8, cc_COOL: 5, cc_WILL: 6, cc_LUCK: 5, cc_MOVE: 5, cc_BODY: {body}, cc_EMP: 6, "
            "cc_look: young woman, neon green braids, scar")

    def setUp(self):
        import engine
        import i18n
        self.engine = engine
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
        for f in (engine.DRAFT_PATH, hud.VISUALS_PATH):
            if os.path.exists(f):
                os.remove(f)

    def run_engine(self, *args):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.engine.main(list(args))
        return out.getvalue()

    def test_form_is_valid_kai_ui_with_two_genders(self):
        form = hud.creation_form()
        errors = []
        walk(form, errors)
        self.assertEqual(errors, [])
        dumped = json.dumps(form, ensure_ascii=False)
        self.assertIn('"options": ["männlich", "weiblich"]', dumped)
        self.assertNotIn("divers", dumped)
        self.assertEqual(sum(1 for c in form["children"][2]["children"] if c["type"] == "slider"), 10)

    def test_create_valid_character(self):
        out = self.run_engine("create", self.FORM.format(body=4))
        self.assertIn("CREATED", out)
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        p = st["player"]
        self.assertTrue(st["character_created"])
        self.assertFalse(st["paused"])
        self.assertEqual((p["name"], p["gender"], p["role"]), ("Vex", "female", "Netrunner"))
        self.assertEqual(p["max_hp"], 35)  # 10 + 5 * ceil((4+6)/2)
        self.assertEqual(p["humanity"], 58)  # EMP 6 * 10 - Neural-Link 2
        self.assertEqual(p["look"], "young woman, neon green braids, scar")  # commas inside the value survive
        self.assertEqual(hud.load_visuals()["characters"]["vex"]["look"], p["look"])

    def test_wrong_sum_is_balanced_without_asking(self):
        out = self.run_engine("create", self.FORM.format(body=8))  # sum 64
        self.assertIn("CREATED", out)
        self.assertIn("scaled to 60", out)
        stats = rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]["stats"]
        self.assertEqual(sum(stats.values()), 60)
        self.assertTrue(all(2 <= v <= 8 for v in stats.values()))
        self.assertGreaterEqual(stats["INT"], stats["COOL"])  # priorities kept

    def test_all_sliders_maxed(self):
        import engine
        import i18n
        self.assertEqual(set(engine.balance_stats({k: 8 for k in engine.STAT_KEYS}).values()), {6})

    def test_missing_name_keeps_draft_for_form(self):
        out = self.run_engine("create", self.FORM.format(body=4).replace("cc_name: Vex", "cc_name: "))
        self.assertIn("Name fehlt", out)
        self.assertFalse(rpgpaths.load_json(rpgpaths.STATE_PATH)["character_created"])
        form = json.dumps(hud.creation_form(), ensure_ascii=False)
        self.assertIn("Name fehlt", form)
        self.assertIn('"value": "Glitch"', form)

    def test_buttons_carry_their_event_name(self):
        b = hud.button("Reisen", "travel", data={"to": "markt"})
        self.assertEqual(b["action"]["data"], {"action": "travel", "to": "markt", "gm": hud.GM_REMINDER})
        self.assertEqual(hud.button("X", "flee")["action"]["data"]["action"], "flee")


class LanguageTests(unittest.TestCase):
    """Game language: packs, language picker, English world, legacy German saves, voices."""

    def setUp(self):
        import engine
        import i18n
        import i18n
        self.engine, self.i18n = engine, i18n
        for f in (rpgpaths.STATE_PATH, engine.DRAFT_PATH):
            if os.path.exists(f):
                os.remove(f)
        shutil.rmtree(i18n.save_pack_dir(), ignore_errors=True)

    def run_engine(self, *args):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.engine.main(list(args))
        return out.getvalue()

    def test_packs_match_and_every_key_used_exists(self):
        en = rpgpaths.load_json(os.path.join(ROOT, "lang", "en.json"))
        de = rpgpaths.load_json(os.path.join(ROOT, "lang", "de.json"))
        self.assertEqual(set(en), set(de))
        self.assertEqual(self.i18n.check_pack(de, en)[1], [])  # same {placeholders}
        used = set()
        for name in ("hud.py", "engine.py", "mapview.py", "savecheck.py"):
            with open(os.path.join(ROOT, name), encoding="utf-8") as f:
                used |= set(re.findall(r'\bt\("([a-z_A-Z]+)"', f.read()))
        used |= {"ev_" + k[3:] + "_hint" for k in used if k.startswith("ev_")}
        used |= {k + "_hint" for _, k in self.engine.TRAVEL_EVENTS} | {k for _, k in self.engine.TRAVEL_EVENTS}
        used |= {"stat_" + k for k in self.engine.STAT_KEYS}
        self.assertEqual(sorted(used - set(en)), [])

    def test_normalize(self):
        n = self.i18n.normalize
        self.assertEqual(n("Responded with: action: set_language, lang: de"), "de")
        self.assertEqual(n("Responded with: action: set_language, lang_other: Español"), "es")
        self.assertEqual(n("Englisch"), "en")
        self.assertEqual(n("pt-BR"), "pt")
        self.assertIsNone(n("Klingonisch!!"))

    def test_new_game_picker_then_english_world_and_form(self):
        self.run_engine("init")
        picker = json.dumps(hud.creation_form(), ensure_ascii=False)
        self.assertIn("set_language", picker)
        self.assertIn("Deutsch", picker)
        out = self.run_engine("language", "Responded with: action: set_language, lang: en")
        self.assertIn("LANGUAGE: English", out)
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["language"], "en")
        self.assertIn("Sector 1", st["location"]["name"])
        with open(rpgpaths.RULES_PATH, encoding="utf-8") as f:
            self.assertIn("Rulebook", f.read())
        form = hud.creation_form()
        errors = []
        walk(form, errors)
        self.assertEqual(errors, [])
        dumped = json.dumps(form, ensure_ascii=False)
        self.assertIn('"options": ["male", "female"]', dumped)
        self.assertIn("Hacks through the Net", dumped)
        out = self.run_engine("create", CharacterCreationTests.FORM.format(body=4).replace("weiblich", "female"))
        self.assertIn("CREATED", out)
        p = rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]
        self.assertIn("Interface", p["skills"])
        self.assertIn("Perception", p["skills"])
        self.assertEqual(p["inventory"][0]["name"], "Medium pistol")
        self.assertIn("Perception 4", self.run_engine("check", "Wahrnehmung", "13"))  # German name still works
        ui = json.dumps(hud.build_hud(rpgpaths.load_json(rpgpaths.STATE_PATH), "x"), ensure_ascii=False)
        for german in ("Aktion", "Rucksack", "Reisen", "Menschl", "Glück", "Ausrüsten", "Standort"):
            self.assertNotIn(german, ui)
        self.assertIn("⚙️ Settings", ui)
        self.assertIn('"lang": "de"', ui)  # switch language from the settings tab

    def test_german_world_and_legacy_saves(self):
        self.run_engine("init")
        self.run_engine("language", "Deutsch")
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertIn("Sektor 1", st["location"]["name"])
        self.assertEqual(self.i18n.current({"player": {}, "character_created": True}), "de")
        self.assertEqual(self.i18n.current({"player": {}}), "de")  # very old saves
        self.assertIsNone(self.i18n.current({"character_created": False}))
        self.assertIsNone(self.i18n.current({}))

    def test_language_switch_mid_game_keeps_the_world(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state("de") | {"character_created": True})
        self.run_engine("language", "en")
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["language"], "en")
        self.assertIn("Sektor 1", st["location"]["name"])  # nothing re-created

    def test_extra_language_pack_install(self):
        en = rpgpaths.load_json(os.path.join(ROOT, "lang", "en.json"))
        tmp = os.path.join(SAVE, "lang_es.json")
        es = {k: "ES " + v for k, v in en.items()}
        es["_language"] = "Español"
        es["travel_button"] = "{name} · ticks"  # placeholder lost -> this key falls back to English
        rpgpaths.save_json(tmp, es)
        with mock.patch("sys.stdout", io.StringIO()) as o:
            self.assertEqual(self.i18n.install("es", tmp), 0)
        self.assertIn("travel_button", o.getvalue())
        self.assertEqual(self.i18n.t("do_it", "es"), "ES Do it")
        self.assertEqual(self.i18n.t("travel_button", "es", name="X", ticks=2), "X · 2 ticks")
        self.assertIn("es", self.i18n.available())
        rpgpaths.save_json(tmp, {"do_it": "Hacer"})
        with mock.patch("sys.stdout", io.StringIO()) as o:
            self.assertEqual(self.i18n.install("fr", tmp), 1)  # far too incomplete
        self.assertIn("FAILED", o.getvalue())

    def test_unknown_language_without_pack_explains_translation(self):
        self.run_engine("init")
        out = self.run_engine("language", "Español")
        self.assertIn("i18n.py install es", out)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["language"], "es")
        self.assertIn("New character", json.dumps(hud.creation_form()))  # English until installed

    def test_travel_event_text_in_game_language(self):
        st = red_state("en")
        for n in st["map"]["nodes"]:
            n["discovered"] = True
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        with mock.patch("random.randint", side_effect=[1, 4]):
            self.run_engine("travel", "datenfluss")
        ev = rpgpaths.load_json(rpgpaths.STATE_PATH)["pending_events"][0]
        self.assertTrue(ev.startswith("🚧 Trip to"), ev)
        self.assertIn("Gang turf", ev)  # 4 + LUCK 5 // 2 = 6

    def test_voices_follow_the_language(self):
        import providers
        import server
        en = providers.neural_voices("edge", "en")
        self.assertTrue(en and all(v.startswith("en-") for v in en))
        self.assertIn("de-DE-ConradNeural", providers.neural_voices("edge", "de"))
        self.assertTrue(all("Multilingual" in v for v in providers.neural_voices("edge", "xx")))
        self.assertEqual(server.assign_voice("gm", "male", "edge", {}, {}, lang="en"), "en-US-AndrewNeural")
        v = server.assign_voice("mira", "female", "edge", {}, {}, lang="fr")
        self.assertTrue(v.startswith("fr-") and providers.neural_voices("edge", "fr")[v] == "female")
        cat = {"local": {"thorsten-medium": {"gender": "male", "lang": "de"},
                         "en_US-ryan-medium": {"gender": "male", "lang": "en"}}}
        self.assertEqual(server.assign_voice("dex", "male", "local", {}, {}, cat, lang="en"), "en_US-ryan-medium")
        self.assertEqual(server.assign_voice("dex", "male", "local", {}, {}, cat, lang="de"), "thorsten-medium")

    def test_data_is_consistent(self):
        skills = self.engine.load_skills()
        de_names = [v["de"] for v in skills.values()]
        self.assertEqual(len(de_names), len(set(de_names)))
        for role, pack in self.engine.load_roles().items():
            for k in pack["skills"]:
                self.assertIn(k, skills, role)
        for lang in ("en", "de"):
            st = red_state(lang)
            for k in st["player"]["skills"]:
                self.assertIsNotNone(self.engine.resolve_skill(k)[0], (lang, k))
        self.assertEqual([n["id"] for n in red_state("en")["map"]["nodes"]],
                         [n["id"] for n in red_state("de")["map"]["nodes"]])


class NormalChatVnTests(unittest.TestCase):
    """The scene always lives inside the HUD; missing/stale scene text is reported to the GM."""

    def setUp(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state("en") | {"character_created": True})
        if os.path.exists(rpgpaths.LATEST_SCENE_PATH):
            os.remove(rpgpaths.LATEST_SCENE_PATH)

    def run_hud(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            hud.main(list(args))
        return out.getvalue(), err.getvalue()

    def test_scene_rendered_in_normal_mode(self):
        out, err = self.run_hud("--scene", "x", "--narration", '[Narrator]: Rain.\n[Mira|f|calm]: "Late."')
        ui = json.loads(out.split("\n")[1])
        action = ui["children"][-1]["tabs"][0]["children"]
        self.assertEqual(action[0], {"type": "text", "value": "Narrator: Rain.", "style": "body"})
        self.assertEqual(action[1]["children"][1], {"type": "quote", "text": '"Late."', "source": "Mira"})
        self.assertNotIn("|f|", out)  # voice control parts never visible
        self.assertEqual(err, "")

    def test_missing_and_stale_scene_warn_the_gm(self):
        _, err = self.run_hud("--scene", "x")
        self.assertIn("GM NOTE: no scene text", err)
        self.run_hud("--scene", "x", "--narration", "[Narrator]: One.")
        first = rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["id"]
        out, err = self.run_hud("--scene", "x", "--narration", "[Narrator]: One.")
        self.assertIn("same scene text as before", err)
        self.assertNotIn("not voiced again", out)  # only a note to the GM, the HUD stays clean
        self.assertEqual(rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["id"], first)  # not re-sent to the WebUI
        _, err = self.run_hud("--scene", "x", "--narration", "[Narrator]: Two.")
        self.assertEqual(err, "")


class PlayerPortraitTests(unittest.TestCase):
    def test_player_portrait_requested_and_shown_in_character_tab(self):
        st = red_state("en") | {"character_created": True}
        st["player"] = dict(st.get("player") or {}, name="Kade", look="tall, red hair", gender="male")
        items = hud.scene_visual_items(st, hud.view(st), "[Narrator]: Rain.")
        self.assertIn({"kind": "portrait", "key": "char:kade", "prompt": "a man, masculine face, male, tall, red hair"}, items)
        h = hud.build_hud(st, urls={"char:kade": "http://x/kade.png"})
        tab = h["children"][-1]["tabs"][1]["children"]
        self.assertEqual(tab[0]["children"][0]["imageUrl"], "http://x/kade.png")
        self.assertEqual(tab[0]["children"][1]["children"][0]["value"], "Kade")


class MapVersionTests(unittest.TestCase):
    def test_map_url_changes_with_names_and_language(self):
        import mapview
        en, de = red_state("en"), red_state("de")
        for st in (en, de):
            st["character_created"] = True
        self.assertNotEqual(mapview.version(en), mapview.version(de))  # Kai must not show the cached English map


class TurnReminderTests(unittest.TestCase):
    def test_game_buttons_carry_the_turn_reminder(self):
        b = hud.button("Go", "free_action", collect=["free_action"])
        self.assertEqual(b["action"]["data"]["gm"], hud.GM_REMINDER)
        self.assertIn("hud.py", hud.GM_REMINDER)
        for ev in ("set_language", "create_character"):  # passed to engine.py verbatim
            self.assertNotIn("gm", hud.button("x", ev)["action"]["data"])


class ExistingCharacterTests(unittest.TestCase):
    def test_create_never_shows_the_form_for_a_running_game(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state("de") | {"character_created": True})
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            hud.main(["--create"])
        self.assertNotIn("cc_name", out.getvalue())
        self.assertIn("tabs", out.getvalue())
        self.assertIn("already exists", err.getvalue())


class NewGameTests(unittest.TestCase):
    def test_newgame_archives_old_game_and_asks_for_language(self):
        st = red_state("de") | {"character_created": True}
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        d = rpgpaths.SAVE_DIR
        rpgpaths.save_json(os.path.join(d, "visuals.json"), {"characters": {"mira": {"look": "x"}}})
        rpgpaths.save_json(os.path.join(d, "settings.json"), {"gemini_api_key": "k"})
        os.makedirs(os.path.join(d, "images"), exist_ok=True)
        out = io.StringIO()
        import engine
        import i18n
        with mock.patch("sys.stdout", out):
            engine.main(["newgame"])
        self.assertIn("OLD GAME ARCHIVED", out.getvalue())
        self.assertFalse(os.path.exists(os.path.join(d, "visuals.json")))
        self.assertFalse(os.path.exists(os.path.join(d, "images")))
        self.assertEqual(rpgpaths.load_json(os.path.join(d, "settings.json")), {"gemini_api_key": "k"})
        new = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertFalse(new.get("character_created"))
        self.assertIsNone(i18n.current(new))  # -> language picker
        archived = os.listdir(os.path.join(d, "archive"))[-1]
        self.assertTrue(os.path.exists(os.path.join(d, "archive", archived, "visuals.json")))
        ui = json.dumps(hud.creation_form(), ensure_ascii=False)
        self.assertIn("set_language", ui)


class GuttedSaveTests(unittest.TestCase):
    def test_model_overwrote_save_with_language_only(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, {"language": "en"})
        with mock.patch("sys.stdout", io.StringIO()) as o:
            hud.main(["--create"])
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["language"], "en")
        self.assertIn("Sector 1", st["location"]["name"])
        self.assertFalse(st["character_created"])
        self.assertIn("New character", o.getvalue())

    def test_gutted_without_language_gets_picker(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, {"foo": 1})
        with mock.patch("sys.stdout", io.StringIO()) as o:
            hud.main(["--create"])
        self.assertIn("set_language", o.getvalue())

    def test_soul_forbids_guessing_the_language(self):
        with open(os.path.join(ROOT, "prompts", "soul.txt"), encoding="utf-8") as f:
            soul = f.read()
        self.assertIn("NEVER set or guess `language`", soul)
        self.assertNotIn("= German", soul)
