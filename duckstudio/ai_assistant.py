"""Provider-agnostic AI 3D modeling assistant (Gemini default, OpenAI/Anthropic/Ollama supported)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Optional

import httpx

from duckstudio.palette import DEFAULT_PALETTE
from duckstudio.sandbox import execute_model_script

SYSTEM_PROMPT = f"""You are Duck Studio's 3D CAD & Organic Modeling Assistant for a Creality K3 (4-color FDM printer).
You write clean, self-contained Python scripts using our watertight `manifold3d` geometry SDK.

### Coordinate System & Standardized Modular Duck Mounts (1.0 = 1 mm, Z-up, front faces -Y)
- `TOL = 0.20` (mm friction-fit clearance), `PEG_RADIUS = 5.0` (10 mm diameter peg).
- **Body (`Plate1_Body_Yellow`)**: Flat base at `Z = 0`, flat neck pad at `Z = 26.5` centered at `(0, -12.2)`, neck peg rises to `Z = 36.5`.
- **Head (`Plate2_Head_3Color`)**: Flat bottom at `Z = 26.5`, flat crown at `Z = 46.8`, integrated vertical hat peg at `(0, -12.8)` rising to `Z = 54.8`. Eyes around `(±7.2, -26.8, 41.2)`, beak around `(0, -29.8, 35.0)`.
- **Swappable Hat Mount**: Any hat MUST sit flush on `Z = 46.8` for support-free printing and have a vertical socket cut at `(0, -12.8)`. Use `make_hat_mount(part, tol=tol)` (which flattens at `Z = 46.8` and cuts `hat_socket_cutter(tol=tol)`)!
- **Swappable Scarf/Collar Mount**: Neck ring centered around `(0, -13.0, 24.8)`, inner radius >= 12.4 mm so it clears the head/neck cleanly, flat bottom at `Z = 22.0`.

### Creality K3 4-Color Printability Rules
1. **Max 4 unique colors per plate!** If an assembly needs more colors, split parts onto separate plates (just like `Plate1_Body_Yellow`, `Plate2_Head_3Color`, `Plate3_Beak_Orange`, `Plate4_Hat_2Color`, etc.).
2. **Support-free flat bases:** Flatten bottom surfaces with `.bisect_flat((0, 0, z), (0, 0, 1))` where appropriate.
3. **Watertight solids only:** Always combine overlapping parts with `+` / `union_all(...)` and cut sockets with `-`.

### Pre-Imported Geometry SDK Symbols (no imports needed)
- `Assembly(title=..., description=...)` with `.add(name, part, color, plate, exploded_offset=(dx, dy, dz))`
- `build_base_duck_only(tol=tol, peg_radius=peg_radius)` -> returns `Assembly` with Body, Head, Beak already built!
- `build_santa_duck(tol=tol, peg_radius=peg_radius)` -> returns full 5-plate Santa Duck `Assembly`!
- Primitives (all return `Part`, support `+`, `-`, `&`, `.translate(x,y,z)`, `.rotate(rx,ry,rz)` in degrees, `.scale(sx,sy,sz)`, `.mirror(normal)`, `.bisect_flat(plane_co, plane_no)`, `.add_fluff(strength, scale, seed)`):
  - `sphere(radius=1.0, center=(0,0,0), scale=(1,1,1), rotation=(0,0,0), segments=44)`
  - `cylinder(radius, depth, center=(0,0,0), rotation=(0,0,0), segments=40, radius_top=None)`
  - `cone(radius_bottom, radius_top, height, center=(0,0,0), rotation=(0,0,0), segments=40)`
  - `box(size_xyz, center=(0,0,0), rotation=(0,0,0))`
  - `torus(major_radius, minor_radius, center=(0,0,0), rotation=(0,0,0), major_segs=48, minor_segs=24, z_scale=1.0)`
  - `torus_arc(major_radius, minor_radius, angle_start, angle_end, center=(0,0,0), steps=8, minor_segs=22, z_scale=1.0)`
  - `loft_sections(sections, segs=36, flatten_top=0.0)`
  - `extrude_polygon(points_2d, height, center=(0,0,0), rotation=(0,0,0))`
  - `sweep_bezier(p0, p1, p2, p3, radius_fn, rings=32, segs=36, ref_vec=(0,1,0))`
  - `sweep_bezier_ribbon(p0, p1, p2, p3, width, thickness, steps=8, profile_segs=16, t_start=0.0, t_end=1.0)`
  - `union_all(parts)`
  - `make_hat_mount(part, tol=tol, flat_z=46.8)`
  - `hat_socket_cutter(tol=tol, depth=12.0)` / `neck_socket_cutter(tol=tol, depth=12.0)`
- Available filament palette keys: {", ".join(DEFAULT_PALETTE.keys())} (or any `#RRGGBB` hex string).

### Output Format
Return:
1. A brief 1–2 sentence explanation of what you created/changed.
2. A single ```python fenced code block defining `def build_model(tol=0.20, peg_radius=5.0):` that returns an `Assembly`.
If the user asks to add/swap an accessory on the duck, start from `build_base_duck_only(tol=tol, peg_radius=peg_radius)` or modify the current script cleanly. If the user asks for a brand-new standalone 3D-printable model (not a duck), create a fresh `Assembly(...)` with K3-compatible plates (max 4 colors/plate).
"""


@dataclass
class AIConfig:
    provider: str
    model: str
    api_key: str
    base_url: str = ""

    @property
    def configured(self) -> bool:
        if self.provider == "ollama":
            return True
        return bool(self.api_key.strip())


def get_ai_config(
    provider_override: Optional[str] = None,
    api_key_override: Optional[str] = None,
    model_override: Optional[str] = None,
) -> AIConfig:
    provider = (provider_override or os.getenv("AI_PROVIDER", "gemini")).strip().lower()
    if provider == "gemini":
        return AIConfig(
            provider="gemini",
            model=model_override or os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            api_key=api_key_override or os.getenv("GEMINI_API_KEY", ""),
        )
    if provider == "anthropic":
        return AIConfig(
            provider="anthropic",
            model=model_override or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
            api_key=api_key_override or os.getenv("ANTHROPIC_API_KEY", ""),
        )
    if provider == "ollama":
        return AIConfig(
            provider="ollama",
            model=model_override or os.getenv("OPENAI_MODEL", "qwen2.5-coder:14b"),
            api_key=api_key_override or "ollama",
            base_url=os.getenv("OPENAI_BASE_URL", "http://localhost:11434/v1"),
        )
    # Default OpenAI / OpenAI-compatible
    return AIConfig(
        provider="openai",
        model=model_override or os.getenv("OPENAI_MODEL", "gpt-4o"),
        api_key=api_key_override or os.getenv("OPENAI_API_KEY", ""),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    )


def _extract_python_code(text: str) -> Optional[str]:
    match = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    if "def build_model" in text:
        return text.strip()
    return None


def _extract_summary(text: str) -> str:
    before_code = re.split(r"```", text, maxsplit=1)[0].strip()
    return before_code or "Updated 3D model script."


async def _call_llm(cfg: AIConfig, user_message: str) -> str:
    async with httpx.AsyncClient(timeout=90.0) as client:
        if cfg.provider == "gemini":
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{cfg.model}:generateContent?key={cfg.api_key}"
            )
            payload = {
                "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
                "contents": [{"role": "user", "parts": [{"text": user_message}]}],
                "generationConfig": {"temperature": 0.35},
            }
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]

        if cfg.provider == "anthropic":
            url = "https://api.anthropic.com/v1/messages"
            headers = {
                "x-api-key": cfg.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            payload = {
                "model": cfg.model,
                "max_tokens": 4096,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": user_message}],
            }
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["content"][0]["text"]

        # OpenAI / Ollama / OpenAI-compatible
        url = f"{cfg.base_url.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {cfg.api_key}", "Content-Type": "application/json"}
        payload = {
            "model": cfg.model,
            "temperature": 0.35,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
        }
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


async def generate_model_with_ai(
    prompt: str,
    current_code: str,
    tol: float = 0.20,
    peg_radius: float = 5.0,
    provider: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
) -> dict:
    """Ask the configured LLM to edit or generate a 3D model, verify it in sandbox, and auto-repair once if needed."""
    cfg = get_ai_config(provider_override=provider, api_key_override=api_key, model_override=model)
    if not cfg.configured:
        raise ValueError(
            f"AI provider '{cfg.provider}' has no API key configured. "
            f"Set GEMINI_API_KEY (or paste a session key in the AI Settings bar)."
        )

    user_msg = (
        f"User request:\n{prompt}\n\n"
        f"Current model script:\n```python\n{current_code}\n```"
    )
    raw_reply = await _call_llm(cfg, user_msg)
    code = _extract_python_code(raw_reply)
    summary = _extract_summary(raw_reply)

    if not code:
        raise RuntimeError("AI response did not include a Python `build_model` script.")

    # Verify in sandbox; if it fails, run one automatic repair round
    repaired = False
    try:
        build_result = execute_model_script(code, tol=tol, peg_radius=peg_radius)
    except Exception as first_err:
        repair_msg = (
            f"Your previous script failed to build with this error:\n{first_err}\n\n"
            f"Previous script:\n```python\n{code}\n```\n\n"
            f"Fix the error and return the corrected complete ```python script."
        )
        repair_reply = await _call_llm(cfg, repair_msg)
        fixed_code = _extract_python_code(repair_reply)
        if not fixed_code:
            raise first_err
        code = fixed_code
        summary = _extract_summary(repair_reply)
        build_result = execute_model_script(code, tol=tol, peg_radius=peg_radius)
        repaired = True

    return {
        "summary": summary,
        "code": code,
        "build_result": build_result,
        "repaired": repaired,
        "provider": cfg.provider,
        "model": cfg.model,
    }


# Built-in quick accessory examples (work offline without an API key!)
QUICK_TEMPLATES = {
    "wizard_hat": {
        "label": "Wizard Hat + Star",
        "description": "Swappable pointed blue wizard hat with gold brim band & star on Plate 4.",
        "code": '''"""Wizard Rubber Duck — Base Duck + Swappable 2-Color Wizard Hat."""

def build_model(tol=0.20, peg_radius=5.0):
    asm = build_base_duck_only(tol=tol, peg_radius=peg_radius)
    asm.title = "Wizard Rubber Duck"

    # Wide circular wizard brim sitting flush on Z = 46.8
    brim = cylinder(radius=20.0, depth=3.2, center=(0.0, -12.8, 48.4), segments=48)
    # Curved pointed wizard cone
    hat_cone = sweep_bezier(
        (0.0, -12.8, 47.0),
        (-2.0, -11.0, 66.0),
        (10.0, -7.0, 74.0),
        (15.5, -5.0, 67.5),
        radius_fn=lambda t: 12.2 * ((1.0 - t) ** 1.1) + 0.9,
        rings=32,
        segs=36,
    )
    wizard_blue = make_hat_mount(brim + hat_cone, tol=tol, flat_z=46.8)

    # Gold hat band + front star emblem
    band = torus(major_radius=12.4, minor_radius=1.6, center=(0.0, -12.8, 50.6), major_segs=48, minor_segs=18)
    star_pts = []
    for i in range(10):
        ang = math.radians(i * 36.0 - 90.0)
        r = 4.2 if i % 2 == 0 else 1.8
        star_pts.append((r * math.cos(ang), r * math.sin(ang)))
    star = extrude_polygon(star_pts, height=2.0, center=(0.0, -23.6, 56.5), rotation=(82.0, 0.0, 0.0))
    wizard_gold = (band + star).bisect_flat((0.0, 0.0, 46.8), (0.0, 0.0, 1.0))

    asm.add("WizardHat_Blue", wizard_blue, "blue", "Plate4_WizardHat_2Color", exploded_offset=(0.0, 0.0, 52.0))
    asm.add("WizardHat_Gold", wizard_gold, "gold", "Plate4_WizardHat_2Color", exploded_offset=(0.0, 0.0, 52.0))
    return asm
''',
    },
    "royal_crown": {
        "label": "Royal Gold Crown",
        "description": "Swappable 2-color gold & red-gem crown with standardized 10 mm hat socket.",
        "code": '''"""Royal Rubber Duck — Base Duck + Swappable 2-Color Gold Crown."""

def build_model(tol=0.20, peg_radius=5.0):
    asm = build_base_duck_only(tol=tol, peg_radius=peg_radius)
    asm.title = "Royal Rubber Duck"

    cx, cy = 0.0, -12.8
    base_ring = cylinder(radius=13.5, depth=7.0, center=(cx, cy, 50.3), segments=48)
    inner_hollow = cylinder(radius=9.8, depth=9.0, center=(cx, cy, 52.0), segments=48)
    band = base_ring - inner_hollow

    # 8 crown spires around the rim
    spires = []
    gems = []
    for i in range(8):
        ang = 2.0 * math.pi * i / 8.0
        px = cx + math.cos(ang) * 11.7
        py = cy + math.sin(ang) * 11.7
        spires.append(cone(2.8, 0.7, 8.5, center=(px, py, 57.2), segments=16))
        spires.append(sphere(1.5, center=(px, py, 61.8), segments=20))
        if i % 2 == 0:
            gx = cx + math.cos(ang) * 13.6
            gy = cy + math.sin(ang) * 13.6
            gems.append(sphere(1.7, center=(gx, gy, 50.5), segments=20))

    # Solid floor plate inside the crown so the 10 mm peg socket has full grip
    floor_cap = cylinder(radius=12.8, depth=8.5, center=(cx, cy, 51.0), segments=48)
    crown_gold = make_hat_mount(union_all([band, floor_cap] + spires), tol=tol, flat_z=46.8)
    crown_gems = union_all(gems)

    asm.add("Crown_Gold", crown_gold, "gold", "Plate4_Crown_2Color", exploded_offset=(0.0, 0.0, 52.0))
    asm.add("Crown_Gems_Red", crown_gems, "red", "Plate4_Crown_2Color", exploded_offset=(0.0, 0.0, 52.0))
    return asm
''',
    },
    "top_hat_bowtie": {
        "label": "Gentleman Top Hat + Bowtie",
        "description": "Swappable black top hat with red ribbon + red collar bowtie.",
        "code": '''"""Gentleman Rubber Duck — Top Hat + Swappable Bowtie Collar."""

def build_model(tol=0.20, peg_radius=5.0):
    asm = build_base_duck_only(tol=tol, peg_radius=peg_radius)
    asm.title = "Gentleman Rubber Duck"

    cx, cy = 0.0, -12.8
    # Plate 4: Classic 2-color Top Hat (Black + Red Ribbon)
    brim = cylinder(radius=18.0, depth=2.8, center=(cx, cy, 48.2), segments=48)
    crown = cylinder(radius=11.2, depth=17.0, center=(cx, cy, 56.5), segments=48, radius_top=12.4)
    hat_black = make_hat_mount(brim + crown, tol=tol, flat_z=46.8)
    ribbon = cylinder(radius=11.9, depth=3.2, center=(cx, cy, 51.2), segments=48) - cylinder(radius=10.5, depth=4.0, center=(cx, cy, 51.2), segments=48)

    asm.add("TopHat_Black", hat_black, "black", "Plate4_TopHat_2Color", exploded_offset=(0.0, 0.0, 52.0))
    asm.add("TopHat_Ribbon_Red", ribbon, "red", "Plate4_TopHat_2Color", exploded_offset=(0.0, 0.0, 52.0))

    # Plate 5: Swappable Neck Collar + Red Bowtie
    collar = torus(major_radius=15.4, minor_radius=2.6, center=(0.0, -13.0, 24.8), major_segs=48, minor_segs=20)
    collar = collar.bisect_flat((0.0, 0.0, 22.5), (0.0, 0.0, 1.0))

    bow_l = cone(4.2, 1.5, 7.0, center=(-4.2, -30.2, 25.0), rotation=(0.0, 90.0, 0.0), segments=24)
    bow_r = cone(4.2, 1.5, 7.0, center=(4.2, -30.2, 25.0), rotation=(0.0, -90.0, 0.0), segments=24)
    knot = sphere(2.4, center=(0.0, -30.5, 25.0), segments=24)
    bowtie = (bow_l + bow_r + knot).bisect_flat((0.0, 0.0, 22.5), (0.0, 0.0, 1.0))

    asm.add("Collar_White", collar, "white", "Plate5_Bowtie_2Color", exploded_offset=(0.0, 0.0, 14.0))
    asm.add("Bowtie_Red", bowtie, "red", "Plate5_Bowtie_2Color", exploded_offset=(0.0, -8.0, 14.0))
    return asm
''',
    },
}
