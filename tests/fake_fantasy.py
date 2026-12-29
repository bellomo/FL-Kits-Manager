"""A fake game for the `fantasy` command: three teams in map.txt with their crests, one with generic kits only, one
with a real home shirt and a generic third, one without a folder."""

import json

import numpy as np
from fake_real import NAVY, WHITE, font, plain, shirt, team
from PIL import Image, ImageDraw
from test_catalog import make_game

from flkm.fantasy import fontstore

MAP = (
    '101, "gen"   # FL26 Mod Studio: First League/1 made\r\n'
    '102, "real"   # FL26 Mod Studio: First League/2\r\n'
    '103, "nowhere"   # FL26 Mod Studio: First League/3\r\n'
)
TEAMS = [(101, "Rudar Test", "RUD", 9), (102, "Real Test", "REA", 9), (103, "Ghost", "GHO", 9)]


def make(game, monkeypatch, size=(256, 256)):
    league = [(251, "FL_363_LEAGUE", 77)]
    entries = [(t[0], 251) for t in TEAMS]
    make_game(game, TEAMS, MAP, league, entries, [(9, "SERBIA", 2, 2)], [("First League", "First League", "", 251)])
    kits = game / "SiderAddons" / "content" / "kits"
    small = plain(NAVY).resize(size)
    gen = team(kits / "gen", 101, p1=small, p2=plain(WHITE).resize(size), g1=small)
    home = shirt(plain(NAVY))  # with a print on its shorts: a large file, as real ones are
    print_ = np.random.default_rng(0).integers(0, 255, (400, 400, 3), np.uint8)
    home.paste(Image.fromarray(print_), (1620, 1250))
    team(kits / "real", 102, p1=home, p3=plain(WHITE).resize(size))
    (kits / "real" / "order.ini").write_text("p1\np3\n")
    crest = Image.new("RGBA", (512, 512))
    ImageDraw.Draw(crest).ellipse((50, 30, 460, 480), fill=(200, 30, 40, 255))
    flag = game / "SiderAddons" / "livecpk" / "_World" / "common" / "render" / "symbol" / "flag"
    flag.mkdir(parents=True)
    for t in (101, 102):
        crest.save(flag / f"e_{t:06d}_r_ll.png")
    (game / "Data").mkdir(exist_ok=True)
    fonts = {}
    for n, third in ((fontstore.PLAIN, False), ("Third", True)):
        d = team(kits / n, 900 + third, p1=small)
        (d / "p1" / f"u{900 + third}p1_back.ftex").write_bytes(font(size=(2048, 256)))
        fonts[n] = {"file": f"{n}/p1/u{900 + third}p1_back.ftex", "maker": "", "third": third}
    monkeypatch.setattr(fontstore, "table", lambda name: fonts)
    return gen


def logos(data):
    """two logos already in the data folder: the makers' and the sponsors' pictures need no web"""
    for kind in ("mono", "color"):
        (data / "logos" / kind).mkdir(parents=True, exist_ok=True)
        im = Image.new("RGBA", (400, 200))
        ImageDraw.Draw(im).polygon([(0, 199), (228, 0), (399, 199)], fill="white")
        im.save(data / "logos" / kind / "puma.png")


def painted(data, kind="fantasy", country="Serbia", team_id=101, slots=("p1", "p2", "p3", "g1"), **more):
    """a prepared and painted team, without painting it: small pictures"""
    folder = data / kind / country
    made = folder / "out" / str(team_id)
    made.mkdir(parents=True)
    for i, s in enumerate(slots):
        Image.fromarray(np.full((256, 256, 3), 40 * (i + 1), np.uint8)).save(made / f"{s}.png")
    (made / "kit.json").write_text(json.dumps({s: {"collar": 20} for s in slots}))
    row = {"id": team_id, "name": f"Team {team_id}", "league": "First League"} | more
    file = folder / "teams.json"
    rows = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else []
    file.write_text(json.dumps([*rows, row]), encoding="utf-8")
    return folder
