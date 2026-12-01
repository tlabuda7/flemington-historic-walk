# Third-party code libraries (vendored)

Copies of the libraries the walk needs, kept in this folder so the walk works without loading
anything from other websites. The files are **unchanged** copies of the originals (downloaded
2026-11-30). They are **not** covered by the project's own licences (LICENSE,
LICENSE-CONTENT.md); each keeps its own licence below.

| File | Library, version | Source URL | Licence |
|---|---|---|---|
| `aframe-1.6.0.min.js` | A-Frame 1.6.0 (includes its build of three.js) | https://aframe.io/releases/1.6.0/aframe.min.js | MIT, © A-Frame authors: `LICENSE-aframe.txt` (from https://github.com/aframevr/aframe/blob/v1.6.0/LICENSE) |
| `aframe-extras-7.7.0.loaders.min.js` | aframe-extras 7.7.0, loaders bundle (`animation-mixer`) | https://cdn.jsdelivr.net/npm/aframe-extras@7.7.0/dist/aframe-extras.loaders.min.js | MIT, © Don McCurdy: `LICENSE-aframe-extras.txt` (from https://cdn.jsdelivr.net/npm/aframe-extras@7.7.0/LICENSE) |
| `aframe-extras-7.7.0.loaders.min.js.LICENSE.txt` | licence notice shipped with the file above (bundled fflate 0.8.2, MIT) | https://cdn.jsdelivr.net/npm/aframe-extras@7.7.0/dist/aframe-extras.loaders.min.js.LICENSE.txt | MIT |
| `aframe-cdn/controllers/oculus/oculus-touch-controller-v3-left.glb`, `-v3-right.glb` | Quest 2 Touch controller models, shown in VR by A-Frame's `oculus-touch-controls` | https://cdn.aframe.io/controllers/oculus/ | Hosted by the A-Frame project (repo https://github.com/aframevr/assets, which states no licence of its own). The same Meta controller models are published by the W3C Immersive Web group in `@webxr-input-profiles/assets` under the MIT licence. Redistributed unchanged for offline use. |
| `aframe-cdn/controllers/meta/quest-touch-plus-left.glb`, `-right.glb`, `quest-touch-pro-left.glb`, `-right.glb` | Quest 3 / Quest Pro controller models (same use) | https://cdn.aframe.io/controllers/meta/ | as above |

## How A-Frame finds the controller models

A-Frame normally downloads controller models from `https://cdn.aframe.io/`. `index.html` sets
`window.AFRAME_CDN_ROOT = 'js/vendor/aframe-cdn/'` before loading A-Frame, so it uses the copies
here instead. Only the Quest controllers are included. Other headsets' controllers (Valve Index,
HTC Vive, Pico, Windows Mixed Reality, older Oculus Rift / Quest 1 models) and the hand-tracking
hand models are not copied: on those, the VR controller or hand model simply does not show;
walking and everything else still works.

## Still on other websites (not needed by the walk)

- The A-Frame **inspector** (developer tool opened with Ctrl+Alt+I) loads from unpkg.com.
- A-Frame's **text fonts** (cdn.aframe.io/fonts/): the walk does not use A-Frame's `text`
  component, so nothing is fetched.
- The **Draco decoder** (gstatic.com): only used for Draco-compressed models; the walk's
  models are not compressed that way.
- On some phones A-Frame adds an "apple-touch-icon" link to aframe.io (only used when saving the
  page to an iPhone home screen).

## Updating

To change versions, download the new files here (keep the version in the filename), update
the `<script>` links in `index.html` (and their `?v=` tags) and this table.
