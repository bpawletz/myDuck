"""Faithful manifold3d port of reference/santa_duck.py + starter swappable presets."""

from __future__ import annotations

import inspect
import math
from typing import Dict

from duckstudio.geometry import (
    Assembly,
    PEG_RADIUS,
    TOL,
    box,
    cylinder,
    hat_socket_cutter,
    loft_sections,
    neck_socket_cutter,
    sphere,
    sweep_bezier,
    sweep_bezier_ribbon,
    torus,
    torus_arc,
    union_all,
)


def build_santa_duck(tol: float = TOL, peg_radius: float = PEG_RADIUS) -> Assembly:
    """Build all 5 modular plates of the Santa Rubber Duck (1 unit = 1 mm)."""
    asm = Assembly(
        title="Santa Rubber Duck",
        description="5-plate modular rubber duck with standardized 10 mm swappable mounts for Creality K3.",
    )

    # =====================================================
    # PLATE 1: PLAIN BODY (1-COLOR YELLOW) + NECK PEG
    # =====================================================
    body = sphere(radius=1.0, center=(0.0, 4.5, 12.5), scale=(23.0, 29.0, 18.5), segments=48)

    tail = loft_sections(
        sections=[
            (16.0, 14.5, 19.0, 12.5),
            (24.0, 16.5, 17.5, 10.5),
            (31.0, 20.0, 14.0, 7.5),
            (36.5, 24.5, 10.0, 4.5),
            (40.5, 28.5, 5.5, 2.2),
        ],
        segs=36,
        flatten_top=0.15,
    )
    body = body + tail

    for x_sign in (-1, 1):
        wing = sphere(
            radius=1.0,
            center=(x_sign * 19.5, 4.5, 15.5),
            scale=(5.5, 15.5, 8.5),
            rotation=(8.0, x_sign * -12.0, x_sign * -8.0),
            segments=36,
        )
        body = body + wing

    # Flat neck pad at Z = 26.5 + integrated vertical 10 mm neck peg
    body = body - cylinder(radius=11.0, depth=10.0, center=(0.0, -12.2, 31.5), segments=40)
    body = body + cylinder(radius=peg_radius, depth=14.0, center=(0.0, -12.2, 29.5), segments=40)
    body = body.bisect_flat((0.0, 0.0, 0.0), (0.0, 0.0, 1.0))

    asm.add("Body_Yellow", body, "yellow", "Plate1_Body_Yellow", exploded_offset=(0.0, 0.0, 0.0))

    # =====================================================
    # PLATE 3: SEPARATE BEAK (ORANGE, FLAT-BACKED)
    # =====================================================
    beak_top = sphere(
        radius=1.0,
        center=(0.0, -29.8, 35.8),
        scale=(8.0, 8.8, 3.2),
        rotation=(-5.0, 0.0, 0.0),
        segments=36,
    )
    beak_bot = sphere(
        radius=1.0,
        center=(0.0, -28.4, 33.2),
        scale=(6.6, 7.2, 2.5),
        rotation=(10.0, 0.0, 0.0),
        segments=36,
    )
    beak = (beak_top + beak_bot).bisect_flat((0.0, -26.5, 0.0), (0.0, -1.0, 0.0))
    asm.add("Beak_Orange", beak, "orange", "Plate3_Beak_Orange", exploded_offset=(0.0, -18.0, 30.0))

    # =====================================================
    # PLATE 2: 3-COLOR HEAD (YELLOW/WHITE/BLACK) + HAT PEG
    # =====================================================
    head = sphere(
        radius=15.5,
        center=(0.0, -14.0, 38.0),
        scale=(1.0, 1.02, 0.96),
        segments=48,
    )
    # Flat bottom at Z = 26.5 and flat crown at Z = 46.8
    head = head.bisect_flat((0.0, 0.0, 26.5), (0.0, 0.0, 1.0))
    head = head.bisect_flat((0.0, 0.0, 46.8), (0.0, 0.0, -1.0))

    # Integrated vertical 10 mm hat peg + neck socket
    head = head + cylinder(radius=peg_radius, depth=10.0, center=(0.0, -12.8, 49.8), segments=40)
    head = head - neck_socket_cutter(tol=tol, depth=12.0)

    # Recessed beak pocket (slightly scaled copy of beak around beak center)
    beak_center = (0.0, -28.5, 34.8)
    beak_cutter = (
        beak.translate(-beak_center[0], -beak_center[1], -beak_center[2])
        .scale(1.06, 1.05, 1.08)
        .translate(*beak_center)
    )
    head = head - beak_cutter

    eye_w = union_all([
        sphere(radius=3.0, center=(x_sign * 7.2, -26.8, 41.2), segments=28)
        for x_sign in (-1, 1)
    ])
    eye_b = union_all([
        sphere(radius=1.9, center=(x_sign * 8.1, -28.6, 41.6), segments=24)
        for x_sign in (-1, 1)
    ])

    asm.add("Head_Yellow", head, "yellow", "Plate2_Head_3Color", exploded_offset=(0.0, 0.0, 30.0))
    asm.add("Head_White", eye_w, "white", "Plate2_Head_3Color", exploded_offset=(0.0, 0.0, 30.0))
    asm.add("Head_Black", eye_b, "black", "Plate2_Head_3Color", exploded_offset=(0.0, 0.0, 30.0))

    # =====================================================
    # PLATE 4: SWAPPABLE SANTA HAT (2-COLOR: RED + WHITE)
    # =====================================================
    hat_p0 = (0.0, -12.8, 46.2)
    hat_p1 = (3.0, -9.5, 67.5)
    hat_p2 = (17.0, -4.5, 64.0)
    hat_p3 = (16.8, -6.5, 52.0)

    hat_red = sweep_bezier(
        hat_p0, hat_p1, hat_p2, hat_p3,
        radius_fn=lambda t: 13.8 * ((1.0 - t) ** 0.85) + 1.8,
        rings=30,
        segs=36,
    )
    hat_red = hat_red.bisect_flat((0.0, 0.0, 46.8), (0.0, 0.0, 1.0))
    hat_red = hat_red - hat_socket_cutter(tol=tol, depth=12.0)

    brim = torus(
        major_radius=14.2,
        minor_radius=3.6,
        center=(0.0, -12.8, 47.2),
        major_segs=48,
        minor_segs=22,
    ).add_fluff(strength=0.9, scale=3.5, seed=1)

    pom = sphere(radius=5.4, center=hat_p3, segments=32).add_fluff(strength=0.9, scale=3.2, seed=2)
    hat_white = (brim + pom).bisect_flat((0.0, 0.0, 46.8), (0.0, 0.0, 1.0))

    asm.add("Hat_Red", hat_red, "red", "Plate4_Hat_2Color", exploded_offset=(0.0, 0.0, 52.0))
    asm.add("Hat_White", hat_white, "white", "Plate4_Hat_2Color", exploded_offset=(0.0, 0.0, 52.0))

    # =====================================================
    # PLATE 5: SWAPPABLE WINTER SCARF (3-COLOR: RED + GREEN + WHITE)
    # =====================================================
    collar_center = (0.0, -13.0, 24.8)
    major_r, minor_r = 15.5, 3.1
    num_stripes = 12
    overlap = 0.015
    c_red, c_green = [], []

    for s in range(num_stripes):
        a0 = (2.0 * math.pi * s / num_stripes) - overlap
        a1 = (2.0 * math.pi * (s + 1) / num_stripes) + overlap
        seg = torus_arc(
            major_radius=major_r,
            minor_radius=minor_r,
            angle_start=a0,
            angle_end=a1,
            center=collar_center,
            steps=6,
            minor_segs=20,
            z_scale=1.1,
        )
        (c_red if s % 2 == 0 else c_green).append(seg)

    collar_r = union_all(c_red).bisect_flat((0.0, 0.0, 22.0), (0.0, 0.0, 1.0))
    collar_g = union_all(c_green).bisect_flat((0.0, 0.0, 22.0), (0.0, 0.0, 1.0))

    # Centered rectangular socket inside the front-right green stripe (X = 4.0)
    socket_size = (3.6 + tol * 2, 5.8, 2.4 + tol * 2)
    collar_g = collar_g - box(socket_size, center=(4.0, -30.1, 24.8))

    # Straight-drop striped scarf tail with matching hidden rear peg & white fringe
    scarf_p0 = (4.0, -32.2, 26.8)
    scarf_p1 = (4.0, -32.3, 20.0)
    scarf_p2 = (4.0, -32.3, 13.0)
    scarf_p3 = (4.0, -32.2, 7.0)

    num_tail_stripes = 5
    tail_overlap = 0.012
    t_red, t_green = [], []

    for s in range(num_tail_stripes):
        t0 = max(0.0, (s / num_tail_stripes) - tail_overlap)
        t1 = min(1.0, ((s + 1) / num_tail_stripes) + tail_overlap)
        seg = sweep_bezier_ribbon(
            scarf_p0, scarf_p1, scarf_p2, scarf_p3,
            width=6.2,
            thickness=2.8,
            steps=5,
            profile_segs=16,
            t_start=t0,
            t_end=t1,
        )
        (t_green if s % 2 == 0 else t_red).append(seg)

    t_green.append(box((3.6, 4.4, 2.4), center=(4.0, -29.8, 24.8)))
    tail_r = union_all(t_red)
    tail_g = union_all(t_green)

    fringe = union_all([
        cylinder(radius=0.85, depth=3.0, center=(scarf_p3[0] + x_off, scarf_p3[1], scarf_p3[2] - 1.2), segments=16)
        for x_off in (-2.0, 0.0, 2.0)
    ])

    asm.add("ScarfCollar_Red", collar_r, "red", "Plate5_Scarf_3Color", exploded_offset=(0.0, 0.0, 14.0))
    asm.add("ScarfCollar_Green", collar_g, "green", "Plate5_Scarf_3Color", exploded_offset=(0.0, 0.0, 14.0))
    asm.add("ScarfTail_Red", tail_r, "red", "Plate5_Scarf_3Color", exploded_offset=(0.0, -18.0, 14.0))
    asm.add("ScarfTail_Green", tail_g, "green", "Plate5_Scarf_3Color", exploded_offset=(0.0, -18.0, 14.0))
    asm.add("ScarfTail_White", fringe, "white", "Plate5_Scarf_3Color", exploded_offset=(0.0, -18.0, 14.0))

    return asm


def build_base_duck_only(tol: float = TOL, peg_radius: float = PEG_RADIUS) -> Assembly:
    """Build only the core 3 plates (Body, Head, Beak) ready for any custom swappable hat/accessory."""
    full = build_santa_duck(tol=tol, peg_radius=peg_radius)
    asm = Assembly(
        title="Modular Base Duck",
        description="Core 3-plate rubber duck (Body, Head, Beak) with open 10 mm hat & neck mounts.",
    )
    for cp in full.parts:
        if cp.plate in ("Plate1_Body_Yellow", "Plate2_Head_3Color", "Plate3_Beak_Orange"):
            asm.parts.append(cp)
    return asm


PRESETS: Dict[str, Dict[str, object]] = {
    "santa_duck": {
        "name": "Santa Rubber Duck (5 Plates)",
        "description": "Full 5-plate modular Santa Duck with wide tail, recessed beak, drooping fluffy Santa hat, and striped winter scarf.",
        "builder": build_santa_duck,
    },
    "base_duck": {
        "name": "Base Duck Only (3 Plates)",
        "description": "Core Body, Head, and Beak plates with exposed 10 mm standardized mounts for designing new swappable accessories.",
        "builder": build_base_duck_only,
    },
}


def get_preset_source(preset_id: str) -> str:
    """Return an editable standalone Python script for a preset."""
    if preset_id == "base_duck":
        return '''"""Modular Base Duck (Core 3 Plates) — ready for custom accessories."""

def build_model(tol=0.20, peg_radius=5.0):
    asm = build_base_duck_only(tol=tol, peg_radius=peg_radius)
    # Example: add a custom swappable hat on Plate4_CustomHat using make_hat_mount(...)
    # brim = cylinder(radius=16.5, depth=3.0, center=(0, -12.8, 48.3))
    # crown = cylinder(radius=11.0, depth=14.0, center=(0, -12.8, 55.0))
    # top_hat = make_hat_mount(brim + crown, tol=tol)
    # asm.add("TopHat_Black", top_hat, "black", "Plate4_TopHat", exploded_offset=(0, 0, 52))
    return asm
'''
    # Default: full editable Santa Duck script
    body_src = inspect.getsource(build_santa_duck)
    return (
        '"""Santa Rubber Duck — Modular 5-Plate Creality K3 Assembly (1 unit = 1 mm)."""\n\n'
        + body_src.replace("def build_santa_duck(", "def build_model(")
    )
