"""The kit textures of a team folder in one call: team.json -> specs -> <kit>.png for every kit. Installs nothing."""

import os
from collections.abc import Callable

from flkm.photokit.spec import expand_team
from flkm.photokit.texture import paint_texture

KITS = ("home", "away", "third", "gk")


def build_team(
    team_dir: str,
    makers_dir: str | None = None,
    on_kit: Callable[[str], None] | None = None,
    only: set | None = None,
) -> dict[str, str]:
    """{kit: texture file} written in team_dir (home.png, away.png, ...) from its team.json, in kit order (other kit
    names are left out; with only, the kits not in it too); the maker's mask comes from makers_dir; on_kit(kit) is
    called before each kit is drawn.
    Raises PhotoKitError like spec.expand_team."""
    team_dir = os.path.abspath(team_dir)
    specs = expand_team(team_dir, makers_dir)
    done = {}
    on_kit = on_kit or (lambda kit: None)
    for k in [k for k in KITS if k in specs and (only is None or k in only)]:
        on_kit(k)
        done[k] = os.path.join(team_dir, k + ".png")
        paint_texture(specs[k], team_dir).save(done[k])
    return done
