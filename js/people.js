/*
 * people.js — townspeople you can talk to.
 *
 *   npc          A person who notices you when you walk up, turns to face you and talks.
 *                Their lines come from a JSON file in data/dialogue/ (one file per person).
 *   blob-shadow  A soft dark patch on the ground under someone's feet (pooled into the extras'
 *                instanced blob mesh: 0 draw calls of its own; `pool: false` = own mesh, 1 call).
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
    hideBeyond:  { default: 60 },
    // Far version (PLAN.md P14.2 S1): the GLB may hold a light `<Name>_lo` skinned mesh beside the
    // full one, on the same skin. Exactly one of the two is drawn: `_lo` beyond lodNear (m,
    // horizontal), the full mesh again inside lodNear - 1 (never `_lo` while talking).
    lod:         { default: true },
    lodNear:     { default: 16 },
    // Bounding sphere around (0, 0.9, 0) for every pose (the bind pose is a T-pose, arms 0.9 m out),
    // used for frustum culling of both meshes instead of a sphere from whatever pose came first.
    cullRadius:  { default: 1.35 }
  },

  init() {
    this.dialogue = null;
    this.nearMeshes = [];      // the full skinned mesh(es)
    this.loMeshes = [];        // `<Name>_lo` (empty: no far version, always the full mesh)
    this.isLo = false;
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
    // Also: find the far version and pick the mesh to draw NOW (model-loaded fires before the
    // model's first frame, so the first visible frame never shows both meshes).
    this.onModel = () => {
      const model = this.el.getObject3D('mesh');
      if (!model) return;
      this.setupLod(model);
      if (this.data.brightness === 1) return;
      model.traverse((o) => {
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

  // Far version: split the loaded model's skinned meshes into full and `_lo`, give them a fixed
  // bounding sphere, and show the right one for where the camera is now.
  setupLod(model) {
    this.nearMeshes = [];
    this.loMeshes = [];
    model.traverse((o) => {
      if (!o.isSkinnedMesh) return;
      o.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.9, 0), this.data.cullRadius);
      (/_lo$/.test(o.name) ? this.loMeshes : this.nearMeshes).push(o);
    });
    if (!this.data.lod || !this.nearMeshes.length) {
      this.loMeshes.forEach((m) => { m.visible = false; });   // no switching: full mesh only
      this.loMeshes = [];
      return;
    }
    let lo = false;
    const cam = this.el.sceneEl.camera;
    if (cam && this.loMeshes.length) {
      cam.getWorldPosition(this.headPos);
      this.el.object3D.getWorldPosition(this.myPos);
      lo = Math.hypot(this.headPos.x - this.myPos.x, this.headPos.z - this.myPos.z) > this.data.lodNear;
    }
    this.applyLod(lo);
  },

  applyLod(lo) {
    this.isLo = lo;
    this.nearMeshes.forEach((m) => { m.visible = !lo; });
    this.loMeshes.forEach((m) => { m.visible = lo; });
  },

  updateVisibility() {
    const obj = this.el.object3D;
    const d = Math.hypot(this.headPos.x - this.myPos.x, this.headPos.z - this.myPos.z);
    // Far version: `_lo` beyond lodNear, the full mesh again inside lodNear - 1 m (hysteresis).
    if (this.loMeshes.length) {
      const lo = !this.talking && (this.isLo ? d > this.data.lodNear - 1 : d > this.data.lodNear);
      if (lo !== this.isLo) this.applyLod(lo);
    }
    const far = this.data.hideBeyond;
    if (!(far > 0)) return;
    const limit = obj.visible ? far + Math.max(3, 0.1 * far) : far;
    const vis = this.talking || d <= limit;
    if (vis !== obj.visible) obj.visible = vis;   // the blob shadow goes too (pooled: it reads this)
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
 * no real-time shadows). Pooled (default): one instance of the extras' shared blob mesh, 0 draw
 * calls of its own. `pool: false`: its own mesh, 1 draw call.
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
    y:       { default: 0.002 }, // above the entity's ground level, to avoid flicker
    // PLAN.md P14.2 S2: drawn as one more instance of the extras' shared blob mesh (0 extra draw
    // calls; opacity is then the pool's 0.6, y 0.002). It follows the entity (turning, moving) and
    // is gone while the entity or a parent is hidden. false = its own mesh (1 draw call).
    pool:    { default: true }
  },

  init() {
    const d = this.data;
    const sys = this.el.sceneEl.systems.extras;
    if (d.pool && sys) {
      this.sys = sys;
      sys.addBlob(this);
      return;
    }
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
    if (this.sys) { this.sys.removeBlob(this); return; }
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
 *     outfit or part, the kit's clips) is loaded ONCE; each atlas (extras-atlas-man.jpg for the man
 *     kit, extras-atlas-wc.jpg for woman and boy, horse-atlas.jpg) is loaded ONCE (1 GPU texture each
 *     however many figures);
 *   - each extra is a copy of the bare rig with ONE skinned mesh (its outfit, or its merged parts;
 *     geometry shared): 1 draw call each, one AnimationMixer each (random start time);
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
 *
 * People round 3, stage A (PLAN.md "People, round 3"): `build` widens/narrows the body (model root
 * x/z, the head scaled back), `stoop` bends an older figure's back, both added after the clip;
 * standing figures and walkers glance at a visitor within 4 m (and 6 in 10 nod on a new approach),
 * `look: false` for busy figures (riders and horses never); `pair: name` replaces the shared 6 s turn
 * clock with a seeded 4-9 s one per pair.
 *
 * People round 3, stage B (PLAN.md "People, round 3", P4 V3/V4, P6-B): the kits also hold PARTS on the
 * same skeleton (body_<outfit>, head_H1..H5 / W1..W4 / B1..B2, hair_*, hat_*, moust_H*, each with a
 * `_lo`; built by tools/blender/extras_parts*.py). A figure with `body` is ASSEMBLED: the chosen
 * parts are merged while loading into ONE skinned geometry (near and `_lo`; cached per combination,
 * so clones share it), so it is still 1 draw call. Slot tints recolour the parts by their `_SLOT`
 * (1 top, 2 bottom, 3 hat, 4 hair + moustache, 5 skin, 6 accent, 7 stockings):
 *   extra="kit: man; body: body_derby; head: head_H2; hair: hair_short_hat; hat: hat_softfelt;
 *          moust: moust_H2; top: charcoal; hatTint: hat-grey; hairTint: hair-darkbrown; ..."
 * A colour is an EXTRAS.tints name or '#RRGGBB gain' (result lightness = painted lightness x gain).
 * Without `body` the old `outfit` (one whole mesh) still works (riders, horses).
 */
const EXTRAS = {
  // Bump a kit's version when its GLB changes.
  kitVersions: { man: 8, woman: 5, boy: 4, horse: 2 },
  kitUrl: (kit) => 'assets/models/extras-' + kit + '.glb?v=' + (EXTRAS.kitVersions[kit] || 1),
  // One atlas per kit family (one GPU texture each; all tints use the same shader program). Stage B
  // split the old shared extras-atlas.jpg into a man atlas and a woman + boy ("wc") atlas: the old
  // outfits' UVs still fit them (same 512 px blocks), so extras-atlas.jpg is no longer loaded.
  // The horse kit (PLAN.md "Street traffic, round 2", T3: tools/blender/horse_kit*.py) is painted bay.
  kitAtlas: {
    man: 'assets/textures/extras-atlas-man.jpg?v=2',
    woman: 'assets/textures/extras-atlas-wc.jpg?v=2',
    boy: 'assets/textures/extras-atlas-wc.jpg?v=2',
    horse: 'assets/textures/horse-atlas.jpg?v=1'
  },
  // Stage B, dark-skinned heads: the BODY part's skin (slot 5: hands, wrists) is moved to the dark
  // skin block of the atlas by shifting its UVs (glTF u, v), so the hands match the face.
  darkSkin: { head_H5: [0.5, 0], head_W4: [0, 0.25] },
  maxShadows: 64,           // blob instances: extras + the townspeople's pooled blob-shadows (P14 S2)
  fullRateWithin: 15,       // m: mixers every frame inside this, every 2nd frame beyond
  // Clothing tints (PLAN.md "Street crowd, round 2", C3): `extra="...; tint: navy"` recolours the
  // figure's main garments at their own lightness. [hex, gain]; '' = untinted.
  tints: {
    // Muted 2026-12-16 to the P14.7 rule below: same hue, hex saturation <= 0.28 (dark cloth comes out at
    // <= 0.35 in the shader), value <= 0.55, gain scaled with the value. Was: navy #2C3E66, olive #5F6236, sand #B39A72 x1.6, green #2F4F3A, blue #3B5A85,
    // rose #A0646E, rust #8A4B2E, plum #5E3A55, brown #6B4A2E.
    charcoal: ['#4A4A4C', 0.8], navy: ['#495266', 1.0], slate: ['#5A6A78', 1.0],
    olive: ['#606247', 1.0], sand: ['#8C7D65', 1.25], green: ['#394F40', 1.0],
    blue: ['#606F85', 1.1], rose: ['#8C656C', 0.88], rust: ['#8A7063', 0.75],
    plum: ['#5E4457', 1.0], brown: ['#6B5B4D', 1.0],
    // Muted 1920 colours (PLAN.md P14.7; rule for every garment colour: HSV saturation <= 0.35 and
    // value <= 0.55, except whites and straw).
    serge: ['#3A4250', 0.9], mauve: ['#6E5458', 0.9], cocoa: ['#5A4A3E', 0.85], drab: ['#55553F', 0.8],
    dove: ['#6A6862', 0.8], steel: ['#4E5560', 0.85], heather: ['#4A4752', 0.9], bottle: ['#34463A', 0.85],
    taupe: ['#6B6055', 0.9], blackcoat: ['#2E2C2A', 0.8],
    // Horse coats (T3; the clothes already have a `brown`). The atlas coat is a bay of linear
    // luminance 0.081, so gain = luminance(hex) / 0.081 keeps the coat at the hex's lightness.
    // Points, mane, tail, hooves and tack are outside the kit's _TINT mask and stay as painted.
    'horse-brown': ['#3B2A20', 0.33], 'horse-darkbay': ['#4E3122', 0.49],
    // Iron grey: checked in the scene light 2026-12-02. Lighter greys (#8F8C86 x 3.25, #5F6164 x 1.4)
    // read cream or pale grey in the warm sun; this one reads as a dark steel grey.
    'horse-irongrey': ['#4D4D4E', 0.72],
    // Stage B slot colours. Hair parts are painted at linear luminance about 0.071 (moustaches 0.062),
    // so gain = wanted luminance / 0.071. White hair needs a strong gain (the reviewer used about 8).
    'hair-black': ['#1C1A18', 0.16], 'hair-darkbrown': ['#3A281C', 0.36], 'hair-brown': ['#6B4A30', 0.8],
    'hair-auburn': ['#6E4430', 0.62], 'hair-fair': ['#B8995F', 2.6], 'hair-grey': ['#8E8A84', 2.8],
    'hair-white': ['#DCD8CE', 7.5],
    // H5's moustache (and hair): a dark brown, lighter than near-black (reviewer, 2026-12-16).
    'hair-h5brown': ['#3E2A1E', 0.5],
    // Hats. The soft felt is painted mid grey (0.169), the caps grey (0.13-0.16), the derby black.
    // (hat-brown, hat-darkbrown, hat-navy muted 2026-12-16 like the clothes above, P14.7: were #5A4632, #3E3026, #2C3448)
    'hat-grey': ['#6E6C68', 0.95], 'hat-brown': ['#5A4D41', 0.55], 'hat-darkbrown': ['#3E342D', 0.3],
    'hat-black': ['#262422', 0.15], 'hat-panama': ['#D9CCA6', 2.7], 'hat-navy': ['#343A48', 0.5],
    // Hat bands / ribbons (slot 6, painted near black, 0.02-0.04).
    // (ribbons muted 2026-12-16, P14.7: were #2C3E66, #5E3A55, #2F4F3A)
    'band-black': ['#1E1C1C', 0.6], 'ribbon-navy': ['#495266', 1.6], 'ribbon-plum': ['#5E4457', 1.8],
    'ribbon-green': ['#394F40', 1.6],
    // Stockings (slot 7; the shirtwaist's are painted pale, 0.22): dark, tinted without whites protection.
    'stock-black': ['#1E1C1C', 0.06], 'stock-brown': ['#3A312A', 0.12]   // stock-brown muted 2026-12-16 (was #3A2C22)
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
  walkerHideAll: 60,        //    and always beyond this
  // People round 3, stage A (PLAN.md "People, round 3", P5 B1/B2, P4 V1/V2). The post-mixer layer
  // bends these bones after the clip has posed them (degrees; + = forward / down):
  stoopDeg: [3, 4, 4, 6, -6],     // spine_01, spine_02, spine_03, neck_01, Head (x stoop); gaze stays level
  look: {
    radius: 4,              // m: glance at the visitor inside this ...
    leave: 4.5,             //    ... and look away again beyond this
    front: 100,             // deg: only while the visitor is within this of the figure's front
    maxYaw: 55, maxPitch: 15, // deg (more yaw reads like an owl)
    neck: 0.4,              // share of the turn in neck_01 (the rest in Head)
    ease: 0.5,              // s to turn the head toward the visitor (and back)
    hold: 6,                // s at most, then look back ...
    rest: 4,                // ... and wait at least this before looking again
    rearm: 8,               // m: a new approach (a new chance to nod) after walking this far away
    delay: 1,               // s: each glance starts after a random 0 ... 1 s (a group does not look up in unison)
    nodChance: 0.6, nodDeg: 10, nodDown: 0.25, nodUp: 0.35, nodAfter: 0.45   // nod: s down, s back, s into the glance
  },
  // Talk/Idle pairs (`pair: name`): turn lengths 4-9 s, seeded by the pair name; now and then 1.5x.
  pairTurn: [4, 9], pairLong: 0.3
};

// Small seeded random numbers (mulberry32 on an FNV-1a hash of the name): the two of a pair get
// the same turn lengths, and each pair its own.
function seededRandom(name) {
  let h = 2166136261;
  for (let i = 0; i < name.length; i++) { h ^= name.charCodeAt(i); h = Math.imul(h, 16777619); }
  let a = h >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// One material per tint combination, all sharing the kit's atlas texture and ONE shader program.
// GLSL from PLAN.md C3 (linear colour, after the map is applied; whites protected), extended in
// stage B with slot colours: uSlots[s] = (colour x gain / luminance, on) for _SLOT s. A slot colour
// wins over the old `tint` (which recolours the _TINT mask). Slot 7 (stockings) has no whites
// protection. The colour is worked out per vertex (the slot is constant over a part).
function extrasTintShader(shader, mat) {
  shader.uniforms.uTint = mat.userData.uTint;
  shader.uniforms.uTintOn = mat.userData.uTintOn;
  shader.uniforms.uWhite = mat.userData.uWhite;
  shader.uniforms.uSlots = mat.userData.uSlots;
  shader.vertexShader = [
    'attribute float tintMask;', 'attribute float slotId;',
    'uniform vec3 uTint;', 'uniform float uTintOn;', 'uniform vec4 uSlots[8];',
    'varying vec4 vTintC;', 'varying float vProt;', ''
  ].join('\n') + shader.vertexShader.replace('#include <begin_vertex>', [
    '#include <begin_vertex>',
    '\tint sIdx = int(clamp(slotId + 0.5, 0.0, 7.0));',
    '\tvec4 sCol = uSlots[sIdx];',
    '\tvTintC = sCol.a > 0.0 ? vec4(sCol.rgb, 1.0) : vec4(uTint, uTintOn * tintMask);',
    '\tvProt = sIdx == 7 ? 0.0 : 1.0;'
  ].join('\n'));
  shader.fragmentShader = 'uniform vec2 uWhite;\nvarying vec4 vTintC;\nvarying float vProt;\n' +
    shader.fragmentShader.replace('#include <map_fragment>', [
      '#include <map_fragment>',
      '\tfloat hi = max(diffuseColor.r, max(diffuseColor.g, diffuseColor.b));',
      '\tfloat w = vTintC.a * (1.0 - vProt * smoothstep(uWhite.x, uWhite.y, hi));',
      '\tfloat g = dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722));',
      '\tdiffuseColor.rgb = mix(diffuseColor.rgb, g * vTintC.rgb, w);'
    ].join('\n'));
}

// A colour option -> linear rgb scaled so that (painted luminance) x gain comes out, or null.
// Accepts an EXTRAS.tints name, or '#RRGGBB' with an optional gain ('#6B4A30 0.8'; default 1).
function extrasColour(spec) {
  spec = (spec || '').trim();
  if (!spec || spec === 'none') return null;
  let hex, gain;
  if (EXTRAS.tints[spec]) [hex, gain] = EXTRAS.tints[spec];
  else {
    const m = /^(#[0-9a-fA-F]{6})(?:\s+([0-9.]+))?$/.exec(spec);
    if (!m) { console.warn('extra: unknown colour "' + spec + '" (left as painted)'); return null; }
    hex = m[1]; gain = m[2] ? Number(m[2]) : 1;
  }
  const c = new THREE.Color(hex);                 // three.js converts hex sRGB -> linear
  const lum = 0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b;
  return new THREE.Vector3(c.r, c.g, c.b).multiplyScalar(gain / Math.max(lum, 1e-4));
}

// Per-vertex tint mask and slot for one geometry (once per geometry, shared by every clone): the
// kit's `_TINT` attribute (three.js: `_tint`) if present, else 1 inside the outfit's atlas block
// and below the kit's hat line; the slot from `_SLOT` (three.js `_slot`), else 0 (no slot tints).
function ensureTintMask(geometry, outfit, kit) {
  if (!geometry.getAttribute('slotId')) {
    const slot = geometry.getAttribute('_slot');
    geometry.setAttribute('slotId', slot ||
      new THREE.BufferAttribute(new Float32Array(geometry.getAttribute('position').count), 1));
  }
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

// Stage B: merge parts (skinned meshes of one kit, same skeleton and attribute layout) into ONE
// geometry. Only the vertices each part's index uses are kept (a body part is a second index list
// over its outfit's vertex buffers). `shift` = [du, dv] for the first part's slot-5 (skin) vertices:
// the hands of a dark-skinned head (EXTRAS.darkSkin).
const MERGE_ATTRS = ['position', 'normal', 'uv', 'skinIndex', 'skinWeight', '_tint', '_slot'];
function mergeParts(geos, shift) {
  const used = [];
  let total = 0;
  geos.forEach((g) => {
    const idx = g.index.array, n = g.getAttribute('position').count;
    const remap = new Int32Array(n).fill(-1);
    const list = [];
    for (let i = 0; i < idx.length; i++) {
      const v = idx[i];
      if (remap[v] < 0) { remap[v] = total + list.length; list.push(v); }
    }
    used.push({ remap, list, base: total });
    total += list.length;
  });
  const out = new THREE.BufferGeometry();
  MERGE_ATTRS.forEach((name) => {
    const first = geos[0].getAttribute(name);
    if (!first) return;
    const size = first.itemSize;
    const Arr = first.isInterleavedBufferAttribute ? Float32Array : first.array.constructor;
    const arr = new Arr(total * size);
    geos.forEach((g, p) => {
      const a = g.getAttribute(name);
      const { list, base } = used[p];
      if (!a) return;                                  // (all parts carry every attribute)
      if (a.isInterleavedBufferAttribute) {
        const get = [a.getX, a.getY, a.getZ, a.getW];
        for (let k = 0; k < list.length; k++) {
          for (let c = 0; c < size; c++) arr[(base + k) * size + c] = get[c].call(a, list[k]);
        }
      } else {
        const src = a.array;
        for (let k = 0; k < list.length; k++) {
          const s = list[k] * size, d = (base + k) * size;
          for (let c = 0; c < size; c++) arr[d + c] = src[s + c];
        }
      }
    });
    out.setAttribute(name, new THREE.BufferAttribute(arr, size, first.normalized));
  });
  if (shift && (shift[0] || shift[1])) {
    const uv = out.getAttribute('uv').array, slot = out.getAttribute('_slot').array;
    for (let k = 0; k < used[0].list.length; k++) {
      if (Math.round(slot[k]) !== 5) continue;
      uv[2 * k] += shift[0];
      uv[2 * k + 1] += shift[1];
    }
  }
  let count = 0;
  geos.forEach((g) => { count += g.index.count; });
  const index = total > 65535 ? new Uint32Array(count) : new Uint16Array(count);
  let o = 0;
  geos.forEach((g, p) => {
    const idx = g.index.array, remap = used[p].remap;
    for (let i = 0; i < idx.length; i++) index[o++] = remap[idx[i]];
  });
  out.setIndex(new THREE.BufferAttribute(index, 1));
  out.setAttribute('tintMask', out.getAttribute('_tint'));
  out.setAttribute('slotId', out.getAttribute('_slot'));
  return out;
}

// Axes for the post-mixer layer (stage A), in the model root's frame: across (pitch), up (yaw).
const POSE_X = new THREE.Vector3(1, 0, 0);
const POSE_Y = new THREE.Vector3(0, 1, 0);
const POSE_SIDE = new THREE.Vector3();

AFRAME.registerSystem('extras', {
  init() {
    this.kits = {};          // kit -> Promise<{ scene (bare rig), animations, meshes, assembled }>
    this.members = [];       // extra components
    this.blobs = [];         // pooled blob-shadow components (townspeople)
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

  // The camera's horizontal forward, once per frame (the glance skips figures behind the camera).
  camForward() {
    if (this.fwdFrame !== this.frame) {
      this.fwd = this.fwd || new THREE.Vector3();
      this.el.camera.getWorldDirection(this.fwd);
      this.fwdFrame = this.frame;
    }
    return this.fwd;
  },

  // Talk/Idle pairs (B2): the turn number at `t` s on pair `name`'s own clock. Turn lengths are
  // 4-9 s from a random sequence seeded by the name (both partners read the same one); now and
  // then a turn runs 1.5x. Scene time only goes forward, so the clock just steps on.
  pairTurn(name, t) {
    this.pairs = this.pairs || {};
    let p = this.pairs[name];
    if (!p) {
      p = this.pairs[name] = { rnd: seededRandom(name), n: 0, end: 0 };
      p.end = this.pairLength(p);
    }
    while (t >= p.end) { p.n++; p.end += this.pairLength(p); }
    return p.n;
  },

  pairLength(p) {
    const [a, b] = EXTRAS.pairTurn;
    const len = a + (b - a) * p.rnd();
    return p.rnd() < EXTRAS.pairLong ? 1.5 * len : len;
  },

  // The one material per atlas: atlas colour (with baked AO), lit by the scene lights like the
  // townsfolk. Each kit's atlas is in EXTRAS.kitAtlas (man; woman + boy; horse).
  getMaterial(kit) {
    const url = EXTRAS.kitAtlas[kit];
    if (!url) console.error('extras: no atlas for kit ' + kit);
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

  // The material for one tint combination: the old `tint` ('' = untinted) and the stage B slot colours
  // `slots` (8 colour options, '' = as painted). A clone of the atlas material (same `map`, so still
  // one GPU texture per atlas), with its own uniforms but one shared program (customProgramCacheKey).
  // Outfits with their own whites band (EXTRAS.whiteBand) get their own material per combination.
  getTintMaterial(tint, outfit, kit, slots) {
    const name = EXTRAS.tints[tint] ? tint : '';
    if (tint && !name) console.warn('extra: unknown tint "' + tint + '" (left untinted)');
    slots = slots || [];
    const cols = [];
    for (let s = 0; s < 8; s++) cols.push(extrasColour(slots[s]));
    const any = !!name || cols.some((c) => c);
    const ownBand = any && EXTRAS.whiteBand[outfit];
    const band = ownBand || [0.45, 0.70];
    const key = kit + ':' + name + ':' + cols.map((c, s) => c ? slots[s].trim() : '').join(',') +
      (ownBand ? '|' + outfit : '');
    if (this.tinted[key]) return this.tinted[key];
    const base = this.getMaterial(kit);
    const mat = base.clone();
    mat.name = 'extras-' + key;
    mat.map = base.map;
    mat.userData.uTint = { value: extrasColour(name) || new THREE.Vector3(1, 1, 1) };
    mat.userData.uTintOn = { value: name ? 1 : 0 };
    mat.userData.uWhite = { value: new THREE.Vector2(band[0], band[1]) };
    mat.userData.uSlots = { value: cols.map((c) => c ? new THREE.Vector4(c.x, c.y, c.z, 1) : new THREE.Vector4(0, 0, 0, 0)) };
    mat.onBeforeCompile = (shader) => extrasTintShader(shader, mat);
    mat.customProgramCacheKey = () => 'extras-tint';
    this.tinted[key] = mat;
    return mat;
  },

  // Loads a kit once. The meshes are taken out of the loaded scene (kept by name with their parent),
  // so the scene left over is the bare rig: each figure clones only the bones and gets ONE new
  // skinned mesh on its own skeleton (stage B; no 66 clones and skeletons per figure to throw away).
  loadKit(kit) {
    if (!this.kits[kit]) {
      this.kits[kit] = new Promise((resolve, reject) => {
        new THREE.GLTFLoader().load(EXTRAS.kitUrl(kit), resolve, undefined, reject);
      }).then((gltf) => {
        const meshes = {};
        const list = [];
        gltf.scene.traverse((o) => { if (o.isMesh) list.push(o); });
        list.forEach((o) => {
          if (!meshes[o.name]) meshes[o.name] = { mesh: o, parent: o.parent };
          o.parent.remove(o);
        });
        return { kit, scene: gltf.scene, animations: gltf.animations, meshes, assembled: {} };
      });
      this.kits[kit].catch((e) => console.error('extras: could not load kit ' + kit, e));
    }
    return this.kits[kit];
  },

  // A copy of the kit's bare rig, and a map from the kit's bones to the copy's.
  cloneRig(K) {
    const root = K.scene.clone();
    const lookup = new Map();
    (function walk(a, b) {
      lookup.set(a, b);
      for (let i = 0; i < a.children.length; i++) walk(a.children[i], b.children[i]);
    })(K.scene, root);
    return { root, lookup };
  },

  // A skinned mesh with `geometry` on the copied rig, bound like the kit's mesh `entry` was.
  attachMesh(rig, entry, geometry, material, name) {
    const src = entry.mesh;
    const m = new THREE.SkinnedMesh(geometry, material);
    m.name = name;
    m.position.copy(src.position);
    m.quaternion.copy(src.quaternion);
    m.scale.copy(src.scale);
    rig.lookup.get(entry.parent).add(m);
    const skeleton = new THREE.Skeleton(src.skeleton.bones.map((b) => rig.lookup.get(b)), src.skeleton.boneInverses);
    m.bind(skeleton, src.bindMatrix);
    return m;
  },

  // Stage B: the merged geometry of a part list (near or `_lo`), cached per combination so every
  // figure dressed the same shares it. Returns null (and says why) if a part is missing.
  assemble(K, parts, lo) {
    const names = parts.map((p) => lo ? p + '_lo' : p);
    const head = parts.find((p) => p.indexOf('head_') === 0);
    const key = names.join('+');
    if (K.assembled[key] !== undefined) return K.assembled[key];
    const missing = names.filter((n) => !K.meshes[n]);
    if (missing.length) {
      console.error('extra: kit ' + K.kit + ' has no part ' + missing.join(', '));
      K.assembled[key] = null;
      return null;
    }
    const t0 = performance.now();
    const geo = mergeParts(names.map((n) => K.meshes[n].mesh.geometry), head && EXTRAS.darkSkin[head]);
    this.mergeMs = (this.mergeMs || 0) + performance.now() - t0;
    this.mergeCount = (this.mergeCount || 0) + 1;
    K.assembled[key] = geo;
    return geo;
  },

  // Pooled `blob-shadow`s (the townspeople, P14 S2): drawn first, so they always get an instance.
  addBlob(b) { this.blobs.push(b); b.poolKey = ''; this.shadowDirty = true; },
  removeBlob(b) {
    const i = this.blobs.indexOf(b);
    if (i >= 0) this.blobs.splice(i, 1);
    this.shadowDirty = true;
  },
  // Shown = the entity and every parent visible (the npc hides its entity far away).
  blobShown(b) {
    for (let o = b.el.object3D; o; o = o.parent) if (!o.visible) return false;
    return true;
  },
  // Something about a pooled blob changed since the last shadow update (shown, moved, turned)?
  blobsChanged() {
    let changed = false;
    for (const b of this.blobs) {
      const o = b.el.object3D;
      const key = this.blobShown(b) ? o.position.x.toFixed(3) + ',' + o.position.y.toFixed(3) + ',' +
        o.position.z.toFixed(3) + ',' + o.rotation.y.toFixed(4) : 'hidden';
      if (key !== b.poolKey) { b.poolKey = key; changed = true; }
    }
    return changed;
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
    for (const b of this.blobs) {
      if (n >= EXTRAS.maxShadows || !this.blobShown(b)) continue;
      b.el.object3D.updateMatrixWorld();
      b.el.object3D.matrixWorld.decompose(this.tmpP, this.tmpQ, this.tmpS);
      this.tmpP.y += 0.002;
      this.tmpS.set(b.data.width, 1, b.data.depth);
      mesh.setMatrixAt(n++, this.tmpM.compose(this.tmpP, this.tmpQ, this.tmpS));
    }
    let dropped = 0;
    for (const c of this.members) {
      if (!c.shown || !c.data.shadow) continue;
      if (n >= EXTRAS.maxShadows) { dropped++; continue; }
      c.el.object3D.updateMatrixWorld();
      c.el.object3D.matrixWorld.decompose(this.tmpP, this.tmpQ, this.tmpS);
      this.tmpP.y += 0.002;
      const b = c.build_ || 1;
      this.tmpS.set(c.data.shadowWidth * b, 1, c.data.shadowDepth * b);
      mesh.setMatrixAt(n++, this.tmpM.compose(this.tmpP, this.tmpQ, this.tmpS));
    }
    if (dropped && !this.warnedShadows) {
      this.warnedShadows = true;
      console.warn('extras: more blob shadows than EXTRAS.maxShadows (' + EXTRAS.maxShadows + '); ' + dropped + ' not drawn');
    }
    mesh.count = n;
    mesh.visible = n > 0;
    mesh.instanceMatrix.needsUpdate = true;
    if (n) mesh.computeBoundingSphere();
    this.shadowDirty = false;
  },

  tick(time, delta) {
    if ((!this.members.length && !this.blobs.length) || !this.el.camera) return;
    this.frame++;
    const dt = Math.min(delta, 100) / 1000;
    for (const c of this.members) {
      c.step(time, dt, this.frame);
      if (c.walker && c.shown) this.shadowDirty = true;     // blob follows the walker
    }
    if (this.blobs.length && this.blobsChanged()) this.shadowDirty = true;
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
    snortAt:     { type: 'vec3', default: { x: 0, y: 1.6, z: 1.15 } },
    // People round 3, stage A (PLAN.md "People, round 3", P6-A):
    build:       { default: 1 },          // 0.92 slim ... 1.10 stout: width and depth (the head keeps its shape)
    stoop:       { default: 0 },          // 0 ... 1: an older figure's bent back (added after the clip)
    look:        { default: true },       // glance (and maybe nod) at a visitor within 4 m; never riders or horses
    pair:        { default: '' },         // Talk/Idle turn-taking on the pair's own seeded clock (replaces `turns`)
    // People round 3, stage B (PLAN.md "People, round 3", P6-B): an ASSEMBLED figure. With `body` set,
    // `outfit` is not used; the parts below are merged into one mesh ('' or 'none' = no such part).
    // Short names work too (body: derby, head: H2, hat: softfelt, hair: short_hat, moust: H2).
    body:        { default: '' },         // body_<outfit> (collar down)
    head:        { default: '' },         // head_H1..H5 (man), head_W1..W4 (woman), head_B1..B2 (boy)
    hair:        { default: '' },         // hair_* (the *_hat trims under a hat)
    hat:         { default: '' },         // hat_* ('' = bareheaded)
    moust:       { default: '' },         // moust_Hn, only with head_Hn
    // Slot colours (EXTRAS.tints name or '#RRGGBB gain'; '' = as painted). One option per slot,
    // because ';' separates A-Frame properties. They work on the old outfits too (they have _SLOT).
    top:         { default: '' },         // slot 1: coat, jacket, bodice
    bottom:      { default: '' },         // slot 2: trousers, skirt
    hatTint:     { default: '' },         // slot 3
    hairTint:    { default: '' },         // slot 4: hair and moustache
    skinTint:    { default: '' },         // slot 5 (not used: faces and hands are painted)
    accent:      { default: '' },         // slot 6: tie, hat band, ribbon, sash
    stockings:   { default: '' }          // slot 7: a woman's stockings (no whites protection)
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
    const d = this.data;
    const parts = this.partList();
    const bandOf = parts ? parts[0].replace(/^body_/, '') : d.outfit.replace(/_lo$/, '');
    const slots = ['', d.top, d.bottom, d.hatTint, d.hairTint, d.skinTint, d.accent, d.stockings];
    const material = this.sys.getTintMaterial(d.tint, bandOf, d.kit, slots);
    this.sys.loadKit(d.kit).then((K) => {
      if (!this.el.parentNode) return;    // removed meanwhile
      this.build(K, material, parts);
    }, () => {});
  },

  // Stage B: the part names of an assembled figure (body first), or null for an old `outfit` figure.
  partList() {
    const d = this.data;
    if (!d.body.trim()) return null;
    const full = (v, prefix) => {
      v = (v || '').trim();
      if (!v || v === 'none') return null;
      return v.indexOf(prefix) === 0 ? v : prefix + v;
    };
    const parts = [full(d.body, 'body_'), full(d.head, 'head_'), full(d.hair, 'hair_'),
      full(d.hat, 'hat_'), full(d.moust, 'moust_')].filter((p) => p);
    const head = full(d.head, 'head_'), moust = full(d.moust, 'moust_');
    if (moust && head && moust.slice(6) !== head.slice(5)) {
      console.warn('extra ' + this.el.id + ': ' + moust + ' is painted for ' + moust.replace('moust_', 'head_') + ', not ' + head);
    }
    return parts;
  },

  build(K, material, parts) {
    const d = this.data;
    const rig = this.sys.cloneRig(K);
    const root = rig.root;
    let keep = null, lo = null;
    if (parts) {
      // Assembled (stage B): one merged geometry near, one far (`_lo`), on the body part's binding.
      const near = this.sys.assemble(K, parts, false);
      if (!near) return;
      const entry = K.meshes[parts[0]];
      keep = this.sys.attachMesh(rig, entry, near, material, parts.join('+'));
      const far = d.lod ? this.sys.assemble(K, parts, true) : null;
      if (far) lo = this.sys.attachMesh(rig, entry, far, material, parts.join('+') + '_lo');
    } else {
      const entry = K.meshes[d.outfit];
      if (!entry) { console.error('extra: no outfit "' + d.outfit + '" in kit ' + d.kit); return; }
      ensureTintMask(entry.mesh.geometry, d.outfit, d.kit);
      keep = this.sys.attachMesh(rig, entry, entry.mesh.geometry, material, d.outfit);
      const loEntry = d.lod && K.meshes[d.outfit + '_lo'];
      if (loEntry) {
        ensureTintMask(loEntry.mesh.geometry, d.outfit + '_lo', d.kit);
        lo = this.sys.attachMesh(rig, loEntry, loEntry.mesh.geometry, material, d.outfit + '_lo');
      }
    }
    if (lo) {
      lo.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.9, 0), d.cullRadius);
      lo.visible = false;
    }
    this.lo = lo;
    this.isLo = false;
    // Mirror on the model root (not the entity: the caption and blob shadow stay as they are).
    // The material is DoubleSide and three.js flips the front face for a negative determinant.
    if (d.mirror) root.scale.x = -1;
    // Build (stage A, V1): wider/deeper on the model root (feet stay on the ground, the blob shadow
    // and caption stay on the entity); the Head bone is scaled back after the mixer (postPose).
    this.build_ = d.kit === 'horse' ? 1 : THREE.MathUtils.clamp(d.build, 0.85, 1.2);
    root.scale.x *= this.build_;
    root.scale.z *= this.build_;
    // By hand (spec): the rest pose (e.g. the broom behind him) is not where he is drawn.
    // The spec's 1.3 m was too small for X1: his broom head reaches 1.46 m from (0, 0.9, 0).
    keep.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.9, 0), d.cullRadius);
    this.mesh = keep;
    this.model = root;
    root.visible = false;
    this.el.setObject3D('mesh', root);

    this.setupPose(root);
    this.mixer = new THREE.AnimationMixer(root);
    this.actions = {};
    this.animations = K.animations;      // for drive() (a horse pulling the moving buggy)
    this.walker = !!d.path.trim();
    const names = this.walker ? [d.walkClip, d.idleClip] : [d.clip].concat(d.alt ? [d.alt] : []);
    names.forEach((name) => {
      const clip = THREE.AnimationClip.findByName(K.animations, name);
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
      const step = this.acc;
      if (this.pose && this.pose.saved) this.restorePose();
      this.mixer.update(step);
      this.acc = 0;
      if (this.pose) this.postPose(step);   // only on frames where the mixer posed the bones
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
    // Stage A: a stooped walker walks slower; a wider build has a longer stride (z scaled).
    const rate = d.walkRate * (1 - 0.15 * THREE.MathUtils.clamp(d.stoop, 0, 1));
    this.speed = (EXTRAS.walkSpeed[d.kit] || 0.9) * rate * this.el.object3D.scale.x * (this.build_ || 1);
    const w = this.actions[d.walkClip], idle = this.actions[d.idleClip];
    if (w) { w.play(); w.timeScale = rate; w.time = Math.random() * w.getClip().duration; }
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
  // With `pair`, the turn number comes from the pair's own seeded clock (the same for both
  // partners, so they stay opposite), so pairs no longer all switch at the same instant.
  turnClip(time) {
    const d = this.data;
    if (!d.alt) return d.clip;
    const turn = d.pair ? this.sys.pairTurn(d.pair, time / 1000) : Math.floor(time / 1000 / Math.max(0.5, d.turns));
    const n = turn + (d.phase ? 1 : 0);
    return (n & 1) ? d.alt : d.clip;
  },

  /* ---- stage A: build, stoop, glance and nod, on top of the clip (PLAN.md "People, round 3") ---- */

  // Find the five bones and their chains up to the model root, and which axis of the Head bone
  // is "up" (that one keeps scale 1 when the head is scaled back to its own shape).
  setupPose(root) {
    const d = this.data;
    this.pose = null;
    if (d.kit === 'horse') return;
    const names = ['spine_01', 'spine_02', 'spine_03', 'neck_01', 'Head'];
    const found = {};
    root.traverse((o) => { if (o.isBone && names.indexOf(o.name) >= 0 && !found[o.name]) found[o.name] = o; });
    if (!names.every((n) => found[n])) return;
    const bones = names.map((n) => found[n]);
    const chains = bones.map((b) => {
      const c = [];
      for (let o = b; o && o !== root; o = o.parent) c.unshift(o);
      return c;
    });
    const P = {
      bones, chains,
      look: d.look && d.hideBeyond > 0,     // never riders (hideBeyond 0)
      stoop: THREE.MathUtils.clamp(d.stoop, 0, 1),
      headUp: 1,
      state: 'idle', t: 0,                  // idle | look | rest
      w: 0,                                 // 0 ... 1: how far into the glance (eased)
      yaw: 0, pitch: 0,                     // rad, smoothed aim toward the visitor (model frame)
      nodWait: -1, nodT: -1, armed: true, delay: -1,
      // The clip's pose of the five bones (and the head's scale) before the layer changed them.
      // three.js's mixer writes a value only when it changes, so the layer's changes must be
      // undone before the next mixer update, or they would add up.
      saved: false, baseQ: bones.map(() => new THREE.Quaternion()), baseS: new THREE.Vector3(),
      q: new THREE.Quaternion(), dq: new THREE.Quaternion(), a: new THREE.Vector3(),
      cam: new THREE.Vector3(), head: new THREE.Vector3()
    };
    this.pose = P;
    // Rest pose: the root frame's up, in the Head bone's frame; its largest component is "up".
    const v = new THREE.Vector3(0, 1, 0).applyQuaternion(this.chainQ(chains[4], P.q).invert());
    const av = [Math.abs(v.x), Math.abs(v.y), Math.abs(v.z)];
    P.headUp = av.indexOf(Math.max(av[0], av[1], av[2]));
  },

  // Rotation of the last bone of `chain` relative to the model root (product down the chain).
  chainQ(chain, out) {
    out.identity();
    for (let i = 0; i < chain.length; i++) out.multiply(chain[i].quaternion);
    return out;
  },

  // Turn bone `k` by `angle` (rad) about `axis`, given in the model root's frame (current pose).
  turnBone(k, axis, angle) {
    if (!angle) return;
    const P = this.pose;
    this.chainQ(P.chains[k], P.q).invert();
    P.a.copy(axis).applyQuaternion(P.q);
    P.dq.setFromAxisAngle(P.a, angle);
    P.bones[k].quaternion.multiply(P.dq);
  },

  restorePose() {
    const P = this.pose;
    for (let k = 0; k < 5; k++) P.bones[k].quaternion.copy(P.baseQ[k]);
    P.bones[4].scale.copy(P.baseS);
    P.saved = false;
  },

  // After the mixer: head back to its own shape, stoop, then the glance and the nod.
  postPose(dt) {
    const P = this.pose, L = EXTRAS.look, D2R = Math.PI / 180;
    for (let k = 0; k < 5; k++) P.baseQ[k].copy(P.bones[k].quaternion);
    P.baseS.copy(P.bones[4].scale);
    P.saved = true;
    // 1) Build: undo the model root's width/depth scale on the head (and the hat on it).
    if (this.build_ !== 1) {
      const s = P.bones[4].scale, inv = 1 / this.build_;
      if (P.headUp !== 0) s.x *= inv;
      if (P.headUp !== 1) s.y *= inv;
      if (P.headUp !== 2) s.z *= inv;
    }
    // 2) Stoop: forward pitch down the spine, the head tipped back so the gaze stays level.
    if (P.stoop > 0) {
      for (let k = 0; k < 5; k++) this.turnBone(k, POSE_X, EXTRAS.stoopDeg[k] * D2R * P.stoop);
    }
    // 3) Glance and nod.
    if (!P.look) return;
    this.updateLook(dt);
    if (P.w <= 0 && P.nodT < 0) return;
    // Behind the camera: keep the state, skip the bones (nothing pops when the visitor turns round).
    const f = this.sys.camForward();
    if ((this.myPos.x - this.headPos.x) * f.x + (this.myPos.z - this.headPos.z) * f.z < -0.5) return;
    const e = P.w * P.w * (3 - 2 * P.w);              // smoothstep: ease in and out
    const yaw = P.yaw * e, pitch = P.pitch * e;
    let nod = 0;
    if (P.nodT >= 0) {
      const t = P.nodT, a = L.nodDown, b = L.nodUp;
      const k = t < a ? 0.5 - 0.5 * Math.cos(Math.PI * t / a)
        : 0.5 + 0.5 * Math.cos(Math.PI * Math.min(1, (t - a) / b));
      nod = L.nodDeg * D2R * k;
    }
    // Yaw about the model's up; pitch (and nod) about the axis across the new line of sight.
    POSE_SIDE.set(Math.cos(yaw), 0, -Math.sin(yaw));
    this.turnBone(3, POSE_Y, yaw * L.neck);
    this.turnBone(3, POSE_SIDE, pitch * L.neck);
    this.turnBone(4, POSE_Y, yaw * (1 - L.neck));
    this.turnBone(4, POSE_SIDE, pitch * (1 - L.neck) + nod);
  },

  // The glance (B1): idle -> look (at most 6 s) -> rest (at least 4 s) -> idle. Worked out in the
  // model root's frame, so a mirrored or scaled figure turns the right way.
  updateLook(dt) {
    const P = this.pose, L = EXTRAS.look, D2R = Math.PI / 180;
    if (this.dist > L.rearm) P.armed = true;
    let inside = false, yawT = 0, pitchT = 0;
    if (this.dist <= L.leave + 0.5) {
      const m = P.bones[4].matrixWorld.elements;           // the head as drawn last frame
      P.head.set(m[12], m[13], m[14]);
      P.cam.copy(this.headPos);
      this.model.worldToLocal(P.cam);
      this.model.worldToLocal(P.head);
      const dx = P.cam.x - P.head.x, dz = P.cam.z - P.head.z;
      const ang = Math.atan2(dx, dz);
      inside = Math.abs(ang) <= L.front * D2R && this.dist <= (P.state === 'look' ? L.leave : L.radius);
      yawT = THREE.MathUtils.clamp(ang, -L.maxYaw * D2R, L.maxYaw * D2R);
      pitchT = THREE.MathUtils.clamp(-Math.atan2(P.cam.y - P.head.y, Math.hypot(dx, dz)),
        -L.maxPitch * D2R, L.maxPitch * D2R);
    }
    P.t += dt;
    // Each glance starts after a random 0 ... 1 s, so a group does not look up in unison.
    if (P.state === 'idle') {
      if (!inside) P.delay = -1;
      else if (P.delay < 0) P.delay = Math.random() * L.delay;
      else P.delay -= dt;
    }
    if (P.state === 'idle' && inside && P.delay <= 0) {
      P.state = 'look'; P.t = 0; P.delay = -1;
      if (P.armed) {                                         // first glance of this approach
        P.armed = false;
        const panel = this.el.sceneEl.systems.dialogue;      // a townsperson talking: look only
        if (!(panel && panel.active) && Math.random() < L.nodChance) P.nodWait = L.nodAfter;
      }
    } else if (P.state === 'look' && (!inside || P.t >= L.hold)) {
      P.state = 'rest'; P.t = 0;
    } else if (P.state === 'rest' && P.t >= L.rest) {
      P.state = 'idle'; P.t = 0;
    }
    P.w = THREE.MathUtils.clamp(P.w + (P.state === 'look' ? dt : -dt) / L.ease, 0, 1);
    if (inside) {                                            // the aim follows smoothly (no snapping)
      const k = 1 - Math.exp(-dt / 0.15);
      P.yaw += (yawT - P.yaw) * k;
      P.pitch += (pitchT - P.pitch) * k;
    }
    // The nod: after the head has turned, down in 0.25 s and back in 0.35 s.
    if (P.nodWait >= 0) {
      P.nodWait -= dt;
      if (P.state !== 'look') P.nodWait = -1;
      else if (P.nodWait < 0) P.nodT = 0;
    } else if (P.nodT >= 0) {
      P.nodT += dt;
      if (P.nodT > L.nodDown + L.nodUp) P.nodT = -1;
    }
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
