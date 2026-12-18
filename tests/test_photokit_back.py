"""The back made from the low part of the front (back.py), on plain textures drawn by the tests: front and back where
the game's texture has them."""

import numpy as np
import pytest

from flkm.photokit import back

N = 1024
RED, WHITE, NAVY, GREEN = (200, 30, 40), (250, 250, 250), (20, 30, 80), (20, 160, 70)
U0, U1 = 352, 672  # the torso's columns
MIDDLE = (U0 + U1) // 2
TOP, HEM, BACK_HEM = (round(v * N) for v in (back.SHOULDER, back.HEM, back.BACK_HEM))
HEIGHT = HEM - TOP


def sides():
    front, rear = np.zeros((N, N), bool), np.zeros((N, N), bool)
    front[TOP:HEM, U0:U1] = True
    rear[BACK_HEM:TOP, U0:U1] = True
    return front, rear


def shirt(body=RED, back_colour=GREEN):
    """a shirt in one colour with another one on the back, to see whether it is made"""
    tex = np.zeros((N, N, 3), np.uint8)
    tex[TOP:HEM, U0:U1] = body
    tex[BACK_HEM:TOP, U0:U1] = back_colour
    return tex


def up(part):
    """the row of the front at this part of its height from the hem"""
    return HEM - round(HEIGHT * part)


def box(tex, low, high, half, colour):
    """a box in the middle of the front, between two heights"""
    tex[up(high) : up(low), MIDDLE - half : MIDDLE + half] = colour


def letters(tex, low, high, half, colour):
    """a line of big letters: strokes that change from row to row"""
    for y in range(up(high), up(low)):
        for x in range(MIDDLE - half + y // 2 % 2 * 6, MIDDLE + half, 12):
            tex[y, x : x + 6] = colour


def made(tex):
    out, kind = back.from_front(tex, *sides())
    front = sides()[0]
    assert (out[front] == tex[front]).all()  # the front is never touched
    return out[BACK_HEM:TOP, U0:U1], kind


def is_colour(a, colour, tol=3):
    return np.abs(np.asarray(a, int) - colour).max(-1) <= tol


def test_a_plain_shirt_keeps_its_back():
    rear, kind = made(shirt())
    assert kind == "plain" and is_colour(rear, GREEN).all()


def test_stripes_go_on_straight_in_the_same_columns():
    tex = shirt()
    for x in range(U0, U1, 64):
        tex[TOP:HEM, x : x + 32] = WHITE
    letters(tex, 0.36, 0.6, 60, NAVY)  # the sponsor
    rear, kind = made(tex)
    assert kind == "stripes"
    assert (rear == tex[HEM - 10, U0:U1]).all()


def test_side_trims_stay_on_the_front():
    tex = shirt()
    tex[TOP:HEM, U0 + 42 : U0 + 54] = tex[TOP:HEM, U1 - 54 : U1 - 42] = WHITE
    assert made(tex)[1] == "plain"


def test_almost_no_detail_is_plain():
    tex = shirt()
    tex[TOP:HEM, MIDDLE - 3 : MIDDLE + 3] = WHITE  # 3% of the middle, 2% of the shirt
    assert made(tex)[1] == "plain"


def test_thin_lines_across_repeat_with_their_step():
    tex = shirt(WHITE)
    step = 40
    for y in range(HEM - 20, TOP, -step):
        tex[y - 5 : y, U0:U1] = NAVY
    rear, kind = made(tex)
    dark = is_colour(rear[:, 150], NAVY)
    starts = np.flatnonzero(np.diff(dark.astype(int)) == 1)
    assert kind == "hoops" and len(starts) >= 9 and set(np.diff(starts)) == {step}
    assert (rear == rear[:, :1]).all()  # level


def test_lines_that_sag_at_the_sides_are_still_lines():
    tex = shirt(WHITE)
    for x in range(U0, U1):
        low = round(5 * ((x - MIDDLE) / 160) ** 2)
        for y in range(HEM - 20, TOP + 10, -40):
            tex[y - 5 - low : y - low, x] = NAVY
    assert made(tex)[1] == "hoops"


def test_lines_crossed_by_a_low_sponsor_keep_only_the_lines():
    tex = shirt(WHITE)
    for y in range(HEM - 20, TOP, -40):
        tex[y - 5 : y, U0:U1] = NAVY
    letters(tex, 0.39, 0.6, 60, RED)
    rear, kind = made(tex)
    assert kind == "hoops" and is_colour(rear, NAVY).any() and not is_colour(rear, RED, 60).any()


@pytest.mark.parametrize("width", [16, 55, 62])  # the wide ones are too few in the band to see them repeat
def test_hoops_repeat(width):
    tex = shirt(WHITE)
    for y in range(HEM - width // 2, TOP, -2 * width):
        tex[max(TOP, y - width) : y, U0:U1] = NAVY
    rear, kind = made(tex)
    change = np.flatnonzero(np.diff(is_colour(rear[:, 150], NAVY).astype(int)))
    assert kind == "hoops" and len(change) >= 5
    assert np.abs(np.diff(change) - width).max() <= 3


def test_one_change_of_colour_goes_on_in_the_last_one():
    tex = shirt(RED)
    tex[up(0.25) : HEM, U0:U1] = NAVY
    rear, kind = made(tex)
    assert kind == "hoops" and is_colour(rear[0], NAVY).all() and is_colour(rear[200:], RED).all()


def test_two_changes_further_apart_than_the_band_are_no_step():
    row = np.full((135, 3), 250.0)
    row[15:100] = NAVY
    assert back._step(row, N) == 0


def checks(tex):
    ys, xs = np.mgrid[TOP:HEM, U0:U1]
    tex[TOP:HEM, U0:U1][((ys // 16 + xs // 16) % 2).astype(bool)] = WHITE
    return tex


def test_a_pattern_is_mirrored_upwards_from_its_low_part():
    tex = checks(shirt())
    box(tex, 0.34, 0.6, 60, NAVY)  # a sponsor over the part that is copied
    rear, kind = made(tex)
    assert kind == "pattern" and not is_colour(rear, NAVY).any()
    low, n = round(HEIGHT * back.BAND_LOW), round(HEIGHT * (back.PATTERN_HIGH - back.BAND_LOW))
    assert (rear[low : low + n] == tex[HEM - low - n + 1 : HEM - low + 1, U0:U1][::-1]).all()
    assert (rear[low + n - 1 - 10] == rear[low + n - 1 + 10]).all()


def test_a_print_in_the_middle_only_is_no_pattern():
    """it cannot be told from a sponsor"""
    tex = shirt()
    ys, xs = np.mgrid[TOP:HEM, MIDDLE - 70 : MIDDLE + 70]
    tex[TOP:HEM, MIDDLE - 70 : MIDDLE + 70][((ys // 4 + xs // 16) % 2).astype(bool)] = NAVY
    assert made(tex)[1] == "plain"


def test_low_sponsors_on_a_plain_shirt_are_left_out():
    tex = shirt()
    letters(tex, 0.14, 0.2, 80, WHITE)
    letters(tex, 0.28, 0.36, 80, WHITE)
    rear, kind = made(tex)
    assert kind == "plain" and is_colour(rear, GREEN).all()


def test_low_sponsors_on_stripes_are_left_out():
    tex = shirt()
    for x in range(U0, U1, 80):
        tex[TOP:HEM, x : x + 40] = WHITE
    for low, high in ((0.13, 0.22), (0.27, 0.4)):
        letters(tex, low, high, 80, NAVY)
    rear, kind = made(tex)
    assert kind == "stripes" and (rear == tex[HEM - 10, U0:U1]).all()


def test_low_sponsors_on_a_shaded_shirt_are_left_out():
    tex = shirt()
    shade = np.linspace(0, 1, HEIGHT)[:, None]
    tex[TOP:HEM, U0:U1] = (np.array(WHITE) * (1 - shade) + np.array(NAVY) * shade)[:, None]
    for low, high in ((0.13, 0.22), (0.25, 0.4)):
        letters(tex, low, high, 80, GREEN)
    rear, kind = made(tex)
    assert kind == "hoops" and (rear == rear[:, :1]).all()
    assert rear[60, 0].sum() < rear[250, 0].sum()  # darker at the hem, as the front


def spotted(tex, part=(0, 1), colour=WHITE, low=0.0, high=1.0):
    """small blocks of a colour over a part of the width, between two heights"""
    x0, x1 = (U0 + round((U1 - U0) * p) for p in part)
    ys, xs = np.mgrid[up(high) : up(low), x0:x1]
    tex[up(high) : up(low), x0:x1][((ys // 9 + xs // 14) % 2).astype(bool)] = colour
    return tex


def test_a_drawing_on_one_side_of_the_hem_is_not_repeated():
    rear, kind = made(spotted(shirt(), (0.6, 0.95), low=0, high=0.35))
    assert kind == "plain" and is_colour(rear, GREEN).all()


def test_a_pattern_all_over_the_hem_is_one():
    rear, kind = made(spotted(shirt(), low=0, high=0.4))
    assert kind == "pattern" and is_colour(rear, WHITE).any()


def test_a_hem_in_another_colour_with_a_drawing_is_left_out():
    tex = shirt()
    tex[up(0.4) : HEM, U0 + 90 : U1] = NAVY
    tex[up(0.25) : HEM, U0 : U0 + 90] = NAVY
    spotted(tex, (0.45, 0.6), low=0, high=0.3)
    assert made(tex)[1] == "plain"


def test_a_sponsor_on_a_pattern_is_not_repeated():
    tex = spotted(shirt())
    letters(tex, 0.14, 0.3, 60, NAVY)
    rear, kind = made(tex)
    assert kind == "plain" and is_colour(rear, GREEN).all()


def test_stripes_are_read_above_a_big_sponsor():
    """not straight, so no plain stripes; the sponsor hides most of them in the band"""
    tex = shirt()
    for y in range(TOP, HEM):
        shift = round(5 * np.sin(y / 40))
        for x in range(U0, U1, 80):
            tex[y, x + 12 + shift : x + 52 + shift] = WHITE
    letters(tex, 0.14, 0.4, 70, NAVY)
    rear, kind = made(tex)
    assert kind == "stripes" and not is_colour(rear, NAVY, 60).any()
    assert (rear == rear[0]).all() and is_colour(rear[0], WHITE).any() and is_colour(rear[0], RED).any()


def test_the_line_of_a_wide_sponsor_is_no_hoop():
    tex = shirt()
    tex[up(0.3) : up(0.28), U0 + 52 : U1 - 52] = WHITE
    rear, kind = made(tex)
    assert kind != "hoops" and not is_colour(rear, WHITE).any()


def test_another_model_without_the_games_front_keeps_its_back():
    tex = checks(shirt())
    out, kind = back.from_front(tex, np.zeros((N, N), bool), sides()[1])
    assert kind == "plain" and (out == tex).all()


def bar(tex, low, high, colour):
    """a line across the whole front, between two heights"""
    tex[up(high) : up(low), U0:U1] = colour
    return tex


def at(rear, part):
    """the colour of the back at this height from its hem"""
    return rear[round(HEIGHT * part), 150]


def test_a_sponsors_board_across_the_shirt_is_no_hoop():
    tex = bar(shirt(), 0.36, 0.5, WHITE)
    rear, kind = made(tex)
    assert kind == "plain" and is_colour(rear, GREEN).all()


def test_wide_hoops_are_read_higher_than_the_band():
    """the band has only one of them, not enough to see them repeat"""
    tex = shirt()
    for low in (0.25, 0.65):
        bar(tex, low, low + 0.2, WHITE)
    rear, kind = made(tex)
    assert kind == "hoops"
    for part, colour in ((0.15, RED), (0.35, WHITE), (0.55, RED), (0.69, WHITE)):
        assert is_colour(at(rear, part), colour), part


def test_lines_near_the_hem_only_are_not_repeated_higher():
    tex = shirt()
    for low in (0.14, 0.22, 0.3):
        bar(tex, low, low + 0.04, WHITE)
    rear, kind = made(tex)
    assert kind == "hoops" and is_colour(at(rear, 0.24), WHITE)
    assert is_colour(rear[round(HEIGHT * 0.45) : round(HEIGHT * 0.7)], RED).all()


def test_a_hoop_hidden_by_a_sponsor_is_still_made():
    tex = shirt()
    for low in np.arange(0.04, 0.95, 0.16):
        if not 0.5 < low < 0.6:
            bar(tex, low, low + 0.08, WHITE)
    rear, kind = made(tex)
    assert kind == "hoops" and is_colour(at(rear, 0.56), WHITE) and is_colour(at(rear, 0.48), RED)


def test_letters_that_reach_the_sides_are_left_out():
    tex = shirt()
    for low in (0.2, 0.5):
        bar(tex, low, low + 0.15, WHITE)
    bar(tex, 0.56, 0.6, NAVY)
    rear, kind = made(tex)
    assert kind == "hoops" and not is_colour(rear, NAVY, 60).any() and is_colour(at(rear, 0.58), WHITE)


def test_sides_that_differ_above_the_band_keep_its_hoops():
    tex = bar(shirt(), 0.25, 1, WHITE)
    tex[TOP : up(0.43), MIDDLE:U1] = NAVY
    rear, kind = made(tex)
    assert kind == "hoops" and is_colour(at(rear, 0.15), RED) and is_colour(at(rear, 0.6), WHITE)


def test_spots_down_the_middle_are_no_stripe():
    tex = shirt()
    ys, xs = np.mgrid[TOP:HEM, MIDDLE - 14 : MIDDLE + 14]
    tex[TOP:HEM, MIDDLE - 14 : MIDDLE + 14][ys // 8 % 2 == 1] = NAVY
    rear, kind = made(tex)
    assert kind == "plain" and is_colour(rear, GREEN).all()
