"""Filament color palette and Creality K3 4-color plate validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class FilamentColor:
    key: str
    name: str
    hex: str
    rgba: Tuple[float, float, float, float]
    roughness: float = 0.45

    @property
    def rgb_255(self) -> Tuple[int, int, int]:
        return (
            int(round(self.rgba[0] * 255)),
            int(round(self.rgba[1] * 255)),
            int(round(self.rgba[2] * 255)),
        )

    @property
    def rgba_255(self) -> Tuple[int, int, int, int]:
        return (*self.rgb_255, int(round(self.rgba[3] * 255)))


# Default filament library (matches santa_duck.py + common PLA/PETG colors)
DEFAULT_PALETTE: Dict[str, FilamentColor] = {
    "yellow": FilamentColor("yellow", "Yellow", "#FFC705", (1.00, 0.78, 0.02, 1.0), 0.35),
    "orange": FilamentColor("orange", "Orange", "#FF4D05", (1.00, 0.30, 0.02, 1.0), 0.35),
    "white":  FilamentColor("white",  "White",  "#F2F2F5", (0.95, 0.95, 0.96, 1.0), 0.60),
    "black":  FilamentColor("black",  "Black",  "#18181B", (0.09, 0.09, 0.11, 1.0), 0.25),
    "red":    FilamentColor("red",    "Red",    "#C70D0D", (0.78, 0.05, 0.05, 1.0), 0.50),
    "green":  FilamentColor("green",  "Green",  "#0A7A24", (0.04, 0.48, 0.14, 1.0), 0.50),
    "blue":   FilamentColor("blue",   "Blue",   "#1D63DC", (0.11, 0.39, 0.86, 1.0), 0.40),
    "cyan":   FilamentColor("cyan",   "Cyan",   "#06B6D4", (0.02, 0.71, 0.83, 1.0), 0.40),
    "purple": FilamentColor("purple", "Purple", "#7E22CE", (0.49, 0.13, 0.81, 1.0), 0.45),
    "pink":   FilamentColor("pink",   "Pink",   "#EC4899", (0.93, 0.28, 0.60, 1.0), 0.45),
    "gold":   FilamentColor("gold",   "Gold",   "#D4AF37", (0.83, 0.69, 0.22, 1.0), 0.30),
    "silver": FilamentColor("silver", "Silver", "#A1A1AA", (0.63, 0.63, 0.67, 1.0), 0.30),
    "brown":  FilamentColor("brown",  "Brown",  "#784524", (0.47, 0.27, 0.14, 1.0), 0.55),
    "gray":   FilamentColor("gray",   "Gray",   "#6B7280", (0.42, 0.45, 0.50, 1.0), 0.45),
}

CREALITY_K3_MAX_COLORS_PER_PLATE = 4
CREALITY_K3_BUILD_VOLUME_MM = (260.0, 260.0, 300.0)


def resolve_color(color_spec: str) -> FilamentColor:
    """Resolve a palette key ('yellow') or hex string ('#FF8800') to FilamentColor."""
    key = color_spec.strip().lower()
    if key in DEFAULT_PALETTE:
        return DEFAULT_PALETTE[key]
    if key.startswith("#") and len(key) in (4, 7):
        h = key[1:]
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r = int(h[0:2], 16) / 255.0
        g = int(h[2:4], 16) / 255.0
        b = int(h[4:6], 16) / 255.0
        return FilamentColor(key=key, name=key.upper(), hex=f"#{h.upper()}", rgba=(r, g, b, 1.0))
    return DEFAULT_PALETTE["gray"]


def validate_plate_colors(plate_name: str, color_keys: List[str]) -> Dict[str, object]:
    """Check a plate against Creality K3's 4-color limit."""
    unique_colors = list(dict.fromkeys(color_keys))
    count = len(unique_colors)
    ok = count <= CREALITY_K3_MAX_COLORS_PER_PLATE
    return {
        "plate": plate_name,
        "colors": [resolve_color(c).key for c in unique_colors],
        "color_hexes": {resolve_color(c).key: resolve_color(c).hex for c in unique_colors},
        "color_count": count,
        "max_colors": CREALITY_K3_MAX_COLORS_PER_PLATE,
        "k3_compatible": ok,
        "warning": None if ok else f"Plate '{plate_name}' uses {count} colors (Creality K3 max is {CREALITY_K3_MAX_COLORS_PER_PLATE}). Split into multiple plates.",
    }
