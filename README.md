<a id="readme-top"></a>

<div align="center">
  <img src="docs/images/flkm-logo.svg" alt="FL Kits Manager logo: a striped football shirt on a green pitch disc" width="96" height="96">
  <h1>FL Kits Manager</h1>
  <p><i>Every team, every kit, in one place.</i> ⚽</p>
  <p>
    <a href="#getting-started">Getting started</a>
    &middot;
    <a href="#usage">Usage</a>
    &middot;
    <a href="#development">Development</a>
  </p>
</div>

<details>
<summary>Table of contents</summary>

1. [About](#about)
2. [Getting started](#getting-started)
   - [Prerequisites](#prerequisites)
   - [Install](#install)
3. [Usage](#usage)
   - [View kits and logos](#view)
   - [Replace one kit or logo](#replace-one)
   - [Kits from photos](#kits-from-photos)
   - [Replace many: import kits and logos](#replace-many)
   - [Fantasy kits in the window](#fantasy-window)
   - [Posters in the window](#poster-window)
   - [Export kits](#export)
   - [Deploy and what the app writes](#what-the-app-writes)
   - [Claude (optional)](#claude-optional)
4. [Command line](#command-line)
   - [Kits from photos: `kits`](#kits-command)
   - [Football Manager packs](#fm-packs)
   - [Which kits every team has](#status)
   - [Fantasy kits](#fantasy-kits)
   - [Posters](#posters)
5. [Development](#development)
   - [Code layout](#code-layout)
   - [Build and release](#build-and-release)
6. [License](#license)

</details>

<a id="about"></a>

## 📖 About

A Windows app to manage the kits and logos installed in **SP Football Life 2027**:

- **Browse** the teams by federation, country and league, and see each team's kits worn by the game's own 3D
  models (front, side and back), as on a poster (shirt, shorts and socks) or as their texture.
- **Replace** one kit, crest or competition logo with a file of your choice, or many at once from a folder or a zip
  (kits and logos matched to teams and competitions by id or by name).
- **Generate** kits from photos: the photos you load go through an end-to-end script (no AI needed); with Claude Code,
  Claude can also check the kits made against their photos and correct them, for one kit or a whole team.
- **Convert** whole Football Manager 3D packs, and **list** which kits every team of the game has: from the command line
  ([packs](#fm-packs), [list](#status)).
- **Invent** kits for the teams that wear generic ones: [in the window](#fantasy-window) or from the [command line](#fantasy-kits).
- **Posters** of the kits, league by league: of the game's, [in the window](#poster-window); of a kit pack too, from the
  [command line](#posters).
- **Logos**: see and replace the crests of the teams and the logos of the competitions (finding them on the web with
  Claude comes later).
- **Deploy** the changes into the game in one step, with a backup and an undo.

The app ships no kits and no logos (only the number fonts of its fantasy kits): it reads what is installed in your game and edits it.

> What changed in each version: [CHANGELOG.md](CHANGELOG.md). The releases (exe zip) are on the
> [releases page](https://github.com/bellomo/FL-Kits-Manager/releases).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<a id="getting-started"></a>

## 🚀 Getting started

<a id="prerequisites"></a>

### 🧰 Prerequisites

- Windows 10 or 11 with SP Football Life 2027 and Sider.
- Optional: [Claude Code](https://docs.claude.com/en/docs/claude-code) signed in with your Claude subscription, for the
  features that search the web or review generated kits.

No Python is needed: the exe contains everything.

<a id="install"></a>

### 📦 Install

1. Download `FLKitsManager_v<version>.zip` from the [releases](https://github.com/bellomo/FL-Kits-Manager/releases).
2. Unzip it anywhere and start `FLKitsManager\FLKitsManager.exe`.
3. The exe is not signed: on the first start Windows SmartScreen may say "Windows protected your PC"; choose
   "More info" → "Run anyway".
4. Choose the game folder (the one with `SiderAddons`); the app remembers it. `FLKitsManager.exe --game <folder>`
   opens a folder directly.
5. View → Larger text / Smaller text (Ctrl++ / Ctrl+-) changes the text size; Ctrl+0 goes back to the system's.
6. After changing the game (kits, `map.txt`, the Mod Studio world), File → Reload (F5) reads it again.

**Updates** (from 0.13.0): as it opens the app asks GitHub whether a newer version is out, and offers it; **Help > Check for
updates…** does the same when you want. It asks before it does anything: then it downloads the version, checks it is the one
published, closes and opens again. Only the app's own files change: what else you keep in its folder, the settings, the kits
in the game and the changes waiting for Deploy stay. If something goes wrong the old version is put back. The app must be in a
folder Windows lets it write (not `Program Files`); otherwise download the zip by hand. GitHub is told nothing about you.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<a id="usage"></a>

## 🎮 Usage

<a id="view"></a>

### 👀 View kits and logos

**Teams.** The **Teams** tab lists every team of the game by federation, country and league (national teams under
their country, as *National team*); type a name or an id to search. A team's page shows:

- its crest, with the file it comes from, and its id, league, country and federation;
- every kit it wears (Home, Away, Third, goalkeepers...), on the **Mannequin** (the game's own 3D models of shirt,
  shorts and socks wearing the kit, from the front, the side and the back, on the background of the posters; the models are read from the game when it
  is opened), as on a **Poster** (the shirt as on the league posters, with the shorts and the socks beside it; goalkeepers'
  shirts have short sleeves there) or as its **Texture** (the whole square picture the game uses);
- where the files are: *Crest in* and *Kits in* give the folder once, each with **Open folder**; under each kit
  is only its file name (`<cpk> › <file>` for one inside a game archive).
- **Kits from**, when the team's kits can come from more than one source: the game's own kits (**Game**) or a
  kitserver folder, named by the folder it is in under `content\kits` (`fan` for the fan packs, `_FL26Megapack`
  for Mod Studio, `FotoKits`, ...). The sources are the folder `map.txt` gives the team, which the game uses, and
  every other folder with kits under `content\kits` that has the team's name (as in the game, or as the folder in
  use; accents and signs do not matter). Of teams with the same name, the one whose league or country is in the path;
  a folder that could be of more teams is of none. The comments of `map.txt` are not read. Choosing one shows its kits and waits for
  Deploy, which copies that folder into the app's folder of the team (all its kits from one source); for the
  game's own kits it leaves there only `source.txt` saying `Game` (the kitserver then leaves the game its kits).
  The kits made from photos stay versions of each kit (**Version**), on top of the source.

**Sources filter.** **Sources** next to the search shows only the teams with kits from the sources ticked: Game,
FLKitsManager (kits made from photos in the app) and every kitserver source found. **Only these sources**: the team has no other
source. **Kits in the game now**: the sources of the kits the game uses now, not all the ones the team has.
**Show all teams** unticks them.

**Teams waiting for Deploy.** Changes stay when the app is closed. The teams that have some are in orange in the list;
Changes → **Show the teams waiting for Deploy** (or **Only teams waiting for Deploy** in **Sources**) shows only those,
and **Show all teams** brings the others back.

**Leagues and countries** come from the game's own database (`common/etc/pesdb`), with a Mod Studio world or without:
the comments of `map.txt` and Mod Studio's files are not needed. A team in a league is under the league's country
(CF Montréal under USA); the game's made-up teams (Classics, ML Default...) have none.

**Competitions.** The **Competitions** tab lists the game's competitions by federation and country (continental and
world competitions under *International*); names and countries are those of the game's
database, for the ones Mod Studio adds too. A
competition's page shows its logo in the three variants the game uses, each on a light and a dark background:
*Normal*, *Dark* (for light backgrounds) and *White* (for dark backgrounds). Some of the game's own logos come in
only some of them; a missing one shows *Not in the game files*. *Logo in* gives the folder, with **Open folder**.

The arrow at the left of the menu bar (**Ctrl+L**) hides the list of teams and competitions, so that the kits
take the whole width, and shows it again. **Help > About FL Kits Manager…** tells the app's version, with links
to its releases (the latest version to download) and to this README.

Nothing is changed while you look: the app reads the game as Sider shows it (the livecpk folders of `sider.ini` first,
then the update and base archives).

<a id="replace-one"></a>

### 🔁 Replace one kit or logo

- **A kit:** **Replace…** under the kit takes an `.ftex` texture, or a `.png` or `.dds` image (square, 256 to 4096
  pixels; the game's kits are 2048), made into an FTEX texture that keeps the settings of the kit it replaces. Only
  the texture changes: the kit's numbers and names stay.
- **A crest:** **Replace crest…** on the team page takes a picture (PNG, DDS, JPEG or WebP; one that is not square is
  centred on transparency) and makes the game's three sizes, 128, 256 and 512 pixels.
  Some clubs have a dark and a white version of their crest in the game (most of them instead of the plain one:
  LASK, Juventus...): the page shows both, and a new crest replaces every version the club has.
- **A kit the team should not have** (a third, say): untick **Active in game** under it, and Deploy. The kit stays on the
  page with the box empty: tick it, and Deploy, to have it again. At least
  one shirt and one goalkeeper's kit stay, and the game's own kits (not in a kitserver folder) cannot be turned off. After
  Deploy, Undo gives the kit back.
- **A competition's logo:** **Replace logo…** uses one picture for all three variants; **Replace…** under a variant
  changes only that one.

A replacement is not written to the game yet: it shows as *new* (in orange) and the status bar counts what is
waiting. The button under each kit follows where the kit shown is:

| The kit shown | Button |
| --- | --- |
| waits for Deploy | **Remove from deploy**: only that one, the others still go in. It stays on the page |
| neither waits nor is in the game | **Add to deploy**: it waits for Deploy (again) |
| is in the game | the box **Active in game**: unticked, Deploy leaves the team without it |

A kit removed from deploy stays there, also after the app is closed, until the next Deploy or until you choose another:
under **Version** or **Kits from** the one marked `in the game` brings back the game's.

**Remove kit…** deletes the kit shown from the disk, for good, after asking: one of a fantasy set, a version made from photos,
one that waits for Deploy or was taken out of it, one turned off. To delete a kit the game has, turn it off and Deploy first.
It never touches the game's own kits, the folders of other packs and your own picture files.

**Keep the current crest** / **Keep the current logo** drops one, Changes →
**Discard all changes** drops them all.

### 🔢 Name and numbers of a kit

**Name and numbers…** under a kit opens a window with the player's name and number on the back, the number on the chest
and the number on the shorts. Each one can be turned on or off and has its own:

- **font:** the kit's, one of the fonts in the app, or **From a kit…**: the `.ftex` font file of any other kit;
- **colour**;
- **place and size:** the values of `config.txt` (`NameY`, `BackNumberSize`, `ShortsNumberX`...), with a slider each; the
  name also has its width and its arc, the number on the back the room between its digits, the shorts the leg.

The kit beside them changes at once, with the name and number you type. The game does not say how far one step moves a
writing: the preview was measured on pictures taken in the game, so it is close, not exact. **Add to changes** makes a
whole kit that waits for Deploy; the texture stays as it is. The game's own kits (not in a kitserver folder) have no
such button: their settings are in the game's archives, which the app never writes.

<a id="kits-from-photos"></a>

### 📸 Kits from photos

**Kits from photos…** on the team page makes the team's kits from photos of the real ones (the club's store photos
work best): one photo per box, for each kit (home, away, third, goalkeeper) the shirt from the front and from the
back, the shorts and the socks. Only the shirt from the front is needed; the notes under the new kits say which parts
had no photo and how they were made. A kit without the shirt from the front is not made (the team keeps the one it has).

**Method** (next to Make kits; remembered for the next time):

- **Photo mapping** (the default): the photos themselves are laid onto the game's own models of the kit, point by point
  (the garment cut out of the photo, its folds and shadows taken away), so prints, stripes and sponsors are the ones
  on the photos. Each kit is made on the models the `config.txt` of the kit it replaces chooses (its collar, its
  shorts, a tight kit), and shown on them. Without a back photo the back is plain in the kit's main colour; the
  sleeves are plain too, in the colour they have on the photo. Without photos the shorts are in the kit's darker colour, with the crest and the maker's
  logo where the game's kits have them, and the socks in the lighter one. A back photo is laid on as it is (a
  player's name and number on it stay).
- **Numbers and names that read:** when a kit from photos is staged (by either method), the colour of its back
  numbers and names is checked against the back, and of its shorts numbers against the shorts (contrast 3:1 at
  least); one that would not read is recoloured, in a colour of the kit where one reads well (4.5:1), else black or
  white, and the kit goes to the game with its number and name files. Backs in two strong colours (a swirl,
  pinstripes) may keep the colour they have.
- **The kit's colours and new kits:** whatever the method, a kit staged for a team with a kitserver folder goes
  whole, with its colours read on the new texture written into its `config.txt` (shirt, undershirt, shorts, socks:
  the colours the game's kit menu shows). A kit the team has not got (a third kit, a second goalkeeper kit) is made
  from its nearest kit (third from away, goalkeeper from home...), its files named for the new kit, and Deploy adds
  it to the team's kit list (`order.ini`, `gk_order.ini`), before the lists of competitions. Teams with the game's
  own kits get the texture alone, as before.
- **FM mapping**: the same from Football Manager kit images instead of photos: square PNGs of the FC'12 template (420
  pixels, the shirt from the front on a transparent background), put in the *Shirt* boxes. The template draws every
  shirt in the same place, so each point of the game's shirt is taken from a known point of the image: stripes, hoops
  and sponsors stay straight, and the folds drawn on every image are taken away. The images show neither the back nor
  the shorts and socks, which are made from the front, or from their photos when you add them. The back goes on with
  the front's stripes, hoops or pattern, taken from the cloth under the sponsor (plain on a plain shirt, and on one
  with a sponsor or a drawing there that is no pattern; hoops follow the ones seen at the sides of the front; a slanting
  pattern becomes a zigzag). The shorts and socks are
  as above; only colours in wide areas of the shirt count for them, not the sponsor's or those of thin lines, and a
  shirt with one such colour has it on the shorts and socks too. Images of another template the app knows (the *wide*
  template: a wider shirt with longer sleeves, at any size) are first laid on FC'12, matching the two outlines and
  armhole seams point by point and swapping their folds for FC'12's. Any other picture is refused with a message. No kit
  image comes with the app; the packs belong to their authors, so check their terms before you share a kit made from
  one.
- **Drawing**: the kits are drawn from the colours, logos and stripes read on the photos. Without its back the kit's
  back is the front mirrored (no back sponsor), without shorts they take the shirt's colour, without socks the
  shorts' colour. A back photo with a player's name and number works: they are left out of the kit. Drawn kits can
  be checked with Claude (below).

**Colours** (drawn kits, one choice per kit): when the front and the back photos come from different sites, the same
colours can look different on them. **Auto** keeps a back that looks of another colour (a kit really in two colours);
**From the front** or **From the back** makes the whole kit in the colours of that photo. The choice is remembered for
the next time.

Photos come in every way:

- **Add photos…** or **Add folder…**: photos named like `home_1.png`, `back_home.png`, `away_shorts.png` go to their
  box, the others to the first empty boxes;
- **drag** pictures from Explorer or a browser onto a box (or anywhere in the window);
- **copy** a picture or a photo file and **paste** it (Ctrl+V or **Paste**) into the box you clicked;
- drag a photo to another box to move it (the two swap), double-click a box to choose its photo, right click to
  remove it (the app's copy is deleted, your own file elsewhere stays).

The tick next to each kit's name (Home, Away, ...) chooses the kits to make: untick one to keep the kit made
before and make only the others (a kit can be ticked when it has a shirt photo).

**Make kits** makes the kits by the method chosen (about 20-30 seconds, the kits at once; a progress bar shows the kit and the step it is
at: the draft from the photos, the logos looked for on the photos, the maker's logo, then the shirt and
the shorts and socks of each kit, or its
drawing) and shows each new kit next to the
one the team wears now, on the **Mannequin**, as on a **Poster** or as **Texture** (the same choice as on the team page). **View photos** goes back to
the photos and **View kits** comes back to the kits made last, without making them again; the kits made last time
are there to view when the dialog opens again. The crest comes from the game (or the new crest waiting for Deploy); the kit maker's logo is
cut from the photos and kept in `%APPDATA%\FLKitsManager\makers`, so the next teams of the same maker get it even
when their photos hide it. **Add to changes** stages the kits like **Replace…**: they wait for Deploy. The photos stay
in the team's work folder (`%APPDATA%\FLKitsManager\photokits\<team id>`), and the dialog opens with them next time.

**Shorts and socks colour.** Next to each kit made, **Shorts** and **Socks** choose their colour among the kit's
colours (read from its shirt, most common first) or **As made**: the shorts become plain in that colour with the
crest and the maker's logo (drawn black or white when the kit's lighter colour would not show), the socks plain.
The kit as made is kept (`<kit>_made.png` in the work folder), so As made brings it back; making the kits again
starts from As made.

**Front and back tones.** The front and back photos of a shirt are often taken in other light, so the same colour
comes out in two tones (an orange front, a brownish back in shade). Next to the kit, a **Tone** box for each
colour seen in two tones (the front's colours matched with the back's) chooses **Front** (the back takes the front
photo's tone), **Back** (the whole shirt takes the back photo's tone) or As made. Only the texels of that colour
change: the name, number and sponsor printed on the back keep their colours, and the folds their shading.

**Kit versions.** Each kit accepted with Add to changes becomes a new version of that kit, named by its method and
numbered (`mapping 1`, `mapping 2`, `fm 1`, `drawn 1`, ...), and the game's own kit is kept as `default` (the kit as the game
has it without what the app installed). Each version keeps its texture, the photos it was made from and its notes, in
`%APPDATA%\FLKitsManager\versions\<team id>\<kit>\<version>`; the same kits accepted again are not a new version.
So you can try other photos and keep every result. Under each kit that has versions, **Version** chooses the one the
game is to have: it waits for Deploy like Replace…, and `· in the game` marks the one the game has (read from the
deploys, so it follows Undo too). **Delete a version** deletes one for good, after asking (never the default, nor the
one in the game or waiting for Deploy).

**Save and edit.** **Save** (next to Add to changes) keeps the kits made as new versions without adding them to
the changes: nothing waits for Deploy, and you can choose them later under **Version**. A version keeps the
colours chosen for its shorts and socks too (and the kit as made, `made.png`). **Edit a version** under a kit
opens one again in Kits from photos, with its photos and colours: change the shorts and socks colour, or change or
add photos and **Make kits** again; Save or Add to changes keeps the result as a new version (the one edited is
not changed).

To undo a try: **Cancel** before Add to changes stages nothing; after it, **Remove from deploy** or Changes →
**Discard all changes**. **Clear** deletes the team's work folder (the copies of the photos, the
pictures pasted, the logos cut from them, the kits made) after asking: it cannot be undone, and your own photo files
are not touched. The makers' logos stay in their cache for the next teams.

**From a terminal**, without the window, the `kits` command makes a team's kits the same way: see
[Command line](#command-line).

<a id="replace-many"></a>

### 📦 Replace many: import kits and logos

Kits and logos are often shared as packs: a folder or a zip. Changes → **Import kits and logos (folder)…** or
**(zip)…** reads one and finds out where each thing goes; a dialog lists what was found; the sure ones can be ticked
together, the others (in orange) say why they need checking. **Add to changes**: all that is ticked waits for Deploy, like
a single replacement.

- **Kits:** a kitserver folder per team, with a folder per kit (`p1`, `p2`, ... players; `g1`, ... goalkeepers) and
  its `config.txt` and textures, often with the `map.txt` lines to copy. Each team folder is matched with a game team
  by the id of those lines, checked by name (ids change between patches), or by name alone; the country and the league
  of the folders decide between teams of the same name. The teams are listed in the pack's own folders: of a pack with
  many leagues, like a fantasy release, **tick the countries, the leagues or the teams you want** (a tick on a folder takes its
  sure teams), and find them with the search. Of a pack with one league all the sure teams start ticked. Teams the
  game does not have are said, and left out: an import adds no team to the game. **Choose team…** picks
  the team by id or name. Each kit of the pack replaces the team's kit of the same kind; the team's other kits stay.
- **Logos:** pictures named as the game names them, wherever they are in the pack (`e_000186_r_l.png` is a team's
  crest, `emb_0016_w_ll.png` the white variant of a competition's logo; the largest size of each is used), and
  pictures named after a team or a competition (`Bologna.png`, `Coppa Italia.jpg`). The dialog shows a small picture
  of each; **Choose…** gives a logo to a team or a competition by id or name. A competition's logo replaces only the
  variants the pack has; a picture named after the competition is used for all three.

A pack can have kits, logos or both: the kit dialog comes first, then the logo dialog. A password-protected zip has
to be extracted first, then imported as a folder.

<a id="fantasy-window"></a>

### 🎨 Fantasy kits in the window

Invented but believable kits, in the club's own colours, for the teams that wear fake ones. **They carry real makers and
sponsors, in pairings that are invented: they may be shared for free only, with their notice, never for sale nor as real
ones** ([terms of the kits](KITS_TERMS.md)).

1. **Choose the teams** in the list on the left: right click on a team, a league or a country → `Make fantasy kits…`; or
   `Fantasy kits…` on the team's page. For more leagues at once: Fantasy → **Choose teams**, tick them (the ticks stay while you search)
   and `Make kits…`. The search finds leagues and countries too; Sources → `Only teams with fake kits` shows who needs them.
2. **The page** says, team by team, what it wears now and what would be made: only the fake kits (the real ones stay), all of
   them, or also those that are fantasy already. **`Kits`** says which of these: Home, Away, Third, Goalkeeper (its two kits
   together); a kit without the tick stays as it is. To make again only a real home shirt: `The real kits too` and the tick
   on Home alone. Nothing starts before `Start`.
3. **The same page then shows the work**: a bar for all of it; under the bar, the step it is at (getting ready, makers and sponsors, painting, building
   the files) with the team and the kit; a row for each team, the sites that do not answer (asked 6 times, then the
   sponsor is written in letters), what to look at. A team that fails does not stop the others (`Retry failed`). Closing the page does
   not stop the work: the button in the status bar opens it again. `Cancel` stops at once and keeps the teams finished.
   The **log** says all that is done and asked online, with the time. The lists of the companies, towns
   and sights of every country come with the app: only the logos are looked for online, some tens of seconds for the first team
   of a country. What is not in the app is asked to Wikidata, four questions at a time, and the answers are kept.
4. **Look at them**: click a team that is done to see its new kits beside the ones it has. `Another one` makes that team's
   kits again with other designs, `Discard` leaves them out. `Change…` sets by hand the club's colours,
   its sponsors (a name in letters, a logo from a picture of yours, none), the motif of the town and the design of each shirt; the
   choices are kept for the next times. `Make poster…` saves a picture of each league with the new kits.
5. **Accept** puts the kits among the changes: Changes → Deploy installs them, Undo takes them away. Each set accepted is also
   kept, as `Fantasy kits #1`, `#2`… with its date, in **Kits from** on the team's page: choose one, then another or the kits in
   the game, to compare them. Kits made again are one more set.
   To install only some of the new kits, press **Remove from deploy** under the ones you don't want, or choose kit by kit
   under **Version**, which has each set too. A team with only the game's own kits takes all the new ones or none (**Remove
   all from deploy**, **Add all to deploy**): the game cannot wear its own kits beside new ones. The sets stay in `%APPDATA%\FLKitsManager\fantasy_kept` (some MB
   a set) until **Delete fantasy kits**, beside the box, deletes them for good; not those in the game or waiting for Deploy.

<a id="own-sponsors"></a>

#### Your own sponsors

The sponsors can come from a folder of yours: `Sponsor folder…`, on the page before `Start`. **My folder first**: the places
your logos do not fill are for the companies the app chooses. **Only my folder**: they stay empty. Back to **chosen by the app**
the folder is not used. The makers are always the app's.

```
Sponsor\
  _World\                         for any team
  Serbia\                         for the teams of that country
    SuperLiga Srbije\             for those of that league
      74794 FK Mačva Šabac\       for that team only
        chest - Elixir.png
        sleeve - Tri.png
```

- **`Make the folders`** makes the empty ones of the teams chosen, with the right names. Countries and leagues are named as the
  app shows them (capitals and accents do not count); a team by the id its folder begins with.
- **The file's name is the sponsor's**: `Elixir.png`. The nearest folder comes first: the team's, the league's, the country's,
  `_World`. Two teams of a league never have the same one, but for what you put in a team's own folder.
- **In a team's folder the name may begin with the place**: `chest`, `back`, `top` (over the number), `sleeve`, `second` and `third`
  (below the chest's), `shoulder`, `shorts`, `shorts back`. Without one the first goes on the chest, the others where that
  team would have sponsors.
- **PNG without a background is best**; JPG and WEBP too: the white round the logo is taken away. Any size and shape: it is
  made as large as its place, and never replaced by its name in letters. From 500 pixels wide it is sharp everywhere.
- **Colours**: a logo is printed in one colour of the kit, or in its own when one would hide it. At the end of the name
  `[color]` keeps its own, `[mono]` prints it in one: `Elixir [color].png`.
- **`Check`** says how many logos are for whom, which files or folders are not used and why, and which logos may look bad.

Teams with real shirts keep their real sponsors; a sponsor set with `Change…` wins over the folder; kits already made do not
change. The files are only read: copies of the logos go in the app's data folder.

The companies of each country come with the app, as Wikidata had them when the version was made; their logos are looked for on
the web (Wikipedia, Wikimedia Commons) the first time they are needed. The answers are kept in `%APPDATA%\FLKitsManager\fantasy`.

**With Claude** (optional, off until you turn it on): `Check the kits with Claude`, before Start, has Claude look at the kits
once they are made. The page says before how many tokens it should use, and your usage limits as last known. Claude can correct a
few things only (a blurred logo, one that lost its name, a company that is no sponsor, a long name, the club's colours); the
app looks at each value, writes it in your own `corrections.json` in that folder, makes those teams again and has them
looked at once more. What stays wrong is said on the team. If a limit is reached the kits are good all the same, the teams
left say `not checked`, and `Check the others…` goes on later. `Check with Claude…` does it for one team. Kits made
like a team's real shirts are only looked at, not corrected.

**Fantasy → My corrections…** lists what you, or Claude, corrected: `Remove` takes one away, for the kits made from then on.

<a id="poster-window"></a>

### 🖼️ Posters in the window

A picture (2560x1440) for each league, with the home, away and third kit of the teams chosen, as they wear them now. The
game is only read.

1. **Choose the teams** in the list on the left, as for the fantasy kits: right click on a team, a league or a country →
   `Make posters of …`; or Poster → **Choose teams**, tick them and `Make posters…`.
2. **The page** sums up the posters, one for each league (national teams: for each zone of the world; teams of no league:
   *Other teams*), and asks how the kits are shown:

   | Option | Choices |
   |---|---|
   | Teams | when both clubs and national teams were chosen, as with a whole country: all, without the national teams, or only them |
   | What | the shirt only; shirt and shorts; shirt, shorts and socks, as they are worn |
   | Seen from | the front, the back, or both |
   | Turned a little | towards the left sleeve, to show its sponsor too; else straight |
   | Files | PNG (nothing is lost, about 4 MB a league), WebP (about six times smaller, no difference to the eye) or JPEG (about three times smaller, every program opens it) |

   The posters are saved in the folder chosen with Poster → **Folder of the posters…** (`Start`, or **Posters…**, asks for it the first time);
   one of the same teams, options and format made there before is replaced.

3. `Start` turns the page into the progress, with a bar that goes on team by team: each poster done, or failed and why, and the teams left out because they have no kits.
   `Cancel` finishes the posters begun and makes no other. Closing the page does not stop the work: Poster →
   **Posters…** opens it again. `Other options` goes back to the choices, for the same teams.
4. **Look at them** in the page, as large as the window: each poster is shown as soon as it is done, and so is the one of the row you
   click. `Back` and `Forward` go through all the posters of the folder, also the ones made before; `Play` shows them one after
   the other, 3 seconds each, until `Pause`. Maximise the window, as the app's, to see them larger. Without choosing teams: Poster → **Posters…**, also for those made with the `poster` command. The folder and the format are remembered.

The options are in the name of the file, so posters of different kinds stay side by side; with only some teams of a league,
so is their number. The first posters of a kind take longer: the game's collars are measured, once.

<a id="export"></a>

### 📤 Export kits

**File > Export kits (zip)…** puts the kits of the teams you choose into one zip, to install them in FL27 on
another computer. The dialog lists the teams by federation, nation and league, each with a check box: check
teams, whole leagues or whole nations, in any mix. **Export…** asks where to save the zip, which has:

- `SiderAddons/content/kits/<kit folder>/...`: the kit folder of each team, as `map.txt` names it (the app's
  own folders included), with its kits (`p1`, `g1`, `config.txt`, `order.ini`...);
- `map.txt`: the lines of the exported teams, to add to `SiderAddons\content\kits\map.txt` on the other
  computer.

Only the kits in the game now are exported (deployed ones, not the ones waiting for Deploy). Teams whose kits
are in the game's own files (no kit folder, shown grey) are left out: the other game has them already. The
game is only read.

**File > Export kits for Football Manager…** makes pictures of the kits instead, in a folder you choose. Check the teams, whole
leagues or nations (also the teams with the game's own kits) and what to make:

- **2D kits**: `2D\<country>\<league>\<team>\<team>_home.png`, a PNG of 420 x 420 for each kit, the shirt from the front on a
  transparent background, on the FC'12 template most FM kit packs use;
- **3D kits of FM27**: `3D\...\<team>_home_3d.png`, 2048 x 2048, with the shirt, the shorts and the socks. Not for FM26 or older: their
  layout is another. The collar is exact for the 25 collars most kits wear; the others have the strip of the plainest one.

The kits are `home`, `away`, `third`, `gk_home`, `gk_away`, `gk_third`; a fourth kit is `kit4`. FM needs to know which club each picture is
for: write a `config.xml`, or use the [`fm export`](#fm-packs) command with a table of FM ids, which writes it.

<a id="what-the-app-writes"></a>

### ✍️ Deploy and what the app writes

Changes → **Deploy to the game** (Ctrl+D) installs everything that is waiting, after showing the list:

- a kit of a team with a kitserver folder: the folder is copied once to `content\kits\FLKitsManager\<id> <name>`
  with the new kit, and a marked block at the end of `map.txt` points the team there (Mod Studio's own folders and
  lines are not changed);
- a kit of a team whose kits come from the game files, and every crest and logo: the files go to
  `livecpk\FLKitsManager`, which is put first in `sider.ini`;
- `map.txt` and `sider.ini` get a `<file>.bak-<date>` copy before their first change of the day; the game's CPK files
  are never touched;
- all the kits of a team made anew (fantasy kits): its folder in `content\kits\FLKitsManager` gets those kits only, each with a
  `fantasy.txt` that says it is an invented one, whose the logos are and that it may not be sold;
- a kit removed: its folder and its lines in the kit lists leave the team's folder in `content\kits\FLKitsManager` (a copy,
  as above: the folder it came from keeps the kit);
- every file a deploy writes is recorded (with a copy of what was there, and the kits and logos it installed) in
  `%APPDATA%\FLKitsManager\deploys`, and Changes → **Undo last deploy** puts it back; before putting back a file, the
  app checks that no other tool (a Mod Studio Build, say) changed it since, and asks when one did;
- Changes → **Deploy history…** lists every deploy, newest first, installed or undone:
  - **Go back to before this…** undoes a deploy and every newer one still installed, newest first;
  - **Re-apply** puts the kits and logos of an undone deploy back among the changes waiting for Deploy;
  - **Clear history…** deletes the records of the deploys you tick (they can no longer be undone or re-applied; the
    game files are not touched). Ticking a deploy still installed ticks the older installed ones too: going back to
    them needs it;
- better with the game closed: when it is running (or the app cannot tell) the app asks before going on, for Undo and
  Re-apply too. With the game open, a kit is seen when the game loads it again (leave the match or Edit Mode and go
  back in); a team that gets its first folder in `content\kits\FLKitsManager` also needs `map.txt` read again (key 0 in
  the kitserver's overlay), and the first file in `livecpk\FLKitsManager` a restart, as `sider.ini` is read at the start;
- a deploy that fails halfway, on a file the game keeps open for instance, puts back what it had written.
  The changes stay waiting, and the message says why. When Windows does not let the app write, it names the file: close the
  game, Sider and Mod Studio, take away its read-only tick, or start the app with **Run as administrator** (a game in
  `C:\Program Files` often needs it).

An error the app did not expect opens a window with its text: **Copy text**, and send it in an
[issue](https://github.com/bellomo/FL-Kits-Manager/issues). The app sends nothing by itself, and your Windows user folder
is written `~`.

A Mod Studio Build rewrites `map.txt` and can drop the app's block (another tool can do the same to `sider.ini`): the
app then shows a bar with two choices:

- **Re-apply** writes the app's lines again, also in Changes → Re-apply links to the app's kits;
- **Reload map.txt** reads your `map.txt` again and uses the kits it gives, now and after the next deploys. `map.txt` is
  not changed. The app's kits it does not name are set aside, not deleted (their folders are listed in
  `FLKitsManager\not_used.txt`): **Undo last deploy** or Changes → Re-apply links to the app's kits brings them back.

<a id="claude-optional"></a>

### 🤖 Claude (optional)

With the Claude Code CLI installed and signed in, Claude can check the kits made from photos against their photos
and correct them. Without Claude, everything else works.

The status bar says whether the app found Claude Code. It looks for it on `PATH`, where its installers put it
(`%USERPROFILE%\.local\bin`, `%APPDATA%\npm`) and inside the Claude desktop app (the newest version); a program
counts only when `claude --version` answers. **Claude → Choose Claude Code…** picks the program by hand (remembered),
**Look for Claude Code again** forgets it and looks again. Next to the version it shows your plan (Pro, Max...) or
"not signed in".

Before every Claude run a window shows what it will do, the model (you can choose another), the tokens it should
use (a first guess, then the median of your last runs of the same kind), what the app used in the last 5 hours
and 7 days, and the usage limits Claude Code reported at the end of the last run (5-hour and 7-day windows, how
much is used and when they reset), with a warning when one is close. Claude runs only after **Run**. A run has no
saved session and only the tools its task needs (nothing else is allowed); there is no time limit and no spending cap:
the checks are stopped with **Cancel**. **Claude → Check usage limits…**
makes a tiny run (a one-word answer with Haiku) just to read the limits. The runs are logged in
`%APPDATA%\FLKitsManager\claude_runs.jsonl` (time, kind, model, tokens; no answers, nothing personal).

#### Checks with Claude

Claude does not look for photos: you load them in **Kits from photos**, which makes the kits. Then **Check with
Claude…** on a kit drawn from photos (the **Drawing** method: kits made by the two mappings are the photos themselves,
with nothing to correct), or **Check kits with Claude…** on the team page (all the team's kits drawn from photos), with **Sonnet** or **Opus**: Claude compares each kit made with its photos and corrects what it can (the
colours, the place and size of the crest and of the maker's logo, logos found by mistake); the kits are made again and
checked once more, and what is still wrong becomes a note (a pattern, a sponsor). The kits corrected wait for Deploy
like any other change.

The progress window stays open beside the app: a bar of the checks finished, the check and the step running, what
Claude is doing right now (looking at a photo or a kit), a moving bar and the time the step has taken. Each check has a
row: waiting, working, done (green; orange with notes, in its tooltip), failed (why), skipped, cancelled. Click a check
that is done to see the team's kits. **Skip** stops the check running and goes on with the next; **Cancel** stops it
and the rest. When a usage limit is reached the checks left wait, and **Resume** starts them again after it resets.
**Close** hides the window: the checks go on and the status bar shows how far they are (click it to see the window
again).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<a id="command-line"></a>

## ⌨️ Command line

The commands work without the window, for many teams at once or in a script. They are the same from the exe
(`.\FLKitsManager.exe <command> ... | Out-Host`, in the folder of the exe: with the pipe PowerShell waits and shows what is
printed) and from the source (`.\.venv\Scripts\python -m flkm <command> ...`, see [Development](#development)):

| Command | What it does |
|---|---|
| [`kits`](#kits-command) | a team's kits from photos or Football Manager images, into a folder |
| [`fm`](#fm-packs) | whole Football Manager packs, converted |
| [`status`](#status) | the list of the kits every team has now |
| [`fantasy`](#fantasy-kits) | invented kits in place of the generic ones, step by step |
| [`poster`](#posters) | posters of the kits, league by league |

`--help` lists the commands, `<command> --help` the options of one. What they have in common:

| Option | What it does |
|---|---|
| `--game <folder>` | the folder of SP Football Life 2027 (default: the one the window uses). It is only read, except by `fantasy install` and `undo` |
| `--country A,B` | only these countries |
| `--league <name>` | only this league, as the game calls it; again for more |
| `--team 1,2` | only these teams, by id (shown on the team page) |
| `@<file>` | options from a file, one on each line (`"@options.txt"` in PowerShell); lines that begin with `#` are notes |

Together they narrow each other: `--country Italy --league "Serie BKT"`. Capitals and accents do not count; a name that is not
in the game is an error, with the nearest ones. They choose teams in `status`, `fantasy`, `poster` and `fm build`; `kits`
makes one team, so its `--team` is one id. The exit code is 0, or 1 on an error.

<a id="kits-command"></a>

### 📸 Kits from photos: `kits`

The `kits` command makes a team's kits from photos (or Football Manager kit images) without the window: to make the
kits of many teams in a script, or in a Claude session. It **only reads the game** and writes only into `--out`;
nothing is staged or deployed.

From the exe:

```powershell
.\FLKitsManager.exe kits --game "D:\Program Files\SP Football Life 2027" --team 186 --photos D:\photos\186 --out D:\kits\186 --preview | Out-Host
```

From the source:

```powershell
.\.venv\Scripts\python -m flkm kits --game "D:\Program Files\SP Football Life 2027" --team 186 --photos D:\photos\186 --out D:\kits\186 --preview
```

`kits --help` lists the options:

| Option | What it does |
|---|---|
| `--team <id>` | the team's id in the game (shown on the team page) |
| `--photos <folder>` | the photos or kit images, named by kit (below); or the team's work folder of Kits from photos (`%APPDATA%\FLKitsManager\photokits\<team id>`, its photos are in `ref`) |
| `--out <folder>` | where everything is written (made if missing) |
| `--method <name>` | how the kits are made: `mapping` (default), `fm`, `drawn`, `fm27-3d`, `fm24-3d` (below) |
| `--kits home,away,third,gk` | only these kits (default: every kit with a photo) |
| `--preview` | also writes `preview_<kit>.png`: the photos, the kit on the game's mannequin (front, side, back) and the texture side by side |
| `--team-folder` | also writes `<out>\team`, the team's kitserver folder with the kits made put in (below) |
| `--makers <folder>` | the cache of the makers' logos (default: `<out>\makers`; the window's is `%APPDATA%\FLKitsManager\makers`) |

**Names of the photos.** One kit per name: `home`, `away`, `third`, `gk`. The shirt from the front is `home_1.png`
(or `home.png`, `h1.jpg`); the back `back_home_1.png`; the shorts `home_shorts_1.png` (`hs`); the socks
`home_socks_1.png` (`hso`); the same with `away` (`a`), `third` (`t`), `gk` (`g`). Other pictures are ignored and
listed. A kit without its shirt is not made.

**Methods.**

| Method | From | In the window |
|---|---|---|
| `mapping` | photos laid onto the game's models of each kit (the ones its `config.txt` chooses) | Photo mapping |
| `fm` | Football Manager kit images of the FC'12 template or the wide one (square PNGs, the shirt from the front) | FM mapping |
| `drawn` | the kit drawn from the colours and logos read on the photos | Drawing |
| `fm27-3d` | Football Manager **3D kits** of FM26 and FM27 (square textures, 1024 or 2048 px) | — |
| `fm24-3d` | Football Manager **3D kits** of FM18 to FM24 | — |

A 3D kit is already a whole kit: it is converted by a fixed pixel map from FM's layout to the game's, without the
crest, the maker's logo or the other photos (`home.png`, `away.png`, `third.png`, `gk.png`). FM17 and older 3D kits
have another layout and are not converted; a picture that is not square or is smaller than 256 px is refused before
any kit is written.

**What it writes into `--out`:**

- `<kit>.png`: the kit's texture (2048x2048), with the work files: the copies of the photos in `ref` (and, for
  the photo methods, the logos cut from them and `team.json`);
- `report.txt`: everything it printed (the method, the team, each kit made and its slot, the kits missing, notes,
  the time), without the progress bar; the last line is the error, if any;
- with `--preview`, `preview_<kit>.png`;
- with `--team-folder`, `team\`: a copy of the team's kitserver folder (the one `map.txt` names for it) with the kits
  made put in as Deploy would install them: the numbers and names recoloured where they would not read, the kit's
  colours in `config.txt`, a kit the team has not got (a third kit, a second goalkeeper kit) made from its nearest
  one and added to `order.ini`/`gk_order.ini`. Ready to copy into a kit pack with its line in `map.txt`. A team with
  the game's own kits has no folder to copy: an error.

While the kits are made it prints a progress bar, one line per step (`[#####...............] 1/4 maker's logo`).

An example with Football Manager 3D kits, with the team's folder ready to install:

```powershell
.\.venv\Scripts\python -m flkm kits --game "D:\Program Files\SP Football Life 2027" --team 186 --photos D:\fm3d\186 --out D:\kits\186 --method fm27-3d --team-folder --preview
```

<a id="fm-packs"></a>

### 🌍 Football Manager packs

The `fm` command works on whole packs, where `kits` makes one team. The game is only read and nothing is installed.

```powershell
.\.venv\Scripts\python -m flkm fm ids --clubs D:\fm\clubs.tsv --out D:\fm\ids.tsv               # which FM club each team is
.\.venv\Scripts\python -m flkm fm scan --pack D:\fm\pack --ids D:\fm\ids.tsv --out D:\fm\list.tsv  # what the pack has
.\.venv\Scripts\python -m flkm fm build --list D:\fm\list.tsv --out D:\fm\FM3D                     # its teams, converted
```

| Step | What it does |
|---|---|
| `ids` | pairs the game's teams with FM clubs by name, league by league, and says the pairs to look at. `--clubs`: one or more tables of FM clubs (tab-separated: `country`, `comp`, `league`, `fm_id`, `name`), which you provide; `--review`: your decisions (`fl_id`, `fm_id`, `decision`: `ok` or `no`); `--manual`: pairs made by hand, a table like the one written |
| `scan` | finds a pack's 3D kits (its `config.xml` files, or images named `<FM id>_home_3d.png`) and the teams they are for; writes a list (`fl_id`, `slot`, `image`) to look at and correct, or to write by hand for a pack without ids. Only the sure pairs, unless `--check` |
| `build` | converts every team of the list: a copy of the kit folder the game uses now with the new kits put in, as `kits --team-folder` does. `--layout fm27-3d` (default) or `fm24-3d`, `--country`, `--league`, `--team` only some, `--jobs N` processes. Writes `<out>\<country>\<league>\<team>`, `<out>\map.txt` (the lines to add at the end of the game's `map.txt` once `<out>` is in `content\kits`) and `<out>\notes.txt`; teams built there before stay. A team with the game's own kits is left as it is; one with no kits at all is made with `--model <team id>`: the folder of that team is the model, with this team's kits only |
| `export` | the other way round: the kits the game's teams wear as pictures for FM, as [Export kits for Football Manager](#export) makes them. `--format 2d`, `3d` or `both` (default); `--country`, `--league`, `--team` only some; `--ids`: the table of the step `ids`, to name the pictures by FM id and write a `config.xml` in each team's folder (only the sure pairs): the folder then goes as it is into FM's `graphics` folder |
| `measure` | measures a template of 2D kit images the app does not know, from a folder of many of them (`--pack`): outline, folds and landmarks (`.npz` and the folds as `.png`), to add it to `fm_templates.py` |

The exit code is also 1 when a team of the list was not made.

<a id="status"></a>

### 📋 Which kits every team has

```powershell
.\.venv\Scripts\python -m flkm status --out D:\kits.md
```

Writes a Markdown list of every team of the game, by league, with where its kits come from (`map.txt`): Football
Manager 3D, this app, photos, fan kits, real kits of a pack, drawn by Mod Studio, fantasy, the game's own, or no kits at all (the game shows none of the team's). A team whose
real shirts were kept and only the generic ones made anew counts where the real ones come from. `--country`, `--league` and
`--team` list only some.

<a id="fantasy-kits"></a>

### 🎨 Fantasy kits

The `fantasy` command makes invented but believable kits for the teams that wear generic ones (Mod Studio's drawn kits,
a missing goalkeeper's kit...). A team with some real shirts keeps them; only its generic ones are made, with the same
sponsors, maker and number font. **They carry real makers and sponsors: to be shared for free only, with their notice, never
as real ones** ([terms of the kits](KITS_TERMS.md)). The same work is in the app's window, [here](#fantasy-window). The whole method is in
[`docs/fantasy-kits.md`](docs/fantasy-kits.md).

All the steps in one command, for a league; nothing goes into the game until `install`:

```powershell
.\.venv\Scripts\python -m flkm fantasy make --country Mali --league "Ligue 1 Mali"
.\.venv\Scripts\python -m flkm fantasy install --country Mali --league "Ligue 1 Mali"   # after a look at the sheets
```

`make` goes from the fake kits the teams wear now to the folders ready for the game, with the control sheets; it says
the problems as it goes. `--team 123,456` makes only those teams (the others of the league stay as they are),
`--redo` also the kits that are fantasy already, `--real` every kit, the real ones too; `--kits home,away,third,goalkeeper` only those named, the others stay. One by one, for a country:

```powershell
$game = "D:\Program Files\SP Football Life 2027"
.\.venv\Scripts\python -m flkm fantasy scan --game $game                       # which shirts are generic
.\.venv\Scripts\python -m flkm fantasy prepare --game $game --country Mali     # colours, makers, sponsors (web, slow)
.\.venv\Scripts\python -m flkm fantasy paint --game $game --country Mali       # the textures
.\.venv\Scripts\python -m flkm fantasy sheet --game $game --country Mali       # control sheets, to look at them
.\.venv\Scripts\python -m flkm fantasy build --game $game --country Mali       # the kitserver folders
.\.venv\Scripts\python -m flkm fantasy install --game $game --country Mali     # into the game (closed)
.\.venv\Scripts\python -m flkm fantasy check --game $game --country Mali       # are they the painted ones?
```

| Option | What it does |
|---|---|
| `--data <folder>` | the folder of the work (default: `%APPDATA%\FLKitsManager\fantasy`) |
| `--league <name>` | only this league. The other leagues prepared before stay, and count for sponsors and motifs |
| `--team 1,2` | only these teams, by id (not for `prepare`: a league's teams share out the sponsors); `paint` keeps their kits, unless `--seed` or `--alone` asks for others |
| `--jobs N` | processes at the same time (default 8) |
| `--seed N` | `paint`: the same seed gives the same pictures, another one gives other kits (default 0) |
| `--alone` | `paint`: each team by itself, whatever the others have |
| `--replay --out <folder>` | `paint`: every kit again from its memory, and says whether the pictures are the same |
| `--only shirts`, `--only keepers` | `paint`: only these kits |
| `--out <folder>` | `paint`: elsewhere than in the country's folder |
| `--offline` | `prepare`, `logo`: asks nothing on the web, uses only what was asked before |
| `--again` | `prepare`: only the logos of the teams prepared already: those the site refused are asked for again, those refused by eye go; says which teams to paint again |
| `--sponsors <folder>` | `make`, `prepare`: [your own sponsors](#own-sponsors) come first; the step `sponsors` says what is in the folder |
| `--only-sponsors` | with `--sponsors`: no others, the places left stay empty |
| `--banks` | `prepare`: banks may be sponsors too, never central banks (without it only a few financial companies are) |
| `--name`, `--file` or `--commons`, `--on-white`, `--box` | `logo`: adds a logo found by hand |
| `--close` | `sheet`: the chests beside the real shirt they were made like |
| `--dry` | `install`: only says what it would do |

**What it writes.** Everything goes into the data folder, except `install` and `undo`: `install` copies the kits into
`SiderAddons\content\kits\FantasyKits` and writes their lines in `map.txt`, in two marked blocks of their own;
`map.txt` is copied beside itself first, and nothing is written while the game is running. `undo` takes the lines out:
the teams go back to the kits they had. After a new Deploy from the window, run `install` again (its lines go last).
`prepare` asks Wikidata and Wikimedia Commons for the logos, and for the companies and towns that do not come with the app;
the questions name only the country or the company, and every answer is kept. The exit code is 0, or 1 on an error or when something is wrong.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<a id="posters"></a>

### 🖼️ Posters

The `poster` command draws a poster of every league, with the shirts of every team. Without `--folder` the kits are
the ones **the game** uses now, whatever they are; with it, the ones of **a kit pack** in a folder, installed or not. The ones
of the game are made [in the window](#poster-window) too.

```powershell
.\.venv\Scripts\python -m flkm poster --out D:\posters                                       # every league of the game
.\.venv\Scripts\python -m flkm poster --out D:\posters --country Italy --league "Serie BKT"   # one league
.\.venv\Scripts\python -m flkm poster --out D:\posters --folder D:\packs\MyPack              # every league of a pack
.\.venv\Scripts\python -m flkm poster leagues nations --out D:\posters                       # and the national teams
```

The kits just made with [`fantasy make`](#fantasy-kits), before they are in the game (`fantasy` in the path for the teams
whose kits are all invented, `coherent` for those with some real shirts):

```powershell
.\.venv\Scripts\python -m flkm poster --out D:\posters --folder "$env:APPDATA\FLKitsManager\fantasy\fantasy\Mali\install"
```

A pack's folder has a folder for each team, `<country>\<league>\<team>` (or `<league>\<team>`), with `p1`, `p2`, ... in it,
as in `content\kits`. Names like the game's get its league logo; the game is needed for a pack too (the shape of the
shirts, the collars, the logos), and is only read.

| Kind (before the options) | What it makes |
|---|---|
| `leagues` (default) | the home, away and third shirt of every team of a league |
| `nations` | the national teams, a poster for each zone of the world |
| `summary` | one large poster of all the leagues, a shirt each; of the game, only the leagues where every kit is a [fantasy](#fantasy-kits) one |
| `origins` | the fantasy shirts inspired by the towns, with where each motif comes from: `--texts` (a line for each team: `id \| motif \| place \| text`) and `--drawings` (the countries' folders in the data folder of `fantasy`; more than once, the later win) |
| `all` | all of them |

| Option | What it does |
|---|---|
| `--country`, `--league`, `--team 1,2` | only those teams; with only some teams of a league, their number is in the name of the file |
| `--whole` | with `--team`: the whole leagues of those teams |
| `--zone <name>` | `nations`: only this zone; again for more |
| `--wear shorts`, `--wear socks` | `leagues`, `nations`: the kits as they are worn, with the shorts, or with the shorts and the socks (default: `shirt`) |
| `--side back`, `--side both` | `leagues`, `nations`: from behind, or from both sides (default: `front`) |
| `--turned` | the shirts turned a little towards the left sleeve, to show its sponsor too; ` - turned` in the name of the file (as ` - back`, ` - with shorts`...), so the posters of the other views stay |
| `--missing`, `--since "2026-12-27 18:00"` | only the posters not there yet, or not made after then: to go on after a stop |
| `--badge "FIRST LINE\|SECOND LINE"`, `--title`, `--subtitle` | what the banner says |
| `--logos <folder>` | logos the game does not have, `<country> - <league>.png` |
| `--fantasy` | the pack's kits are all invented: the banner and the names of the files say so |
| `--teams <list.json>` | leagues made of teams of several folders: `{"<country> - <league>": [[<id>, "<name>", "<folder>"]]}` |
| `--format png` | the files: `png` (default, about 4 MB each), `webp` (about six times smaller) or `jpg` (about three times) |
| `--jobs N` | kits drawn at the same time (default 12) |

#### The files of the origins

`--texts` is a UTF-8 text file, a line for each team, its four fields divided by ` | ` (with the spaces). Lines that begin
with `#` are notes; the order of the lines is the order on the poster:

```text
# team id | motif | place (the title) | text
72816 | river | The Nile at Mansoura | The flowing lines are the Damietta branch of the Nile.
```

`--drawings` is a folder with a folder for each country. The `fantasy` command writes these files (`prepare` and
`paint`), they are not made by hand; in its data folder it is `<data>\fantasy`:

```text
<drawings>\Egypt\teams.json            [{"id": 72816, "motif": {"kind": "river", "why": "the Nile", "drawing": null}}]
<drawings>\Egypt\out\72816\kit.json    {"p1": {"texture": "city"}, "p2": {"texture": "plain"}}
```

- `kind` must be the motif of the team's line in `--texts`, or the team is left out; `why` must be there; `drawing` (which
  drawing of the motif) may be missing.
- The shirt shown is the first of `p1`, `p2`, `p3` with `"texture": "city"`.
- Older data folders: `teams3.json` comes before `teams.json`, and `current.txt` names the folder to use for `out`.

A team is on the poster only with both, and, for the kits in the game, if it still wears that fantasy shirt. A kit pack not
made with `fantasy` has no such data: for it there are the posters of the leagues. For one league:

```powershell
.\.venv\Scripts\python -m flkm poster origins --country Egypt --out D:\posters --texts D:\texts.txt --drawings "$env:APPDATA\FLKitsManager\fantasy\fantasy"
```

`python flkm\make_poster.py ...` is the same command. The first run measures the game's collars,
which takes a little longer. The exit code is also 1 when a poster was not made.

<a id="development"></a>

## 🛠️ Development

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -e . -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q -n auto --dist worksteal --cov=flkm --cov-report=term-missing
.\.venv\Scripts\python -m flkm
```

Development rules (test-driven, 100% line and branch coverage, no network in tests, test file names, ruff) are in
[`CLAUDE.md`](CLAUDE.md).

<a id="code-layout"></a>

### 🗂️ Code layout

| Path | Content |
|---|---|
| `flkm/cli.py` | Command line: opens the window, or runs a command (`kits`, `fm`, `status`, `fantasy`, `poster`) |
| `flkm/commands.py` | What the commands share: `--game`, `--country`, `--league`, `--team`, options from a file |
| `flkm/kits_cli.py` | The `kits` command: a team's kits from photos into a folder, without the window |
| `flkm/fm_cli.py` | The `fm` command: whole Football Manager packs, step by step |
| `flkm/fm_ids.py` | `fm ids`: which Football Manager club each team of the game is, by name and league, with the user's decisions |
| `flkm/fm_packs.py` | `fm scan` and `fm build`: the 3D kits of a pack, the teams they are for, all of them converted into kitserver folders |
| `flkm/make_poster.py` | The `poster` command ([posters](#posters)): arguments, which posters, names of the files |
| `flkm/posters/sources.py`, `league.py`, `nations.py`, `origins.py`, `summary.py` | Posters: the kits of the game or of a pack; each kind of poster |
| `flkm/posters/shirts.py`, `shirt.py`, `turned.py`, `art.py` | Posters: many shirts at once; a shirt from its texture with the game's collar, from the front; the kits worn, turned or from behind; background, lettering and banner |
| `flkm/status.py` | The `status` command: which kits every team has and from where, by league |
| `flkm/fantasy_cli.py` | The `fantasy` command: invented kits in place of the generic ones, step by step ([method](docs/fantasy-kits.md)) |
| `flkm/fantasy/job.py` | Fantasy kits for the teams chosen, from what they wear to the folders ready: progress, problems, stop |
| `flkm/fantasy/check.py` | Fantasy kits just made, looked at by Claude: what it may correct, the user's `corrections.json`, the teams made again |
| `flkm/fantasy/edit.py` | Fantasy kits: what the user sets by hand for a team, and the list of the user's own corrections |
| `flkm/fantasy/scan.py`, `workshop.py`, `painting.py`, `sheets.py`, `install.py` | Fantasy kits, the steps: generic shirts found; the data folder and `prepare`; which kits are decided together, then painted many at once; control sheets; the two blocks of `map.txt` |
| `flkm/fantasy/run.py`, `plan.py`, `colour.py` | Fantasy kits: the dice (seed) and what a run remembers; each kit's colours, recipe, shorts and socks |
| `flkm/fantasy/recipes.py`, `prints.py`, `drawn.py`, `traced.py`, `patterns.py`, `masks.py`, `variants.py`, `motifs.py`, `drawings.py`, `cloth.py`, `fabric.py`, `signs.py`, `details.py`, `paint.py` | Fantasy kits, the drawing: recipes, prints and town motifs on the shirt's own geometry, each maker's own signs, labels, seams, stars and the other small things, the cloth's grain, the finished texture |
| `flkm/fantasy/accept.py`, `kept.py` | Fantasy kits accepted: kept as one more set of the team, staged for Deploy, chosen again |
| `flkm/fantasy/answers.py`, `data/answers.zip` | Fantasy kits: the web's answers that come with the app (Wikidata's lists of every country, where the logos found are; no picture). `scripts/pack_answers.py` makes the file anew from a `brands_cache` folder |
| `flkm/fantasy/web.py`, `brands.py`, `cities.py`, `logofiles.py`, `marks.py`, `readable.py`, `crest.py` | Fantasy kits: Wikidata and Commons (answers kept), makers and sponsors by league and region, town motifs, logos made ready and placed so that they read, a real mark kept itself on cloth of another colour, the crest in one colour on some away, third and goalkeeper's kits |
| `flkm/fantasy/shirtmarks.py`, `smallmarks.py`, `coherent.py` | Fantasy kits for a team with real shirts: its sponsors and maker cut out of them |
| `flkm/fantasy/fontstore.py`, `kitfiles.py` | Fantasy kits: the number fonts (in the app, cut from real kits); the kitserver files (fine DXT5, `config.txt`, numbers that read) |
| `flkm/fantasy/sponsorfolder.py` | Fantasy kits: the user's folder of sponsors: whose each logo is, its check, the empty folders |
| `flkm/fantasy/corrections.py`, `tables.py`, `data/` | Fantasy kits: the corrections made by hand and the other tables, the fabrics |
| `flkm/icon.py` | The app icon `flkm/flkm.ico` (exe and windows), made from `docs/images/flkm-logo.svg` with `python -m flkm.icon` |
| `flkm/main_window.py` | Main window: game folder, team list, team page, Changes menu (Deploy, Undo, history, Re-apply) |
| `flkm/update.py`, `update_window.py` | A newer version of the app: GitHub's latest release, its zip fetched, checked and put in place of this one; the questions and the progress |
| `flkm/error_window.py` | Errors nobody expected, of the window and its threads: shown with a text to copy |
| `flkm/history_dialog.py` | Deploy history: every deploy, Go back to before this…, Re-apply, Clear history… |
| `flkm/team_tree.py` | Team list: federation > country > league > team, search by name or id, filter by source; the teams chosen for fantasy kits or posters |
| `flkm/team_page.py` | Team page: crest, details and kits, on the mannequin, as on a poster or as texture, Replace…, Kits from photos…, each kit's Version and kits waiting for Deploy |
| `flkm/lettering_dialog.py` | The window of a kit's name and numbers: font, colour, place and size of each, on the kit as they change |
| `flkm/photokit/lettering.py` | The name and numbers of a kit: read from its folder, changed, drawn on its texture, given back as files |
| `flkm/kit_sources.py` | Kit sources: the game's own kits, the kitserver folder map.txt gives each team and the others with its name, the kits from photos; the one in the game now, the filter of the team list |
| `flkm/kit_versions.py` | Kit versions: the game's kit kept as `default`, the kits from photos as numbered versions with their photos; the version in the game read from the deploys |
| `flkm/competition_tree.py` | Competition list: federation > country > competition, search by name, code or id |
| `flkm/competition_page.py` | Competition page: the three variants of its logo on light and dark, Replace logo… |
| `flkm/photo_kit_dialog.py` | Kits from photos dialog: photos added, dropped or pasted in boxes, kits made in the background, current and new |
| `flkm/export.py` | Export kits: the teams chosen by team, league or nation, their kit folders and `map.txt` lines in one zip |
| `flkm/export_dialog.py` | Export kits dialog: teams by federation, nation and league with check boxes; for Football Manager, the kinds of image too |
| `flkm/fm_export.py` | Export kits for Football Manager: 2D kit images and FM27 3D kits, a folder for each team, `config.xml` |
| `flkm/import_dialog.py` | Import dialog: the pack's team folders by country and league, the game team of each one, Choose team… |
| `flkm/logo_import_dialog.py` | Logo import dialog: the pack's logos, a picture of each, where it goes, Choose… |
| `flkm/pack.py` | Kit packs (folder or zip): team folders, their kits, map lines; matching with the game's teams |
| `flkm/logo_pack.py` | Logos in a pack: by game file name or by team or competition name; the files of the chosen ones |
| `flkm/staging.py` | Kits chosen to replace the game's (textures or whole kits), kept until Deploy (`%APPDATA%\FLKitsManager\staging`); the ones taken out of Deploy (`staging\aside`) and turned off (`inactive`) |
| `flkm/deploy.py` | Deploy, Undo (back to any deploy, checking for files changed since), Re-apply an undone deploy, clear the history, Re-apply links, status of the app's links |
| `flkm/claude.py` | Claude Code (the claude CLI): where it is looked for, its version |
| `flkm/claude_run.py` | A Claude run (`claude -p`, stream-json): answer, tokens, usage limits; the run log and estimates |
| `flkm/claude_dialog.py` | The window before every Claude run: model, estimate, usage, limits, Run |
| `flkm/claude_kits.py` | Checks with Claude: the kits made from photos checked by Claude, and its corrections |
| `flkm/fantasy_edit_dialog.py` | The windows of a team's choices by hand (`Change…`) and of the user's own corrections |
| `flkm/poster_view.py` | The posters of a folder, one at a time: back, forward, play and pause |
| `flkm/poster_window.py` | The page of the posters: the teams chosen, how the kits are shown, the progress |
| `flkm/fantasy_window.py` | The page of the fantasy kits: what will be made, the progress, the kits to accept |
| `flkm/claude_kits_window.py` | The progress window of the checks with Claude (Skip, Cancel, Resume) |
| `flkm/render.py` | Kit pictures from a texture in the three views: mannequin, poster and texture |
| `flkm/posters/whole.py` | The Poster view: the shirt of the posters with the shorts and the socks beside it |
| `flkm/mannequin.py` | The mannequin: the game's kit models wearing a kit (the kit's own models, long sleeves for goalkeepers), front, side and back |
| `flkm/game/fmdl.py` | The game's 3D models (FMDL): positions, texture coordinates, normals and triangles of each mesh |
| `flkm/settings.py` | Settings (`%APPDATA%\FLKitsManager\settings.json`): game folder, kit view, text size, Claude Code chosen, kits-from-photos method |
| `flkm/__main__.py` | `python -m flkm` and the PyInstaller entry point |
| `flkm/catalog.py` | Team catalog of the installed game: teams by federation, country and league, search, kits of a team |
| `flkm/game/sider_ini.py` | sider.ini: livecpk roots in priority order, Lua modules; the app's root |
| `flkm/game/kitmap.py` | Kitserver map (`content/kits/map.txt`): team id → kit folder; the app's block |
| `flkm/game/process.py` | Whether the game is running |
| `flkm/game/cpk.py` | CRI CPK archives, read only |
| `flkm/game/files.py` | Where the game takes a file from: livecpk roots, then `download/`, then `Data/` CPKs |
| `flkm/game/pesdb.py` | Database tables: WESYS unpacking, teams, competitions and their names, entries, countries |
| `flkm/game/ftex.py` | FTEX textures (DXT1, DXT3, DXT5, BC7) decoded to images |
| `flkm/game/ftex_write.py` | FTEX textures written from blocks, images (DXT5 with mips) and DDS files; kit textures |
| `flkm/game/kits.py` | Which kits a team wears (kitserver folder or game files) |
| `flkm/game/logos.py` | Team crests and competition logos: their game files, the one the game uses, new ones from a picture |
| `flkm/photokit/cutout.py` | Pixel mapping: the garment cut out of a photo (its transparent background, else U2-Net with onnxruntime, GrabCut without the model), white balance |
| `flkm/photokit/deshade.py` | Pixel mapping: folds and shadows taken away from a garment photo, its printed parts found |
| `flkm/photokit/smoothmap.py` | Pixel mapping: a smooth, nearly affine map from the model to the photo, robust to bad points |
| `flkm/photokit/mapping.py` | Pixel mapping: a kit's shirt from its photos (torso and back from the photos, plain sleeves and long sleeves, number colour) |
| `flkm/photokit/back.py` | FM mapping without a back photo: the back from the low part of the front (stripes, hoops, pattern; a low sponsor left out) |
| `flkm/photokit/fm.py` | FM mapping: the shirt's front from a Football Manager kit image by a fixed map; which images are of the template (their folds in `fm_folds.png`) |
| `flkm/photokit/fm_templates.py` | FM mapping: images of other FM templates (the wide one, folds in `fm_wide_folds.png`) known by their shape and laid on FC'12 by a warp through matching landmarks |
| `flkm/photokit/fm_measure.py` | `fm measure`: the outline, folds and landmarks of a new FM image template, from many of its images |
| `flkm/photokit/fm3d.py` | `kits --method fm27-3d/fm24-3d`: Football Manager 3D kits converted to the game's texture by a fixed pixel map per FM version (`fm3d_fm27.npz`, `fm3d_fm24.npz`); the game's texture to an FM27 3D kit (`fm3d_to_fm27.npz`) |
| `flkm/photokit/kitfolder.py` | A new texture as a whole kitserver kit (every method): fonts that read, the kit's colours in `config.txt`, a kit the team has not got made from the nearest one; `kits --team-folder` |
| `flkm/photokit/uvraster.py` | Pixel mapping: the game's kit models in texture space and in a front or back view |
| `flkm/photokit/outline.py` | Pixel mapping: a shirt's outline and landmarks (neck, shoulders, sleeve tips, armpits, hem) |
| `flkm/photokit/kitcolours.py` | Pixel mapping: the kit's main colour, number colour and the pair for plain shorts and socks, from the seen torso front |
| `flkm/photokit/numbers.py` | Kits from photos: the colour of the back numbers, names and shorts numbers checked against the new texture and recoloured where they would not read |
| `flkm/photokit/fill.py` | Pixel mapping: texels no photo saw filled (mirror, stripes, zone colour; the sides and hem without a back photo) |
| `flkm/photokit/lower.py` | Pixel mapping: shorts (the flat front mapped onto a flat-lay photo) and socks (colours by height) from their photos, else plain in the kit's colours with the crest and the maker's logo on the shorts |
| `flkm/photokit/photo.py` | Kits from photos: what a photo shows (from its file name), where the garment is on it |
| `flkm/photokit/colour.py` | Hex colours, colours measured on a photo (body, sleeves, collar), contrast |
| `flkm/photokit/logo.py` | Logos on a shirt photo (maker, crest, sponsors): found, cut out with their colours, measured |
| `flkm/photokit/pattern.py` | Stripes, panels and blocks of a shirt from its photos, as rectangles of the texture |
| `flkm/photokit/draft.py` | A team's `team.json` drafted from its photos: colours, logo positions, pattern |
| `flkm/photokit/spec.py` | `team.json` expanded into one texture spec per kit: where each logo goes |
| `flkm/photokit/texture.py` | A 2048x2048 kit texture painted from a spec (zones in `kit_zones.png`) |
| `flkm/photokit/build.py` | The textures of a team folder in one call |
| `flkm/photokit/maker.py` | Makers' logos cut from photos, kept in `%APPDATA%\FLKitsManager\makers` and recognised by shape |
| `flkm/photokit/team.py` | A team from its photos: crest from the game, maker from the cache, the kits mapped or drawn, textures staged for Deploy |
| `flkm/photokit/models.py` | The game's kit models a kit is worn on, from its `config.txt` (collar, shorts, tight kit), and their meshes |
| `tests/` | One test file per module, `test_rule_*.py` for repository rules |
| `tests/fake_cloth.py`, `fake_real.py`, `fake_fantasy.py` | Made-up cloth, real shirts and a small game for the tests of the fantasy kits |
| `tests/fake_claude.py` | A fake Claude Code for the tests: it answers what the real one answers (and can wait to be cancelled) |
| `scripts/pack_answers.py` | Makes `flkm/fantasy/data/answers.zip` anew from a folder of kept answers (`brands_cache`) |
| `scripts/build.ps1` | Builds the one-folder exe with the U2-Net model and the license notes, and smoke-tests it (local hook and release) |
| `flkm/buildfiles.py` | For the build: the U2-Net model fetched once and checked by its SHA256; the packages' license files |
| `scripts/hooks/post-commit` | Local build after every commit |
| `.github/workflows/build.yml` | Tests on every push, exe and release on tags |

<a id="build-and-release"></a>

### 📦 Build and release

GitHub Actions runs the tests on every push and pull request. The exe (PyInstaller, one folder) is built only for a
release, on the commit we choose: set the version (`flkm/__init__.py`, `pyproject.toml`, `CHANGELOG.md`), then tag
that commit and push the tag; the workflow publishes `FLKitsManager_vX.Y.Z.zip` as a release:

```powershell
git tag v0.0.1 <commit>
git push origin v0.0.1
```

Locally the exe is rebuilt after every commit, so each commit can be tried at once: the post-commit hook in
`scripts/hooks` runs `scripts/build.ps1` in the background (the commit does not wait), which builds
`dist\FLKitsManager\FLKitsManager.exe` and smoke-tests it; the log is `build\last-build.log` (close the app first, a
running exe cannot be replaced; what you saved beside the exe stays). Enable the hook once per clone, or build by hand:

```powershell
git config core.hooksPath scripts/hooks
.\scripts\build.ps1
```

The exe holds the U2-Net model of kits from photos (`u2net.onnx`, 168 MB, not in the repository): the build uses the
copy in `flkm\photokit\models` when its SHA256 is the expected one, else fetches rembg's published copy once and
checks it (`python -m flkm.buildfiles model`); a file that does not match stops the build. The build then checks
that the exe opens the model (`FLKitsManager.exe --check-model`), and adds `THIRD_PARTY_LICENSES.md`, `KITS_TERMS.md` and a
`licenses` folder (the license files of the packages the exe holds, and the GPL-3.0, LGPL-3.0 and Apache-2.0 texts).
Run from the source without the model, kits from photos cut the garments out with GrabCut.

<a id="license"></a>

## 📄 License

[PolyForm Noncommercial 1.0.0](LICENSE.md): the source is public and you may use, change and share it for any
noncommercial purpose (personal use, hobby, study, non-profit organisations), keeping the `Required Notice` line.
Commercial use, such as selling the app or using it for profit, is not allowed. This makes the project source
available rather than open source in the OSI sense.

**The kits made with the app** have terms of their own, [KITS_TERMS.md](KITS_TERMS.md): they may be used, changed and
shared for free only, never sold. Names, crests and logos are the property of their respective owners, and no rights to
them are given.

The exe also holds third-party software and the U2-Net model, each under its own license: see
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

<p align="right">(<a href="#readme-top">back to top</a>)</p>
