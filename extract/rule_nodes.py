"""Emit memory nodes for the JARVIS memory graph: one per WAP special rule,
one per named sub-rule, and one per troop type.

Zero-LLM by design, in the same spirit as jarvis/hooks/memory-graph.py: the
rulebook already declares every rule, its text, its sub-rules and (via the
TROOP TYPES chapter) which troop types issue what. So the skeleton is a parse,
not a reconstruction, and it can be regenerated whenever core-rules.json
changes, where the rules live under `special-rules` and the troop types under
`troop-types`.

What is generated:  name, one-line effect, full text, source line, sub-rules,
                    issuing troop types, rider/mount transfer status, edges
                    to every other rule the text names, and each troop type's
                    figures.
What is hand-written: the `## Traps` section, which the generator reads back out
                    of the existing file and preserves across regeneration.
                    That split is the whole point -- the facts cannot drift from
                    the rulebook, and the judgement is never overwritten.

    python extract/rule_nodes.py --out <dir>          # write/refresh nodes
    python extract/rule_nodes.py --out <dir> --dry    # report only
"""
import argparse
import json
import os
import re
import sys

RULEBOOK = "src/rulebook.typ"
CORE_RULES = "src/core-rules.json"
# A troop type's valued sections in printed order, around its body, and its figures.
SECTIONS_BEFORE_BODY = ("ranks", "supporting-attacks", "special-rules")
SECTIONS_AFTER_BODY = ("unit-strength", "line-of-sight")
FIGURES = ("ranks", "fighting-rank", "supporting-attacks", "unit-strength",
           "line-of-sight", "split-profile")
TRAPS_RE = re.compile(r"\n## Traps\n(.*?)(?=\n## |\Z)", re.S)
PLACEHOLDER = "_None recorded. Add one the first time this rule surprises you._"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


class Obj(dict):
    """A JSON object that knows the 1-based line each of its keys is written on,
    in `lines`."""
    lines = None


WS = re.compile(r"[ \t\n\r]*")
SCALAR = re.compile(r'"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?'
                    r"|true|false|null", re.S)


def read_json(text, path):
    """`json.loads(text)`, with every object an `Obj`.

    A rule is cited at the line its key is on, so the lines come from where the
    parse finds each key rather than from searching the file for its value: a
    search finds the wrong rule when two share a head, and misses a value whose
    spelling uses an escape. Each string and number token is decoded by
    `json.loads` itself, so the values are the ones it would give.
    """
    def fail(i):
        sys.exit("%s:%d: not JSON the line reader follows"
                 % (path, text.count("\n", 0, i) + 1))

    def expect(i, ch):
        i = WS.match(text, i).end()
        if text[i:i + 1] != ch:
            fail(i)
        return WS.match(text, i + 1).end()

    def value(i):
        i = WS.match(text, i).end()
        if text[i:i + 1] == "{":
            obj, i = Obj(), WS.match(text, i + 1).end()
            obj.lines = {}
            while text[i:i + 1] != "}":
                if obj:
                    i = expect(i, ",")
                line = text.count("\n", 0, i) + 1
                key, i = value(i)
                if not isinstance(key, str):
                    fail(i)
                obj[key], i = value(expect(i, ":"))
                obj.lines[key] = line
                i = WS.match(text, i).end()
            return obj, i + 1
        if text[i:i + 1] == "[":
            arr, i = [], WS.match(text, i + 1).end()
            while text[i:i + 1] != "]":
                if arr:
                    i = expect(i, ",")
                item, i = value(i)
                arr.append(item)
                i = WS.match(text, i).end()
            return arr, i + 1
        m = SCALAR.match(text, i)
        if not m:
            fail(i)
        return json.loads(m.group()), m.end()

    data, end = value(0)
    if WS.match(text, end).end() != len(text):
        fail(end)
    return data


def para(b):
    """A paragraph block's text: a string, or a list of runs joined, each run a
    string or an `emph` or `strong` key holding one."""
    return b if isinstance(b, str) else "".join(
        run if isinstance(run, str) else next(iter(run.values())) for run in b)


def load_core_rules(path):
    """core-rules.json, every object an `Obj` that knows the lines of its keys,
    which the nodes cite."""
    text = open(path, encoding="utf-8").read()
    plain = json.loads(text)
    data = read_json(text, path)
    assert data == plain, "%s: the line reader disagrees with json.loads" % path
    return data


def load_rules(data):
    """Special rules, each with its prose and any named sub-rules.

    The rules live in core-rules.json under `special-rules`, passed here as
    `data`: the ungrouped ones, then each group's. A body block is a
    paragraph, as a string or as a list of runs whose text is joined, or a
    dictionary: a `head` opens a sub-rule, a `note` is its text, a `chart` a
    `cell | cell` line per row and a `list` a `- item` line per item, each item
    a paragraph as above, so Markdown reads it as a list; a `diagram` has no
    text. `line` is the line of the rule's `name` key or the sub-rule's `head`
    key in the file, which the node cites as its source.
    """
    rules = []
    for r in data["rules"] + [r for g in data["groups"] for r in g["rules"]]:
        cur = {"name": r["name"], "line": r.lines["name"],
               "body": [], "subs": []}
        sub = None
        for b in r["body"]:
            into = (sub if sub is not None else cur)["body"]
            if isinstance(b, (str, list)):
                into.append(para(b))
            elif "head" in b:
                sub = {"name": b["head"], "line": b.lines["head"], "body": []}
                cur["subs"].append(sub)
            elif "note" in b:
                into.append(b["note"])
            elif "chart" in b:
                into.extend(" | ".join(" ".join(c.split()) for c in row)
                            for row in b["chart"])
            elif "list" in b:
                into.extend("- " + para(it) for it in b["list"])
        rules.append(cur)
    return rules


def check_rulebook(path):
    """Exit if the rulebook's SPECIAL RULES or TROOP TYPES chapter still has a
    heading.

    The rules are read from core-rules.json's `special-rules` alone and the
    troop types from its `troop-types` alone, so one left in the rulebook as a
    `=== NAME` or `== NAME` heading - by a rebase of a branch from before the
    move, say - would otherwise get no node and no warning.
    """
    chapter = ""
    for i, line in enumerate(open(path, encoding="utf-8").read().split("\n"), 1):
        if line.startswith("= "):
            chapter = line[2:].strip()
        elif chapter.startswith("SPECIAL RULES") and re.match(r"==+ ", line):
            sys.exit("%s:%d: %r is a heading in SPECIAL RULES, where there should "
                     "be none: special rules are written in %s, special-rules"
                     % (path, i, line.strip(), CORE_RULES))
        elif chapter.startswith("TROOP TYPES") and line.startswith("== "):
            sys.exit("%s:%d: %r is a heading in TROOP TYPES, where there should "
                     "be none: troop types are written in %s, troop-types"
                     % (path, i, line.strip(), CORE_RULES))


WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
         "ten")


def troop_sentences(t):
    """The stock sentence of each valued section of a troop type, by key, or None
    where the page has none."""
    # src/template.typ's troop-types holds the same formulas; they change together.
    def word(n):
        return WORDS[n] if n < len(WORDS) else str(n)

    def attacks(n):
        return word(n) + " supporting attack" + ("" if n == 1 else "s")

    p = " ".join(w[:1].upper() + w[1:].lower() for w in t["name"].split(" "))
    s = t.get("singular") or (p[:-1] if p.endswith("s") else p)
    a = ("An " if s[:1].lower() in ("a", "e", "i", "o", "u") else "A ") + s
    said = dict.fromkeys(SECTIONS_BEFORE_BODY + SECTIONS_AFTER_BODY)
    r, f = t["ranks"], t["fighting-rank"]
    if r is not None:
        said["ranks"] = (
            "A unit of %s is required to be %s or more models wide in order to have a"
            " complete rank." % (p, word(r))
            + ("" if f == 5 else " In addition, their fighting rank is %s model%s rather"
               " than five." % (word(f), "" if f == 1 else "s")))
    sa = t["supporting-attacks"]
    if isinstance(sa, dict):
        said["supporting-attacks"] = (
            "%s model can make %s from the rider." % (a, attacks(sa["rider"]))
            + (" Mounts are not allowed to make supporting attacks." if sa["mount"] == 0
               else " Mounts may make up to %s." % attacks(sa["mount"]))
            + " %s without a split profile can make up to %s."
            % (p, attacks(sa["without-split-profile"])))
    elif sa == 0:
        said["supporting-attacks"] = "%s cannot make supporting attacks." % p
    elif sa is not None:
        said["supporting-attacks"] = "%s model may make up to %s." % (a, attacks(sa))
    if t["special-rules"]:
        said["special-rules"] = "%s are subject to the following special rules:" % p
    us = t["unit-strength"]
    if isinstance(us, dict):
        if "value" in us:
            base = "of %d" % us["value"]
        elif "per-wound" in us:
            k = us["per-wound"]
            base = ("equal to their starting number of Wounds" if k == 1
                    else "of double their original starting number of Wounds" if k == 2
                    else "of %d times their starting number of Wounds" % k)
        else:
            k = us["per-crew"]
            base = ("equal to their current number of crew" if k == 1
                    else "of %d times their current number of crew" % k)
        said["unit-strength"] = (
            "%s have a Unit Strength %s" % (p, base)
            + (" (unless specified) and add the number of additional crew and/or mounts"
               " purchased to their Unit Strength." if us.get("plus-crew") else ".")
            + (" Ridden %s add the number of riders to their Unit Strength." % p
               if us.get("plus-riders") else ""))
    else:
        said["unit-strength"] = "%s have a Unit Strength of %d." % (p, us)
    los = t["line-of-sight"]
    said["line-of-sight"] = (
        "%s have a Line of Sight value of %d." % (p, los) if not isinstance(los, dict)
        else "%s have a Line of Sight value of %d. Ridden %s have a Line of Sight value of %d."
        % (p, los["value"], p, los["ridden"]))
    return said


def load_troop_types(data):
    """Troop types: prose, figures, the rules each GRANTS, and the rider/mount
    transfer list.

    The types live in core-rules.json under `troop-types`, passed here as
    `data`, each a `name`, its figures as values, from which the template
    writes the page's stock sentences, and its blocks. Two lists live in this
    chapter and they mean opposite things. A type's
    `special-rules`, printed under "X are subject to the following special
    rules:", is a GRANT. A `whole-model` block, under Cavalry's "if either the
    rider or the mount has one of the following ... then the whole model has
    it", is a TRANSFER list -- those rules are not granted to anybody, they
    merely cross the rider/mount boundary. Conflating the two put Fear on
    Infantry in the first draft. The body is the type's text in printed order
    - `intro`, each valued section's stock sentence and its `notes`, with the
    `body` prose after SPECIAL RULES - its blocks read as `load_rules` reads
    them, less the `head`s, and the sentences written by `troop_sentences`.
    `line` is the line of the type's `name` key in the file, which the node
    cites as its source.
    """
    types, transfers = [], []
    for t in data["types"]:
        notes, said = t.get("notes", {}), troop_sentences(t)

        def sections(keys):
            return [b for k in keys for b in ([said[k]] if said[k] else []) + notes.get(k, [])]

        blocks = (t["intro"] + sections(SECTIONS_BEFORE_BODY) + t.get("body", [])
                  + sections(SECTIONS_AFTER_BODY))
        cur = {"name": t["name"], "line": t.lines["name"], "body": [],
               "grants": list(t["special-rules"]), "figures": {k: t[k] for k in FIGURES}}
        for b in blocks:
            if isinstance(b, (str, list)):
                cur["body"].append(para(b))
            elif "whole-model" in b:
                transfers.extend(b["whole-model"])
            elif "note" in b:
                cur["body"].append(b["note"])
            elif "chart" in b:
                cur["body"].extend(" | ".join(" ".join(c.split()) for c in row)
                                   for row in b["chart"])
            elif "list" in b:
                cur["body"].extend("- " + para(it) for it in b["list"])
        types.append(cur)
    return types, transfers


def figures_line(f):
    """A troop type's figures as one line; a null is "none", a dict its compact JSON."""
    def v(x):
        return ("none" if x is None else json.dumps(x, separators=(", ", ": "))
                if isinstance(x, dict) else str(x))
    ranks = ("ranks none" if f["ranks"] is None else "ranks %s wide, fighting rank %s"
             % (f["ranks"], f["fighting-rank"]))
    return ("**Figures:** %s · supporting attacks %s · "
            "Unit Strength %s · Line of Sight %s · split profile %s"
            % (ranks, v(f["supporting-attacks"]),
               v(f["unit-strength"]), v(f["line-of-sight"]),
               {True: "yes", False: "no", "ridden": "when ridden"}[f["split-profile"]]))


def one_line(body, limit=240):
    if not body:
        return "(no prose)"
    first = re.sub(r"\s+", " ", body[0])
    return first if len(first) <= limit else first[:limit - 3].rsplit(" ", 1)[0] + "..."


def read_traps(path):
    if not os.path.exists(path):
        return ""
    m = TRAPS_RE.search(open(path, encoding="utf-8").read())
    if not m:
        return ""
    t = m.group(1).strip()
    return "" if t.startswith("_None recorded") else t


def write_node(out, fname, front, header, body_lines, fields, dry):
    path = os.path.join(out, fname)
    traps = read_traps(path)
    doc = ["---"] + front + ["---", "", header, ""]
    doc += body_lines + [""]
    doc += fields
    doc += ["## Traps", "", traps if traps else PLACEHOLDER, ""]
    if not dry:
        open(path, "w", encoding="utf-8", newline="").write("\n".join(doc))
    return bool(traps)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()

    check_rulebook(RULEBOOK)
    core = load_core_rules(CORE_RULES)
    rules = load_rules(core["special-rules"])
    types, transfers = load_troop_types(core["troop-types"])
    names = {r["name"] for r in rules}

    def base_of(s):
        return re.sub(r"\s*\(.*", "", s).replace("\\", "").strip().upper()

    granted_by = {}
    for t in types:
        for g in t["grants"]:
            if base_of(g) in names:
                granted_by.setdefault(base_of(g), []).append(t["name"].title())

    # Sub-rules are linkable targets too: the Cavalry transfer list names
    # "Berserk Rage (see Frenzy)", which lives under Frenzy rather than having
    # a heading of its own.
    sub_index = {s["name"].upper(): "rule_%s__%s" % (slug(r["name"]), slug(s["name"]))
                 for r in rules for s in r["subs"]}

    def link_for(raw):
        b = base_of(raw)
        if b in names:
            return "[[rule_%s]]" % slug(b)
        if b in sub_index:
            return "[[%s]]" % sub_index[b]
        return raw

    transfer_set = {base_of(t) for t in transfers}
    unmatched = transfer_set - names - set(sub_index)
    if unmatched:
        print("note: transfer entries with no rule node: %s"
              % ", ".join(sorted(unmatched)), file=sys.stderr)

    if not a.dry:
        os.makedirs(a.out, exist_ok=True)

    kept = 0
    counts = {"rule": 0, "sub": 0, "troop": 0}

    def edges(text, exclude):
        refs = sorted({n for n in names if n != exclude
                       and re.search(r"\b%s\b" % re.escape(n.title()), text, re.I)})
        return ("**Names these rules:** "
                + " · ".join("[[rule_%s]]" % slug(n) for n in refs)) if refs else None

    for r in rules:
        text = " ".join(r["body"] + [b for s in r["subs"] for b in s["body"]])
        title = r["name"].title()
        body = list(r["body"])
        for s in r["subs"]:
            body += ["", "### %s" % s["name"], ""] + s["body"]

        fields = []
        if granted_by.get(r["name"]):
            fields += ["**Issued by troop type:** "
                       + ", ".join("[[troop_%s]]" % slug(t)
                                   for t in sorted(set(granted_by[r["name"]]))), ""]
        fields += ["**Rider and mount:** " + (
            "transfers — if either the rider or the mount has this, the whole "
            "model has it."
            if r["name"] in transfer_set else
            "does **not** transfer — on a Cavalry, Monstrous Cavalry or Ridden "
            "Monster model this applies to the **rider only**, unless the entry "
            "names the mount."), ""]
        if r["subs"]:
            fields += ["**Sub-rules:** " + " · ".join(
                "[[rule_%s__%s]]" % (slug(r["name"]), slug(s["name"]))
                for s in r["subs"]), ""]
        e = edges(text, r["name"])
        if e:
            fields += [e, ""]

        kept += write_node(
            a.out, "rule_%s.md" % slug(r["name"]),
            ["name: rule_%s" % slug(r["name"]),
             "description: %s — %s" % (title, one_line(r["body"] or
                                                       (r["subs"][0]["body"] if r["subs"] else []))),
             "type: reference"],
            "> **Bucket:** `references/wap-typst/rules/` · **Hub:** "
            "[[wap_rules_gotchas]] · **Source:** `src/core-rules.json:%d` — "
            "generated, do not hand-edit above the Traps heading.\n\n# %s"
            % (r["line"], title),
            body, fields, a.dry)
        counts["rule"] += 1

        for s in r["subs"]:
            sname = "rule_%s__%s" % (slug(r["name"]), slug(s["name"]))
            se = edges(" ".join(s["body"]), r["name"])
            sf = ["**Part of:** [[rule_%s]] (%s)" % (slug(r["name"]), title), ""]
            if se:
                sf += [se, ""]
            kept += write_node(
                a.out, "%s.md" % sname,
                ["name: %s" % sname,
                 "description: %s (part of %s) — %s"
                 % (s["name"], title, one_line(s["body"])),
                 "type: reference"],
                "> **Bucket:** `references/wap-typst/rules/` · **Hub:** "
                "[[wap_rules_gotchas]] · **Source:** `src/core-rules.json:%d` — "
                "generated, do not hand-edit above the Traps heading.\n\n# %s"
                % (s["line"], s["name"]),
                s["body"], sf, a.dry)
            counts["sub"] += 1

    for t in types:
        title = t["name"].title()
        fields = [figures_line(t["figures"]), ""]
        if t["grants"]:
            fields += ["**Issues these rules to every model of this type:** "
                       + " · ".join(link_for(g) for g in t["grants"]), ""]
        # War Machines split machine and crew, and their text applies their rules to both.
        if t["figures"]["split-profile"] in (True, "ridden") and t["name"] != "WAR MACHINES":
            fields += ["**Split profile:** a listed special rule applies to the "
                       "**rider only** unless it names the mount, or unless it "
                       "is one of the fourteen that transfer: "
                       + " · ".join(link_for(x) for x in transfers) + ".", ""]
        kept += write_node(
            a.out, "troop_%s.md" % slug(t["name"]),
            ["name: troop_%s" % slug(t["name"]),
             "description: Troop type %s — %s" % (title, one_line(t["body"])),
             "type: reference"],
            "> **Bucket:** `references/wap-typst/rules/` · **Hub:** "
            "[[wap_rules_gotchas]] · **Source:** `src/core-rules.json:%d` — "
            "generated, do not hand-edit above the Traps heading.\n\n"
            "# Troop type: %s" % (t["line"], title),
            t["body"], fields, a.dry)
        counts["troop"] += 1

    print("rules %d · sub-rules %d · troop types %d  (total %d nodes)"
          % (counts["rule"], counts["sub"], counts["troop"], sum(counts.values())))
    print("hand-written Traps preserved: %d" % kept)


if __name__ == "__main__":
    main()
