r"""
make_video_narration.py - the narrator's voice for the video tour (docs/VIDEO-TOUR.md).

One clip per shot: media/video-tour/narration/NN.mp3 (as ElevenLabs returns it, 44.1 kHz
128k) and media/video-tour/narration/narration.json (text, spoken text, voice, duration and
sentence timings of every clip). Uses the key loading and the response cache of
tools/make_voices_elevenlabs.py: a clip whose text, voice and settings have not changed is
read from the cache (assets/audio/voices/_samples-elevenlabs/.cache/, local only) and is not
billed again. If the cache is gone, a clip whose text is unchanged in narration.json is kept
as it is and not re-recorded either.

To change one shot: edit its line in SHOTS below, then
    python -I tools/make_video_narration.py plan            characters to be billed (nothing sent)
    python -I tools/make_video_narration.py record --yes --ffmpeg <ffmpeg.exe> [--only 4]
and rebuild the video (tools/make_video_tour.py, see docs/VIDEO-TOUR.md).

API key: ELEVENLABS_API_KEY, or read at run time from the Angola War Game .env (never printed).
"""
import base64
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_voices_elevenlabs as el  # noqa: E402

ROOT = el.ROOT
OUT = os.path.join(ROOT, "media", "video-tour", "narration")
VOICE = {"voice_id": "nPczCjzI2devNBz1zQrb",
         "name": "Brian (ElevenLabs premade: deep, resonant, comforting; American, middle-aged)"}
MODEL = "eleven_multilingual_v2"
SETTINGS = {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "use_speaker_boost": True}
SEED = 1920
# Spoken text only (subtitles keep the written names).
RESPELL = {"Nevius": "Neevius", "Pickell": "Pickle"}

# Final narration, approved by the owner 2026-11-30. One entry per shot.
SHOTS = [
    "This is Main Street in Flemington, New Jersey, on an afternoon about 1920, rebuilt from a 1921 "
    "fire-insurance map and old photographs.",
    "Before the Masonic Hall stands Albert H. Rittenhouse, cashier of the Hunterdon County National Bank "
    "since 1895. The stone bank front behind him in fact opened only in March 1921.",
    "Across Court Street is the dry-goods store at 78 Main. Outside it stands John B. Pickell, a real clerk, "
    "who joined the Nevius store in 1895, at sixteen.",
    "Opposite is the Hunterdon County Court House, built in 1828, with its columned porch and cupola. "
    "The ground floor held the county jail; the courtroom was upstairs. This front follows a photograph "
    "taken around 1910.",
    "Beside it is the Hall of Records, built around 1870 for county offices, with its three separate "
    "doorways. At the curb stands a granite horse fountain, seen in photographs around 1910.",
    "On the right, the Union Hotel, with its long double veranda. A Model T waits at the curb, as in "
    "postcards of the time.",
    "On the right is the Bank Building of 1897. The Flemington National Bank had its banking room at the "
    "far corner, where its president since 1915, Furman R. Williamson, stands. He, Mr. Pickell and "
    "Mr. Rittenhouse were real people; the other figures, and every face and voice, are imagined.",
    "Across Bloomfield Avenue rises the Clock Tower Building of 1874, with the town clock in its cupola. "
    "A delivery man shifts crates, and a shoeshine boy waits by the shop the 1921 map calls "
    "\"Shoe Shine and Fruits.\" Where no photograph survives, a front follows that map alone, and its "
    "details are guesses.",
    "Opposite stands the County Hotel, with its long two-storey veranda, as photographed between 1905 "
    "and 1908.",
    # The optional spire/monument sentence is left out: neither is clearly visible in shot 10.
    "On the left, the grocer's boy waits at his porch. Beyond him is the Palace Theatre, which the 1921 "
    "map already shows.",
    "Looking back south, the street lies in late sun as a Model T goes by. This walk was built from the "
    "1921 map and period photographs, with much of the research and modelling done with AI assistants "
    "working under the maker's direction. Made by Tarik Labuda.",
]


def spoken(text):
    for k, v in RESPELL.items():
        text = re.sub(r"\b%s\b" % k, v, text)
    return text


def jobs(only=None):
    out = []
    for i, text in enumerate(SHOTS, 1):
        if only and i not in only:
            continue
        body = {"text": spoken(text), "model_id": MODEL, "voice_settings": SETTINGS, "seed": SEED}
        out.append({"n": i, "text": text, "body": body,
                    "path": "/text-to-speech/%s/with-timestamps?output_format=mp3_44100_128" % VOICE["voice_id"]})
    return out


def load_index():
    p = os.path.join(OUT, "narration.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"clips": {}}


def unchanged(index, j):
    c = index["clips"].get("%02d" % j["n"])
    return bool(c and c.get("spoken") == j["body"]["text"] and c.get("voice_id") == VOICE["voice_id"]
                and c.get("settings") == SETTINGS and os.path.exists(os.path.join(OUT, c["file"])))


def plan(only=None):
    index = load_index()
    total = new = 0
    for j in jobs(only):
        n = len(j["body"]["text"])
        total += n
        free = el.cached(j["path"], j["body"]) or unchanged(index, j)
        new += 0 if free else n
        print("%02d %4d chars%s" % (j["n"], n, "" if not free else " (cached/unchanged)"))
    print("total %d characters, billable now: %d" % (total, new))
    return new


def duration(ffmpeg, path):
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", path, "-f", "null", "-"], capture_output=True, text=True).stderr
    h, m, s = re.findall(r"time=(\d+):(\d+):([\d.]+)", r)[-1]
    return int(h) * 3600 + int(m) * 60 + float(s)


def sentences(text, spoken_text, al):
    """Sentence start/end times from the character alignment (spoken text), labelled with the written text."""
    cs, ce = al["character_start_times_seconds"], al["character_end_times_seconds"]
    pat = r"(?<=[.;?!])[\"”]?\s+(?=[A-Z\"“])"

    def split(t):
        out, last = [], 0
        for m in re.finditer(pat, t):
            end = m.start() + (1 if t[m.start()] in "\"”" else 0)
            out.append(t[last:end])
            last = m.end()
        out.append(t[last:])
        merged = []
        for s in (s.strip() for s in out if s.strip()):
            # "Albert H." / "Mr." / "Furman R." do not end a sentence
            if merged and re.search(r"(?:\b[A-Z]|\bMr)\.$", merged[-1]):
                merged[-1] += " " + s
            else:
                merged.append(s)
        return merged
    ws, ss = split(text), split(spoken_text)
    if len(ws) != len(ss):
        ws = ss
    out, pos = [], 0
    for w, s in zip(ws, ss):
        a = spoken_text.index(s, pos)
        b = a + len(s) - 1
        pos = b + 1
        out.append({"text": w, "start": round(cs[a], 3), "end": round(ce[b], 3)})
    return out


def record(yes, ffmpeg, only=None):
    new = plan(only)
    if not yes:
        print("dry run: add --yes to record")
        return
    s = el.subscription()
    if s and new > s.get("character_limit", 0) - s.get("character_count", 0):
        sys.exit("not enough credits")
    os.makedirs(OUT, exist_ok=True)
    index = load_index()
    for j in jobs(only):
        key = "%02d" % j["n"]
        if unchanged(index, j) and not el.cached(j["path"], j["body"]):
            print("%s unchanged, kept" % key)
            continue
        resp = json.loads(el.cached_request(j["path"], j["body"]))
        al = resp["alignment"]
        if "".join(al["characters"]) != j["body"]["text"]:
            sys.exit("%s: alignment text differs from the request" % key)
        f = os.path.join(OUT, key + ".mp3")
        with open(f, "wb") as fh:
            fh.write(base64.b64decode(resp["audio_base64"]))
        d = duration(ffmpeg, f)
        index["clips"][key] = {"file": key + ".mp3", "text": j["text"], "spoken": j["body"]["text"],
                               "voice_id": VOICE["voice_id"], "settings": SETTINGS, "duration_s": round(d, 3),
                               "speech_end_s": round(al["character_end_times_seconds"][-1], 3),
                               "sentences": sentences(j["text"], j["body"]["text"], al)}
        print("%s %5.2f s  %s" % (key, d, f))
    index.update({"voice": VOICE, "model": MODEL, "settings": SETTINGS, "seed": SEED, "respell": RESPELL,
                  "note": "Narrator of the video tour (tools/make_video_narration.py). ElevenLabs paid "
                          "Starter plan: commercial use allowed, no attribution required."})
    index["clips"] = dict(sorted(index["clips"].items()))
    with open(os.path.join(OUT, "narration.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    # data/voices-elevenlabs.json: add / refresh the narrator entry, keep everything else.
    vp = os.path.join(ROOT, "data", "voices-elevenlabs.json")
    v = json.load(open(vp, encoding="utf-8"))
    v["narrator"] = {"voice_id": VOICE["voice_id"], "name": VOICE["name"], "model": MODEL, "settings": SETTINGS,
                     "seed": SEED, "respell": RESPELL, "used_for": "video tour narration (media/video-tour/narration/)",
                     "script": "tools/make_video_narration.py"}
    with open(vp, "w", encoding="utf-8") as fh:
        json.dump(v, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    for path, cost in el.COSTS:
        print("billed: %s  character-cost %s" % (path.split("?")[0], cost))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "plan"
    only = [int(x) for x in sys.argv[sys.argv.index("--only") + 1].split(",")] if "--only" in sys.argv else None
    if cmd == "plan":
        plan(only)
    elif cmd == "record":
        record("--yes" in sys.argv, sys.argv[sys.argv.index("--ffmpeg") + 1] if "--ffmpeg" in sys.argv else "ffmpeg", only)
    else:
        sys.exit(__doc__)
