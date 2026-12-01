# Licences: who owns what

A plain summary of the licences in this project. The full, file-by-file list is in
[SOURCES.md](../SOURCES.md). This page is not legal advice.

Made by Tarik Labuda, 2026.

## The project's own work

This covers the web page and code (`index.html`, `js/`), the 3D models (`assets/models/`), the
textures and baked lighting the maker made, the scripts (`tools/`), the dialogue texts
(`data/dialogue/`) and these documents.

- **Code** (`index.html`, `js/` except `js/vendor/`, and `tools/`): **MIT licence**, see
  [LICENSE](../LICENSE). "Copyright (c) 2026 Tarik Labuda".
- **Models, self-made textures, dialogue texts and documents**: **CC BY 4.0**, see
  [LICENSE-CONTENT.md](../LICENSE-CONTENT.md). Anyone may copy, change and share them, also
  commercially, if they give credit. Credit line:
  "Flemington Main Street, c. 1920, by Tarik Labuda (2026), CC BY 4.0"
  with a link to https://creativecommons.org/licenses/by/4.0/ .
- Textures that `SOURCES.md` marks "own work (CC0)" were already released as CC0 and stay CC0.
- Everything made by others (below) keeps its own licence.

## Maps and survey photos: public domain

- **Sanborn fire-insurance maps**, Flemington, November 1910 and September 1921, Library of
  Congress. Published before 1926; the Library lists no known restrictions. Public domain.
  The mini map in the walk is made from the 1921 sheets.
- **Historic American Buildings Survey (HABS) photos**, Library of Congress (courthouse,
  Union Hotel, Wurts law office). U.S. Government work. Public domain.
- **Photos from two Flemington booklets** (1898 and 1910), scanned by the Library of Congress for
  the Internet Archive. Published before 1929. Public domain in the U.S.
- **Elevation data** for the distant hills: U.S. Geological Survey, 3D Elevation Program.
  Public domain. (USGS asks for a credit line, "U.S. Geological Survey, 3D Elevation Program", if
  convenient.)

## Textures and sky: CC0

- All photo textures (brick, stone, wood, slate, cloth and so on) and the sky come from
  **Poly Haven** (polyhaven.com). They are **CC0**: free for any use, no credit needed.
- Many were re-coloured or combined by the maker. The originals stay CC0.

## People (3D characters): CC0 parts

- **Skeleton and movements** (standing, talking, walking): Quaternius "Universal Animation
  Library" and "Universal Base Characters", free tier. **CC0.**
- **Faces, skin, eyes and hair**: MakeHuman system assets. **CC0.**
- The **MPFB** Blender add-on was used as a tool only (GPL); it is not part of the project. Its
  makers state that characters made with it are CC0.
- The finished characters were built by the maker on top of these CC0 parts.

## Sounds

| Source | Files | Licence | Credit required? |
|---|---|---|---|
| BigSoundBank (Joseph Sardin and others) | horse neigh and snort, Model T horn, church bell, train whistle (and a wind recording that is no longer used) | CC0 | No |
| Wikimedia Commons, recordings by G. McGrane | the four bird songs | Public domain | No |
| Freesound, user "craigsmith" | crowd murmur, horse and carriage, buckboard wagon, Model T running and stopping, shop bell | CC0 (marked by the uploader) | No |

**One caution:** the "craigsmith" files are his digital copies of **old studio sound-effect
records** (about 1930s–60s). He released them as CC0, but who owned the original recordings is not
documented. `SOURCES.md` recommends swapping them if clean CC0 or public-domain alternatives turn up.

**No sound in the walk requires a credit line.**

## Voices: synthetic speech (ElevenLabs)

- The voices of Mr. Pickell, Mr. Rittenhouse, Mr. Williamson, the shopper, the grocer's boy
  and the store porter are **synthetic speech made with ElevenLabs**, recorded on the **maker's
  paid plan**. That plan allows commercial use and needs no credit. The page credits ElevenLabs anyway.
- No real person's voice was copied. Two are ElevenLabs stock voices; the others were "designed"
  from written descriptions.
- **The existing voice clips can stay in use.**
- **New or changed lines need new recordings.** The maker's ElevenLabs account will not be
  available to the society, so new lines would need **the society's own ElevenLabs account** (or
  another voice tool). The voices would then not sound exactly the same. The voice settings are
  in `data/voices-elevenlabs.json`.
- Older test voices (Kokoro and Piper) are no longer used. They exist only in the project's
  git history.

## Code libraries

- **A-Frame 1.6.0** and **aframe-extras 7.7.0**: MIT licence. Copies are included in the
  project folder (`js/vendor/`), so the walk does not depend on other websites.
- **Quest controller models** shown in VR (`js/vendor/webxr-input-profiles-assets-1.0.20/`):
  from the W3C Immersive Web package `@webxr-input-profiles/assets` 1.0.20, **MIT licence**
  (© 2019 Amazon; licence file `LICENSE.md` in that folder). Unchanged, only renamed to the file
  names A-Frame looks for. Details and licence files: `js/vendor/README.md`.

## Lettering in pictures

A few signs (for example the carved bank name on the Masonic Hall and the "DEMOCRAT" board) were
drawn with fonts installed on the maker's Windows computer (Times New Roman Bold, Rockwell Bold).
Only the finished pictures are in the project; no font files are included.

## Thanks

With thanks to **Amanda Flatin**, a Flemington resident whose idea this project was and who provided
guidance and insight throughout. The West Jersey History Project's Flemington gallery provided most of the
reference photographs (see the list below and the README's "Thanks and credits").

## Reference photos that are NOT in the project

Many old postcards and photos were used **only for looking at** while modelling. They are **not
in the project** and were never uploaded. **The society receives none of them.**

- **West Jersey History Project** postcards and photos (westjerseyhistory.org). Reposting rights
  were not confirmed, so they stayed on the maker's computer only. `SOURCES.md` lists them with links.
- **Hunterdon County Historical Society**: the Asher Stryker glass plate (c. 1906–10), used under
  the Society's personal study / research terms.
- **Goodspeed Histories** web images and a **Cinema Treasures** postcard of the Palace Theatre:
  looked at only.

The street map positions used two coordinates and a bearing from OpenStreetMap; no OpenStreetMap
map data is stored in the project.
