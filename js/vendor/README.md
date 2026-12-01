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
| `webxr-input-profiles-assets-1.0.20/controllers/oculus/oculus-touch-controller-v3-left.glb`, `-v3-right.glb` | Quest 2 Touch controller models (profile `oculus-touch-v3`), shown in VR by A-Frame's `oculus-touch-controls` | https://cdn.jsdelivr.net/npm/@webxr-input-profiles/assets@1.0.20/dist/profiles/oculus-touch-v3/left.glb, `right.glb` | MIT, © 2019 Amazon: `webxr-input-profiles-assets-1.0.20/LICENSE.md` (from https://cdn.jsdelivr.net/npm/@webxr-input-profiles/assets@1.0.20/LICENSE.md) |
| `webxr-input-profiles-assets-1.0.20/controllers/meta/quest-touch-plus-left.glb`, `-right.glb` | Quest 3 controller models (profile `meta-quest-touch-plus`), same use | https://cdn.jsdelivr.net/npm/@webxr-input-profiles/assets@1.0.20/dist/profiles/meta-quest-touch-plus/left.glb, `right.glb` | as above |
| `webxr-input-profiles-assets-1.0.20/controllers/meta/quest-touch-pro-left.glb`, `-right.glb` | Quest Pro controller models (profile `meta-quest-touch-pro`), same use | https://cdn.jsdelivr.net/npm/@webxr-input-profiles/assets@1.0.20/dist/profiles/meta-quest-touch-pro/left.glb, `right.glb` | as above |

### About the controller models

They come from `@webxr-input-profiles/assets` version 1.0.20, the W3C Immersive Web group's
package of controller models (repo https://github.com/immersive-web/webxr-input-profiles, folder
`packages/assets`). Its `LICENSE.md` is the MIT licence, copyright 2019 Amazon, and its README
says the assets are available under the MIT licence. (Its `package.json` has no `license` field;
the licence file and README are the statement.) The README also notes that the models show the
manufacturers' trademarks only to depict the devices accurately; the licence does not grant use
of those trademarks.

The files are byte-for-byte unchanged (downloaded 2026-11-30). They are only **renamed** to the
file names A-Frame 1.6.0 asks for (`<profile>/left.glb` became e.g.
`controllers/oculus/oculus-touch-controller-v3-left.glb`). SHA-256 of each file:

| File | SHA-256 |
|---|---|
| `oculus-touch-controller-v3-left.glb` | `5a3015792dac074b31607e63eeb75743eac479540a36739e5f94b65335a7f88a` |
| `oculus-touch-controller-v3-right.glb` | `18a2e651328b684d3aeeef9f16c083af1eea9c1f98f78f9da94960432c8a021b` |
| `quest-touch-plus-left.glb` | `41a35b80221398d37029cbfaa9e39084ccd43e0206be72a5e8460f52e7882cb4` |
| `quest-touch-plus-right.glb` | `5126d638fb1d03e05d16d8eec3b31b9588df88eaa8b42cc21b857fac3bd44916` |
| `quest-touch-pro-left.glb` | `5f64ff585815292bd7e35ac0db67e269cd10dd9f215f8a5f14b29de4c83819f9` |
| `quest-touch-pro-right.glb` | `de508862ac1460814b9236441982dfe2611ac5b1002d48503186e35a09d38272` |

Until 2026-11-30 this folder held copies from `https://cdn.aframe.io/controllers/` (the A-Frame
project's asset site, repo aframevr/assets, which states no licence). Those were removed and
replaced by these MIT copies; the files turned out to be identical (same SHA-256), so the walk
looks and behaves exactly as before.

## How A-Frame finds the controller models

A-Frame normally downloads controller models from `https://cdn.aframe.io/`. `index.html` sets
`window.AFRAME_CDN_ROOT = 'js/vendor/webxr-input-profiles-assets-1.0.20/'` before loading
A-Frame, so it uses the copies here instead. Only the Quest controllers are included. Other headsets' controllers (Valve Index,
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
