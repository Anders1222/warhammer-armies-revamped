"""What a build cannot check about the books; run it after `python build.py`.

1. Every string a book's data prints is on its rendered page in `out/`, letters,
   digits and "+" alike: an army book's `src/<slug>.json`, and the rulebook's
   `src/core-rules.json`. The strings the template writes from values are held
   as it prints them: an option's price, a unit's size and troop type with their
   labels, each profile row, a magic item's or an upgrade's cost. A field the
   template drops, a price it gets wrong, or an entry clipped where a page ends
   fails here, not at compile.
2. The rulebook's data sections are each set once, where they belong, and none
   is left in `src/rulebook.typ`'s markup as well, where it would print twice:
   each composition limit under its head, the to-hit, to-wound and save charts
   in their chapters.

    python check_books.py               # every book in src/
    python check_books.py skaven        # one

It fails on a book with no PDF, a PDF older than what it is built from, a PDF
with no text, and a name that is no book. Needs pymupdf. Exits 1 on any failure.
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
               "beyond", "ladder", "print", "marks", "at-least", "formula", "labels"}
CHARACTERISTICS = ("m", "ws", "bs", "s", "t", "w", "i", "a", "ld", "points")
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
# Each composition limit and the head CHOOSING YOUR ARMY sets it under.
COMPOSITION_HEADS = {"characters": "CHARACTERS", "core": "CORE UNITS", "special": "SPECIAL UNITS",
                     "rare": "RARE UNITS", "cost-limit": "COST LIMIT",
                     "duplicates": "DUPLICATE CHOICES"}
# The setters of core-rules.json's sections, and the chapter each is called in; the
# last two open chapters of their own, so they follow the markup's last chapter.
SETTERS = {"special-rules": (r'core\.at\(\s*"special-rules"\s*\)', "SPECIAL RULES"),
           "troop-types": (r'core\.at\(\s*"troop-types"\s*\)', "TROOP TYPES"),
           "weapons": (r"core\.weapons", "WEAPONS & ARMOUR"),
           "magic-items": (r'core\.at\(\s*"magic-items"\s*\)', None),
           "spells": (r"core\.spells", None)}
CALL = r"(?<![\w-])#?{name}\(\s*{arg}\s*\)"


# --- 1. the page -------------------------------------------------------------

def norm(text: str) -> str:
    """What a run is compared on: letters, digits and "+", case folded."""
    return re.sub(r"[^a-z0-9+]", "", text.lower())


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9+]+", text.lower())


def num(v) -> str:
    return str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


def price(cost, per) -> str:
    if cost == 0:
        return "free"
    return f"+{num(cost)} {'point' if cost <= 1 else 'points'}" + (f"/{per}" if per else "")


def is_runs(v) -> bool:
    return isinstance(v, list) and any(isinstance(r, dict) for r in v) and all(
        isinstance(r, str) or (isinstance(r, dict) and len(r) == 1
                               and isinstance(next(iter(r.values())), str)) for r in v)


def unit_lines(u: dict) -> list[tuple[str, bool]]:
    """The stock lines a unit prints from its values: profile rows, size, troop type."""
    labels = u.get("labels", {})
    out = [(" ".join([r["name"]] + [num(r[k]) for k in CHARACTERISTICS]), False)
           for r in u["profiles"]]
    if isinstance(s := u.get("unit-size"), dict):
        size = str(s["min"]) if s["max"] == s["min"] else (
            f"{s['min']}+" if s["max"] is None else f"{s['min']}-{s['max']}")
        out.append((f"{labels.get('unit-size', 'UNIT SIZE')}: {size}", False))
    if "troop-type" in u:
        t = u["troop-type"]
        if isinstance(t, dict):
            t = t["type"] + (f" ({', '.join(t['keywords'])})" if "keywords" in t else "")
        out.append((f"{labels.get('troop-type', 'TROOP TYPE')}: {t}", False))
    return out


def cost_line(v: dict) -> list[tuple[str, bool]]:
    """A magic item's or an upgrade's name and cost, as the head prints them."""
    c = v["cost"]
    name = v["name"] + ("*" if v.get("common") else "")
    if isinstance(c, int):
        return [(f"{name} {c} points", False)]
    if isinstance(c, list) and c and all(isinstance(x, int) for x in c):
        return [(f"{name} {'/'.join(map(str, c))} points", False)]
    return [(name, False)]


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
        out, skip = [], set(NOT_PRINTED)
        if "profiles" in v:
            out, skip = unit_lines(v), skip | {"profiles", "unit-size", "troop-type"}
        elif "name" in v and "cost" in v and "body" in v:
            out, skip = cost_line(v), skip | {"name"}
        return out + [t for k, x in v.items() if k not in skip for t in printed(x, k)]
    return []


class Page:
    """What the rendered book says: every letter, digit and "+" in order, folios
    left out, and its words. A line is on the page if it is a run of it; a short
    line or a table cell, if its words are there."""

    def __init__(self, pdf: Path) -> None:
        import pymupdf
        pages = []
        for page in pymupdf.open(pdf):
            lines = page.get_text("text").replace("­\n", "").replace("­", "").split("\n")
            # A folio is the page's number on a line of its own at its foot.
            while lines and not lines[-1].strip():
                lines.pop()
            if lines and lines[-1].strip().isdigit():
                lines.pop()
            pages.append("\n".join(lines))
        text = "\n".join(pages)
        joined = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
        self.stream = norm(text)
        self.words = set(words(text)) | set(words(joined))

    def has(self, line: str, cell: bool = False) -> bool:
        run = norm(line)
        if len(run) >= 12 and not cell:
            return run in self.stream
        return all(w in self.words or (len(w) >= 6 and w in self.stream) for w in words(line))


def lost(data, page: Page) -> list[str]:
    """The printed lines of `data` that are not on the page."""
    lines = [(ln, cell) for s, cell in printed(data) for ln in s.split("\n") if ln.strip()]
    return [ln for ln, cell in lines if not page.has(ln, cell)]


# --- 2. the rulebook's sections -------------------------------------------------

def chapters(src: str) -> list[tuple[int, str]]:
    """Each level-1 heading's offset and title."""
    return [(m.start(), m.group(1).strip()) for m in re.finditer(r"^= (.+)$", src, re.M)]


def chapter_at(src: str, at: int) -> str:
    return next((t for s, t in reversed(chapters(src)) if s <= at), "")


def chapter(src: str, title: str) -> str:
    m = re.search(rf"^= {re.escape(title)}\b[^\n]*\n(.*?)(?=^= |\Z)", src, re.S | re.M)
    return m.group(1) if m else ""


def head_at(src: str, at: int) -> str:
    """The run-in head or heading a call is set under."""
    heads = [(m.start(), m.group(1) or m.group(2)) for m in re.finditer(
        r'^#namecost\(\s*"([^"]+)"|^=+ (.+)$', src, re.M)]
    return next((h.strip() for s, h in reversed(heads) if s <= at), "")


def count(src: str, pattern: str) -> int:
    return len(re.findall(pattern, src, re.M))


def code(src: str) -> str:
    """The book less its comments, where a call is no call."""
    return re.sub(r"//[^\n]*", "", src)


def rulebook_wrong(src: str, core: dict) -> list[str]:
    wrong = []
    body = code(src)
    last = chapters(body)[-1][0] if chapters(body) else 0
    found = {}
    for name, (arg, where) in SETTERS.items():
        calls = list(re.finditer(CALL.format(name=re.escape(name), arg=arg), body))
        found[name] = calls
        if len(calls) != 1:
            wrong.append(f"{name}(..) is called {len(calls)} times, expected once")
        elif where and chapter_at(body, calls[0].start()) != where:
            wrong.append(f"{name}(..) is in {chapter_at(body, calls[0].start()) or 'no chapter'}, "
                         f"expected {where}")
        elif not where and calls[0].start() < last:
            wrong.append(f"{name}(..) is in {chapter_at(body, calls[0].start())}; it opens its own "
                         "chapters, after the book's last")
    if found["magic-items"] and found["spells"] and \
            found["spells"][0].start() < found["magic-items"][0].start():
        wrong.append("spells(..) is set before magic-items(..)")
    # Markup left beside the data prints the records twice.
    left = {
        "magic item": count(body, r"#(?:magic-weapon|magic-armour|talisman|arcane-item|"
                                  r"enchanted-item|magic-standard)\("),
        "spell": count(body, r"(?<![\w-])#spell\("),
        "troop type heading": count(chapter(body, "TROOP TYPES"), r"^== "),
        "weapons and armour section head": count(chapter(body, "WEAPONS & ARMOUR"), r"^== (?:"
            + "|".join(re.escape(t) for t in WEAPON_SECTIONS.values()) + r")[ \t]*$"),
        "weapon profile before ARTILLERY": count(re.split(r"^== ARTILLERY\b",
            chapter(body, "WEAPONS & ARMOUR"), maxsplit=1, flags=re.M)[0],
            r"#(?:namecost|minitable)\("),
        "to-hit, to-wound or save chart": count(body, r'#chart\(\s*\(\s*\(\s*(?:"Ballistic Skill"|'
            r'"Strength:"|"Save modifier:"|"To Hit Score")') + count(
            body, r'#chart\(\s*\(\s*\(\s*""(?:\s*,\s*"\d+")+\s*\)') + count(
            body, r"#chartlabel\(\s*(?:" + "|".join(re.escape(json.dumps(n)) for n in ROLL_LABELS)
            + r")\s*\)"),
        "composition sentence or chart": count(body, r"^You can spend up to \d+% of your points on")
            + count(body, r"^You must spend a minimum of \d+% of your points on")
            + count(body, r"^(?:Unlike other types of units, there|There) is no maximum")
            + count(body, r"^No single character or unit in your army may cost more than")
            + count(body, r'#chart\(\s*\(\s*\(\s*"Points Level:"\s*,\s*"Special Units:"'),
    }
    for what, n in left.items():
        if n:
            wrong.append(f"rulebook.typ still has {n} {what} markup; core-rules.json sets it")
    # A heading under ARTILLERY that is also a weapon of the data prints twice.
    names = Counter(it["name"].casefold() for s in WEAPON_SECTIONS
                    for it in core["weapons"][s]["items"])
    for n in re.findall(r'#namecost\(\s*"([^"]+)"', chapter(body, "WEAPONS & ARMOUR")):
        names[n.casefold()] += 1
    wrong += [f"WEAPONS & ARMOUR sets {n.upper()} {c} times" for n, c in names.items() if c > 1]
    # Each chart in the chapter that sets it, as often as it is set there.
    charts = Counter()
    for m in re.finditer(r'(?<![\w-])#?roll-chart\(\s*core\.rolls\s*,\s*"([a-z-]+)"\s*'
                         r'(?:,\s*ladder\s*:\s*"([a-z-]+)"\s*)?\)', body):
        name = m.group(1) + (f" {m.group(2)}" if m.group(2) else "")
        charts[(chapter_at(body, m.start()), name)] += 1
    want = Counter((c, n) for c, ns in ROLL_CHAPTERS.items() for n in ns)
    wrong += [f"{c or 'the front matter'} sets the {n} chart {charts[(c, n)]} times, expected "
              f"{want[(c, n)]}" for c, n in sorted(set(charts) | set(want))
              if charts[(c, n)] != want[(c, n)]]
    # Each composition limit once, under its own head.
    calls = [(m.group(1), m.start()) for m in re.finditer(
        r'(?<![\w-])#?composition\(\s*core\.composition\s*,\s*"([a-z-]+)"\s*\)', body)]
    seen = Counter(k for k, _ in calls)
    wrong += [f"the composition {k} is set {seen[k]} times, expected once"
              for k in COMPOSITION_HEADS if seen[k] != 1]
    wrong += [f"the composition {k} is set under {head_at(body, at) or 'no head'}, expected "
              f"{COMPOSITION_HEADS[k]}" for k, at in calls
              if k in COMPOSITION_HEADS and head_at(body, at) != COMPOSITION_HEADS[k]]
    wrong += [f"the composition {k} is no limit" for k in seen if k not in COMPOSITION_HEADS]
    return wrong


# --- the books ------------------------------------------------------------------

def books() -> dict[str, tuple[Path, list[Path]]]:
    """Each book: its data, and every file its PDF is built from."""
    shared = [SRC / "template.typ", SRC / "core-rules.json"]
    out = {p.stem: (p, [p, SRC / f"{p.stem}.typ"] + shared)
           for p in sorted(SRC.glob("*.json")) if p.stem != "core-rules"}
    out["rulebook"] = (SRC / "core-rules.json", [SRC / "rulebook.typ"] + shared)
    return out


def main() -> None:
    every = books()
    asked = sys.argv[1:]
    failures = 0

    def fail(msg: str) -> None:
        nonlocal failures
        failures += 1
        print(f"  FAIL {msg}")

    for name in asked:
        if name not in every:
            fail(f"{name}: no book of that name in src/")
    checked = 0
    for slug, (data, sources) in every.items():
        if asked and slug not in asked:
            continue
        checked += 1
        if slug == "rulebook":
            src = (SRC / "rulebook.typ").read_text(encoding="utf-8")
            core = json.loads((SRC / "core-rules.json").read_text(encoding="utf-8"))
            for w in rulebook_wrong(src, core):
                fail(f"rulebook: {w}")
        pdf = ROOT / "out" / f"{slug}.pdf"
        if not pdf.exists():
            fail(f"{slug}: no out/{slug}.pdf; run python build.py")
            continue
        newer = [s.name for s in sources if s.exists() and s.stat().st_mtime > pdf.stat().st_mtime]
        if newer:
            fail(f"{slug}: out/{slug}.pdf is older than {', '.join(newer)}; run python build.py")
            continue
        page = Page(pdf)
        if not page.stream:
            fail(f"{slug}: out/{slug}.pdf has no text")
            continue
        missing = lost(json.loads(data.read_text(encoding="utf-8")), page)
        if missing:
            fail(f"{slug}: {len(missing)} lines not on the page, e.g. "
                 + "; ".join(repr(m[:60]) for m in missing[:3]))
    if checked == 0:
        fail("no book checked")
    print(f"check_books: {checked} books, " + ("ok" if failures == 0 else f"{failures} failures"))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
