import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

from flkm.fantasy import FantasyError, logofiles


def word(ground=(255, 255, 255, 255), size=(600, 200)):
    im = Image.new("RGBA", size, ground)
    d = ImageDraw.Draw(im)
    for x in range(50, size[0] - 60, 90):
        d.rectangle((x, 40, x + 50, size[1] - 40), fill=(20, 40, 160, 255))
        d.rectangle((x + 18, 70, x + 32, size[1] - 70), fill=(255, 255, 255, 255))  # white inside the letters
    return im


def opened(folder, kind):
    with Image.open(folder / kind / "x.png") as im:
        return np.asarray(im)


def test_the_white_round_a_logo_goes_and_the_white_in_it_stays(tmp_path):
    data = io.BytesIO()
    word().save(data, "PNG")
    assert logofiles.prepare(data.getvalue(), tmp_path, "x") == "x"
    colour, mono = opened(tmp_path, "color"), opened(tmp_path, "mono")
    assert colour.shape == (121, 501, 4)
    assert colour[60, 25].tolist() == [255, 255, 255, 255] and colour[60, 70, 3] == 0
    assert mono[5, 5].tolist() == [255, 255, 255, 255] and mono[60, 25, 3] == 0


def test_all_the_white_goes_when_asked(tmp_path):
    logofiles.prepare(word(), tmp_path, "x", on_white=True)
    assert opened(tmp_path, "color")[60, 25, 3] == 0


def test_a_part_of_a_picture(tmp_path):
    file = tmp_path / "a.png"
    word((0, 0, 0, 0)).save(file)
    logofiles.prepare(file, tmp_path, "x", box=(0, 0, 25, 100))
    assert opened(tmp_path, "color").shape[1] < 120


def test_a_dark_ground_is_part_of_the_logo(tmp_path):
    logofiles.prepare(word((30, 30, 30, 255)), tmp_path, "x")
    assert opened(tmp_path, "color")[0, 0].tolist() == [30, 30, 30, 255]


def test_what_can_be_used(tmp_path):
    logofiles.prepare(word(), tmp_path, "x")
    assert logofiles.usable(tmp_path, "x") and logofiles.mode(tmp_path, "x") == "mono"
    noise = np.random.default_rng(0).integers(0, 255, (300, 300, 4), np.uint8)
    noise[..., 3] = 255
    logofiles.prepare(Image.fromarray(noise, "RGBA"), tmp_path, "x")
    assert not logofiles.usable(tmp_path, "x")  # a photo


def test_a_photograph_without_its_sky_is_no_logo():
    noise = np.random.default_rng(0).integers(100, 125, (300, 300, 4), np.uint8)
    noise[..., 3] = 255
    noise[:90, :, 3] = 0
    assert logofiles._photo(Image.fromarray(noise, "RGBA"))
    noise[..., :3] = 100  # the same shape in one ink
    assert not logofiles._photo(Image.fromarray(noise, "RGBA"))
    assert not logofiles._photo(Image.new("RGBA", (3, 3), "red"))  # nothing left inside


@pytest.mark.parametrize("size", [(30, 200), (100, 100), (900, 90)])
def test_too_small_or_too_long(tmp_path, size):
    logofiles.prepare(Image.new("RGBA", size, (200, 0, 0, 255)), tmp_path, "x")
    assert not logofiles.usable(tmp_path, "x")


def test_a_ground_not_quite_white_leaves_no_box(tmp_path):
    """the grey of a scan and the specks of a JPEG would be a pale rectangle on the shirt"""
    im = word((240, 243, 241, 255))
    im.putpixel((300, 10), (236, 239, 238, 255))
    logofiles.prepare(im, tmp_path, "x")
    mono = opened(tmp_path, "mono")
    assert mono.shape == (121, 501, 4) and mono[60, 70, 3] == 0 and mono[5, 5, 3] == 255


def test_a_pale_colour_that_is_no_ground_stays(tmp_path):
    im = Image.new("RGBA", (600, 200), (225, 225, 225, 255))
    logofiles.prepare(im, tmp_path, "x")
    assert opened(tmp_path, "mono")[0, 0, 3] > 100
    clear = Image.new("RGBA", (600, 200), (0, 0, 0, 0))
    ImageDraw.Draw(clear).rectangle((10, 10, 590, 190), fill=(240, 240, 240, 255))
    logofiles.prepare(clear, tmp_path, "x")
    assert opened(tmp_path, "mono")[5, 5, 3] == 63


def test_a_logo_whose_name_is_lost_in_one_colour(tmp_path, monkeypatch):
    table = {"in_colour": {"x": "a disc, its name in another colour"}}
    monkeypatch.setattr(logofiles, "table", {"corrections": table}.get)
    logofiles.prepare(word(), tmp_path, "x")
    logofiles.prepare(word(), tmp_path, "y")
    assert (logofiles.mode(tmp_path, "x"), logofiles.mode(tmp_path, "y")) == ("color", "mono")


def test_a_solid_badge_keeps_its_colours(tmp_path):
    im = word()
    ImageDraw.Draw(im).ellipse((10, 5, 590, 195), fill=(200, 30, 30, 255))
    logofiles.prepare(im, tmp_path, "x")
    assert logofiles.mode(tmp_path, "x") == "color"


def test_only_the_white_that_touches_a_corner_is_the_ground():
    im = Image.new("RGB", (40, 30), "white")
    d = ImageDraw.Draw(im)
    d.rectangle((10, 8, 30, 20), fill="navy")
    d.rectangle((15, 12, 25, 16), fill="white")  # inside the letter
    d.rectangle((0, 25, 5, 29), fill=(235, 240, 245))  # a corner a little off white
    d.rectangle((36, 0, 39, 4), fill="red")  # a corner of a colour
    ground = logofiles._ground(im)
    assert ground[0, 0] and ground[29, 0] and ground[29, 39] and ground[2, 20]
    assert not ground[14, 20] and not ground[10, 12] and not ground[2, 38]


def test_a_corner_left_out_of_a_part(tmp_path):
    logofiles.prepare(word(), tmp_path, "whole")
    logofiles.prepare(word(), tmp_path, "x", without=[(0, 0, 25, 100)])
    with Image.open(tmp_path / "mono" / "whole.png") as im:
        assert opened(tmp_path, "mono").shape[1] < im.width - 90


def test_a_white_mark_with_an_outline_round_it(tmp_path):
    im = Image.new("RGBA", (200, 200))
    d = ImageDraw.Draw(im)
    d.rectangle((20, 20, 180, 180), fill=(0, 0, 0, 255))
    d.rectangle((60, 60, 140, 140), fill=(255, 255, 255, 255))
    logofiles.prepare(im, tmp_path, "x", inside=True)
    assert opened(tmp_path, "mono").shape == (81, 81, 4) and opened(tmp_path, "mono")[40, 40, 3] == 255


def test_a_flag_keeps_its_white(tmp_path):
    flag = Image.new("RGBA", (300, 200), "white")
    flag.paste((200, 20, 30, 255), (0, 100, 300, 200))
    logofiles.prepare(flag, tmp_path, "x", whole=True)
    assert opened(tmp_path, "color").shape == (200, 300, 4) and opened(tmp_path, "color")[..., 3].min() == 255


def two_colours():
    """a word beside a red disc with a yellow ring in it"""
    im = word(size=(600, 200))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 400, 200), fill=(255, 255, 255, 255))
    d.ellipse((60, 10, 240, 190), fill=(200, 20, 30, 255))
    d.ellipse((105, 55, 195, 145), fill=(250, 230, 40, 255))
    d.ellipse((130, 80, 170, 120), fill=(200, 20, 30, 255))
    d.point((150, 30), fill=(250, 230, 40, 255))
    return im


def test_a_drawing_in_a_badge_is_cut_out_of_its_shape(tmp_path):
    logofiles.prepare(two_colours(), tmp_path, "x")
    mono = opened(tmp_path, "mono")[..., 3]
    y, x = mono.shape[0] // 2, 90
    assert (
        mono[y, x] > 250 and mono[y, x - 32] < 5 and mono[y, x - 65] > 250
    )  # the hole of the ring, the ring, the disc
    assert (mono[:, 350:] > 250).any() and logofiles.mode(tmp_path, "x") == "mono"


# ---------------------------------------------------------------- the user's own


def drawn(file, *marks, ground=(0, 0, 0, 0)):
    im = Image.new("RGBA", (600, 300), ground)
    for ink, box in marks:
        ImageDraw.Draw(im).rectangle(box, fill=ink)
    im.save(file)
    return file


def cover(folder, name, kind="mono"):
    with Image.open(folder / kind / f"{name}.png") as im:
        return np.asarray(im.getchannel("A")).mean() / 255, im.size


WHITE, RED = (255, 255, 255, 255), (200, 0, 0, 255)


def test_white_letters_made_for_dark_cloth_are_in_the_shape(tmp_path):
    name = logofiles.own(tmp_path, drawn(tmp_path / "a.png", (WHITE, (50, 50, 249, 149))))
    assert cover(tmp_path, name) == (1.0, (200, 100))  # white only: nothing was left of it
    beside = drawn(tmp_path / "b.png", (RED, (0, 0, 99, 99)), (WHITE, (200, 0, 399, 99)))
    assert cover(tmp_path, logofiles.own(tmp_path, beside))[1] == (400, 100)
    badge = drawn(tmp_path / "c.png", (RED, (0, 0, 299, 199)), (WHITE, (100, 50, 199, 149)))
    assert cover(tmp_path, logofiles.own(tmp_path, badge))[0] < 0.9  # held by the badge: cut out of it


def test_a_logo_of_the_users_is_prepared_once(tmp_path, monkeypatch):
    file = drawn(tmp_path / "My Logo.png", (RED, (0, 0, 20, 10)))
    name = logofiles.own(tmp_path, file)
    assert name.startswith("my_my_logo_") and cover(tmp_path, name)[1] == (21, 11)  # of any size
    monkeypatch.setattr(logofiles, "prepare", None)
    assert logofiles.own(tmp_path, file) == name


def test_a_users_file_that_is_no_logo(tmp_path):
    for file, why in ((tmp_path / "no.png", "not a picture"), (tmp_path / "gone.png", "No such file")):
        if "not" in why:
            file.write_bytes(b"x")
        with pytest.raises(FantasyError, match=f"{file.name} cannot be used as a logo: .*{why}"):
            logofiles.own(tmp_path, file)
    for ground in ((0, 0, 0, 0), WHITE):
        with pytest.raises(FantasyError, match="nothing in it"):
            logofiles.own(tmp_path, drawn(tmp_path / "empty.png", ground=ground))


@pytest.mark.parametrize("kind", ["CMYK", "I;16", "P", "LA", "1", "L"])
def test_every_kind_of_picture_is_read(tmp_path, kind):
    im = Image.new("RGB", (400, 200), "white")
    ImageDraw.Draw(im).rectangle((50, 50, 300, 120), fill="black")
    file = tmp_path / ("a.jpg" if kind == "CMYK" else "a.png")
    (im.convert("L").convert("I").convert(kind) if kind == "I;16" else im.convert(kind)).save(file)
    (w, h) = cover(tmp_path, logofiles.own(tmp_path, file))[1]
    assert abs(w - 251) < 12 and abs(h - 71) < 12
