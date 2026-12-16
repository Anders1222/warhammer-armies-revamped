# A faction as JSON: `src/<slug>.json`

The source format of an army book, the counterpart of
`src/core-rules.json`. It is hand-edited source, not output: the book's
`.typ` is a stub that reads it, and `faction` in `src/template.typ` checks
it and writes every page from it through the record functions the books
used to call, so a page's `<meta>` records are the ones the markup made.
The army builder reads this file, and `src/core-rules.json`, as they are;
nothing in this repository exports them. The file also holds, as data the
page does not print, what each option line is and the limits a unit's NOTES
state (Options and Limits, below).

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

`category` says which army-list slot the chapter fills, which a reader
would otherwise have to guess from the title:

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
    { "text": "May take spears", "cost": 1, "per": "model", "kind": "equipment",
      "name": "spears" },
    { "text": "May take a Blessed Spawning", "cost": 1, "per": "model",
      "kind": "faction-upgrade", "name": "Blessed Spawning", "family": "BLESSED SPAWNINGS" },
    { "text": "May upgrade one Saurus Warrior to a Leader", "cost": 5, "kind": "command",
      "role": "champion" },
    { "text": "May upgrade one Saurus Warrior to a Standard Bearer", "cost": 10,
      "kind": "command", "role": "standard-bearer",
      "options": [
        { "text": "May take a Magic Standard worth up to 50 points",
          "kind": "magic-standard", "limit": 50 }
      ] }
  ]
}
```

`name` and `profiles` are required. The settings: `subtitle`, the run-in
line under a special character's name; `compact`, `true` on a character
mount that shares a page; `order`, a list of field keys for the 49 entries
that deviate from the canonical order, naming exactly the fields set;
`labels`, `{field: label}` for the 6 reproduced misprints. `limits` is data
the page does not print (below). Keys are written `name`, `subtitle`,
`compact`, `profiles`, the fields in order with each `<field>-body` after its
field, then `limits`, `order` and `labels`.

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
  bullet, a change to the page.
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

OPTIONS is a tree of priced lines, 3,868 of them, which the markup books
wrote as nested bullets and Bretonnia as `opt(..)` records before the
conversion; here every book writes them alike. Each line holds what it prints
and, under the typed keys below, what kind of thing it offers, which the page
does not print.

An option is:

| key | value |
|---|---|
| `text` | the line as printed, without its price |
| `cost` | a number. Absent: the line prices nothing. `0` prints `free` |
| `per` | what the price is per: `"model"` prints `/model`; any other word as given (`"Crew"`) |
| `choices` | a menu: the options to choose among. `text` then ends "of the following:" (451 of the 462); four lack the colon, and seven end on a bracket, "one of the following (if armed with Ghal Maraz):" |
| `options` | options that open only when this one is taken: a Standard Bearer's magic standard, a mount's barding (191) |

A line takes `choices` or `options`, not both. The two print alike, as a
nested list.

The template writes the price: `+5 points`, `+1 point/model`, `+0.5
point/model`, `free`; "point" at 1 or less, "points" above. A line whose
price is worded any other way was corrected to the stock wording when the
book was converted, a changed line, not a lost one: 23 lines, among them a
price printed without its "+" ("May take a Look-out Gnoblar 5 points"),
which now has a price. Every line prints as the
17 markup books printed it, the price after the text; Bretonnia's records
used to set a dotted leader to a price flush right, and now print the same.

#### Typed keys

What a line is - its kind, what it offers, whom it applies to, its limit -
is stored on the line. `extract/to_typed.py` reads it off the wording once,
when a book is imported (Converting, below); from then on it is hand-owned,
and corrected here. The keys say only what the printed line does not: its
text, price and `per` are already there, and a reader mints any ids it needs
from the names.

A **group** is a top-level line or a line under `options`; a **choice** is a
line under `choices`. A group with `choices` is a menu, its lines its
choices; a group without is a line on its own, a group of one choice,
itself, and takes a group's keys and a choice's both. A menu selects `one`
of its choices or `any` of them; a line on its own is taken once, or, where
it writes `max` or `every-models`, several times, a `count`.

Every group names its `kind`; a choice names none and is of its menu's kind:

| kind | the line | its own keys |
|---|---|---|
| `equipment` | weapons, armour, shields, barding, gear: "May take a shield", "May replace X with Y", a menu of gear | `slot` on a menu; `replaces` |
| `mount` | "May be mounted on ..", "May be drawn by ..", a chariot, a monster; a choice may hold its barding as `options` | `unit` |
| `command` | "May upgrade one X to a Leader / Musician / Standard Bearer"; the bearer's standard as `options` | `role`, required |
| `magic-standard` | "May take a Magic Standard worth up to N points" | `limit`, required |
| `magic-items` | "May take Magic Items up to a total of N points", and a book's own family beside them ("one Virtue and/or Magic Items") | `limit`, required; `item-types`, `families` |
| `battle-standard` | "One X may carry the Battle Standard"; its points are its `cost` | |
| `wizard-level` | "May take an additional Wizard Level", "May be upgraded to a Level 2 Wizard" | `level` or `level-delta`, required |
| `faction-upgrade` | a family of the book's own upgrades chapters: Knightly Orders, Virtues, Marks, Blessed Spawnings, Quirks | `family`, required; `limit` |
| `special-rule` | "May have the X special rule", "May be upgraded to Skirmishers", a menu of vows | `rule`; `replaces` |
| `upgrade` | any other priced toggle: "May take an additional crew", "May upgrade one Sister of Sigmar to an Augur" | `rule`, when the unit's own field bodies define it |

Every other key is written only where its value is not the default, and
every default is structural: none reads the line's wording.

| key | on | value | default |
|---|---|---|---|
| `kind` | a group | one of the ten | required |
| `select` | a menu | `"one"` or `"any"` | `"one"` |
| `min` | a group | how many must be taken | 0 |
| `max` | a menu | how many of its choices may be taken | 1 for `one`, all of them for `any` |
| `max` | a line on its own, a choice | how many times it may be taken, "up to 7 additional Crew"; on a line on its own, and only there, it makes the group `count` | once |
| `every-models` | a line on its own, a choice | taken once per so many models in the unit; on a line on its own, and only there, it makes the group `count` | |
| `name` | a line on its own, a choice | the thing offered, without the verb phrase or the price | below |
| `applies-to` | any line | the profile it is restricted to, its `name` in the unit's `profiles`; on a `command` group, `null` for none | a `command` group the unit's first profile, any other line none |
| `condition` | any line | a bracketed qualifier that names no profile, as printed | none |
| `replaces` | any line | the equipment or rule the choice swaps out ("May replace shields with .."); on a menu's head, what each choice replaces that names nothing else. A mount's "(replacing the X)" is its `condition`, not this | none |
| `role` | a `command` group | `champion`, `musician`, `standard-bearer` | required |
| `slot` | an `equipment` menu | `melee-weapon`, `missile-weapon`, `armour`, `shields`, `equipment`: what it offers | `equipment` |
| `limit` | a `magic-standard`, `magic-items` or `faction-upgrade` group | the points limit, a whole number, or `null` for a line that prints "no points limit" | required on `magic-standard` and `magic-items`; on `faction-upgrade`, left out when the line states none |
| `item-types` | a `magic-items` group | the magic item categories it admits | any |
| `families` | a `magic-items` group | the titles of the book's `upgrades` chapters it also admits | none |
| `family` | a `faction-upgrade` group | the title of the book's `upgrades` chapter | required |
| `rule` | a `special-rule` or `upgrade` line or choice | the rule it gives, by name, as the rulebook, the book or the unit defines it | none |
| `unit` | a `mount` line or choice | the `name` of the book's unit it is mounted on; `null` for none | the book's unit whose `name` is the choice's, case aside |
| `level` | a `wizard-level` line or choice | the Wizard level reached | |
| `level-delta` | a `wizard-level` line or choice | the levels added, "an additional Wizard Level"; not with `level` | |

A choice's `name` defaults to its `rule`; on a line on its own, a
`battle-standard`, `magic-standard` or `magic-items` line to "Battle
Standard", "Magic Standard" and "Magic Items", and a `command` line to its
role's word, "Leader", "Musician" or "Standard Bearer"; otherwise to its
`text`, less any closing bracket when the line has a `condition` or an
`applies-to`, whichever bracket it is. So a choice given either whose name
ends in a bracket of its own, "Magical Ward (5+)" with an `applies-to` and no
bracket for it, must write `name`, or it is named "Magical Ward". A line
on its own of any other kind than those four writes `name`, or `rule` as its
name: the template refuses one with neither (837 lines, all of which do).
On a line on its own, `applies-to` and `condition` are its group's, and the
condition its choice's too. A mount's default `unit` compares the choice's
`name`, its own or its default, with every unit's `name` in the book,
ignoring case and nothing else: "Cold One" is COLD ONE, but "Deathclaw
(Imperial Griffon)" and "The War Altar of Sigmar" write theirs.
`applies-to: null` says a command line applies to no profile, and `unit:
null` that a mount is no unit of the book. A mount line or choice whose name
is no unit of the book writes `unit`, naming its unit, or `unit: null`;
without either it is a compile error, so renaming a unit that a mount names
by default fails the build rather than dropping the link. The 22 mounts that
are no unit, Beaquis or Stormwing, write `null`. A `special-rule`
group's rule is its one choice's,
none on a menu of several; a `battle-standard` group's points are its `cost`.

```json
"options": [
  { "text": "May choose one of the following:", "kind": "equipment", "slot": "melee-weapon",
    "choices": [ {"text": "Spear", "cost": 5}, {"text": "Great weapon", "cost": 10} ] },
  {"text": "May take a shield", "cost": 5, "kind": "equipment", "name": "shield"},
  {"text": "May upgrade one Saurus Warrior to a Leader", "cost": 5, "kind": "command",
   "role": "champion"},
  { "text": "May be mounted on one of the following:", "kind": "mount",
    "choices": [ {"text": "Carnosaur (Oldblood only)", "cost": 175, "applies-to": "Oldblood"},
                 {"text": "Deathclaw (Imperial Griffon)", "cost": 210,
                  "unit": "IMPERIAL GRIFFON"} ] },
  {"text": "A Scar-Veteran may take Blessed Spawnings and/or Magic Items up to a total of 50 points",
   "kind": "magic-items", "applies-to": "Scar-Veteran", "limit": 50,
   "families": ["BLESSED SPAWNINGS"]}
]
```

A reference is a printed name, never an id: `applies-to` a profile's name,
`unit` a unit's, `family` and `families` chapter titles, `rule` a rule's. The
template checks the keys: `kind` on every group and none on a choice, every
key from the closed set, of its type and on the lines it belongs to (`role`
only on `command`, `slot` only on an `equipment` menu, `unit` only under
`mount`, `applies-to: null` only on a `command` group), and every name naming
a profile of the unit, a unit of the book or an `upgrades` chapter of the
book. A unit has at least one profile, so a command line's default always
names one. The counts must agree: `min` no more than `max` (a menu's own or
its default, 1 on a line on its own unless it says `every-models`), `max` 1
on a menu that selects one and no more than its choices; a `wizard-level`
line or choice writes `level`, from 1 to 4, or `level-delta`; and a menu's
choice takes no `choices` of its own. And `rule` names a rule the rulebook,
the book's ARMY SPECIAL RULES or the unit's own field bodies define, case, a
bracketed parameter, a leading "The" and a plural aside: "Ambushers" is
AMBUSHERS, "Crusader's Vow" The Crusader's Vow, "Savage Orc" Savage Orcs. The
bracket is dropped whatever it holds, so "Poisoned Attacks (anything at all)"
passes as Poisoned Attacks.

Three keys are held to the line's own text. On a `magic-standard`,
`magic-items` or `faction-upgrade` group, `limit` is the number N of the
first "up to N points", "worth up N points" or "total of N points" in the
text; `null` if the text says "no points limit"; and left out if it says
neither, which a `magic-standard` or `magic-items` line may not. A written
`name` is whole words of the text, case as written. And a line whose text
prices Magic Items ("Magic Items .. N points") is a `magic-items` or
`faction-upgrade` line.

Nothing else holds a key to the wording any more: a `kind` is what the book
says the line is, not what its words read as, and a correction is an edit
like any other. A line `to_typed.py` cannot place it stores as `upgrade` and
lists, to read through.

As written: 2,415 groups, 183 of them with `kind` alone, and 1,453 choices,
1,169 with no key. Besides `kind` on every group: `role` 677, `name` 660,
`limit` 433 (20 of them `null`), `rule` 299, `applies-to` 255 (8 of them
`null`, on chariots' command lines), `slot` 238, `condition` 168, `replaces`
98, `families` 94, `family` 42, `level` 38, `unit` 31 (22 of them `null`),
`level-delta` 27, `select` 19, `min` 15, `max` 12, `every-models` 5;
`item-types` none. Of the 677 command lines, 669 apply to the first profile
and say nothing; of the 301 mounts, 270 are named as their unit is and say
nothing.

### Limits

`limits`, on a unit, is the army composition its NOTES state, as data: read
out of the notes by `extract/to_typed.py` when the book is imported, like
the typed keys, and hand-owned since. It prints nothing, the NOTES line
staying as printed, and is not a field. Each limit is a `type` and that
type's keys, a reference a printed name, and applies to the unit it is on:

| type | keys | for |
|---|---|---|
| `max` | `max`; `profile`, when it counts one profile | "You may not have more than 2 Arch Lectors in your army" |
| `limited` | `max`, `min` (0 by default), `per-points` | "0-1", "0-1 per 1000 points"; no book has one |
| `per-slot` | `per-slot`, `{"min": .., "max": ..}`, and `section`, `core`, `special` or `rare` | "You may take 1-2 Ballistas as a single Rare choice" |
| `ratio` | `requires`, one or more unit names; `requires-names`, the names as printed where one is no unit; `requires-any`, `true` when any one will do; or `requires-rule`, a rule's name, alone | "You may not have more units of X than you have units of Y": one X per Y |
| `general` | `must-be-general: true` or `may-be-general: false`, one, never both | "X must be the Army General", "X may never be the Army General" |
| `handlers` | `handlers`, `{"name": .., "per": ..}`; `profile` | "One Hunt Master must be included for every 10 Hunting Hounds in the unit" |

```json
"limits": [
  {"type": "max", "max": 2, "profile": "Arch Lector"}
]
```

The template checks each limit closed and typed, and its `profile` and
`requires` naming a profile of the unit and units of the book: a `ratio`
needs a unit in `requires` or a `requires-rule`, `requires-names` alone not
sufficing, and a `general` exactly one of its two keys, and a
`requires-rule` naming a rule as an option line's `rule` must. 55 units
carry one each: 25 `general`, 11 `per-slot`, 7 `ratio`, 6 each `max` and
`handlers`.

## What this retires

- In a book: `first:`, `solo:`, `before:`, `*-body` written as markup, every
  `#minitable`, the Typst escapes (`\-1`, `\"`), and the smart-quote and
  minus traps for the whole book, not only the rulebook.
- The export: the army builder reads this file and `src/core-rules.json`
  itself, so nothing here reads a chapter's category from its title, parses
  sizes and prices off printed lines, splits `equipment` and `special-rules`
  on commas or cuts army special rules out of prose, and nothing mints ids.
  What its gate held in the source, the template now checks, and
  `check_books.py` what only the rendered page shows; but two ties went
  with it and nothing holds them now: a unit's `limits` to the NOTES they
  were read from, and a line's `kind` to its wording.
- The wording classifier, but for importing: its reading of a line and of
  NOTES is the option lines' typed keys and the units' `limits`, written by
  `extract/to_typed.py` into a newly converted book.

## Converting

Not `to_book.py`: `extract/to_faction.py`, a one-off. It reads a Typst
army book as it stands at `--ref` (by default aa50ea2, main before the move)
through `typst eval`, against a shim of the template whose record functions
return their arguments, so the book arrives as one content tree in page
order with its escapes undone, and writes the JSON and the stub. A second
run writes the same bytes, but it refuses a book whose JSON exists unless
`--force`: the JSON is hand-owned once written. The lines it changed by
design are listed in `build/faction-src/normalised.txt`.

Then `extract/to_typed.py <slug>`, also a one-off: it reads the new
`src/<slug>.json` and `src/core-rules.json`, and the ARTILLERY heads
`src/rulebook.typ` still writes as markup, as text, classifies each option
line by its wording (`extract/classify.py`), reads each unit's NOTES for its
limits, and writes the typed keys and `limits` in, every default left out.
It runs no Typst. What it writes is a reading, to read through by hand: it
lists the lines it could not place and those it left without a key the
template requires. Run on the 18 books as they stood before any hand
correction, it wrote every key back byte for byte; on them as they stand now,
it differs on 127 lines and limits, each one a hand correction, and agrees on
the 20 "no points limit" lines, whose `null` it now writes too. It refuses a
book whose lines already have a `kind`, or whose units have `limits`, unless
`--force`, which overwrites every correction since.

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
3. Unit-level composition (0-1, "one per 1000 points") is printed in NOTES
   prose, as it was, and stored beside it as the unit's `limits`.
4. What each option line is, its kind and what it offers, is stored on
   the line, written once by `extract/to_typed.py` and corrected by hand
   (the typed keys, above); a key is written only off its default, and the
   defaults read no wording. References are printed names, not ids.
