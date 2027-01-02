# Changelog

Versions follow semver (`MAJOR.MINOR.PATCH`); the release zip is `FLKitsManager_v<version>.zip`.

## 0.13.0

- **Deploy and Undo work on a Windows in German**, and in other languages whose message for "the game is not running" has letters
  the app could not read: it stopped with `'NoneType' object has no attribute 'lower'`, or before 0.12.0 it did nothing.
- **The app updates itself**: as it opens it asks GitHub whether a newer version is out, and `Help > Check for updates…` does the same
  when you want. It says what is new and asks first; then it downloads the version, checks it is the one published (SHA-256),
  closes and opens again. What you keep in its folder, the settings, the kits and the changes waiting stay. If something
  goes wrong the version you had is put back. From 0.12.0 or before, 0.13.0 is still to be downloaded by hand.
- **Every fantasy kit you accept stays**: `Kits from`, on the team's page, has each set you accepted (`Fantasy kits #1`, `#2`…, with
  the date), beside the game's kits and the folders. Choose one, then another, to compare them; making the kits again adds a
  set, it replaces none. Before, choosing the kits in the game dropped the new ones for good. `Delete fantasy kits` takes one
  away from the disk.
- **One button under each kit says what it can do**: `Remove from deploy` for a kit that waits for Deploy, `Add to deploy` for one
  that is neither waiting nor in the game. A kit removed from deploy stays on the
  page, also after the app is closed, until it is added again or another is chosen; before, `Keep the current kit` dropped it.
- **Active in game**, a box under each kit the game has, takes the place of `Remove this kit`: untick it to turn off a third, for
  instance, at the next Deploy. The kit stays on the page with the box empty: tick it and Deploy to have it again.
- **Remove kit…**, under each kit, deletes the kit shown from the disk, for good, after asking: a fantasy kit, one made from
  photos, one that waits or one turned off. Never a kit the game uses, the game's own or another pack's folder.
- **Fantasy kits, one by one**: `Remove from deploy` under a new fantasy kit leaves out that one, the others still wait for
  Deploy; before, they all went together. **Version** under each kit has the fantasy sets too, so kits of more sets go together.
  A team with only the game's own kits still takes all the new ones or none, and its button says so (`Remove all from deploy`).
- **The teams waiting for Deploy** are in orange in the list, and Changes → `Show the teams waiting for Deploy` shows only
  those, also after the app was closed and opened again.
- **Fantasy kits: the first team of a country takes seconds, not minutes**: the lists of companies, towns, clubs and sights of every
  country come with the app, with the addresses of the logos already found; only the logos are downloaded. In Germany the
  search took over 8 minutes, now about 20 seconds; in Fiji over 3 minutes, now about 10 seconds. What is missing is asked four
  questions at a time, and the sights of large countries no longer wait two minutes for an answer that does not come. The
  same team may get another sponsor than before.
- **Fantasy kits: a log of what is being done**, as it happens, with the time: every question to Wikidata, Wikipedia and Commons
  (which country, how many found), every kit, what went wrong. The `Log` tick hides it. After 10 seconds without a word,
  the time says for how long there has been no news. `fantasy make` prints the same lines.
- **Fantasy kits: the bar follows the work**, not only the teams finished: with one team it stayed at 0% until the end.
- **Fantasy kits: Cancel stops at once**, also while a site is answering or a kit is being painted: before, it could take a
  minute and a half. The teams finished stay good.

## 0.12.0

- **Fantasy kits: only the kits you choose**: on their page, `Kits` has a tick for Home, Away, Third and Goalkeeper (`--kits
  home,third` in the command). The team's other kits stay as they are, and the new ones are made to differ from them. Beside
  real or fantasy shirts they take the sponsors and the maker of those; beside fake ones, they get their own.
- **Remove this kit**, under a kit: the team is left with its others, without a third for instance. It waits for Deploy like any
  other change, and Undo gives the kit back. Not for the game's own kits, nor for the last shirt or goalkeeper's kit.
- **Deploy works again after one that was refused**: with a read-only `sider.ini` or `map.txt`, the failed deploy left a broken
  record. From then on Deploy said nothing and the changes looked as if still waiting, and the app no longer opened.
  Records left like that are now ignored: nothing to delete by hand.
- **An error nobody expected is now shown**, with a text to copy and send: before, the click seemed to do nothing and the
  changes stayed waiting for Deploy.
- **A file Windows does not let the app write is named**, with what to try (close the game, read-only, Run as administrator).

## 0.11.0

- **Export kits for Football Manager** (File menu, and `fm export`): the kits the teams wear in the game become pictures for FM. **2D**:
  a PNG of 420 x 420 for each shirt, on a transparent background, on the FC'12 template. **3D**: whole kits for FM27 (2048 x 2048).
  With a table of FM ids the command names them by id and writes the `config.xml` FM reads.
- **Name and numbers…** under each kit: a window to change the font, the colour, the place and the size of the player's name
  and of the numbers on the back, chest and shorts, seen on the kit as they change. They wait for Deploy like any other change.
- **Fantasy kits: the line under the progress bar says which step is being done**: getting ready, makers and sponsors, painting,
  building the files, with the team and the kit it is at. Before, it stayed the same for a minute while logos were looked for.
- **Fantasy kits are made about three times as fast** (57 seconds instead of 144 for eight teams, 18 instead of 56 for one,
  in a country already looked up), and are the same as before: the colours and designs of a league are decided together first, so
  that they do not repeat, then its kits are painted and built many at once. Companies found to have no logo are remembered;
  when a site was too busy to say, they are asked for again.
- **Your own sponsors on the fantasy kits**: a folder of logos (`Sponsor folder…` in the page of the fantasy kits, `--sponsors`
  in the command), for any team, a country, a league or one team, also place by place. They come first, or they are the only
  ones. Any size and shape will do. `Check` says whom each logo is for and what cannot be used; `Make the folders` makes the
  empty folders with the right names. White letters made for dark shirts are no longer lost, also with `Change…`.
- **Black numbers can be coloured again**: when a kit had fonts of pure black, the ones made to read on a dark kit stayed black.

## 0.10.0

- **Deploy while the game is running**: the app no longer refuses, it asks, and says what is seen at once and what needs the
  game restarted. The same for Undo and Re-apply.
- **A deploy that fails halfway puts back what it had written** (a file that the game keeps open, say): before, the game was left
  with half of it and the deploy history could not be read. Undo checks first that every file can be written.
- **Terms of the kits** made with the app (`KITS_TERMS.md`): they may be used, changed and shared for free only, never sold. Names,
  crests and logos stay of their owners. The `fantasy.txt` of each fantasy kit, empty before, says it; the page of the fantasy
  kits and Help → About too.

## 0.9.0

- **Kits from** finds a team's other kits in the folders of `content\kits`, by the team's name, and no longer in the comments of
  `map.txt`: folders it never named are found too, and a tool that rewrites `map.txt` no longer hides them. A folder with a
  name unlike the team's ("Dynamo Dresden" for SG Dynamo Dresden) is found only while the team uses it.
- **Leagues and countries from the game's database only**: no longer from the comments of `map.txt` and Mod Studio's recipe,
  which another PC may not have (its leagues were under "Unknown country"). **A game without a Mod Studio world** can be
  opened too: its tables were not read. 64 competitions that showed a code (`FL_CAFCL`) have their name, and a club of no
  league has its country.
- **Reload map.txt**, beside Re-apply, when another tool wrote `map.txt`: the app uses the kits your `map.txt` gives, and
  no later deploy puts its own back. Its kits that `map.txt` does not name are set aside, not deleted; Undo, or Changes →
  Re-apply links, brings them back. Before, any deploy pointed every team to the app's kits again.
- `fantasy`: the number fonts are in the app: no kit of the game is needed for them any more, and `make` has a step less.
- **Fantasy kits in the window**, no longer only from the command line. Right click on a team, a league or a country in the
  list (or `Fantasy kits…` on the team's page, or Fantasy → Choose teams, with check boxes) → a page with what each team
  wears now and what would be made: only the fake kits, or all → Start: the same page shows every team as it goes, the problems, and
  stays open beside the app. The new kits are shown beside the ones the team has: `Another one` makes others, `Discard` leaves them
  out. Accept puts the kits among the changes, for the usual Deploy and Undo.
- **Claude can check the fantasy kits** just made (off until you turn it on): it looks at each team and corrects blurred or
  empty logos, companies that are no sponsors, long names and wrong colours; the page says before what it should use.
- **A team's fantasy kits can be changed by hand** (`Change…`): colours, sponsors (letters, your own logo, none), motif and designs.
  Fantasy → My corrections… lists what was corrected, to take it away. `Make poster…` makes the posters of the new kits.
- **Poster**, beside Mannequin and Texture (team page and Kits from photos): the shirt as on the league posters, with the shorts
  and the socks beside it. The mannequin is on the posters' stadium too.
- **Posters in the window**: a menu of their own, beside Fantasy. The teams are chosen in the same way (right click, or check boxes);
  a page asks whether national teams are wanted too, or only them, what is shown (shirt, shorts, socks), from the front, from behind or both, straight or turned a little, and follows
  the work. The posters are shown in the page as soon as they are done, and all those of the folder can be gone through: back,
  forward, play (3 seconds each) and pause, as large as the window, which can be minimised and maximised as the app's; their folder is chosen in the menu. Each one is shown for the same time, also when the PC is busy. The files can be PNG, WebP (about six times smaller) or JPEG (`--format`), and
  the poster of a league takes less than half the time. The command has the same options: `--wear`, `--side`, `--turned`.
- **Command line, one way for all**: the posters are a command too, `poster`, also from the exe (`flkm\make_poster.py` still works).
  `--help` lists the commands and a wrong one is said. `--game` may be left out everywhere, and `--country`, `--league`, `--team`
  mean the same in `fantasy`, `poster`, `status` and `fm build`: only those teams. For the posters `--team` used to mean the
  whole leagues of the teams: that is `--team ... --whole` now. Options from a file (`@file`) in every command.
- **Import the leagues you want** from a large pack, like a whole fantasy release: the dialog lists its countries, leagues and
  teams with check boxes, a search and how much room they need. A pack of 4000 teams is read in seconds, not minutes,
  and the window stays alive meanwhile, with Cancel. The country and the league decide between teams of the same name,
  and a team with a word more ("Milan Futuro") is no longer taken for the other one.
- The local build no longer empties the folder of the exe: posters saved in it stay.
- The search of the team list finds leagues and countries too; Sources → **Only teams with fake kits**.
- A deploy can put in **all the kits of a team at once**, in place of those it has (for the fantasy kits); Undo gives the old
  ones back. The kits the app installs as fantasy are known as such by `status`, the posters and `fantasy make`, until another
  texture takes their place.
- `fantasy make` makes **single teams** too (`--team`): the others of the league stay as they are, and get no twin. It also
  makes again the kits that are fantasy already (`--redo`) and those of teams with real ones (`--real`), says what each team
  is at, and goes on when a team fails.
- `fantasy`: **the true logo of a sponsor more often**. It is also looked for among all the pictures of the company's
  Wikipedia page, by its other names and initials on Commons, and for companies of which only the name is known. Only a
  file with a name of the company is taken: a page also shows the logos of its partners.
- `fantasy`: a company without a logo gives way to those that have one; the name in letters comes only when none is found.
- `fantasy`: a logo in one colour keeps the name inside its badge, cut out of the shape: before, some were a blank disc.
- `fantasy`: the work can be stopped at any moment: its files are written whole.
- `fantasy`: a branch is its brand: "Orange Madagascar" and "Orange S.A.", "Coca-Cola" and "Coca-Cola FEMSA" are never both in a league, and a branch without a logo
  has the one of its multinational. Companies of the next countries come as soon as none with a logo is left.
- `fantasy`: the logos are gathered before the sponsors are given out: the places on the shirts of a country's
  leagues are counted, level by level, then as many logos are looked for (Wikidata, Wikipedia for many companies at once, Commons one by
  one until they are enough). A company of one league is not in another of the country while others with a logo are left.
- `fantasy`: the small shops of a town, which are invented, have an invented logo too: a drawing of the trade with
  the name, or a badge (`shops.py`); `prepare --again` gives it to the ones written in letters.
- `fantasy`: the questions to Wikimedia say the program's page, as its rules ask: the logos come about five times faster.
- `fantasy`: Italy's Serie C is a third level in all its three groups, and Serie D a fourth: smaller companies.
- `fantasy`: the sponsors in letters written by hand for 23 teams of Belarus and New Zealand are gone: they covered
  the logos found.
- `fantasy`: what is no sponsor in a country is never picked (`no_sponsor`, in place of `swap`): the company put in its
  place afterwards could be another team's already.
- `fantasy`: corrections for 47 teams with real shirts, whose third shirt came out wrong: a sponsor cut badly or missing,
  another maker's logo, a mark on the back upside down, a design that hid the sponsor.
- `fantasy`: a maker named by hand (`logo` in `coherent`) whose logo is not in the folder of the work is cut from the real
  shirt, no longer swapped for the maker it looks like (Kappa came out as adidas).
- `fantasy`: a photograph is known for one also when its sky went away with the ground: some were on shirts as logos.
- `fantasy`: more arms makers, tobacco companies and state offices are kept off the shirts.
- `fantasy`: a site that does not answer is never taken for "this company has no logo": nothing is kept, and `prepare`
  says what was not answered (`no answer: ...`).
- `fantasy`: **never the same company on two teams of a league**, wherever it is on the shirt. When the country's are not enough they
  come from the neighbouring countries, then from the rest of the continent.
- `fantasy`: **sponsors on the back and on a sleeve as often as on real shirts**: under the number, over it, both or
  none, and one sign on the left sleeve, never a name in letters. Every place has another
  company, and the chests of a league are served first. Before, every team had one under the number and nothing else.
- `fantasy`: **a second goalkeeper's kit for every team** whose goalkeeper is made: nearly always the first one in other
  colours, as on real teams.
- `fantasy`: **more sponsors on the front**, one or two below the chest's and a small one on both sides of the neck.
- `fantasy`: **the small things of real kits**, as often as on 1000 real home shirts looked at one by one: panels, bands and
  blades on the shorts; sponsors on the shorts, over the crest (never on the leg with the number) and behind; the maker's
  label and the cloth's name at the hem; the club's name, year or crest behind the neck; seams; the country's flag or
  the town's arms in the middle of the chest; stars over the crest, only for the 60 or so teams that wear them and whose
  crest in the game does not show them.
- `fantasy`: **how many sponsors, and where, depends on the country**, as counted on 366 real teams: several on the front in
  Central America, Brazil, the Andes, Indonesia and Italy, one only in England, Germany or Spain; a sleeve sponsor on nine
  teams in ten in Britain and the Nordic countries, on hardly any in the Gulf.
- `fantasy`: **away shirts in as many colours as the real ones**: four in ten are neither white nor black (before, two),
  in a club colour or in one of their own with the club's on it.
- `fantasy`: the shirt with the town's motif is also in halves, quarters, stripes or with a sash. Before it was nearly
  always tone on tone, and home shirts of two strong colours were fewer than on real teams.
- `fantasy`: **45 more recipes and 91 more prints** (141 and 174 in all), and **39 of the older prints drawn anew**, each
  traced on the texture of one real shirt: shapes, sizes and distances are measured there. The designs that recur on
  real kits and had nothing like them here were found by comparing 26,447 real shirts of the game and of Football
  Manager 3D packs. Among them: a block of colour behind the sponsor, stripes that stop at the sponsor, halves divided
  by a flash, stripes that crumble into drops, hoops torn like a brush stroke, bars that end in a comb; roses, veins, a
  shattered pane, rings that keep the shape of a star, a dream catcher, palm branches, a leopard's coat, a winding
  labyrinth, dunes; a plain shield with the print all round it, a front shaped like a vase, wedges at the waist, an
  embroidered ribbon cut at the sponsor, a mountain chain, a flight of stars. The flash instead of the sash is broad, as on real shirts.
- `fantasy`: **every recipe and every print in ten looks**: as traced, and nine more, larger or smaller, stretched, aslant,
  flared, bent, thicker or thinner, fading towards the hem, the chest or the sides. Which nine goes by the kind of
  design: a town's motif never leans, what is mirrored stays mirrored. A league seldom gets the same look twice.
  `kit.json` says which ones (`variant`, `print_variant`); in a team's `kits` they may be fixed (0 is the traced one).
- `fantasy`: **the shirts of a team share their collar as often as real ones**: home and away have the same one on about
  half of the teams (before, on one in ten).
- Posters: **`--turned`**, the shirts turned a little towards the left sleeve, so that its sponsor is seen as well as the
  front.
- `fantasy`: **stripes, hoops and prints run straight on the cloth**, as on the textures of real kits. Before, they
  followed the bend of the body and came out wavy.
- `fantasy`: **each maker's kits look like its real ones**. Its own signs are on the shoulders or the sides, the shorts
  and the socks: adidas's three stripes and rings (now nobody else's), the mark of Puma, Macron, Kappa and Mizuno on
  each shoulder, hummel's three chevrons, Givova's symbol repeated, Jako's six shrinking discs, Select's dashes, Umbro's
  diamonds on the socks and sometimes round the end of the sleeves (its shoulders are plain). Place and size on the
  shoulders are measured on real kits in the game. adidas's trefoil and Diadora's arrow alone are on some away and third
  shirts. Puma no longer has a band down the side.
- `fantasy`: the true marks of Macron, Jako, Lotto, New Balance, Select, Airness and Mizuno instead of their names in
  letters, and today's marks of adidas, Puma, Kappa and Le Coq Sportif.
- `fantasy`: kits made by an earlier version stay as they are, but can no longer be painted again the same: `prepare` and
  `paint` give them new ones. `fantasy motif`, which was for those kits only, is gone.
- `fantasy`: a wide logo is written in letters only when it is more than seven times as wide as high (before, five).

## 0.8.0

- `flkm/make_poster.py`, a script for the terminal: **posters of the kits**, by league (home, away and third shirt of every
  team), of the ones in the game or, with `--folder`, of a kit pack in a folder. Also one for each zone of national
  teams, one of the shirts inspired by the towns with where their motifs come from, and a large one of all the leagues.
- `fantasy make`: every step in one command, from the scan to the folders ready for the game; it never installs.
- `fantasy --league <name>`: the steps for one league of a country; the others prepared before stay.
- **Kits whose texture has a space in its name** (`KitFile=Rosenborg BK_H`) are no longer missing from the team page, the
  posters, `fantasy scan` and imported packs: the name was cut at the space.

## 0.7.0

- `fm` command, only in the terminal: **whole Football Manager packs**. `fm ids` pairs the game's teams with FM clubs
  by name and league, `fm scan` lists the 3D kits a pack has for them, `fm build` converts them all into kitserver
  folders with their `map.txt` lines (outside the game), `fm measure` measures a template of 2D kit images the app
  does not know yet.
- `fm build --model <team id>`: also the teams with no kits at all in the game, on the model of another team's folder.
- `status` command: which kits every team of the game has and where they come from, by league, in a Markdown file; the
  teams with no kits at all are said apart.
- `fantasy`: the design of a shirt that a team with real ones lacks can be chosen by hand (`kits` in `coherent` of the
  corrections); corrections for the 34 teams that had no kits in the game. `install` says in the note of `map.txt` which
  folder the real shirts come from.

## 0.6.0

- `fantasy`: a real sponsor on cloth of another colour keeps the colours of its pictures, with a thin white or black
  line round them where the cloth would swallow them, and the letters of a word change colour together (before, a
  picture could become a white patch and a word could be half white and half black). A cut with scraps of cloth far
  from the sponsor, which made it tiny, is no longer taken if there is a better one.
- `fantasy`: the town's motif no longer looks the same in every league: each of the 48 motifs has two to six more
  drawings, taken by the place (hills, a volcanic cone, sea stacks or snowy peaks), and 63 motifs belong to one land
  only (the koru, the yurt, the baobab). A league hardly ever has the same drawing twice. Kits made before keep theirs.
- `fantasy motif`: another motif on shirts already made, and nothing else changed; the ones that would not come out
  right are left as they are, with the reason.
- `fantasy prepare --beside <data folder>`: the kits made there, in the game already, count as used in their leagues;
  more folders go with commas between them.
- `fantasy prepare`: a sponsor without a logo on Wikidata has it looked for on Commons and Wikipedia before its name is
  written in letters; a logo the site refuses for a moment, when asked too much, is asked again.
- `fantasy prepare`: a logo from a picture whose ground is not quite white no longer has a pale box round it, and the
  ones that in one colour lost their name (a plain disc) keep their colours (`in_colour` in the corrections).
- `fantasy build`: numbers and names keep the measures of the fonts they are taken from. Over a kit whose own font was
  upright they came out squashed, and over one of odd sides the team was not made. A kit
  that had no numbers or names of its own gets them too.
- `fantasy prepare --again`: only the logos, of teams prepared already. Those the site refused, asked too much, are
  asked for again; those refused by eye since then go. It says which teams to paint again.
- `fantasy prepare`: a map at the top of a company's page is not its logo.
- `fantasy build`: the folder of an invented team has its painted kits only; a fourth shirt or a competition's own, left
  there from before, is no longer among them, nor are notes, pictures and textures its `config.txt` does not name. A kit
  whose names and numbers were one file has two: its numbers came out as letters.
- `fantasy`: every sponsor reads. Letters the cloth hides, or of a mid tone on cloth both light and dark, wear a thin
  line; a logo in its own colours that the cloth swallows wears one too, or becomes its shape in a colour that reads.
  A wordmark of one colour is printed in the kit's own. A crest of the shirt's colour (red on red) wears a line too.
  `paint` prints the marks still hard to read, and `kit.json` keeps how much of each is lost.
- `fantasy`: sponsors' names as a shirt shows them (towns with their accents, initials as whole words, no name said
  twice), and a white plate round the game's crest is taken off.
- `fantasy`: a trade in the club's name is a whole word: Harborough is no harbour, Sundsvall no sun; Al-Mina'a is one.
- `corrections.json`: `no_logo`, the logos that are blurred, cut or photographs: the name in letters instead.

## 0.5.0

- `fantasy` command, only in the terminal (not in the window): **invented kits** for the teams that wear generic ones,
  and the missing shirts of teams with real ones made to match them. Every step of the method: `scan`, `fonts`,
  `prepare`, `logo`, `paint`, `sheet`, `build`, `install`, `check`, `undo`. The same `--seed` gives the same pictures;
  `--replay` checks it. The corrections made by hand are part of the method (`data/corrections.json`), and the user can
  add their own. `prepare --banks` lets banks be sponsors too. For the user's own game: the kits carry real makers and
  sponsors. See `docs/fantasy-kits.md`.
- `fantasy`: the maker on the chest never gets a patch of plain cloth under it: it takes a colour that reads on the
  pattern (the sponsor's if it can), else a thin outline in the shirt's colour.
- `fantasy`: the crest is no longer always in the club's colours: many away, third and goalkeeper's kits have it in one
  colour (the maker's and sponsor's, or tone on tone), as real ones do.
- Fixed: a kit made from the nearest one lost a font when its number and name files had names without a `_`
  ("EFL BLACK"): one was written over the other.
- Fixed: a kit whose `config.txt` has comments after the values (`Collar=2 ; 1 to 130`) was shown and made on the usual
  models: now on its own collar, shorts and tight shirt.

## 0.4.0

- **FM mapping** (`kits --method fm` and the window): also Football Manager kit images of the **wide template** (a
  wider shirt with longer sleeves, square PNGs at any size, e.g. 200, 220, 414 or 440 pixels), recognised by their
  shape and laid on the FC'12 template before the fixed map: a thin plate spline through the two outlines and armhole
  seams matched point by point, their folds swapped for FC'12's (`fm_templates.py`, `fm_wide_folds.png`).

## 0.3.0

- `kits` command: two methods for **Football Manager 3D kits**, only in the command (not in the window):
  `--method fm27-3d` (FM26 and FM27 3D kits) and `--method fm24-3d` (FM18 to FM24): the square 3D texture is
  converted to the game's kit texture by a fixed pixel map, without crest, draft or maker's logo; other pictures are
  refused before any kit is written.
- Every method: a kit staged for a team with a kitserver folder goes whole, with **its colours** (read on the new
  texture) in `config.txt`, and a kit the team has not got (third, second goalkeeper...) is **made from the nearest
  one** with its files renamed; Deploy lists it in the team's own kit list (`order.ini`/`gk_order.ini`), before the
  competitions' lists (it went after them before). A font that cannot be written again keeps its colour.
- `kits --team-folder`: also writes `<out>\team`, the team's kitserver folder with the kits made put in.
- README: the roadmap is gone (this changelog says what changed); a **Command line** section documents the `kits`
  command (from the exe or the source, every option, photo names, methods, what it writes).

## 0.1.0

- Kits from photos: the **numbers and names read** on the new kit. When it is staged, the back numbers' and names'
  colour is checked against the back and the shorts numbers' against the shorts; where they would not read (contrast
  under 3:1) they are recoloured, in a kit colour that reads well or else black or white, and the kit is staged with
  its number and name files (DXT5 with every mip). Before, only the texture changed and the game's numbers stayed,
  mostly white.
- **FM mapping**, a new method of Kits from photos (`kits --method fm`): the shirt made from a Football Manager kit
  image (square PNG of the FC'12 template) with a fixed map from the template to the game's shirt, so stripes and
  sponsors stay straight, and the folds the template draws on every image taken away; plain sleeves up to their seam; the
  shorts and socks in the shirt's wide colours (not the sponsor's or thin lines'), all in one when it has only one; without a back photo
  the back goes on with the front's stripes, hoops or pattern, taken from under the sponsor. Pictures of another shape are refused. The other methods are
  now named **Photo mapping** (was Photos mapped) and **Drawing** (was Drawn).
- Fixed: PNG pictures with more than 1 MB of notes inside (some Football Manager kits) could not be read.
- `kits` command (`python -m flkm kits ...`): a team's kits from photos into a folder from a terminal, without the
  window; reads the game only, writes the textures, a report and (with `--preview`) preview pictures.
- Kits shown on a **Mannequin** made of the game's own 3D models (shirt, sleeves, collar, shorts, socks; read from the
  game's CPKs, never written), front, side and back, or as their **Texture**; the drawn "Folded" kit and the
  "Unrolled" name are gone (a saved view of 0.0.1 becomes the new one). The checks with Claude and the `kits` previews
  use the mannequin too.
- Kits from photos, pixel mapping, the new default method (**Method** in the dialog, remembered; `kits --method
  mapping|drawn`): the garment cut out of a photo with the U2-Net model, folds and shadows taken away, a smooth map
  from the photo to the game's model, the shirt mapped onto the game's models of the kit (the collar, shorts and
  tight kit its config.txt chooses; the mannequin shows each kit on them, goalkeepers with long sleeves); sleeves and
  long sleeves plain in the kit's main colour, the back too without a back photo; the number colour; the shorts and
  socks from their photos, else plain (shorts in the kit's darker colour with the crest and the maker's logo where
  the game's kits have them, socks in the lighter one). The drawn kits stay as the other method; Check with Claude
  is for them only. New dependencies: onnxruntime, OpenCV, SciPy.
- The exe holds the U2-Net model (fetched once by the build and checked by its SHA256; `--check-model` checks the
  exe opens it), `THIRD_PARTY_LICENSES.md` and a `licenses` folder with the third-party license texts.
- Kit versions: the game's kit kept as `default`, each kit from photos a new version (`mapping 1`, `drawn 1`, ...)
  with its photos and notes; **Version** under each kit chooses the one the game is to have (Deploy installs it,
  `· in the game` marks the one installed); **Delete a version** after asking.
- Shorts and socks colour: in Kits from photos, after the kits are made, **Shorts** and **Socks** choose one of
  the kit's colours (plain shorts with the crest and the maker's logo, plain socks) or **As made**.
- Fixed: kits in DXT3 textures (FTEX format 3, as in the English National League packs) could not be read; DDS
  files in DXT3/BC2 can be used too.
- Progress while the kits are made from photos (both methods): a progress bar in Kits from photos with the kit
  and the step it is at; the `kits` command prints it, one line per step (not in `report.txt`). The logos looked
  for on the photos are a step of their own (the bar no longer stays at 0); only the kits ticked are named.
- Fixed: striped shirts made by pixel mapping came out with broken stripes, sponsor and crest: the step that
  "straightened" the stripes mistook the edges of the letters for stripe edges, and is gone.
- Pixel mapping without a back photo: the sides of the shirt have one clean colour (hoops and gradients go on around
  them) instead of ragged patches, and the strip under the hem goes on from the shirt above it.
- Pixel mapping: the plain sleeves take the colour they have on the photo (blue sleeves on a blue and white striped
  shirt were white before); striped sleeves and sleeves the photos hardly show keep the kit's main colour.
- Pictures with a transparent background can be used as photos: they are the cut-out already (a soft shadow is left
  out), small ones are made larger.
- Fixed: a photo removed in Kits from photos (right click, **Remove photo**) came back the next time unless the
  kits were made again: the app's copy of the photo is now deleted (the user's own file elsewhere stays).
- Fixed: making only some kits again forgot the shorts and socks colours chosen for the others.
- Edit a version and Kits from photos open at once (about ten seconds before, with three kits made): the kits made
  last time are drawn when View kits asks for them, their colours are read in the background (also after Make
  kits) and about four times faster.
- Kits from photos are made in about half the time (home and away: 45 s -> 23 s), the same kits to the pixel: the
  regions of a photo are found by SciPy instead of Python loops, the kits are made at once (each in a thread of
  its own), the game's kit models are read once for the kits that share them, and with only some kits ticked the
  logos cut before from the photos of the others are kept (cut again when their photo is newer).
- Export kits (**File > Export kits (zip)…**): check teams, leagues or nations and save one zip with their kit
  folders (`SiderAddons/content/kits/...`) and a `map.txt` with their lines, to install them in another game.
- Kit sources: **Kits from** on the team page lists every source of the team's kits (the game's own, and each
  kitserver folder map.txt names for it, named by its top folder: `fan`, `_FL26Megapack`, `FotoKits`, ...);
  choosing one shows its kits and Deploy switches all the team's kits to it (the folder copied into the app's
  folder of the team, with `source.txt`). **Sources** next to the team search filters the teams by source
  (Game, FLKitsManager for the kits made from photos in the app, each kitserver source; only these sources; kits in the game now).
- A team whose kitserver folder has no kits shows the game's own (as the kitserver does).
- The arrow at the left of the menu bar (Ctrl+L) hides and shows the list of teams and competitions.
- **Help > About FL Kits Manager…**: the app's version, with links to its releases and its README on GitHub.
- Kits from photos: a tick next to each kit chooses the kits Make kits makes; the kits unticked keep the
  ones made before.
- Choosing a kit's version (or any change on the team page) keeps the page where it was: it no longer
  scrolls down by itself.
- Front and back tones: in Kits from photos, a shirt colour seen in two tones on the front and back photos gets a
  **Tone** box: the front photo's tone or the back photo's tone on the whole shirt, or as made (kept in the version).
- Save and edit kits from photos: **Save** keeps the kits made as versions without adding them to the changes
  (no Deploy); a version keeps its shorts and socks colours; **Edit a version** opens it again in Kits from
  photos with its photos and colours, to change the colours or the photos and make the kits again.

## 0.0.1

- Project skeleton: empty main window, `--smoke-test`, tests with 100% line and branch coverage, ruff, Windows exe
  built by GitHub Actions for tagged releases (PyInstaller, one folder); pushes run the tests only.
- Local exe after every commit (post-commit hook, `scripts/build.ps1`, the same script as the release).
- License: PolyForm Noncommercial 1.0.0 (no commercial use).
- Reading the game (no GUI yet): sider.ini, kitserver map, CPK archives, Team.bin, FTEX textures (DXT1, DXT5, BC7),
  the kits of each team and the team catalog.
- Team catalog by federation, country and league: leagues from the competition tables, named as the game shows them
  (CompetitionRegulation.bin for the game's leagues, the kitserver map for the ones Mod Studio adds), countries from the league code or the Mod Studio recipe, national teams by name,
  federations from Country.bin.
- Window: choose the game folder (remembered, or `--game`), team list by federation, country and league with search,
  team page with each kit folded (front and back as in the game) or unrolled, and where it comes from.
- Logos (M5): the team page shows the team's crest with Replace crest… (a PNG, DDS, JPEG or WebP picture made into
  the game's three sizes, 128, 256 and 512); a Competitions tab lists the game's competitions by federation and
  country, and each competition page shows its logo's three variants (normal, dark, white) on light and dark
  backgrounds, with Replace logo… for all of them or Replace… for one. Logos wait for Deploy like kits and go to
  `livecpk\FLKitsManager`; Undo puts them back. The competitions Mod Studio adds are named too: its cups and
  supercups by the recipe of their league, every competition of a Mod Studio league (league cup, play-offs) in the
  country of its league, the others (e.g. FL_UECL, UEFA Conference League) by
  the name Mod Studio writes in their regulation records.
- Logo packs: Import kits and logos (folder or zip) also reads the logos in a pack: pictures named as the game names
  them (the largest size of each) and pictures named after a team or a competition. A dialog shows each logo with a
  small picture and where it goes, ticks the sure ones and lets the user choose the team or competition of the
  others; the chosen logos wait for Deploy.
- Team page: the folder of the team's kits once at the top, with Open folder; each kit shows only its file name in
  that folder (`<cpk> › <file>` for a kit inside a game archive). Above it, the folder of the crest the same way
  (Crest in…, with its own Open folder); the crest shows only its file name. The competition page does the same
  for its logo (Logo in…, Open folder; each variant shows its file name in that folder).
- National teams show under their country as "National team" instead of "No league".
- View menu: larger, smaller or default text size (Ctrl++, Ctrl+-, Ctrl+0), remembered.
- File → Reload (F5): reads the game again after it changed, keeping the search and the open team.
- Replace… on each kit (`.ftex` textures): the new kit waits for Deploy, shown in orange on the team page and counted
  in the status bar; Keep the current kit / Discard all changes.
- Changes → Deploy to the game (Ctrl+D): kitserver teams get a copy of their folder in
  `content\kits\FLKitsManager` and a marked block at the end of `map.txt`; teams with kits from the game files get the
  texture in `livecpk\FLKitsManager`, put first in `sider.ini`; `.bak-<date>` copies of `map.txt` and `sider.ini`;
  nothing is written while the game runs.
- Changes → Undo last deploy: puts back every file the last deploy wrote, one deploy at a time.
- Changes → Import kit pack (folder or zip): whole kitserver kits (config.txt, texture, numbers and names) from the
  packs fans share; each team folder is matched with a game team by the pack's map id checked by name, or by name;
  a dialog shows the matches, ticks the sure ones and lets the user choose the team by id or name. Kits the team did
  not have show as new cards; a team with kits from the game files gets a kitserver folder with the pack's kits.
- Replace… also takes `.png` and `.dds` images (square, 256 to 4096 pixels): they become an FTEX texture (DXT5 with
  every mip, or the DDS's own blocks when it has every mip) with the header of the kit they replace.
- A bar (and Changes → Re-apply links) when a Mod Studio Build or another tool removed the app's block in `map.txt` or
  its root in `sider.ini`.
- Kits from photos (M6, no window yet): the photo-to-texture steps of the Kits_foto tools moved into `flkm/photokit`
  (photo, colour, logo, pattern, draft, spec, texture, build), with tests on generated photos; numpy is now a
  dependency.
- Kits from photos end to end (M6b, no window yet): the team's crest comes from the game, the maker's logo from the
  photos goes to a cache of makers (`%APPDATA%\FLKitsManager\makers`, recognised by its shape on the next teams and
  used on kits whose photo hides it), one texture per kit (p1, p2, p3, g1) staged for Deploy like Replace….
- Kits from photos window (M6c): **Kits from photos…** on the team page; photos added from files or a folder (placed
  by their names), dragged in from Explorer or a browser, or pasted (Ctrl+V), one per box (kit x part), moved between
  boxes by dragging; the kits are made in the background and shown next to the current ones, then **Add to changes**
  stages them. A new crest waiting for Deploy is used instead of the game's. The photos stay in the team's work folder
  (`%APPDATA%\FLKitsManager\photokits\<team id>`) for next time; **Clear** deletes that folder after
  asking.
  The notes under the new kits say which parts had no photo and how they were made (back: the front mirrored;
  shorts: the shirt colour; socks: the shorts colour).
  A Colours choice per kit (Auto, From the front, From the back) for front and back photos that show the same
  colours in two tones (photos from different sites); remembered in the team's work folder.
  The new kits are shown Folded or Unrolled; View photos and View kits switch between the photos and the kits made
  last (also the ones made last time), without making them again.
  The player's name and number on a back photo are left out of the kit (they were read as stripes and sponsors),
  also when they have the colour of the sleeves (black number on a back with black sleeves); a sponsor of that colour
  is found too.
- Every button has a tooltip that says what it does.
- The app logo is the icon of the exe and of its windows (title bar, taskbar).
- Deploy history (Changes → Deploy history…): every deploy, installed or undone; Go back to before a deploy (it and
  the newer ones are undone, newest first); Re-apply an undone deploy (its kits and logos wait for Deploy again);
  Clear history… deletes the records of the deploys ticked. Undo asks before putting back a file another tool
  changed after the deploy. Each deploy now keeps the kits and logos it installed.
- Claude Code (M7a): the status bar says whether the app found it (on PATH, where its installers put it, or inside
  the Claude desktop app; it must answer `claude --version`); Claude → Choose Claude Code… and Look for Claude
  Code again.
- Claude runs (M7b): the status bar adds the plan (or "not signed in"); before every run a window shows the model,
  the tokens estimated, what the app used in the last 5 hours and 7 days, the usage limits last reported by
  Claude Code and a warning when one is close; runs have no saved session, only their tools, a time limit and a
  spending cap, and are logged; Claude → Check usage limits… reads the limits with a tiny run.
- Claude runs: a run allows its own tools (--allowedTools: in -p mode Claude Code denied them) and says when Claude
  Code denied one; the model logged is the main one (not Haiku, which reads the web pages).
- Crests the game has only as a dark and a white version (32 clubs) are found and shown, and a new crest replaces
  them too; files in a CPK are found whatever the case of their name (Cádiz's crest).
- No small window flashes any more when the team changes.
- Checks with Claude (M8): Check with Claude… on a kit made from photos, and Check kits with Claude… on the team page
  (all its kits made from photos), with Sonnet or Opus: Claude compares the kits with their photos and corrects
  team.json (colours, crest and maker's logo place and size, logos found by mistake), the kits are made again, then a
  second check. Progress window: checks finished, the step running, what Claude is doing, a row per check (click a
  done one to see the team), Skip, Cancel, Resume after a usage limit; the status bar shows it too. (Claude finding
  the photos on the web was tried and dropped: the photos found were of players or other clubs, and the search cost
  up to 800k tokens a team.)
- Claude runs have no time limit and no spending cap any more: Cancel stops them (it ends Claude Code's process), and
  the app says what Claude is doing while it works.
- The kit map knows the teams whose kits Mod Studio drew itself (its "made" lines in map.txt).
