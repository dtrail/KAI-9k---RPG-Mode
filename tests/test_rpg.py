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
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]

import i18n  # noqa: E402
import kai_ui  # noqa: E402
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
    "factions": {"Kurogane_Corp": -1}, "pending_events": [], "log_entries": [], "available_jobs": [],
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


def shown(out):
    """What Kai makes of a printed HUD. Kai drops what it does not know without a word: here that is an error."""
    lines = out.strip().split("\n")
    assert lines[-3] == "```kai-ui" and lines[-1] == "```" and lines[-4].startswith("GM:"), lines[-4:]
    ui = kai_ui.read(lines[-2])
    assert kai_ui.count(ui) == kai_ui.count(json.loads(lines[-2])), "a node got lost"
    return ui


def tab(ui, name):
    """Content of one tab of a HUD as Kai shows it."""
    tabs = next(kai_ui.each(ui, "tabs"))["tabs"]
    return next(x["children"] for x in tabs if x["label"] == i18n.t("tab_" + name))


def sent(ui, **typed):
    """{button label: the message the GM gets when the player presses it}."""
    return {b["label"]: kai_ui.pressed(b, **typed) for b in kai_ui.each(ui, "button") if b["action"]["type"] == "callback"}


def texts(ui):
    """Every word the player can read."""
    return "\n".join(str(v) for n in kai_ui.each(ui) for k, v in n.items()
                     if k in ("value", "label", "text", "source", "message", "title", "name", "headers", "rows", "options"))


def every_hud(st, **kw):
    """The HUD of a turn and every page on demand, as Kai shows them."""
    rpgpaths.save_json(rpgpaths.STATE_PATH, st)  # texts come in the language of the save
    made = [hud.build_hud(st, **kw)] + [hud.build_hud(st, tab=k, alone=True, size=hud.SIZES_ALL[0]) for k in hud.TAB_KEYS[1:]]
    made.append(hud.build_hud(st, tab="character", **kw))  # [-1]: character and inventory on one page
    for ui in made:
        errors = []
        walk(ui, errors)
        assert not errors, errors
    return [shown(f"GM:\n```kai-ui\n{hud.dump(ui)}\n```") for ui in made]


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
        return shown(subprocess.run([sys.executable, os.path.join(ROOT, "hud.py"), *args],
                                    capture_output=True, text=True, env=dict(os.environ), check=True).stdout)

    def test_every_tab_is_in_the_hud_and_switches_without_the_model(self):
        ui = self.run_hud("--scene", "Test", "--actions", '[{"label":"A","event":"a"}]',
                          "--narration", "Text.\n[Dex]: Hi.", "--alert", "T|M|success")
        tabs = next(kai_ui.each(ui, "tabs"))
        self.assertEqual([x["label"].split(" ", 1)[1] for x in tabs["tabs"]], ["Aktion", "Quests"])
        self.assertEqual(tabs["selectedIndex"], 0)
        self.assertEqual(sent(ui)["⚙️ Settings"], "Responded with: run: python3 /root/rpg/hud.py --tab settings, gm: " + hud.MENU)
        sheet = self.run_hud("--tab", "inventar")
        for page, wanted in ((ui, ("Drohnen", "Menschl. 48", "Der kalte Datenkern")), (sheet, ("Kommlink", "Icebreaking"))):
            for want in wanted:
                self.assertIn(want, texts(page))
        self.assertNotIn("humanity", texts(sheet))  # a badge already, no second time under "Weitere Stats"
        tabs = next(kai_ui.each(sheet, "tabs"))
        self.assertEqual(([x["label"].split(" ", 1)[1] for x in tabs["tabs"]], tabs["selectedIndex"]), (["Charakter", "Inventar"], 1))

    def test_short_spelling_looks_the_same(self):
        for st in (STATE, NEON, red_state(), lite_state(), full_state()):
            rpgpaths.save_json(rpgpaths.STATE_PATH, st)
            for name, alone in [(k, False) for k in hud.LOCAL_TABS + hud.SHEET] + [(k, True) for k in hud.TAB_KEYS]:
                ui = hud.build_hud(st, "Fokus", [{"label": "A"}, {"label": "B"}], VisualNovelTests.NARR, [hud.alert("m", "t", "warning")],
                                   name, "http://x/1", alone=alone)
                self.assertEqual(kai_ui.read(json.loads(hud.dump(ui))), kai_ui.read(ui))

    def test_one_broken_tab_costs_no_turn(self):
        with mock.patch.object(hud, "tab_quests", side_effect=ValueError("odd")):
            ui = shown(f"GM:\n```kai-ui\n{hud.dump(hud.build_hud(lite_state(), narration='[Narrator]: Regen.'))}\n```")
        self.assertIn("odd", texts({"type": "column", "children": tab(ui, "quests")}))
        self.assertIn("Regen.", texts({"type": "column", "children": tab(ui, "action")}))

    def test_neon_ash_nested_save(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, NEON)
        ui = self.run_hud("--scene", "Viktor wartet.")
        badges = [b["value"] for b in kai_ui.each(ui, "badge")]
        self.assertEqual(badges, ["HP 3/11", "Essenz 5.5", "2370 Cr", "XP 3", "Edge 2/2", "PAUSIERT"])
        self.assertEqual(next(kai_ui.each(ui, "badge"))["color"], "error")  # low HP
        for want in ("Datenfluss", "2089-11-14 14:30", "Regenmantel", "Nutzen", "Neural-Link", "✅ 1", "Gefahr: 2/5",
                     "Kurogane Corp -1", "Zustände: Blutung", "XP investieren"):
            self.assertIn(want, texts(ui) + texts(self.run_hud("--tab", "character")))
        self.assertIn("Arasaka-Server-Raid", texts(self.run_hud("--tab", "quests", "--all")))
        self.assertIn("Ausrüsten: Smartlink-Brille", texts(self.run_hud("--tab", "inventory", "--all")))

    def test_engine_on_nested_save(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, NEON)
        run = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, "engine.py"), *a],
                                        capture_output=True, text=True, env=dict(os.environ)).stdout
        nested = dict(NEON, character_created=True)
        rpgpaths.save_json(rpgpaths.STATE_PATH, nested)
        self.assertIn("old rules", run("upgrade", "Hacking"))  # old saves: start a new game
        run("toggle")
        run("travel", "Sektor 4")
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["player"]["xp"], 3)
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
        cls.client = TestClient(server.app, base_url="http://127.0.0.1:8000")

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
        scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
        self.assertIn("function checkNewScene", "".join(scripts))
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write("\n;\n".join(scripts))  # together: they share their names in the browser too
        res = subprocess.run(["node", "--check", f.name], capture_output=True, text=True)
        os.unlink(f.name)
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_index_and_state(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/api/state").json()["name"], "Godis")

    def test_stop_button_in_hud_and_webui(self):
        with mock.patch.object(hud, "webui_running", return_value=True):
            on = json.dumps(hud.tab_settings(hud.view(STATE)), ensure_ascii=False)
        with mock.patch.object(hud, "webui_running", return_value=False):
            off = [b for c in hud.tab_settings(hud.view(STATE)) if c["type"] == "row" for b in c["children"]
                   if b["label"] == "WebUI beenden"]
        self.assertIn("bash /root/rpg/start_webui.sh stop; python3 /root/rpg/hud.py --tab settings", on)
        self.assertIs(off[0]["enabled"], False)
        self.assertIn('onclick="stopWebui()"', self.client.get("/").text)
        with mock.patch("subprocess.Popen") as run:
            self.assertEqual(self.client.post("/api/stop", headers={"origin": "https://evil.example"}).status_code, 403)
            run.assert_not_called()
            self.assertTrue(self.client.post("/api/stop").json()["success"])
        self.assertTrue(run.call_args[0][0][2].endswith("start_webui.sh' stop"))

    def test_waiting_page_gets_the_new_scene_at_once(self):
        import threading
        import time
        t0 = time.monotonic()
        same = self.client.get("/api/latest_scene?after=1&wait=0.5").json()
        self.assertEqual(same["scene"]["id"], "1")
        self.assertGreaterEqual(time.monotonic() - t0, 0.4)  # nothing new: the question stays open
        t0 = time.monotonic()
        later = threading.Timer(0.3, lambda: rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, {"id": "2", "text": "Neu."}))
        later.start()
        self.assertEqual(self.client.get("/api/latest_scene?after=1&wait=15").json()["scene"]["id"], "2")
        self.assertLess(time.monotonic() - t0, 8)
        later.join()
        self.assertEqual(self.client.get("/api/latest_scene?after=1&wait=15").json()["scene"]["id"], "2")  # missed one

    def test_page_tells_when_kai_was_restarted_since_the_scene(self):
        ask = lambda: self.client.get("/api/latest_scene").json()["kai_restarted"]  # noqa: E731
        with mock.patch.object(rpgpaths, "app_run", return_value=200):
            self.assertIs(ask(), False)  # saved by an older version
            for app, want in ((100, True), (200, False), (0, False)):
                rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, {"id": "3", "text": "Neu.", "app": app})
                self.assertIs(ask(), want)
        with mock.patch.object(rpgpaths, "app_run", return_value=0):
            rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, {"id": "3", "text": "Neu.", "app": 100})
            self.assertIs(ask(), False)
        page = self.client.get("/").text
        for want in ('<div id="kai-restarted" hidden', "Kai wurde seit dieser Szene neu gestartet", "im Chat schon weiter als hier"):
            self.assertIn(want, page)

    def test_kai_process_is_found_through_proot(self):
        with tempfile.TemporaryDirectory() as proc:
            def status(pid, name, parent, tracer):
                os.makedirs(os.path.join(proc, str(pid)), exist_ok=True)
                with open(os.path.join(proc, str(pid), "status"), "w") as f:
                    f.write(f"Name:\t{name}\nState:\tS (sleeping)\nPPid:\t{parent}\nTracerPid:\t{tracer}\nGroups:\t \n")
            self.assertEqual(rpgpaths.app_run(proc), 0)  # no /proc at all
            status("self", "python3", 1, 50)  # a server in the background: its own parent is gone
            self.assertEqual(rpgpaths.app_run(proc), 0)
            for name, parent, want in (("libproot.so", 7217, 7217), ("libproot.so", 1, 0), ("gdb", 7217, 0)):
                status(50, name, parent, 0)
                self.assertEqual(rpgpaths.app_run(proc), want)
            status("self", "python3", 1, 0)  # a normal Linux computer
            self.assertEqual(rpgpaths.app_run(proc), 0)

    def test_settings_keep_keys(self):
        self.client.post("/api/settings", json={"gemini_api_key": "", "tts_engine": "elevenlabs"})
        s = self.client.get("/api/settings").json()
        self.assertEqual((s["gemini_api_key"], s["tts_engine"]), ("", "elevenlabs"))  # keys never leave the server
        self.assertIn("gemini_api_key", s["stored_keys"])
        self.assertNotIn("g-key", json.dumps(s))
        self.assertEqual(rpgpaths.load_json(rpgpaths.SETTINGS_PATH)["gemini_api_key"], "g-key")

    def test_only_this_device_may_use_the_server(self):
        self.assertEqual(self.client.get("/api/settings", headers={"host": "evil.example:8000"}).status_code, 403)
        self.assertEqual(self.client.post("/api/toggle_pause", headers={"origin": "https://evil.example"}).status_code, 403)
        self.assertEqual(self.client.get("/api/state", headers={"origin": "http://127.0.0.1:8000"}).status_code, 200)

    def test_model_list_keeps_settings_saved_meanwhile_and_the_last_good_list(self):
        def slow(key):
            self.client.post("/api/settings", json={"azure_api_key": "typed-meanwhile"})
            return ["gemini-9-tts"]
        with mock.patch.object(self.server, "list_gemini_tts_models", side_effect=slow), \
                mock.patch.object(self.server, "list_elevenlabs_models", return_value=["eleven_x"]):
            self.client.get("/api/models")
        err = self.server.HTTPException(status_code=502, detail="offline")
        with mock.patch.object(self.server, "list_gemini_tts_models", side_effect=err), \
                mock.patch.object(self.server, "list_elevenlabs_models", side_effect=err):
            self.assertIn("gemini-9-tts", self.client.get("/api/models").json()["gemini"])
        s = rpgpaths.load_json(rpgpaths.SETTINGS_PATH)
        self.assertEqual((s["azure_api_key"], s["available_gemini_models"], s["available_eleven_models"]),
                         ("typed-meanwhile", ["gemini-9-tts"], ["eleven_x"]))

    def test_reroll_gives_another_voice_of_the_same_gender(self):
        genders = {v["voice_id"]: v["gender"] for v in self.server.ELEVENLABS_FALLBACK_VOICES}
        old = self.client.get("/api/characters").json()["dex"]["resolved_elevenlabs_voice"]
        for _ in range(5):
            self.client.post("/api/characters/reset_voices", json={"key": "dex"})
            new = self.client.get("/api/characters").json()["dex"]["resolved_elevenlabs_voice"]
            self.assertNotEqual(new, old)
            self.assertEqual(genders[new], "male")
            old = new

    def test_empty_style_field_keeps_the_style(self):
        self.client.post("/api/characters", json={"name": "Ada", "style": "calm"})
        self.client.post("/api/characters", json={"name": "Ada", "gender": "female", "style": ""})
        ada = self.client.get("/api/characters").json()["ada"]
        self.assertEqual((ada["style"], ada["gender"]), ("calm", "female"))

    def test_broken_character_registry_is_kept_as_a_copy(self):
        with open(rpgpaths.CHARACTERS_PATH, "w", encoding="utf-8") as f:
            f.write('{"mira": {"gender": "female"}}}')
        self.server.load_characters()
        copies = [f for f in os.listdir(SAVE) if f.startswith("characters.json.broken-")]
        self.assertTrue(copies)
        with open(os.path.join(SAVE, copies[0]), encoding="utf-8") as f:
            self.assertIn("mira", f.read())

    def test_silent_lines_are_skipped(self):
        sent = []
        with mock.patch.object(self.server, "call_elevenlabs_tts", side_effect=lambda t, *a: sent.append(t) or b"x"):
            self.server.synthesize_segments([("mira", "Mira", "f", "", '"…"'), ("gm", "Narrator", "", "", "Привет.")],
                                            "elevenlabs", {"elevenlabs_api_key": "k"}, self.server.load_characters(), {})
        self.assertEqual(sent, ["Привет."])

    def test_elevenlabs_voices_follow_all_pages(self):
        pages = [{"voices": [{"voice_id": "a"}], "has_more": True, "next_page_token": "t/2"},
                 {"voices": [{"voice_id": "b"}], "has_more": False}]
        urls = []
        with mock.patch("urllib.request.urlopen", side_effect=lambda req, timeout: urls.append(req.full_url) or io.BytesIO(
                json.dumps(pages[len(urls) - 1]).encode())):
            self.assertEqual([v["voice_id"] for v in self.server.fetch_elevenlabs_voices("k")], ["a", "b"])
        self.assertIn("next_page_token=t%2F2", urls[1])

    def test_v3_gets_only_valid_settings(self):
        self.assertEqual(self.server._eleven_settings({"stability": 0.64, "speed": 1.02}, "eleven_v3"), {"stability": 0.5})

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
    """Fresh copy of the Neon Ash template (map, no character yet) in a game language."""
    with open(os.path.join(ROOT, "templates", "neon_ash", f"state.{lang}.json"), encoding="utf-8") as f:
        st = json.load(f)
    st["language"] = lang
    return st


def full_state():
    """A long game: many things, quests and people, the whole map, an injury."""
    st = lite_state()
    st["player"].update(xp=9, hp=7, conditions=["digital markiert", "Rippe geprellt"], inventory=st["player"]["inventory"] + [
        {"name": f"Fund {i} aus Sektor {i}", "type": ("gear", "weapon", "consumable")[i % 3], "qty": 1 + i % 2, "value": 40 * i,
         "effect": "ein altes Gerät mit einer langen Geschichte, die niemand mehr ganz erzählen kann"} for i in range(13)])
    st["quests"] = [{"title": f"Auftrag {i}: Daten für den Hehler", "status": "done" if i % 3 else "active",
                     "notes": "Den Kontakt finden, den Preis drücken und vor Sonnenaufgang zurück in der Bar sein"} for i in range(17)]
    st["contacts"] = {f"Person {i}": "Hehler in Sektor 3, will den Chip zurück und zahlt gut dafür" for i in range(10)}
    st["factions"] = {"Kurogane_Corp": -2, "Rostkrallen": 1, "Polizei": 0}
    for n in st["map"]["nodes"]:
        n["discovered"] = True
    return st


def lite_state(lang="de"):
    """Template + a created Neon Ash Lite netrunner (BODY 1, REF 1, TECH 2, MIND 0, PRES 0)."""
    st = red_state(lang)
    st["character_created"] = True
    st["paused"] = False
    st["ruleset"] = "neon_ash_lite"
    st["player"].update({
        "name": "Vex", "handle": "Glitch", "role": "Netrunner", "gender": "female",
        "stats": {"BODY": 1, "REF": 1, "TECH": 2, "MIND": 0, "PRES": 0},
        "skills": {"Hacking": 2, "Tech": 1, "Perception": 1, "Stealth": 1, "Shooting": 1},
        "hp": 12, "max_hp": 12, "armor": 1, "credits": 500, "xp": 0,
        "inventory": [
            {"name": "Cyberdeck", "type": "tool", "bonus": {"Hacking": 1}, "value": 500},
            {"name": "Light pistol", "type": "weapon", "damage": "1d6", "skill": "Shooting", "value": 50},
            {"name": "Stimpack", "type": "consumable", "heal": "1d6", "qty": 2, "value": 60},
            {"name": "Vest", "type": "armor", "armor": 1, "value": 100}],
        "equipped": {"weapon": "Light pistol", "armor": "Vest"},
        "cyberware": [{"name": "Neural link", "effect": "deck port"}]})
    return st


class LiteRulesTests(unittest.TestCase):
    def setUp(self):
        import engine
        self.engine = engine
        rpgpaths.save_json(rpgpaths.STATE_PATH, lite_state())

    def run_engine(self, *args):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.engine.main(list(args))
        return out.getvalue()

    def p(self):
        return rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]

    def test_check_is_2d6_plus_attribute_skill_and_gear(self):
        with mock.patch("random.randint", side_effect=[4, 3]):  # 7 + TECH 2 + Hacking 2 + deck 1 = 12
            out = self.run_engine("check", "Hacken", "13")  # German name works
        self.assertIn("→ 12", out)
        self.assertIn("gear +1 (Cyberdeck)", out)
        self.assertIn("FAILURE vs DV 13", out)
        self.assertIn("Luck left: 3", out)
        with mock.patch("random.randint", side_effect=[6, 6]):
            self.assertIn("CRITICAL SUCCESS", self.run_engine("check", "MIND", "18"))
        with mock.patch("random.randint", side_effect=[1, 1]):
            self.assertIn("CRITICAL FAILURE", self.run_engine("check", "Shooting", "10"))
        with mock.patch("random.randint", side_effect=[5, 5]):  # 10 + REF 1 + 1 = 12 >= 12
            self.assertIn("SUCCESS vs DV 12", self.run_engine("check", "schießen", "12"))
        self.assertIn("Unknown skill", self.run_engine("check", "Icebreaking"))

    def test_badly_hurt_and_down(self):
        with mock.patch("random.randint", side_effect=[6, 3]):  # 9 - armor 1 = 8 -> HP 4 of 12
            self.assertIn("Badly hurt", self.run_engine("damage", "2d6"))
        self.assertEqual(self.p()["hp"], 4)
        with mock.patch("random.randint", side_effect=[3, 3]):
            self.assertIn("badly hurt -1", self.run_engine("check", "Hacking"))
        with mock.patch("random.randint", side_effect=[6, 6]):
            self.assertIn("DOWN", self.run_engine("damage", "2d6", "--ap"))
        self.assertEqual(self.p()["hp"], 0)
        self.assertEqual(self.p()["conditions"], ["außer Gefecht (0 TP)"])
        self.assertIn("DOWN", self.run_engine("check", "Hacking"))
        with mock.patch("random.randint", return_value=4):
            self.run_engine("item", "use", "Stimpack")
        self.assertEqual((self.p()["hp"], self.p()["conditions"]), (4, []))
        self.assertEqual(self.p()["inventory"][2]["qty"], 1)

    def test_attack_uses_equipped_weapon(self):
        with mock.patch("random.randint", side_effect=[5, 5, 4]):  # 10+1+1 = 12 vs 12 -> hit, 1d6 = 4
            out = self.run_engine("attack", "12")
        self.assertIn("HIT with Light pistol: damage 1d6 [4] = 4", out)
        with mock.patch("random.randint", side_effect=[6, 6, 2, 5]):
            self.assertIn("critical", self.run_engine("attack"))
        self.assertIn("No weapon", self.run_engine("attack", "Railgun"))

    def test_money_and_items_cannot_go_wrong(self):
        self.assertIn("NOT ENOUGH CREDITS", self.run_engine("credits", "-600"))
        self.assertIn("= 450", self.run_engine("credits", "-50"))
        self.run_engine("item", "use", "Stimpack")
        self.run_engine("item", "use", "Stimpack")
        self.assertIn("not in the inventory", self.run_engine("item", "use", "Stimpack"))
        self.assertIn("not used up", self.run_engine("item", "use", "Cyberdeck"))
        self.run_engine("item", "add", "Katana", "--damage", "2d6", "--skill", "Melee")
        self.assertIn("EQUIPPED", self.run_engine("equip", "Katana"))
        self.run_engine("item", "add", "Kevlar", "--armor", "3")
        self.run_engine("equip", "Kevlar")
        p = self.p()
        self.assertEqual((p["equipped"], p["armor"]), ({"weapon": "Katana", "armor": "Kevlar"}, 3))
        self.assertEqual(p["inventory"][-2]["skill"], "Melee")
        self.run_engine("item", "remove", "Kevlar")
        self.assertEqual((self.p()["armor"], self.p()["equipped"]["armor"]), (0, None))
        self.run_engine("item", "add", "Ramen", "2", "--heal", "1")
        self.run_engine("item", "add", "Ramen")
        self.assertEqual(self.p()["inventory"][-1]["qty"], 3)

    def test_quests_contacts_xp_upgrade_status(self):
        self.run_engine("quest", "add", "Find Mira", "Dataflow bar")
        self.assertIn("xp 1", self.run_engine("quest", "done", "find mira"))
        self.run_engine("contact", "Mira", "bartender, owes you")
        self.assertIn("costs 3 XP", self.run_engine("upgrade", "Hacking"))
        self.run_engine("xp", "3")
        self.assertIn("2 → 3", self.run_engine("upgrade", "hacken"))
        self.assertEqual((self.p()["skills"]["Hacking"], self.p()["xp"]), (3, 0))
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        st["pending_events"] = ["A drone circles."]
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        out = self.run_engine("status")
        self.assertIn("Mira: bartender, owes you", out)
        self.assertIn("WAITING EVENTS", out)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["pending_events"], [])
        self.assertNotIn("WAITING", self.run_engine("status"))

    def test_sloppy_model_input(self):
        with mock.patch("random.randint", side_effect=[1, 2]):  # "DV13" must stay DV 13, not 0
            self.assertIn("FAILURE vs DV 13", self.run_engine("check", "Hacking", "DV13"))
        self.assertIn("= 700", self.run_engine("credits", "+200Cr"))
        self.run_engine("item", "add", "Stim")  # a new item, not one more Stimpack
        self.assertEqual(self.p()["inventory"][2]["qty"], 2)
        self.run_engine("quest", "add", "Find the data courier")
        self.assertIn("QUEST DONE", self.run_engine("quest", "done", "courier"))

    def test_turn_clears_shown_events(self):
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        st["pending_events"] = ["Drone overhead."]
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "turn.py")], input="[Narrator]: Rain.\n",
                           capture_output=True, text=True, env=dict(os.environ))
        self.assertIn("Drone overhead.", r.stdout)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["pending_events"], [])

    def test_luck(self):
        self.assertIn("2/3", self.run_engine("luck"))
        self.run_engine("luck"), self.run_engine("luck")
        self.assertIn("No luck left", self.run_engine("luck"))
        self.assertIn("3/3", self.run_engine("luck", "rest"))

    def test_at_moves_the_circle_lifts_the_fog_and_costs_time(self):
        st = lambda: rpgpaths.load_json(rpgpaths.STATE_PATH)  # noqa: E731
        node = lambda i: next(n for n in st()["map"]["nodes"] if n["id"] == i)  # noqa: E731
        for name in ("Bar „Datenfluss“", "datenfluss", "Bar 'Datenfluss' – Sektor 3", "Bar Datenfluss, Hinterzimmer", "Bar"):
            self.run_engine("at", "Safehouse")
            tick = st()["world_tick"]
            self.assertIn("NOW AT: Bar 'Datenfluss'", self.run_engine("at", name))
            self.assertEqual((st()["location"]["node"], st()["world_tick"]), ("datenfluss", tick + 2))
            self.assertEqual(self.run_engine("at", name), "")  # still there: no time, nothing to tell
        self.assertTrue(node("datenfluss")["visited"])
        self.assertFalse(node("markt")["discovered"])
        self.run_engine("at", "Gasse hinter der Bar")  # near the bar: only the name changes
        self.assertEqual((st()["location"]["name"], st()["location"]["node"]), ("Gasse hinter der Bar", "datenfluss"))
        self.run_engine("at", "Schwarzmarkt")  # the story found it
        self.assertEqual((st()["location"]["node"], node("markt")["discovered"]), ("markt", True))
        before = st()
        for junk in ("", " ", "<where the player is at the end of this scene>", "."):
            self.run_engine("at", junk)
        self.assertEqual(st(), before)
        self.run_engine("travel", "Safehouse")  # souls from before December 16
        self.assertEqual(st()["location"]["node"], "safehouse")
        self.assertIn("Discovered", self.run_engine("discover", "Ripperdoc"))
        self.assertEqual(st()["location"]["node"], "safehouse")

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
        with mock.patch.object(hud, "webui_running", return_value=False):
            ui, page = every_hud(self.st)[0], every_hud(self.st)[4]
        self.assertIn("--tab map", sent(ui)[hud.t("tab_map")])  # a button, not part of every answer
        self.assertIn("🛒 Kiosk 24/7 – Sektor 1", texts(page))
        self.assertEqual(len(next(kai_ui.each(page, "table"))["headers"]), 7)
        with mock.patch.object(hud, "webui_running", return_value=True):
            page = every_hud(self.st)[4]
        self.assertIn("/map.svg?v=", next(kai_ui.each(page, "image"))["url"])
        for p in (page, every_hud(self.st)[4]):  # only to look at: no way to slip out of a dangerous scene
            self.assertEqual(list(sent(p)), [hud.t("back_to_scene")])

    def test_list_of_places_begins_with_where_the_player_is(self):
        st = full_state()
        st["location"] = {"name": "Containerhafen – Sektor 7", "node": "hafen"}
        with mock.patch.object(hud, "webui_running", return_value=False):
            places = next(kai_ui.each(every_hud(st)[4], "list"))["items"]
        self.assertTrue(places[0]["value"].startswith("📍 Containerhafen"), places[0])

    def test_places_with_the_same_short_name_keep_their_sector(self):
        for n in self.st["map"]["nodes"]:
            if n["id"] == "datenfluss":
                n["name"] = "Kiosk 24/7 – Sektor 9"
        import engine
        self.assertLessEqual({"Kiosk 24/7 – Sektor 1", "Kiosk 24/7 – Sektor 9"}, set(engine.places(self.st)[0]))
        self.assertEqual(engine.find_node(self.st, "Kiosk 24/7 – Sektor 9")["id"], "datenfluss")
        self.assertIsNone(engine.find_node(self.st, "Kiosk 24/7"))  # which one? then it is only a name

    def test_lite_hud_badges_skill_totals_and_commands(self):
        st = lite_state()
        st["player"].update(xp=2, conditions=["digital markiert"])
        pages = every_hud(st)
        ui, page, sheet = pages[0], pages[2], pages[-1]
        self.assertEqual([b["value"] for b in kai_ui.each(ui, "badge")], ["HP 12/12", "Glück 3/3", "500 Cr", "XP 2", "Rüst 1"])
        self.assertIn("Zustände: digital markiert", texts(ui["children"][0]))  # visible in every tab
        rows = next(kai_ui.each(tab(sheet, "character"), "table"))["rows"]
        self.assertIn(["Hacken 2", "+5"], rows)  # TECH 2 + 2 + Cyberdeck 1
        self.assertIn("Körper +1", texts(sheet))
        self.assertEqual(sent(sheet)["Steigern (2 XP)"], "Responded with: run: python3 /root/rpg/hud.py --tab character --all, gm: " + hud.MENU)
        self.assertIn('run: python3 /root/rpg/engine.py upgrade "Shooting"; python3 /root/rpg/hud.py --tab character, gm: ' + hud.MENU,
                      sent(page)["Schießen → 2 (2 XP)"])
        self.assertNotIn("Hacken → 3", texts(page))  # costs 3
        self.assertIn('engine.py act --use "Stimpack"', sent(sheet)["Nutzen: Stimpack"])


class ProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from fastapi.testclient import TestClient
        import server
        import providers
        cls.server, cls.providers = server, providers
        cls.client = TestClient(server.app, base_url="http://127.0.0.1:8000")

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
        st = lite_state()
        st["player"].update(hp=99, credits="1.200 Cr")
        st["player"]["stats"]["REF"] = "2 (verbessert)"
        st["paused"] = "false"
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        fixed, msgs = self.sc.check()
        self.assertEqual((fixed["player"]["hp"], fixed["player"]["credits"]), (12, 1200))
        self.assertEqual(fixed["player"]["stats"]["REF"], 2)
        self.assertIs(fixed["paused"], False)
        self.assertTrue(msgs)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]["hp"], 12)
        self.assertEqual(len(self.sc._backups()), 1)
        self.sc.check()  # unchanged -> no extra backup
        self.assertEqual(len(self.sc._backups()), 1)

    def test_broken_file_restored_from_backup(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, lite_state())
        self.sc.check()
        with open(rpgpaths.STATE_PATH, "w") as f:
            f.write('{"player": {"hp": 3')
        st, msgs = self.sc.check()
        self.assertEqual(st["player"]["hp"], 12)
        self.assertIn("wiederhergestellt", msgs[0])  # German save

    def test_hud_never_breaks(self):
        with open(rpgpaths.STATE_PATH, "w") as f:
            f.write("{kaputt")
        out = subprocess.run([sys.executable, os.path.join(ROOT, "hud.py"), "--scene", "x"],
                             capture_output=True, text=True, env=dict(os.environ)).stdout
        self.assertIn("Save missing", texts(shown(out)))  # no save -> English
        with mock.patch.object(hud, "build_hud", side_effect=KeyError("boom")), \
                mock.patch("sys.stdout", io.StringIO()) as o:
            rpgpaths.save_json(rpgpaths.STATE_PATH, lite_state())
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

    def test_vn_cards_name_the_speaker(self):
        blocks = hud.vn_blocks(self.NARR)
        self.assertEqual([b["type"] for b in blocks], ["text", "quote", "quote", "quote", "text"])
        self.assertEqual(blocks[1]["source"], "Mira")

    def test_the_first_description_of_a_place_stays(self):
        st = red_state()
        hud.remember_look("rusty safehouse, bunk bed", st)
        hud.remember_look("something else", st)
        self.assertEqual(hud.location_item(st), {"kind": "location", "key": "loc:safehouse", "prompt": "rusty safehouse, bunk bed"})
        st["location"]["name"] = "Dach"  # a spot near it has no picture of its own
        self.assertEqual(hud.location_item(st)["key"], "loc:safehouse")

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
        cls.client = TestClient(server.app, base_url="http://127.0.0.1:8000")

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
            old = "/img/" + self.providers.image_id("portrait", "char:mira") + "?v=12345678"  # HUDs from before
            self.assertEqual(self.client.get(old).content, png)
        self.assertEqual(u1, u2)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1:], (512, 512))
        # new game: same subject, new picture -> new URL, so Kai's image cache can't show the old one
        shutil.rmtree(self.providers.IMAGE_DIR, ignore_errors=True)
        with mock.patch("time.strftime", return_value="2099-01-01T00:00:00"):
            u3 = self.client.post("/api/visuals", json={"items": items}).json()["urls"]["char:mira"]
        self.assertNotEqual(u1, u3)
        self.assertRegex(u1, r"/img/[0-9a-f]{7}$")  # the GM types it again in every HUD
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
        poll = html.split("async function checkNewScene")[1].split("async function watchScenes")[0]
        self.assertNotIn("loadData()", poll)
        self.assertNotIn("setInterval(checkNewScene", html)  # timers sleep in background tabs: the server answers instead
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

    def test_hud_survives_odd_location_and_map(self):
        st = lite_state()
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
        self.assertIn("Vex", texts(shown(o.getvalue())))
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
        for word in ("set_language", "engine.py language", "free_action", "create_character", "hud.py --create",
                     "engine.py create", "travel", "gm: story turn", "gm: menu", "run:", "put the chosen entry in for <inv_use>",
                     "act --pick", "MISSED TURN", "NOT DONE", "status", "check", "attack",
                     "damage", "heal", "luck", "credits", "item add", "equip", "quest add", "contact", "condition", "xp",
                     "upgrade", "discover", "toggle", "act --use", "turn.py", "ACTIONS:", "DO:", "LOG:",
                     "AT:", "PLACE:", "ALERT:", "GM NOTE", "--tab", "--all", "newgame"):
            self.assertIn(word, book)


class CharacterCreationTests(unittest.TestCase):
    FORM = ("Responded with: action: create_character, cc_name: Vex, cc_handle: Glitch, cc_gender: weiblich, "
            "cc_role: Netrunner – whatever the description says, cc_BODY: {body}, cc_REF: 1, cc_TECH: 2, "
            "cc_MIND: 1, cc_PRES: 0, cc_look: young woman, neon green braids, scar")

    def setUp(self):
        import engine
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
        sliders = [c for c in form["children"][2]["children"] if c["type"] == "slider"]
        self.assertEqual(len(sliders), 5)
        self.assertEqual(sum(x["value"] for x in sliders), 4)  # the start values are already valid
        self.assertEqual((sliders[0]["min"], sliders[0]["max"]), (-1, 3))

    def test_create_valid_character(self):
        out = self.run_engine("create", self.FORM.format(body=0))
        self.assertIn("CREATED", out)
        self.assertNotIn("adjusted", out)
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        p = st["player"]
        self.assertTrue(st["character_created"])
        self.assertFalse(st["paused"])
        self.assertEqual((p["name"], p["gender"], p["role"]), ("Vex", "female", "Netrunner"))
        self.assertEqual(p["stats"], {"BODY": 0, "REF": 1, "TECH": 2, "MIND": 1, "PRES": 0})
        self.assertEqual((p["hp"], p["max_hp"], p["luck"]), (10, 10, {"cur": 3, "max": 3}))  # 10 + 2 x BODY
        self.assertEqual(p["skills"]["Hacking"], 2)
        self.assertEqual(p["equipped"]["weapon"], "Leichte Pistole")
        self.assertEqual(st["ruleset"], "neon_ash_lite")
        self.assertEqual(p["look"], "young woman, neon green braids, scar")  # commas inside the value survive
        self.assertEqual(hud.load_visuals()["characters"]["vex"]["look"], p["look"])

    def test_wrong_sum_is_balanced_without_asking(self):
        out = self.run_engine("create", self.FORM.format(body=3))  # sum 7
        self.assertIn("CREATED", out)
        self.assertIn("adjusted to 4 points", out)
        stats = rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]["stats"]
        self.assertEqual(sum(stats.values()), 4)
        self.assertTrue(all(-1 <= v <= 3 for v in stats.values()))
        self.assertGreaterEqual(stats["BODY"], stats["REF"])  # priorities kept
        self.assertGreaterEqual(stats["REF"], stats["PRES"])

    def test_all_sliders_maxed(self):
        import engine
        stats = engine.balance_stats({k: 3 for k in engine.STATS})
        self.assertEqual(sum(stats.values()), 4)
        self.assertLessEqual(max(stats.values()) - min(stats.values()), 1)  # evenly spread

    def test_missing_name_keeps_draft_for_form(self):
        out = self.run_engine("create", self.FORM.format(body=0).replace("cc_name: Vex", "cc_name: "))
        self.assertIn("Name fehlt", out)
        self.assertFalse(rpgpaths.load_json(rpgpaths.STATE_PATH)["character_created"])
        form = json.dumps(hud.creation_form(), ensure_ascii=False)
        self.assertIn("Name fehlt", form)
        self.assertIn('"value": "Glitch"', form)

    def test_buttons_send_their_command_and_the_kind_of_turn(self):
        read = lambda b: kai_ui.read(json.loads(hud.dump(b)))  # noqa: E731
        self.assertEqual(kai_ui.pressed(read(hud.act_button("Tür hacken"))),
                         'Responded with: run: python3 /root/rpg/engine.py act "Tür hacken", gm: ' + hud.STORY)
        self.assertEqual(kai_ui.pressed(read(hud.menu_button("X", "inventory", 'x "y"'))),
                         'Responded with: run: x "y"; python3 /root/rpg/hud.py --tab inventory, gm: ' + hud.MENU)
        ui = kai_ui.read(json.loads(hud.dump(hud.creation_form())))
        for want in ("action: create_character", "engine.py create <<'EOF'", "cc_name: Vex"):
            self.assertIn(want, sent(ui, cc_name="Vex")["Charakter erstellen"])


class LanguageTests(unittest.TestCase):
    """Game language: packs, language picker, English world, legacy German saves, voices."""

    def setUp(self):
        import engine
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
        used |= {"stat_" + k for k in self.engine.STATS} | {"stat_" + k + "_hint" for k in self.engine.STATS}
        used |= {"skill_" + k for k in self.engine.load_skills()}
        used = {k for k in used if not k.endswith("_")}  # t("stat_" + k): prefixes, covered above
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
        picker = sent(kai_ui.read(json.loads(hud.dump(hud.creation_form()))), lang_other="Englisch")
        self.assertEqual(picker["Deutsch"], "Responded with: run: python3 /root/rpg/engine.py language de, gm: " + hud.MENU)
        out = self.run_engine("language", next(m for m in picker.values() if "set_language" in m))
        self.assertIn("LANGUAGE: English", out)
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        self.assertEqual(st["language"], "en")
        self.assertIn("Sector 1", st["location"]["name"])
        with open(rpgpaths.RULES_PATH, encoding="utf-8") as f:
            self.assertIn("Rules", f.read())
        form = hud.creation_form()
        errors = []
        walk(form, errors)
        self.assertEqual(errors, [])
        dumped = json.dumps(form, ensure_ascii=False)
        self.assertIn('"options": ["male", "female"]', dumped)
        self.assertIn("Netrunner – ", dumped)
        out = self.run_engine("create", CharacterCreationTests.FORM.format(body=0).replace("weiblich", "female"))
        self.assertIn("CREATED", out)
        p = rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]
        self.assertIn("Perception", p["skills"])
        self.assertEqual(p["inventory"][1]["name"], "Light pistol")
        self.assertIn("CHECK Perception (MIND +1, skill 1)", self.run_engine("check", "Wahrnehmung", "13"))
        ui = json.dumps(every_hud(rpgpaths.load_json(rpgpaths.STATE_PATH), scene="x"), ensure_ascii=False)
        for german in ("Aktion", "Rucksack", "Reisen", "Glück", "Ausrüsten", "Standort", "Fertigkeit"):
            self.assertNotIn(german, ui)
        self.assertIn("⚙️ Settings", ui)
        self.assertIn("engine.py language de", ui)  # switch language from the settings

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
        es["tick"] = "ticks"  # placeholder lost -> this key falls back to English
        rpgpaths.save_json(tmp, es)
        with mock.patch("sys.stdout", io.StringIO()) as o:
            self.assertEqual(self.i18n.install("es", tmp), 0)
        self.assertIn("tick", o.getvalue())
        self.assertEqual(self.i18n.t("do_it", "es"), "ES Do it")
        self.assertEqual(self.i18n.t("tick", "es", n=2), self.i18n.t("tick", "en", n=2))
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
        for sid, info in skills.items():
            self.assertIn(info["stat"], self.engine.STATS)
            self.assertEqual(self.engine.resolve(info["de"]), ("skill", sid))
        for role, pack in self.engine.load_roles().items():
            self.assertEqual(len(pack["desc"]), 2, role)
            for g in pack["gear"]:
                self.assertIn(g["kind"], ("weapon", "armor", "consumable", "tool", "vehicle", "gear"), role)
                if g["kind"] == "weapon":
                    self.assertIn(g["skill"], skills, role)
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
        action = tab(shown(out), "action")
        self.assertEqual(action[0]["value"], "Narrator: Rain.")
        self.assertEqual(action[1], {"type": "quote", "text": '"Late."', "source": "Mira"})
        self.assertNotIn("|f|", out)  # voice control parts never visible
        self.assertEqual(err, "")

    def test_missing_and_stale_scene_warn_the_gm(self):
        _, err = self.run_hud("--scene", "x")
        self.assertIn("GM NOTE: no new scene", err)
        self.run_hud("--scene", "x", "--narration", "[Narrator]: One.")
        first = rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["id"]
        out, err = self.run_hud("--scene", "x", "--narration", "[Narrator]: One.")
        self.assertIn("same scene text as before", err)
        self.assertNotIn("not voiced again", out)  # only a note to the GM, the HUD stays clean
        self.assertEqual(rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["id"], first)  # not re-sent to the WebUI
        _, err = self.run_hud("--scene", "x", "--narration", "[Narrator]: Two.")
        self.assertEqual(err, "")


class MapVersionTests(unittest.TestCase):
    def test_map_url_changes_with_names_and_language(self):
        import mapview
        en, de = red_state("en"), red_state("de")
        for st in (en, de):
            st["character_created"] = True
        self.assertNotEqual(mapview.version(en), mapview.version(de))  # Kai must not show the cached English map


class ButtonContractTests(unittest.TestCase):
    """Nothing but the message of a button is certain to be read: the soul is pasted by hand and may be an old one,
    and a chat that Kai loads again has lost the commands that ran before."""

    def test_every_button_says_by_itself_what_to_do(self):
        st, busy = full_state(), full_state()
        st["player"]["inventory"] = st["player"]["inventory"][:1]
        busy["player"]["inventory"] = [{"name": f"Trank {i}", "type": "consumable", "qty": 1} for i in range(9)]
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
        pages = [kai_ui.read(json.loads(hud.dump(x))) for x in (hud.language_picker(), hud.creation_form())]
        for s in (st, busy):
            rpgpaths.save_json(rpgpaths.STATE_PATH, s)
            pages += every_hud(s, scene="x", actions=[{"label": "Fliehen"}, "Warten"])
        seen = set()
        for msg in [m for page in pages for m in sent(page).values()]:
            run, gm = re.fullmatch(r"Responded with: (?:run: (.*?)|action: \w+), gm: (.*)", msg, re.S).groups()
            self.assertRegex(gm, r"run it|run engine\.py \w+ <<'EOF'", msg)
            self.assertRegex(gm, "answer ONLY with the kai-ui block (it|turn.py) prints", msg)
            if run and "engine.py act" in run:
                self.assertIn("story turn: ", gm)
                self.assertIn("do the steps it prints, answer ONLY with the kai-ui block turn.py prints, never your own", gm)
            elif run:
                self.assertIn("menu, no story turn: ", gm)
            seen.add(re.sub(r'"[^<].*', "", (run or gm).split("; ")[0]).strip())
        for want in ("act", "act --pick", "act --use", 'act --use "<inv_use>"'):
            self.assertIn("python3 /root/rpg/engine.py " + want, seen)

    @staticmethod
    def steps():
        import engine
        return engine.next_steps()

    def test_soul_explains_what_buttons_send(self):
        with open(os.path.join(ROOT, "prompts", "soul.txt"), encoding="utf-8") as f:
            soul = f.read()
        for text in (soul.lower(), self.steps().lower()):  # Kai has no switch for it, and the pasted soul may be an old one
            self.assertIn("no thinking / reasoning", text)
            self.assertIn("complete and tested", text)
        for want in ("Responded with: run: …, gm: …", "`run:` is the exact command to run first", "`menu` = no story turn",
                     "engine.py act", "ONLY the kai-ui block turn.py printed, unchanged"):
            self.assertIn(want, soul)


class ExistingCharacterTests(unittest.TestCase):
    def test_create_never_shows_the_form_for_a_running_game(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state("de") | {"character_created": True})
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            hud.main(["--create"])
        self.assertNotIn("cc_name", out.getvalue())
        self.assertIn("Ausführen", sent(shown(out.getvalue())))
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


class TurnScriptTests(unittest.TestCase):
    SCENE = ('[Narrator]: Regen trommelt.\n[Mira|f|ruhig]: "Du bist spät."\n[Narrator]: Sie schiebt einen Chip rüber.\n'
             'ACTIONS: Chip nehmen | Nach dem Job fragen | Gehen\nLOG: Mira bietet einen Job an.\n'
             "AT: Bar 'Datenfluss'\nLOOK: Mira=young woman, silver undercut\nPLACE: smoky bar, neon signs\n")

    def setUp(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, lite_state())
        for f in (rpgpaths.SCENE_FILE, rpgpaths.LOG_PATH, hud.VISUALS_PATH, rpgpaths.LATEST_SCENE_PATH, rpgpaths.OPEN_TURN_PATH):
            if os.path.exists(f):
                os.remove(f)

    def run_turn(self, text):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "turn.py")], input=text,
                           capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_one_command_does_scene_log_looks_and_hud(self):
        r = self.run_turn(self.SCENE)
        ui = shown(r.stdout)
        for want in ("Erzähler: Regen trommelt.", "Du bist spät.", "Chip nehmen"):
            self.assertIn(want, texts(ui))
        self.assertEqual(sent(ui)["Nach dem Job fragen"],
                         'Responded with: run: python3 /root/rpg/engine.py act --pick "Nach dem Job fragen", gm: ' + hud.STORY)
        for never in ("ACTIONS:", "LOG:", "LOOK:", "\nAT:", "silver undercut", "|f|", "[Narrator]"):
            self.assertNotIn(never, r.stdout)
        with open(rpgpaths.SCENE_FILE, encoding="utf-8") as f:
            scene = f.read()
        self.assertIn("[Mira|f|ruhig]", scene)  # voices for the WebUI
        self.assertNotIn("ACTIONS", scene)
        with open(rpgpaths.LOG_PATH, encoding="utf-8") as f:
            self.assertIn("Mira bietet einen Job an.", f.read())
        self.assertEqual(hud.load_visuals()["locations"], {"datenfluss": {"look": "smoky bar, neon signs"}})

    def test_parse_is_case_insensitive_and_caps_actions(self):
        import turn
        scene, opts = turn.parse("Text\nactions: a | b | c | d | e\nalert: T|M|success")
        self.assertEqual(scene, "Text")
        args = turn.build_args(scene, opts)
        self.assertEqual(len(json.loads(args[args.index("--actions") + 1])), 4)
        self.assertIn("--alert=T|M|success", args)

    DO = ('[Narrator]: Eine Klinge blitzt.\nDO: damage 3 --ap | credits -50 | quest add „Finde V“ "vor Sonnenaufgang" | '
          'contact "V" "Kurierin" | condition add digital markiert | item add Keycard gold\nLOG: V ist weg.')

    def player(self):
        return rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]

    def test_do_line_books_the_changes_before_the_hud(self):
        ui = texts(shown(self.run_turn(self.DO).stdout))
        st, p = rpgpaths.load_json(rpgpaths.STATE_PATH), self.player()
        self.assertEqual((p["hp"], p["credits"], p["conditions"]), (9, 450, ["digital markiert"]))
        self.assertEqual([(q["title"], q["notes"]) for q in st["quests"]], [("Finde V", "vor Sonnenaufgang")])
        self.assertEqual(p["inventory"][-1]["name"], "Keycard gold")
        for want in ("HP 9/12", "450 Cr", "Finde V", "V: Kurierin", "Zustände: digital markiert"):
            self.assertIn(want, ui)

    def test_the_same_turn_twice_books_nothing_twice(self):
        self.run_turn(self.DO)
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        scene = rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)
        self.assertIn("already done", self.run_turn(self.DO).stdout)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH), st)
        self.assertEqual(rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH), scene)  # the WebUI voices nothing again
        self.run_turn(self.DO.replace("blitzt", "blitzt auf"))  # the GM only corrects its text
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH), st)
        self.assertNotEqual(rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["id"], scene["id"])
        with open(rpgpaths.LOG_PATH, encoding="utf-8") as f:
            self.assertEqual(f.read().count("V ist weg."), 1)

    def test_a_change_made_by_command_is_not_booked_again(self):
        command = lambda: subprocess.run([sys.executable, os.path.join(ROOT, "engine.py"), "credits", "-50"],  # noqa: E731
                                         capture_output=True, env=dict(os.environ))
        self.run_turn("[Narrator]: Der Wirt schiebt dir ein Glas hin.")
        command()  # the GM forgot it in the scene, then shows the HUD again with the new number
        self.run_turn("[Narrator]: Der Wirt schiebt dir ein Glas hin.\nDO: credits -50")
        self.assertEqual(self.player()["credits"], 450)
        for act in (False, True):  # with and without the first step of a turn
            if act:
                subprocess.run([sys.executable, os.path.join(ROOT, "engine.py"), "act", "Trinken"], capture_output=True, env=dict(os.environ))
            command()
            self.run_turn(f"[Narrator]: Runde {act}. Noch eins, sagt jemand hinter dir und lacht.\nDO: credits -50")
            self.assertEqual(self.player()["credits"], 350 if act else 400)

    def test_a_new_scene_without_act_books_its_own_changes(self):
        self.run_turn("[Narrator]: Der erste Schuss trifft dich an der Schulter.\nDO: damage 3 --ap\nLOG: Kampf.")
        self.run_turn("[Narrator]: Noch im Fallen siehst du das Messer, zu spät.\nDO: damage 3 --ap\nLOG: Kampf.")
        self.assertEqual(self.player()["hp"], 6)
        with open(rpgpaths.LOG_PATH, encoding="utf-8") as f:
            self.assertEqual(f.read().count("Kampf."), 2)

    def test_two_equal_changes_in_one_line_count_twice(self):
        for _ in range(2):  # the second call is only a repetition
            self.run_turn("[Narrator]: Zwei Treffer.\nDO: damage 3 --ap | damage 3 --ap")
            self.assertEqual(self.player()["hp"], 6)

    def test_a_wound_removed_and_added_in_one_line_survives_a_repetition(self):
        for _ in range(2):  # "remove" changes nothing the first time, the second time it would undo "add"
            self.run_turn("[Narrator]: Der Verband reißt.\nDO: condition remove verletzt | condition add verletzt")
            self.assertEqual(self.player()["conditions"], ["verletzt"])

    def test_a_refused_change_can_be_corrected_with_the_same_scene(self):
        r = self.run_turn("[Narrator]: Klinge.\nDO: damage viel | xp 1 | hp -2 | dance | condition")
        for want in ("DO failed 'damage viel'", "DO skipped 'dance'", "DO failed 'condition': something is missing"):
            self.assertIn(want, r.stdout)
        self.assertEqual((self.player()["hp"], self.player()["xp"]), (10, 1))
        self.run_turn("[Narrator]: Klinge.\nDO: damage 3 | xp 1 | hp -2")
        self.assertEqual((self.player()["hp"], self.player()["xp"]), (8, 1))  # 3 - armor 1

    def test_what_cannot_be_paid_is_not_handed_over(self):
        buy = ("[Narrator]: Der Händler schiebt dir das Gewehr hin.\nDO: item add Sturmgewehr | credits -800 | xp 1\n"
               "LOG: Gewehr gekauft.")
        had = self.player()["inventory"]
        for _ in range(2):  # the second call is refused as well and not "already done"
            r = self.run_turn(buy)
            for want in ("NOT ENOUGH CREDITS", "DO skipped 'item add sturmgewehr': not paid"):
                self.assertIn(want, r.stdout)
            self.assertIn("Du hast nur 500 Cr", texts(shown(r.stdout)))  # the text tells of a purchase: the player must know
            p = self.player()
            self.assertEqual((p["credits"], p["inventory"], p["xp"]), (500, had, 1))
        with open(rpgpaths.LOG_PATH, encoding="utf-8") as f:
            self.assertEqual(f.read().count("Du hast nur 500 Cr"), 1)  # and so must the GM of the next turn
        r = self.run_turn(buy.replace("-800", "-400"))  # a lower price for the same scene
        p = self.player()
        self.assertEqual((p["credits"], p["inventory"][-1]["name"], p["xp"]), (100, "Sturmgewehr", 1))
        self.assertNotIn("Du hast nur", texts(shown(r.stdout)))

    def test_a_refused_payment_is_not_remembered_as_done(self):
        engine_py = lambda *a: subprocess.run([sys.executable, os.path.join(ROOT, "engine.py"), *a],  # noqa: E731
                                              capture_output=True, env=dict(os.environ))
        engine_py("act", "Zahlen")
        engine_py("credits", "-800")
        for left in (100, 100):  # first earned, then spent; the second call is only a repetition
            self.run_turn("[Narrator]: Zahltag.\nDO: credits +400 | credits -800")
            self.assertEqual(self.player()["credits"], left)

    def test_do_lines_as_models_write_them(self):
        import engine
        import turn
        for line, want in (
                ("damage 1d6 | credits -50", [["damage", "1d6"], ["credits", "-50"]]),
                ('quest add "A | B; C" "x"; xp 1', [["quest", "add", "A | B; C", "x"], ["xp", "1"]]),
                ("quest add „Finde V“ «bald»", [["quest", "add", "Finde V", "bald"]]),
                ("contact \"V\" \"it's bad\"", [["contact", "V", "it's bad"]]),
                ("item add 'Data chip' | item add Dex's knife", [["item", "add", "Data chip"], ["item", "add", "Dex's", "knife"]]),
                ("`python3 /root/rpg/engine.py damage 2`", [["damage", "2"]]), ("Damage: 2", [["damage", "2"]]),
                ('item add "Key', [["item", "add", "Key"]]), ("<what this scene changes>", []), ("Nichts", []), ("", [])):
            self.assertEqual(engine.parse_do(line), want, line)
        for block in ("DO: xp 1 | heal 2", "**DO:** xp 1 | heal 2", "DO:\n- xp 1\n- heal 2", "CHANGES: xp 1 | heal 2"):
            scene, opts = turn.parse(f"[Narrator]: Rain.\n{block}\nLOG: x")
            self.assertEqual((scene, engine.parse_do(" | ".join(opts["DO"]))), ("[Narrator]: Rain.", [["xp", "1"], ["heal", "2"]]), block)

    def test_values_starting_with_a_dash_cost_no_turn(self):
        ui = texts(shown(self.run_turn("[Narrator]: Au.\nALERT: -3HP|Treffer|error\nLOOK: -Mira=woman\nPLACE: -dark").stdout))
        self.assertIn("Treffer", ui)
        self.assertIn("Au.", ui)

    def test_soul_and_heartbeat_describe_the_lite_flow(self):
        with open(os.path.join(ROOT, "prompts", "soul.txt"), encoding="utf-8") as f:
            soul = f.read()
        with open(os.path.join(ROOT, "prompts", "heartbeat.md"), encoding="utf-8") as f:
            beat = f.read()
        self.assertLessEqual(len(soul), 2900)
        self.assertLessEqual(len(beat), 1000)
        for want in ("turn.py", "engine.py act", "check", "never edit state.json", "ACTIONS:", "LOG:"):
            self.assertIn(want, soul)
        self.assertNotIn("hud.py --narration", soul)


class NoCharacterTests(unittest.TestCase):
    """2026-12-15: the GM made up its own form, `create` failed and the game ran on with an all-zero sheet."""

    def setUp(self):
        import engine
        self.engine = engine
        for f in (rpgpaths.LOG_PATH, rpgpaths.LATEST_SCENE_PATH, engine.DRAFT_PATH, hud.VISUALS_PATH):
            if os.path.exists(f):
                os.remove(f)
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state("de"))

    def run_engine(self, *args):
        with mock.patch("sys.stdout", io.StringIO()) as o:
            self.engine.main(list(args))
        return o.getvalue()

    def test_turn_without_character_shows_the_form_and_stores_nothing(self):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "turn.py")], input=TurnScriptTests.SCENE,
                           capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("NO character yet", r.stderr)
        for want in ("cc_name", "cc_BODY", "cc_look"):
            self.assertIn(want, r.stdout)
        self.assertNotIn("Regen trommelt", r.stdout)
        self.assertFalse(os.path.exists(rpgpaths.LATEST_SCENE_PATH))
        self.assertFalse(os.path.exists(rpgpaths.LOG_PATH))

    def test_every_setup_step_prints_the_next_screen(self):
        self.assertIn("lang_other", self.run_engine("newgame"))
        picker = shown(self.run_engine("newgame"))
        msg = sent(picker, lang_other="Deutsch")["Use this language"]  # the player presses, the GM passes the whole message on
        form = shown(self.run_engine("language", msg))
        out = self.run_engine("create", sent(form, **dict(x.split(": ", 1) for x in re.split(
            r", (?=cc_)", CharacterCreationTests.FORM.format(body=0))[1:]))["Charakter erstellen"])
        self.assertIn("CREATED: Vex", out)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]["stats"]["TECH"], 2)

    def test_made_up_form_is_refused_but_prefills_the_real_one(self):
        for raw in ("Responded with: name: Godis, gender: m, role: Netrunner, look: dark hair, black coat",
                    '{"name": "Godis", "gender": "m", "role": "Netrunner", "look": "dark hair, black coat"}'):
            out = self.run_engine("create", raw)
            self.assertIn("NOT CREATED", out)
            self.assertFalse(rpgpaths.load_json(rpgpaths.STATE_PATH)["character_created"])
            form = json.dumps(hud.creation_form(), ensure_ascii=False)
            self.assertIn('"value": "Godis"', form)
            self.assertIn('"value": "dark hair, black coat"', form)
            self.assertIn('"selected": "männlich"', form)
            self.assertIn('"selected": "Netrunner', form)

    def test_create_without_language_gets_the_picker(self):
        st = red_state("de")
        del st["language"]
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        out = self.run_engine("create", CharacterCreationTests.FORM.format(body=0))
        self.assertIn("NOT CREATED", out)
        self.assertIn("lang_other", out)


class PlayerVoiceTests(unittest.TestCase):
    def setUp(self):
        import server
        self.server = server
        if os.path.exists(rpgpaths.CHARACTERS_PATH):
            os.remove(rpgpaths.CHARACTERS_PATH)

    tearDown = setUp

    def voice_gender(self, key, sett, hint=""):
        s = self.server
        chars = s.load_characters()
        rec = s.resolve_character(key, key, hint, None, sett, chars)
        vid = s.assign_voice(key, rec["gender"], "elevenlabs", sett, chars)
        return {v["voice_id"]: v["gender"] for v in s.ELEVENLABS_FALLBACK_VOICES}.get(
            vid, s.ELEVENLABS_LEGACY_GENDERS.get(vid))

    def test_saved_female_default_never_voices_the_male_player(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, lite_state() | {"character_created": False})
        old = {"elevenlabs_voices": {"godis": "AZnzlk1XvdvUeBnXmlld"}}  # as saved by earlier versions
        self.assertEqual(self.voice_gender("godis", old, "m"), "male")
        self.assertEqual(self.voice_gender("godis", {"elevenlabs_voices": self.server.DEFAULT_SETTINGS["elevenlabs_voices"]}), "male")

    def test_first_name_tag_is_the_player_too(self):
        st = lite_state()
        st["player"].update(name="Johnny Silver", handle="", gender="male")
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        self.assertEqual(self.voice_gender("johnny", {}), "male")
        self.assertEqual(self.voice_gender("johnny_silver", {}, "f"), "male")

    def test_player_gender_comes_from_the_form(self):
        for gender in ("male", "female"):
            for name in ("Vex", "Godis"):
                st = lite_state()
                st["player"].update(name=name, gender=gender)
                rpgpaths.save_json(rpgpaths.STATE_PATH, st)
                self.assertEqual(self.voice_gender(name.lower(), {}, "f" if gender == "male" else "m"), gender)


class KaiShellTests(unittest.TestCase):
    """Kai runs commands in a persistent bash whose stdin stays open: nothing may wait for input there."""

    def run_open_stdin(self, *cmd):
        p = subprocess.Popen([sys.executable, os.path.join(ROOT, cmd[0]), *cmd[1:]], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=dict(os.environ))
        try:
            p.wait(timeout=10)  # stdin is never closed, like in Kai
            return p.stdout.read()
        finally:
            p.kill()
            p.stdin.close()
            p.stdout.close()

    def test_no_command_hangs_without_input(self):
        for cmd in (["engine.py", "newgame"], ["engine.py", "language"], ["engine.py", "create"], ["turn.py"],
                    ["hud.py", "--narration-file", "-"], ["engine.py", "status"], ["hud.py", "--create"]):
            rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
            self.assertTrue(self.run_open_stdin(*cmd), cmd)

    def test_repeated_newgame_archives_only_once(self):
        archive = os.path.join(SAVE, "archive")
        shutil.rmtree(archive, ignore_errors=True)
        rpgpaths.save_json(rpgpaths.STATE_PATH, lite_state())
        self.run_open_stdin("engine.py", "newgame")
        self.assertEqual(len(os.listdir(archive)), 1)
        self.assertIn("lang_other", self.run_open_stdin("engine.py", "newgame"))
        self.assertEqual(len(os.listdir(archive)), 1)

    def test_two_new_games_in_one_second_keep_both_archives(self):
        import engine
        archive = os.path.join(SAVE, "archive")
        shutil.rmtree(archive, ignore_errors=True)
        for _ in range(3):
            rpgpaths.save_json(rpgpaths.STATE_PATH, lite_state())
            os.makedirs(os.path.join(SAVE, "images"), exist_ok=True)
            with mock.patch("time.strftime", return_value="20261215-120000"), mock.patch("sys.stdout", io.StringIO()):
                engine.main(["newgame"])
        self.assertEqual(len(os.listdir(archive)), 3)


class ReviewRound2Tests(unittest.TestCase):
    """Full review 2026-12-15: lost games, wrong numbers, sloppy scene formats, other scripts."""

    def setUp(self):
        import engine
        self.engine = engine
        for f in (engine.DRAFT_PATH, rpgpaths.LATEST_SCENE_PATH):
            if os.path.exists(f):
                os.remove(f)
        shutil.rmtree(os.path.join(SAVE, "backups"), ignore_errors=True)
        rpgpaths.save_json(rpgpaths.STATE_PATH, lite_state())

    def run_engine(self, *args):
        with mock.patch("sys.stdout", io.StringIO()) as o, mock.patch("sys.stderr", io.StringIO()):
            self.engine.main(list(args))
        return o.getvalue()

    def run_hud(self, *args):
        with mock.patch("sys.stdout", io.StringIO()) as o, mock.patch("sys.stderr", io.StringIO()):
            hud.main(list(args))
        return o.getvalue()

    def st(self):
        return rpgpaths.load_json(rpgpaths.STATE_PATH)

    # --- a running game is never lost
    def test_language_switch_keeps_saves_without_the_flag(self):
        st = lite_state()
        del st["character_created"]
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        self.run_engine("language", "en")
        self.assertEqual((self.st()["player"]["name"], self.st()["language"]), ("Vex", "en"))

    def test_language_switch_in_game_prints_a_hud(self):
        out = self.run_engine("language", "en")
        self.assertIn("```kai-ui", out)
        self.assertNotIn("cc_name", out)

    def test_create_never_replaces_a_running_game(self):
        out = self.run_engine("create", CharacterCreationTests.FORM.format(body=0).replace("Vex", "Other"))
        self.assertIn("already exists", out)
        self.assertEqual(self.st()["player"]["credits"], 500)

    def test_gutted_or_damaged_save_comes_back_from_the_backup(self):
        import savecheck
        savecheck.check()
        for broken in (b'{"language": "en"}', b'{"player": {"name": "V', b'{"player": {"name": "J\xfcrg"}}'):
            for action in (lambda: self.run_hud("--scene", "x"), lambda: self.run_engine("language", "de"),
                           lambda: self.run_engine("status")):
                with open(rpgpaths.STATE_PATH, "wb") as f:
                    f.write(broken)
                action()
                self.run_hud("--scene", "x")
                self.assertEqual(self.st()["player"]["name"], "Vex", broken)

    def test_lost_game_without_backup_is_explained(self):
        with open(rpgpaths.LOG_PATH, "w", encoding="utf-8") as f:
            f.write("my story")
        rpgpaths.save_json(rpgpaths.STATE_PATH, {"language": "en"})
        self.assertIn("backups/broken-", self.run_hud("--scene", "x"))
        with open(rpgpaths.LOG_PATH, encoding="utf-8") as f:
            self.assertEqual(f.read(), "my story")

    def test_custom_world_survives_the_language_choice(self):
        self.run_engine("newgame", "empty_world")
        st = self.st() | {"campaign": "My World"}
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        self.run_engine("language", "de")
        self.assertEqual((self.st()["campaign"], self.st()["language"]), ("My World", "de"))
        self.run_engine("newgame", "empty_world")
        self.run_engine("language", "de")
        self.assertEqual(self.st()["campaign"], "World Name")

    # --- numbers
    def test_numbers(self):
        for raw, want in (("-50.00", -50), ("2.0", 2), ("1.200 Cr", 1200), ("1,200", 1200), ("−50", -50), ("DV13", 13)):
            self.assertEqual(self.engine._int(raw), want, raw)
        import savecheck
        self.assertEqual((savecheck._num("1,200 Cr"), savecheck._num("5,5")), (1200, 5.5))

    def test_dice(self):
        self.assertEqual(self.engine.parse_dice("2W6+1d4+2"), ([(2, 6), (1, 4)], 2))
        self.assertEqual(self.engine.parse_dice("3d6 fire"), ([(3, 6)], 0))
        before = self.st()
        for args in (("damage", "much"), ("roll", "1d0"), ("roll", "99999999d6"), ("heal", "-5"),
                     ("item", "add", "Gun", "--damage", "lots")):
            self.assertIn("INVALID DICE", self.run_engine(*args))
        for args in (("credits", "abc"), ("xp", "-5"), ("xp", "abc"), ("item", "remove", "Stimpack", "99")):
            self.assertIn("Nothing changed", self.run_engine(*args))
        self.assertEqual(self.st(), before)

    def test_signed_number_is_a_modifier(self):
        out = self.run_engine("check", "Hacking", "+2")
        self.assertIn("mod +2", out)
        self.assertNotIn("vs DV 2", out)
        out = self.run_engine("check", "Hacking", "-1", "DV13")
        self.assertIn("mod -1", out)

    def test_balance_always_spends_all_points(self):
        import itertools
        for combo in itertools.product((-1, 0, 3), repeat=5):
            got = self.engine.balance_stats(dict(zip(self.engine.STATS, combo)))
            self.assertEqual(sum(got.values()), 4, combo)
            self.assertTrue(all(-1 <= v <= 3 for v in got.values()))

    def test_item_quantity_and_melee(self):
        st = self.st()
        st["player"]["hp"] = 1
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        with mock.patch("random.randint", return_value=2):
            self.run_engine("item", "use", "Stimpack", "2")
        self.assertEqual(self.st()["player"]["hp"], 5)
        self.assertNotIn("Stimpack", [i["name"] for i in self.st()["player"]["inventory"]])
        self.assertIn("rolls Melee", self.run_engine("item", "add", "Katana", "--damage", "2d6"))
        self.assertIn("rolls Shooting", self.run_engine("item", "add", "Combat rifle", "--damage", "2d6"))
        self.assertIn("rolls Melee", self.run_engine("item", "add", "Stab", "--damage", "1d6", "--skill", "Nahkampf"))

    def test_a_trip_moves_the_clock(self):
        self.run_engine("at", "datenfluss")
        self.assertEqual(self.st()["world_time"], "2089-11-14 09:00")
        st = {"world_time": "Day 1, 23:30", "world_tick": 0}
        self.engine.advance(st, 2)
        self.assertEqual(st["world_time"], "Day 2, 00:30")
        st = self.st()
        st["location"] = {"name": "road", "node": None, "between": ["datenfluss", "markt"]}  # interrupted trip of an old save
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        self.run_engine("at", "markt")
        self.assertEqual(self.st()["location"]["node"], "markt")

    # --- form, buttons, map
    def test_form_needs_five_numbers(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
        out = self.run_engine("create", "name: Godis, gender: m, role: Netrunner, body: slim, ref: 1, tech: 1, mind: 1, pres: 0")
        self.assertIn("NOT CREATED", out)

    def test_shell_characters_survive(self):
        rpgpaths.save_json(rpgpaths.STATE_PATH, red_state())
        raw = CharacterCreationTests.FORM.format(body=0).replace("Glitch", '$hade `x` "Q"')
        r = subprocess.run([sys.executable, os.path.join(ROOT, "engine.py"), "create"], input=raw,
                           capture_output=True, text=True, env=dict(os.environ))
        self.assertIn("CREATED", r.stdout)
        self.assertEqual(self.st()["player"]["handle"], '$hade `x` "Q"')
        import shlex
        for name in ('Deck "Nova"', "$5 chip", "it's", "Heavy pistol"):
            st = lite_state()
            st["player"]["inventory"] = [{"name": name, "type": "weapon"}, {"name": name + "x", "type": "consumable"}]
            page = sent(every_hud(st)[-1])
            run = re.search(r"run: (.*); python3 /root/rpg/hud.py --tab inventory, gm: menu", page["Ausrüsten: " + name])[1]
            self.assertEqual(shlex.split(run)[1:], ["/root/rpg/engine.py", "equip", name])
            run = re.search(r"run: (.*), gm: story turn", page[f"Nutzen: {name}x"])[1]
            self.assertEqual(shlex.split(run)[1:], ["/root/rpg/engine.py", "act", "--use", name + "x"])

    def test_incomplete_map_place_is_repaired(self):
        st = self.st()
        st["map"]["nodes"].append({"id": "x1", "discovered": True, "x": "12"})
        st["map"]["edges"].append(["kiosk", "x1"])
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        out = self.run_hud("--scene", "x")
        with mock.patch.object(hud, "webui_running", return_value=False):
            page = self.run_hud("--tab", "map")
        self.assertIn("x1", texts(shown(page)))
        for never in ("Notfall-HUD", i18n.t("tab_error", err="")[:20]):
            self.assertNotIn(never, out + page)

    def test_map_version_knows_where_the_player_is(self):
        import mapview
        a, b = self.st(), self.st()
        a["location"], b["location"] = {"name": "r", "node": "kiosk"}, {"name": "r", "node": "datenfluss"}
        self.assertNotEqual(mapview.version(a), mapview.version(b))

    # --- scene formats and scripts
    def test_sloppy_actions_never_end_up_in_the_story(self):
        import turn
        for block in ("**ACTIONS:** Fight | Run", "- ACTIONS: Fight | Run", "AKTIONEN: Fight | Run",
                      "ACTIONS:\n1. Fight\n2. Run", "**ACTIONS:**\n\n- **Fight**\n- Run", "ACTIONS:\nFight | Run"):
            scene, opts = turn.parse(f"[Narrator]: Rain.\n{block}\nLOG: x")
            self.assertEqual(scene, "[Narrator]: Rain.", block)
            acts = json.loads(turn.build_args(scene, opts)[3])
            self.assertEqual([a["label"] for a in acts], ["Fight", "Run"], block)

    def test_fenced_scene_is_kept_and_copied_hud_dropped(self):
        self.assertEqual(scene_tags.parse_segments("```\n[Narrator]: Rain.\n```"), [("Narrator", "Rain.")])
        self.assertEqual(scene_tags.parse_segments('```kai-ui\n{"a": 1}\n```\n[Narrator]: Rain.'), [("Narrator", "Rain.")])

    def test_quote_over_two_lines_stays_with_the_speaker(self):
        for a, b in (('"', '"'), ("„", "“"), ("“", "”"), ("»", "«")):
            self.assertEqual(scene_tags.parse_segments(f"[Mira]: {a}Sit.\nWe talk.{b}\nShe nods."),
                             [("Mira", f"{a}Sit.\nWe talk.{b}"), ("Narrator", "She nods.")])
        self.assertEqual(scene_tags.parse_segments('[Mira]: "Sit.\nShe nods.')[1][0], "Narrator")  # never closed

    def test_other_scripts_keep_people_and_buttons_apart(self):
        import server
        import turn
        self.assertNotEqual(hud.subject_key("Михаил"), hud.subject_key("Анна"))
        self.assertNotEqual(server.speaker_key_from_name("Михаил"), server.speaker_key_from_name("Анна"))
        self.assertNotEqual(turn.slug("Атаковать"), turn.slug("Бежать"))
        self.assertIn('engine.py act --pick "Бежать"', sent(every_hud(self.st(), scene="x", actions=[{"label": "Бежать"}])[0])["Бежать"])

    def test_voices_by_locale(self):
        import providers
        self.assertTrue(all(v.startswith("nb-NO") for v in providers.neural_voices("edge", "no")))
        self.assertTrue(providers.narrator_voice("edge", "es", "female").startswith("es-ES"))
        import local_tts
        self.assertEqual(local_tts.resample([], 0.7), [])


class GuttedSaveTests(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(os.path.join(SAVE, "backups"), ignore_errors=True)  # no earlier game to restore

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


class KaiLimitTests(unittest.TestCase):
    """Kai cuts output in the middle (15000 characters, packed tool result 20000): every HUD must stay below."""

    def setUp(self):
        import engine
        self.engine = engine
        for c in ("newgame", "language de"):
            self.run_engine(*c.split())
        self.run_engine("create", "cc_name: Vex, cc_gender: weiblich, cc_role: Netrunner, cc_BODY: 1, cc_REF: 1, "
                                  "cc_TECH: 1, cc_MIND: 1, cc_PRES: 0, cc_look: x")

    def run_engine(self, *args):
        with mock.patch("sys.stdout", io.StringIO()) as o:
            self.engine.main(list(args))
        return o.getvalue()

    def turn(self, scene):
        import turn
        path = os.path.join(SAVE, "turn.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(scene)
        with mock.patch("sys.stdout", io.StringIO()) as o, mock.patch("sys.stderr", io.StringIO()) as e:
            turn.main([path])
        packed = json.dumps({"success": True, "stdout": o.getvalue(), "stderr": e.getvalue()}, ensure_ascii=False)
        self.assertLess(hud.utf16(o.getvalue()), 15000)
        self.assertLess(hud.utf16(packed), 20000)
        return shown(o.getvalue())

    def menu(self, *args):
        with mock.patch("sys.stdout", io.StringIO()) as o, mock.patch("sys.stderr", io.StringIO()) as e:
            hud.main(["--tab", *args])
        self.assertEqual(e.getvalue(), "")
        self.assertIn(hud.GM_MENU, o.getvalue())
        self.assertLess(hud.utf16(o.getvalue()), 13000)
        return shown(o.getvalue())

    def change(self, **player):
        st = rpgpaths.load_json(rpgpaths.STATE_PATH)
        st["player"].update(player)
        for n in st["map"]["nodes"]:
            n["discovered"] = True
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)

    SCENE = "[Narrator]: Regen.\n[Mira|f]: \"Hallo.\"\nACTIONS: Fliehen | B"

    def test_a_turn_stays_small(self):
        """The model types the whole HUD again: its length is the waiting time of a round (200 tokens = 1 second)."""
        for st, most in ((lite_state(), 2300), (full_state(), 3500)):
            with mock.patch.object(hud, "webui_running", return_value=True):
                self.assertLess(len(hud.dump(hud.fitted_hud(st, narration=self.SCENE, picture="http://127.0.0.1:8000/img/0123456"))), most)
        st["quests"] *= 30
        st["player"]["inventory"] *= 10
        st["contacts"] = {f"P{i}": "x" * 300 for i in range(300)}
        self.assertLess(len(hud.dump(hud.fitted_hud(st, narration=self.SCENE))), most)  # and it stops growing

    def test_menus_keep_the_story_and_pages_lead_back(self):
        self.turn(self.SCENE)
        voiced = rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["id"]
        menu = self.menu("quests")
        self.assertEqual(next(kai_ui.each(menu, "tabs"))["selectedIndex"], 1)
        for want in ("Regen.", "Hallo.", "Fliehen", "Freie Aktion"):
            self.assertIn(want, texts({"type": "column", "children": tab(menu, "action")}))
        for page in (self.menu("inventory", "--all"), self.menu("map"), self.menu("settings")):
            self.assertEqual(list(kai_ui.each(page, "tabs")), [])
            self.assertEqual(sent(page)[i18n.t("back_to_scene")], "Responded with: run: python3 /root/rpg/hud.py --tab action, gm: " + hud.MENU)
        sheet = self.menu("character")  # look something up, then choose right there
        self.assertNotIn("Regen.", texts(sheet))
        self.assertLessEqual({"Fliehen", "B", i18n.t("back_to_scene")}, set(sent(sheet)))
        self.assertEqual(rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["id"], voiced)  # not voiced twice

    def test_full_game_folds_and_every_entry_stays_usable(self):
        inv = [{"name": f"Chip „{i}“ 🔥", "type": kind, "qty": 1, "effect": "x" * 90}
               for i in range(20) for kind in ("gear", "weapon", "consumable")]
        self.change(inventory=inv)
        content = {"type": "column", "children": tab(self.menu("inventory"), "inventory")}
        names = next(kai_ui.each(content, "select"))["options"]
        self.assertEqual(len(names), 20)  # every consumable, one dropdown
        self.assertEqual(sent(content, inv_use=names[3])["Nutzen"], 'Responded with: run: python3 /root/rpg/engine.py act --use '
                         '"<inv_use>", gm: ' + hud.picked("inv_use") + ", inv_use: " + names[3])
        self.assertIn("run: python3 /root/rpg/hud.py --tab inventory --all", sent(content)["Alles anzeigen · Ausrüsten"])
        self.menu("inventory", "--all")

    def test_pages_show_everything_of_a_long_game(self):
        st = full_state()
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        with mock.patch.object(hud, "webui_running", return_value=False):  # the map as a list
            inv, quests, places = (texts(self.menu(k, "--all")) for k in ("inventory", "quests", "map"))
        for i in st["player"]["inventory"]:
            self.assertIn(i["name"], inv)
        for want in [q["title"] for q in st["quests"]] + list(st["contacts"]):
            self.assertIn(want, quests)
        self.assertIn("Kiosk 24/7", places)

    def test_endless_scene_is_cut_at_the_end_not_in_the_middle(self):
        ui = texts(self.turn("[Narrator]: Anfang.\n" + ("[Mira|f]: \"" + "Du bist spät. " * 60 + "\"\n") * 30 + "ACTIONS: Fliehen"))
        for want in ("Anfang.", "Fliehen", "Freie Aktion", i18n.t("tab_sheet")):  # and the rest is still there
            self.assertIn(want, ui)


class StoryTurnTests(unittest.TestCase):
    """2026-12-15: story buttons had only a reminder, no command: the GM wrote scene and HUD itself, nothing was voiced."""
    setUp, run_engine, turn = KaiLimitTests.setUp, KaiLimitTests.run_engine, KaiLimitTests.turn

    change, menu = KaiLimitTests.change, KaiLimitTests.menu

    def test_every_button_carries_an_exact_command(self):
        import shlex
        rpgpaths.save_json(rpgpaths.STATE_PATH, full_state())
        ui = self.turn("[Narrator]: Regen.\nACTIONS: Nimm den \"Chip\" | Zahle $5 | Geh")
        for page in [ui, self.menu("settings"), self.menu("character")] + [self.menu(k, "--all") for k in hud.TAB_KEYS[1:4]]:
            for msg in sent(page).values():
                run, gm = re.fullmatch(r"Responded with: run: (.*), gm: (.*)", msg).groups()
                last = shlex.split(run.split("; ")[-1])
                if gm == hud.MENU:  # comes back with a HUD
                    self.assertTrue(last[1] == "/root/rpg/hud.py" or last[2] == "language", msg)
                else:
                    choice = re.search("<(.*?)>", run)
                    self.assertEqual(gm, hud.picked(choice[1]) if choice else hud.STORY, msg)
                    self.assertEqual(last[1:3], ["/root/rpg/engine.py", "act"], msg)
        for label in ('Nimm den "Chip"', "Zahle $5", "Geh"):
            run = re.search("run: (.*?), gm:", sent(ui)[label])[1]
            self.assertEqual(shlex.split(run)[1:], ["/root/rpg/engine.py", "act", "--pick", label])
        self.assertEqual(sent(ui, free_action="Ich warte")["Ausführen"],
                         f"Responded with: run: python3 /root/rpg/engine.py act, gm: {hud.STORY}, free_action: Ich warte")

    def test_the_scene_says_where_the_player_is(self):
        """2026-12-16: the story went to the bar, map and status line stayed at the safehouse."""
        wanted = []
        paint = lambda items: (wanted.append([i["key"] for i in items]) or {i["key"]: "http://x/" + i["key"][4:] for i in items}, None)  # noqa: E731
        pictures = lambda ui: [n["url"] for n in kai_ui.each(ui, "image")]  # noqa: E731
        where = lambda: rpgpaths.load_json(rpgpaths.STATE_PATH)["location"]  # noqa: E731
        with mock.patch.object(hud, "request_visuals", paint):
            self.assertEqual(pictures(self.turn("[Narrator]: Regen am Fenster.\nAT: Safehouse")), ["http://x/safehouse"])
            self.assertEqual(pictures(self.turn_after("Warten", "[Narrator]: Nichts geschieht in dieser Nacht.\nAT: Safehouse")), [])
            out = self.run_engine("act", "Zur Bar")
            self.assertIn("AT = Safehouse or Bar 'Datenfluss' or Kiosk 24/7, copied exactly", out)
            self.assertIn("Ripperdoc 'Nadel'", out)  # next to a known place, the story may lead there
            self.assertNotIn("Containerhafen", out)
            for scene in ("[Narrator]: Die Bar liegt vor dir, rotes Licht.\nAT: Bar 'Datenfluss'\nPLACE: smoky bar, neon",
                          "[Narrator]: Die Bar liegt vor dir, rotes Licht überall.\nAT: Bar 'Datenfluss'"):  # once more, corrected
                ui = self.turn(scene)
                self.assertEqual(pictures(ui), ["http://x/datenfluss"])
                self.assertIn("Bar 'Datenfluss'", texts(next(kai_ui.each(ui, "card"))))  # the status line
            self.assertEqual(where()["node"], "datenfluss")
            tick = rpgpaths.load_json(rpgpaths.STATE_PATH)["world_tick"]
            self.menu("map")
            self.assertEqual(pictures(self.menu("action")), ["http://x/datenfluss"])  # back from a menu: the same scene
            wanted.clear()
            for at in ("Bar 'Datenfluss'", "Hinterhof der Bar", "Bar 'Datenfluss'"):  # inside or near it
                self.assertEqual(pictures(self.turn_after("Weiter", f"[Narrator]: Szene bei {at}, {tick} {len(wanted)} {at[::-1]}.\nAT: {at}")), [])
                self.assertIn(at, where()["name"])
            self.assertEqual(wanted, [])  # nothing is even asked for
            self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["world_tick"], tick)
            ui = self.turn_after("Zurück", "[Narrator]: Wieder daheim, endlich trocken.\n**AT:** Safehouse – Sektor 1")
            self.assertEqual(pictures(ui), ["http://x/safehouse"])  # back again: the stored picture
            self.assertEqual(pictures(self.turn_after("Essen", "[Narrator]: Kalte Nudeln aus dem Automaten.")), [])  # AT forgotten
            self.assertEqual(where()["node"], "safehouse")
        self.assertNotIn("AT:", rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["text"])

    def turn_after(self, action, scene):
        self.run_engine("act", action)
        return self.turn(scene)

    def test_using_happens_in_the_same_call_and_only_once(self):
        self.turn("[Narrator]: Regen.")
        self.change(hp=1)
        with mock.patch("random.randint", return_value=3):
            out = self.run_engine("act", "--use", "Stimpack")
            for want in ("PLAYER ACTION: use Stimpack", "already in the save", "USED Stimpack", "turn.py <<'EOF'"):
                self.assertIn(want, out)
            after = rpgpaths.load_json(rpgpaths.STATE_PATH)["player"]
            self.assertGreater(after["hp"], 1)
            self.assertIn("Already done", self.run_engine("act", "--use", "Stimpack"))
            self.turn("[Narrator]: Besser.\nDO: item use \"Stimpack\"")  # the GM books it once more
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["player"], after)

    def test_pressing_every_button_works(self):
        """What the GM does with a press: fill in the chosen entry, run the command, answer with the block or write the scene."""
        import shlex
        st = full_state()
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        pages = [self.turn("[Narrator]: Regen.\nACTIONS: Nimm den \"Chip\" | Zahle $5 | Geh")]
        pages += [self.menu(k, "--all") for k in hud.TAB_KEYS[1:4]] + [self.menu("character"), self.menu("map"), self.menu("settings")]
        menus = {n["id"]: n["options"] for ui in pages for n in kai_ui.each(ui, "select")}
        self.assertEqual(set(menus), {"inv_use"})
        runs = {re.search(r"run: (.*), gm: ", msg)[1] for ui in pages for msg in sent(ui).values()}
        runs = {r for r in runs if "<" not in r} | {r.replace(f"<{sid}>", o) for r in runs for sid, options in menus.items()
                                                    if f"<{sid}>" in r for o in options}
        self.assertGreater(len(runs), 30)
        for run in sorted(r for r in runs if "start_webui" not in r):
            rpgpaths.save_json(rpgpaths.STATE_PATH, st)
            if os.path.exists(rpgpaths.OPEN_TURN_PATH):
                os.remove(rpgpaths.OPEN_TURN_PATH)
            with mock.patch("sys.stdout", io.StringIO()) as o, mock.patch("sys.stderr", io.StringIO()):
                for cmd in run.split("; "):
                    script, *args = shlex.split(cmd)[1:]
                    {"/root/rpg/engine.py": self.engine, "/root/rpg/hud.py": hud}[script].main(args)
            out = o.getvalue()
            if "engine.py act" in run:
                self.assertIn("turn.py <<'EOF'", out, run)
                self.assertNotRegex(out, "Unknown|NOT DONE|not in the inventory|not used up|No known road", run)
            else:
                shown(out)
            if re.search("--use|upgrade|equip|toggle|language", run):
                self.assertNotEqual(rpgpaths.load_json(rpgpaths.STATE_PATH), st, run)  # and it did something

    def test_unfilled_placeholders_are_refused(self):
        before = rpgpaths.load_json(rpgpaths.STATE_PATH)
        for cmd in ("act --use <inv_use>", "act --use", "at <place>", "damage <dice>", "item add <name>"):
            self.assertIn("NOT DONE", self.run_engine(*cmd.split()), cmd)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH), before)
        self.assertFalse(os.path.exists(rpgpaths.OPEN_TURN_PATH))
        self.assertIn("PLAYER ACTION: what the player just wrote", self.run_engine("act", "<what the player does>"))

    def test_act_tells_the_story_from_the_files(self):
        """Facts never depend on the model's memory: a new chat knows as much as the old one."""
        self.turn("[Narrator]: Regen über Sektor 3.\nDO: contact \"V\" \"will den Chip\" | condition add fiebrig\nLOG: V hat angerufen.")
        out = self.run_engine("act", "Los")
        for want in ("V hat angerufen.", "Regen über Sektor 3.", "V: will den Chip", "conditions: fiebrig", "Stimpack"):
            self.assertIn(want, out)
        rpgpaths.save_json(rpgpaths.STATE_PATH, full_state())
        self.turn("[Narrator]: " + "Wort " * 900 + "Ende.")
        out = self.run_engine("act", "Weiter")
        self.assertIn("Last scene: … Wort", out)
        self.assertIn("Ende.", out)
        self.assertLess(len(out), 7000)
        st = full_state()
        st["pending_events"] = ["Drohne " * 99] * 70
        st["contacts"] = {f"P{i}": "x" * 999 for i in range(99)}
        st["quests"] = [{"title": f"Q{i}", "notes": "x" * 999, "status": "active"} for i in range(99)]
        rpgpaths.save_json(rpgpaths.STATE_PATH, st)
        out = self.run_engine("act", "Und weiter")
        self.assertLess(hud.utf16(out), 14500)  # Kai cuts at 15000, in the middle
        for want in ("PLAYER ACTION: Und weiter", "P98", "Q98", "Never write a kai-ui block yourself."):
            self.assertIn(want, out)

    def test_conditions(self):
        self.assertIn("ADD: broken arm. Now: broken arm", self.run_engine("condition", "add", "broken", "arm"))
        self.assertIn("unchanged", self.run_engine("condition", "add", "Broken arm"))
        self.assertIn("Now: none", self.run_engine("condition", "remove", "arm"))
        self.assertIn("unchanged", self.run_engine("condition", "remove", "arm"))

    def test_act_hands_over_the_next_step_and_turn_closes_it(self):
        out = self.run_engine("act", "Den Chip nehmen")
        for want in ("PLAYER ACTION: Den Chip nehmen", "Vex (Netrunner)", "turn.py <<'EOF'", "in Deutsch", "Never write a kai-ui"):
            self.assertIn(want, out)
        self.assertNotIn("MISSED", out)
        self.assertNotIn("MISSED", self.run_engine("act", "Den Chip nehmen"))  # the same call repeated
        self.assertIn("NEXT: the scene through turn.py", self.run_engine("credits", "+10"))
        self.turn("[Narrator]: Der Chip ist warm.")
        self.assertFalse(os.path.exists(rpgpaths.OPEN_TURN_PATH))
        self.assertNotIn("NEXT:", self.run_engine("credits", "+10"))

    def test_button_of_a_made_up_scene_is_noticed(self):
        """Gemini wrote scene and HUD itself: the next real command is the first one that can tell."""
        missed = "MISSED TURN? The last saved scene has no such button."
        self.turn("[Narrator]: Regen.\nACTIONS: Den „Chip“ nehmen | Fliehen")
        self.assertIn(missed, self.run_engine("act", "--pick", "Dem Fremden in die Gasse folgen"))
        self.turn("[Narrator]: Er ist weg.\nACTIONS: Den „Chip“ nehmen | Fliehen")
        self.assertNotIn("MISSED", self.run_engine("act", "--pick", 'Den "Chip" nehmen.'))  # retyped by the model
        self.turn("[Narrator]: Der Chip ist warm.\nACTIONS: Einstecken")
        self.turn("[Narrator]: Der Chip ist heiß.\nACTIONS: Einstecken")  # the GM corrects a word
        self.assertNotIn("MISSED", self.run_engine("act", "--pick", 'Den "Chip" nehmen.'))  # the same call after its scene
        self.turn("[Narrator]: Er passt.\nACTIONS: Einstecken")
        self.assertNotIn("MISSED", self.run_engine("act", "Ich setze mich ans Fenster"))  # typed by the player
        self.turn("[Narrator]: Still.")
        old = rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)
        rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, {k: v for k, v in old.items() if k not in ("after", "app")})
        self.assertNotIn("MISSED", self.run_engine("act", "--pick", "Irgendwas"))  # a scene from before this check

    def test_restart_of_kai_is_mentioned_until_the_next_scene(self):
        t = lambda ui: texts(ui)  # noqa: E731
        with mock.patch.object(rpgpaths, "app_run", return_value=100):
            self.assertNotIn("Kai wurde neu gestartet", t(self.turn("[Narrator]: Regen.")))
            self.assertNotIn("Kai wurde neu gestartet", t(self.menu("inventory")))
        with mock.patch.object(rpgpaths, "app_run", return_value=0):  # not inside Kai: never a false alarm
            self.assertNotIn("Kai wurde neu gestartet", t(self.menu("inventory")))
        with mock.patch.object(rpgpaths, "app_run", return_value=200):
            for page in (self.menu("inventory"), self.menu("settings"), self.menu("quests", "--all")):
                self.assertIn("Kai wurde neu gestartet", t(page))
                self.assertIn("schreib „weiter“", t(page))
            self.assertNotIn("Kai wurde neu gestartet", t(self.turn("[Narrator]: Sonne.")))
            self.assertNotIn("Kai wurde neu gestartet", t(self.menu("inventory")))

    def test_the_player_sees_every_roll_and_never_hears_it(self):
        action = lambda ui: texts({"type": "column", "children": tab(ui, "action")})  # noqa: E731
        dice = lambda *n: mock.patch("random.randint", side_effect=list(n))  # noqa: E731
        self.run_engine("act", "Hacken")
        with dice(3, 5):
            out = self.run_engine("check", "Hacken", "13")
        self.assertIn("no numbers in the scene", out)
        total = re.search(r"→ (\d+)", out)[1]
        ui = self.turn("[Narrator]: Das Schloss summt.\nACTIONS: Weiter")
        for page in (ui, self.menu("quests")):  # still there after looking into another tab
            self.assertRegex(action(page), r"🎲 Hacken: (Erfolg|Fehlschlag)")
            self.assertIn("2W6 (3 und 5)", action(page))
            self.assertIn(f"= {total} · nötig: 13", action(page))
        first = next(n for n in tab(ui, "action"))
        self.assertEqual(first["type"], "alert")  # above the story
        scene = rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)
        self.assertEqual(scene["text"], "[Narrator]: Das Schloss summt.")  # that is all the voices get
        self.assertIn("🎲", action(self.turn("[Narrator]: Das Schloss summt laut.\nACTIONS: Weiter")))  # only corrected
        self.run_engine("act", "Weiter")
        self.assertNotIn("🎲", action(self.turn("[Narrator]: Dahinter liegt ein leerer Gang voller Staub.")))
        with dice(6, 6, 4, 2):  # without `act`: for the next scene; double six, weapon 1d6 or 2d6 …
            with mock.patch.object(sys.modules["engine"], "roll", return_value=(4, "x")):
                self.run_engine("attack")
        ui = self.turn("[Narrator]: Ein Schuss, dann Stille über dem Hof.")
        self.assertIn("Kritischer Erfolg", action(ui))
        self.assertIn("8 Schaden", action(ui))
        self.run_engine("act", "Reden")
        for _ in range(9):
            self.run_engine("check", "PRES", "10")
        ui = self.turn("[Narrator]: Er hört dir zu und nickt am Ende.")
        self.assertEqual(sum("🎲" in (n.get("title") or "") for n in kai_ui.each(ui, "alert")), hud.MAX_ROLLS)
        self.assertIn("Präsenz", action(ui))
        for junk in ([{"on": 5}], ["x"], 7):  # never at the price of the scene
            rpgpaths.save_json(rpgpaths.LATEST_SCENE_PATH, rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH) | {"rolls": junk})
            self.assertIn("Er hört dir zu", action(self.menu("quests")))

    def test_a_button_shows_its_chance_and_the_script_rolls(self):
        """The GM names only skill and difficulty; chance, dice and the result come from the script, in one command."""
        load = lambda p: rpgpaths.load_dict(p)  # noqa: E731
        ui = self.turn("[Narrator]: Die Drohne sucht dich.\nACTIONS: Drohne hacken [Hacking 13] | Leise gehen (Schleichen DV 10) | "
                       "Schießen [attack 18] | Warten [leise]")
        labels = [x for x in sent(ui) if "--pick" in sent(ui)[x]]
        self.assertEqual([x.split(" · ")[0] for x in labels], ["Drohne hacken", "Leise gehen", "Schießen", "Warten [leise]"])
        self.assertRegex(labels[0], " · [🟢🟡🔴] Hacken$")
        self.assertRegex(labels[1], " · [🟢🟡🔴] Schleichen$")
        self.assertRegex(labels[2], " · 🔴 Schießen$")
        self.assertIn('act --pick "Drohne hacken", gm:', sent(ui)[labels[0]])  # the mark is not part of the command
        self.assertEqual([x for x in sent(self.menu("character")) if x in labels], labels)  # the same on the character page
        with mock.patch("random.randint", side_effect=[1, 1]):
            out = self.run_engine("act", "--pick", "Drohne hacken")
        self.assertRegex(out, r"1\. ROLLED for this action: CHECK Hacking .*CRITICAL FAILURE")
        self.assertNotIn("Roll FIRST", out)
        for again in (("act", "--pick", "Drohne hacken"), ("check", "Hacken", "10")):  # no second try until it fits
            self.assertIn("CRITICAL FAILURE", self.run_engine(*again))
        self.assertEqual(len(load(rpgpaths.OPEN_TURN_PATH)["rolls"]), 1)
        self.run_engine("luck")
        self.assertRegex(self.run_engine("check", "Hacken", "10"), "SUCCESS|FAILURE")  # luck buys one
        self.assertEqual(len(load(rpgpaths.OPEN_TURN_PATH)["rolls"]), 2)
        self.assertIn("🎲 Hacken: Kritischer Fehlschlag", texts(self.turn("[Narrator]: Alarm!\nACTIONS: Auf sie schießen [Shooting 10] | Weg")))
        self.change(equipped={"weapon": "Pistole"}, inventory=[{"name": "Pistole", "skill": "Shooting", "damage": "1d6"}])
        with mock.patch("random.randint", side_effect=[6, 6, 4, 3]):
            self.assertIn("HIT with Pistole", self.run_engine("act", "auf sie schießen"))  # typed, the same words
        self.assertIn("7 Schaden", texts(self.turn("[Narrator]: Sie stürzt ab.\nACTIONS: Weiter [<skill> <DV>] | Hacken [Hacking]")))
        self.assertIn("Roll FIRST", self.run_engine("act", "--pick", "Weiter"))  # no check named: the GM decides as before
        self.assertEqual([a.get("check") for a in load(rpgpaths.LATEST_SCENE_PATH)["actions"]], [None, ["Hacking", 13]])

    def test_the_chance_is_the_one_of_the_dice(self):
        engine = sys.modules["engine"]
        p = {"stats": {"TECH": 2}, "skills": {"Hacking": 2}, "hp": 9, "max_hp": 10}
        hits = sum(d1 == d2 == 6 or (d1, d2) != (1, 1) and d1 + d2 + 4 >= 13 for d1 in range(1, 7) for d2 in range(1, 7))
        self.assertEqual(engine.chance(p, "Hacking", 13), ("Hacking", hits / 36))
        self.assertAlmostEqual(engine.chance(p, "Hacking", 99)[1], 1 / 36)  # a double six always works
        self.assertAlmostEqual(engine.chance(p, "TECH", 0)[1], 35 / 36)     # a double one never does

    def test_asking_for_help_shows_the_one_way_and_starts_nothing(self):
        for flag in ("-h", "--help"):
            r = subprocess.run([sys.executable, os.path.join(ROOT, "turn.py"), flag], capture_output=True, text=True, env=dict(os.environ))
            self.assertIn("turn.py <<'EOF'", r.stdout)
            self.assertNotIn("--scene", r.stdout + r.stderr)
            self.assertNotIn("kai-ui\n", r.stdout)
            self.assertIn("ALWAYS first in a turn", self.run_engine("act", flag))
            self.assertFalse(os.path.exists(rpgpaths.OPEN_TURN_PATH))

    def test_damaged_turn_files_cost_no_scene(self):
        for junk in ("[1, 2]", '"x"', "null", "{", ""):
            for f in (rpgpaths.LATEST_SCENE_PATH, rpgpaths.OPEN_TURN_PATH):
                with open(f, "w", encoding="utf-8") as out:
                    out.write(junk)
            self.assertIn("PLAYER ACTION: Warten", self.run_engine("act", "--pick", "Warten"))
            with open(rpgpaths.OPEN_TURN_PATH, "w", encoding="utf-8") as out:
                out.write(junk)
            self.menu("inventory")
            self.turn(f"[Narrator]: Regen {junk!r}.")
            self.assertIn("Regen", rpgpaths.load_json(rpgpaths.LATEST_SCENE_PATH)["text"])

    def test_skipped_turn_is_noticed(self):
        self.turn("[Narrator]: Regen.")
        self.run_engine("act", "Fliehen")
        self.turn("[Narrator]: Regen.")  # the old scene again is no new turn
        self.assertIn("MISSED TURN: after the last action (Fliehen)", self.run_engine("act", "Klettern"))

    def test_acting_ends_the_pause(self):
        self.run_engine("pause")
        out = self.run_engine("act", "Los")
        self.assertIn("running again", out)
        self.assertNotIn("PAUSED", out)
        self.assertIn("turn.py <<'EOF'", out)
        self.assertFalse(rpgpaths.load_json(rpgpaths.STATE_PATH)["paused"])
        self.assertNotIn("running again", self.run_engine("act", "Los"))

    def test_act_without_a_character_leads_to_the_form(self):
        self.run_engine("newgame")
        out = self.run_engine("act", "Los")
        self.assertIn("NO CHARACTER YET", out)
        self.assertNotIn("turn.py", out)


class HeartbeatTests(unittest.TestCase):
    setUp, run_engine, turn = KaiLimitTests.setUp, KaiLimitTests.run_engine, KaiLimitTests.turn

    def test_tick_and_event_roll(self):
        tick = rpgpaths.load_json(rpgpaths.STATE_PATH)["world_tick"]
        with mock.patch("random.randint", return_value=1):
            self.assertIn("EVENT (d100 = 1", self.run_engine("heartbeat"))
        with mock.patch("random.randint", return_value=100):
            self.assertIn("NO EVENT", self.run_engine("heartbeat"))
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["world_tick"], tick + 2)
        self.run_engine("pause")
        self.assertIn("NOTHING TO DO", self.run_engine("heartbeat"))
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["world_tick"], tick + 2)

    def test_push_notification_tells_the_way_back(self):
        out = self.run_engine("event", "Drohne über dir.")
        self.assertIn("Push notification: Drohne über dir. (Weiterspielen: neuer Chat, „weiter“ schreiben)", out)
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["pending_events"], ["Drohne über dir."])  # not part of the story

    def test_event_arriving_during_the_turn_is_not_lost(self):
        self.run_engine("event", "Drohne über dir.")
        real = hud.main

        def slow(argv=None):
            code = real(argv)
            self.run_engine("event", "Mirek ruft an.")
            return code
        with mock.patch("hud.main", slow):
            self.assertIn("Drohne", texts(self.turn("[Narrator]: Regen.")))
        self.assertEqual(rpgpaths.load_json(rpgpaths.STATE_PATH)["pending_events"], ["Mirek ruft an."])
