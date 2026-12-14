"""Free / cheap extra providers for the WebUI server.

TTS
  edge   - Microsoft Edge online voices via the `edge-tts` package. Free, no key
           (unofficial: can break if Microsoft changes the endpoint).
  azure  - Azure AI Speech REST, free tier F0 (key + region). Same neural voices as edge.
  local  - Piper voices on the phone via sherpa-onnx (local_tts.py). Free, offline.
  (gemini / elevenlabs stay in server.py)

Images (cached in <save>/images/, served by server.py under /img/<id>)
  pollinations - no key needed (optional token removes the watermark / raises limits)
  cloudflare   - Workers AI FLUX.1 schnell, free daily allowance (account id + API token)
  gemini       - Gemini image model with the Gemini API key (free tier not guaranteed)

edge + local run in their own venv (<save>/tts/venv) created by install_local_tts.sh,
because the system Python here has no pip.
"""
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
import wave
from urllib.parse import quote, urlencode

import rpgpaths

TTS_DIR = os.path.join(rpgpaths.SAVE_DIR, "tts")
VENV_DIR = os.path.join(TTS_DIR, "venv")
IMAGE_DIR = os.path.join(rpgpaths.SAVE_DIR, "images")
IMAGE_INDEX = os.path.join(IMAGE_DIR, "index.json")
LOCAL_TTS = os.path.join(rpgpaths.RPG_ROOT, "local_tts.py")


class ProviderError(Exception):
    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# German neural voices (shared by edge + azure). gender for the pools.
NEURAL_DE_VOICES = {
    "de-DE-ConradNeural": "male", "de-DE-KillianNeural": "male", "de-DE-FlorianMultilingualNeural": "male",
    "de-DE-KatjaNeural": "female", "de-DE-AmalaNeural": "female", "de-DE-SeraphinaMultilingualNeural": "female",
    "de-AT-JonasNeural": "male", "de-AT-IngridNeural": "female",
    "de-CH-JanNeural": "male", "de-CH-LeniNeural": "female",
}
# Azure has more German voices than edge; these extra ones only exist there.
AZURE_ONLY_DE_VOICES = {
    "de-DE-BerndNeural": "male", "de-DE-ChristophNeural": "male", "de-DE-KasperNeural": "male",
    "de-DE-KlausNeural": "male", "de-DE-RalfNeural": "male", "de-DE-ElkeNeural": "female",
    "de-DE-KlarissaNeural": "female", "de-DE-LouisaNeural": "female", "de-DE-MajaNeural": "female",
    "de-DE-TanjaNeural": "female",
}

IMAGE_ENGINES = ["off", "pollinations", "cloudflare", "gemini"]
GEMINI_IMAGE_MODELS = ["gemini-2.5-flash-image"]
CLOUDFLARE_IMAGE_MODELS = ["@cf/black-forest-labs/flux-1-schnell"]
DEFAULT_IMAGE_STYLE = "cyberpunk, neon noir, rain, cinematic lighting, detailed digital art, no text"


def neural_voices(engine):
    v = dict(NEURAL_DE_VOICES)
    if engine == "azure":
        v.update(AZURE_ONLY_DE_VOICES)
    return v


# ---------------------------------------------------------------------------
# venv helpers
# ---------------------------------------------------------------------------
def venv_bin(name):
    return os.path.join(VENV_DIR, "bin", name)


def venv_ready(tool="python"):
    return os.path.exists(venv_bin(tool))


def _run(cmd, stdin=None, timeout=180):
    try:
        p = subprocess.run(cmd, input=stdin, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise ProviderError(400, "Lokale TTS nicht installiert: sh /root/rpg/install_local_tts.sh")
    except subprocess.TimeoutExpired:
        raise ProviderError(504, f"Zeitüberschreitung: {os.path.basename(cmd[0])}")
    if p.returncode != 0:
        err = (p.stderr or b"").decode("utf-8", "replace").strip().splitlines()
        raise ProviderError(502, (err[-1] if err else f"exit {p.returncode}")[:300])
    return p.stdout


def pitch_hz(factor):
    """pitch factor 0.94..1.06 -> edge/azure prosody offset (+-12 Hz)."""
    return f"{int(round((float(factor or 1.0) - 1.0) * 200)):+d}Hz"


# ---------------------------------------------------------------------------
# TTS
# ---------------------------------------------------------------------------
def edge_tts(text, voice, pitch=1.0, rate=1.0):
    if not venv_ready("edge-tts"):
        raise ProviderError(400, "edge-tts nicht installiert: sh /root/rpg/install_local_tts.sh")
    fd, out = tempfile.mkstemp(suffix=".mp3")
    os.close(fd)
    try:
        _run([venv_bin("edge-tts"), "--voice", voice, f"--pitch={pitch_hz(pitch)}",
              f"--rate={int(round((float(rate or 1.0) - 1.0) * 100)):+d}%", "--text", text,
              "--write-media", out], timeout=90)
        with open(out, "rb") as f:
            data = f.read()
    finally:
        os.unlink(out)
    if not data:
        raise ProviderError(502, "edge-tts lieferte kein Audio (Netz? Dienst geändert?)")
    return data


def _xml(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&apos;"))


AZURE_STYLES = {  # style text -> mstts:express-as style (only some voices support styles; others ignore it)
    "cheerful": ("fröhlich", "heiter", "cheerful", "amüsiert"), "angry": ("wütend", "zornig", "aggressiv", "angry"),
    "sad": ("traurig", "sad", "bedrückt"), "whispering": ("flüster", "leise", "whisper"),
    "excited": ("aufgeregt", "hektisch", "excited", "gehetzt"), "terrified": ("panisch", "ängstlich", "terrified"),
}


def azure_tts(text, voice, key, region, pitch=1.0, style=""):
    """-> (pcm16 bytes, sample_rate)."""
    if not key or not region:
        raise ProviderError(400, "Azure Key und Region fehlen (WebUI → Settings)")
    inner = _xml(text)
    s = (style or "").lower()
    ms_style = next((k for k, words in AZURE_STYLES.items() if any(w in s for w in words)), None)
    if ms_style:
        inner = f'<mstts:express-as style="{ms_style}">{inner}</mstts:express-as>'
    ssml = ('<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
            'xmlns:mstts="https://www.w3.org/2001/mstts" xml:lang="de-DE">'
            f'<voice name="{_xml(voice)}"><prosody pitch="{pitch_hz(pitch)}">{inner}</prosody></voice></speak>')
    req = urllib.request.Request(
        f"https://{region.strip()}.tts.speech.microsoft.com/cognitiveservices/v1", data=ssml.encode("utf-8"),
        headers={"Ocp-Apim-Subscription-Key": key.strip(), "Content-Type": "application/ssml+xml",
                 "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm", "User-Agent": "neon-ash-rpg"})
    data = _http(req, "Azure TTS")
    return wav_to_pcm(data)


def wav_to_pcm(data):
    with wave.open(io.BytesIO(data)) as w:
        return w.readframes(w.getnframes()), w.getframerate()


def local_voices():
    if not venv_ready():
        return {}
    try:
        return json.loads(_run([venv_bin("python"), LOCAL_TTS, "list"], timeout=30) or b"{}")
    except (ProviderError, ValueError):
        return {}


def local_tts(segments):
    """segments: [{"text","voice","pitch","style"}] -> wav bytes (one process for the whole scene)."""
    if not venv_ready():
        raise ProviderError(400, "Lokale TTS nicht installiert: sh /root/rpg/install_local_tts.sh")
    env_req = json.dumps({"segments": segments, "pause_ms": 250}).encode("utf-8")
    return _run([venv_bin("python"), LOCAL_TTS, "synth"], stdin=env_req, timeout=300)


# ---------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------
def _http(req, label, timeout=120):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise ProviderError(e.code if e.code in (400, 401, 403, 404, 429) else 502, f"{label}: HTTP {e.code} {body}")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ProviderError(502, f"{label}: {e}")


def image_prompt(prompt, sett):
    style = sett.get("image_style", DEFAULT_IMAGE_STYLE)
    return f"{prompt.strip()}, {style}" if style else prompt.strip()


def gen_pollinations(prompt, sett, width=768, height=512):
    seed = int(hashlib.sha1(prompt.encode()).hexdigest()[:6], 16)
    q = {"width": width, "height": height, "seed": seed, "nologo": "true"}
    headers = {"User-Agent": "neon-ash-rpg"}
    if sett.get("pollinations_token"):
        headers["Authorization"] = f"Bearer {sett['pollinations_token'].strip()}"
    url = f"https://image.pollinations.ai/prompt/{quote(prompt)}?{urlencode(q)}"
    # Without a token: about 1 image / 45 s per IP. The error says "Retry after Ns" -> wait once or twice.
    for attempt in range(3):
        try:
            return _http(urllib.request.Request(url, headers=headers), "Pollinations", timeout=150)
        except ProviderError as e:
            m = re.search(r"Retry after (\d+)\s*s", e.detail)
            if attempt == 2 or e.status not in (402, 429, 502, 503) or not m:
                raise
            time.sleep(min(60, int(m.group(1)) + 2))


def gen_cloudflare(prompt, sett):
    acct, token = (sett.get("cloudflare_account_id") or "").strip(), (sett.get("cloudflare_api_token") or "").strip()
    if not acct or not token:
        raise ProviderError(400, "Cloudflare Account-ID und API-Token fehlen (WebUI → Settings)")
    model = sett.get("cloudflare_image_model") or CLOUDFLARE_IMAGE_MODELS[0]
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}",
        data=json.dumps({"prompt": prompt[:2000], "steps": 4}).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    res = json.loads(_http(req, "Cloudflare"))
    img = (res.get("result") or {}).get("image")
    if not img:
        raise ProviderError(502, f"Cloudflare: kein Bild in der Antwort {str(res)[:200]}")
    return base64.b64decode(img)


def gen_gemini(prompt, sett):
    key = (sett.get("gemini_api_key") or "").strip()
    if not key:
        raise ProviderError(400, "Gemini API Key fehlt (WebUI → Settings)")
    model = sett.get("gemini_image_model") or GEMINI_IMAGE_MODELS[0]
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        data=json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                         "generationConfig": {"responseModalities": ["IMAGE"]}}).encode(),
        headers={"x-goog-api-key": key, "Content-Type": "application/json"})
    res = json.loads(_http(req, "Gemini Bild"))
    for cand in res.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            data = (part.get("inlineData") or part.get("inline_data") or {}).get("data")
            if data:
                return base64.b64decode(data)
    raise ProviderError(502, f"Gemini Bild: keine Bilddaten {str(res)[:200]}")


GENERATORS = {"pollinations": gen_pollinations, "cloudflare": gen_cloudflare, "gemini": gen_gemini}


def sniff_type(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "application/octet-stream"


def image_id(prompt, engine):
    return hashlib.sha1(f"{engine}|{prompt}".encode("utf-8")).hexdigest()[:16]


def _index():
    return rpgpaths.load_json(IMAGE_INDEX, {}) or {}


_locks = {}
_locks_guard = threading.Lock()


def _lock(iid):
    with _locks_guard:
        return _locks.setdefault(iid, threading.Lock())


def image_path(iid):
    return os.path.join(IMAGE_DIR, f"{iid}.img")


def register_image(prompt, sett):
    """Remember the prompt for an id (so GET /img/<id> can generate lazily) -> id."""
    engine = sett.get("image_engine", "off")
    if engine not in GENERATORS:
        raise ProviderError(400, "Bildgenerierung ist aus (WebUI → Settings → Bild-Engine)")
    iid = image_id(prompt, engine)
    os.makedirs(IMAGE_DIR, exist_ok=True)
    idx = _index()
    if iid not in idx:
        idx[iid] = {"prompt": prompt, "engine": engine, "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
        rpgpaths.save_json(IMAGE_INDEX, idx)
    return iid


def ensure_image(iid, sett):
    """Generate (once) and return (bytes, mime). Concurrent callers wait for the same job."""
    path = image_path(iid)
    with _lock(iid):
        if os.path.exists(path):
            with open(path, "rb") as f:
                data = f.read()
            return data, sniff_type(data)
        meta = _index().get(iid)
        if not meta:
            raise ProviderError(404, "Unbekanntes Bild")
        gen = GENERATORS.get(meta.get("engine"))
        if not gen:
            raise ProviderError(400, f"Bild-Engine '{meta.get('engine')}' unbekannt")
        data = gen(image_prompt(meta["prompt"], sett), sett)
        if sniff_type(data) == "application/octet-stream":
            raise ProviderError(502, "Anbieter lieferte kein Bild")
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        return data, sniff_type(data)


def prefetch_image(iid, sett):
    def run():
        try:
            ensure_image(iid, sett)
        except ProviderError as e:
            idx = _index()
            if iid in idx:
                idx[iid]["error"] = e.detail
                rpgpaths.save_json(IMAGE_INDEX, idx)
    threading.Thread(target=run, daemon=True).start()
