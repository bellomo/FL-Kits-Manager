import numpy as np
from PIL import Image, ImageDraw

from flkm.fantasy.colour import hexrgb
from flkm.fantasy.readable import readable

RED, GREEN, BLUE = hexrgb("#c01020"), hexrgb("#20a040"), hexrgb("#1030b0")
SKIN, JUMPER, DARK = (225, 210, 180, 255), (200, 60, 50, 255), (30, 30, 35, 255)


def drawing(size=(400, 300)):
    im = Image.new("RGBA", size)
    return im, ImageDraw.Draw(im)


def on(im, cloth):
    """(the mark for that cloth or None, how far its picture moved: a line round it makes it larger)"""
    a = readable(np.asarray(im, np.float32), np.array(cloth, float))
    return a, 0 if a is None else (a.shape[0] - im.height) // 2


def word(d, colours, y=40, h=60, x=20):
    for i, c in enumerate(colours):
        d.rectangle((x + i * 50, y, x + i * 50 + 34, y + h), fill=c)


def figure():
    """a man: face, red jumper, dark lines"""
    im, d = drawing()
    d.rectangle((100, 150, 300, 280), fill=JUMPER, outline=DARK, width=4)
    d.ellipse((150, 40, 250, 170), fill=SKIN, outline=DARK, width=4)
    return im


def test_a_picture_keeps_its_colours_on_every_cloth():
    for cloth in (RED, GREEN, BLUE, (250, 250, 250), (15, 15, 20)):
        a, q = on(figure(), cloth)
        a, q = (np.asarray(figure()), 0) if a is None else (a, q)
        assert (
            tuple(a[100 + q, 200 + q, :3].round()) == SKIN[:3] and tuple(a[250 + q, 200 + q, :3].round()) == JUMPER[:3]
        )


def test_a_line_goes_round_a_picture_the_cloth_would_swallow():
    a, q = on(figure(), RED)
    assert q > 0 and a[220 + q, 97 + q, :3].min() > 230 and a[220 + q, 97 + q, 3] > 200  # white, just outside it
    assert a[20 + q, 20 + q, 3] == 0  # and nothing away from it


def test_the_line_is_dark_on_light_cloth():
    im, d = drawing()
    d.rectangle((100, 100, 300, 200), fill=(250, 250, 250, 255))
    d.rectangle((140, 130, 260, 170), fill=(20, 60, 200, 255))
    a, q = on(im, (240, 240, 235))
    assert a[150 + q, 97 + q, :3].max() < 60 and a[110 + q, 200 + q, :3].min() > 240


def test_a_picture_that_stands_out_is_left_alone():
    im, d = drawing()
    d.rectangle((100, 100, 300, 200), fill=(250, 250, 250, 255))
    d.rectangle((140, 130, 260, 170), fill=(20, 60, 200, 255))
    assert on(im, (15, 15, 20))[0] is None


def test_the_letters_of_a_word_change_all_together():
    im, d = drawing()
    shades = [(60, 90, 200, 255), (20, 40, 150, 255)]  # the cut left them a little different
    word(d, [shades[i % 2] for i in range(6)])
    a, q = on(im, BLUE)
    seen = a[a[..., 3] > 200][:, :3]
    assert q == 0 and (seen.min(1) > 230).all()


def test_a_word_that_reads_keeps_its_colour():
    im, d = drawing()
    word(d, [(250, 250, 250, 255)] * 5 + [(170, 170, 175, 255)])
    assert on(im, BLUE)[0] is None


def test_a_word_of_two_colours_changes_only_where_it_is_lost():
    im, d = drawing()
    word(d, [(250, 210, 20, 255)] * 3 + [(20, 50, 170, 255)] * 3)
    a, _ = on(im, BLUE)
    assert tuple(a[70, 30, :3]) == (250, 210, 20) and a[70, 300, :3].min() > 230


def test_a_letter_with_bits_of_another_colour_goes_with_its_word():
    im, d = drawing()
    word(d, [(20, 50, 170, 255)] * 6)
    d.rectangle((70, 40, 104, 51), fill=(250, 210, 20, 255))
    a, q = on(im, BLUE)
    assert q == 0 and a[45, 80, :3].min() > 230 and a[90, 80, :3].min() > 230


def test_a_picture_beside_a_word_is_no_letter_of_it():
    im, d = drawing()
    word(d, [(200, 30, 40, 255)] + [(20, 50, 170, 255)] * 5)
    d.rectangle((20, 40, 54, 70), fill=(250, 210, 20, 255))
    a, q = on(im, BLUE)
    assert tuple(a[50 + q, 30 + q, :3].round()) == (250, 210, 20)
    assert tuple(a[90 + q, 30 + q, :3].round()) == (200, 30, 40)
    assert a[70 + q, 90 + q, :3].min() > 230


def test_a_lost_letter_takes_the_colour_of_its_word():
    im, d = drawing()
    word(d, [(170, 40, 150, 255)] + [(20, 20, 25, 255)] * 5)  # white would read too, on this cloth
    word(d, [(250, 250, 250, 255)] * 6, y=180)
    a, _ = on(im, (230, 60, 130))
    assert tuple(a[70, 30, :3]) == (20, 20, 25)


def test_swallowed_letters_are_dark_beside_white_ones_only_if_white_does_not_read():
    im, d = drawing()
    word(d, [(250, 250, 250, 255)] * 6)
    word(d, [(160, 200, 160, 255)] * 6, y=180)
    a, _ = on(im, (140, 190, 140))
    assert a[210, 30, :3].max() < 60
    b, _ = on(im, (60, 170, 80))
    assert b is None or b[210, 30, :3].min() > 150


def plate(colour):
    """a disc whose letters are cut out of it: the cloth shows through"""
    im, d = drawing()
    d.ellipse((60, 20, 340, 280), fill=colour)
    word(d, [(0, 0, 0, 0)] * 4, y=120, x=110)
    return im


def test_a_plate_with_cut_out_letters_keeps_its_colour_and_gets_a_line():
    a, q = on(plate((180, 40, 50, 255)), RED)
    assert tuple(a[50 + q, 200 + q, :3].round()) == (180, 40, 50)
    assert a[150 + q, 57 + q, :3].min() > 230  # round it
    assert a[150 + q, 125 + q, 3] == 0  # the letters stay open


def test_letters_on_a_plate_are_not_judged_against_the_cloth():
    im = plate((250, 210, 20, 255))
    ImageDraw.Draw(im).rectangle((117, 135, 137, 165), fill=(20, 50, 170, 255))  # blue, alone in a hole
    assert on(im, BLUE)[0] is None


def test_the_letters_of_an_outlined_word_get_the_line_together():
    im, d = drawing()
    for i in range(6):
        edge = (20, 50, 170, 255) if i else (250, 250, 250, 255)  # the first one alone would read
        d.rectangle((20 + i * 60, 40, 64 + i * 60, 140), fill=edge)
        d.rectangle((30 + i * 60, 50, 54 + i * 60, 130), fill=(250, 210, 20, 255) if i else (200, 20, 30, 255))
    a, q = on(im, BLUE)
    assert a[90 + q, 17 + q, 3] > 200 and a[90 + q, 77 + q, :3].min() > 230


def test_a_speck_without_a_solid_pixel_does_no_harm():
    im, d = drawing()
    word(d, [(250, 250, 250, 255)] * 5)
    d.rectangle((300, 250, 303, 253), fill=(250, 250, 250, 120))
    assert on(im, BLUE)[0] is None
