import numpy as np
from PIL import Image, ImageDraw

from flkm.fantasy import crest
from flkm.fantasy.colour import BLACK, WHITE, lum

RED, BLUE, GOLD = (200, 20, 30), (20, 40, 160), np.array((220, 180, 60), np.float32)


def badge(*colours, size=200):
    """nested discs, from the rim in"""
    im = Image.new("RGBA", (size, size))
    for i, c in enumerate(colours):
        d = i * size // 2 // len(colours)
        ImageDraw.Draw(im).ellipse((d, d, size - 1 - d, size - 1 - d), fill=(*c, 255))
    return im


def cloth(*colours):
    a = np.zeros((40, 60, 3), np.float32)
    for i, c in enumerate(colours):
        a[:, i :: len(colours)] = c
    return a


def alphas(im):
    """the opacity at the rim, half way in and in the middle"""
    a = np.asarray(im)[100, :, 3]
    return [int(a[x]) for x in (12, 100)]


def test_light_ink_takes_the_crests_light_parts_and_the_cloth_shows_through_the_dark_ones():
    im = crest.printed(badge((255, 255, 255), BLUE), WHITE, dark=False)
    assert alphas(im) == [255, 0]
    assert (np.asarray(im)[..., :3][np.asarray(im)[..., 3] > 0] == WHITE.round()).all()


def test_dark_ink_takes_the_dark_parts():
    assert alphas(crest.printed(badge(BLUE, (255, 255, 255)), BLACK, dark=True)) == [255, 0]


def test_a_crest_that_would_lose_its_rim_gets_a_line_round_it():
    a = np.asarray(crest.printed(badge((255, 255, 255), BLUE), BLACK, dark=True))[100, :, 3]
    assert a[2] == 255 and a[20] == 0 and a[100] == 255


def test_two_colours_as_light_as_each_other_stay_apart():
    red, green = (200, 20, 30), (20, 110, 30)
    assert abs(lum(red) - lum(green)) < 12
    a = alphas(crest.printed(badge(red, green), WHITE, dark=False))
    assert sorted(a) == [0, 255]


def test_a_third_colour_is_in_between():
    a = np.asarray(crest.printed(badge((255, 255, 255), RED, (0, 0, 0)), WHITE, dark=False))[100, :, 3]
    assert a[12] == 255 and 60 < a[50] < 200 and a[100] == 0


def test_a_crest_of_one_colour_is_its_shape():
    im = np.asarray(crest.printed(badge(RED), GOLD, dark=False))
    assert im[100, 100].tolist() == [220, 180, 60, 255] and im[0, 0, 3] == 0


def test_a_crest_on_a_plate_loses_the_plate_but_not_the_same_colour_inside_it():
    plate = Image.new("RGBA", (260, 260), (255, 255, 255, 255))
    crest_ = badge(BLUE, (255, 255, 255))
    plate.paste(crest_, (30, 30), crest_)
    im = crest.printed(plate, WHITE, dark=False)
    assert im.size == (200, 200) and np.asarray(im)[100, 100, 3] == 255 and np.asarray(im)[2, 2, 3] == 0
    square = Image.new("RGBA", (200, 200), (*RED, 255))  # nothing but the plate: it is the crest
    assert np.asarray(crest.printed(square, WHITE, dark=False))[100, 100, 3] == 255


def test_only_a_white_plate_is_paper():
    """white round the badge goes; a coloured square is the crest itself, and a cut badge stays as it is"""
    for ground, left in (((255, 255, 255), 0), (RED, 255)):
        plate = Image.new("RGBA", (300, 300))
        plate.paste((*ground, 255), (20, 20, 280, 280))
        inner = badge(BLUE, (255, 255, 255))
        plate.paste(inner, (50, 50), inner)
        im = crest.off_paper(plate)
        assert np.asarray(im)[2, 2, 3] == left and im.getpixel((im.width // 2, im.height // 2))[3] == 255
    cut = badge(BLUE, (255, 255, 255))
    assert crest.off_paper(cut).tobytes() == cut.crop(cut.getchannel("A").getbbox()).tobytes()


def test_two_shades_of_one_colour_are_one():
    assert alphas(crest.printed(badge(RED, (180, 30, 40)), WHITE, dark=False)) == [255, 255]


def test_the_tone_of_a_cloth_is_the_same_colour_lighter_or_darker():
    for c in ((12, 14, 20), (150, 30, 40), (240, 240, 238), (120, 190, 240)):
        c = np.array(c, np.float32)
        assert 85 < abs(lum(crest.tone(c)) - lum(c)) < 95


class Dice:
    def __init__(self, *values):
        self.values = list(values)

    def random(self):
        return self.values.pop(0)


def dress(slot, dice, here, ink="#dcb43c", shorts=(20, 20, 24)):
    return crest.dress(badge((255, 255, 255), BLUE), slot, Dice(*dice), here, cloth(shorts), ink)


def ink_of(im):
    a = np.asarray(im)
    return a[a[..., 3] > 0][0, :3].tolist()


def test_the_home_shirt_nearly_always_has_the_clubs_own_crest():
    chest, legs, kind = dress("p1", (0.1,), cloth(BLUE))
    assert kind == "own" and chest is legs and len(np.unique(np.asarray(chest)[..., 0])) == 3
    assert dress("p1", (0.01, 0.1), cloth(BLUE))[2] == "mark"


def test_the_other_kits_often_have_it_in_the_colour_of_the_marks():
    for slot in ("p2", "p3", "p4", "g1"):
        assert dress(slot, (0.9,), cloth(BLUE))[2] == "own"
        chest, legs, kind = dress(slot, (0.3, 0.1), cloth(BLUE))
        assert kind == "mark" and ink_of(chest) == ink_of(legs) == [220, 180, 60]


def test_tone_on_tone_on_the_shirt_and_on_the_shorts():
    chest, legs, kind = dress("p3", (0.3, 0.9), cloth(BLUE), shorts=(230, 230, 230))
    assert kind == "tone"
    assert ink_of(chest) == crest.tone(BLUE).round().astype(int).tolist()
    assert ink_of(legs) == crest.tone((230, 230, 230)).round().astype(int).tolist()


def test_a_white_shirt_never_gets_a_washed_out_grey_crest():
    chest, _, kind = dress("p2", (0.3, 0.9), cloth((245, 245, 243)), ink="#1c2c98")
    assert kind == "mark" and ink_of(chest) == [28, 44, 152]


def test_on_cloth_of_light_and_dark_the_crest_keeps_its_colours():
    assert dress("p3", (0.3, 0.1), cloth((255, 255, 255), BLUE))[2] == "own"


def test_marks_that_have_no_colour_or_do_not_read_there_leave_white_or_black():
    for ink in (None, "#1c2c98"):
        chest, legs, kind = dress("p2", (0.3, 0.1), cloth(BLUE), ink, shorts=(240, 240, 240))
        assert kind == "mark" and min(ink_of(chest)) > 230
        assert max(ink_of(legs)) < 30 or ink


def test_a_crest_the_cloth_swallows_wears_a_line():
    """a red crest on a red home shirt could not be seen"""
    red, white = cloth(RED), cloth((245, 245, 245))
    im, small, look = crest.dress(badge(RED), "p1", Dice(0.9), red, white, None)
    rim = np.asarray(im)[im.height // 2, 1]
    assert look == "own" and tuple(rim) == (255, 255, 255, 255) and small.size == (200, 200)
    assert np.asarray(im)[im.height // 2, im.width // 2, :3].tolist() == list(RED)
    seen, _, _ = crest.dress(badge(BLUE, RED), "p1", Dice(0.9), red, white, None)
    assert seen.size == (200, 200)  # its rim is seen: as it is


def test_a_crest_whose_rim_is_lost_wears_a_line_too():
    """a red lion with some white in it on a red shirt: only the white was seen"""
    red, white = cloth(RED), cloth((245, 245, 245))
    lost, _, _ = crest.dress(badge(RED, (255, 255, 255), (255, 255, 255)), "p1", Dice(0.9), red, white, None)
    assert lost.size == (212, 212)
    framed, _, _ = crest.dress(badge((255, 255, 255), RED, RED, RED, RED, RED), "p1", Dice(0.9), red, white, None)
    assert framed.size == (200, 200)
