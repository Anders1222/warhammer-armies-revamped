# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Warhammer Armies Revamped (WAR): a new edition of Warhammer fantasy battles,
built on the Warhammer Armies Project army books, which were re-typeset from
their published PDFs into Typst and are published to GitHub Pages. Each army
book's source is now data, `src/<slug>.json`, which the Typst template sets.
`README.md` is being rewritten for the new edition and is empty for now; the
old README, which explained *why* the pipeline is shaped the way it is, is in
git history at commit f40f962. This file covers what you need to work in the
repo without re-deriving it.

## Commands

Requires the `typst` CLI on `PATH` (or `TYPST=` pointing at it) and, for
anything under `extract/`, Python 3.11+ with `pymupdf`. There is no package
manifest and no test suite; the verification scripts below are the tests.

```bash
# Compile the corpus: every book on build/render.json, in parallel, into out/.
# It is what CI does, with the same two flags, so a local render is the one
# that will publish. A compile error stops it with the diagnostic, exit 1.
python build.py
python build.py skaven dwarfs     # two books
python build.py --site            # and assemble _site/ for check_site.py

# Compile one book by hand. Both flags matter: --ignore-system-fonts makes the
# local render byte-identical to CI's, --root . resolves the /assets paths.
typst compile --ignore-system-fonts --root . src/lizardmen.typ out/lizardmen.pdf

# Rebuild site/index.html and build/render.json from the books in src/.
# Run this after adding, removing or renaming a book, or changing its meta
# (#book-meta in the rulebook) — CI walks render.json and compiles nothing
# that is not in it.
python emit.py

# Export the whole edition for the army builder
# (dkma26709/Warhammer_Calculator_Edition) as the folder it reads a system
# from, into build/war/: three system files and two per army
# (docs/faction-files.md), mapped from the formatVersion 2 bundle
# (docs/format.md), which --bundle path.json also writes. --check is its gate:
# the bundle holds every record the source declares, string fields
# byte-identical, every option line in optionGroups once, the option lines'
# typed keys and units' limits rebuilding what the classifier derives, every
# line on the rendered page in out/ (so build first), and conforms to
# schema/war.schema.json; the builder's files hold all of it, conform to
# schema/builder.schema.json and pass the builder's own data tests. It then
# prints the build report. Needs pymupdf.
python export.py --check

# The files ship by copy, on a release, not from here: build/ is gitignored
# and the builder commits its copy so its tests run against the files it
# ships. --out overwrites only the files the export writes; the builder's own
# core-rules.json and troop-types.json stay. One command, so the gate always
# runs with the copy:
python export.py --check --out ../Warhammer_Calculator_Edition/Warhammer/wwwroot/data/war

# Import a new book (one-off, needs the source PDF; see "Never re-import").
python extract/batch.py "path/to/Rules" "path/to/Warhammer - Lizardmen 3.0.pdf"
python extract/to_book.py lizardmen
# to_book.py still writes the #entry/#field sequence form. This rewrites those
# entries as #unit(..) records; it renders identically, so the check is a
# byte-compare of the PDF before and after.
python extract/to_records.py src/lizardmen.typ
# Both still write a Typst book, not the JSON. This moves one to
# src/<slug>.json and its stub: any Typst army book at --ref (by default
# aa50ea2, main before the move), never the working copy, listing in
# build/faction-src/normalised.txt every line it changed by design. It
# refuses a book whose JSON exists unless --force (see Invariants).
python extract/to_faction.py albion

# The three verification gates. Zero tolerance on all of them.
python extract/coverage.py "path/to/book.pdf" build/lizardmen.json   # words lost
python extract/welds.py build/lizardmen.json                         # words welded
python extract/roundtrip.py lizardmen --source "path/to/book.pdf"    # rendered PDF vs source
```

`batch.py` skips a book whose JSON is newer than its PDF; `--force` re-extracts.

## Architecture

**`src/` is the source of truth and nothing regenerates it.** Each army book
is one data file, `src/<slug>.json` — its meta, its chapters in page order,
every unit, item, upgrade, spell and rule, its credits — in the format
`docs/faction-source.md` sets out, and `src/<slug>.typ` is a two-line stub,
`#show: faction.with(json("<slug>.json"))`; `faction` in `src/template.typ`
checks the file and writes every page from it, the cover, colophon and
contents included. There is no manifest listing the books and no generator to
re-run. Adding a unit means copying the unit above it in the JSON and editing
the values. The rulebook is the one book still written in Typst,
`src/rulebook.typ`, and its data is one file, `src/core-rules.json`, in
seven sections — its special rules under `special-rules`, its common magic
items under `magic-items`, its eight lores under `spells`, its troop types
under `troop-types`, its weapons and armour under `weapons`, its to-hit,
to-wound and save charts, as formulas, under `rolls` and its army composition
limits and duplicate choices under `composition` — which the book reads once
with `json()`. Those files are hand-edited source too, not generated output.

Four things read *out* of that, none write back into it:

- **`emit.py`** runs `typst eval` against every `src/*.typ`, querying each
  book's `<book-meta>` and counting its own headings, and writes
  `site/index.html` and `build/render.json`. `site/index.html` is **generated
  output** — edit `emit.py` and `site/style.css` (which it inlines), never the
  HTML. Books declare their own allegiance, so emit fails loudly on a book with
  no `align:` rather than silently filing it nowhere.
- **`.github/workflows/publish.yml`** walks `build/render.json` on push to
  `main` and compiles each id with the same two flags as above. It has only the
  Typst compiler — no Python, and never the source PDFs — so anything Python
  produces must be committed before it can ship.
- **`extract/rule_nodes.py` / `item_nodes.py`** write memory-graph nodes for
  an external consumer. `rule_nodes.py` reads the special rules from
  `special-rules` in `src/core-rules.json` and the troop types from its
  `troop-types`; the common magic items are in its `magic-items`, which
  `item_nodes.py` does not read yet — it still looks for priced `#namecost`
  lines in `src/*.typ`, which no book has had since items became records, so
  it finds none. They preserve hand-written `## Traps` sections across
  regeneration — don't clobber those.
- **`export.py`** runs `typst eval` against every book, builds the edition
  as one formatVersion 2 bundle in memory, and writes it for the army
  builder as the builder's own per-army files. It parses no Typst: every record
  (`unit`, `magic-item`, `upgrade`, `spell`, a `namecost` head) drops a
  `<meta>` metadata element as it renders, and `balanced-columns` and
  `two-columns` drop their body, so the chapters with no record form (an
  army's special rules, the rulebook's prose) are cut at their heads from
  that. The template is the schema: a new `UNIT_FIELDS` key is exported
  without touching the script. The metadata is invisible on the page, and
  a template change there must stay so — prove it with `render_glyphs.py`.
  The gate holds an army book's records to its source, `src/<slug>.json`:
  each string field as the template prints it, each option line in its stock
  wording. The export proper still reads the rendered metadata, not the JSON.
  The formatVersion 2 additions live in **`exporter/`**: `options.py`
  classifies each printed option line into a typed `optionGroups` entry by
  wording and vocabulary, `composition.py` reads CHOOSING YOUR ARMY and unit
  NOTES into data; the army books store both results as the option lines'
  typed keys and units' `limits`, and the gate rebuilds the groups and unit
  constraints from those alone (`typed_faction`) and fails where they differ
  from the classifier's, which still makes the bundle. `ids.py` mints the ids, `schema.py` validates against
  `schema/war.schema.json` and `schema/builder.schema.json`. `builder.py`
  maps the bundle onto the builder's files: a generic character entry
  split into one unit per priced profile, option groups into the builder's
  option types, the builder's types throughout. Nothing there parses Typst
  either.
- **Ids are minted, not stored.** `exporter/ids.py` derives every id from
  the source names on each run — the slug of the printed name, then a
  numeric suffix where two names in one parent collide, by the order the
  source encounters them. Nothing is read from or written to disk, so a
  name corrected in `src/` changes its id; reconciling that against saved
  army lists is the builder's job at release time.

**`extract/`** is the one-way import path: `extract.py` recovers structure from
the PDFs, `batch.py` orchestrates extract → coverage → welds into `build/`, and
`to_book.py` is the separate deliberate step that writes Typst, escaping the PDF
prose as it goes.

## Invariants worth not breaking

- **IMPORTANT: never run `to_book.py` against a slug that already has a file in
  `src/`.** It overwrites, and a book is hand-owned from the moment it is
  imported, so re-importing silently throws away every edit since.
- **IMPORTANT: never run `to_faction.py --force` against a book whose
  `src/<slug>.json` exists.** The JSON is hand-owned from the moment it is
  written; without `--force` the script refuses, and with it every edit since
  is overwritten from the Typst at `--ref`.
- **Smart quotes stay off** (`set smartquote(enabled: false)` in `book()`), and
  hyphens before digits are handled at import. Typst would otherwise curl every
  apostrophe and turn `-1` into a minus sign in text the colophon promises is
  reproduced. Only Typst markup is exposed to this, the rulebook's; a JSON
  string is never read as markup. The gates cannot catch this: they see a word *lost*, never a word
  *changed*, and are blind to punctuation entirely.
- **`build/` is gitignored except `render.json`.** Extraction JSON is not
  committed — keeping it would be keeping a second copy of a book that nothing
  reads. Source PDFs are never committed.
- **LF line endings** (`.gitattributes`): the publish workflow uses backslash
  continuations in a bash `run:` block and a stray CR breaks them. On Windows,
  `emit.py` writes CRLF, so `git status` flags `site/index.html` and
  `build/render.json` as modified even when the content is unchanged; git
  normalizes on commit, so check `git diff` before assuming a real change.

## After an edit, verify

There is no test suite, so verification is per-change and must be run, not
assumed:

- Changed a book's `src/<slug>.json`, `src/core-rules.json` or `template.typ` →
  `python build.py` and confirm exit 0.
  A template change affects all 19 books, and the whole corpus takes seconds,
  so build all of it rather than the one book you touched.
- Changed a book's `meta` (the rulebook's `#book-meta`), or added/removed/renamed
  a book → `python emit.py`, and
  commit the resulting `site/index.html` and `build/render.json`.
- Changed a record's metadata in `template.typ`, `export.py`, anything under
  `exporter/`, or `schema/`, or a book's option keys or `limits` →
  `python export.py --check` after the build,
  and confirm `check: ok`. Read the build report under it: a new
  `unclassified` line or a jump in suffixed ids is a regression the gate does
  not fail on.
- Renamed a unit, option, item or upgrade in a book → its id in the bundle,
  and its name in `build/war/`, change with it. There is nothing to update
  here; the builder reconciles the old one at release time. A renamed unit
  or profile is renamed too wherever a `unit`, `applies-to`, `requires` or a
  limit's `profile` names it; a mount that named the unit by default now
  fails the build until it writes `unit` or the name matches again.
- Changed anything under `extract/` → the gates need the source PDFs, which are
  not in the repo. If you don't have them, say so rather than reporting the
  change as verified.

## Working in a book

An army book is `src/<slug>.json`: `docs/faction-source.md` is its format and
`faction` in `src/template.typ`, heavily commented, its reader, so read both
before editing. It validates rather than trusting, as `core-rules.json` is
checked: every object is closed, and an unknown or missing key, or a value of
the wrong type, is a compile error naming the unit, option, item, upgrade,
spell, rule or chapter it is in. Text is stored as printed, with no Typst
escapes, so the smart-quote and minus traps under Invariants do not apply.

The top level is `meta` — `#book-meta`'s values less `layout`, plus
`based-on`, the Armies Project version the colophon credits; the title, cover
and colophon are stock text written from it — then `chapters` in page order,
each one of five kinds (`special-rules`, `lore`, `upgrades`, `magic-items`,
`units`), and `credits`. A magic item is core's shape, and states its category
by the section it sits in, which `magic-item` checks its type against. A
faction's own purchases — Virtues, Gifts, Honours, Knightly Orders, runes —
are an `upgrades` chapter: an upgrade is a magic item without a category,
whose `cost` is a number, null, an array of numbers for a tiered rune or
`{"who": .., "price": ..}` pairs for a price list, and its `groups` are the
run-in headings inside the chapter (the gods, the bloodlines) — a level-2
heading the contents lists, with no page break.

A unit is its `name`, `profiles` — rows of the ten characteristics — and its
fields under the `UNIT_FIELDS` keys. **The vocabulary is closed**, which is
what keeps EQIPMENT and HANDLER/HANDLERS from drifting back in, and fields
render in `UNIT_FIELDS` order whatever order they are written. A field holds a
value the template prints: `unit-size` is `{"min": .., "max": ..}`,
`troop-type` `{"type": .., "keywords": [..]}` (a string for the five that fit
no core type), `equipment` and `special-rules` lists of names, the others
strings as printed; `magic-items`, `upgrades` and `notes` are bodies, and
`options` a tree of lines whose price the template writes in one wording,
each line also holding what kind of line it is — `kind` on every group line,
the rest of `optionGroups` only off its default (`docs/faction-source.md`) —
which prints nothing, as a unit's `limits`, its NOTES as data, does not. A
field needing a block under its label as well — SPECIAL RULES naming four
rules inline and explaining a fifth — puts it in the companion `<field>-body`,
whose named bullets are `{"rule": .., "body": [..]}` blocks.

Three settings, each used deliberately and each greppable: `subtitle` for the
run-in line under a special character's name; `order` for the 49 entries whose
source genuinely deviates from the canonical field order; `labels` where the
source misprints a label and the book reproduces it (Daemons of Chaos heads
four entries EQIPMENT). `compact` is below. `first` and `solo` are not
written: the chapter sets them. The rulebook is still Typst, and
`#entry`/`#field` remain the primitives of its prose and design-notes
chapters, where a field is a bare mini-heading rather than a unit field.

Layout is derived, not configured: a book with stat blocks is an army book and
one without is the rulebook, and `magic-item-section` measures whether the
material fills two columns rather than counting characters. Prefer fixing a rule
in the template over writing an override into a book.

An army special rules chapter is set in `balanced-columns(whole: true)`: each
rule - its head and everything to the next head - is one record kept on one
column, so a rule that does not fit moves whole to the top of the next column
or page rather than splitting. Only a rule taller than a column still breaks.
A magic-item section or lore is balanced without `whole:` and its records run
on as before.

The rulebook's data is written in `src/core-rules.json`, not in
`rulebook.typ`. Its top level holds exactly seven keys, all required, each a
section: its special rules are `special-rules`, its common magic items
`magic-items`, its eight lores `spells`, its twelve troop types
`troop-types`, its weapons and armour `weapons`, its to-hit, to-wound and save
charts `rolls` and its army composition limits and duplicate choices
`composition`; an unknown or missing key is a compile error naming
`core-rules.json`. The book reads the file once, with
`#let core = core-rules(json(..))`, and sets the sections with
`#special-rules(core.at("special-rules"))`, `#magic-items(core.at(..))`,
`#spells(core.spells)`, `#troop-types(core.at(..))`, `#weapons(core.weapons)`,
once per chart, `#roll-chart(core.rolls, ..)` and, once per limit,
`#composition(core.composition, ..)`. A rule is `{"name": .., "body": [..]}`
under `rules`, or under a group's `rules` in `groups`, both required. A magic
item, in a section's `items`, is `{"name": .., "cost": .., "body": [..]}` with
`type`, `only`, `bound`, `one-use` and `common` where it has them, as
`magic-item` takes them; a
section, under `sections`, is its `category`, an optional `intro` and its
`items`, and the first runs on from the chapter's opening rules. A spell, in a
lore's `spells`, is `{"name": .., "level": .., "body": [..]}` with `cast` where
it has one, as `spell` takes them; a lore, under `lores`, is its `title` and
its `spells`, and no two lores share a title. A troop type, under `types`,
holds its figures as values, and the values write the page's stock sentences,
in one order whatever order they are written: `name`, and `singular` where a
model is not the name less one "s"; `intro`, its opening blocks; `ranks` and
`fighting-rank`, numbers, or both null for no RANKS;
`supporting-attacks`, a number, `{"rider": .., "mount": ..,
"without-split-profile": ..}` or null; `special-rules`, the names of the rules
every model has, possibly empty; then `body`, optional, its prose sections
each opened by a head; `unit-strength`, a number or one of `{"value": ..}`,
`{"per-wound": ..}` and `{"per-crew": ..}` with `plus-riders` or `plus-crew`;
and `line-of-sight`, a number or `{"value": .., "ridden": ..}`. `notes` holds,
under one of those sections' keys, the blocks its values cannot say, set after
its sentence; `split-profile`, `true`, `false` or `"ridden"`, is data the page
does not print. No two types share a name. The weapons and armour are three
sections, `close-combat`, `missile` and `armour`, all required, each an
optional `intro` and its `items`; ARTILLERY stays in the book. An item holds
its profile as values, and the values write its table's cells: `name`, in
capitals; then `strength`, a number or `{"user": n}` for "As user" plus n, on
a weapon; `range`, `{"short": .., "long": ..}`, on a missile weapon, where a
close combat weapon prints Combat; `combat` and `missile`, the save modifier
from 1 to 6, on armour, which prints with the basic save it gives;
`special-rules`, the names, each one rule with no comma outside its brackets
and no asterisk, possibly empty; then `marks`, optional, the number of
asterisks after a value or a rule, by its key or name, which needs `notes` to
explain it; and `notes`, optional otherwise, its blocks after the table. No
two items share a name, and a section's intro and an item's notes take no
head, which would print as one more item. The charts are five tables, all
required, that hold no cell: each is a formula, and the template computes
every cell from it. A formula is `base`, 0 if left out, plus a whole-number
coefficient on each of the table's inputs it names, and a coefficient of 0 is
left out: `{"base": 4, "toughness": 1, "strength": -1}` is 4 + T - S.
`to-wound`'s inputs are `strength` and `toughness`, `to-hit-shooting`'s
`ballistic-skill`, `save-modifier`'s `strength` and `save`'s `modifier`;
`to-hit-combat` holds `steps` on `attacker` and `target` instead, and its
score is that of the first step whose `when` formula is 0 or more, each step's
score from 2 to 6 and above the one before, and the last step, with no `when`,
every other case. A to-hit or to-wound score is the roll needed on one
open-ended scale, and a modifier is arithmetic on it: from 2 to 6 it is rolled
as it stands; above 6, `second-roll`, `{"to": .., "beyond": ..}`, rolls a 6
and then the score less 5, up to `to`, past which the score counts as `to`
with `"as-last"` and cannot succeed with `"impossible"`; below 2, `re-roll`,
`{"to": ..}`, rolls 2+ and re-rolls a miss needing the score plus 5, down to
`to`. Without them a to-hit or to-wound score above 6 is rolled as 6 and one
below 2 as 2. A grid cell never prints a re-roll, and `to-hit-combat`'s steps
never reach a second roll, but both keys are taken there all the same, to say
what a modified score does. `print`, `[from, to]`, is the range of each input
the page prints, and `at-least` and `at-most` clamp a save modifier or a save;
every save in `print` must come out from 2+ to 6+. `to-hit-shooting` also
prints its two ladders, with `ladder: "second-roll"` or `"re-roll"`. The
composition is six keys, all required, from which the template writes the
limits' sentences and the chart's cells under CHOOSING YOUR ARMY's heads,
which stay in the book with the chapter's other prose. So does the example
under the chart, and the gate holds each figure it gives to the formula: a
changed formula fails the gate until the example says what the chart says.
`characters`, `core`, `special` and `rare` are each the share of the army's
points the category takes, `min` and `max`, both optional, whole percentages
from 1 to 100, and a category with no `max` prints that it has none; the
minimums add up to 100 at most. `cost-limit` is `{"max": ..}`, the most one
character or unit may cost. `duplicates` is the DUPLICATE CHOICES chart:
`band`, the points in one row; `print`, `[from, to]`, the rows printed,
counted in bands from 0; and `special` and `rare`, each a `formula` on `bands`,
the number of full bands in the game's size, and an optional `at-least`, so
Rare's `{"base": -1, "bands": 1}` with `at-least` 1 is one of each Rare unit at
2500 points. Every limit printed comes out 1 or more, and the `bands`
coefficient is 1 or more too, since the chart's last row prints it as what
each band past it adds; for the same reason `at-least` must no longer raise
the limit at the last row printed. A body,
an intro or a note, in any of the other five sections, is a list of blocks: a
string is a paragraph, and so is a list of runs — each a string,
`{"emph": ..}` or `{"strong": ..}` — where it has emphasis;
`{"head": ..}` is a run-in head, `{"note": ..}` an italic note,
`{"chart": [[..], ..]}` a chart, `{"list": [..]}` a bulleted list whose items
are each a string or a list of runs, `{"diagram": path, "fraction": ..}` a
diagram (`span` optional). A troop type's `notes` and `body`, and nothing
else, take one more, `{"whole-model": [..]}`: Cavalry's rules that the whole
model has if rider or mount does, rule names set as a bulleted list. It prints
like `special-rules` and means the opposite, so `rule_nodes.py` tells them
apart by key. Two list blocks in a row, of either kind, are an error, since
they would print as one list. Any other key, or a value of the wrong type, is
a compile error naming the rule, group, item, section, spell, lore, troop
type, table or composition key. Text is stored as printed, with no Typst
escapes: a string is never read as markup, so `-1` and an apostrophe need
nothing, and the smart-quote and minus traps under Invariants do not apply
there. `\n` inside a string is a forced line break, which the Stupidity
chart's cells use.

**How an entry meets the page** is the entry's own declaration, and there are
three answers. By default it **flows**: entries run one after another down the
page and a new page starts when the last one is full, in an unbreakable block so
an entry that does not fit moves whole rather than straddling. A
`special-characters` chapter gives each of its entries a page of its own, where
the entry is the spread, unless it says `"solo": false`, as Warriors of Chaos's
four god-titled chapters do. `"compact": true` is the character mount, a stat
line and two fields that would leave a page of its own empty. An entry taller than a page has to
break somewhere, and the template finds those by measuring: such an entry opens
a page of its own and breaks where that page ends, instead of overflowing and
losing its tail silently. There is no `breakable:` flag to write — it used to
exist, went stale as the measure changed, and is now a compile error. A
magic-item section decides for itself the same way: one that fits on a page is
set as one unbreakable block that the page places where there is room, with
`SECTION_GAP` above it, and one longer than a page opens a page. Nothing in a
book says which.

## Commits

Messages are a plain declarative sentence describing what changed, sometimes
two clauses joined by "and" — "The Cohort gets its Kroxigor back, and only two
words had to change". No conventional-commit prefixes, no bullet lists.

## Agent workflow (model split)

- Plan, brief and review in the session. Delegate implementation to
  the `implementer` agent (Opus) through the `delegate-implementation`
  skill when the change has known scope, a mechanical check and is
  more than a one-file fix. Diagnosis, exploration, math and
  unverifiable changes stay in the session.
- Locate with `scout` (Haiku) before reading files yourself; condense
  logs with `log-summarizer` (Haiku). Never paste build output or the
  export build report into the session: redirect to a log, grep it.
- Unpinned subagents run on Opus (`CLAUDE_CODE_SUBAGENT_MODEL` in
  `.claude/settings.json`); spawn one on Fable only deliberately and
  say so.
- Never commit without approval. Feature branches off `main`, named as
  plain slugs; `main` is the default branch and CI publishes it. A
  delegated change is delivered as a PR into `main`: committing and
  pushing on its feature branch to open that PR is the one exception;
  merging is the user's.
- Build: `python build.py`. Checks: `python export.py --check` after
  the build, `python emit.py` when a book's meta changed. Never
  unattended: `to_book.py` against an existing slug, and `export.py
  --out` into the builder repo, which is a release step.
