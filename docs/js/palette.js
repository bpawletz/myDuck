/**
 * Filament color palette and Creality K3 4-color plate validation (browser-side).
 */

export const CREALITY_K3_MAX_COLORS_PER_PLATE = 4;
export const CREALITY_K3_BUILD_VOLUME_MM = [260, 260, 300];

export const DEFAULT_PALETTE = {
  yellow: { key: "yellow", name: "Yellow", hex: "#FFC705", roughness: 0.35 },
  orange: { key: "orange", name: "Orange", hex: "#FF4D05", roughness: 0.35 },
  white:  { key: "white",  name: "White",  hex: "#F2F2F5", roughness: 0.60 },
  black:  { key: "black",  name: "Black",  hex: "#18181B", roughness: 0.25 },
  red:    { key: "red",    name: "Red",    hex: "#C70D0D", roughness: 0.50 },
  green:  { key: "green",  name: "Green",  hex: "#0A7A24", roughness: 0.50 },
  blue:   { key: "blue",   name: "Blue",   hex: "#1D63DC", roughness: 0.40 },
  cyan:   { key: "cyan",   name: "Cyan",   hex: "#06B6D4", roughness: 0.40 },
  purple: { key: "purple", name: "Purple", hex: "#7E22CE", roughness: 0.45 },
  pink:   { key: "pink",   name: "Pink",   hex: "#EC4899", roughness: 0.45 },
  gold:   { key: "gold",   name: "Gold",   hex: "#D4AF37", roughness: 0.30 },
  silver: { key: "silver", name: "Silver", hex: "#A1A1AA", roughness: 0.30 },
  brown:  { key: "brown",  name: "Brown",  hex: "#784524", roughness: 0.55 },
  gray:   { key: "gray",   name: "Gray",   hex: "#6B7280", roughness: 0.45 },
};

export function resolveColor(colorSpec) {
  const key = String(colorSpec || "gray").trim().toLowerCase();
  if (DEFAULT_PALETTE[key]) return DEFAULT_PALETTE[key];
  if (/^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(key)) {
    let hex = key.toUpperCase();
    if (hex.length === 4) {
      hex = "#" + hex[1] + hex[1] + hex[2] + hex[2] + hex[3] + hex[3];
    }
    return { key, name: hex, hex, roughness: 0.45 };
  }
  return DEFAULT_PALETTE.gray;
}

export function validatePlateColors(plateName, colorKeys) {
  const unique = [];
  const colorHexes = {};
  for (const raw of colorKeys) {
    const fil = resolveColor(raw);
    if (!colorHexes[fil.key]) {
      unique.push(fil.key);
      colorHexes[fil.key] = fil.hex;
    }
  }
  const count = unique.length;
  const ok = count <= CREALITY_K3_MAX_COLORS_PER_PLATE;
  return {
    plate: plateName,
    colors: unique,
    color_hexes: colorHexes,
    color_count: count,
    max_colors: CREALITY_K3_MAX_COLORS_PER_PLATE,
    k3_compatible: ok,
    warning: ok
      ? null
      : `Plate '${plateName}' uses ${count} colors (Creality K3 max is ${CREALITY_K3_MAX_COLORS_PER_PLATE}). Split into multiple plates.`,
  };
}
