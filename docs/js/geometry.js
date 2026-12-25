/**
 * Watertight 3D geometry SDK powered by manifold-3d WebAssembly (browser-side).
 * All units are millimeters (1.0 = 1 mm, Z-up, front faces -Y), matching santa_duck.py.
 */

import Module from "https://cdn.jsdelivr.net/npm/manifold-3d@3.0.0/manifold.js";
import {
  CREALITY_K3_BUILD_VOLUME_MM,
  resolveColor,
  validatePlateColors,
} from "./palette.js";

const MANIFOLD_CDN = "https://cdn.jsdelivr.net/npm/manifold-3d@3.0.0/";

export const TOL = 0.20;
export const PEG_RADIUS = 5.0;
export const NECK_CENTER = [0.0, -12.2, 26.5];
export const HAT_CENTER = [0.0, -12.8, 46.8];
export const SCARF_CENTER = [0.0, -13.0, 24.8];

let _wasm = null;

export async function initManifold() {
  if (_wasm) return _wasm;
  const wasm = await Module({
    locateFile: (path) => MANIFOLD_CDN + path,
  });
  wasm.setup();
  _wasm = wasm;
  return _wasm;
}

function getWasm() {
  if (!_wasm) throw new Error("Manifold WASM is not initialized yet.");
  return _wasm;
}

// ---------------------------------------------------------------------------
// Vector & Closed Ring Mesh Helpers
// ---------------------------------------------------------------------------
function vAdd(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
function vSub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
function vScale(a, s) { return [a[0] * s, a[1] * s, a[2] * s]; }
function vDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
function vCross(a, b) {
  return [
    a[1] * b[2] - a[2] * b[1],
    a[2] * b[0] - a[0] * b[2],
    a[0] * b[1] - a[1] * b[0],
  ];
}
function vLen(a) { return Math.hypot(a[0], a[1], a[2]); }
function vNorm(a) {
  const l = vLen(a);
  return l > 1e-9 ? [a[0] / l, a[1] / l, a[2] / l] : [0, 0, 1];
}

function signedVolume(verts, tris) {
  let vol = 0;
  for (let i = 0; i < tris.length; i += 3) {
    const i0 = tris[i] * 3, i1 = tris[i + 1] * 3, i2 = tris[i + 2] * 3;
    const x0 = verts[i0], y0 = verts[i0 + 1], z0 = verts[i0 + 2];
    const x1 = verts[i1], y1 = verts[i1 + 1], z1 = verts[i1 + 2];
    const x2 = verts[i2], y2 = verts[i2 + 1], z2 = verts[i2 + 2];
    vol += (
      x0 * (y1 * z2 - z1 * y2) +
      y0 * (z1 * x2 - x1 * z2) +
      z0 * (x1 * y2 - y1 * x2)
    ) / 6.0;
  }
  return vol;
}

function meshToManifold(vertArray, triArray) {
  const { Manifold, Mesh } = getWasm();
  const tris = new Uint32Array(triArray);
  const verts = new Float32Array(vertArray);
  if (signedVolume(verts, tris) < 0) {
    for (let i = 0; i < tris.length; i += 3) {
      const tmp = tris[i + 1];
      tris[i + 1] = tris[i + 2];
      tris[i + 2] = tmp;
    }
  }
  const mesh = new Mesh({ numProp: 3, vertProperties: verts, triVerts: tris });
  mesh.merge();
  return Manifold.ofMesh(mesh);
}

function buildClosedRingsManifold(rings) {
  const numRings = rings.length;
  const segs = rings[0].length;
  const verts = [];
  for (const ring of rings) {
    for (const p of ring) {
      verts.push(p[0], p[1], p[2]);
    }
  }
  const tris = [];
  for (let i = 0; i < numRings - 1; i++) {
    const r0 = i * segs;
    const r1 = (i + 1) * segs;
    for (let j = 0; j < segs; j++) {
      const jn = (j + 1) % segs;
      tris.push(r0 + j, r0 + jn, r1 + jn);
      tris.push(r0 + j, r1 + jn, r1 + j);
    }
  }

  // Cap start ring
  let sx = 0, sy = 0, sz = 0;
  for (let j = 0; j < segs; j++) {
    sx += rings[0][j][0]; sy += rings[0][j][1]; sz += rings[0][j][2];
  }
  const idxStart = verts.length / 3;
  verts.push(sx / segs, sy / segs, sz / segs);
  for (let j = 0; j < segs; j++) {
    const jn = (j + 1) % segs;
    tris.push(idxStart, jn, j);
  }

  // Cap end ring
  const lastRing = rings[numRings - 1];
  let ex = 0, ey = 0, ez = 0;
  for (let j = 0; j < segs; j++) {
    ex += lastRing[j][0]; ey += lastRing[j][1]; ez += lastRing[j][2];
  }
  const rLast = (numRings - 1) * segs;
  const idxEnd = verts.length / 3;
  verts.push(ex / segs, ey / segs, ez / segs);
  for (let j = 0; j < segs; j++) {
    const jn = (j + 1) % segs;
    tris.push(idxEnd, rLast + j, rLast + jn);
  }

  return meshToManifold(verts, tris);
}

// ---------------------------------------------------------------------------
// Core Part Wrapper
// ---------------------------------------------------------------------------
export class Part {
  constructor(manifold) {
    this._m = manifold;
  }

  get manifold() {
    return this._m;
  }

  isEmpty() {
    return this._m.isEmpty();
  }

  volume() {
    return this._m.volume();
  }

  boundingBox() {
    const bb = this._m.boundingBox();
    return {
      min: [bb.min[0], bb.min[1], bb.min[2]],
      max: [bb.max[0], bb.max[1], bb.max[2]],
    };
  }

  getMeshData() {
    const mesh = this._m.getMesh();
    const numProp = mesh.numProp;
    const count = mesh.vertProperties.length / numProp;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      positions[i * 3] = mesh.vertProperties[i * numProp];
      positions[i * 3 + 1] = mesh.vertProperties[i * numProp + 1];
      positions[i * 3 + 2] = mesh.vertProperties[i * numProp + 2];
    }
    const indices = new Uint32Array(mesh.triVerts);
    return { positions, indices };
  }

  // Boolean ops
  union(other) { return new Part(this._m.add(other._m)); }
  subtract(other) { return new Part(this._m.subtract(other._m)); }
  intersect(other) { return new Part(this._m.intersect(other._m)); }

  // Transforms (angles in degrees)
  translate(x = 0, y = 0, z = 0) {
    return new Part(this._m.translate([x, y, z]));
  }

  rotate(rx = 0, ry = 0, rz = 0) {
    return new Part(this._m.rotate([rx, ry, rz]));
  }

  scale(sx, sy = sx, sz = sx) {
    return new Part(this._m.scale([sx, sy, sz]));
  }

  mirror(normal = [1, 0, 0]) {
    return new Part(this._m.mirror(normal));
  }

  bisectFlat(planeCo, planeNo) {
    const n = vNorm(planeNo);
    const offset = vDot(planeCo, n);
    return new Part(this._m.trimByPlane(n, offset));
  }

  addFluff(strength = 0.85, scale = 3.5, seed = 0) {
    const refined = this._m.refine(2);
    const { positions, indices } = new Part(refined).getMeshData();
    const vCount = positions.length / 3;
    const normals = new Float32Array(positions.length);

    // Accumulate smooth vertex normals
    for (let i = 0; i < indices.length; i += 3) {
      const a = indices[i] * 3, b = indices[i + 1] * 3, c = indices[i + 2] * 3;
      const ab = [positions[b] - positions[a], positions[b + 1] - positions[a + 1], positions[b + 2] - positions[a + 2]];
      const ac = [positions[c] - positions[a], positions[c + 1] - positions[a + 1], positions[c + 2] - positions[a + 2]];
      const fn = vCross(ab, ac);
      for (const idx of [a, b, c]) {
        normals[idx] += fn[0];
        normals[idx + 1] += fn[1];
        normals[idx + 2] += fn[2];
      }
    }

    const freq = (2.0 * Math.PI) / Math.max(scale * 2.2, 0.5);
    const sOff = seed * 1.37;
    const displaced = new Float32Array(positions.length);

    for (let i = 0; i < vCount; i++) {
      const k = i * 3;
      const nx = normals[k], ny = normals[k + 1], nz = normals[k + 2];
      const nl = Math.hypot(nx, ny, nz) || 1;
      const vx = positions[k], vy = positions[k + 1], vz = positions[k + 2];
      const px = vx * freq + sOff;
      const py = vy * freq + sOff;
      const pz = vz * freq + sOff;

      const n1 = Math.sin(px + 0.7 * Math.cos(py)) * Math.cos(py + 0.7 * Math.sin(pz)) * Math.sin(pz + 0.5 * px);
      const n2 = Math.sin(2.1 * py - 1.3 * pz) * Math.cos(2.1 * pz + 1.1 * px);
      const n3 = Math.cos(3.3 * px + 2.7 * py - 1.9 * pz);
      const disp = (0.55 * n1 + 0.30 * n2 + 0.15 * n3) * (strength * 0.75);

      displaced[k] = vx + (nx / nl) * disp;
      displaced[k + 1] = vy + (ny / nl) * disp;
      displaced[k + 2] = vz + (nz / nl) * disp;
    }

    return new Part(meshToManifold(displaced, indices));
  }
}

// ---------------------------------------------------------------------------
// Primitives & Curves
// ---------------------------------------------------------------------------
export function unionAll(parts) {
  const valid = parts.filter((p) => p && !p.isEmpty());
  if (valid.length === 0) return new Part(getWasm().Manifold.cube([0, 0, 0]));
  if (valid.length === 1) return valid[0];
  return new Part(getWasm().Manifold.union(valid.map((p) => p.manifold)));
}

export function sphere(radius = 1.0, opts = {}) {
  const {
    center = [0, 0, 0],
    scale = [1, 1, 1],
    rotation = [0, 0, 0],
    segments = 40,
  } = opts;
  let p = new Part(getWasm().Manifold.sphere(radius, segments));
  if (typeof scale === "number") {
    if (scale !== 1) p = p.scale(scale);
  } else if (scale[0] !== 1 || scale[1] !== 1 || scale[2] !== 1) {
    p = p.scale(scale[0], scale[1], scale[2]);
  }
  if (rotation[0] || rotation[1] || rotation[2]) p = p.rotate(rotation[0], rotation[1], rotation[2]);
  if (center[0] || center[1] || center[2]) p = p.translate(center[0], center[1], center[2]);
  return p;
}

export function cylinder(radius, depth, opts = {}) {
  const {
    center = [0, 0, 0],
    rotation = [0, 0, 0],
    segments = 40,
    radiusTop = radius,
  } = opts;
  let p = new Part(getWasm().Manifold.cylinder(depth, radius, radiusTop, segments, true));
  if (rotation[0] || rotation[1] || rotation[2]) p = p.rotate(rotation[0], rotation[1], rotation[2]);
  if (center[0] || center[1] || center[2]) p = p.translate(center[0], center[1], center[2]);
  return p;
}

export function cone(radiusBottom, radiusTop, height, opts = {}) {
  return cylinder(radiusBottom, height, { ...opts, radiusTop });
}

export function box(sizeXyz, opts = {}) {
  const { center = [0, 0, 0], rotation = [0, 0, 0] } = opts;
  let p = new Part(getWasm().Manifold.cube(sizeXyz, true));
  if (rotation[0] || rotation[1] || rotation[2]) p = p.rotate(rotation[0], rotation[1], rotation[2]);
  if (center[0] || center[1] || center[2]) p = p.translate(center[0], center[1], center[2]);
  return p;
}

export function extrudePolygon(points2d, height, opts = {}) {
  const { center = [0, 0, 0], rotation = [0, 0, 0] } = opts;
  let p = new Part(getWasm().Manifold.extrude([points2d], height, 0, 0, 1, true));
  if (rotation[0] || rotation[1] || rotation[2]) p = p.rotate(rotation[0], rotation[1], rotation[2]);
  if (center[0] || center[1] || center[2]) p = p.translate(center[0], center[1], center[2]);
  return p;
}

export function torus(majorRadius, minorRadius, opts = {}) {
  const {
    center = [0, 0, 0],
    rotation = [0, 0, 0],
    majorSegs = 48,
    minorSegs = 24,
    zScale = 1.0,
  } = opts;
  const profile = [];
  for (let i = 0; i < minorSegs; i++) {
    const a = (2 * Math.PI * i) / minorSegs;
    profile.push([majorRadius + minorRadius * Math.cos(a), minorRadius * zScale * Math.sin(a)]);
  }
  let p = new Part(getWasm().Manifold.revolve([profile], majorSegs, 360));
  if (rotation[0] || rotation[1] || rotation[2]) p = p.rotate(rotation[0], rotation[1], rotation[2]);
  if (center[0] || center[1] || center[2]) p = p.translate(center[0], center[1], center[2]);
  return p;
}

export function torusArc(majorRadius, minorRadius, angleStart, angleEnd, opts = {}) {
  const {
    center = [0, 0, 0],
    steps = 6,
    minorSegs = 20,
    zScale = 1.0,
  } = opts;
  const rings = [];
  for (let i = 0; i <= steps; i++) {
    const theta = angleStart + (angleEnd - angleStart) * (i / steps);
    const ct = Math.cos(theta), st = Math.sin(theta);
    const ringCenter = [ct * majorRadius, st * majorRadius, 0];
    const radial = [ct, st, 0];
    const ring = [];
    for (let j = 0; j < minorSegs; j++) {
      const phi = (2 * Math.PI * j) / minorSegs;
      const cp = Math.cos(phi) * minorRadius;
      const sp = Math.sin(phi) * minorRadius * zScale;
      ring.push([
        center[0] + ringCenter[0] + radial[0] * cp,
        center[1] + ringCenter[1] + radial[1] * cp,
        center[2] + sp,
      ]);
    }
    rings.push(ring);
  }
  return new Part(buildClosedRingsManifold(rings));
}

export function loftSections(sections, opts = {}) {
  const { segs = 36, flattenTop = 0.0 } = opts;
  const rings = [];
  for (const [y, zc, rx, rz] of sections) {
    const ring = [];
    for (let j = 0; j < segs; j++) {
      const ang = (2 * Math.PI * j) / segs;
      const ca = Math.cos(ang), sa = Math.sin(ang);
      let z = zc + sa * rz;
      if (flattenTop > 0 && sa > 0) {
        z -= flattenTop * rz * (sa * sa);
      }
      ring.push([ca * rx, y, z]);
    }
    rings.push(ring);
  }
  return new Part(buildClosedRingsManifold(rings));
}

export function bezierPoint(p0, p1, p2, p3, t) {
  const u = 1 - t;
  const b0 = u * u * u;
  const b1 = 3 * u * u * t;
  const b2 = 3 * u * t * t;
  const b3 = t * t * t;
  return [
    b0 * p0[0] + b1 * p1[0] + b2 * p2[0] + b3 * p3[0],
    b0 * p0[1] + b1 * p1[1] + b2 * p2[1] + b3 * p3[1],
    b0 * p0[2] + b1 * p1[2] + b2 * p2[2] + b3 * p3[2],
  ];
}

export function bezierTangent(p0, p1, p2, p3, t) {
  const u = 1 - t;
  const d0 = vScale(vSub(p1, p0), 3 * u * u);
  const d1 = vScale(vSub(p2, p1), 6 * u * t);
  const d2 = vScale(vSub(p3, p2), 3 * t * t);
  return vNorm(vAdd(vAdd(d0, d1), d2));
}

export function sweepBezier(p0, p1, p2, p3, radiusFn, opts = {}) {
  const {
    rings = 30,
    segs = 36,
    refVec = [0, 1, 0],
    tStart = 0.0,
    tEnd = 1.0,
  } = opts;
  const ringList = [];
  for (let i = 0; i <= rings; i++) {
    const t = tStart + (tEnd - tStart) * (i / rings);
    const center = bezierPoint(p0, p1, p2, p3, t);
    const tan = bezierTangent(p0, p1, p2, p3, t);
    let n = vCross(tan, refVec);
    if (vLen(n) < 1e-6) n = vCross(tan, [1, 0, 0]);
    n = vNorm(n);
    const b = vNorm(vCross(tan, n));
    const r = radiusFn(t);
    const ring = [];
    for (let j = 0; j < segs; j++) {
      const ang = (2 * Math.PI * j) / segs;
      const ca = Math.cos(ang) * r, sa = Math.sin(ang) * r;
      ring.push([
        center[0] + n[0] * ca + b[0] * sa,
        center[1] + n[1] * ca + b[1] * sa,
        center[2] + n[2] * ca + b[2] * sa,
      ]);
    }
    ringList.push(ring);
  }
  return new Part(buildClosedRingsManifold(ringList));
}

export function sweepBezierRibbon(p0, p1, p2, p3, width, thickness, opts = {}) {
  const {
    steps = 6,
    profileSegs = 16,
    tStart = 0.0,
    tEnd = 1.0,
    forward = [0, -1, 0],
  } = opts;
  const ringList = [];
  for (let i = 0; i <= steps; i++) {
    const t = tStart + (tEnd - tStart) * (i / steps);
    const pt = bezierPoint(p0, p1, p2, p3, t);
    const tan = bezierTangent(p0, p1, p2, p3, t);
    let side = vCross(tan, forward);
    if (vLen(side) < 1e-6) side = vCross(tan, [1, 0, 0]);
    side = vNorm(side);
    const normal = vNorm(vCross(side, tan));
    const ring = [];
    for (let j = 0; j < profileSegs; j++) {
      const ang = (2 * Math.PI * j) / profileSegs;
      const ca = Math.cos(ang) * width * 0.5;
      const sa = Math.sin(ang) * thickness * 0.5;
      ring.push([
        pt[0] + side[0] * ca + normal[0] * sa,
        pt[1] + side[1] * ca + normal[1] * sa,
        pt[2] + side[2] * ca + normal[2] * sa,
      ]);
    }
    ringList.push(ring);
  }
  return new Part(buildClosedRingsManifold(ringList));
}

// ---------------------------------------------------------------------------
// Standardized Swappable Duck Mount Helpers
// ---------------------------------------------------------------------------
export function hatSocketCutter(tol = TOL, depth = 12.0) {
  return cylinder(PEG_RADIUS + tol, depth, { center: [0.0, -12.8, 50.5], segments: 40 });
}

export function neckSocketCutter(tol = TOL, depth = 12.0) {
  return cylinder(PEG_RADIUS + tol, depth, { center: [0.0, -12.2, 31.0], segments: 40 });
}

export function makeHatMount(hatPart, tol = TOL, flatZ = 46.8) {
  return hatPart.bisectFlat([0, 0, flatZ], [0, 0, 1]).subtract(hatSocketCutter(tol));
}

// ---------------------------------------------------------------------------
// Multi-Plate Assembly
// ---------------------------------------------------------------------------
export class Assembly {
  constructor(title = "Modular Santa Duck", description = "Creality K3 4-color modular assembly.") {
    this.title = title;
    this.description = description;
    this.parts = [];
  }

  add(name, part, color, plate, explodedOffset = [0, 0, 0]) {
    const filament = resolveColor(color);
    const item = { name, part, color: filament.key, filament, plate, explodedOffset };
    this.parts.push(item);
    return item;
  }

  plateNames() {
    const seen = new Set();
    const list = [];
    for (const p of this.parts) {
      if (!seen.has(p.plate)) {
        seen.add(p.plate);
        list.push(p.plate);
      }
    }
    return list;
  }

  partsForPlate(plateName) {
    return this.parts.filter((p) => p.plate === plateName);
  }

  plateSummary() {
    const [bx, by, bz] = CREALITY_K3_BUILD_VOLUME_MM;
    return this.plateNames().map((plateName) => {
      const pParts = this.partsForPlate(plateName);
      const colorCheck = validatePlateColors(plateName, pParts.map((p) => p.color));
      const bbs = pParts.filter((p) => !p.part.isEmpty()).map((p) => p.part.boundingBox());
      let dims = [0, 0, 0];
      if (bbs.length) {
        const minPt = [0, 1, 2].map((i) => Math.min(...bbs.map((b) => b.min[i])));
        const maxPt = [0, 1, 2].map((i) => Math.max(...bbs.map((b) => b.max[i])));
        dims = [0, 1, 2].map((i) => Number((maxPt[i] - minPt[i]).toFixed(2)));
      }
      const totalVolCm3 = Number((pParts.reduce((s, p) => s + p.part.volume(), 0) / 1000).toFixed(2));
      const estGrams = Number((totalVolCm3 * 1.24 * 0.35).toFixed(1));
      return {
        ...colorCheck,
        part_count: pParts.length,
        parts: pParts.map((p) => ({
          name: p.name,
          color: p.filament.key,
          hex: p.filament.hex,
          volume_cm3: Number((p.part.volume() / 1000).toFixed(2)),
          watertight: !p.part.isEmpty(),
        })),
        dimensions_mm: { x: dims[0], y: dims[1], z: dims[2] },
        fits_k3_bed: dims[0] <= bx && dims[1] <= by && dims[2] <= bz,
        volume_cm3: totalVolCm3,
        est_filament_g: estGrams,
      };
    });
  }
}
