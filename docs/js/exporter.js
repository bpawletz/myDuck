/**
 * Browser-side Creality K3 multi-color 3MF, per-color binary STL, and full bundle ZIP exporter.
 * Uses JSZip from CDN — zero backend required.
 */

import JSZip from "https://cdn.jsdelivr.net/npm/jszip@3.10.1/+esm";

const CONTENT_TYPES_XML = `<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />
  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" />
</Types>
`;

const RELS_XML = `<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" />
</Relationships>
`;

function escapeXml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function safeFilename(name) {
  return String(name || "model").replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^_+|_+$/g, "") || "model";
}

function getShiftedPlateMeshes(assembly, plateName, centerXy = false) {
  const parts = assembly.partsForPlate(plateName).filter((p) => !p.part.isEmpty());
  if (!parts.length) throw new Error(`Plate '${plateName}' has no parts.`);

  const raw = parts.map((cp) => ({
    cp,
    mesh: cp.part.getMeshData(),
    bb: cp.part.boundingBox(),
  }));

  const minZ = Math.min(...raw.map((r) => r.bb.min[2]));
  let shiftX = 0;
  let shiftY = 0;
  if (centerXy) {
    const minX = Math.min(...raw.map((r) => r.bb.min[0]));
    const maxX = Math.max(...raw.map((r) => r.bb.max[0]));
    const minY = Math.min(...raw.map((r) => r.bb.min[1]));
    const maxY = Math.max(...raw.map((r) => r.bb.max[1]));
    shiftX = -(minX + maxX) * 0.5;
    shiftY = -(minY + maxY) * 0.5;
  }

  return raw.map(({ cp, mesh }) => {
    const shiftedPos = new Float32Array(mesh.positions.length);
    for (let i = 0; i < mesh.positions.length; i += 3) {
      shiftedPos[i] = mesh.positions[i] + shiftX;
      shiftedPos[i + 1] = mesh.positions[i + 1] + shiftY;
      shiftedPos[i + 2] = mesh.positions[i + 2] - minZ;
    }
    return { cp, positions: shiftedPos, indices: mesh.indices };
  });
}

function buildBinarySTL(positions, indices) {
  const triCount = indices.length / 3;
  const buf = new ArrayBuffer(84 + triCount * 50);
  const view = new DataView(buf);
  const header = "Duck Studio Binary STL (mm) - Creality K3";
  for (let i = 0; i < header.length; i++) {
    view.setUint8(i, header.charCodeAt(i));
  }
  view.setUint32(80, triCount, true);

  let offset = 84;
  for (let t = 0; t < triCount; t++) {
    const i0 = indices[t * 3] * 3;
    const i1 = indices[t * 3 + 1] * 3;
    const i2 = indices[t * 3 + 2] * 3;

    const ax = positions[i0], ay = positions[i0 + 1], az = positions[i0 + 2];
    const bx = positions[i1], by = positions[i1 + 1], bz = positions[i1 + 2];
    const cx = positions[i2], cy = positions[i2 + 1], cz = positions[i2 + 2];

    const ux = bx - ax, uy = by - ay, uz = bz - az;
    const vx = cx - ax, vy = cy - ay, vz = cz - az;
    let nx = uy * vz - uz * vy;
    let ny = uz * vx - ux * vz;
    let nz = ux * vy - uy * vx;
    const nl = Math.hypot(nx, ny, nz) || 1;
    nx /= nl; ny /= nl; nz /= nl;

    view.setFloat32(offset, nx, true); offset += 4;
    view.setFloat32(offset, ny, true); offset += 4;
    view.setFloat32(offset, nz, true); offset += 4;

    view.setFloat32(offset, ax, true); offset += 4;
    view.setFloat32(offset, ay, true); offset += 4;
    view.setFloat32(offset, az, true); offset += 4;

    view.setFloat32(offset, bx, true); offset += 4;
    view.setFloat32(offset, by, true); offset += 4;
    view.setFloat32(offset, bz, true); offset += 4;

    view.setFloat32(offset, cx, true); offset += 4;
    view.setFloat32(offset, cy, true); offset += 4;
    view.setFloat32(offset, cz, true); offset += 4;

    view.setUint16(offset, 0, true); offset += 2;
  }
  return new Uint8Array(buf);
}

export async function exportPlate3MF(assembly, plateName, centerXy = true) {
  const shifted = getShiftedPlateMeshes(assembly, plateName, centerXy);

  const colorIndex = new Map();
  const uniqueColors = [];
  for (const { cp } of shifted) {
    if (!colorIndex.has(cp.filament.key)) {
      colorIndex.set(cp.filament.key, uniqueColors.length);
      uniqueColors.push(cp.filament);
    }
  }

  const lines = [
    `<?xml version="1.0" encoding="UTF-8"?>`,
    `<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">`,
    `  <metadata name="Title">${escapeXml(assembly.title + " - " + plateName)}</metadata>`,
    `  <metadata name="Application">Duck Studio (Creality K3 4-Color Exporter)</metadata>`,
    `  <resources>`,
    `    <basematerials id="1">`,
  ];

  uniqueColors.forEach((fil, idx) => {
    lines.push(`      <base name="${escapeXml(`Slot ${idx + 1} - ${fil.name}`)}" displaycolor="${fil.hex}FF" />`);
  });
  lines.push(`    </basematerials>`);

  const partIds = [];
  let nextId = 2;
  for (const { cp, positions, indices } of shifted) {
    const oid = nextId++;
    partIds.push(oid);
    const pindex = colorIndex.get(cp.filament.key);
    lines.push(`    <object id="${oid}" name="${escapeXml(cp.name)}" type="model" pid="1" pindex="${pindex}">`);
    lines.push(`      <mesh>`);
    lines.push(`        <vertices>`);
    for (let i = 0; i < positions.length; i += 3) {
      lines.push(`          <vertex x="${positions[i].toFixed(4)}" y="${positions[i + 1].toFixed(4)}" z="${positions[i + 2].toFixed(4)}" />`);
    }
    lines.push(`        </vertices>`);
    lines.push(`        <triangles>`);
    for (let i = 0; i < indices.length; i += 3) {
      lines.push(`          <triangle v1="${indices[i]}" v2="${indices[i + 1]}" v3="${indices[i + 2]}" />`);
    }
    lines.push(`        </triangles>`);
    lines.push(`      </mesh>`);
    lines.push(`    </object>`);
  }

  const parentId = nextId;
  lines.push(`    <object id="${parentId}" name="${escapeXml(plateName)}" type="model">`);
  lines.push(`      <components>`);
  for (const oid of partIds) {
    lines.push(`        <component objectid="${oid}" />`);
  }
  lines.push(`      </components>`);
  lines.push(`    </object>`);
  lines.push(`  </resources>`);
  lines.push(`  <build>`);
  lines.push(`    <item objectid="${parentId}" />`);
  lines.push(`  </build>`);
  lines.push(`</model>`);

  const zip = new JSZip();
  zip.file("[Content_Types].xml", CONTENT_TYPES_XML);
  zip.file("_rels/.rels", RELS_XML);
  zip.file("3D/3dmodel.model", lines.join("\n"));
  return zip.generateAsync({ type: "blob", compression: "DEFLATE" });
}

export async function exportPlateSTLZip(assembly, plateName) {
  const shifted = getShiftedPlateMeshes(assembly, plateName, false);
  const zip = new JSZip();
  for (const { cp, positions, indices } of shifted) {
    zip.file(`${cp.name}.stl`, buildBinarySTL(positions, indices));
  }
  return zip.generateAsync({ type: "blob", compression: "DEFLATE" });
}

export async function exportAllBundleZip(assembly) {
  const zip = new JSZip();
  zip.file("creality_k3_manifest.json", JSON.stringify(assembly.plateSummary(), null, 2));
  for (const plateName of assembly.plateNames()) {
    const mfBlob = await exportPlate3MF(assembly, plateName, true);
    zip.file(`3mf/${plateName}.3mf`, mfBlob);
    const shifted = getShiftedPlateMeshes(assembly, plateName, false);
    for (const { cp, positions, indices } of shifted) {
      zip.file(`stl/${plateName}/${cp.name}.stl`, buildBinarySTL(positions, indices));
    }
  }
  return zip.generateAsync({ type: "blob", compression: "DEFLATE" });
}

export function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}
