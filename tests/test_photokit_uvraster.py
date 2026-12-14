"""The kit models in texture space and in a view: which texel each view pixel shows, where each texel appears in the
view, the 3D point of each texel, and the torso and sleeve areas of the texture."""

import numpy as np

import fake_shirt
from flkm.game.fmdl import Mesh
from flkm.photokit import uvraster

N = 128


def panel(x0, x1, z, uv_box, normal=(0, 0, 1), part="shirt_out", normals=True):
    u0, u1, v0, v1 = uv_box
    pos = np.array([[x0, 1, z], [x1, 1, z], [x1, 0, z], [x0, 0, z]], float)
    uv = np.array([[u0, v0], [u1, v0], [u1, v1], [u0, v1]], float)
    nrm = np.tile(np.array(normal, float), (4, 1)) if normals else None
    return Mesh(part, pos, uv, np.array([[0, 1, 2], [0, 2, 3]]), nrm)


def test_project_mirrors_the_back_view():
    box = (np.array([-1.0, 0, -1]), np.array([1.0, 2, 1]))
    pos = np.array([[0.5, 1.0, 0.2]])
    fx, fy, fz = uvraster.project(pos, "front", box, 100)
    bx, by, bz = uvraster.project(pos, "back", box, 100)
    assert fx[0] > 50 and bx[0] < 50 and fy[0] == by[0] == 50 and fz[0] == -bz[0]


def test_uvmap_shows_the_texels_facing_the_camera():
    meshes = fake_shirt.meshes(False)
    box = uvraster.bounds(meshes)
    uv, depth, mid = uvraster.uvmap(meshes, "front", N, box)
    c = uv[N // 2 + 10, N // 2]  # the chest
    assert 0.35 <= c[0] <= 0.65 and 0.5 <= c[1] <= 0.9
    assert np.isnan(uv[2, 2, 0]) and mid[2, 2] == -1 and depth[2, 2] == -np.inf
    uv, _, _ = uvraster.uvmap(meshes, "back", N, box)
    c = uv[N // 2 + 10, N // 2]  # the back
    assert 0.35 <= c[0] <= 0.65 and 0.1 <= c[1] <= 0.5


def test_uvmap_nearer_surface_wins_and_models_without_normals_are_seen():
    far = panel(-0.3, 0.3, 0.0, (0, 0.5, 0, 0.5), normals=False)  # wholly behind the near one
    near = panel(-0.5, 0.5, 0.5, (0.5, 1, 0.5, 1), normals=False)
    box = (np.array([-1.0, 0, 0]), np.array([1.0, 1, 0.5]))
    for meshes in ([far, near], [near, far]):  # the near one first: the far one wins no pixel
        uv, _, mid = uvraster.uvmap(meshes, "front", 64, box)
        assert uv[32, 32, 0] >= 0.5
        assert meshes[mid[32, 32]] is near


def test_uvmap_skips_flat_and_outside_triangles():
    flat = Mesh("x", np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]], float), np.zeros((3, 2)), np.array([[0, 1, 2]]), None)
    away = panel(5, 6, 0, (0, 1, 0, 1), normals=False)  # beyond the view's right edge
    box = (np.array([-1.0, -1, 0]), np.array([1.0, 1, 0]))
    uv, _, _ = uvraster.uvmap([flat, away], "front", 32, box)
    assert np.isnan(uv).all()


def test_texel_map_finds_each_texel_in_the_view():
    meshes = fake_shirt.meshes(False)
    box = uvraster.bounds(meshes)
    _, depth, _ = uvraster.uvmap(meshes, "front", N, box)
    tm = uvraster.texel_map(meshes, "front", box, N, N, depth)
    chest = int(0.7 * N), int(0.5 * N)
    back = int(0.3 * N), int(0.5 * N)
    assert tm["visible"][chest] and not tm["visible"][back]  # the back faces away
    assert abs(tm["x"][chest] - N / 2) < 3 and tm["nz"][chest] > 0.99
    assert meshes[tm["part"][chest]].part == "shirt_out"
    assert np.isnan(tm["x"][2, 2]) and not tm["visible"][2, 2]


def test_texel_map_keeps_the_face_that_faces_most():
    """two faces on the same texels: the one facing the camera wins, whatever comes first"""
    front = panel(-1, 1, 0.5, (0, 1, 0, 1))
    back = panel(-1, 1, -0.5, (0, 1, 0, 1), normal=(0, 0, -1))
    box = (np.array([-1.0, 0, -0.5]), np.array([1.0, 1, 0.5]))
    _, depth, _ = uvraster.uvmap([front, back], "front", 32, box)
    for meshes in ([front, back], [back, front]):
        tm = uvraster.texel_map(meshes, "front", box, 32, 32, depth)
        assert tm["nz"][16, 16] == 1.0 and tm["visible"][16, 16]


def test_texel_map_of_models_without_normals_and_odd_triangles():
    flat = Mesh("x", np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]], float), np.zeros((3, 2)), np.array([[0, 1, 2]]), None)
    flat_uv = Mesh("x", np.eye(3), np.array([[0.1, 0.1], [0.2, 0.2], [0.3, 0.3]]), np.array([[0, 1, 2]]), None)
    off = panel(0, 1, 0, (1.5, 2, 1.5, 2), normals=False)  # its UVs are outside the texture
    plain = panel(-1, 1, 0, (0, 1, 0, 1), normals=False)
    box = (np.array([-1.0, 0, 0]), np.array([1.0, 1, 0]))
    _, depth, _ = uvraster.uvmap([plain], "front", 32, box)
    tm = uvraster.texel_map([flat, flat_uv, off, plain], "front", box, 32, 32, depth)
    assert tm["nz"][16, 16] == 1.0 and tm["visible"][16, 16]


def two_panels():
    """two flat panels sharing the edge x = 1 in 3D, far apart in UV (like the front and back torso pieces at the
    side seam): panel A u 0.1..0.4, panel B u 0.6..0.9, both v 0.2..0.8"""
    pos = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [1, 0, 0], [2, 0, 0], [2, 1, 0], [1, 1, 0]], float)
    uv = np.array([[0.1, 0.2], [0.4, 0.2], [0.4, 0.8], [0.1, 0.8], [0.6, 0.2], [0.9, 0.2], [0.9, 0.8], [0.6, 0.8]])
    faces = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7], [0, 0, 1]])  # the last one is flat
    return [Mesh("test", pos, uv, faces, np.tile([0, 0, 1.0], (8, 1)))]


def test_texel_positions_follow_the_mesh():
    pos, chart = uvraster.texel_positions(two_panels(), 256)
    y = 128
    assert abs(pos[y, 64, 0] - 0.5) < 0.02  # the middle of panel A: x = 0.5
    assert abs(pos[y, 192, 0] - 1.5) < 0.02  # the middle of panel B: x = 1.5
    assert chart[y, 64] != chart[y, 192] and chart[y, 64] > 0 and chart[y, 5] == 0
    again = uvraster.texel_positions(two_panels(), 256)
    assert again[0] is pos  # the same models: kept, not computed again


def test_texel_positions_default_size(monkeypatch):
    monkeypatch.setattr(uvraster, "TEX", 64)
    pos, chart = uvraster.texel_positions(two_panels())
    assert pos.shape == (64, 64, 3) and chart.shape == (64, 64)


def test_uv_islands_cover_the_models_used_texels():
    isl = uvraster.uv_islands(two_panels(), 256)
    assert isl[128, 64] and isl[128, 192] and not isl[128, 128] and not isl[5, 5]
    assert uvraster.uv_islands(two_panels(), 64).shape == (64, 64)


def test_torso_and_sleeves_of_the_fake_shirt(monkeypatch):
    monkeypatch.setattr(uvraster, "TEX", N)
    meshes = fake_shirt.meshes(False)
    torso = uvraster.torso_mask(meshes)
    assert torso[int(0.7 * N), N // 2] and torso[int(0.3 * N), N // 2]  # front and back: one chart
    assert not torso[int(0.55 * N), int(0.72 * N)]  # a sleeve
    regions = uvraster.sleeve_regions(meshes)
    assert len(regions) == 4  # two sleeves, each in two halves
    assert any(r[int(0.55 * N), int(0.72 * N)] for r in regions)
    assert not any((r & torso).any() for r in regions)


def test_tiny_sleeve_pieces_are_left_out(monkeypatch):
    monkeypatch.setattr(uvraster, "TEX", N)
    meshes = fake_shirt.meshes(False)
    nub = Mesh(
        "sleeve_short_001",
        np.array([[0.2, 1.0, 0.1], [0.21, 1.0, 0.1], [0.21, 0.99, 0.1]]),
        np.array([[0.65, 0.8], [0.66, 0.8], [0.65, 0.81]]),  # a few texels stuck to the torso's side
        np.array([[0, 1, 2]]),
        None,
    )
    assert len(uvraster.sleeve_regions(meshes + [nub])) == 4


def test_front_back_by_depth():
    n = 60
    v, u = np.mgrid[0:n, 0:n].astype(float)
    pos = np.dstack([u, v, np.where(u < n / 2, 1.0, -1.0)])
    ys, xs, front = uvraster.front_back(pos, np.ones((n, n), bool))
    assert front[xs < 30].all() and not front[xs >= 30].any()
