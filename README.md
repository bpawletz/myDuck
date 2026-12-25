# Duck Studio — AI 3D Modeler for Creality K3 (4-Color)

A Blender-free modular 3D modeling studio built around your rubber-duck architecture (`reference/santa_duck.py`) with standardized `10 mm` swappable pegs (`TOL = 0.20 mm`) and Creality K3 4-color `.3mf` / `.stl` plate export.

## Option 1: Free GitHub Pages Hosting (`docs/` — Zero Server, Zero API Key)

The `docs/` folder is a **100% static browser app** powered by `manifold-3d` WebAssembly (WASM), Three.js, and JSZip:
1. In your GitHub repo (`bpawletz/myDuck`), go to **Settings → Pages → Build and deployment**.
2. Set **Source** to **Deploy from a branch**, select **`main`** and folder **`/docs`**, and click **Save**.
3. Open `https://bpawletz.github.io/myDuck/`!

**AI Copy-Paste Workflow (Google NotebookLM / Gemini / Docs):**
- Type what you want in **Step 1** and click **Copy AI Prompt** (bundles the Duck Studio JS geometry SDK + your current script).
- Paste into Google NotebookLM / Gemini, copy the generated code block, and paste it into **Step 2 → Apply & Build 3D**.
- Download color-assigned `.3mf` plates, per-color `.stl` zips, or the full K3 print bundle directly from your browser.

## Option 2: Local Python HTTP Server (`duckstudio/` — Optional Direct API Integration)
- **No Blender Required:** Builds all 5 Santa Duck plates in **< 100 ms** with guaranteed watertight manifold booleans.
- **Interactive 3D Studio UI:** Orbit, zoom, toggle **Assembled / Exploded**, inspect individual plates on a `260 × 260 mm` Creality K3 build plate, and toggle wireframe.
- **Direct AI API:** Defaults to **Google Gemini** (`GEMINI_API_KEY`) and also supports OpenAI, Anthropic, or local Ollama — with automatic error-repair if a generated script fails to build.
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
