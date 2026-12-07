# Changelog

## Nested rules — 2026-12-07

The army builder's unit cards can show the rules a rule brings with it:
Daemonic brings Fear, Magical Attacks and Magical Ward (5+). The source
declares them beside the sentence that grants them, with invisible markers
the export reads, and the printed books do not change by a byte. No rule
prose is parsed.

Added:

- `#grants(..)` and `#own-rule(..)` in `src/template.typ`, and 118 of them
  in the rulebook and seventeen army books.
- `nestedRules` on a faction's rule: the rules it grants, as citations.
- `rulebook.nestedRules`, the same for the rulebook's rules, and
  `rulebook.troopTypes`, the twelve troop types with the rules each is
  subject to.
- 23 rules split out of their parents, because units cite them or a rule
  points at them: the Marks of Chaos and the Daemon alignments, the three
  Slayers, Berserk Rage, Heroic Killing Blow, Loose Formation and
  Skirmishers & Combat. Each follows its parent, which loses its text.
- Gate checks: every pointer resolves, none runs in a circle, a split rule
  left its parent; and a build report of the units' special-rule citations
  that resolve to no rule, without the split rules and with them.

Unchanged:

- formatVersion 2, and every field outside the rules: the option classifier
  does not learn the split rules, so `optionGroups` are as they were.

## The builder's layout moves to the builder — 2026-12-07

The army builder converts the formatVersion 2 bundle into its own per-army
files itself. `exporter/builder.py`, its gate checks and
`schema/builder.schema.json` were copied unchanged into the builder's
`tools/war-data/war_layout/`, and its fetch script runs
`python export.py --bundle` at a pinned commit. The bundle is the whole
contract between this repository and the builder.

Removed:

- `exporter/builder.py`, `schema/builder.schema.json` and
  `docs/faction-files.md`.
- `build/war/` and `--out`: the export writes no builder files.
- The gate's checks on the builder's files, and the build report's builder
  half.

Changed:

- The bundle is the contract, written with `--bundle path.json`, and is
  byte-identical to before. `python export.py` alone builds it, checks
  nothing and writes nothing.
- `--check` is the bundle gate: checks 0 to 4 and the build report, as
  before.

## Twelve armies leave the edition — 2026-11-14

The edition supports eighteen armies and the rulebook, not thirty. Albion,
Amazons, Araby, Estalia, Halflings, Hobgoblins, Kingdoms of Ind, Kislev,
Nippon, Norsca, Pirates of Sartosa and Zombie Pirates leave the books, the
site and the export, so `build/war/` writes the factions of 18 armies, not
30. Each lives on as a draft PR that restores it.

`--out` overwrites only the files the export writes, so a release copy
leaves the twelve armies' faction files in the builder's data folder, to
delete by hand. None of the twelve is in the builder's `FactionKey`, so the
builder never loaded them.

Removed:

- The twelve books, `src/{slug}.typ`, with their covers,
  `assets/covers/{slug}.png`, and Estalia's two figures,
  `assets/figures/estalia/`.
- Their entries in `assets/cover-art.md`, `assets/cover-gallery.html` and
  `assets/cover-art-prompts.json`, and their cards on the site.
- Their factions in the export: `factions/{key}.json` and
  `factions/{key}-extras.json` for each, and their keys in `manifest.json`.

## The army builder's per-army files — 2026-10-01

The export writes what the army builder reads: a game system as a folder of
per-army files, not one bundle. The formatVersion 2 bundle stays what the
export builds and the gate checks against the source, and every file the
builder gets is mapped from it. `docs/faction-files.md` describes the
layout and the mapping.

Added:

- `build/war/`, written by `python export.py` (or into `--out DIR`):
  `manifest.json`, `composition.json`, `common-magic-items.json`, and
  `factions/{key}.json` with `factions/{key}-extras.json` for each of the 30
  armies. The Empire and the Orcs & Goblins take the builder's keys,
  `the-empire` and `orcs-and-goblins`. The builder's own `core-rules.json`
  and `troop-types.json` are left alone.
- `exporter/builder.py`, the mapping: a generic character entry split into
  one unit per priced profile with the options that apply to it, categories
  and item categories in the builder's names, option groups as the builder's
  typed options, at most one option per upgrade family in a unit, lores with
  their attribute lifted out and integer levels and casting values, costs as
  the builder's strings.
- `schema/builder.schema.json`, one entry per kind of file, in the
  builder's types.
- Gate checks on the files: each conforms to its schema entry; every unit,
  item, army rule, upgrade and spell of the bundle is in them; every printed
  option line reaches an option; every upgrade family a unit names is defined
  and named once; the builder's own data tests pass (magic-item lines are
  allowances, every allowance resolves above 0); a split names no two units
  alike.
- The build report says, per army, the builder units, the entries split and
  the options by type, the unit names the source repeats, and the units the
  builder would file as Character Mounts.

Changed:

- The formatVersion 2 bundle is written only with `--bundle path.json`, and
  is byte-identical to before. The release copy is
  `python export.py --check --out ../Warhammer_Calculator_Edition/Warhammer/wwwroot/data/war`.

## war.json formatVersion 2 — 2026-09-15

The army-builder bundle becomes self-describing, so the list builder needs
no per-edition code. Every formatVersion 1 field keeps its exact value; the
new data is in new fields beside it. `docs/format.md` describes the format
with two worked examples.

Added:

- `formatVersion: 2` at the top level.
- `composition`: CHOOSING YOUR ARMY as data - the percentage limits per
  category, the single-unit cost limit, the duplicate-choice chart as bands,
  the general, battle standard and special-character rules - each value with
  the sentence it was read from. Per faction, `composition.unitConstraints`
  parsed from unit NOTES: army maximums, "1-2 as a single choice",
  unit ratios, Army General rules, handler ratios. The vocabulary also
  defines "0-1 per N points" limits and "must include" minimums, which no
  WAR book prints, so that the same rule engine can read another edition.
- Ids: `id` on every faction, rule, item, upgrade, lore, unit, profile row,
  option group and choice, minted from the source names on every export -
  the slug of the printed name, a numeric suffix where two names in one
  parent collide. A name corrected in the source changes its id; keeping
  saved lists working across that is the builder's job at release time.
- `optionGroups` on every unit: the typed view of the printed OPTIONS. Each
  line becomes a group with a `kind` (`equipment`, `mount`, `command`,
  `magicStandard`, `magicItems`, `battleStandard`, `wizardLevel`,
  `factionUpgrade`, `specialRule`, `upgrade`), a `select` rule (`one`, `any`,
  `count`), `min`/`max`, `appliesTo`, and typed choices; nested options sit
  on the choice they depend on. A line the classifier cannot place is emitted
  as `upgrade` with `unclassified: true`. Nothing is dropped.
- `section`, `tier`, `named` on every unit; `unitSizeParsed`; `equipmentList`
  and `specialRulesList`.
- `schema/war.schema.json`, validated by `--check`.
- A build report printed by `--check`: units, groups, choices and
  unclassified lines per faction, unparsed unit sizes, suffixed ids.

Changed:

- `export.py` grew a helper package, `exporter/`: `ids.py`, `options.py`,
  `composition.py`, `schema.py`.
- The gate also checks that every option line is in `optionGroups` exactly
  once and in the source, that every constraint is a note of its unit, and
  that the file conforms to the schema.
