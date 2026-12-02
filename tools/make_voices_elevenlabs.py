r"""
make_voices_elevenlabs.py - ElevenLabs voice SAMPLES for the five townsfolk, for the owner to
listen to and pick from. It does not touch the live clips (assets/audio/voices/<id>/*.ogg),
index.html or the dialogue JSON; it only reads data/dialogue/<id>.json.

For each character, ElevenLabs Voice Design (POST /v1/text-to-voice/design, model eleven_ttv_v3)
turns a short description into 3 candidate voices and returns a preview of each speaking the
sample text; optional premade voices (PREMADE below) read the same text with /v1/text-to-speech.
The sample text is the character's first dialogue line (the "start" node, as is). Voice Design
needs at least 100 characters, so a short first line is followed by the next line(s) on the
first reply path until it reaches 100; the first line always comes first.

Writes (gitignored, local only):
    assets/audio/voices/_samples-elevenlabs/<id>-<n>.mp3
    assets/audio/voices/_samples-elevenlabs/samples.json   (voice / generated_voice_id, description,
                                                            model, settings, text per sample)
    assets/audio/voices/_samples-elevenlabs/.cache/        (every API response: nothing is billed twice)

API key: the ELEVENLABS_API_KEY environment variable, or else read at run time from
C:\Users\Tarik\AppFactory\Angola War Game\.env. It is never printed or written anywhere.

Usage (no third-party packages needed except for `stats`):
    python -I tools/make_voices_elevenlabs.py account        plan, credits, licence hints, voice list
    python -I tools/make_voices_elevenlabs.py plan           character count of the planned requests
    python -I tools/make_voices_elevenlabs.py make --yes     make the samples (without --yes: plan only)
    <python with numpy> -I tools/make_voices_elevenlabs.py stats --ffmpeg path\to\ffmpeg.exe
                                                             duration, words/s, median pitch, pitch range
    python -I tools/make_voices_elevenlabs.py save <id> <n> <name>
                                                             save a designed sample to the account as a
                                                             voice (uses a custom voice slot), print its id
    <python with numpy> -I tools/make_voices_elevenlabs.py record [--yes] --ffmpeg path\to\ffmpeg.exe
                                                             the LIVE clips: every line of every person ->
                                                             assets/audio/voices/<id>/<node>.ogg + timings.json
                                                             (mono Vorbis 64k, 22.05 kHz, -18 LUFS) and
                                                             data/voices-elevenlabs.json; cached, so a
                                                             re-run bills only new or changed lines;
                                                             --only sweeper[,id...] records just those ids
"""
import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "assets", "audio", "voices", "_samples-elevenlabs")
CACHE = os.path.join(OUT, ".cache")
KEY_FILE = r"C:\Users\Tarik\AppFactory\Angola War Game\.env"
API = "https://api.elevenlabs.io/v1"
DESIGN_MODEL = "eleven_ttv_v3"
TTS_MODEL = "eleven_multilingual_v2"
TTS_SETTINGS = {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "use_speaker_boost": True}
DESIGN_SETTINGS = {"guidance_scale": 5, "loudness": 0.5, "should_enhance": False}

COMMON = ("American English, 1920 small-town New Jersey. Natural, unhurried, warm, conversational; "
          "not theatrical, not a narrator, no British accent. Clear studio audio quality.")
CHARACTERS = {
    "pickell": "Friendly American man of about 41, a dry-goods store clerk greeting a customer. "
               "Plain-spoken, helpful and easy-going, medium-pitched voice, relaxed even pace. " + COMMON,
    "rittenhouse": "American man of about 55, a bank cashier. Measured, formal and courteous, "
                   "a deeper, resonant voice, calm steady pace, careful diction. " + COMMON,
    "shopper": "American woman of about 35 out shopping, chatting with a neighbour on the sidewalk. "
               "Warm, calm and friendly, medium-pitched, gentle relaxed pace. " + COMMON,
    "grocer-boy": "American young man of about 17, a grocer's delivery boy. Cheerful, bright and lively, "
                  "a settled young adult voice, not a child, light and quick but clear. " + COMMON,
    "williamson": "American man of about 62, a modest small-town bank president. Unassuming, quiet and kindly, "
                  "a gentle, slightly soft older voice, slow, thoughtful pace. " + COMMON,
}
# Premade voices on the account that also read the same text (picked from `account`): one per character.
PREMADE = {
    "pickell": ["iP95p4xoKVk53GoZ742B"],      # Chris
    "rittenhouse": ["nPczCjzI2devNBz1zQrb"],  # Brian
    "shopper": ["XrExE9yKIg1WjnnlVkGX"],      # Matilda
    "grocer-boy": ["bIHbv24MWmeRgasZH58o"],   # Will
    "williamson": ["pqHfZKP75CvOlQylNhV4"],   # Bill
}
PREMADE_NOTES = {
    "iP95p4xoKVk53GoZ742B": "Chris (premade): charming, down-to-earth, American, middle-aged male",
    "nPczCjzI2devNBz1zQrb": "Brian (premade): deep, resonant and comforting, American, middle-aged male",
    "XrExE9yKIg1WjnnlVkGX": "Matilda (premade): knowledgeable, pleasing alto, American, middle-aged female",
    "bIHbv24MWmeRgasZH58o": "Will (premade): relaxed optimist, laid back, American, young male",
    "pqHfZKP75CvOlQylNhV4": "Bill (premade): wise, mature, balanced, American, old male",
}


def api_key():
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key and os.path.exists(KEY_FILE):
        for line in open(KEY_FILE, encoding="utf-8"):
            if line.strip().startswith("ELEVENLABS_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("No ElevenLabs key (ELEVENLABS_API_KEY not set and not found in the Angola War Game .env).")
    return key


COSTS = []  # (path, character-cost header) of every billed call this run


def subscription():
    """Credits, or None: the key may lack the user_read permission."""
    try:
        return json.loads(request("/user/subscription"))
    except RuntimeError as e:
        print("subscription not readable: %s" % str(e)[:160])
        return None


def request(path, body=None):
    req = urllib.request.Request(API + path, headers={"xi-api-key": api_key(), "Content-Type": "application/json"},
                                 data=None if body is None else json.dumps(body).encode("utf-8"))
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            if body is not None:
                COSTS.append((path, r.headers.get("character-cost") or r.headers.get("x-character-count")))
            return r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError("ElevenLabs %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:400]))


def cache_path(path, body):
    h = hashlib.sha256(json.dumps([path, body], sort_keys=True).encode("utf-8")).hexdigest()[:24]
    return os.path.join(CACHE, h + ".bin")


def cached(path, body):
    return os.path.exists(cache_path(path, body))


def cached_request(path, body):
    p = cache_path(path, body)
    if os.path.exists(p):
        return open(p, "rb").read()
    data = request(path, body)
    os.makedirs(CACHE, exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    return data


def sample_text(cid):
    d = json.load(open(os.path.join(ROOT, "data", "dialogue", cid + ".json"), encoding="utf-8"))
    nodes, node = d["nodes"], d["start"]
    first = nodes[node]["text"]
    text, seen = first, {node}
    while len(text) < 100:
        nxt = [r["next"] for r in nodes[node].get("replies", []) if r.get("next") in nodes and r["next"] not in seen]
        if not nxt:
            break
        node = nxt[0]
        seen.add(node)
        text += " " + nodes[node]["text"]
    return first, text


def jobs():
    out = []
    for cid, desc in CHARACTERS.items():
        first, text = sample_text(cid)
        body = dict({"voice_description": desc, "text": text, "model_id": DESIGN_MODEL}, **DESIGN_SETTINGS)
        out.append({"kind": "design", "id": cid, "first": first, "text": text,
                    "path": "/text-to-voice/design?output_format=mp3_44100_128", "body": body})
        for vid in PREMADE.get(cid, []):
            body = {"text": text, "model_id": TTS_MODEL, "voice_settings": TTS_SETTINGS}
            out.append({"kind": "tts", "id": cid, "voice_id": vid, "first": first, "text": text,
                        "path": "/text-to-speech/%s?output_format=mp3_44100_128" % vid, "body": body})
    return out


def plan():
    total = new = 0
    for j in jobs():
        n = len(j["text"])
        total += n
        c = cached(j["path"], j["body"])
        new += 0 if c else n
        print("%-11s %-6s %4d chars%s  first line %d chars" % (j["id"], j["kind"], n, " (cached)" if c else "",
                                                               len(j["first"])))
    print("planned: %d characters, not yet cached (billable): %d" % (total, new))
    return new


def account():
    s = subscription() or {}
    keep = ["tier", "status", "character_count", "character_limit", "next_character_count_reset_unix",
            "voice_slots_used", "voice_limit", "professional_voice_limit", "can_use_instant_voice_cloning",
            "currency", "billing_period", "voice_add_edit_counter", "max_voice_add_edits"]
    for k in keep:
        if k in s:
            print("%s: %s" % (k, s[k]))
    if s:
        print("remaining characters: %s" % (s.get("character_limit", 0) - s.get("character_count", 0)))
    voices = json.loads(request("/voices"))["voices"]
    print("\n%d voices on the account:" % len(voices))
    for v in voices:
        lab = v.get("labels") or {}
        print("  %-22s %-20s %-12s %s" % (v["voice_id"], v.get("name", "")[:20], v.get("category", ""),
                                          ", ".join("%s=%s" % kv for kv in sorted(lab.items()))))


def make(yes):
    new = plan()
    if not yes:
        print("dry run: add --yes to make the samples")
        return
    s = subscription()
    if s:
        left = s.get("character_limit", 0) - s.get("character_count", 0)
        print("credits before: %d used of %d (%d left)" % (s.get("character_count", 0), s.get("character_limit", 0), left))
        if new > left:
            sys.exit("not enough credits")
    os.makedirs(OUT, exist_ok=True)
    index, count = [], {}
    for j in jobs():
        cid = j["id"]
        if j["kind"] == "design":
            data = json.loads(cached_request(j["path"], j["body"]))
            for p in data.get("previews", []):
                count[cid] = count.get(cid, 0) + 1
                f = os.path.join(OUT, "%s-%d.mp3" % (cid, count[cid]))
                with open(f, "wb") as fh:
                    fh.write(base64.b64decode(p["audio_base_64"]))
                index.append({"file": os.path.basename(f), "character": cid, "kind": "designed",
                              "generated_voice_id": p.get("generated_voice_id"),
                              "duration_secs": p.get("duration_secs"),
                              "description": j["body"]["voice_description"], "model": DESIGN_MODEL,
                              "settings": DESIGN_SETTINGS, "first_line": j["first"], "text": j["text"]})
                print(f)
        else:
            audio = cached_request(j["path"], j["body"])
            count[cid] = count.get(cid, 0) + 1
            f = os.path.join(OUT, "%s-%d.mp3" % (cid, count[cid]))
            with open(f, "wb") as fh:
                fh.write(audio)
            index.append({"file": os.path.basename(f), "character": cid, "kind": "premade",
                          "voice_id": j["voice_id"], "description": PREMADE_NOTES.get(j["voice_id"], ""),
                          "model": TTS_MODEL, "settings": TTS_SETTINGS, "first_line": j["first"], "text": j["text"]})
            print(f)
    with open(os.path.join(OUT, "samples.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=2, ensure_ascii=False)
    for path, cost in COSTS:
        print("billed: %s  character-cost %s" % (path.split("?")[0], cost))
    s = subscription()
    if s:
        print("credits after: %d used of %d (%d left)" % (s.get("character_count", 0), s.get("character_limit", 0),
                                                          s.get("character_limit", 0) - s.get("character_count", 0)))



def stats(ffmpeg):
    """Duration, words per second, median pitch (Hz) and 10-90% pitch range (semitones) per sample."""
    import subprocess
    import numpy as np
    index = json.load(open(os.path.join(OUT, "samples.json"), encoding="utf-8"))
    sr = 16000
    for s in index:
        raw = subprocess.run([ffmpeg, "-v", "quiet", "-i", os.path.join(OUT, s["file"]), "-ac", "1", "-ar", str(sr),
                              "-f", "s16le", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
        dur = len(x) / sr
        frame, hop = 640, 160
        f0 = []
        for i in range(0, len(x) - frame, hop):
            w = x[i:i + frame]
            if np.sqrt(np.mean(w * w)) < 0.02:
                continue
            w = w - w.mean()
            ac = np.correlate(w, w, "full")[frame - 1:]
            lo, hi = sr // 400, sr // 60
            k = lo + int(np.argmax(ac[lo:hi]))
            if ac[k] > 0.45 * ac[0]:
                f0.append(sr / k)
        f0 = np.array(f0)
        words = len(s["text"].split())
        med = float(np.median(f0)) if len(f0) else 0.0
        rng = 12 * np.log2(np.percentile(f0, 90) / np.percentile(f0, 10)) if len(f0) > 10 else 0.0
        s.update({"stats": {"duration_s": round(dur, 2), "words_per_s": round(words / dur, 2),
                            "median_pitch_hz": round(med), "pitch_range_st": round(float(rng), 1)}})
        print("%-16s %5.1f s  %4.2f words/s  %4d Hz  %4.1f st" % (s["file"], dur, words / dur, med, rng))
    with open(os.path.join(OUT, "samples.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=2, ensure_ascii=False)


def save(cid, n, name):
    index = json.load(open(os.path.join(OUT, "samples.json"), encoding="utf-8"))
    s = next(e for e in index if e["file"] == "%s-%d.mp3" % (cid, n))
    body = {"voice_name": name, "voice_description": s["description"][:500], "generated_voice_id": s["generated_voice_id"]}
    print(json.loads(request("/text-to-voice", body))["voice_id"])


# ---- the live clips (record) ------------------------------------------------------------------
# Chosen by the owner 2026-11-16 from the samples above. The four designed voices were saved to the
# account with `save` (their voice ids equal the sample generated_voice_ids); Pickell is premade Chris.
LIVE_VOICES = {
    "pickell": {"voice_id": "iP95p4xoKVk53GoZ742B", "name": "Chris (ElevenLabs premade)"},
    "rittenhouse": {"voice_id": "kJrC6Ce1DKYE05OMxjVh", "name": "Flemington - Rittenhouse (designed, sample rittenhouse-2)"},
    "shopper": {"voice_id": "XrExE9yKIg1WjnnlVkGX", "name": "Matilda (ElevenLabs premade)"},  # was the designed voice shopper-1 (VXETo4fZIm6fD5khZeUn) until 2026-12-01: owner found it muffled
    "grocer-boy": {"voice_id": "PsaR0UfekCqtNkkrOkyu", "name": "Flemington - Grocer-Boy (designed, sample grocer-boy-2)"},
    "williamson": {"voice_id": "Ggv7JcNthHGF8NGKVaK1", "name": "Flemington - Williamson (designed, sample williamson-2)"},
    # Background extras (one short "bark" each, data/dialogue/<id>.json with a single node "bark").
    "sweeper": {"voice_id": "bIHbv24MWmeRgasZH58o", "name": "Will (ElevenLabs premade)"},   # X1, store porter ~20
    "motorist": {"voice_id": "cjVigY5qzO86Huf0OWal", "name": "Eric (ElevenLabs premade)"},  # X9, motorist ~40
    "shoeshine": {"voice_id": "TX3LPaxmHKxFdv7VOQHJ", "name": "Liam (ElevenLabs premade)"},  # X8, shoeshine boy ~13
}
LIVE_MODEL = "eleven_multilingual_v2"
LIVE_SEED = 1920
# Spoken text only (the on-screen text never changes): word as written, without the punctuation
# around it -> what the voice reads. Nevius = NEE-vee-us (owner decision 2026-11-16).
RESPELL = {
    "Nevius": "Neevius", "Nevius's": "Neevius's",
    "Pickell": "Pickle",          # PICK-ul
    "Sutphin": "Sutfin",          # SUT-fin
    "Fulper": "Fullper", "Fulper's": "Fullper's",   # FULL-per
    "'98": "ninety-eight", "'95": "ninety-five",
}
OUT_SR = 22050
EDGE_PAD = 0.10
TARGET_LUFS = -18.0
PEAK_DBFS = -1.0
BITRATE = "64k"
DASHES = {"—", "–", "-", "--"}


def spoken_token(tok):
    import re
    m = re.match(r"^([\"“‘(]*)(.*?)([\"”’)\.,;:!?]*)$", tok)
    lead, core, trail = m.groups()
    return lead + RESPELL.get(core, core) + trail


def is_spoken(tok):
    return tok not in DASHES and any(c.isalnum() for c in tok)


def live_jobs(only=None):
    out = []
    for cid, v in LIVE_VOICES.items():
        if only and cid not in only:
            continue
        nodes = json.load(open(os.path.join(ROOT, "data", "dialogue", cid + ".json"), encoding="utf-8"))["nodes"]
        for nid, node in nodes.items():
            tokens = node["text"].split()
            parts = [spoken_token(t) for t in tokens]
            text, spans = "", []
            for p in parts:
                if text:
                    text += " "
                spans.append((len(text), len(text) + len(p)))
                text += p
            body = {"text": text, "model_id": LIVE_MODEL, "voice_settings": TTS_SETTINGS, "seed": LIVE_SEED}
            out.append({"id": cid, "node": nid, "tokens": tokens, "spans": spans, "text": text, "body": body,
                        "path": "/text-to-speech/%s/with-timestamps?output_format=mp3_44100_128" % v["voice_id"]})
    return out


def record(yes, ffmpeg, only=None):
    """Every line of every person (or only the ids in `only`) -> assets/audio/voices/<id>/<node>.ogg
    + timings.json (same format as before)."""
    import re
    import subprocess
    import numpy as np
    js = live_jobs(only)
    new = sum(len(j["text"]) for j in js if not cached(j["path"], j["body"]))
    print("%d lines, %d characters, not yet cached (billable): %d" % (len(js), sum(len(j["text"]) for j in js), new))
    if not yes:
        print("dry run: add --yes to record")
        return
    s = subscription()
    if s and new > s.get("character_limit", 0) - s.get("character_count", 0):
        sys.exit("not enough credits")

    def lufs(path):
        r = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"],
                           capture_output=True, text=True).stderr
        return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1]), float(re.findall(r"Peak:\s+(-?[\d.inf]+) dBFS", r)[-1])

    timings = {}
    tmp = os.path.join(OUT, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    for j in js:
        cid, nid = j["id"], j["node"]
        resp = json.loads(cached_request(j["path"], j["body"]))
        mp3 = os.path.join(tmp, "in.mp3")
        with open(mp3, "wb") as f:
            f.write(base64.b64decode(resp["audio_base64"]))
        raw = subprocess.run([ffmpeg, "-v", "quiet", "-i", mp3, "-ac", "1", "-ar", str(OUT_SR), "-f", "f32le", "-"],
                             capture_output=True, check=True).stdout
        x = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
        al = resp["alignment"]
        chars, cs, ce = al["characters"], al["character_start_times_seconds"], al["character_end_times_seconds"]
        if "".join(chars) != j["text"]:
            sys.exit("%s/%s: alignment text differs from the request" % (cid, nid))
        # trim the silence at both ends to EDGE_PAD
        env = np.convolve(np.abs(x), np.ones(220) / 220, "same")
        loud = np.where(env > np.max(env) * 10 ** (-45 / 20))[0]
        a0, a1 = (int(loud[0]), int(loud[-1])) if len(loud) else (0, len(x))
        pad = np.zeros(int(EDGE_PAD * OUT_SR))
        x = np.concatenate([pad, x[a0:a1], pad])
        shift = EDGE_PAD - a0 / OUT_SR
        dur = len(x) / OUT_SR
        x[: int(0.01 * OUT_SR)] *= np.linspace(0, 1, int(0.01 * OUT_SR))
        x[-int(0.02 * OUT_SR):] *= np.linspace(1, 0, int(0.02 * OUT_SR))
        # words: the on-screen tokens, timed by their characters in the spoken text
        words, prev_end = [], 0.0
        for tok, (c0, c1) in zip(j["tokens"], j["spans"]):
            if not is_spoken(tok):
                words.append({"w": tok, "start": round(prev_end, 3), "end": round(prev_end, 3)})
                continue
            idx = [k for k in range(c0, c1) if chars[k].isalnum()]
            st = min(max(0.0, cs[idx[0]] + shift), dur)
            en = min(max(0.0, ce[idx[-1]] + shift), dur)
            st = max(st, words[-1]["start"] if words else 0.0)
            en = max(en, st)
            words.append({"w": tok, "start": round(st, 3), "end": round(en, 3)})
            prev_end = max(prev_end, en)
        # loudness: gain to -18 LUFS, limit peaks to -1 dBFS true peak, Vorbis 64k mono 22.05 kHz
        wav = os.path.join(tmp, "raw.wav")
        y = (np.clip(x, -1, 1) * 32767).astype("<i2")
        import wave
        with wave.open(wav, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(OUT_SR); w.writeframes(y.tobytes())
        i, tp = lufs(wav)
        g = TARGET_LUFS - i
        odir = os.path.join(ROOT, "assets", "audio", "voices", cid)
        os.makedirs(odir, exist_ok=True)
        ogg = os.path.join(odir, nid + ".ogg")
        limit_db = PEAK_DBFS - 1.5
        for _ in range(6):
            af = "volume=%.2fdB" % g
            if tp + g > limit_db:
                af += ",alimiter=limit=%.3f:attack=1:release=50:level=disabled" % (10 ** (limit_db / 20))
            subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", wav, "-af", af, "-c:a", "libvorbis",
                            "-b:a", BITRATE, "-ac", "1", "-ar", str(OUT_SR), "-map_metadata", "-1", ogg], check=True)
            i2, tp2 = lufs(ogg)
            if tp2 <= PEAK_DBFS:
                break
            limit_db -= (tp2 - PEAK_DBFS) + 0.5
        timings.setdefault(cid, {})[nid] = {"duration_s": round(dur, 3), "words": words}
        print("%-11s %-9s %5.2fs %5.1f KB %6.1f LUFS peak %5.1f" % (cid, nid, dur, os.path.getsize(ogg) / 1024, i2, tp2))
    for f in os.listdir(tmp):
        os.remove(os.path.join(tmp, f))
    os.rmdir(tmp)
    for cid, t in timings.items():
        t["_meta"] = {"engine": "ElevenLabs", "model": LIVE_MODEL, "voice": LIVE_VOICES[cid]["name"],
                      "voice_id": LIVE_VOICES[cid]["voice_id"], "settings": TTS_SETTINGS, "seed": LIVE_SEED,
                      "sample_rate": OUT_SR,
                      "note": "words = on-screen tokens in order; times in seconds from clip start"}
        with open(os.path.join(ROOT, "assets", "audio", "voices", cid, "timings.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(t, ensure_ascii=False, indent=1))
    vpath = os.path.join(ROOT, "data", "voices-elevenlabs.json")
    keep = {}
    if os.path.exists(vpath):   # entries written by other scripts (the video narrator) are kept
        old = json.load(open(vpath, encoding="utf-8"))
        keep = {k: v for k, v in old.items() if k not in ("note", "model", "settings", "seed", "respell", "characters")}
    with open(vpath, "w", encoding="utf-8") as f:
        json.dump(dict({"note": "ElevenLabs voices of the five townsfolk (tools/make_voices_elevenlabs.py record). "
                                "Paid Starter plan: commercial use allowed, no attribution required.",
                        "model": LIVE_MODEL, "settings": TTS_SETTINGS, "seed": LIVE_SEED,
                        "respell": RESPELL, "characters": LIVE_VOICES}, **keep), f, indent=2, ensure_ascii=False)
        f.write("\n")
    for path, cost in COSTS:
        print("billed: %s  character-cost %s" % (path.split("?")[0], cost))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    if cmd == "record":
        record("--yes" in sys.argv, sys.argv[sys.argv.index("--ffmpeg") + 1] if "--ffmpeg" in sys.argv else "ffmpeg",
               sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None)
        sys.exit()
    if cmd == "account":
        account()
    elif cmd == "plan":
        plan()
    elif cmd == "make":
        make("--yes" in sys.argv)
    elif cmd == "stats":
        stats(sys.argv[sys.argv.index("--ffmpeg") + 1])
    elif cmd == "save":
        save(sys.argv[2], int(sys.argv[3]), sys.argv[4])
    else:
        sys.exit(__doc__)
