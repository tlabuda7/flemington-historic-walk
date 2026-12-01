/*
 * video_capture.js - offline, deterministic frame capture for the video tour (docs/VIDEO-TOUR.md).
 *
 * 1. python -m http.server 8010 (the walk) and python -I tools/frame_receiver.py (port 8011).
 * 2. Open http://localhost:8010, wait for "Ready.", click Start.
 * 3. Paste this file into the console (F12), then:
 *      await VT.setup();                 // stops the live render loop, 1280x720, fov 60
 *      VT.run(1, 11);   // renders in the background; check VT.status until state is 'done'
 *      VT.still('01-start-north', x, z, yaw, pitch)   // 1920x1080 still (no UI)
 *    Reload the page to get the normal walk back.
 *
 * Every frame advances scene time by exactly 1/30 s: all systems and components tick with that dt
 * (people's animation mixers, the sweeper, near-only / LOD, the passing car), then the camera is
 * placed from media/video-tour/frames/poses.json (made by tools/make_video_tour.py path), the
 * scene is rendered and the canvas is posted as JPEG to the receiver. Run the shots in order in
 * one page session so the people animate continuously across shot boundaries. The passing Model T's
 * own random passes are switched off; one southbound pass is started so that it passes the camera
 * at poses.json car.pass_frame.
 */
window.VT = (() => {
  const S = document.querySelector('a-scene');
  const R = S.renderer;
  const rig = document.querySelector('#rig').object3D;
  const camEl = document.querySelector('#camera');
  const lc = camEl.components['look-controls'];
  const car = document.querySelector('#passing-car').components['passing-car'];
  const RX = 'http://127.0.0.1:8011/';
  const DEG = Math.PI / 180;
  const DT = 1000 / 30;
  const V = { S, R, frame: -1 };

  V.size = (w, h) => {
    R.setPixelRatio(1);
    R.setSize(w, h, false);
    S.camera.aspect = w / h;
    S.camera.updateProjectionMatrix();
  };
  V.pose = (x, z, yaw, pitch) => {
    rig.position.set(x, 0.15, z);
    lc.yawObject.rotation.y = yaw * DEG;
    lc.pitchObject.rotation.x = pitch * DEG;
  };
  V.step = () => {
    S.time += DT;
    S.delta = DT;
    S.tick(S.time, DT);
    R.render(S.object3D, S.camera);
    S.tock(S.time, DT, S.camera);
  };
  V.grab = (q = 0.92) => new Promise((res) => R.domElement.toBlob(res, 'image/jpeg', q));
  V.post = (path, blob) => fetch(RX + '?path=' + encodeURIComponent(path), { method: 'POST', body: blob })
    .then((r) => { if (!r.ok) throw new Error('receiver ' + r.status); });

  V.setup = async () => {
    document.querySelectorAll('#start-screen,#help,#help-btn,#about,#minimap-box,.a-enter-vr,.a-orientation-modal')
      .forEach((e) => { e.style.display = 'none'; });
    R.setAnimationLoop(null);              // A-Frame's own loop stops; we drive it below
    camEl.setAttribute('camera', 'fov', 60);
    V.size(1280, 720);
    V.data = await (await fetch('media/video-tour/frames/poses.json?' + Date.now())).json();
    car.nextStart = Infinity;              // no random passes
    if (car.pass) car.endPass();
    car.nextStart = Infinity;
    const p0 = V.data.poses[0];
    V.pose(p0[0], p0[1], p0[2], p0[3]);
    for (let i = 0; i < 90; i++) V.step();  // 3 s warm-up: LOD, near-only, mixers settle
    V.frame = -1;
    return V.data.frames + ' frames';
  };

  // Start the southbound pass so that the car is level with the camera at pass_frame.
  V.cueCar = (frame) => {
    const c = V.data.car;
    const lead = 20 * 30;                  // start it 20 s ahead
    if (frame !== c.pass_frame - lead) return;
    car.dir = c.dir;
    car.startPass();
    const zc = V.data.poses[c.pass_frame][1];
    const pt = { x: 0, z: 0 };
    let lo = 0, hi = car.pass.len;
    for (let k = 0; k < 60; k++) {          // s where the route reaches the camera's z
      const mid = (lo + hi) / 2;
      car.at(mid, pt);
      if (c.dir === 'S' ? pt.z < zc : pt.z > zc) lo = mid; else hi = mid;
    }
    car.pass.s = Math.max(0, lo - car.data.speed * (lead / 30));
    car.place();
    console.info('VT: car pass started at frame ' + frame + ', s = ' + car.pass.s.toFixed(1));
  };

  // Draw frame i and read it at once (toDataURL is synchronous: no waiting on a throttled
  // background tab); returns one batch line "path<TAB>data URL".
  V.render = (i, shotN) => {
    const p = V.data.poses[i];
    V.cueCar(i);
    V.pose(p[0], p[1], p[2], p[3]);
    V.step();
    V.frame = i;
    const url = R.domElement.toDataURL('image/jpeg', 0.92);
    return 'video-tour/frames/' + String(shotN).padStart(2, '0') + '/' + String(i).padStart(6, '0') + '.jpg\t' + url;
  };
  V.batch = (lines) => fetch(RX + '?batch=1', { method: 'POST', body: lines.join(String.fromCharCode(10)) })
    .then((r) => { if (!r.ok) throw new Error('receiver ' + r.status); return r.text(); });

  // Render shots a..b (inclusive) in the background; progress in VT.status.
  // Frames must be rendered in order within one page session.
  V.run = (a, b = a) => {
    V.status = { a, b, done: 0, state: 'running', t0: performance.now() };
    V.job = (async () => {
      let lines = [];
      const pending = [];
      for (const sh of V.data.shots.filter((s) => s.n >= a && s.n <= b)) {
        for (let i = sh.frames[0]; i < sh.frames[1]; i++) {
          if (i <= V.frame) continue;                  // already rendered this session
          // frames before this shot that were never run: advance the simulation without rendering
          while (V.frame < i - 1) {
            const q = V.data.poses[V.frame + 1];
            V.cueCar(V.frame + 1); V.pose(q[0], q[1], q[2], q[3]); V.step(); V.frame++;
          }
          lines.push(V.render(i, sh.n));
          V.status.done++;
          V.status.frame = i;
          if (lines.length >= 45) {
            pending.push(V.batch(lines));
            lines = [];
            if (pending.length >= 2) await pending.shift();
          }
        }
      }
      if (lines.length) pending.push(V.batch(lines));
      await Promise.all(pending);
      V.status.state = 'done';
      V.status.secs = ((performance.now() - V.status.t0) / 1000).toFixed(1);
    })().catch((e) => { V.status.state = 'error: ' + e.message; });
    return V.status;
  };

  // A 1920x1080 still from any pose (scene time advances a few frames so people keep moving).
  V.still = async (name, x, z, yaw, pitch, fov = 60, steps = 2) => {
    V.size(1920, 1080);
    camEl.setAttribute('camera', 'fov', fov);
    V.pose(x, z, yaw, pitch);
    for (let i = 0; i < steps; i++) V.step();
    await V.batch(['screenshots/' + name + '.jpg\t' + R.domElement.toDataURL('image/jpeg', 0.93)]);
    camEl.setAttribute('camera', 'fov', 60);
    V.size(1280, 720);
    return name;
  };
  return V;
})();
