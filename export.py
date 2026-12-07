"""Export the corpus as the formatVersion 2 bundle.

This builds the whole edition - the rulebook and every army book - as one
formatVersion 2 bundle in memory, which the gate checks against the source,
and writes it on request, with `--bundle`. The army builder
(Warhammer_Calculator_Edition) reads the bundle and converts it into its own
files itself.

Nothing here parses Typst source. Every record in a book - a unit, a magic
item, an upgrade, a spell, a run-in head in a prose chapter - drops a
`<meta>` metadata element as it renders, and `typst eval` returns those with
the headings in document order, with content values serialised as trees. The
template is the schema: add a field to `UNIT_FIELDS` and it is exported;
rename a magic-item category and the export follows. The two chapters that
have no record form - an army's special rules, and the rulebook's prose - are
exported from the chapter body the column code drops, cut at the heads the
way `balanced-columns(whole: true)` cuts it. A rule's `grants` and `own-rule`
markers arrive in that body too: the rules it brings with it, and the bullets
and run-in heads that are rules of their own.

The bundle's shape, top down (docs/format.md has the full description and
worked examples):

  formatVersion             2
  system, version, source   the edition, the rulebook's version, the commit
  rulebook
    rules        {name: text}   every headed rule under SPECIAL RULES, and each
                                split out of one, after it
    nestedRules  {name: [..]}   the rules a rule brings with it, as citations
    troopTypes   [{name, nestedRules}]  the TROOP TYPES chapter's types
    items        [..]           the common magic items, by category
    lores        [..]           the eight lores, spells with level and cast
    weapons      [..]           WEAPONS & ARMOUR heads with their profile rows
    chapters     [..]           the whole book as a heading tree, for the rest
  composition               CHOOSING YOUR ARMY as data: percentages, duplicates
  factions {slug:
    id, name, version, align
    rules        [{id, name, text, nestedRules}]  ARMY SPECIAL RULES, a rule
                                split out of one after it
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

    python export.py                       # build the bundle, write nothing
    python export.py --bundle path.json    # write the formatVersion 2 bundle
    python export.py --check               # export, then verify against src/ and out/

`--check` is the gate: every unit, item, spell, upgrade and rule head the
source declares is in the bundle, each `own-rule` one rule more, every string
field is byte-identical to the source and none is cut short (its line wrapped
into its body, a special rule's bracket left open), every printed option line
is in `optionGroups` exactly once and is in the source, every word of
exported text is a word on the rendered page, every nested-rule pointer names
a rule and none runs in a circle, and the bundle conforms to
schema/war.schema.json. It then prints the
build report: groups and choices per faction, what stayed unclassified, unit
sizes that did not parse, ids that needed a suffix, and the nested rules: the
pointers and split rules per book, and the units' special-rule citations that
resolve to no rule, without the split rules and with them.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from exporter import schema as war_schema
from exporter.composition import rulebook_composition, unit_constraints
from exporter.ids import Ids, slug
from exporter.options import (Context, choices_of_groups, family_patterns, lines_of, norm_rule,
                              option_groups, raws_of_groups)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
TYPST = os.environ.get("TYPST", "typst")
FORMAT_VERSION = 2
SCHEMA = ROOT / "schema" / "war.schema.json"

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

# A rule's markers, never text: the rules it grants, a bullet or head that is a rule of its own.
MARKERS = {"grants", "own-rule"}


class Walker:
    """Turn a serialised content tree into blocks.

    A block is one of:
      ("p", text)
      ("list", [item, ..])        item = {"text": str, "sub": [item, ..]}
      ("table", [[cell, ..], ..])  first row is the header
      ("head", name, cost)        a `namecost` head
      ("heading", level, text)
      ("mark", value)             a `grants`/`own-rule` marker, after its paragraph

    A list item that carries markers has them in `marks`, and its bold name in `bold`.
    """

    def __init__(self) -> None:
        self.out: list[tuple] = []
        self.cur: list[str] = []
        self.list_open = False
        self.suppress = False
        self.marks: list[dict] = []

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
        self.out.extend(("mark", m) for m in self.marks)
        self.marks = []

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
        marks = [b[1] for b in inner.out if b[0] == "mark"]
        if marks:
            item["marks"], item["bold"] = marks, bold_name(node.get("body"))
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
        if kind in MARKERS:
            if not self.suppress:
                self.marks.append(value)
        elif kind in RECORDS:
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


def bold_name(node) -> str | None:
    """The bold name a bullet opens on, `*Name:*`, without its colon."""
    seq = isinstance(node, dict) and node.get("func") == "sequence"
    kids = node.get("children", []) if seq else [node]
    first = next((k for k in kids if not (isinstance(k, dict) and k.get("func") == "space")), None)
    if isinstance(first, dict) and first.get("func") == "strong":
        return text_of(first.get("body")).strip().rstrip(":").strip()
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

    def __init__(self, rulebook: dict, split: set[str]) -> None:
        # A rule split out of another is not offered to the classifier.
        self.rules = {norm_rule(n) for n in rulebook["rules"] if n not in split}
        self.gear = {w["name"].casefold() for w in rulebook["weapons"]
                     if w["name"].isupper() and not re.search(r"chart|firing|resolving", w["name"], re.I)}


def enrich_unit(unit: dict, args: dict, ids: Ids, vocab: Vocab, rules: set[str], fac: dict,
                families, upgrade_names, report: dict) -> None:
    """The formatVersion 2 fields of a unit, added beside the record's own.
    `args` is the entry as the source wrote it; `rules` the rule names the
    classifier knows, the rulebook's and the faction's."""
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
    ctx = Context(profiles=profiles, rules=rules,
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


def cut_heads(blocks: list[tuple]) -> tuple[list[tuple], list[dict]]:
    """A prose chapter cut at its heads: the intro's blocks, then each head with its blocks."""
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
    return intro, records


def head_record(r: dict, blocks: list[tuple]) -> dict:
    """A head cut by `cut_heads` as a (name, text) record, its text set from `blocks`."""
    rec = {"name": r["name"], "text": render(blocks)}
    if "cost" in r:
        rec["cost"] = r["cost"]
    tables = [b[1] for b in blocks if b[0] == "table"]
    if tables:
        rec["tables"] = tables
    return rec


def heads_of(blocks: list[tuple]) -> tuple[str, list[dict]]:
    """A prose chapter cut at its heads: the intro, then (name, text) records."""
    intro, records = cut_heads(blocks)
    return render(intro), [head_record(r, r["blocks"]) for r in records]


# --- nested rules -------------------------------------------------------------

def marks_in(item: dict) -> list[dict]:
    """A bullet's markers, its sub-bullets' included, in order."""
    return item.get("marks", []) + [m for s in item["sub"] for m in marks_in(s)]


def marks_of(blocks: list[tuple]) -> list[dict]:
    """Every marker in blocks, in order, those in bullets included."""
    out: list[dict] = []
    for b in blocks:
        if b[0] == "mark":
            out.append(b[1])
        elif b[0] == "list":
            out.extend(m for it in b[1] for m in marks_in(it))
    return out


def granted(marks: list[dict]) -> list[str]:
    return [r for m in marks if m["kind"] == "grants" for r in m["rules"]]


def split_record(name: str, text: str, pointers: list[str]) -> dict:
    rec = {"name": name, "text": text}
    if pointers:
        rec["nestedRules"] = pointers
    return rec


def read_region(blocks: list[tuple], where: str
                ) -> tuple[list[tuple], list[str], list[str], list[dict]]:
    """A rule's blocks with its markers read out of them: the blocks without
    the markers and without the bullets that are rules of their own, the rules
    the rest grants in marker order, the `own-rule` names standing outside a
    bullet, and each split bullet as a record, its text without the bold name
    it opens on."""
    kept: list[tuple] = []
    pointers: list[str] = []
    own: list[str] = []
    splits: list[dict] = []
    for b in blocks:
        if b[0] == "mark":
            if b[1]["kind"] == "grants":
                pointers.extend(b[1]["rules"])
            else:
                own.append(b[1]["name"])
        elif b[0] == "list":
            items = []
            for it in b[1]:
                marks = marks_in(it)
                names = [m["name"] for m in marks if m["kind"] == "own-rule"]
                if not names:
                    items.append(it)
                    pointers.extend(granted(marks))
                    continue
                name = names[0]
                if (len(names) > 1 or it.get("bold") != name
                        or not it["text"].startswith(name + ":")):
                    raise SystemExit(f"export: {where}: #own-rule({name!r}) must name, once, "
                                     f"the bold name its bullet opens on ({it.get('bold')!r})")
                text = "\n".join([it["text"][len(name) + 1:].strip()] + render_items(it["sub"]))
                splits.append(split_record(name, text, granted(marks)))
            if items:
                kept.append(("list", items))
        else:
            kept.append(b)
    return kept, pointers, own, splits


def faction_rules(blocks: list[tuple], where: str
                  ) -> tuple[list[dict], list[tuple[dict, dict]], int]:
    """ARMY SPECIAL RULES as rules: each head a rule with the rules it grants
    as `nestedRules`, and each bullet that is a rule of its own after it.
    Returns the rules, (parent, split) pairs, and the markers read."""
    intro, heads = cut_heads(blocks)
    if marks_of(intro):
        raise SystemExit(f"export: {where}: a #grants or #own-rule before the first rule")
    rules: list[dict] = []
    pairs: list[tuple[dict, dict]] = []
    read = 0
    for h in heads:
        read += len(marks_of(h["blocks"]))
        kept, pointers, own, splits = read_region(h["blocks"], f"{where}: {h['name']}")
        if own:
            raise SystemExit(f"export: {where}: {h['name']}: #own-rule({own[0]!r}) outside a "
                             f"bullet; every head here is a rule already")
        rec = head_record(h, kept)
        if pointers:
            rec["nestedRules"] = pointers
        rules.append(rec)
        rules.extend(splits)
        pairs.extend((rec, s) for s in splits)
    return rules, pairs, read


def is_lore(title: str) -> bool:
    return "LORE" in title.upper()


def build_faction(book: dict, ids: Ids, vocab: Vocab, report: dict) -> dict:
    meta = book["meta"]
    fac: dict = {"id": meta["slug"], "name": meta["army"], "version": meta["version"],
                 "align": meta.get("align"), "rules": [], "items": [],
                 "upgrades": [], "lores": [], "prose": [], "units": []}
    written: list[dict] = []   # each unit's arguments as the source wrote them
    split: list[tuple[dict, dict]] = []   # (parent, rule split out of it)
    placed: list[tuple[str, str]] = []    # (chapter, nearest name) of each marker
    read = 0                              # markers the special rules account for
    chapter = place = ""
    section: str | None = None
    lore: dict | None = None
    for ev in book["events"]:
        kind = ev.get("kind")
        if kind in MARKERS:
            placed.append((chapter, place))
            continue
        place = text_of(ev["body"]) if kind == "heading" else ev.get("name") or place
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
            blocks = blocks_of(ev["body"])
            if chapter.upper() == "ARMY SPECIAL RULES":
                rules, pairs, n = faction_rules(blocks, f"{meta['slug']}: {chapter}")
                fac["rules"].extend(rules)
                split.extend(pairs)
                read += n
            else:
                for r in heads_of(blocks)[1]:
                    fac["prose"].append({"chapter": chapter, **r})
    # A marker belongs to a rule of ARMY SPECIAL RULES and nowhere else.
    stray = [p for p in placed if p[0].upper() != "ARMY SPECIAL RULES"]
    if stray:
        raise SystemExit(f"export: {meta['slug']}: #grants/#own-rule outside ARMY SPECIAL RULES, "
                         f"in {stray[0][0]} at {stray[0][1]!r}")
    if len(placed) != read:
        raise SystemExit(f"export: {meta['slug']}: {len(placed) - read} #grants/#own-rule in "
                         f"ARMY SPECIAL RULES belong to no rule")

    # formatVersion 2: ids on every record, then the units' typed fields, which
    # need the faction's rules and upgrade families to classify against.
    for table in ("rules", "items", "upgrades", "lores"):
        for rec in fac[table]:
            rec["id"] = ids.assign((table,), rec["name"])
    report["split"] = [(p["id"], s["id"]) for p, s in split]
    families, upgrade_names = family_patterns(fac["upgrades"])
    # The classifier is not offered split rules, so the option groups stay as they were.
    rules = vocab.rules | {norm_rule(r["name"]) for r in fac["rules"]
                           if not any(r is s for _, s in split)}
    for unit, args in zip(fac["units"], written):
        enrich_unit(unit, args, ids, vocab, rules, fac, families, upgrade_names, report)
    by_name = {u["name"].casefold(): u["id"] for u in fac["units"]}
    constraints = []
    for unit in fac["units"]:
        link_mounts(unit["optionGroups"], by_name)
        constraints.extend(unit_constraints(unit, fac["units"]))
    if constraints:
        fac["composition"] = {"unitConstraints": constraints}
    return fac


def build_rulebook(book: dict) -> tuple[dict, list[tuple[str, str]]]:
    """The rulebook as a heading tree, with the parts the builder wants lifted
    out, and the (parent, split) pairs of the rules split out of another."""
    meta = book["meta"]
    chapters: list[dict] = []
    stack: list[dict] = []
    items: list[dict] = []
    lores: list[dict] = []
    seen_headings: list[str] = []   # headings a prose body already placed
    lore: dict | None = None
    own_blocks: dict[int, list[tuple]] = {}   # a node's blocks before its first head
    placed: list[tuple[str, str]] = []        # (chapter, heading) of each marker
    chapter = place = ""

    def open_node(level: int, title: str) -> None:
        nonlocal stack
        node = {"title": title, "level": level, "text": "", "heads": [], "children": []}
        while stack and stack[-1]["level"] >= level:
            stack.pop()
        (stack[-1]["children"] if stack else chapters).append(node)
        stack.append(node)

    for ev in book["events"]:
        kind = ev.get("kind")
        if kind in MARKERS:
            placed.append((chapter, place))
        elif kind == "heading":
            text = text_of(ev["body"])
            place = text
            if ev["level"] == 1:
                chapter = text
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
                        own_blocks.setdefault(id(node), []).append(b)
                else:
                    pending.append(b)
        elif kind == "magic-item":
            items.append(item_of(ev, stack[0]["title"] if stack else ""))
        elif kind == "spell":
            if lore is None:
                lore = {"name": stack[-1]["title"] if stack else "", "spells": []}
                lores.append(lore)
            lore["spells"].append(spell_of(ev))

    def find(title: str) -> dict | None:
        return next((c for c in chapters if c["title"].upper() == title), None)

    # Every headed rule under SPECIAL RULES, whatever its depth: the chapter's
    # own level-3 heads and those under DEPLOYMENT / FORMATION SPECIAL RULES.
    # Read before `finish` renders the heads, for the markers in their blocks.
    rules: dict[str, str] = {}
    nested: dict[str, list[str]] = {}
    split: list[tuple[str, str]] = []
    read = 0

    def add(name: str, text: str, pointers: list[str], parent: str | None = None) -> None:
        if name in rules:
            raise SystemExit(f"export: rulebook: two rules are named {name!r}")
        rules[name] = text
        if pointers:
            nested[name] = pointers
        if parent:
            split.append((parent, name))

    def take(title: str, blocks: list[tuple], heads: list[dict], tail: list[str]) -> None:
        """A rule, its own blocks, its run-in heads and its sub-headings' text,
        and after it the rules split out of it, in source order."""
        nonlocal read
        where = f"rulebook: {title}"
        read += len(marks_of(blocks)) + sum(len(marks_of(h["blocks"])) for h in heads)
        kept, pointers, own, splits = read_region(blocks, where)
        if own:
            raise SystemExit(f"export: {where}: #own-rule({own[0]!r}) outside a run-in head "
                             f"or bullet")
        parts = [render(kept)]
        after = [(title, s) for s in splits]
        for h in heads:
            hkept, hpointers, hown, hsplits = read_region(h["blocks"], f"{where}: {h['name']}")
            if hown and hown != [h["name"]]:
                raise SystemExit(f"export: {where}: #own-rule({hown[0]!r}) under the head "
                                 f"{h['name']!r}")
            if hown:
                after.append((title, split_record(h["name"], render(hkept), hpointers)))
            else:
                parts.append(h["name"] + "\n" + render(hkept))
                pointers += hpointers
            after.extend((h["name"] if hown else title, s) for s in hsplits)
        add(title, "\n".join(t for t in parts + tail if t), pointers)
        for parent, s in after:
            add(s["name"], s["text"], s.get("nestedRules", []), parent)

    def collect(node: dict, depth: int) -> None:
        if depth >= 3 and node["level"] >= 3:
            take(node["title"], own_blocks.get(id(node), []), node["heads"],
                 [c["title"] + "\n" + c["text"] for c in node["children"]])
        for c in node["children"]:
            collect(c, c["level"])

    special = find("SPECIAL RULES")
    if special:
        for c in special["children"]:
            collect(c, c["level"])
        for h in special["heads"]:
            take(h["name"], h["blocks"], [], [])

    # Each troop type, with the rules its SPECIAL RULES head lists.
    troop_types: list[dict] = []

    def region_marks(node: dict) -> list[dict]:
        return (marks_of(own_blocks.get(id(node), []))
                + [m for h in node["heads"] for m in marks_of(h["blocks"])]
                + [m for c in node["children"] for m in region_marks(c)])

    types = find("TROOP TYPES")
    for c in types["children"] if types else []:
        marks = region_marks(c)
        read += len(marks)
        if any(m["kind"] == "own-rule" for m in marks):
            raise SystemExit(f"export: rulebook: TROOP TYPES: {c['title']}: #own-rule; a troop "
                             f"type has no rule to split one out of")
        rec = {"name": c["title"]}
        if granted(marks):
            rec["nestedRules"] = granted(marks)
        troop_types.append(rec)

    # A marker belongs to a rule or a troop type and nowhere else.
    stray = [p for p in placed if p[0].upper() not in ("SPECIAL RULES", "TROOP TYPES")]
    if stray:
        raise SystemExit(f"export: rulebook: #grants/#own-rule outside SPECIAL RULES and TROOP "
                         f"TYPES, in {stray[0][0]} at {stray[0][1]!r}")
    if len(placed) != read:
        raise SystemExit(f"export: rulebook: {len(placed) - read} #grants/#own-rule in SPECIAL "
                         f"RULES or TROOP TYPES belong to no rule or troop type")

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
            "nestedRules": nested, "troopTypes": troop_types,
            "items": items, "lores": lores, "weapons": weapons,
            "chapters": chapters}, split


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
    rulebook, split = build_rulebook(rules_books[0])
    data: dict = {"formatVersion": FORMAT_VERSION, "system": "war",
                  "version": rules_books[0]["meta"]["version"], "source": git_head(),
                  "rulebook": rulebook, "composition": rulebook_composition(rulebook),
                  "factions": {}}
    vocab = Vocab(rulebook, {name for _, name in split})
    report: dict = {"factions": {}, "rulebook": {"split": split}}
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

def unescape(typst_src: str) -> str:
    """Typst string-literal escapes undone, so a field can be found in the source."""
    return typst_src.replace('\\"', '"').replace("\\\\", "\\")


def words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


# Keys whose value is data the export made up, not words from the page: ids,
# kinds, the slugs that point at other records, and the rules a rule grants.
NOT_TEXT = {"tables", "id", "kind", "select", "role", "family", "families", "appliesTo",
            "section", "tier", "itemTypes", "unitIds", "profileId", "requires", "type",
            "unitId", "per", "nestedRules"}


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


def option_records(value) -> dict[str, tuple[str, str]]:
    """The lines an opt()/optgroup() list prints, each with the two strings it joins."""
    out: dict[str, tuple[str, str]] = {}
    if not isinstance(value, list):
        return out
    for r in value:
        if not isinstance(r, dict):
            continue
        if r.get("kind") == "opt":
            out[f"{r['desc']} {r['cost']}".strip()] = (r["desc"], r["cost"])
        elif r.get("kind") == "group":
            cost = r.get("cost") or ""
            out[f"{r['head']} {cost}".strip()] = (r["head"], cost)
            out.update(option_records(r.get("subs")))
    return out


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


def rules_heads_in_src(src: str) -> int:
    """The heads under ARMY SPECIAL RULES, to the chapter that follows it, and
    the rules split out of them."""
    m = re.search(r"^= ARMY SPECIAL RULES\n(.*?)"
                  r"(?=^= |^#lore\(|^#upgrade-chapter\(|^#magic-item-chapter)",
                  src, re.S | re.M)
    return count_src(m.group(1), r'^#namecost\(') + m.group(1).count("#own-rule(") if m else 0


def rulebook_rules_in_src(src: str) -> int:
    m = re.search(r"^= SPECIAL RULES\n(.*?)(?=^= )", src, re.S | re.M)
    return count_src(m.group(1), r'^=== ') + m.group(1).count("#own-rule(") if m else 0


TEXT_PARTS = ("rules", "items", "upgrades", "lores", "prose", "units",
              "weapons", "chapters", "troopTypes")


def check(data: dict, raw: dict[str, dict], report: dict) -> int:
    """Verify the export against the source and the render. Returns failures."""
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
    rulebook_rules = {k.casefold() for k in data["rulebook"]["rules"]}

    # 0. The file conforms to the schema.
    if SCHEMA.exists():
        errors = war_schema.validate(data, war_schema.load(SCHEMA))
        for e in errors:
            fail(f"schema: {e}")
    else:
        fail(f"schema: {SCHEMA.relative_to(ROOT)} is missing")

    for slug in slugs + ["rulebook"]:
        src_path = ROOT / "src" / f"{slug}.typ"
        src = src_path.read_text(encoding="utf-8")
        book = data["rulebook"] if slug == "rulebook" else data["factions"][slug]

        # 1. Every record the source declares is in the file.
        want = {
            "units": count_src(src.split("\n= CREDITS\n")[0], r'^#unit\('),
            "items": count_src(src, r'^#(?:magic-weapon|magic-armour|talisman|arcane-item|enchanted-item|magic-standard)\('),
            "spells": count_src(src, r'^#spell\('),
            "upgrades": count_src(src, r'^#upgrade\('),
            "rules": rules_heads_in_src(src),
        }
        got = {
            "units": len(book.get("units", [])),
            "items": len(book["items"]),
            "spells": sum(len(l["spells"]) for l in book["lores"]),
            "upgrades": len(book.get("upgrades", [])),
            "rules": len(book["rules"]),
        }
        if slug == "rulebook":
            want["rules"] = rulebook_rules_in_src(src)
            for k in ("units", "upgrades"):
                want.pop(k); got.pop(k)
        for k in want:
            totals[k] += got[k]
            if want[k] != got[k]:
                fail(f"{slug}: {k} source {want[k]} exported {got[k]}")

        # 2. Every field written as a string is byte-identical to the source
        # and not cut short, and every profile row is the row the source wrote.
        plain = unescape(src)
        plain_markup = unescape_markup(src)
        units = [e for e in raw[slug]["events"] if e.get("kind") == "unit"]
        for ev, unit in zip(units, book.get("units", []), strict=False):
            if ev["name"] != unit["name"]:
                fail(f"{slug}: unit order differs at {ev['name']!r} / {unit['name']!r}")
            for key, value in ev["args"].items():
                if isinstance(value, str) and key not in SETTINGS:
                    if value not in plain:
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
            for row in unit["profiles"]:
                if row["name"] not in plain:
                    fail(f"{slug}: profile row {row['name']!r} not in source")

            # 2b. formatVersion 2: the typed view holds every printed option
            # line exactly once, and each line is in the source - whole, as a
            # markup list item, or as the two strings an opt(..) record joins.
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
            # OPTIONS that arrived as text (two entries) are rendered prose and
            # table rows, held to the page below, not to the source here.
            records = option_records(ev["args"].get("options"))
            for line in v1 if not isinstance(unit.get("options"), str) else []:
                if line in plain_markup:
                    continue
                parts = records.get(line)
                if parts and all(p in plain for p in parts):
                    continue
                fail(f"{slug}: {unit['name']} option line not in source: {line[:60]!r}")

        # 2c. formatVersion 2: every unit constraint is a note the unit prints.
        if slug != "rulebook":
            by_id = {u["id"]: u for u in book["units"]}
            for c in book.get("composition", {}).get("unitConstraints", []):
                for uid in c["unitIds"]:
                    unit = by_id.get(uid)
                    if unit is None:
                        fail(f"{slug}: constraint names no unit {uid!r}")
                        continue
                    notes = unit.get("notes")
                    notes = notes if isinstance(notes, str) else "\n".join(
                        n if isinstance(n, str) else n.get("text", "") for n in notes or [])
                    if c["raw"] not in notes:
                        fail(f"{slug}: constraint {c['raw'][:50]!r} is not a note of {unit['name']}")
                    if c["raw"] not in plain_markup:
                        fail(f"{slug}: constraint {c['raw'][:50]!r} not in source")
        else:
            for key, sentence in data["composition"].get("sources", {}).items():
                if sentence not in plain_markup:
                    fail(f"rulebook: composition {key} sentence not in source: {sentence[:50]!r}")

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

    # 5. Nested rules: pointers resolve, without a cycle; split rules left their parents.
    check_nesting(data, report, fail)
    report["nesting"] = nesting_stats(data, report)

    print("exported: " + ", ".join(f"{totals[k]} {k}" for k in ("units", "items", "spells", "upgrades", "rules")))
    unparsed = [f"{s}/{u['name']}" for s in slugs for u in data["factions"][s]["units"]
                if isinstance(u.get("options"), str)]
    if unparsed:
        print(f"note: {len(unparsed)} units have OPTIONS that are not a plain list and "
              f"arrive as text: " + ", ".join(unparsed[:6]))
    if unresolved:
        print(f"note: {sum(unresolved.values())} special-rule citations name no defined rule "
              f"({len(unresolved)} distinct); most common: "
              + ", ".join(f"{n} ({c})" for n, c in unresolved.most_common(8)))
    print_report(report)
    print("check: " + ("ok" if failures == 0 else f"{failures} failures"))
    return failures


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
    if "nesting" not in report:
        return
    nest = report["nesting"]
    print(f"  {'nested rules':<20} {'rules':>5} {'pointers':>8} {'split':>5}")
    for book, (rules, pointers, split) in nest["books"].items():
        print(f"  {book:<20} {rules:>5} {pointers:>8} {split:>5}")
    rules, pointers = nest["troopTypes"]
    print(f"  {'rulebook troop types':<20} {rules:>5} {pointers:>8}")
    print("  special-rule citations resolving to no rule, without and with the split rules:")
    print(f"  {'faction':<20} {'before':>6} {'after':>6}")
    for slug, (before, after) in nest["citations"].items():
        print(f"  {slug:<20} {sum(before.values()):>6} {sum(after.values()):>6}")
    print(f"  {'total':<20} {sum(sum(b.values()) for b, _ in nest['citations'].values()):>6} "
          f"{sum(sum(a.values()) for _, a in nest['citations'].values()):>6}")
    print("  unresolved after:")
    for slug, (_, after) in nest["citations"].items():
        if after:
            print(f"    {slug}: " + ", ".join(f"{n} ({c})" for n, c in after.most_common()))


# --- the gate: nested rules ---------------------------------------------------

def cite_key(name: str) -> str:
    """A rule as cited, as looked up: the value in brackets dropped, a
    trailing "." off, case folded."""
    return re.sub(r"\s*\([^)]*\)", "", name).strip().rstrip(".").casefold()


def keyed(names, book: str) -> dict[str, tuple[str, str]]:
    """Each citation key to the first rule that answers to it, as a (book, name) node."""
    out: dict[str, tuple[str, str]] = {}
    for n in names:
        out.setdefault(cite_key(n), (book, n))
    return out


def lookups(data: dict, slug: str, report: dict, split: bool = True) -> list[dict]:
    """Where a rule cited in `slug` is looked up, in order: the faction's rules,
    the named rules any of its units define, the rulebook's rules; a rulebook
    rule looks in the rulebook alone. Without `split`, split rules are left out."""
    rb_split = {name for _, name in report["rulebook"]["split"]}
    rulebook = keyed((n for n in data["rulebook"]["rules"] if split or n not in rb_split),
                     "rulebook")
    if slug == "rulebook":
        return [rulebook]
    fac = data["factions"][slug]
    fac_split = {sid for _, sid in report["factions"][slug]["split"]}
    own = keyed((r["name"] for r in fac["rules"] if split or r["id"] not in fac_split), slug)
    units = keyed((r["name"] for u in fac["units"] for v in u.values() if isinstance(v, list)
                   for r in v if isinstance(r, dict) and "name" in r and "text" in r),
                  f"{slug} units")
    return [own, units, rulebook]


def resolve(name: str, tables: list[dict]) -> tuple[str, str] | None:
    key = cite_key(name)
    return next((t[key] for t in tables if key in t), None)


def check_nesting(data: dict, report: dict, fail) -> None:
    """Every pointer resolves and none is twice in one rule, the graph of
    resolved pointers has no cycle, and a split rule has text that its
    parent's text no longer holds."""
    graph: dict[tuple[str, str], list[tuple[str, str]]] = {}

    def link(book: str, owner: str, pointers: list[str], tables: list[dict]) -> None:
        for p in sorted({p for p in pointers if pointers.count(p) > 1}):
            fail(f"{book}: {owner} points at {p!r} twice")
        for p in pointers:
            target = resolve(p, tables)
            if target is None:
                fail(f"{book}: {owner} points at {p!r}, which names no rule")
            else:
                graph.setdefault((book, owner), []).append(target)

    rb = data["rulebook"]
    tables = lookups(data, "rulebook", report)
    for name, pointers in rb["nestedRules"].items():
        link("rulebook", name, pointers, tables)
    for t in rb["troopTypes"]:
        link("rulebook", f"troop type {t['name']}", t.get("nestedRules", []), tables)
    for slug in sorted(data["factions"]):
        tables = lookups(data, slug, report)
        for r in data["factions"][slug]["rules"]:
            link(slug, r["name"], r.get("nestedRules", []), tables)

    state: dict[tuple[str, str], int] = {}   # 1 while on the path, 2 when done
    path: list[tuple[str, str]] = []

    def visit(node: tuple[str, str]) -> None:
        state[node] = 1
        path.append(node)
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                ring = path[path.index(nxt):] + [nxt]
                fail(f"{node[0]}: nested rules run in a circle: "
                     + " -> ".join(f"{b}/{n}" for b, n in ring))
            elif nxt not in state:
                visit(nxt)
        path.pop()
        state[node] = 2

    for node in list(graph):
        if node not in state:
            visit(node)

    def cut(book: str, parent: str, name: str, parent_text: str, text: str) -> None:
        if not text.strip():
            fail(f"{book}: split rule {name!r} has no text")
        elif text in parent_text:
            fail(f"{book}: split rule {name!r} is still in the text of {parent!r}")

    for parent, name in report["rulebook"]["split"]:
        cut("rulebook", parent, name, rb["rules"][parent], rb["rules"][name])
    for slug in sorted(data["factions"]):
        by_id = {r["id"]: r for r in data["factions"][slug]["rules"]}
        for pid, sid in report["factions"][slug]["split"]:
            parent, rule = by_id[pid], by_id[sid]
            cut(slug, parent["name"], rule["name"], parent["text"], rule["text"])


def nesting_stats(data: dict, report: dict) -> dict:
    """For the build report: per book, the rules with pointers, the pointers
    and the split rules; per faction, the units' special-rule citations that
    resolve to no rule, without the split rules and with them."""
    rb = data["rulebook"]
    books = {"rulebook": (len(rb["nestedRules"]), sum(map(len, rb["nestedRules"].values())),
                          len(report["rulebook"]["split"]))}
    citations: dict[str, tuple[Counter, Counter]] = {}
    for slug in sorted(data["factions"]):
        fac = data["factions"][slug]
        pointed = [r["nestedRules"] for r in fac["rules"] if r.get("nestedRules")]
        books[slug] = (len(pointed), sum(map(len, pointed)), len(report["factions"][slug]["split"]))
        before, after = Counter(), Counter()
        without, with_ = lookups(data, slug, report, split=False), lookups(data, slug, report)
        for unit in fac["units"]:
            for c in unit.get("specialRulesList", []):
                name = re.sub(r"\s*\([^)]*\)", "", c).strip().rstrip(".")
                if resolve(c, without) is None:
                    before[name] += 1
                if resolve(c, with_) is None:
                    after[name] += 1
        citations[slug] = (before, after)
    pointed = [t["nestedRules"] for t in rb["troopTypes"] if t.get("nestedRules")]
    return {"books": books, "troopTypes": (len(pointed), sum(map(len, pointed))),
            "citations": citations}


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
    ap.add_argument("--bundle", type=Path,
                    help="write the formatVersion 2 bundle to this file")
    ap.add_argument("--check", action="store_true",
                    help="verify the export against src/ and the renders in out/")
    args = ap.parse_args()

    data, raw, report = export()
    if args.bundle:
        size = write_json(args.bundle, data)
        print(f"wrote {args.bundle} ({size / 1e6:.1f} MB, "
              f"{len(data['factions'])} factions, formatVersion {data['formatVersion']})")
    elif not args.check:
        print(f"built the bundle in memory ({len(data['factions'])} factions, formatVersion "
              f"{data['formatVersion']}) and wrote nothing; --bundle PATH writes it")
    if args.check:
        sys.exit(1 if check(data, raw, report) else 0)


if __name__ == "__main__":
    main()
