"""Model a path lantern for Mosswood's garden_furniture slot. Run with Python 3.12 and Pillow 12.3."""

import argparse
import io
import json
import math
import random
import struct
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw

# The top half of the atlas holds a painted glass panel and glazed shingles.
# The bottom half supplies 32px material swatches with a two-texel gutter.
size = 256
atlas = Image.new("RGB", (size, size))
draw = ImageDraw.Draw(atlas)
noise = random.Random(41)
tiles = {"glass": (3, 3, 124, 124), "tiles": (131, 3, 252, 124)}


def tint(color, amount):
    return tuple(max(0, min(255, int(c * amount))) for c in ImageColor.getrgb("#" + color))


def mix(c1, c2, k):
    return tuple(round(p + (q - p) * k) for p, q in zip(c1, c2))


for y in range(128):
    for x in range(128):
        edge = min(x, 127 - x, y, 127 - y)
        light = min(1, edge / 17) * min(1, 1.52 - math.hypot((x - 64) / 64, (y - 69) / 77))
        draw.point((x, y), mix((218, 99, 32), (255, 244, 162), light))
        draw.point((x + 128, y), "#18473f")
# Botanical leadwork and a cut-glass star on each side.
for sign in (-1, 1):

    def vine(points, sign=sign):
        draw.line([(64 + sign * x, y) for x, y in points], "#ae582c", width=3)

    vine([(0, 120), (0, 105), (7, 96), (28, 86), (40, 74), (45, 55), (45, 15)])
    vine([(0, 20), (22, 34), (45, 34)])
    for x, y, dx, dy in [
        (17, 92, -7, -15),
        (33, 81, -7, -15),
        (44, 65, -13, -13),
        (26, 88, 16, 2),
        (8, 100, 13, 6),
        (31, 34, -5, 11),
    ]:
        draw.polygon(
            [
                (64 + sign * (x + i), y + j)
                for i, j in [
                    (0, 0),
                    (dx * 0.4 + dy * 0.26, dy * 0.4 - dx * 0.26),
                    (dx, dy),
                    (dx * 0.56 - dy * 0.25, dy * 0.56 + dx * 0.25),
                ]
            ],
            "#c37233",
        )
    draw.ellipse((61 + sign * 18, 53, 66 + sign * 18, 58), "#ffb537")
for radius, color in [(27, "#f4a136"), (21, "#ffffe6")]:
    draw.polygon(
        [
            (
                64 + cos(i * pi / 4) * radius * (0.25 if i % 2 else 0.5),
                56 + sin(i * pi / 4) * radius * (0.18 if i % 2 else 1),
            )
            for i in range(8)
        ],
        color,
    )

for row in range(5, -2, -1):
    for col in range(-1, 6):
        x = 129 + col * 28 + row % 2 * 14
        y = row * 25 - 2
        k = noise.uniform(0.84, 1.15) * (1 - 0.04 * row)
        for dy, shade in [(3, "153f3c"), (0, "5eab83"), (-3, "32816b")]:
            # Clip each shingle at the atlas border.
            points = [
                (max(128, x + u), y + v + dy)
                for u, v in [(0, -5), (26, -5), (26, 24), (21, 29), (9, 32), (0, 27)]
            ]
            draw.polygon(points, tint(shade, k))
        if 129 < x < 240:
            draw.line((x + 3, y + 15, x + 3, y + 23, x + 8, y + 26), tint("56a281", k))
swatches = {
    "dark": "412c29",
    "wood": "985036",
    "bark": "6b382c",
    "oak": "bd7140",
    "gold": "f1ab49",
    "brass": "b46a32",
    "jade": "256053",
    "rim": "53a989",
    "stone": "ac8a6c",
    "sand": "ebc999",
    "soil": "6a4c40",
    "bronze": "604139",
    "leaf": "77a544",
    "moss": "437c50",
    "bud": "ed7145",
    "cream": "ffdf94",
}
for i, (key, color) in enumerate(swatches.items()):
    x0, y0 = i % 8 * 32, 128 + i // 8 * 32
    tiles[key] = (x0 + 2, y0 + 2, x0 + 29, y0 + 29)
    for y in range(32):
        for x in range(32):
            k = 0.92 + y * 0.005
            if key in ("wood", "bark", "oak"):
                k += sin(1.5 * x + 1.2 * sin(y * 0.15 + x * 0.2)) * 0.09 + 0.04 * sin(x * 5)
            elif key in ("sand", "stone"):
                k += noise.uniform(-0.07, 0.07)
            draw.point((x0 + x, y0 + y), tint(color, k))

# Author in meters, winding the square sections from the front toward +X.
groups = {"Painted oak and tile": [], "Antique brass": [], "Amber panes": []}
body, metal, glass = groups


def face(points, tile, uv=None):
    a, b, c = points[:3]
    x, y, z = (q - p for p, q in zip(a, b))
    u, v, w = (q - p for p, q in zip(a, c))
    normal = (y * w - z * v, z * u - x * w, x * v - y * u)
    mag = math.hypot(*normal)
    normal = tuple(n / mag for n in normal)
    if uv is None:
        uv = [(0, 1), (1, 1), (1, 0), (0, 0)]
    x, y, r, b = tiles[tile]
    vertices = [
        (*p, *normal, (x + s * (r - x)) / size, (y + t * (b - y)) / size) for p, (s, t) in zip(points, uv)
    ]
    group = glass if tile == "glass" else metal if tile in ("gold", "brass", "bronze") else body
    for i in range(1, len(points) - 1):
        groups[group].extend([vertices[0], vertices[i], vertices[i + 1]])


def loft(sections, center=(0, 0), cut=0.15, sides=4, caps=True):
    prev = None
    prev_r = 0
    for height, radius, color in sections:
        if sides == 4:
            c = 1 - cut
            ring = [(-c, 1), (c, 1), (1, c), (1, -c), (c, -1), (-c, -1), (-1, -c), (-1, c)]
            if cut == 0:
                ring = ring[::2]
        else:
            ring = [(sin(2 * pi * i / sides), cos(2 * pi * i / sides)) for i in range(sides)]
        points = [(center[0] + radius * x, height, center[1] + radius * z) for x, z in ring]
        if prev is not None:
            for i in range(len(points)):
                j = (i + 1) % len(points)
                tile = color[i % len(color)] if isinstance(color, tuple) else color
                inset = (1 - radius / prev_r) / 2 if tile == "tiles" else 0
                uv = [(0, 1), (1, 1), (1 - inset, 0), (inset, 0)]
                face([prev[i], prev[j], points[j], points[i]], tile, uv)
        elif caps:
            face(points[::-1], color, [(0.5, 0.5)] * len(points))
        prev, prev_r = points, radius
    if caps:
        face(points, color if isinstance(color, str) else color[0], [(0.5, 0.5)] * len(points))


# Stepped stone foot, warm wooden sill and four tapered posts.
loft(
    [
        (0, 0.205, "soil"),
        (0.023, 0.23, "stone"),
        (0.098, 0.23, "stone"),
        (0.121, 0.204, "sand"),
        (0.122, 0.172, "sand"),
        (0.159, 0.17, "bark"),
        (0.182, 0.209, "wood"),
        (0.198, 0.212, "oak"),
        (0.211, 0.193, "brass"),
        (0.227, 0.189, "dark"),
    ],
    cut=0.22,
)
loft([(0.222, 0.131, "glass"), (0.674, 0.163, "glass")], cut=0, caps=False)
for i in (-1, 1):
    for k in (-1, 1):
        loft(
            [
                (0.209, 0.034, "dark"),
                (0.245, 0.034, "bronze"),
                (0.258, 0.033, "gold"),
                (0.269, 0.026, "brass"),
                (0.607, 0.033, ("wood", "oak")),
                (0.626, 0.041, "bark"),
                (0.64, 0.042, "gold"),
                (0.669, 0.045, "bronze"),
            ],
            center=(0.154 * i, 0.154 * k),
            cut=0.21,
            caps=False,
        )
loft([(0.635, 0.171, "dark"), (0.652, 0.212, "wood"), (0.678, 0.222, "oak"), (0.695, 0.22, "dark")], cut=0.1)
# Flared eaves, leaded roof hips, copper ridge cap and arched bail.
loft(
    [
        (0.682, 0.225, "bark"),
        (0.705, 0.288, "wood"),
        (0.715, 0.303, "gold"),
        (0.738, 0.306, "jade"),
        (0.75, 0.295, "rim"),
        (0.941, 0.066, ("tiles", "jade")),
        (0.949, 0.059, "jade"),
    ],
    cut=0.09,
)
loft(
    [
        (0.909, 0.095, "bronze"),
        (0.935, 0.099, "brass"),
        (0.95, 0.091, "gold"),
        (0.954, 0.064, "bronze"),
        (0.991, 0.052, "brass"),
        (0.997, 0.044, "gold"),
    ],
    sides=8,
)


def tube(path, radius, n, colors):
    rings = []
    for i, pos in enumerate(path):
        a = path[max(0, i - 1)]
        b = path[min(len(path) - 1, i + 1)]
        dx, dy, dz = (q - p for p, q in zip(a, b))
        h = math.hypot(dx, dy)
        length = math.hypot(h, dz)
        e = (-dy / h, dx / h, 0)
        f = (-dz * dx / h / length, -dz * dy / h / length, h / length)
        ring = []
        for j in range(n):
            ang = 2 * pi * j / n
            ring.append(tuple(x + radius * (cos(ang) * y + sin(ang) * z) for x, y, z in zip(pos, e, f)))
        if rings:
            for j in range(n):
                k = (j + 1) % n
                face([rings[-1][j], rings[-1][k], ring[k], ring[j]], colors[j % len(colors)])
        rings.append(ring)


tube(
    [(0.073 * sin(t), 1.045 + 0.081 * cos(t), 0) for t in [-2.7 + i * 0.45 for i in range(13)]],
    0.014,
    6,
    ("brass", "gold", "brass", "bronze", "bronze", "brass"),
)
for i in (-1, 1):
    for k in (-1, 1):
        tube(
            [(0.286 * i, 0.746, 0.286 * k), (0.059 * i, 0.937, 0.059 * k)], 0.012, 5, ("rim", "jade", "jade")
        )


# Two clumps of faceted leaves nestle against the foot.
def leaf(base, tip, width, tilt):
    x, y, z = base
    u, v, w = tip
    points = [
        (x, y, z),
        ((x + u) / 2 + width * cos(tilt), (y + v) / 2, (z + w) / 2 + width * sin(tilt)),
        (u, v, w),
        ((x + u) / 2 - width * cos(tilt), (y + v) / 2, (z + w) / 2 - width * sin(tilt)),
    ]
    mid = ((x + u) / 2, (y + v) / 2 + 0.021, (z + w) / 2 + 0.012)
    for i in range(4):
        a, b = points[i], points[(i + 1) % 4]
        face([a, b, mid], "leaf" if i < 2 else "moss")
        face([b, a, ((x + u) / 2, (y + v) / 2 - 0.01, (z + w) / 2)], "moss")


for s in (-1, 1):
    for dx, h, dz, t in [
        (-0.106, 0.084, 0.031, 0.3),
        (-0.068, 0.15, 0.038, 0),
        (0.022, 0.19, 0.004, 0),
        (0.103, 0.107, -0.012, 0.65),
        (0.062, 0.064, 0.067, 1.5),
        (-0.04, 0.06, 0.082, 0),
    ]:
        leaf((0.151 * s, 0.024, 0.2 * s), ((0.151 + dx) * s, h, (0.2 + dz) * s), 0.035, t)
    for x, y, z in [(0.189, 0.112, 0.229), (0.15, 0.089, 0.248)]:
        loft(
            [
                (y - 0.026, 0.012, "bark"),
                (y - 0.005, 0.028, "bud"),
                (y + 0.015, 0.023, "bud"),
                (y + 0.023, 0.01, "cream"),
            ],
            (s * x, s * z),
            sides=6,
        )

# One indexed mesh, three materials sharing a single embedded PNG.
data = bytearray()
views, accessors, materials, primitives = [], [], [], []


def view(buf):
    views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(buf)})
    data.extend(buf)
    data.extend(bytes(-len(data) % 4))
    return len(views) - 1


def attribute(rows, count, name, component=5126, **options):
    fmt = "<" + ("H" if component == 5123 else "f") * count
    buf = b"".join(struct.pack(fmt, *row) for row in rows)
    index = view(buf)
    views[index]["target"] = 34963 if name == "SCALAR" else 34962
    accessors.append(dict(type=name, count=len(rows), componentType=component, bufferView=index, **options))
    return len(accessors) - 1


for name, flat in groups.items():
    unique = list(dict.fromkeys(flat))
    table = {key: i for i, key in enumerate(unique)}
    pos = [p[:3] for p in unique]
    attrs = {
        "POSITION": attribute(pos, 3, "VEC3", min=list(map(min, zip(*pos))), max=list(map(max, zip(*pos)))),
        "NORMAL": attribute([p[3:6] for p in unique], 3, "VEC3"),
        "TEXCOORD_0": attribute([p[6:] for p in unique], 2, "VEC2"),
    }
    index = attribute([(table[p],) for p in flat], 1, "SCALAR", 5123)
    primitives.append({"attributes": attrs, "indices": index, "material": len(materials)})
    material = {
        "name": name,
        "pbrMetallicRoughness": {
            "baseColorTexture": {"index": 0},
            "metallicFactor": 0.52 if name == metal else 0,
            "roughnessFactor": 0.44 if name == metal else 0.84,
        },
    }
    if name == glass:
        material["extensions"] = {"KHR_materials_unlit": {}}
    materials.append(material)

png = io.BytesIO()
atlas.save(png, format="PNG", optimize=True)
doc = {
    "asset": {"version": "2.0"},
    "scene": 0,
    "scenes": [{"nodes": [0]}],
    "nodes": [{"mesh": 0, "name": "Mosswood path lantern"}],
    "meshes": [{"primitives": primitives}],
    "materials": materials,
    "extensionsUsed": ["KHR_materials_unlit"],
    "textures": [{"source": 0}],
    "images": [{"mimeType": "image/png", "bufferView": view(png.getvalue())}],
    "buffers": [{"byteLength": len(data)}],
    "bufferViews": views,
    "accessors": accessors,
}
header = json.dumps(doc, separators=(",", ":")).encode()
header += b" " * (-len(header) % 4)
out = struct.pack("<4sIII4s", b"glTF", 2, 28 + len(header) + len(data), len(header), b"JSON")
out += header + struct.pack("<I4s", len(data), b"BIN\0") + data

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Path for the exported GLB")
    args = parser.parse_args()
    manifest = Path(__file__).resolve().parents[1] / "site/examples/static-only.worldfile.json"
    slot = json.loads(manifest.read_text())["assets"]["garden_furniture"]
    limits = slot["budgets"]
    triangles = sum(len(group) // 3 for group in groups.values())
    if (
        triangles > limits["max_triangles"]
        or len(out) > limits["max_file_bytes"]
        or size > limits["max_texture_dimension"]
        or size**2 > limits["max_total_texture_pixels"]
    ):
        parser.error("The lantern exceeds Mosswood's garden_furniture budget.")
    args.output.write_bytes(out)
    print(triangles, "triangles,", len(out), "bytes")
