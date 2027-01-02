# OWCS Comp Tracker: notes for coding agents

Static site (GitHub Pages, no build step) plus a Python pipeline. Start with
README.md; HANDOFF.md is the long history, newest entry first.

## Code graph (graphify)

A local knowledge graph of the code, from the graphify skill in
`.claude/skills/graphify/` (Apache-2.0, see its LICENSE and NOTICE).
The graph itself is not committed; build it when you need it:

    uv tool install graphifyy          # once per machine
    graphify extract . --code-only     # ~15 s, local AST only, no API key
    graphify update .                  # after code changes

`.graphifyignore` keeps data, reports, images and vendored files out.

Then `graphify query "<question>"`, `graphify explain "<name>"`,
`graphify affected "<name>"` and `graphify path "<A>" "<B>"`.

What it sees well: the Python pipeline (`pipeline/`), and calls inside one
JS file. What it misses: the site's JS hangs everything on one global
(`P.heroFace = ...`, `P.tierStats`), so calls BETWEEN JS files, and which
page loads which data file, are not in the graph. `core.js`, `sources.js`
and `charts.js` come out with no symbols. For those, grep for `P.<name>`
and read each page's `<script>` list.

## No text about how the site works

Owner's rule (2026-12-05): public pages carry no ledes, notes, badges or
sections that explain the site, its data sources, its method or its
pipeline ("Pro data", "read off the broadcast", "the spreadsheet records
no dates", Elo explanations, "About these numbers"). Show the data and
short labels only. Pipeline detail is for admins (`P.isAdmin()`).
"Biggest drop" on the rankings shows only for a top-8 team.

Source labels are admin-only too (owner, 2026-12-05): `P.srcBadge`,
`P.reconBadge`, `P.extProvenanceLine` and `P.sampleNote` draw nothing
unless `P.isAdmin()`, and no public table has a Source column. Never use
a source badge as the only text of a label. Say "N maps", never "N pro
maps".

The only exception (owner, 2026-12-07): Help ends with a credit line
linking the community spreadsheet and its editor (@pthandley32), just
above "This site was made using AI." Keep it; add no other source text.

## Brand: StatSparrOW

The site's name is StatSparrOW; the header and footer wordmark reads
STATSPARROW, one word with no space, tracked tight (owner, 2026-12-06).
The logo is the mint sparrow redrawn from the owner's artwork;
`desktop/build_icon.py` writes every icon and `pipeline/test_brand.py`
guards them (docs/BRAND.md). The owner renamed the repository to
`cvree/StatSparrOW` on 2026-12-06, so the site is at
https://cvree.github.io/StatSparrOW/. Do not rename data identifiers or
the Windows app's install names (OWCSCompTracker.exe and so on).

## Header, Help and footer type

Owner, 2026-12-25: the old top bar, Help button, "+ Broadcast VODs" line
and disclaimer read as AI slop. They now use the slanted Saira Condensed
italic (`--f-slant`); the current page is a full-height slanted blue plate
and Help is a `?` key prompt (docs/DESIGN.md, "The header"). Do not go
back to rounded pills, outlined buttons or mono caps there.

## Motion switch and depth gradient

Help → Settings → Motion graphics (owner, 2026-12-06) is OFF by default
(owner, 2026-12-07; turning it on stores `owcs.still` = "0"). Off means
nothing moves (owner, 2026-12-07: "remove all motion graphics from the
default site view; as not laggy and optimized as possible", for players
on modest machines): `html.still` in `owcs.css` cuts every animation and
transition to a frame and drops backdrop blur; `P.motionOff()` in
`core.js` skips count-ups, the region switch's FLIP (`P.morph`) and the
S tier cards' tilt, parallax and pointer listeners. On brings all of it
back. Anything new that moves must stop under `P.motionOff()` or
`html.still`, and the default view must stay cheap to paint. The
device's own reduced-motion setting still stops everything.

S tier card art (owner, 2026-12-07): Genji is the reference for clarity
and brightness. `pipeline/tone_hero_cards.py` lifts the dark splash art
toward it and bakes the result into `cut.webp` and `card-bg.webp`; run it
after `build_hero_cutouts.py` (`test_tone_hero_cards.py` fails until you do).

The S tier card light is deliberately faint and wide (owner,
2026-12-07: "utterly more blended and less intense"); do not brighten
`.hm-hero__sheen` or `.hm-hero__focus` again. The cards' layers are
1280 px, from `pipeline/upscale_hero_cards.py` (Real-ESRGAN x4 to
`card-hd.webp`) and then `pipeline/build_hero_cutouts.py`.

Every blue page deepens toward the navy footer as it scrolls (owner,
2026-12-07: "the same blending on every page"; the Depth block in
`owcs.css`). On pages without zones, text straight on the blue below
the title is WHITE (`--on-blue` is redefined on `main`); the title
block keeps lead blue and navy ink. On Meta and Heroes a blue zone holds
lead blue for its first 280px and deepens behind cards only. Never put
small text on the deep part of a zone.

## Admin mode takes a code

Owner, 2026-12-07: no link or URL opens admin mode; it takes the admin
code, typed anywhere on a public page or into the box an admin page
shows when locked (`P.enterAdmin` in `core.js`, `buildAdminCode` in
`shell.js`). Only a salted SHA-256 of the code is in the repository.
Never write the code itself in a file, a commit message or a test (the
browser test reads it from `OWCS_ADMIN_CODE`). Admin pages must check
`P.isAdmin()`, not only `P.isAdminPage()`, before showing admin detail.

## How it works is minimal

Owner, 2026-12-07: `how-it-works.html` is three short steps and a
thank-you line, with no eyebrow, lede or jargon. Do not grow it back.

## Heroes: OWCS or Ranked

Owner, 2026-12-07. Heroes (`tiers.html`, `page-tiers.js`) opens with a
Data select (OWCS, Ranked; `?data=ranked`). Ranked is Blizzard's hero
rates, always PC and always Competitive Role Queue: never add Console or
Quick Play. It shows only pick, win and ban. Never draw an OWCS number
under the Ranked label: in Ranked the time buttons hide, Tier list and
Comp tiers are disabled, and heroes open the Ranked dialog (`ranked.js`).
Data from `pipeline/ranked_rates.py` and the daily `ranked-rates.yml`;
the source line is admin-only.

Role is a listbox with Blizzard's subroles (`listbox.js`; native select
on phones). The hero → subrole mapping lives in `SUBROLES` in
`pipeline/hero_roles.py`; a new hero needs one, and
`python3 pipeline/hero_roles.py --write-js` regenerates
`assets/data/hero_subroles.v1.js`. Show a role as `P.roleLine(id)`
("Damage · Flanker") where it reads cleanly.

## A new season or hero

Season: a line in `assets/data/patches.v1.js` (`season` too; no line for a
6v6-only patch) and a fresh `assets/data/patch_changes.v1.js` (5v5 numbers from
Blizzard's notes), drawn on hero pages and in the Ranked dialog by
`patchchanges.js`. Maps older than the newest season are labelled with theirs
("Season 5") in the range bar until an OWCS match is played in it.

Hero: `pipeline/sample_data.json`, `SUBROLES`, `HERO_SLUGS`
(`build_hero_official_assets.py`), `config/external/aliases.json` (bump
`version`), `data/heroes_aliases.json` and a row in `data/owcs.sqlite`; then
`hero_roles.py --write-js`, `export_data.py`, `export_data.py --public` and
`sheet_sync.py rebuild`. Pushing the slug runs `hero-art`, which commits the
art; then run `upscale_hero_cards.py`, `build_hero_cutouts.py` and
`tone_hero_cards.py` with `--hero-id`.

## Tab titles

Owner, 2026-12-07: a tab reads "Sparrow" plus the section ("Sparrow
Meta", "Sparrow Heroes", "Sparrow Ana"), at most 24 characters in the
HTML. Set titles from JS with `P.setTitle`, never `document.title`. The
StatSparrOW metadata (application-name, og:site_name,
apple-mobile-web-app-title) stays.

## Practice

`practice.html` (owner, 2026-12-27), last in the main nav: workshop codes,
what each practices, and an estimated rank for the level you reached. Codes
are kept by hand in `assets/data/practice_codes.v1.js`; read a code's own
workshop.codes page before adding it. Only codes whose creator numbers the
difficulty are rated. No real scores by rank exist: `cuts` is the creator's
scale split evenly over the nine ranks, so the page must keep saying
"Estimated rank" until there is real data.

## Fight maps

`fights.html` (owner, 2026-12-24: "put it up", "a somewhat hidden tab"):
linked only from the footer and search, never the main nav. Where each
hero and comp plays, how far from the point, and whole rounds played back
beside the VOD, on floor plans drawn by us in `layouts/fightmap/<map>.json`
(never someone's map picture). The hero picker is the distance chart; keep
it one control. Data from `pipeline/fightmap/build.py`:
`reconstruct.py` places the camera, `merge.py` joins builds of one map,
`hud.py` reads score, deaths and payload, `who.py` reads the player and
the ten heroes; `stages.py` splits rounds, fights and stages. The slow
steps run in the manual `fightmap` workflow.

A point shows only when its positions line up with its plan: Nepal's
Village does, Shrine and Sanctum do not yet, because the 3D build folds
their mirrored halves together. Route 66 folded too: it has the same stone
gate twice, so its frames are matched only with frames at a similar payload
progress (`reconstruct.py --payload`). Before trusting a build, look at
frame pairs it puts on one spot, and trace the payload: its path must not
cross itself and must meet the gates at the checkpoints. An Escort plan
(`route66.json`) holds that path as `route` (the payload's place at every
1/40 of its track); distances are from the payload where it was then, and
playback and each stretch close in on it. Scale: ordinary heroes run 5.5 m/s and
their eyes are 1.6 m up; both must agree.

On a Hybrid map (`neonjunction.json`) the HUD's track opens with the capture
point: `capture` is its share, and `route` is the road after it. Distances
run from the point until it falls, then from the payload. Its stretches were
built apart and joined with `merge.py --main neonjunction-leg2 --metre 6.6
--least 0.72 --trust neonjunction-leg1:0:0.385`; past that, leg1 folds. To
place the payload, use only attackers seen while it moves.

## Other project skills

Each is vendored in `.claude/skills/` with its licence and a SOURCE.txt
naming the upstream commit.

- **impeccable** (Apache-2.0): design review and lint. `PRODUCT.md` is its
  product record; deliberate exceptions are in
  `.impeccable/critique/ignore.md`. CI runs
  `npx impeccable@4.13.2 detect` on the public pages as an advisory step.
  Telemetry is off (`.impeccable/config.json`).
- **diagram-design** (MIT): layout rules for diagrams. The season map on
  Matches (`seasonMap` in `assets/js/app/schedule.js`) follows it.
- **humanizer** (MIT): for user-facing copy and text the JS writes (hero
  blurbs in `page-tiers.js`, comp hover cards in `tierui.js`, page ledes).
  Rewrite for plain sentences; never change a number or a claim.

## The Meta page is approved: keep it as it is

The owner likes the Meta page (`index.html`, the first nav entry) as it
stood on 2026-12-05, commit 2977d5b (restore its files with
`git checkout 2977d5b -- index.html assets/js/app/page-home.js assets/js/app/page-maps.js`).
Screenshots: `docs/screenshots/meta-page-approved.jpg` (desktop, full
page) and `docs/screenshots/meta-page-approved-phone.jpg`.

From top to bottom it is: the pinned time range (24 hours, 7 days,
30 days, Custom; no Auto button, owner 2026-12-25, but it opens on the
shortest window with 60+ maps; windows with no maps
give way to longer ones, docs/TIERS.md; Custom opens suggestions: this patch, last patch, 48 h,
72 h, 14/60/90 days, then dates) with the region buttons and the map
count on the same bar, nothing above them; S tier (big hero art cards by
role, "Also strong" lists); Most banned; Best comp per
map (two map cards a row, with map search and mode filter); Upsets and
big wins; Player POVs.

On 2026-12-06 the owner asked for: regions, "N maps" and the "30 days /
Patch" widen chips moved into the range bar right of the time buttons
(`regionButtons` in `timerange.js`; a select on phones); "S tier right
now" → "S tier"; bigger section titles site-wide; hover cards wait
~0.75 s and never open while scrolling; the duplicate "Bans for every
map →" link and the POV lede cut. The approved screenshots predate this.

Later on 2026-12-06: "Upsets and big wins" became "Upsets", and the
Broadcast VODs fold is one faint line tagged "In progress".

On 2026-12-07 the owner asked for filters on Player POVs (`povfeed.js`):
All Heroes, All Players, All Teams, All Tournaments as dark rounded
selects, two per row on phones, one quiet "Newest first · N videos" line
under them. The list is newest first. A POV's heroes come from
`pipeline/pov_heroes.py` (the spreadsheet's listing for that player in
that series).

Also on 2026-12-06 the owner asked for the S tier hero cards by name: the
hero cut out of the art and slid against the scene behind (parallax,
`cut.webp` + `card-bg.webp` from `pipeline/build_hero_cutouts.py`),
brighter art, the dark pushed to the corners instead of the bottom
middle, and the hero sharper under the pointer's light.

A hero clicked on it opens in a dialog on the same page
(`assets/js/app/heroview.js`), never a new screen (owner, 2026-12-05).
Its hero cards carry no "Best with & against →" hover label (owner,
2026-12-05): hover hints in a card's corner are rare, kept only for
something surprising or strongly positive. Users figure the site out.

Do not change its layout, sections, order or card designs unless the
owner asks for it by name. Data refreshes, bug fixes and site-wide
changes (shared CSS in `assets/css/owcs.css`, `core.js`, `tierui.js`)
are fine, but compare against the screenshots before pushing, and say so
if the Meta page would look different.

Its colours changed on 2026-12-05, at the owner's request: the site is
built around electric blue #218FFE (docs/DESIGN.md rule 0). The Meta
page reads blue opening (time range, S tier) → ice-white Most banned →
blue Best comp per map → navy Upsets and POVs, from `zone zone--blue`,
`zone--ice` and `zone--navy` on its sections and `class="opens-blue"` on
its body. Layout, sections, order and cards did not change. The colour
references are `docs/screenshots/meta-page-blue.jpg` and
`meta-page-blue-phone.jpg`; the `-approved` ones still show the layout.
Restoring index.html from 2977d5b drops the zone classes: put them back.

Every other public page is blue too (owner, 2026-12-06: "make all pages
have this bluer background like the Meta and Hero tabs"): `body.opens-blue`
plus the "Blue pages" block in `owcs.css` (docs/DESIGN.md, the rhythm).
Navy cards and panels sit on the blue; small text straight on the blue is
navy. A new public page gets `class="opens-blue"` on its body. Those rules
skip `.zone` sections, so they never touch Meta or Heroes (the Hero tab
was renamed Heroes on 2026-12-06).

On 2026-12-05 the owner had the intro paragraph, the "▲▼ compare with"
note, the "New here?" welcome strip and the "How to read the cards"
legend cut as wasted text, then the eyebrow and big "What's winning
right now" heading (kept only as a visually hidden h1), Jump to and the
"Pro data" badge. Do not bring them back. The screenshots
predate that cut. Its own code is `index.html`,
`assets/js/app/page-home.js` and `assets/js/app/page-maps.js`.
