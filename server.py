from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, Response, JSONResponse
from pydantic import BaseModel
import json
import os
import urllib.request
import urllib.error
import base64
import struct
import re

app = FastAPI()

# Ensure directories
os.makedirs("/root/rpg_save", exist_ok=True)
os.makedirs("/root/rpg_save/assets", exist_ok=True)

STATE_PATH = "/root/rpg_save/state.json"
SETTINGS_PATH = "/root/rpg_save/settings.json"
LATEST_SCENE_PATH = "/root/rpg_save/latest_scene.json"

DEFAULT_SETTINGS = {
    "audio_enabled": False,
    "tts_engine": "gemini",  # 'gemini', 'elevenlabs', 'off'
    "gemini_api_key": "",
    "elevenlabs_api_key": "",
    "voices": {
        "gm": "Kore",
        "dex": "Charon",
        "shiro": "Zephyr",
        "godis": "Puck"
    },
    "elevenlabs_voices": {
        "gm": "21m00Tcm4TlvDq8ikWAM",   # Adam
        "dex": "yoZ06aMxZJJ28mfd3POQ",    # Sam
        "shiro": "VR6AewLTigWG4xSOukaG", # Arnold
        "godis": "AZnzlk1XvdvUeBnXmlld" # Domi
    },
    "visual_novel_mode": True
}

if not os.path.exists(SETTINGS_PATH):
    with open(SETTINGS_PATH, "w") as f:
        json.dump(DEFAULT_SETTINGS, f, indent=2)

if not os.path.exists(STATE_PATH):
    default_state = {
        "name": "Godis",
        "archetype": "Netrunner",
        "gender": "männlich",
        "hp": 11,
        "max_hp": 11,
        "essenz": 5.5,
        "credits": 500,
        "xp": 3,
        "luck": 3,
        "location": "Sektor 1 – Neon Shroud Safehouse",
        "world_tick": 19,
        "paused": True,
        "pending_events": [],
        "inventory": ["Torso: Kevlar-Vest (+1 Rüstung)", "Cyberdeck Mk.II (+1 Hacking)", "Stimpack", "Billiges Kommlink"],
        "discovered_sectors": ["Sektor 1 – Neon Shroud Safehouse", "Sektor 6 – Drossel-Gasse"],
        "vehicles": []
    }
    with open(STATE_PATH, "w") as f:
        json.dump(default_state, f, indent=2)

class TTSRequest(BaseModel):
    text: str
    speaker: str = "gm"
    engine: str = "gemini"

class TTSSceneRequest(BaseModel):
    engine: str = "gemini"


def load_json(path):
    with open(path, "r") as f:
        return json.load(f)

def save_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def wav_header(sample_rate=24000, channels=1, sample_width=2, data_size=0):
    byte_rate = sample_rate * channels * sample_width
    block_align = channels * sample_width
    header = b"RIFF"
    header += struct.pack("<I", 36 + data_size)  # chunk size
    header += b"WAVE"
    header += b"fmt "
    header += struct.pack("<I", 16)  # subchunk1 size
    header += struct.pack("<H", 1)   # audio format (PCM)
    header += struct.pack("<H", channels)
    header += struct.pack("<I", sample_rate)
    header += struct.pack("<I", byte_rate)
    header += struct.pack("<H", block_align)
    header += struct.pack("<H", sample_width * 8)
    header += b"data"
    header += struct.pack("<I", data_size)
    return header


def strip_wav_header(data: bytes) -> bytes:
    """Entfernt 44-Byte WAV-Header falls vorhanden, gibt rohe PCM zurück."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return data[44:]
    return data


def call_gemini_tts(text: str, voice_name: str, api_key: str, model: str = "gemini-3.8-flash-tts") -> bytes:
    """Ruft Gemini 3.8 Flash TTS auf und gibt WAV-Audio als Bytes zurück."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice_name
                    }
                }
            }
        }
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        try:
            j = json.loads(raw)
            parts = j.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            for p in parts:
                inline = p.get("inlineData", {})
                if inline and inline.get("mimeType", "").startswith("audio/"):
                    return base64.b64decode(inline.get("data", ""))
            raise HTTPException(status_code=502, detail="Gemini TTS returned no audio inline data")
        except json.JSONDecodeError:
            return raw


def call_elevenlabs_tts(text: str, voice_id: str, api_key: str, model_id: str = "eleven_multilingual_v2") -> bytes:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    payload = json.dumps({"text": text, "model_id": model_id, "output_format": "mp3_44100_128"}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "xi-api-key": api_key,
            "Accept": "audio/mpeg"
        },
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


@app.get("/")
def get_index():
    return HTMLResponse("""
<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Neon Ash // Cyberpunk RPG HUD & VN</title>
    <style>
        :root { --bg: #0b0f19; --card: #131b2e; --accent: #00ffcc; --accent2: #ff0055; --text: #e0f0ff; }
        body { background: var(--bg); color: var(--text); font-family: 'Courier New', monospace; margin: 0; padding: 10px; }
        h1 { font-size: 1.3rem; text-shadow: 0 0 10px var(--accent); border-bottom: 1px solid var(--accent); padding-bottom: 4px; margin-top: 0; }
        .card { background: var(--card); border: 1px solid rgba(0,255,204,0.3); border-radius: 6px; padding: 10px; margin-bottom: 10px; box-shadow: 0 0 10px rgba(0,255,204,0.05); }
        .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; margin-top: 8px; }
        .sector { background: #1a2642; border: 1px solid rgba(0,255,204,0.5); padding: 8px; text-align: center; border-radius: 4px; cursor: pointer; font-size: 0.85rem; }
        .sector:hover { background: var(--accent); color: var(--bg); font-weight: bold; }
        .sector.locked { opacity: 0.4; cursor: not-allowed; border-color: #444; }
        .sector.active { border: 2px solid var(--accent2); background: #26162b; }
        button, select, input { background: var(--accent); color: var(--bg); border: none; padding: 6px 10px; font-weight: bold; border-radius: 4px; cursor: pointer; font-family: inherit; margin: 3px 0; }
        button:hover { background: #fff; box-shadow: 0 0 8px #fff; }
        button.secondary { background: #2a3a5a; color: var(--text); }
        button.secondary:hover { background: #3a4a7a; }
        .stat-row { display: flex; justify-content: space-between; margin: 3px 0; border-bottom: 1px dashed #1a2642; padding-bottom: 2px; font-size: 0.9rem; }
        label { font-size: 0.85rem; display: block; margin: 5px 0 2px 0; }

        /* Visual Novel Box */
        .vn-container { display: flex; align-items: flex-end; margin-top: 10px; min-height: 100px; }
        .vn-avatar { width: 60px; height: 60px; border-radius: 50%; border: 2px solid var(--accent); background: #222; display: flex; align-items: center; justify-content: center; font-size: 1.5rem; flex-shrink: 0; }
        .vn-dialog { background: rgba(19, 27, 46, 0.95); border: 1px solid var(--accent); border-radius: 8px; padding: 8px 12px; margin-left: 8px; flex-grow: 1; font-size: 0.85rem; }

        .tabs { display: flex; gap: 5px; margin-bottom: 10px; }
        .tab { background: #1a2642; padding: 6px 12px; border-radius: 4px; cursor: pointer; font-size: 0.85rem; }
        .tab.active { background: var(--accent); color: var(--bg); font-weight: bold; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
    </style>
</head>
<body>
    <h1>NEON ASH // TERMINAL v2.5</h1>

    <div class="tabs">
        <div class="tab active" onclick="switchTab('hud')">HUD & Stats</div>
        
        <div class="tab" onclick="switchTab('settings')">Settings</div>
    </div>

    <!-- HUD TAB -->
    <div id="tab-hud" class="tab-content active">
        <div class="card">
            <h3>Status</h3>
            <div class="stat-row"><span>Runner:</span> <strong id="c-name">Godis</strong></div>
            <div class="stat-row"><span>HP / Max:</span> <strong id="c-hp">11 / 11</strong></div>
            <div class="stat-row"><span>Credits:</span> <strong id="c-cr">500 Cr</strong></div>
            <div class="stat-row"><span>Luck (Glück):</span> <strong id="c-luck" style="color:yellow">3</strong></div>
            <div class="stat-row"><span>Standort:</span> <strong id="c-loc">Sektor 1</strong></div>
            <div class="stat-row"><span>Motorisierung:</span> <strong id="c-veh">Zu Fuß (2 Ticks/Reise)</strong></div>
            <div class="stat-row"><span>Status:</span> <strong id="c-pause" style="color:var(--accent2)">PAUSIERT</strong></div>
            <button onclick="togglePause()">Pause / Unpause</button>
        </div>

        <div class="card" id="vn-box">
            <h3>Visual Novel / Narrative</h3>
            <div class="vn-container">
                <div class="vn-avatar" id="vn-icon">🤖</div>
                <div class="vn-dialog" id="vn-text">Warte auf Game Master Input... Sektor 1 im Schatten der Megastruktur.</div>
            </div>
            <button onclick="playLatest()" style="margin-top:8px; font-size:0.75rem;">🔊 Letzte Szene vertonen</button>
        </div>
    </div>

    <!-- SETTINGS TAB -->
    <div id="tab-settings" class="tab-content">
        <div class="card">
            <h3>Audio & TTS Einstellungen</h3>
            <div style="margin-bottom:12px;">
                <label><input type="checkbox" id="elevenlabs-sub"> ElevenLabs Creator / Pro Abo aktiv (Multi-Voice & Custom Voices)</label>
            </div>
            <div style="margin-bottom:12px;">
                <label>Gemini TTS Modell:</label><br>
                <select id="tts-model-gemini" style="width:100%; padding:6px; background:#111; color:#fff; border:1px solid #333;">
                    <option value="gemini-1.5-flash">Gemini 1.5 Flash TTS (Günstig, Standard)</option>
                    <option value="gemini-3.8-flash-tts">Gemini 3.8 Flash TTS (High-End)</option>
                </select>
            </div>
            <div style="margin-bottom:12px;">
                <label>ElevenLabs Modell:</label><br>
                <select id="tts-model-eleven" style="width:100%; padding:6px; background:#111; color:#fff; border:1px solid #333;">
                    <option value="eleven_multilingual_v2">eleven_multilingual_v2 (Standard)</option>
                    <option value="eleven_v4">ElevenLabs v4 (Neuestes High-End Modell)</option>
                    <option value="eleven_turbo_v2_5">eleven_turbo_v2_5 (Schnell & Günstig)</option>
                    <option value="eleven_monolingual_v1">eleven_monolingual_v1 (Legacy)</option>
                </select>
            </div>
            <label><input type="checkbox" id="audio-toggle" > Audio-Vertonung aktivieren</label><br><br>
            <label>TTS Engine:</label><br>
            <select id="tts-engine"  style="width:100%">
                <option value="gemini">Gemini Flash TTS (Default, Free Tier)</option>
                <option value="elevenlabs">ElevenLabs Cloud</option>
                <option value="off">Aus</option>
            </select><br><br>
            <label>Gemini API Key:</label>
            <input type="password" id="gemini-key" autocomplete="off" placeholder="Gemini API Key hier eintragen" style="width:100%" ><br><br>
            <label>ElevenLabs API Key:</label>
            <input type="password" id="el-key" autocomplete="off" placeholder="xi-api-key hier eintragen" style="width:100%">
            <br><br>
            <button onclick="saveSettings()" style="background:#00bfa5;color:#000;border:none;padding:8px 16px;border-radius:4px;font-weight:bold;margin-bottom:10px;">Einstellungen speichern</button>

            <h3 style="margin-top:15px;">Visual Novel Mode</h3>
            <label><input type="checkbox" id="vn-toggle"  checked> VN-Porträts & Dialogbox anzeigen</label>
        </div>
    </div>

<script>
function switchTab(name) {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    event.currentTarget.classList.add('active');
    document.getElementById('tab-' + name).classList.add('active');
}

async function loadData() {
    let res = await fetch('/api/state');
    let data = await res.json();
    document.getElementById('c-name').innerText = data.name + " (" + data.archetype + ")";
    document.getElementById('c-hp').innerText = data.hp + " / " + data.max_hp;
    document.getElementById('c-cr').innerText = data.credits + " Cr";
    document.getElementById('c-luck').innerText = data.luck;
    document.getElementById('c-loc').innerText = data.location;
    document.getElementById('c-veh').innerText = data.vehicles.length > 0 ? data.vehicles.join(', ') : "Zu Fuß";
    document.getElementById('c-pause').innerText = data.paused ? "PAUSIERT" : "AKTIV";
    document.getElementById('c-pause').style.color = data.paused ? "var(--accent2)" : "var(--accent)";

    

    // Load Settings
    let sRes = await fetch('/api/settings');
    let sData = await sRes.json();
    document.getElementById('audio-toggle').checked = sData.audio_enabled;
    document.getElementById('tts-engine').value = sData.tts_engine;
    document.getElementById('tts-model-gemini').value = sData.gemini_model || 'gemini-1.5-flash';
    document.getElementById('tts-model-eleven').value = sData.eleven_model || 'eleven_multilingual_v2';
    document.getElementById('elevenlabs-sub').checked = !!sData.elevenlabs_subscription;
    document.getElementById('gemini-key').value = sData.gemini_api_key || "";
    document.getElementById('el-key').value = sData.elevenlabs_api_key || "";
    document.getElementById('vn-toggle').checked = sData.visual_novel_mode;
    document.getElementById('vn-box').style.display = sData.visual_novel_mode ? "block" : "none";
}

async function travel(sec) {
    let res = await fetch('/api/travel', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({location: decodeURIComponent(sec)})
    });
    let data = await res.json();
    alert(data.message);
    loadData();
}

// --- Automatische TTS-Erkennung ---
let lastSceneText = "";

async function checkNewScene() {
    try {
        let res = await fetch('/api/latest_scene');
        let data = await res.json();
        if (data.exists && data.scene && data.scene.text) {
            if (data.scene.text !== lastSceneText) {
                lastSceneText = data.scene.text;
                // Automatisch vertonen
                playLatest();
            }
        }
    } catch (e) {
        // silently ignore
    }
}

setInterval(checkNewScene, 3000);

async function togglePause() {
    await fetch('/api/toggle_pause', {method: 'POST'});
    loadData();
}

async function saveSettings() {
    let settings = {
        audio_enabled: document.getElementById('audio-toggle').checked,
        tts_engine: document.getElementById('tts-engine').value,
        gemini_api_key: document.getElementById('gemini-key').value,
        elevenlabs_api_key: document.getElementById('el-key').value,
        voices: {gm: "Kore", dex: "Charon", shiro: "Zephyr", godis: "Puck"},
        elevenlabs_voices: {gm: "21m00Tcm4TlvDq8ikWAM", dex: "yoZ06aMxZJJ28mfd3POQ", shiro: "VR6AewLTigWG4xSOukaG", godis: "AZnzlk1XvdvUeBnXmlld"},
        visual_novel_mode: document.getElementById('vn-toggle').checked,
        gemini_model: document.getElementById('tts-model-gemini').value,
        eleven_model: document.getElementById('tts-model-eleven').value,
        elevenlabs_subscription: document.getElementById('elevenlabs-sub').checked
    };
    await fetch('/api/settings', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(settings)
    });
    loadData();
}

let currentAudio = null;
async function playLatest() {
    if (currentAudio) { currentAudio.pause(); currentAudio.currentTime = 0; currentAudio = null; }
    let engine = document.getElementById('tts-engine').value;
    let res = await fetch('/api/tts_scene', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({engine: engine})
    });
    if (res.ok) {
        let blob = await res.blob();
        let url = URL.createObjectURL(blob);
        currentAudio = new Audio(url);
        currentAudio.play();
    } else {
        let err = await res.text();
        alert("TTS Fehler: " + err);
    }
}


loadData();
</script>
</body>
</html>
    """)

@app.get("/api/state")
def api_get_state():
    return load_json(STATE_PATH)

@app.get("/api/settings")
def api_get_settings():
    return load_json(SETTINGS_PATH)

@app.post("/api/settings")
def api_save_settings(data: dict):
    save_json(SETTINGS_PATH, data)
    return {"success": True}

@app.get("/api/latest_scene")
def api_latest_scene():
    """Liefert die letzte gespeicherte Szene (für automatische TTS-Erkennung)."""
    if not os.path.exists(LATEST_SCENE_PATH):
        return {"exists": False}
    scene = load_json(LATEST_SCENE_PATH)
    return {"exists": True, "scene": scene}

@app.post("/api/toggle_pause")
def api_toggle_pause():
    st = load_json(STATE_PATH)
    st["paused"] = not st.get("paused", False)
    save_json(STATE_PATH, st)
    return {"paused": st["paused"]}

@app.post("/api/travel")
def api_travel(data: dict):
    loc = data.get("location")
    st = load_json(STATE_PATH)

    if st.get("paused", True):
        return {"success": False, "message": "Spiel ist pausiert! Bitte erst in HUD fortsetzen."}

    if loc not in st.get("discovered_sectors", []):
        return {"success": False, "message": "Sektor ist noch nicht entdeckt!"}

    old_loc = st["location"]
    st["location"] = loc

    # Tick cost based on vehicle
    cost = 1 if len(st.get("vehicles", [])) > 0 else 2
    st["world_tick"] = st.get("world_tick", 0) + cost

    save_json(STATE_PATH, st)

    return {"success": True, "message": f"Gereist nach {loc} (Kosten: {cost} Ticks)"}


@app.post("/api/tts")
def api_tts(req: TTSRequest):
    sett = load_json(SETTINGS_PATH)

    if not sett.get("audio_enabled", False):
        raise HTTPException(status_code=400, detail="Audio disabled in settings")

    engine = req.engine or sett.get("tts_engine", "gemini")
    speaker = req.speaker or "gm"

    if engine == "gemini":
        api_key = sett.get("gemini_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="Gemini API Key not set in WebUI Settings")
        voice_name = sett.get("voices", {}).get(speaker, "Kore")
        try:
            audio = call_gemini_tts(req.text, voice_name, api_key, sett.get("gemini_model", "gemini-3.8-flash-tts"))
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Gemini TTS error: {str(e)}")
        return Response(content=audio, media_type="audio/wav")

    elif engine == "elevenlabs":
        api_key = sett.get("elevenlabs_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="ElevenLabs API Key not set in WebUI Settings")
        voice_id = sett.get("elevenlabs_voices", {}).get(speaker, "21m00Tcm4TlvDq8ikWAM")
        try:
            audio = call_elevenlabs_tts(req.text, voice_id, api_key, sett.get("eleven_model", "eleven_multilingual_v2"))
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"ElevenLabs TTS error: {str(e)}")
        return Response(content=audio, media_type="audio/mpeg")

    else:
        raise HTTPException(status_code=400, detail="Unknown TTS engine")


@app.post("/api/tts_scene")
def api_tts_scene(req: TTSSceneRequest):
    """Vertont die letzte gespeicherte Szene (latest_scene.json) mit absolut sauberem Sprecher-State."""
    if not os.path.exists(LATEST_SCENE_PATH):
        raise HTTPException(status_code=404, detail="Keine letzte Szene gefunden")

    scene = load_json(LATEST_SCENE_PATH)
    text = scene.get("text", "")
    if not text:
        raise HTTPException(status_code=404, detail="Szene leer")

    engine = req.engine
    sett = load_json(SETTINGS_PATH)

    tokens = re.split(r"(\[[^\]]+\]):", text)
    segments = []
    current_speaker = "gm"
    
    if tokens[0].strip():
        segments.append(("gm", tokens[0].strip()))
        
    i = 1
    while i < len(tokens):
        raw_tag = tokens[i].strip("[]:")
        tag_lower = raw_tag.lower()
        if tag_lower in ["erzähler", "erzaehler", "narrator", "gm"]:
            current_speaker = "gm"
        elif tag_lower in ["dex"]:
            current_speaker = "dex"
        elif tag_lower in ["shiro"]:
            current_speaker = "shiro"
        elif tag_lower in ["godis", "runner"]:
            current_speaker = "godis"
        else:
            current_speaker = "gm"
            
        dialogue = tokens[i+1].strip() if i+1 < len(tokens) else ""
        if dialogue:
            segments.append((current_speaker, dialogue))
        i += 2

    if engine == "gemini":
        api_key = sett.get("gemini_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="Gemini API Key not set")
            
        pcm_chunks = []
        voices_map = sett.get("voices", {"gm": "Kore", "dex": "Charon", "shiro": "Zephyr", "godis": "Puck"})
        
        for spk, diag in segments:
            v_name = voices_map.get(spk, "Kore" if spk == "gm" else "Charon")
            try:
                chunk = call_gemini_tts(diag, v_name, api_key, sett.get("gemini_model", "gemini-3.8-flash-tts"))
                pcm_chunks.append(strip_wav_header(chunk))
            except Exception as e:
                raise HTTPException(status_code=502, detail=f"Gemini TTS error for {spk}: {str(e)}")
                
        combined_pcm = b"".join(pcm_chunks)
        header = wav_header(data_size=len(combined_pcm))
        return Response(content=header + combined_pcm, media_type="audio/wav")

    elif engine == "elevenlabs":
        api_key = sett.get("elevenlabs_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="ElevenLabs API Key not set")
            
        audio_chunks = []
        el_voices = sett.get("elevenlabs_voices", {
            "gm": "21m00Tcm4TlvDq8ikWAM",
            "dex": "AZnzlk1XvdvUeBnXmlld",
            "shiro": "EXAVITQu4vr4xnSDxMaL",
            "godis": "ErXwobaYiN019PkySvjV"
        })
        default_gm = el_voices.get("gm", "21m00Tcm4TlvDq8ikWAM")
        
        for spk, diag in segments:
            v_id = el_voices.get(spk, default_gm)
            try:
                model_id = sett.get("eleven_model", "eleven_multilingual_v2"); chunk = call_elevenlabs_tts(diag, v_id, api_key, model_id)
                audio_chunks.append(chunk)
            except Exception as e:
                raise HTTPException(status_code=502, detail=f"ElevenLabs TTS error for {spk}: {str(e)}")
                
        combined = b"".join(audio_chunks)
        return Response(content=combined, media_type="audio/mpeg")

    else:
        raise HTTPException(status_code=400, detail="Unknown TTS engine")


