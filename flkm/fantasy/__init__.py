"""Fantasy kits: complete kits invented for the teams whose kits in the game are generic (drawn by Mod Studio, or
missing), in the club's colours, with its crest, a maker, a sponsor of its country and its town's motif; and the
generic shirts of teams that have real ones, in the same family. Only in the command (`fantasy`, fantasy_cli.py)."""


class FantasyError(Exception):
    """something the user can put right: a folder missing, a team without a crest..."""
