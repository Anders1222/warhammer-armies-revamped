"""Write a freshly converted army book's option kinds and unit limits into it.

The step after `to_faction.py`. It reads `src/<slug>.json`,
`src/core-rules.json` and the ARTILLERY heads `src/rulebook.typ` still writes
as markup, as text, and runs no Typst and reads no rendered book: each
option line is classified by its wording (extract/classify.py), each unit's
NOTES read for the limits they state, and the result written into the book as
the typed keys and `limits` of docs/faction-source.md, every key at its
default left out, `"unit": null` on a mount that is no unit of the book.

What it writes is the classifier's reading, not the truth: read it through
by hand. It refuses a book whose option lines already have a `kind`, or whose
units have `limits`, unless `--force`: the keys are hand-owned once written,
and with `--force` every correction made since is lost.

    python extract/to_typed.py lizardmen
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

from classify import (Context, family_patterns, gear_sub, norm_rule, option_groups, parse_line,
                      unit_constraints)
from to_faction import inline as faction_inline

ROOT = Path(__file__).resolve().parent.parent

# The classifier's kinds and roles as the source spells them.
KINDS = {"equipment": "equipment", "mount": "mount", "command": "command",
         "magicStandard": "magic-standard", "magicItems": "magic-items",
         "battleStandard": "battle-standard", "wizardLevel": "wizard-level",
         "factionUpgrade": "faction-upgrade", "specialRule": "special-rule", "upgrade": "upgrade"}
ROLES = {"champion": "champion", "musician": "musician", "standardBearer": "standard-bearer"}
LIMIT_TYPES = {"max": "max", "limited": "limited", "perSlot": "per-slot", "ratio": "ratio",
               "general": "general", "handlers": "handlers"}
# A line on its own's name where its kind or role says it, as the template defaults it.
KIND_NAMES = {"battle-standard": "Battle Standard", "magic-standard": "Magic Standard",
              "magic-items": "Magic Items"}
ROLE_NAMES = {"champion": "Leader", "musician": "Musician", "standard-bearer": "Standard Bearer"}
# The typed keys, in the order a line writes them after its text, cost and per.
ORDER = ["kind", "name", "role", "slot", "select", "min", "max", "every-models", "applies-to",
         "condition", "replaces", "rule", "unit", "level", "level-delta", "limit",
         "item-types", "families", "family"]
HEAD_REPLACES = re.compile(r"\breplace\s+(?:the\s+)?(?P<what>.+?)\s+with\b", re.I)
WEAPON_SECTIONS = ("close-combat", "missile", "armour")
NOT_GEAR = re.compile(r"chart|firing|resolving", re.I)


def artillery(rulebook_typ: str) -> list[str]:
    """The heads under the rulebook's ARTILLERY, which stays markup: a gear word as
    much as a weapon in core-rules.json is."""
    m = re.search(r"^== ARTILLERY\n(.*?)(?=^= )", rulebook_typ, re.M | re.S)
    return re.findall(r'^#namecost\("([^"]+)"', m.group(1), re.M) if m else []


# --- the book as the classifier reads it ---------------------------------------

def price(cost, per) -> str:
    """An option's price as src/template.typ's `_price` prints it."""
    if cost == 0:
        return "free"
    n = int(cost) if float(cost).is_integer() else cost
    return f"+{n} {'point' if cost <= 1 else 'points'}" + (f"/{per}" if per else "")


def printed(o: dict) -> str:
    return f"{o['text']} {price(o['cost'], o.get('per'))}" if "cost" in o else o["text"]


def tree(options: list[dict]) -> list[dict]:
    """Option lines as {raw, sub}: the printed line and the lines under it."""
    return [{"raw": printed(o), "sub": tree(o.get("choices") or o.get("options") or [])}
            for o in options]


def clean(s: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.replace("­", "").split("\n")]
    return "\n".join(lines).strip()


def runs_text(p) -> str:
    return p if isinstance(p, str) else "".join(
        r if isinstance(r, str) else next(iter(r.values())) for r in p)


def item_lines(item, depth: int = 0) -> list[str]:
    bullet = "  " * depth + ("• " if depth == 0 else "- ")
    if isinstance(item, dict) and "items" in item:
        return [bullet + runs_text(item["text"])] + [
            ln for it in item["items"] for ln in item_lines(it, depth + 1)]
    return [bullet + runs_text(item)]


def body_text(blocks: list) -> str:
    """A body as the rendered page reads it: paragraphs and list items on lines."""
    parts = []
    for b in blocks:
        if isinstance(b, (str, list)):
            parts.append(clean(runs_text(b)))
        elif "list" in b:
            parts.append("\n".join(ln for it in b["list"] for ln in item_lines(it)))
        elif "rule" in b:
            parts.append(f"• {b['rule']}: {body_text(b['body'])}")
        elif "head" in b or "note" in b:
            parts.append(clean(runs_text(b.get("head", b.get("note")))))
    return "\n".join(p for p in parts if p)


def notes_lines(notes) -> list[str]:
    """The lines a unit's NOTES are read as: a body of rules is each rule's text, a
    flat list its items, anything else its lines, a list item behind its bullet."""
    if not notes:
        return []
    if all(isinstance(b, dict) and "rule" in b for b in notes):
        return [body_text(b["body"]) for b in notes]
    if len(notes) == 1 and isinstance(notes[0], dict) and "list" in notes[0]:
        items = notes[0]["list"]
        if all(not (isinstance(it, dict) and "items" in it) and "\n" not in runs_text(it)
               for it in items):
            return [clean(runs_text(it)) for it in items]
    return [ln for ln in body_text(notes).split("\n") if ln.strip()]


def unit_rules(unit: dict) -> dict[str, str]:
    """The rules the unit defines itself: a field body of nothing but rules."""
    out: dict[str, str] = {}
    for v in unit.values():
        if isinstance(v, list) and v and all(isinstance(b, dict) and "rule" in b for b in v):
            for b in v:
                out[norm_rule(b["rule"])] = b["rule"]
    return out


def link_mount(name: str, units: dict[str, str]) -> str | None:
    """The unit of the book a mount choice names: the name, an article off, or a bracket."""
    name = re.sub(r"^(?:a|an|the)\s+", "", name, flags=re.I).casefold()
    m = re.match(r"^(.+?)\s*\((.+)\)$", name)
    for cand in (name, m.group(1) if m else None, m.group(2) if m else None):
        if cand and cand in units:
            return units[cand]
    return None


# --- the stored form ---------------------------------------------------------

def option_name(o: dict, kind: str | None) -> str:
    """A choice's name where it writes none, as the template defaults it."""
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


def placed(line: dict, keys: dict) -> dict:
    """The line with `keys` after text, cost and per, before choices or options."""
    out = {k: v for k, v in line.items() if k in ("text", "cost", "per")}
    out.update({k: keys[k] for k in ORDER if k in keys})
    out.update({k: v for k, v in line.items() if k not in out})
    return out


class Typed:
    """One book's option lines and units, given the classifier's keys."""

    def __init__(self, book: dict, core: dict, artillery: list[str]):
        sr = core["special-rules"]
        rules = {norm_rule(r["name"]) for r in sr["rules"] + [r for g in sr["groups"]
                                                             for r in g["rules"]]}
        chapters = book["chapters"]
        rules |= {norm_rule(r["name"]) for c in chapters if c["kind"] == "special-rules"
                  and c["title"].upper() == "ARMY SPECIAL RULES" for r in c["rules"]}
        self.rules = rules
        names = [it["name"] for s in WEAPON_SECTIONS for it in core["weapons"][s]["items"]]
        self.gear = {n.casefold() for n in names + artillery
                     if n.isupper() and not NOT_GEAR.search(n)}
        upgrades = [{"chapter": c["title"], "group": g, "name": up["name"]}
                    for c in chapters if c["kind"] == "upgrades"
                    for g, ups in [(None, c["upgrades"])]
                    + [(gr["name"], gr["upgrades"]) for gr in c.get("groups", [])]
                    for up in ups]
        self.families, self.upgrade_names = family_patterns(upgrades)
        self.units = [u for c in chapters if c["kind"] == "units" for u in c["units"]]
        self.by_name = {u["name"].casefold(): u["name"] for u in self.units}
        self.unclassified: list[str] = []

    def choice_keys(self, ch: dict, single: bool, head_replaces: str | None) -> dict:
        keys: dict = {}
        if "rule" in ch:
            keys["rule"] = ch["rule"]
        if "replaces" in ch and (single or ch["replaces"] != head_replaces):
            keys["replaces"] = ch["replaces"]
        if "level" in ch:
            if "levelDelta" in ch:
                keys["level-delta"] = ch["levelDelta"]
            else:
                keys["level"] = ch["level"]
        if not single and ch.get("appliesTo"):
            keys["applies-to"] = ch["appliesTo"]
        if not single and "condition" in ch:
            keys["condition"] = ch["condition"]
        if "max" in ch:
            keys["max"] = ch["max"]
        if "everyModels" in ch:
            keys["every-models"] = ch["everyModels"]
        return keys

    def mount_unit(self, keys: dict, ch: dict) -> None:
        """`unit` where the classifier's link is not the default, the unit of the name."""
        linked = link_mount(ch["name"], self.by_name)
        if linked is None:
            keys["unit"] = None
        elif self.by_name.get(ch["name"].casefold()) != linked:
            keys["unit"] = linked

    def group_line(self, line: dict, g: dict, unit: dict) -> dict:
        kind = KINDS[g["kind"]]
        keys: dict = {"kind": kind}
        if g.get("unclassified"):
            self.unclassified.append(f"{unit['name']}: {g['raw']}")
        first = unit["profiles"][0]["name"]
        if kind == "command":
            if g["appliesTo"] != first:
                keys["applies-to"] = g["appliesTo"]
        elif g["appliesTo"]:
            keys["applies-to"] = g["appliesTo"]
        if "condition" in g:
            keys["condition"] = g["condition"]
        if g["kind"] == "command":
            keys["role"] = ROLES[g["role"]]
        if g["kind"] in ("magicStandard", "magicItems", "factionUpgrade"):
            if parse_line(g["raw"]).no_limit:
                keys["limit"] = None
            elif g.get("pointsLimit") is not None:
                keys["limit"] = g["pointsLimit"]
        if g.get("itemTypes"):
            keys["item-types"] = g["itemTypes"]
        if "families" in g:
            keys["families"] = g["families"]
        if "family" in g:
            keys["family"] = g["family"]
        mount = g["kind"] == "mount"
        if "choices" in line:
            m = HEAD_REPLACES.search(parse_line(g["raw"]).core)
            head_replaces = m.group("what") if m else None
            if head_replaces:
                keys["replaces"] = head_replaces
            if g["kind"] == "equipment" and (sub := gear_sub([c["name"] for c in g["choices"]])) \
                    != "equipment":
                keys["slot"] = sub
            if g["select"] != "one":
                keys["select"] = g["select"]
            if g["min"] != 0:
                keys["min"] = g["min"]
            if g["max"] != (1 if g["select"] == "one" else len(g["choices"])):
                keys["max"] = g["max"]
            choices = []
            for c, ch in zip(line["choices"], g["choices"], strict=True):
                ck = self.choice_keys(ch, False, head_replaces)
                if option_name({**c, **ck}, None) != ch["name"]:
                    ck["name"] = ch["name"]
                if mount:
                    self.mount_unit(ck, ch)
                choices.append(placed(self.nested(c, ch, unit), ck))
            line = {**line, "choices": choices}
        else:
            ch = g["choices"][0]
            if g["min"] != 0:
                keys["min"] = g["min"]
            keys.update(self.choice_keys(ch, True, None))
            if option_name({**line, **keys}, kind) != ch["name"]:
                keys["name"] = ch["name"]
            if mount:
                self.mount_unit(keys, ch)
            line = self.nested(line, ch, unit)
        return placed(line, keys)

    def nested(self, line: dict, ch: dict, unit: dict) -> dict:
        if "options" not in line:
            return line
        return {**line, "options": [self.group_line(s, sg, unit) for s, sg in
                                    zip(line["options"], ch["options"], strict=True)]}

    def limits(self, unit: dict) -> list[dict]:
        out = []
        for c in unit_constraints(unit, self.units, notes_lines(unit.get("notes"))):
            t = c["type"]
            lim: dict = {"type": LIMIT_TYPES[t]}
            if t == "max":
                lim["max"] = c["max"]
            elif t == "limited":
                if c["min"] != 0:
                    lim["min"] = c["min"]
                lim["max"] = c["max"]
                if "perPoints" in c:
                    lim["per-points"] = c["perPoints"]
            elif t == "perSlot":
                lim["per-slot"] = c["perSlot"]
                lim["section"] = c["section"]
            elif t == "ratio":
                if "requiresRule" in c:
                    lim["requires-rule"] = c["requiresRule"]
                else:
                    if c["requires"]:
                        lim["requires"] = c["requires"]
                    if "requiresNames" in c:
                        lim["requires-names"] = c["requiresNames"]
                    if c["requiresAny"]:
                        lim["requires-any"] = True
            elif t == "general":
                for k, kk in (("mustBeGeneral", "must-be-general"), ("mayBeGeneral", "may-be-general")):
                    if k in c:
                        lim[kk] = c[k]
            elif t == "handlers":
                lim["handlers"] = c["handlers"]
            if "profileId" in c:
                lim["profile"] = c["profileId"]
            out.append(lim)
        return out

    def unit(self, u: dict) -> dict:
        ctx = Context(profiles=sorted((r["name"] for r in u["profiles"]), key=lambda n: -len(n)),
                      rules=self.rules, unit_rules=unit_rules(u), gear=self.gear,
                      families=self.families, upgrade_names=self.upgrade_names)
        u = dict(u)
        if "options" in u:
            groups = option_groups(tree(u["options"]), ctx)
            u["options"] = [self.group_line(L, g, u) for L, g in
                            zip(u["options"], groups, strict=True)]
        lims = self.limits(u)
        if lims:
            # After NOTES, which they are read from; before order and labels.
            items = list(u.items())
            at = max([i + 1 for i, (k, _) in enumerate(items) if k not in ("order", "labels")],
                     default=len(items))
            u = dict(items[:at] + [("limits", lims)] + items[at:])
        return u


def bare(book: dict) -> dict:
    """The book with every typed key and limit taken off."""
    def lines(opts):
        return [{k: (lines(v) if k in ("choices", "options") else v) for k, v in o.items()
                 if k not in ORDER} for o in opts]
    book = copy.deepcopy(book)
    for c in book["chapters"]:
        for u in c["units"] if c["kind"] == "units" else []:
            u.pop("limits", None)
            if "options" in u:
                u["options"] = lines(u["options"])
    return book


def unfinished(book: dict) -> list[str]:
    """Each line the book cannot compile with as written: a magic standard or allowance
    whose limit the wording did not give."""
    def walk(lines, unit):
        for o in lines:
            if o.get("kind") in ("magic-standard", "magic-items") and "limit" not in o:
                yield f"{unit}: {o['text']}"
            for k in ("choices", "options"):
                yield from walk(o.get(k, []), unit)
    return [ln for c in book["chapters"] if c["kind"] == "units" for u in c["units"]
            for ln in walk(u.get("options", []), u["name"])]


def typed(book: dict, core: dict, artillery: list[str]) -> tuple[dict, list[str]]:
    """The book with its typed keys and limits, and the lines left unclassified."""
    t = Typed(book, core, artillery)
    book = copy.deepcopy(book)
    for c in book["chapters"]:
        if c["kind"] == "units":
            c["units"] = [t.unit(u) for u in c["units"]]
    return book, t.unclassified


# --- writing -----------------------------------------------------------------

def inline(v, key) -> bool:
    """to_faction's layout, and on one line: an option line with none under it, a list
    of lines that are text alone but for typed keys, and a limit."""
    if isinstance(v, dict) and key in ("options", "choices") and "choices" not in v \
            and "options" not in v:
        return True
    if isinstance(v, list) and key in ("options", "choices") and v and all(
            isinstance(o, dict) and set(o) - set(ORDER) == {"text"} for o in v):
        return True
    if isinstance(v, dict) and key == "limits":
        return True
    return faction_inline(v, key)


def dump(v, indent: int = 0, key: str | None = None) -> str:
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
    ap.add_argument("slug", help="the book, src/<slug>.json")
    ap.add_argument("--force", action="store_true",
                    help="classify again a book that has typed keys, losing every edit to them")
    args = ap.parse_args()
    path = ROOT / "src" / f"{args.slug}.json"
    book = json.loads(path.read_text(encoding="utf-8"))
    core = json.loads((ROOT / "src" / "core-rules.json").read_text(encoding="utf-8"))
    has = bare(book) != book
    if has and not args.force:
        raise SystemExit(f"to_typed: src/{args.slug}.json already has typed keys or limits, and "
                         "they are hand-owned once written; classifying again would overwrite "
                         "every correction. Pass --force to do it anyway.")
    heads = artillery((ROOT / "src" / "rulebook.typ").read_text(encoding="utf-8"))
    out, unclassified = typed(bare(book), core, heads)
    path.write_text(dump(out) + "\n", encoding="utf-8", newline="\n")
    print(f"to_typed: wrote src/{args.slug}.json; the classifier's reading, read it through")
    for u in unclassified:
        print(f"  unclassified, stored as upgrade: {u}")
    for u in unfinished(out):
        print(f"  no limit, which the line needs before the book compiles: {u}")


if __name__ == "__main__":
    main()
