"""
The looks' things in glass (DECISIONS.md D394): a boat, blossoms, a cup, a tent, stars, a nerve cell, modelled
by this code and rendered by Blender, so nothing is anyone else's and any of them can be made again.

    python benchmarks/glass_art.py [name ...]    # sakura-scene, star-spray, garden-flower; none: all
    FINE=0.4 LOOK=folder python benchmarks/glass_art.py ...    # coarse and quick, into a folder, to judge

Two pictures a look in src/cps/web/static/themes/: its `scene`, beside Today's title, and its `spray`, in the
corner of Today's next step; the streak's garden in src/cps/web/static/garden/; and Spark's body. It needs Blender's own
Python module, some hundred megabytes, in a venv of its own: `pip install bpy==4.5.* fonttools pillow`. A second run
gives the same picture to the eye, not to the byte: its light is sampled.
"""

from __future__ import annotations

import math
import os
import random
import sys
import time
from itertools import pairwise
from pathlib import Path

# isort: off
import bpy  # first: bmesh and mathutils come with it
import bmesh
from mathutils import Matrix, Vector

# isort: on
import numpy as np
from fontTools.pens.basePen import BasePen
from fontTools.svgLib.path import parse_path
from PIL import Image, ImageChops, ImageFilter

STATIC = Path(__file__).resolve().parents[1] / "src/cps/web/static"
FINE = float(os.environ.get("FINE", "1"))  # below 1: coarser and quicker


def lin(c: str, k: float = 1.0) -> tuple[float, float, float, float]:
    c = c.lstrip("#")
    v = [int(c[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return (*(k * (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in v), 1.0)


# -- the room -----------------------------------------------------------------------------------------------
def room(
    w: int,
    h: int,
    sky: list[tuple[float, str]],
    *,
    samples: int = 96,
    lamps: float = 1.0,
    tall: float = 3.0,
    centre=(0, 0, 0),
    tilt: float = 10,
    strong: float = 1.0,
    lamp_tint: str = "#ffffff",
):
    """An empty room: `sky` is what stands around, from below (-1) to above (1); big soft lamps, which the glass
    shows as its lights."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MADE.clear()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    c = sc.cycles
    c.device = "CPU"
    c.samples = int(samples * FINE)
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.02
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.max_bounces = 14
    c.transmission_bounces = 12
    c.glossy_bounces = 6
    c.diffuse_bounces = 3
    c.caustics_refractive = True
    c.caustics_reflective = False
    c.sample_clamp_indirect = 6
    c.blur_glossy = 0.4
    sc.render.resolution_x, sc.render.resolution_y = int(w * FINE), int(h * FINE)
    sc.render.film_transparent = True
    c.film_transparent_glass = False
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    world = bpy.data.worlds.new("w")
    sc.world = world
    world.use_nodes = True
    n, wire = world.node_tree.nodes, world.node_tree.links
    bg = n["Background"]
    co = n.new("ShaderNodeTexCoord")
    sep = n.new("ShaderNodeSeparateXYZ")
    wire.new(co.outputs["Generated"], sep.inputs[0])
    add = n.new("ShaderNodeMath")
    add.operation = "MULTIPLY_ADD"
    add.inputs[1].default_value = 0.35
    wire.new(sep.outputs["X"], add.inputs[0])
    wire.new(sep.outputs["Z"], add.inputs[2])
    m = n.new("ShaderNodeMapRange")
    m.inputs[1].default_value = -1
    m.inputs[2].default_value = 1
    wire.new(add.outputs[0], m.inputs[0])
    ramp = n.new("ShaderNodeValToRGB")
    wire.new(m.outputs[0], ramp.inputs[0])
    e = ramp.color_ramp.elements
    for i, (at, col) in enumerate(sky):
        el = e[i] if i < 2 else e.new((at + 1) / 2)
        el.position = (at + 1) / 2
        el.color = lin(col)
    wire.new(ramp.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = strong
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.type = "PERSP"
    cam.data.lens = 90
    far = tall * (w / h if w > h else 1) * 90 / 36
    t = math.radians(tilt)
    at = Vector(centre)
    cam.location = at + Vector((0, -math.cos(t) * far, math.sin(t) * far))
    cam.rotation_euler = (math.pi / 2 - t, 0, 0)
    for (x, y, z), size, power, tint in (
        ((-3.4, -2.6, 4.4), (3.0, 3.0), 260, lamp_tint),
        ((4.2, 0.6, 2.6), (0.8, 4.4), 160, lamp_tint),
        ((-4.6, 1.2, 0.4), (0.5, 4.2), 90, lamp_tint),
        ((0.4, 4.4, 1.0), (6.0, 1.4), 120, lamp_tint),
    ):
        d = bpy.data.lights.new("lamp", "AREA")
        d.shape = "RECTANGLE"
        d.size, d.size_y = size
        d.energy = power * lamps
        d.color = lin(tint)[:3]
        o = bpy.data.objects.new("lamp", d)
        sc.collection.objects.link(o)
        o.location = at + Vector((x, y, z))
        o.rotation_euler = (at - o.location).to_track_quat("-Z", "Y").to_euler()
        o.visible_transmission = (
            False  # seen on the glass, never through it: a white hole in the middle of a sail
        )
    return sc


def shoot(path: str):
    sc = bpy.context.scene
    sc.render.filepath = path
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.render.image_settings.color_depth = "8"
    bpy.ops.render.render(write_still=True)


# -- what it is made of -------------------------------------------------------------------------------------
MADE: dict = {}


def glass(
    tint: str = "#ffffff",
    deep: float = 1.2,
    rough: float = 0.03,
    film: float = 380,
    ior: float = 1.42,
    glow: str = "",
    shine: float = 0.0,
    body: float = 0.0,
    skin: float = 0.35,
):
    """Glass: `tint` what a thickness of 1/`deep` leaves of the light; `film` the thickness (nm) of the soap that
    gives it a rainbow's edge; `glow` a light of its own; `body` how milky it is; `skin` how much each face of it
    is tinted."""
    key = (tint, deep, rough, film, ior, glow, shine, body, skin)
    if key in MADE:
        return MADE[key]
    m = bpy.data.materials.new("glass")
    m.use_nodes = True
    n, wire = m.node_tree.nodes, m.node_tree.links
    b = n["Principled BSDF"]
    r, g, bl, _ = lin(tint)
    k = max(body, skin)
    b.inputs["Base Color"].default_value = (1 - (1 - r) * k, 1 - (1 - g) * k, 1 - (1 - bl) * k, 1)
    b.inputs["Transmission Weight"].default_value = 1 - body * 0.6
    b.inputs["Roughness"].default_value = rough
    b.inputs["IOR"].default_value = ior
    b.inputs["Thin Film Thickness"].default_value = film
    b.inputs["Thin Film IOR"].default_value = 1.33
    b.inputs["Coat Weight"].default_value = 0.6
    b.inputs["Coat Roughness"].default_value = 0.02
    if glow:
        b.inputs["Emission Color"].default_value = lin(glow)
        b.inputs["Emission Strength"].default_value = shine
    v = n.new("ShaderNodeVolumeAbsorption")
    v.inputs["Color"].default_value = lin(tint)
    v.inputs["Density"].default_value = deep
    wire.new(v.outputs[0], n["Material Output"].inputs["Volume"])
    MADE[key] = m
    return m


def solid(tint: str, rough: float = 0.35, glow: float = 0.0, metal: float = 0.0):
    key = ("solid", tint, rough, glow, metal)
    if key in MADE:
        return MADE[key]
    m = bpy.data.materials.new("solid")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = lin(tint)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = 0.7
    b.inputs["Coat Roughness"].default_value = 0.05
    if glow:
        b.inputs["Emission Color"].default_value = lin(tint)
        b.inputs["Emission Strength"].default_value = glow
    MADE[key] = m
    return m


# -- the shapes ---------------------------------------------------------------------------------------------
class _Flat(BasePen):
    def __init__(self):
        super().__init__(None)
        self.lines: list[list[tuple[float, float]]] = []

    def _moveTo(self, p):
        self.lines.append([p])

    def _lineTo(self, p):
        a = self.lines[-1][-1]
        k = max(1, int(math.dist(a, p) / 0.6))
        self.lines[-1] += [
            (a[0] + (p[0] - a[0]) * i / k, a[1] + (p[1] - a[1]) * i / k) for i in range(1, k + 1)
        ]

    def _curveToOne(self, b, c, d):
        a = self.lines[-1][-1]
        k = max(6, int((math.dist(a, b) + math.dist(b, c) + math.dist(c, d)) / 0.6))
        for i in range(1, k + 1):
            t = i / k
            s = 1 - t
            self.lines[-1].append(
                tuple(s**3 * a[j] + 3 * s * s * t * b[j] + 3 * s * t * t * c[j] + t**3 * d[j] for j in (0, 1))
            )

    def _closePath(self):
        pass

    def _endPath(self):
        pass


def outline(d: str) -> list[list[tuple[float, float]]]:
    pen = _Flat()
    parse_path(d, pen)
    return pen.lines


def _keep(o, material, name="o"):
    o.name = name
    o.data.materials.clear()
    o.data.materials.append(material)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def _mesh(bm) -> bpy.types.Object:
    me = bpy.data.meshes.new("m")
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("o", me)
    bpy.context.scene.collection.objects.link(o)
    return o


def _apply(o):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    o.modifiers.clear()
    o.data = me
    return o


def melt(o, voxel: float = 0.02, soft: int = 12):
    """Its corners rounded as if it had been warm: made of small cubes again, and smoothed."""
    r = o.modifiers.new("r", "REMESH")
    r.mode = "VOXEL"
    r.voxel_size = voxel / max(0.5, FINE)
    s = o.modifiers.new("s", "SMOOTH")
    s.factor = 0.5
    s.iterations = int(soft * max(0.5, FINE) ** 2)
    return _apply(o)


def poured(
    d: str,
    material,
    *,
    size: float = 0.1,
    thick: float = 0.3,
    round_: float = 0.25,
    soft: int = 6,
    voxel: float = 0.02,
    name="poured",
):
    """A drawing's outline (SVG, y down) filled with glass as a drop fills a ring: `thick` deep in the middle, coming to
    nothing at its edge over a distance of `round_`. Its origin the drawing's."""
    bm = bmesh.new()
    edge = []
    for line in outline(d):
        if len(line) > 2 and math.dist(line[0], line[-1]) < 1e-6:
            line = line[:-1]
        edge += [(x * size, -y * size) for x, y in line]
        low = [bm.verts.new((x * size, -thick / 2, -y * size)) for x, y in line]
        face = bm.faces.new(low)
        new = bmesh.ops.extrude_face_region(bm, geom=[face])
        bmesh.ops.translate(
            bm, vec=(0, thick, 0), verts=[v for v in new["geom"] if isinstance(v, bmesh.types.BMVert)]
        )
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = melt(_mesh(bm), voxel, 2)
    me = o.data
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    e = np.array(edge)
    far = np.concatenate(
        [
            np.sqrt(((c[:, None, [0, 2]] - e[None]) ** 2).sum(2)).min(1)
            for c in np.array_split(co, max(1, len(co) // 4000))
        ]
    )
    lift = np.sqrt(np.clip(1 - (1 - np.minimum(far / round_, 1)) ** 2, 0, 1))
    co[:, 1] = np.sign(co[:, 1]) * thick / 2 * np.maximum(lift, 0.02)
    me.vertices.foreach_set("co", co.ravel())
    me.update()
    m = o.modifiers.new("s", "SMOOTH")
    m.factor = 0.5
    m.iterations = soft
    _apply(o)
    return _keep(o, material, name)


def ball(r: float, material, at=(0, 0, 0), flat=(1, 1, 1)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=r, location=at)
    o = bpy.context.active_object
    o.scale = flat
    return _keep(o, material, "ball")


def turned(profile: list[tuple[float, float]], material, at=(0, 0, 0), steps: int = 96, name="turned"):
    """A profile (radius, height) turned on a lathe."""
    bm = bmesh.new()
    rings = []
    for r, z in profile:
        rings.append(
            [
                bm.verts.new((r * math.cos(math.tau * k / steps), r * math.sin(math.tau * k / steps), z))
                for k in range(steps)
            ]
            if r > 1e-5
            else [bm.verts.new((0, 0, z))]
        )
    for a, b in pairwise(rings):
        for k in range(steps):
            q = [a[k % len(a)], a[(k + 1) % len(a)], b[(k + 1) % len(b)], b[k % len(b)]]
            q = list(dict.fromkeys(q))
            if len(q) > 2:
                bm.faces.new(q)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    o = _mesh(bm)
    o.location = at
    return _keep(o, material, name)


def smooth_line(points, k: int = 10):
    """A line through its points, rounded (Catmull-Rom)."""
    p = [Vector(q) for q in points]
    p = [p[0] * 2 - p[1], *p, p[-1] * 2 - p[-2]]
    out = []
    for i in range(1, len(p) - 2):
        a, b, c, d = p[i - 1 : i + 3]
        out += [
            0.5
            * ((2 * b) + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t**3)
            for t in (j / k for j in range(k))
        ]
    return [*out, p[-2]]


def tube(points, radius, material, *, round_: int = 10, straight=False, name="tube"):
    """A tube along points; `radius` a number, or one for each point."""
    pts = [Vector(p) for p in points] if straight else smooth_line(points)
    cu = bpy.data.curves.new("c", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 1
    cu.bevel_resolution = round_ // 2 + 1
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, q in enumerate(pts):
        t = i / (len(pts) - 1)
        if isinstance(radius, (int, float)):
            r = radius
        else:
            x = t * (len(radius) - 1)
            j = min(int(x), len(radius) - 2)
            r = radius[j] + (radius[j + 1] - radius[j]) * (x - j)
        sp.points[i].co = (*q, 1)
        sp.points[i].radius = r
    o = bpy.data.objects.new("o", cu)
    bpy.context.scene.collection.objects.link(o)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
    new = bpy.data.objects.new("o", me)
    bpy.context.scene.collection.objects.link(new)
    bpy.data.objects.remove(o)
    return _keep(new, material, name)


def joined(objects, material, voxel=0.015, soft=8):
    """Several shapes flowed into one."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.join()
    return _keep(melt(bpy.context.active_object, voxel, soft), material, "joined")


def put(o, at=(0, 0, 0), turn=(0, 0, 0), size=1.0):
    o.location = at
    o.rotation_euler = [math.radians(a) for a in turn]
    o.scale = (size,) * 3 if isinstance(size, (int, float)) else size
    return o


def bent(o, by: float, axis: str = "z"):
    """Curved as a sail in the wind or a petal: what is far from the middle comes `by` towards the eye."""
    for v in o.data.vertices:
        v.co.y -= by * ((v.co.x**2 if "z" in axis else 0) + (v.co.z**2 if "x" in axis else 0))
    return o


# -- the things ---------------------------------------------------------------------------------------------
STAR = "M0-10.6C1.3-3.2 3.2-1.3 10.6 0 3.2 1.3 1.3 3.2 0 10.6-1.3 3.2-3.2 1.3-10.6 0-3.2-1.3-1.3-3.2 0-10.6Z"
PETAL = "M0 0.4C-5.6-2.4-6.4-9-1.8-10.8L0-9.2 1.8-10.8C6.4-9 5.6-2.4 0 0.4Z"
LEAF = "M0-11C7.4-6 7.4 5 0 11-7.4 5-7.4-6 0-11Z"


def star(at, size=1.0, tint="#4f7dff", glow="#3f6cff", shine=0.25, turn=0.0, deep=1.2, skin=0.5):
    return put(
        poured(
            STAR,
            glass(tint, deep, skin=skin, glow=glow, shine=shine),
            size=0.05,
            thick=0.42,
            round_=0.2,
            voxel=0.014,
            name="star",
        ),
        at,
        (0, turn, 0),
        size,
    )


def boat(at, size=1.0, main="#ff5a2e", jib="#fff3e2", hull="#d93a1f", mast="#ffffff", lean=0.0, dark=1.0):
    a = poured(
        "M1.5-27C11-20 16-9 15.4 0.6H1.5Z",
        glass(main, 2.0, skin=0.6, glow=main, shine=0.2 * dark),
        size=0.078,
        thick=0.42,
        round_=0.42,
    )
    bent(a, 0.16)
    a.location = (0.05, 0, 0.14)
    b = poured(
        "M-1.5-23.5C-9-15-11.5-7-11.5 0.6H-1.5Z",
        glass(jib, 0.9, skin=0.5, glow=jib, shine=0.05 * dark**6),
        size=0.078,
        thick=0.4,
        round_=0.36,
    )
    bent(b, 0.16)
    b.location = (-0.05, -0.05, 0.14)
    m = tube([(0, 0, -0.3), (0, 0, 2.26)], 0.036, glass(mast, 0.2, body=0.7), straight=True)
    h = poured(
        "M-17 2.6H20C18 10 13 12.4 8.6 12.4H-7.4C-12.6 12.4-16 9-17 2.6Z",
        glass(hull, 1.4, skin=0.6, glow=hull, shine=0.2 * dark),
        size=0.078,
        thick=0.8,
        round_=0.4,
    )
    h.location = (0, 0, 0.12)
    return group([a, b, m, h], at, (0, lean, 0), size)


def group(objects, at=(0, 0, 0), turn=(0, 0, 0), size=1.0):
    e = bpy.data.objects.new("group", None)
    bpy.context.scene.collection.objects.link(e)
    for o in objects:
        o.parent = e
    return put(e, at, turn, size)


def sea(at, tint="#22c3d4", shine=0.18, wide=1.0, deep=0.8, seed=0):
    d = [
        "M-44 13C-37 7-30 7-24 12-18 17-12 17-6 12 0 7 6 7 12 12 18 17 24 17 30 12 36 7 40 7 44 10V27H-44Z",
        "M-44 11C-38 16-32 16-25 11-19 7-13 8-7 13-1 17 6 16 12 11 18 7 25 8 31 13 36 17 40 16 44 13V27H-44Z",
    ][seed]
    return put(
        poured(d, glass(tint, deep, skin=0.5, glow=tint, shine=shine), size=0.062, thick=0.9, round_=0.4),
        at,
        size=(wide, 1, 1),
    )


def blossom(
    at, size=1.0, tint="#ff9fc0", glow="#ff7fab", turn=0.0, tip=(0, 0), shine=0.16, deep=1.0, gold="#ffcf5e"
):
    parts = []
    for k in range(5):
        p = poured(
            PETAL,
            glass(tint, deep, skin=0.45, glow=glow, shine=shine),
            size=0.075,
            thick=0.24,
            round_=0.2,
            voxel=0.018,
        )
        a = math.radians(72 * k)
        p.rotation_mode = "XYZ"
        p.matrix_world = (
            Matrix.Rotation(a, 4, "Y")
            @ Matrix.Rotation(math.radians(24), 4, "X")
            @ Matrix.Translation((0, 0, 0.03))
        )
        parts.append(p)
    for k in range(7):
        a = math.tau * (k + 0.3) / 7
        far = 0.26 + 0.05 * (k % 2)
        q = (far * math.sin(a), -0.3, far * math.cos(a))
        parts += [
            tube([(0, -0.08, 0), (q[0] * 0.6, -0.24, q[2] * 0.6), q], 0.011, glass("#ffe3ec", 0.3, body=0.5)),
            ball(0.035, glass(gold, 0.5, glow=gold, shine=0.7), at=q),
        ]
    parts.append(ball(0.085, glass(glow, 1.0, glow=glow, shine=0.5), at=(0, -0.12, 0)))
    return group(parts, at, (tip[0], turn, tip[1]), size)


def petal(at, size=1.0, tint="#ff9fc0", glow="#ff7fab", turn=(0, 0, 0), shine=0.18):
    return put(
        poured(
            PETAL,
            glass(tint, 1.0, skin=0.45, glow=glow, shine=shine),
            size=0.075,
            thick=0.2,
            round_=0.18,
            voxel=0.02,
        ),
        at,
        turn,
        size,
    )


def leaf(at, size=1.0, tint="#63b32e", glow="#58b01e", turn=(0, 0, 0), shine=0.16, vein="#e9ffc9", deep=1.4):
    a = poured(
        LEAF,
        glass(tint, deep, skin=0.5, glow=glow, shine=shine),
        size=0.075,
        thick=0.26,
        round_=0.26,
        voxel=0.018,
    )
    bent(a, 0.12, "x")
    b = tube(
        [(0, -0.17, -0.74), (0, -0.2, -0.2), (0, -0.19, 0.3), (0, -0.13, 0.62)],
        [0.022, 0.018, 0.012, 0.004],
        glass(vein, 0.4, body=0.6, glow=vein, shine=0.12),
    )
    ribs = [
        tube(
            [(0, -0.19, z), (s * 0.17, -0.17, z + 0.14), (s * 0.28, -0.12, z + 0.24)],
            [0.011, 0.007, 0.002],
            glass(vein, 0.4, body=0.6, glow=vein, shine=0.12),
        )
        for z in (-0.38, -0.08, 0.2)
        for s in (-1, 1)
    ]
    return group([a, b, *ribs], at, turn, size)


def lantern(at, size=1.0, tint="#ff7a4a", light="#ffb35a", shine=2.2):
    n = 48
    prof = (
        [(0.0, -0.62), (0.26, -0.62)]
        + [
            (0.62 * math.sqrt(max(0, 1 - (z / 0.78) ** 2)) * (1 + 0.035 * math.cos(z * 34)), z)
            for z in (-0.6 + 1.2 * i / n for i in range(n + 1))
        ]
        + [(0.26, 0.62), (0.0, 0.62)]
    )
    a = turned(prof, glass(tint, 0.9, skin=0.55, glow=light, shine=0.3))
    b = ball(0.2, solid(light, glow=shine), flat=(1, 1, 1.5))
    caps = [
        turned(
            [(0, z - 0.05), (0.25, z - 0.05), (0.27, z), (0.25, z + 0.05), (0, z + 0.05)],
            glass("#7c2440", 1.6, skin=0.7),
        )
        for z in (-0.66, 0.66)
    ]
    c = tube([(0, 0, 0.7), (0, 0, 1.5)], 0.016, glass("#c98a9c", 0.5, body=0.5), straight=True)
    d = tube(
        [(0, 0, -0.7), (0, 0, -1.05)],
        [0.05, 0.02],
        glass("#ff5a5a", 1, skin=0.6, glow="#ff5a5a", shine=0.3),
        straight=True,
    )
    return group([a, b, *caps, c, d], at, (0, 0, 0), size)


def cup(
    at,
    size=1.0,
    tea="#6b2f12",
    foam="#d79a5e",
    china="#fff6ea",
    saucer=True,
    steam=True,
    tint_steam="#ffffff",
    shine=0.05,
):
    wall = glass(china, 0.5, skin=0.2, glow=china, shine=shine)
    a = turned(
        [
            (0, 0),
            (0.42, 0),
            (0.6, 0.12),
            (0.78, 0.5),
            (0.84, 1.04),
            (0.87, 1.08),
            (0.8, 1.1),
            (0.74, 1.04),
            (0.68, 0.52),
            (0.52, 0.2),
            (0.36, 0.12),
            (0, 0.12),
        ],
        wall,
    )
    b = turned(
        [(0, 0.16), (0.36, 0.17), (0.5, 0.24), (0.655, 0.54), (0.7, 0.84), (0.0, 0.84)],
        glass(tea, 3.2, skin=0.75, glow=tea, shine=0.18),
    )
    c = turned(
        [(0, 0.842), (0.7, 0.842), (0.712, 0.875), (0.69, 0.9), (0, 0.9)], solid(foam, 0.35, glow=0.06)
    )
    h = tube(
        [(0.76, 0, 0.92), (1.05, 0, 0.98), (1.24, 0, 0.74), (1.1, 0, 0.42), (0.7, 0, 0.34)],
        [0.075, 0.085, 0.09, 0.08, 0.07],
        wall,
        round_=14,
    )
    parts = [a, b, c, h]
    if saucer:
        parts.append(
            turned(
                [
                    (0, -0.1),
                    (0.5, -0.1),
                    (1.0, -0.02),
                    (1.3, 0.09),
                    (1.32, 0.13),
                    (1.26, 0.14),
                    (0.95, 0.05),
                    (0.5, 0.0),
                    (0, 0.0),
                ],
                wall,
            )
        )
    if steam:
        w = glass(tint_steam, 0.2, skin=0.1, glow=tint_steam, shine=0.12)
        parts += [
            tube(
                [(-0.24, 0, 1.1), (-0.4, 0, 1.38), (-0.12, 0, 1.66), (-0.3, 0, 2.0)],
                [0.015, 0.06, 0.055, 0.008],
                w,
            ),
            tube(
                [(0.22, 0, 1.12), (0.06, 0, 1.42), (0.34, 0, 1.74), (0.16, 0, 2.12)],
                [0.015, 0.065, 0.06, 0.008],
                w,
            ),
        ]
    return group(parts, at, (0, 0, 0), size)


def bean(at, size=1.0, tint="#7a3a14", turn=(0, 0, 0), shine=0.16):
    a = ball(0.5, glass(tint, 2.2, skin=0.7, glow=tint, shine=shine), flat=(0.68, 0.5, 1))
    b = tube(
        [(0.02, -0.24, 0.44), (0.09, -0.27, 0.18), (-0.07, -0.27, -0.16), (0.0, -0.24, -0.44)],
        [0.01, 0.035, 0.035, 0.01],
        solid("#2e1204", 0.5),
    )
    return group([a, b], at, turn, size)


def bulb(at, size=1.0, light="#ffc65c", shine=3.0, tint="#ffe2a8"):
    a = turned(
        [
            (0, -0.52),
            (0.14, -0.5),
            (0.3, -0.36),
            (0.36, -0.14),
            (0.3, 0.08),
            (0.17, 0.26),
            (0.14, 0.34),
            (0, 0.34),
        ],
        glass(tint, 0.5, skin=0.4, glow=light, shine=0.35),
    )
    b = ball(0.13, solid(light, glow=shine), at=(0, 0, -0.16), flat=(1, 1, 1.3))
    c = turned(
        [(0, 0.32), (0.15, 0.32), (0.16, 0.36), (0.15, 0.52), (0, 0.54)], solid("#8a5a34", 0.4, metal=0.6)
    )
    return group([a, b, c], at, (0, 0, 0), size)


def fir(at, size=1.0, tint="#1f7a8c", snow="#f4fbff", shine=0.14, deep=1.1):
    a = melt(
        turned(
            [
                (0, 1.7),
                (0.05, 1.68),
                (0.36, 1.12),
                (0.2, 1.1),
                (0.52, 0.62),
                (0.3, 0.6),
                (0.68, 0.1),
                (0.6, 0.02),
                (0, 0.02),
            ],
            glass(tint),
        ),
        0.03,
        7,
    )
    _keep(a, glass(tint, deep, skin=0.55, glow=tint, shine=shine))
    parts = [a, turned([(0, -0.2), (0.11, -0.2), (0.1, 0.06), (0, 0.06)], glass("#8a5a3c", 1.2, skin=0.6))]
    if snow:
        for r, z, t in ((0.22, 1.42, 0.3), (0.36, 0.92, 0.22), (0.5, 0.42, 0.2)):
            k = 9
            line = [
                (
                    r * math.cos(math.tau * i / k) * (1 + 0.1 * (i % 2)),
                    r * math.sin(math.tau * i / k) * (1 + 0.1 * (i % 2)),
                    z + (0.05 if i % 2 else -0.05),
                )
                for i in range(k + 1)
            ]
            parts.append(tube(line, t * 0.2, glass(snow, 0.2, body=0.75, glow=snow, shine=0.1)))
        parts.append(ball(0.1, glass(snow, 0.2, body=0.75, glow=snow, shine=0.1), at=(0, 0, 1.68)))
    return group(parts, at, (0, 0, 0), size)


def snowman(at, size=1.0, hat="#1d4f7a", scarf="#e8362f"):
    ice = glass("#e6f5ff", 0.35, body=0.35, skin=0.35, glow="#dff1ff", shine=0.12)
    coal = solid("#12283a", 0.2)
    p = [ball(0.62, ice, at=(0, 0, 0.55), flat=(1, 1, 0.94)), ball(0.44, ice, at=(0, 0, 1.38))]
    p += [ball(0.05, coal, at=(x, -0.4, 1.47)) for x in (-0.15, 0.15)] + [
        ball(0.05, coal, at=(0, -0.61, z)) for z in (0.52, 0.78)
    ]
    p.append(
        tube(
            [(0, -0.4, 1.36), (0.12, -0.66, 1.33), (0.2, -0.86, 1.3)],
            [0.075, 0.045, 0.006],
            glass("#ff8a2a", 1.0, skin=0.7, glow="#ff7a1a", shine=0.4),
        )
    )
    k = 24
    red = glass(scarf, 1.4, skin=0.65, glow=scarf, shine=0.25)
    p += [
        tube(
            [
                (
                    0.4 * math.cos(math.tau * i / k),
                    0.4 * math.sin(math.tau * i / k),
                    1.05 + 0.02 * math.sin(2 * math.tau * i / k),
                )
                for i in range(k + 1)
            ],
            0.1,
            red,
        ),
        tube([(0.2, -0.36, 1.04), (0.3, -0.52, 0.86), (0.32, -0.56, 0.56)], [0.09, 0.09, 0.1], red),
    ]
    h = glass(hat, 1.4, skin=0.65, glow=hat, shine=0.2)
    p += [
        turned([(0, 1.7), (0.52, 1.7), (0.55, 1.735), (0.52, 1.77), (0, 1.77)], h),
        turned([(0, 1.76), (0.33, 1.76), (0.34, 1.8), (0.36, 2.2), (0.33, 2.25), (0, 2.25)], h),
        turned([(0, 1.79), (0.352, 1.79), (0.362, 1.92), (0, 1.92)], red),
    ]
    arm = glass("#8a5a3c", 1.0, skin=0.6)
    p += [
        tube(
            [(s * 0.55, 0, 0.85), (s * 0.82, -0.05, 1.05), (s * 1.02, -0.05, 1.28)], [0.045, 0.035, 0.02], arm
        )
        for s in (-1, 1)
    ] + [
        tube([(s * 0.86, -0.05, 1.09), (s * 1.04, -0.05, 1.1)], [0.026, 0.014], arm, straight=True)
        for s in (-1, 1)
    ]
    return group(p, at, (0, 0, 0), size)


def flake(at, size=1.0, tint="#bfe6ff", turn=0.0, shine=0.2):
    g = glass(tint, 0.6, skin=0.35, glow=tint, shine=shine)
    p = []
    for k in range(6):
        a = math.tau * k / 6

        def ray(r, off=0.0, a=a):
            return (r * math.sin(a) + off * math.cos(a), 0, r * math.cos(a) - off * math.sin(a))

        p.append(tube([ray(0), ray(1.0)], [0.07, 0.05], g, straight=True))
        p += [
            tube([ray(r), ray(r + 0.24, s * 0.24)], [0.045, 0.03], g, straight=True)
            for r in (0.42, 0.68)
            for s in (-1, 1)
        ]
    return put(joined(p, g, 0.022, 4), at, (0, turn, 0), size)


def tent(at, size=1.0, tint="#ff8a2e", door="#ffe2a0", light="#ffb84a", shine=1.6):
    bm = bmesh.new()
    v = [
        bm.verts.new(q)
        for q in (
            (-1.05, -0.55, 0),
            (1.05, -0.55, 0),
            (0, -0.45, 1.2),
            (-0.95, 0.75, 0),
            (0.95, 0.75, 0),
            (0, 0.65, 1.12),
        )
    ]
    for f in ((0, 1, 2), (3, 5, 4), (0, 2, 5, 3), (1, 4, 5, 2), (0, 3, 4, 1)):
        bm.faces.new([v[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    a = melt(_mesh(bm), 0.03, 6)
    _keep(a, glass(tint, 0.9, skin=0.6, glow=tint, shine=0.3))
    b = put(
        poured(
            "M0-9.6L5.4 0H-5.4Z",
            glass(door, 0.4, skin=0.4, glow=light, shine=shine),
            size=0.09,
            thick=0.16,
            round_=0.16,
        ),
        (0, -0.62, 0.05),
    )
    c = [
        tube(
            [(0, -0.58, 1.18), (s * 0.05, -0.64, 0.6), (s * 0.0, -0.68, 0.06)],
            0.018,
            glass("#8a3d10", 1, skin=0.7),
        )
        for s in (1,)
    ]
    p = [
        tube(
            [(s * 1.02, -0.6, 0.02), (s * 1.34, -0.66, -0.02)],
            [0.022, 0.012],
            glass("#ffe2a0", 0.5, body=0.5),
            straight=True,
        )
        for s in (-1, 1)
    ] + [ball(0.045, glass("#ffd27a", 0.5, glow="#ffd27a", shine=0.6), at=(0, -0.46, 1.24))]
    return group([a, b, *c, *p], at, (0, 0, 0), size)


def curtain(at, size=1.0, tint="#39f0b0", second="#6fb4ff", shine=0.5):
    """The northern lights: two ribbons of glass."""
    a = poured(
        "M-30 6C-22-6-14-8-6-1 2 6 10 7 18-1 22-5 27-7 32-6V-18C26-20 21-18 16-13 9-6 3-7-5-14-14-21-23-18-30-8Z",
        glass(tint, 0.6, skin=0.45, glow=tint, shine=shine, body=0.0),
        size=0.065,
        thick=0.3,
        round_=0.45,
    )
    b = poured(
        "M-26-9C-18-20-10-20-2-13 5-7 11-8 18-15 22-19 26-20 30-19V-27C24-29 19-27 14-22 8-16 3-17-4-22-13-28-21-26-26-19Z",
        glass(second, 0.6, skin=0.45, glow=second, shine=shine * 0.8),
        size=0.065,
        thick=0.26,
        round_=0.35,
    )
    b.location = (0.1, 0.35, 0.05)
    return group([a, b], at, (0, 0, 0), size)


def lighthouse(at, size=1.0, white="#f2fbff", red="#ff5a44", light="#ffd86a"):
    p = []
    for i, (z0, z1) in enumerate(((0, 0.42), (0.42, 0.84), (0.84, 1.26), (1.26, 1.68))):
        c, low, high = red if i % 2 == 0 else white, 0.42 - 0.1 * z0, 0.42 - 0.1 * z1
        p.append(
            turned(
                [(0, z0), (low, z0), (low + 0.012, (z0 + z1) / 2), (high, z1), (0, z1)],
                glass(c, 0.8, skin=0.6, glow=c, shine=0.16),
            )
        )
    p += [
        turned(
            [(0, 1.68), (0.36, 1.68), (0.38, 1.73), (0.36, 1.78), (0, 1.78)], glass("#1d4a63", 1.2, skin=0.6)
        ),
        turned([(0, 1.78), (0.2, 1.78), (0.21, 2.02), (0, 2.02)], glass(light, 0.4, glow=light, shine=1.8)),
        turned(
            [(0, 2.02), (0.27, 2.02), (0.14, 2.2), (0.02, 2.3), (0, 2.3)],
            glass(red, 1.2, skin=0.65, glow=red, shine=0.2),
        ),
    ]
    return group(p, at, (0, 0, 0), size)


def bowl(at, size=1.0, tea="#6fbf2a", foam="#b9e37a", wall="#f3ffe6"):
    g = glass(wall, 0.6, skin=0.3, glow=wall, shine=0.05)
    a = turned(
        [
            (0, 0),
            (0.42, 0),
            (0.46, 0.1),
            (0.78, 0.26),
            (1.02, 0.62),
            (1.06, 0.98),
            (1.02, 1.02),
            (0.96, 0.98),
            (0.92, 0.64),
            (0.7, 0.36),
            (0.36, 0.22),
            (0, 0.2),
        ],
        g,
    )
    b = turned(
        [(0, 0.23), (0.35, 0.25), (0.68, 0.39), (0.885, 0.66), (0.0, 0.7)],
        glass(tea, 1.4, skin=0.7, glow=tea, shine=0.3),
    )
    c = turned([(0, 0.66), (0.89, 0.66), (0.9, 0.7), (0.87, 0.735), (0, 0.735)], solid(foam, 0.4, glow=0.1))
    dots = [
        ball(
            0.05 + 0.03 * (k % 3),
            glass("#e9ffc4", 0.3, glow="#e9ffc4", shine=0.15),
            at=(0.5 * math.cos(k * 2.4), 0.5 * math.sin(k * 2.4), 0.74),
            flat=(1, 1, 0.5),
        )
        for k in range(7)
    ]
    return group([a, b, c, *dots], at, (0, 0, 0), size)


def neuron(
    at,
    size=1.0,
    tint="#17a08c",
    glow="#0f8f80",
    tip="#ffc23c",
    seed=5,
    arms=7,
    shine=0.2,
    forks=3,
    deep=1.0,
    axon=None,
):
    """A nerve cell: arms that wander, thin out and fork, flowed into the body; gold where it fires."""
    rng = random.Random(seed)
    parts, ends = [], []

    def grow(p, way, long, wide, left):
        bend = rng.uniform(-0.35, 0.35)
        a = p + Vector((math.cos(way + bend), rng.uniform(-0.12, 0.12), math.sin(way + bend))) * long * 0.5
        way += rng.uniform(-0.2, 0.2)
        b = p + Vector((math.cos(way), rng.uniform(-0.16, 0.12), math.sin(way))) * long
        parts.append(tube([p, a, b], [wide, wide * 0.8, wide * 0.62], glass(tint)))
        if not left:
            ends.append(b)
            return
        spread = rng.uniform(0.34, 0.6)
        for side, share in ((-1, rng.uniform(0.64, 0.8)), (1, rng.uniform(0.54, 0.72))):
            grow(b, way + side * spread, long * share, wide * 0.62, left - 1)

    for k in range(arms):
        way = math.tau * (k + rng.uniform(-0.18, 0.18)) / arms
        if axon is not None and abs((way - axon + math.pi) % math.tau - math.pi) < 0.45:
            continue
        grow(Vector((math.cos(way), 0, math.sin(way))) * 0.16, way, rng.uniform(0.42, 0.52), 0.105, forks - 1)
    parts.append(ball(0.27, glass(tint)))
    body = joined(parts, glass(tint, deep, skin=0.5, glow=glow, shine=shine), 0.02, 5)
    gold = glass(tip, 1.0, skin=0.7, glow=tip, shine=0.55)
    out = [body, ball(0.13, gold, at=(0, -0.24, 0))] + [ball(0.052, gold, at=e) for e in ends]
    return group(out, at, (0, 0, 0), size)


def sheath(points, tint="#8fd9cc", tip="#ffc23c", core="#17a08c", n=6, wide=0.11, lit=2):
    """The long arm to the next cell, in its beads; a signal on its way."""
    line = smooth_line(points, 24)
    out = [tube(points, 0.035, glass(core, 1.0, skin=0.6, glow=core, shine=0.25))]
    k = len(line)
    for i in range(n):
        a, b = int(k * (i + 0.12) / n), min(k - 1, int(k * (i + 0.86) / n))
        c = tip if i == lit else tint
        out.append(
            tube(
                [line[j] for j in range(a, b, max(1, (b - a) // 6))] + [line[b]],
                [wide * 0.5, wide, wide, wide * 0.5],
                glass(c, 0.6, skin=0.45, glow=c, shine=0.9 if i == lit else 0.12),
                round_=14,
            )
        )
    return group(out)


# -- the pictures -------------------------------------------------------------------------------------------
HERO, CORNER = (480, 412), (540, 378)
SKIES = {  # what stands around, from below to above
    "day": lambda a, b, c="#ffffff": [(-1, a), (-0.35, b), (0.02, "#ffffff"), (0.4, c), (1, "#ffffff")],
    "night": lambda a, b, c: [(-1, a), (-0.3, b), (0.05, c), (0.4, b), (1, a)],
}


def at_day(box, a, b, c="#ffffff", **k):
    return room(*box, SKIES["day"](a, b, c), **{"lamps": 0.8, **k})


def at_night(box, a, b, c, **k):
    return room(*box, SKIES["night"](a, b, c), **{"lamps": 0.75, **k})


def riviera_scene():
    at_day(HERO, "#2fb6c9", "#a8f0f2", "#ffd9ae", tall=3.75, centre=(0.12, 0, 0.8), tilt=7)
    ball(0.62, glass("#ffb14d", 0.8, glow="#ff9a2e", shine=0.45), at=(1.05, 1.3, 1.66))
    boat((0, 0, 0))
    sea((0, -0.25, 0.02))


def riviera_spray():
    at_day(CORNER, "#2fb6c9", "#a8f0f2", "#ffd9ae", tall=2.9, centre=(0.1, 0, 0.6), tilt=8)
    boat((0.55, 0, 0.06), 0.82, main="#ffe3c0", jib="#ff7a48", hull="#0f8fa8", lean=-5)
    boat((-0.95, 1.2, 0.2), 0.4, main="#ff6a3c", jib="#fff3e2", hull="#8a3a22", lean=4)
    sea((0, -0.3, 0.0), wide=1.0)
    sea((0.3, 0.7, 0.16), tint="#6fdbe4", seed=1)


def rivieranight_scene():
    at_night(HERO, "#0a3a5a", "#2a86a8", "#ffe2c4", tall=3.75, centre=(0.12, 0, 0.8), tilt=7)
    ball(0.62, glass("#ffe9bf", 0.9, skin=0.5, glow="#ffdf9e", shine=0.42), at=(1.05, 1.3, 1.66))
    boat((0, 0, 0), main="#ff7f5c", jib="#ffe9d2", hull="#c2452c", dark=1.3)
    sea((0, -0.25, 0.02), tint="#1a8fb8", shine=0.2)


def rivieranight_spray():
    at_night(CORNER, "#0a3a5a", "#2a86a8", "#ffe2c4", tall=2.9, centre=(0.1, 0, 0.72), tilt=8)
    lighthouse((1.05, 0.3, 0.05), 0.86)
    boat((-0.5, 0, 0.02), 0.62, main="#ff7f5c", jib="#ffe9d2", hull="#c2452c", lean=4, dark=1.3)
    sea((0, -0.3, -0.05), tint="#1a8fb8", shine=0.2)
    sea((0.3, 0.7, 0.1), tint="#0f6d94", shine=0.16, seed=1)


def bough(points, r, tint="#8d4a5c", shine=0.1):
    return tube(points, r, glass(tint, 1.6, skin=0.6, glow=tint, shine=shine))


def sakura_scene():
    at_day(HERO, "#ff9fbd", "#ffd9e4", "#fff0d8", tall=3.3, centre=(0, 0, 0), tilt=0)
    bough(
        [(1.95, 0.2, 1.35), (1.1, 0.1, 0.8), (0.35, 0, 0.45), (-0.45, 0, 0.05), (-1.25, 0, -0.25)],
        [0.13, 0.1, 0.085, 0.06, 0.03],
    )
    bough([(0.75, 0.05, 0.62), (0.95, 0, 0.1), (1.15, 0, -0.45)], [0.07, 0.05, 0.025])
    bough([(-0.1, 0, 0.22), (-0.2, 0, 0.7), (-0.05, 0, 1.12)], [0.055, 0.04, 0.02])
    blossom((-1.22, -0.12, -0.3), 0.72, turn=10, tip=(-12, 14))
    blossom((-0.3, -0.25, 0.0), 0.86, "#ffb8d0", turn=40, tip=(6, -8))
    blossom((0.62, -0.2, 0.62), 0.9, turn=0, tip=(-8, 10))
    blossom((1.2, -0.1, -0.55), 0.78, "#ffc6d8", turn=24, tip=(10, -14))
    blossom((0.0, -0.05, 1.15), 0.56, "#ffc6d8", turn=50, tip=(-14, 6))
    petal((-1.45, -0.3, 0.75), 0.42, turn=(20, 60, 0))
    petal((-0.65, -0.4, -1.05), 0.46, "#ffc6d8", turn=(-24, 130, 10))
    petal((0.45, -0.4, -1.2), 0.36, turn=(12, 200, 0))


def sakura_spray():
    at_day(CORNER, "#ff9fbd", "#ffd9e4", "#fff0d8", tall=2.5, centre=(0.05, 0, 0.0), tilt=0)
    bough([(2.0, 0.2, -0.75), (1.1, 0.1, -0.45), (0.3, 0, -0.35), (-0.6, 0, 0.05)], [0.13, 0.1, 0.08, 0.03])
    bough([(0.85, 0.05, -0.42), (0.75, 0, 0.1), (0.95, 0, 0.6)], [0.07, 0.05, 0.02])
    blossom((0.35, -0.3, -0.42), 1.0, turn=12, tip=(-8, 8))
    blossom((1.32, -0.2, -0.62), 0.9, "#ffc6d8", turn=40, tip=(6, -14))
    blossom((-0.62, -0.1, 0.06), 0.62, "#ffc6d8", turn=0, tip=(-6, 16))
    blossom((0.95, -0.1, 0.62), 0.74, "#ffb8d0", turn=60, tip=(-16, -6))
    petal((-1.35, -0.3, -0.65), 0.42, turn=(20, 110, 0))
    petal((-0.35, -0.3, -0.98), 0.34, "#ffc6d8", turn=(-20, 40, 0))


def sakuranight_scene():
    at_night(HERO, "#3a1236", "#a23a72", "#ffd9e4", tall=3.3, centre=(0, 0, 0), tilt=0)
    bough(
        [(1.95, 0.2, 1.35), (1.1, 0.1, 0.95), (0.35, 0, 0.72), (-0.45, 0, 0.42), (-1.25, 0, 0.2)],
        [0.13, 0.1, 0.085, 0.06, 0.03],
        "#a05a78",
        0.16,
    )
    blossom((-1.2, -0.12, 0.2), 0.72, "#ff9fc8", "#ff7fb0", turn=10, tip=(-12, 14), shine=0.26)
    blossom((-0.35, -0.25, 0.5), 0.8, "#ffc0d8", "#ff94bb", turn=40, tip=(6, -8), shine=0.26)
    blossom((0.6, -0.2, 0.95), 0.84, "#ff9fc8", "#ff7fb0", tip=(-8, 10), shine=0.26)
    blossom((1.4, -0.1, 0.72), 0.62, "#ffc0d8", "#ff94bb", turn=24, tip=(10, -14), shine=0.26)
    lantern((0.52, 0.05, -0.62), 0.78)
    lantern((-0.55, 0.3, -0.78), 0.55, tint="#ff9a5c")
    petal((-1.35, -0.3, -0.75), 0.42, "#ff9fc8", "#ff7fb0", turn=(20, 60, 0), shine=0.26)
    petal((1.35, -0.4, -0.35), 0.36, "#ffc0d8", "#ff94bb", turn=(-24, 130, 10), shine=0.26)


def sakuranight_spray():
    at_night(CORNER, "#3a1236", "#a23a72", "#ffd9e4", tall=2.5, centre=(0.05, 0, 0.0), tilt=0)
    bough(
        [(2.0, 0.2, 0.95), (1.1, 0.1, 0.8), (0.2, 0, 0.75), (-0.9, 0, 0.55)],
        [0.12, 0.09, 0.07, 0.03],
        "#a05a78",
        0.16,
    )
    lantern((0.92, 0, -0.38), 0.86)
    lantern((-0.12, 0.2, -0.3), 0.6, tint="#ff9a5c")
    blossom((0.38, -0.25, 0.72), 0.66, "#ff9fc8", "#ff7fb0", turn=20, tip=(-8, 8), shine=0.26)
    blossom((1.42, -0.2, 0.78), 0.6, "#ffc0d8", "#ff94bb", turn=48, tip=(6, -12), shine=0.26)
    blossom((-0.86, -0.1, 0.55), 0.5, "#ffc0d8", "#ff94bb", tip=(-6, 16), shine=0.26)
    petal((-1.1, -0.3, -0.55), 0.38, "#ff9fc8", "#ff7fb0", turn=(20, 110, 0), shine=0.26)


def sprig(green="#63b32e", glow="#58b01e", stem="#4d8a2c", shine=0.16, second="#9ed05a"):
    bough(
        [(1.7, 0.1, -1.35), (0.9, 0.05, -0.75), (0.2, 0, -0.05), (-0.45, 0, 0.75), (-0.75, 0, 1.15)],
        [0.1, 0.085, 0.07, 0.045, 0.02],
        stem,
        shine,
    )
    leaf((-0.95, -0.1, 1.35), 0.72, green, glow, turn=(-10, -28, 0), shine=shine)
    leaf((-1.0, -0.15, 0.32), 0.86, second, glow, turn=(-8, -72, 0), shine=shine)
    leaf((0.38, -0.15, 0.78), 0.92, green, glow, turn=(-8, 38, 0), shine=shine)
    leaf((-0.35, -0.2, -0.55), 0.9, green, glow, turn=(-10, -98, 0), shine=shine)
    leaf((1.15, -0.15, 0.02), 0.94, second, glow, turn=(-8, 48, 0), shine=shine)


def matcha_scene():
    at_day(HERO, "#8fc24a", "#e2f3b8", "#fff4c8", tall=3.5, centre=(0.05, 0, 0.1), tilt=0)
    sprig()


def matcha_spray():
    at_day(CORNER, "#8fc24a", "#e2f3b8", "#fff4c8", tall=2.5, centre=(0.05, 0, 0.42), tilt=20)
    bowl((0.6, 0, -0.35), 0.98)
    leaf((-0.85, -0.2, -0.05), 0.74, turn=(-30, -64, 0))
    leaf((-0.55, 0.5, 0.55), 0.62, "#9ed05a", turn=(-10, -24, 0))
    leaf((-0.25, -0.75, -0.42), 0.5, "#9ed05a", turn=(-40, 80, 0))


def flies(places, c="#d8f25a"):
    return [ball(r, glass(c, 0.8, skin=0.6, glow=c, shine=0.75), at=p) for *p, r in places]


def matchanight_scene():
    at_night(HERO, "#12301a", "#4f8a34", "#f4ffd0", tall=3.5, centre=(0.05, 0, 0.1), tilt=0)
    sprig("#5fae36", "#6cc53a", "#4d8a2c", 0.24, "#a8dc6a")
    flies(
        [
            (-1.55, -0.2, 0.95, 0.07),
            (1.5, -0.2, 1.15, 0.085),
            (0.35, -0.4, -1.1, 0.06),
            (-1.3, -0.3, -1.0, 0.08),
            (0.0, -0.3, 1.5, 0.05),
        ]
    )


def matchanight_spray():
    at_night(CORNER, "#12301a", "#4f8a34", "#f4ffd0", tall=2.5, centre=(0.05, 0, 0.42), tilt=20)
    bowl((0.6, 0, -0.35), 0.98, tea="#7ccf34", foam="#c9f08a", wall="#e6ffd0")
    leaf((-0.85, -0.2, -0.05), 0.74, "#5fae36", "#6cc53a", turn=(-30, -64, 0), shine=0.24)
    leaf((-0.55, 0.5, 0.55), 0.62, "#a8dc6a", "#8fd04a", turn=(-10, -24, 0), shine=0.24)
    flies([(-1.35, 0, 0.75, 0.06), (0.1, -0.2, 1.3, 0.07), (-0.5, -0.5, -0.42, 0.055), (1.55, 0, 1.05, 0.05)])


def cafe_scene():
    at_day(HERO, "#d59a5a", "#ffe6c6", "#fff0d8", tall=3.2, centre=(0.02, 0, 0.92), tilt=14)
    cup((0, 0, 0))
    bean((-1.45, -0.4, 0.2), 0.5, turn=(20, 60, 0))
    bean((-1.3, 0.2, 1.55), 0.36, turn=(0, -30, 20))
    bean((1.4, 0.2, 1.75), 0.42, turn=(10, 24, 0))


def cafe_spray():
    at_day(CORNER, "#d59a5a", "#ffe6c6", "#fff0d8", tall=2.5, centre=(0.05, 0, 0.55), tilt=16)
    cup((0.62, 0.1, -0.2), 0.78, china="#ffe9cc")
    bean((-0.75, -0.35, 0.0), 0.66, turn=(24, 64, 0))
    bean((-1.25, 0.1, 0.12), 0.54, "#94501f", turn=(10, 20, 0))
    bean((-0.35, -0.75, -0.25), 0.46, "#94501f", turn=(30, 110, 0))


def string(line, n, r=0.02, size=0.4, light="#ffc65c"):
    pts = smooth_line(line, 24)
    out = [tube(line, r, glass("#6d4a34", 1.2, skin=0.7))]
    for i in range(n):
        p = pts[int(len(pts) * (i + 0.5) / n)]
        out.append(bulb((p[0], p[1], p[2] - 0.5 * size), size, light))
    return out


def cafenight_scene():
    at_night(HERO, "#3a2110", "#a8703a", "#ffe9c4", tall=3.2, centre=(0.02, 0, 0.92), tilt=14)
    cup((0, 0, -0.05), china="#ffe2bd", shine=0.12, tint_steam="#ffe9d0")
    string(
        [(-1.95, 0.6, 2.45), (-1.1, 0.6, 2.12), (-0.2, 0.6, 2.3), (0.55, 0.6, 2.12), (1.95, 0.6, 2.5)],
        6,
        size=0.36,
    )


def cafenight_spray():
    at_night(CORNER, "#3a2110", "#a8703a", "#ffe9c4", tall=2.5, centre=(0.05, 0, 0.55), tilt=16)
    cup((0.66, 0.1, -0.24), 0.72, china="#ffe2bd", shine=0.12, steam=False)
    bean((-0.7, -0.35, -0.05), 0.62, "#8a4418", turn=(24, 64, 0), shine=0.26)
    bean((-1.2, 0.1, 0.06), 0.5, "#a85a24", turn=(10, 20, 0), shine=0.26)
    string([(-1.9, 0.5, 1.6), (-0.8, 0.5, 1.28), (0.4, 0.5, 1.42), (1.95, 0.5, 1.72)], 6, size=0.4)


def snow_scene():
    at_day(HERO, "#7cc4e8", "#dff3ff", "#fff0f0", tall=3.4, centre=(0.05, 0, 0.98), tilt=8)
    fir((-1.12, 0.6, 0), 1.0, "#28a7ba", shine=0.24)
    fir((1.22, 0.5, 0), 1.24, "#1f93b8", shine=0.24)
    snowman((0.05, -0.2, 0.05), 0.92)
    flake((-1.35, -0.3, 2.28), 0.3, turn=12)
    flake((0.95, 0, 2.55), 0.2, "#9fd6ff", turn=30)
    ground((0, 0, -0.1))


def ground(at, tint="#f4fbff", shine=0.12):
    return put(
        poured(
            "M-36 6C-28-1-16-3-6 0 6 4 16 2 26-2 32-3 35 0 36 4V16H-36Z",
            glass(tint, 0.3, body=0.6, skin=0.5, glow=tint, shine=shine),
            size=0.062,
            thick=1.6,
            round_=0.5,
        ),
        at,
    )


def snow_spray():
    at_day(CORNER, "#7cc4e8", "#dff3ff", "#fff0f0", tall=2.6, centre=(0.05, 0, 0.78), tilt=8)
    fir((1.1, 0.4, 0), 1.05, "#1f93b8", shine=0.24)
    fir((0.3, 0.8, 0), 0.78, "#28a7ba", shine=0.24)
    fir((-0.42, 0.2, 0), 0.56, "#1f93b8", shine=0.24)
    flake((-0.95, -0.2, 1.35), 0.42, turn=10)
    flake((-0.1, 0.2, 1.72), 0.24, "#9fd6ff", turn=36)
    flake((-1.4, 0, 0.55), 0.2, "#9fd6ff", turn=20)
    ground((0, 0, -0.1))


def aurora_scene():
    at_night(HERO, "#04202a", "#14806e", "#e6fff4", tall=3.6, centre=(0.05, 0, 1.12), tilt=6)
    curtain((0.0, 1.2, 1.62), 0.72)
    fir((-1.25, 0.5, 0), 0.94, "#1fae92", "")
    fir((1.4, 0.7, 0), 1.16, "#1a8f9c", "")
    fir((-0.62, 1.0, 0), 0.66, "#1a8f9c", "")
    tent((0.35, -0.2, 0.0), 0.92, shine=0.7)
    ground((0, 0, -0.08), "#0d4a50", 0.1)


def aurora_spray():
    at_night(CORNER, "#04202a", "#14806e", "#e6fff4", tall=2.5, centre=(0.05, 0, 0.7), tilt=8)
    tent((0.35, -0.2, 0.0), 1.02, shine=0.7)
    fir((1.5, 0.5, 0), 1.0, "#1fae92", "")
    fir((-0.85, 0.6, 0), 0.7, "#1a8f9c", "")
    fir((-1.35, 0.3, 0), 0.5, "#1fae92", "")
    ground((0, 0, -0.08), "#0d4a50", 0.1)
    star((-0.45, 0.4, 1.55), 0.32, "#c9fff0", "#9fffe0", 0.7)
    star((0.75, 0.6, 1.72), 0.22, "#c9fff0", "#9fffe0", 0.7)


DIPPER = [
    (6.4, 49.1, 0.74),
    (18.1, 29.5, 0.64),
    (33, 25.6, 0.74),
    (51.9, 22.1, 0.5),
    (62.6, 33.6, 0.64),
    (88.3, 24.2, 0.7),
    (87.6, 5.3, 0.78),
]


def dipper(tint, glow, shine, rod, rod_shine):
    q = [((x - 47) * 0.036, 0, (27 - y) * 0.036, s) for x, y, s in DIPPER]
    r = glass(rod, 0.8, skin=0.5, glow=rod, shine=rod_shine)
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (5, 6), (6, 3)):
        tube([Vector(q[a][:3]), Vector(q[b][:3])], 0.03, r, straight=True)
    for x, _y, z, s in q:
        star((x, -0.06, z), s, tint, glow, shine)


def star_scene():
    at_day(HERO, "#5b8cff", "#d5e2ff", "#f0e6ff", tall=3.15, centre=(0, 0, 0.05), tilt=0)
    dipper("#2f5cf0", "#2450ee", 0.2, "#6f92ff", 0.16)
    ball(0.07, glass("#4a72f5", 0.9, skin=0.6, glow="#4a72f5", shine=0.25), at=(-0.9, 0.3, 1.0))
    ball(0.05, glass("#4a72f5", 0.9, skin=0.6, glow="#4a72f5", shine=0.25), at=(0.3, 0.3, -0.95))
    star((-0.35, 0.2, 0.98), 0.34, "#6f92ff", "#4d74f5")


def star_spray():
    at_day(CORNER, "#5b8cff", "#d5e2ff", "#f0e6ff", tall=2.5, centre=(0.05, 0, 0), tilt=0)
    star((0.72, 0, -0.1), 1.7, "#2f5cf0", "#2450ee", 0.18, turn=8)
    star((-0.62, 0.2, 0.42), 0.86, "#7c9cff", "#5a7ffa", 0.18, turn=-10)
    star((-0.35, -0.2, -0.72), 0.52, "#2f5cf0", "#2450ee", 0.2)
    star((1.62, 0.2, 0.86), 0.46, "#7c9cff", "#5a7ffa", 0.18)
    for x, z, r in ((-1.35, -0.1, 0.07), (0.05, 0.98, 0.055), (1.6, -0.95, 0.06)):
        ball(r, glass("#4a72f5", 0.9, skin=0.6, glow="#4a72f5", shine=0.25), at=(x, 0, z))


def starnight_scene():
    at_night(HERO, "#0f1f5c", "#4a6fe0", "#f4f6ff", tall=3.15, centre=(0, 0, 0.05), tilt=0)
    dipper("#bfd4ff", "#86acff", 0.42, "#6f98ff", 0.3)
    ball(0.07, glass("#dbe6ff", 0.4, glow="#bcd2ff", shine=0.8), at=(-0.9, 0.3, 1.0))
    ball(0.05, glass("#dbe6ff", 0.4, glow="#bcd2ff", shine=0.8), at=(0.3, 0.3, -0.95))
    star((-0.35, 0.2, 0.98), 0.34, "#e6eeff", "#bcd2ff", 0.7)


def starnight_spray():
    at_night(CORNER, "#0f1f5c", "#4a6fe0", "#f4f6ff", tall=2.5, centre=(0.05, 0, 0), tilt=0)
    star((0.72, 0, -0.1), 1.75, "#9fbcff", "#6f98ff", 0.34, turn=8)
    star((-0.62, 0.2, 0.42), 0.86, "#dbe6ff", "#a9c4ff", 0.5, turn=-10)
    star((-0.35, -0.2, -0.72), 0.52, "#dbe6ff", "#a9c4ff", 0.6)
    star((1.62, 0.2, 0.86), 0.46, "#dbe6ff", "#a9c4ff", 0.6)
    for x, z, r in ((-1.35, -0.1, 0.07), (0.05, 0.98, 0.055), (1.6, -0.95, 0.06)):
        ball(r, glass("#dbe6ff", 0.4, glow="#bcd2ff", shine=0.8), at=(x, 0, z))


def neurons_scene():
    at_day(HERO, "#4fbfae", "#d9f5ec", "#fff2cc", tall=3.3, centre=(0, 0, 0), tilt=0)
    neuron((0, 0, 0), 1.16, "#12b8a4", "#0fb39f", "#ffa91a", shine=0.3, deep=1.0)


def neurons_spray():
    at_day(CORNER, "#4fbfae", "#d9f5ec", "#fff2cc", tall=2.6, centre=(0.05, 0, 0), tilt=0)
    neuron(
        (0.78, 0, 0.2),
        0.94,
        "#12b8a4",
        "#0fb39f",
        "#ffa91a",
        seed=11,
        axon=math.radians(214),
        shine=0.3,
        deep=1.0,
    )
    sheath(
        [(0.5, -0.02, 0.0), (0.05, 0, -0.45), (-0.55, 0, -0.62), (-1.25, 0, -0.95)],
        "#5fd6c6",
        "#ffa91a",
        "#0fb39f",
    )
    neuron(
        (-1.5, 0, -1.02), 0.36, "#12b8a4", "#0fb39f", "#ffa91a", seed=4, arms=5, forks=2, shine=0.3, deep=1.0
    )


def neuronsnight_scene():
    at_night(HERO, "#201a5c", "#6a5ad8", "#fff0cc", tall=3.3, centre=(0, 0, 0), tilt=0)
    neuron((0, 0, 0), 1.18, "#a99cff", "#8a7bff", "#ffd05c", shine=0.34)


def neuronsnight_spray():
    at_night(CORNER, "#201a5c", "#6a5ad8", "#fff0cc", tall=2.6, centre=(0.05, 0, 0), tilt=0)
    neuron((0.78, 0, 0.2), 0.94, "#a99cff", "#8a7bff", "#ffd05c", seed=11, axon=math.radians(214), shine=0.34)
    sheath(
        [(0.5, -0.02, 0.0), (0.05, 0, -0.45), (-0.55, 0, -0.62), (-1.25, 0, -0.95)],
        "#d6ceff",
        "#ffd05c",
        "#8a7bff",
    )
    neuron((-1.5, 0, -1.02), 0.36, "#a99cff", "#8a7bff", "#ffd05c", seed=4, arms=5, forks=2, shine=0.34)


GREEN = dict(green="#4db845", glow="#3fb43a")
TALL = (264, 336)


def shoot_of(tall, at):
    room(*TALL, SKIES["day"]("#8fd0ff", "#e6f4ff", "#fff0d8"), lamps=0.85, tall=tall, centre=at, tilt=6)


def stem(points, r):
    return bough(points, r, "#4aa03c", 0.16)


def soil(w=0.62):
    return turned(
        [(0, -0.05), (w, -0.05), (w * 1.08, 0.0), (w, 0.07), (0, 0.1)],
        glass("#b98a5e", 1.2, skin=0.55, glow="#b98a5e", shine=0.12),
    )


def garden_seedling():
    shoot_of(2.3, (0, 0, 0.72))
    soil()
    stem([(0, 0, 0), (0.03, 0, 0.4), (0, 0, 0.78)], [0.06, 0.05, 0.04])
    leaf((-0.36, -0.05, 0.98), 0.5, "#7ccf52", "#5fc23e", turn=(-10, -58, 0))
    leaf((0.36, -0.05, 1.04), 0.52, "#4db845", "#3fb43a", turn=(-10, 54, 0))


def garden_sprout():
    shoot_of(3.0, (0, 0, 1.08))
    soil(0.7)
    stem([(0, 0, 0), (0.05, 0, 0.7), (0, 0, 1.35)], [0.075, 0.06, 0.045])
    leaf((-0.56, -0.08, 1.0), 0.78, "#7ccf52", "#5fc23e", turn=(-10, -60, 0))
    leaf((0.55, -0.08, 1.62), 0.84, "#4db845", "#3fb43a", turn=(-10, 46, 0))
    leaf((-0.2, 0.05, 1.86), 0.46, "#a5e06a", "#86d04e", turn=(-6, -18, 0))


def garden_bud():
    shoot_of(3.0, (0, 0, 1.12))
    stem([(0, 0, -0.35), (0.06, 0, 0.7), (0, 0, 1.45)], [0.075, 0.06, 0.05])
    leaf((-0.52, -0.08, 0.62), 0.72, "#7ccf52", "#5fc23e", turn=(-10, -58, 0))
    for turn, tint in ((-20, "#ff9fc0"), (20, "#ff8ab2"), (0, "#ffb8d0")):
        put(
            poured(
                LEAF,
                glass(tint, 1.0, skin=0.5, glow="#ff7fab", shine=0.18),
                size=0.055,
                thick=0.34,
                round_=0.24,
                voxel=0.018,
            ),
            (0.012 * turn, -0.1 - (0.12 if not turn else 0), 1.98),
            (0, turn, 0),
        )
    for turn in (-34, 34):
        put(
            poured(
                LEAF,
                glass("#4db845", 1.2, skin=0.5, glow="#3fb43a", shine=0.16),
                size=0.036,
                thick=0.24,
                round_=0.2,
                voxel=0.018,
            ),
            (0.0062 * turn, -0.2, 1.6),
            (0, turn, 0),
        )


def garden_flower():
    shoot_of(3.0, (0, 0, 1.12))
    stem([(0, 0, -0.35), (0.06, 0, 0.7), (0, 0, 1.6)], [0.075, 0.06, 0.05])
    leaf((-0.54, -0.08, 0.5), 0.72, "#7ccf52", "#5fc23e", turn=(-10, -58, 0))
    leaf((0.52, -0.08, 0.82), 0.62, "#4db845", "#3fb43a", turn=(-10, 54, 0))
    blossom((0, -0.25, 1.92), 1.05, "#ff9fc0", "#ff7fab", turn=8, tip=(-6, 6))


def garden_vine():
    room(
        200,
        620,
        SKIES["day"]("#8fd0ff", "#e6f4ff", "#fff0d8"),
        lamps=0.85,
        tall=6.2,
        centre=(0, 0, 0),
        tilt=0,
    )
    stem(
        [
            (0.35, 0, -3.0),
            (-0.25, 0, -1.9),
            (0.3, 0, -0.8),
            (-0.25, 0, 0.35),
            (0.25, 0, 1.4),
            (-0.1, 0, 2.3),
            (-0.3, 0, 2.95),
        ],
        [0.075, 0.07, 0.065, 0.06, 0.05, 0.04, 0.02],
    )
    for x, z, turn, big, tint in (
        (-0.5, -2.35, -64, 0.52, "#7ccf52"),
        (0.55, -1.25, 58, 0.56, "#4db845"),
        (-0.42, -0.35, -60, 0.54, "#7ccf52"),
        (0.45, 0.85, 56, 0.54, "#4db845"),
        (-0.42, 1.75, -54, 0.5, "#a5e06a"),
        (0.2, 2.5, 46, 0.4, "#7ccf52"),
    ):
        leaf((x, -0.05, z), big, tint, "#4fbf3e", turn=(-8, turn, 0))


# -- as the pages take them ---------------------------------------------------------------------------------

# -- Spark --------------------------------------------------------------------------------------------------
UNIT = 68.0  # of the drawing's units (templates/_mascot.html), the radius of the body


def light(at, r: float, tint: str, strong: float):
    """A light with no edge inside the glass: air that shines, most at its middle."""
    o = ball(r, bpy.data.materials.new("light"), at)
    m = o.data.materials[0]
    m.use_nodes = True
    n, wire = m.node_tree.nodes, m.node_tree.links
    n.remove(n["Principled BSDF"])
    place, far = n.new("ShaderNodeTexCoord"), n.new("ShaderNodeVectorMath")
    far.operation = "LENGTH"
    wire.new(place.outputs["Object"], far.inputs[0])
    less = n.new("ShaderNodeMapRange")
    less.interpolation_type = "SMOOTHERSTEP"
    for i, v in ((1, 0), (2, r), (3, strong), (4, 0)):
        less.inputs[i].default_value = v
    wire.new(far.outputs["Value"], less.inputs[0])
    shines = n.new("ShaderNodeEmission")
    shines.inputs["Color"].default_value = lin(tint)
    wire.new(less.outputs[0], shines.inputs["Strength"])
    wire.new(shines.outputs[0], n["Material Output"].inputs["Volume"])


def spark_body():
    """The mascot's body, the outline of his drawing turned on a lathe: a spark in glass, not a drop of water. Light
    at the root of his flame and at his foot, grains of it rising between. His face, his hands and his flame are
    the drawing's, which moves them."""
    room(
        320,
        408,
        SKIES["day"]("#05907f", "#2fdcc6", "#dffff8"),
        lamps=0.8,
        tall=204 / UNIT,
        tilt=0,
        centre=(0, 0, 22 / UNIT),
    )
    side = outline("M120 34C138 64 188 96 188 146A68 68 0 0 1 120 214")[0]
    line = [((x - 120) / UNIT, (146 - y) / UNIT) for x, y in side]
    line[0], line[-1] = (0, line[0][1]), (0, line[-1][1])
    turned(line, glass("#0fd0ba", 0.5, skin=0.55, glow="#0ec2ab", shine=0.26), steps=128)
    light((0.16, 0, -0.62), 0.62, "#dcfff6", 1.25)
    light((0, 0, 1.10), 0.44, "#fff6d8", 2.6)
    for x, y, z, r in (
        (-0.42, -0.25, 0.42, 0.030),
        (0.30, -0.2, 0.70, 0.024),
        (-0.12, 0.1, 0.98, 0.026),
        (0.52, -0.3, 0.30, 0.020),
        (0.10, 0.2, 1.22, 0.018),
        (-0.62, -0.1, -0.05, 0.022),
    ):
        ball(r, solid("#ffe08a", 0.3, 8), at=(x, y, z))


NIGHT = ("night", "aurora")


def times(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.multiply(a, b)


def lit_around(im: Image.Image, k: float) -> Image.Image:
    """By night: what is bright lights the air around it."""
    r, g, b, a = im.split()
    bright = Image.merge("RGB", (r, g, b)).convert("L").point(lambda v: max(0, v - 150) * 2.4)
    hot, near, far = times(bright, a), ImageFilter.GaussianBlur(16 * k), ImageFilter.GaussianBlur(20 * k)
    glow = [times(c, hot).filter(near) for c in (r, g, b)]
    tint = [times(c, a).filter(far).point(lambda v: min(255, int(v * 1.5))) for c in (r, g, b)]
    veil = hot.filter(near).point(lambda v: min(255, int(v * 0.8)))
    return Image.merge("RGBA", (*(ImageChops.lighter(x, y) for x, y in zip(glow, tint, strict=True)), veil))


def fallen(im: Image.Image, k: float) -> Image.Image:
    """By day: light that went through glass falls under it, coloured."""
    r, g, b, a = im.split()
    down = (1, 0, 0, 0, 1, -int(9 * k))

    def soft(c: Image.Image) -> Image.Image:
        return c.transform(c.size, Image.Transform.AFFINE, down).filter(ImageFilter.GaussianBlur(9 * k))

    seen = soft(a)
    share = seen.tobytes()
    colours = [
        Image.frombytes(
            "L",
            im.size,
            bytes(int(min(255, x * 255 // max(1, y)) * 0.72) for x, y in zip(c, share, strict=True)),
        )
        for c in (soft(times(c, a)).tobytes() for c in (r, g, b))
    ]
    return Image.merge("RGBA", (*colours, seen.point(lambda v: int(v * 0.26))))


def thinned(im: Image.Image, k: float) -> Image.Image:
    """What runs off the picture is gone before its edge."""

    def line(n: int) -> list[int]:
        edge = 34 * k
        shares = [min(1, (i + 0.5) / edge, (n - i - 0.5) / edge) for i in range(n)]
        return [int(255 * t * t * (3 - 2 * t)) for t in shares]

    w, h = im.size
    row, column = Image.new("L", (w, 1)), Image.new("L", (1, h))
    row.putdata(line(w))
    column.putdata(line(h))
    im.putalpha(times(im.getchannel("A"), times(row.resize((w, h)), column.resize((w, h)))))
    return im


def edged(im: Image.Image, tint: str, k: float) -> Image.Image:
    """A thickness of glass seen from its side: its colour gathered at its edge, so that it stands out on white."""
    a = im.getchannel("A")
    near = ImageChops.subtract(a, a.filter(ImageFilter.GaussianBlur(7 * k))).point(
        lambda v: min(150, int(v * 1.5))
    )
    rim = Image.new("RGBA", im.size, tint)
    rim.putalpha(times(near, a))
    return Image.alpha_composite(im, rim)


def finished(name: str, im: Image.Image) -> Image.Image:
    if name == "spark-body":
        return edged(im, "#0a8c7c", im.width / 320)
    k = im.width / 480
    around = lit_around if any(word in name for word in NIGHT) else fallen
    out = Image.alpha_composite(around(im, k), im)
    if not name.startswith("garden-"):
        return thinned(out, k)
    # A plant is 48 px wide at most on the page: three times that is what the densest phone shows.
    return out.resize((round(im.width * 0.56), round(im.height * 0.56)), Image.Resampling.LANCZOS)


PICTURES = {
    name.replace("_", "-"): make
    for name, make in list(globals().items())
    if name.endswith(("_scene", "_spray")) or name.startswith(("garden_", "spark_"))
}


def main() -> None:
    look = os.environ.get("LOOK")
    for name in sys.argv[1:] or PICTURES:
        began = time.time()
        PICTURES[name]()
        raw = Path(look or bpy.app.tempdir) / f"{name}.png"
        shoot(str(raw))
        there = {"garden": STATIC / "garden", "spark": STATIC}.get(name.split("-")[0], STATIC / "themes")
        path = Path(look or there) / f"{name.removeprefix('garden-')}.webp"
        with Image.open(raw) as im:
            finished(name, im.convert("RGBA")).save(path, "WEBP", quality=78, alpha_quality=82, method=6)
        print(f"{name:20} {path.stat().st_size / 1024:5.1f} KB  {time.time() - began:.0f} s", flush=True)


if __name__ == "__main__":
    main()
