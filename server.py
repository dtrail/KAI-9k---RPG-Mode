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

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard  # noqa: E402
import mapview  # noqa: E402
import providers  # noqa: E402
import rpgpaths  # noqa: E402
import scene_tags  # noqa: E402

app = FastAPI()

STATE_PATH = rpgpaths.STATE_PATH
SETTINGS_PATH = rpgpaths.SETTINGS_PATH
LATEST_SCENE_PATH = rpgpaths.LATEST_SCENE_PATH
CHARACTERS_PATH = rpgpaths.CHARACTERS_PATH
VOICE_CATALOG_PATH = rpgpaths.VOICE_CATALOG_PATH

# Cheapest adequate model first. The WebUI replaces these lists with the
# models the provider actually offers for the stored key (/api/models).
GEMINI_TTS_MODELS = ["gemini-2.5-flash-preview-tts", "gemini-2.5-pro-preview-tts"]
ELEVEN_MODELS = ["eleven_flash_v2_5", "eleven_turbo_v2_5", "eleven_multilingual_v2", "eleven_v3"]

DEFAULT_SETTINGS = {
    "audio_enabled": False,
    "tts_engine": "gemini",  # 'gemini', 'elevenlabs', 'edge', 'azure', 'local', 'off'
    "azure_api_key": "",
    "azure_region": "westeurope",
    "images_enabled": False,
    "image_engine": "pollinations",  # 'pollinations', 'cloudflare', 'gemini', 'off'
    "image_style": providers.DEFAULT_IMAGE_STYLE,
    "cloudflare_account_id": "",
    "cloudflare_api_token": "",
    "pollinations_token": "",
    "gemini_image_model": providers.GEMINI_IMAGE_MODELS[0],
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
    "visual_novel_mode": True,
    "auto_narrate": True,
    "gemini_model": GEMINI_TTS_MODELS[0],
    "eleven_model": "eleven_multilingual_v2",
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
    "w": "female", "f": "female", "female": "female", "weiblich": "female", "frau": "female",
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
# variation goes through a spoken style direction instead (see call_gemini_tts).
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

    if engine in ("edge", "azure", "local"):
        if engine == "local":
            table = {k: v.get("gender", "unknown") for k, v in (catalog or {}).get("local", {}).items()} \
                or {k: v["gender"] for k, v in providers.local_voices().items()}
        else:
            table = providers.neural_voices(engine)
        field = "local_voice" if engine == "local" else "neural_voice"
        explicit = char.get(field)
        if explicit in table and (gender == "unknown" or table[explicit] == gender):
            return explicit
        pool = sorted(v for v, g in table.items() if g == gender) or sorted(table)
        if not pool:
            return None
        if key == "gm" and engine != "local":
            return "de-DE-ConradNeural" if gender != "female" else "de-DE-KatjaNeural"
        return pool[_det_index(key, len(pool))]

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


rpgpaths.ensure_save_dir()


def _guard_loop():
    """Keep the runtime copy pristine while the server runs (code already in memory)."""
    import threading
    def loop():
        while True:
            try:
                guard.check()
            except Exception as e:  # never kill the server over the guard
                print(f"guard error: {e}", flush=True)
            threading.Event().wait(60)
    threading.Thread(target=loop, name="code-guard", daemon=True).start()


_guard_loop()

if not os.path.exists(SETTINGS_PATH):
    rpgpaths.save_json(SETTINGS_PATH, DEFAULT_SETTINGS)

class TTSRequest(BaseModel):
    text: str
    speaker: str = "gm"
    engine: str = ""  # empty = engine from settings
    style: str = ""
    gender: str = ""

class TTSSceneRequest(BaseModel):
    engine: str = ""  # empty = engine from settings


def load_json(path):
    data = rpgpaths.load_json(path)
    if data is None:
        raise HTTPException(status_code=500, detail=f"{os.path.basename(path)} fehlt oder ist kein gültiges JSON")
    return data

def save_json(path, data):
    rpgpaths.save_json(path, data)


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


def _http_json(req, timeout=60):
    """urlopen that surfaces the provider's error body instead of a bare 'HTTP Error 400'."""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read(), resp.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        raise HTTPException(status_code=502, detail=f"HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        raise HTTPException(status_code=502, detail=f"Netzwerkfehler: {e.reason}")
    except (TimeoutError, OSError) as e:  # read timeout on slow mobile data, connection reset
        raise HTTPException(status_code=504, detail=f"Zeitüberschreitung/Netzwerk: {e}")


def _json_or_502(raw, label):
    try:
        return json.loads(raw)
    except ValueError:
        raise HTTPException(status_code=502, detail=f"{label}: keine gültige Antwort ({raw[:120]!r})")


def gemini_groups(items):
    """Split [(label, voice, style, text)] into runs with at most 2 different speakers:
    Gemini TTS can voice 2 speakers in ONE request (saves daily request quota)."""
    groups, cur, names = [], [], []
    for it in items:
        if it[0] not in names and len(names) == 2:
            groups.append(cur)
            cur, names = [], []
        if it[0] not in names:
            names.append(it[0])
        cur.append(it)
    if cur:
        groups.append(cur)
    return groups


def call_gemini_multi(group, api_key: str, model: str = GEMINI_TTS_MODELS[0]):
    """One request for a run with 1-2 speakers -> (pcm, rate). Styles go into the line text."""
    speakers = []
    for label, voice, _s, _t in group:
        if label not in [x[0] for x in speakers]:
            speakers.append((label, voice))
    if len(speakers) == 1:
        label, voice, style, _ = group[0]
        return call_gemini_tts(" ".join(t for *_x, t in group), voice, api_key, model, style)
    lines = "\n".join(f"{label}: {f'({style}) ' if style else ''}{t}" for label, _v, style, t in group)
    prompt = f"TTS the following conversation between {speakers[0][0]} and {speakers[1][0]}:\n{lines}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"multiSpeakerVoiceConfig": {
            "speakerVoiceConfigs": [{"speaker": label, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}
                                    for label, voice in speakers]}}},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(model, safe='-._')}:generateContent"
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key}, method="POST")
    return _gemini_audio(_json_or_502(_http_json(req)[0], "Gemini TTS"))


def _gemini_audio(j):
    for pt in (j.get("candidates") or [{}])[0].get("content", {}).get("parts", []):
        inline = pt.get("inlineData") or {}
        mime = inline.get("mimeType", "")
        if inline.get("data") and mime.startswith("audio/"):
            m = re.search(r"rate=(\d+)", mime)
            return strip_wav_header(base64.b64decode(inline["data"])), int(m.group(1)) if m else 24000
    err = (j.get("error") or {}).get("message") or json.dumps(j)[:300]
    raise HTTPException(status_code=502, detail=f"Gemini TTS lieferte kein Audio: {err}")


def call_gemini_tts(text: str, voice_name: str, api_key: str, model: str = GEMINI_TTS_MODELS[0], style: str = ""):
    """Gemini TTS -> (raw PCM16 mono bytes, sample_rate).

    Gemini has no pitch/style parameter: delivery is steered by a short
    natural-language direction in front of the text ("Say calmly: ...").
    The API answers with inline audio/L16 PCM (24 kHz by default).
    """
    prompt = f"Say in this tone ({style}): {text}" if style else text
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(model, safe='-._')}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice_name}}},
        },
    }
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key}, method="POST")
    raw, _ctype = _http_json(req)
    return _gemini_audio(_json_or_502(raw, "Gemini TTS"))


def call_elevenlabs_tts(text: str, voice_id: str, api_key: str, model_id: str = "eleven_multilingual_v2", voice_settings=None) -> bytes:
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{quote(str(voice_id), safe='')}?output_format=mp3_44100_128"
    body = {"text": text, "model_id": model_id}
    if voice_settings:
        body["voice_settings"] = voice_settings
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "xi-api-key": api_key, "Accept": "audio/mpeg"},
        method="POST")
    raw, _ctype = _http_json(req)
    return raw


def list_gemini_tts_models(api_key):
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
        headers={"x-goog-api-key": api_key}, method="GET")
    raw, _ = _http_json(req, timeout=20)
    names = [m.get("name", "").split("/")[-1] for m in _json_or_502(raw, "Gemini Modelle").get("models", [])]
    return sorted({n for n in names if "tts" in n.lower()})


def list_elevenlabs_models(api_key):
    req = urllib.request.Request("https://api.elevenlabs.io/v1/models",
                                 headers={"xi-api-key": api_key}, method="GET")
    raw, _ = _http_json(req, timeout=20)
    return [m.get("model_id") for m in _json_or_502(raw, "ElevenLabs Modelle") if m.get("can_do_text_to_speech", True) and m.get("model_id")]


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
            <div id="stat-rows">Lade Spielstand…</div>
            <div class="stat-row"><span>Status:</span> <strong id="c-pause" style="color:var(--accent2)">–</strong></div>
            <button onclick="togglePause()">Pause / Unpause</button>
        </div>

        <div class="card" id="vn-box">
            <h3>Letzte Szene</h3>
            <div id="vn-text" class="vn-dialog" style="margin-left:0">Warte auf Game Master Input…</div>
            <div style="margin-top:8px; display:flex; gap:6px; flex-wrap:wrap; align-items:center;">
                <button onclick="playLatest(true)" style="font-size:0.75rem;">🔊 Letzte Szene vertonen</button>
                <button onclick="stopAudio()" class="secondary" style="font-size:0.75rem;">⏹ Stop</button>
                <label style="margin:0;"><input type="checkbox" id="auto-narrate" onchange="saveSettings(true)"> Neue Szenen automatisch vertonen</label>
            </div>
            <div id="tts-status" style="font-size:0.75rem; opacity:0.8; margin-top:4px;"></div>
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
                </select>
            </div>
            <div style="margin-bottom:12px;">
                <label>ElevenLabs Modell:</label><br>
                <select id="tts-model-eleven" style="width:100%; padding:6px; background:#111; color:#fff; border:1px solid #333;">
                </select>
            </div>
            <button onclick="loadModels(true)" class="secondary" style="font-size:0.75rem;">🔄 Verfügbare Modelle per API laden</button>
            <span id="model-status" style="font-size:0.75rem; opacity:0.8;"></span><br><br>
            <label><input type="checkbox" id="audio-toggle" > Audio-Vertonung aktivieren</label><br><br>
            <label>TTS Engine:</label><br>
            <select id="tts-engine"  style="width:100%">
                <option value="gemini">Gemini Flash TTS (Default, Free Tier)</option>
                <option value="elevenlabs">ElevenLabs Cloud</option>
                <option value="edge">Edge-Stimmen (gratis, ohne Key, inoffiziell)</option>
                <option value="azure">Azure Speech (Free Tier F0, Key nötig)</option>
                <option value="local">Lokal auf dem Handy (Piper, offline, gratis)</option>
                <option value="off">Aus</option>
            </select>
            <div id="local-status" style="font-size:0.75rem; opacity:0.8; margin-top:4px;"></div><br>
            <label>Gemini API Key:</label>
            <input type="password" id="gemini-key" autocomplete="off" placeholder="Gemini API Key hier eintragen" style="width:100%" ><br><br>
            <label>ElevenLabs API Key:</label>
            <input type="password" id="el-key" autocomplete="off" placeholder="xi-api-key hier eintragen" style="width:100%">
            <br><br>
            <label>Azure Speech Key / Region:</label>
            <div style="display:flex; gap:4px;">
              <input type="password" id="azure-key" autocomplete="off" placeholder="Azure Speech Key" style="flex:2">
              <input type="text" id="azure-region" placeholder="westeurope" style="flex:1">
            </div><br>
            <h3 style="margin-top:10px;">Szenenbilder</h3>
            <label><input type="checkbox" id="images-toggle"> Bilder aktivieren (Porträts, Orte, Szenen)</label><br><br>
            <label>Bild-Engine:</label><br>
            <select id="image-engine" style="width:100%">
                <option value="pollinations">Pollinations (gratis, ohne Key, mit Wasserzeichen)</option>
                <option value="cloudflare">Cloudflare Workers AI FLUX (Gratis-Kontingent pro Tag)</option>
                <option value="gemini">Gemini Bild (Gemini Key, Free Tier nicht garantiert)</option>
            </select><br><br>
            <label>Bildstil (wird an jeden Prompt angehängt):</label>
            <input type="text" id="image-style" style="width:100%"><br><br>
            <label>Cloudflare Account-ID / API-Token:</label>
            <div style="display:flex; gap:4px;">
              <input type="text" id="cf-account" placeholder="Account-ID" style="flex:1">
              <input type="password" id="cf-token" autocomplete="off" placeholder="API-Token (Workers AI)" style="flex:1">
            </div><br>
            <label>Pollinations Token (optional):</label>
            <input type="password" id="poll-token" autocomplete="off" placeholder="optional" style="width:100%"><br><br>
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

const GEMINI_FALLBACK = """ + json.dumps(GEMINI_TTS_MODELS) + """;
const ELEVEN_FALLBACK = """ + json.dumps(ELEVEN_MODELS) + """;
let settingsCache = {};

function fillSelect(id, models, selected) {
    let sel = document.getElementById(id);
    let list = models.slice();
    // an unknown stored model (e.g. an invented name from an old version) is dropped, not kept selected
    sel.innerHTML = list.map(m => '<option value="' + esc(m) + '">' + esc(m) + '</option>').join('');
    sel.value = (selected && list.includes(selected)) ? selected : list[0];
}

async function loadModels(fromApi) {
    let st = document.getElementById('model-status');
    let g = GEMINI_FALLBACK, e = ELEVEN_FALLBACK;
    if (fromApi) {
        st.innerText = 'Lade Modelle…';
        await saveSettings(true);
        try {
            let data = await (await fetch('/api/models')).json();
            g = data.gemini; e = data.elevenlabs;
            let errs = Object.entries(data.errors || {}).map(([k, v]) => k + ': ' + v);
            st.innerText = errs.length ? ('⚠ ' + errs.join(' | ')) : '✅ ' + g.length + ' Gemini-TTS / ' + e.length + ' ElevenLabs-Modelle';
        } catch (err) { st.innerText = 'Fehler: ' + err; }
    }
    fillSelect('tts-model-gemini', g, settingsCache.gemini_model);
    fillSelect('tts-model-eleven', e, settingsCache.eleven_model);
    try {
        let h = await (await fetch('/api/health')).json();
        let ls = document.getElementById('local-status');
        ls.innerText = (h.local_voices.length ? '✅ Lokale Stimmen: ' + h.local_voices.join(', ') : '⚪ Keine lokale Stimme installiert')
            + ' • ' + (h.edge_ready ? '✅ edge-tts bereit' : '⚪ edge-tts fehlt')
            + ((h.local_voices.length && h.edge_ready) ? '' : ' → Installation: sh /root/rpg/install_local_tts.sh');
    } catch (err) {}
}

function statRow(label, value) {
    return '<div class="stat-row"><span>' + esc(label) + ':</span> <strong>' + esc(value) + '</strong></div>';
}

async function loadData() {
    await loadStatus();
    await loadSettingsForm();
}

async function loadStatus() {
    try {
        let data = await (await fetch('/api/state')).json();
        let p = data.player || data;   // Neon Ash saves nest the character under "player"
        let loc = (data.location && data.location.name) || data.location;
        let rows = '';
        if (p.name) rows += statRow('Runner', p.name + (p.archetype ? ' (' + p.archetype + ')' : ''));
        if (p.hp !== undefined) rows += statRow('HP', p.hp + ' / ' + (p.max_hp ?? p.hp));
        if (p.credits !== undefined) rows += statRow('Credits', p.credits + ' Cr');
        let ess = p.essence ?? p.essenz;
        if (ess !== undefined) rows += statRow('Essenz', ess + (p.max_essence ? ' / ' + p.max_essence : ''));
        if (p.xp !== undefined) rows += statRow('XP', p.xp);
        if (p.edge !== undefined) rows += statRow('Edge', p.edge + (p.max_edge !== undefined ? ' / ' + p.max_edge : ''));
        if (p.ip !== undefined) rows += statRow('IP', p.ip);
        if (p.humanity !== undefined) rows += statRow('Menschlichkeit', p.humanity + (p.max_humanity ? ' / ' + p.max_humanity : ''));
        if (p.luck && p.luck.cur !== undefined) rows += statRow('Glück', p.luck.cur + ' / ' + p.luck.max);
        if (p.armor !== undefined && p.armor !== null) {
            let a = p.armor;
            if (typeof a === 'object') {
                let sp = (x) => (x && x.sp !== undefined) ? x.sp : 0;
                a = 'Kopf SP ' + sp(a.head) + ' / Körper SP ' + sp(a.body);
            }
            rows += statRow('Rüstung', a);
        }
        if (loc) rows += statRow('Standort', loc);
        let veh = p.vehicles || data.vehicles;
        rows += statRow('Fahrzeug', (veh && veh.length) ? veh.join(', ') : 'Zu Fuß (2 Ticks/Reise)');
        if (data.world_time || data.world_tick !== undefined) rows += statRow('Zeit', data.world_time || ('Tick ' + data.world_tick));
        document.getElementById('stat-rows').innerHTML = rows || 'Kein Spielstand gefunden.';
        let pauseEl = document.getElementById('c-pause');
        pauseEl.innerText = data.paused ? 'PAUSIERT' : 'AKTIV';
        pauseEl.style.color = data.paused ? 'var(--accent2)' : 'var(--accent)';
    } catch (e) {
        document.getElementById('stat-rows').innerText = 'Spielstand nicht lesbar: ' + e;
    }
}

async function loadSettingsForm() {
    let sData = await (await fetch('/api/settings')).json();
    settingsCache = sData;
    document.getElementById('audio-toggle').checked = !!sData.audio_enabled;
    document.getElementById('tts-engine').value = sData.tts_engine || 'gemini';
    document.getElementById('elevenlabs-sub').checked = !!sData.elevenlabs_subscription;
    document.getElementById('gemini-key').value = sData.gemini_api_key || "";
    document.getElementById('el-key').value = sData.elevenlabs_api_key || "";
    document.getElementById('azure-key').value = sData.azure_api_key || "";
    document.getElementById('azure-region').value = sData.azure_region || "westeurope";
    document.getElementById('images-toggle').checked = !!sData.images_enabled;
    document.getElementById('image-engine').value = (sData.image_engine && sData.image_engine !== 'off') ? sData.image_engine : "pollinations";
    document.getElementById('image-style').value = sData.image_style || "";
    document.getElementById('cf-account').value = sData.cloudflare_account_id || "";
    document.getElementById('cf-token').value = sData.cloudflare_api_token || "";
    document.getElementById('poll-token').value = sData.pollinations_token || "";
    document.getElementById('vn-toggle').checked = sData.visual_novel_mode !== false;
    document.getElementById('auto-narrate').checked = sData.auto_narrate !== false;
    document.getElementById('vn-box').style.display = sData.visual_novel_mode === false ? "none" : "block";
    loadModels(false);
}

// --- Automatic narration: poll every 3 s, narrate scenes newer than the page load ---
let lastSceneId = null;   // null = baseline not yet known (don't replay old scenes on load)
let narrating = false;
let narratePending = false;  // a new scene arrived while the previous one was still being voiced

function renderScene(scene) {
    let box = document.getElementById('vn-text');
    let html = esc(scene.text || '').replace(/\\[([^\\]\\n]+)\\]:/g, '<b style="color:var(--accent)">[$1]:</b>').replace(/\\n/g, '<br>');
    box.innerHTML = html || 'Leere Szene.';
}

async function checkNewScene() {
    try {
        let data = await (await fetch('/api/latest_scene')).json();
        if (!data.exists || !data.scene) {
            if (lastSceneId === null) lastSceneId = '';  // no scene yet: the first one that appears is new
            return;
        }
        let id = data.scene.id || data.scene.text;
        if (lastSceneId === null) { lastSceneId = id; renderScene(data.scene); return; }
        if (id === lastSceneId) return;
        lastSceneId = id;
        renderScene(data.scene);
        loadStatus();  // only the status rows: never overwrite what the user is typing in Settings
        if (document.getElementById('auto-narrate').checked && document.getElementById('audio-toggle').checked) {
            if (narrating) narratePending = true; else playLatest(false);
        }
    } catch (e) { /* server restarting - ignore */ }
}
setInterval(checkNewScene, 3000);
checkNewScene();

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
        auto_narrate: document.getElementById('auto-narrate').checked,
        gemini_model: document.getElementById('tts-model-gemini').value,
        eleven_model: document.getElementById('tts-model-eleven').value,
        elevenlabs_subscription: document.getElementById('elevenlabs-sub').checked,
        azure_api_key: document.getElementById('azure-key').value,
        azure_region: document.getElementById('azure-region').value.trim(),
        images_enabled: document.getElementById('images-toggle').checked,
        image_engine: document.getElementById('image-engine').value,
        image_style: document.getElementById('image-style').value,
        cloudflare_account_id: document.getElementById('cf-account').value.trim(),
        cloudflare_api_token: document.getElementById('cf-token').value,
        pollinations_token: document.getElementById('poll-token').value,
    };
    Object.assign(settingsCache, settings);
    await fetch('/api/settings', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify(settings)
    });
    if (!skipLoad) loadData();
}

let currentAudio = null;
function stopAudio() {
    if (currentAudio) { currentAudio.pause(); currentAudio.currentTime = 0; currentAudio = null; }
}
async function playLatest(manual) {
    if (narrating) return;
    stopAudio();
    let st = document.getElementById('tts-status');
    narrating = true;
    st.innerText = '⏳ Vertone Szene…';
    try {
        let res = await fetch('/api/tts_scene', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({engine: document.getElementById('tts-engine').value})
        });
        if (!res.ok) {
            let err = await res.json().catch(() => ({}));
            st.innerText = '❌ TTS Fehler: ' + (err.detail || res.status);
            if (manual) alert('TTS Fehler: ' + (err.detail || res.status));
            return;
        }
        let url = URL.createObjectURL(await res.blob());
        currentAudio = new Audio(url);
        currentAudio.onended = () => { st.innerText = '✅ Fertig'; };
        try {
            await currentAudio.play();
            st.innerText = '🔊 Spielt…';
        } catch (e) {
            // Browsers block autoplay until the page got one tap.
            st.innerText = '⚠ Autoplay blockiert – einmal "Letzte Szene vertonen" tippen, danach läuft es automatisch.';
        }
    } finally {
        narrating = false;
        if (narratePending) { narratePending = false; playLatest(false); }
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
    return rpgpaths.load_json(STATE_PATH, {}) or {}

@app.get("/api/settings")
def api_get_settings():
    sett = dict(DEFAULT_SETTINGS)
    sett.update(rpgpaths.load_json(SETTINGS_PATH, {}) or {})
    return sett

SECRET_KEYS = ("gemini_api_key", "elevenlabs_api_key", "azure_api_key", "cloudflare_api_token", "pollinations_token")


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
    for k in SECRET_KEYS:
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


def _gemini_model(sett):
    """Only models we know or the API listed for this key (old saves had invented names)."""
    m = str(sett.get("gemini_model") or "")
    ok = set(GEMINI_TTS_MODELS) | set(sett.get("available_gemini_models") or [])
    return m if m in ok else GEMINI_TTS_MODELS[0]


def _eleven_model(sett):
    m = str(sett.get("eleven_model") or "")
    ok = set(ELEVEN_MODELS) | set(sett.get("available_eleven_models") or [])
    return m if m in ok else "eleven_multilingual_v2"


def _eleven_settings(rec):
    return {
        "stability": float(rec.get("stability", 0.55)),
        "similarity_boost": float(rec.get("similarity_boost", 0.75)),
        "style": float(rec.get("style_exaggeration", 0.0)),
        "speed": float(rec.get("speed", 1.0)),
        "use_speaker_boost": True,
    }


def _gemini_style(rec, style_hint=""):
    style = style_hint or rec.get("style", "")
    pitch = float(rec.get("pitch_factor", 1.0) or 1.0)
    if abs(pitch - 1.0) > 0.005:
        style = (style + (", slightly lower voice" if pitch < 1.0 else ", slightly higher voice")).strip(", ")
    return style


def synthesize_segments(segments, engine, sett, chars, catalog):
    """segments: [(key, display, gender_hint, style_hint, text)] -> (bytes, media_type)."""
    resolved = {}
    for key, display, gender_hint, style_hint, _t in segments:
        if key not in resolved:
            resolved[key] = resolve_character(key, display, gender_hint, style_hint or None, sett, chars, catalog)

    if engine == "gemini":
        api_key = sett.get("gemini_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="Gemini API Key fehlt (WebUI → Settings)")
        items = []
        for key, display, _g, style_hint, diag in segments:
            rec = resolved[key]
            voice = assign_voice(key, rec.get("gender", "unknown"), "gemini", sett, chars, catalog)
            # label from the unique character key (umlauts transliterated), so Jörg and Jürg stay two speakers
            label = "".join(w.capitalize() for w in re.split(r"[^a-z0-9]+", key) if w) or "Speaker"
            items.append((label, voice, _gemini_style(rec, style_hint), diag))
        pcm, rate = [], 24000
        for group in gemini_groups(items):
            try:
                chunk, rate = call_gemini_multi(group, api_key, _gemini_model(sett))
            except HTTPException as e:
                raise HTTPException(status_code=e.status_code, detail=f"Gemini TTS ({group[0][0]}): {e.detail}")
            pcm.append(chunk + bytes(2 * int(rate * 0.25)))  # 250 ms pause between runs
        data = b"".join(pcm)
        return wav_header(sample_rate=rate, data_size=len(data)) + data, "audio/wav"

    if engine == "elevenlabs":
        api_key = sett.get("elevenlabs_api_key", "")
        if not api_key:
            raise HTTPException(status_code=400, detail="ElevenLabs API Key fehlt (WebUI → Settings)")
        out = []
        for key, _d, _g, _s, diag in segments:
            rec = resolved[key]
            voice = assign_voice(key, rec.get("gender", "unknown"), "elevenlabs", sett, chars, catalog)
            try:
                out.append(call_elevenlabs_tts(diag, voice, api_key, _eleven_model(sett), _eleven_settings(rec)))
            except HTTPException as e:
                raise HTTPException(status_code=e.status_code, detail=f"ElevenLabs TTS ({key}): {e.detail}")
        return b"".join(out), "audio/mpeg"

    try:
        if engine == "edge":
            out = []
            for key, _d, _g, _s, diag in segments:
                rec = resolved[key]
                voice = assign_voice(key, rec.get("gender", "unknown"), "edge", sett, chars, catalog)
                out.append(providers.edge_tts(diag, voice, rec.get("pitch_factor", 1.0), rec.get("speed", 1.0)))
            return b"".join(out), "audio/mpeg"

        if engine == "azure":
            parts = []
            for key, _d, _g, style_hint, diag in segments:
                rec = resolved[key]
                voice = assign_voice(key, rec.get("gender", "unknown"), "azure", sett, chars, catalog)
                parts.append((diag, voice, rec.get("pitch_factor", 1.0), style_hint or rec.get("style", "")))
            pcm, rate = providers.azure_tts_scene(parts, sett.get("azure_api_key", ""), sett.get("azure_region", ""))
            return wav_header(sample_rate=rate, data_size=len(pcm)) + pcm, "audio/wav"

        if engine == "local":
            cat = {"local": providers.local_voices()}
            if not cat["local"]:
                raise providers.ProviderError(400, "Keine lokale Stimme installiert: sh /root/rpg/install_local_tts.sh")
            req = []
            for key, _d, _g, style_hint, diag in segments:
                rec = resolved[key]
                req.append({"text": diag, "voice": assign_voice(key, rec.get("gender", "unknown"), "local", sett, chars, cat),
                            "pitch": rec.get("pitch_factor", 1.0), "style": style_hint or rec.get("style", "")})
            return providers.local_tts(req), "audio/wav"
    except providers.ProviderError as e:
        raise HTTPException(status_code=e.status, detail=e.detail)

    raise HTTPException(status_code=400, detail="TTS-Engine ist aus oder unbekannt")


def scene_segments(text):
    """Tagged scene text -> synthesize_segments() input (uses scene_tags parser)."""
    segs = []
    for tag, body in scene_tags.parse_segments(text):
        key, gender_hint, style_hint = speaker_key_from_name(tag)
        display = "Narrator" if key == "gm" else tag.split("|")[0].strip()
        segs.append((key, display, gender_hint, style_hint or "", body))
    return segs


@app.post("/api/tts")
def api_tts(req: TTSRequest):
    sett = load_json(SETTINGS_PATH)
    if not sett.get("audio_enabled", False):
        raise HTTPException(status_code=400, detail="Audio ist in den Settings deaktiviert")
    engine = req.engine or sett.get("tts_engine", "gemini")
    key, tag_gender, tag_style = speaker_key_from_name(req.speaker or "gm")
    display = (req.speaker or "gm").split("|")[0].strip("[] ")
    segs = [(key, display, req.gender or tag_gender, req.style or tag_style or "", req.text)]
    audio, media = synthesize_segments(segs, engine, sett, load_characters(), load_voice_catalog())
    return Response(content=audio, media_type=media)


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
    """Narrate latest_scene.json. Every [Tag]: block switches the speaker;
    untagged paragraphs fall back to the narrator (see scene_tags.py)."""
    if not os.path.exists(LATEST_SCENE_PATH):
        raise HTTPException(status_code=404, detail="Keine letzte Szene gefunden")
    scene = load_json(LATEST_SCENE_PATH)
    segs = scene_segments(scene.get("text", ""))
    if not segs:
        raise HTTPException(status_code=404, detail="Szene leer")
    sett = load_json(SETTINGS_PATH)
    engine = req.engine or sett.get("tts_engine", "gemini")
    audio, media = synthesize_segments(segs, engine, sett, load_characters(), load_voice_catalog())
    return Response(content=audio, media_type=media, headers={"X-Scene-Id": str(scene.get("id", ""))})


@app.post("/api/scene")
def api_post_scene(data: dict):
    """Store a new scene for narration (alternative to hud.py --narration)."""
    text = scene_tags.normalize_scene(str(data.get("text", "")))
    if not text:
        raise HTTPException(status_code=400, detail="text fehlt")
    import time as _t
    scene = {"id": str(int(_t.time() * 1000)), "created": _t.strftime("%Y-%m-%dT%H:%M:%S"),
             "speakers": scene_tags.speakers(text), "text": text}
    save_json(LATEST_SCENE_PATH, scene)
    return {"success": True, "scene": scene}


@app.get("/api/models")
def api_models():
    """TTS models the provider really offers for the stored key (fallback: static list)."""
    sett = load_json(SETTINGS_PATH)
    out = {"gemini": GEMINI_TTS_MODELS, "elevenlabs": ELEVEN_MODELS, "errors": {},
           "local": providers.local_voices(), "edge_ready": providers.venv_ready("edge-tts"),
           "image_engines": providers.IMAGE_ENGINES}
    if sett.get("gemini_api_key"):
        try:
            out["gemini"] = list_gemini_tts_models(sett["gemini_api_key"]) or GEMINI_TTS_MODELS
        except HTTPException as e:
            out["errors"]["gemini"] = e.detail
    if sett.get("elevenlabs_api_key"):
        try:
            out["elevenlabs"] = list_elevenlabs_models(sett["elevenlabs_api_key"]) or ELEVEN_MODELS
        except HTTPException as e:
            out["errors"]["elevenlabs"] = e.detail
    # remember what the key really offers, so _gemini_model/_eleven_model accept those names
    sett["available_gemini_models"] = [m for m in out["gemini"] if m not in GEMINI_TTS_MODELS]
    sett["available_eleven_models"] = [m for m in out["elevenlabs"] if m not in ELEVEN_MODELS]
    save_json(SETTINGS_PATH, sett)
    return out


def _settings_or_empty():
    try:
        return load_json(SETTINGS_PATH)
    except HTTPException:
        return {}


providers._settings_loader = _settings_or_empty


@app.post("/api/visuals")
def api_visuals(data: dict):
    """Register pictures for the HUD and paint missing ones in the background.
    items: [{"kind": "portrait"|"location"|"scene", "key": "...", "prompt": "..."}]
    -> {"urls": {key: url}}. Each subject is painted once and then reused."""
    sett = _settings_or_empty()
    if not providers.images_on(sett):
        raise HTTPException(status_code=400, detail="Bilder sind aus (WebUI → Settings → Szenenbilder)")
    urls = {}
    for item in (data.get("items") or [])[:12]:
        kind, key, prompt = item.get("kind", "scene"), str(item.get("key") or ""), str(item.get("prompt") or "")
        if kind not in providers.KIND_SIZE or not key or not prompt.strip():
            continue
        iid = providers.register(kind, key, prompt[:600], sett)
        providers.enqueue(iid)
        urls[key] = f"{rpgpaths.WEBUI_URL}img/{iid}"
    return {"urls": urls}


@app.post("/api/image")
def api_image(data: dict):
    """One free scene picture (hud.py --image) -> {"id", "url"}."""
    prompt = str(data.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="prompt fehlt")
    res = api_visuals({"items": [{"kind": "scene", "key": prompt[:600], "prompt": prompt}]})
    url = res["urls"].get(prompt[:600])
    if not url:
        raise HTTPException(status_code=400, detail="prompt ungültig")
    return {"id": url.rsplit("/", 1)[1], "url": url}


@app.get("/img/{iid}")
def get_image(iid: str):
    """Serve a painted picture. Kai's image loader may ask before the worker is done:
    then wait a little; on a later turn the cached file is served instantly."""
    if not re.fullmatch(r"[0-9a-f]{16}", iid):
        raise HTTPException(status_code=404, detail="Unbekanntes Bild")
    if iid not in providers._index():
        raise HTTPException(status_code=404, detail="Unbekanntes Bild")
    providers.enqueue(iid)
    got = providers.wait_for(iid, timeout=25)
    if not got:
        err = providers._index().get(iid, {}).get("error")
        raise HTTPException(status_code=502 if err else 503, detail=err or "Bild wird noch gemalt")
    data, mime = got
    return Response(content=data, media_type=mime, headers={"Cache-Control": "max-age=31536000, immutable"})


@app.get("/map.svg")
def map_svg():
    """Fog-of-war map for the kai-ui image node in the HUD (hud.py adds ?v=<hash> to bust caches)."""
    st = rpgpaths.load_json(STATE_PATH, {}) or {}
    if not mapview.has_map(st):
        raise HTTPException(status_code=404, detail="Spielstand hat keine Karte (map.nodes)")
    return Response(content=mapview.svg(st), media_type="image/svg+xml",
                    headers={"Cache-Control": "no-cache"})


@app.get("/api/health")
def api_health():
    return {"ok": True, "save_dir": rpgpaths.SAVE_DIR, "state": os.path.exists(STATE_PATH),
            "local_voices": sorted(providers.local_voices()), "edge_ready": providers.venv_ready("edge-tts")}
