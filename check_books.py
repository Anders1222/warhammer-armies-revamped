"""What a build cannot check about the books; run it after `python build.py`.

1. Every string an army book's `src/<slug>.json`, or the rulebook's
   `src/core-rules.json`, prints is on its rendered page in `out/`. A field the
   template drops, or an entry clipped where a page ends, loses words without a
   compile error.
2. The rulebook's data sections are each set once, in the chapter they belong
   to, and none is left in `src/rulebook.typ`'s markup as well, where it would
   print twice.

    python check_books.py               # every book in out/
    python check_books.py skaven        # one

Needs pymupdf. Exits 1 on any failure.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent
SRC = ROOT / "src"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

# Keys whose values are data the page does not print as written.
NOT_PRINTED = {"slug", "cover", "align", "kind", "category", "solo", "compact", "order",
               "diagram", "fraction", "span", "tight", "limits", "type", "split-profile",
               "beyond", "ladder", "print", "marks", "at-least", "formula"}
# An option line's keys beside its text, cost and per: what it is, not what it says.
OPTION_PRINTED = ("text", "cost", "per", "choices", "options")
WEAPON_SECTIONS = {"close-combat": "CLOSE COMBAT WEAPONS", "missile": "MISSILE WEAPONS",
                   "armour": "ARMOUR"}
# The charts `rolls` sets, by the chapter that sets them, one each.
ROLL_CHAPTERS = {
    "SHOOTING": ("to-hit-shooting", "to-hit-shooting second-roll", "to-hit-shooting re-roll",
                 "to-wound", "save", "save-modifier"),
    "CLOSE COMBAT": ("to-hit-combat", "to-wound", "save-modifier"),
}
ROLL_LABELS = ("TARGET'S WEAPON SKILL", "ATTACKER'S WEAPON SKILL",
               "TARGET'S TOUGHNESS", "ATTACKER'S STRENGTH")
COMPOSITION_KEYS = ("characters", "core", "special", "rare", "cost-limit", "duplicates")
# The setters of core-rules.json's sections, each called once, in its chapter or anywhere.
SETTERS = {"special-rules": (r'#special-rules\(core\.at\("special-rules"\)\)', None),
           "troop-types": (r'#troop-types\(core\.at\("troop-types"\)\)', "TROOP TYPES"),
           "weapons": (r"#weapons\(core\.weapons\)", "WEAPONS & ARMOUR"),
           "magic-items": (r'#magic-items\(core\.at\("magic-items"\)\)', None),
           "spells": (r"#spells\(core\.spells\)", None)}


# --- 1. the page -------------------------------------------------------------

def price(cost, per) -> str:
    if cost == 0:
        return "free"
    n = int(cost) if float(cost).is_integer() else cost
    return f"+{n} {'point' if cost <= 1 else 'points'}" + (f"/{per}" if per else "")


def is_runs(v) -> bool:
    return isinstance(v, list) and any(isinstance(r, dict) for r in v) and all(
        isinstance(r, str) or (isinstance(r, dict) and len(r) == 1
                               and isinstance(next(iter(r.values())), str)) for r in v)


def printed(v, key: str | None = None) -> list[tuple[str, bool]]:
    """Every string a value prints, each with whether it is a table cell."""
    if isinstance(v, str):
        return [(v, False)]
    if is_runs(v):
        return [("".join(r if isinstance(r, str) else next(iter(r.values())) for r in v), False)]
    if isinstance(v, list):
        if key in ("options", "choices"):
            out = []
            for o in v:
                out.append((f"{o['text']} {price(o['cost'], o.get('per'))}" if "cost" in o
                            else o["text"], False))
                out += printed(o.get("choices") or o.get("options") or [], "options")
            return out
        return [t for x in v for t in printed(x, key)]
    if isinstance(v, dict):
        if "chart" in v:
            return [(c, True) for row in v["chart"] for c in row if isinstance(c, str)]
        if "weapon" in v or "armour" in v:
            p = v.get("weapon") or v.get("armour")
            return [(c, True) for k, c in p.items() if isinstance(c, str)] + [
                (r, True) for r in p.get("special-rules", [])]
        return [t for k, x in v.items() if k not in NOT_PRINTED for t in printed(x, k)]
    return []


def letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


class Page:
    """What the rendered book says: every letter in order, and its words. A line is
    on the page if its letters are a run of it; a short line or a table cell, if
    its words are there."""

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
        return all(w in self.words or (len(w) >= 6 and w in self.stream) for w in words(line))


def lost(data, pdf: Path) -> list[str]:
    """The printed lines of `data` that are not on the page."""
    page = Page(pdf)
    lines = [(ln, cell) for s, cell in printed(data) for ln in s.split("\n") if ln.strip()]
    return [ln for ln, cell in lines if not page.has(ln, cell)]


# --- 2. the rulebook's sections -------------------------------------------------

def chapter(src: str, title: str) -> str:
    m = re.search(rf"^= {re.escape(title)}\b[^\n]*\n(.*?)(?=^= |\Z)", src, re.S | re.M)
    return m.group(1) if m else ""


def count(src: str, pattern: str) -> int:
    return len(re.findall(pattern, src, re.M))


def rulebook_wrong(src: str, core: dict) -> list[str]:
    wrong = []
    for name, (call, where) in SETTERS.items():
        n = count(src, "^" + call)
        if n != 1:
            wrong.append(f"#{name}(..) is called {n} times, expected once")
        elif where and not count(chapter(src, where), "^" + call):
            wrong.append(f"#{name}(..) is not in {where}")
    # Markup left beside the data prints the records twice.
    left = {
        "magic item": count(src, r"^#(?:magic-weapon|magic-armour|talisman|arcane-item|"
                                 r"enchanted-item|magic-standard)\("),
        "spell": count(src, r"^#spell\("),
        "troop type heading": count(chapter(src, "TROOP TYPES"), r"^== "),
        "weapons and armour section head": count(chapter(src, "WEAPONS & ARMOUR"), r"^== (?:"
            + "|".join(re.escape(t) for t in WEAPON_SECTIONS.values()) + r")[ \t]*$"),
        "weapon profile before ARTILLERY": count(re.split(r"^== ARTILLERY\b",
            chapter(src, "WEAPONS & ARMOUR"), maxsplit=1, flags=re.M)[0],
            r"^#(?:namecost|minitable)\("),
        "to-hit, to-wound or save chart": count(src, r'^#chart\(\(\(\s*(?:"Ballistic Skill"|'
            r'"Strength:"|"Save modifier:"|"To Hit Score")') + count(
            src, r'^#chart\(\(\(\s*""(?:\s*,\s*"\d+")+\s*\)') + count(src, r"^#chartlabel\(\s*(?:"
            + "|".join(re.escape(json.dumps(n)) for n in ROLL_LABELS) + r")\s*\)"),
        "composition sentence or chart": count(src, r"^You can spend up to \d+% of your points on")
            + count(src, r"^You must spend a minimum of \d+% of your points on")
            + count(src, r"^(?:Unlike other types of units, there|There) is no maximum")
            + count(src, r"^No single character or unit in your army may cost more than")
            + count(src, r'^#chart\(\(\(\s*"Points Level:"\s*,\s*"Special Units:"'),
    }
    for what, n in left.items():
        if n:
            wrong.append(f"rulebook.typ still has {n} {what} markup; core-rules.json sets it")
    # A heading under ARTILLERY that is also a weapon of the data prints twice.
    names = Counter(it["name"].casefold() for s in WEAPON_SECTIONS
                    for it in core["weapons"][s]["items"])
    for n in re.findall(r'^#namecost\("([^"]+)"', chapter(src, "WEAPONS & ARMOUR"), re.M):
        names[n.casefold()] += 1
    wrong += [f"WEAPONS & ARMOUR sets {n.upper()} {c} times" for n, c in names.items() if c > 1]
    # Each chart in the chapter that sets it, as often as it is set there.
    charts, chap = Counter(), ""
    for line in src.split("\n"):
        if m := re.match(r"^= (.+?)\s*$", line):
            chap = m.group(1)
        if m := re.match(r'^#roll-chart\(core\.rolls,\s*"([a-z-]+)"(?:,\s*ladder:\s*"([a-z-]+)")?',
                         line):
            charts[(chap, m.group(1) + (f" {m.group(2)}" if m.group(2) else ""))] += 1
    want = Counter((c, n) for c, ns in ROLL_CHAPTERS.items() for n in ns)
    wrong += [f"{c or 'the front matter'} sets the {n} chart {charts[(c, n)]} times, expected "
              f"{want[(c, n)]}" for c, n in sorted(set(charts) | set(want))
              if charts[(c, n)] != want[(c, n)]]
    calls = Counter(re.findall(r'^#composition\([^\n]*?,\s*"([a-z-]+)"\s*\)', src, re.M))
    wrong += [f"the composition {k} is set {calls[k]} times, expected once"
              for k in COMPOSITION_KEYS if calls[k] != 1]
    return wrong


def main() -> None:
    only = set(sys.argv[1:])
    failures = 0
    for pdf in sorted((ROOT / "out").glob("*.pdf")):
        slug = pdf.stem
        if only and slug not in only:
            continue
        data = SRC / ("core-rules.json" if slug == "rulebook" else f"{slug}.json")
        if not data.exists():
            continue
        missing = lost(json.loads(data.read_text(encoding="utf-8")), pdf)
        if missing:
            failures += 1
            print(f"  FAIL {slug}: {len(missing)} lines not on the page, e.g. "
                  + "; ".join(repr(m[:50]) for m in missing[:3]))
    if not only or "rulebook" in only:
        src = (SRC / "rulebook.typ").read_text(encoding="utf-8")
        core = json.loads((SRC / "core-rules.json").read_text(encoding="utf-8"))
        for w in rulebook_wrong(src, core):
            failures += 1
            print(f"  FAIL rulebook: {w}")
    print("check_books: " + ("ok" if failures == 0 else f"{failures} failures"))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
