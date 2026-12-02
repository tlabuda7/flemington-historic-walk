/*
 * people.js — townspeople you can talk to.
 *
 *   npc          A person who notices you when you walk up, turns to face you and talks.
 *                Their lines come from a JSON file in data/dialogue/ (one file per person).
 *   blob-shadow  A soft dark patch on the ground under someone's feet (1 draw call).
 *   dialogue     (system) The one shared speech panel, plus the controls that pick replies:
 *                  VR:      point the right controller's laser at a reply, pull the right trigger.
 *                  Desktop: click a reply with the mouse, or press 1, 2 or 3.
 *   extra        A background person doing one looping task (shared body kit + atlas; see
 *                "extras" near the end of this file).
 *
 * Usage (see index.html):
 *   <a-entity id="npc-pickell" position="9.5 0.15 -8.45" rotation="0 -60 0"
 *     gltf-model="url(assets/models/npc-pickell.glb)"
 *     animation-mixer="clip: Idle; crossFadeDuration: 0.4"
 *     npc="dialogue: data/dialogue/pickell.json; voice: assets/audio/voices/pickell/;
 *          radius: 2.5; closeRadius: 4"
 *     blob-shadow></a-entity>
 *
 * Voice (optional): `voice` is a folder with one <node-id>.ogg per line plus timings.json
 * ({ node-id: { duration_s, words: [{ w, start, end }] } }). When a line opens, its clip plays
 * from the person's head through the shared audio of js/ambience.js (so M mutes it too), the
 * text appears word by word in step with `words[].start`, and the replies show when he has
 * finished. 1-3 / Space / Enter / a click / the right trigger during a line = show it all now
 * (the voice keeps going); picking a reply starts the next line. If a clip is missing or the
 * sound has not started yet, the line simply appears in full, as before. `voiceVersion: 2`
 * adds ?v=2 to the voice URLs (bump it after re-recording; the dialogue URL can carry its own ?v=).
 *
 * Far away (npc `hideBeyond`, default 60 m) a person and their shadow are not drawn, to save
 * triangles in the long views; never while talking.
 *
 * `animation-mixer` comes from aframe-extras (loaders bundle), loaded in index.html.
 * Adding another person = one more JSON file + one more entity like the one above.
 */

/* ------------------------------------------------------------------ */
/* Where the next line comes from: the "provider"                      */
/* ------------------------------------------------------------------ */
/*
 * scriptedProvider reads the hand-written dialogue from the person's JSON file.
 * getNode() returns a Promise so that a slower provider (e.g. an AI) can drop in later
 * without changing the panel code. A node is { text: "...", replies: [{ text, next }] };
 * next: null means "close the conversation".
 */
const scriptedProvider = {
  getNode(dialogue, nodeId /* , history */) {
    return Promise.resolve(dialogue.nodes[nodeId] || null);
  }
};

/*
 * ===== AI HOOK (future, NOT implemented, makes no network calls) =====
 * Idea: let a person answer free questions. The panel would ask an `aiProvider` instead of
 * scriptedProvider when the entity has `npc="...; ai: true"`. It would POST the
 * conversation so far plus the JSON's "brief" (who they are, the sourced facts, and
 * "say you don't know rather than invent") to a small server of our own (for example a
 * Cloudflare Worker that keeps the Claude API key secret; never put a key in this file),
 * and get back { text, replies: [2-3 suggested replies] }. A 4th reply such as
 * "Ask something else..." would then offer picked prompts or speech-to-text.
 * The owner has to decide on the running cost first. Sketch only:
 *
 *   const aiProvider = {
 *     async getNode(dialogue, nodeId, history) {
 *       // const res = await fetch('https://<our-worker>/talk', {
 *       //   method: 'POST',
 *       //   headers: { 'Content-Type': 'application/json' },
 *       //   body: JSON.stringify({ id: dialogue.id, brief: dialogue.brief, history })
 *       // });
 *       // return res.json();   // { text, replies: [{ text, next: 'ai' | null }] }
 *     }
 *   };
 */
function providerFor(npcData) {
  if (npcData.ai) {
    console.warn('npc: ai is not implemented yet; using the scripted dialogue.');
  }
  return scriptedProvider;
}

/* ------------------------------------------------------------------ */
/* npc                                                                 */
/* ------------------------------------------------------------------ */
AFRAME.registerComponent('npc', {
  schema: {
    dialogue:    { default: '' },   // URL of the JSON file
    radius:      { default: 2.5 },  // walk this close (m, horizontal) to start talking
    closeRadius: { default: 4 },    // walk further than this away to end the conversation
    turnTime:    { default: 0.6 },  // seconds to turn to face you (and back)
    brightness:  { default: 1.0 },  // scales the material colour if he looks too dark/bright
    ai:          { default: false }, // future: use the AI provider (see AI HOOK above)
    voice:       { default: '' },   // folder with <node-id>.ogg + timings.json ('' = text only)
    voiceHeight: { default: 1.65 }, // mouth height above the feet (m)
    voiceGain:   { default: 1.3 },
    // Appended as ?v=<version> to timings.json and every clip URL: change it when the clips
    // are re-recorded, so browsers (the Quest) don't play the old cached ones. '' = none.
    voiceVersion: { default: '' },
    // Start the first Idle loop at a random point, so two people with the same Idle
    // clip don't breathe and glance in step.
    randomIdleStart: { default: false },
    // Not drawn (body and blob shadow) while you are further than this (m, horizontal):
    // a ~13k-triangle person is a few pixels tall there. Comes back at hideBeyond, goes
    // past hideBeyond + 10 %, so it never flickers. 0 = always drawn.
    hideBeyond:  { default: 60 }
  },

  init() {
    this.dialogue = null;
    this.talking = false;      // panel open for this person
    this.talkedBefore = false; // this visit: use the "returnStart" node next time
    this.armed = true;         // must walk away past closeRadius before it can re-open
    this.history = [];         // [{ node, reply }] — for the future AI provider
    this.homeYaw = null;       // default facing, read from rotation on the first tick
    this.talkUntil = 0;        // play Talk until this time, then Idle
    this.lastCheck = 0;
    this.lastHideCheck = -1e9;
    this.headPos = new THREE.Vector3();
    this.myPos = new THREE.Vector3();
    this.provider = providerFor(this.data);
    this.timings = null;       // from <voice>/timings.json
    this.speech = null;        // the line being spoken: { voice, t0, words, dur, ... }
    this.speakToken = 0;       // bumps whenever a line is replaced (cancels late loads)
    this.voices = null;        // two PositionalAudio, used in turn (one can fade as the next starts)
    this.voiceTurn = 0;
    this.prefetched = false;
    this.predecoded = false;
    this.idleOffsetDone = !this.data.randomIdleStart;

    if (this.data.voice) {
      fetch(this.data.voice + 'timings.json' + this.voiceQuery())
        .then((r) => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); })
        .then((t) => { delete t._meta; this.timings = t; })
        .catch((e) => console.warn('npc: no voice timings, text only', e));
    }

    if (this.data.dialogue) {
      fetch(this.data.dialogue)
        .then((r) => r.json())
        .then((d) => { this.dialogue = d; })
        .catch((e) => console.error('npc: could not load ' + this.data.dialogue, e));
    }

    // Brightness tweak (one number), instead of adding lights.
    this.onModel = () => {
      if (this.data.brightness === 1) return;
      this.el.getObject3D('mesh').traverse((o) => {
        if (o.isMesh && o.material && o.material.color) o.material.color.multiplyScalar(this.data.brightness);
      });
    };
    this.el.addEventListener('model-loaded', this.onModel);
  },

  remove() {
    this.el.removeEventListener('model-loaded', this.onModel);
    if (this.talking) this.talkPanel().close();
    this.stopSpeech(0);
  },

  talkPanel() { return this.el.sceneEl.systems.dialogue; },
  ambience() { return this.el.sceneEl.components['street-ambience'] || null; },
  voiceQuery() { return this.data.voiceVersion ? '?v=' + encodeURIComponent(this.data.voiceVersion) : ''; },
  clipUrl(nodeId) { return this.data.voice + nodeId + '.ogg' + this.voiceQuery(); },

  // Once the mixer has started Idle: jump it to a random time within the clip.
  offsetIdle() {
    const mixer = this.el.components['animation-mixer'];
    const actions = mixer && mixer.activeActions;
    if (!actions || !actions.length) return;   // not playing yet: try again next frame
    actions.forEach((a) => {
      const clip = a.getClip();
      if (clip.name === 'Idle') a.time = Math.random() * clip.duration;
    });
    this.idleOffsetDone = true;
  },

  tick(time, delta) {
    const obj = this.el.object3D;
    if (this.homeYaw === null) this.homeYaw = obj.rotation.y;
    if (!this.idleOffsetDone) this.offsetIdle();
    const cam = this.el.sceneEl.camera;
    if (!cam) return;
    cam.getWorldPosition(this.headPos);
    obj.getWorldPosition(this.myPos);

    // 0) Distance hiding, four times a second (never while talking).
    if (time - this.lastHideCheck > 250) {
      this.lastHideCheck = time;
      this.updateVisibility();
    }

    // 1) Proximity check, ten times a second.
    if (time - this.lastCheck > 100 && this.dialogue) {
      this.lastCheck = time;
      const dist = Math.hypot(this.headPos.x - this.myPos.x, this.headPos.z - this.myPos.z);
      this.warmVoice(dist);
      if (this.talking && dist > this.data.closeRadius) this.talkPanel().close();
      if (!this.talking && dist > this.data.closeRadius) this.armed = true;
      if (!this.talking && this.armed && dist <= this.data.radius && !this.talkPanel().active) {
        this.startConversation();
      }
    }

    // 2) Turn (yaw only): toward the visitor while talking, back home afterwards.
    //    Exponential easing: ~98% of the turn is done after `turnTime`.
    const target = this.talking
      ? Math.atan2(this.headPos.x - this.myPos.x, this.headPos.z - this.myPos.z)
      : this.homeYaw;
    let diff = target - obj.rotation.y;
    diff = Math.atan2(Math.sin(diff), Math.cos(diff)); // shortest way round
    if (Math.abs(diff) > 0.001) {
      const k = 1 - Math.exp(-(Math.min(delta, 100) / 1000) / (this.data.turnTime / 4));
      obj.rotation.y += diff * k;
    }

    // 3) A spoken line: reveal words on the audio clock; replies and Idle when it ends.
    if (this.speech) this.updateSpeech();

    // 4) Mouth/hands (text-only lines): Talk for a time based on the length, then Idle.
    if (this.talkUntil && time > this.talkUntil) {
      this.talkUntil = 0;
      this.setClip('Idle');
    }
  },

  updateVisibility() {
    const far = this.data.hideBeyond;
    if (!(far > 0)) return;
    const obj = this.el.object3D;
    const d = Math.hypot(this.headPos.x - this.myPos.x, this.headPos.z - this.myPos.z);
    const limit = obj.visible ? far + Math.max(3, 0.1 * far) : far;
    const vis = this.talking || d <= limit;
    if (vis !== obj.visible) obj.visible = vis;   // the blob shadow is a child: it goes too
  },

  setClip(name) {
    const mixer = this.el.getAttribute('animation-mixer');
    if (mixer && mixer.clip !== name) this.el.setAttribute('animation-mixer', 'clip', name);
  },

  startConversation() {
    const d = this.dialogue;
    const first = this.talkedBefore && d.returnStart ? d.returnStart : d.start;
    this.talking = true;
    this.talkedBefore = true;
    this.armed = false;
    this.history = [];
    this.talkPanel().open(this);
    this.goTo(first);
  },

  // Ask the provider for a node and show it.
  goTo(nodeId) {
    this.currentId = nodeId;
    this.provider.getNode(this.dialogue, nodeId, this.history).then((node) => {
      if (!this.talking || this.currentId !== nodeId) return; // walked away meanwhile
      if (!node) { this.talkPanel().close(); return; }
      this.node = node;
      this.stopSpeech(0.08);
      const t = this.timings && this.timings[nodeId];
      const amb = this.ambience();
      if (!t || !amb || !amb.audioReady()) { this.textOnly(node); return; }

      // Voiced: show the header only until the clip is ready (it is normally decoded
      // already, see warmVoice), then speak. Give up after 2 s and show the text.
      this.talkPanel().show(this.title(), node, { words: 0, replies: false });
      const token = ++this.speakToken;
      const late = new Promise((res) => setTimeout(() => res(null), 2000));
      Promise.race([amb.getBuffer(this.clipUrl(nodeId)), late]).then((buf) => {
        if (token !== this.speakToken || !this.talking) return;
        if (buf) this.speak(buf, t);
        else this.textOnly(node);
      }, (err) => {
        if (token !== this.speakToken || !this.talking) return;
        console.warn('npc: could not play ' + this.clipUrl(nodeId) + ', text only', err);
        this.textOnly(node);
      });
    });
  },

  title() { return this.dialogue.title || this.dialogue.name; },

  // The old behaviour: whole line and replies at once, Talk for ~14 characters a second.
  textOnly(node) {
    this.talkPanel().show(this.title(), node);
    const secs = THREE.MathUtils.clamp(node.text.length / 14, 3, 12);
    this.talkUntil = this.el.sceneEl.time + secs * 1000;
    this.setClip('Talk');
  },

  /* ---- voice ---- */

  // Near the person: download the clips (within 25 m), and decode them once sound is on.
  warmVoice(dist) {
    if (!this.timings || dist > 25) return;
    const amb = this.ambience();
    if (!amb) return;
    const ids = Object.keys(this.timings);
    if (!this.prefetched) {
      this.prefetched = true;
      ids.forEach((id) => amb.prefetch(this.clipUrl(id)));
    }
    if (!this.predecoded && amb.audioReady()) {
      this.predecoded = true;
      ids.forEach((id) => amb.getBuffer(this.clipUrl(id)).catch((e) =>
        console.warn('npc: could not load ' + this.clipUrl(id), e)));
    }
  },

  speak(buf, t) {
    const amb = this.ambience();
    if (!this.voices) {
      this.voices = [0, 1].map(() => {
        const v = amb.makeVoice(this.el.object3D);
        v.position.set(0, this.data.voiceHeight, 0);
        // Inverse distance: full level at 1.5 m, about -6 dB at the 2.5 m talk range,
        // about -18 dB by 8 m.
        v.setDistanceModel('inverse');
        v.setRefDistance(1.5);
        v.setRolloffFactor(1.6);
        v.setMaxDistance(40);
        return v;
      });
    }
    const v = this.voices[this.voiceTurn];
    this.voiceTurn = 1 - this.voiceTurn;
    if (v.isPlaying) v.stop();
    v.setBuffer(buf);
    v.setLoop(false);
    const g = v.gain.gain, now = amb.ctx.currentTime;
    g.cancelScheduledValues(now);
    g.setValueAtTime(this.data.voiceGain, now);
    v.play();
    amb.snapPanner(v);
    const words = t.words;
    const lastEnd = words.length ? words[words.length - 1].end : t.duration_s;
    this.speech = {
      voice: v, words, dur: t.duration_s,
      t0: amb.ctx.currentTime,
      wall0: performance.now(),
      repliesAt: Math.min(t.duration_s, lastEnd + 0.15),
      shown: 0, repliesShown: false
    };
    amb.duck(true);
    this.talkUntil = 0;
    this.setClip('Talk');
  },

  updateSpeech() {
    const s = this.speech, amb = this.ambience();
    const e = amb.ctx.currentTime - s.t0;
    // Sound stuck (context not running)? Show the text rather than wait.
    if (e <= 0 && !s.repliesShown && performance.now() - s.wall0 > 2000) this.skip();
    let n = s.shown;
    while (n < s.words.length && s.words[n].start <= e) n++;
    if (!s.repliesShown && e >= s.repliesAt) {
      s.shown = s.words.length;
      s.repliesShown = true;
      this.talkPanel().reveal(s.shown, true);
    } else if (n !== s.shown) {
      s.shown = n;
      this.talkPanel().reveal(n, s.repliesShown);
    }
    if (e >= s.dur) {                       // finished speaking
      this.speech = null;
      amb.duck(false);
      this.setClip('Idle');
    }
  },

  // Visitor pressed a key / clicked / pulled the trigger during a line: show it all now.
  skip() {
    const s = this.speech;
    if (!s || s.repliesShown) return;
    s.shown = s.words.length;
    s.repliesShown = true;
    this.talkPanel().reveal(s.shown, true);
  },

  stopSpeech(fade) {
    this.speakToken++;
    const s = this.speech;
    if (!s) return;
    this.speech = null;
    const amb = this.ambience();
    if (amb && amb.ctx) {
      if (fade > 0) amb.fadeOutStop(s.voice, fade);
      else if (s.voice.isPlaying) s.voice.stop();
      amb.duck(false);
    }
  },

  // Called by the dialogue system when the visitor picks reply number `index` (0-based).
  choose(index) {
    const reply = this.node && this.node.replies[index];
    if (!reply) return;
    this.history.push({ node: this.currentId, reply: reply.text });
    if (reply.next === null || reply.next === undefined) this.talkPanel().close();
    else this.goTo(reply.next);
  },

  // Called by the dialogue system when the panel closes (walked away or "[Walk on]").
  onClosed() {
    this.stopSpeech(0.25);
    this.talking = false;
    this.node = null;
    this.currentId = null;
    this.talkUntil = 0;
    this.setClip('Idle');
  }
});

/* ------------------------------------------------------------------ */
/* blob-shadow                                                         */
/* ------------------------------------------------------------------ */
/*
 * A flat, soft-edged dark ellipse just above the ground under a person (the scene has
 * no real-time shadows). Costs 1 draw call; the first thing to drop if the budget is tight.
 */
let blobTexture = null;
function getBlobTexture() {
  if (blobTexture) return blobTexture;
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const ctx = c.getContext('2d');
  // An opaque GREY gradient (white centre, black edge): three.js reads an alphaMap's GREEN
  // channel, so a black gradient with canvas alpha (as before 2026-11-30) drew nothing.
  // Same approach as the passing car's shadow (js/traffic.js).
  const g = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  g.addColorStop(0, '#fff');
  g.addColorStop(0.45, '#bfbfbf');
  g.addColorStop(1, '#000');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 128, 128);
  blobTexture = new THREE.CanvasTexture(c);
  return blobTexture;
}

AFRAME.registerComponent('blob-shadow', {
  schema: {
    width:   { default: 0.9 },   // across the shoulders (m)
    depth:   { default: 0.6 },   // front to back (m)
    opacity: { default: 0.45 },
    y:       { default: 0.002 }  // above the entity's ground level, to avoid flicker
  },

  init() {
    const d = this.data;
    this.mesh = new THREE.Mesh(
      new THREE.PlaneGeometry(d.width, d.depth),
      new THREE.MeshBasicMaterial({
        color: 0x000000, alphaMap: getBlobTexture(), transparent: true,
        opacity: d.opacity, depthWrite: false,
        // 2 mm is too little at 30 m and more: pull the patch towards the camera in the depth
        // test as well, so it never flickers against the walk under it.
        polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2
      })
    );
    this.mesh.rotation.x = -Math.PI / 2;
    this.mesh.position.y = d.y;
    this.mesh.renderOrder = 1;
    this.el.setObject3D('blob-shadow', this.mesh);
  },

  remove() {
    this.el.removeObject3D('blob-shadow');
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
});

/* ------------------------------------------------------------------ */
/* dialogue (system): the speech panel and reply picking               */
/* ------------------------------------------------------------------ */
/*
 * One canvas-texture plane (0.80 x 0.50 m, 1 draw call) shared by everyone. Text and
 * reply boxes are drawn on a 2D canvas; picking works out which box was hit from the
 * ray's texture coordinate (uv) on the plane.
 */
const PANEL = {
  w: 0.8, h: 0.5,                 // metres
  cw: 1024, ch: 640,              // canvas pixels
  distance: 1.1,                  // from the visitor's head, along the line to the person
  side: 0.35,                     // shifted sideways so the person's face stays visible
  below: 0.45,                    // below head height (chest height)
  tilt: -10,                      // degrees; top leans back
  replaceAfter: 1.0,              // re-place when the visitor has moved this far (m)
  font: 'Georgia, "Times New Roman", serif',
  paper: 'rgba(243, 234, 214, 0.92)',
  ink: '#2b2118',
  rule: '#8a6a45',
  hover: 'rgba(196, 160, 104, 0.45)'
};

AFRAME.registerSystem('dialogue', {
  init() {
    this.active = null;     // the npc component currently talking
    this.node = null;
    this.title = '';
    this.hoverIndex = -1;
    this.mouseIndex = -1;
    this.wordsShown = Infinity; // words of the line drawn so far (voiced lines reveal in steps)
    this.repliesShown = true;
    this.boxes = [];        // reply boxes in canvas pixels: { x, y, w, h }
    this.lastPlaced = new THREE.Vector3(1e9, 0, 0);
    this.tmpHead = new THREE.Vector3();
    this.tmpNpc = new THREE.Vector3();
    this.ray = new THREE.Raycaster();
    this.ndc = new THREE.Vector2();

    // The canvas and its texture.
    this.canvas = document.createElement('canvas');
    this.canvas.width = PANEL.cw;
    this.canvas.height = PANEL.ch;
    this.ctx = this.canvas.getContext('2d');
    this.texture = new THREE.CanvasTexture(this.canvas);
    this.texture.colorSpace = THREE.SRGBColorSpace;
    this.texture.anisotropy = 4;

    // The panel entity (class dialogue-hit, so the controller laser can hit it).
    this.mesh = new THREE.Mesh(
      new THREE.PlaneGeometry(PANEL.w, PANEL.h),
      new THREE.MeshBasicMaterial({ map: this.texture, transparent: true, fog: false, depthTest: true })
    );
    this.mesh.renderOrder = 10;
    this.panelEl = document.createElement('a-entity');
    this.panelEl.id = 'dialogue-panel';
    this.panelEl.classList.add('dialogue-hit');
    this.panelEl.setAttribute('visible', false);
    this.panelEl.addEventListener('loaded', () => {
      this.panelEl.setObject3D('mesh', this.mesh);
      this.panelEl.object3D.rotation.order = 'YXZ';
    });
    this.el.appendChild(this.panelEl);

    // Desktop: keys 1-3 and mouse.
    this.onKey = (e) => {
      if (!this.active) return;
      const m = /^(?:Digit|Numpad)([1-9])$/.exec(e.code);
      if (!this.repliesShown) {             // during a spoken line: show it all
        if (m || e.code === 'Space' || e.code === 'Enter' || e.code === 'NumpadEnter') this.skip();
        return;
      }
      if (m) this.pick(Number(m[1]) - 1);
    };
    window.addEventListener('keydown', this.onKey);
    this.onMouseMove = (e) => {
      if (!this.active) return;
      this.mouseIndex = this.indexFromMouse(e);
      this.el.canvas.style.cursor = this.mouseIndex >= 0 ? 'pointer' : '';
    };
    this.onClick = (e) => {
      if (!this.active) return;
      if (!this.repliesShown) { this.skip(); return; }
      const i = this.indexFromMouse(e);
      if (i >= 0) this.pick(i);
    };
    const hookCanvas = () => {
      this.el.canvas.addEventListener('mousemove', this.onMouseMove);
      this.el.canvas.addEventListener('click', this.onClick);
    };
    if (this.el.canvas) hookCanvas();
    else this.el.addEventListener('render-target-loaded', hookCanvas, { once: true });

    // VR: right-controller laser (#right-laser in index.html), right trigger picks.
    // (The left trigger is the sprint button in `locomotion`; it is not used here.)
    this.onTrigger = () => {
      if (!this.active) return;
      if (!this.repliesShown) { this.skip(); return; }
      const i = this.indexFromLaser();
      if (i >= 0) this.pick(i);
    };
    this.el.addEventListener('loaded', () => {
      this.laser = document.getElementById('right-laser');
      if (this.laser) this.laser.addEventListener('triggerdown', this.onTrigger);
    });
  },

  /* ---- opening, showing, closing ---- */

  open(npc) {
    this.active = npc;
    this.lastPlaced.set(1e9, 0, 0);
    this.place(true);
    this.panelEl.object3D.visible = true;
    // Desktop: free the mouse so replies can be clicked (click the scene again to look).
    const look = this.lookControls();
    if (look) look.el.setAttribute('look-controls', 'pointerLockEnabled', false);
    if (document.pointerLockElement) document.exitPointerLock();
    // VR: show the laser only while a panel is open (saves a draw call otherwise).
    if (this.laser) {
      this.laser.setAttribute('raycaster', 'enabled', true);
      this.laser.object3D.visible = true;
      const rc = this.laser.components.raycaster;
      if (rc) rc.refreshObjects();
    }
  },

  // opts (voiced lines): { words: how many words to draw, replies: show the reply boxes? }
  show(title, node, opts) {
    this.title = title;
    this.node = node;
    this.hoverIndex = -1;
    this.mouseIndex = -1;
    this.wordsShown = opts ? opts.words : Infinity;
    this.repliesShown = opts ? opts.replies : true;
    this.draw();
  },

  // Redraws only when something changed (a new word, or the replies appearing).
  reveal(words, replies) {
    if (!this.node || (words === this.wordsShown && replies === this.repliesShown)) return;
    this.wordsShown = words;
    this.repliesShown = replies;
    this.draw();
  },

  skip() {
    if (this.active && this.active.skip) this.active.skip();
  },

  close() {
    const npc = this.active;
    this.active = null;
    this.node = null;
    this.wordsShown = Infinity;
    this.repliesShown = true;
    this.panelEl.object3D.visible = false;
    this.el.canvas.style.cursor = '';
    const look = this.lookControls();
    if (look) look.el.setAttribute('look-controls', 'pointerLockEnabled', true);
    if (this.laser) {
      this.laser.setAttribute('raycaster', 'enabled', false);
      this.laser.object3D.visible = false;
    }
    if (npc) npc.onClosed();
  },

  pick(index) {
    if (!this.active || !this.node || !this.repliesShown || index < 0 || index >= this.node.replies.length) return;
    this.active.choose(index);
  },

  lookControls() {
    const cam = this.el.camera && this.el.camera.el;
    return cam && cam.components['look-controls'];
  },

  /* ---- placement: 1.1 m toward the person, 0.35 m aside, chest height ---- */

  place(force) {
    const cam = this.el.camera;
    if (!cam || !this.active) return;
    const head = cam.getWorldPosition(this.tmpHead);
    if (!force && head.distanceTo(this.lastPlaced) < PANEL.replaceAfter) return;
    this.lastPlaced.copy(head);
    const npcPos = this.active.el.object3D.getWorldPosition(this.tmpNpc);
    let fx = npcPos.x - head.x;
    let fz = npcPos.z - head.z;
    const dist = Math.hypot(fx, fz) || 1;
    fx /= dist; fz /= dist;
    // Stay in front of the person even if the visitor is very close.
    const along = Math.min(PANEL.distance, Math.max(0.6, dist - 0.5));
    // Visitor's right is (-fz, fx). Pick the side nearer the street's centre line, so the
    // panel never ends up inside a shop front.
    const rx = -fz * PANEL.side;
    const rz = fx * PANEL.side;
    const bx = head.x + fx * along;
    const bz = head.z + fz * along;
    const sign = Math.abs(bx + rx) <= Math.abs(bx - rx) ? 1 : -1;
    const o = this.panelEl.object3D;
    o.position.set(bx + sign * rx, head.y - PANEL.below, bz + sign * rz);
    o.rotation.set(THREE.MathUtils.degToRad(PANEL.tilt), Math.atan2(-fx, -fz), 0);
  },

  /* ---- drawing the canvas ---- */

  wrap(text, maxWidth) {
    const ctx = this.ctx;
    const lines = [];
    let line = '';
    for (const word of text.split(/\s+/)) {
      const test = line ? line + ' ' + word : word;
      if (line && ctx.measureText(test).width > maxWidth) {
        lines.push(line);
        line = word;
      } else line = test;
    }
    if (line) lines.push(line);
    return lines;
  },

  // Work out where everything goes. Shrinks the font if a long line would not fit.
  layout() {
    const ctx = this.ctx;
    const W = PANEL.cw, H = PANEL.ch, M = 44;
    for (let body = 42; body >= 26; body -= 2) {   // largest text that fits (max 42 px)
      const reply = Math.round(body * 0.9);
      ctx.font = `${body}px ${PANEL.font}`;
      const textLines = this.wrap(this.node.text, W - 2 * M);
      const bodyLH = Math.round(body * 1.28);
      let y = 104 + textLines.length * bodyLH + 16;
      ctx.font = `${reply}px ${PANEL.font}`;
      const replyLH = Math.round(reply * 1.22);
      const boxes = this.node.replies.map((r, i) => {
        const lines = this.wrap(r.text, W - 2 * M - 76);
        const h = lines.length * replyLH + 22;
        const box = { x: M - 8, y, w: W - 2 * M + 16, h, lines, label: String(i + 1) };
        y += h + 10;
        return box;
      });
      if (y <= H - 40 || body === 26) return { body, bodyLH, reply, replyLH, textLines, boxes, M };
    }
  },

  draw() {
    const ctx = this.ctx;
    const W = PANEL.cw, H = PANEL.ch;
    const L = this.layout();   // laid out for the whole line, so nothing moves as words appear
    this.boxes = this.repliesShown ? L.boxes : [];
    ctx.clearRect(0, 0, W, H);

    // Paper card with a double rule border.
    roundRect(ctx, 6, 6, W - 12, H - 12, 22);
    ctx.fillStyle = PANEL.paper;
    ctx.fill();
    ctx.lineWidth = 4;
    ctx.strokeStyle = PANEL.rule;
    ctx.stroke();
    roundRect(ctx, 18, 18, W - 36, H - 36, 14);
    ctx.lineWidth = 1.5;
    ctx.stroke();

    // Header: name and place, small caps feel, with a rule underneath.
    ctx.fillStyle = PANEL.ink;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    ctx.font = `italic bold 34px ${PANEL.font}`;
    ctx.fillText(this.title, W / 2, 66);
    ctx.fillStyle = PANEL.rule;
    ctx.fillRect(W / 2 - 220, 82, 440, 2);

    // What he says.
    ctx.textAlign = 'left';
    ctx.fillStyle = PANEL.ink;
    ctx.font = `${L.body}px ${PANEL.font}`;
    let left = this.wordsShown;
    L.textLines.forEach((line, i) => {
      if (left <= 0) return;
      const tokens = line.split(' ');
      const part = left >= tokens.length ? line : tokens.slice(0, left).join(' ');
      left -= tokens.length;
      ctx.fillText(part, L.M, 104 + L.body + i * L.bodyLH);
    });

    // Numbered replies (once he has finished the line).
    ctx.font = `${L.reply}px ${PANEL.font}`;
    this.boxes.forEach((b, i) => {
      roundRect(ctx, b.x, b.y, b.w, b.h, 10);
      ctx.fillStyle = i === this.hoverIndex ? PANEL.hover : 'rgba(255, 250, 238, 0.55)';
      ctx.fill();
      ctx.lineWidth = i === this.hoverIndex ? 3 : 1.5;
      ctx.strokeStyle = PANEL.rule;
      ctx.stroke();
      ctx.fillStyle = PANEL.ink;
      ctx.font = `bold ${L.reply}px ${PANEL.font}`;
      ctx.fillText(b.label + '.', b.x + 22, b.y + 11 + L.reply);
      ctx.font = `${L.reply}px ${PANEL.font}`;
      b.lines.forEach((line, j) => ctx.fillText(line, b.x + 76, b.y + 11 + L.reply + j * L.replyLH));
    });

    // Small hint along the bottom.
    ctx.textAlign = 'center';
    ctx.fillStyle = 'rgba(43, 33, 24, 0.7)';
    ctx.font = `italic 22px ${PANEL.font}`;
    const vr = this.el.is('vr-mode');
    const hint = !this.repliesShown
      ? (vr ? 'Pull the right trigger to read ahead' : 'Click or press Space to read ahead')
      : vr ? 'Point with the right controller and pull the trigger'
        : 'Click a reply, or press 1–3';
    ctx.fillText(hint, W / 2, H - 28);

    this.texture.needsUpdate = true;
  },

  /* ---- picking: which reply box is under the mouse / laser? ---- */

  indexFromUv(uv) {
    if (!uv) return -1;
    const px = uv.x * PANEL.cw;
    const py = (1 - uv.y) * PANEL.ch;
    return this.boxes.findIndex((b) => px >= b.x && px <= b.x + b.w && py >= b.y && py <= b.y + b.h);
  },

  indexFromMouse(e) {
    const cam = this.el.camera;
    if (!cam || !this.panelEl.object3D.visible) return -1;
    const rect = this.el.canvas.getBoundingClientRect();
    this.ndc.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    this.ray.setFromCamera(this.ndc, cam);
    const hit = this.ray.intersectObject(this.mesh, false)[0];
    return hit ? this.indexFromUv(hit.uv) : -1;
  },

  indexFromLaser() {
    const rc = this.laser && this.laser.components.raycaster;
    if (!rc || !rc.data.enabled) return -1;
    const hit = rc.getIntersection(this.panelEl);
    return hit ? this.indexFromUv(hit.uv) : -1;
  },

  tick() {
    if (!this.active || !this.node) return;
    this.place(false);
    // Highlight: the laser in VR, the mouse on desktop.
    const laserIndex = this.el.is('vr-mode') ? this.indexFromLaser() : -1;
    const index = laserIndex >= 0 ? laserIndex : this.mouseIndex;
    if (index !== this.hoverIndex) {
      this.hoverIndex = index;
      this.draw();
    }
  },

  remove() {
    window.removeEventListener('keydown', this.onKey);
    if (this.el.canvas) {
      this.el.canvas.removeEventListener('mousemove', this.onMouseMove);
      this.el.canvas.removeEventListener('click', this.onClick);
    }
    if (this.laser) this.laser.removeEventListener('triggerdown', this.onTrigger);
    this.texture.dispose();
  }
});

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

/* ------------------------------------------------------------------ */
/* extras (system) + extra: silent background people                   */
/* ------------------------------------------------------------------ */
/*
 * Background people doing one looping task (PLAN.md "Background extras"). Not `npc`s: no
 * panel, no turning to face you. Cheap by design:
 *   - each body kit GLB (assets/models/extras-<kit>.glb: one armature, one skinned mesh per
 *     outfit, the kit's clips) is loaded ONCE; the shared atlas (assets/textures/extras-atlas.jpg)
 *     is loaded ONCE into ONE material used by every extra (1 GPU texture however many);
 *   - each extra is a clone (bones rebuilt, geometry + material shared) keeping only its outfit
 *     mesh: 1 draw call each, one AnimationMixer each (random start time);
 *   - all their blob shadows are ONE InstancedMesh (+1 draw call in total);
 *   - hidden beyond `hideBeyond` (back inside it, gone past it + 10 %); hidden ones are not
 *     animated; mixers run every frame within 15 m, every 2nd frame (summed dt) beyond.
 *
 *   <a-entity id="extra-x1" position="8.55 0.15 -5.3" rotation="0 -100 0"
 *     extra="kit: man; outfit: sweeper; clip: Sweep; hideBeyond: 40;
 *            bark: Afternoon! Mind the dust.; barkVoice: assets/audio/voices/sweeper/bark.ogg"></a-entity>
 *
 * Bark (optional): within `barkRadius` (2.5 m) he says his one line once (again only after you
 * have walked `barkRearm` m away), never while a townsperson's panel is open: a positional voice
 * clip through js/ambience.js (caption only if sound is off) plus a small caption above him
 * for 3 s. Turn-taking pairs (later batches): clip + alt + turns (s) + phase (0|1).
 * The bark text must not contain ';' (A-Frame's attribute separator).
 */
const EXTRAS = {
  // Bump a kit's version when its GLB changes; ONE atlas URL for every kit (one GPU texture).
  kitVersions: { man: 6, woman: 3, boy: 3, horse: 2 },
  kitUrl: (kit) => 'assets/models/extras-' + kit + '.glb?v=' + (EXTRAS.kitVersions[kit] || 1),
  atlasUrl: 'assets/textures/extras-atlas.jpg?v=7',
  // Kits with their own atlas (one more GPU texture each; their tints use the same shader program).
  // The horse kit (PLAN.md "Street traffic, round 2", T3: tools/blender/horse_kit*.py) is painted bay.
  kitAtlas: { horse: 'assets/textures/horse-atlas.jpg?v=1' },
  maxShadows: 48,
  fullRateWithin: 15,       // m: mixers every frame inside this, every 2nd frame beyond
  // Clothing tints (PLAN.md "Street crowd, round 2", C3): `extra="...; tint: navy"` recolours the
  // figure's main garments at their own lightness. [hex, gain]; '' = untinted.
  tints: {
    charcoal: ['#4A4A4C', 0.8], navy: ['#2C3E66', 1.0], slate: ['#5A6A78', 1.0],
    olive: ['#5F6236', 1.0], sand: ['#B39A72', 1.6], green: ['#2F4F3A', 1.0],
    blue: ['#3B5A85', 1.1], rose: ['#A0646E', 1.0], rust: ['#8A4B2E', 0.75],
    plum: ['#5E3A55', 1.0], brown: ['#6B4A2E', 1.0],
    // Horse coats (T3; the clothes already have a `brown`). The atlas coat is a bay of linear
    // luminance 0.081, so gain = luminance(hex) / 0.081 keeps the coat at the hex's lightness.
    // Points, mane, tail, hooves and tack are outside the kit's _TINT mask and stay as painted.
    'horse-brown': ['#3B2A20', 0.33], 'horse-darkbay': ['#4E3122', 0.49],
    // Iron grey: checked in the scene light 2026-12-02. Lighter greys (#8F8C86 x 3.25, #5F6164 x 1.4)
    // read cream or pale grey in the warm sun; this one reads as a dark steel grey.
    'horse-irongrey': ['#4D4D4E', 0.72]
  },
  // Atlas blocks (col, row) = (floor(u*4), floor(v*4)), glTF v (top-down). Skin and props blocks are
  // never tinted; an outfit's tint mask (when its GLB has no _TINT attribute) = its own block.
  blocks: {
    skin_man: [0, 0], skin_woman: [1, 0], skin_boy: [2, 0], props: [3, 0],
    sweeper: [0, 1], clerk: [0, 1], derby: [1, 1], cap: [2, 1], delivery: [3, 1],
    knickers: [0, 2], basket: [1, 2], navy: [1, 2], shirtwaist: [2, 2], shoeshine: [3, 2],
    shirtboy: [3, 2], motorist: [0, 3], boater: [1, 3], boyprops: [2, 3], girl: [3, 3]
  },
  // Without the kit's _TINT attribute the block mask would also take in the hats (they share
  // the outfit's block): untinted above this rest-pose height (m, below the hat, above the collar).
  hatAbove: { man: 1.52, woman: 1.44, boy: 1.30 },
  // Whites protection (C3: smoothstep 0.45 .. 0.70 on the brightest channel). The motorist's
  // light linen duster sits in that band and would hardly take a tint; his block has no whites
  // (collar and shirt are in the skin block), so his tint materials use a higher band.
  whiteBand: { motorist: [0.72, 0.92] },
  // Walkers: speed of the planted foot in the kit's Walk clip (m/s at scale 1, walkRate 1),
  // measured by the builder (WALK_SPEED); the scene moves a walker at walkSpeed x walkRate x scale.
  walkSpeed: { man: 0.9263, woman: 0.8942, boy: 0.7849 },
  walkFade: 0.3,            // s, Walk <-> Idle crossfade (speed follows the Walk weight)
  walkerShow: 40,           // m: walkers shown inside this,
  walkerHideOut: 44,        //    hidden beyond this only when out of view,
  walkerHideAll: 60         //    and always beyond this
};

// One tint material per tint name, all sharing the atlas texture and ONE shader program.
// GLSL from PLAN.md C3 (linear colour, after the map is applied; whites protected).
function extrasTintShader(shader, mat) {
  shader.uniforms.uTint = mat.userData.uTint;
  shader.uniforms.uTintOn = mat.userData.uTintOn;
  shader.uniforms.uWhite = mat.userData.uWhite;
  shader.vertexShader = 'attribute float tintMask;\nvarying float vTint;\n' +
    shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n\tvTint = tintMask;');
  shader.fragmentShader = 'uniform vec3 uTint;\nuniform float uTintOn;\nuniform vec2 uWhite;\nvarying float vTint;\n' +
    shader.fragmentShader.replace('#include <map_fragment>', [
      '#include <map_fragment>',
      '\tfloat hi = max(diffuseColor.r, max(diffuseColor.g, diffuseColor.b));',
      '\tfloat w = uTintOn * vTint * (1.0 - smoothstep(uWhite.x, uWhite.y, hi));',
      '\tfloat g = dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722));',
      '\tdiffuseColor.rgb = mix(diffuseColor.rgb, g * uTint, w);'
    ].join('\n'));
}

// Per-vertex tint mask for one outfit geometry (once per geometry, shared by every clone): the
// kit's `_TINT` attribute (three.js: `_tint`) if present, else 1 inside the outfit's atlas block
// and below the kit's hat line.
function ensureTintMask(geometry, outfit, kit) {
  if (geometry.getAttribute('tintMask')) return;
  const given = geometry.getAttribute('_tint');
  if (given) { geometry.setAttribute('tintMask', given); return; }
  const uv = geometry.getAttribute('uv');
  const pos = geometry.getAttribute('position');
  const hat = EXTRAS.hatAbove[kit] || Infinity;
  const n = geometry.getAttribute('position').count;
  const mask = new Float32Array(n);
  const block = EXTRAS.blocks[outfit.replace(/_lo$/, '')];
  if (!block) console.warn('extra: no atlas block for outfit ' + outfit + ' (left untinted)');
  if (uv && block) {
    for (let i = 0; i < n; i++) {
      const col = Math.min(3, Math.floor(uv.getX(i) * 4));
      const row = Math.min(3, Math.floor(uv.getY(i) * 4));
      mask[i] = (col === block[0] && row === block[1] && pos.getY(i) < hat) ? 1 : 0;
    }
  }
  geometry.setAttribute('tintMask', new THREE.BufferAttribute(mask, 1));
}

// Port of three.js SkeletonUtils.clone (examples/jsm/utils/SkeletonUtils.js, MIT): a deep copy
// of a skinned hierarchy whose meshes point at the CLONED bones. Geometry and material shared.
function cloneSkinned(source) {
  const sourceLookup = new Map();
  const cloneLookup = new Map();
  const copy = source.clone();
  (function walk(a, b) {
    sourceLookup.set(b, a);
    cloneLookup.set(a, b);
    for (let i = 0; i < a.children.length; i++) walk(a.children[i], b.children[i]);
  })(source, copy);
  copy.traverse((node) => {
    if (!node.isSkinnedMesh) return;
    const src = sourceLookup.get(node);
    node.skeleton = src.skeleton.clone();
    node.bindMatrix.copy(src.bindMatrix);
    node.skeleton.bones = src.skeleton.bones.map((bone) => cloneLookup.get(bone));
    node.bind(node.skeleton, node.bindMatrix);
  });
  return copy;
}

AFRAME.registerSystem('extras', {
  init() {
    this.kits = {};          // kit -> Promise<gltf>
    this.members = [];       // extra components
    this.frame = 0;
    this.material = null;
    this.tinted = {};        // tint name -> material (same atlas, same shader program)
    this.shadowDirty = true;
    this.tmpM = new THREE.Matrix4();
    this.tmpP = new THREE.Vector3();
    this.tmpQ = new THREE.Quaternion();
    this.tmpS = new THREE.Vector3();
    this.frustum = new THREE.Frustum();
    this.tmpPV = new THREE.Matrix4();
    this.frustumFrame = -1;
  },

  // The camera frustum, once per frame (walkers: hidden beyond 44 m only when out of view).
  getFrustum() {
    if (this.frustumFrame !== this.frame) {
      const cam = this.el.camera;
      cam.updateMatrixWorld();
      this.tmpPV.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse);
      this.frustum.setFromProjectionMatrix(this.tmpPV);
      this.frustumFrame = this.frame;
    }
    return this.frustum;
  },

  // The one material per atlas: atlas colour (with baked AO), lit by the scene lights like the
  // townsfolk. The people kits share EXTRAS.atlasUrl; a kit in EXTRAS.kitAtlas (the horse) has its own.
  getMaterial(kit) {
    const url = EXTRAS.kitAtlas[kit] || EXTRAS.atlasUrl;
    this.materials = this.materials || {};
    if (this.materials[url]) return this.materials[url];
    const tex = new THREE.TextureLoader().load(url, undefined, undefined,
      (e) => console.error('extras: could not load the atlas ' + url, e));
    tex.flipY = false;                       // glTF UV convention
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 4;
    this.materials[url] = new THREE.MeshStandardMaterial({
      name: 'extras', map: tex, metalness: 0, roughness: 0.8, side: THREE.DoubleSide
    });
    return this.materials[url];
  },

  // The material for one tint ('' = untinted): a clone of the one material (same `map`, so still
  // one GPU texture), with its own uniforms but one shared program (customProgramCacheKey).
  // Outfits with their own whites band (EXTRAS.whiteBand) get their own material per tint.
  getTintMaterial(tint, outfit, kit) {
    const name = EXTRAS.tints[tint] ? tint : '';
    if (tint && !name) console.warn('extra: unknown tint "' + tint + '" (left untinted)');
    const band = (name && EXTRAS.whiteBand[outfit]) || [0.45, 0.70];
    const key = (EXTRAS.kitAtlas[kit] ? kit + ':' : '') + name + (name && EXTRAS.whiteBand[outfit] ? '|' + outfit : '');
    if (this.tinted[key]) return this.tinted[key];
    const base = this.getMaterial(kit);
    const mat = base.clone();
    mat.name = 'extras' + (key ? '-' + key : '');
    mat.map = base.map;
    const uTint = new THREE.Vector3(1, 1, 1);
    if (name) {
      const [hex, gain] = EXTRAS.tints[name];
      const c = new THREE.Color(hex);                 // three.js converts hex sRGB -> linear
      const lum = 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;
      uTint.set(c.r, c.g, c.b).multiplyScalar(gain / lum);
    }
    mat.userData.uTint = { value: uTint };
    mat.userData.uTintOn = { value: name ? 1 : 0 };
    mat.userData.uWhite = { value: new THREE.Vector2(band[0], band[1]) };
    mat.onBeforeCompile = (shader) => extrasTintShader(shader, mat);
    mat.customProgramCacheKey = () => 'extras-tint';
    this.tinted[key] = mat;
    return mat;
  },

  loadKit(kit) {
    if (!this.kits[kit]) {
      this.kits[kit] = new Promise((resolve, reject) => {
        new THREE.GLTFLoader().load(EXTRAS.kitUrl(kit), resolve, undefined, reject);
      });
      this.kits[kit].catch((e) => console.error('extras: could not load kit ' + kit, e));
    }
    return this.kits[kit];
  },

  add(c) { this.members.push(c); this.shadowDirty = true; },
  remove(c) {
    const i = this.members.indexOf(c);
    if (i >= 0) this.members.splice(i, 1);
    this.shadowDirty = true;
  },

  // One InstancedMesh of blob planes for every visible extra (+1 draw call in total).
  shadows() {
    if (this.shadowMesh) return this.shadowMesh;
    const geo = new THREE.PlaneGeometry(1, 1);
    geo.rotateX(-Math.PI / 2);
    const mat = new THREE.MeshBasicMaterial({
      color: 0x000000, alphaMap: getBlobTexture(), transparent: true, opacity: 0.6, depthWrite: false,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2      // no flicker at a distance
    });
    this.shadowMesh = new THREE.InstancedMesh(geo, mat, EXTRAS.maxShadows);
    this.shadowMesh.count = 0;
    this.shadowMesh.renderOrder = 1;
    this.shadowMesh.visible = false;
    this.el.object3D.add(this.shadowMesh);
    return this.shadowMesh;
  },

  updateShadows() {
    const mesh = this.shadows();
    let n = 0;
    for (const c of this.members) {
      if (!c.shown || !c.data.shadow || n >= EXTRAS.maxShadows) continue;
      c.el.object3D.updateMatrixWorld();
      c.el.object3D.matrixWorld.decompose(this.tmpP, this.tmpQ, this.tmpS);
      this.tmpP.y += 0.002;
      this.tmpS.set(c.data.shadowWidth, 1, c.data.shadowDepth);
      mesh.setMatrixAt(n++, this.tmpM.compose(this.tmpP, this.tmpQ, this.tmpS));
    }
    mesh.count = n;
    mesh.visible = n > 0;
    mesh.instanceMatrix.needsUpdate = true;
    if (n) mesh.computeBoundingSphere();
    this.shadowDirty = false;
  },

  tick(time, delta) {
    if (!this.members.length || !this.el.camera) return;
    this.frame++;
    const dt = Math.min(delta, 100) / 1000;
    for (const c of this.members) {
      c.step(time, dt, this.frame);
      if (c.walker && c.shown) this.shadowDirty = true;     // blob follows the walker
    }
    if (this.shadowDirty) this.updateShadows();
  }
});

AFRAME.registerComponent('extra', {
  schema: {
    kit:         { default: 'man' },      // assets/models/extras-<kit>.glb
    outfit:      { default: '' },         // name of the skinned mesh to keep
    clip:        { default: 'Idle' },
    alt:         { default: '' },         // second clip for turn-taking ('' = none)
    turns:       { default: 6 },          // seconds per turn (clip, alt, clip, ...)
    phase:       { default: 0 },          // 1 = start with alt (the partner of a pair)
    crossFade:   { default: 0.4 },
    hideBeyond:  { default: 40 },         // m; 0 = riding: shown whenever its parents are drawn
    shadow:      { default: true },
    shadowWidth: { default: 0.9 },
    shadowDepth: { default: 0.6 },
    cullRadius:  { default: 1.6 },        // m, bounding sphere around (0, 0.9, 0) for every pose
    bark:        { default: '' },         // the one short line ('' = silent)
    barkVoice:   { default: '' },         // clip URL ('' = caption only)
    barkRadius:  { default: 2.5 },
    barkRearm:   { default: 8 },
    voiceHeight: { default: 1.62 },
    captionHeight: { default: 2.05 },   // m above his feet (lower for a sitting boy)
    voiceGain:   { default: 1.3 },
    // Round 2 (PLAN.md "Street crowd, round 2"): variety without new models.
    tint:        { default: '' },         // EXTRAS.tints name ('' = as painted)
    mirror:      { default: false },      // model mirrored left-right (basket on the other arm)
    // Far mesh: <outfit>_lo (same skeleton) beyond lodNear, the full mesh again inside lodNear - 1.
    lod:         { default: true },       // use <outfit>_lo beyond lodNear when the kit has it
    lodNear:     { default: 16 },
    // Walkers (PLAN.md C5): back and forth along 'x z [pauseSeconds facingTheta], ...' (scene
    // x, z; the entity's y is kept). Pauses play idleClip facing theta (deg, 0 = south).
    path:        { default: '' },
    walkRate:    { default: 1 },          // clip timeScale; speed = walkSpeed[kit] x walkRate x scale
    start:       { default: -1 },         // fraction of the path length to start at (-1 = random)
    walkClip:    { default: 'Walk' },
    idleClip:    { default: 'Idle' },
    // Standing horses (PLAN.md "Street traffic, round 2", T3): while you are within 12 m, every
    // 45-90 s one `horse-snort` (70 %) or a quiet `horse-neigh` (30 %) from its head (snortAt,
    // model frame). The first comes 10-40 s after you walk up. Uses js/ambience.js's buffers.
    snort:       { default: false },
    snortAt:     { type: 'vec3', default: { x: 0, y: 1.6, z: 1.15 } }
  },

  init() {
    this.sys = this.el.sceneEl.systems.extras;
    this.model = null;
    this.mixer = null;
    this.shown = false;
    this.ready = false;
    this.acc = 0;               // summed dt for the half-rate mixer updates
    this.lastHideCheck = -1e9;
    this.dist = Infinity;
    this.barkArmed = true;
    this.captionUntil = 0;
    this.headPos = new THREE.Vector3();
    this.myPos = new THREE.Vector3();
    this.tmpC = new THREE.Vector3();
    const material = this.sys.getTintMaterial(this.data.tint, this.data.outfit.replace(/_lo$/, ''), this.data.kit);
    this.sys.loadKit(this.data.kit).then((gltf) => {
      if (!this.el.parentNode) return;    // removed meanwhile
      this.build(gltf, material);
    }, () => {});
  },

  build(gltf, material) {
    const d = this.data;
    const root = cloneSkinned(gltf.scene);
    let keep = null, lo = null;
    const drop = [];
    root.traverse((o) => {
      if (!o.isMesh) return;
      if (o.name === d.outfit && !keep) keep = o;
      else if (d.lod && o.name === d.outfit + '_lo' && !lo) lo = o;
      else drop.push(o);
    });
    if (!keep) { console.error('extra: no outfit "' + d.outfit + '" in kit ' + d.kit); return; }
    drop.forEach((o) => o.parent.remove(o));
    ensureTintMask(keep.geometry, d.outfit, d.kit);
    keep.material = material;
    if (lo) {
      ensureTintMask(lo.geometry, d.outfit + '_lo', d.kit);
      lo.material = material;
      lo.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.9, 0), d.cullRadius);
      lo.visible = false;
    }
    this.lo = lo;
    this.isLo = false;
    // Mirror on the model root (not the entity: the caption and blob shadow stay as they are).
    // The material is DoubleSide and three.js flips the front face for a negative determinant.
    if (d.mirror) root.scale.x = -1;
    // By hand (spec): the rest pose (e.g. the broom behind him) is not where he is drawn.
    // The spec's 1.3 m was too small for X1: his broom head reaches 1.46 m from (0, 0.9, 0).
    keep.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.9, 0), d.cullRadius);
    this.mesh = keep;
    this.model = root;
    root.visible = false;
    this.el.setObject3D('mesh', root);

    this.mixer = new THREE.AnimationMixer(root);
    this.actions = {};
    this.animations = gltf.animations;   // for drive() (a horse pulling the moving buggy)
    this.walker = !!d.path.trim();
    const names = this.walker ? [d.walkClip, d.idleClip] : [d.clip].concat(d.alt ? [d.alt] : []);
    names.forEach((name) => {
      const clip = THREE.AnimationClip.findByName(gltf.animations, name);
      if (!clip) { console.warn('extra: no clip ' + name + ' in kit ' + d.kit); return; }
      this.actions[name] = this.mixer.clipAction(clip);
    });
    if (this.walker) {
      this.initWalker();
      this.mixer.update(0);
      this.ready = true;
      this.sys.add(this);
      return;
    }
    const first = this.turnClip(this.el.sceneEl.time || 0);
    const a = this.actions[first];
    if (a) {
      a.play();
      a.time = Math.random() * a.getClip().duration;  // never two in step
    }
    this.current = first;
    this.mixer.update(0);
    this.ready = true;
    this.sys.add(this);
  },

  remove() {
    this.sys.remove(this);
    if (this.mixer) this.mixer.stopAllAction();
    if (this.model) this.el.removeObject3D('mesh');
    if (this.caption) {
      this.el.object3D.remove(this.caption);
      this.caption.material.map.dispose();
      this.caption.material.dispose();
      this.caption.geometry.dispose();
    }
    if (this.voice && this.voice.isPlaying) this.voice.stop();
    if (this.snortVoice && this.snortVoice.isPlaying) this.snortVoice.stop();
  },

  // Called by the extras system every frame.
  step(time, dt, frame) {
    if (!this.ready) return;
    this.el.sceneEl.camera.getWorldPosition(this.headPos);
    this.el.object3D.getWorldPosition(this.myPos);
    this.dist = Math.hypot(this.headPos.x - this.myPos.x, this.headPos.z - this.myPos.z);

    // Riding in something (hideBeyond: 0, e.g. the driver of the passing car): shown exactly
    // while everything he sits in is drawn, checked every frame; no mixer time otherwise.
    const riding = !(this.data.hideBeyond > 0);
    if (riding || time - this.lastHideCheck > 250) {
      let vis;
      if (riding) {
        vis = true;
        for (let o = this.el.object3D; o; o = o.parent) if (!o.visible) { vis = false; break; }
      } else if (this.walker) {
        // Walkers (C5): shown inside 40 m; hidden beyond 44 m only when out of view, or beyond 60 m.
        this.lastHideCheck = time;
        if (this.dist <= EXTRAS.walkerShow) vis = true;
        else if (this.dist > EXTRAS.walkerHideAll || !this.shown) vis = false;
        else if (this.dist <= EXTRAS.walkerHideOut) vis = true;
        else {
          this.tmpSphere = this.tmpSphere || new THREE.Sphere();
          this.tmpSphere.center.set(this.myPos.x, this.myPos.y + 0.9, this.myPos.z);
          this.tmpSphere.radius = 1.1;
          vis = this.sys.getFrustum().intersectsSphere(this.tmpSphere);
        }
      } else {
        // Distance hiding, four times a second (hysteresis: back at D, gone past D + 10 %).
        this.lastHideCheck = time;
        const far = this.data.hideBeyond;
        const limit = this.shown ? far + Math.max(3, 0.1 * far) : far;
        vis = this.dist <= limit;
      }
      // Far mesh: <outfit>_lo beyond lodNear, the full mesh again inside lodNear - 1 m.
      if (this.lo) {
        const far = this.isLo ? this.dist > this.data.lodNear - 1 : this.dist > this.data.lodNear;
        if (far !== this.isLo) {
          this.isLo = far;
          this.lo.visible = far;
          this.mesh.visible = !far;
        }
      }
      if (vis !== this.shown) {
        this.shown = vis;
        this.model.visible = vis;
        this.acc = 0;
        this.sys.shadowDirty = true;
        if (!vis) this.hideCaption();
      }
    }
    if (!this.shown) return;           // hidden: no mixer time (walkers frozen)
    if (this.walker) this.walk(dt);

    // Turn-taking (pairs): clip and alt swap every `turns` seconds with a crossfade. The turn
    // comes from the scene clock, not a per-extra countdown, so the two of a pair (phase 0 and
    // 1) stay in opposite turns even if one was hidden for a moment at the 40 m edge.
    if (this.data.alt) {
      const next = this.turnClip(time);
      if (next !== this.current) {
        const from = this.actions[this.current], to = this.actions[next];
        if (from && to) { to.reset().play(); from.crossFadeTo(to, this.data.crossFade, false); }
        this.current = next;
      }
    }

    // Animation: every frame close by, every 2nd frame further out (time summed, no slow-down).
    this.acc += dt;
    if (this.dist <= EXTRAS.fullRateWithin || (frame & 1) === 0) {
      this.mixer.update(this.acc);
      this.acc = 0;
    }

    if (this.data.bark) this.updateBark(time);
    if (this.data.snort) this.updateSnort(time);
  },

  /* ---- driven from outside (js/traffic.js, the horse of #passing-buggy) ----
     Play clip `name` at playback speed `timeScale`: a different clip than now crossfades
     in over `fade` s (the kit's clip is loaded on first use). Returns false until built. */
  drive(name, timeScale, fade) {
    if (!this.ready || this.walker) return false;
    let a = this.actions[name];
    if (!a) {
      const clip = THREE.AnimationClip.findByName(this.animations, name);
      if (!clip) return false;
      a = this.actions[name] = this.mixer.clipAction(clip);
    }
    if (name !== this.current) {
      const from = this.actions[this.current];
      a.reset().play();
      if (from) from.crossFadeTo(a, fade === undefined ? this.data.crossFade : fade, false);
      this.current = name;
    }
    a.timeScale = timeScale;
    return true;
  },

  /* ---- standing horses: a snort now and then ---- */

  updateSnort(time) {
    if (this.dist > 12) { this.nextSnort = 0; return; }
    if (!this.nextSnort) { this.nextSnort = time + (10 + Math.random() * 30) * 1000; return; }
    if (time < this.nextSnort) return;
    this.nextSnort = time + (45 + Math.random() * 45) * 1000;
    const amb = this.ambience();
    if (!amb || !amb.audioReady()) return;
    if (!this.snortVoice) {
      const p = this.data.snortAt;
      this.snortVoice = amb.makeVoice(this.model || this.el.object3D);
      this.snortVoice.position.set(p.x, p.y, p.z);
      this.snortVoice.setDistanceModel('inverse');
      this.snortVoice.setRefDistance(3);
      this.snortVoice.setRolloffFactor(1.2);
      this.snortVoice.setMaxDistance(40);
    }
    if (Math.random() < 0.7) amb.shot(this.snortVoice, 'horse-snort', 0.5);
    else amb.shot(this.snortVoice, 'horse-neigh', 0.35);
  },

  /* ---- walkers (PLAN.md "Street crowd, round 2", C5) ---- */

  // Parse the path; start on a random segment, fraction and direction (or at `start`).
  initWalker() {
    const d = this.data;
    this.wp = d.path.split(',').map((t) => {
      const v = t.trim().split(/\s+/).map(Number);
      return { x: v[0], z: v[1], pause: v.length >= 4 ? v[2] : 0,
        yaw: v.length >= 4 ? v[3] * Math.PI / 180 : null };
    });
    const n = this.wp.length;
    const lens = [];
    let total = 0;
    for (let i = 0; i < n - 1; i++) {
      lens.push(Math.hypot(this.wp[i + 1].x - this.wp[i].x, this.wp[i + 1].z - this.wp[i].z));
      total += lens[i];
    }
    let s = (d.start >= 0 ? Math.min(1, d.start) : Math.random()) * total;
    let i = 0;
    while (i < n - 2 && s > lens[i]) { s -= lens[i]; i++; }
    const f = lens[i] > 0 ? Math.min(1, s / lens[i]) : 0;
    this.dir = d.start >= 0 || Math.random() < 0.5 ? 1 : -1;
    this.tgt = this.dir > 0 ? i + 1 : i;
    this.px = this.wp[i].x + (this.wp[i + 1].x - this.wp[i].x) * f;
    this.pz = this.wp[i].z + (this.wp[i + 1].z - this.wp[i].z) * f;
    this.py = this.el.object3D.position.y;
    this.yaw = this.headingTo(this.tgt);
    this.state = 'walk';
    this.timer = 0;
    this.clearFor = 0;
    this.walkW = 1;
    this.speed = (EXTRAS.walkSpeed[d.kit] || 0.9) * d.walkRate * this.el.object3D.scale.x;
    const w = this.actions[d.walkClip], idle = this.actions[d.idleClip];
    if (w) { w.play(); w.timeScale = d.walkRate; w.time = Math.random() * w.getClip().duration; }
    if (idle) { idle.play(); idle.time = Math.random() * idle.getClip().duration; }
    this.setWeights();
    this.place();
  },

  headingTo(k) { return Math.atan2(this.wp[k].x - this.px, this.wp[k].z - this.pz); },

  setWeights() {
    const w = this.actions[this.data.walkClip], idle = this.actions[this.data.idleClip];
    if (w) w.setEffectiveWeight(this.walkW);
    if (idle) idle.setEffectiveWeight(1 - this.walkW);
  },

  place() {
    const o = this.el.object3D;
    o.position.set(this.px, this.py, this.pz);
    o.rotation.y = this.yaw;
  },

  // Yaw toward `goal` at no more than `rate` rad/s; true when there.
  yawToward(goal, rate, dt) {
    let dy = goal - this.yaw;
    dy = Math.atan2(Math.sin(dy), Math.cos(dy));
    const m = rate * dt;
    if (Math.abs(dy) <= m) { this.yaw = goal; return true; }
    this.yaw += Math.sign(dy) * m;
    return false;
  },

  // Is the visitor in the way (ahead within 1.3 m and 0.6 m to the side, or closer than 0.7 m)?
  blocked() {
    const rx = this.headPos.x - this.px, rz = this.headPos.z - this.pz;
    const fx = Math.sin(this.yaw), fz = Math.cos(this.yaw);
    const a = rx * fx + rz * fz, b = Math.abs(rx * fz - rz * fx);
    return (a > 0 && a < 1.3 && b < 0.6) || Math.hypot(rx, rz) < 0.7;
  },

  // State machine: walk -> pause (waypoint with a pause) -> walk; path end -> turn -> walk;
  // visitor in the way -> wait -> walk (clear for 0.8 s) or turn back (blocked for 5 s).
  walk(dt) {
    const turnRate = 150 * Math.PI / 180;
    const k = dt / EXTRAS.walkFade;
    this.walkW = this.state === 'walk' ? Math.min(1, this.walkW + k) : Math.max(0, this.walkW - k);
    this.setWeights();
    this.timer += dt;
    if (this.state === 'walk') {
      if (this.blocked()) { this.state = 'wait'; this.timer = 0; this.clearFor = 0; }
      else this.yawToward(this.headingTo(this.tgt), turnRate, dt);
    }
    // Move (also while fading out: speed x Walk weight, so the feet do not skate).
    let step = this.speed * this.walkW * dt;
    while (step > 0 && this.state !== 'turn' && this.state !== 'pause') {
      const t = this.wp[this.tgt];
      const rest = Math.hypot(t.x - this.px, t.z - this.pz);
      if (step < rest) {
        this.px += (t.x - this.px) * step / rest;
        this.pz += (t.z - this.pz) * step / rest;
        break;
      }
      this.px = t.x; this.pz = t.z; step -= rest;
      this.arrive();
    }
    if (this.state === 'pause') {
      const t = this.wp[this.atWp];
      if (t.yaw !== null) this.yawToward(t.yaw, turnRate, dt);
      if (this.timer >= t.pause) this.leave();
    } else if (this.state === 'turn') {
      // Idle, then yaw to the way back over about 1.5 s, then still, then walk.
      if (this.timer > 0.3) this.yawToward(this.turnGoal, Math.PI / 1.5, dt);
      if (this.timer >= 2.3) { this.state = 'walk'; this.timer = 0; }
    } else if (this.state === 'wait') {
      if (this.blocked()) {
        this.clearFor = 0;
        if (this.timer > 5) this.turnBack();
      } else if ((this.clearFor += dt) >= 0.8) { this.state = 'walk'; this.timer = 0; }
    }
    this.place();
  },

  // Reached waypoint this.tgt: pause there, turn at an end, or walk on.
  arrive() {
    const n = this.wp.length, i = this.tgt;
    const end = i === 0 || i === n - 1;
    this.atWp = i;
    if (end) this.dir = i === 0 ? 1 : -1;
    this.tgt = i + this.dir;
    this.timer = 0;
    if (this.wp[i].pause > 0) this.state = 'pause';
    else if (end) this.startTurn();
  },

  leave() {
    const n = this.wp.length;
    if (this.atWp === 0 || this.atWp === n - 1) this.startTurn();
    else { this.state = 'walk'; this.timer = 0; }
  },

  startTurn() { this.state = 'turn'; this.timer = 0; this.turnGoal = this.headingTo(this.tgt); },

  // Blocked for 5 s: go back the way it came.
  turnBack() {
    this.dir = -this.dir;
    this.tgt = Math.max(0, Math.min(this.wp.length - 1, this.tgt + this.dir));
    this.startTurn();
  },

  // Which clip this extra plays at scene time `time` (ms): `clip`, or for a pair whose turn it is.
  turnClip(time) {
    const d = this.data;
    if (!d.alt) return d.clip;
    const n = Math.floor(time / 1000 / Math.max(0.5, d.turns)) + (d.phase ? 1 : 0);
    return (n & 1) ? d.alt : d.clip;
  },

  /* ---- the one line ---- */

  ambience() { return this.el.sceneEl.components['street-ambience'] || null; },

  updateBark(time) {
    const d = this.data;
    const amb = this.ambience();
    // Warm the clip: download within 25 m, decode once sound is on.
    if (d.barkVoice && amb && this.dist <= 25) {
      if (!this.prefetched) { this.prefetched = true; amb.prefetch(d.barkVoice); }
      if (!this.predecoded && amb.audioReady()) {
        this.predecoded = true;
        amb.getBuffer(d.barkVoice).catch((e) => console.warn('extra: could not load ' + d.barkVoice, e));
      }
    }
    if (this.dist > d.barkRearm) this.barkArmed = true;
    const panel = this.el.sceneEl.systems.dialogue;
    const busy = !!(panel && panel.active);
    if (this.barkArmed && this.dist <= d.barkRadius && !busy) {
      this.barkArmed = false;
      this.sayBark(amb);
    }
    if (this.captionUntil) {
      if (time > this.captionUntil || busy) this.hideCaption();
      else this.faceCaption();
    }
  },

  sayBark(amb) {
    const d = this.data;
    this.showCaption();
    if (!d.barkVoice || !amb || !amb.audioReady()) return;
    amb.getBuffer(d.barkVoice).then((buf) => {
      if (!this.captionUntil) return;           // walked off / hidden meanwhile
      if (!this.voice) {
        this.voice = amb.makeVoice(this.el.object3D);
        this.voice.position.set(0, d.voiceHeight, 0);
        // Same fall-off as the townsfolk: full at 1.5 m, about -6 dB at 2.5 m.
        this.voice.setDistanceModel('inverse');
        this.voice.setRefDistance(1.5);
        this.voice.setRolloffFactor(1.6);
        this.voice.setMaxDistance(40);
      }
      const v = this.voice;
      if (v.isPlaying) v.stop();
      v.setBuffer(buf);
      v.setLoop(false);
      v.gain.gain.cancelScheduledValues(amb.ctx.currentTime);
      v.gain.gain.setValueAtTime(d.voiceGain, amb.ctx.currentTime);
      v.play();
      amb.snapPanner(v);
    }, (e) => console.warn('extra: could not play ' + d.barkVoice + ', caption only', e));
  },

  // A small paper caption above his head for 3 s (+1 draw call while shown).
  showCaption() {
    if (!this.caption) {
      const c = document.createElement('canvas');
      c.width = 512; c.height = 96;
      const ctx = c.getContext('2d');
      ctx.font = `italic 40px ${PANEL.font}`;
      const tw = Math.min(500, ctx.measureText(this.data.bark).width + 44);
      ctx.fillStyle = PANEL.paper;
      roundRect(ctx, (512 - tw) / 2, 8, tw, 80, 18);
      ctx.fill();
      ctx.fillStyle = PANEL.ink;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(this.data.bark, 256, 50, 470);
      const tex = new THREE.CanvasTexture(c);
      tex.colorSpace = THREE.SRGBColorSpace;
      this.caption = new THREE.Mesh(
        new THREE.PlaneGeometry(0.8, 0.15),
        new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthWrite: false })
      );
      this.caption.position.set(0, this.data.captionHeight, 0);
      this.caption.renderOrder = 2;
      this.el.object3D.add(this.caption);
    }
    this.caption.visible = true;
    this.captionUntil = this.el.sceneEl.time + 3000;
    this.faceCaption();
  },

  hideCaption() {
    this.captionUntil = 0;
    if (this.caption) this.caption.visible = false;
  },

  // Turn the caption (yaw only) toward the visitor.
  faceCaption() {
    const p = this.caption.getWorldPosition(this.tmpC);
    const yaw = Math.atan2(this.headPos.x - p.x, this.headPos.z - p.z);
    this.caption.rotation.y = yaw - this.el.object3D.rotation.y;
  }
});
