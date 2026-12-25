/**
 * Built-in starter presets, swappable demos, and AI copy-paste prompt generator
 * for Duck Studio (GitHub Pages static WASM edition).
 */

import {
  Assembly,
  PEG_RADIUS,
  TOL,
  box,
  cone,
  cylinder,
  extrudePolygon,
  hatSocketCutter,
  loftSections,
  makeHatMount,
  neckSocketCutter,
  sphere,
  sweepBezier,
  sweepBezierRibbon,
  torus,
  torusArc,
  unionAll,
} from "./geometry.js";
import { DEFAULT_PALETTE } from "./palette.js";

export function buildSantaDuck(tol = TOL, pegRadius = PEG_RADIUS) {
  const asm = new Assembly(
    "Santa Rubber Duck",
    "5-plate modular rubber duck with standardized 10 mm swappable mounts for Creality K3."
  );

  // PLATE 1: PLAIN BODY (1-COLOR YELLOW) + NECK PEG
  let body = sphere(1.0, { center: [0, 4.5, 12.5], scale: [23.0, 29.0, 18.5], segments: 44 });
  const tail = loftSections(
    [
      [16.0, 14.5, 19.0, 12.5],
      [24.0, 16.5, 17.5, 10.5],
      [31.0, 20.0, 14.0, 7.5],
      [36.5, 24.5, 10.0, 4.5],
      [40.5, 28.5, 5.5, 2.2],
    ],
    { segs: 36, flattenTop: 0.15 }
  );
  body = body.union(tail);

  for (const xSign of [-1, 1]) {
    const wing = sphere(1.0, {
      center: [xSign * 19.5, 4.5, 15.5],
      scale: [5.5, 15.5, 8.5],
      rotation: [8.0, xSign * -12.0, xSign * -8.0],
      segments: 32,
    });
    body = body.union(wing);
  }

  body = body.subtract(cylinder(11.0, 10.0, { center: [0, -12.2, 31.5], segments: 40 }));
  body = body.union(cylinder(pegRadius, 14.0, { center: [0, -12.2, 29.5], segments: 40 }));
  body = body.bisectFlat([0, 0, 0], [0, 0, 1]);
  asm.add("Body_Yellow", body, "yellow", "Plate1_Body_Yellow", [0, 0, 0]);

  // PLATE 3: SEPARATE BEAK (ORANGE, FLAT-BACKED)
  const beakTop = sphere(1.0, {
    center: [0, -29.8, 35.8],
    scale: [8.0, 8.8, 3.2],
    rotation: [-5.0, 0, 0],
    segments: 32,
  });
  const beakBot = sphere(1.0, {
    center: [0, -28.4, 33.2],
    scale: [6.6, 7.2, 2.5],
    rotation: [10.0, 0, 0],
    segments: 32,
  });
  const beak = beakTop.union(beakBot).bisectFlat([0, -26.5, 0], [0, -1, 0]);
  asm.add("Beak_Orange", beak, "orange", "Plate3_Beak_Orange", [0, -18, 30]);

  // PLATE 2: 3-COLOR HEAD (YELLOW/WHITE/BLACK) + HAT PEG
  let head = sphere(15.5, { center: [0, -14.0, 38.0], scale: [1.0, 1.02, 0.96], segments: 44 });
  head = head.bisectFlat([0, 0, 26.5], [0, 0, 1]);
  head = head.bisectFlat([0, 0, 46.8], [0, 0, -1]);
  head = head.union(cylinder(pegRadius, 10.0, { center: [0, -12.8, 49.8], segments: 40 }));
  head = head.subtract(neckSocketCutter(tol, 12.0));

  const bc = [0.0, -28.5, 34.8];
  const beakCutter = beak
    .translate(-bc[0], -bc[1], -bc[2])
    .scale(1.06, 1.05, 1.08)
    .translate(bc[0], bc[1], bc[2]);
  head = head.subtract(beakCutter);

  const eyeW = unionAll([-1, 1].map((s) => sphere(3.0, { center: [s * 7.2, -26.8, 41.2], segments: 24 })));
  const eyeB = unionAll([-1, 1].map((s) => sphere(1.9, { center: [s * 8.1, -28.6, 41.6], segments: 20 })));

  asm.add("Head_Yellow", head, "yellow", "Plate2_Head_3Color", [0, 0, 30]);
  asm.add("Head_White", eyeW, "white", "Plate2_Head_3Color", [0, 0, 30]);
  asm.add("Head_Black", eyeB, "black", "Plate2_Head_3Color", [0, 0, 30]);

  // PLATE 4: SWAPPABLE SANTA HAT (2-COLOR: RED + WHITE)
  const hatP0 = [0.0, -12.8, 46.2];
  const hatP1 = [3.0, -9.5, 67.5];
  const hatP2 = [17.0, -4.5, 64.0];
  const hatP3 = [16.8, -6.5, 52.0];

  let hatRed = sweepBezier(hatP0, hatP1, hatP2, hatP3, (t) => 13.8 * Math.pow(1 - t, 0.85) + 1.8, {
    rings: 28,
    segs: 32,
  });
  hatRed = hatRed.bisectFlat([0, 0, 46.8], [0, 0, 1]).subtract(hatSocketCutter(tol, 12.0));

  const brim = torus(14.2, 3.6, { center: [0, -12.8, 47.2], majorSegs: 40, minorSegs: 18 })
    .addFluff(0.9, 3.5, 1);
  const pom = sphere(5.4, { center: hatP3, segments: 24 }).addFluff(0.9, 3.2, 2);
  const hatWhite = brim.union(pom).bisectFlat([0, 0, 46.8], [0, 0, 1]);

  asm.add("Hat_Red", hatRed, "red", "Plate4_Hat_2Color", [0, 0, 52]);
  asm.add("Hat_White", hatWhite, "white", "Plate4_Hat_2Color", [0, 0, 52]);

  // PLATE 5: SWAPPABLE WINTER SCARF (3-COLOR: RED + GREEN + WHITE)
  const collarCenter = [0.0, -13.0, 24.8];
  const numStripes = 12;
  const overlap = 0.015;
  const cRed = [], cGreen = [];

  for (let s = 0; s < numStripes; s++) {
    const a0 = (2 * Math.PI * s) / numStripes - overlap;
    const a1 = (2 * Math.PI * (s + 1)) / numStripes + overlap;
    const seg = torusArc(15.5, 3.1, a0, a1, {
      center: collarCenter,
      steps: 6,
      minorSegs: 18,
      zScale: 1.1,
    });
    (s % 2 === 0 ? cRed : cGreen).push(seg);
  }

  const collarR = unionAll(cRed).bisectFlat([0, 0, 22.0], [0, 0, 1]);
  const collarG = unionAll(cGreen)
    .bisectFlat([0, 0, 22.0], [0, 0, 1])
    .subtract(box([3.6 + tol * 2, 5.8, 2.4 + tol * 2], { center: [4.0, -30.1, 24.8] }));

  const scarfP0 = [4.0, -32.2, 26.8];
  const scarfP1 = [4.0, -32.3, 20.0];
  const scarfP2 = [4.0, -32.3, 13.0];
  const scarfP3 = [4.0, -32.2, 7.0];

  const numTailStripes = 5;
  const tailOverlap = 0.012;
  const tRed = [], tGreen = [];
  for (let s = 0; s < numTailStripes; s++) {
    const t0 = Math.max(0, s / numTailStripes - tailOverlap);
    const t1 = Math.min(1, (s + 1) / numTailStripes + tailOverlap);
    const seg = sweepBezierRibbon(scarfP0, scarfP1, scarfP2, scarfP3, 6.2, 2.8, {
      steps: 5,
      profileSegs: 14,
      tStart: t0,
      tEnd: t1,
    });
    (s % 2 === 0 ? tGreen : tRed).push(seg);
  }
  tGreen.push(box([3.6, 4.4, 2.4], { center: [4.0, -29.8, 24.8] }));

  const fringe = unionAll(
    [-2.0, 0.0, 2.0].map((xOff) =>
      cylinder(0.85, 3.0, { center: [scarfP3[0] + xOff, scarfP3[1], scarfP3[2] - 1.2], segments: 14 })
    )
  );

  asm.add("ScarfCollar_Red", collarR, "red", "Plate5_Scarf_3Color", [0, 0, 14]);
  asm.add("ScarfCollar_Green", collarG, "green", "Plate5_Scarf_3Color", [0, 0, 14]);
  asm.add("ScarfTail_Red", unionAll(tRed), "red", "Plate5_Scarf_3Color", [0, -18, 14]);
  asm.add("ScarfTail_Green", unionAll(tGreen), "green", "Plate5_Scarf_3Color", [0, -18, 14]);
  asm.add("ScarfTail_White", fringe, "white", "Plate5_Scarf_3Color", [0, -18, 14]);

  return asm;
}

export function buildBaseDuckOnly(tol = TOL, pegRadius = PEG_RADIUS) {
  const full = buildSantaDuck(tol, pegRadius);
  const asm = new Assembly(
    "Modular Base Duck",
    "Core 3-plate rubber duck (Body, Head, Beak) with open 10 mm hat & neck mounts."
  );
  for (const cp of full.parts) {
    if (["Plate1_Body_Yellow", "Plate2_Head_3Color", "Plate3_Beak_Orange"].includes(cp.plate)) {
      asm.parts.push(cp);
    }
  }
  return asm;
}

export const PRESET_SCRIPTS = {
  santa_duck: {
    id: "santa_duck",
    name: "Santa Rubber Duck (5 Plates)",
    description: "Full 5-plate modular Santa Duck with drooping fluffy hat and striped scarf.",
    code: `// Santa Rubber Duck (5 Modular Creality K3 Plates)
function buildModel(tol = 0.20, pegRadius = 5.0) {
  return buildSantaDuck(tol, pegRadius);
}`,
  },
  base_duck: {
    id: "base_duck",
    name: "Base Duck Only (3 Plates)",
    description: "Core Body, Head, and Beak plates with exposed 10 mm standardized mounts.",
    code: `// Modular Base Duck (3 Core Plates) — ready for custom accessories
function buildModel(tol = 0.20, pegRadius = 5.0) {
  const asm = buildBaseDuckOnly(tol, pegRadius);

  // Example: add your own swappable hat on Plate 4 using makeHatMount(part, tol)
  // const brim = cylinder(16.5, 3.0, { center: [0, -12.8, 48.3] });
  // const crown = cylinder(11.0, 14.0, { center: [0, -12.8, 55.0] });
  // asm.add("TopHat_Black", makeHatMount(brim.union(crown), tol), "black", "Plate4_TopHat", [0, 0, 52]);

  return asm;
}`,
  },
};

export const QUICK_TEMPLATES = {
  wizard_hat: {
    label: "Wizard Hat + Star",
    description: "Swappable 2-color pointed blue wizard hat with gold band & star on Plate 4.",
    code: `// Wizard Rubber Duck — Base Duck + Swappable 2-Color Wizard Hat
function buildModel(tol = 0.20, pegRadius = 5.0) {
  const asm = buildBaseDuckOnly(tol, pegRadius);
  asm.title = "Wizard Rubber Duck";

  const brim = cylinder(20.0, 3.2, { center: [0, -12.8, 48.4], segments: 48 });
  const hatCone = sweepBezier(
    [0, -12.8, 47.0],
    [-2.0, -11.0, 66.0],
    [10.0, -7.0, 74.0],
    [15.5, -5.0, 67.5],
    (t) => 12.2 * Math.pow(1 - t, 1.1) + 0.9,
    { rings: 30, segs: 34 }
  );
  const wizardBlue = makeHatMount(brim.union(hatCone), tol, 46.8);

  const band = torus(12.4, 1.6, { center: [0, -12.8, 50.6], majorSegs: 44, minorSegs: 16 });
  const starPts = [];
  for (let i = 0; i < 10; i++) {
    const ang = ((i * 36 - 90) * Math.PI) / 180;
    const r = i % 2 === 0 ? 4.2 : 1.8;
    starPts.push([r * Math.cos(ang), r * Math.sin(ang)]);
  }
  const star = extrudePolygon(starPts, 2.0, { center: [0, -23.6, 56.5], rotation: [82, 0, 0] });
  const wizardGold = band.union(star).bisectFlat([0, 0, 46.8], [0, 0, 1]);

  asm.add("WizardHat_Blue", wizardBlue, "blue", "Plate4_WizardHat_2Color", [0, 0, 52]);
  asm.add("WizardHat_Gold", wizardGold, "gold", "Plate4_WizardHat_2Color", [0, 0, 52]);
  return asm;
}`,
  },
  royal_crown: {
    label: "Royal Gold Crown",
    description: "Swappable 2-color gold & red-gem crown with standardized 10 mm hat socket.",
    code: `// Royal Rubber Duck — Base Duck + Swappable 2-Color Gold Crown
function buildModel(tol = 0.20, pegRadius = 5.0) {
  const asm = buildBaseDuckOnly(tol, pegRadius);
  asm.title = "Royal Rubber Duck";

  const cx = 0, cy = -12.8;
  const band = cylinder(13.5, 7.0, { center: [cx, cy, 50.3], segments: 44 })
    .subtract(cylinder(9.8, 9.0, { center: [cx, cy, 52.0], segments: 44 }));

  const spires = [];
  const gems = [];
  for (let i = 0; i < 8; i++) {
    const ang = (2 * Math.PI * i) / 8;
    const px = cx + Math.cos(ang) * 11.7;
    const py = cy + Math.sin(ang) * 11.7;
    spires.push(cone(2.8, 0.7, 8.5, { center: [px, py, 57.2], segments: 16 }));
    spires.push(sphere(1.5, { center: [px, py, 61.8], segments: 18 }));
    if (i % 2 === 0) {
      gems.push(sphere(1.7, { center: [cx + Math.cos(ang) * 13.6, cy + Math.sin(ang) * 13.6, 50.5], segments: 18 }));
    }
  }

  const floorCap = cylinder(12.8, 8.5, { center: [cx, cy, 51.0], segments: 44 });
  const crownGold = makeHatMount(unionAll([band, floorCap, ...spires]), tol, 46.8);

  asm.add("Crown_Gold", crownGold, "gold", "Plate4_Crown_2Color", [0, 0, 52]);
  asm.add("Crown_Gems_Red", unionAll(gems), "red", "Plate4_Crown_2Color", [0, 0, 52]);
  return asm;
}`,
  },
  top_hat_bowtie: {
    label: "Top Hat + Bowtie",
    description: "Swappable black top hat with red ribbon + white collar & red bowtie.",
    code: `// Gentleman Rubber Duck — Top Hat + Swappable Bowtie Collar
function buildModel(tol = 0.20, pegRadius = 5.0) {
  const asm = buildBaseDuckOnly(tol, pegRadius);
  asm.title = "Gentleman Rubber Duck";

  const cx = 0, cy = -12.8;
  const brim = cylinder(18.0, 2.8, { center: [cx, cy, 48.2], segments: 44 });
  const crown = cylinder(11.2, 17.0, { center: [cx, cy, 56.5], radiusTop: 12.4, segments: 44 });
  const hatBlack = makeHatMount(brim.union(crown), tol, 46.8);
  const ribbon = cylinder(11.9, 3.2, { center: [cx, cy, 51.2], segments: 44 })
    .subtract(cylinder(10.5, 4.0, { center: [cx, cy, 51.2], segments: 44 }));

  asm.add("TopHat_Black", hatBlack, "black", "Plate4_TopHat_2Color", [0, 0, 52]);
  asm.add("TopHat_Ribbon_Red", ribbon, "red", "Plate4_TopHat_2Color", [0, 0, 52]);

  const collar = torus(15.4, 2.6, { center: [0, -13.0, 24.8], majorSegs: 44, minorSegs: 18 })
    .bisectFlat([0, 0, 22.5], [0, 0, 1]);
  const bowL = cone(4.2, 1.5, 7.0, { center: [-4.2, -30.2, 25.0], rotation: [0, 90, 0], segments: 24 });
  const bowR = cone(4.2, 1.5, 7.0, { center: [4.2, -30.2, 25.0], rotation: [0, -90, 0], segments: 24 });
  const knot = sphere(2.4, { center: [0, -30.5, 25.0], segments: 22 });
  const bowtie = bowL.union(bowR).union(knot).bisectFlat([0, 0, 22.5], [0, 0, 1]);

  asm.add("Collar_White", collar, "white", "Plate5_Bowtie_2Color", [0, 0, 14]);
  asm.add("Bowtie_Red", bowtie, "red", "Plate5_Bowtie_2Color", [0, -8, 14]);
  return asm;
}`,
  },
};

export function buildAIPrompt(userGoal, currentCode) {
  const paletteList = Object.keys(DEFAULT_PALETTE).join(", ");
  return `You are helping me design a 3D-printable model for my Creality K3 (4-color FDM printer) inside Duck Studio.

### Task
${userGoal}

### Rules & Coordinate System (1.0 = 1 mm, Z-up, front faces -Y)
- Max 4 filament colors per plate! Split into multiple plates if needed.
- Flatten bottoms with \`.bisectFlat([0, 0, z], [0, 0, 1])\` for support-free printing.
- Modular Duck Mounts:
  - Body neck pad at Z = 26.5, peg at [0, -12.2] (radius 5.0 mm).
  - Head crown flat at Z = 46.8, hat peg at [0, -12.8] (radius 5.0 mm, rises to Z = 54.8).
  - For ANY swappable hat, wrap the hat body in \`makeHatMount(part, tol, 46.8)\` so it sits flush on Z = 46.8 and has the standardized 10 mm + tol socket.
  - Neck collar/scarf centers at [0, -13.0, 24.8] with inner radius >= 12.4 mm and flat bottom at Z = 22.0.

### Pre-loaded JavaScript Geometry SDK (no imports needed)
- \`new Assembly(title, description)\` with \`.add(name, part, color, plate, explodedOffset)\`
- \`buildBaseDuckOnly(tol, pegRadius)\` -> core 3-plate duck (Body, Head, Beak)
- \`buildSantaDuck(tol, pegRadius)\` -> full 5-plate Santa Duck
- Primitives (return \`Part\` with \`.union(p)\`, \`.subtract(p)\`, \`.intersect(p)\`, \`.translate(x,y,z)\`, \`.rotate(rx,ry,rz)\` in degrees, \`.scale(sx,sy,sz)\`, \`.mirror([nx,ny,nz])\`, \`.bisectFlat(planeCo, planeNo)\`, \`.addFluff(strength, scale, seed)\`):
  - \`sphere(radius, { center, scale, rotation, segments })\`
  - \`cylinder(radius, depth, { center, rotation, segments, radiusTop })\`
  - \`cone(radiusBottom, radiusTop, height, { center, rotation, segments })\`
  - \`box([sx, sy, sz], { center, rotation })\`
  - \`torus(majorR, minorR, { center, rotation, majorSegs, minorSegs, zScale })\`
  - \`torusArc(majorR, minorR, angleStart, angleEnd, { center, steps, minorSegs, zScale })\`
  - \`loftSections([[y, zc, rx, rz], ...], { segs, flattenTop })\`
  - \`extrudePolygon([[x,y], ...], height, { center, rotation })\`
  - \`sweepBezier(p0, p1, p2, p3, (t) => r, { rings, segs, refVec })\`
  - \`sweepBezierRibbon(p0, p1, p2, p3, width, thickness, { steps, profileSegs, tStart, tEnd })\`
  - \`unionAll([p1, p2, ...])\`
  - \`makeHatMount(part, tol, 46.8)\`, \`hatSocketCutter(tol, depth)\`, \`neckSocketCutter(tol, depth)\`
- Filament colors: ${paletteList} (or any "#RRGGBB" hex).

### Current Script
\`\`\`javascript
${currentCode}
\`\`\`

### Output Format
Return a single \`\`\`javascript code block defining \`function buildModel(tol = 0.20, pegRadius = 5.0)\` that returns an \`Assembly\`.`;
}

export function buildRepairPrompt(errorMsg, brokenCode) {
  return `My Duck Studio JavaScript model failed to build with this error:

${errorMsg}

Here is the script:
\`\`\`javascript
${brokenCode}
\`\`\`

Please fix the error and return the complete corrected \`\`\`javascript code block defining \`function buildModel(tol = 0.20, pegRadius = 5.0)\` returning an \`Assembly\`.`;
}
