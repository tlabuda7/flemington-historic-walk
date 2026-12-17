/* ------------------------------------------------------------------ */
/* traffic: moving cars on Main Street                                 */
/* ------------------------------------------------------------------ */
/*
 * PLAN.md "Street traffic, round 2" (T4). Two parts:
 *
 * passing-car (component), one per moving vehicle. It is a second copy of a vehicle in
 * #vehicles: the same GPU buffers, material and lightmap (baked-lighting `share` keeps them),
 * so nothing is downloaded twice. A vehicle that is not parked anywhere is loaded with
 * gltf-places "<node> off" (never drawn there, only shared).
 *
 *   <a-entity id="passing-car" passing-car="source: #vehicles; node: model-t"></a-entity>
 *   <a-entity id="passing-dodge" passing-car="source: #vehicles; node: dodge-touring;
 *     speed: 7; halfWidth: 0.875; halfLength: 2.15; wheelRadius: 0.42; engineRate: 0.85; hornRate: 0.9"></a-entity>
 *
 * - It keeps to the right-hand lane at its own speed: northbound the east lane, southbound
 *   the west lane. It starts and ends out of sight: south at z 260 (end of the modelled
 *   road, deep in the haze), north up Branch St at z -412 behind the Soldiers' Monument.
 *   It is not drawn further than `drawDistance` from you.
 * - Near version within 18 m, its far version "<node>_lo" beyond 20 m (between: unchanged).
 * - The wheel pairs ("<node>-wheels-f" / "-r", shared as separate parts) turn at v / R and
 *   stop when the car stops (the far version's wheels do not turn).
 * - If you stand in its lane ahead of it, it slows, stops about 6 m short, honks once
 *   (horn-oogah) and waits until you step aside. It never pushes you.
 * - It keeps at least 10 m behind the vehicle ahead in its lane and never overtakes.
 * - Engine sound: the modelt-run loop rides on each car through the shared audio of
 *   js/ambience.js (engineRate pitches it; street-ambience="cars: false" turns off the
 *   unseen Model T passes).
 * - A tiny body bounce and sway; a soft blob shadow under it (1 draw call).
 * - Riders: child entities (an `extra` with hideBeyond 0), positions in the node's own
 *   frame (front = +z). They are moved into the car's body group, so they bounce with it
 *   and are hidden whenever the car is. data-chance="0.5" on a rider: on board on half the
 *   passes.
 *
 * The horse and buggy (PLAN.md T5, stage C) is a passing-car too: node `buggy`, its riders are
 * the horse (kit horse, outfit `drive`, 2.45 m in front of the buggy origin) and the driver.
 * `horse: <child id>` makes the horse trot at timeScale v x gaitCycle / gaitStride (planted hooves
 * do not slide) and stand (`Idle`, 0.4 s crossfade) when the buggy stands; the horse is not
 * bounced with the buggy body. Its loop sound (engineSound: horse-carriage) fades out while it
 * stands; instead of a horn it snorts (hornSound: horse-snort). `centre` / `halfLength` describe
 * the whole rig (buggy + horse), and every spacing, visitor-stop and start check uses them.
 *
 * traffic (system): the director. At most `maxMoving` vehicles drive at once; a new pass
 * starts 30-70 s after the last start if fewer are out; it picks an idle vehicle at random
 * (each alternates north / south) and starts it only if the last one in that direction is
 * more than 120 m along its route (more than its `startClear`, e.g. 250 m for the slow buggy,
 * so a car rarely has to crawl behind it). A vehicle rests `rest` s after its pass (the buggy
 * 240 s: a pass takes it about 4 min, so it is out roughly one pass in every 8-9 min).
 *
 * Debug (console only, not used by the walk): TRAFFIC.spawn('passing-dodge', 'N', 330)
 * starts that car now in that direction, optionally already s metres along its route
 * (northbound: s 260 = z 0; southbound: s ~ 155 = z -250). TRAFFIC.list() shows the cars.
 */
(function () {
  // Per vehicle now (stopGap, decel, accel in the passing-car schema): it stands stopGap (4.5) +
  // the lane width check = about 6 m short of you; brakes at 2.0 m/s², pulls away at 1.2 m/s².
  const CLEAR = 0.75;        // visitor counts as "in the lane" within halfWidth + CLEAR of its centre line
  const LOOK = 40;           // how far ahead it watches for the visitor
  const FOLLOW = 10;         // m kept clear behind the vehicle ahead (bumper to bumper)
  const START_CLEAR = 120;   // a pass may start only if the last one that way is this far along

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
     north of z -250 hand-placed points take Branch St past the monument plot.
     Every mover uses the same route for a direction, so their distances along it compare. */
  const routes = {};
  function buildRoute(dir) {
    if (routes[dir]) return routes[dir];
    const G = window.STREET_GROUND;
    const lane = (z) => {
      if (!G) return dir === 'N' ? 2.9 : -3.8;
      const c = G.CROWN_X(z);
      // East lane a little nearer the crown (parked vehicles and horses at x 5.1-5.4).
      if (dir === 'N') return c + 0.45 * (G.EAST_EDGE(z) - c);
      // West lane: 0.6 of the way to the curb, eased to 0.57 past the saddle horse tied at
      // hitching post H3 (z -27.3): the 1.75 m Dodge clears its flank by 0.76 m (0.58 m at 0.6).
      const k = 0.6 - 0.03 * Math.max(0, 1 - Math.abs(z + 27.3) / 25);
      return c - k * (c - G.WEST_EDGE(z));
    };
    const main = [];
    for (let z = 260; z >= -250; z -= 5) main.push([lane(z), z]);
    let pts;
    if (dir === 'N') {
      pts = main.concat([[0.2, -275], [-1.2, -300], [-3.6, -330], [-6.3, -355], [-17.6, -412]]);
    } else {
      const north = [[-22.3, -412], [-10.9, -355], [-4.6, -328], [-4.3, -300], [-4.2, -275]];
      pts = north.concat(main.reverse());
    }
    const cum = [0];
    for (let i = 1; i < pts.length; i++) {
      cum.push(cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    }
    if (G) routes[dir] = { pts, cum, len: cum[cum.length - 1] };
    return { pts, cum, len: cum[cum.length - 1] };
  }

  /* ---------------- the director ---------------- */

  AFRAME.registerSystem('traffic', {
    schema: {
      maxMoving:  { default: 2 },
      gapMin:     { default: 30 },     // seconds between pass starts
      gapMax:     { default: 70 },
      firstDelay: { default: 15 }      // first pass 15-30 s after load
    },

    init() {
      this.movers = [];
      this.clock = 0;
      this.next = rand(this.data.firstDelay, this.data.firstDelay * 2);
      window.TRAFFIC = {
        spawn: (id, dir, s) => this.spawn(id, dir, s),
        list: () => this.movers.map((m) => ({ id: m.el.id, dir: m.dir, s: m.pass && +m.pass.s.toFixed(1),
          v: m.pass && +m.pass.v.toFixed(2), near: m.showNear })),
        director: this
      };
    },

    register(m) { this.movers.push(m); },
    unregister(m) { this.movers = this.movers.filter((x) => x !== m); },

    moving() { return this.movers.filter((m) => m.pass); },

    canStart(dir) {
      return this.movers.every((m) => !m.pass || m.dir !== dir ||
        m.pass.s > Math.max(START_CLEAR, m.data.startClear));
    },

    /* The nearest vehicle ahead of m on its route (same direction), or null. */
    ahead(m) {
      let best = null;
      for (const o of this.movers) {
        if (o === m || !o.pass || o.dir !== m.dir || o.pass.s <= m.pass.s) continue;
        if (!best || o.pass.s < best.pass.s) best = o;
      }
      return best;
    },

    tick(time, dtMs) {
      this.clock += Math.min(dtMs / 1000, 0.1);
      if (this.clock < this.next) return;
      const idle = this.movers.filter((m) => m.ready && !m.pass && this.clock >= m.restUntil);
      if (this.moving().length >= this.data.maxMoving || !idle.length) { this.next = this.clock + 2; return; }
      idle.sort(() => Math.random() - 0.5);
      const m = idle.find((x) => this.canStart(x.dir));
      if (!m) { this.next = this.clock + 2; return; }
      m.startPass();
      this.next = this.clock + rand(this.data.gapMin, this.data.gapMax);
    },

    /* Debug only: start a car now. */
    spawn(id, dir, s) {
      const m = this.movers.find((x) => x.el.id === id);
      if (!m || !m.ready) return 'not ready: ' + id;
      if (m.pass) m.endPass();
      if (dir) m.dir = dir;
      m.startPass(s || 0);
      return `${id} ${m.dir} from s ${m.pass.s}`;
    }
  });

  /* ---------------- one moving vehicle ---------------- */

  AFRAME.registerComponent('passing-car', {
    schema: {
      source:       { type: 'selector' },        // entity with baked-lighting="...; share: <node>, <node>_lo"
      node:         { default: 'model-t' },
      speed:        { default: 8 },              // m/s (about 18 mph)
      halfWidth:    { default: 0.85 },
      halfLength:   { default: 1.85 },
      wheelRadius:  { default: 0.381 },          // rolling radius (m); `wheelRadii` overrides per pair
      lodNear:      { default: 18 },             // full model inside this (m) ...
      lodFar:       { default: 20 },             // ... far version beyond this
      drawDistance: { default: 230 },
      volume:       { default: 0.6 },
      engineRate:   { default: 1 },              // modelt-run playback rate (deeper engine < 1)
      hornRate:     { default: 1 },
      shadowLength: { default: 5.0 },
      shadowWidth:  { default: 2.6 },
      // Round 2, stage C (the horse and buggy); the defaults are the cars'.
      centre:       { default: 0 },              // the vehicle's (rig's) middle, m in front of its origin
      wheelRadii:   { default: '' },             // "front rear" rolling radii (m), '' = wheelRadius
      accel:        { default: 1.2 },            // m/s² pulling away
      decel:        { default: 2.0 },            // m/s² braking
      stopGap:      { default: 4.5 },            // m (+ lane check) it stands short of the visitor
      startClear:   { default: 0 },              // nobody starts behind it until it is this far along
      rest:         { default: 0 },              // s idle after a pass before it may start again
      shake:        { default: 1 },              // the running engine's shake (0 = none)
      engineSound:  { default: 'modelt-run' },   // looped while it drives
      engineAt:     { type: 'vec3', default: { x: 0, y: 1, z: -999 } },   // z -999 = halfLength - 0.6
      engineRef:    { default: 8 },
      engineMax:    { default: 150 },
      engineRates:  { default: '0.8 1' },        // playback rate standing / at full speed (x engineRate)
      quietStanding: { default: false },         // fade the loop out while it stands (hooves)
      hornSound:    { default: 'horn-oogah' },
      hornVolume:   { default: 0.6 },
      hornAt:       { type: 'vec3', default: { x: 0, y: 1.2, z: -999 } }, // z -999 = halfLength - 0.4
      horse:        { default: '' },             // id of the child horse entity (extra) that pulls it
      gait:         { default: 'Trot' },
      gaitCycle:    { default: 0.75 },           // s per cycle of the gait clip ...
      gaitStride:   { default: 2.0 },            // ... and m per cycle (TROT_STRIDE)
      standClip:    { default: 'Idle' }
    },

    init() {
      this.ready = false;
      this.el.object3D.visible = false;
      this.dir = Math.random() < 0.5 ? 'N' : 'S';
      this.pass = null;
      this.cam = new THREE.Vector3();
      this.honked = false;
      this.waitTime = 0;
      this.wheels = [];
      this.showNear = true;
      this.restUntil = 0;
      this.sys = this.el.sceneEl.systems.traffic;
      this.sys.register(this);
    },

    /* Build the car once the parked file has been loaded and merged. */
    build() {
      const src = this.data.source;
      const baked = src && src.components['baked-lighting'];
      const shared = baked && baked.shared && baked.shared[this.data.node];
      if (!shared) return false;
      const sharedLo = baked.shared[this.data.node + '_lo'];

      const copy = (parts, parent) => {
        for (const p of parts) {
          const m = p.mesh.clone();        // shares geometry and material
          m.matrixAutoUpdate = false;
          m.matrix.copy(p.matrix);
          m.visible = true;                // (the parked one's may be hidden by distance)
          parent.add(m);
        }
      };
      const undo = (e) => {                // undoes where the parked one stands
        const g = new THREE.Group();
        g.matrixAutoUpdate = false;
        g.matrix.copy(e.nodeMatrix).invert();
        return g;
      };

      this.tilt = new THREE.Group();     // road crown lean
      this.body = new THREE.Group();     // bounce / sway
      this.nearG = undo(shared);
      copy(shared.parts, this.nearG);
      this.body.add(this.nearG);
      if (sharedLo) {
        this.loG = undo(sharedLo);
        copy(sharedLo.parts, this.loG);
        this.loG.visible = false;
        this.body.add(this.loG);
      }
      this.tilt.add(this.body);

      // Wheel pairs: a group on the axle (node frame) that turns about x; inside it the
      // parts are moved back so the axle sits at the group's origin.
      this.wheelG = new THREE.Group();
      for (const [name, w] of Object.entries(shared.wheels || {})) {
        const axle = new THREE.Group();
        axle.position.copy(w.pivot);
        const inner = undo(shared);
        inner.matrix.premultiply(new THREE.Matrix4().makeTranslation(-w.pivot.x, -w.pivot.y, -w.pivot.z));
        copy(w.parts, inner);
        axle.add(inner);
        this.wheelG.add(axle);
        // Rolling radius: the builder's tyre radius (Ford 0.381, Dodge 0.42), or per pair
        // (wheelRadii "front rear", the buggy's 0.49 / 0.535).
        const radii = this.data.wheelRadii.trim().split(/\s+/).map(Number);
        let R = this.data.wheelRadius;
        if (radii.length === 2 && radii.every((x) => x > 0)) R = /-r$/.test(name) ? radii[1] : radii[0];
        this.wheels.push({ name, axle, R });
      }
      this.tilt.add(this.wheelG);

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
          new THREE.PlaneGeometry(this.data.shadowWidth, this.data.shadowLength),
          new THREE.MeshBasicMaterial({
            color: 0x000000, alphaMap: new THREE.CanvasTexture(cv), transparent: true,
            opacity: 0.6, depthWrite: false
          })
        );
        shadow.rotation.x = -Math.PI / 2;
        shadow.position.set(0, 0.025, this.data.centre);
        shadow.renderOrder = 1;
        this.tilt.add(shadow);
        this.shadow = shadow;
      }
      this.el.setObject3D('car', this.tilt);
      this.adoptRiders();
      this.ready = true;
      console.info(`passing-car ${this.el.id}: ready (${shared.parts.length} part(s) + ` +
        `${this.wheels.length} wheel pair(s) shared with ${src.id}` +
        (sharedLo ? `, far version ${sharedLo.parts.length} part(s))` : ', no far version)'));
      return true;
    },

    /* Child entities (riders) ride inside the body group: same frame as the car's parts.
       The horse walks on the road: it goes in the tilt group (crown lean, no body bounce). */
    adoptRiders() {
      for (const c of this.el.children) {
        if (!c.object3D) continue;
        const g = c.id && c.id === this.data.horse ? this.tilt : this.body;
        if (c.object3D.parent !== g) g.add(c.object3D);
      }
    },

    /* The horse's gait: trot at the buggy's speed (no hoof slide), stand still when stopped. */
    gaitStep(v) {
      const h = this.horseEl || (this.horseEl = this.data.horse && document.getElementById(this.data.horse));
      const ex = h && h.components.extra;
      if (!ex || !ex.ready) return;
      const d = this.data;
      const trotting = ex.current === d.gait ? v > 0.25 : v > 0.4;
      if (trotting) ex.drive(d.gait, v * d.gaitCycle / d.gaitStride, 0.4);
      else ex.drive(d.standClip, 1, 0.4);
    },

    /* Where the rig's front / back are along the route (s of its origin + centre +- halfLength). */
    front() { return this.pass.s + this.data.centre + this.data.halfLength; },
    back() { return this.pass.s + this.data.centre - this.data.halfLength; },

    startPass(s0) {
      const r = buildRoute(this.dir);
      this.pass = { pts: r.pts, cum: r.cum, len: r.len, s: s0 || 0, v: this.data.speed, t: 0 };
      this.standing = false;
      this.honked = false;
      this.waitTime = 0;
      this.adoptRiders();
      // Riders with data-chance come along on that share of the passes.
      for (const c of this.el.children) {
        const ch = c.getAttribute && c.getAttribute('data-chance');
        if (ch !== null && ch !== undefined && c.object3D) c.object3D.visible = Math.random() < +ch;
      }
      this.place();
      this.startSound();
    },

    endPass() {
      this.pass = null;
      this.el.object3D.visible = false;
      this.dir = this.dir === 'N' ? 'S' : 'N';
      this.restUntil = this.sys.clock + this.data.rest;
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
      const m = this.data.centre;                    // heading along the rig's middle
      const a = this.at(p.s + m - 2.5, { x: 0, z: 0 });
      const b = this.at(p.s + m + 2.5, { x: 0, z: 0 });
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

    /* How far the car may still drive before it must stand for the visitor (Infinity =
       clear road). Walks the route ahead in 1 m steps and finds the first point that
       passes within halfWidth + CLEAR of the visitor. */
    roomForVisitor() {
      const p = this.pass, pt = { x: 0, z: 0 }, r = this.data.halfWidth + CLEAR, hl = this.data.halfLength;
      const cx = this.cam.x, cz = this.cam.z, mid = p.s + this.data.centre;
      const o = this.el.object3D.position;
      if (Math.abs(cx - o.x) > LOOK + 10 || Math.abs(cz - o.z) > LOOK + 10) return Infinity;
      for (let d = -hl; d <= LOOK; d += 1) {
        this.at(mid + d, pt);
        if (Math.hypot(pt.x - cx, pt.z - cz) < r) return d - hl - this.data.stopGap;
      }
      return Infinity;
    },

    /* Room behind the vehicle ahead in this lane (Infinity = none). */
    roomForLeader() {
      const lead = this.sys.ahead(this);
      if (!lead) return Infinity;
      return lead.back() - this.front() - FOLLOW;
    },

    /* ---------- sound (shared audio of js/ambience.js) ---------- */

    audio() {
      const amb = this.el.sceneEl.components['street-ambience'];
      const d = this.data;
      if (!amb || !amb.audioReady() || !amb.buffers || !amb.buffers[d.engineSound]) return null;
      this.amb = amb;
      if (!this.engine) {
        this.engine = amb.makeVoice(this.el.object3D);
        this.horn = amb.makeVoice(this.el.object3D);
        [this.engine, this.horn].forEach((a) => {
          a.setDistanceModel('inverse');
          a.setRefDistance(d.engineRef);
          a.setMaxDistance(d.engineMax);
          a.setRolloffFactor(1);
        });
        // The engine is at the front (the hooves: at the horse); the horn by the driver
        // (the snort: at the horse's head).
        const e = d.engineAt, h = d.hornAt;
        this.engine.position.set(e.x, e.y, e.z === -999 ? d.halfLength - 0.6 : e.z);
        this.horn.position.set(h.x, h.y, h.z === -999 ? d.halfLength - 0.4 : h.z);
        this.horn.setPlaybackRate(d.hornRate);
      }
      return amb;
    },

    startSound() {
      const amb = this.audio();
      if (!amb || this.engine.isPlaying) return;
      this.engine.setBuffer(amb.buffers[this.data.engineSound]);
      this.engine.setLoop(true);
      this.engine.gain.gain.value = 0;
      this.engine.play();
      amb.snapPanner(this.engine);
      amb.fade(this.engine, this.data.volume, 2);
      this.standing = false;
    },

    honk() {
      const amb = this.audio();
      if (amb && this.data.hornSound) amb.shot(this.horn, this.data.hornSound, this.data.hornVolume);
    },

    /* ---------- every frame ---------- */

    tick(time, dtMs) {
      if (!this.ready && !this.build()) return;
      if (!this.pass) return;
      const dt = Math.min(dtMs / 1000, 0.1);
      const p = this.pass;
      p.t += dt;
      const camera = this.el.sceneEl.camera;
      if (camera) camera.getWorldPosition(this.cam);

      // Speed: cruise, or brake so as to stand short of a visitor in the lane or of the car ahead.
      const roomV = this.roomForVisitor();
      const roomL = this.roomForLeader();
      const room = Math.min(roomV, roomL);
      let target = this.data.speed;
      const { accel, decel } = this.data;
      if (room !== Infinity) target = room <= 0 ? 0 : Math.min(target, Math.sqrt(2 * decel * room));
      if (target < p.v) p.v = Math.max(target, p.v - decel * 2.5 * dt);   // brake firmly if needed
      else p.v = Math.min(target, p.v + accel * dt);
      if (room !== Infinity && room <= 0.5) p.v = 0;

      // Waiting for the visitor (not for a car ahead): one honk after a moment, another after a long wait.
      if (p.v < 0.05 && roomV <= roomL) {
        this.waitTime += dt;
        if ((!this.honked && this.waitTime > 1.5) || this.waitTime > 20) {
          this.honk();
          this.honked = true;
          if (this.waitTime > 20) this.waitTime = 1.5;
        }
      } else if (p.v > Math.min(2, 0.6 * this.data.speed)) {
        this.honked = false;
        this.waitTime = 0;
      }

      let step = p.v * dt;
      if (roomL !== Infinity) step = Math.min(step, Math.max(0, roomL + FOLLOW - 2));   // never into the car ahead
      p.s += step;
      if (p.s >= p.len) { this.endPass(); return; }
      this.place();

      // Wheels: rolling without slipping, forward = +z, so the angle about x grows by v / R.
      for (const w of this.wheels) w.axle.rotation.x = (w.axle.rotation.x + step / w.R) % (2 * Math.PI);

      // Bounce and sway (a running Model T shakes, even standing; a buggy does not).
      const run = this.data.speed > 0 ? p.v / this.data.speed : 0;   // speed 0: no NaN
      this.body.position.y = 0.006 * this.data.shake * Math.sin(p.t * 21) +
        0.01 * run * Math.sin(p.t * 7.3) * Math.sin(p.t * 2.1);
      if (this.data.horse) this.gaitStep(p.v);
      this.body.rotation.z = 0.006 * run * Math.sin(p.t * 3.7);
      this.body.rotation.x = 0.003 * Math.sin(p.t * 5.1);

      // Not drawn when far away (hazy anyway); far version beyond lodFar, full inside lodNear.
      const o = this.el.object3D.position;
      const dist = Math.hypot(o.x - this.cam.x, o.z - this.cam.z);
      const far = dist > this.data.drawDistance;
      if (this.el.object3D.visible === far) this.el.object3D.visible = !far;
      if (this.loG) {
        const near = this.showNear ? dist <= this.data.lodFar : dist < this.data.lodNear;
        if (near !== this.showNear) {
          this.showNear = near;
          this.nearG.visible = this.wheelG.visible = near;
          this.loG.visible = !near;
        }
      }

      // Engine: start it if the sound came on mid-pass; lower revs while standing. Hooves
      // (quietStanding) fade out over 0.6 s when it stops and back in when it moves on.
      if (!this.engine || !this.engine.isPlaying) this.startSound();
      if (this.engine && this.engine.isPlaying) {
        const [r0, r1] = this.data.engineRates.trim().split(/\s+/).map(Number);
        this.engine.setPlaybackRate((r0 + (r1 - r0) * run) * this.data.engineRate);
        if (this.data.quietStanding) {
          const standing = p.v < 0.3;
          if (standing !== this.standing) {
            this.standing = standing;
            this.amb.fade(this.engine, standing ? 0 : this.data.volume, standing ? 0.6 : 1.0);
          }
        }
      }
    },

    remove() {
      this.sys.unregister(this);
      this.el.removeObject3D('car');
      if (this.shadow) { this.shadow.geometry.dispose(); this.shadow.material.alphaMap.dispose(); this.shadow.material.dispose(); }
      [this.engine, this.horn].forEach((a) => { if (a && a.isPlaying) a.stop(); });
    }
  });
})();
