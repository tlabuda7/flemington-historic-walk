/*
 * Page UI: the start screen, the help card and the About panel (index.html, "PAGE UI").
 * Plain HTML over the 3D view, so none of it shows inside the headset.
 *
 * - Start screen: shown on page load. The loading line counts the scene's gltf-model
 *   entities as they finish loading ("model-loaded" / "model-error"). "Start" (or Enter)
 *   hides it; that click is also the first gesture that starts the street sounds
 *   (js/ambience.js listens for it). Entering VR hides it too.
 * - Help: the "?" button (top left) or H shows / hides the help card.
 * - About: from the start screen or the help card; Esc, the close button or a click
 *   outside the card closes it.
 */
(function () {
  'use strict';

  // Count models as they load. Listening on document (capture) from the <head> means no
  // early "model-loaded" event is missed. Only entities with gltf-model are counted.
  const done = new Set();
  let total = 0;
  let sceneLoaded = false;
  let statusEl = null, barEl = null;

  function updateLoading() {
    if (!statusEl) return;
    const n = Math.min(done.size, total);
    const ready = sceneLoaded && n >= total;
    if (ready) {
      statusEl.textContent = 'Ready.';
      barEl.style.width = '100%';
    } else {
      statusEl.textContent = total
        ? 'Loading the town… ' + n + ' of ' + total
        : 'Loading…';
      barEl.style.width = (total ? Math.round((100 * n) / total) : 0) + '%';
    }
  }

  function onModel(e) {
    const t = e.target;
    if (t && t.hasAttribute && t.hasAttribute('gltf-model')) {
      done.add(t);
      updateLoading();
    }
  }
  document.addEventListener('model-loaded', onModel, true);
  document.addEventListener('model-error', onModel, true);

  function setup() {
    const scene = document.querySelector('a-scene');
    const start = document.getElementById('start-screen');
    const startBtn = document.getElementById('start-btn');
    const help = document.getElementById('help');
    const helpBtn = document.getElementById('help-btn');
    const helpClose = document.getElementById('help-close');
    const about = document.getElementById('about');
    const aboutClose = document.getElementById('about-close');
    statusEl = document.getElementById('load-status');
    barEl = document.getElementById('load-bar');
    if (!scene || !start) return;

    total = document.querySelectorAll('[gltf-model]').length;
    const onSceneLoaded = () => { sceneLoaded = true; updateLoading(); };
    if (scene.hasLoaded) onSceneLoaded(); else scene.addEventListener('loaded', onSceneLoaded, { once: true });
    updateLoading();

    let started = false;
    let aboutReturn = null;   // element to focus again when About closes

    function setHelp(on) {
      help.hidden = !on;
      helpBtn.setAttribute('aria-expanded', on ? 'true' : 'false');
    }

    function begin() {
      if (started) return;
      started = true;
      start.hidden = true;
      helpBtn.hidden = false;
      if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    }

    function openAbout(from) {
      aboutReturn = from || null;
      about.hidden = false;
      aboutClose.focus();
    }

    function closeAbout() {
      about.hidden = true;
      const back = aboutReturn;
      aboutReturn = null;
      // Back to the start screen's button; elsewhere drop focus so Space / keys go to the scene.
      if (back && !start.hidden && back.offsetParent) back.focus();
      else if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    }

    startBtn.addEventListener('click', begin);
    document.querySelectorAll('.ui-about-open').forEach((b) =>
      b.addEventListener('click', () => openAbout(b)));
    aboutClose.addEventListener('click', closeAbout);
    about.addEventListener('click', (e) => { if (e.target === about) closeAbout(); });
    helpBtn.addEventListener('click', () => { setHelp(help.hidden); helpBtn.blur(); });
    helpClose.addEventListener('click', () => { setHelp(false); helpClose.blur(); });

    window.addEventListener('keydown', (e) => {
      if (e.repeat) return;
      if (e.code === 'Escape' && !about.hidden) { e.preventDefault(); closeAbout(); return; }
      if (e.code === 'Escape' && started && !help.hidden) { setHelp(false); return; }
      if (!started && !about.hidden) return;
      if (!started && (e.code === 'Enter' || e.code === 'NumpadEnter') &&
          document.activeElement === document.body) { begin(); return; }
      if (e.code === 'KeyH' && started && about.hidden) setHelp(help.hidden);
    });

    // Headset: entering VR skips the start screen (DOM overlays don't show in VR anyway).
    scene.addEventListener('enter-vr', () => { begin(); setHelp(false); });

    startBtn.focus();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', setup);
  else setup();
})();
