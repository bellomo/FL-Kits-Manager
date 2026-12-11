"""Reading the game's FMDL models: the positions, texture coordinates, normals and triangles of each mesh."""

import numpy as np
import pytest

from conftest import build_fmdl
from flkm.game import fmdl

QUAD = {
    "pos": [[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0.5]],
    "uv": [[0, 0], [0.5, 0], [0.5, 0.25], [0, 0.25]],
    "faces": [[0, 1, 2], [0, 2, 3]],
}


@pytest.mark.parametrize("uv_type", [6, 7])  # 7: the game's kit models
def test_a_mesh_with_half_uv_and_normals(uv_type):
    """like the game's models, with elements the pictures do not need (tangents): they are skipped"""
    data = build_fmdl([dict(QUAD, uv_type=uv_type, normals=[[0, 0, 1]] * 4, tangents=[[1, 0, 0]] * 4)])
    [mesh] = fmdl.meshes(data, "shirt")
    assert mesh.part == "shirt"
    assert np.allclose(mesh.pos, QUAD["pos"]) and np.allclose(mesh.uv, QUAD["uv"])
    assert mesh.faces.tolist() == QUAD["faces"]
    assert np.allclose(mesh.normals, [[0, 0, 1]] * 4)


def test_float_uv_and_no_normals():
    uv = [[0.1234567, 0], [0.5, 0], [0.5, 0.25], [0, 0.25]]
    [mesh] = fmdl.meshes(build_fmdl([dict(QUAD, uv=uv, uv_type=4)]), "socks")
    assert np.allclose(mesh.uv, uv, atol=1e-7) and mesh.normals is None


def test_meshes_without_texture_coordinates_are_left_out():
    """a mesh without UV (or with UV of a type the reader does not know) is not part of the kit's picture"""
    no_uv = {"pos": QUAD["pos"], "faces": QUAD["faces"]}
    odd_uv = dict(QUAD, uv_type=9)
    meshes = fmdl.meshes(build_fmdl([no_uv, odd_uv, dict(QUAD, normals=[[0, 0, 1]] * 4)]), "pants")
    assert len(meshes) == 1 and meshes[0].normals is not None


def test_several_meshes_keep_their_own_vertices_and_triangles():
    second = dict(QUAD, pos=np.array(QUAD["pos"]) + 5, faces=[[3, 2, 1]])
    a, b = fmdl.meshes(build_fmdl([QUAD, second]), "x")
    assert np.allclose(b.pos, np.array(QUAD["pos"]) + 5) and b.faces.tolist() == [[3, 2, 1]]
    assert a.faces.tolist() == QUAD["faces"]


def test_not_an_fmdl():
    with pytest.raises(fmdl.FmdlError, match="not an FMDL"):
        fmdl.meshes(b"FTEX" + bytes(100), "x")


def test_a_broken_fmdl():
    with pytest.raises(fmdl.FmdlError, match="broken FMDL"):
        fmdl.meshes(build_fmdl([QUAD])[:120], "x")
