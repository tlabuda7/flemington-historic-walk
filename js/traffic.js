/* ------------------------------------------------------------------ */
/* passing-car                                                         */
/* ------------------------------------------------------------------ */
/*
 * A Model T that drives the length of Main Street now and then (PLAN.md progress log,
 * 2026-11-30). It is a second copy of the parked Model T in #vehicles: the same GPU
 * buffers, material and lightmap (baked-lighting `share: model-t` keeps them), so nothing
 * is downloaded twice.
 *
 *   <a-entity id="passing-car" passing-car="source: #vehicles; node: model-t"></a-entity>
 *
 * - One pass at a time, alternating north / south, a new one 60-120 s after the last one
 *   started (and never before it has finished). It keeps to the right-hand lane, clear of
 *   the parked vehicles at the east curb, at about 18 mph (8 m/s).
 * - It starts and ends out of sight: south at z 260 (end of the modelled road, 200 m past
 *   the walkable street, deep in the haze), north up Branch St at z -412 behind the
 *   Soldiers' Monument fork. It is not drawn further than `drawDistance` from you.
 * - If you stand in its lane ahead of it, it slows, stops about 6 m short, honks once
 *   (horn-oogah) and waits until you step aside. It never pushes you.
 * - Engine sound: the modelt-run loop rides on the car through the shared audio of
 *   js/ambience.js (street-ambience="cars: false" turns off its unseen Model T passes).
 * - A tiny body bounce and sway; a soft blob shadow under it (1 draw call).
 * - The wheels are not separate parts in vehicles.glb, so they do not turn.
 * - Driver: put a child entity inside, e.g.
 *     <a-entity id="passing-car" passing-car="..."><a-entity extra="...; hideBeyond: 0" position="..."></a-entity></a-entity>
 *   Child positions are in the `model-t` node's own frame (front = +z), the frame the
 *   builder measures in: children are moved into the car's bounce/lean group, so they
 *   bounce and lean with the body, and they are hidden whenever the car is (between passes,
 *   beyond drawDistance). An `extra` with hideBeyond 0 follows that exactly.
 */
(function () {
  const HALF_W = 0.85;       // half the Model T's width (m)
  const HALF_L = 1.85;       // half its length
  const STOP_GAP = 4.5;      // + the lane width check = it stands about 6 m short of you
  const CLEAR = 0.75;        // visitor counts as "in the lane" within HALF_W + CLEAR of its centre line
  const LOOK = 40;           // how far ahead it watches for the visitor
  const DECEL = 2.0;         // m/s² braking
  const ACCEL = 1.2;         // m/s² pulling away

  const rand = (a, b) => a + Math.random() * (b - a);

  /* Road height under (x, z): js/ground.js's crowned road; the crown fades out north of
     z -230 (the flat junction at the monument, as tools/blender/street_ends.py builds it). */
  function roadHeight(x, z) {
    const G = window.STREET_GROUND;
    if (!G) return 0.01;
    const y = G.roadY(x, z);
    const f = Math.max(0, Math.min(1, (z + 250) / 20));
    return 0.01 + (y - 0.01) * f;
  }

  /* The route as [x, z] points, in driving order. dir 'N' drives toward -z (east lane),
     'S' toward +z (west lane). Main St lanes follow js/ground.js's curbs and crown;
     north of z -250 hand-placed points take Branch St past the monument plot. */
  function buildRoute(dir) {
    const G = window.STREET_GROUND;
    const lane = (z) => {
      if (!G) return dir === 'N' ? 2.9 : -3.8;
      const c = G.CROWN_X(z);
      // East lane a little nearer the crown (parked vehicles at x 5.1-5.4).
      return dir === 'N' ? c + 0.45 * (G.EAST_EDGE(z) - c) : c - 0.6 * (c - G.WEST_EDGE(z));
    };
    const main = [];
    for (let z = 260; z >= -250; z -= 5) main.push([lane(z), z]);
    if (dir === 'N') {
      return main.concat([[0.2, -275], [-1.2, -300], [-3.6, -330], [-6.3, -355], [-17.6, -412]]);
    }
    const north = [[-22.3, -412], [-10.9, -355], [-4.6, -328], [-4.3, -300], [-4.2, -275]];
    return north.concat(main.reverse());
  }

  AFRAME.registerComponent('passing-car', {
    schema: {
      source:       { type: 'selector' },        // entity with baked-lighting="...; share: <node>"
      node:         { default: 'model-t' },
      speed:        { default: 8 },              // m/s (about 18 mph)
      gapMin:       { default: 60 },             // seconds between pass starts
      gapMax:       { default: 120 },
      firstDelay:   { default: 15 },             // first pass starts 15-30 s after load
      drawDistance: { default: 230 },
      volume:       { default: 0.6 }
    },

    init() {
      this.ready = false;
      this.el.object3D.visible = false;
      this.dir = Math.random() < 0.5 ? 'N' : 'S';
      this.clock = 0;
      this.nextStart = rand(this.data.firstDelay, this.data.firstDelay * 2);
      this.pass = null;
      this.cam = new THREE.Vector3();
      this.tmp = new THREE.Vector3();
      this.honked = false;
      this.waitTime = 0;
    },

    /* Build the car once the parked one has been loaded and merged. */
    build() {
      const src = this.data.source;
      const baked = src && src.components['baked-lighting'];
      const shared = baked && baked.shared && baked.shared[this.data.node];
      if (!shared) return false;

      this.tilt = new THREE.Group();     // road crown lean
      this.body = new THREE.Group();     // bounce / sway
      const inner = new THREE.Group();   // undoes where the parked one stands
      inner.matrixAutoUpdate = false;
      inner.matrix.copy(shared.nodeMatrix).invert();
      for (const p of shared.parts) {
        const m = p.mesh.clone();        // shares geometry and material
        m.matrixAutoUpdate = false;
        m.matrix.copy(p.matrix);
        m.visible = true;                // (the parked one's may be hidden by distance)
        inner.add(m);
      }
      this.body.add(inner);
      this.tilt.add(this.body);

      {
        // Soft shadow: a grey gradient used as alphaMap (three.js reads its green channel).
        const cv = document.createElement('canvas');
        cv.width = cv.height = 64;
        const g2 = cv.getContext('2d');
        const grad = g2.createRadialGradient(32, 32, 0, 32, 32, 32);
        grad.addColorStop(0, '#fff');
        grad.addColorStop(0.6, '#ddd');
        grad.addColorStop(0.85, '#555');
        grad.addColorStop(1, '#000');
        g2.fillStyle = grad;
        g2.fillRect(0, 0, 64, 64);
        const shadow = new THREE.Mesh(
          new THREE.PlaneGeometry(2.6, 5.0),
          new THREE.MeshBasicMaterial({
            color: 0x000000, alphaMap: new THREE.CanvasTexture(cv), transparent: true,
            opacity: 0.6, depthWrite: false
          })
        );
        shadow.rotation.x = -Math.PI / 2;
        shadow.position.y = 0.025;
        shadow.renderOrder = 1;
        this.tilt.add(shadow);
        this.shadow = shadow;
      }
      this.el.setObject3D('car', this.tilt);
      this.adoptRiders();
      this.ready = true;
      console.info(`passing-car: ready (${shared.parts.length} part(s) shared with ${src.id})`);
      return true;
    },

    /* Child entities (a driver) ride inside the body group: same frame as the car's parts. */
    adoptRiders() {
      for (const c of this.el.children) {
        if (c.object3D && c.object3D.parent !== this.body) this.body.add(c.object3D);
      }
    },

    startPass() {
      const pts = buildRoute(this.dir);
      const cum = [0];
      for (let i = 1; i < pts.length; i++) {
        cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
      }
      this.pass = { pts, cum, len: cum[cum.length - 1], s: 0, v: this.data.speed, t: 0 };
      this.honked = false;
      this.waitTime = 0;
      this.adoptRiders();
      this.place();
      this.startSound();
    },

    endPass() {
      this.pass = null;
      this.el.object3D.visible = false;
      this.dir = this.dir === 'N' ? 'S' : 'N';
      this.nextStart = Math.max(this.nextStart, this.clock + rand(5, 15));
      if (this.engine && this.engine.isPlaying) this.amb.fadeOutStop(this.engine, 0.5);
    },

    /* Point at distance s along the route. */
    at(s, out) {
      const { pts, cum } = this.pass;
      s = Math.max(0, Math.min(cum[cum.length - 1], s));
      let i = 1;
      while (i < cum.length - 1 && cum[i] < s) i++;
      const u = (s - cum[i - 1]) / Math.max(1e-6, cum[i] - cum[i - 1]);
      out.x = pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * u;
      out.z = pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * u;
      return out;
    },

    place() {
      const p = this.pass;
      const a = this.at(p.s - 2.5, { x: 0, z: 0 });
      const b = this.at(p.s + 2.5, { x: 0, z: 0 });
      const c = this.at(p.s, { x: 0, z: 0 });
      const dx = b.x - a.x, dz = b.z - a.z, d = Math.hypot(dx, dz) || 1;
      this.fx = dx / d; this.fz = dz / d;            // heading (unit)
      const o = this.el.object3D;
      o.position.set(c.x, roadHeight(c.x, c.z), c.z);
      o.rotation.set(0, Math.atan2(this.fx, this.fz), 0);   // model front = +z
      // Lean with the crown: road height under the left and right wheels.
      const rx = this.fz * 0.7, rz = -this.fx * 0.7;        // to the car's left (local +x)
      const yL = roadHeight(c.x + rx, c.z + rz), yR = roadHeight(c.x - rx, c.z - rz);
      this.tilt.rotation.z = Math.atan2(yL - yR, 1.4);
    },

    /* How far the car may still drive before it must stand (Infinity = clear road).
       Walks the route ahead (it bends at Court St and the monument) in 1 m steps and
       finds the first point that passes within HALF_W + CLEAR of the visitor. */
    roomAhead() {
      const p = this.pass, pt = { x: 0, z: 0 }, r = HALF_W + CLEAR;
      const cx = this.cam.x, cz = this.cam.z;
      const o = this.el.object3D.position;
      if (Math.abs(cx - o.x) > LOOK + 5 || Math.abs(cz - o.z) > LOOK + 5) return Infinity;
      for (let d = -HALF_L; d <= LOOK; d += 1) {
        this.at(p.s + d, pt);
        if (Math.hypot(pt.x - cx, pt.z - cz) < r) return d - HALF_L - STOP_GAP;
      }
      return Infinity;
    },

    /* ---------- sound (shared audio of js/ambience.js) ---------- */

    audio() {
      const amb = this.el.sceneEl.components['street-ambience'];
      if (!amb || !amb.audioReady() || !amb.buffers || !amb.buffers['modelt-run']) return null;
      this.amb = amb;
      if (!this.engine) {
        this.engine = amb.makeVoice(this.el.object3D);
        this.horn = amb.makeVoice(this.el.object3D);
        [this.engine, this.horn].forEach((a) => {
          a.setDistanceModel('inverse');
          a.setRefDistance(8);
          a.setMaxDistance(150);
          a.setRolloffFactor(1);
        });
        this.engine.position.set(0, 1, 1.2);   // the engine is at the front
        this.horn.position.set(0, 1.2, 1.4);
      }
      return amb;
    },

    startSound() {
      const amb = this.audio();
      if (!amb || this.engine.isPlaying) return;
      this.engine.setBuffer(amb.buffers['modelt-run']);
      this.engine.setLoop(true);
      this.engine.gain.gain.value = 0;
      this.engine.play();
      amb.snapPanner(this.engine);
      amb.fade(this.engine, this.data.volume, 2);
    },

    honk() {
      const amb = this.audio();
      if (amb) amb.shot(this.horn, 'horn-oogah', 0.6);
    },

    /* ---------- every frame ---------- */

    tick(time, dtMs) {
      if (!this.ready && !this.build()) return;
      const dt = Math.min(dtMs / 1000, 0.1);
      this.clock += dt;
      if (!this.pass) {
        if (this.clock >= this.nextStart) {
          this.nextStart = this.clock + rand(this.data.gapMin, this.data.gapMax);
          this.startPass();
        }
        return;
      }

      const p = this.pass;
      p.t += dt;
      const camera = this.el.sceneEl.camera;
      if (camera) camera.getWorldPosition(this.cam);

      // Speed: cruise, or brake so as to stand STOP_GAP short of a visitor in the lane.
      const room = this.roomAhead();
      let target = this.data.speed;
      if (room !== Infinity) target = room <= 0 ? 0 : Math.min(target, Math.sqrt(2 * DECEL * room));
      if (target < p.v) p.v = Math.max(target, p.v - DECEL * 2.5 * dt);   // brake firmly if needed
      else p.v = Math.min(target, p.v + ACCEL * dt);
      if (room !== Infinity && room <= 0.5) p.v = 0;

      // Waiting for the visitor: one honk after a moment, another after a long wait.
      if (p.v < 0.05) {
        this.waitTime += dt;
        if ((!this.honked && this.waitTime > 1.5) || this.waitTime > 20) {
          this.honk();
          this.honked = true;
          if (this.waitTime > 20) this.waitTime = 1.5;
        }
      } else if (p.v > 2) {
        this.honked = false;
        this.waitTime = 0;
      }

      p.s += p.v * dt;
      if (p.s >= p.len) { this.endPass(); return; }
      this.place();

      // Bounce and sway (a running Model T shakes, even standing).
      const run = p.v / this.data.speed;
      this.body.position.y = 0.006 * Math.sin(p.t * 21) + 0.01 * run * Math.sin(p.t * 7.3) * Math.sin(p.t * 2.1);
      this.body.rotation.z = 0.006 * run * Math.sin(p.t * 3.7);
      this.body.rotation.x = 0.003 * Math.sin(p.t * 5.1);

      // Not drawn when far away (hazy anyway; saves its triangles in the long views).
      const o = this.el.object3D.position;
      const far = Math.hypot(o.x - this.cam.x, o.z - this.cam.z) > this.data.drawDistance;
      if (this.el.object3D.visible === far) this.el.object3D.visible = !far;

      // Engine: start it if the sound came on mid-pass; lower revs while standing.
      if (!this.engine || !this.engine.isPlaying) this.startSound();
      if (this.engine && this.engine.isPlaying) this.engine.setPlaybackRate(0.8 + 0.2 * run);
    },

    remove() {
      this.el.removeObject3D('car');
      if (this.shadow) { this.shadow.geometry.dispose(); this.shadow.material.alphaMap.dispose(); this.shadow.material.dispose(); }
      [this.engine, this.horn].forEach((a) => { if (a && a.isPlaying) a.stop(); });
    }
  });
})();
