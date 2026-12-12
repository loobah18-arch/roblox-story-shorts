// Generic Three.js R6 engine driven by pipeline JSON contracts.
// Data contract (window.__DATA__): {story, storyboard, shotPlan, words, manifest, width, height, fps, duration}
// Deterministic: every visual state is a pure function of timeline time t.
import * as THREE from "three";

const DATA = window.__DATA__;
const DUR = DATA.duration;
const holder = document.getElementById("gl");

const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1);
renderer.setSize(DATA.width, DATA.height, false);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.NoToneMapping;
holder.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xb8d9ff);
const camera = new THREE.PerspectiveCamera(56, DATA.width / DATA.height, 0.1, 200);

const hemi = new THREE.HemisphereLight(0xd6ecff, 0x8a6a4a, 0.85);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xffe3b3, 2.6);
sun.position.set(6, 9, 7);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
Object.assign(sun.shadow.camera, { left: -14, right: 14, top: 16, bottom: -6, near: 1, far: 40 });
scene.add(sun);
const fill = new THREE.DirectionalLight(0xffffff, 0.55);
fill.position.set(-4, 6, 8);
scene.add(fill);

// ---------------- utilities ----------------
function hashStr(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return h >>> 0; }
function rngFor(seedStr) {
  let a = hashStr(seedStr) || 1;
  return () => { a |= 0; a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t ^= t + Math.imul(t ^ (t >>> 7), 61 | t); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
function mat(color, rough = 0.9, extra = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: 0, ...extra });
}
function box(parent, w, h, d, x, y, z, material, cast = true) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), material);
  m.position.set(x, y, z); m.castShadow = cast; m.receiveShadow = true;
  parent.add(m); return m;
}
function cyl(parent, r, h, x, y, z, material, seg = 14) {
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, seg), material);
  m.position.set(x, y, z); m.castShadow = true; m.receiveShadow = true;
  parent.add(m); return m;
}
function sph(parent, r, x, y, z, material, sx = 1, sy = 1, sz = 1) {
  const m = new THREE.Mesh(new THREE.SphereGeometry(r, 14, 10), material);
  m.position.set(x, y, z); m.scale.set(sx, sy, sz); m.castShadow = true; m.receiveShadow = true;
  parent.add(m); return m;
}
function canvasTex(w, h, draw) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  return t;
}
function shade(hex, f) {
  const n = parseInt(hex.slice(1), 16);
  const r = Math.min(255, Math.max(0, Math.round(((n >> 16) & 255) * f)));
  const g = Math.min(255, Math.max(0, Math.round(((n >> 8) & 255) * f)));
  const b = Math.min(255, Math.max(0, Math.round((n & 255) * f)));
  return `rgb(${r},${g},${b})`;
}
const stageToWorld = (x, y) => [x * 0.82, y * 0.88 - 1.15]; // [worldX, worldZ]
const STAGE_Z = (stageY) => stageY * 0.88 - 1.15;

// ---------------- textures (faces / outfits / pants / wood / grass) ----------------
function faceCanvas(char) {
  const c = document.createElement("canvas"); c.width = 512; c.height = 512;
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
  return { canvas: c, tex, char, expr: null };
}
function drawFace(fc, expr) {
  if (fc.expr === expr) return;
  fc.expr = expr;
  const g = fc.canvas.getContext("2d"), W = 512, H = 512;
  g.fillStyle = fc.char.skin; g.fillRect(0, 0, W, H);
  g.strokeStyle = "#14161c"; g.fillStyle = "#14161c"; g.lineCap = "round";
  const eyeY = 210;
  const eye = (cx, side) => {
    if (expr === "happy") { g.lineWidth = 17; g.beginPath(); g.arc(cx, eyeY + 6, 44, Math.PI * 1.15, Math.PI * 1.85); g.stroke(); }
    else if (expr === "crying") {
      g.lineWidth = 15; g.beginPath(); g.arc(cx, eyeY, 40, Math.PI * 0.15, Math.PI * 0.85, true); g.stroke();
      g.fillStyle = "#78cdff"; g.beginPath(); g.ellipse(cx - 20 * side, eyeY + 55, 11, 22, 0, 0, Math.PI * 2); g.fill(); g.fillStyle = "#14161c";
    } else if (expr === "shocked" || expr === "surprised") {
      g.fillStyle = "#fff"; g.beginPath(); g.ellipse(cx, eyeY, 46, 54, 0, 0, Math.PI * 2); g.fill();
      g.lineWidth = 8; g.stroke();
      g.fillStyle = "#14161c"; g.beginPath(); g.ellipse(cx, eyeY - 4, 17, 21, 0, 0, Math.PI * 2); g.fill();
    } else if (expr === "angry") {
      g.beginPath(); g.moveTo(cx - 46, eyeY - 8 + 8 * side); g.lineTo(cx + 46, eyeY - 20 - 8 * side); g.lineTo(cx + 44, eyeY + 26); g.lineTo(cx - 44, eyeY + 26); g.closePath(); g.fill();
    } else if (expr === "smug") {
      g.fillStyle = "#fff"; g.beginPath(); g.roundRect(cx - 42, eyeY - 20, 84, 52, 18); g.fill(); g.stroke();
      g.fillStyle = fc.char.skin; g.fillRect(cx - 44, eyeY - 24, 88, 26);
      g.fillStyle = "#14161c"; g.beginPath(); g.roundRect(cx - 16, eyeY - 2, 32, 28, 10); g.fill();
    } else if (expr === "sad") {
      g.fillStyle = "#fff"; g.beginPath(); g.ellipse(cx, eyeY, 36, 42, 0, 0, Math.PI * 2); g.fill(); g.lineWidth = 8; g.stroke();
      g.fillStyle = "#14161c"; g.beginPath(); g.ellipse(cx, eyeY + 4, 16, 20, 0, 0, Math.PI * 2); g.fill();
    } else { // neutral / talking
      g.beginPath(); g.roundRect(cx - 34, eyeY - 40, 68, 80, 24); g.fill();
      g.fillStyle = "#fff"; g.beginPath(); g.ellipse(cx - 12, eyeY - 16, 11, 14, 0, 0, Math.PI * 2); g.fill(); g.fillStyle = "#14161c";
    }
  };
  eye(176, -1); eye(336, 1);
  g.lineWidth = 16;
  const brow = (cx, side) => {
    g.beginPath();
    if (expr === "angry") { g.moveTo(cx - 48, eyeY - 84); g.lineTo(cx + 44, eyeY - 118); }
    else if (expr === "sad" || expr === "crying") { g.moveTo(cx - 46, eyeY - 104); g.lineTo(cx + 42, eyeY - 80); }
    else { g.moveTo(cx - 44, eyeY - 92); g.lineTo(cx + 44, eyeY - 92); }
    g.stroke();
  };
  brow(176, -1); brow(336, 1);
  const my = 352;
  g.lineWidth = 15;
  if (expr === "happy" || expr === "smile") {
    g.fillStyle = "#14161c"; g.beginPath(); g.ellipse(256, my + 6, 54, 40, 0, 0, Math.PI); g.fill();
    g.fillStyle = "#fff"; g.fillRect(222, my - 16, 68, 22);
    g.fillStyle = "#e05a68"; g.beginPath(); g.ellipse(256, my + 30, 24, 13, 0, 0, Math.PI); g.fill();
  } else if (expr === "shocked" || expr === "surprised") {
    g.fillStyle = "#14161c"; g.beginPath(); g.ellipse(256, my + 8, 24, 36, 0, 0, Math.PI * 2); g.fill();
  } else if (expr === "talking") {
    g.fillStyle = "#14161c"; g.beginPath(); g.ellipse(256, my + 4, 30, 22, 0, 0, Math.PI * 2); g.fill();
  } else if (expr === "crying") {
    g.fillStyle = "#14161c"; g.beginPath(); g.ellipse(256, my + 4, 38, 26, 0, 0, Math.PI * 2); g.fill();
  } else if (expr === "angry") {
    g.beginPath(); g.moveTo(216, my + 18); g.lineTo(296, my + 4); g.stroke();
  } else {
    g.beginPath(); g.arc(256, my - 8, 34, Math.PI * 0.15, Math.PI * 0.85); g.stroke();
  }
  fc.tex.needsUpdate = true;
}

function outfitTexture(char) {
  const patterns = ["stripes", "jacket", "plain_collar", "dots", "star"];
  const seed = (Math.imul(parseInt(char.seed || 1, 10) || 1, 2654435761) + [...char.id].reduce((a, c) => a + c.charCodeAt(0) * 97, 0)) >>> 0;
  const pattern = patterns[seed % 5];
  return canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = char.shirt; g.fillRect(0, 0, w, h);
    const accent = shade(char.shirt, 1.35), dark = shade(char.shirt, 0.62);
    if (pattern === "stripes") { g.fillStyle = "#ffffff"; for (let y = 18; y < h; y += 44) g.fillRect(0, y, w, 16); }
    else if (pattern === "jacket") {
      g.fillStyle = dark; g.fillRect(0, 0, 26, h); g.fillRect(w - 26, 0, 26, h);
      g.fillStyle = "#ffffff"; g.fillRect(w / 2 - 3, 0, 6, h);
      g.strokeStyle = "#ffffff"; g.lineWidth = 6; g.strokeRect(28, h - 78, 58, 48); g.strokeRect(w - 86, h - 78, 58, 48);
    } else if (pattern === "dots") {
      g.fillStyle = accent;
      for (let row = 0; row < 6; row++) for (let col = 0; col < 5; col++) {
        g.beginPath(); g.ellipse(26 + col * 52 + (row % 2) * 26, 26 + row * 52, 13, 13, 0, 0, Math.PI * 2); g.fill();
      }
    } else if (pattern === "star") {
      const star = (cx, cy, o, i2, fill) => { g.fillStyle = fill; g.beginPath(); for (let k = 0; k < 10; k++) { const r = k % 2 ? i2 : o, a = -Math.PI / 2 + k * Math.PI / 5; const px = cx + r * Math.cos(a), py = cy + r * Math.sin(a); k ? g.lineTo(px, py) : g.moveTo(px, py); } g.closePath(); g.fill(); };
      star(128, 123, 62, 26, "#ffffff"); star(128, 123, 40, 17, accent);
    }
    // name tag
    g.fillStyle = "#ffffff"; g.strokeStyle = dark; g.lineWidth = 5;
    g.beginPath(); g.roundRect(64, 76, 128, 44, 10); g.fill(); g.stroke();
    g.fillStyle = "#111318"; g.font = "bold 26px Arial"; g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText((char.name || char.id).split(" ")[0].toUpperCase(), 128, 100);
    g.fillStyle = dark; g.fillRect(0, 0, w, 20);
    g.fillStyle = "#ffffff";
    for (let y = 48; y < h; y += 42) { g.beginPath(); g.ellipse(128, y, 6, 6, 0, 0, Math.PI * 2); g.fill(); }
  });
}
function pantsTexture(char) {
  return canvasTex(256, 256, (g, w, h) => {
    g.fillStyle = char.pants; g.fillRect(0, 0, w, h);
    g.strokeStyle = shade(char.pants, 1.22); g.lineWidth = 5;
    g.strokeRect(w / 2 - 92, 22, 52, 52); g.strokeRect(w / 2 + 40, 22, 52, 52);
    g.fillStyle = shade(char.pants, 0.62);
    g.fillRect(w / 2 - 3, 0, 6, h); g.fillRect(0, h - 26, w, 26);
    g.fillStyle = shade(char.pants, 1.22); g.fillRect(0, h - 26, w, 5);
  });
}
const woodTex = canvasTex(256, 256, (g, w, h) => {
  g.fillStyle = "#b57e4e"; g.fillRect(0, 0, w, h);
  g.strokeStyle = "#8a5a33"; g.lineWidth = 4;
  for (let y = 0; y <= h; y += 42) { g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); }
});
woodTex.wrapS = woodTex.wrapT = THREE.RepeatWrapping; woodTex.repeat.set(4, 4);
const grassTex = canvasTex(256, 256, (g, w, h) => {
  g.fillStyle = "#3d8c21"; g.fillRect(0, 0, w, h);
  const r = rngFor("grass");
  g.fillStyle = "#4fa32b";
  for (let i = 0; i < 900; i++) { g.fillRect(r() * w, r() * h, 3, 7); }
});
grassTex.wrapS = grassTex.wrapT = THREE.RepeatWrapping; grassTex.repeat.set(10, 10);
// sky dome gradient (day; tinted per-scene for sunset/night)
const skyTex = canvasTex(16, 512, (g, w, h) => {
  const grad = g.createLinearGradient(0, h, 0, 0);
  grad.addColorStop(0, "#b8d9ff"); grad.addColorStop(1, "#3378f7");
  g.fillStyle = grad; g.fillRect(0, 0, w, h);
});

// ---------------- environments ----------------
function buildEnvironment(env) {
  const g = new THREE.Group();
  const pal = env.palette || ["#8ED1FC", "#F6D365", "#F8B195", "#355C7D", "#7BC67E"];
  const rng = rngFor(env.id);
  const wallMat = mat(new THREE.Color(pal[0]).lerp(new THREE.Color("#ffffff"), 0.35).getHex());
  const accentMat = mat(pal[1]); const darkMat = mat(new THREE.Color(pal[3]).multiplyScalar(0.6).getHex());
  const winMat = new THREE.MeshStandardMaterial({ color: 0xbde0fe, emissive: 0x9fd0ff, emissiveIntensity: 0.55, roughness: 0.3 });
  const floorMat = new THREE.MeshStandardMaterial({ map: woodTex, roughness: 0.95 });
  const grassMat = new THREE.MeshStandardMaterial({ map: grassTex, roughness: 1.0 });

  const tree = (x, z, s = 1) => {
    cyl(g, 0.16 * s, 2.2 * s, x, 1.1 * s, z, mat(0x7a5230), 8);
    sph(g, 1.15 * s, x, 2.9 * s, z, mat(0x3f9142), 1, 0.95, 1);
    sph(g, 0.8 * s, x + 0.7 * s, 2.4 * s, z + 0.3 * s, mat(0x52b788));
    sph(g, 0.7 * s, x - 0.65 * s, 2.5 * s, z - 0.2 * s, mat(0x74c69d));
  };
  const bench = (x, z) => { box(g, 2.4, 0.14, 0.8, x, 0.75, z, accentMat); box(g, 2.4, 0.7, 0.12, x, 1.15, z + 0.42, accentMat); };
  const lampPost = (x, z) => { cyl(g, 0.07, 3.2, x, 1.6, z, darkMat, 8); const head = box(g, 0.42, 0.36, 0.42, x, 3.35, z, new THREE.MeshStandardMaterial({ color: 0xffd166, emissive: 0xffc94a, emissiveIntensity: 0.9 })); head.castShadow = false; };
  const clouds = () => {
    const cm = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 0.25, roughness: 1 });
    [[-13, 16, 24, 4.6], [3, 19, 28, 6.2], [15, 15, 23, 3.8]].forEach(([x, y, z, s], i) => {
      sph(g, s * 0.42, x, y, z, cm, 1.5, 0.45, 0.8).castShadow = false;
      sph(g, s * 0.3, x + s * 0.75, y + 0.4, z, cm, 1.4, 0.4, 0.75).castShadow = false;
    });
  };
  const building = (x, z, w, d, h, c) => {
    const m = mat(c);
    box(g, w, h, d, x, h / 2, z, m);
    box(g, w + 0.5, 0.5, d + 0.5, x, h + 0.25, z, mat(new THREE.Color(c).multiplyScalar(0.65).getHex()));
    const cols = Math.max(2, Math.floor(w / 1.8)), rows = Math.max(2, Math.floor(h / 2.6));
    for (let r2 = 0; r2 < rows; r2++) for (let c2 = 0; c2 < cols; c2++)
      box(g, 0.9, 1.1, 0.1, x - w / 2 + (c2 + 0.5) * w / cols, 1.6 + r2 * 2.4, z - d / 2 - 0.06, winMat, false);
    box(g, 1.3, 2.4, 0.14, x, 1.2, z - d / 2 - 0.08, darkMat);
  };

  const t = env.type;
  if (["classroom", "kitchen", "bedroom", "shop"].includes(t)) {
    const floor = new THREE.Mesh(new THREE.BoxGeometry(16, 0.25, 14), floorMat);
    floor.position.set(0, -0.12, 0); floor.receiveShadow = true; g.add(floor);
    for (let i = 0; i < 9; i++) box(g, 16, 0.04, 0.09, 0, 0.02, -6 + i * 1.5, darkMat, false);
    box(g, 16, 5.4, 0.3, 0, 2.7, -4.6, wallMat);
    box(g, 0.3, 5.4, 14, -8, 2.7, 0, wallMat);
    box(g, 0.3, 5.4, 14, 8, 2.7, 0, wallMat);
    box(g, 16, 0.4, 0.2, 0, 0.2, -4.45, accentMat);
    box(g, 4.4, 2.4, 0.12, -3.4, 3.3, -4.42, winMat, false);
    box(g, 1.7, 2.2, 0.09, 4.6, 3.2, -4.42, mat(0xffd166), false);
    box(g, 1.5, 2.0, 0.09, 6.6, 3.0, -4.42, mat(0x06d6a0), false);
    if (t === "bedroom") {
      box(g, 2.4, 0.55, 3.8, 3.4, 0.4, -2.4, darkMat);
      box(g, 2.25, 0.45, 3.6, 3.4, 0.85, -2.4, mat(0xf7f3ee));
      box(g, 2.3, 0.16, 2.3, 3.4, 1.12, -1.9, mat(pal[1]));
      box(g, 1.4, 0.3, 0.8, 3.4, 1.1, -3.6, mat(0xffffff));
      box(g, 2.5, 2.0, 0.3, 3.4, 1.5, -4.35, accentMat);
      box(g, 2.2, 0.14, 1.0, -3.8, 1.15, -3.4, accentMat);
      cyl(g, 0.07, 1.0, -4.4, 1.6, -3.4, darkMat, 8);
      const shade = new THREE.Mesh(new THREE.ConeGeometry(0.42, 0.5, 12), new THREE.MeshStandardMaterial({ color: 0xffd166, emissive: 0xffc94a, emissiveIntensity: 0.8 }));
      shade.position.set(-4.4, 2.25, -3.4); g.add(shade);
      box(g, 1.1, 0.9, 0.8, 5.2, 0.45, -3.2, accentMat);
    } else if (t === "classroom") {
      box(g, 7.5, 2.8, 0.18, 0, 3.1, -4.4, mat(0x2c4a3b));
      box(g, 2.4, 0.14, 1.0, -4.6, 1.15, -3.4, accentMat);
      for (const [x, z] of [[-3, -1], [0, -1], [3, -1], [-3, 1.4], [0, 1.4], [3, 1.4], [-3, 3.8], [0, 3.8], [3, 3.8]]) {
        box(g, 1.7, 0.14, 1.0, x, 1.1, z, mat(0xe09f3e));
        box(g, 1.5, 0.8, 0.8, x, 0.55, z, darkMat);
        box(g, 0.8, 0.12, 0.8, x, 0.72, z + 1.05, accentMat);
      }
    } else if (t === "kitchen") {
      box(g, 8, 1.6, 1.1, 0, 0.85, -3.9, accentMat);
      box(g, 8.3, 0.14, 1.25, 0, 1.72, -3.9, mat(0xf4f1de));
      box(g, 1.8, 3.4, 1.4, 5.2, 1.7, -3.9, mat(0xe8edf2, 0.4));
      box(g, 3.2, 0.14, 1.7, -3.4, 1.15, -0.6, mat(0xf4f1de));
    } else if (t === "shop") {
      box(g, 5, 1.5, 1.2, -2.6, 0.8, -3.6, accentMat);
      for (let r2 = 0; r2 < 3; r2++) {
        box(g, 7, 0.16, 0.7, 2.4, 1.1 + r2 * 1.1, -3.6, accentMat);
        for (let c2 = 0; c2 < 6; c2++) box(g, 0.55, 0.6, 0.5, -0.4 + c2 * 1.15, 1.5 + r2 * 1.1, -3.6, mat([0xef476f, 0xffd166, 0x06d6a0, 0x3a86ff][(r2 + c2) % 4]));
      }
    }
  } else {
    // outdoor ground
    const ground = new THREE.Mesh(new THREE.BoxGeometry(60, 0.3, 46), t === "town_square" ? mat(0xe9e4d8, 0.95) : grassMat);
    ground.position.set(0, -0.15, 4); ground.receiveShadow = true; g.add(ground);
    clouds();
    if (t === "town") {
      box(g, 60, 0.16, 7, 0, 0.02, -1, mat(0x3a3f47, 1), false);
      box(g, 60, 0.16, 3.4, 0, 0.06, 3.6, mat(0xf4f1de, 1), false);
      building(-11, 9, 6, 5, 9, pal[1]); building(-3.5, 10, 5, 5, 12, pal[2]); building(4, 9.5, 6.5, 5, 8, pal[0]); building(12, 10, 5.5, 5, 11, pal[4] || pal[1]);
      tree(-7, 4.5); tree(7.5, 4.5); bench(-3, 3.2); bench(3.4, 3.2); lampPost(-6, 3.4); lampPost(6, 3.4);
    } else if (t === "school") {
      box(g, 22, 0.5, 8, 0, 0.1, 2, mat(0xf4f1de, 1), false);
      building(0, 10, 20, 6, 9, "#d9c7a7");
      box(g, 5, 0.5, 2, 0, 0.15, 5.2, mat(0xf4f1de, 1), false);
      cyl(g, 0.08, 6, -8, 3, 4.5, darkMat, 8);
      box(g, 2.0, 1.1, 0.08, -7.1, 5.2, 4.5, mat(0xef476f), false);
      tree(-11, 4); tree(11, 4);
    } else if (t === "street") {
      box(g, 60, 0.16, 9, 0, 0.02, -1, mat(0x3d424a, 1), false);
      box(g, 60, 0.18, 4, 0, 0.04, 6.4, mat(0xf4f1de, 1), false);
      building(-12, 11, 6, 6, 7, pal[0]); building(-4, 12, 7, 6, 8, pal[1]); building(5, 11.5, 6, 6, 6.5, pal[2]); building(13, 12, 6, 6, 7.5, pal[3]);
      tree(-8, 2.5); tree(8, 2.5); lampPost(-5, 5.4); lampPost(5, 5.4);
    } else if (t === "park") {
      box(g, 4.4, 0.12, 30, 0, 0.03, 2, mat(0xe8d6b0, 1), false);
      cyl(g, 2.4, 0.7, 0, 0.35, 2, mat(0xc9c2b8), 18);
      cyl(g, 2.0, 0.2, 0, 0.75, 2, mat(0x58b4d1, 0.25), 18);
      tree(-8, 5); tree(8, 5); tree(-11, 9); tree(11, 9); tree(-5, 12); tree(6, 12);
      bench(-4.5, 3.4); bench(4.5, 3.4); lampPost(-6, 1); lampPost(6, 1);
    } else if (t === "house") {
      building(0, 11, 11, 7, 7, pal[1]);
      const roof = new THREE.Mesh(new THREE.ConeGeometry(8.5, 3.4, 4), mat(new THREE.Color(pal[3]).multiplyScalar(0.7).getHex()));
      roof.position.set(0, 8.6, 11); roof.rotation.y = Math.PI / 4; roof.castShadow = true; g.add(roof);
      box(g, 4.5, 0.4, 2.2, 0, 0.12, 6.2, mat(0xf4f1de, 1), false);
      tree(-8, 4); tree(8, 4); bench(5, 3);
    } else { // town_square
      box(g, 24, 0.14, 18, 0, 0.03, 4, mat(0xcdbfa5, 1), false);
      cyl(g, 3.0, 0.7, 0, 0.35, 4, mat(0xc9c2b8), 20);
      cyl(g, 2.5, 0.2, 0, 0.75, 4, mat(0x58b4d1, 0.25), 20);
      sph(g, 0.55, 0, 1.9, 4, mat(0x8ed1fc, 0.3));
      building(-11, 13, 7, 6, 9, pal[0]); building(11, 13, 7, 6, 10, pal[1]);
      bench(-4.5, 1.6); bench(4.5, 1.6); lampPost(-7, 0); lampPost(7, 0);
    }
    // distant skyline silhouettes
    for (let i = 0; i < 6; i++) {
      const hgt = 9 + rng() * 9;
      box(g, 6, hgt, 4, -21 + i * 8.4, hgt / 2, 26, mat(new THREE.Color(pal[3]).multiplyScalar(0.5).getHex()), false);
    }
  }
  g.visible = false;
  scene.add(g);
  return g;
}

// sky dome (gradient sphere, follows camera x/z roughly by staying centred at origin)
const skyDome = new THREE.Mesh(
  new THREE.SphereGeometry(80, 24, 12),
  new THREE.MeshBasicMaterial({ map: skyTex, side: THREE.BackSide, fog: false })
);
skyDome.position.set(0, 0, 0);
scene.add(skyDome);
const SKY_TINTS = { day: new THREE.Color(0xffffff), sunset: new THREE.Color(0xffd9a0), night: new THREE.Color(0x2a3a5f) };

// ---------------- characters ----------------
function buildCharacter(char) {
  const h = char.height || 1;
  const skin = mat(char.skin, 0.8);
  const shirt = new THREE.MeshStandardMaterial({ map: outfitTexture(char), roughness: 0.85 });
  const pants = new THREE.MeshStandardMaterial({ map: pantsTexture(char), roughness: 0.9 });
  const hairM = mat(char.hair, 0.95);
  const shoeM = mat(0x20242c, 0.6);
  const root = new THREE.Group();
  const limb = (parent, x, y, w, len, d, material) => {
    const pivot = new THREE.Group(); pivot.position.set(x, y, 0); parent.add(pivot);
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, len, d), material);
    m.position.y = -len / 2; m.castShadow = true; m.receiveShadow = true; pivot.add(m);
    return pivot;
  };
  const legL = limb(root, -0.5 * h, 2.0 * h, 0.94 * h, 1.98 * h, 0.94 * h, pants);
  const legR = limb(root, 0.5 * h, 2.0 * h, 0.94 * h, 1.98 * h, 0.94 * h, pants);
  box(legL, 0.98 * h, 0.24 * h, 1.16 * h, 0, -1.86 * h, 0.1 * h, shoeM);
  box(legR, 0.98 * h, 0.24 * h, 1.16 * h, 0, -1.86 * h, 0.1 * h, shoeM);
  const torso = box(root, 2.0 * h, 2.0 * h, 0.94 * h, 0, 3.0 * h, 0, shirt);
  box(root, 1.2 * h, 0.2 * h, 0.99 * h, 0, 3.9 * h, 0, mat(new THREE.Color(char.shirt).lerp(new THREE.Color("#ffffff"), 0.22).getHex()));
  const armL = limb(root, -1.45 * h, 4.0 * h, 0.9 * h, 1.98 * h, 0.9 * h, skin);
  const armR = limb(root, 1.45 * h, 4.0 * h, 0.9 * h, 1.98 * h, 0.9 * h, skin);
  box(armL, 0.94 * h, 0.62 * h, 0.94 * h, 0, -0.31 * h, 0, shirt);
  box(armR, 0.94 * h, 0.62 * h, 0.94 * h, 0, -0.31 * h, 0, shirt);
  const handM = mat(new THREE.Color(char.skin).multiplyScalar(0.85).getHex(), 0.8);
  box(armL, 0.92 * h, 0.38 * h, 0.92 * h, 0, -1.79 * h, 0, handM);
  box(armR, 0.92 * h, 0.38 * h, 0.92 * h, 0, -1.79 * h, 0, handM);
  const headPivot = new THREE.Group(); headPivot.position.set(0, 4.0 * h, 0); root.add(headPivot);
  box(headPivot, 1.32 * h, 1.12 * h, 1.05 * h, 0, 0.56 * h, 0, skin);
  const fc = faceCanvas(char);
  const face = new THREE.Mesh(new THREE.PlaneGeometry(1.22 * h, 1.02 * h), new THREE.MeshBasicMaterial({ map: fc.tex }));
  face.position.set(0, 0.56 * h, 0.54 * h); headPivot.add(face);
  const top = 1.12 * h;
  const style = char.hair_style || "short";
  if (style === "spiky") {
    box(headPivot, 1.4 * h, 0.2 * h, 1.12 * h, 0, top + 0.05 * h, 0, hairM);
    [[-0.38, -0.2], [-0.14, 0.15], [0.1, -0.18], [0.36, 0.12], [0, 0.38]].forEach(([x, z]) => {
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.22 * h, 0.5 * h, 5), hairM);
      cone.position.set(x * h, top + 0.32 * h, z * h); cone.castShadow = true; headPivot.add(cone);
    });
  } else if (style === "bob") {
    box(headPivot, 1.42 * h, 0.24 * h, 1.12 * h, 0, top + 0.08 * h, 0, hairM);
    box(headPivot, 0.18 * h, 1.0 * h, 1.0 * h, -0.68 * h, 0.56 * h, 0, hairM);
    box(headPivot, 0.18 * h, 1.0 * h, 1.0 * h, 0.68 * h, 0.56 * h, 0, hairM);
    box(headPivot, 1.36 * h, 1.05 * h, 0.2 * h, 0, 0.56 * h, -0.5 * h, hairM);
  } else if (style === "bun") {
    box(headPivot, 1.42 * h, 0.24 * h, 1.12 * h, 0, top + 0.08 * h, 0, hairM);
    sph(headPivot, 0.34 * h, 0, top + 0.2 * h, -0.48 * h, hairM);
  } else if (style === "curly") {
    box(headPivot, 1.42 * h, 0.22 * h, 1.12 * h, 0, top + 0.06 * h, 0, hairM);
    [[-0.42, -0.18, 0.42], [-0.14, -0.3, 0.38], [0.16, -0.28, 0.4], [0.44, -0.1, 0.36], [0, 0.08, 0.44]].forEach(([x, z, s]) => {
      box(headPivot, s * h, s * 0.8 * h, s * 0.85 * h, x * h, top + 0.22 * h, z * h, hairM);
    });
  } else if (style !== "none") {
    box(headPivot, 1.42 * h, 0.24 * h, 1.12 * h, 0, top + 0.08 * h, 0, hairM);
    box(headPivot, 1.36 * h, 0.9 * h, 0.24 * h, 0, 0.56 * h + 0.05 * h, -0.5 * h, hairM);
    box(headPivot, 0.16 * h, 0.55 * h, 0.5 * h, -0.68 * h, 0.84 * h, -0.18 * h, hairM);
    box(headPivot, 0.16 * h, 0.55 * h, 0.5 * h, 0.68 * h, 0.84 * h, -0.18 * h, hairM);
  }
  if (style && style !== "none") box(headPivot, 1.34 * h, 0.3 * h, 0.16 * h, 0, top - 0.12 * h, -0.5 * h, hairM);
  const acc = char.accessory || "none";
  if (acc === "cap") {
    box(headPivot, 1.46 * h, 0.18 * h, 1.16 * h, 0, top + 0.22 * h, 0, mat(char.shirt));
    box(headPivot, 1.34 * h, 0.07 * h, 0.5 * h, 0, top + 0.14 * h, 0.64 * h, mat(char.shirt));
  } else if (acc === "glasses") {
    const gm = mat(0x141821, 0.3);
    box(headPivot, 0.4 * h, 0.32 * h, 0.05 * h, -0.3 * h, 0.62 * h, 0.56 * h, gm);
    box(headPivot, 0.4 * h, 0.32 * h, 0.05 * h, 0.3 * h, 0.62 * h, 0.56 * h, gm);
    box(headPivot, 0.2 * h, 0.07 * h, 0.05 * h, 0, 0.62 * h, 0.56 * h, gm);
  } else if (acc === "headphones") {
    box(headPivot, 1.54 * h, 0.18 * h, 0.2 * h, 0, top + 0.14 * h, 0.1 * h, mat(0x222831));
    box(headPivot, 0.2 * h, 0.5 * h, 0.42 * h, -0.74 * h, 0.56 * h, 0, mat(0x222831));
    box(headPivot, 0.2 * h, 0.5 * h, 0.42 * h, 0.74 * h, 0.56 * h, 0, mat(0x222831));
  } else if (acc === "crown") {
    const crown = new THREE.Mesh(new THREE.ConeGeometry(0.52 * h, 0.38 * h, 6), mat(0xffd700, 0.35, { emissive: 0x664400 }));
    crown.position.set(0, top + 0.26 * h, 0); headPivot.add(crown);
  } else if (acc === "backpack") {
    box(root, 1.35 * h, 1.4 * h, 0.5 * h, 0, 3.15 * h, -0.72 * h, mat(0x2a9d8f));
  }
  root.visible = false;
  scene.add(root);
  return { root, headPivot, armL, armR, legL, legR, faceCanvas: fc, height: h };
}

// ---------------- props ----------------
function buildProp(prop) {
  const g = new THREE.Group();
  const pid = prop.id;
  const text = `${prop.id} ${prop.name} ${prop.description}`.toLowerCase();
  const scale = { critical: 1.3, supporting: 1.1, background: 0.85 }[prop.importance] || 1.1;
  let hinge = null;
  const bodyM = mat(0x8a5a33), darkM = mat(0x2b2d42, 0.6), goldM = mat(0xffd700, 0.35, { emissive: 0x554400 });
  const panelM = mat(0x1b2432, 0.5), glowM = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 0.85 });
  if (text.includes("door")) {
    box(g, 0.24, 3.3, 0.3, -0.95 * scale, 1.65, 0, bodyM);
    box(g, 0.24, 3.3, 0.3, 0.95 * scale, 1.65, 0, bodyM);
    box(g, 2.15 * scale, 0.24, 0.3, 0, 3.4 * scale, 0, bodyM);
    hinge = new THREE.Group(); hinge.position.set(-0.85 * scale, 0, 0); g.add(hinge);
    box(hinge, 1.65 * scale, 3.05 * scale, 0.14, 0.85 * scale, 1.55 * scale, 0, mat(0x9c6a38));
    sph(hinge, 0.11 * scale, 1.45 * scale, 1.55 * scale, 0.16, goldM);
  } else if (text.includes("locker")) {
    box(g, 1.25 * scale, 3.1 * scale, 0.85 * scale, 0, 1.55 * scale, 0, mat(0x3a86ff, 0.55));
    hinge = new THREE.Group(); hinge.position.set(-0.58 * scale, 0, 0.46 * scale); g.add(hinge);
    box(hinge, 1.15 * scale, 2.9 * scale, 0.1, 0.58 * scale, 1.55 * scale, 0, mat(0x3a86ff, 0.55));
    sph(hinge, 0.09 * scale, 0.95 * scale, 1.5 * scale, -0.12, darkM);
  } else if (text.includes("guitar")) {
    sph(g, 0.85 * scale, 0, 1.1 * scale, 0, mat(0xb5651d, 0.7), 1, 1.25, 0.45);
    const hole = cyl(g, 0.26 * scale, 0.12, 0, 1.25 * scale, 0, darkM, 16);
    hole.rotation.x = Math.PI / 2; hole.position.z = 0.36 * scale;
    const neck = box(g, 0.3 * scale, 1.6 * scale, 0.16 * scale, 0.55 * scale, 2.1 * scale, 0, darkM);
    neck.rotation.z = -0.42;
  } else if (text.includes("teddy") || text.includes("bear")) {
    const fur = mat(0xa97142, 0.95);
    sph(g, 0.55 * scale, 0, 0.75 * scale, 0, fur, 1, 1.15, 0.85);
    sph(g, 0.42 * scale, 0, 1.6 * scale, 0, fur);
    sph(g, 0.17 * scale, -0.34 * scale, 1.95 * scale, 0, fur); sph(g, 0.17 * scale, 0.34 * scale, 1.95 * scale, 0, fur);
    sph(g, 0.18 * scale, 0, 1.5 * scale, 0.36 * scale, mat(0xe8c39e), 1.2, 0.8, 0.7);
  } else if (text.includes("cat")) {
    const fur = mat(0xf4a261, 0.9);
    sph(g, 0.5 * scale, 0, 0.55 * scale, 0, fur, 1.25, 0.85, 0.85);
    sph(g, 0.34 * scale, 0.55 * scale, 0.95 * scale, 0, fur);
    const e1 = new THREE.Mesh(new THREE.ConeGeometry(0.13 * scale, 0.3 * scale, 6), fur); e1.position.set(0.4 * scale, 1.3 * scale, 0); g.add(e1);
    const e2 = e1.clone(); e2.position.x = 0.72 * scale; g.add(e2);
  } else if (text.includes("number")) {
    cyl(g, 0.05 * scale, 4.0 * scale, 0, 2.0 * scale, 0.3 * scale, darkM, 8);
    box(g, 1.35 * scale, 0.72 * scale, 0.14 * scale, 0, 4.15 * scale, 0, panelM);
    [-0.36, 0, 0.36].forEach(dx => box(g, 0.16 * scale, 0.42 * scale, 0.08 * scale, dx * scale, 4.15 * scale, -0.11 * scale, glowM));
  } else if (text.includes("lamp") || text.includes("streetlamp")) {
    cyl(g, 0.09 * scale, 3.4 * scale, 0, 1.7 * scale, 0, darkM, 10);
    box(g, 0.55 * scale, 0.45 * scale, 0.55 * scale, 0, 3.55 * scale, 0, new THREE.MeshStandardMaterial({ color: 0xffd166, emissive: 0xffc94a, emissiveIntensity: 0.9 }));
  } else if (text.includes("phone")) {
    box(g, 1.3 * scale, 0.45 * scale, 0.9 * scale, 0, 0.22 * scale, 0, bodyM);
    box(g, 0.62 * scale, 1.1 * scale, 0.1 * scale, 0, 1.05 * scale, 0, darkM);
    box(g, 0.5 * scale, 0.92 * scale, 0.05 * scale, 0, 1.08 * scale, 0.07 * scale, new THREE.MeshStandardMaterial({ color: 0x8ed1fc, emissive: 0x8ed1fc, emissiveIntensity: 0.7 }));
  } else if (text.includes("coin") || text.includes("robux")) {
    box(g, 1.4 * scale, 0.45 * scale, 0.95 * scale, 0, 0.22 * scale, 0, bodyM);
    const coin = cyl(g, 0.42 * scale, 0.12 * scale, 0, 0.85 * scale, 0, goldM, 20);
    coin.rotation.x = Math.PI / 2;
  } else if (["diary", "letter", "envelope", "card", "notebook", "note", "book"].some(w => text.includes(w))) {
    box(g, 1.7 * scale, 0.45 * scale, 1.1 * scale, 0, 0.22 * scale, 0, bodyM);
    const c = text.includes("letter") || text.includes("note") ? "#f7f3ee" : "#ef476f";
    box(g, 1.25 * scale, 0.1 * scale, 0.85 * scale, 0, 0.52 * scale, 0, mat(new THREE.Color(c).getHex()));
    box(g, 1.05 * scale, 0.16 * scale, 0.7 * scale, 0, 0.62 * scale, 0, mat(0xfff6e5));
  } else if (text.includes("key")) {
    box(g, 1.45 * scale, 0.45 * scale, 1.0 * scale, 0, 0.22 * scale, 0, bodyM);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.3 * scale, 0.08 * scale, 8, 18), goldM);
    ring.position.set(-0.25 * scale, 0.85 * scale, 0); ring.castShadow = true; g.add(ring);
    box(g, 0.85 * scale, 0.16 * scale, 0.12 * scale, 0.45 * scale, 0.85 * scale, 0, goldM);
  } else if (text.includes("trophy")) {
    box(g, 0.9 * scale, 0.3 * scale, 0.7 * scale, 0, 0.85 * scale, 0, bodyM);
    cyl(g, 0.45 * scale, 0.85 * scale, 0, 1.45 * scale, 0, goldM, 18);
  } else if (text.includes("microphone")) {
    cyl(g, 0.09 * scale, 1.15 * scale, 0, 1.15 * scale, 0, darkM, 10);
    sph(g, 0.3 * scale, 0, 1.9 * scale, 0, mat(0x8d99ae, 0.45));
  } else if (text.includes("bench")) {
    box(g, 3.0 * scale, 0.16 * scale, 1.0 * scale, 0, 0.95 * scale, 0, bodyM);
    box(g, 3.0 * scale, 1.0 * scale, 0.16 * scale, 0, 1.55 * scale, 0.5 * scale, bodyM);
  } else if (text.includes("shadow")) {
    const sm = mat(0x15151d, 1);
    sph(g, 0.85 * scale, 0, 0.1 * scale, 0, sm, 1, 0.18, 0.7);
    sph(g, 0.44 * scale, 0, 0.3 * scale, 0, sm, 1, 0.5, 0.8);
  } else if (text.includes("cart")) {
    box(g, 2.0 * scale, 0.9 * scale, 1.2 * scale, 0, 1.15 * scale, 0, mat(0x8d99ae, 0.4));
    [[-0.8, -0.5], [0.8, -0.5], [-0.8, 0.5], [0.8, 0.5]].forEach(([dx, dz]) => {
      const w = cyl(g, 0.28 * scale, 0.14 * scale, dx * scale, 0.3 * scale, dz * scale, darkM, 14);
      w.rotation.x = Math.PI / 2;
    });
  } else {
    const colours = { medicine: 0xe63946, grocer: 0x06d6a0, bread: 0xdeb887, blanket: 0x9b5de5, shirt: 0xf15bb5, rope: 0xc9a227, box: 0xb08968 };
    const col = Object.entries(colours).find(([k]) => text.includes(k))?.[1] ?? 0x06d6a0;
    box(g, 1.25 * scale, 1.05 * scale, 0.85 * scale, 0, 0.55 * scale, 0, mat(col));
    box(g, 1.35 * scale, 0.18 * scale, 0.9 * scale, 0, 1.16 * scale, 0, goldM);
  }
  g.visible = false;
  scene.add(g);
  return { group: g, hinge };
}

// ---------------- build world from DATA ----------------
const envGroups = {};
for (const env of DATA.story.environments || []) envGroups[env.id] = buildEnvironment(env);
const rigs = {};
for (const ch of DATA.story.characters || []) rigs[ch.id] = buildCharacter(ch);
const propObjs = {};
for (const prop of DATA.storyboard?.props || []) propObjs[prop.id] = buildProp(prop);

// puffs (transformation FX) triggered at state-change / env-transform times
const puffs = [];
(function buildPuffs() {
  const starts = [];
  let acc = 0;
  for (const sc of DATA.story.scenes || []) { starts.push(acc); acc += sc.duration; }
  const puffMat = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xffffff, emissiveIntensity: 1.3, transparent: true, opacity: 0.72, roughness: 0.4 });
  const starMat = mat(0xffd23f, 0.35, { emissive: 0x664400 });
  const seen = new Set();
  const spawn = (x, z, t0) => {
    const key = `${t0}|${x.toFixed(1)}|${z.toFixed(1)}`;
    if (seen.has(key)) return; seen.add(key);
    const grp = new THREE.Group(); grp.position.set(x, 0, z); scene.add(grp);
    for (let i = 0; i < 9; i++) {
      const a = i * (2 * Math.PI / 9);
      sph(grp, 0.5, 0.8 * Math.cos(a), 1.5 + 0.25 * Math.sin(a * 2), 0.8 * Math.sin(a), puffMat);
    }
    const stars = new THREE.Group(); stars.position.set(0, 1.5, 0); grp.add(stars);
    for (let i = 0; i < 7; i++) {
      const a = i * (2 * Math.PI / 7);
      const cone = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.42, 5), starMat);
      cone.position.set(1.35 * Math.cos(a), 0.3 * Math.sin(a * 2), 1.35 * Math.sin(a));
      cone.rotation.z = a; stars.add(cone);
    }
    grp.visible = false;
    puffs.push({ grp, stars, t0 });
  };
  const revealScenes = new Set((DATA.storyboard?.twist_clues || []).map(c => c.payoff_scene));
  for (const prop of DATA.storyboard?.props || []) {
    const byScene = Object.fromEntries((prop.appearances || []).map(a => [a.scene, a]));
    for (const change of prop.state_changes || []) {
      const sc = change.scene, st = String(change.state || "").toLowerCase();
      const transformative = revealScenes.has(sc) || ["gone", "disappear", "vanish", "transform", "payoff"].some(w => st.includes(w));
      if (!transformative || !byScene[sc] || starts[sc] === undefined) continue;
      const [wx, wz] = stageToWorld(byScene[sc].position.x, byScene[sc].position.y);
      spawn(wx, wz, starts[sc] + 0.3);
    }
  }
  for (const ev of DATA.storyboard?.environment_events || []) {
    if (ev.type !== "environment_transform" || starts[ev.scene] === undefined) continue;
    const [wx, wz] = stageToWorld(0, 0);
    spawn(wx, wz, starts[ev.scene] + 0.3);
  }
})();

// ---------------- pose helpers (port of blender/animate.py) ----------------
const ACTION_POSE = {
  walk: "walk", run: "run", escape: "run", follow: "walk", sad_walk: "sad_walk",
  stop: "stand", stand: "stand", turn: "turn", look: "look", point: "point", sit: "sit",
  reach: "reach", grab: "grab", hold: "hold", lift: "lift", drop: "drop", push: "push",
  pull: "pull", give: "give", receive: "receive", protect: "protect",
  interact_prop: "interact_prop", react: "react", shock: "shock", cry: "cry",
  laugh: "laugh", talk: "talk", talking: "talk", nod: "nod", shake_head: "shake_head",
  wave: "wave", celebrate: "celebrate", jump: "jump", idle: "idle",
};
function easeOutBack(t) { const c1 = 2.2, c3 = c1 + 1; return 1 + c3 * ((t - 1) ** 3) + c1 * ((t - 1) ** 2); }
function envelope(t, start, dur) {
  if (t < start || t > start + dur) return 0;
  const local = t - start, fade = 0.16;
  return Math.max(0, Math.min(1.15, easeOutBack(local / fade) * (1 - (local > dur - fade ? (local - (dur - fade)) / fade : 0))));
}
function poseFor(action, t, start, dur) {
  const pose = { l_arm: [0, 0, 0], r_arm: [0, 0, 0], l_leg: [0, 0, 0], r_leg: [0, 0, 0], head: [0, 0, 0], torso: [0, 0, 0] };
  let rootY = 0;
  const env = action ? envelope(t, start, dur) : 0;
  if (!action || env <= 0) {
    const sway = Math.sin(t * 1.4);
    pose.l_arm[0] = 0.035 * sway; pose.r_arm[0] = -0.035 * sway;
    pose.head[2] = 0.025 * Math.sin(t * 0.8);
    return { pose, rootY };
  }
  const ph = 2 * Math.PI * Math.max(0, t - start);
  const P = (k, i, v) => { pose[k][i] = v; };
  switch (action) {
    case "walk": { const s = Math.sin(ph * 1.15) * 0.5 * env; P("l_leg", 0, s); P("r_leg", 0, -s); P("l_arm", 0, -s * 1.05); P("r_arm", 0, s * 1.05); P("head", 0, 0.05 * Math.sin(ph * 1.15) * env + 0.06 * env); rootY = 0.045 * Math.abs(Math.sin(ph * 1.15)) * env; break; }
    case "sad_walk": { const s = Math.sin(ph * 1.05) * 0.32 * env; P("l_leg", 0, s); P("r_leg", 0, -s); P("l_arm", 0, -s * 0.5); P("r_arm", 0, s * 0.5); P("head", 0, 0.34 * env); P("torso", 0, 0.12 * env); break; }
    case "run": { const s = Math.sin(ph * 2.6) * 0.91 * env; P("l_leg", 0, s); P("r_leg", 0, -s); P("l_arm", 0, -s * 1.12); P("r_arm", 0, s * 1.12); P("torso", 0, 0.16 * env); rootY = 0.16 * Math.abs(Math.sin(ph * 2.6)) * env; break; }
    case "talk": { const g2 = Math.sin(ph * 3.1); P("r_arm", 0, -0.72 * env); P("r_arm", 2, -0.22 * env); P("r_arm", 1, 0.22 * env * g2); P("l_arm", 0, -0.12 * env); P("head", 0, 0.06 * env * g2); break; }
    case "point": P("r_arm", 0, -1.5 * env); P("r_arm", 2, -0.12 * env); P("head", 2, -0.08 * env); break;
    case "wave": P("r_arm", 1, -1.65 * env); P("r_arm", 0, 0.28 * Math.sin(ph * 5) * env); break;
    case "shock": P("l_arm", 1, -1.25 * env); P("r_arm", 1, 1.25 * env); P("head", 0, -0.24 * env); rootY = 0.55 * Math.sin(Math.PI * Math.min(1, Math.max(0, (t - start) / Math.max(0.01, dur)))) * env; break;
    case "cry": P("l_arm", 0, -1.35 * env); P("r_arm", 0, -1.35 * env); P("head", 0, 0.38 * env); P("torso", 0, 0.16 * env); break;
    case "laugh": P("torso", 0, -0.16 * env); P("head", 0, -0.28 * env); rootY = 0.09 * Math.abs(Math.sin(ph * 7)) * env; break;
    case "nod": P("head", 0, 0.25 * Math.sin(ph * 2.6) * env); break;
    case "shake_head": P("head", 2, 0.38 * Math.sin(ph * 3.2) * env); break;
    case "celebrate": P("l_arm", 1, -2.35 * env); P("r_arm", 1, 2.35 * env); P("head", 0, -0.18 * env); rootY = 0.22 * Math.abs(Math.sin(ph * 3.8)) * env; break;
    case "jump": { const pr = Math.min(1, Math.max(0, (t - start) / Math.max(0.01, dur))); P("l_arm", 1, -1.1 * env); P("r_arm", 1, 1.1 * env); rootY = 1.25 * Math.sin(Math.PI * pr) * env; break; }
    case "sit": P("l_leg", 0, -1.35 * env); P("r_leg", 0, -1.35 * env); rootY = -1.05 * env; break;
    case "look": P("head", 2, 0.38 * env); P("head", 0, -0.06 * env); P("torso", 2, 0.1 * env); break;
    case "turn": P("torso", 2, 0.55 * env); P("head", 2, 0.35 * env); break;
    case "reach": P("r_arm", 0, -1.15 * env); P("head", 0, 0.08 * env); break;
    case "grab": P("r_arm", 0, -1.2 * env); P("l_arm", 0, -0.85 * env); P("torso", 0, 0.16 * env); break;
    case "hold": P("r_arm", 0, -0.9 * env); P("l_arm", 0, -0.9 * env); break;
    case "lift": P("l_arm", 0, -2.05 * env); P("r_arm", 0, -2.05 * env); rootY = 0.07 * env; break;
    case "drop": P("r_arm", 0, -0.35 * env); P("torso", 0, 0.24 * env); P("head", 0, 0.18 * env); break;
    case "push": P("l_arm", 0, -1.35 * env); P("r_arm", 0, -1.35 * env); P("torso", 0, 0.3 * env); break;
    case "pull": P("l_arm", 0, -1.15 * env); P("r_arm", 0, -1.15 * env); P("torso", 0, -0.24 * env); break;
    case "give": P("r_arm", 0, -1.28 * env); P("l_arm", 0, -0.3 * env); break;
    case "receive": P("l_arm", 0, -1.0 * env); P("r_arm", 0, -1.0 * env); P("head", 0, 0.1 * env); break;
    case "protect": P("l_arm", 0, -1.05 * env); P("l_arm", 2, 0.75 * env); P("torso", 2, 0.28 * env); break;
    case "interact_prop": P("r_arm", 0, -1.2 * env); P("r_arm", 1, 0.25 * Math.sin(ph * 2) * env); P("head", 0, 0.14 * env); break;
    case "react": { const pr = Math.min(1, Math.max(0, (t - start) / Math.max(0.01, dur))); P("l_arm", 1, -0.3 * env); P("r_arm", 1, 0.3 * env); P("l_arm", 0, -0.35 * env); P("r_arm", 0, -0.35 * env); P("head", 0, -0.16 * env); rootY = 0.1 * Math.sin(Math.PI * pr) * env; break; }
    default: break;
  }
  return { pose, rootY };
}
const smooth = (t) => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };

// ---------------- camera ----------------
const FRAMING_DIST = { wide: 10.8, medium: 7.6, closeup: 5.4, insert: 8.8, reaction: 7.2, reveal: 6.4, tracking: 6.8, over_shoulder: 5.8, low_angle: 6.4, high_angle: 7.6, orbit: 7.4 };
const FRAMING_HEIGHT = { wide: 0.52, medium: 0.58, closeup: 0.78, insert: 0.45, reaction: 0.62, reveal: 0.55, tracking: 0.62, over_shoulder: 0.66, low_angle: 0.7, high_angle: 0.45, orbit: 0.6 };
const FRAMING_LENS = { wide: 24, medium: 32, closeup: 48, insert: 42, reaction: 44, reveal: 40, tracking: 34, over_shoulder: 36, low_angle: 34, high_angle: 30, orbit: 32 };
let lastLens = null;

// ---------------- per-time application ----------------
const shots = DATA.shotPlan?.shots || [];
const sceneStarts = [];
{ let acc = 0; for (const sc of DATA.story.scenes || []) { sceneStarts.push(acc); acc += sc.duration; } }
const boardScenes = Object.fromEntries((DATA.storyboard?.scenes || []).map(s => [s.index, s]));
const nameToId = {};
for (const ch of DATA.story.characters || []) { nameToId[ch.id] = ch.id; nameToId[(ch.name || "").toLowerCase()] = ch.id; }

function shotAt(t) {
  let found = shots[0] || null;
  for (const s of shots) { if (t >= s.start && t < s.end) return s; if (s.start <= t) found = s; }
  return found;
}
function blockingAt(shot, cid) { return (shot?.blocking || []).find(b => b.character === cid); }

function applyTime(t) {
  const shot = shotAt(t);
  if (!shot) { renderer.render(scene, camera); return; }
  const sceneIdx = shot.scene;
  const sceneStart = sceneStarts[sceneIdx] ?? shot.start;
  const tRel = t - sceneStart;
  const board = boardScenes[sceneIdx] || {};
  // environment visibility + sky tint
  const envId = shot.environment;
  for (const [id, grp] of Object.entries(envGroups)) grp.visible = id === envId;
  const envObj = (DATA.story.environments || []).find(e => e.id === envId);
  const mood = (envObj && envObj.time_of_day) || "day";
  skyDome.material.color.copy(SKY_TINTS[mood] || SKY_TINTS.day);
  // character poses/positions
  const present = new Set(shot.characters || []);
  for (const [cid, rig] of Object.entries(rigs)) {
    rig.root.visible = present.has(cid);
    if (!present.has(cid)) continue;
    const blk = blockingAt(shot, cid) || {};
    const sx = blk.start?.x ?? blk.x ?? 0, sy = blk.start?.y ?? blk.y ?? 0;
    const ex = blk.end?.x ?? blk.x ?? sx, ey = blk.end?.y ?? blk.y ?? sy;
    let progress = 1;
    const actions = board.actions || [];
    const moving = actions.filter(a => a.actor === cid && ["walk", "run", "escape", "follow", "sad_walk"].includes(a.action));
    if (moving.length) {
      const first = moving.reduce((a, b) => (a.start < b.start ? a : b));
      progress = smooth((tRel - first.start) / Math.max(0.01, first.end - first.start));
    } else if (sx !== ex || sy !== ey) {
      progress = smooth(tRel / Math.max(0.5, (shot.duration || 1) * 0)); // settled below
      progress = Math.min(1, tRel / Math.max(0.5, ((DATA.story.scenes[sceneIdx]?.duration || 1) * 0.35)));
    }
    const wx = (sx + (ex - sx) * progress) * 0.82;
    const wz = (sy + (ey - sy) * progress) * 0.88 - 1.15;
    const active = (board.actions || []).filter(a => a.actor === cid && tRel >= a.start && tRel <= a.end)
      .sort((a, b) => b.start - a.start)[0] || null;
    const poseName = active ? (ACTION_POSE[active.action] || "idle") : null;
    const { pose, rootY } = poseFor(poseName, tRel, active ? active.start : 0, active ? Math.max(0.1, active.end - active.start) : 0.1);
    const phaseOff = ([...cid].reduce((a, c) => a + c.charCodeAt(0), 0) % 17) * 0.37;
    const idle = Math.sin(t * 1.3 + phaseOff);
    rig.armL.rotation.set(pose.l_arm[0], pose.l_arm[1], pose.l_arm[2]);
    rig.armR.rotation.set(pose.r_arm[0], pose.r_arm[1], pose.r_arm[2]);
    rig.legL.rotation.set(pose.l_leg[0], pose.l_leg[1], pose.l_leg[2]);
    rig.legR.rotation.set(pose.r_leg[0], pose.r_leg[1], pose.r_leg[2]);
    rig.headPivot.rotation.set(pose.head[0], pose.head[2] * 0.6, pose.head[1]);
    rig.root.position.set(wx, rootY, wz);
    let facingDeg = blk.facing || 0;
    // Storytime/proto pose: stationary characters turned to a 3/4-front
    // audience pose (lateral side preserved) instead of showing their back
    // to the camera, except wide/over-shoulder shots where backs read fine.
    const framingEarly = (shot.camera || {}).framing || "medium";
    if (sx === ex && sy === ey && !["wide", "over_shoulder", "insert"].includes(framingEarly)) {
      const fr = THREE.MathUtils.degToRad(facingDeg);
      facingDeg = THREE.MathUtils.radToDeg(Math.atan2(Math.sin(fr), Math.max(Math.cos(fr), 0.45)));
    }
    rig.root.rotation.y = THREE.MathUtils.degToRad(facingDeg);
    // expression: dialogue talking toggle, else shot expression / blocking end emotion
    const speakers = (shot.speakers || []).map(s => nameToId[String(s).toLowerCase()] || s);
    let expr = shot.expression || "neutral";
    if (speakers.includes(cid)) expr = Math.floor(t / 0.14) % 2 === 0 ? "talking" : (shot.expression || "neutral");
    else if (blk.emotion_end && progress >= 1) expr = blk.emotion_end;
    if (expr === "surprised" && !rig.faceCanvas.expr) expr = "surprised";
    drawFace(rig.faceCanvas, expr in { neutral: 1, happy: 1, sad: 1, crying: 1, shocked: 1, surprised: 1, angry: 1, smug: 1, talking: 1 } ? expr : "neutral");
  }
  // props visibility/position/door swing
  for (const [pid, entry] of Object.entries(propObjs)) {
    const prop = (DATA.storyboard?.props || []).find(p => p.id === pid);
    const app = (prop?.appearances || []).find(a => a.scene === sceneIdx);
    entry.group.visible = !!app;
    if (app) {
      const [wx, wz] = stageToWorld(app.position.x, app.position.y);
      entry.group.position.set(wx, 0, wz);
      if (entry.hinge) {
        const st = String(app.state || "").toLowerCase();
        const isDoor = String(pid).includes("door") || String(prop.name || "").toLowerCase().includes("door");
        const isLocker = String(pid).includes("locker");
        if (isDoor) entry.hinge.rotation.y = st.includes("open") ? -1.85 : 0;
        else if (isLocker) entry.hinge.rotation.y = st.includes("open") ? -1.7 : 0;
      }
    }
  }
  // puffs
  for (const puff of puffs) {
    const lt = t - puff.t0;
    const on = lt >= 0 && lt < 0.6;
    puff.grp.visible = on;
    if (on) {
      const grow = Math.min(1, lt / 0.14), fade = Math.min(1, lt / 0.55);
      const sc = 0.01 + (2.6 - 0.01) * fade * (grow < 1 ? grow : 1);
      puff.grp.scale.setScalar(Math.max(0.01, sc * (lt < 0.14 ? grow : 1)));
      puff.stars.rotation.y = lt * 10;
    }
  }
  // camera from shot intent
  const camInfo = shot.camera || {};
  const framing = camInfo.framing || "medium";
  const lens = FRAMING_LENS[framing] || 34;
  if (lastLens !== lens) { lastLens = lens; camera.fov = 2 * Math.atan(16 / lens) * 180 / Math.PI; camera.updateProjectionMatrix(); }
  let focus = new THREE.Vector3(0, 2.6, 0);
  const focusId = camInfo.focus_id;
  let focusH = 1;
  if (camInfo.focus === "prop" && propObjs[focusId]) {
    const p = propObjs[focusId].group.position;
    focus.set(p.x, 2.3, p.z);
    // blend toward nearest present character (prop + holder share frame)
    let best = null, bestD = Infinity;
    for (const cid of present) {
      const r = rigs[cid]; if (!r) continue;
      const d = r.root.position.distanceTo(p);
      if (d < bestD) { bestD = d; best = r; }
    }
    if (best) {
      // Midpoint of holder and prop: both stay in frame, head not cropped
      // (wider insert distance + lower look.y below keep full figure room).
      focus.set((best.root.position.x + p.x) / 2, 2.3, (best.root.position.z + p.z) / 2);
      focusH = best.height;
    }
  } else if (rigs[focusId]) {
    focus.copy(rigs[focusId].root.position); focus.y = 3.0 * rigs[focusId].height; focusH = rigs[focusId].height;
  } else {
    const chars = [...present].map(c => rigs[c]).filter(Boolean);
    if (chars.length) {
      focus.set(0, 0, 0);
      for (const r of chars) focus.add(r.root.position);
      focus.divideScalar(chars.length); focus.y = 2.6; focusH = chars[0].height;
    }
  }
  const distBase = FRAMING_DIST[framing] || 7.6; // same stud scale as Blender (character ~5.1 units)
  const lookFrac = FRAMING_HEIGHT[framing] || 0.58;
  const look = new THREE.Vector3(focus.x, lookFrac * 5.12 * focusH, focus.z);
  if (framing === "insert") look.y = 2.7 * focusH;
  const p01 = Math.min(1, Math.max(0, (t - shot.start) / Math.max(0.01, shot.duration || 1)));
  let dist = distBase;
  if (camInfo.move === "push_in") dist *= 1 - 0.12 * p01;
  if (camInfo.move === "pull_out") dist *= 1 + 0.12 * p01;
  const sideSign = (shots.indexOf(shot) % 2 === 0) ? 1 : -1;
  const sideFactor = framing === "tracking" ? 0.34 : framing === "insert" ? 0.5 : 0.16;
  // Audience-side camera (proven framing): slight side offset only.
  // Front-biased placement puts the camera beyond the prop the character
  // faces, occluding them — refs also use back/over-shoulder discovery shots.
  let off = new THREE.Vector3(sideSign * sideFactor * dist, (frameZ(camInfo, framing)) * focusH, dist);

  if (camInfo.move === "orbit") {
    const ang = 0.35 * sideSign * p01;
    const cs = Math.cos(ang), sn = Math.sin(ang);
    off = new THREE.Vector3(off.x * cs + off.z * sn, off.y, -off.x * sn + off.z * cs);
  }
  camera.position.copy(look).add(off);
  // Keep the camera inside the set (never inside walls/buildings), with
  // enough remaining distance to the look point to keep the framing.
  const envTypeNow = ((DATA.story.environments || []).find(e => e.id === envId) || {}).type || "town";
  const BOUNDS = {
    classroom: { x: [-7, 7], z: [-4.2, 6.8] }, kitchen: { x: [-7, 7], z: [-4.2, 6.8] },
    bedroom: { x: [-7, 7], z: [-4.2, 6.8] }, shop: { x: [-7, 7], z: [-4.2, 6.8] },
    town: { x: [-16, 16], z: [-6, 12] }, street: { x: [-16, 16], z: [-6, 12] },
    park: { x: [-16, 16], z: [-6, 14] }, house: { x: [-12, 12], z: [-4, 12] },
    school: { x: [-12, 12], z: [-4, 13] }, town_square: { x: [-13, 13], z: [-6, 13] },
  };
  const bounds = BOUNDS[envTypeNow] || BOUNDS.town;
  camera.position.x = THREE.MathUtils.clamp(camera.position.x, bounds.x[0], bounds.x[1]);
  camera.position.y = THREE.MathUtils.clamp(camera.position.y, 0.6, 9.0);
  camera.position.z = THREE.MathUtils.clamp(camera.position.z, bounds.z[0], bounds.z[1]);
  if (camInfo.move === "pan_left") look.x -= 0.8 * p01;
  if (camInfo.move === "pan_right") look.x += 0.8 * p01;
  camera.lookAt(look);
  renderer.render(scene, camera);
}
function frameZ(camInfo, framing) {
  return framing === "wide" ? 1.7 : (framing === "medium" || framing === "tracking") ? 0.55 : 0.25;
}

// ---------------- timeline ----------------
window.__timelines = window.__timelines || {};
const tl = window.__tl || gsap.timeline({ paused: true });
// state tween drives applyTime via onUpdate on a proxy object
const proxy = { t: 0 };
tl.to(proxy, { t: DUR, duration: DUR, ease: "none", onUpdate: () => applyTime(proxy.t) }, 0);
// hook pop
tl.fromTo("#hook-title", { scale: 0.55, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.55, ease: "back.out(2.2)" }, 0.05);
// per-word pops
for (const w of DATA.words || []) {
  const idx = w._hf_index;
  if (idx === undefined || idx === null) continue;
  const st = Math.max(0, (w.start || 0) - 0.03);
  tl.fromTo(`#w${idx}`, { scale: 0.7 }, { scale: 1.18, duration: 0.09, ease: "back.out(2.2)" }, st);
  tl.to(`#w${idx}`, { scale: 1.0, duration: 0.14, ease: "power1.out" }, st + 0.16);
}
// prop chip pops (chip start times embedded in DOM data-start)
document.querySelectorAll(".prop-chip").forEach((el) => {
  const st = parseFloat(el.dataset.start || 0);
  tl.fromTo(el, { y: 26, opacity: 0 }, { y: 0, opacity: 1, duration: 0.35, ease: "back.out(2)" }, st);
});
// reveal card pop
const revealEl = document.getElementById("reveal-card");
if (revealEl) {
  const st = parseFloat(revealEl.dataset.start || 0);
  tl.fromTo(revealEl, { scale: 0.7, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.45, ease: "back.out(1.8)" }, st);
}
window.__timelines.main = tl;
applyTime(0);
