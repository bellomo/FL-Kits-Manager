"""The kit's colours from the seen torso front (user rules 11/12): the main colour is the dominant one, or the lighter
stripe colour on a striped or hooped shirt; the number is the kit's other, darker colour, black or white when it
would not be readable."""

import numpy as np

from flkm.photokit import kitcolours

N = 200
NAVY, YELLOW, RED, WHITE, BLACK = (
    np.array(c, float) for c in ((40, 50, 90), (240, 210, 40), (200, 30, 40), (250, 250, 250), (15, 15, 15))
)
ALL = np.ones((N, N), bool)


def close(a, b, tol=12):
    return a is not None and np.abs(np.asarray(a, float) - b).max() <= tol


def stripes(a=NAVY, b=YELLOW, width=24):
    u = np.arange(N)[None, :].repeat(N, 0)
    return np.where(((u % 40) < width)[..., None], a, b)


def test_dominant_colour_takes_the_most_common():
    rgb = np.vstack([np.tile(RED, (700, 1)), np.tile(WHITE, (300, 1))])
    rgb += np.random.default_rng(0).normal(0, 3, rgb.shape)
    assert close(kitcolours.dominant_colour(rgb), RED)


def test_dominant_colour_of_very_many_colours():
    """more than 4000 colour cells: each cell on its own"""
    rgb = np.random.default_rng(1).uniform(0, 255, (20000, 3))
    rgb[:3000] = RED
    assert close(kitcolours.dominant_colour(rgb, step=2.0), RED, 1)


def test_stripe_colours_of_vertical_stripes_and_hoops():
    st = kitcolours.stripe_colours(stripes(width=20), ALL)
    assert st is not None
    lo, hi = sorted(st, key=lambda c: c[0])
    assert close(lo, NAVY) and close(hi, YELLOW)
    hoops = np.swapaxes(stripes(width=20), 0, 1)
    assert kitcolours.stripe_colours(hoops, ALL) is not None


def test_no_stripe_colours_on_plain_shirts():
    img = np.tile(RED, (N, N, 1))
    assert kitcolours.stripe_colours(img, ALL) is None  # one colour
    img[80:120, 60:140] = WHITE  # a sponsor block, not stripes
    assert kitcolours.stripe_colours(img, ALL) is None


def test_no_stripe_colours_from_a_few_texels():
    m = np.zeros((N, N), bool)
    m[0, :40] = True
    assert kitcolours.stripe_colours(stripes(), m) is None


def test_no_stripe_colours_when_the_other_colours_are_scattered():
    """a quarter far from the main colour, but in many different colours: no second colour"""
    img = np.tile(RED, (N, N, 1))
    rng = np.random.default_rng(2)
    img[:, :60] = rng.uniform(0, 255, (N, 60, 3))
    assert kitcolours.stripe_colours(img, ALL) is None


def test_no_stripe_colours_on_a_camouflage_print():
    """two colours in blobs: they alternate across rows, but no line keeps one colour"""
    y, x = np.mgrid[0:N, 0:N]
    blobs = (np.sin(x / 3.0) + np.sin(y / 3.0 + x / 5.0)) > 0
    img = np.where(blobs[..., None], NAVY, YELLOW)
    assert kitcolours.stripe_colours(img, ALL) is None


def test_no_stripe_colours_without_enough_changes():
    """two halves: two colours, but they do not alternate"""
    img = np.tile(RED, (N, N, 1))
    img[:, N // 2 :] = WHITE
    assert kitcolours.stripe_colours(img, ALL) is None


def test_contrast_ratio():
    assert abs(kitcolours.contrast_ratio((255, 255, 255), (0, 0, 0)) - 21.0) < 0.01
    assert kitcolours.contrast_ratio(RED, RED) == 1.0


def test_striped_main_lighter_number_darker():
    main, num = kitcolours.kit_colours(stripes(), ALL)  # navy is the more common one
    assert close(main, YELLOW) and close(num, NAVY)


def test_white_shirt_dark_details_number_dark():
    img = np.tile(WHITE, (N, N, 1))
    img[:40] = NAVY  # navy yoke
    main, num = kitcolours.kit_colours(img, ALL)
    assert close(main, WHITE) and close(num, NAVY)


def test_dark_shirt_number_is_the_other_colour():
    img = np.tile(RED, (N, N, 1))
    img[80:120, 40:160] = WHITE  # white sponsor: red shirt, the number must be readable
    main, num = kitcolours.kit_colours(img, ALL)
    assert close(main, RED) and close(num, WHITE)


def test_one_colour_shirt_number_black_or_white():
    main, num = kitcolours.kit_colours(np.tile(YELLOW, (N, N, 1)), ALL)
    assert close(main, YELLOW) and close(num, BLACK, 20)
    main, num = kitcolours.kit_colours(np.tile(NAVY, (N, N, 1)), ALL)
    assert close(main, NAVY) and close(num, WHITE, 10)


def test_low_contrast_number_dark_shirt_becomes_white():
    img = np.tile(np.array((44.0, 43, 48)), (N, N, 1))  # black shirt, blue print: blue hard to read
    img[:, :70] = (47, 95, 182)
    main, num = kitcolours.kit_colours(img, ALL)
    assert close(main, (44, 43, 48)) and close(num, WHITE, 10)


def test_low_contrast_number_light_shirt_becomes_black():
    img = np.tile(np.array((213.0, 211, 201)), (N, N, 1))  # cream shirt, light blue print
    img[:, :70] = (91, 183, 208)
    main, num = kitcolours.kit_colours(img, ALL)
    assert close(num, BLACK, 20)


def test_only_the_mask_counts():
    img = np.tile(WHITE, (N, N, 1))
    img[:, :60] = RED
    m = np.zeros((N, N), bool)
    m[:, :60] = True
    main, _ = kitcolours.kit_colours(img, m)
    assert close(main, RED)


def test_no_colours_from_an_empty_mask():
    assert kitcolours.kit_colours(np.zeros((N, N, 3)), np.zeros((N, N), bool)) == (None, None)
    assert kitcolours.two_colours(np.zeros((N, N, 3)), np.zeros((N, N), bool)) == (None, None)


# ---- the pair for plain shorts (darker) and socks (lighter)


def test_kit_pair_striped():
    light, dark = kitcolours.kit_pair(stripes(), ALL)
    assert close(light, YELLOW) and close(dark, NAVY)


def test_kit_pair_red_shirt_white_details():
    img = np.tile(RED, (N, N, 1))
    img[80:120, 40:160] = WHITE
    light, dark = kitcolours.kit_pair(img, ALL)
    assert close(light, WHITE) and close(dark, RED)


def test_kit_pair_keeps_close_colours():
    """unlike the number, the shorts and socks keep the kit's own colours even when they are close"""
    img = np.tile(np.array((44.0, 43, 48)), (N, N, 1))
    img[:, :70] = (47, 95, 182)
    light, dark = kitcolours.kit_pair(img, ALL)
    assert close(light, (47, 95, 182)) and close(dark, (44, 43, 48))


def test_kit_pair_of_a_one_colour_shirt():
    light, dark = kitcolours.kit_pair(np.tile(YELLOW, (N, N, 1)), ALL)
    assert close(light, YELLOW) and close(dark, BLACK, 20)
    light, dark = kitcolours.kit_pair(np.tile(NAVY, (N, N, 1)), ALL)
    assert close(light, WHITE, 10) and close(dark, NAVY)


def test_kit_pair_of_an_empty_mask():
    assert kitcolours.kit_pair(np.zeros((N, N, 3)), np.zeros((N, N), bool)) == (None, None)


# ---- the pair from a shirt with its sponsor on (FM images): only colours in wide areas


def test_wide_pair_of_wide_stripes():
    light, dark = kitcolours.wide_pair(stripes(), ALL)
    assert close(light, YELLOW) and close(dark, NAVY)


def test_wide_pair_leaves_thin_lines_out():
    img = np.tile(WHITE, (N, N, 1))
    for x in range(10, N, 12):  # a sixth of the shirt, in lines of 2 pixels
        img[:, x : x + 2] = RED
    light, dark = kitcolours.wide_pair(img, ALL)
    assert close(light, WHITE) and close(dark, WHITE)


def test_wide_pair_leaves_a_small_block_out():
    img = np.tile(WHITE, (N, N, 1))
    img[80:100, 60:140] = RED  # 4%: a box
    light, dark = kitcolours.wide_pair(img, ALL)
    assert close(light, WHITE) and close(dark, WHITE)


def test_wide_pair_leaves_a_shade_between_two_colours_out():
    img = np.tile(WHITE, (N, N, 1)).astype(float)
    img[:, 150:] += np.linspace(0, 1, N - 150)[:, None] * (np.array(RED) - WHITE)  # a gradient to red
    light, dark = kitcolours.wide_pair(img, ALL)
    assert close(light, WHITE) and close(dark, WHITE)


def test_wide_pair_of_a_shirt_all_in_thin_lines_is_its_most_common_colour():
    img = np.tile(WHITE, (N, N, 1))
    img[:, ::3] = RED
    light, dark = kitcolours.wide_pair(img, ALL)
    assert close(light, WHITE) and close(dark, WHITE)


def test_wide_pair_of_an_empty_mask():
    assert kitcolours.wide_pair(np.zeros((N, N, 3)), np.zeros((N, N), bool)) == (None, None)


def test_palette_most_common_first_and_only_real_colours():
    img = np.zeros((N, N, 3))
    img[:] = NAVY
    img[:, 120:180] = YELLOW  # 30%
    img[:, 180:196] = RED  # 8%
    img[:, 196:] = WHITE  # 2%: too little to be one of the kit's colours
    got = kitcolours.palette(img, ALL)
    assert len(got) == 3 and all(close(c, e) for c, e in zip(got, (NAVY, YELLOW, RED)))
    assert len(kitcolours.palette(img, ALL, n=2)) == 2
    assert kitcolours.palette(img, np.zeros((N, N), bool)) == []


def test_match_tones_pairs_each_front_colour_with_its_back_tone():
    light_navy, dark_yellow, green = np.array((55, 65, 110.0)), np.array((215, 185, 30.0)), np.array((20, 160, 60.0))
    pairs = kitcolours.match_tones([NAVY, YELLOW, RED], [dark_yellow, light_navy, green, RED + 1])
    assert [(close(f, NAVY), close(b, light_navy)) for f, b in pairs[:1]] == [(True, True)]
    assert len(pairs) == 2 and close(pairs[1][0], YELLOW) and close(pairs[1][1], dark_yellow)  # red: the same tone
    assert kitcolours.match_tones([NAVY], [WHITE]) == []  # no back colour near it
    assert kitcolours.match_tones([NAVY, NAVY + 2], [light_navy]) == [(NAVY, light_navy)]  # each back colour once


def test_shift_tone_moves_only_the_texels_of_that_colour_in_the_mask():
    img = np.zeros((N, N, 3))
    img[:] = NAVY
    img[:, :20] = NAVY + 6  # a fold, a shade of navy: moved too, keeping its difference
    img[:, 100:] = YELLOW
    mask = np.zeros((N, N), bool)
    mask[:, :150] = True
    out = kitcolours.shift_tone(img, mask, NAVY, NAVY + (10, -10, 20))
    assert close(out[0, 50], NAVY + (10, -10, 20)) and close(out[0, 10], NAVY + (16, -4, 26))
    assert close(out[0, 120], YELLOW) and close(out[0, 199], YELLOW)  # another colour; outside the mask
    assert close(img[0, 50], NAVY)  # the texture given is not changed
    assert kitcolours.shift_tone(img, mask, NAVY, np.array((0, 0, 0.0)))[0, 50].min() == 0  # kept in 0..255


def test_side_colours_only_the_ones_that_cover_enough_of_the_side():
    img = np.zeros((N, N, 3))
    img[:] = NAVY
    img[:, 150:] = YELLOW  # 25%
    img[:, 194:] = RED  # 3%: a few texels of the other side, where the sides meet
    got = kitcolours.side_colours(img, ALL)
    assert len(got) == 2 and close(got[0], NAVY) and close(got[1], YELLOW)
    assert kitcolours.side_colours(img, np.zeros((N, N), bool)) == []


def test_cells_are_those_of_numpy_unique():
    rng = np.random.default_rng(7)
    for low, high, n in (((0, -16, -16), (13, 16, 16), 5000), ((3, -2, 5), (4, 1, 6), 40), ((0, 0, 0), (1, 1, 1), 1)):
        q = rng.integers(low, high, (n, 3))
        keys, inverse, counts = np.unique(q, axis=0, return_inverse=True, return_counts=True)
        got = kitcolours._cells(q)
        assert np.array_equal(got[0], keys) and np.array_equal(got[2], counts)
        assert np.array_equal(got[1], inverse.ravel())


# ---- the plain sleeves (user rule 15/12: the colour they have on the photo)


def sleeves_of(colour, main=WHITE, colours=(WHITE, NAVY), seen=ALL):
    tex = np.tile(np.asarray(colour, float), (N, N, 1)) if np.ndim(colour) == 1 else colour
    return kitcolours.sleeve_colour(tex, seen, ALL, main, colours)


def test_sleeves_take_their_colour_on_the_photo():
    assert close(sleeves_of(RED), RED, 1)  # a colour the torso does not have
    assert (sleeves_of(NAVY - 8) == NAVY).all()  # the shirt's navy, a little in shade


def test_sleeves_in_the_shade_of_the_main_colour_take_it():
    assert (sleeves_of((225, 225, 225)) == WHITE).all()


def test_striped_sleeves_take_the_main_colour():
    assert (sleeves_of(stripes(NAVY, WHITE)) == WHITE).all()


def test_sleeves_hardly_seen_take_the_main_colour():
    few = np.zeros((N, N), bool)
    assert (sleeves_of(RED, seen=few) == WHITE).all()
    few[:4] = True
    assert (sleeves_of(RED, seen=few) == WHITE).all()
