// The season on a pitch: a column of cubes per match, goals scored above the grass and goals
// conceded hanging from its edge. The chosen match opens up to show who scored and assisted.
import * as THREE from "./vendor/three.module.min.js";
import { detail, letters } from "./model.js";
import { el } from "./charts.js";

const HOME = "#ffe45c", AWAY = "#04e6ff", HOME_DARK = "#b89a1c", AWAY_DARK = "#067084", NIGHT = "#26002b";
const STEP = 1.3, CUBE = 0.92, BRICK = 3.1, DEPTH = 11, FEWEST = 10;
const FACE = 4;                       // the side of a cube that looks at the camera
const still = matchMedia("(prefers-reduced-motion: reduce)");
const ease = (t) => 1 - (1 - t) ** 3;
const clamp = (x, low, high) => Math.min(high, Math.max(low, x));

function grass(length) {
  const canvas = el("canvas");
  canvas.width = 2048;
  canvas.height = Math.round((2048 * DEPTH) / length);
  const g = canvas.getContext("2d"), { width, height } = canvas;
  const unit = width / length, middle = height / 2, edge = 0.35 * unit;
  const stripes = Math.round(length / STEP);
  for (let i = 0; i < stripes; i++) {
    g.fillStyle = i % 2 ? "#009a4a" : "#00a551";
    g.fillRect((i * width) / stripes, 0, width / stripes + 1, height);
  }
  g.strokeStyle = "#ffffffd0";
  g.lineWidth = 0.075 * unit;
  const box = (x, y, w, h) => g.strokeRect(x, y, w, h);
  const arc = (x, radius, from, to) => { g.beginPath(); g.arc(x, middle, radius, from, to); g.stroke(); };
  box(edge, edge, width - 2 * edge, height - 2 * edge);
  g.beginPath(); g.moveTo(width / 2, edge); g.lineTo(width / 2, height - edge); g.stroke();
  arc(width / 2, 1.6 * unit, 0, 7);
  for (const right of [false, true]) {
    const x = (w) => (right ? width - edge - w : edge);
    box(x(3 * unit), middle - 3.2 * unit, 3 * unit, 6.4 * unit);
    box(x(1.1 * unit), middle - 1.6 * unit, 1.1 * unit, 3.2 * unit);
    if (right) arc(width - edge - 2.1 * unit, 1.6 * unit, Math.PI - 0.97, Math.PI + 0.97);
    else arc(edge + 2.1 * unit, 1.6 * unit, -0.97, 0.97);
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 8;
  return texture;
}

/**
 * Draws in `container` and calls `onpick(index)` when a match is tapped, `onzoom(near)` when the
 * view opens or closes. `slots` is the most matches any club has. Throws without WebGL.
 */
export function createScene(container, { slots, onpick, onzoom }) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const tags = el("div", { id: "tags", "aria-hidden": "true" });
  container.replaceChildren(renderer.domElement, tags);

  const length = Math.max(slots, FEWEST) * STEP + 2.4;
  const world = new THREE.Scene(), camera = new THREE.PerspectiveCamera(30, 1, 0.1, 2000);
  world.add(new THREE.HemisphereLight("#ffffff", "#7a3f86", 1.5));
  const sun = new THREE.DirectionalLight("#fff", 2.4);
  sun.position.set(-9, 17, 13);
  sun.castShadow = true;
  const reach = length / 2 + 4;
  Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: 14, bottom: -14, near: -reach, far: 60 });
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.normalBias = 0.03;
  world.add(sun);

  const add = (geometry, material, x, y, z) => {
    const mesh = new THREE.Mesh(geometry, material);
    mesh.position.set(x, y, z);
    world.add(mesh);
    return mesh;
  };
  const earth = new THREE.MeshStandardMaterial({ color: "#5b2f21" });
  const top = new THREE.MeshStandardMaterial({ map: grass(length), roughness: 0.95 });
  add(new THREE.BoxGeometry(length, 0.3, DEPTH), [earth, earth, top, earth, earth, earth], 0, -0.15, -DEPTH / 2)
    .receiveShadow = true;
  const white = new THREE.MeshStandardMaterial({ color: "#fff" });
  const post = (w, h, d, x, y, z) => { add(new THREE.BoxGeometry(w, h, d), white, x, y, z).castShadow = true; };
  for (const x of [0.36 - length / 2, length / 2 - 0.36]) {
    post(0.09, 1.3, 0.09, x, 0.65, -DEPTH / 2 - 1.3);
    post(0.09, 1.3, 0.09, x, 0.65, -DEPTH / 2 + 1.3);
    post(0.09, 0.09, 2.69, x, 1.3, -DEPTH / 2);
  }
  const ring = add(new THREE.PlaneGeometry(STEP, DEPTH - 0.4), new THREE.MeshBasicMaterial(
    { color: "#fff", transparent: true, opacity: 0.26, depthWrite: false }), 0, 0, 0);
  ring.rotation.x = -Math.PI / 2;

  const cube = new THREE.BoxGeometry(CUBE, 0.93, CUBE), tile = new THREE.BoxGeometry(CUBE, 0.08, CUBE);
  const target = new THREE.BoxGeometry(STEP, 1, 1.6), unseen = new THREE.MeshBasicMaterial({ visible: false });
  const light = (color, glow) => new THREE.MeshStandardMaterial(
    { color, emissive: color, emissiveIntensity: glow, roughness: 0.45 });
  const body = { true: light(HOME, 0.16), false: light(AWAY, 0.16) };
  const lit = { true: light(HOME, 0.55), false: light(AWAY, 0.55) };
  const dark = {
    true: new THREE.MeshStandardMaterial({ color: HOME_DARK, roughness: 0.6 }),
    false: new THREE.MeshStandardMaterial({ color: AWAY_DARK, roughness: 0.6 }),
  };

  // The writing on the front of a cube: three letters, or the scorer and the assist.
  const faces = new Map();
  function face(goal, home, below, open) {
    const lines = open ? [goal.player, detail(goal)] : [letters(goal.player)];
    const key = [home, below, open, ...lines].join("|");
    if (faces.has(key)) return faces.get(key);
    const canvas = el("canvas"), g = canvas.getContext("2d");
    canvas.width = open ? 960 : 160;
    canvas.height = open ? 288 : 160;
    g.fillStyle = home ? (below ? HOME_DARK : HOME) : below ? AWAY_DARK : AWAY;
    g.fillRect(0, 0, canvas.width, canvas.height);
    g.fillStyle = below && !home ? "#fff" : NIGHT;
    g.textAlign = "center";
    g.textBaseline = "middle";
    const write = (text, y, size, weight) => {
      do g.font = `${weight} ${size}px "Barlow Semi Condensed", sans-serif`;
      while (g.measureText(text).width > canvas.width * 0.93 && (size -= 4) > 30);
      g.fillText(text, canvas.width / 2, y);
    };
    if (!open) write(lines[0], 84, 78, 700);
    else if (!lines[1]) write(lines[0], 150, 136, 700);
    else { write(lines[0], 104, 136, 700); write(lines[1], 214, 90, 600); }
    const map = new THREE.CanvasTexture(canvas);
    map.colorSpace = THREE.SRGBColorSpace;
    map.anisotropy = 8;
    const material = new THREE.MeshStandardMaterial(
      { map, emissive: "#fff", emissiveMap: map, emissiveIntensity: 0.3, roughness: 0.6 });
    faces.set(key, material);
    return material;
  }
  function forgetFaces() {
    for (const material of faces.values()) { material.map.dispose(); material.dispose(); }
    faces.clear();
  }

  let columns = [], chosen = 0, near = true, flat = false, highest = 1, lowest = 1, frame = 0;
  const view = { turn: 0, tilt: 0.34, fov: 30, close: 0 };
  const wide = () => container.clientWidth > 620;
  const rest = () => ({
    close: near ? 1 : 0,
    ...(flat ? { turn: 0, tilt: 0, fov: 4 } : near ? { turn: -0.3, tilt: 0.16, fov: 30 }
      : wide() ? { turn: -0.42, tilt: 0.36, fov: 30 } : { turn: -0.72, tilt: 0.44, fov: 34 }),
  });
  const opened = (i) => (near && i === chosen ? 1 : 0);

  function build(matches) {
    for (const c of columns) world.remove(c.above, c.below, c.hit);
    tags.replaceChildren();
    forgetFaces();
    highest = Math.max(1, ...matches.map((m) => m.scored.length));
    lowest = Math.max(1, ...matches.map((m) => m.conceded.length));
    columns = matches.map((match, i) => {
      const above = new THREE.Group(), below = new THREE.Group();
      match.scored.forEach((_, k) => {
        const mesh = new THREE.Mesh(cube, body[match.home]);
        mesh.position.y = k + 0.48;
        mesh.castShadow = true;
        above.add(mesh);
      });
      if (!match.scored.length) {
        const mesh = new THREE.Mesh(tile, body[match.home]);
        mesh.position.y = 0.05;
        above.add(mesh);
      }
      match.conceded.forEach((_, k) => {
        const mesh = new THREE.Mesh(cube, dark[match.home]);
        mesh.position.y = -k - 0.5;
        below.add(mesh);
      });
      above.position.z = -0.6;
      below.position.set(0, -0.3, -0.46);
      const hit = new THREE.Mesh(target, unseen);
      hit.scale.y = highest + lowest + 1.5;
      hit.position.set(0, (highest - lowest) / 2, -0.6);
      hit.userData.index = i;
      world.add(above, below, hit);
      const tag = (text, kind = "") => tags.appendChild(el("span", { class: `tag ${kind}`, text }));
      return {
        match, above, below, hit, open: opened(i), x: 0, scored: tag(match.scored.length),
        conceded: match.conceded.length ? tag(match.conceded.length) : null,
        code: tag(match.rival.short, "code"),
      };
    });
  }

  function dress() {
    columns.forEach((c, i) => {
      const on = i === chosen, open = near && on, home = c.match.home;
      const paint = (group, goals, material, below) => group.children.forEach((mesh, k) => {
        const front = goals[k] && (open || wide()) ? face(goals[k], home, below, open) : material;
        mesh.material = Array.from({ length: 6 }, (_, side) => (side === FACE ? front : material));
      });
      paint(c.above, c.match.scored, on && !near ? lit[home] : body[home], false);
      paint(c.below, c.match.conceded, dark[home], true);
      for (const tag of [c.scored, c.conceded, c.code]) tag?.classList.toggle("on", on);
    });
  }

  /** The chosen match widens and pushes the rest aside. */
  function place() {
    const widths = columns.map((c) => STEP + (BRICK + 0.5 - STEP) * c.open);
    let x = -widths.reduce((a, b) => a + b, 0) / 2;
    columns.forEach((c, i) => {
      c.x = x + widths[i] / 2;
      x += widths[i];
      c.above.position.x = c.below.position.x = c.hit.position.x = c.x;
      c.above.scale.x = c.below.scale.x = 1 + (BRICK / CUBE - 1) * c.open;
      c.hit.scale.x = widths[i] / STEP;
    });
    ring.position.set(columns[chosen].x, 0.012, -DEPTH / 2);
    ring.scale.x = widths[chosen] / STEP;
    ring.visible = view.close < 0.6;
  }

  const point = new THREE.Vector3();
  const blend = (far, close) => far + (close - far) * view.close;
  function aim(distance) {
    const c = columns[chosen], { turn, tilt } = view;
    const at = [blend(0, c.x), blend(((highest - lowest) / 2) * 0.8, (c.match.scored.length - c.match.conceded.length) / 2),
      blend(flat ? -0.5 : -DEPTH * 0.3, -0.5)];
    camera.position.set(at[0] + distance * Math.cos(tilt) * Math.sin(turn), at[1] + distance * Math.sin(tilt),
      at[2] + distance * Math.cos(tilt) * Math.cos(turn));
    camera.lookAt(...at);
    camera.near = Math.max(0.1, distance - length - 30);
    camera.far = distance + length + 50;
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
  }
  function bounds(points) {
    let left = 9, right = -9, low = 9, high = -9, ahead = true;
    for (const p of points) {
      point.set(...p).project(camera);
      ahead &&= point.z < 1;
      left = Math.min(left, point.x); right = Math.max(right, point.x);
      low = Math.min(low, point.y); high = Math.max(high, point.y);
    }
    return { fits: ahead && right - left < 1.93 && high - low < 1.93, middle: [(left + right) / 2, (low + high) / 2] };
  }
  /** As close as the camera can get without cutting anything off. */
  function fit() {
    const c = columns[chosen], points = [];
    const keep = (far, close) => points.push(far.map((v, i) => blend(v, close[i])));
    for (const side of [-1, 1]) {
      const x = (side * length) / 2, near = c.x + side * (BRICK / 2 + 0.35);
      for (const z of [0, -DEPTH]) keep([x, 0, z], [near, 0, 0]);
      keep([x, highest + 1, -0.6], [near, Math.max(c.match.scored.length, 1) + 0.8, 0]);
      keep([x, -lowest - 2.3, 0], [near, -c.match.conceded.length - 1.9, 0]);
    }
    let close = 5, far = 2500;
    for (let i = 0; i < 24; i++) {
      const distance = (close + far) / 2;
      aim(distance);
      if (bounds(points).fits) far = distance; else close = distance;
    }
    aim(far);
    const { middle } = bounds(points), { elements } = camera.projectionMatrix;
    elements[8] += middle[0];
    elements[9] += middle[1];
    camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
  }

  function draw() {
    const width = container.clientWidth, height = container.clientHeight;
    if (!width || !height || !columns.length) return;
    place();
    camera.fov = view.fov;
    camera.aspect = width / height;
    fit();
    renderer.render(world, camera);
    const put = (tag, x, y, z) => {
      point.set(x, y, z).project(camera);
      tag.style.transform = `translate(${(((point.x + 1) * width) / 2).toFixed(1)}px, ${
        (((1 - point.y) * height) / 2).toFixed(1)}px) translate(-50%, -50%)`;
      return (point.x * width) / 2;
    };
    let gap = Infinity, before;         // pixels between columns, to hide what would overlap
    columns.forEach((c, i) => {
      const x = put(c.scored, c.x, c.match.scored.length * c.above.scale.y + 0.6, -0.6);
      if (before !== undefined && i !== chosen && i - 1 !== chosen) gap = Math.min(gap, Math.abs(x - before));
      before = x;
      const fallen = c.match.conceded.length;
      if (c.conceded) put(c.conceded, c.x, -0.3 - fallen * c.below.scale.y - 0.55, 0);
      put(c.code, c.x, -lowest - 2 + (lowest - fallen + 0.5) * (i === chosen ? view.close : 0), 0);
    });
    columns.forEach((c, i) => {
      const on = i === chosen, hidden = !on && (view.close > 0.35 || gap < 12);
      c.scored.hidden = hidden || (!on && !c.match.scored.length && c.match.conceded.length > 0);
      if (c.conceded) c.conceded.hidden = hidden;
      // The chosen one is written larger, so it needs more room than the rest.
      c.code.hidden = hidden || (!on && gap < (Math.abs(i - chosen) === 1 ? 40 : 24));
    });
  }

  function animate(duration, step) {
    cancelAnimationFrame(frame);
    if (still.matches) { step(1, duration); draw(); return; }
    const start = performance.now();
    const tick = (now) => {
      const t = clamp((now - start) / duration, 0, 1);
      step(t, t * duration);
      draw();
      if (t < 1) frame = requestAnimationFrame(tick);
    };
    tick(start);
  }
  const stand = (c, height) => { c.above.scale.y = c.below.scale.y = height; };
  /** The columns rise one after the other while the camera settles. */
  function rise() {
    const goal = rest();
    Object.assign(view, goal);
    animate(1500, (t, ms) => {
      columns.forEach((c, i) => {
        const delay = (i * 880) / columns.length;
        stand(c, t === 1 ? 1 : Math.max(ease(clamp((ms - delay) / 620, 0, 1)), 0.001));
      });
      view.turn = flat ? 0 : goal.turn - 0.5 * (1 - ease(t));
    });
  }
  function move() {
    const from = { ...view }, to = rest(), open = columns.map((c) => c.open);
    columns.forEach((c) => stand(c, 1));
    dress();
    animate(850, (t) => {
      const k = ease(t);
      for (const key of Object.keys(to)) view[key] = from[key] + (to[key] - from[key]) * k;
      columns.forEach((c, i) => { c.open = open[i] + (opened(i) - open[i]) * k; });
    });
  }
  /** Ends any animation where it was going, so that dragging starts from a finished view. */
  function settle() {
    cancelAnimationFrame(frame);
    columns.forEach((c, i) => { stand(c, 1); c.open = opened(i); });
    view.close = near ? 1 : 0;
    view.fov = rest().fov;
  }
  function zoom(value) {
    near = value;
    move();
    onzoom(near);
  }

  let drag = null;
  container.addEventListener("pointerdown", (e) => {
    if (e.button || !e.isPrimary) return;
    drag = { x: e.clientX, y: e.clientY, turn: view.turn, tilt: view.tilt, moved: false };
    if (e.pointerType === "mouse") container.setPointerCapture(e.pointerId);
  });
  container.addEventListener("pointermove", (e) => {
    if (!drag || !e.isPrimary) return;
    const x = e.clientX - drag.x, y = e.clientY - drag.y;
    if (!drag.moved) {
      if (Math.hypot(x, y) < 6) return;
      drag.moved = true;
      if (!flat) settle();
    }
    if (flat) return;
    view.turn = clamp(drag.turn - x * 0.006, -1.05, 1.05);
    if (e.pointerType === "mouse") view.tilt = clamp(drag.tilt + y * 0.004, 0.08, 0.85);
    draw();
  });
  container.addEventListener("pointercancel", () => { drag = null; });
  const ray = new THREE.Raycaster();
  container.addEventListener("pointerup", (e) => {
    const tapped = drag && !drag.moved;
    drag = null;
    if (!tapped || !columns.length) return;
    const box = container.getBoundingClientRect();
    ray.setFromCamera(new THREE.Vector2(((e.clientX - box.left) / box.width) * 2 - 1,
      1 - ((e.clientY - box.top) / box.height) * 2), camera);
    const [hit] = ray.intersectObjects(columns.map((c) => c.hit));
    if (!hit) { if (near) zoom(false); return; }
    const { index } = hit.object.userData;
    if (near && index === chosen) zoom(false);
    else { near = true; onzoom(near); onpick(index); }
  });

  let was = null;
  new ResizeObserver(() => {
    const width = container.clientWidth, height = container.clientHeight;
    if (!width || !height) return;
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    renderer.setSize(width, height, false);
    if (was !== wide()) {
      const first = was === null;       // the columns are rising then; leave them alone
      was = wide();
      if (columns.length && !first) { settle(); Object.assign(view, rest()); dress(); }
    }
    draw();
  }).observe(container);
  // Letters drawn before the font arrived would keep the wrong one.
  document.fonts?.load('700 40px "Barlow Semi Condensed"').then(() => { forgetFaces(); dress(); draw(); });

  return {
    show(matches, index) { chosen = index; build(matches); dress(); rise(); },
    pick(index) { chosen = index; move(); },
    zoom,
    flatten(value) { flat = value; move(); },
  };
}
