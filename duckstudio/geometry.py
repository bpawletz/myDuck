"""Watertight 3D geometry SDK powered by manifold3d and trimesh.

All units are millimeters (1.0 = 1 mm, Z-up), matching the standardized
modular rubber-duck coordinate system from reference/santa_duck.py.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import manifold3d as m3d
import numpy as np
import trimesh

from duckstudio.palette import (
    CREALITY_K3_BUILD_VOLUME_MM,
    FilamentColor,
    resolve_color,
    validate_plate_colors,
)

# ---------------------------------------------------------------------------
# Standardized Modular Duck Mount Constants (mm)
# ---------------------------------------------------------------------------
TOL: float = 0.20            # 0.20 mm clearance for snug, swappable friction-fit
PEG_RADIUS: float = 5.0      # Standardized 10 mm diameter peg for hats & neck swaps

NECK_CENTER: Tuple[float, float, float] = (0.0, -12.2, 26.5)
HAT_CENTER: Tuple[float, float, float] = (0.0, -12.8, 46.8)
SCARF_CENTER: Tuple[float, float, float] = (0.0, -13.0, 24.8)

Vec3 = Tuple[float, float, float]


def _vec(v: Sequence[float]) -> np.ndarray:
    return np.asarray(v, dtype=np.float64)


def _mesh_to_manifold(vertices: np.ndarray, faces: np.ndarray) -> m3d.Manifold:
    """Convert raw vertices/faces into a guaranteed outward-oriented Manifold."""
    tm = trimesh.Trimesh(vertices=vertices, faces=faces, process=True)
    tm.fix_normals()
    if tm.volume < 0:
        tm.invert()
    mesh = m3d.Mesh(
        vert_properties=np.ascontiguousarray(tm.vertices, dtype=np.float32),
        tri_verts=np.ascontiguousarray(tm.faces, dtype=np.uint32),
    )
    mesh.merge()
    return m3d.Manifold(mesh)


def _build_closed_rings_manifold(rings: List[np.ndarray]) -> m3d.Manifold:
    """Build a watertight Manifold from a sequence of closed vertex rings (N x 3)."""
    num_rings = len(rings)
    segs = len(rings[0])
    verts = np.vstack(rings)
    faces: List[Tuple[int, int, int]] = []

    for i in range(num_rings - 1):
        r0 = i * segs
        r1 = (i + 1) * segs
        for j in range(segs):
            jn = (j + 1) % segs
            faces.append((r0 + j, r0 + jn, r1 + jn))
            faces.append((r0 + j, r1 + jn, r1 + j))

    # Cap start ring with centroid fan
    c_start = verts[0:segs].mean(axis=0)
    idx_start = len(verts)
    verts = np.vstack([verts, c_start])
    for j in range(segs):
        jn = (j + 1) % segs
        faces.append((idx_start, jn, j))

    # Cap end ring with centroid fan
    r_last = (num_rings - 1) * segs
    c_end = verts[r_last:r_last + segs].mean(axis=0)
    idx_end = len(verts)
    verts = np.vstack([verts, c_end])
    for j in range(segs):
        jn = (j + 1) % segs
        faces.append((idx_end, r_last + j, r_last + jn))

    return _mesh_to_manifold(verts, np.asarray(faces, dtype=np.int64))


# ---------------------------------------------------------------------------
# Core Part Wrapper
# ---------------------------------------------------------------------------
class Part:
    """Immutable-style watertight 3D solid wrapping manifold3d.Manifold."""

    def __init__(self, manifold: m3d.Manifold):
        self._m = manifold

    @property
    def manifold(self) -> m3d.Manifold:
        return self._m

    def is_empty(self) -> bool:
        return self._m.is_empty()

    def volume(self) -> float:
        return float(self._m.volume())

    def bounding_box(self) -> Tuple[Vec3, Vec3]:
        bb = self._m.bounding_box()
        return ((float(bb[0]), float(bb[1]), float(bb[2])), (float(bb[3]), float(bb[4]), float(bb[5])))

    def size(self) -> Vec3:
        lo, hi = self.bounding_box()
        return (hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2])

    def to_trimesh(self) -> trimesh.Trimesh:
        mesh = self._m.to_mesh()
        verts = np.asarray(mesh.vert_properties[:, :3], dtype=np.float64)
        faces = np.asarray(mesh.tri_verts, dtype=np.int64)
        return trimesh.Trimesh(vertices=verts, faces=faces, process=False)

    # Boolean operations
    def union(self, other: "Part") -> "Part":
        return Part(self._m + other._m)

    def subtract(self, other: "Part") -> "Part":
        return Part(self._m - other._m)

    def intersect(self, other: "Part") -> "Part":
        return Part(self._m ^ other._m)

    def __add__(self, other: "Part") -> "Part":
        return self.union(other)

    def __sub__(self, other: "Part") -> "Part":
        return self.subtract(other)

    def __and__(self, other: "Part") -> "Part":
        return self.intersect(other)

    # Transforms (angles in degrees, XYZ Euler)
    def translate(self, x: float = 0.0, y: float = 0.0, z: float = 0.0) -> "Part":
        return Part(self._m.translate((float(x), float(y), float(z))))

    def rotate(self, rx: float = 0.0, ry: float = 0.0, rz: float = 0.0) -> "Part":
        """Rotate around X, Y, Z axes in degrees."""
        return Part(self._m.rotate((float(rx), float(ry), float(rz))))

    def scale(self, sx: float, sy: Optional[float] = None, sz: Optional[float] = None) -> "Part":
        if sy is None:
            sy = sx
        if sz is None:
            sz = sx
        return Part(self._m.scale((float(sx), float(sy), float(sz))))

    def mirror(self, normal: Vec3 = (1.0, 0.0, 0.0)) -> "Part":
        return Part(self._m.mirror(normal))

    def bisect_flat(self, plane_co: Vec3, plane_no: Vec3) -> "Part":
        """Keep geometry on the positive side of the plane (dot(p - plane_co, plane_no) >= 0) and cap flat."""
        n = _vec(plane_no)
        norm = np.linalg.norm(n)
        if norm == 0:
            raise ValueError("plane_no must be non-zero")
        n = n / norm
        offset = float(np.dot(_vec(plane_co), n))
        return Part(self._m.trim_by_plane((float(n[0]), float(n[1]), float(n[2])), offset))

    def add_fluff(self, strength: float = 0.85, scale: float = 3.5, seed: int = 0) -> "Part":
        """Apply smooth 3D procedural cloud-like displacement (watertight) for fuzzy brims/pom-poms."""
        refined = self._m.refine_to_length(max(1.2, scale * 0.45))
        tm = Part(refined).to_trimesh()
        v = tm.vertices
        normals = tm.vertex_normals

        freq = (2.0 * math.pi) / max(scale * 2.2, 0.5)
        p = v * freq + float(seed) * 1.37
        # Multi-octave smooth trigonometric fBm (deterministic, fast, no external noise deps)
        n1 = np.sin(p[:, 0] + 0.7 * np.cos(p[:, 1])) * np.cos(p[:, 1] + 0.7 * np.sin(p[:, 2])) * np.sin(p[:, 2] + 0.5 * p[:, 0])
        n2 = np.sin(2.1 * p[:, 1] - 1.3 * p[:, 2]) * np.cos(2.1 * p[:, 2] + 1.1 * p[:, 0])
        n3 = np.cos(3.3 * p[:, 0] + 2.7 * p[:, 1] - 1.9 * p[:, 2])
        disp = (0.55 * n1 + 0.30 * n2 + 0.15 * n3) * (strength * 0.75)

        new_verts = v + normals * disp[:, None]
        return Part(_mesh_to_manifold(new_verts, tm.faces))


# ---------------------------------------------------------------------------
# Primitive Builders
# ---------------------------------------------------------------------------
def union_all(parts: Sequence[Part]) -> Part:
    """Fast batch union of multiple Parts."""
    if not parts:
        return Part(m3d.Manifold())
    if len(parts) == 1:
        return parts[0]
    return Part(m3d.Manifold.batch_boolean([p.manifold for p in parts], m3d.OpType.Add))


def sphere(
    radius: float = 1.0,
    center: Vec3 = (0.0, 0.0, 0.0),
    scale: Union[float, Vec3] = (1.0, 1.0, 1.0),
    rotation: Vec3 = (0.0, 0.0, 0.0),
    segments: int = 44,
) -> Part:
    m = m3d.Manifold.sphere(float(radius), int(segments))
    p = Part(m)
    if isinstance(scale, (int, float)):
        if scale != 1.0:
            p = p.scale(scale)
    elif tuple(scale) != (1.0, 1.0, 1.0):
        p = p.scale(scale[0], scale[1], scale[2])
    if tuple(rotation) != (0.0, 0.0, 0.0):
        p = p.rotate(*rotation)
    if tuple(center) != (0.0, 0.0, 0.0):
        p = p.translate(*center)
    return p


def cylinder(
    radius: float,
    depth: float,
    center: Vec3 = (0.0, 0.0, 0.0),
    rotation: Vec3 = (0.0, 0.0, 0.0),
    segments: int = 40,
    radius_top: Optional[float] = None,
) -> Part:
    r_top = float(radius) if radius_top is None else float(radius_top)
    m = m3d.Manifold.cylinder(
        height=float(depth),
        radius_low=float(radius),
        radius_high=r_top,
        quality=int(segments),
        center=True,
    )
    p = Part(m)
    if tuple(rotation) != (0.0, 0.0, 0.0):
        p = p.rotate(*rotation)
    if tuple(center) != (0.0, 0.0, 0.0):
        p = p.translate(*center)
    return p


def cone(
    radius_bottom: float,
    radius_top: float,
    height: float,
    center: Vec3 = (0.0, 0.0, 0.0),
    rotation: Vec3 = (0.0, 0.0, 0.0),
    segments: int = 40,
) -> Part:
    return cylinder(radius_bottom, height, center=center, rotation=rotation, segments=segments, radius_top=radius_top)


def box(
    size_xyz: Vec3,
    center: Vec3 = (0.0, 0.0, 0.0),
    rotation: Vec3 = (0.0, 0.0, 0.0),
) -> Part:
    m = m3d.Manifold.cube((float(size_xyz[0]), float(size_xyz[1]), float(size_xyz[2])), center=True)
    p = Part(m)
    if tuple(rotation) != (0.0, 0.0, 0.0):
        p = p.rotate(*rotation)
    if tuple(center) != (0.0, 0.0, 0.0):
        p = p.translate(*center)
    return p


def extrude_polygon(
    points_2d: Sequence[Tuple[float, float]],
    height: float,
    center: Vec3 = (0.0, 0.0, 0.0),
    rotation: Vec3 = (0.0, 0.0, 0.0),
) -> Part:
    """Extrude a 2D polygon centered along Z by `height`."""
    poly = np.asarray(points_2d, dtype=np.float64)
    cs = m3d.CrossSection([poly])
    m = m3d.Manifold.extrude(cs, float(height)).translate((0.0, 0.0, -float(height) * 0.5))
    p = Part(m)
    if tuple(rotation) != (0.0, 0.0, 0.0):
        p = p.rotate(*rotation)
    if tuple(center) != (0.0, 0.0, 0.0):
        p = p.translate(*center)
    return p


def torus(
    major_radius: float,
    minor_radius: float,
    center: Vec3 = (0.0, 0.0, 0.0),
    rotation: Vec3 = (0.0, 0.0, 0.0),
    major_segs: int = 48,
    minor_segs: int = 24,
    z_scale: float = 1.0,
) -> Part:
    """Watertight torus built by revolving a 2D circle CrossSection."""
    angles = np.linspace(0.0, 2.0 * math.pi, minor_segs, endpoint=False)
    profile = np.column_stack([
        major_radius + minor_radius * np.cos(angles),
        minor_radius * z_scale * np.sin(angles),
    ])
    cs = m3d.CrossSection([profile])
    m = m3d.Manifold.revolve(cs, quality=int(major_segs), revolve_degrees=360.0)
    p = Part(m)
    if tuple(rotation) != (0.0, 0.0, 0.0):
        p = p.rotate(*rotation)
    if tuple(center) != (0.0, 0.0, 0.0):
        p = p.translate(*center)
    return p


def torus_arc(
    major_radius: float,
    minor_radius: float,
    angle_start: float,
    angle_end: float,
    center: Vec3 = (0.0, 0.0, 0.0),
    steps: int = 8,
    minor_segs: int = 22,
    z_scale: float = 1.0,
) -> Part:
    """Watertight capped arc of a torus (radians), ideal for striped collars/rings."""
    c = _vec(center)
    phis = np.linspace(0.0, 2.0 * math.pi, minor_segs, endpoint=False)
    cos_p = np.cos(phis)
    sin_p = np.sin(phis)
    rings: List[np.ndarray] = []

    for i in range(steps + 1):
        theta = angle_start + (angle_end - angle_start) * (i / steps)
        ct, st = math.cos(theta), math.sin(theta)
        ring_center = np.array([ct * major_radius, st * major_radius, 0.0])
        radial = np.array([ct, st, 0.0])
        up = np.array([0.0, 0.0, 1.0])
        ring = (
            c
            + ring_center
            + np.outer(cos_p, radial * minor_radius)
            + np.outer(sin_p, up * (minor_radius * z_scale))
        )
        rings.append(ring)

    return Part(_build_closed_rings_manifold(rings))


def loft_sections(
    sections: Sequence[Tuple[float, float, float, float]],
    segs: int = 36,
    flatten_top: float = 0.0,
) -> Part:
    """Loft elliptical Y-axis cross-sections: [(y, z_center, rx, rz), ...]."""
    angles = np.linspace(0.0, 2.0 * math.pi, segs, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)
    rings: List[np.ndarray] = []

    for y, zc, rx, rz in sections:
        x = cos_a * rx
        z = zc + sin_a * rz
        if flatten_top > 0.0:
            pos = sin_a > 0
            z = z.copy()
            z[pos] -= flatten_top * rz * (sin_a[pos] ** 2)
        ring = np.column_stack([x, np.full_like(x, y), z])
        rings.append(ring)

    return Part(_build_closed_rings_manifold(rings))


# ---------------------------------------------------------------------------
# Bezier Curve & Sweep Builders
# ---------------------------------------------------------------------------
def bezier_point(p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3, t: float) -> np.ndarray:
    u = 1.0 - t
    return (
        (u ** 3) * _vec(p0)
        + 3.0 * (u ** 2) * t * _vec(p1)
        + 3.0 * u * (t ** 2) * _vec(p2)
        + (t ** 3) * _vec(p3)
    )


def bezier_tangent(p0: Vec3, p1: Vec3, p2: Vec3, p3: Vec3, t: float) -> np.ndarray:
    u = 1.0 - t
    v = (
        3.0 * (u ** 2) * (_vec(p1) - _vec(p0))
        + 6.0 * u * t * (_vec(p2) - _vec(p1))
        + 3.0 * (t ** 2) * (_vec(p3) - _vec(p2))
    )
    norm = np.linalg.norm(v)
    return v / norm if norm > 1e-9 else np.array([0.0, 0.0, 1.0])


def sweep_bezier(
    p0: Vec3,
    p1: Vec3,
    p2: Vec3,
    p3: Vec3,
    radius_fn: Callable[[float], float],
    rings: int = 32,
    segs: int = 36,
    ref_vec: Vec3 = (0.0, 1.0, 0.0),
    t_start: float = 0.0,
    t_end: float = 1.0,
) -> Part:
    """Sweep a circular cross-section with variable radius along a cubic Bezier curve."""
    ref = _vec(ref_vec)
    angles = np.linspace(0.0, 2.0 * math.pi, segs, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)
    ring_list: List[np.ndarray] = []

    for i in range(rings + 1):
        t = t_start + (t_end - t_start) * (i / rings)
        center = bezier_point(p0, p1, p2, p3, t)
        tan = bezier_tangent(p0, p1, p2, p3, t)
        n = np.cross(tan, ref)
        if np.linalg.norm(n) < 1e-6:
            n = np.cross(tan, np.array([1.0, 0.0, 0.0]))
        n = n / np.linalg.norm(n)
        b = np.cross(tan, n)
        b = b / np.linalg.norm(b)
        r = float(radius_fn(t))
        ring = center + (np.outer(cos_a, n) + np.outer(sin_a, b)) * r
        ring_list.append(ring)

    return Part(_build_closed_rings_manifold(ring_list))


def sweep_bezier_ribbon(
    p0: Vec3,
    p1: Vec3,
    p2: Vec3,
    p3: Vec3,
    width: float,
    thickness: float,
    steps: int = 8,
    profile_segs: int = 16,
    t_start: float = 0.0,
    t_end: float = 1.0,
    forward: Vec3 = (0.0, -1.0, 0.0),
) -> Part:
    """Sweep an elliptical ribbon cross-section along a cubic Bezier curve."""
    fwd = _vec(forward)
    angles = np.linspace(0.0, 2.0 * math.pi, profile_segs, endpoint=False)
    cos_a = np.cos(angles)
    sin_a = np.sin(angles)
    ring_list: List[np.ndarray] = []

    for i in range(steps + 1):
        t = t_start + (t_end - t_start) * (i / steps)
        pt = bezier_point(p0, p1, p2, p3, t)
        tan = bezier_tangent(p0, p1, p2, p3, t)
        side = np.cross(tan, fwd)
        if np.linalg.norm(side) < 1e-6:
            side = np.cross(tan, np.array([1.0, 0.0, 0.0]))
        side = side / np.linalg.norm(side)
        normal = np.cross(side, tan)
        normal = normal / np.linalg.norm(normal)
        ring = pt + np.outer(cos_a, side * (width * 0.5)) + np.outer(sin_a, normal * (thickness * 0.5))
        ring_list.append(ring)

    return Part(_build_closed_rings_manifold(ring_list))


# ---------------------------------------------------------------------------
# Standardized Duck Mount Helpers (for swappable hats, heads, collars)
# ---------------------------------------------------------------------------
def hat_socket_cutter(tol: float = TOL, depth: float = 12.0) -> Part:
    """Standardized 10 mm + clearance vertical socket cutter for any swappable hat."""
    return cylinder(radius=PEG_RADIUS + tol, depth=depth, center=(0.0, -12.8, 50.5), segments=40)


def neck_socket_cutter(tol: float = TOL, depth: float = 12.0) -> Part:
    """Standardized 10 mm + clearance vertical socket cutter for any swappable head."""
    return cylinder(radius=PEG_RADIUS + tol, depth=depth, center=(0.0, -12.2, 31.0), segments=40)


def make_hat_mount(hat_part: Part, tol: float = TOL, flat_z: float = 46.8) -> Part:
    """Flatten bottom at Z=46.8 and cut the standardized swappable hat socket."""
    return hat_part.bisect_flat((0.0, 0.0, flat_z), (0.0, 0.0, 1.0)) - hat_socket_cutter(tol=tol)


# ---------------------------------------------------------------------------
# Multi-Plate Assembly Model
# ---------------------------------------------------------------------------
@dataclass
class ColoredPart:
    name: str
    part: Part
    color: str
    plate: str
    exploded_offset: Vec3 = (0.0, 0.0, 0.0)

    @property
    def filament(self) -> FilamentColor:
        return resolve_color(self.color)


@dataclass
class Assembly:
    title: str = "Modular Santa Duck"
    description: str = "Modular 3D-printable rubber duck with swappable accessories for Creality K3."
    parts: List[ColoredPart] = field(default_factory=list)

    def add(
        self,
        name: str,
        part: Part,
        color: str,
        plate: str,
        exploded_offset: Vec3 = (0.0, 0.0, 0.0),
    ) -> ColoredPart:
        cp = ColoredPart(name=name, part=part, color=color, plate=plate, exploded_offset=exploded_offset)
        self.parts.append(cp)
        return cp

    def plate_names(self) -> List[str]:
        return list(dict.fromkeys(p.plate for p in self.parts))

    def parts_for_plate(self, plate_name: str) -> List[ColoredPart]:
        return [p for p in self.parts if p.plate == plate_name]

    def plate_summary(self) -> List[Dict[str, object]]:
        summaries = []
        bx, by, bz = CREALITY_K3_BUILD_VOLUME_MM
        for plate_name in self.plate_names():
            p_parts = self.parts_for_plate(plate_name)
            color_check = validate_plate_colors(plate_name, [p.color for p in p_parts])
            bbs = [p.part.bounding_box() for p in p_parts if not p.part.is_empty()]
            if bbs:
                min_pt = [min(bb[0][i] for bb in bbs) for i in range(3)]
                max_pt = [max(bb[1][i] for bb in bbs) for i in range(3)]
                dims = [round(max_pt[i] - min_pt[i], 2) for i in range(3)]
            else:
                dims = [0.0, 0.0, 0.0]

            fits_bed = dims[0] <= bx and dims[1] <= by and dims[2] <= bz
            total_vol_cm3 = round(sum(p.part.volume() for p in p_parts) / 1000.0, 2)
            # Rough PLA estimate: ~1.24 g/cm3 at ~25% effective infill+walls
            est_grams = round(total_vol_cm3 * 1.24 * 0.35, 1)

            summaries.append({
                **color_check,
                "part_count": len(p_parts),
                "parts": [
                    {
                        "name": p.name,
                        "color": p.filament.key,
                        "hex": p.filament.hex,
                        "volume_cm3": round(p.part.volume() / 1000.0, 2),
                        "watertight": p.part.manifold.status() == m3d.Error.NoError,
                    }
                    for p in p_parts
                ],
                "dimensions_mm": {"x": dims[0], "y": dims[1], "z": dims[2]},
                "fits_k3_bed": fits_bed,
                "volume_cm3": total_vol_cm3,
                "est_filament_g": est_grams,
            })
        return summaries
