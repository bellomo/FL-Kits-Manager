import numpy as np
import pytest
from PIL import Image

from flkm.fantasy import logofiles, paint, shops
from flkm.fantasy.tables import table

EVERY = sorted({form for forms in table("brands")["town_shops"].values() for form in forms})


def test_every_shop_says_its_trade_and_every_trade_has_a_drawing():
    trades = table("brands")["shop_trades"]
    assert set(trades) == set(shops.ICONS)
    words = {w: t for t, says in trades.items() for w in says.split()}
    for form in EVERY:
        kind, town = shops._parts(form.format("San José"))
        assert town == "San José" and kind == form.replace("{}", "").strip()
        assert shops.trade(form.format("San José")) == words[kind.split()[0]]
    assert shops.trade("Anything") == "market"


@pytest.mark.parametrize("what", sorted(shops.ICONS))
def test_a_drawing_is_in_the_middle_of_its_square(what):
    ink = np.asarray(shops._icon(what)) > 128
    ys, xs = np.nonzero(ink)
    assert 0.05 < ink.mean() < 0.8 and max(np.ptp(xs), np.ptp(ys)) > 0.75 * shops.SIDE


def test_the_logos_are_all_usable_and_of_every_kind(tmp_path, monkeypatch):
    for layout in shops.LAYOUTS:
        monkeypatch.setattr(shops, "LAYOUTS", {layout: 1})
        for town in ("Čačak", "Bridgetown"):
            name = shops.add(tmp_path / layout, f"Hotel {town}")
            assert logofiles.usable(tmp_path / layout, name)


def test_no_logo_is_too_long_to_be_read(tmp_path):
    for town in ("Andorra la Vella", "Konstantinovka", "Suva"):
        for form in EVERY:
            im = shops.draw(form.format(town))
            assert im.width <= shops.LONGEST * im.height


def test_an_invented_logo_never_gives_way_to_letters():
    assert not paint._too_thin({"logo": "shop_cafe_suva", "name": "Café Suva"}, None)


def test_a_shop_has_always_the_same_logo_drawn_once(tmp_path):
    assert shops.draw("Café Suva").tobytes() == shops.draw("Café Suva").tobytes() != shops.draw("Café Nuku").tobytes()
    name = shops.add(tmp_path, "Café Suva")
    file = tmp_path / "mono" / f"{name}.png"
    Image.new("RGBA", (5, 5)).save(file)
    assert shops.add(tmp_path, "Café Suva") == name == "shop_cafe_suva"
    with Image.open(file) as im:
        assert im.size == (5, 5)
