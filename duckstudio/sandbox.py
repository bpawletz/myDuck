"""Safe execution sandbox for Duck Studio Python geometry scripts."""

from __future__ import annotations

import ast
import math
import time
import traceback
from dataclasses import dataclass
from typing import Any, Dict, Optional

import numpy as np

from duckstudio import geometry as geom
from duckstudio.geometry import Assembly
from duckstudio.palette import DEFAULT_PALETTE
from duckstudio.presets.santa_duck import build_base_duck_only, build_santa_duck

ALLOWED_IMPORTS = {"math", "numpy", "np", "duckstudio", "duckstudio.geometry", "duckstudio.presets"}

SAFE_BUILTINS: Dict[str, Any] = {
    "abs": abs,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "filter": filter,
    "float": float,
    "int": int,
    "isinstance": isinstance,
    "len": len,
    "list": list,
    "map": map,
    "max": max,
    "min": min,
    "pow": pow,
    "range": range,
    "reversed": reversed,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
    "zip": zip,
    "True": True,
    "False": False,
    "None": None,
}


def _safe_import(name: str, globals=None, locals=None, fromlist=(), level=0):
    if name in ALLOWED_IMPORTS or any(name.startswith(p + ".") for p in ALLOWED_IMPORTS):
        return __import__(name, globals, locals, fromlist, level)
    raise ImportError(f"Import '{name}' is not allowed in Duck Studio model scripts.")


class ScriptValidationError(Exception):
    pass


def _validate_ast(source: str) -> None:
    """Reject obvious unsafe constructs before executing model code."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise ScriptValidationError(f"Syntax error at line {exc.lineno}: {exc.msg}") from exc

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name not in ALLOWED_IMPORTS and not alias.name.startswith("duckstudio."):
                        raise ScriptValidationError(f"Disallowed import: '{alias.name}'")
            else:
                mod = node.module or ""
                if mod not in ALLOWED_IMPORTS and not mod.startswith("duckstudio."):
                    raise ScriptValidationError(f"Disallowed import from: '{mod}'")
        elif isinstance(node, ast.Name) and node.id.startswith("__") and node.id != "__name__":
            raise ScriptValidationError(f"Disallowed dunder access: '{node.id}'")


@dataclass
class BuildResult:
    assembly: Assembly
    build_ms: float
    warnings: list[str]


def execute_model_script(
    source: str,
    tol: float = geom.TOL,
    peg_radius: float = geom.PEG_RADIUS,
) -> BuildResult:
    """Compile and run a model script defining `build_model(tol=..., peg_radius=...) -> Assembly`."""
    _validate_ast(source)

    builtins_ns = dict(SAFE_BUILTINS)
    builtins_ns["__import__"] = _safe_import

    namespace: Dict[str, Any] = {
        "__builtins__": builtins_ns,
        "math": math,
        "np": np,
        "numpy": np,
        # Geometry SDK symbols
        "Assembly": geom.Assembly,
        "Part": geom.Part,
        "TOL": tol,
        "PEG_RADIUS": peg_radius,
        "NECK_CENTER": geom.NECK_CENTER,
        "HAT_CENTER": geom.HAT_CENTER,
        "SCARF_CENTER": geom.SCARF_CENTER,
        "sphere": geom.sphere,
        "cylinder": geom.cylinder,
        "cone": geom.cone,
        "box": geom.box,
        "torus": geom.torus,
        "torus_arc": geom.torus_arc,
        "loft_sections": geom.loft_sections,
        "extrude_polygon": geom.extrude_polygon,
        "sweep_bezier": geom.sweep_bezier,
        "sweep_bezier_ribbon": geom.sweep_bezier_ribbon,
        "bezier_point": geom.bezier_point,
        "bezier_tangent": geom.bezier_tangent,
        "union_all": geom.union_all,
        "hat_socket_cutter": geom.hat_socket_cutter,
        "neck_socket_cutter": geom.neck_socket_cutter,
        "make_hat_mount": geom.make_hat_mount,
        "PALETTE": list(DEFAULT_PALETTE.keys()),
        # Starter preset builders
        "build_santa_duck": build_santa_duck,
        "build_base_duck_only": build_base_duck_only,
    }

    t0 = time.perf_counter()
    try:
        exec(compile(source, "<duck_model>", "exec"), namespace)
        build_fn = namespace.get("build_model")
        if not callable(build_fn):
            raise ScriptValidationError("Script must define a `build_model(tol=0.20, peg_radius=5.0)` function returning an `Assembly`.")

        try:
            assembly = build_fn(tol=tol, peg_radius=peg_radius)
        except TypeError:
            assembly = build_fn()

        if not isinstance(assembly, Assembly):
            raise ScriptValidationError(f"`build_model()` must return an `Assembly`, got {type(assembly).__name__}.")
        if not assembly.parts:
            raise ScriptValidationError("`build_model()` returned an empty Assembly with no parts.")
    except ScriptValidationError:
        raise
    except Exception as exc:
        tb = traceback.format_exc(limit=4)
        raise RuntimeError(f"Model build failed: {exc}\n{tb}") from exc

    build_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    warnings = [
        str(p["warning"])
        for p in assembly.plate_summary()
        if p.get("warning")
    ]
    return BuildResult(assembly=assembly, build_ms=build_ms, warnings=warnings)
