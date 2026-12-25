# Duck Studio — AI 3D Modeler for Creality K3 (4-Color)

An HTTP-based, Blender-free modular 3D modeling studio powered by `manifold3d`, `trimesh`, FastAPI, and Three.js. Built around your modular rubber-duck architecture (`reference/santa_duck.py`) with standardized `10 mm` swappable pegs (`TOL = 0.20 mm`), AI-assisted modeling, and Creality K3 4-color plate export.

## Features
- **No Blender Required:** Builds all 5 Santa Duck plates in **< 100 ms** with guaranteed watertight manifold booleans.
- **Interactive 3D Studio UI:** Orbit, zoom, toggle **Assembled / Exploded**, inspect individual plates on a `260 × 260 mm` Creality K3 build plate, and toggle wireframe.
- **AI Modeling Assistant:** Describe new swappable accessories (pirate hats, crowns, glasses, props) or standalone 3D-printable models. Defaults to **Google Gemini** (`GEMINI_API_KEY`) and also supports OpenAI, Anthropic, or local Ollama — with automatic error-repair if a generated script fails to build.
- **Creality K3 4-Color Plate Export:**
  - **Color-Assigned `.3mf`:** Valid OPC 3MF with `<basematerials>` filament slots and `<components>` grouping so Creality Print imports multi-color plates locked in alignment.
  - **Per-Color `.stl` Zips:** Aligned, flush-to-`Z = 0` binary STLs per plate (just like `santa_duck.py`).
  - **One-Click Bundle `.zip`:** All plates in both `.3mf` and `.stl` formats plus a `creality_k3_manifest.json`.

## Quick Start (Local Python)

```bash
pip install -r requirements.txt
cp .env.example .env
# Add your GEMINI_API_KEY to .env (or paste a session key in the UI's AI Setup dialog)

uvicorn duckstudio.server:app --host 0.0.0.0 --port 8000
```

Then open `http://localhost:8000` in your browser.

## Quick Start (Docker)

```bash
docker build -t duck-studio .
docker run --rm -p 8000:8000 -e GEMINI_API_KEY="your-key" duck-studio
```

## HTTP API Endpoints

| Endpoint | Description |
|---|---|
| `GET /` | Interactive 3D Studio Web UI |
| `GET /api/config` | Creality K3 specs, AI provider status, filament palette |
| `GET /api/presets` | Starter presets (`santa_duck`, `base_duck`) & swappable demos |
| `POST /api/build` | Compile a Python `build_model(tol, peg_radius)` script |
| `POST /api/ai/generate` | Generate/edit a 3D model via AI with auto-repair |
| `GET /api/builds/{id}/preview.glb` | Stream PBR-colored GLB (`?exploded=true&plate=...`) |
| `GET /api/builds/{id}/export/3mf/{plate}` | Download color-assigned `.3mf` for Creality Print |
| `GET /api/builds/{id}/export/stl/{plate}` | Download per-color `.stl` zip for a plate |
| `GET /api/builds/{id}/export/bundle.zip` | Download full K3 print bundle (`.3mf` + `.stl` + manifest) |
