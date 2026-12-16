# A faction as JSON: `src/<slug>.json`

The source format of an army book, the counterpart of
`src/core-rules.json`. It is hand-edited source, not output: the book's
`.typ` is a stub that reads it, and `faction` in `src/template.typ` checks
it and writes every page from it through the record functions the books
used to call, so a page's `<meta>` records are the ones the markup made.
`export.py` still exports from those records; its gate holds them to this
file. Exporting from the file itself is a later change.

```typst
#import "template.typ": *
#show: faction.with(json("lizardmen.json"))
```

The rules of `core-rules.json` hold here unchanged: every object is closed
(an unknown or missing key is a compile error naming the record), text is
stored as printed with no Typst escapes, `\n` in a string is a forced line
break, and a value that can write its stock wording is a value, not a
sentence.

It was fitted to the 18 army books as they stood: 1,006 units and 24
CREDITS entries, 1,317 magic items, 436 spells, 405 upgrades, 193 army
special rules. Counts below are from the converted books.

## What is reused from `core-rules.json`

| shape | in core rules | here |
|---|---|---|
| block list (paragraph, runs, `head`, `note`, `chart`, `list`, `diagram`) | every body, intro and note | every body, intro and note |
| special rule `{name, body}` | `special-rules.rules` | a special-rules chapter's `rules` |
| magic item `{name, cost, type, only, bound, one-use, common, body}` | `magic-items.sections[].items` | the same, unchanged |
| magic-item section `{category, intro, items}` | `magic-items.sections` | the same, unchanged |
| spell `{name, level, cast, body}` | `spells.lores[].spells` | the same, unchanged |
| lore `{title, spells}` | `spells.lores` | the same, plus optional `intro` |
| `special-rules` as a list of names, one rule each, no comma outside brackets | weapons, troop types | a unit's `special-rules` and `equipment` |
| troop type by name | `troop-types.types[].name` | a unit's `troop-type.type` must be one of them |

The template functions behind these (`_data-block`, `_runs`,
`_magic-item-data`, `_spell-data`) are called as they are, the last two
given the army books' body reader. Nothing in `core-rules.json` changes. The
troop types a unit may name are read from it.

## Top level

Three keys, all required.

```json
{
  "meta": { "slug": "lizardmen", "army": "Lizardmen", "version": "1.0",
            "align": "order", "cover": "covers/lizardmen.png",
            "based-on": "3.0" },
  "chapters": [ ... ],
  "credits": [ ... ]
}
```

- `meta` is `#book-meta` as it was, less `layout` (a faction file is an
  army book), plus `based-on`, the Warhammer Armies Project version the
  colophon credits: `slug`, `army`, `version` and `based-on` required,
  `align` and `cover` optional. Title, cover page and colophon are written
  from these; the colophon is stock text.
- `chapters` is the book in page order. Order is data: Warriors of Chaos has
  25 chapters, 26 with CREDITS, and interleaves marked units with special
  characters.
- `credits` replaces the 24 CREDITS entries, which are units only so they
  share the page grammar: a list of `{"head": .., "lines": [..]}`. With it
  `before:` has no other user (all 23 are credits) and is not carried over.
  The first line prints under the head as a unit's subtitle did and the rest
  as run-in heads, so the page is the one the entries set.

## Chapters

Each is `{"kind": .., "title": .., ..}`; `kind` is one of five.

| kind | keys besides `kind` and `title` | covers |
|---|---|---|
| `special-rules` | `intro` (optional), `rules` | ARMY SPECIAL RULES; Empire's THE CULT OF ULRIC |
| `lore` | `intro` (optional), `spells` | the 34 lores |
| `upgrades` | `intro` and `prose` (optional), `upgrades`, `groups` (optional) | the 14 upgrade chapters |
| `magic-items` | `intro` (optional), `sections` | MAGIC ITEMS, and the god- and cult-titled ones |
| `units` | `category`, `solo` (optional), `units` | every army-list chapter |

`title` is as printed. No two chapters share one.

### `special-rules`

`rules` is a list of `{"name": .., "body": [..]}`, the core shape. Set as
`balanced-columns(whole: true)`, as now. `intro` is the prose before the
first rule.

### `lore`

`spells` is a list of core spells. `level` is a number, `"Lore Attribute"`
or `"Signature Spell"`; `cast` is a string like `"8+"`, absent on a lore
attribute. `intro`, which no lore has yet, is set in bold above the columns.

### `upgrades`

```json
{ "kind": "upgrades", "title": "BLESSED SPAWNINGS",
  "intro": [[{"strong": "Characters and units that can take ..."}]],
  "upgrades": [
    { "name": "BLESSED SPAWNING OF SOTEK", "cost": 10,
      "body": ["Models with this Blessed Spawning have the Devastating Charge special rule."] }
  ] }
```

`intro` is the standing paragraph set across the page above the columns,
as given: most chapters write it in bold, as runs. `prose` is paragraphs set
in the columns before the first upgrade or group, as Dwarfs' RUNIC ITEMS
opens.

An upgrade is `name`, `cost`, `body`, and `only`, `bound`, `one-use` where
it has them, as a magic item takes them. `cost` is required, one of:

| value | prints | count |
|---|---|---|
| a number | `10 points` | 349 |
| `[5, 35, 55]` | `5/35/55 points`, a tiered rune | 16 |
| `[{"who": "Characters", "price": "25 points"}, ..]` | a price list under the name | 40 |
| `null` | no price | 0 today, kept for parity |

`groups`, optional, is the run-in headings inside the chapter (the gods, the
bloodlines, the rune types): each `{"name": .., "note": .., "intro": [..],
"upgrades": [..]}`, `note` and `intro` optional. `note` is a string, the
italic line under the head; `intro` is paragraphs under it, in the columns.
Ungrouped `upgrades` print first, and the key is required, empty where every
upgrade is in a group. A group may hold no upgrades: Dwarfs' CREATING A
RUNIC ITEM is `intro` only.

### `magic-items`

`sections` is core's list. `title` covers UNDIVIDED / KHORNE / ULRICAN MAGIC
ITEMS; `first:` is no longer written, the first section of a chapter runs on
from its intro. The chapter's `intro` is stored plain: the template sets it
in bold, as `magic-item-chapter` always has. A section may also hold
`prose`, paragraphs set in its columns before the first item: Warriors of
Chaos's armour section opens on SUBLUCUS' STENCHPLATE, an item the import
left as a paragraph.

### `units`

`category` says which army-list slot the chapter fills, which today
`export.py` guesses from the title:

`characters`, `lords`, `heroes`, `mounts`, `core`, `special`, `rare`,
`special-characters`.

Several chapters may share a category (MARKED RARE UNITS and RARE UNITS are
both `rare`; the four god-titled chapters are `special-characters`). The
category also sets how an entry meets the page: every unit under
`special-characters` is solo, so `solo:` is not written on a unit. The one
exception is the chapter's: `"solo": false` on a `special-characters`
chapter lets its entries flow, as the 23 in Warriors of Chaos's four
god-titled chapters always have. `first:` is not written either: the first
unit of a chapter is first, unless it is `compact`.

## Unit

```json
{
  "name": "SAURUS WARRIORS",
  "profiles": [
    { "name": "Saurus Warrior", "m": 4, "ws": 4, "bs": 0, "s": 4, "t": 4,
      "w": 1, "i": 1, "a": 2, "ld": 8, "points": 14 }
  ],
  "unit-size": { "min": 10, "max": 30 },
  "troop-type": { "type": "Infantry", "keywords": ["Lizardman", "Saurus"] },
  "base-size": "25x25 or 30x30",
  "equipment": ["Hand weapon", "shield"],
  "special-rules": ["Cold-blooded", "Predatory Fighter", "Natural Armour (5+)"],
  "options": [
    { "text": "May take spears", "cost": 1, "per": "model" },
    { "text": "May take a Blessed Spawning", "cost": 1, "per": "model" },
    { "text": "May upgrade one Saurus Warrior to a Leader", "cost": 5 },
    { "text": "May upgrade one Saurus Warrior to a Standard Bearer", "cost": 10,
      "options": [
        { "text": "May take a Magic Standard worth up to 50 points" }
      ] }
  ]
}
```

`name` and `profiles` are required. The settings: `subtitle`, the run-in
line under a special character's name; `compact`, `true` on a character
mount that shares a page; `order`, a list of field keys for the 49 entries
that deviate from the canonical order, naming exactly the fields set;
`labels`, `{field: label}` for the 6 reproduced misprints. Keys are written
`name`, `subtitle`, `compact`, `profiles`, the fields in order with each
`<field>-body` after its field, then `order` and `labels`.

### Profiles

Each row is `name` and the ten characteristics `m ws bs s t w i a ld points`,
all required. A value is a number or a string: `"-"` (1,242), `""` for a row
with no value of its own (391), `"*"` (62). Eight values are fractions
(half-point models).

### Fields

The vocabulary is `UNIT_FIELDS`, closed, printed in that order.

| field | value |
|---|---|
| `unit-size` | `{"min": 10, "max": 30}` prints `10-30`; `max` null prints `10+`; equal prints `1`. All 327 fit |
| `troop-type` | `{"type": .., "keywords": [..]}` prints `Infantry (Lizardman, Saurus)`. `type` is a core troop type in the singular, checked against `core-rules.json`; `keywords` optional. A trailing full stop comes off, as from `equipment` (7: "Monster (Giant)." is `{"type": "Monster", "keywords": ["Giant"]}`). A string, as printed, for the 5 that name two types or fit no core type ("Boneripper is Monstrous Infantry ..", "Large Infantry (..)") |
| `equipment`, `special-rules` | a list of names, printed joined by `, `. A name keeps its bracket, `"Impact Hits (D6+1) (Zlaaq only)"`, and its asterisk, `"*Random Attacks (D6+1)"`; a part opening in lowercase stays with the rule before it, `"At them, you Curs! (see ..)"`. `[]` where the source had no line of its own and only the block under the label: the block is `<field>-body` (21 units) |
| `mount`, `crew`, `handler`, `handlers`, `drawn-by`, `base-size`, `magic`, and the five gift lists | a string, as printed |
| `magic-items`, `upgrades` | a body (below) |
| `options` | a list of options (below) |
| `notes` | a body |

Any field may also carry `<field>-body`, the block under its label: the
lores under MAGIC, the rules a unit defines under SPECIAL RULES, the weapon
profiles under EQUIPMENT.

### Field bodies

A body is a block list with three blocks more than core's, taken nowhere
else:

- `{"rule": "Arcane Might", "body": [..]}`: a named bullet, `rule(..)` as it
  was. A body of rules alone is passed to `unit` as `rule(..)` records, so
  the unit's metadata names them; consecutive rules are one list. The 169
  special-rules bodies that were hand-written markup stay as the markup was,
  a list of bullets opening on a bold name, with any later paragraph or
  table after the list: as a rule's body those would be indented under the
  bullet, a change to the page and to the export's text.
- `{"weapon": {"range": "18\"", "strength": "5", "special-rules": ["Multiple
  Shots (3)"]}}`: the Range / Strength / Special Rules profile, 200 of the
  203 small tables in the books. Core's weapon columns, but strings as
  printed: `"6/9\""`, `"n/a"`, `"As user"`, and a rule keeps any asterisk.
  `{"armour": {"combat": .., "missile": .., "special-rules": [..]}}` is the
  other three. These are allowed in any body here.
- `{"spell": {..}}`: a core spell, for the one special character who carries
  their own.

And these, for every body here:

- a list item may be `{"text": .., "items": [..]}` to nest;
- `{"list": [..], "tight": false}` is a list whose items stand a paragraph
  apart, as a blank line between bullets set them (10 lists in the
  special-rules chapters);
- `{"chart-label": "BOILER INCIDENT TABLE"}` is a chart's caption, set
  before its chart (25) and once, in the Empire's SKULL CHARM, after it;
- a paragraph's runs may hold `{"runin": ..}` beside `emph` and `strong`,
  the run-in head face: eight runs in four paragraphs, where the import left
  an item whose name has an apostrophe as a paragraph of the item before it,
  or once of its section.

### Options

OPTIONS is a tree of priced lines, 3,868 of them, written as markup in 17
books and as `opt(..)` records in Bretonnia, and classified by
`exporter/options.py` from their wording.

An option is:

| key | value |
|---|---|
| `text` | the line as printed, without its price |
| `cost` | a number. Absent: the line prices nothing. `0` prints `free` |
| `per` | what the price is per: `"model"` prints `/model`; any other word as given (`"Crew"`) |
| `choices` | a menu: the options to choose among. `text` then ends "of the following:" (451 of the 462); four lack the colon, and seven end on a bracket, "one of the following (if armed with Ghal Maraz):" |
| `options` | options that open only when this one is taken: a Standard Bearer's magic standard, a mount's barding (191) |
| `kind` | optional, one of the `optionGroups` kinds in `docs/format.md`, to settle a line the classifier cannot place |

A line takes `choices` or `options`, not both. The two print alike, as a
nested list.

The template writes the price: `+5 points`, `+1 point/model`, `+0.5
point/model`, `free`; "point" at 1 or less, "points" above. A line whose
price is worded any other way was corrected to the stock wording when the
book was converted, which the gate shows as a changed line, not a lost one:
23 lines, among them a price printed without its "+" ("May take a Look-out
Gnoblar 5 points"), which the export now prices. Every line prints as the
17 markup books printed it, the price after the text; Bretonnia's records
used to set a dotted leader to a price flush right, and now print the same.

`kind`, `select`, `appliesTo` and the rest of `optionGroups` stay derived.
The classifier works, and writing 3,868 kinds by hand would only move its
mistakes into source. `kind` on a line is the override for what it reports
as `unclassified`; the template checks it against the kinds, and it takes
effect once the export reads this file.

## What this retires

- In a book: `first:`, `solo:`, `before:`, `*-body` written as markup, every
  `#minitable`, the Typst escapes (`\-1`, `\"`), and the smart-quote and
  minus traps for the whole book, not only the rulebook.
- In `export.py`'s gate: reading an army book's `.typ` text with regexes. It
  counts records, and holds string fields and option lines, to the JSON.
- Once the export proper reads this file: reading a chapter's category from
  its title, parsing unit sizes and prices off printed lines, splitting
  `equipment` and `special-rules` on commas, cutting army special rules out
  of prose.
- Not retired: `exporter/options.py` (kinds), `exporter/composition.py` (unit
  constraints from NOTES), `exporter/ids.py`.

## Converting

Not `to_book.py`: `extract/to_faction.py`, a one-off. It reads a Typst
army book as it stands at `--ref` (by default aa50ea2, main before the move)
through `typst eval`, against a shim of the template whose record functions
return their arguments, so the book arrives as one content tree in page
order with its escapes undone, and writes the JSON and the stub. A second
run writes the same bytes, but it refuses a book whose JSON exists unless
`--force`: the JSON is hand-owned once written. The lines it changed by
design are listed in `build/faction-src/normalised.txt`.

`render_glyphs.py` against the books before the move shows what moved, and
`render_text.py` that no word did, but for the changed lines:

- prices reworded to the stock form (23 lines);
- `equipment` / `special-rules` strings whose punctuation the list form
  normalises: a trailing full stop or comma (16), a troop type's trailing
  full stop (7), and a profile's special
  rules spaced round a comma or ending on one (4), which the page set a rule
  to a line already;
- Bretonnia's options, set as the other books set theirs;
- two places where the markup had no blank line and the JSON has no way to
  say so: Warriors of Chaos's SORCERERS, whose list sits 3pt nearer the
  paragraph above it in the markup, and Skaven's RATLING PISTOL, whose profile
  ran into SCURRY AWAY's head and made the two one record, so SCURRY AWAY now
  opens the next column.

CREDITS print as they did.

## Decided

1. `equipment` and `special-rules` are names, normalised: a trailing full
   stop or comma comes off (the list is in `normalised.txt`), and so does a
   troop type's trailing full stop. No line in the
   books joins two names with "and" outside a bracket; "Giant ball and
   chain" is one name.
2. A special character's `magic-items` are rules whose body opens "Magic
   Weapon.", and stay rules.
3. Unit-level composition (0-1, "one per 1000 points") stays in NOTES prose.
