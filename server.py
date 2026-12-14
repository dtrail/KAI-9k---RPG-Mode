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
import hashlib
import wave
import io
from urllib.parse import quote

app = FastAPI()

# Ensure directories
os.makedirs("/root/rpg_save", exist_ok=True)
os.makedirs("/root/rpg_save/assets", exist_ok=True)

STATE_PATH = "/root/rpg_save/state.json"
SETTINGS_PATH = "/root/rpg_save/settings.json"
LATEST_SCENE_PATH = "/root/rpg_save/latest_scene.json"
CHARACTERS_PATH = "/root/rpg_save/characters.json"
VOICE_CATALOG_PATH = "/root/rpg_save/voice_catalog.json"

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


# ---------------------------------------------------------------------------
# Character Voice Registry
# ---------------------------------------------------------------------------
# Every speaker (incl. the narrator) has a FIXED gender. The gender is part
# of the character identity - changing it later would silently swap voices,
# so it is set once and only editable in the WebUI character editor.
# genders: "male" | "female" | "neutral"  (German aliases m/w/d, männlich...)
#
# Unknown speakers are auto-registered from their scene tag
# ([Name|w|style...]: ...) or, if no gender is given, with gender "unknown"
# picked from the neutral/matched pool only after the GM fixes it.
# Voice assignment is DETERMINISTIC (hash of the normalized speaker key):
# the same character always gets the same base voice + same small style
# offsets - never re-rolled per scene.

GENDER_ALIASES = {
    "m": "male", "male": "male", "männlich": "male", "maennlich": "male", "mann": "male",
    "w": "female", "female": "female", "weiblich": "female", "frau": "female",
    "d": "neutral", "neutral": "neutral", "divers": "neutral", "nb": "neutral", "nonbinary": "neutral",
    "gm": "neutral", "erzähler": "neutral", "erzaehler": "neutral", "narrator": "neutral",
}

SPEAKER_ALIASES = {
    "erzähler": "gm", "erzaehler": "gm", "narrator": "gm", "gm": "gm",
    "godis": "godis", "runner": "godis", "spieler": "godis", "player_name": "godis", "player": "godis",
    "dex": "dex", "shiro": "shiro",
}

# Gemini prebuilt voices with known genders (fallback catalog; the GGUF of
# voice names is stable). Pitch is NOT a parameter on Gemini, so pitch/stylistic
# variation goes through speech_metadata.style instead (see call_gemini_tts).
GEMINI_VOICE_GENDERS = {
    # male
    "Puck": "male", "Charon": "male", "Fenrir": "male", "Orus": "male",
    "Enceladus": "male", "Iapetus": "male", "Umbriel": "male", "Algieba": "male",
    "Algenib": "male", "Rasalgethi": "male", "Alnilam": "male", "Schedar": "male",
    "Gacrux": "male", "Achird": "male", "Zubenelgenubi": "male", "Sadaltager": "male",
    # female
    "Kore": "female", "Leda": "female", "Aoede": "female", "Callirrhoe": "female",
    "Autonoe": "female", "Despina": "female", "Erinome": "female", "Laomedeia": "female",
    "Achernar": "female", "Pulcherrima": "female", "Vindemiatrix": "female",
    "Sadachbia": "female", "Sulafat": "female", "Zephyr": "female",
}

# Bundled ElevenLabs fallback pool (real IDs from the voices API, gendered).
# Used only when the live catalog is unavailable / empty.
ELEVENLABS_FALLBACK_VOICES = [
    {
        "voice_id": "CwhRBWXzGAHq8TQ4Fs17",
        "name": "Roger - Laid-Back, Casual, Resonant",
        "gender": "male",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "EXAVITQu4vr4xnSDxMaL",
        "name": "Sarah - Mature, Reassuring, Confident",
        "gender": "female",
        "age": "young",
        "accent": "american"
    },
    {
        "voice_id": "FGY2WhTYpPnrIDTdsKH5",
        "name": "Laura - Enthusiast, Quirky Attitude",
        "gender": "female",
        "age": "young",
        "accent": "american"
    },
    {
        "voice_id": "IKne3meq5aSn9XLyUdCD",
        "name": "Charlie - Deep, Confident, Energetic",
        "gender": "male",
        "age": "young",
        "accent": "australian"
    },
    {
        "voice_id": "JBFqnCBsd6RMkjVDRZzb",
        "name": "George - Warm, Captivating Storyteller",
        "gender": "male",
        "age": "middle_aged",
        "accent": "british"
    },
    {
        "voice_id": "N2lVS1w4EtoT3dr4eOWO",
        "name": "Callum - Husky Trickster",
        "gender": "male",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "SAz9YHcvj6GT2YYXdXww",
        "name": "River - Relaxed, Neutral, Informative",
        "gender": "neutral",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "SOYHLrjzK2X1ezoPC6cr",
        "name": "Harry - Fierce Warrior",
        "gender": "male",
        "age": "young",
        "accent": "american"
    },
    {
        "voice_id": "TX3LPaxmHKxFdv7VOQHJ",
        "name": "Liam - Energetic, Social Media Creator",
        "gender": "male",
        "age": "young",
        "accent": "american"
    },
    {
        "voice_id": "Xb7hH8MSUJpSbSDYk0k2",
        "name": "Alice - Clear, Engaging Educator",
        "gender": "female",
        "age": "middle_aged",
        "accent": "british"
    },
    {
        "voice_id": "XrExE9yKIg1WjnnlVkGX",
        "name": "Matilda - Knowledgable, Professional",
        "gender": "female",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "bIHbv24MWmeRgasZH58o",
        "name": "Will - Relaxed Optimist",
        "gender": "male",
        "age": "young",
        "accent": "american"
    },
    {
        "voice_id": "cgSgspJ2msm6clMCkdW9",
        "name": "Jessica - Playful, Bright, Warm",
        "gender": "female",
        "age": "young",
        "accent": "american"
    },
    {
        "voice_id": "cjVigY5qzO86Huf0OWal",
        "name": "Eric - Smooth, Trustworthy",
        "gender": "male",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "hpp4J3VqNfWAUOO0d1Us",
        "name": "Bella - Professional, Bright, Warm",
        "gender": "female",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "iP95p4xoKVk53GoZ742B",
        "name": "Chris - Charming, Down-to-Earth",
        "gender": "male",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "nPczCjzI2devNBz1zQrb",
        "name": "Brian - Deep, Resonant and Comforting",
        "gender": "male",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "onwK4e9ZLuTAKqWW03F9",
        "name": "Daniel - Steady Broadcaster",
        "gender": "male",
        "age": "middle_aged",
        "accent": "british"
    },
    {
        "voice_id": "pFZP5JQG7iQjIQuC4Bku",
        "name": "Lily - Velvety Actress",
        "gender": "female",
        "age": "middle_aged",
        "accent": "british"
    },
    {
        "voice_id": "pNInz6obpgDQGcFmaJgB",
        "name": "Adam - Dominant, Firm",
        "gender": "male",
        "age": "middle_aged",
        "accent": "american"
    },
    {
        "voice_id": "pqHfZKP75CvOlQylNhV4",
        "name": "Bill - Wise, Mature, Balanced",
        "gender": "male",
        "age": "old",
        "accent": "american"
    },
    {
        "voice_id": "wGcFBfKz5yUQqhqr0mVy",
        "name": "Maria Moody | Grandmotherly Storykeeper",
        "gender": "female",
        "age": "old",
        "accent": "american"
    },
    {
        "voice_id": "cPoqAvGWCPfCfyPMwe4z",
        "name": "Kallixis - Demon, Devil, Monster, Deep ",
        "gender": "male",
        "age": "old",
        "accent": "american"
    },
    {
        "voice_id": "oR4uRy4fHDUGGISL0Rev",
        "name": "Myrddin - Magical Narrator & Wise Mentor",
        "gender": "male",
        "age": "old",
        "accent": "german"
    }
]

# Seed characters: name -> fixed gender + optional fixed voices.
# godis = player character, male (state.json: "gender": "männlich").
# shiro = male per story log ("fängt ihn ab", "für nervös").
SEED_CHARACTERS = {
    "gm":    {"name": "Narrator", "gender": "female", "style": "ruhig, atmosphärisch, klar"},
    "dex":   {"name": "Dex", "gender": "male", "style": "trocken, misstrauisch, kurz angebunden"},
    "shiro": {"name": "Shiro", "gender": "male", "style": "nervös, schnell, unsicher"},
    "godis": {"name": "Godis", "gender": "male", "style": "direkt, knapp, selbstsicher"},
}


def normalize_gender(value, default="unknown"):
    if value is None:
        return default
    v = str(value).strip().lower()
    return GENDER_ALIASES.get(v, default)


def speaker_key_from_name(raw):
    """'[Dex|w|ruhig]: ...' -> ('dex', 'female', 'ruhig'). Plain names still work."""
    parts = [p.strip() for p in str(raw).replace('[', '').replace(']', '').split('|')]
    name = parts[0] if parts else ''
    gender = normalize_gender(parts[1]) if len(parts) > 1 else "unknown"
    style = parts[2] if len(parts) > 2 else None
    _nm = name.lower().replace('ä','ae').replace('ö','oe').replace('ü','ue').replace('ß','ss')
    key = SPEAKER_ALIASES.get(name.lower(), re.sub(r'[^a-z0-9]+', '_', _nm.strip('_')) or "gm")
    # Names with spaces/umlauts: keep a readable key but stable.
    if key == "gm" and name.lower() not in SPEAKER_ALIASES:
        _nm2 = normalize_speaker_name(name).lower().replace('ä','ae').replace('ö','oe').replace('ü','ue').replace('ß','ss')
        key = re.sub(r'[^a-z0-9]+', '_', _nm2).strip('_') or "gm"
    return key, gender, style


def normalize_speaker_name(name):
    return str(name).strip()


def load_characters():
    if os.path.exists(CHARACTERS_PATH):
        try:
            data = load_json(CHARACTERS_PATH)
            if isinstance(data, dict) and data:
                # Backfill seeds/defaults created by earlier versions.
                try:
                    sett = load_json(SETTINGS_PATH)
                except Exception:
                    sett = {}
                catalog = load_voice_catalog()
                changed = False
                for k in SEED_CHARACTERS:
                    if k not in data:
                        data[k] = dict(SEED_CHARACTERS[k]); changed = True
                for k, rec in data.items():
                    if not isinstance(rec, dict):
                        continue
                    for field, val in character_defaults(k, rec.get("gender", "unknown"), data).items():
                        if rec.get(field) is None:
                            rec[field] = val; changed = True
                    if not rec.get("gemini_voice"):
                        rec["gemini_voice"] = assign_voice(k, rec.get("gender", "unknown"), "gemini", sett, data, catalog); changed = True
                    if not rec.get("elevenlabs_voice"):
                        rec["elevenlabs_voice"] = assign_voice(k, rec.get("gender", "unknown"), "elevenlabs", sett, data, catalog); changed = True
                    if k == "gm" and rec.get("name") == "Erzähler":
                        rec["name"] = "Narrator"; changed = True
                if changed:
                    save_json(CHARACTERS_PATH, data)
                return data
        except Exception:
            pass
    chars = {k: dict(v) for k, v in SEED_CHARACTERS.items()}
    try:
        sett = load_json(SETTINGS_PATH)
    except Exception:
        sett = {}
    catalog = load_voice_catalog()
    for k, rec in chars.items():
        rec.update(character_defaults(k, rec.get("gender", "unknown"), chars))
        rec.setdefault("gemini_voice", assign_voice(k, rec.get("gender", "unknown"), "gemini", sett, chars, catalog))
        rec.setdefault("elevenlabs_voice", assign_voice(k, rec.get("gender", "unknown"), "elevenlabs", sett, chars, catalog))
    save_json(CHARACTERS_PATH, chars)
    return chars


def save_characters(chars):
    save_json(CHARACTERS_PATH, chars)


def _det_index(key, n):
    if n <= 0:
        return 0
    h = hashlib.sha256(key.encode('utf-8')).hexdigest()
    return int(h[:8], 16) % n


def _det_float(key, salt, lo, hi):
    h = hashlib.sha256(f"{key}:{salt}".encode('utf-8')).hexdigest()
    frac = int(h[:8], 16) / 0xFFFFFFFF
    return round(lo + frac * (hi - lo), 3)


def character_defaults(key, gender, chars):
    """Deterministic per-character offsets: same character, same offsets, every scene."""
    gender = normalize_gender(gender, "unknown")
    return {
        "pitch_factor": _det_float(key, "pitch", 0.94, 1.06),
        "speed": _det_float(key, "speed", 0.95, 1.05),
        "stability": _det_float(key, "stability", 0.45, 0.65),
        "similarity_boost": 0.75,
        "style_exaggeration": _det_float(key, "stylex", 0.0, 0.15),
    }


def assign_voice(key, gender, engine, sett, chars, catalog=None):
    """Pick a gender-matching base voice deterministically.

    Priority: explicit per-character override in settings/characters >
    gender-matched pool (Gemini known list / ElevenLabs live catalog) >
    any-gender pool > narrator default. Explicit settings always win, so
    existing manual mappings keep working.
    """
    gender = normalize_gender(gender, "unknown")
    char = chars.get(key, {}) if isinstance(chars, dict) else {}

    if engine == "gemini":
        explicit = (sett.get("voices") or {}).get(key) or char.get("gemini_voice")
        if explicit:
            # Gender guard: an explicit voice whose known gender contradicts a
            # FIXED character gender is ignored (that's how Dex ended up
            # female). "unknown" characters accept any explicit voice.
            known = GEMINI_VOICE_GENDERS.get(explicit)
            if gender != "unknown" and known is not None and known != gender:
                explicit = None
            else:
                return explicit
        pool = [v for v, g in GEMINI_VOICE_GENDERS.items() if g == gender]
        if not pool and gender == "unknown":
            pool = list(GEMINI_VOICE_GENDERS.keys())
        if pool:
            return pool[_det_index(key, len(pool))]
        return (sett.get("voices") or {}).get("gm", "Kore")

    # elevenlabs
    explicit = (sett.get("elevenlabs_voices") or {}).get(key) or char.get("elevenlabs_voice")
    if explicit:
        known = None
        if catalog and catalog.get("elevenlabs"):
            for v in catalog["elevenlabs"]:
                if v.get("voice_id") == explicit:
                    known = normalize_gender(v.get("gender"), "unknown")
                    break
        if known is None:
            for v in ELEVENLABS_FALLBACK_VOICES:
                if v.get("voice_id") == explicit:
                    known = normalize_gender(v.get("gender"), "unknown")
                    break
        if gender != "unknown" and known not in (None, "unknown") and known != gender:
            explicit = None
        else:
            return explicit
    voices = []
    if catalog and catalog.get("elevenlabs"):
        voices = catalog["elevenlabs"]
    if not voices:
        voices = ELEVENLABS_FALLBACK_VOICES
    pool = [v["voice_id"] for v in voices if normalize_gender(v.get("gender"), "unknown") == gender]
    if not pool and gender == "unknown":
        pool = [v["voice_id"] for v in voices]
    if pool:
        return pool[_det_index(key, len(pool))]
    return (sett.get("elevenlabs_voices") or {}).get("gm", "21m00Tcm4TlvDq8ikWAM")


def resolve_character(key, display_name, gender_hint, style_hint, sett, chars, catalog=None):
    """Return the character record, creating it on first sight (auto-register)."""
    if key not in chars:
        gender = normalize_gender(gender_hint, "unknown")
        rec = {"name": display_name or key, "gender": gender, "style": style_hint or ""}
        rec.update(character_defaults(key, gender, chars))
        rec["gemini_voice"] = assign_voice(key, gender, "gemini", sett, chars, catalog)
        rec["elevenlabs_voice"] = assign_voice(key, gender, "elevenlabs", sett, chars, catalog)
        chars[key] = rec
        save_characters(chars)
        return rec
    rec = chars[key]
    for field, val in character_defaults(key, rec.get("gender", "unknown"), chars).items():
        if rec.get(field) is None:
            rec[field] = val
    # First explicit gender/style in a tag fixes the record; never silently flip.
    changed = False
    if gender_hint and normalize_gender(gender_hint, "unknown") != "unknown" and rec.get("gender") in (None, "unknown"):
        rec["gender"] = normalize_gender(gender_hint)
        changed = True
    if style_hint and not rec.get("style"):
        rec["style"] = style_hint
        changed = True
    if changed:
        save_characters(chars)
    return rec


def load_voice_catalog():
    if os.path.exists(VOICE_CATALOG_PATH):
        try:
            data = load_json(VOICE_CATALOG_PATH)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"elevenlabs": [], "gemini": [{"name": k, "gender": v} for k, v in GEMINI_VOICE_GENDERS.items()], "updated_at": None}


def fetch_elevenlabs_voices(api_key):
    """Live voice discovery: GET /v2/voices (fallback /v1/voices). Gender comes from labels."""
    if not api_key:
        raise HTTPException(status_code=400, detail="ElevenLabs API Key not set")
    last_err = None
    for path in ("/v2/voices", "/v1/voices"):
        try:
            req = urllib.request.Request(
                f"https://api.elevenlabs.io{path}",
                headers={"xi-api-key": api_key, "Accept": "application/json"}, method="GET")
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            out = []
            for v in (data.get("voices") or []):
                labels = v.get("labels") or {}
                out.append({
                    "voice_id": v.get("voice_id"), "name": v.get("name"),
                    "gender": labels.get("gender") or v.get("gender") or "unknown",
                    "age": labels.get("age") or v.get("age") or "",
                    "accent": labels.get("accent") or v.get("accent") or "",
                    "description": v.get("description") or "",
                })
            return [v for v in out if v["voice_id"]]
        except Exception as e:
            last_err = e
    raise HTTPException(status_code=502, detail=f"ElevenLabs voice list failed: {last_err}")


def pitch_shift_pcm16(pcm, factor):
    """Tiny pitch shift for the ElevenLabs fallback path (no native pitch param).

    Resampling by linear interpolation; also shifts tempo slightly, which is
    acceptable for the small +/-6% factors used here. Keeps the SAME base
    voice recognizable as a *different person* sharing that voice.
    """
    if not pcm or abs(factor - 1.0) < 1e-6:
        return pcm
    import array as _array
    a = _array.array('h')
    a.frombytes(pcm[:len(pcm) - (len(pcm) % 2)])
    n = len(a)
    if n == 0:
        return pcm
    out_len = max(1, int(n / factor))
    out = _array.array('h', bytes(2 * out_len))
    for i in range(out_len):
        src = i * factor
        j = int(src)
        if j >= n - 1:
            out[i] = a[-1]
        else:
            frac = src - j
            out[i] = int(a[j] * (1 - frac) + a[j + 1] * frac)
            if out[i] > 32767: out[i] = 32767
            if out[i] < -32768: out[i] = -32768
    return out.tobytes()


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
    style: str = ""
    gender: str = ""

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


def call_gemini_tts(text: str, voice_name: str, api_key: str, model: str = "gemini-3.8-flash-tts", style: str = "") -> bytes:
    """Ruft Gemini Flash TTS auf und gibt WAV/PCM-Audio zurück.

    Pitch/style control: Gemini has no numeric pitch parameter - the delivery
    style travels in parts[].speech_metadata.style (newer models) and, as a
    fallback for older models, as a short direction prefix. AUDIO_L16 is
    requested explicitly so the chunk-joining pipeline (strip_wav_header)
    keeps working across model generations.
    """
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    part = {"text": text}
    if style:
        part["speech_metadata"] = {"style": style}
    payload = {
        "contents": [{"parts": [part]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "responseFormat": {"audio": {"mimeType": "AUDIO_L16"}},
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
            for pt in parts:
                inline = pt.get("inlineData", {})
                if inline and inline.get("mimeType", "").startswith("audio/"):
                    return base64.b64decode(inline.get("data", ""))
            # Surface API errors instead of returning the JSON as "audio".
            err = j.get("error") or {}
            raise HTTPException(status_code=502, detail=f"Gemini TTS returned no audio inline data: {err.get('message', 'unknown')}")
        except HTTPException:
            raise
        except json.JSONDecodeError:
            return raw


def call_elevenlabs_tts(text: str, voice_id: str, api_key: str, model_id: str = "eleven_multilingual_v2", voice_settings=None) -> bytes:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{quote(str(voice_id), safe='')}"
    body = {"text": text, "model_id": model_id, "output_format": "mp3_44100_128"}
    if voice_settings:
        body["voice_settings"] = voice_settings
    payload = json.dumps(body).encode("utf-8")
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
        <div class="tab active" onclick="switchTab('hud', this)">HUD & Stats</div>
        
        <div class="tab" onclick="switchTab('settings', this)">Settings</div>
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

            <h3 style="margin-top:15px;">Charakter-Stimmen (Gender ist fest)</h3>
            <div id="char-list" style="font-size:0.8rem; margin-bottom:8px;">Lade Charaktere…</div>
            <div style="display:flex; gap:4px; flex-wrap:wrap; margin-bottom:8px;">
              <input type="text" id="ch-name" placeholder="Name (z.B. Mirek)" style="flex:1; min-width:110px;">
              <select id="ch-gender" style="background:#111; color:#fff; border:1px solid #333;">
                <option value="male">männlich</option><option value="female">weiblich</option><option value="neutral">divers/neutral</option><option value="unknown">unbekannt</option>
              </select>
              <input type="text" id="ch-style" placeholder="Stil (optional, z.B. leise, gehetzt)" style="flex:1; min-width:120px;">
              <button onclick="saveCharacter()" style="background:#00ffcc;color:#000;">+ Charakter speichern</button>
            </div>
            <button onclick="refreshVoices()" class="secondary" style="font-size:0.75rem;">🔄 ElevenLabs-Stimmen per API laden</button>
            <span id="voice-status" style="font-size:0.75rem; opacity:0.8;"></span>

            <h3 style="margin-top:15px;">Visual Novel Mode</h3>
            <label><input type="checkbox" id="vn-toggle"  checked> VN-Porträts & Dialogbox anzeigen</label>
        </div>
    </div>

<script>
function switchTab(name, el) {
    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    if (el) el.classList.add('active');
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

async function saveSettings(skipLoad) {
    let settings = {
        audio_enabled: document.getElementById('audio-toggle').checked,
        tts_engine: document.getElementById('tts-engine').value,
        gemini_api_key: document.getElementById('gemini-key').value,
        elevenlabs_api_key: document.getElementById('el-key').value,
        // voices/elevenlabs_voices intentionally omitted: server-side merge keeps stored maps.
        visual_novel_mode: document.getElementById('vn-toggle').checked,
        gemini_model: document.getElementById('tts-model-gemini').value,
        eleven_model: document.getElementById('tts-model-eleven').value,
        elevenlabs_subscription: document.getElementById('elevenlabs-sub').checked,

    };
    await fetch('/api/settings', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(settings)
    });
    if (!skipLoad) loadData();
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


let allCharacters = {};
function esc(s){return String(s==null?'':s).replace(/[&<>"']/g,function(ch){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch];});}
async function loadCharacters() {
    try {
        let res = await fetch('/api/characters');
        allCharacters = await res.json();
        let html = '';
        for (let [key, c] of Object.entries(allCharacters)) {
            let g = {'male':'♂ m','female':'♀ w','neutral':'⚧ d','unknown':'?'}[c.gender] || c.gender;
            html += '<div style="border:1px solid #1a2642; border-radius:4px; padding:6px; margin-bottom:4px;">'
                  + '<b>' + esc(c.name||key) + '</b> [' + esc(key) + '] · ' + esc(g)
                  + (c.style ? ' · <i>' + esc(c.style) + '</i>' : '')
                  + '<br><span style="opacity:0.8">Gemini: ' + esc(c.resolved_gemini_voice||'-') + ' · ElevenLabs: ' + esc(c.resolved_elevenlabs_voice||'-')
                  + ' · Pitch ×' + esc(c.pitch_factor||1) + ' · Speed ×' + esc(c.speed||1) + '</span>'
                  + '<br><button class="secondary" data-reset-voice="' + esc(key) + '" style="font-size:0.7rem; padding:3px 8px;">🎲 Stimme neu würfeln (Gender bleibt)</button>'
                  + '</div>';
        }
        let listEl = document.getElementById('char-list');
        listEl.innerHTML = html || 'Noch keine Charaktere.';
        listEl.querySelectorAll('[data-reset-voice]').forEach(function(btn){
            btn.addEventListener('click', function(){ resetCharVoice(btn.getAttribute('data-reset-voice')); });
        });
    } catch(e) { document.getElementById('char-list').innerText = 'Fehler: ' + e; }
}
async function saveCharacter() {
    let name = document.getElementById('ch-name').value.trim();
    if (!name) { alert('Bitte Namen eingeben.'); return; }
    let body = {name: name, gender: document.getElementById('ch-gender').value, style: document.getElementById('ch-style').value.trim()};
    let res = await fetch('/api/characters', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
    let data = await res.json();
    if (!res.ok) { alert('Fehler: ' + (data.detail || res.status)); return; }
    document.getElementById('ch-name').value = ''; document.getElementById('ch-style').value = '';
    loadCharacters();
}
async function resetCharVoice(key) {
    let res = await fetch('/api/characters/reset_voices', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({key: key})});
    if (!res.ok) { alert('Fehler beim Neu-Würfeln.'); return; }
    loadCharacters();
}
async function refreshVoices() {
    let st = document.getElementById('voice-status'); st.innerText = 'Lade Stimmen…';
    await saveSettings(true);
    let res = await fetch('/api/voices/refresh', {method:'POST'});
    let data = await res.json().catch(()=>({}));
    if (!res.ok) { st.innerText = 'Fehler: ' + (data.detail || res.status); return; }
    st.innerText = '✅ ' + data.count + ' ElevenLabs-Stimmen geladen.';
    loadCharacters();
}

loadData();
loadCharacters();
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
    # Merge over existing settings so partial UI posts never wipe API keys
    # or per-character voice overrides registered in characters.json.
    try:
        current = load_json(SETTINGS_PATH)
    except Exception:
        current = {}
    if not isinstance(current, dict):
        current = {}
    merged = dict(current)
    for k, v in data.items():
        if k in ("voices", "elevenlabs_voices") and isinstance(v, dict) and isinstance(current.get(k), dict):
            m = dict(current[k]); m.update({kk: vv for kk, vv in v.items() if vv})
            merged[k] = m
        elif k == "characters":
            continue  # registry lives in characters.json, never in settings
        else:
            merged[k] = v
    # Never let an empty string from the form erase a stored key on a
    # settings-only save... except explicit engine/model changes still apply.
    for k in ("gemini_api_key", "elevenlabs_api_key"):
        if not data.get(k) and current.get(k):
            merged[k] = current[k]
    save_json(SETTINGS_PATH, merged)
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
    raw_speaker = req.speaker or "gm"
    key, tag_gender, tag_style = speaker_key_from_name(raw_speaker)
    chars = load_characters()
    catalog = load_voice_catalog()
    rec = resolve_character(key, raw_speaker.split('|')[0].replace('[', '').replace(']', '').strip(),
                             req.gender or tag_gender, req.style or tag_style, sett, chars, catalog)
    gender = rec.get("gender", "unknown")
    style = req.style or tag_style or rec.get("style", "")
    pitch = float(rec.get("pitch_factor", 1.0) or 1.0)

    if engine == "gemini":
        api_key = sett.get("gemini_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="Gemini API Key not set in WebUI Settings")
        voice_name = assign_voice(key, gender, "gemini", sett, chars, catalog)
        style_text = style
        if abs(pitch - 1.0) > 0.005:
            direction = "lower pitch" if pitch < 1.0 else "higher pitch"
            style_text = (style_text + f", {direction}").strip(", ")
        try:
            audio = call_gemini_tts(req.text, voice_name, api_key, sett.get("gemini_model", "gemini-3.8-flash-tts"), style_text)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Gemini TTS error: {str(e)}")
        return Response(content=audio, media_type="audio/wav")

    elif engine == "elevenlabs":
        api_key = sett.get("elevenlabs_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="ElevenLabs API Key not set in WebUI Settings")
        voice_id = assign_voice(key, gender, "elevenlabs", sett, chars, catalog)
        vs = {
            "stability": float(rec.get("stability", 0.55)),
            "similarity_boost": float(rec.get("similarity_boost", 0.75)),
            "style": float(rec.get("style_exaggeration", 0.0)),
            "speed": float(rec.get("speed", 1.0)),
            "use_speaker_boost": True,
        }
        try:
            audio = call_elevenlabs_tts(req.text, voice_id, api_key, sett.get("eleven_model", "eleven_multilingual_v2"), vs)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"ElevenLabs TTS error: {str(e)}")
        return Response(content=audio, media_type="audio/mpeg")

    else:
        raise HTTPException(status_code=400, detail="Unknown TTS engine")


@app.get("/api/characters")
def api_get_characters():
    """Character voice registry: fixed gender + resolved voices + style offsets."""
    chars = load_characters()
    sett = load_json(SETTINGS_PATH)
    catalog = load_voice_catalog()
    out = {}
    for key, rec in chars.items():
        gender = rec.get("gender", "unknown")
        item = dict(rec)
        item["resolved_gemini_voice"] = assign_voice(key, gender, "gemini", sett, chars, catalog)
        item["resolved_elevenlabs_voice"] = assign_voice(key, gender, "elevenlabs", sett, chars, catalog)
        out[key] = item
    return out


@app.post("/api/characters")
def api_save_character(data: dict):
    """Create/update one character. Gender is fixed once set (unless explicitly reset with force)."""
    key_raw = str(data.get("key") or data.get("name") or "").strip()
    if not key_raw:
        raise HTTPException(status_code=400, detail="Character key/name required")
    key, tag_gender, tag_style = speaker_key_from_name(key_raw)
    chars = load_characters()
    sett = load_json(SETTINGS_PATH)
    catalog = load_voice_catalog()
    display = str(data.get("name") or key_raw.split('|')[0]).strip()
    gender_in = normalize_gender(data.get("gender") or tag_gender, "unknown")
    existing = chars.get(key)
    if existing and existing.get("gender") not in (None, "unknown") and gender_in != "unknown" and gender_in != existing.get("gender") and not data.get("force"):
        raise HTTPException(status_code=409, detail=f"Gender for '{key}' is fixed as {existing.get('gender')} - set force=true to change")
    rec = dict(existing or {})
    rec["name"] = display or rec.get("name") or key
    if gender_in != "unknown":
        rec["gender"] = gender_in
    rec.setdefault("gender", "unknown")
    for field in ("style", "gemini_voice", "elevenlabs_voice"):
        if data.get(field) is not None:
            rec[field] = data.get(field)
    for field in ("pitch_factor", "speed", "stability", "similarity_boost", "style_exaggeration"):
        if data.get(field) is not None:
            try:
                rec[field] = float(data[field])
            except Exception:
                pass
    # Fill deterministic defaults + resolved voices for new characters.
    for field, val in character_defaults(key, rec["gender"], chars).items():
        rec.setdefault(field, val)
    if not rec.get("gemini_voice"):
        rec["gemini_voice"] = assign_voice(key, rec["gender"], "gemini", sett, chars, catalog)
    if not rec.get("elevenlabs_voice"):
        rec["elevenlabs_voice"] = assign_voice(key, rec["gender"], "elevenlabs", sett, chars, catalog)
    chars[key] = rec
    save_characters(chars)
    return {"success": True, "character": rec}


@app.delete("/api/characters/{key}")
def api_delete_character(key: str):
    chars = load_characters()
    if key in ("gm", "godis"):
        raise HTTPException(status_code=400, detail="Core characters (gm/godis) cannot be deleted")
    chars.pop(key, None)
    save_characters(chars)
    return {"success": True}


@app.get("/api/voices")
def api_get_voices():
    """Voice catalog: ElevenLabs live list (cached refresh) + bundled Gemini list."""
    return load_voice_catalog()


@app.post("/api/voices/refresh")
def api_refresh_voices():
    """Fetch the REAL available ElevenLabs voices for the stored key (initial-run discovery)."""
    sett = load_json(SETTINGS_PATH)
    voices = fetch_elevenlabs_voices(sett.get("elevenlabs_api_key", ""))
    catalog = {
        "elevenlabs": voices,
        "gemini": [{"name": k, "gender": v} for k, v in GEMINI_VOICE_GENDERS.items()],
        "updated_at": __import__("datetime").datetime.now().isoformat(),
    }
    save_json(VOICE_CATALOG_PATH, catalog)
    return {"success": True, "count": len(voices), "voices": voices}


@app.post("/api/characters/reset_voices")
def api_reset_character_voices(data: dict):
    """Re-roll deterministic voice assignment for ONE character (gender stays fixed)."""
    key = str(data.get("key") or "").strip().lower()
    chars = load_characters()
    if key not in chars:
        raise HTTPException(status_code=404, detail="Character not found")
    sett = load_json(SETTINGS_PATH)
    catalog = load_voice_catalog()
    gender = chars[key].get("gender", "unknown")
    # Remove explicit overrides for this key so the pool assignment re-runs.
    for mkey in ("voices", "elevenlabs_voices"):
        if isinstance(sett.get(mkey), dict):
            sett[mkey].pop(key, None)
    chars[key].pop("gemini_voice", None)
    chars[key].pop("elevenlabs_voice", None)
    chars[key]["gemini_voice"] = assign_voice(key, gender, "gemini", sett, chars, catalog)
    chars[key]["elevenlabs_voice"] = assign_voice(key, gender, "elevenlabs", sett, chars, catalog)
    save_json(SETTINGS_PATH, sett)
    save_characters(chars)
    return {"success": True, "character": chars[key]}


@app.post("/api/tts_scene")
def api_tts_scene(req: TTSSceneRequest):
    """Vertont die letzte gespeicherte Szene (latest_scene.json).

    Speaker state machine: every [Tag]: block switches the active speaker.
    Supported tag forms:
      [Erzähler]: ...            [Dex]: ...
      [Name|m|style text]: ...   [Name|w]: ...   [Name|d|leise, gehetzt]: ...
    Unknown names are auto-registered (gender from the tag if present,
    otherwise "unknown" -> any-voice pool) and keep their voice forever.
    NACH jedem NPC-Dialog muss wieder [Erzähler]: kommen, sonst redet der
    Erzähler mit der Stimme des NPCs weiter (bekannter Bug, s. Template).
    """
    if not os.path.exists(LATEST_SCENE_PATH):
        raise HTTPException(status_code=404, detail="Keine letzte Szene gefunden")

    scene = load_json(LATEST_SCENE_PATH)
    text = scene.get("text", "")
    if not text:
        raise HTTPException(status_code=404, detail="Szene leer")

    engine = req.engine
    sett = load_json(SETTINGS_PATH)
    chars = load_characters()
    catalog = load_voice_catalog()

    tokens = re.split(r"(\[[^\]]+\]):", text)
    segments = []  # (key, display_name, gender_hint, style_hint, dialogue)
    current = ("gm", "Narrator", "female", chars.get("gm", {}).get("style", ""))
    if tokens and tokens[0].strip():
        segments.append((current[0], current[1], current[2], current[3], tokens[0].strip()))

    i = 1
    while i < len(tokens):
        raw_tag = tokens[i].strip()
        key, gender_hint, style_hint = speaker_key_from_name(raw_tag)
        display = raw_tag.strip('[]').split('|')[0].strip()
        if key == "gm":
            current = ("gm", "Narrator", "female", chars.get("gm", {}).get("style", ""))
        else:
            current = (key, display, gender_hint, style_hint or "")
        dialogue = tokens[i + 1].strip() if i + 1 < len(tokens) else ""
        if dialogue:
            segments.append((current[0], current[1], current[2], current[3], dialogue))
        i += 2

    # Register/resolve every speaker up front (persisted in characters.json).
    resolved = {}
    for key, display, gender_hint, style_hint, _diag in segments:
        if key not in resolved:
            resolved[key] = resolve_character(key, display, gender_hint, style_hint or None, sett, chars, catalog)

    if engine == "gemini":
        api_key = sett.get("gemini_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="Gemini API Key not set")
        pcm_chunks = []
        for key, _display, _gh, style_hint, diag in segments:
            rec = resolved[key]
            gender = rec.get("gender", "unknown")
            v_name = assign_voice(key, gender, "gemini", sett, chars, catalog)
            style_text = style_hint or rec.get("style", "")
            pitch = float(rec.get("pitch_factor", 1.0) or 1.0)
            if abs(pitch - 1.0) > 0.005:
                direction = "lower pitch" if pitch < 1.0 else "higher pitch"
                style_text = (style_text + f", {direction}").strip(", ")
            try:
                chunk = call_gemini_tts(diag, v_name, api_key, sett.get("gemini_model", "gemini-3.8-flash-tts"), style_text)
            except Exception as e:
                raise HTTPException(status_code=502, detail=f"Gemini TTS error for {key}: {str(e)}")
            raw_pcm = strip_wav_header(chunk)
            # Small deterministic pitch nudge so two characters sharing one
            # base voice still sound like different people. Clamped!
            pf = max(0.9, min(1.1, pitch))
            if abs(pf - 1.0) > 0.005:
                raw_pcm = pitch_shift_pcm16(raw_pcm, pf)
            pcm_chunks.append(raw_pcm)
        combined_pcm = b"".join(pcm_chunks)
        header = wav_header(data_size=len(combined_pcm))
        return Response(content=header + combined_pcm, media_type="audio/wav")

    elif engine == "elevenlabs":
        api_key = sett.get("elevenlabs_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="ElevenLabs API Key not set")
        audio_chunks = []
        model_id = sett.get("eleven_model", "eleven_multilingual_v2")
        for key, _display, _gh, _sh, diag in segments:
            rec = resolved[key]
            gender = rec.get("gender", "unknown")
            v_id = assign_voice(key, gender, "elevenlabs", sett, chars, catalog)
            vs = {
                "stability": float(rec.get("stability", 0.55)),
                "similarity_boost": float(rec.get("similarity_boost", 0.75)),
                "style": float(rec.get("style_exaggeration", 0.0)),
                "speed": float(rec.get("speed", 1.0)),
                "use_speaker_boost": True,
            }
            try:
                chunk = call_elevenlabs_tts(diag, v_id, api_key, model_id, vs)
            except Exception as e:
                raise HTTPException(status_code=502, detail=f"ElevenLabs TTS error for {key}: {str(e)}")
            audio_chunks.append(chunk)
        combined = b"".join(audio_chunks)
        return Response(content=combined, media_type="audio/mpeg")

    else:
        raise HTTPException(status_code=400, detail="Unknown TTS engine")

