"""The game's 3D models (Fox Engine FMDL): of each mesh, the vertex positions, texture coordinates (UV), normals and
triangles. Only what the kit pictures need (flkm/mannequin.py). READ ONLY.

Layout: a header, a table of blocks (section 0: meshes, vertex formats, buffers) and the buffers (section 1, block 2).
Positions are float3, UV half2 or float2, normals half4, triangles u16 indices.
"""

import struct
from typing import NamedTuple

import numpy as np

POSITION, NORMAL, UV = 0, 2, 8  # usage ids of a vertex element
# element type -> (number type, count); normals: half4. The game's kit models have UV of type 7.
TYPES = {1: ("<f4", 3), 4: ("<f4", 2), 6: ("<f2", 2), 7: ("<f2", 2)}


class FmdlError(ValueError):
    pass


class Mesh(NamedTuple):
    part: str  # the model it comes from (shirt_out, socks_long, ...)
    pos: np.ndarray  # N x 3
    uv: np.ndarray  # N x 2, 0..1 over the texture
    faces: np.ndarray  # M x 3 vertex indices
    normals: np.ndarray | None  # N x 3, or None


def _rows(data: bytes, start: int, stride: int, n: int, width: int) -> np.ndarray:
    """n rows of `width` bytes, one every `stride` bytes from start"""
    raw = np.frombuffer(data, np.uint8, stride * (n - 1) + width, start)
    return np.ascontiguousarray(np.lib.stride_tricks.as_strided(raw, (n, width), (stride, 1)))


def _element(data: bytes, start: int, stride: int, n: int, usage: int, kind: int) -> np.ndarray | None:
    if usage == NORMAL:
        return _rows(data, start, stride, n, 8).view("<f2").reshape(n, 4)[:, :3].astype(float)
    if kind not in TYPES:
        return None
    t, count = TYPES[kind]
    return _rows(data, start, stride, n, np.dtype(t).itemsize * count).view(t).reshape(n, count).astype(float)


def meshes(data: bytes, part: str) -> list[Mesh]:
    """The meshes of an FMDL file that have texture coordinates. Raises FmdlError for a file that is not one."""
    if data[:4] != b"FMDL":
        raise FmdlError(f"not an FMDL model: {part}")
    try:
        return _meshes(data, part)
    except (struct.error, ValueError, KeyError, IndexError) as e:
        raise FmdlError(f"broken FMDL model {part}: {e}") from e


def _meshes(data: bytes, part: str) -> list[Mesh]:
    (info,) = struct.unpack_from("<Q", data, 0x08)
    count0, count1 = struct.unpack_from("<II", data, 0x20)
    s0, _, s1, _ = struct.unpack_from("<IIII", data, 0x28)
    blocks, p = {}, info
    for _ in range(count0):
        bid, count, off = struct.unpack_from("<HHI", data, p)
        blocks[bid] = (count, s0 + off)
        p += 8
    sections = {}
    for _ in range(count1):
        bid, off, _ = struct.unpack_from("<III", data, p)
        sections[bid] = s1 + off
        p += 12

    def items(bid: int, size: int, fmt: str) -> list[tuple]:
        count, off = blocks[bid]
        return [struct.unpack_from(fmt, data, off + i * size) for i in range(count)]

    formats = items(9, 8, "<BBBBHH")
    mesh_formats = items(10, 8, "<BBBBI")
    elements = items(11, 4, "<BBH")
    base = sections[2]
    buffers = [base + off for _, _, off, _ in items(14, 0x10, "<IIII")]
    out = []
    for row in items(3, 0x30, "<BBHHHHHIII"):
        fmt, n, first_face, n_faces = row[5], row[6], row[8], row[9]
        n_mf, n_el, _, _, first_mf, first_el = formats[fmt]
        found = {}
        for buf, n_here, stride, _, off in mesh_formats[first_mf : first_mf + n_mf]:
            for usage, kind, el_off in elements[first_el : first_el + n_here]:
                if usage in (POSITION, UV, NORMAL):
                    found[usage] = _element(data, buffers[buf] + off + el_off, stride, n, usage, kind)
            first_el += n_here
        faces = np.frombuffer(data, "<u2", n_faces, buffers[2] + 2 * first_face).astype(np.int64).reshape(-1, 3)
        if found.get(UV) is not None:
            out.append(Mesh(part, found[POSITION], found[UV], faces, found.get(NORMAL)))
    return out
