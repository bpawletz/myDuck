"""FastAPI HTTP server for Duck Studio (3D preview, AI modeling, Creality K3 exports)."""

from __future__ import annotations

import os
import re
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Dict, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from duckstudio.ai_assistant import QUICK_TEMPLATES, generate_model_with_ai, get_ai_config
from duckstudio.exporter import (
    export_all_bundle_zip,
    export_plate_3mf,
    export_plate_stl_zip,
    export_preview_glb,
)
from duckstudio.geometry import Assembly, PEG_RADIUS, TOL
from duckstudio.palette import CREALITY_K3_BUILD_VOLUME_MM, CREALITY_K3_MAX_COLORS_PER_PLATE, DEFAULT_PALETTE
from duckstudio.presets.santa_duck import PRESETS, get_preset_source
from duckstudio.sandbox import ScriptValidationError, execute_model_script

ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"

app = FastAPI(
    title="Duck Studio — AI 3D Modeling & Creality K3 Exporter",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory LRU cache of recent builds so preview & exports stay instant
MAX_CACHED_BUILDS = 24
_BUILD_CACHE: "OrderedDict[str, Assembly]" = OrderedDict()


def _cache_assembly(assembly: Assembly) -> str:
    build_id = uuid.uuid4().hex[:12]
    _BUILD_CACHE[build_id] = assembly
    while len(_BUILD_CACHE) > MAX_CACHED_BUILDS:
        _BUILD_CACHE.popitem(last=False)
    return build_id


def _get_assembly(build_id: str) -> Assembly:
    asm = _BUILD_CACHE.get(build_id)
    if asm is None:
        raise HTTPException(status_code=404, detail=f"Build '{build_id}' not found or expired. Rebuild the model.")
    _BUILD_CACHE.move_to_end(build_id)
    return asm


def _safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "model"


# ---------------------------------------------------------------------------
# Request / Response Models
# ---------------------------------------------------------------------------
class BuildRequest(BaseModel):
    code: str
    tol: float = Field(default=TOL, ge=0.0, le=1.0)
    peg_radius: float = Field(default=PEG_RADIUS, ge=2.0, le=12.0)


class AIGenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=2)
    current_code: str
    tol: float = Field(default=TOL, ge=0.0, le=1.0)
    peg_radius: float = Field(default=PEG_RADIUS, ge=2.0, le=12.0)
    provider: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None


# ---------------------------------------------------------------------------
# API Routes
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health():
    return {"status": "ok", "engine": "manifold3d+trimesh"}


@app.get("/api/config")
def get_config():
    ai_cfg = get_ai_config()
    return {
        "printer": {
            "name": "Creality K3",
            "max_colors_per_plate": CREALITY_K3_MAX_COLORS_PER_PLATE,
            "build_volume_mm": {
                "x": CREALITY_K3_BUILD_VOLUME_MM[0],
                "y": CREALITY_K3_BUILD_VOLUME_MM[1],
                "z": CREALITY_K3_BUILD_VOLUME_MM[2],
            },
        },
        "defaults": {"tol": TOL, "peg_radius": PEG_RADIUS},
        "ai": {
            "provider": ai_cfg.provider,
            "model": ai_cfg.model,
            "configured": ai_cfg.configured,
        },
        "palette": {
            k: {"name": v.name, "hex": v.hex}
            for k, v in DEFAULT_PALETTE.items()
        },
        "quick_templates": {
            k: {"label": v["label"], "description": v["description"]}
            for k, v in QUICK_TEMPLATES.items()
        },
    }


@app.get("/api/presets")
def list_presets():
    return {
        "presets": [
            {
                "id": pid,
                "name": info["name"],
                "description": info["description"],
                "code": get_preset_source(pid),
            }
            for pid, info in PRESETS.items()
        ],
        "quick_templates": {
            k: {
                "label": v["label"],
                "description": v["description"],
                "code": v["code"],
            }
            for k, v in QUICK_TEMPLATES.items()
        },
    }


@app.post("/api/build")
def build_model_endpoint(req: BuildRequest):
    try:
        res = execute_model_script(req.code, tol=req.tol, peg_radius=req.peg_radius)
    except ScriptValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    build_id = _cache_assembly(res.assembly)
    return {
        "build_id": build_id,
        "title": res.assembly.title,
        "description": res.assembly.description,
        "build_ms": res.build_ms,
        "plates": res.assembly.plate_summary(),
        "warnings": res.warnings,
    }


@app.post("/api/ai/generate")
async def ai_generate_endpoint(req: AIGenerateRequest):
    try:
        result = await generate_model_with_ai(
            prompt=req.prompt,
            current_code=req.current_code,
            tol=req.tol,
            peg_radius=req.peg_radius,
            provider=req.provider,
            api_key=req.api_key,
            model=req.model,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    build_res = result["build_result"]
    build_id = _cache_assembly(build_res.assembly)
    return {
        "build_id": build_id,
        "title": build_res.assembly.title,
        "description": build_res.assembly.description,
        "summary": result["summary"],
        "code": result["code"],
        "build_ms": build_res.build_ms,
        "plates": build_res.assembly.plate_summary(),
        "warnings": build_res.warnings,
        "repaired": result["repaired"],
        "provider": result["provider"],
        "model": result["model"],
    }


@app.get("/api/builds/{build_id}/preview.glb")
def preview_glb(
    build_id: str,
    exploded: bool = Query(default=False),
    plate: Optional[str] = Query(default=None),
):
    asm = _get_assembly(build_id)
    if plate and plate not in asm.plate_names():
        raise HTTPException(status_code=404, detail=f"Plate '{plate}' not found.")
    data = export_preview_glb(asm, exploded=exploded, plate_filter=plate)
    return Response(content=data, media_type="model/gltf-binary")


@app.get("/api/builds/{build_id}/export/3mf/{plate_name}")
def download_plate_3mf(build_id: str, plate_name: str):
    asm = _get_assembly(build_id)
    if plate_name not in asm.plate_names():
        raise HTTPException(status_code=404, detail=f"Plate '{plate_name}' not found.")
    data = export_plate_3mf(asm, plate_name, center_xy=True)
    fname = f"{_safe_filename(plate_name)}.3mf"
    return Response(
        content=data,
        media_type="model/3mf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.get("/api/builds/{build_id}/export/stl/{plate_name}")
def download_plate_stl_zip(build_id: str, plate_name: str):
    asm = _get_assembly(build_id)
    if plate_name not in asm.plate_names():
        raise HTTPException(status_code=404, detail=f"Plate '{plate_name}' not found.")
    data = export_plate_stl_zip(asm, plate_name, center_xy=False)
    fname = f"{_safe_filename(plate_name)}_STLs.zip"
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


@app.get("/api/builds/{build_id}/export/bundle.zip")
def download_bundle_zip(
    build_id: str,
    include_3mf: bool = Query(default=True),
    include_stl: bool = Query(default=True),
):
    asm = _get_assembly(build_id)
    data = export_all_bundle_zip(asm, include_3mf=include_3mf, include_stl=include_stl)
    fname = f"{_safe_filename(asm.title)}_CrealityK3_Bundle.zip"
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ---------------------------------------------------------------------------
# Static Frontend
# ---------------------------------------------------------------------------
if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def index():
    index_file = WEB_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Web UI not found.")
    return FileResponse(str(index_file))


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("duckstudio.server:app", host=host, port=port, reload=False)
