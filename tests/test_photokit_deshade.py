"""Folds and shadows taken out of a garment photo (pixel mapping of kits from photos): the palette, the side shadow,
the folds (L0 smoothing), the plain fabric zones refilled with their colour, and the map of the printed parts."""

import numpy as np

from flkm.photokit import deshade

H = W = 300


def folds(h=H, w=W, amp=0.35):
    """Smooth multiplicative light field with diagonal creases, 1 - amp .. 1."""
    y, x = np.mgrid[0:h, 0:w]
    f = 0.5 + 0.5 * np.sin((x + 0.6 * y) / 14.0)
    return 1 - amp * f


def to_srgb(lin):
    return np.clip(255 * np.clip(lin, 0, 1) ** (1 / 2.2), 0, 255).round().astype(np.uint8)


def to_lin(c):
    return (np.asarray(c, float) / 255) ** 2.2


def striped(colours=((200, 20, 30), (240, 240, 240)), period=40):
    a = np.zeros((H, W, 3))
    for i in range(W):
        a[:, i] = to_lin(colours[(i // period) % len(colours)])
    return a


def full_mask():
    m = np.zeros((H, W), bool)
    m[10:-10, 10:-10] = True
    return m


def test_palette_counts_colours():
    m = full_mask()
    two = to_srgb(striped() * folds()[..., None])
    three = to_srgb(striped(((200, 20, 30), (240, 240, 240), (20, 40, 160))) * folds()[..., None])
    assert len(deshade.palette(two, m)) == 2
    assert len(deshade.palette(three, m)) == 3


def test_deshade_removes_folds():
    m = full_mask()
    flat = striped()
    photo = to_srgb(flat * folds()[..., None])
    out = deshade.deshade(photo, m)
    alb = out["albedo"].astype(float)
    inner = np.zeros_like(m)
    inner[30:-30, 30:-30] = True
    # away from stripe edges the colour must come back close to the flat one
    edge = np.zeros_like(m)
    for i in range(0, W, 40):
        edge[:, max(0, i - 4) : i + 4] = True
    sel = inner & ~edge
    d0 = lstar(photo) - lstar(to_srgb(flat))
    d1 = lstar(alb.astype(np.uint8)) - lstar(to_srgb(flat))
    e0 = np.abs(d0 - np.median(d0[sel]))[sel].mean()
    e1 = np.abs(d1 - np.median(d1[sel]))[sel].mean()
    assert e1 < 0.6 * e0


def test_deshade_keeps_logo_colour_and_marks_print():
    m = full_mask()
    flat = striped()
    flat[130:170, 130:170] = to_lin((250, 200, 0))  # small yellow logo, not a palette colour
    photo = to_srgb(flat * folds(amp=0.2)[..., None])
    out = deshade.deshade(photo, m)
    logo = out["albedo"][140:160, 140:160].astype(float).mean((0, 1))
    assert logo[0] > 200 and logo[1] > 150 and logo[2] < 80
    pm = out["print"]
    assert pm[140:160, 140:160].mean() > 0.6
    assert pm[40:100, 40:100].mean() < 0.25  # plain stripes are fabric, not print


def test_deshade_outside_mask_untouched():
    m = full_mask()
    photo = to_srgb(striped() * folds()[..., None])
    out = deshade.deshade(photo, m)
    assert (out["albedo"][~m] == photo[~m]).all()


def test_shading_is_one_where_no_folds():
    m = full_mask()
    photo = to_srgb(striped())
    out = deshade.deshade(photo, m)
    s = out["shading"][m]
    assert np.abs(np.median(s) - 1) < 0.08


def lstar(rgb):
    import cv2

    return cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[..., 0].astype(float) * 100 / 255


def fold_error(rgb, flat_lin, inner):
    """Lightness error against the flat truth (global offset removed), L* units."""
    d = lstar(rgb) - lstar(to_srgb(flat_lin))
    return float(np.abs(d - np.median(d[inner]))[inner].mean())


def inner_mask():
    m = np.zeros((H, W), bool)
    m[30:-30, 30:-30] = True
    return m


def fold_energy(rgb, mask):
    """Mid-frequency lightness variation inside the shirt (the folds), in L* units."""
    import cv2

    L = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32) * 100 / 255
    band = cv2.GaussianBlur(L, (0, 0), 2) - cv2.GaussianBlur(L, (0, 0), 25)
    inner = cv2.erode(mask.astype(np.uint8), np.ones((25, 25), np.uint8)) > 0
    return float(np.abs(band[inner]).mean())


def realistic(flat_lin, seed=3, sheen=0.0):
    """Folds with knit texture and noise (and optional additive sheen, as on dark fabric)."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W]
    light = 1 - 0.3 * (0.5 + 0.5 * np.sin((x + 0.5 * y) / 11.0)) * (0.5 + 0.5 * np.cos(y / 37.0))
    knit = 1 + 0.04 * np.sin(x * 2.1) * np.sin(y * 2.3)
    img = flat_lin * (light * knit)[..., None]
    if sheen:
        img = img + sheen * np.clip(np.sin((x + 0.5 * y) / 11.0), 0, 1)[..., None] ** 3
    img = img * (1 + rng.normal(0, 0.02, img.shape))
    return to_srgb(img)


def test_realistic_folds_reduced_on_plain_and_striped():
    m = full_mask()
    inner = inner_mask()
    for flat, k in ((striped(((250, 210, 0), (250, 210, 0))), 0.5), (striped(((250, 210, 0), (20, 30, 80))), 0.95)):
        photo = realistic(flat)
        out = deshade.deshade(photo, m)
        assert fold_error(out["albedo"], flat, inner) < k * fold_error(photo, flat, inner)


def test_realistic_folds_reduced_on_black_with_sheen():
    m = full_mask()
    flat = striped(((18, 18, 20), (18, 18, 20)))
    photo = realistic(flat, sheen=0.06)
    out = deshade.deshade(photo, m)
    inner = inner_mask()
    assert fold_error(out["albedo"], flat, inner) < 0.5 * fold_error(photo, flat, inner)


def test_sharp_tone_on_tone_design_survives():
    m = full_mask()
    flat = striped(((240, 240, 240), (240, 240, 240)))
    flat[60:240, 100:200] = to_lin((205, 205, 205))  # grey shape on white (tone on tone)
    photo = realistic(flat)
    out = deshade.deshade(photo, m)
    a = out["albedo"].astype(float)
    inside, outside = a[120:180, 130:170].mean(), a[120:180, 30:70].mean()
    assert outside - inside > 20  # the grey shape is still darker


# ---- zone flattening: uniform fabric zones are refilled with their own colour ----


def zone_spread(rgb, sel):
    """Lightness spread (L* MAD) inside a region."""
    L = lstar(rgb)[sel]
    return float(np.median(np.abs(L - np.median(L))))


def test_zones_make_plain_fabric_flat():
    m = full_mask()
    flat = striped(((250, 210, 0), (20, 30, 80)))
    out = deshade.deshade(realistic(flat), m)
    sel = inner_mask().copy()
    for i in range(0, W, 40):  # away from the stripe edges
        sel[:, max(0, i - 4) : i + 4] = False
    yellow = sel & (np.arange(W)[None, :] // 40 % 2 == 0)
    assert zone_spread(out["albedo"], yellow) < 1.0
    assert out["zones"][yellow].mean() > 0.9  # recognised as a uniform zone


def test_zones_keep_tone_on_tone_shape_and_its_edge():
    m = full_mask()
    flat = striped(((240, 240, 240), (240, 240, 240)))
    flat[60:240, 100:200] = to_lin((205, 205, 205))
    out = deshade.deshade(realistic(flat), m)
    L = lstar(out["albedo"])
    assert L[100:200, 40:80].mean() - L[100:200, 120:180].mean() > 7  # two zones, two colours
    assert zone_spread(out["albedo"], np.pad(np.ones((80, 60), bool), ((110, 110), (120, 120)))) < 1.0


def test_zones_keep_small_print_untouched():
    m = full_mask()
    flat = striped(((250, 210, 0), (250, 210, 0)))
    flat[140:150, 100:200:6] = to_lin((20, 20, 120))  # thin text-like marks
    out = deshade.deshade(realistic(flat), m)
    assert out["zones"][140:150, 100:200:6].mean() < 0.2  # the marks are not fabric
    assert lstar(out["albedo"])[140:150, 100:200:6].mean() < 45  # the marks are still dark


def test_zones_leave_busy_texture_alone():
    m = full_mask()
    rng = np.random.default_rng(5)
    tex = rng.uniform(0.15, 0.6, (H // 6, W // 6))
    flat = np.repeat(np.repeat(tex, 6, 0), 6, 1)[..., None] * np.array([1.0, 0.2, 0.2])
    out = deshade.deshade(realistic(flat), m)
    assert out["zones"][inner_mask()].mean() < 0.1
    assert zone_spread(out["albedo"], inner_mask()) > 3


def test_zones_keep_subtle_pattern_on_black():
    """GK-style tone-on-tone motif (a few L* units) on black fabric must not be wiped by the zone fill."""
    m = full_mask()
    flat = striped(((30, 30, 32), (30, 30, 32)))
    y, x = np.mgrid[0:H, 0:W]
    motif = ((x // 30 + y // 30) % 2 == 0) & (np.abs((x % 30) - (y % 30)) < 6)  # diagonal marks
    flat[motif] = to_lin((42, 42, 44))
    photo = realistic(flat, sheen=0.03)
    out = deshade.deshade(photo, m)
    inner = inner_mask()
    assert out["zones"][inner].mean() < 0.2  # structured: not refilled as plain fabric
    L, P = lstar(out["albedo"]), lstar(photo)
    # known limit: the dark-fabric fold step (lam_dark) still flattens part of the motif
    assert L[motif & inner].mean() - L[~motif & inner].mean() > 0.25 * (
        P[motif & inner].mean() - P[~motif & inner].mean()
    )


def test_zone_fill_keeps_low_contrast_logo_merged_into_the_zone():
    """Light letters on a light band (Torquay third): even when the cut merges them into the band, the fill
    replaces only pixels close to the zone colour."""
    m = full_mask()
    flat = striped(((120, 200, 225), (120, 200, 225)))
    y, x = np.mgrid[0:H, 0:W]
    letters = (y > 120) & (y < 180) & (x > 80) & (x < 220) & ((x // 7) % 3 == 0)  # thin light strokes
    flat[letters] = to_lin((200, 225, 235))
    out = deshade.deshade(realistic(flat), m)
    L = lstar(out["albedo"])
    assert L[letters].mean() - L[(y > 120) & (y < 180) & (x > 30) & (x < 70)].mean() > 6


def side_shadow(strength=0.35):
    """Light falling off towards one side (photo lit from the left), multiplicative, 1 .. 1 - strength."""
    x = np.arange(W)[None, :] / (W - 1)
    return np.repeat(1 - strength * x**1.5, H, 0)


def test_side_shadow_removed_on_plain_and_striped():
    m = full_mask()
    inner = inner_mask()
    for flat in (striped(((250, 210, 0), (250, 210, 0))), striped(((250, 210, 0), (20, 30, 80)), period=50)):
        photo = to_srgb(flat * (side_shadow() * folds(amp=0.15))[..., None])
        out = deshade.deshade(photo, m)
        d = lstar(out["albedo"]) - lstar(to_srgb(flat))
        X = np.arange(W)[None, :]
        for colour in np.unique(lstar(to_srgb(flat))[inner].round()):  # one fabric colour at a time
            same = inner & (lstar(to_srgb(flat)).round() == colour)
            left, right = d[same & (X < 90)], d[same & (X > 210)]
            if len(left) > 200 and len(right) > 200:
                assert abs(np.median(left) - np.median(right)) < 2.0


def test_side_shadow_removed_on_busy_texture():
    m = full_mask()
    rng = np.random.default_rng(5)
    tex = rng.uniform(0.15, 0.6, (H // 6, W // 6))
    flat = np.repeat(np.repeat(tex, 6, 0), 6, 1)[..., None] * np.array([1.0, 0.2, 0.2])
    photo = to_srgb(flat * side_shadow()[..., None])
    out = deshade.deshade(photo, m)
    d = lstar(out["albedo"]) - lstar(to_srgb(flat))
    inner = inner_mask()
    left = d[inner & (np.arange(W)[None, :] < 90)]
    right = d[inner & (np.arange(W)[None, :] > 210)]
    assert abs(np.median(left) - np.median(right)) < 2.5


def faint_text(base=(110, 190, 220), ink=(140, 210, 232)):
    """Low-contrast thin letters (strokes 3 px) on a band, like a tone-on-tone sponsor."""
    flat = striped((base, base))
    y, x = np.mgrid[0:H, 0:W]
    strokes = (y > 110) & (y < 190) & (x > 60) & (x < 240) & (((x // 3) % 4 == 0) | ((y // 3) % 9 == 0))
    flat[strokes] = to_lin(ink)
    return flat, strokes


def test_faint_thin_text_keeps_its_contrast():
    m = full_mask()
    flat, strokes = faint_text()
    photo = realistic(flat)
    out = deshade.deshade(photo, m)
    y, x = np.mgrid[0:H, 0:W]
    near = (y > 110) & (y < 190) & (x > 60) & (x < 240) & ~cv2_dilate(strokes)
    P, A = lstar(photo), lstar(out["albedo"])
    c_photo = P[strokes].mean() - P[near].mean()
    c_out = A[strokes].mean() - A[near].mean()
    assert c_out > 0.8 * c_photo


def cv2_dilate(m, k=3):
    import cv2

    return cv2.dilate(m.astype(np.uint8), np.ones((k, k), np.uint8)) > 0


# ---- edge cases ----


def test_a_photo_without_a_garment_is_left_as_it_is():
    photo = to_srgb(striped())
    out = deshade.deshade(photo, np.zeros((H, W), bool))
    assert (out["albedo"] == photo).all() and (out["shading"] == 1).all()
    assert not out["print"].any() and not out["zones"].any() and len(out["palette"]) == 0


def test_palette_of_a_small_garment_and_of_one_colour():
    m = np.zeros((H, W), bool)
    m[100:110, 100:110] = True  # 100 pixels, fewer than the sample
    assert len(deshade.palette(to_srgb(striped(((200, 20, 30), (200, 20, 30)))), m)) == 1


def test_no_shadow_from_too_few_pixels_or_no_palette():
    photo = to_srgb(striped())
    tiny = np.zeros((H, W), bool)
    tiny[5:10, 5:10] = True
    pal = deshade.palette(photo, full_mask())
    assert not deshade.shadow_field(photo, tiny, pal).any()
    assert not deshade.shadow_field(photo, full_mask(), pal[:0]).any()


def test_no_shadow_from_a_photo_that_is_all_edges():
    y, x = np.mgrid[0:H, 0:W]
    checks = np.where(((y // 2) % 2 == 0)[..., None], 250, 0).astype(np.uint8).repeat(3, -1)  # 2 px lines
    pal = deshade.palette(checks, full_mask())
    assert not deshade.shadow_field(checks, full_mask(), pal).any()


def test_no_shadow_when_no_pixel_has_a_palette_colour():
    photo = to_srgb(striped(((200, 20, 30), (200, 20, 30))))
    green = deshade.palette(to_srgb(striped(((20, 200, 30), (20, 200, 30)))), full_mask())
    assert not deshade.shadow_field(photo, full_mask(), green).any()


def test_shadow_of_a_garment_without_a_middle():
    """two narrow strips far apart (nothing in the middle columns taken as torso): the field is centred on its
    median"""
    m = np.zeros((H, W), bool)
    m[20:280, 10:14] = m[20:280, 286:290] = True
    photo = to_srgb(striped(((200, 20, 30), (200, 20, 30))) * side_shadow()[..., None])
    field = deshade.shadow_field(photo, m, deshade.palette(photo, m))
    assert abs(float(np.median(field[m]))) < 1e-3 and not field[~m].any()
