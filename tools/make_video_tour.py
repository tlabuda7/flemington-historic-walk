r"""
make_video_tour.py - builds the narrated video tour (docs/VIDEO-TOUR.md).

Steps (run from the project root; FFMPEG = the imageio_ffmpeg binary or any ffmpeg.exe):

  python -I tools/make_video_tour.py path
      Reads media/video-tour/narration/narration.json (clip lengths), lays out the 11 shots
      (each = narration delay + clip + breathing room), interpolates the camera keyframes
      (monotone cubic, so no overshoot) at 30 fps and writes
      media/video-tour/frames/poses.json (one pose per frame) + media/video-tour/timeline.json.
      Prints the peak walking speed and turn rate of every shot.

  (capture)  python -I tools/frame_receiver.py   then paste tools/video_capture.js into the
      browser console of the walk (http://localhost:8010, after Start): it renders every frame
      offline (scene time advanced exactly 1/30 s per frame) and posts JPEGs to
      media/video-tour/frames/NN/000123.jpg. Resumable per shot.

  python -I tools/make_video_tour.py cards       title / closing cards and caption overlays (Pillow)
  python -I tools/make_video_tour.py assemble --ffmpeg FFMPEG
      Mixes narration + ambience bed, burns in captions, adds the cards and fades and writes
      media/video-tour/flemington-main-street-tour.mp4 and .srt.
"""
import json
import math
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
VT = os.path.join(ROOT, "media", "video-tour")
FR = os.path.join(VT, "frames")
FPS = 30
W, H = 1280, 720
TITLE_S = 2.5
CLOSE_S = 3.0
THANKS_S = 3.5          # second closing card: thanks and photo credits
BREATH = 1.2
FADE_END_S = 3.0          # fade to black over the end of shot 11

# Camera keyframes: (u, x, z, yaw, pitch); u = fraction of the shot (0..1). The first keyframe
# of each shot is the last one of the shot before. yaw: 0 = north, +90 = west, -90 = east.
START = (0.0, 18.0, -30.0, 3.0)
SHOTS = [
    # 1 start point: look up Main St, then pan right onto the Masonic Hall
    {"d": 0.8, "extra": 0.0, "kf": [(1.0, 0.0, 17.6, -122, 4)],
     "caption": None},
    # 2 hold on Rittenhouse before the Masonic Hall, drifting north
    {"d": 0.4, "extra": 0.0, "kf": [(1.0, 0.0, 15.8, -120, 3)],
     "caption": "Masonic Hall \u00b7 Hunterdon County National Bank"},
    # 3 cross Court St toward the Nevius store, then start the turn north
    {"d": 3.0, "extra": 7.0, "kf": [(0.35, 0.0, 12.0, -40, 1), (0.80, 0.3, 0.5, -55, 0), (1.0, 0.25, -1.2, -20, 0)],
     "caption": "78 Main \u00b7 dry goods"},
    # 4 pan left through north onto the Court House, tilt up for the cupola
    {"d": 3.0, "extra": 0.0, "kf": [(0.45, -0.2, -4.5, 78, 6), (1.0, -0.5, -7.0, 90, 8)],
     "caption": "Hunterdon County Court House, 1828"},
    # 5 drift north: Hall of Records and the horse fountain; turn toward north at the end
    {"d": 0.8, "extra": 2.2, "kf": [(0.75, -0.5, -19.0, 68, 3), (1.0, -0.45, -21.5, 25, 3)],
     "caption": "Hall of Records"},
    # 6 pan right through north onto the Union Hotel and the parked Model T
    {"d": 5.0, "extra": 2.0, "kf": [(0.55, -0.35, -25.5, -78, 3), (1.0, -0.3, -27.5, -86, 3)],
     "caption": "Union Hotel"},
    # 7 walk north on the crown past Lovell's and the Bank Building
    {"d": 5.0, "extra": 4.0, "kf": [(0.25, 0.0, -34.0, -30, 2), (0.60, 0.3, -47.0, -38, 1), (1.0, 0.6, -59.0, -62, 1)],
     "caption": "Bank Building, 1897"},
    # 8 across Bloomfield Ave: tilt up to the clock cupola, on to the delivery wagon
    {"d": 3.0, "extra": 4.5, "kf": [(0.17, 0.6, -64.5, -22, 6), (0.42, 0.6, -71.5, -36, 9), (0.85, 0.2, -87.5, -58, 1), (1.0, 0.0, -91.0, -30, 1)],
     "caption": "Clock Tower Building, 1874"},
    # 9 pan left through north onto the County Hotel veranda
    {"d": 2.6, "extra": 1.0, "kf": [(0.50, -0.4, -97.0, 42, 2), (1.0, -0.5, -100.0, 50, 2)],
     "caption": "County Hotel"},
    # 10 walk north: the grocery and the Palace Theatre ahead-left
    {"d": 11.0, "extra": 3.0, "kf": [(0.50, -0.9, -113.0, 30, 3), (0.90, -1.1, -123.5, 24, 3), (1.0, -1.1, -125.5, 45, 3)],
     "caption": "Palace Theatre", "cap_delay": 2.6},
    # 11 turn left right round to look back south; the Model T passes; fade out
    {"d": 7.0, "extra": 2.0, "kf": [(0.40, -1.05, -124.0, 175, 1), (1.0, -1.0, -121.0, 180, 0)],
     "caption": None},
]
CAPTION_IN = 0.2      # caption shows from 0.2 s after the narration starts (+ the shot's "cap_delay") ...
CAPTION_FOR = 5.0     # ... for 5 s
# The passing Model T (js/traffic.js): southbound (from behind), passing the camera this far into shot 11.
CAR_PASS_AT = 9.0


def load_clips():
    n = json.load(open(os.path.join(VT, "narration", "narration.json"), encoding="utf-8"))
    return [n["clips"]["%02d" % (i + 1)] for i in range(len(SHOTS))]


def timeline():
    clips = load_clips()
    t, shots = 0.0, []
    for i, (s, c) in enumerate(zip(SHOTS, clips)):
        length = s["d"] + c["duration_s"] + BREATH + s["extra"]
        if i == len(SHOTS) - 1:
            length += FADE_END_S - BREATH
        length = round(length * FPS) / FPS
        shots.append({"n": i + 1, "start": round(t, 4), "length": round(length, 4),
                      "narration_at": round(t + s["d"], 4), "clip": c["file"], "clip_s": c["duration_s"],
                      "caption": s["caption"], "cap_delay": SHOTS[i].get("cap_delay", 0.0)})
        t += length
    return shots, t


def keyframes(shots):
    K = [(0.0,) + START]
    for s, spec in zip(shots, SHOTS):
        for kf in spec["kf"]:
            K.append((s["start"] + kf[0] * s["length"],) + tuple(kf[1:]))
    return K


def monotone(ts, ys):
    """Fritsch-Carlson monotone cubic Hermite; returns f(t). Zero slope at both ends."""
    n = len(ts)
    dk = [(ys[k + 1] - ys[k]) / (ts[k + 1] - ts[k]) for k in range(n - 1)]
    m = [0.0] * n
    for k in range(1, n - 1):
        if dk[k - 1] * dk[k] <= 0:
            m[k] = 0.0
        else:
            h0, h1 = ts[k] - ts[k - 1], ts[k + 1] - ts[k]
            w1, w2 = 2 * h1 + h0, h1 + 2 * h0
            m[k] = (w1 + w2) / (w1 / dk[k - 1] + w2 / dk[k])

    def f(t):
        if t <= ts[0]:
            return ys[0]
        if t >= ts[-1]:
            return ys[-1]
        k = max(i for i in range(n - 1) if ts[i] <= t)
        h = ts[k + 1] - ts[k]
        u = (t - ts[k]) / h
        h00, h10 = 2 * u ** 3 - 3 * u ** 2 + 1, u ** 3 - 2 * u ** 2 + u
        h01, h11 = -2 * u ** 3 + 3 * u ** 2, u ** 3 - u ** 2
        return h00 * ys[k] + h10 * h * m[k] + h01 * ys[k + 1] + h11 * h * m[k + 1]
    return f


def path():
    shots, total = timeline()
    K = keyframes(shots)
    ts = [k[0] for k in K]
    fx, fz, fy, fp = (monotone(ts, [k[i] for k in K]) for i in (1, 2, 3, 4))
    nf = int(round(total * FPS))
    poses = []
    for i in range(nf):
        t = i / FPS
        poses.append([round(fx(t), 4), round(fz(t), 4), round(fy(t), 3), round(fp(t), 3)])
    for s in shots:
        a, b = int(round(s["start"] * FPS)), int(round((s["start"] + s["length"]) * FPS))
        s["frames"] = [a, b]
        sp = max(math.hypot(poses[j + 1][0] - poses[j][0], poses[j + 1][1] - poses[j][1]) * FPS
                 for j in range(a, min(b, nf - 1)))
        yr = max(abs(poses[j + 1][2] - poses[j][2]) * FPS for j in range(a, min(b, nf - 1)))
        print("shot %2d  %6.2f-%6.2f s (%5.2f s)  narration at %6.2f (%5.2f s)  peak %.2f m/s  turn %4.1f deg/s"
              % (s["n"], s["start"], s["start"] + s["length"], s["length"], s["narration_at"], s["clip_s"], sp, yr))
    car = shots[-1]["start"] + CAR_PASS_AT
    os.makedirs(FR, exist_ok=True)
    json.dump({"fps": FPS, "width": W, "height": H, "frames": nf, "poses": poses,
               "shots": [{"n": s["n"], "frames": s["frames"]} for s in shots],
               "car": {"dir": "S", "pass_frame": int(round(car * FPS))}},
              open(os.path.join(FR, "poses.json"), "w"), separators=(",", ":"))
    json.dump({"fps": FPS, "title_s": TITLE_S, "close_s": CLOSE_S, "thanks_s": THANKS_S, "tour_s": round(nf / FPS, 3),
               "shots": shots, "keyframes": K, "car_pass_s": round(car, 3)},
              open(os.path.join(VT, "timeline.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("tour %.2f s, %d frames; video with cards %.2f s" % (nf / FPS, nf, nf / FPS + TITLE_S + CLOSE_S + THANKS_S))


# ---------------------------------------------------------------- cards and captions (Pillow)
PAPER = (244, 234, 214)
INK = (58, 42, 26)
BROWN = (138, 90, 43)


def font(size, italic=False, bold=False):
    from PIL import ImageFont
    names = (["georgiaz.ttf"] if italic and bold else ["georgiai.ttf"] if italic else
             ["georgiab.ttf"] if bold else ["georgia.ttf"]) + ["times.ttf"]
    for n in names:
        p = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", n)
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def card(lines, path, w=W, h=H):
    """lines: [(text, size, italic, colour, gap_after)] centred on paper with a thin double rule."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), PAPER)
    d = ImageDraw.Draw(im)
    m = int(h * 0.06)
    d.rectangle([m, m, w - m, h - m], outline=BROWN, width=3)
    d.rectangle([m + 10, m + 10, w - m - 10, h - m - 10], outline=BROWN, width=1)
    fonts = [font(s, it) for _, s, it, _, _ in lines]
    hs = [d.textbbox((0, 0), t, font=f)[3] - d.textbbox((0, 0), t, font=f)[1] for (t, *_), f in zip(lines, fonts)]
    total = sum(hs) + sum(l[4] for l in lines[:-1])
    y = (h - total) / 2
    for (t, s, it, col, gap), f, hh in zip(lines, fonts, hs):
        bb = d.textbbox((0, 0), t, font=f)
        d.text(((w - (bb[2] - bb[0])) / 2 - bb[0], y - bb[1]), t, font=f, fill=col)
        y += hh + gap
    im.save(path, quality=95)


def caption_png(text, path):
    """Lower-third label: paper strip with ink serif text, on a transparent 1280x720 canvas."""
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = font(34, italic=True)
    bb = d.textbbox((0, 0), text, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    x0, y1 = 56, H - 64
    pad_x, pad_y = 22, 13
    box = [x0, y1 - th - 2 * pad_y, x0 + tw + 2 * pad_x, y1]
    d.rounded_rectangle(box, radius=8, fill=PAPER + (232,), outline=BROWN + (255,), width=2)
    d.text((x0 + pad_x - bb[0], y1 - pad_y - th - bb[1]), text, font=f, fill=INK + (255,))
    im.save(path)


def cards():
    out = os.path.join(VT, "build")
    os.makedirs(out, exist_ok=True)
    card([("Flemington Main Street, c. 1920", 64, False, INK, 30),
          ("A virtual walk", 36, True, BROWN, 0)], os.path.join(out, "title.jpg"))
    card([("Made by Tarik Labuda, 2026", 46, False, INK, 28),
          ("tlabuda7.github.io/flemington-historic-walk", 30, True, BROWN, 0)], os.path.join(out, "closing.jpg"))
    card([("With thanks to Amanda Flatin,", 46, False, INK, 14),
          ("whose idea this project was", 36, True, INK, 44),
          ("Reference photographs:", 30, True, BROWN, 18),
          ("West Jersey History Project", 32, False, INK, 12),
          ("Hunterdon County Historical Society", 32, False, INK, 12),
          ("Library of Congress", 32, False, INK, 0)], os.path.join(out, "thanks.jpg"))
    shots, _ = timeline()
    for s in shots:
        if s["caption"]:
            caption_png(s["caption"], os.path.join(out, "cap%02d.png" % s["n"]))
    print("cards and captions in", out)


# ---------------------------------------------------------------- assembly (ffmpeg)
def srt_time(t):
    ms = int(round(t * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def write_srt(shots, clips):
    import textwrap
    rows = []
    for s, c in zip(shots, clips):
        t0 = TITLE_S + s["narration_at"]
        for sen in c["sentences"]:
            rows.append([t0 + sen["start"], t0 + sen["end"] + 0.3, chr(10).join(textwrap.wrap(sen["text"], 46))])
    for a, b in zip(rows, rows[1:]):
        a[1] = min(a[1], b[0] - 0.05)
    with open(os.path.join(VT, "flemington-main-street-tour.srt"), "w", encoding="utf-8") as f:
        for i, (a, b, t) in enumerate(rows, 1):
            f.write("%d\n%s --> %s\n%s\n\n" % (i, srt_time(a), srt_time(b), t))


def assemble(ffmpeg):
    tl = json.load(open(os.path.join(VT, "timeline.json"), encoding="utf-8"))
    shots = tl["shots"]
    clips = load_clips()
    b = os.path.join(VT, "build")
    tour = tl["tour_s"]
    total = TITLE_S + tour + CLOSE_S + THANKS_S
    nf = int(round(tour * FPS))
    # 1. picture: frames (one folder per shot) -> concat list
    lst = os.path.join(b, "frames.txt")
    with open(lst, "w") as f:
        for s in shots:
            a, e = s["frames"]
            for i in range(a, e):
                p = os.path.join(FR, "%02d" % s["n"], "%06d.jpg" % i)
                if not os.path.exists(p):
                    sys.exit("missing frame " + p)
                f.write("file '%s'\nduration %.6f\n" % (p.replace("\\", "/"), 1 / FPS))
        f.write("file '%s'\n" % p.replace("\\", "/"))
    # 2. video filter: tour frames + captions + fade, title, closing and thanks cards with fades
    inputs = ["-f", "concat", "-safe", "0", "-i", lst,
              "-loop", "1", "-framerate", str(FPS), "-t", str(TITLE_S), "-i", os.path.join(b, "title.jpg"),
              "-loop", "1", "-framerate", str(FPS), "-t", str(CLOSE_S), "-i", os.path.join(b, "closing.jpg"),
              "-loop", "1", "-framerate", str(FPS), "-t", str(THANKS_S), "-i", os.path.join(b, "thanks.jpg")]
    fc = ["[0:v]fps=%d,trim=end_frame=%d,setpts=PTS-STARTPTS,format=yuv420p[t0]" % (FPS, nf)]
    cur, idx = "t0", 4
    for s in shots:
        if not s["caption"]:
            continue
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(tour), "-i", os.path.join(b, "cap%02d.png" % s["n"])]
        a = s["narration_at"] + CAPTION_IN + s.get("cap_delay", 0.0)
        e = a + CAPTION_FOR
        fc.append("[%d:v]format=rgba,fade=t=in:st=%.3f:d=0.5:alpha=1,fade=t=out:st=%.3f:d=0.5:alpha=1[c%d]"
                  % (idx, a, e - 0.5, idx))
        fc.append("[%s][c%d]overlay=0:0:enable='between(t,%.3f,%.3f)'[v%d]" % (cur, idx, a, e, idx))
        cur, idx = "v%d" % idx, idx + 1
    fc.append("[%s]fade=t=in:st=0:d=0.8,fade=t=out:st=%.3f:d=%.3f,setsar=1[tour]" % (cur, tour - FADE_END_S, FADE_END_S))
    fc.append("[1:v]fps=%d,format=yuv420p,fade=t=in:st=0:d=0.8,fade=t=out:st=%.3f:d=0.6,setsar=1[title]"
              % (FPS, TITLE_S - 0.6))
    fc.append("[2:v]fps=%d,format=yuv420p,fade=t=in:st=0:d=0.8,fade=t=out:st=%.3f:d=0.8,setsar=1[close]"
              % (FPS, CLOSE_S - 0.8))
    fc.append("[3:v]fps=%d,format=yuv420p,fade=t=in:st=0:d=0.6,fade=t=out:st=%.3f:d=0.8,setsar=1[thanks]"
              % (FPS, THANKS_S - 0.8))
    fc.append("[title][tour][close][thanks]concat=n=4:v=1:a=0,scale=in_range=pc:out_range=tv,format=yuv420p[vout]")
    # 3. audio: narration clips at their times; under them a quiet bed made of the walk's own
    #    street sounds (assets/audio, SOURCES.md): the crowd murmur, birdsong one-shots, one unseen
    #    horse-and-wagon pass and the passing Model T's engine in shot 11; about -26 LUFS, ducked
    #    under the voice. (amb-town-bed.ogg is not used: the owner dropped it from the walk.)
    A = lambda n: os.path.join(ROOT, "assets", "audio", n + ".ogg")
    car_t = TITLE_S + tl["car_pass_s"]
    # (file, start s, volume, loop seconds or None, fade in, fade out)
    BED = [("amb-walla", 0.0, 0.30, total, 1.0, 1.0),
           ("bird-robin", 6.0, 0.45, None, 0.3, 1.0), ("bird-cardinal", 38.0, 0.40, None, 0.3, 1.0),
           ("bird-titmouse", 74.0, 0.40, None, 0.3, 1.0), ("bird-catbird", 118.0, 0.40, None, 0.3, 1.0),
           ("bird-robin", 160.0, 0.40, None, 0.3, 1.0), ("bird-cardinal", 203.0, 0.35, None, 0.3, 1.0),
           ("horse-carriage", 132.0, 0.45, None, 4.0, 6.0),
           ("modelt-run", car_t - 7.0, 1.00, 19.0, 6.0, 10.0)]
    a_inputs = []
    for s in shots:
        a_inputs += ["-i", os.path.join(VT, "narration", s["clip"])]
    for name, _, _, loop, _, _ in BED:
        a_inputs += (["-stream_loop", "-1"] if loop else []) + ["-i", A(name)]
    first_a = idx
    na = len(shots)
    narr = []
    for k, s in enumerate(shots):
        ms = int(round((TITLE_S + s["narration_at"]) * 1000))
        fc.append("[%d:a]aresample=48000,aformat=channel_layouts=stereo,volume=1.0,adelay=%d|%d[n%d]"
                  % (first_a + k, ms, ms, k))
        narr.append("[n%d]" % k)
    fc.append("%samix=inputs=%d:normalize=0:duration=longest,apad,atrim=end=%.3f,"
              "loudnorm=I=-16:TP=-1.5:LRA=11[voice]" % ("".join(narr), na, total))
    fc.append("[voice]asplit=2[voice1][vkey]")
    beds = []
    for k, (name, t0, vol, loop, fi, fo) in enumerate(BED):
        src = first_a + na + k
        chain = "[%d:a]aresample=48000,aformat=channel_layouts=stereo" % src
        if loop:
            chain += ",atrim=end=%.3f" % loop
            length = loop
        else:
            length = 30.0 if name.startswith("horse") else 10.0
        chain += ",afade=t=in:st=0:d=%.2f,afade=t=out:st=%.3f:d=%.2f,volume=%.2f" % (fi, max(0.0, length - fo), fo, vol)
        ms = int(round(t0 * 1000))
        chain += ",adelay=%d|%d[b%d]" % (ms, ms, k)
        fc.append(chain)
        beds.append("[b%d]" % k)
    fc.append("%samix=inputs=%d:normalize=0:duration=longest,apad,atrim=end=%.3f,"
              "loudnorm=I=-26:TP=-8:LRA=10,afade=t=in:st=0:d=1,afade=t=out:st=%.3f:d=1[bedn]"
              % ("".join(beds), len(beds), total, total - 1))
    fc.append("[bedn][vkey]sidechaincompress=threshold=0.03:ratio=4:attack=30:release=600:makeup=1[bedd]")
    fc.append("[voice1][bedd]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.89[aout]")
    out = os.path.join(VT, "flemington-main-street-tour.mp4")
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"] + inputs + a_inputs + [
        "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "slow", "-crf", "22", "-maxrate", "1900k", "-bufsize", "3800k",
        "-pix_fmt", "yuv420p", "-color_range", "tv", "-r", str(FPS), "-c:a", "aac", "-b:a", "128k", "-ar", "48000",
        "-movflags", "+faststart", "-t", "%.3f" % total, out]
    with open(os.path.join(b, "filter.txt"), "w", encoding="utf-8") as f:
        f.write(";\n".join(fc))
    subprocess.run(cmd, check=True)
    write_srt(shots, clips)
    print(out, "%.1f MB" % (os.path.getsize(out) / 1e6))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    ff = sys.argv[sys.argv.index("--ffmpeg") + 1] if "--ffmpeg" in sys.argv else "ffmpeg"
    if cmd == "path":
        path()
    elif cmd == "cards":
        cards()
    elif cmd == "assemble":
        assemble(ff)
    else:
        sys.exit(__doc__)
