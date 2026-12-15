"""The texels no photo saw, filled: the mirrored side, stripes continued with their period, plain fabric with its zone
colour (not the backdrop fringe), prints not copied; and the sides and hem the front photo does not show."""

import numpy as np

from flkm.photokit import fill

N = 256
NAVY, YELLOW, RED, WHITE = (40, 50, 90), (240, 210, 40), (200, 30, 30), (250, 250, 250)


def stripes(period=40, width=14, n=N):
    tex = np.zeros((n, n, 3))
    tex[:] = YELLOW
    tex[:, (np.arange(n) % period) < width] = NAVY
    return tex


def diagonal(period=24, width=8, slope=0.6, n=N):
    v, u = np.mgrid[0:n, 0:n].astype(float)
    tex = np.zeros((n, n, 3))
    tex[:] = WHITE
    tex[((u + slope * v) % period) < width] = NAVY
    return tex


def band(x0=20, x1=236):
    islands = np.zeros((N, N), bool)
    islands[:, x0:x1] = True
    return islands


def plain(colour=RED):
    tex = np.zeros((N, N, 3))
    tex[:] = colour
    return tex


def test_stripe_period_found():
    assert fill.stripe_period(stripes(40)[0]) == 40


def test_stripe_period_none_on_plain_fabric():
    prof = np.tile(np.array(RED, float), (200, 1)) + np.random.default_rng(0).normal(0, 2, (200, 3))
    assert fill.stripe_period(prof) is None


def test_stripe_period_none_when_nothing_repeats():
    """one step from one colour to another: patterned, but no period"""
    prof = np.zeros((200, 3))
    prof[100:] = 200
    assert fill.stripe_period(prof) is None


def test_stripe_period_of_flat_rows():
    """rows that are flat after taking their mean away do not count; a row that is all zero gives no period"""
    assert fill.stripe_period_rows(np.zeros((3, 100, 3))) is None
    assert fill.stripe_period_rows(np.zeros((1, 100, 3)), min_std=0) is None


def test_period_found_on_oblique_stripes():
    """column means wash oblique stripes out; the period must come from the rows themselves"""
    tex = diagonal()
    assert fill.stripe_period(tex.mean(0)) is None
    assert fill.stripe_period_rows(tex[:, 40:200]) == 24


def test_stripes_continue_into_the_unseen_side():
    truth = stripes(40)
    islands = band(5, 150)  # not symmetric: no mirrored texel to take
    got = islands.copy()
    got[:, 5:65] = False  # the left side was not seen
    tex = truth.copy()
    tex[~got] = 0
    tex[:, 65] = WHITE  # backdrop fringe at the edge of what was seen
    out = fill.smart_fill(tex, got, islands)
    assert (np.abs(out - truth).max(-1)[islands & ~got] > 30).mean() < 0.05


def test_stripes_continue_into_the_unseen_right_side():
    truth = stripes(40)
    islands = band()
    got = islands.copy()
    got[:, 176:236] = False
    got[:, 20:60] = False  # the left side too: not the mirror of what is missing on the right
    tex = truth.copy()
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands)
    assert (np.abs(out - truth).max(-1)[islands & ~got] > 30).mean() < 0.1


def test_oblique_stripes_continue_into_the_unseen_side():
    truth = diagonal()
    islands = band(5, 150)
    got = islands.copy()
    got[:, 5:55] = False
    tex = truth.copy()
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands)
    assert (np.abs(out - truth).max(-1)[islands & ~got] > 60).mean() < 0.1


def test_plain_zone_filled_with_its_colour_not_the_fringe():
    tex = plain()
    islands = band()
    got = islands.copy()
    got[:, 200:236] = False
    tex[:, 199] = WHITE  # fringe
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands)
    assert np.abs(out[islands & ~got] - RED).max() < 3


def test_a_hole_between_two_seen_sides_is_filled_from_both():
    tex = plain()
    tex[:, 220:] = NAVY  # the left side red, the right side navy
    islands = band(140, 250)
    got = islands.copy()
    got[:, 180:220] = False
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands, margin=0)
    assert np.abs(out[60, 182] - RED).max() < 3 and np.abs(out[60, 217] - NAVY).max() < 3


def test_mirror_side_used_when_seen_but_not_its_prints():
    tex = plain(YELLOW)
    tex[100:140, 30:60] = NAVY  # a panel seen only on the left... mirrored right
    islands = band()
    got = islands.copy()
    got[:, 196:236] = False  # the right side unseen
    tex[~got] = 0
    prints = np.zeros((N, N))
    prints[10:30, 25:50] = 1  # a logo on the left: must not be mirrored
    tex[10:30, 25:50] = RED
    out = fill.smart_fill(tex, got, islands, prints=prints)
    assert np.abs(out[120, N - 1 - np.arange(30, 60)] - NAVY).max() < 3  # the mirrored panel
    assert np.abs(out[20, N - 1 - np.arange(28, 48)] - YELLOW).max() < 3  # not the logo


def test_rows_with_nothing_seen_still_filled():
    tex = plain()
    islands = band()
    got = islands.copy()
    got[:40] = False
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands)
    assert np.isfinite(out).all() and np.abs(out[islands] - RED).max() < 20


def test_horizontal_unseen_band_filled_vertically():
    """the shoulder tops are a horizontal band seen by neither photo: the stripes go on over it (fill along the
    columns), the row ends (often fringe) are not smeared across"""
    truth = stripes(40)
    islands = band()
    got = islands.copy()
    got[120:140] = False
    tex = truth.copy()
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands)
    assert (np.abs(out - truth).max(-1)[islands & ~got] > 30).mean() < 0.05


def test_prints_not_copied_sideways():
    tex = plain(WHITE)
    islands = band()
    got = islands.copy()
    got[:, 20:70] = False
    tex[100:130, 74:110] = RED  # a logo right next to the unseen side
    prints = np.zeros((N, N))
    prints[100:130, 74:110] = 1
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands, prints=prints)
    assert np.abs(out[100:130, 20:70] - WHITE).max() < 30


def test_a_seen_run_all_print_still_gives_a_colour():
    tex = plain(WHITE)
    islands = band()
    got = islands.copy()
    got[:, 20:70] = False
    prints = np.ones((N, N))  # everything next to the hole is print
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands, prints=prints)
    assert np.abs(out[60, 20:70] - WHITE).max() < 3


def test_an_island_seen_nowhere_is_inpainted():
    tex = plain()
    islands = band(100, 140)
    islands[:, 200:240] = True  # a second island, never seen (nor its mirror)
    got = band(100, 140)
    out = fill.smart_fill(tex, got, islands)
    assert np.isfinite(out).all()
    assert np.abs(out[60, 100:140] - RED).max() < 1  # the seen one untouched


def test_narrow_islands_take_their_period_from_the_columns():
    """an island seen only in narrow rows: the period comes from the column profile"""
    truth = stripes(10, 4)
    islands = band(20, 100)
    got = islands.copy()
    got[:, 20:50] = False
    tex = truth.copy()
    tex[~got] = 0
    out = fill.smart_fill(tex, got, islands)
    assert (np.abs(out - truth).max(-1)[islands & ~got] > 30).mean() < 0.1


def test_a_tiny_seen_patch_has_no_period():
    tex = plain()
    islands = band(20, 236)
    got = np.zeros((N, N), bool)
    got[100:104, 100:104] = True
    out = fill.smart_fill(tex, got, islands)
    assert np.isfinite(out).all()


def test_the_zone_colour_next_to_the_image_edge():
    """a hole at the left image edge with a single seen texel next to it"""
    tex = plain()
    islands = np.zeros((N, N), bool)
    islands[:, :3] = True
    got = np.zeros((N, N), bool)
    got[:, 2] = True
    out = fill.smart_fill(tex, got, islands, margin=0)
    assert np.abs(out[10, :2] - RED).max() < 1


def test_zone_colour_of_an_empty_run_is_the_texel_itself():
    tex = plain()
    assert np.allclose(fill._zone_colour(tex, None, 5, 10, 10, +1), RED)


def test_inpaint_fills_only_what_was_not_seen():
    tex = plain()
    got = band()
    islands = band(10, 246)
    out = fill.inpaint(tex, got, islands)
    assert np.allclose(out[got], RED)
    assert np.isfinite(out).all()


# ---- the sides and the hem when there is no back photo


def worn(pattern, x0=60, x1=196, hem=220):
    """(texture, seen): a torso front seen between x0 and x1 with a ragged outline, down to the hem"""
    v, u = np.mgrid[0:N, 0:N]
    rag = 6 * (np.sin(v / 5.0) > 0)
    seen = (u >= x0 + rag) & (u < x1 - rag) & (v < hem)
    return np.where(seen[..., None], pattern, 0.0), seen


KIT = [np.array(c, float) for c in (NAVY, YELLOW)]


def test_the_sides_of_a_striped_shirt_take_one_colour():
    """the same colour on both sides, whatever each row has at its edge (a logo there is not copied)"""
    pattern = stripes(68, 34)
    pattern[:, 170:] = NAVY
    pattern[100:130, 150:196] = YELLOW  # a sponsor that reaches the edge
    tex, seen = worn(pattern)
    out, got = fill.plain_sides(tex, seen, band(), 40, KIT)
    sides = np.r_[np.arange(20, 58), np.arange(200, 236)]
    assert (out[40:][:, sides] == NAVY).all() and got[40:][:, sides].all()
    assert not out[:40, 20:58].any() and not got[:40, 20:58].any()  # above the armpit: left to smart_fill
    assert (out[60:200, 80:140] == tex[60:200, 80:140]).all()  # what was seen stays


def test_hoops_go_on_around_the_sides():
    pattern = stripes(40, 20).transpose(1, 0, 2)
    tex, seen = worn(pattern)
    out, _ = fill.plain_sides(tex, seen, band(), 0, KIT)
    assert (np.abs(out - pattern).max(-1)[0:200, 20:236] > 30).mean() < 0.05


def test_the_strip_under_the_hem_goes_on_down():
    pattern = stripes(40, 20)
    tex, seen = worn(pattern)
    out, got = fill.plain_sides(tex, seen, band(), 0, KIT)
    assert (out[222:, 80:180] == pattern[222:, 80:180]).all() and got[222:, 80:180].all()


def test_no_sides_without_a_seen_front():
    tex = plain()
    nothing = np.zeros((N, N), bool)
    out, got = fill.plain_sides(tex, nothing, band(), 0, KIT)
    assert (out == tex).all() and not got.any()


def test_a_front_seen_whole_stays():
    tex = stripes()
    out, got = fill.plain_sides(tex, np.ones((N, N), bool), band(0, N), 0, KIT)
    assert (out == tex).all() and got.all()
