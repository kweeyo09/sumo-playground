
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import * as SparkLib from "@sparkjsdev/spark";

const SCEN = [
  ["B0_today", "Today: unsignalised zebra", "Drivers don't yield (94% didn't stop here, Jan 2022). 60 km/h."],
  ["S1_fixed", "Fixed-time signal, no sensors", "120 s cycle. Long waits push people to cross on red."],
  ["S2_smart", "Sensor-actuated smart crossing", "Pedestrian detectors plus lane loops; switches on a gap, max wait 30 s."],
  ["S3_table", "Raised table + 30 km/h zone", "No signal; traffic is slowed 60 m either side."],
  ["S4_smart_table", "Smart crossing + raised table", "Sensors and speed management combined."],
];
const TYPE = { m:{L:2.2,W:0.8,H:1.3,c:0xffb400}, c:{L:4.6,W:1.8,H:1.5,c:0xdcdce6},
               t:{L:4.7,W:1.8,H:1.5,c:0xff5a8c}, b:{L:11.5,W:2.5,H:3.1,c:0x3c8cff} };
window.SIMDATA = window.SIMDATA || {};

// ---------- renderer / scene ----------
const canvas = document.getElementById("c");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x0b0e14);
scene.fog = new THREE.Fog(0x0b0e14, 180, 420);
const camera = new THREE.PerspectiveCamera(50, innerWidth / innerHeight, 0.1, 2000);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xcfe3ff, 0x1a1d24, 1.1));
const sun = new THREE.DirectionalLight(0xffffff, 1.4);
sun.position.set(-80, 120, 60); sun.castShadow = true;
sun.shadow.camera.left = -120; sun.shadow.camera.right = 120; sun.shadow.camera.top = 60; sun.shadow.camera.bottom = -60;
sun.shadow.mapSize.set(2048, 2048);
scene.add(sun);

// SUMO (x,y) -> three (x - 300, 0, -y)
const X = x => x - 300, Z = y => -y;

// ---------- static road model ----------
const road = new THREE.Group(); scene.add(road);
const mat = c => new THREE.MeshStandardMaterial({ color: c, roughness: .9 });
function box(w, h, d, c, x, y, z, parent = road) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat(c));
  m.position.set(x, y, z); m.receiveShadow = true; parent.add(m); return m;
}
box(600, 0.1, 19.2, 0x2a2d33, 0, -0.05, 0);                 // carriageway (6 x 3.2 m)
box(600, 0.25, 3.0, 0x5d6068, 0, 0.12, 11.1);               // sidewalks
box(600, 0.25, 3.0, 0x5d6068, 0, 0.12, -11.1);
box(600, 0.02, 0.25, 0xffc53d, 0, 0.01, 0);                 // centre line
for (const zl of [-3.2, -6.4, 3.2, 6.4])                    // lane dashes
  for (let x = -300; x < 300; x += 12) box(3, 0.02, 0.15, 0xdddddd, x + 1.5, 0.01, zl);
const ground = new THREE.Mesh(new THREE.PlaneGeometry(1200, 600), mat(0x111419));
ground.rotation.x = -Math.PI / 2; ground.position.y = -0.12; road.add(ground);
// zebra stripes across the 19.2 m crossing
const zebra = new THREE.Group(); road.add(zebra);
for (let z = -9.1; z <= 9.1; z += 1.2) box(4, 0.03, 0.6, 0xf2f2f2, 0, 0.02, z, zebra);
// raised table (S3/S4): visual hump + 30 km/h roundels
const table = new THREE.Group(); scene.add(table);
box(10, 0.12, 19.2, 0x8a5a3c, 0, 0.06, 0, table);
for (const [x, z] of [[-60, 4.8], [60, -4.8]]) {
  const ring = new THREE.Mesh(new THREE.RingGeometry(1.2, 1.6, 40), new THREE.MeshBasicMaterial({ color: 0xff4d4f }));
  ring.rotation.x = -Math.PI / 2; ring.position.set(x, 0.03, z); table.add(ring);
  const sp = makeLabel("30", "#ffffff", 64); sp.position.set(x, 0.2, z); sp.scale.set(2.2, 1.1, 1); table.add(sp);
}
// signal poles
const signals = new THREE.Group(); scene.add(signals);
function signalHead(x, z, ped) {
  const g = new THREE.Group(); g.position.set(x, 0, z);
  box(0.15, 4.2, 0.15, 0x444a55, 0, 2.1, 0, g);
  const lamps = [];
  const cols = ped ? [0xff4d4f, 0x3ee07a] : [0xff4d4f, 0xffc53d, 0x3ee07a];
  cols.forEach((c, i) => {
    const m = new THREE.Mesh(new THREE.SphereGeometry(0.18, 16, 12), new THREE.MeshStandardMaterial({ color: 0x222222, emissive: 0x000000 }));
    m.position.set(0, 4.0 - i * 0.42, 0); m.userData.on = c; g.add(m); lamps.push(m);
  });
  signals.add(g); return lamps;
}
const vehHeads = [signalHead(-6, -10.2, false), signalHead(6, 10.2, false)];
const pedHeads = [signalHead(2.5, -12.4, true), signalHead(-2.5, 12.4, true)];
// sensors: induction loops (x=260 EB lanes y=-8,-4.8,-1.6 ; x=340 WB lanes y=8,4.8,1.6)
const sensors = new THREE.Group(); scene.add(sensors);
const loopMeshes = [];
for (const [x, y] of [[260,-8],[260,-4.8],[260,-1.6],[340,8],[340,4.8],[340,1.6]]) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(1.6, 2.2), new THREE.MeshBasicMaterial({ color: 0x4da3ff, transparent: true, opacity: .25 }));
  m.rotation.x = -Math.PI / 2; m.position.set(X(x), 0.04, Z(y)); sensors.add(m); loopMeshes.push(m);
}
// pedestrian detection zones (25 m of sidewalk before each kerb) + sensor cones on poles
const pedZones = [];
for (const [x0, x1, y] of [[272, 297, -11.1], [303, 328, 11.1]]) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0, 3), new THREE.MeshBasicMaterial({ color: 0x3ee07a, transparent: true, opacity: .12 }));
  m.rotation.x = -Math.PI / 2; m.position.set(X((x0 + x1) / 2), 0.27, Z(y)); sensors.add(m); pedZones.push(m);
}
const cones = [];
for (const [x, z, rot] of [[1.2, 12.6, 1], [-1.2, -12.6, -1]]) {
  box(0.12, 5, 0.12, 0x6b7385, x, 2.5, z, sensors);
  const cone = new THREE.Mesh(new THREE.ConeGeometry(6, 5, 32, 1, true),
    new THREE.MeshBasicMaterial({ color: 0x3ee07a, transparent: true, opacity: .07, side: THREE.DoubleSide, depthWrite: false }));
  cone.position.set(x, 2.5, z); sensors.add(cone); cones.push(cone);
  const cam = box(0.5, 0.3, 0.3, 0x9aa4b8, x, 5, z, sensors);
}
function makeLabel(text, color = "#fff", px = 48) {
  const cv = document.createElement("canvas"); cv.width = 256; cv.height = 128;
  const cx = cv.getContext("2d"); cx.fillStyle = color; cx.font = `700 ${px}px Inter, sans-serif`;
  cx.textAlign = "center"; cx.textBaseline = "middle"; cx.fillText(text, 128, 64);
  const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(cv), depthWrite: false }));
  return sp;
}
const callLabel = makeLabel("PED CALL", "#3ee07a", 40); callLabel.position.set(0, 9, 0); callLabel.scale.set(5, 2.5, 1); scene.add(callLabel);

// ---------- dynamic agents (instanced) ----------
const MAXV = 600, MAXP = 300, dummy = new THREE.Object3D();
const vInst = {};
for (const [k, t] of Object.entries(TYPE)) {
  const g = new THREE.BoxGeometry(t.L, t.H, t.W); g.translate(0, t.H / 2, 0);
  const m = new THREE.InstancedMesh(g, new THREE.MeshStandardMaterial({ color: t.c, roughness: .5, metalness: .1 }), MAXV);
  m.castShadow = true; m.count = 0; scene.add(m); vInst[k] = m;
}
const pGeom = new THREE.CapsuleGeometry(0.25, 1.2, 4, 8); pGeom.translate(0, 0.85, 0);
const pInst = new THREE.InstancedMesh(pGeom, new THREE.MeshStandardMaterial({ color: 0xffffff }), MAXP);
pInst.castShadow = true; pInst.count = 0; scene.add(pInst);
const cG = new THREE.Color(0x3ee07a), cY = new THREE.Color(0xffc53d), cR = new THREE.Color(0xff4d4f);
for (let i = 0; i < MAXP; i++) pInst.setColorAt(i, cG);

// ---------- data / playback ----------
let cur = null, data = null, frames = [], idx = [], playing = true, speed = 1, simT = 0, violSeen = new Set();
const lastLoopOn = Array(6).fill(-99);
function loadScenario(id) {
  cur = id; document.querySelectorAll("#scen button").forEach(b => b.classList.toggle("on", b.dataset.id === id));
  const done = () => {
    data = SIMDATA[id]; frames = data.frames;
    idx = frames.map(f => { const mv = new Map(), mp = new Map(); f.v.forEach(r => mv.set(r[0], r)); f.p.forEach(r => mp.set(r[0], r)); return { mv, mp }; });
    simT = 0; violSeen = new Set(); document.getElementById("seek").max = frames.length * data.dt - 1;
    const sig = id.startsWith("S1") || id.startsWith("S2") || id.startsWith("S4");
    signals.visible = sig; sensors.visible = id === "S2_smart" || id === "S4_smart_table";
    table.visible = id === "S3_table" || id === "S4_smart_table";
    document.getElementById("s_mode").textContent = !sig ? "none (zebra)" : sensors.visible ? "sensor-actuated" : "fixed-time 120 s";
    renderKPI(); document.getElementById("loading").classList.add("hide");
  };
  if (SIMDATA[id]) return done();
  document.getElementById("loading").classList.remove("hide");
  const s = document.createElement("script"); s.src = `data/${id}.js`; s.onload = done;
  s.onerror = () => { document.getElementById("loading").textContent = `Could not load data/${id}.js`; };
  document.body.appendChild(s);
}
const scenDiv = document.getElementById("scen");
SCEN.forEach(([id, t, d]) => {
  const b = document.createElement("button"); b.dataset.id = id; b.innerHTML = `<b>${t}</b><span>${d}</span>`;
  b.onclick = () => loadScenario(id); scenDiv.appendChild(b);
});
const loopsDiv = document.getElementById("loops");
for (let i = 0; i < 6; i++) { const l = document.createElement("span"); l.className = "lamp"; loopsDiv.appendChild(l); }

function renderKPI() {
  const K = window.KPI || {};
  const cols = [["ped_wait_mean_s", "Ped wait s"], ["red_light_crossers_pct", "% on red"], ["veh_delay_mean_s", "Veh delay s"],
                ["mean_speed_at_crossing_kmh", "km/h at x-ing"], ["conflicts_PET_lt_1_5s_per_h", "Conflicts/h"],
                ["fatality_risk_weighted_conflicts_per_h", "Risk-wtd/h"]];
  const lowBest = new Set(cols.map(c => c[0]));
  const best = {}; cols.forEach(([k]) => { const vals = SCEN.map(s => K[s[0]]?.[k]).filter(v => v != null); best[k] = Math.min(...vals); });
  let h = "<tr><th>Scenario</th>" + cols.map(c => `<th>${c[1]}</th>`).join("") + "</tr>";
  SCEN.forEach(([id, t]) => {
    const r = K[id] || {};
    h += `<tr class="${id === cur ? "cur" : ""}"><td>${t.split(":")[0].replace("Sensor-actuated smart crossing", "Smart crossing")}</td>` +
      cols.map(([k]) => `<td class="${r[k] === best[k] ? "best" : ""}">${r[k] ?? "–"}</td>`).join("") + "</tr>";
  });
  document.getElementById("kt").innerHTML = h;
}

const PH = { VEH_G: ["Vehicles green", "g", "r"], VEH_Y: ["Vehicles amber", "y", "r"], ALL_R: ["All red", "r", "r"],
             PED_G: ["WALK", "r", "g"], PED_CLR: ["Pedestrian clearance", "r", "f"], ALL_R2: ["All red", "r", "r"], ZEBRA: ["No signal", "-", "-"] };
function setLamps(phase, t) {
  const [, v, p] = PH[phase] || PH.ZEBRA;
  const blink = Math.floor(t * 2) % 2 === 0;
  for (const h of vehHeads) h.forEach((m, i) => { const on = (v === "r" && i === 0) || (v === "y" && i === 1) || (v === "g" && i === 2);
    m.material.emissive.setHex(on ? m.userData.on : 0); m.material.color.setHex(on ? m.userData.on : 0x222222); });
  for (const h of pedHeads) h.forEach((m, i) => { const on = (p === "g" && i === 1) || ((p === "r" || (p === "f" && blink)) && i === 0);
    m.material.emissive.setHex(on ? m.userData.on : 0); m.material.color.setHex(on ? m.userData.on : 0x222222); });
  const el = id => document.getElementById(id);
  el("l_vr").style.background = v === "r" ? "var(--r)" : "#222"; el("l_vy").style.background = v === "y" ? "var(--y)" : "#222";
  el("l_vg").style.background = v === "g" ? "var(--g)" : "#222";
  el("l_pr").style.background = (p === "r" || (p === "f" && blink)) ? "var(--r)" : "#222"; el("l_pg").style.background = p === "g" ? "var(--g)" : "#222";
}

function draw(t) {
  if (!frames.length) return;
  const n = frames.length, fi = Math.min(n - 2, Math.floor(t / data.dt)), a = (t - fi * data.dt) / data.dt;
  const f0 = frames[fi], f1 = frames[fi + 1], i1 = idx[fi + 1];
  const counts = { m: 0, c: 0, t: 0, b: 0 };
  for (const r0 of f0.v) {
    const r1 = i1.mv.get(r0[0]) || r0, k = r0[1], T = TYPE[k] ? k : "c", inst = vInst[T];
    let x = r0[2] + (r1[2] - r0[2]) * a, y = r0[3] + (r1[3] - r0[3]) * a;
    let ang = r0[4]; let d = r1[4] - r0[4]; if (d > 180) d -= 360; if (d < -180) d += 360; ang += d * a;
    const rad = (90 - ang) * Math.PI / 180, L = TYPE[T].L;
    const hx = Math.sin(ang * Math.PI / 180), hy = Math.cos(ang * Math.PI / 180);
    dummy.position.set(X(x - hx * L / 2), table.visible && Math.abs(x - 300) < 5 ? 0.12 : 0, Z(y - hy * L / 2));
    dummy.rotation.set(0, rad, 0); dummy.updateMatrix();
    inst.setMatrixAt(counts[T]++, dummy.matrix);
  }
  for (const k in vInst) { vInst[k].count = counts[k]; vInst[k].instanceMatrix.needsUpdate = true; }
  let pc = 0;
  for (const r0 of f0.p) {
    const r1 = idx[fi + 1].mp.get(r0[0]) || r0;
    const x = r0[1] + (r1[1] - r0[1]) * a, y = r0[2] + (r1[2] - r0[2]) * a;
    dummy.position.set(X(x), 0.25, Z(y)); dummy.rotation.set(0, 0, 0); dummy.updateMatrix();
    pInst.setMatrixAt(pc, dummy.matrix);
    pInst.setColorAt(pc, r0[3] ? cR : r0[4] ? cY : cG);
    if (r0[3]) violSeen.add(r0[0]);
    pc++;
  }
  pInst.count = pc; pInst.instanceMatrix.needsUpdate = true; if (pInst.instanceColor) pInst.instanceColor.needsUpdate = true;
  // sensors + HUD
  setLamps(f0.sig, t);
  f0.loops.forEach((on, i) => { if (on) lastLoopOn[i] = t; loopMeshes[i].material.opacity = on ? .9 : .2;
    loopsDiv.children[i].style.background = on ? "var(--b)" : "#222"; });
  const gap = t - Math.max(...lastLoopOn);
  pedZones.forEach((m, i) => m.material.opacity = f0.pdet[i] ? .45 : .1);
  cones.forEach((c, i) => c.material.opacity = (f0.pdet[i] || f0.nwait) ? .18 : .05);
  callLabel.visible = !!f0.call && sensors.visible;
  const el = id => document.getElementById(id);
  el("s_phase").textContent = (PH[f0.sig] || PH.ZEBRA)[0];
  el("s_ps").textContent = f0.pdet[0]; el("s_pn").textContent = f0.pdet[1];
  el("d_ps").style.background = f0.pdet[0] ? "var(--g)" : "#333"; el("d_pn").style.background = f0.pdet[1] ? "var(--g)" : "#333";
  el("s_wait").textContent = f0.nwait; el("s_call").textContent = signals.visible && sensors.visible ? (f0.call ? "REGISTERED" : "none") : "n/a";
  el("d_call").style.background = f0.call && sensors.visible ? "var(--g)" : "#333";
  el("s_gap").textContent = sensors.visible ? (gap > 30 ? ">30 s" : gap.toFixed(1) + " s") : "n/a";
  el("s_viol").textContent = violSeen.size; el("s_nv").textContent = f0.v.length;
  const mm = Math.floor(t / 60), ss = Math.floor(t % 60);
  el("clock").textContent = `${String(mm).padStart(2, "0")}:${String(ss).padStart(2, "0")} / 10:00`;
  el("seek").value = t;
}

// ---------- controls ----------
document.getElementById("play").onclick = e => { playing = !playing; e.target.textContent = playing ? "⏸ Pause" : "▶ Play"; };
document.getElementById("spd").onclick = e => { speed = speed === 1 ? 2 : speed === 2 ? 4 : speed === 4 ? 0.5 : 1; e.target.textContent = speed + "×"; };
document.getElementById("seek").oninput = e => { simT = +e.target.value; };
const CAMS = { bird: [[-70, 45, 70], [0, 0, 0]], kerb: [[9, 1.7, -14.5], [-2, 1.5, 2]], driver: [[-90, 1.4, -4.8], [0, 1.2, -4.8]], top: [[0, 160, 0.1], [0, 0, 0]] };
function setCam(k) { const [p, tg] = CAMS[k]; camera.position.set(...p); controls.target.set(...tg); controls.update(); }
document.querySelectorAll("#cams button").forEach(b => b.onclick = () => setCam(b.dataset.c));
setCam("bird");
addEventListener("keydown", e => {
  if (e.key === "h" || e.key === "H") document.querySelectorAll(".panel").forEach(p => { if (p.id !== "bar") p.classList.toggle("hide"); });
  if (e.key === " ") { e.preventDefault(); document.getElementById("play").click(); }
  const n = "12345".indexOf(e.key); if (n >= 0) loadScenario(SCEN[n][0]);
});
addEventListener("resize", () => { camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });

// ---------- Gaussian splat backdrop (Spark) ----------
let splat = null, Spark = null;
async function ensureSpark() {
  if (Spark) return Spark;
  Spark = SparkLib;
  const spark = new Spark.SparkRenderer({ renderer }); scene.add(spark);
  return Spark;
}
function applySplatXf() {
  if (!splat) return;
  const g = id => +document.getElementById(id).value;
  splat.position.set(g("sx"), g("sy"), g("sz"));
  splat.scale.setScalar(g("ss"));
  const flip = document.getElementById("sflip").checked;
  splat.rotation.set(flip ? Math.PI : 0, g("sr") * Math.PI / 180, 0, "YXZ");
}
["sx", "sy", "sz", "sr", "ss", "sflip"].forEach(id => document.getElementById(id).oninput = applySplatXf);
document.getElementById("sroad").onchange = e => { road.visible = e.target.checked; };
document.getElementById("sfile").onchange = async e => {
  const file = e.target.files[0]; if (!file) return;
  const note = document.getElementById("snote"); note.textContent = "Loading splat…";
  try {
    await loadSplatBytes(new Uint8Array(await file.arrayBuffer()), file.name);
  } catch (err) { note.textContent = "Splat failed to load: " + err.message; }
};
// auto-load: splat/scene.js (made by tools/embed_splat.py) works even when opened as a file:// page
function loadSplatBytes(bytes, name) {
  return ensureSpark().then(S => {
    if (splat) scene.remove(splat);
    splat = new S.SplatMesh({ fileBytes: bytes, fileName: name,
      onLoad: () => { document.getElementById("snote").textContent = `Loaded ${name} (${(bytes.length / 1e6).toFixed(1)} MB). Line the kerb up with the model road using the sliders. London stand-in for the Bangkok site.`; } });
    scene.add(splat); applySplatXf();
  });
}
{
  const s = document.createElement("script"); s.src = "splat/scene.js";
  s.onload = () => {
    const f = window.SPLAT_FILE; if (!f) return;
    const bin = atob(f.b64), bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    if (f.xf) for (const [k, v] of Object.entries(f.xf)) { const el = document.getElementById(k); if (el) { if (el.type === "checkbox") el.checked = v; else el.value = v; } }
    loadSplatBytes(bytes, f.name);
  };
  document.body.appendChild(s);
}

// ---------- loop ----------
let last = performance.now();
function tick(now) {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  if (playing && frames.length) { simT += dt * speed; if (simT >= frames.length * data.dt - data.dt) simT = 0; }
  draw(simT);
  controls.update(); renderer.render(scene, camera);
  requestAnimationFrame(tick);
}
{ const h = location.hash.slice(1).split("&"); const sc = SCEN.find(s => s[0] === h[0]);
  loadScenario(sc ? sc[0] : "S2_smart"); if (h[1] && CAMS[h[1]]) setCam(h[1]); if (h[2]) simT = +h[2]; }
window.__dbg = () => ({ cur, frames: frames.length, simT, splat: !!splat, nv: Object.values(vInst).reduce((a, m) => a + m.count, 0), np: pInst.count });
requestAnimationFrame(tick);
