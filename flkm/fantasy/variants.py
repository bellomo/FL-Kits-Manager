"""Ten looks for each design: as it was traced, and nine more. Real makers do the same with a pattern they own: larger
or smaller, stretched, aslant, thicker or thinner, fading towards the hem or the sides.

A look changes the cloth under the design (cloth.reshaped), so that a recipe or a print is drawn by its own code, only
narrower, higher or leaning; thickness and fading come after, on its mask. Which nine looks suit a design goes by its
family: hoops may bend but not lean much, a town's motif never leans, what is mirrored stays mirrored. Look 0 is always
the design as traced."""

from dataclasses import dataclass, replace

import numpy as np
from scipy import ndimage

from flkm.fantasy import cloth as C
from flkm.fantasy.drawn import HIGH, LEFT, LOW, RIGHT
from flkm.fantasy.masks import step
from flkm.fantasy.run import pick

COUNT = 10
MIDDLE = 1.29  # the height the changes start from: the sponsor's
FLAT = ("U", "V", "FX", "FY", "FAX", "X", "Y", "REL", "RAG_D")


@dataclass(frozen=True)
class Look:
    wide: float = 1  # sizes, across and up
    high: float = 1
    turn: float = 0  # degrees
    lean: float = 0  # metres aside for each metre up
    taper: float = 0  # wider above and narrower below, or the other way round
    bow: float = 0  # level lines bent into an arc
    move: float = 0  # metres up
    aside: float = 0  # metres across
    weight: float = 1  # how much of the cloth it covers, against the traced one
    fade: str = ""
    strength: float = 1


L = Look
PRINT_LOOKS = {
    # no up and no down: may turn
    "free": (
        L(0.7, 0.7),
        L(1.45, 1.45),
        L(0.9, 0.9, turn=40),
        L(turn=90, fade="sides"),
        L(high=1.7),
        L(wide=1.6, high=0.85),
        L(weight=1.4),
        L(1.15, 1.15, weight=0.62),
        L(0.85, 0.85, turn=-25, fade="hem"),
    ),
    # rows and columns
    "ruled": (
        L(0.7, 0.7),
        L(1.45, 1.45),
        L(lean=0.35),
        L(0.85, 0.85, fade="sides"),
        L(high=1.6),
        L(wide=1.6),
        L(weight=1.35),
        L(1.15, 1.15, weight=0.65),
        L(1.2, 1.2, fade="hem"),
    ),
    # only upright lines
    "upright": (
        L(wide=0.65),
        L(wide=1.5),
        L(taper=0.45),
        L(taper=-0.4),
        L(lean=0.35),
        L(weight=1.35),
        L(wide=1.2, weight=0.65),
        L(wide=0.85, fade="sides"),
        L(wide=1.25, fade="hem"),
    ),
    # only level lines
    "level": (
        L(high=0.65),
        L(high=1.5),
        L(bow=1.2),
        L(bow=-1.2),
        L(turn=14),
        L(weight=1.35),
        L(high=1.2, weight=0.65),
        L(high=0.85, fade="sides"),
        L(high=1.25, fade="hem"),
    ),
    # built round the middle of the front
    "centred": (
        L(0.72, 0.72),
        L(1.35, 1.35),
        L(high=1.4),
        L(wide=1.4),
        L(0.9, 0.9, move=0.08),
        L(1.1, 1.1, move=-0.08),
        L(weight=1.35),
        L(weight=0.65),
        L(0.85, 0.85, aside=0.08),
    ),
    # things one must recognise, repeated
    "figure": (
        L(0.72, 0.72),
        L(0.86, 0.86),
        L(1.2, 1.2),
        L(1.4, 1.4),
        L(fade="hem"),
        L(fade="chest"),
        L(fade="sides"),
        L(0.8, 0.8, fade="corner"),
        L(1.25, 1.25, fade="clear"),
    ),
    # one figure, once
    "single": (
        L(0.7, 0.7),
        L(0.85, 0.85),
        L(1.2, 1.2),
        L(1.45, 1.45),
        L(move=0.05),
        L(move=-0.06),
        L(aside=0.07),
        L(aside=-0.07),
        L(0.8, 0.8, aside=-0.05, move=0.07),
    ),
}
PRINT_KINDS = {
    "free": """facets foliage roads cracked bolts streaks smoke flow splash leopard zebra camo marble crumple shards
        circuit petals leaves clouds swirl triangles hatch confetti lasers strokes halftone_cloud roses vines comets
        splinters flashes scratches cutouts squiggles sticks cut_paper star_field shard_panels interference moire folds
        angular bent_lines needles drybrush string_net blossoms scratch_stripes sprinkle thorns tesserae brushwork
        labyrinth isobars zigwarp sketch shoals scaffold bubbles sparks nested_cells contours""".split(),
    "centred": """rays rings web spiral pulse ogives knit shift_lines arcs kaleido shells star_rings veins burst panes
        hourglass beads lozenge_fade pixel_spine totem damask""".split(),
    "upright": "shadow_stripes shadow_duo stripes_shaded barcode".split(),
    "level": "shadow_hoops hoops_shaded".split(),
    "figure": "city initials palms".split(),
    "single": "big_crest skyline".split(),
}
RECIPE_LOOKS = {
    # upright lines; these may grow thicker, the lined ones would leave their edges behind
    "stripes": (
        L(wide=0.72),
        L(wide=1.4),
        L(taper=0.45),
        L(taper=-0.4),
        L(lean=0.18),
        L(weight=1.35),
        L(weight=0.62),
        L(fade="hem"),
        L(wide=0.85, fade="chest"),
    ),
    "lined": (
        L(wide=0.72),
        L(wide=0.86, taper=0.25),
        L(wide=1.25),
        L(wide=1.5),
        L(taper=0.45),
        L(taper=-0.4),
        L(lean=0.18),
        L(fade="hem"),
        L(wide=1.15, fade="chest"),
    ),
    # upright lines that fade or stop by themselves
    "ending": (
        L(wide=0.72),
        L(wide=1.4),
        L(taper=0.45),
        L(taper=-0.4),
        L(lean=0.18),
        L(move=0.05),
        L(move=-0.06),
        L(high=1.35),
        L(wide=0.85, fade="sides"),
    ),
    # one thing down the middle, or down a side
    "column": (
        L(wide=0.7),
        L(wide=1.35),
        L(wide=1.8),
        L(taper=0.45),
        L(taper=-0.4),
        L(lean=0.12),
        L(fade="hem"),
        L(fade="chest"),
        L(wide=1.2, fade="clear"),
    ),
    "hoops": (
        L(high=0.72),
        L(high=1.4),
        L(bow=0.9),
        L(bow=-0.9),
        L(turn=8),
        L(weight=1.3),
        L(weight=0.62),
        L(fade="sides"),
        L(high=0.85, fade="hem"),
    ),
    "slant": (
        L(wide=0.72),
        L(wide=1.35),
        L(lean=0.28),
        L(lean=-0.28),
        L(move=0.06),
        L(move=-0.06),
        L(weight=1.35),
        L(weight=0.62),
        L(fade="hem"),
    ),
    # on one side, or aslant, whatever its height
    "sweep": (
        L(wide=0.72),
        L(wide=1.35),
        L(lean=0.28),
        L(lean=-0.28),
        L(turn=10),
        L(turn=-10),
        L(wide=1.8),
        L(fade="sides"),
        L(fade="corner"),
    ),
    "halves": (
        L(lean=0.15),
        L(lean=-0.15),
        L(lean=0.38),
        L(lean=-0.38),
        L(aside=0.07),
        L(aside=-0.07),
        L(lean=0.2, aside=0.08),
        L(fade="hem"),
        L(fade="chest"),
    ),
    # one thing across the shirt
    "bands": (
        L(high=0.72),
        L(high=1.3),
        L(move=0.035),
        L(move=-0.05),
        L(bow=0.8),
        L(bow=-0.8),
        L(turn=8),
        L(high=0.85, turn=-8),
        L(high=1.15, bow=0.4, move=0.02),
    ),
    # the same left and right
    "middle": (
        L(wide=0.72),
        L(wide=1.35),
        L(high=0.78),
        L(high=1.28),
        L(move=0.045),
        L(move=-0.055),
        L(taper=0.45),
        L(taper=-0.4),
        L(wide=1.2, high=0.85, move=0.02),
    ),
    # on both sides: any wider and it would leave the front
    "flanks": (
        L(wide=0.72),
        L(wide=0.86),
        L(wide=1.12),
        L(taper=0.35),
        L(taper=-0.3),
        L(wide=0.9, high=1.35),
        L(wide=0.95, move=0.05),
        L(wide=0.8, move=-0.05),
        L(wide=0.9, fade="hem"),
    ),
    "single": (
        L(0.7, 0.7),
        L(0.85, 0.85),
        L(1.2, 1.2),
        L(1.45, 1.45),
        L(move=0.05),
        L(move=-0.06),
        L(aside=0.07),
        L(aside=-0.07),
        L(0.8, 0.8, aside=-0.05, move=0.07),
    ),
    # a print that climbs from the hem
    "rise": (
        L(move=0.07),
        L(move=-0.06),
        L(turn=20),
        L(turn=-20),
        L(bow=1.6),
        L(bow=-1.6),
        L(high=1.6),
        L(strength=0.45),
        L(strength=2),
    ),
    # nothing but cloth and a print: the print comes and goes
    "cloth": (
        L(fade="hem"),
        L(fade="chest"),
        L(fade="sides"),
        L(fade="middle"),
        L(fade="corner"),
        L(fade="clear"),
        L(fade="zones"),
        L(strength=0.45),
        L(strength=2),
    ),
    # the same, mostly on the sleeves
    "sleeves": (
        L(fade="hem"),
        L(fade="chest"),
        L(fade="corner"),
        L(fade="cuffs"),
        L(fade="zones"),
        L(strength=0.45),
        L(strength=2),
        L(fade="cuffs", strength=2),
        L(fade="zones", strength=0.45),
    ),
}
PRINTED = ("cloth", "sleeves")  # the families whose fading is the print's, not the design's
RECIPE_KINDS = {
    "stripes": """stripes stripes_brush stripes_zigzag stripes_wide pinstripes stripes_wave stripes_sides stripes_grow
        stripes_torn stripes_raster stripes_hatched stripes_arrow stripes_under stripes_glow lightning""".split(),
    "lined": """stripes_edged stripes_print stripes_shade pinstripes_duo stripes_three stripes_panel stripes_shift
        lines_middle diagonal_bars checks windowpane argyle curves angles""".split(),
    "ending": "mosaic stripes_fade stripes_taper stripes_hem pins_v pins_fade pins_glow spatter checks_low".split(),
    "column": """centre_band centre_lines heart_stripe centre_glow centre_art side_track tone_panel
        serrated lozenge_column ribbon_cut""".split(),
    "hoops": """sleeve_hoops hoops hoop_lines hoops_wave hoops_shrink hoops_few hoops_soft hoops_grow hoops_fade
        hoops_brush speed_bars""".split(),
    "slant": """sash sash_print sash_many sash_fade sash_scratched cut_sash slant shades bolt diagonal_all
        corner_lines art_corner brush_band wedges plume smear star_drift discs blocks crest_corner""".split(),
    "sweep": "tricolour side_art swoosh echo dissolve diagonal_lines".split(),
    "halves": "halves halves_shade halves_bolt halves_fade halves_print".split(),
    "bands": """chest_band chest_lines wide_band split_level belt chest_waves folk_band horizon peaks
        hem_shape grade_hem grade_top yoke quarters drips""".split(),
    "middle": """raglan_lines chest_v cross saltire big_v v_yoke chevrons_low chevron_up chevrons_all deep_v medallion
        keeper_shield vase spotlight body_map""".split(),
    "flanks": "funnel glow_sides side_shields side_blades".split(),
    "single": "tone_crest".split(),
    "rise": "tone_rise art_rise".split(),
    "cloth": """tone_all tone_body tone_sides raglan set_in art_all art_body two_prints monochrome
        scatter""".split(),
    "sleeves": "sleeve_ends art_sleeves clean flanks_art".split(),
}
_PRINT = {n: k for k, names in PRINT_KINDS.items() for n in names}
_RECIPE = {n: k for k, names in RECIPE_KINDS.items() for n in names}


def kind(recipe: str) -> str:
    return _RECIPE.get(recipe, "")


def of_print(name: str, n: int) -> Look:
    return (L(), *PRINT_LOOKS[_PRINT.get(name, "ruled")])[n]


def of_recipe(name: str, n: int) -> Look:
    return (L(), *RECIPE_LOOKS[_RECIPE[name]])[n]


def choose(run, r, kind: str, name: str) -> int:
    """one of the ten, seldom the one this run gave the same design before; the traced one for a run of before"""
    if not run.variants:
        return 0
    got = pick(r, run.fresh({f"{name} {n}": 1.0 for n in range(COUNT)}, kind))
    run.count(kind, got)
    return int(got.split()[-1])


def cloth(look: Look) -> dict:
    """the flat cloth's arrays as a design with that look must see them"""
    if look == replace(L(), weight=look.weight, fade=look.fade, strength=look.strength):
        return {}
    a = np.radians(look.turn)

    def seen(u, v):
        v = v - MIDDLE - look.move
        u = u - look.aside - look.lean * v
        u, v = u * np.cos(a) + v * np.sin(a), v * np.cos(a) - u * np.sin(a)
        v = v + look.bow * np.minimum(u * u, 0.09)
        u = u / look.wide / np.clip(1 + look.taper * v / 0.3, 0.45, 1.8)
        return u.astype(np.float32), (v / look.high + MIDDLE).astype(np.float32)

    new = {}
    for u, v in (("U", "V"), ("FX", "FY"), ("X", "Y")):
        new[u], new[v] = seen(getattr(C, u), getattr(C, v))
    side = C.REL * np.abs(new["FX"]) / np.maximum(C.FAX, 1e-3)  # the body's, for what follows its sides
    seam = new["Y"] - 1.54 + 0.75 * (np.abs(new["X"]) - 0.07)  # as cloth.use has it
    return new | {"FAX": np.abs(new["FX"]), "REL": side.astype(np.float32), "RAG_D": seam}


def faded(name: str) -> np.ndarray:
    """1 where a design with that fading is whole, near 0 where it is gone"""
    x, y = C.FX, C.FY
    if name == "zones":
        return 0.55 + 0.45 * np.sin(y * 2 * np.pi / 0.17)
    f = {
        "hem": lambda: (1.38 - y) / 0.28,
        "chest": lambda: (y - 1.08) / 0.28,
        "sides": lambda: (np.abs(x) - 0.02) / 0.16,
        "cuffs": lambda: (np.abs(x) - 0.2) / 0.22,
        "middle": lambda: (0.22 - np.abs(x)) / 0.17,
        "corner": lambda: (x - 1.1 * (y - 1.22) + 0.16) / 0.34,
        "clear": lambda: np.maximum((np.abs(x) - 0.12) / 0.06, (np.abs(y - MIDDLE) - 0.05) / 0.05),
    }[name]()
    f = np.clip(f, 0, 1)
    return 0.06 + 0.94 * f * f * (3 - 2 * f)


def weighed(m: np.ndarray, weight: float, where: np.ndarray) -> np.ndarray:
    """the mask thicker or thinner, so as to cover `weight` times the cloth it covers: an edge moves by the same
    distance all along; a mask of many shades gets darker or lighter instead"""
    m = np.clip(np.asarray(m, np.float32), 0, 1)
    if weight > 1:  # what lies beyond must not grow into it
        m = m * where
    here = m[where]
    share = float((here > 0.5).mean())
    if not 0.01 < share < 0.75 or ((here > 0.04) & (here < 0.96)).mean() > 0.35:
        return m ** (1 / weight**1.6)
    ink = m > 0.5
    far = ndimage.distance_transform_edt(ink) - ndimage.distance_transform_edt(~ink)
    fine = ndimage.gaussian_filter(m, 1.0) - 0.5  # within a texel of the edge: its true place
    far = np.where(np.abs(far) <= 1.5, far * 0.3 + 2 * fine, far)
    edge = float(np.quantile(far[where], 1 - min(share * weight, 0.8)))
    return step(far - edge, 1.4)


def _folded(a, low, high):
    """back into the sheet the prints are drawn on, as in a mirror, what a look pushed out of it"""
    return high - np.abs((a - low) % (2 * (high - low)) - (high - low))


def print_mask(draw, name: str, n: int, team: dict, r, fades=True) -> np.ndarray:
    """the print `name` (its function: draw) with its look n; fades: not, when the recipe has its own fading"""
    look = of_print(name, n)
    under = cloth(look)
    if under:
        under |= {"U": _folded(under["U"], LEFT, RIGHT), "V": _folded(under["V"], LOW, HIGH)}
    with C.reshaped(under):
        m = np.asarray(draw(team, r), np.float32)
    if look.weight != 1:
        m = weighed(m, look.weight, C.SHIRT)
    return m * faded(look.fade) if look.fade and fades else m
