"""Automated tests for Duck Studio geometry, K3 4-color validation, 3MF/STL/GLB export, and HTTP API."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile

from fastapi.testclient import TestClient

from duckstudio.ai_assistant import QUICK_TEMPLATES
from duckstudio.exporter import (
    export_all_bundle_zip,
    export_plate_3mf,
    export_plate_stl_zip,
    export_preview_glb,
)
from duckstudio.presets.santa_duck import build_santa_duck, get_preset_source
from duckstudio.sandbox import execute_model_script
from duckstudio.server import app

client = TestClient(app)


def test_santa_duck_geometry_and_k3_limits():
    asm = build_santa_duck()
    plates = asm.plate_summary()
    assert len(plates) == 5

    by_name = {p["plate"]: p for p in plates}
    assert by_name["Plate1_Body_Yellow"]["color_count"] == 1
    assert by_name["Plate2_Head_3Color"]["color_count"] == 3
    assert by_name["Plate3_Beak_Orange"]["color_count"] == 1
    assert by_name["Plate4_Hat_2Color"]["color_count"] == 2
    assert by_name["Plate5_Scarf_3Color"]["color_count"] == 3

    for plate in plates:
        assert plate["k3_compatible"] is True
        assert plate["fits_k3_bed"] is True
        for part in plate["parts"]:
            assert part["watertight"] is True
            assert part["volume_cm3"] > 0


def test_quick_templates_build_cleanly():
    for key, tpl in QUICK_TEMPLATES.items():
        res = execute_model_script(tpl["code"])
        assert len(res.assembly.parts) >= 5, f"Template {key} produced too few parts"
        for plate in res.assembly.plate_summary():
            assert plate["k3_compatible"] is True
            for part in plate["parts"]:
                assert part["watertight"] is True


def test_3mf_stl_and_glb_exports():
    asm = build_santa_duck()

    # 3MF check: valid ZIP with 3D/3dmodel.model, millimeter units, basematerials, and components
    data_3mf = export_plate_3mf(asm, "Plate2_Head_3Color")
    with zipfile.ZipFile(io.BytesIO(data_3mf), "r") as zf:
        names = set(zf.namelist())
        assert "[Content_Types].xml" in names
        assert "_rels/.rels" in names
        assert "3D/3dmodel.model" in names
        root = ET.fromstring(zf.read("3D/3dmodel.model"))
        assert root.attrib["unit"] == "millimeter"
        ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
        bases = root.findall(".//m:basematerials/m:base", ns)
        assert len(bases) == 3  # Yellow, White, Black
        comps = root.findall(".//m:components/m:component", ns)
        assert len(comps) == 3

    # STL zip check
    data_stl_zip = export_plate_stl_zip(asm, "Plate5_Scarf_3Color")
    with zipfile.ZipFile(io.BytesIO(data_stl_zip), "r") as zf:
        assert len(zf.namelist()) == 5
        assert all(n.endswith(".stl") for n in zf.namelist())

    # Full bundle check
    bundle = export_all_bundle_zip(asm, include_3mf=True, include_stl=True)
    with zipfile.ZipFile(io.BytesIO(bundle), "r") as zf:
        names = zf.namelist()
        assert "creality_k3_manifest.json" in names
        assert sum(n.startswith("3mf/") and n.endswith(".3mf") for n in names) == 5
        assert sum(n.startswith("stl/") and n.endswith(".stl") for n in names) == 12

    # GLB preview check
    glb = export_preview_glb(asm, exploded=True)
    assert glb[:4] == b"glTF"
    assert len(glb) > 10_000


def test_http_api_end_to_end():
    assert client.get("/api/health").status_code == 200
    assert client.get("/").status_code == 200

    cfg = client.get("/api/config").json()
    assert cfg["printer"]["max_colors_per_plate"] == 4

    src = get_preset_source("santa_duck")
    build_resp = client.post("/api/build", json={"code": src, "tol": 0.20, "peg_radius": 5.0})
    assert build_resp.status_code == 200
    data = build_resp.json()
    build_id = data["build_id"]
    assert len(data["plates"]) == 5

    glb_resp = client.get(f"/api/builds/{build_id}/preview.glb?exploded=true")
    assert glb_resp.status_code == 200
    assert glb_resp.content[:4] == b"glTF"

    mf_resp = client.get(f"/api/builds/{build_id}/export/3mf/Plate4_Hat_2Color")
    assert mf_resp.status_code == 200
    assert mf_resp.content[:2] == b"PK"

    bundle_resp = client.get(f"/api/builds/{build_id}/export/bundle.zip")
    assert bundle_resp.status_code == 200
    assert bundle_resp.content[:2] == b"PK"
