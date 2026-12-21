"""Small triangle-mesh toolkit: read and write STL and 3MF, measure a mesh, extrude a profile.

Standard library only, so the gate and the sample part run anywhere without a CAD program.
A mesh is a list of triangles; a triangle is three (x, y, z) tuples in millimetres.
"""
from __future__ import annotations

import struct
import zipfile
from collections import defaultdict
from pathlib import Path

Vec = tuple[float, float, float]
Tri = tuple[Vec, Vec, Vec]


class MeshError(ValueError):
    """The file or the shape can't be used. The message says why."""


# ---------------------------------------------------------------- reading and writing

def read_stl(path: str | Path) -> list[Tri]:
    """Triangles from a binary or ASCII STL."""
    raw = Path(path).read_bytes()
    if len(raw) >= 84:
        n = struct.unpack("<I", raw[80:84])[0]
        if 84 + 50 * n == len(raw):
            tris = []
            for i in range(n):
                f = struct.unpack_from("<12f", raw, 84 + 50 * i)
                tris.append(((f[3], f[4], f[5]), (f[6], f[7], f[8]), (f[9], f[10], f[11])))
            return tris
    text = raw.decode("utf-8", errors="replace")
    verts = []
    for ln in text.splitlines():
        parts = ln.split()
        if parts and parts[0] == "vertex":
            verts.append(tuple(float(t) for t in parts[1:4]))
    if not verts or len(verts) % 3:
        raise MeshError(f"cannot read STL: {path}")
    return [(verts[i], verts[i + 1], verts[i + 2]) for i in range(0, len(verts), 3)]


def _normal(t: Tri) -> Vec:
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = t
    ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
    n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
    length = (n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** 0.5 or 1.0
    return (n[0] / length, n[1] / length, n[2] / length)


def write_stl(tris: list[Tri], path: str | Path) -> Path:
    """Binary STL, millimetres."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(b"binary STL written by design.mesh".ljust(80, b" ") + struct.pack("<I", len(tris)))
        for t in tris:
            fh.write(struct.pack("<3f", *_normal(t)))
            for p in t:
                fh.write(struct.pack("<3f", *p))
            fh.write(b"\0\0")
    return path


def write_3mf(tris: list[Tri], path: str | Path, name: str = "part") -> Path:
    """A minimal 3MF (one object, millimetres) that slicers open."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    index: dict[Vec, int] = {}
    faces = []
    for t in tris:
        ids = []
        for p in t:
            key = tuple(round(c, 6) for c in p)
            ids.append(index.setdefault(key, len(index)))
        faces.append(ids)
    verts = "".join(f'<vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>' for (x, y, z) in index)
    tri_xml = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in faces)
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<resources><object id="1" name="{name}" type="model"><mesh><vertices>{verts}</vertices>'
             f'<triangles>{tri_xml}</triangles></mesh></object></resources>'
             '<build><item objectid="1"/></build></model>')
    types = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
             '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)
    return path


# ---------------------------------------------------------------- measuring

def _key(p: Vec, nd: int = 5) -> Vec:
    return tuple(round(c, nd) for c in p)


def volume(tris: list[Tri]) -> float:
    """Signed volume (divergence theorem). Positive when the normals point outwards."""
    total = 0.0
    for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in tris:
        total += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx)
    return total / 6.0


def bbox(tris: list[Tri]) -> tuple[Vec, Vec]:
    if not tris:
        raise MeshError("the mesh has no triangles")
    pts = [p for t in tris for p in t]
    lo = tuple(min(p[k] for p in pts) for k in range(3))
    hi = tuple(max(p[k] for p in pts) for k in range(3))
    return lo, hi


def edge_report(tris: list[Tri]) -> dict:
    """Watertight means every edge is used by exactly two triangles, once in each direction."""
    directed: dict[tuple, int] = defaultdict(int)
    for t in tris:
        k = [_key(p) for p in t]
        for a, b in ((k[0], k[1]), (k[1], k[2]), (k[2], k[0])):
            directed[(a, b)] += 1
    open_edges = bad_direction = 0
    for (a, b), n in directed.items():
        back = directed.get((b, a), 0)
        if n != 1:
            bad_direction += 1
        if back == 0:
            open_edges += 1
    degenerate = sum(1 for t in tris if len({_key(p) for p in t}) < 3)
    return {"edges": len(directed), "open_edges": open_edges, "flipped_or_shared_edges": bad_direction,
            "degenerate_triangles": degenerate}


def bodies(tris: list[Tri]) -> int:
    """Number of separate pieces (triangles joined through shared vertices)."""
    parent: dict[Vec, Vec] = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for t in tris:
        k = [_key(p) for p in t]
        for p in k[1:]:
            ra, rb = find(k[0]), find(p)
            if ra != rb:
                parent[ra] = rb
    return len({find(p) for p in list(parent)})


# ---------------------------------------------------------------- building

def polygon_area(profile: list[tuple[float, float]]) -> float:
    """Signed area (shoelace). Positive when the points run counter-clockwise."""
    a = 0.0
    for (x0, y0), (x1, y1) in zip(profile, profile[1:] + profile[:1]):
        a += x0 * y1 - x1 * y0
    return a / 2.0


def _triangulate(poly: list[tuple[float, float]]) -> list[tuple[int, int, int]]:
    """Ear clipping for a simple counter-clockwise polygon without holes."""
    idx = list(range(len(poly)))
    out = []

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def inside(p, a, b, c):
        return cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0

    guard = 0
    while len(idx) > 3:
        guard += 1
        if guard > 10000:
            raise MeshError("profile could not be triangulated: is it a simple polygon?")
        for i in range(len(idx)):
            ia, ib, ic = idx[i - 1], idx[i], idx[(i + 1) % len(idx)]
            a, b, c = poly[ia], poly[ib], poly[ic]
            if cross(a, b, c) <= 1e-12:
                continue
            if any(inside(poly[j], a, b, c) for j in idx if j not in (ia, ib, ic)):
                continue
            out.append((ia, ib, ic))
            idx.pop(i)
            break
        else:
            raise MeshError("profile could not be triangulated: is it a simple polygon?")
    out.append(tuple(idx))
    return out


def extrude_profile(profile: list[tuple[float, float]], width: float) -> list[Tri]:
    """A side profile drawn in the Y-Z plane (y = depth, z = height), extruded along X from 0 to width.

    Gives one closed solid with outward normals. Points may run either way round."""
    if width <= 0:
        raise MeshError("width must be more than 0")
    if len(profile) < 3:
        raise MeshError("a profile needs at least 3 points")
    poly = [(float(y), float(z)) for y, z in profile]
    if abs(polygon_area(poly)) < 1e-9:
        raise MeshError("the profile has no area")
    if polygon_area(poly) < 0:
        poly.reverse()
    n = len(poly)
    near = [(0.0, y, z) for y, z in poly]
    far = [(float(width), y, z) for y, z in poly]
    tris: list[Tri] = []
    for a, b, c in _triangulate(poly):
        tris.append((far[a], far[b], far[c]))          # cap at x = width faces +x
        tris.append((near[a], near[c], near[b]))       # cap at x = 0 faces -x
    for i in range(n):
        j = (i + 1) % n
        tris.append((near[i], near[j], far[j]))
        tris.append((near[i], far[j], far[i]))
    if volume(tris) < 0:
        tris = [(a, c, b) for a, b, c in tris]
    return tris


def box(lo: Vec, hi: Vec) -> list[Tri]:
    """A closed box, for tests and quick fixtures."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    profile = [(y0, z0), (y1, z0), (y1, z1), (y0, z1)]
    return [tuple((p[0] + x0, p[1], p[2]) for p in t) for t in extrude_profile(profile, x1 - x0)]


def translate(tris: list[Tri], dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> list[Tri]:
    return [tuple((p[0] + dx, p[1] + dy, p[2] + dz) for p in t) for t in tris]
