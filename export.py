"""Export the corpus as the army builder's per-army files.

The army builder (Warhammer_Calculator_Edition) reads static JSON, a game
system as a folder: `manifest.json`, `composition.json`,
`common-magic-items.json`, and per army `factions/{key}.json` and
`factions/{key}-extras.json`. This builds the whole edition - the rulebook
and every army book - as one formatVersion 2 bundle in memory, which the gate
checks against the source, and writes the folder mapped from it
(exporter/builder.py, docs/faction-files.md). The bundle itself is written
only on request, with `--bundle`.

Nothing here parses Typst source. Every record in a book - a unit, a magic
item, an upgrade, a spell, a run-in head in a prose chapter - drops a
`<meta>` metadata element as it renders, and `typst eval` returns those with
the headings in document order, with content values serialised as trees. The
template is the schema: add a field to `UNIT_FIELDS` and it is exported;
rename a magic-item category and the export follows. The two chapters that
have no record form - an army's special rules, and the rulebook's prose - are
exported from the chapter body the column code drops, cut at the heads the
way `balanced-columns(whole: true)` cuts it.

The bundle's shape, top down (docs/format.md has the full description and
worked examples):

  formatVersion             2
  system, version, source   the edition, the rulebook's version, the commit
  rulebook
    rules        {name: text}   every headed rule under SPECIAL RULES
    items        [..]           the common magic items, by category
    lores        [..]           the eight lores, spells with level and cast
    weapons      [..]           WEAPONS & ARMOUR heads with their profile rows
    chapters     [..]           the whole book as a heading tree, for the rest
  composition               CHOOSING YOUR ARMY as data: percentages, duplicates
  factions {slug:
    id, name, version, align
    rules        [{id, name, text}]         ARMY SPECIAL RULES
    items        [{id, category, name, cost, type, only, bound, oneUse, common, text}]
    upgrades     [{id, chapter, group, name, cost, only, bound, oneUse, text}]
    lores        [{id, name, spells: [{name, level, cast, text}]}]
    prose        [{chapter, name, text}]  heads of any other prose chapter
    composition  {unitConstraints: [..]}  the book's own limits, from unit notes
    units        [{id, name, chapter, category, section, tier, named, profiles,
                   unitSizeParsed, equipmentList, specialRulesList,
                   optionGroups, <fields>..}]
  }

formatVersion 2 added the ids, the typed `optionGroups` beside `options`, the
parsed unit size and list forms, and `composition`. The list forms split
EQUIPMENT and SPECIAL RULES only where the source wrote them as a string; in
`specialRulesList` a lowercase fragment continues the rule before it and a
trailing "." or "," comes off. Every formatVersion 1 field kept its value;
the new data is in new fields beside it. Ids are minted from the source
names on every run (exporter/ids.py), so a name corrected in the source
changes its id.

A unit's fields keep the template's vocabulary in camelCase: `unit-size` is
`unitSize`, and a companion `special-rules-body` is `specialRulesBody`. A
field's value says by its type what it is, as it does in the book: a string
is the printed line; a list of {name, text} is named rules; under `options`
a list of option records is priced options, each with the line as printed in
`raw` and the price parsed out of it where the line ends in "+N points[/model]";
a list of strings is a flat bullet list as printed (the lores under MAGIC,
the lines under NOTES). Anything else written as markup arrives as text,
paragraphs on their own lines, a table one row per line with cells divided
by " | ".

    python export.py                       # build/war/, the builder's folder
    python export.py --out DIR             # into DIR, overwriting only its own files
    python export.py --bundle path.json    # and the formatVersion 2 bundle
    python export.py --check               # export, then verify against src/ and out/

`--check` is the gate: every unit, item, spell, upgrade and rule head the
source declares is in the bundle, every string field is byte-identical to the
source and none is cut short (its line wrapped into its body, a special
rule's bracket left open), every printed option line is in `optionGroups`
exactly once and is in the source, the typed keys an army book stores on its
option lines and units (`typed_faction`) rebuild exactly the `optionGroups`
and unit constraints the classifier derives, every word of exported text is a
word on the rendered page, and the bundle conforms to schema/war.schema.json. An
army book's source is its `src/<slug>.json`, its values printed as the
template prints them; the rulebook's is its markup and src/core-rules.json. Then
the builder's files: each conforms to schema/builder.schema.json, every
record and option line of the bundle is in them, and they pass the builder's
own data tests. It then prints the build report: groups and choices per
faction, what stayed unclassified, unit sizes that did not parse, ids that
needed a suffix, and per army what the builder gets.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

from exporter import builder
from exporter import schema as war_schema
from exporter.composition import count_of, heads_under, rulebook_composition, unit_constraints
from exporter.ids import Ids, slug
from exporter.options import (Context, choices_of_groups, family_patterns, lines_of, norm_rule,
                              option_groups, raws_of_groups, singular)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
TYPST = os.environ.get("TYPST", "typst")
FORMAT_VERSION = 2
SCHEMA = ROOT / "schema" / "war.schema.json"
BUILDER_SCHEMA = ROOT / "schema" / "builder.schema.json"
CORE_RULES = ROOT / "src" / "core-rules.json"
# The sections of `weapons` in src/core-rules.json, by key, and the heading each prints.
WEAPON_SECTIONS = {"close-combat": "CLOSE COMBAT WEAPONS", "missile": "MISSILE WEAPONS",
                   "armour": "ARMOUR"}
# The charts `rolls` in src/core-rules.json sets, by the chapter that sets them, one each.
ROLL_CHAPTERS = {
    "SHOOTING": ("to-hit-shooting", "to-hit-shooting second-roll", "to-hit-shooting re-roll",
                 "to-wound", "save", "save-modifier"),
    "CLOSE COMBAT": ("to-hit-combat", "to-wound", "save-modifier"),
}
# The axis labels the two grids print, which no other chart has.
ROLL_LABELS = ("TARGET'S WEAPON SKILL", "ATTACKER'S WEAPON SKILL",
               "TARGET'S TOUGHNESS", "ATTACKER'S STRENGTH")
# The points categories `composition` in src/core-rules.json sets, and every
# key the book calls it with.
COMPOSITION_CATEGORIES = ("characters", "core", "special", "rare")
COMPOSITION_KEYS = COMPOSITION_CATEGORIES + ("cost-limit", "duplicates")
# A #composition(..) call in a book's markup, by its key.
COMPOSITION_CALL = r'^#composition\([^\n]*?,\s*"([a-z-]+)"\s*\)'


@cache
def core_rules(key: str):
    """The section `key` of src/core-rules.json, the rulebook's data. Cached and
    shared, so a caller reads it and never changes it."""
    return json.loads(CORE_RULES.read_text(encoding="utf-8"))[key]


def roll_charts() -> dict[str, tuple[list[str], str | None]]:
    """The charts `rolls` in src/core-rules.json sets in the rulebook, by name:
    the header row each opens with, and the label after it that tells the two
    grids apart. A grid's header follows the section's `print`."""
    rolls = core_rules("rolls")

    def span(key: str) -> list[str]:
        first, last = rolls[key]["print"]
        return [str(n) for n in range(first, last + 1)]

    return {
        "to-hit-combat": (["", *span("to-hit-combat")], "ATTACKER'S WEAPON SKILL"),
        "to-wound": (["", *span("to-wound")], "ATTACKER'S STRENGTH"),
        "save-modifier": (["Strength:", "Save modifier:"], None),
        "save": (["Save modifier:", "Save:"], None),
        "to-hit-shooting": (["Ballistic Skill", *span("to-hit-shooting")], None),
        "to-hit-shooting second-roll": (["To Hit Score", "Requirement to Hit:"], None),
        "to-hit-shooting re-roll": (["To Hit Score", "Requirement to Hit on re-roll:"], None),
    }

# Everything the export needs from a book, in document order: the headings,
# so a record knows the chapter it is in, and every record's metadata.
PROBE = (
    '(meta: query(<book-meta>).first().value, '
    'events: query(selector.or(heading.where(outlined: true), <meta>)).map(it => '
    'if it.func() == heading { (kind: "heading", level: it.level, body: it.body) } '
    'else { it.value }))'
)


def read_book(path: Path) -> dict:
    out = subprocess.run(
        [TYPST, "eval", PROBE, "--in", str(path), "--root", str(ROOT)],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    if out.returncode != 0:
        raise SystemExit(f"export: could not read {path.name}:\n{out.stderr.strip()}")
    return json.loads(out.stdout)


# --- content trees to text ----------------------------------------------------

# Elements that carry no words a reader of the data wants: page furniture,
# pictures, the dotted leader of an option line, a floated diagram.
SKIP = {"pagebreak", "colbreak", "v", "h", "image", "place", "repeat", "line",
        "hline", "vline", "counter", "context", "hide", "outline", "entry"}

# Records whose head and text stand inside a prose body as well as in their own
# metadata. The walker drops them from the prose - the record is the source -
# up to the paragraph break that ends the record.
RECORDS = {"magic-item", "upgrade", "spell"}


class Walker:
    """Turn a serialised content tree into blocks.

    A block is one of:
      ("p", text)
      ("list", [item, ..])        item = {"text": str, "sub": [item, ..]}
      ("table", [[cell, ..], ..])  first row is the header
      ("head", name, cost)        a `namecost` head
      ("heading", level, text)
    """

    def __init__(self) -> None:
        self.out: list[tuple] = []
        self.cur: list[str] = []
        self.list_open = False
        self.suppress = False

    # -- inline -------------------------------------------------------------

    def inline(self, s: str) -> None:
        if not self.suppress:
            self.cur.append(s)

    def flush(self) -> None:
        text = clean("".join(self.cur))
        self.cur = []
        if text:
            self.out.append(("p", text))
            self.list_open = False

    def push(self, block: tuple) -> None:
        self.flush()
        if not self.suppress:
            self.out.append(block)
            self.list_open = False

    # -- walk ---------------------------------------------------------------

    def walk(self, node) -> None:
        if node is None:
            return
        if isinstance(node, str):
            self.inline(node)
            return
        if isinstance(node, list):
            for n in node:
                self.walk(n)
            return
        if not isinstance(node, dict):
            self.inline(str(node))
            return
        f = node.get("func")
        if f in SKIP:
            return
        if f == "text" and "text" in node:
            self.inline(node["text"])
        elif f == "space":
            self.inline(" ")
        elif f == "linebreak":
            self.inline("\n")
        elif f == "parbreak":
            self.flush()
            self.suppress = False
        elif f == "smartquote":
            self.inline('"' if node.get("double", True) else "'")
        elif f in ("symbol", "raw"):
            self.inline(node.get("text", ""))
        elif f == "sequence":
            for c in node.get("children", []):
                self.walk(c)
        elif f == "styled":
            self.walk(node.get("child"))
        elif f == "item":
            self.item(node)
        elif f == "block":
            self.block(node)
        elif f == "metadata":
            self.meta(node.get("value"))
        elif f == "heading":
            level = node.get("level", node.get("depth", 1))
            self.push(("heading", level, text_of(node.get("body"))))
        elif f == "table":
            self.table(node)
        elif f == "grid":
            self.flush()
            cells = [text_of(c) for c in node.get("children", [])]
            self.inline(" ".join(c for c in cells if c))
        elif "body" in node:
            self.walk(node["body"])
        elif "children" in node:
            for c in node["children"]:
                self.walk(c)
        elif "text" in node:
            self.inline(node["text"])

    def item(self, node: dict) -> None:
        self.flush()
        if self.suppress:
            return
        inner = Walker()
        inner.walk(node.get("body"))
        inner.flush()
        text = "\n".join(b[1] for b in inner.out if b[0] == "p")
        sub = [it for b in inner.out if b[0] == "list" for it in b[1]]
        item = {"text": text, "sub": sub}
        if self.list_open and self.out and self.out[-1][0] == "list":
            self.out[-1][1].append(item)
        else:
            self.out.append(("list", [item]))
            self.list_open = True

    def block(self, node: dict) -> None:
        self.flush()
        if node.get("sticky"):
            head = find_meta(node, "head")
            if head is not None:
                self.push(("head", head["name"], head["cost"]))
                return
        self.walk(node.get("body"))
        self.flush()

    def meta(self, value) -> None:
        if not isinstance(value, dict):
            return
        kind = value.get("kind")
        if kind in RECORDS:
            # The record's head and text follow, to the paragraph break; the
            # record itself arrives as its own event.
            self.flush()
            self.suppress = True

    def table(self, node: dict) -> None:
        self.flush()
        # A cell is one text however many lines it wraps to, or the text its
        # `cell` metadata holds where the page sets it otherwise: a weapon's
        # special rules, one to a line, are the list the source writes.
        def cell(x) -> str:
            held = find_meta(x, "cell")
            return " ".join((held["text"] if held else text_of(x)).split())
        cells: list[str] = []
        for c in node.get("children", []):
            f = c.get("func")
            if f in ("hline", "vline"):
                continue
            if f == "header":
                cells.extend(cell(x) for x in c.get("children", []))
            else:
                cells.append(cell(c))
        ncols = len(node.get("columns", [])) or 1
        rows = [cells[i:i + ncols] for i in range(0, len(cells), ncols)]
        self.push(("table", rows))


def find_meta(node, kind: str):
    """The first metadata value of `kind` anywhere under a node."""
    if isinstance(node, dict):
        if node.get("func") == "metadata":
            v = node.get("value")
            if isinstance(v, dict) and v.get("kind") == kind:
                return v
        for k in ("body", "child", "children"):
            if k in node:
                found = find_meta(node[k], kind)
                if found is not None:
                    return found
    elif isinstance(node, list):
        for n in node:
            found = find_meta(n, kind)
            if found is not None:
                return found
    return None


def clean(s: str) -> str:
    """Collapse the whitespace markup leaves, keep the line breaks it means."""
    s = s.replace("­", "")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    return "\n".join(lines).strip()


def blocks_of(node) -> list[tuple]:
    w = Walker()
    w.walk(node)
    w.flush()
    return w.out


def text_of(node) -> str:
    """A content tree as one string, paragraphs and list items on lines."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    return render(blocks_of(node))


def render_items(items: list[dict], depth: int = 0) -> list[str]:
    lines = []
    for it in items:
        bullet = "• " if depth == 0 else "- "
        lines.append("  " * depth + bullet + it["text"])
        lines.extend(render_items(it["sub"], depth + 1))
    return lines


def render(blocks: list[tuple]) -> str:
    """Blocks as the text a description field holds."""
    parts = []
    for b in blocks:
        if b[0] == "p":
            parts.append(b[1])
        elif b[0] == "list":
            parts.append("\n".join(render_items(b[1])))
        elif b[0] == "table":
            # One line per row, cells divided by a bar, as the page reads it.
            parts.append("\n".join(" | ".join(r) for r in b[1]))
        elif b[0] == "head":
            parts.append(b[1] + (f" ({b[2]})" if b[2] else ""))
        elif b[0] == "heading":
            parts.append(b[2])
    return "\n".join(p for p in parts if p)


# --- options ------------------------------------------------------------------

# "+5 points", "+1 point/model", "+0.5 point/model", "+2 points per model".
COST = re.compile(
    r"\s*\+\s*(?P<n>\d+(?:\.\d+)?)\s*(?:points?|pts)"
    r"(?P<per>\s*/\s*model|\s+per\s+model)?\s*\.?\s*$", re.I)
LIMIT = re.compile(r"(?:up to|worth up to|of up to)\s+(\d+)\s*points", re.I)


def number(s: str) -> int | float:
    return float(s) if "." in s else int(s)


def option_of(text: str, cost: str | None = None, sub: list | None = None) -> dict:
    """One option line as data, the printed line kept in `raw`."""
    raw = text if cost is None else f"{text} {cost}".strip()
    opt: dict = {"raw": raw}
    m = COST.search(raw)
    if m:
        opt["text"] = raw[:m.start()].rstrip(" .")
        opt["cost"] = number(m.group("n"))
        opt["perModel"] = bool(m.group("per"))
    else:
        opt["text"] = raw
        lim = LIMIT.search(raw)
        if lim:
            opt["limit"] = int(lim.group(1))
    if sub:
        opt["sub"] = sub
    return opt


def options_from_items(items: list[dict]) -> list[dict]:
    return [option_of(it["text"], sub=options_from_items(it["sub"])) for it in items]


def options_from_records(records: list[dict]) -> list[dict]:
    out = []
    for r in records:
        if r.get("kind") == "opt":
            out.append(option_of(r["desc"], r["cost"]))
        else:
            out.append(option_of(r["head"], r.get("cost"),
                                 sub=options_from_records(r["subs"])))
    return out


# --- units --------------------------------------------------------------------

def camel(key: str) -> str:
    head, *rest = key.split("-")
    return head + "".join(w.capitalize() for w in rest)


def field_value(key: str, value):
    """A unit field's value, by the type it was written in."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        if value and isinstance(value[0], dict) and value[0].get("kind") == "rule":
            return [{"name": r["name"], "text": text_of(r["body"])} for r in value]
        if value and isinstance(value[0], dict) and value[0].get("kind") in ("opt", "group"):
            return options_from_records(value)
        return [field_value(key, v) for v in value]
    if isinstance(value, dict) and "func" in value:
        blocks = blocks_of(value)
        if blocks and all(b[0] == "list" for b in blocks):
            items = [it for b in blocks for it in b[1]]
            # OPTIONS written as a markup list, which 953 entries are: priced
            # lines. Any other field that is only a flat list - the lores a
            # wizard may use under MAGIC, the lines under NOTES - is its items.
            if key in ("options", "options-body"):
                return options_from_items(items)
            if all(not it["sub"] and "\n" not in it["text"] for it in items):
                return [it["text"] for it in items]
        return render(blocks)
    return value


STAT_KEYS = {"m": "M", "ws": "WS", "bs": "BS", "s": "S", "t": "T", "w": "W",
             "i": "I", "a": "A", "ld": "Ld", "points": "points"}

SETTINGS = ("first", "compact", "solo", "order", "labels", "profiles")


def profile_row(row: dict) -> dict:
    out = {"name": row["name"]}
    for k, label in STAT_KEYS.items():
        v = row.get(k)
        out[label] = None if v == "" else v
    return out


def category_of(chapter: str) -> str:
    """The army-list section a chapter title names, or the title itself."""
    c = chapter.upper()
    for suffix, cat in (("SPECIAL CHARACTERS", "Special Characters"),
                        ("CHARACTER MOUNTS", "Mounts"),
                        ("CHARACTERS", "Characters"),
                        ("LORDS", "Lords"), ("HEROES", "Heroes"),
                        ("CORE UNITS", "Core"), ("SPECIAL UNITS", "Special"),
                        ("RARE UNITS", "Rare")):
        if c.endswith(suffix):
            return cat
    return chapter.title()


def build_unit(ev: dict, chapter: str) -> dict:
    args = ev["args"]
    unit: dict = {"name": ev["name"], "chapter": chapter,
                  "category": category_of(chapter)}
    if "subtitle" in args:
        unit["subtitle"] = args["subtitle"]
    for flag in ("solo", "compact"):
        if args.get(flag):
            unit[flag] = True
    unit["profiles"] = [profile_row(r) for r in args.get("profiles", [])]
    for key, value in args.items():
        if key in SETTINGS or key == "subtitle":
            continue
        unit[camel(key)] = field_value(key, value)
    return unit


# --- formatVersion 2: the fields beside the record's own ------------------------

# The army-list slot a category fills, and what else the category says.
SECTIONS = {"Characters": ("characters", None, False),
            "Lords": ("characters", "lord", False),
            "Heroes": ("characters", "hero", False),
            "Special Characters": ("characters", None, True),
            "Core": ("core", None, False), "Special": ("special", None, False),
            "Rare": ("rare", None, False), "Mounts": ("mounts", None, False)}

UNIT_SIZE = re.compile(r"^\s*(\d+)\s*(?:-\s*(\d+)|(\+))?\s*$")


def unit_size_parsed(text: str) -> dict | None:
    """"15-45" -> {min: 15, max: 45}; "10+" -> {min: 10, max: None}; "1" -> {1, 1}."""
    m = UNIT_SIZE.match(text or "")
    if not m:
        return None
    lo = int(m.group(1))
    if m.group(2):
        return {"min": lo, "max": int(m.group(2))}
    if m.group(3):
        return {"min": lo, "max": None}
    return {"min": lo, "max": lo}


def split_list(text: str) -> list[str]:
    """A comma-joined field as its items, a comma inside brackets left alone."""
    return [p.strip() for p in re.split(r",\s*(?![^()]*\))", text) if p.strip()]


def rule_list(text: str) -> list[str]:
    """SPECIAL RULES as its rules, read as the builder's parser reads them: a
    fragment opening in lowercase continues the rule before it ("At them, you
    Curs!"), and a trailing "." or "," comes off."""
    items: list[str] = []
    for p in split_list(text):
        if items and p[0].islower():
            items[-1] += ", " + p
        else:
            items.append(p)
    return [p.rstrip(" .,") for p in items]


def rule_names_of(unit: dict) -> dict[str, str]:
    """The rules the unit defines itself, in any field of named records."""
    out: dict[str, str] = {}
    for v in unit.values():
        if isinstance(v, list):
            for r in v:
                if isinstance(r, dict) and "name" in r and "text" in r:
                    out[norm_rule(r["name"])] = r["name"]
    return out


class Vocab:
    """What the rulebook and a faction lend the option classifier."""

    def __init__(self, rulebook: dict) -> None:
        self.rules = {norm_rule(n) for n in rulebook["rules"]}
        self.gear = {w["name"].casefold() for w in rulebook["weapons"]
                     if w["name"].isupper() and not re.search(r"chart|firing|resolving", w["name"], re.I)}


def enrich_unit(unit: dict, args: dict, ids: Ids, vocab: Vocab, fac: dict, families,
                upgrade_names, report: dict) -> None:
    """The formatVersion 2 fields of a unit, added beside the record's own.
    `args` is the entry as the source wrote it."""
    unit["id"] = ids.assign(("units",), unit["name"])
    section, tier, named = SECTIONS.get(unit["category"], (None, None, False))
    unit["section"], unit["tier"], unit["named"] = section, tier, named
    seen: dict[str, int] = {}
    for row in unit["profiles"]:
        n = seen.get(row["name"], 0) + 1
        seen[row["name"]] = n
        key = row["name"] if n == 1 else f"{row['name']} #{n}"
        row["id"] = ids.assign(("profiles", unit["name"]), key)
    if isinstance(unit.get("unitSize"), str):
        parsed = unit_size_parsed(unit["unitSize"])
        if parsed:
            unit["unitSizeParsed"] = parsed
        else:
            report["unparsedSize"].append(f"{fac['id']}/{unit['name']}: {unit['unitSize']!r}")
    # Only a field the source wrote as a string: one written as markup arrives
    # as rendered text, and the commas in its definitions are prose.
    if isinstance(args.get("equipment"), str):
        unit["equipmentList"] = split_list(unit["equipment"])
    if isinstance(args.get("special-rules"), str):
        unit["specialRulesList"] = rule_list(unit["specialRules"])
    profiles = sorted(((r["name"], r["id"]) for r in unit["profiles"]), key=lambda p: -len(p[0]))
    ctx = Context(profiles=profiles,
                  rules=vocab.rules | {norm_rule(r["name"]) for r in fac["rules"]},
                  unit_rules=rule_names_of(unit), gear=vocab.gear,
                  families=families, upgrade_names=upgrade_names)
    unit["optionGroups"] = option_groups(unit.get("options"), ctx, ids, unit["name"], report)
    report["units"] += 1


def link_mounts(groups: list[dict], by_name: dict[str, str]) -> None:
    """A mount choice that names a unit of the book points at it."""
    for g in groups:
        for ch in g["choices"]:
            if g["kind"] == "mount":
                name = re.sub(r"^(?:a|an|the)\s+", "", ch["name"], flags=re.I).casefold()
                m = re.match(r"^(.+?)\s*\((.+)\)$", name)
                for cand in (name, m.group(1) if m else None, m.group(2) if m else None):
                    if cand and cand in by_name:
                        ch["unitId"] = by_name[cand]
                        break
            link_mounts(ch.get("options", []), by_name)


# --- formatVersion 2 from the source's typed keys ---------------------------------

# The source's kebab-case kinds and roles, as the bundle spells them.
KINDS = {"equipment": "equipment", "mount": "mount", "command": "command",
         "magic-standard": "magicStandard", "magic-items": "magicItems",
         "battle-standard": "battleStandard", "wizard-level": "wizardLevel",
         "faction-upgrade": "factionUpgrade", "special-rule": "specialRule",
         "upgrade": "upgrade"}
ROLES = {"champion": "champion", "musician": "musician", "standard-bearer": "standardBearer"}
# A single line's name where its kind or role says it (docs/faction-source.md).
KIND_NAMES = {"battle-standard": "Battle Standard", "magic-standard": "Magic Standard",
              "magic-items": "Magic Items"}
ROLE_NAMES = {"champion": "Leader", "musician": "Musician", "standard-bearer": "Standard Bearer"}
LIMIT_TYPES = {"max": "max", "limited": "limited", "per-slot": "perSlot", "ratio": "ratio",
               "general": "general", "handlers": "handlers"}


def option_name(o: dict, kind: str | None) -> str:
    """A choice's name: `name`, else `rule`, else what a single line's kind or role
    says, else the text less the bracket that `condition` or `applies-to` came from."""
    if "name" in o:
        return o["name"]
    if "rule" in o:
        return o["rule"]
    if kind in KIND_NAMES:
        return KIND_NAMES[kind]
    if kind == "command":
        return ROLE_NAMES[o["role"]]
    if "condition" in o or "applies-to" in o:
        return re.sub(r"\s*\([^()]*\)\s*$", "", o["text"])
    return o["text"]


def typed_faction(src: dict) -> tuple[list[list[dict]], list[dict]]:
    """Each unit's optionGroups and the book's unitConstraints from the typed keys
    src/<slug>.json stores, the ids minted as `enrich_unit` mints them. It reads no
    wording: the gate holds it to the classifier's, which still makes the bundle."""
    ids = Ids()
    units = faction_units(src)
    unit_ids = {u["name"]: ids.assign(("units",), u["name"]) for u in units}
    # A mount's unit by default: the book's unit named as the choice is, case aside.
    unit_named = {u["name"].casefold(): unit_ids[u["name"]] for u in units}
    all_groups: list[list[dict]] = []
    constraints: list[dict] = []
    for u in units:
        uname, seen, profile_ids = u["name"], Counter(), {}
        for row in u["profiles"]:
            seen[row["name"]] += 1
            n = seen[row["name"]]
            key = row["name"] if n == 1 else f"{row['name']} #{n}"
            profile_ids.setdefault(row["name"], ids.assign(("profiles", uname), key))
        keys: Counter = Counter()

        def choice_of(o: dict, kind: str | None, replaces: str | None, mount: bool) -> dict:
            per = o.get("per")
            ch: dict = {"id": None, "name": option_name(o, kind), "points": o.get("cost"),
                        "perModel": per == "model", "raw": printed_options([o])[0]}
            if per and per != "model":
                ch["per"] = per
            if "replaces" in o or replaces:
                ch["replaces"] = o.get("replaces", replaces)
            if "level" in o:
                ch["level"] = o["level"]
            if "level-delta" in o:
                ch["level"], ch["levelDelta"] = None, o["level-delta"]
            if "rule" in o:
                ch["rule"] = o["rule"]
            if kind is None and "applies-to" in o:
                ch["appliesTo"] = profile_ids[o["applies-to"]]
            if "condition" in o:
                ch["condition"] = o["condition"]
            if "max" in o:
                ch["min"], ch["max"] = 0, o["max"]
            if "every-models" in o:
                ch["everyModels"] = o["every-models"]
            if mount and "unit" in o:
                if o["unit"] is not None:
                    ch["unitId"] = unit_ids[o["unit"]]
            elif mount and ch["name"].casefold() in unit_named:
                ch["unitId"] = unit_named[ch["name"].casefold()]
            return ch

        def group_of(o: dict, path: str) -> dict:
            kind = KINDS[o["kind"]]
            menu = "choices" in o
            replaces = o.get("replaces") if menu else None
            if menu:
                choices = [choice_of(c, None, replaces, kind == "mount") for c in o["choices"]]
                select = o.get("select", "one")
                mn = o.get("min", 0)
                mx = o.get("max", 1 if select == "one" else len(choices))
            else:
                choices = [choice_of(o, o["kind"], None, kind == "mount")]
                count = "max" in o or "every-models" in o
                select, mn, mx = ("count" if count else "any"), o.get("min", 0), (None if count else 1)
            # A command line applies to the unit's first profile unless it names another or none.
            who = o.get("applies-to", u["profiles"][0]["name"] if kind == "command" else None)
            applies = profile_ids[who] if who is not None else None
            # The id's base, as exporter/options.py's `group_base` derives it.
            if kind == "equipment":
                base = o.get("slot", "equipment") if menu else slug(choices[0]["name"])
            elif kind == "command":
                base = o["role"]
            elif kind == "magicItems":
                base = "magic-items" + (f"-{applies}" if applies else "")
            elif kind == "factionUpgrade":
                base = slug(o["family"])
            elif kind in ("mount", "magicStandard", "battleStandard", "wizardLevel"):
                base = {"mount": "mount", "magicStandard": "magic-standard",
                        "battleStandard": "battle-standard", "wizardLevel": "wizard-level"}[kind]
            elif kind == "specialRule" and (rule := choices[0].get("rule") if len(choices) == 1
                                            else None):
                base = slug(norm_rule(rule))
            elif menu:
                base = slug(replaces) if replaces else "upgrade"
            else:
                base = slug(" ".join(choices[0]["name"].split()[:5])) if choices[0]["name"] \
                    else "upgrade"
            keys[path + o["text"]] += 1
            n = keys[path + o["text"]]
            key = path + o["text"] + ("" if n == 1 else f" #{n}")
            gid = ids.assign(("groups", uname), key, base)
            g: dict = {"id": gid, "kind": kind, "select": select, "min": mn, "max": mx,
                       "appliesTo": applies, "raw": printed_options([o])[0]}
            if kind == "command":
                g["role"] = ROLES[o["role"]]
            elif kind == "magicStandard":
                g["pointsLimit"] = o.get("limit")
            elif kind == "magicItems":
                g["pointsLimit"] = o.get("limit")
                g["itemTypes"] = o.get("item-types")
                if "families" in o:
                    g["families"] = [slug(t) for t in o["families"]]
            elif kind == "battleStandard":
                g["points"] = o.get("cost")
            elif kind == "factionUpgrade":
                g["family"] = slug(o["family"])
                if "limit" in o:
                    g["pointsLimit"] = o["limit"]
            elif kind == "specialRule":
                g["rule"] = choices[0].get("rule") if len(choices) == 1 else None
            if "condition" in o:
                g["condition"] = o["condition"]
            for ch, c in zip(choices, o["choices"] if menu else [o]):
                ch["id"] = ids.assign(("choices", uname, gid), ch["name"])
                nested = c.get("options") or []
                if nested:
                    ch["options"] = [group_of(s, path + o["text"] + " > " + ch["name"] + " > ")
                                     for s in nested]
            g["choices"] = choices
            return g

        all_groups.append([group_of(o, "") for o in u.get("options") or []])
        for lim in u.get("limits") or []:
            t = lim["type"]
            c: dict = {"type": LIMIT_TYPES[t], "unitIds": [unit_ids[uname]]}
            if t in ("max", "limited"):
                if t == "limited":
                    c["min"] = lim.get("min", 0)
                c["max"] = lim["max"]
                if "per-points" in lim:
                    c["perPoints"] = lim["per-points"]
            elif t == "ratio":
                c["max"], c["perUnit"] = 1, True
                if "requires-rule" in lim:
                    c["requiresRule"] = lim["requires-rule"]
                else:
                    c["requires"] = [unit_ids[n] for n in lim.get("requires", [])]
                    if "requires-names" in lim:
                        c["requiresNames"] = lim["requires-names"]
                    c["requiresAny"] = lim.get("requires-any", False)
            elif t == "per-slot":
                c["perSlot"] = dict(lim["per-slot"])
                c["section"] = lim["section"]
            elif t == "general":
                if "must-be-general" in lim:
                    c["mustBeGeneral"] = lim["must-be-general"]
                if "may-be-general" in lim:
                    c["mayBeGeneral"] = lim["may-be-general"]
            elif t == "handlers":
                c["handlers"] = dict(lim["handlers"])
            if "profile" in lim:
                c["profileId"] = profile_ids[lim["profile"]]
            constraints.append(c)
    return all_groups, constraints


def typed_difference(want, got, at: str) -> str | None:
    """Where the stored keys' groups first differ from the classifier's, or None."""
    if isinstance(want, dict) and isinstance(got, dict):
        for k in sorted(set(want) | set(got)):
            if k not in want or k not in got:
                return f"{at}: {k} is {got.get(k, 'absent')!r} from the stored keys, " \
                       f"{want.get(k, 'absent')!r} classified"
            if (d := typed_difference(want[k], got[k], at + "." + k)) is not None:
                return d
        return None
    if isinstance(want, list) and isinstance(got, list) and len(want) == len(got):
        for i, (w, g) in enumerate(zip(want, got)):
            label = w.get("raw", str(i)) if isinstance(w, dict) else str(i)
            if (d := typed_difference(w, g, f"{at} > {label!r}")) is not None:
                return d
        return None
    return None if want == got else f"{at}: {got!r} from the stored keys, {want!r} classified"


def typed_lines(unit: dict):
    """A unit's option lines at every depth, then its limits."""
    def walk(lines):
        for o in lines or []:
            yield o
            yield from walk(o.get("choices") or o.get("options"))
    yield from walk(unit.get("options"))
    yield from unit.get("limits") or []


def unpriced_lines(groups: list[dict]) -> set[str]:
    """The lines whose price the classifier could not read off them."""
    return {ch["raw"] for ch in choices_of_groups(groups)
            if ch["points"] is None and re.search(r"\+\d+(?:\.\d+)? points?(?:/.+)?$", ch["raw"])}


def comparable(groups: list[dict], unpriced: set[str]) -> list[dict]:
    """Groups as the stored keys say them: no `unclassified`, a single line's
    appliesTo once, on its group, and no price on a line in `unpriced`."""
    out = []
    for g in groups:
        g = {k: v for k, v in g.items() if k != "unclassified"}
        single = len(g["choices"]) == 1 and g["choices"][0]["raw"] == g["raw"]
        choices = []
        for ch in g["choices"]:
            ch = dict(ch)
            if single and ch.get("appliesTo") == g["appliesTo"]:
                ch.pop("appliesTo", None)
            if ch["raw"] in unpriced:
                for k in ("points", "perModel", "per"):
                    ch.pop(k, None)
            if "options" in ch:
                ch["options"] = comparable(ch["options"], unpriced)
            choices.append(ch)
        g["choices"] = choices
        out.append(g)
    return out


# --- books --------------------------------------------------------------------

def item_of(ev: dict, chapter: str) -> dict:
    return {"category": ev["category"], "name": ev["name"], "cost": ev["cost"],
            "type": ev.get("type"), "only": ev.get("only"),
            "bound": ev.get("bound"), "oneUse": ev.get("one-use", False),
            "common": ev.get("common", False), "chapter": chapter,
            "text": text_of(ev.get("body"))}


def spell_of(ev: dict) -> dict:
    return {"name": ev["name"], "level": ev["level"], "cast": ev.get("cast"),
            "text": text_of(ev.get("body"))}


def upgrade_of(ev: dict, chapter: str, group: str | None) -> dict:
    return {"chapter": chapter, "group": group, "name": ev["name"],
            "cost": ev["cost"], "only": ev.get("only"), "bound": ev.get("bound"),
            "oneUse": ev.get("one-use", False), "text": text_of(ev.get("body"))}


def heads_of(blocks: list[tuple]) -> tuple[str, list[dict]]:
    """A prose chapter cut at its heads: the intro, then (name, text) records."""
    intro: list[tuple] = []
    records: list[dict] = []
    for b in blocks:
        if b[0] in ("head", "heading"):
            name = b[1] if b[0] == "head" else b[2]
            records.append({"name": name, "blocks": []})
            if b[0] == "head" and b[2]:
                records[-1]["cost"] = b[2]
        elif records:
            records[-1]["blocks"].append(b)
        else:
            intro.append(b)
    out = []
    for r in records:
        rec = {"name": r["name"], "text": render(r["blocks"])}
        if "cost" in r:
            rec["cost"] = r["cost"]
        tables = [b[1] for b in r["blocks"] if b[0] == "table"]
        if tables:
            rec["tables"] = tables
        out.append(rec)
    return render(intro), out


def is_lore(title: str) -> bool:
    return "LORE" in title.upper()


def build_faction(book: dict, ids: Ids, vocab: Vocab, report: dict) -> dict:
    meta = book["meta"]
    fac: dict = {"id": meta["slug"], "name": meta["army"], "version": meta["version"],
                 "align": meta.get("align"), "rules": [], "items": [],
                 "upgrades": [], "lores": [], "prose": [], "units": []}
    written: list[dict] = []   # each unit's arguments as the source wrote them
    chapter = ""
    section: str | None = None
    lore: dict | None = None
    for ev in book["events"]:
        kind = ev.get("kind")
        if kind == "heading":
            text = text_of(ev["body"])
            if ev["level"] == 1:
                chapter, section, lore = text, None, None
                if is_lore(text):
                    lore = {"name": text, "spells": []}
                    fac["lores"].append(lore)
            elif ev["level"] == 2:
                section = text
        elif kind == "unit":
            # The credits are set as entries so they share the page grammar;
            # they are not units.
            if chapter.upper() != "CREDITS":
                fac["units"].append(build_unit(ev, chapter))
                written.append(ev["args"])
        elif kind == "magic-item":
            fac["items"].append(item_of(ev, chapter))
        elif kind == "upgrade":
            fac["upgrades"].append(upgrade_of(ev, chapter, section))
        elif kind == "spell":
            if lore is None:
                lore = {"name": chapter, "spells": []}
                fac["lores"].append(lore)
            lore["spells"].append(spell_of(ev))
        elif kind == "prose":
            intro, records = heads_of(blocks_of(ev["body"]))
            if chapter.upper() == "ARMY SPECIAL RULES":
                fac["rules"].extend(records)
            else:
                for r in records:
                    fac["prose"].append({"chapter": chapter, **r})

    # formatVersion 2: ids on every record, then the units' typed fields, which
    # need the faction's rules and upgrade families to classify against.
    for table in ("rules", "items", "upgrades", "lores"):
        for rec in fac[table]:
            rec["id"] = ids.assign((table,), rec["name"])
    families, upgrade_names = family_patterns(fac["upgrades"])
    for unit, args in zip(fac["units"], written):
        enrich_unit(unit, args, ids, vocab, fac, families, upgrade_names, report)
    by_name = {u["name"].casefold(): u["id"] for u in fac["units"]}
    constraints = []
    for unit in fac["units"]:
        link_mounts(unit["optionGroups"], by_name)
        constraints.extend(unit_constraints(unit, fac["units"]))
    if constraints:
        fac["composition"] = {"unitConstraints": constraints}
    return fac


def build_rulebook(book: dict) -> dict:
    """The rulebook as a heading tree, with the parts the builder wants lifted out."""
    meta = book["meta"]
    chapters: list[dict] = []
    stack: list[dict] = []
    items: list[dict] = []
    lores: list[dict] = []
    seen_headings: list[str] = []   # headings a prose body already placed
    lore: dict | None = None

    def open_node(level: int, title: str) -> None:
        nonlocal stack
        node = {"title": title, "level": level, "text": "", "heads": [], "children": []}
        while stack and stack[-1]["level"] >= level:
            stack.pop()
        (stack[-1]["children"] if stack else chapters).append(node)
        stack.append(node)

    for ev in book["events"]:
        kind = ev.get("kind")
        if kind == "heading":
            text = text_of(ev["body"])
            # A heading inside a two-columns body was placed by the prose walk
            # already; the realised element is the same heading a second time.
            if seen_headings and seen_headings[0] == text:
                seen_headings.pop(0)
            else:
                open_node(ev["level"], text)
            if ev["level"] == 1:
                lore = {"name": text, "spells": []} if is_lore(text) else None
                if lore:
                    lores.append(lore)
        elif kind == "prose":
            blocks = blocks_of(ev["body"])
            pending: list[tuple] = []
            for b in blocks:
                if b[0] == "heading":
                    open_node(b[1], b[2])
                    seen_headings.append(b[2])
                    if b[1] == 1:
                        lore = {"name": b[2], "spells": []} if is_lore(b[2]) else None
                        if lore:
                            lores.append(lore)
                elif b[0] == "head":
                    if stack:
                        stack[-1]["heads"].append({"name": b[1], "cost": b[2],
                                                   "blocks": []})
                elif stack:
                    node = stack[-1]
                    if node["heads"]:
                        node["heads"][-1]["blocks"].append(b)
                    else:
                        node["text"] = "\n".join(t for t in (node["text"], render([b])) if t)
                else:
                    pending.append(b)
        elif kind == "magic-item":
            items.append(item_of(ev, stack[0]["title"] if stack else ""))
        elif kind == "spell":
            if lore is None:
                lore = {"name": stack[-1]["title"] if stack else "", "spells": []}
                lores.append(lore)
            lore["spells"].append(spell_of(ev))

    def finish(node: dict) -> None:
        heads = []
        for h in node["heads"]:
            rec = {"name": h["name"], "text": render(h["blocks"])}
            if h["cost"]:
                rec["cost"] = h["cost"]
            tables = [b[1] for b in h["blocks"] if b[0] == "table"]
            if tables:
                rec["tables"] = tables
            heads.append(rec)
        node["heads"] = heads
        for c in node["children"]:
            finish(c)

    for c in chapters:
        finish(c)

    def find(title: str) -> dict | None:
        return next((c for c in chapters if c["title"].upper() == title), None)

    # Every headed rule under SPECIAL RULES, whatever its depth: the chapter's
    # own level-3 heads and those under DEPLOYMENT / FORMATION SPECIAL RULES.
    rules: dict[str, str] = {}

    def collect(node: dict, depth: int) -> None:
        if depth >= 3 and node["level"] >= 3:
            rules[node["title"]] = "\n".join(
                t for t in ([node["text"]] + [h["name"] + "\n" + h["text"] for h in node["heads"]]
                            + [c["title"] + "\n" + c["text"] for c in node["children"]]) if t)
        for c in node["children"]:
            collect(c, c["level"])

    special = find("SPECIAL RULES")
    if special:
        for c in special["children"]:
            collect(c, c["level"])
        for h in special["heads"]:
            rules[h["name"]] = h["text"]

    weapons: list[dict] = []
    arms = find("WEAPONS & ARMOUR")
    if arms:
        def lift(node: dict, section: str) -> None:
            for h in node["heads"]:
                weapons.append({"section": section, **h})
            for c in node["children"]:
                lift(c, c["title"])
        lift(arms, arms["title"])

    return {"name": meta["army"], "version": meta["version"], "rules": rules,
            "items": items, "lores": lores, "weapons": weapons,
            "chapters": chapters}


# --- assembly -----------------------------------------------------------------

def git_head() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                             text=True, cwd=ROOT)
        return out.stdout.strip() or None
    except OSError:
        return None


def new_report() -> dict:
    return {"units": 0, "groups": 0, "choices": 0, "unclassified": 0,
            "unparsedSize": [], "suffixed": []}


def export() -> tuple[dict, dict[str, dict], dict]:
    """The export, the raw probe of each book by slug for the gate, and the report."""
    paths = sorted(p for p in ROOT.glob("src/*.typ") if p.name != "template.typ")
    with ThreadPoolExecutor() as pool:
        books = list(pool.map(read_book, paths))
    raw: dict[str, dict] = {b["meta"]["slug"]: b for b in books}
    rules_books = [b for b in books if b["meta"]["layout"] == "rules"]
    if not rules_books:
        raise SystemExit("export: no book declares layout: \"rules\"")
    rulebook = build_rulebook(rules_books[0])
    data: dict = {"formatVersion": FORMAT_VERSION, "system": "war",
                  "version": rules_books[0]["meta"]["version"], "source": git_head(),
                  "rulebook": rulebook, "composition": rulebook_composition(rulebook),
                  "factions": {}}
    vocab = Vocab(rulebook)
    report: dict = {"factions": {}}
    for book in books:
        meta = book["meta"]
        if meta["layout"] == "rules":
            continue
        ids = Ids()
        rep = new_report()
        data["factions"][meta["slug"]] = build_faction(book, ids, vocab, rep)
        rep["suffixed"] = ids.suffixed
        report["factions"][meta["slug"]] = rep
    return data, raw, report


# --- the gate -----------------------------------------------------------------

def words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


# Keys whose value is data the export made up, not words from the page: ids,
# kinds and the slugs that point at other records.
NOT_TEXT = {"tables", "id", "kind", "select", "role", "family", "families", "appliesTo",
            "section", "tier", "itemTypes", "unitIds", "profileId", "requires", "type",
            "unitId", "per"}


def texts_of(value) -> list[str]:
    """Every string anywhere in a JSON value that came from the page.

    A record's `tables` restate its `text` cell by cell, so they are skipped:
    the text is checked, and a lone cell has no row to say it is one. The
    ids and kinds of formatVersion 2 are skipped for the plainer reason that
    they are not on the page.
    """
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [t for k, v in value.items() if k not in NOT_TEXT for t in texts_of(v)]
    if isinstance(value, list):
        return [t for v in value for t in texts_of(v)]
    return []


def unescape_markup(typst_src: str) -> str:
    """Typst markup escapes undone: `1\\-2` is printed 1-2, `\\*` is an asterisk."""
    return re.sub(r"\\([^A-Za-z0-9\s])", r"\1", typst_src)


# --- the gate: an army book's source, src/<slug>.json ---------------------------

def faction_source(slug: str) -> dict:
    """An army book as its source holds it (docs/faction-source.md)."""
    return json.loads((ROOT / "src" / f"{slug}.json").read_text(encoding="utf-8"))


def faction_units(src: dict) -> list[dict]:
    """The book's units in page order; CREDITS are not units."""
    return [u for c in src["chapters"] if c["kind"] == "units" for u in c["units"]]


def spell_blocks(value) -> int:
    """The `spell` blocks anywhere in a value: a special character's own spell."""
    if isinstance(value, dict):
        return ("spell" in value) + sum(spell_blocks(v) for v in value.values())
    if isinstance(value, list):
        return sum(spell_blocks(v) for v in value)
    return 0


def faction_counts(src: dict) -> dict[str, int]:
    """Every record the source declares, by the bundle's tables."""
    chapters = src["chapters"]
    units = faction_units(src)
    return {
        "units": len(units),
        "items": sum(len(s["items"]) for c in chapters if c["kind"] == "magic-items"
                     for s in c["sections"]),
        "spells": (sum(len(c["spells"]) for c in chapters if c["kind"] == "lore")
                   + spell_blocks(units)),
        "upgrades": sum(len(c["upgrades"]) + sum(len(g["upgrades"]) for g in c.get("groups", []))
                        for c in chapters if c["kind"] == "upgrades"),
        "rules": sum(len(c["rules"]) for c in chapters
                     if c["kind"] == "special-rules" and c["title"].upper() == "ARMY SPECIAL RULES"),
    }


def printed_price(cost, per) -> str:
    """An option's price as src/template.typ's `_price` prints it."""
    if cost == 0:
        return "free"
    # Typst prints a whole-number float without its ".0".
    n = int(cost) if float(cost).is_integer() else cost
    return f"+{n} {'point' if cost <= 1 else 'points'}" + (f"/{per}" if per else "")


def printed_options(options) -> list[str]:
    """Every option line the source prints, its price in the stock wording."""
    out: list[str] = []
    for o in options or []:
        out.append(f"{o['text']} {printed_price(o['cost'], o.get('per'))}" if "cost" in o
                   else o["text"])
        out.extend(printed_options(o.get("choices") or o.get("options")))
    return out


def printed_field(unit: dict, key: str) -> str | None:
    """A unit field the source holds as a value, as the page prints it."""
    if key == "subtitle":
        return unit.get("subtitle")
    v = unit.get(key)
    if key == "unit-size" and isinstance(v, dict):
        if v["max"] == v["min"]:
            return str(v["min"])
        return f"{v['min']}+" if v["max"] is None else f"{v['min']}-{v['max']}"
    if key == "troop-type" and isinstance(v, dict):
        return v["type"] + (f" ({', '.join(v['keywords'])})" if "keywords" in v else "")
    if key in ("equipment", "special-rules") and isinstance(v, list):
        # No names over a block: the block is the field's value, not a string.
        return None if not v and key + "-body" in unit else ", ".join(v)
    return v if isinstance(v, str) else None


def block_texts(value) -> list[str]:
    """The words of a body: each paragraph and list item a string, runs joined."""
    def line(p) -> str:
        return p if isinstance(p, str) else "".join(
            r if isinstance(r, str) else next(iter(r.values())) for r in p)
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        if value and all(isinstance(r, str) or (isinstance(r, dict) and len(r) == 1
                                                and set(r) <= {"emph", "strong", "runin"})
                         for r in value) and not all(isinstance(r, str) for r in value):
            return [line(value)]
        return [t for v in value for t in block_texts(v)]
    if isinstance(value, dict):
        if "text" in value and "items" in value:
            return [line(value["text"])] + block_texts(value["items"])
        return [t for k, v in value.items() if k not in ("rule", "head") for t in block_texts(v)]
    return []


def letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


class Page:
    """What the rendered book says, two ways.

    `stream` is every letter in order and nothing else, as render_text.py
    reads a book: blind to spacing, hyphenation, folios and punctuation, so a
    line of exported text is on the page if its letters are a run of it.
    `words` is for lines too short for a run to mean much. A soft hyphen
    before a line break is a break the layout put in, and the halves are one
    word; a hard hyphen before one is either that or a compound the source
    wrote ("non-physical"), which the text cannot tell apart, so both
    readings count.
    """

    def __init__(self, pdf: Path) -> None:
        import pymupdf
        doc = pymupdf.open(pdf)
        text = "\n".join(page.get_text("text") for page in doc)
        text = text.replace("­\n", "").replace("­", "")
        joined = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
        self.stream = letters(text)
        self.words = set(words(text)) | set(words(joined))

    def has(self, line: str, cell: bool = False) -> bool:
        run = letters(line)
        if len(run) >= 12 and not cell:
            return run in self.stream
        # Short lines, and table cells: a cell of prose beside another is
        # read by the PDF a line of each in turn, so its run is broken though
        # every word is there.
        return all(w in self.words or (len(w) >= 6 and w in self.stream)
                   for w in words(line))


def count_src(src: str, pattern: str) -> int:
    return len(re.findall(pattern, src, re.M))


def rulebook_rules_in_src() -> int:
    """The rulebook's special rules, which live in `special-rules` in
    src/core-rules.json, not its markup."""
    data = core_rules("special-rules")
    return len(data["rules"]) + sum(len(g["rules"]) for g in data["groups"])


def rulebook_items_in_src() -> int:
    """The rulebook's common magic items, which live in `magic-items` in
    src/core-rules.json, not its markup."""
    data = core_rules("magic-items")
    return sum(len(s["items"]) for s in data["sections"])


def rulebook_spells_in_src() -> int:
    """The rulebook's lores, which live in `spells` in src/core-rules.json, not its markup."""
    data = core_rules("spells")
    return sum(len(l["spells"]) for l in data["lores"])


def rulebook_troop_types_in_src() -> int:
    """The rulebook's troop types, which live in `troop-types` in
    src/core-rules.json, not its markup."""
    return len(core_rules("troop-types")["types"])


def troop_type_heads_in_src(src: str) -> int:
    """The level-2 heads under TROOP TYPES: none, as the types are in
    `troop-types` in src/core-rules.json."""
    m = re.search(r"^= TROOP TYPES\b[^\n]*\n(.*?)(?=^= |\Z)", src, re.S | re.M)
    return count_src(m.group(1), r"^== ") if m else 0


def rulebook_weapons_in_src() -> dict[str, int]:
    """The rulebook's weapons and armour by section heading, which live in
    `weapons` in src/core-rules.json."""
    data = core_rules("weapons")
    return {title: len(data[key]["items"]) for key, title in WEAPON_SECTIONS.items()}


def weapon_markup_in_src(src: str) -> int:
    """The section heads under WEAPONS & ARMOUR, and the profiles before ARTILLERY:
    none, as the sections are in `weapons` in src/core-rules.json."""
    m = re.search(r"^= WEAPONS & ARMOUR\b[^\n]*\n(.*?)(?=^= |\Z)", src, re.S | re.M)
    if not m:
        return 0
    heads = "|".join(re.escape(t) for t in WEAPON_SECTIONS.values())
    before = re.split(r"^== ARTILLERY\b", m.group(1), maxsplit=1, flags=re.M)[0]
    return (count_src(m.group(1), rf"^== (?:{heads})[ \t]*$")
            + count_src(before, r"^#(?:namecost|minitable)\("))


def roll_markup_in_src(src: str) -> int:
    """What is left of the to-hit, to-wound and save charts in a book's markup:
    a #chart opening with one of their header rows, or a grid's whatever its
    range, a grid's axis label, and the two Ballistic Skill paragraphs the
    import flattened. None, as `rolls` in src/core-rules.json sets them."""
    heads = {tuple(h) for h, _ in roll_charts().values() if h[0]}
    rows = "|".join(r"\s*,\s*".join(re.escape(json.dumps(c)) for c in h) for h in heads)
    labels = "|".join(re.escape(json.dumps(name)) for name in ROLL_LABELS)
    return (count_src(src, rf"^#chart\(\(\(\s*(?:{rows})\s*\)")
            + count_src(src, r'^#chart\(\(\(\s*""(?:\s*,\s*"\d+")+\s*\)')
            + count_src(src, rf"^#chartlabel\(\s*(?:{labels})\s*\)")
            + count_src(src, r"^\*Ballistic Skill(?:\* 1 2 3 | Requirement to Hit on re-roll)"))


def roll_charts_in_export(events: list[dict]) -> Counter:
    """The to-hit, to-wound and save charts among a book's prose tables, by
    chapter and name. The bundle keeps a table whole only under a head, so they
    are read from the prose the chapters are built from, in which a chapter's
    heading comes before its tables."""
    kinds = roll_charts()
    found: Counter = Counter()
    chapter = ""
    for ev in events:
        if ev.get("kind") == "heading" and ev["level"] == 1:
            chapter = text_of(ev["body"])
        if ev.get("kind") != "prose":
            continue
        blocks = blocks_of(ev["body"])
        for i, b in enumerate(blocks):
            if b[0] == "heading" and b[1] == 1:
                chapter = b[2]
            if b[0] != "table":
                continue
            after = blocks[i + 1] if i + 1 < len(blocks) else ("",)
            for name, (head, label) in kinds.items():
                if b[1][:1] == [head] and (label is None or after == ("p", label)):
                    found[(chapter, name)] += 1
    return found


def composition_markup_in_src(src: str) -> int:
    """What is left of the army composition limits in a book's markup: a
    sentence `composition` in src/core-rules.json writes, or a #chart opening
    with the DUPLICATE CHOICES header row. None, as the section sets them."""
    return (count_src(src, r"^You can spend up to \d+% of your points on")
            + count_src(src, r"^You must spend a minimum of \d+% of your points on")
            + count_src(src, r"^(?:Unlike other types of units, there|There) is no maximum "
                             r"to the proportion of your points")
            + count_src(src, r"^No single character or unit in your army may cost more than")
            # The whole header row: another chart of the rulebook opens on "Points Level:".
            + count_src(src, r'^#chart\(\(\(\s*"Points Level:"\s*,\s*"Special Units:"\s*,'
                             r'\s*"Rare Units:"\s*\)'))


def composition_limit(col: dict, b: int) -> int:
    """A duplicates column's limit at `b` full bands, as `composition` in
    src/core-rules.json writes the column."""
    f = col["formula"]
    v = f.get("base", 0) + f["bands"] * b
    return max(v, col["at-least"]) if "at-least" in col else v


def duplicates_example_wrong(rulebook: dict) -> list[str]:
    """Each figure the example under the DUPLICATE CHOICES chart gives that
    `composition` in src/core-rules.json does not. The example stays prose in
    the book, so nothing writes it from the data: at every points level it
    names, it must allow as many of one Special and one Rare unit as the
    formula does."""
    dup = core_rules("composition")["duplicates"]
    chapter = next((c for c in rulebook.get("chapters", [])
                    if c["title"].upper() == "CHOOSING YOUR ARMY"), None)
    head = heads_under(chapter).get("DUPLICATE CHOICES", {}) if chapter else {}
    wrong = []
    for line in head.get("text", "").split("\n"):
        if not re.match(r"Example\b", line.strip()):
            continue
        levels = list(re.finditer(r"\b(\d+) points\b", line))
        for i, m in enumerate(levels):
            # A level's figures run to the next level the example names.
            part = line[m.end():levels[i + 1].start() if i + 1 < len(levels) else None]
            points = int(m.group(1))
            for col in ("special", "rare"):
                want = composition_limit(dup[col], points // dup["band"])
                f = re.search(rf"\b(\w+) of (?:the same|each) {col} unit\b", part, re.I)
                if not f:
                    wrong.append(f"names no number of one {col} unit at {points} points, "
                                 f"where src/{CORE_RULES.name}'s composition gives {want}")
                elif count_of(f.group(1)) != want:
                    wrong.append(f"allows {f.group(1)} of one {col} unit at {points} points, "
                                 f"where src/{CORE_RULES.name}'s composition gives {want}")
    return wrong


def composition_from_src() -> dict:
    """What exporter/composition.py should read off CHOOSING YOUR ARMY, from
    `composition` in src/core-rules.json: each category's percentages, the cost
    limit, and the duplicates chart in the shape duplicates_of gives it."""
    data = core_rules("composition")
    categories = {}
    for key in COMPOSITION_CATEGORIES:
        c = data[key]
        cat = {"minPercent": c["min"] / 100} if "min" in c else {}
        # The page says there is no maximum, which composition.py reads as None.
        cat["maxPercent"] = c["max"] / 100 if "max" in c else None
        categories[key] = cat
    dup = data["duplicates"]
    band, (first, last) = dup["band"], dup["print"]
    duplicates = {
        key: {"bands": [{"minPoints": b * band, "maxPoints": (b + 1) * band - 1,
                         "max": composition_limit(dup[key], b)}
                        for b in range(first, last + 1)],
              "beyond": {"everyPoints": band, "add": dup[key]["formula"]["bands"]}}
        for key in ("special", "rare")
    }
    return {"pointsCategories": categories,
            "singleUnitMaxPercent": data["cost-limit"]["max"] / 100,
            "duplicates": duplicates}


TEXT_PARTS = ("rules", "items", "upgrades", "lores", "prose", "units",
              "weapons", "chapters")


def check(data: dict, raw: dict[str, dict], report: dict, files: dict[str, object]) -> int:
    """Verify the export against the source and the render, and the builder's
    files against the export. Returns failures."""
    failures = 0

    def fail(msg: str) -> None:
        nonlocal failures
        failures += 1
        print("  FAIL " + msg)

    slugs = sorted(data["factions"])
    print(f"{len(slugs)} factions, rulebook {data['rulebook']['version']}, "
          f"formatVersion {data['formatVersion']}")
    totals = Counter()
    unresolved: Counter = Counter()
    unpriced_all: list[str] = []
    rulebook_rules = {k.casefold() for k in data["rulebook"]["rules"]}

    # 0. The file conforms to the schema.
    if SCHEMA.exists():
        errors = war_schema.validate(data, war_schema.load(SCHEMA))
        for e in errors:
            fail(f"schema: {e}")
    else:
        fail(f"schema: {SCHEMA.relative_to(ROOT)} is missing")

    for slug in slugs + ["rulebook"]:
        book = data["rulebook"] if slug == "rulebook" else data["factions"][slug]
        # An army book's source is its JSON; the rulebook's its markup and core-rules.json.
        if slug == "rulebook":
            src = (ROOT / "src" / "rulebook.typ").read_text(encoding="utf-8")
            fsrc = None
        else:
            src = None
            if not (ROOT / "src" / f"{slug}.json").exists():
                fail(f"{slug}: no src/{slug}.json - the book is still Typst; convert it with "
                     f"`python extract/to_faction.py {slug}`")
                continue
            fsrc = faction_source(slug)

        # 1. Every record the source declares is in the file.
        if fsrc is not None:
            want = faction_counts(fsrc)
        else:
            want = {
                "units": count_src(src.split("\n= CREDITS\n")[0], r'^#unit\('),
                "items": count_src(src, r'^#(?:magic-weapon|magic-armour|talisman|arcane-item|enchanted-item|magic-standard)\('),
                "spells": count_src(src, r'^#spell\('),
                "upgrades": count_src(src, r'^#upgrade\('),
            }
        got = {
            "units": len(book.get("units", [])),
            "items": len(book["items"]),
            "spells": sum(len(l["spells"]) for l in book["lores"]),
            "upgrades": len(book.get("upgrades", [])),
            "rules": len(book["rules"]),
        }
        if slug == "rulebook":
            # Its items and lores are its JSON alone: a record left in its
            # markup as well prints twice, and a sum of the two would pass it.
            for k, call, what, key in (
                    ("items", "magic-item", "common magic items", "magic-items"),
                    ("spells", "#spell(", "lores", "spells")):
                if want[k]:
                    fail(f"rulebook: rulebook.typ still has {call} markup ({want[k]}); "
                         f"the {what} are in src/{CORE_RULES.name}'s {key}")
            # A type left as a heading prints twice; the count below sees it too,
            # but this names the cause.
            if heads := troop_type_heads_in_src(src):
                fail(f"rulebook: rulebook.typ still has troop type headings ({heads}); "
                     f"the troop types are in src/{CORE_RULES.name}'s troop-types")
            # A #troop-types(..) call lost or repeated drops or doubles every type.
            troop_chapter = next((c for c in book["chapters"] if c["level"] == 1
                                  and c["title"].upper() == "TROOP TYPES"), None)
            if troop_chapter is None:
                fail("rulebook: no TROOP TYPES chapter in the export")
            else:
                sets = sum(c["level"] == 2 for c in troop_chapter["children"])
                if sets != (has := rulebook_troop_types_in_src()):
                    fail(f"rulebook: TROOP TYPES sets {sets} troop types, "
                         f"src/{CORE_RULES.name}'s troop-types has {has}")
            # The same for the weapons and armour, section by section.
            if left := weapon_markup_in_src(src):
                fail(f"rulebook: rulebook.typ still has weapons and armour markup ({left}); "
                     f"the weapons and armour are in src/{CORE_RULES.name}'s weapons")
            if not any(c["level"] == 1 and c["title"].upper() == "WEAPONS & ARMOUR"
                       for c in book["chapters"]):
                fail("rulebook: no WEAPONS & ARMOUR chapter in the export")
            else:
                for title, has in rulebook_weapons_in_src().items():
                    sets = sum(w["section"] == title for w in book["weapons"])
                    if sets != has:
                        fail(f"rulebook: WEAPONS & ARMOUR sets {sets} {title.lower()}, "
                             f"src/{CORE_RULES.name}'s weapons has {has}")
                # A profile left in ARTILLERY's markup as well as in the data prints twice.
                names = Counter(w["name"].casefold() for w in book["weapons"])
                for name, n in sorted(names.items()):
                    if n > 1:
                        fail(f"rulebook: WEAPONS & ARMOUR sets {name.upper()} {n} times")
            # The to-hit, to-wound and save charts have no record: one left in
            # markup as well prints twice, and a roll-chart call lost, doubled
            # or moved to another chapter is a chart missing where it is read.
            if left := roll_markup_in_src(src):
                fail(f"rulebook: rulebook.typ still has to-hit, to-wound or save chart markup "
                     f"({left}); src/{CORE_RULES.name}'s rolls sets them")
            charts = roll_charts_in_export(raw[slug]["events"])
            expected = Counter((ch, name) for ch, names in ROLL_CHAPTERS.items()
                               for name in names)
            for ch, name in sorted(set(charts) | set(expected)):
                if charts[(ch, name)] != expected[(ch, name)]:
                    fail(f"rulebook: {ch or 'the front matter'} sets the {name} chart "
                         f"{charts[(ch, name)]} times, expected {expected[(ch, name)]}")
            # The army composition limits have no record either: a sentence
            # left in markup as well prints twice, a call doubled is counted,
            # and a call lost, moved under another head or swapped with another
            # reads back off the page as a value src/core-rules.json's composition
            # does not give.
            if left := composition_markup_in_src(src):
                fail(f"rulebook: rulebook.typ still has army composition markup ({left}); "
                     f"src/{CORE_RULES.name}'s composition sets it")
            calls = Counter(re.findall(COMPOSITION_CALL, src, re.M))
            for key in COMPOSITION_KEYS:
                if calls[key] != 1:
                    fail(f"rulebook: rulebook.typ sets the composition {key} {calls[key]} times, "
                         f"expected 1")
            comp_want = composition_from_src()
            comp_got = data["composition"]
            pairs = [(f"pointsCategories.{k}",
                      {f: v for f, v in comp_got.get("pointsCategories", {}).get(k, {}).items()
                       if f != "expendable"},
                      comp_want["pointsCategories"][k]) for k in COMPOSITION_CATEGORIES]
            pairs += [(k, comp_got.get(k), comp_want[k])
                      for k in ("singleUnitMaxPercent", "duplicates")]
            for path, got_v, want_v in pairs:
                if got_v != want_v:
                    fail(f"rulebook: composition {path} reads {got_v!r} on the page, "
                         f"src/{CORE_RULES.name}'s composition gives {want_v!r}")
            for wrong in duplicates_example_wrong(book):
                fail(f"rulebook: the DUPLICATE CHOICES example {wrong}")
            want["rules"] = rulebook_rules_in_src()
            want["items"] = rulebook_items_in_src()
            want["spells"] = rulebook_spells_in_src()
            for k in ("units", "upgrades"):
                want.pop(k); got.pop(k)
        for k in want:
            totals[k] += got[k]
            if want[k] != got[k]:
                fail(f"{slug}: {k} source {want[k]} exported {got[k]}")

        # 2. Every field written as a string is byte-identical to the source
        # and not cut short, and every profile row is the row the source wrote.
        # The source's value counts as printed, as the template prints it.
        plain_markup = unescape_markup(src) if src is not None else None
        units = [e for e in raw[slug]["events"] if e.get("kind") == "unit"]
        written = faction_units(fsrc) if fsrc is not None else []
        for ev, unit, ju in zip(units, book.get("units", []), written, strict=False):
            if not (ev["name"] == unit["name"] == ju["name"]):
                fail(f"{slug}: unit order differs at {ev['name']!r} / {unit['name']!r} / "
                     f"{ju['name']!r}")
            for key in ju:
                if key in ("name", "profiles", "limits", "order", "labels", "compact"):
                    continue
                # A field with no names takes the block under it as its value.
                into_field = key.endswith("-body") and ju.get(key[:-5]) == []
                if key not in ev["args"] and not into_field:
                    fail(f"{slug}: {unit['name']} {key} is in the source and not set")
                want_value = printed_field(ju, key)
                if want_value is not None and ev["args"].get(key) != want_value:
                    fail(f"{slug}: {unit['name']} {key} is not the source's {want_value[:60]!r}: "
                         f"{str(ev['args'].get(key))[:60]!r}")
            for key, value in ev["args"].items():
                if isinstance(value, str) and key not in SETTINGS:
                    if value != printed_field(ju, key):
                        fail(f"{slug}: {unit['name']} {key} not in source: {value[:60]!r}")
                    out = unit.get("subtitle") if key == "subtitle" else unit.get(camel(key))
                    if out != value:
                        fail(f"{slug}: {unit['name']} {key} exported as {out!r}")
                # A string field's body opens on a list, a table or a record,
                # never on a paragraph: that is the field's own line wrapped
                # into it, and the export would hand on the line cut short.
                body = ev["args"].get(key + "-body")
                # WAR HOUNDS' unit size has a stray "v" under it, as Albion p.12 prints.
                if (isinstance(value, str) and isinstance(body, dict) and key != "unit-size"
                        and (blocks := blocks_of(body)) and blocks[0][0] == "p"):
                    fail(f"{slug}: {unit['name']} {key}: the field's line wrapped into its "
                         f"body: {blocks[0][1][:60]!r}")
            for item in unit.get("specialRulesList", []):
                depth = 0
                for ch in item:
                    depth += {"(": 1, ")": -1}.get(ch, 0)
                    if depth < 0:
                        break
                if depth != 0:
                    fail(f"{slug}: {unit['name']} special rule with unbalanced brackets: {item!r}")
            rows = [{k: v for k, v in r.items() if k != "id"} for r in unit["profiles"]]
            if [profile_row(r) for r in ev["args"].get("profiles", [])] != rows:
                fail(f"{slug}: {unit['name']} profiles differ from source")
            if [profile_row(r) for r in ju["profiles"]] != rows:
                fail(f"{slug}: {unit['name']} profiles are not the rows the source wrote")

            # 2b. formatVersion 2: the typed view holds every printed option
            # line exactly once, and the lines are the ones the source prints,
            # each price in the stock wording, as many times as it prints them.
            v1 = Counter(lines_of(unit.get("options")))
            v2 = Counter(raws_of_groups(unit.get("optionGroups", [])))
            if v1 != v2:
                lost = list((v1 - v2).elements())[:3]
                extra = list((v2 - v1).elements())[:3]
                fail(f"{slug}: {unit['name']} optionGroups differ from options: "
                     f"lost {lost!r}, extra {extra!r}")
            # Each choice's name is whole words of its own line, not a cut of one.
            for ch in choices_of_groups(unit.get("optionGroups", [])):
                name, raw_line = ch.get("name"), ch["raw"]
                if name and not re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", raw_line, re.I):
                    fail(f"{slug}: {unit['name']} option name {name!r} is not in its line "
                         f"{raw_line[:60]!r}")
            src_lines = Counter(printed_options(ju.get("options")))
            if v1 != src_lines:
                lost = list((src_lines - v1).elements())[:3]
                extra = list((v1 - src_lines).elements())[:3]
                fail(f"{slug}: {unit['name']} option lines differ from source: "
                     f"lost {lost!r}, not in source {extra!r}")

        # 2c. formatVersion 2: every unit constraint is a note the unit prints.
        if slug != "rulebook":
            by_id = {u["id"]: (u, ju) for u, ju in zip(book["units"], faction_units(fsrc))}
            for c in book.get("composition", {}).get("unitConstraints", []):
                for uid in c["unitIds"]:
                    unit, ju = by_id.get(uid, (None, None))
                    if unit is None:
                        fail(f"{slug}: constraint names no unit {uid!r}")
                        continue
                    notes = unit.get("notes")
                    notes = notes if isinstance(notes, str) else "\n".join(
                        n if isinstance(n, str) else n.get("text", "") for n in notes or [])
                    if c["raw"] not in notes:
                        fail(f"{slug}: constraint {c['raw'][:50]!r} is not a note of {unit['name']}")
                    if not any(c["raw"] in t for t in block_texts(ju.get("notes"))):
                        fail(f"{slug}: constraint {c['raw'][:50]!r} not in the source's NOTES "
                             f"of {unit['name']}")
        else:
            # `composition` in src/core-rules.json writes these sentences, not the
            # markup: they are held to the data in 1 and to the page in 3.
            written = {f"pointsCategories.{k}.{p}" for k in COMPOSITION_CATEGORIES
                       for p in ("minPercent", "maxPercent")} | {"singleUnitMaxPercent"}
            for key, sentence in data["composition"].get("sources", {}).items():
                if key in written:
                    continue
                if sentence not in plain_markup:
                    fail(f"rulebook: composition {key} sentence not in source: {sentence[:50]!r}")

        # 2d. The typed keys an army book stores rebuild, with no wording read, every
        # unit's optionGroups and the book's unitConstraints the classifier derives,
        # and each rule they name is one the rulebook, the book or the unit defines.
        if fsrc is not None:
            groups, constraints = typed_faction(fsrc)
            defined = {norm_rule(n) for n in data["rulebook"]["rules"]} \
                | {norm_rule(r["name"]) for r in book["rules"]}
            for unit, ju, got in zip(book["units"], faction_units(fsrc), groups, strict=True):
                unpriced = unpriced_lines(unit["optionGroups"])
                unpriced_all.extend(f"{slug}/{unit['name']}: {r}" for r in sorted(unpriced))
                d = typed_difference(comparable(unit["optionGroups"], unpriced),
                                     comparable(got, unpriced), "")
                if d:
                    fail(f"{slug}: {unit['name']} option keys rebuild a different group{d}")
                own = defined | set(rule_names_of(unit))
                for o in typed_lines(ju):
                    name = o.get("rule") or o.get("requires-rule")
                    if name and not {norm_rule(name), singular(norm_rule(name)),
                                     norm_rule(name) + "s"} & own:
                        fail(f"{slug}: {unit['name']} {o.get('text', 'limits')[:50]!r} names "
                             f"rule {name!r}, which nothing defines")
            want_c: dict[str, list] = defaultdict(list)
            got_c: dict[str, list] = defaultdict(list)
            for c in book.get("composition", {}).get("unitConstraints", []):
                want_c[c["unitIds"][0]].append(c)
            for c in constraints:
                got_c[c["unitIds"][0]].append(c)
            names = {u["id"]: u["name"] for u in book["units"]}
            for uid in [u for u in names if u in want_c or u in got_c]:
                w, g = want_c[uid], got_c[uid]
                for i in range(max(len(w), len(g))):
                    wc = {k: v for k, v in w[i].items() if k != "raw"} if i < len(w) else None
                    gc = g[i] if i < len(g) else None
                    if wc != gc:
                        line = w[i]["raw"][:60] if i < len(w) else "no NOTES line"
                        fail(f"{slug}: {names[uid]} limit {i + 1} ({line!r}) is {gc!r} from the "
                             f"stored keys, {wc!r} classified")
                        break

        # 3. Every line of exported text is on the rendered page.
        pdf = ROOT / "out" / f"{slug}.pdf"
        if pdf.exists():
            page = Page(pdf)
            # A table's row is tested a cell at a time: a cell holding a
            # paragraph is read whole by the PDF, but not in step with the
            # cell beside it.
            parts = {k: book[k] for k in TEXT_PARTS + ("composition",) if k in book}
            if slug == "rulebook":
                parts["composition"] = data["composition"]
            lines = [(cell, " | " in ln)
                     for t in texts_of(parts)
                     for ln in t.split("\n") for cell in ln.split(" | ") if cell.strip()]
            missing = [ln for ln, cell in lines if not page.has(ln, cell)]
            if missing:
                fail(f"{slug}: {len(missing)} of {len(lines)} lines not on the page, e.g. "
                     + "; ".join(repr(ln[:50]) for ln in missing[:3]))
        else:
            print(f"  skip {slug}: no render in out/ to compare text against")

        # 4. Diagnostic: rule names a unit cites that nothing defines.
        if slug != "rulebook":
            defined = rulebook_rules | {r["name"].casefold() for r in book["rules"]}
            for unit in book["units"]:
                own = {r["name"].casefold() for v in unit.values() if isinstance(v, list)
                       for r in v if isinstance(r, dict) and "name" in r}
                for name in cited(unit.get("specialRules", "")):
                    if name.casefold() not in defined | own:
                        unresolved[name] += 1

    print("exported: " + ", ".join(f"{totals[k]} {k}" for k in ("units", "items", "spells", "upgrades", "rules")))
    unparsed = [f"{s}/{u['name']}" for s in slugs for u in data["factions"][s]["units"]
                if isinstance(u.get("options"), str)]
    if unparsed:
        print(f"note: {len(unparsed)} units have OPTIONS that are not a plain list and "
              f"arrive as text: " + ", ".join(unparsed[:6]))
    if unpriced_all:
        print(f"note: {len(unpriced_all)} option lines whose price the classifier cannot read, "
              f"held to the stored keys without it: " + "; ".join(unpriced_all[:3]))
    if unresolved:
        print(f"note: {sum(unresolved.values())} special-rule citations name no defined rule "
              f"({len(unresolved)} distinct); most common: "
              + ", ".join(f"{n} ({c})" for n, c in unresolved.most_common(8)))
    layout_report = check_layout(data, files, fail)
    print_report(report)
    print_layout_report(layout_report, len(files))
    print("check: " + ("ok" if failures == 0 else f"{failures} failures"))
    return failures


# --- the gate: the builder's files ----------------------------------------------

# The builder's test: a line that prices magic items must be read as an allowance.
MAGIC_ITEMS_LINE = re.compile(r"Magic Items.*?\d+\s*points", re.I)

LAYOUT_KINDS = {"manifest.json": "manifest", "composition.json": "composition",
                "common-magic-items.json": "commonMagicItems"}


def layout_kind(rel: str) -> str:
    """The schema entry a file of the layout answers to."""
    return LAYOUT_KINDS.get(rel) or ("extras" if rel.endswith("-extras.json") else "faction")


def all_options(opts) -> list[dict]:
    """Every option of a list, sub-options included, in order."""
    return [x for o in opts or [] for x in [o] + all_options(o.get("subOptions"))]


def all_groups(groups: list[dict]) -> list[dict]:
    """Every formatVersion 2 group of a unit, nested ones included."""
    return [x for g in groups
            for x in [g] + [n for c in g["choices"] for n in all_groups(c.get("options", []))]]


def allowance(unit: dict) -> int | None:
    """A unit's magic-item budget as the builder resolves it, or None if it has none."""
    mi = [o for o in unit["options"] or [] if o["type"] == "magic_items"]
    if not mi:
        return None
    name = unit["name"].strip().casefold()
    hit = (next((o for o in mi if (o["appliesTo"] or "").strip().casefold() == name), None)
           or next((o for o in mi if o["appliesTo"] is None), None))
    if hit is not None:
        return hit["pointsLimit"] or 0
    return min((o["pointsLimit"] for o in mi if o["pointsLimit"] is not None), default=0)


def respelt(records: list[dict], text: str, written: list[str], kind: str, where: str,
            fail, rep: dict) -> list[str]:
    """The records' names as the builder spells them, failing one that differs from
    the printed name in more than case: its slug, and its id, must stay the same.

    The report counts those spelt by rule, and lists a name `written` in the
    builder's files that was in capitals and did not come out in normal case.
    """
    names, capitals = [], set()
    for rec in records:
        name, how = builder.spelling(rec["name"], text)
        if name.casefold() != rec["name"].casefold():
            fail(f"{where} {kind}: {rec['name']} is named {name!r}, more than a change of case")
        if how == "rule":
            rep["recordsRuled"][kind] += 1
        if builder.in_capitals(rec["name"]):
            capitals.add(rec["name"].casefold())
        names.append(name)
    rep["notNormal"] += [f"{where}/{w}" for w in written
                         if w.casefold() in capitals and not builder.normal_case(w)]
    return names


def check_layout(data: dict, files: dict[str, object], fail) -> dict:
    """Verify the builder's files against the bundle they were mapped from.

    Returns what the build report says of them.
    """
    rep: dict = {"factions": {}, "sourceDuplicates": [], "remapped": [], "ruleSpelt": [],
                 "recordsRuled": Counter(), "notNormal": []}

    # 5. Every file conforms to its entry in the builder schema.
    if BUILDER_SCHEMA.exists():
        schema = war_schema.load(BUILDER_SCHEMA)
        for rel, value in files.items():
            ref = {**schema, "$ref": f"#/$defs/{layout_kind(rel)}"}
            for e in war_schema.validate(value, ref):
                fail(f"{rel}: schema: {e}")
    else:
        fail(f"schema: {BUILDER_SCHEMA.relative_to(ROOT)} is missing")

    # 6. The system files: the manifest lists exactly the armies written.
    manifest = files["manifest.json"]
    units_files = {rel[len("factions/"):-len(".json")] for rel in files
                   if rel.startswith("factions/") and not rel.endswith("-extras.json")}
    if manifest["system"] != "war":
        fail(f"manifest.json: system is {manifest['system']!r}, not 'war'")
    if set(manifest["factions"]) != units_files:
        fail(f"manifest.json: factions differ from the files written: "
             f"{sorted(set(manifest['factions']) ^ units_files)!r}")
    for key in units_files:
        if f"factions/{key}-extras.json" not in files:
            fail(f"factions/{key}-extras.json is not written")
    if len(files["common-magic-items.json"]) != len(data["rulebook"]["items"]):
        fail(f"common-magic-items.json: {len(files['common-magic-items.json'])} items, "
             f"the rulebook has {len(data['rulebook']['items'])}")
    written = [i["name"] for i in files["common-magic-items.json"]]
    common = respelt(data["rulebook"]["items"], builder.book_text(data["rulebook"]), written,
                     "common items", "rulebook", fail, rep)
    if written != common:
        fail("common-magic-items.json: the items are not the rulebook's, in its order")

    for slug_, fac in sorted(data["factions"].items()):
        key = builder.faction_key(slug_)
        units = files.get(f"factions/{key}.json", {}).get("units", [])
        extras = files.get(f"factions/{key}-extras.json", {})

        # 7. Every entry yields its builder units in order: itself, or one per
        # priced profile. An unsplit entry's name differs from the printed one
        # in case alone, so its slug, and every id, is the same.
        derived: list[tuple[dict, list[dict], bool]] = []
        text = builder.book_text(fac)
        pos = 0
        for unit in fac["units"]:
            priced = builder.split_profiles(unit)
            spelt, how = builder.name_spelling(unit, text)
            names = [p["name"] for p in priced] if priced else [spelt]
            got = units[pos:pos + len(names)]
            pos += len(names)
            if [u["name"] for u in got] != names:
                fail(f"{key}: {unit['name']} yields {[u['name'] for u in got]!r}, not {names!r}")
            derived.append((unit, got, priced is not None))
            if priced:
                continue
            if spelt.casefold() != unit["name"].casefold():
                fail(f"{key}: {unit['name']} is named {spelt!r}, more than a change of case")
            # What the comparison above cannot see, as it asks the code that
            # wrote the name: which names fell to the rule, and whether a name
            # in capitals came out in normal case.
            if how == "rule":
                rep["ruleSpelt"].append(f"{key}/{spelt}")
            if got and builder.in_capitals(unit["name"]) and not builder.normal_case(got[0]["name"]):
                rep["notNormal"].append(f"{key}/{got[0]['name']}")
        if pos != len(units):
            fail(f"{key}: {len(units) - pos} builder units come from no entry")

        # ... and every record of the faction is in the extras, by name, an
        # item's, upgrade's or army rule's in the builder's spelling of it.
        written = {
            "army rules": [r["name"] for r in extras.get("armySpecialRules", [])],
            "items": [i["name"] for i in extras.get("magicItems", [])],
            "upgrades": [u["name"] for us in extras.get("factionUpgrades", {}).values()
                         for u in us]}
        for what, want, have in (
                ("army rules", respelt(fac["rules"], text, written["army rules"], "army rules",
                                       key, fail, rep), written["army rules"]),
                ("items", respelt(fac["items"], text, written["items"], "items", key, fail, rep),
                 written["items"]),
                ("upgrades", respelt(fac["upgrades"], text, written["upgrades"], "upgrades",
                                     key, fail, rep), written["upgrades"]),
                ("spells", [s["name"] for lo in fac["lores"] for s in lo["spells"]
                            if s["level"] != "Lore Attribute"],
                 [s["name"] for lo in extras.get("loresOfMagic", []) for s in lo["spells"]])):
            missing = Counter(want) - Counter(have)
            if missing:
                fail(f"{key}: {sum(missing.values())} {what} not in the extras, e.g. "
                     f"{list(missing)[:3]!r}")
            # ... and nothing else, nor anything twice that the source has once.
            extra = Counter(have) - Counter(want)
            if extra:
                fail(f"{key}: {sum(extra.values())} {what} in the extras that the source does "
                     f"not have, e.g. {list(extra)[:3]!r}")

        # 8. Every printed option line reaches the builder: a group's line, or
        # each of its choices' lines, is an option's raw in a unit of its entry.
        for unit, got, _ in derived:
            raws = {o["raw"] for u in got for o in all_options(u["options"])}
            for g in all_groups(unit["optionGroups"]):
                if g["raw"] not in raws and not all(c["raw"] in raws for c in g["choices"]):
                    fail(f"{key}: {unit['name']} option line reaches no builder unit: "
                         f"{g['raw'][:60]!r}")

        families = extras.get("factionUpgrades", {})
        for u in units:
            opts = all_options(u["options"])
            # 9. A faction upgrade names a family the extras define, once per unit.
            named = Counter(o["factionUpgrade"] for o in opts if o["type"] == "faction_upgrade")
            for fam, n in named.items():
                if not families.get(fam):
                    fail(f"{key}: {u['name']} offers {fam!r}, which the extras do not define")
                if n > 1:
                    fail(f"{key}: {u['name']} offers {fam!r} {n} times, which double-charges")
            # 10. The builder's own data tests.
            for o in opts:
                if MAGIC_ITEMS_LINE.search(o["raw"]) and o["type"] not in ("magic_items",
                                                                         "faction_upgrade"):
                    fail(f"{key}: {u['name']} prices magic items on a {o['type']} option: "
                         f"{o['raw'][:60]!r}")
            budget = allowance(u)
            if budget is not None and budget <= 0:
                fail(f"{key}: {u['name']} resolves to no magic-item allowance")

        # 11. A split must not give two units of a faction one name; the
        # builder keys saved lists by it. A name the source repeats is reported.
        by_name: dict[str, list[tuple[str, bool]]] = defaultdict(list)
        for unit, got, split in derived:
            for u in got:
                by_name[u["name"].casefold()].append((u["name"], split))
        for same in by_name.values():
            if len(same) < 2:
                continue
            if any(split for _, split in same):
                fail(f"{key}: the split gives {len(same)} units the name {same[0][0]!r}")
            else:
                rep["sourceDuplicates"].append(f"{key} {same[0][0]}")

        rep["factions"][key] = {
            "units": len(units), "split": sum(1 for _, _, s in derived if s),
            "types": Counter(o["type"] for u in units for o in all_options(u["options"]))}
        rep["remapped"] += [f"{key}/{u['name']}" for u in units
                            if u["pointsCost"] is None and u["unitSize"] is None
                            and u["category"] != "Character Mounts"]
    return rep


# The option types, as the report's columns head them.
TYPE_COLUMNS = (("equipment", "equip"), ("command", "cmd"), ("mount", "mount"),
                ("magic_items", "items"), ("magic_standard", "banner"),
                ("battle_standard", "bsb"), ("wizard_upgrade", "wizard"),
                ("faction_upgrade", "family"), ("upgrade", "upgr"))


def print_layout_report(rep: dict, n_files: int) -> None:
    """The build report's second half: what the builder gets of each army."""
    print(f"builder: {len(rep['factions'])} factions, {n_files} files")
    cols = " ".join(f"{label:>6}" for _, label in TYPE_COLUMNS)
    print(f"  {'faction':<20} {'units':>5} {'split':>5} {cols}")
    tot: Counter = Counter()
    for key, r in sorted(rep["factions"].items()):
        row = " ".join(f"{r['types'][t]:>6}" for t, _ in TYPE_COLUMNS)
        print(f"  {key:<20} {r['units']:>5} {r['split']:>5} {row}")
        tot.update({"units": r["units"], "split": r["split"]})
        tot.update(r["types"])
    row = " ".join(f"{tot[t]:>6}" for t, _ in TYPE_COLUMNS)
    print(f"  {'total':<20} {tot['units']:>5} {tot['split']:>5} {row}")
    dups = rep["sourceDuplicates"]
    print(f"  unit names the source repeats: {len(dups)}"
          + (" - " + ", ".join(dups) if dups else ""))
    ruled, odd = rep["ruleSpelt"], rep["notNormal"]
    print(f"  unit names in capitals spelt by rule, the book having no spelling: {len(ruled)}"
          + (" - " + ", ".join(ruled[:12]) if ruled else ""))
    if len(ruled) > 12:
        print(f"    .. and {len(ruled) - 12} more")
    recs = rep["recordsRuled"]
    print(f"  army rule, item, upgrade and common item names in capitals spelt by rule: "
          f"{sum(recs.values())}"
          + (" - " + ", ".join(f"{k} {n}" for k, n in recs.items()) if recs else ""))
    print(f"  names in capitals not in normal case here: {len(odd)}"
          + (" - " + ", ".join(odd) if odd else ""))
    remapped = rep["remapped"]
    print(f"  units the builder files as Character Mounts (no pointsCost, no unitSize): "
          f"{len(remapped)}" + (" - " + ", ".join(remapped[:12]) if remapped else ""))
    if len(remapped) > 12:
        print(f"    .. and {len(remapped) - 12} more")


def print_report(report: dict) -> None:
    """The build report: what formatVersion 2 made of each book."""
    print("report:")
    print(f"  {'faction':<20} {'units':>5} {'groups':>6} {'choices':>7} {'unclassified':>12}")
    tot = Counter()
    for slug, rep in sorted(report["factions"].items()):
        print(f"  {slug:<20} {rep['units']:>5} {rep['groups']:>6} {rep['choices']:>7} "
              f"{rep['unclassified']:>12}")
        for k in ("units", "groups", "choices", "unclassified"):
            tot[k] += rep[k]
    print(f"  {'total':<20} {tot['units']:>5} {tot['groups']:>6} {tot['choices']:>7} "
          f"{tot['unclassified']:>12}")
    unparsed = [u for rep in report["factions"].values() for u in rep["unparsedSize"]]
    print(f"  unit sizes not parsed: {len(unparsed)}"
          + (" - " + ", ".join(unparsed[:8]) if unparsed else ""))
    suffixed = [f"{slug} {s}" for slug, rep in sorted(report["factions"].items())
                for s in rep["suffixed"]]
    print(f"  ids that needed a suffix: {len(suffixed)}")
    for s in suffixed[:12]:
        print("    " + s)
    if len(suffixed) > 12:
        print(f"    .. and {len(suffixed) - 12} more")


def cited(rules: str) -> list[str]:
    """The rule names in a SPECIAL RULES line, the value in brackets dropped."""
    if not isinstance(rules, str):
        return []
    parts = re.split(r",\s*(?![^()]*\))", rules)
    return [re.sub(r"\s*\([^)]*\)", "", p).strip().rstrip(".") for p in parts if p.strip()]


def write_json(path: Path, value) -> int:
    """One JSON file, as every file here is written. Returns its size in bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=1)
    path.write_text(text, encoding="utf-8", newline="\n")
    return len(text.encode("utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "war",
                    help="the folder the builder's files are written into; nothing else in it "
                         "is touched")
    ap.add_argument("--bundle", type=Path,
                    help="also write the formatVersion 2 bundle to this file")
    ap.add_argument("--check", action="store_true",
                    help="verify the export against src/ and the renders in out/")
    args = ap.parse_args()

    data, raw, report = export()
    if args.bundle:
        size = write_json(args.bundle, data)
        print(f"wrote {args.bundle} ({size / 1e6:.1f} MB, "
              f"{len(data['factions'])} factions, formatVersion {data['formatVersion']})")
    files = builder.layout(data)
    for rel, value in files.items():
        write_json(args.out / rel, value)
    print(f"wrote {args.out} ({len(data['factions'])} factions, {len(files)} files)")
    if args.check:
        sys.exit(1 if check(data, raw, report, files) else 0)


if __name__ == "__main__":
    main()
