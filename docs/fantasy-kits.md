# Fantasy kits: the method

The `fantasy` command (`flkm/fantasy_cli.py`, `flkm/fantasy/`) makes invented but believable kits for the teams that
wear generic ones: the shirts Mod Studio draws, the ones a fan pack's generator made, a missing goalkeeper's kit. The
app's window does the same work with the same code (`job.py`); this is the method, and the command. The kits carry **real makers and sponsors**: they go in a
folder of their own (`FantasyKits`), and may be shared for free only, with their notice, never as real ones
([terms of the kits](../KITS_TERMS.md)).

Two kinds of teams:

- **invented** (`fantasy\<country>`): every shirt is generic. Three shirts and the goalkeeper's two are made new.
- **coherent** (`coherent\<country>`): the team has some real shirts. They stay as they are, byte for byte; only the
  generic ones are made, with the marks, maker, crest and number font of the real ones.

With `--kits` (the ticks of the window) only some kits are made, and the others stay byte for byte. Beside a real or a
fantasy shirt the team is a coherent one; but when one of the fantasy shirts that stay was painted in this data
folder, its row of `teams.json` is used again, with the true logos in place of the cut ones. When only generic shirts stay, or none, there are no marks to follow: the
team is an invented one (maker, sponsors, motif, fonts of the store), with the shirts that stay as `plans`.

## The steps

`make` does them all but `install` (`job.py`: a country at a time, several teams at once) and leaves the game as it is.
It starts from the kits the teams wear now: the fake ones are made; with `--redo` also those that are fantasy already
(their colours come from the kits under them), with `--real` every kit; `--kits` only some of these. `--team` makes only those teams: the others of
the league stay as they are, and what they have (sponsors, makers, motifs, designs) counts as given. A team that fails
does not stop the others. `install` is always a command of its own. With `--league` every step works on that league only. `prepare` then keeps the
other leagues of the country's `teams.json`, and counts their sponsors, makers and motifs as used.

| Step | Reads | Makes (in the data folder) |
|---|---|---|
| `scan` | every kit `map.txt` gives a team | `scan.json`: team → generic shirts and why |
| `fonts` | real kits of the game (`data/fonts.json` says which) | `fonts\`: number and name fonts, all cut to the same measures |
| `prepare` | the kits now, crests, Wikidata, Commons, the real shirts | `<kind>\<country>\teams.json`, `crests\`, `logos\` |
| `logo` (by hand) | a picture or a Commons title | one more logo in `logos\` |
| `paint` | `teams.json` | `out\<id>\p1.png p2.png p3.png g1.png g2.png`, `kit.json`, `memory.json` |
| `sheet` | the pictures | `sheets\`: to look at them before they go in the game |
| `build` | the pictures, the team's folder now | `install\<country>\<league>\<team>`: whole kitserver folders |
| `install` | those folders | the game: `content\kits\FantasyKits` and two marked blocks of `map.txt` |
| `check` | the game | nothing: says which kits are not the painted ones |
| `undo` | `map.txt` | takes the lines out again |

The data folder is `%APPDATA%\FLKitsManager\fantasy`, or `--data`.

### What `scan` calls generic

`S` a file Mod Studio's kit maker drew (same bytes), `P` its style in another file, `F` a fan pack's generator, `M`
missing. `P` and `F` are told by how little there is in the texture; what that gets wrong was looked at by eye and is
in the corrections. The fantasy kits already installed are not counted.

### What `prepare` decides

- **Colours**: from the kits the team wears now, then its crest.
- **Maker and sponsors** (`brands.py`): companies of the town, then the country, its region, the continent, so that a
  team of a small country has one too. Famous companies go to the top leagues, small and local ones to the lower
  leagues. In a country the same company is picked less again. No alcohol or betting where it is forbidden.
  Banks only with `--banks` (central banks never): the kits made before that option have none, and without it the same
  choices come out again.
- **Makers' signs** (`signs.py`, `makers` in `data/brands.json`): what each maker puts on shoulders, sides, shorts and
  socks, how often, and the pictures of its marks (downloaded the first time a team gets that maker). The colour is
  the one of the kit that reads best on the cloth there.
- **Logos** (`Web.find_logos`): Wikidata's; without one, the logo at the top of the company's Wikipedia page, then another
  picture of that page whose file has the company's name, another name of it or its initials, then a file on Commons, by
  the whole name or by those others (the initials only when the file's page says the whole name). A company without a
  logo gives way to those whose logo is on Wikidata, up to eight, then to eight others looked for together; only then the
  first is written in letters. A small shop of the town, invented
  with its logo (`shops.py`: words of the trades in `shop_trades`), stays one time in three.
  In one colour, what a badge has inside in another colour is cut out of its shape (`logofiles.inner`).
- **Places of the sponsors** (`places` in `data/brands.json`, counted on 366 real teams): the chest always; on the back
  under the number (`back_sponsor`), over it (`top_sponsor`), both or none; on the left sleeve (`sleeve_sponsor`); one or
  two more below the chest's (`second_sponsor`, `third_sponsor`); the same one on both sides of the neck
  (`shoulder_sponsor`). How often depends on the country, else on its region, else on the average of all (`else`: no real
  kits of Africa, Oceania and part of Asia were counted). Two or more on the front: 70% of the teams in Central America
  and Mexico, 55% in Brazil, 45% in Italy, none in England, Germany or Spain. Always different companies: the chests of
  the league are served first, then the sleeves, then the rest. The sleeve has a sign, never
  letters nor a logo more than 2.2 times as wide as high; when no company of the
  country has one, a neighbour's, then one of the continent's; else it stays plain.
- **On the shorts** (`shorts` in `places`, from 1000 real shirts): by the crest (`shorts_sponsor`), behind on both legs
  (`shorts_back_sponsor`), both or none. Nearly nine teams in ten in Japan, six in Brazil, one in five in Italy, none in
  China, Indonesia and the USA. As large as on real ones, a long name in letters on two lines. The front one is always on the leg without the number: the number is on the wearer's
  left leg (`ShortsNumberSide` 0), over the maker.
- **Small things** (`details.py`; how often, by country or region, in `details` of `data/brands.json`): the maker's label at
  the hem and, for the makers with a `cloth`, its cloth's name on the other side; behind the neck the name, the year or
  the town, the crest in one ink or the maker's mark; seams; `emblem`, the country's flag or the town's arms (from
  Wikidata, kept in the data folder's `logos`) in the middle of the chest. They are the same on all the kits of a team.
  Shorts without the maker's sign are plain or have one of eleven designs (`details.SHORTS`), all clear of the number.
- **Stars** always over the crest (it goes down a little where a sponsor beside the neck needs the room): only the teams in `stars` of `data/corrections.json` (Wikipedia's list of stars on badges,
  against the crests of the game: most crests already show theirs).
- **Logos first**: the places on the shirts of a whole country are counted, that many logos are gathered, then given
  out; prepare all of its leagues together. `no answer: ...` at the end: a site was busy, run `prepare` again.
- **A branch is its brand** ("Orange Madagascar", "Orange S.A."): not both in a league; without a logo it has its multinational's.
- **No company twice in a league**, wherever it is on the shirt. When none of the country's with a logo is left: those of its region, then of the
  next regions and of the rest of the continent; at the very end a shirt without sponsor.
- **Motif** (`cities.py`): what the town is known for (castle, bridge, mine, port, river...), from Wikidata.
- **Kits made elsewhere** (`--beside <data folder>`): a league that has fantasy kits already, made in another data folder,
  does not get their sponsors, makers and motifs again. More folders go with commas between them, the newest first.
- **Coherent teams** (`shirtmarks.py`, `smallmarks.py`, `coherent.py`): sponsor, back sponsor and maker are cut out of
  the real shirt. No sponsor if the real shirt has none.

### What `paint` keeps to

- 141 recipes and 174 prints, learned from 9702 real kits and 16745 Football Manager 3D kits; colours of real cloth
  (`data/palettes.json`: 526 kits without maker and sponsor were left out). The newest recipes, `drawn.py`,
  `traced.py` and `patterns.py` are traced: shapes and measures taken on the texture of one real shirt, drawn in code (no picture of it
  is kept). Plain geometry and craft patterns (greek, kente, wax, nordic, tartan...) stay as they were in `prints.py`.
  Designs are laid on the flat cloth (`FX`, `FY`, `U`, `V` of `cloth.py`), so their lines are straight, as on real textures.
- Each recipe and each print has ten looks (`variants.py`): 0 as it was traced, 1-9 other sizes, slants, thicknesses and
  fadings, by the family of the design. The cloth's coordinates change under it (`cloth.reshaped`), so its own code
  draws it. A new design goes in one family of `RECIPE_KINDS` (a test says so) or, for a print, of `PRINT_KINDS`
  (else it counts as rows and columns). `"kits": {"p1": {"variant": 3, "print_variant": 0}}` in a team fixes them.
- The away kit is as often white, black or coloured as the real ones (`palettes.json`): in a club colour, or in another
  one with a club colour on it. The town's motif is tone on tone, or on halves, quarters, stripes, a sash (a quarter).
- The away kit contrasts with the home one, light against dark, shorts and socks too. The third has colours the club
  does not wear, bright, never brown or dull. The goalkeeper clashes with none of the three and has long sleeves.
- The goalkeeper always has a second kit, as 426 of the 5079 teams in the game do: on five teams in six (`plan.TWIN`) it is
  the first one in other colours, far from it and from the three shirts, else another design. A team that keeps its real
  goalkeeper's kit gets no second one.
- Recipe, print and number font come back seldom in a league.
- The shirts of a team share their collar as often as real ones do (`paint.ALIKE`, from the 488 teams with three real
  kits in the game): all three in a quarter of the teams, two in 43%, none in 32%. A recipe that needs another shape
  keeps its own. `"kits": {"p1": {"collar": 26}}` in a team (a model, or `"crew"`, `"v"`, `"polo"`) fixes it.
- Crest at y 1153, sponsor at y 1315, measured on 3643 crests and 848 sponsors of real kits. The sponsor
  over the number at y 822; the sleeve's at (1440, 965), on long sleeves at (1500, 392): a maker's row of
  signs on the shoulders stops before it. The ones beside the neck at (896, 1068) and (1152, 1068). A second and a
  third 46 px below the one before, smaller; where the cloth needs a plain field, one for all. A mark that would not read
  gets another colour, a field of plain cloth (the sponsor) or an outline. Letters the cloth hides wear a thin line, and
  so do letters of a mid tone (red, green) on cloth both light and dark. A logo in its own colours that the cloth
  swallows wears a line, or becomes its shape in a colour that reads; one all of one colour is always printed in the
  kit's own. `kit.json` says how much of each mark is lost (`lost`); `paint` prints the ones still hard to read. The
  maker never gets a field: it takes the colour that reads on the cloth as it is, the sponsor's if it can. The number
  on the shorts stays clear of the maker.
- A real sponsor on another cloth (`readable.py`): its pictures keep their colours, with a thin white or black line round
  them where the cloth would swallow them; the letters it would swallow become white or black, or take the colour of the rest
  of their word.
- The crest keeps the club's colours at home; on about half of the away, third and goalkeeper's kits it is the same crest
  in one ink (`crest.py`): the marks' colour, or tone on tone. Never on cloth of light and dark, as on real kits.
  `kit.json` says which: `"crest": "own"`, `"mark"` or `"tone"`. A crest the cloth would swallow wears a thin line.
- One shirt of each invented team carries the motif of its town. Each motif has three to seven drawings
  (`drawings.py`): the one that suits the place is taken (a grassy cone for One Tree Hill, not a snowy peak), and one
  the league does not have yet. Some motifs belong to one land only: the koru, the yurt, the baobab.
- To change the motif alone, edit `motif` in `teams.json` (`kind`, and `drawing` for one of its drawings) and paint with
  `--team`: the team is painted from its memory and its other shirts stay the same pictures.

### Logos that did not come

Wikimedia refuses downloads when asked too much, and those sponsors stay in letters. `prepare --again` asks for the
logos once more, for the teams prepared already, and takes away those now in `no_logo`: companies, makers and motifs
stay. It says the teams that changed: `paint --team` paints them again.

### What `build` makes

A folder for each team. An invented team's has the painted kits and no other: a fourth shirt, a third goalkeeper's or a
competition's own, if its folder had them, are left out, and so are numbers on the chest and any file no `config.txt`
names (notes, pictures, textures of other kits).

## The same kits again: seed and memory

Every random choice comes from dice made of `--seed`, the team's id and the kit's number. **The same data, teams and
seed give the same pictures, pixel by pixel**, whatever `--jobs` is. Seed 0 is the default; any other number gives
other kits for the same teams.

A kit also depends on what its league already has. So each kit's `memory.json` keeps what the run knew before it:

```powershell
# paint two teams again; the others stay as they are
.\.venv\Scripts\python -m flkm fantasy paint --team 73941,73942
# paint everything again from its memory, elsewhere, and compare: "N teams painted again, 0 not the same"
.\.venv\Scripts\python -m flkm fantasy paint --replay --out D:\again
# other kits for one team, elsewhere, to compare them
.\.venv\Scripts\python -m flkm fantasy paint --team 73941 --seed 4 --out D:\try
# each team by itself: its kits depend on nothing else
.\.venv\Scripts\python -m flkm fantasy paint --alone --seed 3 --country Mali --out D:\try
```

## The corrections made by hand

`flkm/fantasy/data/corrections.json` has every choice that was made by eye, so the method makes it again by itself.
The docstring of `flkm/fantasy/corrections.py` explains each key.

| Key | What it corrects |
|---|---|
| `names` | a company's official name → the name a shirt shows |
| `no_sponsor` | ISO code of a country → what its list of companies has but is no sponsor (offices, arms makers): never picked |
| `logos` | a company → its true logo on Wikimedia Commons |
| `in_colour` | a logo that in one colour is only a disc or a box, its name lost → why: it keeps its colours |
| `no_logo` | a logo that is blurred, cut, or a photograph → why: the name is written in letters instead |
| `levels` | the level of a league its name does not tell |
| `teams` | anything of one team's `teams.json`; `null` takes it away (no sponsor there, no motif). The window's `Change…` writes here |
| `real_shirts`, `generic_shirts` | what `scan` gets wrong |
| `coherent` | how the sponsor of a real shirt is cut: rectangle and ink read by eye, the shirt to take it from, a clean logo, letters, no sponsor; the design of a shirt it lacks (`kits`)... |

Your own go in `corrections.json` in the data folder, with the same keys: they are added to the app's, and win. The window's
check with Claude (`check.py`) writes there too, only `no_logo`, `in_colour`, `no_sponsor`, `names` and a team's `colours`.

### What stays by hand

- **Looking at the sheets** (`sheet`, `sheet --close`). Which sponsor is cut badly is seen by eye; the correction then
  goes in `corrections.json`.
- **A logo that is not on Wikidata, Commons or Wikipedia.** `prepare` lists the sponsors written in letters; a logo found elsewhere is added
  with `logo` and named in `teams` or `coherent` (`same`). The logos themselves are not in this repository: a correction
  that names a logo that is not in `logos\` is skipped, and the mark cut from the shirt stays.
- **The tables** `data/palettes.json` and `data/fonts.json` were made once, from a study of the kits of one game; no
  step makes them again.

## In the game

`install` copies `map.txt` beside itself first (`map.txt.bak-<date>-fantasy`), and refuses when the game is running or
when another team's line would change. The first block stands before the app's own lines; the second one, for the teams
the app has a line for, after them. When the window deploys again its lines go last and win: run `install` once more.
`undo` takes the lines out; the folders stay on the disk, unused.
