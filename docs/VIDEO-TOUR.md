# Narrated video tour

**Recorded 2026-11-30** (scene-integrator): `media/video-tour/flemington-main-street-tour.mp4`
(3 min 44 s, 1280 × 720, 30 fps, H.264 + AAC, 53.7 MB) with subtitles
`media/video-tour/flemington-main-street-tour.srt`. Online:
https://tlabuda7.github.io/flemington-historic-walk/media/video-tour/flemington-main-street-tour.mp4.
Eight 1920 × 1080 stills (no UI) are in `media/screenshots/`.

Section 0 below is what was actually made. Sections 1–5 are the planner's original plan (kept for
the reasoning and the fact sources); where they differ, section 0 wins.

## 0. The recorded version

### Final narration (owner-approved 2026-11-30)

1. This is Main Street in Flemington, New Jersey, on an afternoon about 1920, rebuilt from a 1921 fire-insurance map and old photographs.
2. Before the Masonic Hall stands Albert H. Rittenhouse, cashier of the Hunterdon County National Bank since 1895. The stone bank front behind him in fact opened only in March 1921.
3. Across Court Street is the dry-goods store at 78 Main. Outside it stands John B. Pickell, a real clerk, who joined the Nevius store in 1895, at sixteen.
4. Opposite is the Hunterdon County Court House, built in 1828, with its columned porch and cupola. The ground floor held the county jail; the courtroom was upstairs. This front follows a photograph taken around 1910.
5. Beside it is the Hall of Records, built around 1870 for county offices, with its three separate doorways. At the curb stands a granite horse fountain, seen in photographs around 1910.
6. On the right, the Union Hotel, with its long double veranda. A Model T waits at the curb, as in postcards of the time.
7. On the right is the Bank Building of 1897. The Flemington National Bank had its banking room at the far corner, where its president since 1915, Furman R. Williamson, stands. He, Mr. Pickell and Mr. Rittenhouse were real people; the other figures, and every face and voice, are imagined.
8. Across Bloomfield Avenue rises the Clock Tower Building of 1874, with the town clock in its cupola. A delivery man shifts crates, and a shoeshine boy waits by the shop the 1921 map calls "Shoe Shine and Fruits." Where no photograph survives, a front follows that map alone, and its details are guesses.
9. Opposite stands the County Hotel, with its long two-storey veranda, as photographed between 1905 and 1908.
10. On the left, the grocer's boy waits at his porch. Beyond him is the Palace Theatre, which the 1921 map already shows.
11. Looking back south, the street lies in late sun as a Model T goes by. This walk was built from the 1921 map and period photographs, with much of the research and modelling done with AI assistants working under the maker's direction. Made by Tarik Labuda.

Changes from the plan's draft (section 3): the per-figure "invented" remarks are gone, weak claims
are softened ("Union Hotel, with its long double veranda"; "as in postcards of the time"), the
Rea Building is called the Clock Tower Building (its name's pronunciation is unknown), and the
optional shot-10 sentence about the Presbyterian spire and the Soldiers' Monument was **left out**:
neither is clearly visible from the shot-10 path. A Model T does pass in shot 11, so its first
sentence keeps "as a Model T goes by". The four dated statements (Court House 1828, Bank Building
1897, Clock Tower Building 1874, Hall of Records c. 1870) match ACCURACY.md / HISTORY-SOURCES.md
(CH-1, BA-1, RE-1, CO-1).

### Voice

ElevenLabs premade voice **"Brian"** (labels: deep, resonant, comforting; American; middle-aged),
voice id `nPczCjzI2devNBz1zQrb`, not used by any character in the walk. Model
`eleven_multilingual_v2`, stability 0.5, similarity 0.75, style 0, speaker boost on, seed 1920.
Spoken respellings: Nevius → "Neevius", Pickell → "Pickle" (Hunterdon needed none). 2,043
characters sent (the API reported 818 credits for them). Recorded in `data/voices-elevenlabs.json`
(`narrator`) and `media/video-tour/narration/narration.json` (text, spoken text, duration and
sentence times per clip). **Nobody has listened to it yet**: the owner should check the
pronunciations.

### Timings (video time, including the 2.5 s title card)

Each shot = narration delay (time for a pan to land) + clip + 1.2 s breathing room (+ extra time where
the walk needs it to stay under 1.5 m/s). Peak walking speed 1.47 m/s (shot 3), peak turn ~16°/s.

| Shot | Time | Length | Voice starts | Clip | Lower-third caption |
|------|------|--------|--------------|------|---------------------|
| 1 | 0:02.5–0:13.6 | 11.1 s | 0:03.3 | 9.14 s | — |
| 2 | 0:13.6–0:28.1 | 14.5 s | 0:14.0 | 12.86 s | Masonic Hall · Hunterdon County National Bank |
| 3 | 0:28.1–0:49.6 | 21.5 s | 0:31.1 | 10.30 s | 78 Main · dry goods |
| 4 | 0:49.6–1:09.0 | 19.4 s | 0:52.6 | 15.18 s | Hunterdon County Court House, 1828 |
| 5 | 1:09.0–1:24.5 | 15.5 s | 1:09.8 | 11.33 s | Hall of Records |
| 6 | 1:24.5–1:39.8 | 15.3 s | 1:29.5 | 7.15 s | Union Hotel |
| 7 | 1:39.8–2:09.9 | 30.0 s | 1:44.8 | 19.82 s | Bank Building, 1897 |
| 8 | 2:09.9–2:39.1 | 29.3 s | 2:12.9 | 20.57 s | Clock Tower Building, 1874 |
| 9 | 2:39.1–2:51.4 | 12.3 s | 2:41.7 | 7.47 s | County Hotel |
| 10 | 2:51.4–3:13.9 | 22.5 s | 3:02.4 | 7.33 s | Palace Theatre |
| 11 | 3:13.9–3:41.4 | 27.5 s | 3:20.9 | 15.51 s | — |

Title card 0:00–0:02.5 ("Flemington Main Street, c. 1920" / "A virtual walk"); tour fades to black
over its last 3 s; closing card 3:41.4–3:44.4 ("Made by Tarik Labuda, 2026" /
"tlabuda7.github.io/flemington-historic-walk"), then a thanks card 3:44.4–3:47.9 ("With thanks to
Amanda Flatin, whose idea this project was" / "Reference photographs: West Jersey History Project,
Hunterdon County Historical Society, Library of Congress"; added 2026-12-01, `THANKS_S` = 3.5 s;
assembly re-run from the existing frames, no new narration). The passing Model T (southbound, with its driver)
passes the camera at 3:22.9, during "as a Model T goes by", and drives away down the frame.
Exact camera keyframes: `SHOTS` in `tools/make_video_tour.py`; the full schedule:
`media/video-tour/timeline.json`.

### How it was made

- **Picture: offline, deterministic capture** (not a screen recording). `tools/video_capture.js`
  is pasted into the walk's page: it stops A-Frame's own render loop and, for each of the 6,568
  frames, advances scene time by exactly 1/30 s (every system and component ticks with that dt:
  people's animation mixers, the sweeper, near-only/LOD, the passing car), places the camera
  (camera fov 60, eye 1.6 m above the rig at y 0.15), renders and reads the canvas as JPEG
  (`toDataURL`, quality 0.92); batches of 45 frames are posted to `tools/frame_receiver.py`
  (127.0.0.1:8011), which writes `media/video-tour/frames/NN/` (gitignored). The whole tour
  renders in about 105 s. The car's random passes are switched off and one pass is cued to
  pass the camera on time. The camera stays 7 m or more from everyone, so no conversation panel
  or bark caption opens; talking figures play their idle/talk loops.
- **Sound:** the narration clips placed at their shots (loudness-normalised to −16 LUFS), over a
  quiet bed of the walk's own sounds (`amb-walla` crowd murmur, the four bird one-shots, one
  unseen `horse-carriage` pass, the `modelt-run` engine as the car passes), normalised to about
  −26 LUFS and ducked under the voice (sidechain compressor), 1 s fade in/out. The old wind bed
  (`amb-town-bed.ogg`) is not used: the owner dropped it from the walk. Whole film −16.7 LUFS.
- **Cards and captions:** Pillow, Georgia serif on the About panel's paper colour.
- **Assembly:** ffmpeg (libx264 CRF 22, max 1.9 Mb/s, yuv420p TV range, AAC 128k, faststart).

### How to re-record one shot (e.g. a fact corrected in shot 4)

From the project root (PowerShell or Git Bash), with
`FFMPEG = C:\Users\Tarik\AppData\Local\Temp\kv\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v9.0.2.exe`:

1. Edit shot 4's sentence in `SHOTS` in `tools/make_video_narration.py`.
2. `python -I tools/make_video_narration.py plan` – shows that only shot 4 will be billed.
3. `python -I tools/make_video_narration.py record --yes --ffmpeg FFMPEG --only 4` – records
   `media/video-tour/narration/04.mp3` (the other clips are not touched or billed).
4. `python -I tools/make_video_tour.py path` – new shot lengths; prints speeds and turn rates.
5. Re-render the frames (shot lengths after shot 4 move, so render all, about 2 minutes):
   `python -m http.server 8010` and `python -I tools/frame_receiver.py` in two terminals; open
   http://localhost:8010, wait for "Ready.", click **Start**, open the console (F12), paste the
   contents of `tools/video_capture.js`, then run `await VT.setup(); VT.run(1, 11);` and wait
   until `VT.status.state` is `"done"`.
6. `python -I tools/make_video_tour.py cards` then
   `python -I tools/make_video_tour.py assemble --ffmpeg FFMPEG` – writes the mp4 and srt.
7. Look at a few frames, then commit the mp4, srt, the changed clip, `narration.json` and
   `timeline.json`.

If only a caption or the sound mix changes, steps 6–7 are enough (no frames, no billing).

## 1. How to record

- **Desktop browser**, window 1920 × 1080, after **Start**. Map hidden (**N**), help panel closed.
  Eye height is the walk's own: camera 1.6 m above the rig (rig y 0.15).
- **Coordinates:** x = east (+) / west (−), z = south (+) / north (−). **Yaw** is the camera's
  left-right angle: 0 = looking north, +90 = west, −90 = east, 180 = south. Pitch + = looking up.
  Positions below are the rig's (x, z).
- **Speed:** the keyboard walk is 2 m/s, faster than this plan's 1.5 m/s limit. Smoothest is a
  scripted camera (sketch below); otherwise walk in short taps and edit.
- **Keep out of the car lanes.** A Model T drives the street every 1–2 minutes and **stops and
  honks** at anyone standing in its lane. Every road position in this plan is on the crown
  (x between −1.2 and +0.8), clear of both lanes. Don't drift east of x +1 or west of x −2.
- **Keep away from the people.** Everyone in this plan stays **7 m or more** from the camera, so no
  conversation box or one-line greeting starts (they trigger within 2.5 m) and the in-game voices
  don't talk over the narration. Background people are drawn only within 40 m.
- **Game sound:** keep it on (birds, horses, the car), mixed about 15 dB under the narration.
- **Shot 11 needs the passing Model T.** Record it as its own take: wait at the shot-11 start
  until you hear the engine approaching, then run the turn. Retake until the car crosses the
  frame during the hold.
- Optional: a narrower lens looks less distorted:
  `document.querySelector('#camera').setAttribute('camera', 'fov', 60)` in the console (F12).

Untested console sketch for a scripted camera (paste after Start; mouse untouched; reload the
page to stop it). It walks the keyframes of section 2 in a straight line and eases the turns:

```js
(() => {
  const rig = document.querySelector('#rig').object3D;
  const lc = document.querySelector('#camera').components['look-controls'];
  const R = Math.PI / 180;
  // [time s, x, z, yaw deg, pitch deg] — the "Keyframes" column of section 2
  const K = [[0,0,18,-135,4],[13,0,17,-128,4],[28,0,13,-75,0],[46,0.3,-1,-57,0],
    [64,-0.5,-7,90,8],[80,-0.5,-21,68,3],[99,-0.3,-30,-86,3],[111,0.2,-46.5,-35,0],
    [123,0.8,-63,-68,0],[136,0.5,-82,-38,10],[149,0,-100,-60,0],[165,-1,-103,60,2],
    [176,-1.1,-119,40,3],[187,-1.2,-135,25,4],[203,-1.1,-128,180,0],[209,-1,-121,180,0]];
  const t0 = performance.now();
  (function step() {
    const t = (performance.now() - t0) / 1000;
    const i = K.findIndex((k) => k[0] > t);
    if (i < 1) return;
    const a = K[i - 1], b = K[i], u = (t - a[0]) / (b[0] - a[0]), e = u * u * (3 - 2 * u);
    rig.position.x = a[1] + (b[1] - a[1]) * u;
    rig.position.z = a[2] + (b[2] - a[2]) * u;
    lc.yawObject.rotation.y = (a[3] + (b[3] - a[3]) * e) * R;
    lc.pitchObject.rotation.x = (a[4] + (b[4] - a[4]) * e) * R;
    requestAnimationFrame(step);
  })();
})();
```

## 2. Shot list

Times are from the start of the video. Distances are from the camera to the nearest person.
"Plain guess" fronts (24–30, 32–38, 79, 91–93, 95–97, 100–102 Main; see ACCURACY.md) are never
the subject of a shot. Some are at the edge of the frame for a moment (noted).

| # | Time | Camera start → end (x, z) | Yaw start → end (pitch) | Speed | What is in view |
|---|------|---------------------------|-------------------------|-------|-----------------|
| 1 | 0–13 s (13) | (0, 18) → (0, 17) | −135 → −128 (SE), pitch 4 | 0.1 m/s | The walk's start point. Masonic Hall (90–94) with its stone bank front; **Mr. Rittenhouse** (9.4, 25.1) before it, 12 m; Odd Fellows Hall at left. 100–102 Main (plain guess) is far off at the right edge only. |
| 2 | 13–28 s (15) | (0, 17) → (0, 13) | −128 → −75 (SE → ENE), pitch 4 → 0 | 0.3 m/s | Slow pan left off Rittenhouse along the east side: Masonic Hall, Odd Fellows Hall (82–84), the boy sorting apples at its crates (9.4 m). |
| 3 | 28–46 s (18) | (0, 13) → (0.3, −1) | −75 → −57 (ENE) | 0.8 m/s | Crossing Court St. The Nevius store (78 Main, 10.3, −7.3) grows ahead-right: tall brick front, awning; **Mr. Pickell** (9.5, −8.45) at the display window, 12 m; the **porter sweeping** (8.55, −5.3), 9 m. |
| 4 | 46–64 s (18) | (0.3, −1) → (−0.5, −7) | −57 → +90 (pan left through north to west), pitch 0 → 8 | 0.6 m/s | The pan passes up the street, then settles on the **Court House** (−18.3, −6.85) square-on: four columns, pediment, cupola. Tilt up enough to keep the cupola in frame. |
| 5 | 64–80 s (16) | (−0.5, −7) → (−0.5, −21) | 90 → 68 (W → WNW), pitch 8 → 3 | 0.9 m/s | Drift north along the west side: courthouse leaving frame left, then the **Hall of Records** (−17.7, −27.9) with its three stoops, and the **granite horse fountain** at the curb (−7.7, −29.8). |
| 6 | 80–99 s (19) | (−0.5, −21) → (−0.3, −30) | 68 → −86 (pan right through north to east), pitch 3 | 0.5 m/s | The **Union Hotel** (11.6, −30.75) square-on, with the parked **Model T** (5.3, −30) in the foreground, 5.6 m, and the **motorist** (7.45, −29.3) looking it over, 7.8 m. |
| 7 | 99–123 s (24) | (−0.3, −30) → (0.2, −46.5) → (0.8, −63) | −86 → −35 (at 111 s) → −68 | 1.4 m/s | Walk north on the crown. Lovell's (68 Main) and the long **Bank Building** (56–66) on the right; the **two women chatting** (8.4, −62.65), 7.6 m; the **shopper** (8.6, −70.5) and **Mr. Williamson** (10.9, −75.4) by the Bloomfield Ave corner, 11–15 m; the buggy at the curb. Do not look left (65 Main, front guessed). |
| 8 | 123–149 s (26) | (0.8, −63) → (0.5, −82) → (0, −100) | −68 → −38 (at 136 s, pitch 10) → −60 | 1.4 m/s | Across Bloomfield Ave: the **Rea Building** (10.85, −97.8), tilt up for the **clock cupola**; the delivery wagon at the curb; the **delivery man** (7.4, −100.8) shifting crates, 7.4 m; the **shoeshine boy** (7.9, −108.4) at 44–46 Main, 10 m. Do not look left (57 Main, front partly guessed). |
| 9 | 149–165 s (16) | (0, −100) → (−1, −103) | −60 → +60 (pan left through north to WNW), pitch 2 | 0.2 m/s | The **County Hotel** (−10.3, −112.1) with its long two-storey veranda; the **two men talking** at its south end (−9.1 / −8.0, −103), 7.6 m. Passing yaw 0, the plain-guess fronts 24–38 Main are briefly far ahead-right. |
| 10 | 165–187 s (22) | (−1, −103) → (−1.1, −119) → (−1.2, −135) | 60 → 40 (at 176 s) → 25, pitch 2 → 4 | 1.45 m/s | Walk north: the grocery at 35–37 with the **grocer's boy** (−9.8, −133) at its porch (left, seen mid-shot, 16 m), then the **Palace Theatre** (−10.3, −145.5) ahead-left, and far up the street the Presbyterian spire and the Soldiers' Monument. 24–30 Main (plain guess) stays at the right edge; don't turn right. |
| 11 | 187–209 s (22) | (−1.2, −135) → (−1.1, −128) → (−1, −121) | 25 → 180 by 203 s (pan **left**, through west, past the Palace and the grocery), hold 180 to the end, pitch 4 → 0 | 0.6 m/s | Looking back south down the street: County Hotel veranda on the right, the Rea clock cupola ahead-left. **The passing Model T** drives through the frame during the hold. Fade to black over the last 3 s. 32–38 Main (plain guess) stays behind-left. |

**Keyframes** (time, x, z, yaw, pitch), as in the console sketch: 0 s (0, 18, −135, 4) · 13 s
(0, 17, −128, 4) · 28 s (0, 13, −75, 0) · 46 s (0.3, −1, −57, 0) · 64 s (−0.5, −7, 90, 8) · 80 s
(−0.5, −21, 68, 3) · 99 s (−0.3, −30, −86, 3) · 111 s (0.2, −46.5, −35, 0) · 123 s (0.8, −63, −68, 0)
· 136 s (0.5, −82, −38, 10) · 149 s (0, −100, −60, 0) · 165 s (−1, −103, 60, 2) · 176 s (−1.1, −119,
40, 3) · 187 s (−1.2, −135, 25, 4) · 203 s (−1.1, −128, 180, 0) · 209 s (−1, −121, 180, 0).

Fastest stretch 1.45 m/s (shot 10). Fastest turns: shot 4 (147° in 18 s) and shot 11 (155° in
16 s), about 8–10° per second.

## 3. Narration

Read at about 2.3 words per second; each paragraph is shorter than its shot so there are pauses.
Start each paragraph about 1 s into its shot. Word counts are written words (spoken years count
a little longer; that is allowed for).

**Shot 1** (13 s; 22 words)
> This is Main Street in Flemington, New Jersey, on an afternoon about 1920, rebuilt from a 1921
> fire-insurance map and old photographs.

**Shot 2** (15 s; 30 words)
> Before the Masonic Hall stands Albert H. Rittenhouse, cashier of the Hunterdon County National
> Bank since 1895. The stone bank front behind him in fact opened only in March 1921.

**Shot 3** (18 s; 34 words)
> Across Court Street is the dry-goods store at 78 Main. Outside it stands John B. Pickell, a real
> clerk, who joined the Nevius store in 1895, at sixteen. The porter sweeping nearby is invented.

**Shot 4** (18 s; 35 words)
> Opposite is the Hunterdon County Court House, built in 1828, with its columned porch and cupola.
> The ground floor held the county jail; the courtroom was upstairs. This front follows a
> photograph taken around 1910.

**Shot 5** (16 s; 31 words)
> Beside it is the Hall of Records, built around 1870 for county offices, with its three separate
> doorways. At the curb stands a granite horse fountain, seen in photographs around 1910.

**Shot 6** (19 s; 31 words)
> On the right, the Union Hotel, whose front dates from 1878. A Model T waits at the curb, as in
> postcards of the 1910s, while an invented motorist looks it over.

**Shot 7** (24 s; 50 words)
> On the right is the Bank Building of 1897. The Flemington National Bank had its banking room at
> the far corner, where its president since 1915, Furman R. Williamson, stands. He, Mr. Pickell and
> Mr. Rittenhouse are real; the other people are invented, and every face and voice is imagined.

**Shot 8** (26 s; 52 words)
> Across Bloomfield Avenue rises the Rea Building of 1874, with the town clock in its cupola. A
> delivery man shifts crates, and a shoeshine boy waits by the shop the 1921 map calls "Shoe Shine
> and Fruits." Where no photograph survives, a front follows that map alone, and its details are
> guesses.

**Shot 9** (16 s; 32 words)
> Opposite stands the County Hotel, with its long two-storey veranda, as photographed between 1905
> and 1908, when pictures show men talking out front. The 1921 map still names it the County Hotel.

**Shot 10** (22 s; 40 words)
> On the left, the grocer's boy waits at his porch. Beyond him is the Palace Theatre, which the
> 1921 map already shows; when it opened is not known. In the distance are the Presbyterian church
> spire and the Soldiers' Monument.

**Shot 11** (22 s; 46 words)
> Looking back south, the street lies in late sun as a Model T goes by. This walk was built from
> the 1921 map and period photographs, with much of the research and modelling done with AI
> assistants working under the maker's direction. Made by Tarik Labuda.

**Totals:** 403 words, 2,315 characters (with spaces).

**If no car passes in shot 11**, say instead: "Looking back south, the street lies in late sun."
(same rest of the paragraph).

### Where each fact comes from

| Shot | Statement | Source |
|------|-----------|--------|
| 1 | 1921 fire-insurance map, old photographs; "about 1920" | ACCURACY.md, main sources; scene date is the maker's choice (section d) |
| 2 | Rittenhouse cashier since 1895; stone front opened March 1921 | ACCURACY.md (c), (d) item 2; Comptroller lists via SPMC; Goodspeed |
| 3 | Pickell a real clerk; joined the Nevius store in 1895 aged 16; porter invented | PI-1 (Whitehouse Review 1945 via 78main blog); ACCURACY.md (c) |
| 4 | Court House 1828; jail on the ground floor, courtroom above; front from a c. 1910 straight-on photo | CH-1, CH-2 (Goodspeed, Preservation NJ); P02 |
| 5 | Hall of Records c. 1870 (1870 or 1871), county offices, three separate doorways (until the 1928 remodel); fountain at the curb, photos c. 1910 | CO-1, CO-2, CO-3; SA-1, SA-3 |
| 6 | Union Hotel front 1878; Model T at the curb in 1910s cards; motorist invented | UH-1 (Wikipedia); SA-19 (P08, P19); index.html extra X9 |
| 7 | Bank Building 1897; bank's room at the north (Bloomfield) end; Williamson president since 1915; three real people; faces and voices imagined | BA-1, BA-3; ACCURACY.md (c) |
| 8 | Rea Building 1874, town clock in the cupola; map label "Shoe Shine & Fruits"; guessed fronts follow the map | RE-1, RE-10; BK-1; ACCURACY.md evidence levels |
| 9 | Two-storey veranda; photos 1905 and 1908; men talking out front in those photos; "County Hotel" on the 1921 map | CY-9, CY-13, CY-5; index.html extras X2/X3 note (c. 1905–08 photos) |
| 10 | Palace Theatre on the 1921 map, opening date not found; spire and monument | ACCURACY.md (a) row 31; PLAN.md Palace spec; ACCURACY.md (b) north end |
| 11 | How it was made; AI assistance | README.md, "How it was made" |

Deliberately **not** said: who owned or ran 78 Main in 1920; Pickell as manager; the Rea
Building's 1920 tenants or post office; the County Hotel's 1920 proprietor or wall finish; the
Masonic Hall front date beyond the one plain correction; the Union Hotel's proprietor; any fair,
race, price or electric-light dates.

## 4. Pronunciation note for the narrator voice

None of these was checked against a local speaker or a published guide. The walk's own voices use
the respellings in `tools/make_voices_elevenlabs.py` (`RESPELL`); use the same ones so the video
matches the walk.

| Word | Say | Respelling for the TTS | Status |
|------|-----|------------------------|--------|
| Flemington | FLEM-ing-tun | (none needed) | Standard reading; not checked locally |
| Hunterdon | HUN-ter-dun | (none needed) | Used in the walk; **unverified** (ACCURACY.md e3) |
| Nevius | NEE-vee-us | "Neevius" | Owner decision 2026-11-16; **unverified** |
| Pickell | PICK-ul (like "pickle") | "Pickle" | Used in the walk; **unverified** |
| Fulper | FULL-per | "Fullper" | Used in the walk; **unverified** (not in this narration) |
| Rittenhouse | RIT-un-house | (none needed) | **Unverified** |
| Rea (Building) | RAY (guess) | "Ray" | **Unverified, pure guess**: no source and not used by any voice in the walk. Ask the Society; "REE" is the other possibility. |
| Wurts | WURTS (rhymes with "hurts") | (none needed) | **Unverified** (not in this narration) |

Years: "nineteen twenty", "eighteen twenty-eight", "nineteen-tens". "78 Main" = "seventy-eight
Main". "Furman R. Williamson" = "FUR-man R. Williamson" (the Comptroller lists spell it "Firman").

## 5. Claims the owner should check

1. **Pickell at 78 Main.** The narration places him outside "the dry-goods store at 78 Main" and
   says he joined "the Nevius store" in 1895. Whether the Nevius store was at 78 Main in 1920 is
   disputed (ACCURACY.md e1). The pairing is the walk's, not proven. The 1895 date rests on a 1945
   newspaper article known only as quoted on the 78main blog.
2. **Union Hotel "front dates from 1878"**: from Wikipedia only; the hotel's own sources were not
   recorded (HISTORY-SOURCES 2.9).
3. **Hall of Records "around 1870"**: the sources say 1870 (HCHS) or 1871 (Goodspeed).
4. **"Men talking out front" at the County Hotel**: from the index.html note on the two invented
   men ("c. 1905–08 photos: men standing and talking there"); the photos were viewed online and
   are not kept locally.
5. **Model T "as in postcards of the 1910s"**: the 1910 and 1910s Union Hotel cards were read as
   showing Model Ts (SA-19); not re-checked.
6. **Fountain "seen in photographs around 1910"**: the main fountain photo is undated (dated
   c. 1910 from its content). Its exact spot in the walk is a guess within about 3 m.
7. **Spire and monument visible from the Palace Theatre**: from GUIDE.md; check in the recording,
   or cut that sentence.
8. **Rea pronunciation**: unknown (section 4).
9. **ACCURACY.md is out of date in two places** (not changed by this plan): section (d) still
   says cars "are heard but not seen moving" (a Model T now drives by), and section (c) lists only
   the porter among the background people (the motorist, the Model T driver, the delivery man,
   the shoeshine boy, the apple-sorting boy, the two women and the two men at the County Hotel are
   missing). The narration's "the other people are invented" is true either way.
