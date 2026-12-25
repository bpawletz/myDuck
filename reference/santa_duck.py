import bpy
import bmesh
import math
import os
from mathutils import Vector

# ---------------------------------------------------------
# 1. Settings & Standardized Mounts (1 Blender Unit = 1 mm)
# ---------------------------------------------------------
TOL = 0.20            # 0.20 mm clearance for snug, swappable friction-fit
PEG_RADIUS = 5.0      # Standardized 10 mm diameter peg for all hats & neck swaps
EXPLODED_VIEW = True  # True = show separated plates; False = assembled preview
EXPORT_STLS = False   # Set True to export all STLs to Desktop/SantaDuck_STLs

EXPORT_DIR = os.path.join(os.path.expanduser("~"), "Desktop", "SantaDuck_STLs")

def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 0.001
    scene.unit_settings.length_unit = 'MILLIMETERS'

def make_collection(name):
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col

def move_to_collection(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj

def make_material(name, color, roughness=0.45):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.diffuse_color = color
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
    return mat

def set_smooth_and_subsurf(obj, levels=2):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_smooth()
    if levels > 0:
        mod = obj.modifiers.new(name="Subsurf", type='SUBSURF')
        mod.levels = levels
        mod.render_levels = levels

def add_fluff(obj, strength=1.0, scale=3.6):
    tex = bpy.data.textures.new(name=f"{obj.name}_FluffTex", type='CLOUDS')
    tex.noise_scale = scale
    mod = obj.modifiers.new(name="Fluff", type='DISPLACE')
    mod.texture = tex
    mod.strength = strength

def apply_all_modifiers(obj):
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for mod in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)

def finalize_mesh(obj):
    apply_all_modifiers(obj)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj

def bool_op(target_obj, other_obj, operation='UNION'):
    finalize_mesh(target_obj)
    finalize_mesh(other_obj)
    mod = target_obj.modifiers.new(name=f"Bool_{operation}", type='BOOLEAN')
    mod.operation = operation
    mod.solver = 'EXACT'
    mod.object = other_obj
    apply_all_modifiers(target_obj)
    bpy.data.objects.remove(other_obj, do_unlink=True)
    return target_obj

def join_objects(name, objs, mat, col):
    for obj in objs:
        apply_all_modifiers(obj)
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    merged = bpy.context.active_object
    merged.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    merged.data.materials.clear()
    merged.data.materials.append(mat)
    move_to_collection(merged, col)
    return merged

def bisect_flat(obj, plane_co, plane_no):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    ret = bmesh.ops.bisect_plane(
        bm,
        geom=geom,
        plane_co=plane_co,
        plane_no=plane_no,
        clear_inner=True,
        clear_outer=False,
    )
    cut_edges = [e for e in ret["geom_cut"] if isinstance(e, bmesh.types.BMEdge)]
    if cut_edges:
        bmesh.ops.contextual_create(bm, geom=cut_edges)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()

def make_cylinder(name, radius, depth, location, rotation=(0, 0, 0), vertices=32):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=depth, location=location, rotation=rotation
    )
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj

def make_box(name, size_xyz, location):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size_xyz
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj

def shift_objects(objs, offset):
    for obj in objs:
        obj.location += Vector(offset)

# ---------------------------------------------------------
# 2. Wide Swept Rubber-Duck Tail Builder
# ---------------------------------------------------------
def create_wide_duck_tail():
    mesh = bpy.data.meshes.new("WideTailMesh")
    obj = bpy.data.objects.new("WideTail", mesh)
    bpy.context.scene.collection.objects.link(obj)

    sections = [
        (16.0, 14.5, 19.0, 12.5),
        (24.0, 16.5, 17.5, 10.5),
        (31.0, 20.0, 14.0,  7.5),
        (36.5, 24.5, 10.0,  4.5),
        (40.5, 28.5,  5.5,  2.2),
    ]
    segs = 28
    bm = bmesh.new()
    rings = []

    for y, zc, rx, rz in sections:
        ring = []
        for j in range(segs):
            angle = 2.0 * math.pi * j / segs
            x = math.cos(angle) * rx
            z = zc + math.sin(angle) * rz
            if math.sin(angle) > 0:
                z -= 0.15 * rz * (math.sin(angle) ** 2)
            ring.append(bm.verts.new((x, y, z)))
        rings.append(ring)

    for i in range(len(rings) - 1):
        for j in range(segs):
            j_next = (j + 1) % segs
            bm.faces.new((rings[i][j], rings[i][j_next], rings[i + 1][j_next], rings[i + 1][j]))

    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    set_smooth_and_subsurf(obj, 2)
    return obj

# ---------------------------------------------------------
# 3. Bezier Curves & Swappable Scarf Builders
# ---------------------------------------------------------
def bezier_point(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u**3)*p0 + 3*(u**2)*t*p1 + 3*u*(t**2)*p2 + (t**3)*p3

def bezier_tangent(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (3*(u**2)*(p1 - p0) + 6*u*t*(p2 - p1) + 3*(t**2)*(p3 - p2)).normalized()

HAT_P0 = Vector((0.0, -12.8, 46.2))
HAT_P1 = Vector((3.0,  -9.5, 67.5))
HAT_P2 = Vector((17.0, -4.5, 64.0))
HAT_P3 = Vector((16.8, -6.5, 52.0))

# Straight-drop scarf tail centered at X = 4.0, raised at top to fully cover the peg
SCARF_P0 = Vector((4.0, -32.2, 26.8))
SCARF_P1 = Vector((4.0, -32.3, 20.0))
SCARF_P2 = Vector((4.0, -32.3, 13.0))
SCARF_P3 = Vector((4.0, -32.2,  7.0))

def build_swappable_scarf(col, mats):
    """Builds a wide-opening removable striped collar with a centered socket + tabbed tail."""
    # 1. Wide Striped Collar (inner radius 12.4 mm clears the head cleanly)
    center = Vector((0.0, -13.0, 24.8))
    major_r, minor_r = 15.5, 3.1
    minor_segs, steps_per_stripe, num_stripes = 18, 4, 12
    overlap = 0.015
    c_red, c_green = [], []

    for s in range(num_stripes):
        a_start = (2.0 * math.pi * s / num_stripes) - overlap
        a_end = (2.0 * math.pi * (s + 1) / num_stripes) + overlap
        mesh = bpy.data.meshes.new(f"ScarfCollar_{s}")
        obj = bpy.data.objects.new(f"ScarfCollar_{s}", mesh)
        col.objects.link(obj)

        bm = bmesh.new()
        rings = []
        for i in range(steps_per_stripe + 1):
            theta = a_start + (a_end - a_start) * (i / steps_per_stripe)
            ring_center = Vector((math.cos(theta) * major_r, math.sin(theta) * major_r, 0.0))
            radial = Vector((math.cos(theta), math.sin(theta), 0.0))
            up = Vector((0.0, 0.0, 1.0))
            ring = []
            for j in range(minor_segs):
                phi = 2.0 * math.pi * j / minor_segs
                pt = ring_center + (math.cos(phi) * radial * minor_r) + (math.sin(phi) * up * (minor_r * 1.1))
                ring.append(bm.verts.new(pt + center))
            rings.append(ring)

        for i in range(steps_per_stripe):
            for j in range(minor_segs):
                j_next = (j + 1) % minor_segs
                bm.faces.new((rings[i][j], rings[i][j_next], rings[i + 1][j_next], rings[i + 1][j]))
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        set_smooth_and_subsurf(obj, 1)

        (c_red if s % 2 == 0 else c_green).append(obj)

    collar_r = join_objects("ScarfCollar_Red",   c_red,   mats["red"],   col)
    collar_g = join_objects("ScarfCollar_Green", c_green, mats["green"], col)
    bisect_flat(collar_r, (0, 0, 22.0), (0, 0, 1))
    bisect_flat(collar_g, (0, 0, 22.0), (0, 0, 1))

    # Cut clean rectangular socket dead-center inside the front-right green stripe (X = 4.0)
    socket_size = (3.6 + TOL * 2, 5.8, 2.4 + TOL * 2)
    socket_loc  = (4.0, -30.1, 24.8)
    bool_op(collar_g, make_box("Cutter_ScarfSocket_G", socket_size, socket_loc), 'DIFFERENCE')

    # 2. Straight-Drop Striped Tail with Matching Flush Peg
    width, thickness = 6.2, 2.8
    steps_per_stripe, num_tail_stripes, profile_segs = 4, 5, 14
    overlap = 0.012
    t_red, t_green, t_white = [], [], []

    for s in range(num_tail_stripes):
        t0 = max(0.0, (s / num_tail_stripes) - overlap)
        t1 = min(1.0, ((s + 1) / num_tail_stripes) + overlap)
        mesh = bpy.data.meshes.new(f"ScarfTail_{s}")
        obj = bpy.data.objects.new(f"ScarfTail_{s}", mesh)
        col.objects.link(obj)

        bm = bmesh.new()
        rings = []
        for i in range(steps_per_stripe + 1):
            t = t0 + (t1 - t0) * (i / steps_per_stripe)
            pt = bezier_point(SCARF_P0, SCARF_P1, SCARF_P2, SCARF_P3, t)
            tan = bezier_tangent(SCARF_P0, SCARF_P1, SCARF_P2, SCARF_P3, t)
            forward = Vector((0.0, -1.0, 0.0))
            side = tan.cross(forward).normalized()
            normal = side.cross(tan).normalized()
            ring = []
            for j in range(profile_segs):
                angle = 2.0 * math.pi * j / profile_segs
                offset = (math.cos(angle) * side * (width * 0.5)) + (math.sin(angle) * normal * (thickness * 0.5))
                ring.append(bm.verts.new(pt + offset))
            rings.append(ring)

        for i in range(steps_per_stripe):
            for j in range(profile_segs):
                j_next = (j + 1) % profile_segs
                bm.faces.new((rings[i][j], rings[i][j_next], rings[i + 1][j_next], rings[i + 1][j]))
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(mesh)
        bm.free()
        set_smooth_and_subsurf(obj, 1)

        (t_green if s % 2 == 0 else t_red).append(obj)

    # Compact peg tucked cleanly behind the top green stripe
    tail_tab = make_box("ScarfTail_Tab", (3.6, 4.4, 2.4), (4.0, -29.8, 24.8))
    t_green.append(tail_tab)

    end_pt = SCARF_P3
    for x_off in (-2.0, 0.0, 2.0):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=12, radius=0.85, depth=3.0,
            location=(end_pt.x + x_off, end_pt.y, end_pt.z - 1.2),
            rotation=(0, 0, 0)
        )
        fringe = bpy.context.active_object
        set_smooth_and_subsurf(fringe, 1)
        t_white.append(fringe)

    tail_objs = [
        join_objects("ScarfTail_Red",   t_red,   mats["red"],   col),
        join_objects("ScarfTail_Green", t_green, mats["green"], col),
        join_objects("ScarfTail_White", t_white, mats["white"], col),
    ]
    return [collar_r, collar_g], tail_objs

# ---------------------------------------------------------
# 4. Build All 5 Modular Plates
# ---------------------------------------------------------
def build_swappable_duck():
    clear_scene()

    mats = {
        "yellow": make_material("Filament_Yellow", (1.00, 0.78, 0.02, 1.0), 0.35),
        "orange": make_material("Filament_Orange", (1.00, 0.30, 0.02, 1.0), 0.35),
        "white":  make_material("Filament_White",  (0.95, 0.95, 0.96, 1.0), 0.60),
        "black":  make_material("Filament_Black",  (0.02, 0.02, 0.02, 1.0), 0.20),
        "red":    make_material("Filament_Red",    (0.78, 0.05, 0.05, 1.0), 0.50),
        "green":  make_material("Filament_Green",  (0.04, 0.48, 0.14, 1.0), 0.50),
    }

    c_body  = make_collection("Plate1_Body_Yellow")
    c_head  = make_collection("Plate2_Head_3Color")
    c_beak  = make_collection("Plate3_Beak_Orange")
    c_hat   = make_collection("Plate4_Hat_2Color")
    c_scarf = make_collection("Plate5_Scarf_3Color")

    # =====================================================
    # PLATE 1: PLAIN BODY (1-COLOR YELLOW) + STANDARDIZED NECK PEG
    # =====================================================
    bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24, radius=1.0, location=(0, 4.5, 12.5))
    body = bpy.context.active_object
    body.name = "Body_Yellow"
    body.scale = (23.0, 29.0, 18.5)
    set_smooth_and_subsurf(body, 2)
    finalize_mesh(body)

    bool_op(body, create_wide_duck_tail(), 'UNION')

    for x_sign in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=1.0, location=(x_sign * 19.5, 4.5, 15.5))
        wing = bpy.context.active_object
        wing.scale = (5.5, 15.5, 8.5)
        wing.rotation_euler = (math.radians(8), math.radians(x_sign * -12), math.radians(x_sign * -8))
        set_smooth_and_subsurf(wing, 2)
        bool_op(body, wing, 'UNION')

    bool_op(body, make_cylinder("Cutter_NeckPad", radius=11.0, depth=10.0, location=(0, -12.2, 31.5)), 'DIFFERENCE')

    neck_peg = make_cylinder("Integrated_NeckPeg", radius=PEG_RADIUS, depth=14.0, location=(0, -12.2, 29.5))
    bool_op(body, neck_peg, 'UNION')

    bool_op(body, make_box("Cutter_Floor", (120, 140, 40), (0, 10, -20)), 'DIFFERENCE')

    body.data.materials.clear()
    body.data.materials.append(mats["yellow"])
    move_to_collection(body, c_body)

    # =====================================================
    # PLATE 3: SEPARATE BEAK (ORANGE, FLAT-BACKED)
    # =====================================================
    bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=1.0, location=(0, -29.8, 35.8))
    beak = bpy.context.active_object
    beak.name = "Beak_Orange"
    beak.scale = (8.0, 8.8, 3.2)
    beak.rotation_euler = (math.radians(-5), 0, 0)
    set_smooth_and_subsurf(beak, 2)
    finalize_mesh(beak)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=1.0, location=(0, -28.4, 33.2))
    b_bot = bpy.context.active_object
    b_bot.scale = (6.6, 7.2, 2.5)
    b_bot.rotation_euler = (math.radians(10), 0, 0)
    set_smooth_and_subsurf(b_bot, 2)
    bool_op(beak, b_bot, 'UNION')

    bisect_flat(beak, (0, -26.5, 0), (0, -1, 0))
    beak.data.materials.clear()
    beak.data.materials.append(mats["orange"])
    move_to_collection(beak, c_beak)

    # =====================================================
    # PLATE 2: 3-COLOR HEAD (YELLOW/WHITE/BLACK) + STANDARDIZED HAT PEG
    # =====================================================
    bpy.ops.mesh.primitive_uv_sphere_add(segments=36, ring_count=24, radius=15.5, location=(0, -14.0, 38.0))
    head = bpy.context.active_object
    head.name = "Head_Yellow"
    head.scale = (1.0, 1.02, 0.96)
    set_smooth_and_subsurf(head, 2)
    finalize_mesh(head)

    bool_op(head, make_box("Cutter_HeadBot", (60, 60, 30), (0, -14.0, 11.5)), 'DIFFERENCE')
    bool_op(head, make_box("Cutter_HeadTop", (60, 60, 30), (0, -14.0, 61.8)), 'DIFFERENCE')

    hat_peg = make_cylinder("Integrated_HatPeg", radius=PEG_RADIUS, depth=10.0, location=(0, -12.8, 49.8))
    bool_op(head, hat_peg, 'UNION')

    bool_op(head, make_cylinder("Cutter_HeadNeck", radius=PEG_RADIUS + TOL, depth=12.0, location=(0, -12.2, 31.0)), 'DIFFERENCE')

    beak_cutter = beak.copy()
    beak_cutter.data = beak.data.copy()
    bpy.context.scene.collection.objects.link(beak_cutter)
    beak_center = Vector((0.0, -28.5, 34.8))
    for v in beak_cutter.data.vertices:
        v.co = beak_center + Vector((
            (v.co.x - beak_center.x) * 1.06,
            (v.co.y - beak_center.y) * 1.05,
            (v.co.z - beak_center.z) * 1.08,
        ))
    beak_cutter.data.update()
    bool_op(head, beak_cutter, 'DIFFERENCE')

    head.data.materials.clear()
    head.data.materials.append(mats["yellow"])
    move_to_collection(head, c_head)

    eye_w_parts, eye_b_parts = [], []
    for x_sign in (-1, 1):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=3.0, location=(x_sign * 7.2, -26.8, 41.2))
        ew = bpy.context.active_object
        set_smooth_and_subsurf(ew, 1)
        eye_w_parts.append(ew)

        bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=14, radius=1.9, location=(x_sign * 8.1, -28.6, 41.6))
        eb = bpy.context.active_object
        set_smooth_and_subsurf(eb, 1)
        eye_b_parts.append(eb)

    head_eyes_w = join_objects("Head_White", eye_w_parts, mats["white"], c_head)
    head_eyes_b = join_objects("Head_Black", eye_b_parts, mats["black"], c_head)

    # =====================================================
    # PLATE 4: SWAPPABLE SANTA HAT (2-COLOR: RED + WHITE)
    # =====================================================
    cone_mesh = bpy.data.meshes.new("SantaHat_ConeMesh")
    cone_obj = bpy.data.objects.new("SantaHat_Cone", cone_mesh)
    c_hat.objects.link(cone_obj)

    bm = bmesh.new()
    rings, segs = 28, 36
    ref_vec = Vector((0.0, 1.0, 0.0))
    ring_verts = []
    for i in range(rings + 1):
        t = i / rings
        center = bezier_point(HAT_P0, HAT_P1, HAT_P2, HAT_P3, t)
        tangent = bezier_tangent(HAT_P0, HAT_P1, HAT_P2, HAT_P3, t)
        normal = tangent.cross(ref_vec).normalized()
        binormal = tangent.cross(normal).normalized()
        radius = 13.8 * ((1.0 - t) ** 0.85) + 1.8
        ring = []
        for j in range(segs):
            angle = 2.0 * math.pi * j / segs
            offset = (math.cos(angle) * normal + math.sin(angle) * binormal) * radius
            ring.append(bm.verts.new(center + offset))
        ring_verts.append(ring)

    for i in range(rings):
        for j in range(segs):
            j_next = (j + 1) % segs
            bm.faces.new((ring_verts[i][j], ring_verts[i][j_next], ring_verts[i + 1][j_next], ring_verts[i + 1][j]))
    bm.faces.new(list(reversed(ring_verts[0])))
    bm.faces.new(ring_verts[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(cone_mesh)
    bm.free()
    set_smooth_and_subsurf(cone_obj, 1)
    hat_red = join_objects("Hat_Red", [cone_obj], mats["red"], c_hat)

    hat_white_parts = []
    bpy.ops.mesh.primitive_torus_add(
        major_segments=48, minor_segments=20, major_radius=14.2, minor_radius=3.6,
        location=(0, -12.8, 47.2)
    )
    brim = bpy.context.active_object
    set_smooth_and_subsurf(brim, 1)
    add_fluff(brim, strength=0.9, scale=3.5)
    hat_white_parts.append(brim)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=28, ring_count=18, radius=5.4, location=HAT_P3)
    pom = bpy.context.active_object
    set_smooth_and_subsurf(pom, 1)
    add_fluff(pom, strength=0.9, scale=3.2)
    hat_white_parts.append(pom)

    hat_white = join_objects("Hat_White", hat_white_parts, mats["white"], c_hat)

    bisect_flat(hat_red,   (0, 0, 46.8), (0, 0, 1))
    bisect_flat(hat_white, (0, 0, 46.8), (0, 0, 1))
    bool_op(hat_red, make_cylinder("Cutter_HatPin", radius=PEG_RADIUS + TOL, depth=12.0, location=(0, -12.8, 50.5)), 'DIFFERENCE')

    # =====================================================
    # PLATE 5: SWAPPABLE WINTER SCARF (3-COLOR: RED + GREEN + WHITE)
    # =====================================================
    collar_objs, tail_objs = build_swappable_scarf(c_scarf, mats)

    # =====================================================
    # EXPLODED VIEW
    # =====================================================
    if EXPLODED_VIEW:
        shift_objects(collar_objs,                      (0,   0, 14))
        shift_objects(tail_objs,                        (0, -18, 14))
        shift_objects([head, head_eyes_w, head_eyes_b], (0,   0, 30))
        shift_objects([beak],                           (0, -18, 30))
        shift_objects([hat_red, hat_white],             (0,   0, 52))

# ---------------------------------------------------------
# 5. Single-Folder STL Export (All 5 Plates)
# ---------------------------------------------------------
def export_all_stls():
    os.makedirs(EXPORT_DIR, exist_ok=True)
    plates = [
        "Plate1_Body_Yellow",
        "Plate2_Head_3Color",
        "Plate3_Beak_Orange",
        "Plate4_Hat_2Color",
        "Plate5_Scarf_3Color",
    ]
    for plate_name in plates:
        col = bpy.data.collections.get(plate_name)
        if not col:
            continue
        meshes = [obj for obj in col.objects if obj.type == 'MESH']
        bpy.context.view_layer.update()
        min_z = min((obj.matrix_world @ v.co).z for obj in meshes for v in obj.data.vertices)
        for obj in meshes:
            obj.location.z -= min_z
        bpy.context.view_layer.update()

        for obj in meshes:
            bpy.ops.object.select_all(action='DESELECT')
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            out_path = os.path.join(EXPORT_DIR, f"{obj.name}.stl")
            if hasattr(bpy.ops.wm, "stl_export"):
                bpy.ops.wm.stl_export(filepath=out_path, export_selected_objects=True, global_scale=1.0, use_scene_unit=False)
            else:
                bpy.ops.export_mesh.stl(filepath=out_path, use_selection=True, global_scale=1.0, use_scene_unit=False)

        for obj in meshes:
            obj.location.z += min_z
        bpy.context.view_layer.update()
    print(f"Exported all STLs to: {EXPORT_DIR}")

build_swappable_duck()
if EXPORT_STLS:
    export_all_stls()