"""Write an army book's `src/<slug>.json` from its Typst source, and the stub.

One-off, as `to_book.py` was: each army book was hand-written Typst until it
moved to JSON (docs/faction-source.md), and this is the move. It reads the
book as it stands at `--ref` (by default aa50ea2, main before the move),
never the working copy, since after the move the working copy is the stub:

    python extract/to_faction.py --force           # the eighteen, over their JSON
    python extract/to_faction.py lizardmen --force # one
    python extract/to_faction.py albion            # a Typst book with no JSON yet
    python extract/to_faction.py albion --ref main # read at another commit

Any slug that is a Typst army book at `--ref` converts; the eighteen are only
the default. A book whose `src/<slug>.json` exists is refused without
`--force`: from the moment it is written the JSON is hand-owned, and a second
run would throw away every edit since, as `to_book.py` would.

The book is evaluated with `typst eval` against a shim of the template in
build/faction-src/, in which every record function returns its arguments as
metadata instead of setting a page, so the whole book arrives as one content
tree in page order, with the escapes already undone. Nothing parses Typst.

A second run, with `--force`, writes the same bytes. Where the move changes a
printed line by design - a price put in stock wording, a trailing full stop
off EQUIPMENT or SPECIAL RULES - the line is listed in
build/faction-src/normalised.txt.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
TYPST = os.environ.get("TYPST", "typst")
WORK = ROOT / "build" / "faction-src"
BOOKS = ("beastmen", "bretonnia", "chaos-dwarfs", "daemons-of-chaos", "dark-elves",
         "dogs-of-war", "dwarfs", "empire", "grand-cathay", "high-elves", "lizardmen",
         "ogre-kingdoms", "orcs-goblins", "skaven", "tomb-kings", "vampire-counts",
         "warriors-of-chaos", "wood-elves")

STUB = '#import "template.typ": *\n#show: faction.with(json("{slug}.json"))\n'

# The template with each record function returning its arguments instead of a page.
SHIM = """\
#import "main-template.typ": *
#let _m(d) = [#metadata(d)]
#let book-meta(..a) = _m((conv: "book-meta", args: a.named()))
#let book(title: "", side: 2.0cm, size: 10pt, body) = [#_m((conv: "book", title: title))#body]
#let cover(..a) = _m((conv: "cover", args: a.named()))
#let colophon(lines) = _m((conv: "colophon", lines: lines))
#let unit(name, ..a) = _m((conv: "unit", name: name, args: a.named(), pos: a.pos()))
#let spell(name, level, body, cast: none) = _m((conv: "spell", name: name, level: level, cast: cast, body: body))
#let lore(title, intro: none, body) = _m((conv: "lore", title: title, intro: intro, body: body))
#let upgrade(name, cost, body, only: none, bound: none, one-use: false) = _m((conv: "upgrade", name: name, cost: cost, only: only, bound: bound, one-use: one-use, body: body))
#let group(name, note: none) = _m((conv: "group", name: name, note: note))
#let upgrade-chapter(title, intro: none, body) = _m((conv: "upgrade-chapter", title: title, intro: intro, body: body))
#let magic-item(name, cost, body, kind: none, type: none, only: none, bound: none, one-use: false, common: false) = _m((conv: "magic-item", name: name, cost: cost, kind: kind, type: type, only: only, bound: bound, one-use: one-use, common: common, body: body))
#let magic-weapon = magic-item.with(kind: "weapon")
#let magic-armour = magic-item.with(kind: "armour")
#let talisman = magic-item.with(kind: "talisman")
#let arcane-item = magic-item.with(kind: "arcane")
#let enchanted-item = magic-item.with(kind: "enchanted")
#let magic-standard = magic-item.with(kind: "standard")
#let magic-item-chapter(title: "MAGIC ITEMS", intro: none) = _m((conv: "magic-item-chapter", title: title, intro: intro))
#let magic-item-section(kind, name: auto, first: false, intro: none, body) = _m((conv: "magic-item-section", kind: kind, name: if name == auto { none } else { name }, first: first, intro: intro, body: body))
#let balanced-columns(body, whole: false) = _m((conv: "balanced-columns", whole: whole, body: body))
#let namecost(name, cost, above: auto) = _m((conv: "namecost", name: name, cost: cost, above: if above == auto { none } else { repr(above) }))
#let minitable(cols, vals) = _m((conv: "minitable", cols: cols, vals: vals))
#let chart(rows) = _m((conv: "chart", rows: rows))
#let chartlabel(name) = _m((conv: "chartlabel", name: name))
#let note(body) = _m((conv: "note", body: body))
#let runin(body) = _m((conv: "runin", body: body))
#let diagram(path, fraction, span: auto) = _m((conv: "diagram", path: path, fraction: fraction, span: if span == auto { none } else { span }))
"""

# What the colophon says in every book, by its three values.
COLOPHON = (
    "Warhammer Armies Revamped: {army}, version {version} — an unofficial, non-commercial "
    "fan edition. It builds on Warhammer Armies Project: {army}, version {based}, written "
    "and freely distributed by Mathias Eliasson.",
    "The rules text, army design and points values descend from his work and are used "
    "with gratitude; where this edition departs from them, the changes are its own and "
    "not his.",
    "Warhammer, Warhammer Fantasy Battle and all associated names, races and places are "
    "trademarks of Games Workshop Limited. This document is unofficial and unaffiliated, "
    "and no challenge to their status is intended.",
    "Typeset with Typst. Not for sale.",
)

# The army-list slot a units chapter fills, by the end of its title.
CATEGORIES = (("SPECIAL CHARACTERS", "special-characters"), ("CHARACTER MOUNTS", "mounts"),
              ("CHARACTERS", "characters"), ("LORDS", "lords"), ("HEROES", "heroes"),
              ("CORE UNITS", "core"), ("SPECIAL UNITS", "special"), ("RARE UNITS", "rare"))

UNIT_FIELDS = ("unit-size", "troop-type", "mount", "crew", "handler", "handlers", "drawn-by",
               "base-size", "equipment", "magic", "daemonic-gifts",
               "disciplines-of-the-old-ones", "gifts-of-the-gods", "magic-items",
               "gifts-of-khaine", "vampiric-powers", "special-rules", "upgrades", "options",
               "notes")
NAME_LISTS = ("equipment", "special-rules")
BODIES = ("magic-items", "upgrades", "notes")
CHARACTERISTICS = ("m", "ws", "bs", "s", "t", "w", "i", "a", "ld", "points")
# The core troop types in the singular, as a unit prints them.
TROOP_TYPES = ("Infantry", "Monstrous Infantry", "Cavalry", "Monstrous Cavalry", "Swarm",
               "War Beast", "Monstrous Beast", "Monstrous Creature", "Monster", "Chariot",
               "Shrine", "War Machine")

# A price at the end of an option line: "+5 points", "+1 point/model", "free".
PRICE = re.compile(r"^(?P<text>.*?)\s*\+\s*(?P<n>\d+(?:\.\d+)?)\s*(?:points?|pts)"
                   r"(?:\s*/\s*(?P<per>[A-Za-z][A-Za-z ]*?))?\s*\.?$")
FREE = re.compile(r"^(?P<text>.*?)\s+free\.?$")
# A price the source printed without its "+", which a limit ("up to 50 points") is not.
BARE = re.compile(r"^(?P<text>.*?)\s+(?P<n>\d+(?:\.\d+)?)\s*points?\.?$")
LIMIT = re.compile(r"\b(?:up|to|of)$")


class Bad(Exception):
    pass


BOOK = None   # the book being converted, which keeps the lines the move changed


# --- reading the book ---------------------------------------------------------

def git_show(ref: str, path: str) -> str:
    out = subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True,
                         cwd=ROOT)
    if out.returncode != 0:
        raise SystemExit(f"to_faction: git show {ref}:{path} failed:\n"
                         + out.stderr.decode("utf-8", "replace"))
    return out.stdout.decode("utf-8")


def prepare(ref: str) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "main-template.typ").write_text(git_show(ref, "src/template.typ"),
                                            encoding="utf-8", newline="\n")
    (WORK / "template.typ").write_text(SHIM, encoding="utf-8", newline="\n")
    (WORK / "probe.typ").write_text("", encoding="utf-8")


def read_tree(slug: str, ref: str) -> dict:
    src = git_show(ref, f"src/{slug}.typ")
    if "faction.with(" in src:
        raise SystemExit(f"to_faction: src/{slug}.typ at {ref} is already a stub; "
                         "pass --ref the last commit before the move")
    (WORK / f"{slug}.typ").write_text(src, encoding="utf-8", newline="\n")
    rel = (WORK / f"{slug}.typ").relative_to(ROOT).as_posix()
    out = subprocess.run([TYPST, "eval", f'include "/{rel}"', "--in", str(WORK / "probe.typ"),
                          "--root", str(ROOT)], capture_output=True, text=True,
                         encoding="utf-8", cwd=ROOT)
    if out.returncode != 0:
        raise SystemExit(f"to_faction: could not read {slug}:\n{out.stderr.strip()}")
    return json.loads(out.stdout)


def flat(n) -> list:
    """A content tree's children with every sequence spread into its parent."""
    if isinstance(n, dict) and n.get("func") == "sequence":
        return [x for c in n["children"] for x in flat(c)]
    return [] if n is None else [n]


def conv(n) -> dict | None:
    """The record a shim function left, or None."""
    if isinstance(n, dict) and n.get("func") == "metadata":
        v = n.get("value")
        if isinstance(v, dict) and "conv" in v:
            return v
    return None


def plain(n, where: str) -> str:
    """Content that must be text alone, as the string it prints."""
    out = []
    for k in flat(n):
        f = k.get("func") if isinstance(k, dict) else None
        if isinstance(k, str):
            out.append(k)
        elif f in ("text", "symbol"):
            out.append(k["text"])
        elif f == "space":
            out.append(" ")
        elif f == "smartquote":
            out.append('"' if k.get("double", True) else "'")
        elif f == "linebreak":
            out.append("\n")
        else:
            raise Bad(f"{where}: expected plain text, found {f or type(k).__name__}")
    return "".join(out)


# --- content to blocks ----------------------------------------------------------

def merge(runs: list) -> list:
    """Adjacent strings joined, the ends trimmed of the spaces markup leaves."""
    out: list = []
    for r in runs:
        if isinstance(r, str) and out and isinstance(out[-1], str):
            out[-1] += r
        elif r != "":
            out.append(r)
    if out and isinstance(out[0], str):
        out[0] = out[0].lstrip(" ")
    if out and isinstance(out[-1], str):
        out[-1] = out[-1].rstrip(" ")
    return [r for r in out if r != ""]


def paragraph(runs: list):
    runs = merge(runs)
    if not runs:
        return None
    if len(runs) == 1 and isinstance(runs[0], str):
        return runs[0]
    return runs


def runs_text(p) -> str:
    """A paragraph's words, its emphasis dropped."""
    if isinstance(p, str):
        return p
    return "".join(r if isinstance(r, str) else next(iter(r.values())) for r in p)


def is_list(b) -> bool:
    return isinstance(b, dict) and "list" in b


def list_item(node, where: str):
    """A list item: a string or runs, or {text, items} over a nested list."""
    inner = blocks(node["body"], where)
    if len(inner) == 1 and not isinstance(inner[0], dict):
        return inner[0]
    if (len(inner) == 2 and not isinstance(inner[0], dict) and is_list(inner[1])
            and inner[1].get("tight", True)):
        return {"text": inner[0], "items": inner[1]["list"]}
    raise Bad(f"{where}: a list item that is not a line, or a line over a list: "
              f"{json.dumps(inner, ensure_ascii=False)[:120]}")


def weapon(v: dict, where: str) -> dict:
    """A minitable as the weapon or armour profile it prints."""
    cols, vals = v["cols"], v["vals"]
    if len(vals) != 3 or not all(isinstance(x, str) for x in vals):
        raise Bad(f"{where}: a profile of three strings, not {vals!r}")
    rules = name_list(vals[2], where, lower_continues=False)
    printed = ", ".join(rules) if rules else "-"
    if printed != vals[2]:
        # The cell sets a rule to a line: only spacing round a comma, or a trailing one, may move.
        def bare(s: str) -> str:
            return re.sub(r"\s*,\s*", ",", s).rstrip(",. ")
        if bare(printed) != bare(vals[2]):
            raise Bad(f"{where}: special rules {vals[2]!r} do not list back as printed")
        BOOK.note("profile", where, vals[2], printed)
    if list(cols) == ["Range", "Strength", "Special Rules"]:
        return {"weapon": {"range": vals[0], "strength": vals[1], "special-rules": rules}}
    if list(cols) == ["Combat", "Missile", "Special Rules"]:
        return {"armour": {"combat": vals[0], "missile": vals[1], "special-rules": rules}}
    raise Bad(f"{where}: a profile with columns {cols!r}")


def spell_of(v: dict, where: str) -> dict:
    out = {"name": v["name"], "level": v["level"]}
    if v["cast"] is not None:
        out["cast"] = v["cast"]
    out["body"] = blocks(v["body"], f"{where}, spell {v['name']}")
    return out


def blocks(node, where: str) -> list:
    """A content tree as the block list `src/<slug>.json` writes it."""
    out: list = []
    runs: list = []
    gap = None        # what stands between the last list item and here

    def end() -> None:
        nonlocal runs, gap
        p = paragraph(runs)
        runs = []
        if p is not None:
            out.append(p)
            gap = None

    def push(b) -> None:
        nonlocal gap
        end()
        out.append(b)
        gap = None

    for k in flat(node):
        if isinstance(k, str):
            runs.append(k)
            continue
        f = k.get("func")
        v = conv(k)
        if f in ("text", "symbol"):
            runs.append(k["text"])
        elif f == "space":
            runs.append(" ")
        elif f == "smartquote":
            runs.append('"' if k.get("double", True) else "'")
        elif f == "linebreak":
            runs.append("\n")
        elif f in ("strong", "emph"):
            runs.append({f: plain(k["body"], f"{where}, {f}")})
        elif f == "parbreak":
            end()
            if gap is not None:
                gap = "parbreak"
        elif f == "item":
            end()
            item = list_item(k, where)
            if out and is_list(out[-1]) and gap is not None:
                out[-1]["list"].append(item)
                if gap == "parbreak":
                    out[-1]["tight"] = False
            else:
                out.append({"list": [item]})
            gap = "space"
        elif v is not None and v["conv"] == "runin":
            runs.append({"runin": plain(v["body"], f"{where}, runin")})
        elif v is not None and v["conv"] == "chartlabel":
            push({"chart-label": v["name"]})
        elif v is not None and v["conv"] == "chart":
            for row in v["rows"]:
                if not all(isinstance(c, str) for c in row):
                    raise Bad(f"{where}: a chart cell that is not a string")
            push({"chart": [list(r) for r in v["rows"]]})
        elif v is not None and v["conv"] == "minitable":
            push(weapon(v, where))
        elif v is not None and v["conv"] == "note":
            body = flat(v["body"])
            if len(body) != 1 or body[0].get("func") != "emph":
                raise Bad(f"{where}: a note that is not italic throughout")
            push({"note": plain(body[0]["body"], f"{where}, note")})
        elif v is not None and v["conv"] == "namecost":
            if v["cost"] != "" or v["above"] is not None:
                raise Bad(f"{where}: a head with a cost or a gap of its own")
            push({"head": v["name"]})
        elif v is not None and v["conv"] == "diagram":
            b = {"diagram": v["path"], "fraction": v["fraction"]}
            if v["span"] is not None:
                b["span"] = v["span"]
            push(b)
        elif v is not None and v["conv"] == "spell":
            push({"spell": spell_of(v, where)})
        else:
            raise Bad(f"{where}: unexpected {v['conv'] if v else f}")
    end()
    for b in out:
        if is_list(b) and b.get("tight") is False:
            # Key order as written: the list, then how it is spaced.
            b["tight"] = b.pop("tight")
    return out


def rule_blocks(rules: list, where: str) -> list:
    out = []
    for r in rules:
        if not (isinstance(r, dict) and r.get("kind") == "rule"):
            raise Bad(f"{where}: a list that is not rule(..) records")
        out.append({"rule": r["name"], "body": blocks(r["body"], f"{where}, rule {r['name']}")})
    return out


def body_of(value, where: str) -> list:
    if isinstance(value, list):
        return rule_blocks(value, where)
    if isinstance(value, dict) and "func" in value:
        return blocks(value, where)
    raise Bad(f"{where}: a body that is neither content nor rule(..) records")


# --- values -------------------------------------------------------------------------

def name_list(s: str, where: str, lower_continues: bool) -> list[str] | None:
    """Names split at a comma outside brackets, a trailing stop off; lowercase continues a rule."""
    if s.strip() == "-":
        return []
    parts, depth, cur = [], 0, ""
    for c in s:
        depth += {"(": 1, ")": -1}.get(c, 0)
        if c == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += c
    parts.append(cur)
    parts = [p.strip() for p in parts]
    if parts and parts[-1].endswith("."):
        parts[-1] = parts[-1][:-1].rstrip()
    parts = [p for p in parts if p]
    if lower_continues:
        joined: list[str] = []
        for p in parts:
            if joined and p[0].islower():
                joined[-1] += ", " + p
            else:
                joined.append(p)
        parts = joined
    return parts


def number(s: str) -> int | float:
    f = float(s)
    return int(f) if f == int(f) else f


def stock(cost, per) -> str:
    """A price as the template prints it."""
    if cost == 0:
        return "free"
    word = "point" if cost <= 1 else "points"
    return f"+{cost} {word}" + (f"/{per}" if per else "")


class Book:
    def __init__(self, slug: str) -> None:
        self.slug = slug
        self.normalised: list[str] = []
        self.notes: list[str] = []

    def note(self, kind: str, where: str, before: str, after: str) -> None:
        self.normalised.append(f"{kind}\t{self.slug}\t{where}\t{before}\t{after}")

    # -- options --

    def option(self, line: str, subs: list, where: str) -> dict:
        text, cost, per = line, None, None
        if m := PRICE.match(line):
            text, cost, per = m.group("text"), number(m.group("n")), m.group("per")
            if per is not None and per.lower() == "model" and per != "model":
                raise Bad(f"{where}: a price per {per!r}")
        elif m := FREE.match(line):
            text, cost = m.group("text"), 0
        elif (m := BARE.match(line)) and not LIMIT.search(m.group("text")):
            text, cost = m.group("text"), number(m.group("n"))
        out: dict = {"text": text}
        if cost is not None:
            out["cost"] = cost
            if per:
                out["per"] = per
            printed = f"{text} {stock(cost, per)}"
            if printed != line:
                self.note("price", where, line, printed)
        if subs:
            # A menu ends "of the following:", four times without its colon.
            key = "choices" if re.search(r"(?::|of the following)$", text) else "options"
            out[key] = subs
            self.notes.append(f"{key}\t{self.slug}\t{where}\t{text}")
        return out

    def options_of(self, value, where: str) -> list:
        if isinstance(value, list):
            out = []
            for r in value:
                if r.get("kind") == "opt":
                    line = f"{r['desc']} {r['cost']}".strip()
                    out.append(self.option(line, [], where))
                elif r.get("kind") == "group":
                    line = f"{r['head']} {r['cost'] or ''}".strip()
                    subs = [self.option(f"{s['desc']} {s['cost']}".strip(), [], where)
                            for s in r["subs"]]
                    out.append(self.option(line, subs, where))
                else:
                    raise Bad(f"{where}: an option that is not opt(..) or optgroup(..)")
            return out
        items = []

        def walk(node) -> list:
            out = []
            for k in flat(node):
                f = k.get("func")
                if f == "space":
                    continue
                if f != "item":
                    raise Bad(f"{where}: OPTIONS holds {f}, not only list items")
                body = flat(k["body"])
                head = [x for x in body if x.get("func") != "item"]
                subs = [x for x in body if x.get("func") == "item"]
                line = plain({"func": "sequence", "children": head}, where).strip()
                if "\n" in line or "  " in line:
                    raise Bad(f"{where}: an option line that is not one line: {line!r}")
                out.append(self.option(line, walk({"func": "sequence", "children": subs}),
                                       where))
            return out
        items = walk(value)
        return items

    # -- units --

    def unit(self, u: dict, index: int, category: str, solo: bool) -> dict:
        name, a = u["name"], dict(u["args"])
        where = f"unit {name}"
        if u["pos"]:
            raise Bad(f"{where}: positional arguments")
        # Derived, not written: first unless compact, solo by the chapter, as the template sets them.
        if a.pop("first", False) != (index == 0 and not a.get("compact", False)):
            raise Bad(f"{where}: first: is not the chapter's first unit")
        if a.pop("solo", False) != solo:
            raise Bad(f"{where}: solo: does not follow its chapter")
        for k in ("before", "after"):
            if k in a:
                raise Bad(f"{where}: {k}: outside CREDITS")
        out: dict = {"name": name}
        if "subtitle" in a:
            out["subtitle"] = a.pop("subtitle")
        if a.pop("compact", False):
            out["compact"] = True
        rows = a.pop("profiles", None)
        if not rows:
            raise Bad(f"{where}: no profiles")
        out["profiles"] = []
        for r in rows:
            if set(r) != {"name", *CHARACTERISTICS}:
                raise Bad(f"{where}: a profile row with keys {sorted(r)}")
            out["profiles"].append({"name": r["name"], **{c: r[c] for c in CHARACTERISTICS}})
        order = a.pop("order", None)
        labels = a.pop("labels", None)
        for key in UNIT_FIELDS:
            body_key = key + "-body"
            if key not in a:
                if body_key in a:
                    raise Bad(f"{where}: {body_key} without {key}")
                continue
            value = a.pop(key)
            body = a.pop(body_key, None)
            at = f"{where}, {key}"
            if key == "unit-size":
                out[key] = self.unit_size(value, at)
            elif key == "troop-type":
                out[key] = self.troop_type(value, at)
            elif key in NAME_LISTS:
                if isinstance(value, str):
                    names = name_list(value, at, lower_continues=key == "special-rules")
                    if value == "":
                        raise Bad(f"{at}: an empty string")
                    printed = ", ".join(names)
                    if printed != value:
                        self.note(key, name, value, printed)
                    out[key] = names
                else:
                    if body is not None:
                        raise Bad(f"{at}: a block both as the value and under {body_key}")
                    out[key] = []
                    body = value
            elif key in BODIES:
                out[key] = body_of(value, at)
            elif key == "options":
                out[key] = self.options_of(value, at)
            else:
                if not isinstance(value, str):
                    raise Bad(f"{at}: not a string")
                out[key] = value
            if body is not None:
                out[body_key] = body_of(body, f"{where}, {body_key}")
        if a:
            raise Bad(f"{where}: left over {sorted(a)}")
        if order is not None:
            out["order"] = list(order)
        if labels is not None:
            out["labels"] = dict(labels)
        return out

    def unit_size(self, s: str, where: str) -> dict:
        m = re.fullmatch(r"(\d+)(?:-(\d+)|(\+))?", s)
        if not m:
            raise Bad(f"{where}: {s!r} is not a unit size")
        lo = int(m.group(1))
        hi = int(m.group(2)) if m.group(2) else (None if m.group(3) else lo)
        printed = str(lo) if hi == lo else (f"{lo}+" if hi is None else f"{lo}-{hi}")
        if printed != s:
            raise Bad(f"{where}: {s!r} prints back as {printed!r}")
        return {"min": lo, "max": hi}

    def troop_type(self, s: str, where: str):
        # A trailing full stop comes off, as it does from EQUIPMENT and SPECIAL RULES.
        bare = s[:-1] if s.endswith(".") else s
        m = re.fullmatch(r"(.*?)(?: \((.*)\))?", bare)
        t, kw = m.group(1), m.group(2)
        out: dict | None = None
        if t in TROOP_TYPES:
            words = kw.split(", ") if kw is not None else []
            if kw is None:
                out = {"type": t}
            elif all(w and "(" not in w and ")" not in w and w == w.strip() for w in words):
                if f"{t} ({', '.join(words)})" == bare:
                    out = {"type": t, "keywords": words}
        if out is None:
            self.notes.append(f"troop-type\t{self.slug}\t{where}\t{s}")
            return s
        if bare != s:
            self.note("troop-type", where.removeprefix("unit ").removesuffix(", troop-type"),
                      s, bare)
        return out

    def credit(self, u: dict, index: int) -> dict:
        a = dict(u["args"])
        if a.pop("first", False) != (index == 0) or u["pos"]:
            raise Bad(f"credit {u['name']}: first: is not the chapter's first")
        lines = [a.pop("subtitle")]
        for b in blocks(a.pop("before", None), f"credit {u['name']}"):
            if not (isinstance(b, dict) and set(b) == {"head"}):
                raise Bad(f"credit {u['name']}: a line that is not a head")
            lines.append(b["head"])
        if a:
            raise Bad(f"credit {u['name']}: left over {sorted(a)}")
        return {"head": u["name"], "lines": lines}

    # -- records --

    def magic_item(self, v: dict, where: str) -> dict:
        out: dict = {"name": v["name"], "cost": v["cost"]}
        if v["type"] is not None:
            out["type"] = v["type"]
        if v["only"] is not None:
            out["only"] = v["only"]
        if v["bound"] is not None:
            out["bound"] = v["bound"]
        if v["one-use"]:
            out["one-use"] = True
        if v["common"]:
            out["common"] = True
        out["body"] = blocks(v["body"], f"magic item {v['name']}")
        return out

    def upgrade(self, v: dict) -> dict:
        cost = v["cost"]
        if isinstance(cost, list) and cost and isinstance(cost[0], list):
            cost = [{"who": who, "price": price} for who, price in cost]
        out: dict = {"name": v["name"], "cost": cost}
        if v["only"] is not None:
            out["only"] = v["only"]
        if v["bound"] is not None:
            out["bound"] = v["bound"]
        if v["one-use"]:
            out["one-use"] = True
        out["body"] = blocks(v["body"], f"upgrade {v['name']}")
        return out

    def upgrades_chapter(self, v: dict) -> dict:
        title = v["title"]
        out: dict = {"kind": "upgrades", "title": title}
        if v["intro"] is not None:
            out["intro"] = blocks(v["intro"], f"upgrades {title}, intro")
        prose: list = []
        ungrouped: list = []
        groups: list = []
        pending: list = []   # loose content since the last record or head

        def settle() -> None:
            nonlocal pending
            if not pending:
                return
            got = blocks({"func": "sequence", "children": pending}, f"upgrades {title}")
            pending = []
            if not got:
                return
            if groups and not groups[-1]["upgrades"] and "intro" not in groups[-1]:
                groups[-1]["intro"] = got
            elif not groups and not ungrouped and not prose:
                prose.extend(got)
            else:
                raise Bad(f"upgrades {title}: prose after a record")

        for k in flat(v["body"]):
            r = conv(k)
            if r is not None and r["conv"] == "upgrade":
                settle()
                (groups[-1]["upgrades"] if groups else ungrouped).append(self.upgrade(r))
            elif r is not None and r["conv"] == "group":
                settle()
                g: dict = {"name": r["name"]}
                if r["note"] is not None:
                    note = flat(r["note"])
                    if len(note) != 1 or note[0].get("func") != "emph":
                        raise Bad(f"group {r['name']}: a note that is not italic throughout")
                    g["note"] = plain(note[0]["body"], f"group {r['name']}")
                g["upgrades"] = []
                groups.append(g)
            else:
                pending.append(k)
        settle()
        if prose:
            out["prose"] = prose
        out["upgrades"] = ungrouped
        if groups:
            for g in groups:
                # Key order as the spec writes it: name, note, intro, upgrades.
                ups = g.pop("upgrades")
                g["upgrades"] = ups
            out["groups"] = groups
        return out

    def section(self, v: dict, first: bool) -> dict:
        if v["first"] != first:
            raise Bad(f"magic-item section {v['kind']}: first: is not the chapter's first")
        if v["name"] is not None:
            raise Bad(f"magic-item section {v['kind']}: a name of its own")
        out: dict = {"category": v["kind"]}
        if v["intro"] is not None:
            out["intro"] = blocks(v["intro"], f"section {v['kind']}, intro")
        items, pending, prose = [], [], []
        for k in flat(v["body"]):
            r = conv(k)
            if r is not None and r["conv"] == "magic-item":
                if r["kind"] != v["kind"]:
                    raise Bad(f"magic item {r['name']}: a {r['kind']} in {v['kind']}")
                if pending:
                    got = blocks({"func": "sequence", "children": pending},
                                 f"section {v['kind']}")
                    if got and items:
                        raise Bad(f"section {v['kind']}: prose after an item")
                    prose.extend(got)
                    pending = []
                items.append(self.magic_item(r, f"section {v['kind']}"))
            else:
                pending.append(k)
        if blocks({"func": "sequence", "children": pending}, f"section {v['kind']}"):
            raise Bad(f"section {v['kind']}: prose after the last item")
        if prose:
            out["prose"] = prose
        out["items"] = items
        return out

    def special_rules(self, title: str, v: dict) -> dict:
        if not v["whole"]:
            raise Bad(f"{title}: balanced-columns without whole:")
        out: dict = {"kind": "special-rules", "title": title}
        intro, rules = [], []
        for b in blocks(v["body"], title):
            if isinstance(b, dict) and set(b) == {"head"}:
                rules.append({"name": b["head"], "body": []})
            elif rules:
                rules[-1]["body"].append(b)
            else:
                intro.append(b)
        if intro:
            out["intro"] = intro
        out["rules"] = rules
        return out

    # -- the book --

    def convert(self, tree: dict) -> dict:
        kids = [k for k in flat(tree) if k.get("func") not in ("space", "parbreak")]
        meta = None
        chapters: list = []
        credits: list = []
        cur: dict | None = None      # the chapter units or sections are added to
        i = 0
        while i < len(kids):
            k = kids[i]
            v = conv(k)
            f = k.get("func")
            if v is not None and v["conv"] == "book-meta":
                m = v["args"]
                if m.get("layout") != "army" or set(m) - {"slug", "army", "version", "layout",
                                                           "cover", "align"}:
                    raise Bad(f"book-meta: {m}")
                meta = {"slug": m["slug"], "army": m["army"], "version": m["version"]}
                if "align" in m:
                    meta["align"] = m["align"]
                if "cover" in m:
                    meta["cover"] = m["cover"]
            elif v is not None and v["conv"] == "book":
                want = f"Warhammer Armies Revamped — {meta['army']} {meta['version']}"
                if v["title"] != want:
                    raise Bad(f"book title {v['title']!r}, not {want!r}")
            elif v is not None and v["conv"] == "cover":
                want = {"title": meta["army"],
                        "subtitle": f"Warhammer Armies Revamped · {meta['version']}"}
                if "cover" in meta:
                    want["art"] = "/assets/" + meta["cover"]
                if v["args"] != want:
                    raise Bad(f"cover {v['args']}, not {want}")
            elif v is not None and v["conv"] == "colophon":
                lines = [" ".join(plain_runs(x).split()) for x in v["lines"]]
                based = re.search(r"Armies Project: .*?, version ([\d.]+),", lines[0])
                if not based:
                    raise Bad("colophon: no Warhammer Armies Project version")
                meta["based-on"] = based.group(1)
                want = [c.format(army=meta["army"], version=meta["version"],
                                 based=meta["based-on"]) for c in COLOPHON]
                if lines != want:
                    raise Bad(f"colophon differs from the stock text: {lines}")
                if [strongs(x) for x in v["lines"]] != [
                        [f"Warhammer Armies Revamped: {meta['army']}",
                         f"Warhammer Armies Project: {meta['army']}"], [], [], []]:
                    raise Bad("colophon: its bold is not the stock bold")
            elif f == "outline":
                if k.get("depth") != 2 or plain(k.get("title"), "outline") != "Contents":
                    raise Bad("outline: not Contents to depth 2")
            elif f == "heading":
                title = plain(k["body"], "heading")
                if k.get("depth") != 1:
                    raise Bad(f"heading {title}: not a chapter title")
                nxt = conv(kids[i + 1]) if i + 1 < len(kids) else None
                if nxt is not None and nxt["conv"] == "balanced-columns":
                    chapters.append(self.special_rules(title, nxt))
                    cur = None
                    i += 1
                elif title == "CREDITS":
                    cur = {"kind": "credits"}
                else:
                    cat = next((c for s, c in CATEGORIES if title.endswith(s)), None)
                    if cat is None:
                        raise Bad(f"chapter {title}: no category")
                    cur = {"kind": "units", "title": title, "category": cat, "units": []}
                    chapters.append(cur)
            elif v is not None and v["conv"] == "unit":
                if cur is None:
                    raise Bad(f"unit {v['name']} outside a chapter")
                if cur["kind"] == "credits":
                    credits.append(self.credit(v, len(credits)))
                elif cur["kind"] == "units":
                    if not cur["units"] and cur["category"] == "special-characters":
                        # Solo unless its entries flow, as Warriors of Chaos's god-titled ones do.
                        if not v["args"].get("solo", False):
                            cur["solo"] = False
                            cur["units"] = cur.pop("units")
                    solo = cur["category"] == "special-characters" and cur.get("solo", True)
                    cur["units"].append(self.unit(v, len(cur["units"]), cur["category"], solo))
                else:
                    raise Bad(f"unit {v['name']} in {cur['kind']}")
            elif v is not None and v["conv"] == "lore":
                out: dict = {"kind": "lore", "title": v["title"]}
                if v["intro"] is not None:
                    out["intro"] = blocks(v["intro"], f"lore {v['title']}, intro")
                spells = []
                for s in flat(v["body"]):
                    r = conv(s)
                    if r is not None and r["conv"] == "spell":
                        spells.append(spell_of(r, f"lore {v['title']}"))
                    elif s.get("func") not in ("space", "parbreak"):
                        raise Bad(f"lore {v['title']}: holds {s.get('func')}")
                out["spells"] = spells
                chapters.append(out)
                cur = None
            elif v is not None and v["conv"] == "upgrade-chapter":
                chapters.append(self.upgrades_chapter(v))
                cur = None
            elif v is not None and v["conv"] == "magic-item-chapter":
                cur = {"kind": "magic-items", "title": v["title"]}
                if v["intro"] is not None:
                    cur["intro"] = blocks(v["intro"], f"magic items {v['title']}, intro")
                cur["sections"] = []
                chapters.append(cur)
            elif v is not None and v["conv"] == "magic-item-section":
                if cur is None or cur["kind"] != "magic-items":
                    raise Bad(f"magic-item section {v['kind']} outside a chapter")
                cur["sections"].append(self.section(v, not cur["sections"]))
            else:
                raise Bad(f"at the top level: {v['conv'] if v else f}")
            i += 1
        titles = [c["title"] for c in chapters]
        if len(set(titles)) != len(titles):
            raise Bad("two chapters share a title")
        return {"meta": meta, "chapters": chapters, "credits": credits}


def plain_runs(n) -> str:
    """Content with its bold kept as words."""
    out = []
    for k in flat(n):
        if k.get("func") == "strong":
            out.append(plain_runs(k["body"]))
        else:
            out.append(plain(k, "colophon"))
    return "".join(out)


def strongs(n) -> list[str]:
    return [" ".join(plain(k["body"], "colophon").split()) for k in flat(n)
            if k.get("func") == "strong"]


# --- writing ------------------------------------------------------------------------

# The block lists: their strings are paragraphs, one to a line.
BLOCK_KEYS = {"body", "intro", "prose", "magic-items", "upgrades", "notes", "list", "items",
              "lines"}


def scalar(v) -> bool:
    return v is None or isinstance(v, (str, int, float, bool))


def is_runs(v) -> bool:
    return (isinstance(v, list) and any(isinstance(r, dict) for r in v)
            and all(isinstance(r, str) or (isinstance(r, dict) and len(r) == 1
                                           and isinstance(next(iter(r.values())), str))
                    for r in v))


def inline(v, key) -> bool:
    if is_runs(v):
        return True
    if isinstance(v, list):
        return (bool(v) and all(scalar(x) for x in v) and key not in BLOCK_KEYS
                and not (key or "").endswith("-body"))
    if isinstance(v, dict):
        return key != "meta" and bool(v) and all(scalar(x) for x in v.values())
    return True


def dump(v, indent: int = 0, key: str | None = None) -> str:
    """JSON as core-rules.json is set, with flat rows, name lists and runs on one line."""
    if inline(v, key):
        return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))
    pad, inner = "  " * indent, "  " * (indent + 1)
    if isinstance(v, list):
        if not v:
            return "[]"
        return "[\n" + ",\n".join(inner + dump(x, indent + 1, key) for x in v) + "\n" + pad + "]"
    return "{\n" + ",\n".join(
        f"{inner}{json.dumps(k, ensure_ascii=False)}: {dump(x, indent + 1, k)}"
        for k, x in v.items()) + "\n" + pad + "}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slugs", nargs="*",
                    help="books to convert, any Typst army book at --ref (default: the eighteen)")
    # aa50ea2 is main before the move: after it, main holds the stubs, not the books.
    ap.add_argument("--ref", default="aa50ea2", help="the commit the books are read at")
    ap.add_argument("--force", action="store_true",
                    help="overwrite a src/<slug>.json that exists, and every edit made to it")
    args = ap.parse_args()
    slugs = args.slugs or list(BOOKS)
    owned = [s for s in slugs if (ROOT / "src" / f"{s}.json").exists()]
    if owned and not args.force:
        raise SystemExit(f"to_faction: {', '.join(f'src/{s}.json' for s in owned)} "
                         f"{'exists' if len(owned) == 1 else 'exist'} and is the source now; "
                         "converting again would overwrite every edit made to it. "
                         "Pass --force to do it anyway.")
    prepare(args.ref)
    normalised, notes = [], []
    for slug in slugs:
        global BOOK
        book = BOOK = Book(slug)
        try:
            data = book.convert(read_tree(slug, args.ref))
        except Bad as e:
            raise SystemExit(f"to_faction: {slug}: {e}")
        if data["meta"]["slug"] != slug:
            raise SystemExit(f"to_faction: {slug} declares slug {data['meta']['slug']}")
        (ROOT / "src" / f"{slug}.json").write_text(dump(data) + "\n", encoding="utf-8",
                                                   newline="\n")
        (ROOT / "src" / f"{slug}.typ").write_text(STUB.format(slug=slug), encoding="utf-8",
                                                  newline="\n")
        normalised += book.normalised
        notes += book.notes
        units = sum(len(c["units"]) for c in data["chapters"] if c["kind"] == "units")
        print(f"{slug}: {len(data['chapters'])} chapters, {units} units, "
              f"{len(book.normalised)} lines normalised")
    (WORK / "normalised.txt").write_text(
        "kind\tbook\twhere\tbefore\tafter\n" + "".join(n + "\n" for n in normalised),
        encoding="utf-8", newline="\n")
    (WORK / "notes.txt").write_text("".join(n + "\n" for n in notes), encoding="utf-8",
                                    newline="\n")
    print(f"normalised: {len(normalised)} lines, listed in "
          f"{(WORK / 'normalised.txt').relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
