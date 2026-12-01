# Flemington Main Street, c. 1920

A walk-through of Main Street in Flemington, New Jersey, as it may have looked on a warm
afternoon in early September 1920. You can walk the street in a web browser or in a VR headset,
look at the buildings, hear the town, and talk to five townspeople. It runs in a web page:
nothing has to be installed.

**Open it here: https://tlabuda7.github.io/flemington-historic-walk/**

**Video tour** (no headset needed, 3 min 44 s, narrated, with subtitles):
[media/video-tour/flemington-main-street-tour.mp4](media/video-tour/flemington-main-street-tour.mp4)
(online: https://tlabuda7.github.io/flemington-historic-walk/media/video-tour/flemington-main-street-tour.mp4; subtitles:
[flemington-main-street-tour.srt](media/video-tour/flemington-main-street-tour.srt)). Still pictures:
[media/screenshots/](media/screenshots/).

Made by Tarik Labuda, 2026.

## How to open it

- **On a computer** (Windows, Mac or Linux): open the link in Chrome, Edge or Firefox. Wait
  until the street appears, then click once on the picture.
- **On a Meta Quest headset**: open the Quest's own **Browser**, type the link, and wait for the
  street to load. Then press the **VR** button (goggles icon) in the bottom-right corner of the
  page. The project was made and tested for the **Quest 2**. A Quest 3 should work, but it has not
  been tested.
- **On a PC with a Quest connected by Quest Link** (cable or Air Link): start Link, open the link
  in Chrome or Edge on the PC, and press the **VR** button.
- **On a phone or tablet**: you can only look around from the starting spot. Walking is not
  supported on touch screens. See [docs/GUIDE.md](docs/GUIDE.md).

It needs a reasonably modern device and a good internet connection. **The whole walk is about
100 MB** (buildings, textures, sounds and voices). Most of it downloads at the start, so the
first visit can take a minute or two. Later visits may be faster, because the browser can keep a copy.

## Controls

These are the same instructions the page shows in its top-left corner.

**On a computer**
- Wait for the loading bar on the start screen, then press **Start**. The **?** button (or **H**) shows the controls again.
- Click the scene to look around with the mouse. Press **Esc** to get the mouse back.
- **W A S D** or the **arrow keys** walk. Hold **Shift** to walk faster.
- **N** shows or hides the map (top right).
- **M** turns the sound off and on.

**In VR (Quest controllers)**
- **Left stick** walks. Hold the **left trigger** to walk faster.
- **Right stick** turns you in steps.
- **Y** button shows the map.

**Talking to people**
- Walk up to someone (within a few steps) and they start to speak.
- Pick a reply with the keys **1**, **2** or **3**, or click it. In VR, point the right
  controller at a reply and pull the **right trigger**.
- While someone is speaking, press **Space**, click, or pull the trigger to show the whole line
  at once. The voice keeps going.
- Walk away to end the conversation.

**Sound** starts with your first click or key press (or when you press the VR button).

## What you can see and do

- **About 220 metres of Main Street**, from just north of the Palace Theatre to the corner
  drugstore at Higgins Avenue (today's Chorister Place) at the south end. Every building on
  that stretch is modelled from the outside. Beyond both ends, and down the side streets, you
  can see churches, houses and other buildings that you cannot walk to.
- **The landmarks**: the Hunterdon County Court House, the Union Hotel, the Hall of Records,
  the Wurts law office, the Flemington National Bank, the Nevius store, the Rea ("Clock Tower")
  Building, the County Hotel, the Palace Theatre, the Masonic Hall and the Odd Fellows Hall.
- **Five people you can talk to:**
  - **Mr. John B. Pickell**, clerk at the Nevius dry-goods store, 78 Main St (a real person).
  - **Mr. Albert H. Rittenhouse**, cashier of the Hunterdon County National Bank, Masonic Hall,
    90–94 Main St (a real person).
  - **Mr. Furman R. Williamson**, president of the Flemington National Bank, Bank Building,
    56–66 Main St (a real person).
  - **A shopper**, a woman out shopping in front of the Bank Building (invented, no name).
  - **The grocer's boy**, outside the grocery at 35–37 Main St (invented, no name).
  - A store porter sweeping outside the Nevius store also calls out a greeting (invented).
- **The 1921 map**: a small copy of the September 1921 Sanborn fire-insurance map shows where you are.
- **Sounds**: birds, a murmur of voices near the hotel and the courthouse, horses and wagons,
  Model T Fords passing out of sight, a shop-door bell, a distant church bell striking five, and
  a far-off train whistle.

What is documented and what is a guess is explained in [docs/ACCURACY.md](docs/ACCURACY.md).
Please read it before you present the walk as history.

## How it was made

The street plan, the building sizes and the building uses come from the September 1921 Sanborn
fire-insurance map (Library of Congress). The look of each building comes from old postcards and
photographs where they exist (about 1905–1925), and from Historic American Buildings Survey
photos. Each building was modelled in Blender with a script, painted with free (CC0) textures from Poly
Haven, and given baked late-afternoon sunlight. The people were built from free (CC0) character
parts. Their voices are synthetic speech made with ElevenLabs. The web page uses A-Frame, a free
toolkit for 3D and VR on the web. Much of the research, measuring and modelling was done with
AI assistants (Anthropic's Claude) working under the maker's direction.

## Thanks and credits

With thanks to **Amanda Flatin**, a Flemington resident whose idea this project was and who provided
guidance and insight throughout.

Photographs and maps consulted:

- The [West Jersey History Project](https://westjerseyhistory.org/images/hunterdon/flemington/)
  (westjerseyhistory.org), Flemington gallery: most of the old postcards and photographs the
  buildings were modelled from.
- The Hunterdon County Historical Society: the Asher Stryker glass plate of Main Street
  (c. 1906–10).
- The [Library of Congress](https://www.loc.gov/): Historic American Buildings Survey (HABS)
  photographs, the 1910 and 1921 Sanborn fire-insurance maps, and two Flemington booklets
  (1898, 1910) scanned for the [Internet Archive](https://archive.org/details/flemingtonwheret00flem).
- [Goodspeed Histories](https://goodspeedhistories.com/),
  [Cinema Treasures](https://cinematreasures.org/theaters/15430) (the Palace Theatre) and the
  [78main.wordpress.com](https://78main.wordpress.com/) history blog.
- U.S. Geological Survey, 3D Elevation Program (the shape of the distant hills).

The West Jersey History, Historical Society, Goodspeed and Cinema Treasures pictures were used for
reference only, to model from; they are not reproduced in the walk or in this repository.

## More documents

- [docs/GUIDE.md](docs/GUIDE.md): guide for the historical society (showing it to visitors,
  a 5-minute tour, troubleshooting, keeping it online).
- [docs/ACCURACY.md](docs/ACCURACY.md): what is documented and what is a guess.
- [docs/LICENSES.md](docs/LICENSES.md): who owns what, and what you may do with it.
- [LICENSE](LICENSE) and [LICENSE-CONTENT.md](LICENSE-CONTENT.md): the project's licences.
- [SOURCES.md](SOURCES.md): every outside file used, with its licence (detailed).
- [HISTORY-SOURCES.md](HISTORY-SOURCES.md): a register of historical claims and their sources
  (compiled 4 November 2026; the newer details are in PLAN.md).
- [PLAN.md](PLAN.md): the maker's full working notes, one section per building (very long).

## Licence

© 2026 Tarik Labuda. Code (`index.html`, `js/`, `tools/`): [MIT](LICENSE). Models, self-made
textures, texts and documents: [CC BY 4.0](LICENSE-CONTENT.md), credit "Flemington Main Street,
c. 1920, by Tarik Labuda (2026), CC BY 4.0". Material by others (maps, photos, textures, sounds,
voices, the A-Frame libraries in `js/vendor/`) keeps its own licence: see
[docs/LICENSES.md](docs/LICENSES.md) and [SOURCES.md](SOURCES.md).
