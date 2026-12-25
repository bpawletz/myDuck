"""Multi-color 3MF, per-color STL, and Three.js GLB exporters for Creality K3."""

from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ET
import zipfile
from typing import Dict, List, Optional, Tuple

import numpy as np
import trimesh

from duckstudio.geometry import Assembly, ColoredPart

# Standard 3MF OPC XML boilerplate
CONTENT_TYPES_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml" />
  <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml" />
</Types>
"""

RELS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" />
</Relationships>
"""


def _plate_meshes_flush_z0(
    parts: List[ColoredPart], center_xy: bool = False
) -> List[Tuple[ColoredPart, trimesh.Trimesh]]:
    """Convert plate parts to trimesh and drop the whole plate flush to Z = 0."""
    meshes = [(cp, cp.part.to_trimesh()) for cp in parts if not cp.part.is_empty()]
    if not meshes:
        return []

    min_z = min(float(tm.bounds[0][2]) for _, tm in meshes)
    shift_x, shift_y = 0.0, 0.0
    if center_xy:
        min_x = min(float(tm.bounds[0][0]) for _, tm in meshes)
        max_x = max(float(tm.bounds[1][0]) for _, tm in meshes)
        min_y = min(float(tm.bounds[0][1]) for _, tm in meshes)
        max_y = max(float(tm.bounds[1][1]) for _, tm in meshes)
        shift_x = -(min_x + max_x) * 0.5
        shift_y = -(min_y + max_y) * 0.5

    shifted = []
    for cp, tm in meshes:
        tm_copy = tm.copy()
        tm_copy.apply_translation([shift_x, shift_y, -min_z])
        shifted.append((cp, tm_copy))
    return shifted


def export_plate_3mf(assembly: Assembly, plate_name: str, center_xy: bool = True) -> bytes:
    """Export a single plate as a color-assigned 3MF (valid OPC 3MF 1.2.3) for Creality Print."""
    parts = assembly.parts_for_plate(plate_name)
    if not parts:
        raise ValueError(f"Plate '{plate_name}' has no parts")

    shifted = _plate_meshes_flush_z0(parts, center_xy=center_xy)

    # Build unique ordered filament slot table (Slot 1..4 on Creality K3)
    color_index: Dict[str, int] = {}
    unique_colors = []
    for cp, _ in shifted:
        key = cp.filament.key
        if key not in color_index:
            color_index[key] = len(unique_colors)
            unique_colors.append(cp.filament)

    # Construct 3D/3dmodel.model XML
    ns = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
    ET.register_namespace("", ns)
    model_el = ET.Element(f"{{{ns}}}model", {"unit": "millimeter", "xml:lang": "en-US"})

    meta_title = ET.SubElement(model_el, f"{{{ns}}}metadata", {"name": "Title"})
    meta_title.text = f"{assembly.title} - {plate_name}"
    meta_app = ET.SubElement(model_el, f"{{{ns}}}metadata", {"name": "Application"})
    meta_app.text = "Duck Studio (Creality K3 4-Color Exporter)"

    resources_el = ET.SubElement(model_el, f"{{{ns}}}resources")

    # BaseMaterials (id=1) — maps each part to a Creality Print filament color slot
    bm_el = ET.SubElement(resources_el, f"{{{ns}}}basematerials", {"id": "1"})
    for idx, fil in enumerate(unique_colors):
        hex_rgba = f"{fil.hex}FF"
        ET.SubElement(
            bm_el,
            f"{{{ns}}}base",
            {"name": f"Slot {idx + 1} - {fil.name}", "displaycolor": hex_rgba},
        )

    part_obj_ids: List[int] = []
    next_id = 2

    for cp, tm in shifted:
        obj_id = next_id
        next_id += 1
        part_obj_ids.append(obj_id)
        pindex = color_index[cp.filament.key]

        obj_el = ET.SubElement(
            resources_el,
            f"{{{ns}}}object",
            {
                "id": str(obj_id),
                "name": cp.name,
                "type": "model",
                "pid": "1",
                "pindex": str(pindex),
            },
        )
        mesh_el = ET.SubElement(obj_el, f"{{{ns}}}mesh")

        verts_el = ET.SubElement(mesh_el, f"{{{ns}}}vertices")
        for vx, vy, vz in tm.vertices:
            ET.SubElement(
                verts_el,
                f"{{{ns}}}vertex",
                {"x": f"{vx:.4f}", "y": f"{vy:.4f}", "z": f"{vz:.4f}"},
            )

        tris_el = ET.SubElement(mesh_el, f"{{{ns}}}triangles")
        for f0, f1, f2 in tm.faces:
            ET.SubElement(
                tris_el,
                f"{{{ns}}}triangle",
                {"v1": str(int(f0)), "v2": str(int(f1)), "v3": str(int(f2))},
            )

    # Wrap all color sub-parts into one assembly object so slicers preserve exact relative alignment
    parent_id = next_id
    parent_el = ET.SubElement(
        resources_el,
        f"{{{ns}}}object",
        {"id": str(parent_id), "name": plate_name, "type": "model"},
    )
    comps_el = ET.SubElement(parent_el, f"{{{ns}}}components")
    for oid in part_obj_ids:
        ET.SubElement(comps_el, f"{{{ns}}}component", {"objectid": str(oid)})

    build_el = ET.SubElement(model_el, f"{{{ns}}}build")
    ET.SubElement(build_el, f"{{{ns}}}item", {"objectid": str(parent_id)})

    model_xml = ET.tostring(model_el, encoding="utf-8", xml_declaration=True)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES_XML)
        zf.writestr("_rels/.rels", RELS_XML)
        zf.writestr("3D/3dmodel.model", model_xml)
    return buf.getvalue()


def export_plate_stl_zip(assembly: Assembly, plate_name: str, center_xy: bool = False) -> bytes:
    """Export all color parts of a single plate as aligned Z=0 binary STLs inside a zip."""
    parts = assembly.parts_for_plate(plate_name)
    if not parts:
        raise ValueError(f"Plate '{plate_name}' has no parts")

    shifted = _plate_meshes_flush_z0(parts, center_xy=center_xy)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for cp, tm in shifted:
            stl_bytes = tm.export(file_type="stl")
            zf.writestr(f"{cp.name}.stl", stl_bytes)
    return buf.getvalue()


def export_all_bundle_zip(assembly: Assembly, include_3mf: bool = True, include_stl: bool = True) -> bytes:
    """Export a complete Creality K3 print bundle zip with 3MF plates, per-color STLs, and manifest."""
    buf = io.BytesIO()
    summary = assembly.plate_summary()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("creality_k3_manifest.json", json.dumps(summary, indent=2))
        for plate_name in assembly.plate_names():
            if include_3mf:
                data_3mf = export_plate_3mf(assembly, plate_name, center_xy=True)
                zf.writestr(f"3mf/{plate_name}.3mf", data_3mf)
            if include_stl:
                shifted = _plate_meshes_flush_z0(assembly.parts_for_plate(plate_name), center_xy=False)
                for cp, tm in shifted:
                    stl_bytes = tm.export(file_type="stl")
                    zf.writestr(f"stl/{plate_name}/{cp.name}.stl", stl_bytes)
    return buf.getvalue()


def export_preview_glb(
    assembly: Assembly,
    exploded: bool = False,
    plate_filter: Optional[str] = None,
) -> bytes:
    """Export a PBR-colored GLB (converted to Y-up for Three.js) for live 3D browser preview."""
    scene = trimesh.Scene()

    # Right-handed Z-up (CAD/3D printing) -> Y-up (glTF/Three.js): (x, y, z) -> (x, z, -y)
    z_to_y_up = np.array([
        [1.0,  0.0,  0.0, 0.0],
        [0.0,  0.0,  1.0, 0.0],
        [0.0, -1.0,  0.0, 0.0],
        [0.0,  0.0,  0.0, 1.0],
    ], dtype=np.float64)

    parts = (
        assembly.parts_for_plate(plate_filter)
        if plate_filter
        else list(assembly.parts)
    )

    if plate_filter:
        # When inspecting a single plate, drop it flush to Z = 0 so it sits right on the print bed
        shifted = _plate_meshes_flush_z0(parts, center_xy=True)
        items = [(cp, tm) for cp, tm in shifted]
    else:
        items = []
        for cp in parts:
            if cp.part.is_empty():
                continue
            tm = cp.part.to_trimesh()
            if exploded and cp.exploded_offset != (0.0, 0.0, 0.0):
                tm.apply_translation(list(cp.exploded_offset))
            items.append((cp, tm))

    for cp, tm in items:
        tm.apply_transform(z_to_y_up)
        fil = cp.filament
        material = trimesh.visual.material.PBRMaterial(
            name=f"Filament_{fil.name}",
            baseColorFactor=list(fil.rgba),
            roughnessFactor=fil.roughness,
            metallicFactor=0.05,
        )
        tm.visual = trimesh.visual.TextureVisuals(material=material)
        scene.add_geometry(tm, node_name=cp.name, geom_name=cp.name)

    glb_bytes = scene.export(file_type="glb")
    return glb_bytes if isinstance(glb_bytes, bytes) else glb_bytes.encode("utf-8")
