// Typesetting for a Warhammer Armies Revamped army book.
//
// Everything the generator emits arrives as Typst *strings*, never markup, so
// no source text can be reinterpreted as syntax. That is why the run helpers
// below take dictionaries rather than content blocks.

#let ink = rgb(38, 28, 18)
#let muted = rgb(104, 88, 66)
#let hair = rgb(126, 108, 84)
#let tint = rgb(126, 108, 84, 42)
#let stripe = rgb(255, 255, 255, 26)

#let body-font = "Libertinus Serif"

// --- inline text ------------------------------------------------------------

#let runs(rs) = rs.map(r => {
  if r.emph == "bold" { strong(r.text) } else if r.emph == "italic" {
    emph(r.text)
  } else if r.emph == "label" {
    // A rule or item name set as a run-in heading in the display face.
    text(weight: "bold", tracking: 0.04em, r.text)
  } else { r.text }
}).join()

// A rule or item name set as a run-in heading in the display face, inline in
// running text. The twin of the `label` run kind for hand-written books.
#let runin(body) = text(weight: "bold", tracking: 0.04em, body)

// A named entry with its points cost set flush right — magic items, upgrades,
// spells. The cost is optional; several entries carry only a name.
// `sticky` keeps the name with the rules text that follows, so a heading is
// never stranded at the foot of a column.
// `above` is a parameter because the callers want different gaps before the
// name and share this function: a magic item its RECORD_GAP, a subtitle under
// a unit's name the 0.9em that keeps it close to that name. The default is
// the gap before a run-in head in prose - the rulebook's four hundred, the
// army books' special-rules chapters - which opens a subsection and needs to
// stand further from the paragraph above it than that paragraph stands from
// its own predecessor. At 0.9em it stood nearer, and a new head read as the
// tail of the text before it.
#let RUNIN_GAP = 1.4em

#let namecost(name, cost, above: RUNIN_GAP) = block(above: above, below: 0.2em, sticky: true, {
  // The head as data, for a reader that walks the chapter it opens: an army
  // special rule is this name and everything under it to the next head, and a
  // `typst query` on <meta> reads the chapters that way. Invisible on the page.
  [#metadata((kind: "head", name: name, cost: cost))<meta>]
  // Justification would stretch a two-word name across the whole column, so it
  // is switched off here and the name column sized to its content.
  set par(justify: false)
  grid(
    // The name takes the slack and wraps; the cost stays intact on one line.
    columns: (1fr, auto),
    align: (left + bottom, right + bottom),
    column-gutter: 0.6em,
    text(weight: "bold", size: 10.5pt, tracking: 0.04em, hyphenate: false)[
      #upper(name)
    ],
    if cost != "" { text(size: 10.5pt, style: "italic", cost) } else { none },
  )
})

#let para(rs, style: "body") = {
  if style == "italic" {
    // Flavour text: inset from the rules body, and at its size.
    block(
      above: 0.9em, below: 0.9em,
      inset: (left: 1.1em, right: 1.1em),
      text(size: 10pt, runs(rs)),
    )
  } else {
    block(runs(rs))
  }
}

// No block wrapper of its own: the spacing lives in a `show list` rule in
// `book()` instead, so a hand-written `- item` and a generated one sit
// identically. The rule is set on the list element rather than wrapping it, so
// a nested list does not gain a second helping.
#let items(its) = list(
  ..its.map(it => {
    runs(it.runs)
    if it.sub.len() > 0 { list(..it.sub.map(s => runs(s))) }
  }),
)

// --- option lists -----------------------------------------------------------

// An option line: description left, cost flush right, dotted leader between, as
// the source sets them. Extraction can only run the two together as one
// sentence ("May take a shield +5 points"), which loses the cost as a value.
//
// Built as a grid rather than one paragraph, for the same reason `namecost` is.
// `box(width: 1fr)` swells to take the slack on the line, which is what pushes
// the cost right and lets `repeat` tile the dots into it - but in a single
// paragraph a cost that does not fit the last line wraps onto its own, flush
// left, with the leader left as a stub. Giving the cost its own column keeps it
// bottom-right of the description however many lines that runs to. It reserves
// its width on every line, so a long description wraps a line earlier; a price
// stranded on the wrong side of the column is the worse of the two.
#let _dotline(desc, cost) = {
  set par(justify: false)
  grid(
    columns: (1fr, auto),
    align: (left + bottom, right + bottom),
    column-gutter: 0.6em,
    [#desc#box(width: 1fr, inset: (x: 2pt), repeat([.], gap: 2.6pt))],
    cost,
  )
}

// `opt` and `optgroup` render nothing - they return tagged dictionaries that
// `options` renders. The indirection is Typst's: a bullet list has to be built
// in one `list(..)` call, so the items cannot each emit their own markup.
#let opt(desc, cost) = (kind: "opt", desc: desc, cost: cost)

// A group is an option that carries its own sub-options, conditional on it -
// "may upgrade one model to a Standard Bearer" and then what that bearer may
// carry. `cost` is optional: several groups are only a heading for the lines
// beneath and have no price of their own.
#let optgroup(head, cost: none, ..subs) = {
  let subs = subs.pos()
  assert(subs.len() > 0, message: "optgroup: no sub-options")
  for s in subs {
    assert(type(s) == dictionary and s.at("kind", default: none) == "opt",
      message: "optgroup: sub-options must each be opt(..)")
  }
  (kind: "group", head: head, cost: cost, subs: subs)
}

#let options(..items) = {
  let items = items.pos()
  assert(items.len() > 0, message: "options: no options")
  for it in items {
    assert(type(it) == dictionary and it.at("kind", default: none) in ("opt", "group"),
      message: "options: every item must be opt(..) or optgroup(..)")
  }
  list(..items.map(it => if it.kind == "opt" {
    _dotline(it.desc, it.cost)
  } else {
    [#if it.cost != none { _dotline(it.head, it.cost) } else { it.head }
     #list(marker: text(fill: hair)[--],
       ..it.subs.map(s => _dotline(s.desc, s.cost)))]
  }))
}

// The indented italic note that sits beneath a profile. The twin of
// `para(.., style: "italic")` for hand-written books, which pass content rather
// than runs.
#let note(body) = block(
  above: 0.9em, below: 0.9em,
  inset: (left: 1.1em, right: 1.1em),
  text(size: 10pt, body),
)

// --- entries ----------------------------------------------------------------

// Each entry — a unit, a character — opens its own page, so nothing straddles
// the space left over by whatever preceded it. `weak` keeps the break from
// firing when the page is already fresh, and `first` suppresses it so an entry
// can share its chapter-title page - or, for a magic-item section, so the
// section can place its own break, which it does by whether it fits.
#let entry(name, first: false) = {
  if not first { pagebreak(weak: true) }
  [#metadata((kind: "entry", name: name))<meta>]
  heading(level: 2, name)
}

// An entry that is nothing but a stat line and a few fields — a character mount,
// say — would leave a page of its own almost entirely empty, so these share one.
// `breakable: false` is what keeps the promise: the entry moves to the next page
// whole rather than straddling the boundary.
#let compact-entry(name, body) = block(
  breakable: false, above: 1.4em, below: 0.5em,
  {
    [#metadata((kind: "entry", name: name))<meta>]
    heading(level: 2, name)
    body
  },
)

// --- magic items ------------------------------------------------------------

// A magic item is one call: name, cost, qualifiers, rules text - the order
// every item in the corpus is written in. Passed as arguments, the qualifiers
// are checked, ordered and punctuated here, instead of being typed by hand into
// several hundred paragraphs and left free to differ.

// `type` and `columns` are parameter names below, and inside those scopes they
// shadow Typst's own. Bound here so the code can still reach both.
#let _typeof = type
#let _columns = columns

// The six categories, from the rulebook's Balance of Power: a model may carry
// one item from each.
#let MAGIC_ITEM_KINDS = ("weapon", "armour", "talisman", "arcane",
                         "enchanted", "standard")

#let _assert-kind(kind, where) = assert(kind in MAGIC_ITEM_KINDS,
  message: where + ": kind must be one of " + MAGIC_ITEM_KINDS.join(", ")
    + ", not " + repr(kind))

// What an item of each category may declare itself to be: the mundane equipment
// a weapon or armour stands in for, spelled as the Weapons & Armour chapter
// spells it, or one of the three arcane categories. The other three categories
// have no type at all, and the empty tuple is how that is said - `type:` on a
// talisman is an error rather than a silent no-op.
//
// Per category, what the rulebook arms everybody with and then the equipment
// particular armies bring. One spelling per piece, the one they are all read
// as, since the books write several of them more than one way.
//
// Rules about an item - "Requires two hands" - are not equipment it is, and
// stay in the rules text. An unlisted phrase is prose, not an error.
#let MAGIC_ITEM_TYPES = (
  weapon: (
    // Close combat, from the rulebook.
    "Hand weapon", "Additional hand weapon", "Two hand weapons", "Polearm",
    "Great weapon", "Flail", "Spear", "Pike", "Lance", "Light lance",
    "Heavy lance",
    // Missile, from the rulebook.
    "Shortbow", "Longbow", "Greatbow", "Bow", "Crossbow", "Handgun", "Sling",
    "Javelins", "Blowpipe", "Pistol", "Blunderbuss", "Throwing weapons",
    "Throwing axes",
    // What particular armies carry.
    "Light lance/spear", "Light lance/spear/javelins", "Spear/light lance",
    "Spear/javelin", "Two hand weapons & tail weapon", "Elven longbow",
    "Elven shortbow", "Repeater crossbow", "Deathrain crossbow",
    "Hochland long rifle", "Brace of pistols", "Brace of Ogre Pistols",
    "Cavalry hammer", "Katana", "Oriental longsword", "Celestial Blade",
    "Fireglaive", "Sunstaff", "Sun Gauntlet",
  ),
  armour: (
    "Light armour", "Medium armour", "Heavy armour", "Shield", "Buckler",
    "Barding",
    "Gut-plate", "Ironfist", "Sea Dragon Cloak",
  ),
  arcane: ("Staff", "Charm", "Relic"),
  talisman: (),
  enchanted: (),
  standard: (),
)

// A magic weapon that names no type is a hand weapon - the rulebook says so,
// and the books accordingly leave it unsaid. Left off the page too, but
// resolved into the metadata, so a reader asking what a weapon is gets an
// answer.
#let MAGIC_WEAPON_DEFAULT_TYPE = "Hand weapon"

// A bound spell is an item that casts. Where the spell is not one from a Lore,
// the item carries its own level and casting value, which the corpus writes six
// ways. Passed as values there is one way, and the numbers can be asked for
// rather than read out of a sentence:
//
//   bound: true                     Bound Spell.
//   bound: (level: 2, cast: "7+")   Bound Spell (Level 2, cast on 7+).
//   bound: (power: 4)               Bound Spell (Power Level 4).
//
// `cast` is a string because a casting value is written "7+", not 7.
#let _bound-phrase(bound, where) = {
  if bound == none or bound == false {
    none
  } else if bound == true {
    "Bound Spell"
  } else if _typeof(bound) == dictionary {
    let unknown = bound.keys().filter(k => k not in ("level", "cast", "power"))
    assert(unknown.len() == 0, message: where + ": bound: has no key "
      + unknown.join(", ") + "; expected level, cast or power")
    if "power" in bound {
      assert("level" not in bound and "cast" not in bound, message: where
        + ": bound: a spell has a power level, or a level and a casting value,"
        + " not both")
      "Bound Spell (Power Level " + str(bound.power) + ")"
    } else {
      // Neither number is any use without the other: a level cannot be cast,
      // and a casting value cannot say how many dice may be thrown at it.
      assert("level" in bound and "cast" in bound, message: where
        + ": bound: give level and cast together, or power on its own")
      // Bound to locals first: an expression ends at the line break, so a
      // continuation line cannot carry the rest of the sum.
      let level = str(bound.level)
      let cast = str(bound.cast)
      "Bound Spell (Level " + level + ", cast on " + cast + ")"
    }
  } else {
    assert(false, message: where + ": bound: must be true, (level: .., cast: ..)"
      + " or (power: ..), not " + repr(bound))
  }
}

// The gap before a record's name, wider than the 0.9em a `namecost` takes
// elsewhere: a section is sixty short records rather than continuous prose, and
// at the paragraph gap one record's rules read as running into the next one's
// name. Shared by magic items and spells - they are the same kind of material,
// and a lore set to a hair less air than a magic-item section would be a
// difference a reader could see and no one had decided. Set here so it is those
// records that get the air, not every run-in name in the corpus.
#let RECORD_GAP = 1.2em

// `cost` is a number, not "45 points". The unit is the same for every item in
// every book, so writing it out at each of them only creates somewhere for
// "15 Points" to differ from its five hundred neighbours - which, in the source
// this book was imported from, it does.
#let magic-item(name, cost, body,
                kind: none, type: none, only: none,
                bound: none, one-use: false, common: false) = {
  let where = "magic-item " + name
  _assert-kind(kind, where)
  assert(_typeof(cost) == int and cost > 0,
    message: where + ": cost is a number of points, not " + repr(cost))

  // One type, or several worn at once - "Heavy armour and shield".
  let vocab = MAGIC_ITEM_TYPES.at(kind)
  let given = if type == none {
    ()
  } else if _typeof(type) == str {
    (type,)
  } else {
    type
  }
  for t in given {
    assert(t in vocab, message: where + ": " + repr(t) + " is not a " + kind
      + " type" + if vocab.len() == 0 { " - " + kind + " items have none" }
                  else { "; expected one of " + vocab.join(", ") })
  }
  // The vocabulary holds each piece under the one name it is printed by, so the
  // tail is lowered as it is joined - which is how the source sets the pair.
  let typed = if given.len() > 0 {
    given.enumerate().map(((i, t)) => if i == 0 { t } else { lower(t) })
      .join(" and ")
  }

  // Who may carry it, what it is, how it may be used, then what it does - the
  // order every item in the corpus is written in. Each qualifier is a sentence,
  // and the full stops are supplied here, so an item cannot be missing one.
  let qualifiers = (
    if only != none { only + " only" },
    typed,
    _bound-phrase(bound, where),
    if one-use { "One use only" },
  ).filter(q => q != none).map(q => q + ". ")

  [#metadata((
    kind: "magic-item", category: kind, name: name, cost: cost,
    // The resolved type, not the written one: a weapon that named none is a
    // hand weapon.
    type: if typed != none { typed }
      else if kind == "weapon" { MAGIC_WEAPON_DEFAULT_TYPE },
    only: only, bound: bound, one-use: one-use, common: common,
    // The rules text as well, so a reader gets the whole item and not its
    // head alone.
    body: body,
  ))<meta>]
  // The asterisk marks a *common* item - one that may be taken more than once -
  // so it is carried by a flag rather than typed into the name, where it reads
  // as spelling and can be lost to one.
  namecost(name + if common { "*" } else { "" }, str(cost) + " points",
    above: RECORD_GAP)
  // Not wrapped in a block: the qualifiers open the item's first paragraph, as
  // they do on the printed page, rather than standing off as a line of their
  // own.
  [#qualifiers.join()#body]
}

// The six, named, so a book states the category by the function it calls and
// cannot state it as a value that is not one of them.
#let magic-weapon = magic-item.with(kind: "weapon")
#let magic-armour = magic-item.with(kind: "armour")
#let talisman = magic-item.with(kind: "talisman")
#let arcane-item = magic-item.with(kind: "arcane")
#let enchanted-item = magic-item.with(kind: "enchanted")
#let magic-standard = magic-item.with(kind: "standard")

// --- magic items: the chapter they sit in -----------------------------------

// What each category's section is titled. The corpus already agrees - 54 of the
// books title their weapon section MAGIC WEAPONS - so the agreement is written
// down once here rather than retyped in every book. `name:` is for the two that
// genuinely differ: the Dwarfs call their talismans TALISMANIC RUNES.
//
// Set in capitals rather than left to the display face, which uppercases every
// heading anyway. The face is not the only reader: a contents page takes the
// heading's text and not the show rule's rendering of it, so title case here
// would set six odd lines in a page whose every other line is capitals.
#let MAGIC_ITEM_SECTIONS = (
  weapon: "MAGIC WEAPONS",
  armour: "MAGIC ARMOUR",
  talisman: "TALISMANS",
  arcane: "ARCANE ITEMS",
  enchanted: "ENCHANTED ITEMS",
  standard: "MAGIC STANDARDS",
)

// The chapter's head: its title and the standing paragraph that introduces it.
// Header only, like `entry` and `namecost` - the sections flow after it.
//
// The intro is set `strong` because that is what the source sets it in; set
// here, though, so it is one edit from being something else in every book at
// once, instead of forty-five paragraphs whose emphasis was typed by hand.
#let magic-item-chapter(title: "MAGIC ITEMS", intro: none) = {
  heading(level: 1, title)
  // Not wrapped in a block: a block takes `block.spacing` where a paragraph
  // takes `par.spacing`, and this is a paragraph.
  if intro != none { strong(intro) }
}

// The page's vertical margins, named so `balanced-columns` can work out how
// much of the page is left below the point it is placed at. `book` sets the
// page from these; keeping them here is what keeps the two from disagreeing.
#let PAGE_MARGIN = (top: 2.2cm, bottom: 1.9cm)

// The gap between two columns of items, and the width each column gets of the
// measure. Typst's own default is 4% of the width; it is a named number here
// because `balanced-columns` has to measure its items at the column's width
// before it sets them, and a width guessed at would be a width measured wrong.
#let COLUMN_GUTTER = 4%

// Two columns that come out level, as the printed books set them.
//
// `columns` fills its first column to the foot of the page before it starts the
// second, so a section that is not a full page long stands as one tall column
// beside an empty one, and a section that is two and a half pages long ends the
// same way. The reference conversions fix this by hand, with a `#colbreak()`
// judged by eye at the midpoint of every section; this does the same thing
// without the hand.
//
// The body is cut into records at its paragraph breaks - a magic item is its
// name and its rules with no break between, and the blank line in the source
// between one item and the next is the seam. A record that ends in a sticky
// block is a name written with a blank line before its rules, which several
// books do; `sticky` keeps the two together on the page, so they are one
// record here too. Each record is measured at the column's width, and so is
// each neighbouring pair, which gives the gap the page will actually set
// between them: a paragraph's spacing after prose, a name's own `above` after
// a name, and not one figure assumed for both. The flow through the columns is
// then played out on paper: a record that does not fit runs on into the next
// column at the line it reached, or moves whole if less than three lines of
// it would have stayed behind, which is about what `sticky` and the orphan
// rule do to it. Columns come in pairs, so the pair the last record lands in
// is the section's last page; the records on that page are split where their
// heights halve, and the column break goes there. Pages before it are full,
// and full needs no help.
//
// It is a model of the layout, not the layout, so the two columns are level
// to within a record - which is what a break judged by eye is, too.
//
// With `whole`, a record is a subsection instead: a head - a sticky block or
// a heading - and every paragraph, table and note under it to the next head.
// The army books' special-rules chapters are set this way, so a rule is one
// record whatever the number of its paragraphs; cut at paragraph breaks, a
// two-paragraph rule was two records, and the second could open a column on
// its own with its name and first paragraph at the foot of the one before.
// Whatever stands before the first head - the chapter's intro - is left as
// the paragraphs it is.
//
// Three helpers do the above, so a section can be balanced for a page it is
// not yet on: the records cut from the body, the flow played out through
// them, and the columns set from the flow.
#let _is-head(k) = k.func() == heading or (k.func() == block
  and k.fields().at("sticky", default: false))

// The gap a head opens with, carried out to the block it is kept in: spacing
// at the start of a container collapses, so left inside it the head would sit
// on the paragraph before it at no gap at all. A sticky block names its own;
// a heading's is the one its show rule sets.
#let _head-above(k) = {
  // A markup heading knows its depth, not yet its level - that is resolved
  // later against the offset - so the depth stands for it here.
  let level = k.fields().at("level", default: k.fields().at("depth", default: 1))
  if k.func() != heading { k.fields().at("above", default: RUNIN_GAP) }
  else if level == 2 { 1.9em } else { 1.6em }
}

#let _records(body, whole: false) = {
  let records = ()
  let current = ()
  let kids = if body.has("children") { body.children } else { (body,) }
  for kid in kids {
    if kid.func() == parbreak {
      if current.len() > 0 { records.push(current.join()); current = () }
    } else {
      // Spaces included: a section written as running markup rather than as
      // item calls has its words as children here, and the spaces between them
      // are part of the record.
      current.push(kid)
    }
  }
  if current.len() > 0 { records.push(current.join()) }

  // Glue a record that ends in a sticky block to the one after it.
  let space = [ ].func()
  let ends-sticky(r) = {
    let kids = (if r.has("children") { r.children } else { (r,) })
      .filter(k => k.func() != space)
    (kids.len() > 0 and kids.last().func() == block
      and kids.last().fields().at("sticky", default: false))
  }
  let glued = ()
  let pending = none
  for r in records {
    let r = if pending == none { r } else { pending + parbreak() + r }
    if ends-sticky(r) { pending = r } else { glued.push(r); pending = none }
  }
  if pending != none { glued.push(pending) }
  if not whole { return glued }

  // A head opens a subsection, and a record that follows one joins it.
  let starts-head(r) = {
    let kids = (if r.has("children") { r.children } else { (r,) })
      .filter(k => k.func() != space)
    kids.len() > 0 and _is-head(kids.first())
  }
  let grouped = ()
  let current = none
  for r in glued {
    if starts-head(r) {
      if current != none { grouped.push(current) }
      current = r
    } else if current != none {
      current = current + parbreak() + r
    } else {
      grouped.push(r)
    }
  }
  if current != none { grouped.push(current) }
  grouped
}

// A subsection record kept whole: set as an unbreakable block, it moves to
// the top of the next column rather than leaving its head and first lines at
// the foot of one and the rest at the top of the next. Only one that fits a
// column, though - an unbreakable block taller than its column overflows the
// page and loses its tail - so a longer one is left to break where the column
// ends, as prose does. `_flow` reads the block back and plays it out as
// moving whole, so the model and the page agree.
#let _kept(r, width, column) = {
  let kids = (if r.has("children") { r.children } else { (r,) })
    .filter(k => k.func() != [ ].func())
  if kids.len() == 0 or not _is-head(kids.first()) { return r }
  if measure(block(width: width, r)).height > column { return r }
  // `below` is what a paragraph brings, so the gap to whatever follows is the
  // one the last paragraph would have set.
  block(breakable: false, width: 100%, above: _head-above(kids.first()),
    below: 1em, r)
}
#let _is-kept(r) = (r.func() == block
  and not r.fields().at("breakable", default: true))

// The flow of the records through columns `width` wide, played out on paper:
// the first pair of columns is `first-column` tall, every pair after it
// `page-column`. Returns the heights and gaps it measured and, for each
// record, the column it starts in; `carried` is what a split record brings
// into each column it runs on into, and `column` is the last one used.
// Needs a context, for `measure` and `text.size`.
#let _flow(records, width, first-column, page-column) = {
  // Three lines of body text: less than that left behind, and the record
  // moves whole.
  let min-keep = 3 * (text.size * (1 + 0.62)).to-absolute()
  let heights = records.map(r => measure(block(width: width, r)).height)
  // `gaps.at(i)` is the space the page sets between record i - 1 and record
  // i: the pair measured together, less the two on their own.
  let gaps = (0pt,) + range(1, records.len()).map(i => calc.max(0pt,
    measure(block(width: width,
      records.at(i - 1) + parbreak() + records.at(i))).height
    - heights.at(i - 1) - heights.at(i)))

  // `starts` is the column each record starts in; a record that ran on from
  // the column before carries `carry` of its height into this one, which
  // counts toward this page's total.
  let column = 0
  let y = 0pt
  let starts = ()
  let carried = ()  // height carried into each column by a split record
  let column-height(c) = if c < 2 { first-column } else { page-column }
  for (i, h) in heights.enumerate() {
    let lead = if y > 0pt { gaps.at(i) } else { 0pt }
    let room = column-height(column) - y - lead
    if h <= room {
      starts.push(column)
      y += lead + h
    } else if room >= min-keep and not _is-kept(records.at(i)) {
      // Runs on: as much as fits stays, the rest opens the next column.
      starts.push(column)
      let rest = h - room
      while rest > column-height(column + 1) {
        column += 1
        carried.push((column, column-height(column)))
        rest -= column-height(column)
      }
      column += 1
      carried.push((column, rest))
      y = rest
    } else {
      column += 1
      starts.push(column)
      y = h
    }
  }
  (heights: heights, gaps: gaps, starts: starts, carried: carried,
   column: column)
}

// The records set in two level columns, the first pair `first-column` tall
// and every pair after it `page-column`: the flow played out through `_flow`,
// and a column break placed where the last page's records halve.
#let _balance(records, width, first-column, page-column) = {
  let flow = _flow(records, width, first-column, page-column)
  let (heights, gaps, starts, carried, column) = flow
  let column-height(c) = if c < 2 { first-column } else { page-column }

  // The last pair of columns is the last page. What it holds is every record
  // starting there plus whatever ran on into its first column; split that
  // where the heights halve.
  let last-page = calc.floor(column / 2) * 2
  let on-page = range(records.len()).filter(i => starts.at(i) >= last-page)
  let carried-in = carried.filter(((c, _)) => c == last-page)
    .map(((_, h)) => h).sum(default: 0pt)
  // A gap precedes every record on the page but one that opens the column.
  let lead(k, i) = if k > 0 or carried-in > 0pt { gaps.at(i) } else { 0pt }
  let total = carried-in + on-page.enumerate()
    .map(((k, i)) => lead(k, i) + heights.at(i)).sum(default: 0pt)
  let break-at = none
  if on-page.len() > 1 {
    let acc = carried-in
    let best = none
    let room-a = column-height(last-page)
    let room-b = column-height(last-page + 1)
    for (k, i) in on-page.enumerate() {
      // The gap before record i is set only if i follows something in the
      // same column; at a seam it is dropped, so it counts toward neither
      // half's room, but it is part of the total the halfway line is
      // measured against.
      let before = acc
      acc += lead(k, i)
      // The break before record i leaves `acc` in the first column and the
      // rest in the second; take the seam nearest the halfway line. Only a
      // seam both halves fit at, though. On a page the records fill to the
      // foot, the seam nearest halfway can lie past what the first column
      // holds: the record before it runs on into the second column of its
      // own accord, and a break placed after that run-on opens a third
      // column, which is a new page with a page's worth of records left
      // behind it. Where no seam fits, the flow is left to break itself,
      // which on a full page it does level anyway.
      let off = calc.abs(acc - total / 2)
      let fits = before <= room-a and total - acc <= room-b
      if fits and (best == none or off < best) { best = off; break-at = i }
      acc += heights.at(i)
    }
    // A break before the first record on the page would empty the column.
    if break-at == on-page.first() { break-at = none }
  }

  let laid = ()
  for (i, r) in records.enumerate() {
    if i == break-at { laid.push(colbreak()) }
    laid.push(r)
    if i + 1 < records.len() { laid.push(parbreak()) }
  }
  _columns(2, gutter: COLUMN_GUTTER, laid.join())
}

// The measure between the margins, and the width of one of two columns set
// across it: what `layout` would report, worked out from the page instead
// for the places that have no `layout` to ask.
#let _measure-width() = (
  page.width - page.margin.left.length - page.margin.right.length
)
#let _column-width(measure) = (measure - COLUMN_GUTTER * measure) / 2

// `whole: true` keeps each subsection - a head and the paragraphs under it -
// on one column, as `two-columns` keeps a short one in prose: see `_records`
// and `_kept`. The army books' special-rules chapters set it; a magic-item
// section or a lore does not, and its records run on as they did.
#let balanced-columns(body, whole: false) = {
  // The body as data, before it is cut and set: the army books' special-rules
  // chapters have no record form, so this is how a reader gets a rule's text.
  [#metadata((kind: "prose", body: body))<meta>]
  context {
    let records = _records(body, whole: whole)
    let here-y = here().position().y

    layout(size => {
      let page-column = size.height
      let first-column = page.height - PAGE_MARGIN.bottom - here-y
      let width = _column-width(size.width)
      let records = if whole {
        records.map(r => _kept(r, width, calc.min(first-column, page-column)))
      } else { records }
      _balance(records, width, first-column, page-column)
    })
  }
}

// A section: its heading and its items, always in two columns - and the page
// break before it, when it needs one.
//
// The column count used to be decided at import by counting characters - two
// columns at 3,000 of them, one below, written into the book as a bare
// `#columns(2)[` - and then by measuring whether the items would run past a
// page set across the whole measure. Both rules existed so that a short section
// would not leave its second column standing part-empty. The decision now is
// that a magic-item section is two columns whatever its length, as a lore
// already was, and `balanced-columns` sees to it that the two come out level.
//
// A section used to open a page of its own, as a unit entry does. Most fill
// one; but a faction's own items - the Empire's Ulrican and Sigmarite
// chapters, the Warriors of Chaos's four gods' - run to a handful of records
// apiece, and each on a page of its own left the chapter mostly parchment. So
// a section that would fit on a page of its own no longer insists on one: it
// is set as one unbreakable block, heading and columns together, and the page
// takes it where it stands if it has the room and moves it whole to the next
// page if not - the rule a character mount already lives by. The block is
// balanced for a page of its own, and a section that fits a page's columns
// fits the same columns cut shorter, so the block is the same block wherever
// it lands. A section too long for a page opens one, as before, and fills it
// as before; it never shared a page anyway.
//
// It is done this way, rather than by asking where the page has got to and
// deciding from that, because the answer to that question is only known from
// the pass before, and a run of sections each placed by where the last one
// ended would want a pass per section to settle - more than Typst gives a
// document. A block that carries its own height asks nothing of the passes.
//
// `SECTION_GAP` is the air above a section that shares a page with the one
// before it, and `first` is the section that shares its chapter's title page
// instead, set beneath the intro as it always was.
//
// The heading is centred, as the printed books centre a category within its
// chapter, and carries no rule: the rule beneath a level-2 heading is a unit
// entry's, and a category heading with one would read as a second chapter
// title. The show rule is scoped to this one section, so `entry` still emits
// the level-2 heading `emit.py` counts and the outline lists.
#let SECTION_GAP = 2.6em

// `intro:` is the category's own rules - what a magic weapon replaces, who may
// wear magic armour - which the rulebook sets under the section heading at the
// full measure, before the records begin in their columns. The army books
// leave it off: their sections open on the records, the rules being the
// rulebook's to state.
#let magic-item-section(kind, name: auto, first: false, intro: none,
                        body) = {
  _assert-kind(kind, "magic-item-section")
  let name = if name == auto { MAGIC_ITEM_SECTIONS.at(kind) } else { name }
  show heading.where(level: 2): it => block(
    width: 100%, above: 1.35em, below: 0.7em, sticky: true,
    align(center,
      text(size: 14pt, weight: "bold", tracking: 0.05em, upper(it.body))),
  )
  // `entry` rather than a heading of its own, so a magic-item section heads
  // exactly as a unit entry does - one definition, not two. Its own break is
  // off: the section decides its own, below.
  let head = {
    entry(name, first: true)
    // Not wrapped in a block, as the chapter intro is not: a paragraph takes
    // `par.spacing`, and the records' columns follow it at that gap.
    if intro != none { intro }
  }
  if first {
    head
    balanced-columns(body)
  } else {
    context {
      let records = _records(body)
      let across = _measure-width()
      let page-column = page.height - PAGE_MARGIN.top - PAGE_MARGIN.bottom
      // The heading and intro as they will be set, and the spacing the columns
      // keep from them - measured with a frame of no height standing in for
      // the columns, so it is the `below` as it will actually resolve, not a
      // figure copied from the show rule and resolved against the wrong em.
      let head-h = measure(block(width: across,
        head + block(height: 0pt, above: 0pt, below: 0pt))).height
      let columns = page-column - head-h
      let width = _column-width(across)
      if _flow(records, width, columns, page-column).column <= 1 {
        block(breakable: false, above: SECTION_GAP, below: 0pt, width: 100%, {
          head
          _balance(records, width, columns, page-column)
        })
      } else {
        pagebreak(weak: true)
        head
        balanced-columns(body)
      }
    }
  }
}

// --- spells -----------------------------------------------------------------

// A spell is a magic item by another name: a named record with a number the
// player pays to use it, a line of qualifiers, and a paragraph of rules. So it
// is set as one, through the same `namecost` and the same `RECORD_GAP`, and a
// lore reads down the page exactly as a magic-item section does.
//
// It did not used to. The name sat in a grid of its own and the level stood on
// a muted line beneath it, which made a lore look like a third kind of thing in
// a book that only has two - and cost the corpus a tracking hack, because a PDF
// extractor read the letter gaps in LORE ATTRIBUTE as a word break.
//
// The two spells that carry no number - the lore attribute, which is always in
// play, and the signature spell every wizard in the lore knows - are named
// rather than numbered.
#let SPELL_UNNUMBERED = ("Lore Attribute", "Signature Spell")

// `level` is a number and `cast` the value it is cast on, written as the source
// writes it - the same pair, in the same types, that a bound magic item takes
// in `bound: (level: 2, cast: "7+")`. One spell stated two ways in one book was
// exactly the sort of drift the vocabulary exists to stop.
#let spell(name, level, body, cast: none) = {
  let where = "spell " + name
  assert((_typeof(level) == int and level > 0) or level in SPELL_UNNUMBERED,
    message: where + ": level is a number, or one of "
      + SPELL_UNNUMBERED.join(", ") + " - not " + repr(level))
  assert(cast == none or _typeof(cast) == str,
    message: where + ": cast is written as the source writes it, \"7+\", not "
      + repr(cast))
  // A numbered spell that cannot be cast is a spell with no way into play, and
  // an unnumbered one is in play already; either way the pair travels together.
  if _typeof(level) == int {
    assert(cast != none, message: where + ": a numbered spell needs a casting"
      + " value")
  }

  let named = if _typeof(level) == int { "Level " + str(level) } else { level }

  [#metadata((kind: "spell", name: name, level: level, cast: cast,
              body: body))<meta>]
  // The name with its level in parentheses after it, at one size - BASH 'EM
  // LADZ (Level 1), the level italic against the upright name - and the
  // casting value on the line below, at the body size and italic, so it reads
  // as the one figure a player looks for under the name. The name and level
  // used to stand on two lines with the casting value at the far end of the
  // second, and the level, small and muted, read as an aside rather than as
  // part of what the spell is called.
  block(above: RECORD_GAP, below: 0em, sticky: true, {
    // As in `namecost`, and for its reasons: justification would stretch a
    // short name across the column.
    set par(justify: false)
    block(below: 0em,
      text(weight: "bold", size: 10.5pt, tracking: 0.04em, hyphenate: false)[
        #upper(name) #text(style: "italic")[(#named)]
      ])
    // Stood off the name by a third of a line: hard under it, the casting
    // value read as a smaller line than the paragraph below, though it is not.
    if cast != none {
      block(above: 0.35em, below: 0em,
        text(size: 10pt, style: "italic")[Cast on #cast])
    }
  })
  // An explicit `above` or `below` wins over whatever its neighbour brings, so
  // the gap between a spell's name and the rules under it is this figure and
  // not a paragraph break. Named on both sides so neither has to be guessed.
  block(above: 0.28em, body)
}

// A lore: its chapter title and its spells, always in two columns, as a
// magic-item section is - and through `balanced-columns`, so the two come out
// level as that section's do rather than the first running to the foot of the
// page before the second begins.
//
// The title is a level-1 heading, which is what the corpus already sets a lore
// as, so it takes its own page and its centred rule from the chapter show rule.
// It stays level 1 for a second reason: `emit.py` counts level-2 headings as
// the book's entries, and a lore is not a unit.
#let lore(title, intro: none, body) = {
  heading(level: 1, title)
  // Not wrapped in a block, as `magic-item-chapter`'s intro is not: a block
  // takes `block.spacing` where a paragraph takes `par.spacing`.
  if intro != none { strong(intro) }
  balanced-columns(body)
}

// --- upgrades ---------------------------------------------------------------

// A faction's own purchases: Bretonnia's Virtues, the Empire's Knightly Orders,
// the Daemonic Gifts, the Dwarfs' runes - seventeen chapters in sixteen books,
// each a list of named things a character pays points for. They are magic
// items by another name, as a spell is, and are set as one: the name with its
// cost flush right, the qualifiers, then the rules, at RECORD_GAP and in two
// level columns. Written as records so the cost is a number, "Model on foot
// only." is a value, and a name that wraps cannot be typed as two.
//
// `cost` says by its type what shape the price takes, as a unit field does:
//
//   30                                   30 points.
//   none                                 No price printed - two of Nippon's
//                                        Clan Mons carry none.
//   (5, 35, 55)                          5/35/55 points: a Dwarf rune, priced
//                                        by how many of it are inscribed.
//   (("Characters", "25 points"),        A line per kind of model beneath the
//    ("Infantry", "1 point per model"))  name: the Knightly Orders and the
//                                        Quirks of Character.
#let upgrade(name, cost, body, only: none, bound: none, one-use: false) = {
  let where = "upgrade " + name
  let is-points = x => _typeof(x) == int and x > 0
  let is-line = x => (_typeof(x) == array and x.len() == 2
    and x.all(s => _typeof(s) == str))
  let shape = if cost == none { "none" }
    else if is-points(cost) { "points" }
    else if _typeof(cost) == array and cost.len() > 0 and cost.all(is-points) {
      "tiers"
    } else if _typeof(cost) == array and cost.len() > 0 and cost.all(is-line) {
      "lines"
    }
  assert(shape != none, message: where + ": cost is a number of points, none,"
    + " a tuple of numbers, or (who, price) pairs - not " + repr(cost))

  // Who may take it, how it may be used, then what it does - the order a magic
  // item's qualifiers take, through the same machinery, with the full stops
  // supplied here.
  let qualifiers = (
    if only != none { only + " only" },
    _bound-phrase(bound, where),
    if one-use { "One use only" },
  ).filter(q => q != none).map(q => q + ". ")

  [#metadata((
    kind: "upgrade", name: name, cost: cost, only: only, bound: bound,
    one-use: one-use, body: body,
  ))<meta>]
  namecost(name,
    if shape == "points" { str(cost) + " points" }
    else if shape == "tiers" { cost.map(str).join("/") + " points" }
    else { "" },
    above: RECORD_GAP)
  // The per-model prices, one to a line under the name: the model's kind at the
  // left and its price at the right, as the source sets them, in the smaller
  // size the cost beside a name takes. No leader - the source draws none, and
  // the two halves are short enough to read as one line without it.
  // Unbreakable, so a column's foot cannot fall between one price and the
  // next; the name above is sticky and moves with it.
  if shape == "lines" {
    block(above: 0.15em, below: 0.4em, breakable: false, {
      set par(justify: false)
      grid(
        columns: (1fr, auto),
        align: (left + bottom, right + bottom),
        column-gutter: 0.6em, row-gutter: 0.25em,
        ..cost.map(((who, price)) => (
          text(weight: "bold", size: 9.5pt, who),
          text(size: 9.5pt, style: "italic", price),
        )).flatten(),
      )
    })
  }
  // Not wrapped in a block, as a magic item's is not: the qualifiers open the
  // first paragraph rather than standing off as a line of their own.
  [#qualifiers.join()#body]
}

// A heading inside the chapter: the four gods' gifts, the five bloodlines, the
// Dwarfs' six kinds of rune. The source sets these as run-in heads within the
// column flow and lists them on its contents page, so this is a level-2
// heading - the contents and emit.py's tally both see it, as they see a
// magic-item section - but not an `entry`: no page break beneath it, and no
// rule, since the rule beneath a level-2 heading is a unit entry's. The show
// rule is scoped to this one heading. Wrapped in a sticky block so
// `balanced-columns` glues it to the record beneath it and it is never left
// standing at the foot of a column.
//
// `note` is the line under the head that says who may take what follows -
// "The following powers may only be taken by Daemons of Khorne." - set as
// `note` sets one, indented and a shade smaller.
// `below` is for the prose that follows a head in the Dwarfs' chapter - a
// record brings RECORD_GAP of its own, a paragraph brings nothing.
#let group(name, note: none) = block(
  above: 1.9em, below: 0.5em, width: 100%, sticky: true,
  {
    show heading.where(level: 2): it => block(
      width: 100%, above: 0em, below: 0em,
      align(center,
        text(size: 12pt, weight: "bold", tracking: 0.06em, hyphenate: false,
          upper(it.body))),
    )
    heading(level: 2, name)
    if note != none {
      block(above: 0.55em, below: 0em, inset: (left: 1.1em, right: 1.1em),
        text(size: 10pt, note))
    }
  },
)

// The chapter: its title, its standing paragraph, and its records in two level
// columns, as a lore is. The intro is set as it is given rather than `strong`
// as a lore's is: the source bolds the paragraph in most of these chapters and
// sets it plain in the Daemons', and a book says which by what it passes.
#let upgrade-chapter(title, intro: none, body) = {
  heading(level: 1, title)
  if intro != none { intro }
  balanced-columns(body)
}

// --- profiles ---------------------------------------------------------------

// The label sits on the same line as the value it introduces, so it is set at
// the body size rather than under it - at 9pt against 10pt the two halves of
// one line read as two different registers. `1em` rather than a fixed 10pt so
// the label follows whatever size `book()` is given.
//
// The gap between one field and the next is a shade wider than the leading
// inside a paragraph, so a run of one-line fields reads as a list of fields
// and not as the lines of one paragraph. At 0.3em it was narrower than the
// leading, and BASE SIZE, EQUIPMENT and MAGIC sat closer to each other than
// MAGIC's own second line sat to its first.
#let FIELD_GAP = 0.6em

#let field(label, value) = {
  [#metadata((kind: "field", label: label, value: value))<meta>]
  block(above: FIELD_GAP, below: FIELD_GAP)[
    #text(weight: "bold", size: 1em, tracking: 0.07em)[#upper(label):]
    #if value != "" [ #value ]
  ]
}

// The stat line: a label column plus one equal column per characteristic.
#let statblock(label, cols, rows) = block(above: 0.85em, below: 1em, width: 100%, table(
  columns: (auto, ..cols.map(_ => 1fr)),
  align: (left + horizon, ..cols.map(_ => center + horizon)),
  stroke: none,
  inset: (x: 5pt, y: 4pt),
  fill: (_, y) => if y == 0 { tint } else if calc.even(y) { stripe },
  table.hline(y: 0, stroke: 0.9pt + hair),
  table.hline(y: 1, stroke: 0.5pt + hair),
  // The header is set at the body size, as the rows under it are. Letterspacing
  // it would push POINTS past the right margin wherever a long name in the
  // label column has already squeezed the ten characteristic columns.
  table.header(
    text(size: 10pt, weight: "bold")[#upper(label)],
    ..cols.map(c => text(size: 10pt, weight: "bold")[#upper(c)]),
  ),
  ..rows.flatten(),
  table.hline(stroke: 0.9pt + hair),
))

// A comma-separated list of rules as one rule to a line. Only a comma outside
// brackets separates, so "Multiple Shots (2, Flaming)" would stay whole. The
// cell keeps the list as written in an invisible `cell` metadata element for
// a query, which cannot tell these breaks from the ones typed into prose.
#let rule-lines(s) = {
  let rules = ("",)
  let depth = 0
  for c in s.clusters() {
    if c == "(" { depth += 1 } else if c == ")" { depth -= 1 }
    if c == "," and depth == 0 { rules.push("") } else { rules.last() += c }
  }
  [#metadata((kind: "cell", text: s))#rules.map(str.trim).join(linebreak())]
}

// Weapon and war-machine profiles: prose in the final column, so only that one
// takes the remaining width. A SPECIAL RULES cell is set one rule to a line.
#let minitable(cols, vals) = block(above: 0.55em, below: 0.8em, width: 100%, table(
  columns: cols.enumerate().map(((i, _)) => if i == cols.len() - 1 { 1fr } else { auto }),
  align: left + horizon,
  stroke: none,
  inset: (x: 5pt, y: 3.5pt),
  fill: (_, y) => if y == 0 { tint },
  table.hline(y: 0, stroke: 0.5pt + hair),
  table.header(
    ..cols.map(c => text(size: 10pt, weight: "bold", tracking: 0.07em)[#upper(c)]),
  ),
  ..vals.enumerate().map(((i, v)) => {
    let col = cols.at(calc.rem(i, cols.len()))
    if upper(col) == "SPECIAL RULES" and type(v) == str { rule-lines(v) } else { v }
  }),
  table.hline(stroke: 0.5pt + hair),
))

// --- unit entries -----------------------------------------------------------

// The ten characteristics a profile row carries, in printed order. Every stat
// line in the corpus uses exactly these, under exactly this label.
#let CHARACTERISTICS = ("m", "ws", "bs", "s", "t", "w", "i", "a", "ld", "points")

// A row arrives as a dictionary rather than a list, so a dropped value is a
// named error and two transposed values are not expressible at all. Values pass
// through `str` because a characteristic is not always a number: "-", "As user"
// and "2D6" all appear.
#let profile-row(row, where) = {
  assert("name" in row, message: where + ": a profile row has no name")
  let missing = CHARACTERISTICS.filter(k => k not in row)
  let unknown = row.keys().filter(k => k != "name" and k not in CHARACTERISTICS)
  // Reported together: a mistyped characteristic is one missing and one
  // unknown, and naming half of that sends you looking for the wrong mistake.
  assert(missing.len() == 0 and unknown.len() == 0,
    message: where + " / " + row.name + ":"
      + if missing.len() > 0 { " missing " + missing.join(", ") } else { "" }
      + if unknown.len() > 0 { " unknown " + unknown.join(", ") } else { "" })
  (row.name, ..CHARACTERISTICS.map(k => str(row.at(k))))
}

// The stat line as authored: one dictionary per row, so the keys carry the
// meaning rather than their position and a characteristic cannot land in the
// wrong column by being written in the wrong place. Scrambling the order of the
// keys renders identically. A wrong value against the right key is still
// writable - nothing here catches that.
//
// Deliberately just the profile, not the whole entry. An entry is an ordered
// sequence, not a record: 886 of the 1,482 entries with a stat line interleave
// their fields with lists, 341 open with a run-in name before the profile, and
// 34 open with prose. A call that took `fields:` as one parameter would hoist
// them together and quietly relayout three fifths of the corpus.
#let profile(..rows) = {
  let rows = rows.pos()
  assert(rows.len() > 0, message: "profile: no rows")
  let built = rows.map(r => profile-row(r, "profile"))
  [#metadata((kind: "profile", rows: rows))<meta>]
  statblock("Profile", CHARACTERISTICS.map(upper), built)
}

// A ruled chart — to-hit, to-wound, armour saves. Unlike a stat line these are
// drawn as real tables in the source, so they keep visible rules here too. Both
// the first row and the first column are treated as headers, which is the shape
// of every cross-referencing chart in the book.
#let chart(rows) = block(above: 0.95em, below: 0.5em, width: 100%, align(center, table(
  columns: rows.at(0).len(),
  align: center + horizon,
  stroke: 0.4pt + hair,
  inset: (x: 4pt, y: 3.5pt),
  fill: (x, y) => if y == 0 or x == 0 { tint },
  ..rows.flatten().map(c => text(size: 9pt, c)),
)))

// A diagram lifted from the source. Named `diagram` rather than `figure` so it
// does not shadow Typst's own. The width is a fraction of the page's measure,
// so a half-column diagram stays half a column whatever the margins are - and
// of the page's measure whatever the diagram sits in: a chapter set in two
// columns holds one at the width the source printed it, capped at the column,
// rather than at a fraction of a fraction.
//
// In a page set in columns, a diagram the source printed wider than a column
// spans both, as a float at the head of the page: at column width it would be
// half the size it was drawn at, and the diagrams are read for their labels.
// `fraction` says which it is - the source set its diagrams at half the
// measure or the whole of it, and nothing between. `span: false` keeps a wide
// one in its column regardless: a float that finds no room on its page goes
// to the next, and a chapter whose last page is full leaves it standing alone
// on a page of its own, which is worse than a diagram at half its size.
#let _diagram-body(path, fraction) = block(above: 1em, below: 1em, width: 100%,
  align(center, context {
    let measure = page.width - page.margin.left.length - page.margin.right.length
    layout(size => image(path, width: calc.min(fraction * measure, size.width)))
  }),
)

#let diagram(path, fraction, span: auto) = context {
  let span = if span == auto { fraction > 0.5 } else { span }
  if page.columns > 1 and span {
    place(top + center, scope: "parent", float: true, clearance: 1em,
      _diagram-body(path, fraction))
  } else {
    _diagram-body(path, fraction)
  }
}

// The axis labels around a chart. In the source the row axis is set vertically
// beside the grid; read in flow order it arrives after it, so both axes are set
// as captions rather than as the headings their display face would suggest.
#let chartlabel(name) = block(above: 0.3em, below: 0.3em, align(center,
  text(size: 8.5pt, weight: "bold", tracking: 0.12em, fill: muted)[#upper(name)],
))

// --- unit entries as records ------------------------------------------------

// A unit entry written as one call instead of as a run of primitives. It renders
// *through* those primitives - `entry`, `profile`, `field`, `options` - and emits
// exactly what the hand-written form emits, so adopting it changes the source and
// not a glyph of the page.
//
// What it buys is a closed vocabulary. `#field` takes any string, and across 45
// books the labels drifted: EQIPMENT in Daemons of Chaos, HANDLER beside
// HANDLERS, UPGRADE beside UPGRADES, NOTE beside NOTES. Here every field is a
// named argument, so each of those is a compile error naming the entry it is in.
// It also retires the 2,306 `#field("OPTIONS", "")` calls whose whole job was to
// print a label for the list beneath them: the label comes from the parameter.
//
// `#field` itself stays unchecked. The design-notes chapters use it as a bare
// mini-heading - `#field("Blood Knights", "")` over a paragraph of pricing
// argument - which is not a unit field and should not be validated as one.

// Authoring key and printed label, in the order the corpus sets them. 1,912 of
// the 2,009 entries with a stat line already run in exactly this order; the 97
// that do not pass `order:` and say so, which is better than the sequence form,
// where the deviation is invisible.
#let UNIT_FIELDS = (
  (key: "unit-size", label: "UNIT SIZE"),
  (key: "troop-type", label: "TROOP TYPE"),
  (key: "mount", label: "MOUNT"),
  (key: "crew", label: "CREW"),
  (key: "handler", label: "HANDLER"),
  (key: "handlers", label: "HANDLERS"),
  (key: "drawn-by", label: "DRAWN BY"),
  (key: "base-size", label: "BASE SIZE"),
  (key: "equipment", label: "EQUIPMENT"),
  (key: "magic", label: "MAGIC"),
  // Book-specific lists of innate powers. Named rather than left free-form
  // because each is a fixed printed label recurring across a book's special
  // characters, and a free slot would admit a typo in the one place the
  // vocabulary exists to catch one. All five sit between MAGIC and SPECIAL
  // RULES, three of them ahead of MAGIC ITEMS and two behind it.
  (key: "daemonic-gifts", label: "DAEMONIC GIFTS"),
  (key: "disciplines-of-the-old-ones", label: "DISCIPLINES OF THE OLD ONES"),
  (key: "gifts-of-the-gods", label: "GIFTS OF THE GODS"),
  (key: "magic-items", label: "MAGIC ITEMS"),
  (key: "gifts-of-khaine", label: "GIFTS OF KHAINE"),
  (key: "vampiric-powers", label: "VAMPIRIC POWERS"),
  (key: "special-rules", label: "SPECIAL RULES"),
  (key: "upgrades", label: "UPGRADES"),
  (key: "options", label: "OPTIONS"),
  (key: "notes", label: "NOTES"),
)

#let _UNIT_KEYS = UNIT_FIELDS.map(f => f.key)
#let _UNIT_LABELS = {
  let d = (:)
  for f in UNIT_FIELDS { d.insert(f.key, f.label) }
  d
}

// The settings that are the entry itself rather than one of its fields.
#let _UNIT_SETTINGS = ("first", "compact", "profiles", "subtitle", "order",
                      "before", "after", "labels", "solo")

// A named rule bullet - the `- *Impetuous:* ...` the corpus writes by hand - as a
// record, the shape `magic-item` and `spell` already have. 872 entries carry one
// or more; as data they can be read out of a book by the query that reads an item
// out of it, instead of being markup that only renders.
#let rule(name, body) = (kind: "rule", name: name, body: body)

#let _rule-bullets(rs, where) = {
  for r in rs {
    assert(_typeof(r) == dictionary and r.at("kind", default: none) == "rule",
      message: where + ": every item must be rule(..)")
  }
  [#metadata((kind: "rules", names: rs.map(r => r.name)))<meta>]
  list(..rs.map(r => [*#r.name:* #r.body]))
}

// A field's value says by its type what shape the field takes, because the corpus
// only ever writes two shapes: a label with its value on the same line, and a
// label standing over a block of its own. A string is the first. Content, or a
// list of `rule`/`opt` records, is the second - the label prints with nothing
// after it, exactly as the `#field(LABEL, "")` header it replaces, and the block
// follows. A field that needs both - SPECIAL RULES naming four rules inline and
// then explaining a fifth - passes the inline value here and the block as the
// companion `<field>-body`.
// The block that stands under a field's label: either content, written as
// markup, or a list of records - `rule(..)` for named rules, `opt(..)` and
// `optgroup(..)` for priced options - which render as the bullets and dotted
// leader lines the hand-written form spells out by hand.
#let _unit-block(value, where) = {
  if _typeof(value) != array { return value }
  assert(value.len() > 0, message: where + ": empty list")
  let first = value.first()
  let kind = if _typeof(first) == dictionary { first.at("kind", default: none) } else { none }
  if kind == "rule" {
    _rule-bullets(value, where)
  } else if kind in ("opt", "group") {
    options(..value)
  } else {
    assert(false, message: where + ": a list must hold rule(..), or opt(..)/optgroup(..)")
  }
}

// A field's value says by its type what shape the field takes. A string is the
// label with its value on the same line. Anything else is the label standing
// over a block of its own - printed exactly as the `#field(LABEL, "")` header it
// replaces, with the block beneath.
#let _unit-field(key, value, labels) = {
  let label = labels.at(key, default: _UNIT_LABELS.at(key))
  if _typeof(value) == str {
    field(label, value)
  } else {
    field(label, "")
    _unit-block(value, "unit field " + key)
  }
}

// One unit, one call. `name` is the only positional argument; everything else is
// named, so a value can never land in the wrong field by being written in the
// wrong place - the same reason `profile` takes dictionaries rather than rows.
//
// The fields render in `UNIT_FIELDS` order whatever order they are written in,
// so the 171 orderings the sequence form let through collapse to one. `order:`
// re-sets it for an entry whose source genuinely deviates, and must name exactly
// the fields the entry sets, so it cannot silently drop one.
#let unit(name, ..named) = {
  let where = "unit " + name
  assert(named.pos().len() == 0,
    message: where + ": fields are named, not positional")
  let args = named.named()

  let unknown = args.keys().filter(k => {
    if k in _UNIT_SETTINGS or k in _UNIT_KEYS { false }
    else if k.ends-with("-body") { k.slice(0, -5) not in _UNIT_KEYS }
    else { true }
  })
  assert(unknown.len() == 0,
    message: where + ": unknown field " + unknown.join(", ")
      + " (known: " + _UNIT_KEYS.join(", ") + ")")

  // A `<field>-body` with no field above it would print a block under no label.
  let orphan = args.keys()
    .filter(k => k.ends-with("-body") and k.slice(0, -5) in _UNIT_KEYS)
    .filter(k => k.slice(0, -5) not in args)
  assert(orphan.len() == 0,
    message: where + ": " + orphan.join(", ") + " set without the field it belongs under")

  let present = _UNIT_KEYS.filter(k => k in args)
  let order = if "order" in args {
    let o = args.order
    let missing = present.filter(k => k not in o)
    let extra = o.filter(k => k not in present)
    assert(missing.len() == 0 and extra.len() == 0,
      message: where + ": order"
        + if missing.len() > 0 { " omits " + missing.join(", ") } else { "" }
        + if extra.len() > 0 { " names unset " + extra.join(", ") } else { "" })
    o
  } else { present }

  // A field whose printed label is not the one the vocabulary gives it. Used
  // where the source misprints a label and the book reproduces it: Daemons of
  // Chaos heads four entries EQIPMENT. Naming the override here keeps the field
  // a known one, and keeps the misprint deliberate and greppable rather than a
  // fifth spelling loose in the vocabulary.
  let labels = args.at("labels", default: (:))
  for (k, v) in labels {
    assert(k in args,
      message: where + ": labels names " + k + ", which the entry does not set")
    assert(_typeof(v) == str,
      message: where + ": label for " + k + " must be a string")
  }

  let body = {
    // A list under a field - the options, the named rules - has its items
    // spaced a little wider than the lines of a paragraph, so "May be mounted
    // on one of the following:" stands off the option before it and its
    // sub-options read as its own. Those sub-options stay at the leading: the
    // set rule inside the show rule reaches the lists nested in a list and
    // not the list itself, which is what makes the two levels differ.
    set list(spacing: 0.85em)
    show list: it => { set list(spacing: auto); it }
    // The run-in line under a special character's name - "High King of
    // Karaz-a-Karak" - which 463 entries set between the name and the profile.
    // It is `namecost` with no cost, the same call a magic item's name is set
    // with, so a subtitle and an item head sit on the same baseline.
    if "subtitle" in args { namecost(args.subtitle, "", above: 0.9em) }
    if "profiles" in args { profile(..args.profiles) }
    if "before" in args { args.before }
    for k in order {
      _unit-field(k, args.at(k), labels)
      if k + "-body" in args {
        _unit-block(args.at(k + "-body"), "unit field " + k + "-body")
      }
    }
    if "after" in args { args.after }
  }

  // The entry as data: its name and every argument as written, so a reader
  // asking what a unit is gets the record and not the page. The `entry`
  // marker below stays, since it is what a magic-item section drops too.
  [#metadata((kind: "unit", name: name, args: args))<meta>]

  // Three ways an entry meets the page, and the entry says which it is.
  //
  // `compact` is the character mount: a stat line and two fields, which would
  // leave a page of its own empty, so it shares one.
  //
  // `solo` opens a page of its own. Reserved for special characters, where the
  // entry is the spread - a named lord with his own art, his own magic items and
  // half a page of rules - and starting him halfway down a page under someone
  // else's options loses that.
  //
  // Everything else flows. Entries follow one another down the page and a new
  // page starts when the last one is full, which is how the source sets its
  // ordinary units and how a reader looks two of them up side by side. The block
  // is unbreakable so an entry that does not fit moves whole rather than
  // straddling. The entries taller than a page have to split somewhere, and
  // unbreakable they would overflow the page and lose their tail silently; so
  // each entry is measured against the page, and one taller than it opens a
  // page of its own and breaks where that page ends. A page of its own, as a
  // solo entry has, rather than the flow: left to flow, such an entry began
  // under the foot of the entry before it and ran on over the page, so the
  // reader met its stat line on one page and most of its rules on the next,
  // with two units sharing the page it started on. Taller than a page, it
  // fills that page anyway, so nothing is given up. Measured rather than
  // declared: a `breakable: true` written into the book went stale when the
  // measure changed and the entry came to fit, and then split for no reason.
  if args.at("compact", default: false) {
    compact-entry(name, body)
  } else if args.at("solo", default: false) {
    entry(name, first: args.at("first", default: false))
    body
  } else {
    [#metadata((kind: "entry", name: name))<meta>]
    context {
      let inner = {
        heading(level: 2, name)
        body
      }
      let page-column = page.height - PAGE_MARGIN.top - PAGE_MARGIN.bottom
      let height = measure(block(width: _measure-width(), inner)).height
      let fits = height <= page-column
      if not fits { pagebreak(weak: true) }
      block(
        breakable: not fits,
        // Entries share a page now, so the gap between two of them is the only
        // thing telling a reader where one unit stops and the next starts. At the
        // old 1.6em that gap measured 12pt against the 10pt *inside* an entry,
        // between a profile and its fields - which read as one long entry rather
        // than two. 3.2em puts about three line-heights between them.
        above: 3.2em, below: 0.6em,
        inner,
      )
    }
  }
}

// --- front matter -----------------------------------------------------------

// What the site needs to know about a book and cannot read off its pages:
// where it files and what it is called. `..named` rather than a parameter list,
// so an unknown key is an error and `align` never shadows Typst's own function
// inside this scope.
#let BOOK_META_REQUIRED = ("slug", "army", "version", "layout")
#let BOOK_META_OPTIONAL = ("cover", "align")

// An extracted book takes its allegiance from the rulebook's Alliance &
// Alignment lists at import time; anything absent here simply has none.
#let BOOK_META_DEFAULTS = (:)

#let book-meta(..named) = {
  assert(named.pos().len() == 0,
    message: "book-meta takes named arguments only")
  let m = named.named()
  let known = BOOK_META_REQUIRED + BOOK_META_OPTIONAL
  let missing = BOOK_META_REQUIRED.filter(k => k not in m)
  let unknown = m.keys().filter(k => k not in known)
  assert(missing.len() == 0 and unknown.len() == 0,
    message: "book-meta:"
      + if missing.len() > 0 { " missing " + missing.join(", ") } else { "" }
      + if unknown.len() > 0 { " unknown " + unknown.join(", ") } else { "" })
  assert(m.layout in ("army", "rules"),
    message: "book-meta: layout must be \"army\" or \"rules\", not \"" + m.layout + "\"")
  // Built by walking the known keys rather than listing them a second time.
  // Naming them twice once meant a key was accepted by the assert above and
  // then silently dropped from what a reader could query - the assert passed
  // and the data vanished.
  let out = (:)
  for key in known {
    out.insert(key, m.at(key, default: BOOK_META_DEFAULTS.at(key, default: none)))
  }
  [#metadata(out)<book-meta>]
}

// `page(..)` with a body is used rather than `set page(..)`, so the suppressed
// footer applies to this page alone instead of leaking into the whole document.
#let cover(title: "", subtitle: "", art: none) = page(footer: none, {
  v(1fr)
  align(center)[
    #text(size: 50pt, weight: "bold", tracking: 0.12em)[#upper(title)]
    #v(0.2em)
    #line(length: 42%, stroke: 1.2pt + hair)
    #v(0.4em)
    #text(size: 13pt, tracking: 0.18em)[#upper(subtitle)]
  ]
  if art != none {
    v(1.2em)
    align(center, image(art, width: 62%))
  }
  v(1fr)
})

// The contents page, in two columns that come out level, as a lore or a
// magic-item section is set. Typst's own `outline` runs its entries in one
// column down the page, and an army book's sixty-odd entries at that measure
// run on to a second page that is five-sixths empty; the printed books set
// theirs in two. The entries are built here from the same headings the
// outline would list - one `outline.entry` per heading, so the show rule that
// bolds a chapter's line and the fill and page number are the outline's own -
// and handed to `balanced-columns` as one record apiece, which is what puts
// the seam at the halfway line rather than the foot of the first column.
// `book` routes every `#outline(..)` through this, so a book still declares
// its contents with the one call and its depth, and says nothing about how
// they are set.
#let contents(title: [Contents], depth: none) = {
  heading(level: 1, outlined: false, title)
  context {
    let heads = query(heading.where(outlined: true))
      .filter(h => depth == none or h.level <= depth)
    balanced-columns(heads.map(h => outline.entry(h.level, h)).join(parbreak()))
  }
}

#let colophon(lines) = page(footer: none, {
  v(1fr)
  align(center, block(width: 78%, {
    set par(justify: false, leading: 0.7em)
    set text(size: 9.5pt)
    lines.map(l => block(below: 0.9em, l)).join()
  }))
  v(1fr)
})

// --- columns of prose -------------------------------------------------------

// Chapters of continuous rules set in two columns the ordinary way: the first
// fills to the foot of the page and the second begins, as the source rulebook
// sets them. Not `balanced-columns`, which levels a section's last page - a
// run of prose chapters has no last page to level, only the next chapter's
// first, and that opens on a page of its own. Set on the page rather than in a
// `columns` block so a chapter title and a wide diagram can float across both
// columns, which the show rules above `book` do when they find the page set
// this way. A magic-item section or a lore is not put inside this: each sets
// its own columns and would set them inside one of these.
// A subsection - a run-in head or a sub-heading and the paragraphs under it,
// to the next head - is kept on one column when it is short: set as an
// unbreakable block, it moves whole to the next column rather than leaving
// its head and first lines at the foot of one and the rest at the top of the
// next. Short is up to KEEP_LIMIT of a column. A taller one is left to break
// where the column ends, as prose does, because moving it whole would leave
// the column it left up to its own height empty - a column two-thirds blank
// above a subsection that could have begun there. The limit is where the
// blank a move can leave stops being worth the head kept with its text; and
// a subsection taller than a column could not be kept whole at all, since an
// unbreakable block taller than its column overflows the page and loses its
// tail. The height is measured at the column's width, as `balanced-columns`
// measures its records.
//
// `above` is the head's own gap, carried out to the block: spacing at the
// start of a container collapses, so left inside it the head would sit on the
// paragraph before it at no gap at all.
#let KEEP_LIMIT = 50%

#let _keep-together(body, above) = context {
  let width = _column-width(_measure-width())
  let column = page.height - PAGE_MARGIN.top - PAGE_MARGIN.bottom
  if measure(block(width: width, body)).height <= KEEP_LIMIT * column {
    // `below` is what a paragraph brings, so the gap to whatever follows is
    // the one the last paragraph would have set.
    block(breakable: false, width: 100%, above: above, below: 1em, body)
  } else {
    body
  }
}

// The body cut into subsections. A sub-heading or a sticky block - which in
// prose is a run-in head, `namecost` being the only sticky thing there - opens
// one, and it runs to the next. A chapter title and a diagram pass through
// on their own: both are floated across the page's columns when they are
// wide, and a float cannot be placed from inside a block. Whatever stands
// before the first head passes through as it is.
//
// A call in the body that returns several blocks - `special-rules` - arrives
// as one child, a sequence, since markup does not splice a call's content
// into its own. It is spread back into its blocks here, so the heads inside
// it open subsections as the heads written in markup do.
#let _subsections(body) = {
  let sequence = [].func()
  let spread(k) = if k.func() == sequence { k.children.map(spread).flatten() }
    else { (k,) }
  let kids = spread(body)
  // `context` is a keyword, so the element it makes is named by making one.
  let contextual = (context none).func()
  // A markup heading knows its depth, not yet its level - that is resolved
  // later against the offset - so the depth stands for it here.
  let level(k) = k.fields().at("level", default: k.fields().at("depth", default: 1))

  // First pass: the children into segments, each either a subsection with the
  // gap its head opens with, or a run that passes through as it is. A
  // closure cannot write the variables around it, so the segment being
  // gathered is closed inline at each place a new one opens.
  let segments = ()
  let current = (keep: false, kids: (), above: none)
  for kid in kids {
    let is-heading = kid.func() == heading
    let is-head = (kid.func() == block
      and kid.fields().at("sticky", default: false))
    if (is-heading and level(kid) == 1) or kid.func() == contextual {
      if current.kids.len() > 0 { segments.push(current) }
      segments.push((keep: false, kids: (kid,), above: none))
      current = (keep: false, kids: (), above: none)
    } else if is-heading or is-head {
      if current.kids.len() > 0 { segments.push(current) }
      current = (keep: true, kids: (kid,), above: _head-above(kid))
    } else {
      current.kids.push(kid)
    }
  }
  if current.kids.len() > 0 { segments.push(current) }

  segments.map(seg => if seg.keep { _keep-together(seg.kids.join(), seg.above) }
    else { seg.kids.join() }).join()
}

#let two-columns(body) = {
  set page(columns: 2)
  set columns(gutter: COLUMN_GUTTER)
  // As `balanced-columns` does: the chapter as data, for a query on <meta>.
  [#metadata((kind: "prose", body: body))<meta>]
  _subsections(body)
}

// --- the rulebook's data ----------------------------------------------------

// Part of the rulebook is set from data, one file, `src/core-rules.json`, in
// seven sections, the keys of its top level: its special rules, in
// `special-rules`, its common magic items, in `magic-items`, its eight lores,
// in `spells`, its twelve troop types, in `troop-types`, its weapons and
// armour, in `weapons`, its to-hit, to-wound and save charts, in `rolls`, and
// its army composition limits and duplicates chart, in `composition`. The
// file is source, not generated output: a rule, an item, a spell, a troop
// type or a weapon is added or edited there, as is a chart's formula or a
// composition limit, and nothing writes the file. The book reads it once with
// `json()`, passes it to `core-rules`, which checks that it holds the seven
// sections and no other, and passes each section here, so the template does
// no I/O.
//
// The first five write a body as a list of blocks, each one of:
//   "text"                                     a paragraph
//   ("text", (emph: "text"), (strong: ".."))   a paragraph in runs
//   (head: "Name")                             a run-in head, `namecost`
//   (diagram: "/assets/..", fraction: 0.463)   a `diagram`; `span` optional
//   (note: "text")                             a `note`, set in italics
//   (chart: (("D6", "Result"), ..))            a `chart`
//   (list: ("text", ("text", (emph: ..))))     a bulleted list, item by item
// A troop type's `notes` and `body` take one more, set out under `troop-types`.
// Text is stored as printed. A string is never read as markup, so `-1` stays a
// hyphen and an apostrophe stays straight with no escape. That is also why a
// paragraph with emphasis in it is written in runs: in a string, `_Fireball_`
// would be printed with its underscores.
//
// The vocabulary is closed, as `unit`'s is, and so is its shape: an unknown
// key, block or run, or a value of the wrong type, is an error naming the
// rule, group, item, section, spell, lore, troop type or composition key it is
// in, where without the checks it would be an error from deep in the template
// naming none of them.
#let _BLOCK_KEYS = (
  head: ("head",),
  diagram: ("diagram", "fraction", "span"),
  note: ("note",),
  chart: ("chart",),
  list: ("list",),
)
#let _RUN_KEYS = ("emph", "strong")

#let _closed(d, keys, where) = {
  let unknown = d.keys().filter(k => k not in keys)
  if unknown.len() > 0 {
    panic(where + ": unknown key " + unknown.join(", ")
      + " (known: " + keys.join(", ") + ")")
  }
}

// A key the data must hold, of the type it must be; `what` says both.
#let _need(d, key, kind, what, where) = {
  if key not in d { panic(where + ": needs " + key + ", " + what) }
  if _typeof(d.at(key)) != kind {
    panic(where + ": " + key + " must be " + what + ", not " + repr(_typeof(d.at(key))))
  }
}

// The top level of `src/core-rules.json`: the seven sections, all required
// and no other, each checked by the function that sets it. Returns the data.
#let _CORE_RULES_KEYS = ("special-rules", "magic-items", "spells", "troop-types",
  "weapons", "rolls", "composition")

#let core-rules(data) = {
  if _typeof(data) != dictionary {
    panic("core-rules.json: the data must be a dictionary of sections, not "
      + repr(_typeof(data)))
  }
  _closed(data, _CORE_RULES_KEYS, "core-rules.json")
  for key in _CORE_RULES_KEYS {
    if key not in data {
      panic("core-rules.json, " + key + ": the section is missing; all seven are required")
    }
  }
  data
}

// A paragraph in runs, each set as the markup it stands for set it: `emph` as
// `_.._`, `strong` as `*..*`, a string as itself.
// `keys` adds `runin`, the run-in head face, for an army book.
#let _runs(runs, where, keys: _RUN_KEYS) = {
  // Runs of plain strings alone are a body nested one level too deep, whose
  // paragraphs would otherwise be printed as one with no space between them.
  if not runs.any(r => _typeof(r) == dictionary) {
    panic(where + ": a paragraph of runs needs an emph or strong run;"
      + " write plain text as one string")
  }
  runs.map(r => {
    if _typeof(r) == str { r }
    else if (_typeof(r) == dictionary and r.len() == 1
        and r.keys().first() in keys) {
      let k = r.keys().first()
      _need(r, k, str, "a string", where + ", " + k + " run")
      if k == "emph" { emph(r.at(k)) } else if k == "strong" { strong(r.at(k)) }
      else { runin(r.at(k)) }
    } else {
      panic(where + ": a run is a string or one of " + keys.map(k => "(" + k + ": ..)")
        .join(", ") + ", not " + repr(r))
    }
  }).join()
}

#let _data-block(b, where) = {
  if _typeof(b) == str { return b }
  if _typeof(b) == array { return _runs(b, where) }
  if _typeof(b) != dictionary {
    panic(where + ": a block is a string, an array of runs or a dictionary, not "
      + repr(_typeof(b)))
  }
  let kind = b.keys().find(k => k in _BLOCK_KEYS)
  if kind == none {
    panic(where + ": unknown block " + b.keys().join(", ")
      + " (known: " + _BLOCK_KEYS.keys().join(", ") + ")")
  }
  _closed(b, _BLOCK_KEYS.at(kind), where + ", " + kind)
  // The values are checked too: a JSON null would otherwise set an empty head
  // or note, and a flat list of cells a one-row chart, without a word.
  if kind == "head" {
    _need(b, "head", str, "a string", where)
    namecost(b.head, "")
  }
  else if kind == "diagram" {
    _need(b, "diagram", str, "a path string", where)
    if "fraction" not in b { panic(where + ": a diagram needs its fraction") }
    if _typeof(b.fraction) not in (int, float) {
      panic(where + ": fraction must be a number, not " + repr(_typeof(b.fraction)))
    }
    if "span" in b { _need(b, "span", bool, "true or false", where) }
    diagram(b.diagram, b.fraction, span: b.at("span", default: auto))
  }
  else if kind == "note" {
    _need(b, "note", str, "a string", where)
    note(emph(b.note))
  }
  else if kind == "list" {
    _need(b, "list", array, "an array of items", where)
    if b.list.len() == 0 { panic(where + ": list needs at least one item") }
    // Each item a `list.item`, as a markup `- ` line makes one, so the page
    // groups them into the list it set and a query reads the same items.
    b.list.enumerate().map(((i, it)) => {
      let at = where + ": list item " + str(i + 1)
      if _typeof(it) == str {
        // A blank item would print as a bare bullet.
        if it.trim() == "" { panic(at + " is empty") }
        list.item(it)
      }
      else if _typeof(it) == array { list.item(_runs(it, at)) }
      else { panic(at + " must be a string or an array of runs, not " + repr(_typeof(it))) }
    }).join()
  }
  else {
    // `chart` takes its column count from the first row, so a row of another
    // length would shift every cell after it rather than fail.
    _need(b, "chart", array, "an array of rows", where)
    if b.chart.len() == 0 { panic(where + ": chart needs at least one row") }
    for (i, row) in b.chart.enumerate() {
      let at = where + ": chart row " + str(i + 1)
      if _typeof(row) != array {
        panic(at + " must be an array of strings, not " + repr(_typeof(row)))
      }
      if row.len() == 0 { panic(at + " is empty") }
      if row.len() != b.chart.first().len() {
        panic(at + " has " + str(row.len()) + " cells where row 1 has "
          + str(b.chart.first().len()))
      }
      for c in row {
        if _typeof(c) != str { panic(at + ": a cell must be a string, not " + repr(_typeof(c))) }
      }
    }
    chart(b.chart)
  }
}

// Two list blocks in a row would print as one list: the page groups list items
// across the paragraph break between them, and a query reads them so. Every
// body's blocks are checked here before they are set. `kinds` are the blocks
// that print as a list: `list`, and `whole-model` in a troop type's.
#let _lists-apart(blocks, where, kinds: ("list",)) = {
  let is-list(b) = _typeof(b) == dictionary and kinds.any(k => k in b)
  for i in range(1, blocks.len()) {
    if is-list(blocks.at(i - 1)) and is-list(blocks.at(i)) {
      panic(where + ": two lists in a row print as one; put their items in one"
        + " list block")
    }
  }
}

// --- the rulebook's special rules -------------------------------------------

// The rules of the rulebook's SPECIAL RULES chapter, from `special-rules` in
// `src/core-rules.json`. `rules` are the chapter's own rules, in order;
// `groups` follow them, each a level-2 heading over its `rules`. Both are
// required, empty if there are none, as the Python readers of the section
// index them. A rule is its `name`, set as a level-3 heading, and its `body`,
// a list of blocks.
//
// It emits what the markup it replaced did - headings, the same helpers, a
// paragraph break between blocks as a blank line was - and as plain content,
// not under a `context`: `two-columns` cuts the chapter at these heads and
// a query reads the rules from the same body. The blank line after the
// call in the book is the break after the last block.
#let _SPECIAL_RULES_KEYS = ("rules", "groups")
#let _SPECIAL_GROUP_KEYS = ("name", "rules")
#let _SPECIAL_RULE_KEYS = ("name", "body")

// `at` is the rule's place in the data, which names it until its name can.
#let _special-rule(r, depth, at) = {
  if _typeof(r) != dictionary {
    panic("special-rules: " + at + " must be a dictionary of name and body, not "
      + repr(_typeof(r)))
  }
  let where = if _typeof(r.at("name", default: none)) == str { "special rule " + r.name }
    else { "special-rules: " + at }
  _closed(r, _SPECIAL_RULE_KEYS, where)
  _need(r, "name", str, "a string", where)
  _need(r, "body", array, "an array of blocks", where)
  _lists-apart(r.body, where)
  (heading(depth: depth, r.name),) + r.body.map(b => _data-block(b, where))
}

#let special-rules(data) = {
  if _typeof(data) != dictionary {
    panic("special-rules: the data must be a dictionary of rules and groups, not "
      + repr(_typeof(data)))
  }
  _closed(data, _SPECIAL_RULES_KEYS, "special-rules")
  _need(data, "rules", array, "an array of rules, empty if there are none", "special-rules")
  _need(data, "groups", array, "an array of groups, empty if there are none", "special-rules")
  let blocks = ()
  for (i, r) in data.rules.enumerate() {
    blocks += _special-rule(r, 3, "rule " + str(i + 1) + " of rules")
  }
  for (i, g) in data.groups.enumerate() {
    if _typeof(g) != dictionary {
      panic("special-rules: group " + str(i + 1) + " must be a dictionary of name and rules, not "
        + repr(_typeof(g)))
    }
    let where = if _typeof(g.at("name", default: none)) == str { "special-rules group " + g.name }
      else { "special-rules: group " + str(i + 1) }
    _closed(g, _SPECIAL_GROUP_KEYS, where)
    _need(g, "name", str, "a string", where)
    _need(g, "rules", array, "an array of rules", where)
    blocks.push(heading(depth: 2, g.name))
    for (j, r) in g.rules.enumerate() {
      blocks += _special-rule(r, 3, "rule " + str(j + 1) + " of group " + g.name)
    }
  }
  blocks.join(parbreak())
}

// --- the rulebook's common magic items --------------------------------------

// The six category sections of the rulebook's MAGIC ITEMS chapter, from
// `magic-items` in `src/core-rules.json`. The chapter's head and its rules for
// choosing items stay in the book's markup; the sections, their intros and
// their items are the data.
//
// `sections` are set in the order written, one per category, each its
// `category` - one of `MAGIC_ITEM_KINDS`, which also titles it - an optional
// `intro`, a list of blocks, and its `items`, at least one, each with a body.
// The first runs on from the chapter's opening rules, as `first:` sets it, and
// each later one places its own page break, so the file's order decides which
// runs on.
//
// An item is `magic-item`'s own arguments under their own names: `name`,
// `cost` and `body` always, and `type`, `only`, `bound`, `one-use` and
// `common` where the item has them, written in that order. A key left out is
// left out of the call, so the default applies and the item's metadata is the
// one the markup made. `bound` and the type vocabulary are left to
// `magic-item`, whose errors already name the item.
#let _MAGIC_ITEMS_KEYS = ("sections",)
#let _MAGIC_SECTION_KEYS = ("category", "intro", "items")
#let _MAGIC_ITEM_ARGS = ("type", "only", "bound", "one-use", "common")
#let _MAGIC_ITEM_KEYS = ("name", "cost") + _MAGIC_ITEM_ARGS + ("body",)

// A body's blocks with a paragraph break between, as a blank line was. Each
// block is made content, so a body of one string is content as the markup's
// was, and the item's metadata carries the same type.
#let _data-body(blocks, where) = {
  _lists-apart(blocks, where)
  blocks.map(b => [#_data-block(b, where)]).join(parbreak())
}

// `at` is the item's place in its section, which names it until its name can.
// `body` sets the rules text; an army book's takes the blocks only it has.
#let _magic-item-data(item, kind, at, body: _data-body) = {
  if _typeof(item) != dictionary {
    panic(at + ": an item must be a dictionary, not " + repr(_typeof(item)))
  }
  let where = if _typeof(item.at("name", default: none)) == str { "magic item " + item.name }
    else { at }
  _closed(item, _MAGIC_ITEM_KEYS, where)
  _need(item, "name", str, "a string", where)
  _need(item, "cost", int, "a number of points", where)
  if "type" in item and not (_typeof(item.type) == str or (_typeof(item.type) == array
      and item.type.all(t => _typeof(t) == str))) {
    panic(where + ": type must be a string or an array of strings, not " + repr(item.type))
  }
  if "only" in item { _need(item, "only", str, "a string", where) }
  for k in ("one-use", "common") {
    if k in item { _need(item, k, bool, "true or false", where) }
  }
  _need(item, "body", array, "an array of blocks", where)
  if item.body.len() == 0 { panic(where + ": body needs at least one block") }
  let args = (kind: kind)
  for k in _MAGIC_ITEM_ARGS {
    if k in item { args.insert(k, item.at(k)) }
  }
  magic-item(item.name, item.cost, body(item.body, where), ..args)
}

#let magic-items(data) = {
  if _typeof(data) != dictionary {
    panic("magic-items: the data must be a dictionary of sections, not "
      + repr(_typeof(data)))
  }
  _closed(data, _MAGIC_ITEMS_KEYS, "magic-items")
  _need(data, "sections", array, "an array of sections", "magic-items")
  // No sections would drop the chapter's items without a word.
  if data.sections.len() == 0 { panic("magic-items: sections needs at least one section") }
  let seen = ()
  let sections = ()
  for (i, s) in data.sections.enumerate() {
    let at = "magic-items: section " + str(i + 1)
    if _typeof(s) != dictionary {
      panic(at + " must be a dictionary of category, intro and items, not "
        + repr(_typeof(s)))
    }
    let where = if _typeof(s.at("category", default: none)) == str {
      "magic-items section " + s.category
    } else { at }
    _closed(s, _MAGIC_SECTION_KEYS, where)
    _need(s, "category", str, "one of " + MAGIC_ITEM_KINDS.join(", "), where)
    if s.category not in MAGIC_ITEM_KINDS {
      panic(where + ": category must be one of " + MAGIC_ITEM_KINDS.join(", "))
    }
    // A category set twice would print its heading twice, one list split in two.
    if s.category in seen {
      panic(where + ": category " + s.category
        + " is already a section; add its items there")
    }
    seen.push(s.category)
    if "intro" in s { _need(s, "intro", array, "an array of blocks", where) }
    _need(s, "items", array, "an array of items", where)
    if s.items.len() == 0 { panic(where + ": items needs at least one item") }
    let items = s.items.enumerate()
      .map(((j, item)) => _magic-item-data(item, s.category, where + ", item " + str(j + 1)))
    // `join` spreads each item's children into the body, but an item's own
    // paragraph breaks stay nested in its rules text, so `_records` still cuts
    // the body between items only.
    sections.push(magic-item-section(s.category, first: i == 0,
      intro: if "intro" in s { _data-body(s.intro, where) },
      items.join(parbreak())))
  }
  sections.join(parbreak())
}

// --- the rulebook's lores ---------------------------------------------------

// The rulebook's eight lores of magic, from `spells` in `src/core-rules.json`,
// each a chapter of its own after the magic items.
//
// `lores` are set in the order written, at least one, each its `title`, which
// heads its chapter, and its `spells`, at least one, each with a body. No two
// lores share a title, in any case, since the page prints it in capitals. A
// lore takes no `intro` here: none of the rulebook's has one.
//
// A spell is `spell`'s own arguments under their own names: `name`, `level`
// and `body` always, and `cast` where the spell has one, written in that
// order. A `cast` left out is left out of the call, so the spell's metadata is
// the one the markup made. The level vocabulary, and the casting value a
// numbered spell needs, are left to `spell`, whose errors already name it.
#let _SPELLS_KEYS = ("lores",)
#let _LORE_KEYS = ("title", "spells")
#let _SPELL_KEYS = ("name", "level", "cast", "body")

// `at` is the spell's place in its lore, which names it until its name can.
// `body` sets the rules text, as `_magic-item-data`'s does.
#let _spell-data(s, at, body: _data-body) = {
  if _typeof(s) != dictionary {
    panic(at + ": a spell must be a dictionary, not " + repr(_typeof(s)))
  }
  let where = if _typeof(s.at("name", default: none)) == str { "spell " + s.name }
    else { at }
  _closed(s, _SPELL_KEYS, where)
  _need(s, "name", str, "a string", where)
  if "level" not in s {
    panic(where + ": needs level, a number or one of " + SPELL_UNNUMBERED.join(", "))
  }
  if _typeof(s.level) not in (int, str) {
    panic(where + ": level must be a whole number or a string, not " + repr(_typeof(s.level)))
  }
  if "cast" in s { _need(s, "cast", str, "a string, as the source writes it", where) }
  _need(s, "body", array, "an array of blocks", where)
  if s.body.len() == 0 { panic(where + ": body needs at least one block") }
  let args = if "cast" in s { (cast: s.cast) } else { (:) }
  spell(s.name, s.level, body(s.body, where), ..args)
}

#let spells(data) = {
  if _typeof(data) != dictionary {
    panic("spells: the data must be a dictionary of lores, not " + repr(_typeof(data)))
  }
  _closed(data, _SPELLS_KEYS, "spells")
  _need(data, "lores", array, "an array of lores", "spells")
  // No lores would drop all eight chapters without a word.
  if data.lores.len() == 0 { panic("spells: lores needs at least one lore") }
  let seen = ()
  let lores = ()
  for (i, l) in data.lores.enumerate() {
    let at = "spells: lore " + str(i + 1)
    if _typeof(l) != dictionary {
      panic(at + " must be a dictionary of title and spells, not " + repr(_typeof(l)))
    }
    let where = if _typeof(l.at("title", default: none)) == str { "lore " + l.title }
      else { at }
    _closed(l, _LORE_KEYS, where)
    _need(l, "title", str, "a string", where)
    // A title set twice would print its chapter twice, one lore split in two;
    // compared as the page prints it, in capitals.
    let key = upper(l.title.trim())
    if key in seen {
      panic(where + ": the title is already a lore, as the page prints it;"
        + " add its spells there")
    }
    seen.push(key)
    _need(l, "spells", array, "an array of spells", where)
    if l.spells.len() == 0 { panic(where + ": spells needs at least one spell") }
    let body = l.spells.enumerate()
      .map(((j, s)) => _spell-data(s, where + ", spell " + str(j + 1)))
    lores.push(lore(l.title, body.join(parbreak())))
  }
  lores.join(parbreak())
}

// --- the rulebook's troop types ---------------------------------------------

// The twelve troop types of the rulebook's TROOP TYPES chapter, from
// `troop-types` in `src/core-rules.json`. The chapter's head, its opening
// paragraph and its four opening sections stay in the book's markup; the
// types are the data.
//
// `types` are set in the order written, at least one, each a level-2 heading
// of its `name`. No two types share a name, in any case, since the page prints
// it in capitals.
//
// A type holds its figures as values, and the values write the stock
// sentences the page prints, so each number has one copy:
//   ranks               5, or null for no RANKS section
//   fighting-rank       5, or 3 where it is three models; null where ranks is
//   supporting-attacks  1, 0 for none, (rider:, mount:,
//                       without-split-profile:), or null for no section
//   special-rules       ("Fear", ..), the rules every model has; may be empty
//   unit-strength       2, or one of (value: 4), (per-wound: 2) and
//                       (per-crew: 1), with plus-riders or plus-crew: true
//   line-of-sight       2, or (value: 3, ridden: 4)
//   split-profile       true, false or "ridden", data the page does not print
// The sentences name the type by its `name`, each word capitalised - "War
// Machines" - and a model by its `singular`, if it has one, or that name less
// one trailing "s": "War Machine". `singular` is printed as written.
// The sections print in one order whatever order they are written, as a
// unit's fields do: `intro`, RANKS, SUPPORTING ATTACKS, SPECIAL RULES, then
// `body`, the type's prose sections, each opened by a head, then UNIT STRENGTH
// and LINE OF SIGHT. `notes` holds, under a valued section's key, the blocks
// its values cannot say, set inside that section after its sentence.
//
// `whole-model` is a block only a type's `notes` and `body` take: Cavalry's
// list of the rules that, on rider or mount, the whole model has, set exactly
// as a `list` block. It prints as `special-rules` does and means the opposite
// - a rule in it is granted to nobody - so it is a kind of its own, which
// `extract/rule_nodes.py` reads by key.
//
// It emits headings, the same helpers and a paragraph break between blocks,
// as plain content, as `special-rules` does. The blank line after the call in
// the book is the break after the last block.
#let _TROOP_TYPES_KEYS = ("types",)
#let _TROOP_TYPE_KEYS = ("name", "singular", "split-profile", "intro", "ranks",
  "fighting-rank", "supporting-attacks", "special-rules", "body", "unit-strength",
  "line-of-sight", "notes")
#let _TROOP_NOTE_KEYS = ("ranks", "supporting-attacks", "special-rules", "unit-strength",
  "line-of-sight")
#let _TROOP_SUPPORT_KEYS = ("rider", "mount", "without-split-profile")
#let _TROOP_STRENGTH_BASES = ("value", "per-wound", "per-crew")
#let _TROOP_STRENGTH_KEYS = _TROOP_STRENGTH_BASES + ("plus-riders", "plus-crew")
#let _TROOP_SIGHT_KEYS = ("value", "ridden")
#let _TROOP_LISTS = ("whole-model",)
#let _NUMBER_WORDS = ("zero", "one", "two", "three", "four", "five", "six", "seven",
  "eight", "nine", "ten")

// A `whole-model` block is checked and set here, and any other goes to
// `_data-block`, so one outside a troop type is unknown there.
#let _troop-block(b, where) = {
  let kind = if _typeof(b) == dictionary { b.keys().find(k => k in _TROOP_LISTS) }
  if kind == none { return _data-block(b, where) }
  _closed(b, (kind,), where + ", " + kind)
  _need(b, kind, array, "an array of rule names", where)
  if b.at(kind).len() == 0 { panic(where + ": " + kind + " needs at least one rule") }
  for (i, it) in b.at(kind).enumerate() {
    let at = where + ": " + kind + " item " + str(i + 1)
    // A rule name, so no runs; a blank one would print as a bare bullet.
    if _typeof(it) != str { panic(at + " must be a string, not " + repr(_typeof(it))) }
    if it.trim() == "" { panic(at + " is empty") }
  }
  _data-block((list: b.at(kind)), where)
}

// A type's list of blocks under `key`, checked and set; `kinds` are the blocks
// that print as a list, `whole-model` among them where the list may hold one.
#let _troop-blocks(blocks, key, where, kinds: ("list",) + _TROOP_LISTS) = {
  if _typeof(blocks) != array {
    panic(where + ": " + key + " must be an array of blocks, not " + repr(_typeof(blocks)))
  }
  if blocks.len() == 0 { panic(where + ": " + key + " needs at least one block") }
  _lists-apart(blocks, where + ", " + key, kinds: kinds)
  let setter = if "whole-model" in kinds { _troop-block } else { _data-block }
  blocks.map(b => setter(b, where + ", " + key))
}

#let _whole(v, least) = _typeof(v) == int and v >= least

// A key the data must hold, null or not, and its test; `what` says what passes.
#let _troop-key(d, key, what, ok, where) = {
  if key not in d { panic(where + ": needs " + key + ", " + what) }
  if not ok(d.at(key)) {
    panic(where + ": " + key + " must be " + what + ", not " + repr(d.at(key)))
  }
}

// A name the sentences print, spaced as they would print it.
#let _troop-spacing(name, key, where) = {
  if name != name.trim() or name.contains("  ") {
    panic(where + ": " + key + " must have single spaces and none at either end")
  }
}

// A number as the stock sentences write it: "three", and 11 as "11".
#let _word(n) = if n < _NUMBER_WORDS.len() { _NUMBER_WORDS.at(n) } else { str(n) }
#let _attacks(n) = _word(n) + " supporting attack" + (if n == 1 { "" } else { "s" })

#let troop-types(data) = {
  if _typeof(data) != dictionary {
    panic("troop-types: the data must be a dictionary of types, not "
      + repr(_typeof(data)))
  }
  _closed(data, _TROOP_TYPES_KEYS, "troop-types")
  _need(data, "types", array, "an array of troop types", "troop-types")
  // No types would drop the chapter's twelve without a word.
  if data.types.len() == 0 { panic("troop-types: types needs at least one troop type") }
  let seen = ()
  let blocks = ()
  for (i, t) in data.types.enumerate() {
    let at = "troop-types: type " + str(i + 1)
    if _typeof(t) != dictionary {
      panic(at + " must be a dictionary of its name, values and blocks, not "
        + repr(_typeof(t)))
    }
    let where = if _typeof(t.at("name", default: none)) == str { "troop type " + t.name }
      else { at }
    _closed(t, _TROOP_TYPE_KEYS, where)
    _need(t, "name", str, "a string", where)
    // The sentences take their words from the name, which a blank one has none of.
    if t.name.trim() == "" { panic(at + ": name is empty") }
    _troop-spacing(t.name, "name", where)
    if "singular" in t {
      _need(t, "singular", str, "a string", where)
      if t.singular.trim() == "" { panic(where + ": singular is empty") }
      _troop-spacing(t.singular, "singular", where)
    }
    // A name set twice would print its heading twice, one type split in two;
    // compared as the page prints it, in capitals.
    let key = upper(t.name.trim())
    if key in seen {
      panic(where + ": the name is already a troop type; add its rules there")
    }
    seen.push(key)

    _troop-key(t, "split-profile", "true, false or \"ridden\"",
      v => v in (true, false, "ridden"), where)
    _troop-key(t, "ranks", "a whole number of at least 1, or null for no RANKS section",
      v => v == none or _whole(v, 1), where)
    if t.ranks == none {
      _troop-key(t, "fighting-rank", "null where ranks is null", v => v == none, where)
    } else {
      _troop-key(t, "fighting-rank", "a whole number of at least 1 where ranks is one",
        v => _whole(v, 1), where)
    }
    _troop-key(t, "supporting-attacks", "a whole number, a dictionary of "
      + _TROOP_SUPPORT_KEYS.join(", ") + ", or null for no SUPPORTING ATTACKS section",
      v => v == none or _whole(v, 0) or _typeof(v) == dictionary, where)
    let support = t.at("supporting-attacks")
    if _typeof(support) == dictionary {
      _closed(support, _TROOP_SUPPORT_KEYS, where + ", supporting-attacks")
      // A rider or a profile that makes none has no sentence that says so.
      for k in _TROOP_SUPPORT_KEYS {
        let least = if k == "mount" { 0 } else { 1 }
        _troop-key(support, k, "a whole number of at least " + str(least),
          v => _whole(v, least), where + ", supporting-attacks")
      }
    }
    _need(t, "special-rules", array, "an array of rule names, empty if there are none", where)
    let rules = t.at("special-rules")
    for (j, r) in rules.enumerate() {
      let at = where + ": special-rules item " + str(j + 1)
      if _typeof(r) != str { panic(at + " must be a string, not " + repr(_typeof(r))) }
      if r.trim() == "" { panic(at + " is empty") }
    }
    _troop-key(t, "unit-strength", "a whole number or a dictionary of "
      + _TROOP_STRENGTH_KEYS.join(", "), v => _whole(v, 0) or _typeof(v) == dictionary, where)
    let strength = t.at("unit-strength")
    if _typeof(strength) == dictionary {
      let at = where + ", unit-strength"
      _closed(strength, _TROOP_STRENGTH_KEYS, at)
      let bases = _TROOP_STRENGTH_BASES.filter(k => k in strength)
      if bases.len() != 1 {
        panic(at + ": needs exactly one of " + _TROOP_STRENGTH_BASES.join(", ") + ", not "
          + (if bases.len() == 0 { "none" } else { bases.join(" and ") }))
      }
      _troop-key(strength, bases.first(), "a whole number of at least 1",
        v => _whole(v, 1), at)
      for k in ("plus-riders", "plus-crew") {
        if k in strength { _need(strength, k, bool, "true or false", at) }
      }
    }
    _troop-key(t, "line-of-sight", "a whole number or a dictionary of value and ridden",
      v => _whole(v, 0) or _typeof(v) == dictionary, where)
    let sight = t.at("line-of-sight")
    if _typeof(sight) == dictionary {
      _closed(sight, _TROOP_SIGHT_KEYS, where + ", line-of-sight")
      for k in _TROOP_SIGHT_KEYS {
        _troop-key(sight, k, "a whole number", v => _whole(v, 0), where + ", line-of-sight")
      }
    }
    let notes = t.at("notes", default: (:))
    if "notes" in t {
      _need(t, "notes", dictionary, "a dictionary of blocks by section", where)
      _closed(notes, _TROOP_NOTE_KEYS, where + ", notes")
      // A note there would print under a head the values say the type has not.
      for (k, head) in (("ranks", "RANKS"), ("supporting-attacks", "SUPPORTING ATTACKS")) {
        if k in notes and t.at(k) == none {
          panic(where + ": notes." + k + " needs " + k + "; a null " + k + " has no " + head
            + " section")
        }
      }
    }
    let notes-of(k) = if k in notes { _troop-blocks(notes.at(k), "notes." + k, where) }
      else { () }
    // A note opening on a list would run on into the rules' list above it.
    if rules.len() > 0 and _typeof(notes.at("special-rules", default: none)) == array {
      _lists-apart(((list: rules),) + notes.at("special-rules"),
        where + ", notes.special-rules", kinds: ("list",) + _TROOP_LISTS)
    }
    let intro = if "intro" in t { _troop-blocks(t.intro, "intro", where, kinds: ("list",)) }
      else { panic(where + ": needs intro, an array of blocks") }
    let body = if "body" in t {
      let body = _troop-blocks(t.body, "body", where)
      // Its first section would otherwise print under SPECIAL RULES.
      if not (_typeof(t.body.first()) == dictionary and "head" in t.body.first()) {
        panic(where + ": body must open on a head block")
      }
      body
    } else { () }

    // `extract/rule_nodes.py` holds the same formulas; the two change together.
    let p = t.name.split(" ").map(w => upper(w.first()) + lower(w.slice(w.first().len())))
      .join(" ")
    let s = if "singular" in t { t.singular } else if p.ends-with("s") { p.slice(0, -1) }
      else { p }
    let a = if lower(s.first()) in ("a", "e", "i", "o", "u") { "An " + s } else { "A " + s }
    // A section is its head, its sentences and its notes, and is left out if
    // it has none of either.
    let section(k, head, lines) = {
      let n = notes-of(k)
      if lines.len() + n.len() == 0 { () } else { (namecost(head, ""),) + lines + n }
    }
    let ranks = if t.ranks == none { () } else {
      ("A unit of " + p + " is required to be " + _word(t.ranks)
        + " or more models wide in order to have a complete rank."
        + (if t.at("fighting-rank") == 5 { "" } else {
          (" In addition, their fighting rank is " + _word(t.at("fighting-rank"))
            + (if t.at("fighting-rank") == 1 { " model" } else { " models" })
            + " rather than five.")
        }),)
    }
    let support = if support == none { () }
      else if _typeof(support) == dictionary {
        (a + " model can make " + _attacks(support.rider) + " from the rider."
          + (if support.mount == 0 { " Mounts are not allowed to make supporting attacks." }
            else { " Mounts may make up to " + _attacks(support.mount) + "." })
          + " " + p + " without a split profile can make up to "
          + _attacks(support.at("without-split-profile")) + ".",)
      }
      else if support == 0 { (p + " cannot make supporting attacks.",) }
      else { (a + " model may make up to " + _attacks(support) + ".",) }
    let granted = if rules.len() == 0 { () } else {
      (p + " are subject to the following special rules:", _data-block((list: rules), where))
    }
    let strength = if _typeof(strength) == int {
      p + " have a Unit Strength of " + str(strength) + "."
    } else {
      let base = if "value" in strength { "of " + str(strength.value) }
        else if "per-wound" in strength {
          let k = strength.at("per-wound")
          if k == 1 { "equal to their starting number of Wounds" }
          else if k == 2 { "of double their original starting number of Wounds" }
          else { "of " + str(k) + " times their starting number of Wounds" }
        } else {
          let k = strength.at("per-crew")
          if k == 1 { "equal to their current number of crew" }
          else { "of " + str(k) + " times their current number of crew" }
        }
      (p + " have a Unit Strength " + base
        + (if strength.at("plus-crew", default: false) {
          (" (unless specified) and add the number of additional crew and/or mounts"
            + " purchased to their Unit Strength.")
        } else { "." })
        + (if strength.at("plus-riders", default: false) {
          " Ridden " + p + " add the number of riders to their Unit Strength."
        } else { "" }))
    }
    let sight = if _typeof(sight) == int {
      p + " have a Line of Sight value of " + str(sight) + "."
    } else {
      (p + " have a Line of Sight value of " + str(sight.value) + ". Ridden " + p
        + " have a Line of Sight value of " + str(sight.ridden) + ".")
    }
    blocks.push(heading(depth: 2, t.name))
    blocks += intro
    blocks += section("ranks", "RANKS", ranks)
    blocks += section("supporting-attacks", "SUPPORTING ATTACKS", support)
    blocks += section("special-rules", "SPECIAL RULES", granted)
    blocks += body
    blocks += section("unit-strength", "UNIT STRENGTH", (strength,))
    blocks += section("line-of-sight", "LINE OF SIGHT", (sight,))
  }
  blocks.join(parbreak())
}

// --- the rulebook's weapons and armour --------------------------------------

// The close combat weapons, missile weapons and armour of the rulebook's
// WEAPONS & ARMOUR chapter, from `weapons` in `src/core-rules.json`. The
// chapter's head, its opening paragraphs and WEAPON PROFILES stay in the
// book's markup, and so does ARTILLERY after them; the three sections are the
// data.
//
// The sections are `close-combat`, `missile` and `armour`, all three required
// and set in that order whatever order they are written, each a level-2
// heading of its fixed title over an optional `intro`, a list of blocks, and
// its `items`, at least one. A name is written in capitals, as the page prints
// it, and no two items in the file share one.
//
// An item is its `name`, its profile's values, its `special-rules`, and
// `marks` and `notes` where it has them, written in that order. The values
// write the table's cells, so each figure has one copy:
//   strength       3, a fixed Strength, or (user: 0) for "As user" and
//                  (user: 1) for "As user +1"; close combat and missile
//   range          (short: 16, long: 24) for 16/24"; missile only, since a
//                  close combat weapon's Range is Combat
//   combat         1 to 6, the save modifier, set with the basic save it gives,
//   missile        so 1 is "+1/6+"; armour only, and both required
//   special-rules  ("Volley Fire", ..), set one to a line; empty is set "-"
//   marks          (strength: 1, "Volley Fire": 2), the asterisks after a value
//                  or one of the item's rules, which its notes explain
//   notes          the blocks set after the table
//
// It emits headings, the same helpers and a paragraph break between blocks,
// as plain content, as `troop-types` does. The blank line after the call in
// the book is the break after the last block.
#let _WEAPON_SECTIONS = (
  close-combat: (title: "CLOSE COMBAT WEAPONS", noun: "close combat weapon",
    values: ("strength",), cols: ("Range", "Strength", "Special Rules")),
  missile: (title: "MISSILE WEAPONS", noun: "missile weapon",
    values: ("range", "strength"), cols: ("Range", "Strength", "Special Rules")),
  armour: (title: "ARMOUR", noun: "armour",
    values: ("combat", "missile"), cols: ("Combat", "Missile", "Special Rules")),
)
#let _WEAPON_SECTION_KEYS = ("intro", "items")

// An intro's or a note's blocks; a head there would print as one more item.
#let _weapon-blocks(blocks, key, where) = {
  let out = _troop-blocks(blocks, key, where, kinds: ("list",))
  if blocks.any(b => _typeof(b) == dictionary and "head" in b) {
    panic(where + ", " + key + ": a head would print as one more item, so " + key
      + " has none")
  }
  out
}

// One of an item's values, checked and printed as its cell prints it.
#let _weapon-value(item, key, where) = {
  if key == "strength" {
    _troop-key(item, key, "a whole number of at least 1, or (user: n) with n a whole"
      + " number of at least 0", v => _whole(v, 1) or _typeof(v) == dictionary, where)
    let v = item.strength
    if _typeof(v) == int { return str(v) }
    _closed(v, ("user",), where + ", strength")
    _troop-key(v, "user", "a whole number of at least 0", v => _whole(v, 0), where + ", strength")
    if v.user == 0 { "As user" } else { "As user +" + str(v.user) }
  } else if key == "range" {
    _troop-key(item, key, "a dictionary of short and long", v => _typeof(v) == dictionary, where)
    let r = item.range
    _closed(r, ("short", "long"), where + ", range")
    for k in ("short", "long") {
      _troop-key(r, k, "a whole number of at least 1", v => _whole(v, 1), where + ", range")
    }
    // The first range is the effective one and the second the maximum.
    if r.long <= r.short {
      panic(where + ": range long must be more than short, not " + str(r.short) + "/"
        + str(r.long) + "\"")
    }
    str(r.short) + "/" + str(r.long) + "\""
  } else {
    // The basic save is the modifier's, so it is derived and never stored.
    _troop-key(item, key, "a whole number from 1 to 6",
      v => _typeof(v) == int and v >= 1 and v <= 6, where)
    "+" + str(item.at(key)) + "/" + str(7 - item.at(key)) + "+"
  }
}

#let weapons(data) = {
  if _typeof(data) != dictionary {
    panic("weapons: the data must be a dictionary of close-combat, missile and armour, not "
      + repr(_typeof(data)))
  }
  _closed(data, _WEAPON_SECTIONS.keys(), "weapons")
  let seen = ()
  let blocks = ()
  for (key, sec) in _WEAPON_SECTIONS {
    _need(data, key, dictionary, "a dictionary of intro and items", "weapons")
    let s = data.at(key)
    let where = "weapons section " + key
    _closed(s, _WEAPON_SECTION_KEYS, where)
    _need(s, "items", array, "an array of items", where)
    // No items would drop the section's profiles without a word.
    if s.items.len() == 0 { panic(where + ": items needs at least one item") }
    blocks.push(heading(depth: 2, sec.title))
    if "intro" in s { blocks += _weapon-blocks(s.intro, "intro", where) }
    for (i, item) in s.items.enumerate() {
      let at = where + ": item " + str(i + 1)
      if _typeof(item) != dictionary {
        panic(at + " must be a dictionary of its name, values and rules, not "
          + repr(_typeof(item)))
      }
      let where = if _typeof(item.at("name", default: none)) == str { sec.noun + " " + item.name }
        else { at }
      _closed(item, ("name",) + sec.values + ("special-rules", "marks", "notes"), where)
      _need(item, "name", str, "a string", where)
      if item.name.trim() == "" { panic(at + ": name is empty") }
      _troop-spacing(item.name, "name", where)
      // Written as the page prints it; extract/to_typed.py's gear words keep only capitals.
      if item.name != upper(item.name) { panic(where + ": name must be in capitals") }
      // A name set twice would print two profiles for one item.
      if item.name in seen { panic(where + ": the name is already a weapon or armour") }
      seen.push(item.name)

      let printed = (:)
      for k in sec.values { printed.insert(k, _weapon-value(item, k, where)) }
      _need(item, "special-rules", array, "an array of rule names, empty if there are none", where)
      let rules = item.at("special-rules")
      let names = ()
      for (j, r) in rules.enumerate() {
        let at = where + ": special-rules item " + str(j + 1)
        if _typeof(r) != str { panic(at + " must be a string, not " + repr(_typeof(r))) }
        if r.trim() == "" { panic(at + " is empty") }
        _troop-spacing(r, "special-rules item " + str(j + 1), where)
        // Its asterisks come from marks, and `rule-lines` splits a cell at a comma
        // outside brackets, so either would print a name the data does not hold.
        if r.contains("*") { panic(at + ", " + r + ", has an asterisk; marks sets those") }
        let depth = 0
        for c in r.clusters() {
          if c == "(" { depth += 1 } else if c == ")" { depth -= 1 }
          if c == "," and depth == 0 { panic(at + ", " + r + ", is two rules; list each") }
        }
        if lower(r) in names { panic(at + ", " + r + ", is already in the list") }
        names.push(lower(r))
      }
      let marks = item.at("marks", default: (:))
      if "marks" in item {
        _need(item, "marks", dictionary, "a dictionary of asterisks by rule or value", where)
        if marks.len() == 0 { panic(where + ": marks needs at least one mark") }
        // The notes explain the asterisks; without them a mark explains nothing.
        if "notes" not in item { panic(where + ": marks need notes to explain them") }
        for (k, n) in marks {
          // A mark on nothing the item prints would point its note at nothing.
          if k not in rules and k not in sec.values {
            panic(where + ": marks." + k + " is none of its rules or values ("
              + (sec.values + rules).join(", ") + ")")
          }
          _troop-key(marks, k, "a whole number of at least 1", v => _whole(v, 1),
            where + ", marks")
        }
      }
      let star(k, cell) = cell + "*" * marks.at(k, default: 0)
      let notes = if "notes" in item { _weapon-blocks(item.notes, "notes", where) }
        else { () }

      // The same strings the markup passed, so `rule-lines` and its `cell`
      // metadata see what they saw.
      let cells = sec.values.map(k => star(k, printed.at(k)))
      if key == "close-combat" { cells = ("Combat",) + cells }
      cells.push(if rules.len() == 0 { "-" } else { rules.map(r => star(r, r)).join(", ") })
      blocks.push(namecost(item.name, ""))
      blocks.push(minitable(sec.cols, cells))
      blocks += notes
    }
  }
  blocks.join(parbreak())
}

// --- the rulebook's to-hit, to-wound and save charts ------------------------

// The to-hit, to-wound and save charts of the rulebook's SHOOTING and CLOSE
// COMBAT chapters, from `rolls` in `src/core-rules.json`. The section holds
// each chart as the formula it follows, never its cells: `roll-chart`
// computes every cell.
//
// Five tables, all required, each with its own inputs:
//   to-hit-combat    attacker and target, each a Weapon Skill, in `steps`
//   to-hit-shooting  ballistic-skill
//   to-wound         strength and toughness
//   save-modifier    strength
//   save             modifier
// A formula is `base`, 0 if left out, plus a whole-number coefficient on each
// input it names: (base: 4, toughness: 1, strength: -1) is 4 + T - S. A
// coefficient of 0 is left out rather than written.
// `steps` are to-hit-combat's formula: the score is that of the first step
// whose `when` formula is 0 or more, and the last step, with no `when`, is
// every other case. Each step's score is from 2 to 6 and above the one before.
// `print`, (1, 10), is the range of each input the page prints, on both axes
// of a grid alike. `at-least` and `at-most` clamp a save modifier or a save,
// and every save `print` reaches must come out from 2+ to 6+.
//
// A score is the roll needed on one open-ended scale, so "6+/3+" is 8, "n/a"
// is 12 and a modifier is plain arithmetic on it. The to-hit and to-wound
// tables say how a score outside 2 to 6 is rolled:
//   2 to 6    that or more
//   above 6   with `second-roll`, (to: 10, beyond: "as-last"), a 6 and then the
//             score less 5 or more, up to `to`; past it the score counts as
//             `to` with "as-last", and cannot succeed with "impossible".
//             Without, as 6: a natural 6 always succeeds
//   below 2   with `re-roll`, (to: -3), 2+ and a miss re-rolled needing the
//             score plus 5 or more, down to `to`; past it the score counts as
//             `to`. Without, as 2: a natural 1 always fails
// A grid cell prints one requirement, so a re-roll is never printed in one and
// to-hit-combat's steps never reach a second roll. The keys are taken on those
// tables all the same: they say what a modified score does, which the file
// states for anyone reading it, not for the page.
//
// The book calls `roll-chart` with a table's key where its chart goes, and
// to-hit-shooting's two ladders with `ladder:` "second-roll" and "re-roll".
// Each call checks the whole section, so an error anywhere in it stops the
// build.

// The die's arithmetic, not data: a 7 is a 6 and then a 2+, and a 1 a re-roll
// on 6+.
#let _ROLL_CARRY = 5

// Each table's inputs, the key holding its formula, its optional keys and the
// strings its charts print. A grid's rows are its first input and its columns
// its second, with `axes` its labels above and below; `labels` head the rows
// of a chart set across, and `head` is the header row of one set down.
#let _ROLL_TABLES = (
  to-hit-combat: (inputs: ("attacker", "target"), rule: "steps",
    optional: ("re-roll", "second-roll"),
    axes: ("TARGET'S WEAPON SKILL", "ATTACKER'S WEAPON SKILL")),
  to-hit-shooting: (inputs: ("ballistic-skill",), rule: "formula",
    optional: ("re-roll", "second-roll"),
    labels: ("Ballistic Skill", "To Hit score"),
    ladders: (
      second-roll: ("To Hit Score", "Requirement to Hit:"),
      re-roll: ("To Hit Score", "Requirement to Hit on re-roll:"),
    )),
  to-wound: (inputs: ("strength", "toughness"), rule: "formula",
    optional: ("re-roll", "second-roll"),
    axes: ("TARGET'S TOUGHNESS", "ATTACKER'S STRENGTH")),
  save-modifier: (inputs: ("strength",), rule: "formula",
    optional: ("at-least", "at-most"),
    head: ("Strength:", "Save modifier:")),
  save: (inputs: ("modifier",), rule: "formula",
    optional: ("at-least", "at-most"),
    head: ("Save modifier:", "Save:")),
)

// `str` writes a negative number with U+2212; the page prints a hyphen-minus.
#let _signed(n) = if n < 0 { "-" + str(-n) } else { str(n) }

#let _roll-int(d, key, least, most, where) = _troop-key(d, key,
  "a whole number from " + _signed(least) + " to " + _signed(most),
  v => _typeof(v) == int and v >= least and v <= most, where)

// A formula on `inputs`: whole numbers, at least one input, no coefficient of 0.
#let _roll-formula(f, inputs, where) = {
  if _typeof(f) != dictionary {
    panic(where + " must be a dictionary of base and coefficients, not " + repr(_typeof(f)))
  }
  _closed(f, ("base",) + inputs, where)
  for (k, c) in f {
    if _typeof(c) != int { panic(where + ": " + k + " must be a whole number, not " + repr(c)) }
    // A 0 would name an input the score does not depend on.
    if k != "base" and c == 0 { panic(where + ": " + k + " is 0; leave it out") }
  }
  if not inputs.any(k => k in f) {
    panic(where + " needs at least one of " + inputs.join(", "))
  }
}

// A formula's value where `at` holds the inputs.
#let _roll-value(f, at) = f.pairs().map(((k, c)) =>
  if k == "base" { c } else { c * at.at(k) }).sum()

#let _roll-table(data, key, spec) = {
  let where = "core-rules.json, rolls, " + key
  if key not in data { panic(where + ": the table is missing; all five are required") }
  let t = data.at(key)
  if _typeof(t) != dictionary {
    panic(where + " must be a dictionary of print and " + spec.rule + ", not " + repr(_typeof(t)))
  }
  _closed(t, ("print", spec.rule) + spec.optional, where)
  _need(t, "print", array, "(from, to)", where)
  let p = t.print
  if p.len() != 2 or p.any(v => _typeof(v) != int) or p.first() < 1 or p.first() > p.last() {
    panic(where + ": print must be two whole numbers, from and to, with 1 <= from <= to, not "
      + repr(p))
  }
  if spec.rule == "formula" {
    if "formula" not in t {
      panic(where + ": needs formula, a dictionary of base and coefficients")
    }
    _roll-formula(t.formula, spec.inputs, where + ", formula")
  } else {
    _need(t, "steps", array, "an array of steps", where)
    if t.steps.len() == 0 { panic(where + ": steps needs at least one step") }
    let last = none
    for (i, s) in t.steps.enumerate() {
      let at = where + ", step " + str(i + 1)
      if _typeof(s) != dictionary {
        panic(at + " must be a dictionary of score and when, not " + repr(_typeof(s)))
      }
      _closed(s, ("score", "when"), at)
      // A grid cell prints one requirement, so a step's score needs no other roll.
      _roll-int(s, "score", 2, 6, at)
      // The first step that holds is the score, so the best comes first.
      if last != none and s.score <= last {
        panic(at + ": score " + str(s.score) + " comes after " + str(last)
          + "; steps run from the lowest score up")
      }
      last = s.score
      if i == t.steps.len() - 1 {
        if "when" in s { panic(at + ": the last step is every other case, so it has no when") }
      } else {
        if "when" not in s { panic(at + ": needs when; only the last step is every other case") }
        _roll-formula(s.when, spec.inputs, at + ", when")
      }
    }
  }
  // Either roll needs from 2+ to 6+.
  if "re-roll" in t {
    _need(t, "re-roll", dictionary, "(to: n)", where)
    _closed(t.at("re-roll"), ("to",), where + ", re-roll")
    _roll-int(t.at("re-roll"), "to", 2 - _ROLL_CARRY, 6 - _ROLL_CARRY, where + ", re-roll")
  }
  if "second-roll" in t {
    _need(t, "second-roll", dictionary, "(to: n, beyond: ..)", where)
    let r = t.at("second-roll")
    _closed(r, ("to", "beyond"), where + ", second-roll")
    _roll-int(r, "to", 2 + _ROLL_CARRY, 6 + _ROLL_CARRY, where + ", second-roll")
    _troop-key(r, "beyond", "\"as-last\" or \"impossible\"",
      v => v in ("as-last", "impossible"), where + ", second-roll")
  }
  for k in ("at-least", "at-most") {
    if k in t { _troop-key(t, k, "a whole number", v => _typeof(v) == int, where) }
  }
  if "at-least" in t and "at-most" in t and t.at("at-least") > t.at("at-most") {
    panic(where + ": at-least " + _signed(t.at("at-least")) + " is above at-most "
      + _signed(t.at("at-most")))
  }
}

// A table's score for its inputs in order, clamped.
#let _roll-score(t, spec, ..vals) = {
  let at = (:)
  for (name, v) in spec.inputs.zip(vals.pos()) { at.insert(name, v) }
  let s = if spec.rule == "steps" {
    t.steps.find(s => "when" not in s or _roll-value(s.when, at) >= 0).score
  } else { _roll-value(t.formula, at) }
  if "at-least" in t { s = calc.max(s, t.at("at-least")) }
  if "at-most" in t { s = calc.min(s, t.at("at-most")) }
  s
}

#let _rolls-check(data) = {
  if _typeof(data) != dictionary {
    panic("core-rules.json, rolls: the data must be a dictionary of tables, not "
      + repr(_typeof(data)))
  }
  _closed(data, _ROLL_TABLES.keys(), "core-rules.json, rolls")
  for (key, spec) in _ROLL_TABLES { _roll-table(data, key, spec) }
  // A save is rolled on one die, and nothing else bounds it: a sign slipped or
  // an `at-least` left out would print a 0+ or a 12+.
  let t = data.save
  for m in range(t.print.first(), t.print.last() + 1) {
    let s = _roll-score(t, _ROLL_TABLES.save, m)
    if s < 2 or s > 6 {
      panic("core-rules.json, rolls, save: a modifier of +" + str(m) + " gives a save of "
        + _signed(s) + "+; a save is from 2+ to 6+")
    }
  }
}

// A score as it is rolled: 2 to 6, above 6 for a second roll, below 2 for a
// re-roll, or none where it cannot succeed.
#let _rolled(t, s) = {
  if s > 6 {
    if "second-roll" not in t { return 6 }
    let r = t.at("second-roll")
    if s <= r.to { s } else if r.beyond == "as-last" { r.to } else { none }
  } else if s < 2 {
    if "re-roll" in t { calc.max(s, t.at("re-roll").to) } else { 2 }
  } else { s }
}

// A grid cell has room for one requirement, so a re-roll's is not printed.
#let _roll-cell(t, s) = {
  let s = _rolled(t, s)
  if s == none { "n/a" }
  else if s > 6 { "6+/" + str(s - _ROLL_CARRY) + "+" }
  else { str(calc.max(s, 2)) + "+" }
}

#let roll-chart(data, key, ladder: none) = {
  if _typeof(key) != str or key not in _ROLL_TABLES {
    panic("roll-chart: unknown table " + repr(key) + " (known: "
      + _ROLL_TABLES.keys().join(", ") + ")")
  }
  _rolls-check(data)
  let spec = _ROLL_TABLES.at(key)
  let t = data.at(key)
  let span = range(t.print.first(), t.print.last() + 1)
  let score(..vals) = _roll-score(t, spec, ..vals)

  if ladder != none {
    let ladders = spec.at("ladders", default: (:))
    if ladders.len() == 0 {
      panic("roll-chart, " + key + ": takes no ladder; only to-hit-shooting has them")
    }
    if _typeof(ladder) != str or ladder not in ladders {
      panic("roll-chart, " + key + ": unknown ladder " + repr(ladder) + " (known: "
        + ladders.keys().join(", ") + ")")
    }
    if ladder not in t {
      panic("roll-chart, " + key + ": the " + ladder + " ladder needs " + ladder
        + " in core-rules.json, rolls")
    }
    let r = t.at(ladder)
    let rows = if ladder == "second-roll" {
      let label(s) = if s == r.to and r.beyond == "as-last" { str(s) + "+" } else { str(s) }
      let rows = range(2 + _ROLL_CARRY, r.to + 1).map(s =>
        (label(s), "6 followed by a " + str(s - _ROLL_CARRY) + "+"))
      if r.beyond == "impossible" { rows.push((str(r.to + 1) + "+", "n/a")) }
      rows
    } else {
      range(1, r.to - 1, step: -1).map(s =>
        (_signed(s) + (if s == r.to { " or less" } else { "" }), str(s + _ROLL_CARRY) + "+"))
    }
    return chart((ladders.at(ladder),) + rows)
  }

  if "axes" in spec {
    let head = ("",) + span.map(str)
    let rows = span.map(r => (str(r),) + span.map(c => _roll-cell(t, score(r, c))))
    // One unbreakable block, at the labels' own spacing, so an axis label is
    // never left at the foot of a page with its grid on the next.
    return block(breakable: false, above: 0.3em, below: 0.3em,
      [#chartlabel(spec.axes.first()) #chart((head,) + rows) #chartlabel(spec.axes.last())])
  }
  let rows = if key == "to-hit-shooting" {
    // The score before it is rolled; the two ladders set out how it is rolled.
    ((spec.labels.first(),) + span.map(str),
     (spec.labels.last(),) + span.map(b => _signed(score(b))))
  } else if key == "save" {
    (spec.head,) + span.map(m => ("+" + str(m), _signed(score(m)) + "+"))
  } else {
    let cell(v) = if v == 0 { "-" } else if v < 0 { _signed(v) } else { "+" + str(v) }
    (spec.head,) + span.map(s => (str(s), cell(score(s))))
  }
  chart(rows)
}

// --- the rulebook's army composition ----------------------------------------

// The army composition limits of the rulebook's CHOOSING YOUR ARMY chapter and
// its DUPLICATE CHOICES chart, from `composition` in `src/core-rules.json`.
// The section holds the limits as values and the chart as the formula it
// follows, never its cells: `composition` writes every sentence and every
// cell from them.
//
// Six keys, all required:
//   characters, core,  the share of the army's points the category takes:
//   special, rare      `min` and `max`, each optional, whole percentages from
//                      1 to 100. Without `max` the page says there is none
//   cost-limit         (max: n), the most one character or unit may cost, as a
//                      whole percentage of the army's points
//   duplicates         the chart: `band`, the points in one row; `print`,
//                      (from, to), the rows printed, counted in bands from 0;
//                      and `special` and `rare`, its two columns
// A column is a `formula` on `bands`, the number of full bands in the game's
// size, written as `rolls` writes one, and an optional `at-least`: with a
// band of 1000, 2500 points is 2 bands, and Rare's (base: -1, bands: 1) with
// at-least 1 allows one of each Rare unit there. Every limit printed is 1 or
// more. The chart's last row prints the `bands` coefficient as what each band
// past it adds, so the coefficient is 1 or more and `at-least` no longer
// raises the limit at the last row printed.
//
// The book calls `composition` with a key where its sentences or chart go.
// Each call checks the whole section, so an error anywhere in it stops the
// build.

// Each category, by key, and the name its sentences print.
#let _COMPOSITION_CATEGORIES = (
  characters: "Characters",
  core: "Core units",
  special: "Special units",
  rare: "Rare units",
)
#let _COMPOSITION_KEYS = _COMPOSITION_CATEGORIES.keys() + ("cost-limit", "duplicates")
// The duplicates chart's columns, in the order its header names them.
#let _COMPOSITION_COLUMNS = ("special", "rare")

// A key of the section, there and a dictionary.
#let _composition-part(data, key, what) = {
  let where = "core-rules.json, composition, " + key
  if key not in data { panic(where + ": missing; all six keys are required") }
  let d = data.at(key)
  if _typeof(d) != dictionary {
    panic(where + " must be a dictionary of " + what + ", not " + repr(_typeof(d)))
  }
  d
}

// The duplicates chart's row `b` bands in, as the points it spans.
#let _composition-span(d, b) = str(b * d.band) + "-" + str((b + 1) * d.band - 1)

// A column's limit at `b` full bands, before `at-least` and after it.
#let _composition-raw(col, b) = _roll-value(col.formula, (bands: b))
#let _composition-limit(col, b) = {
  let v = _composition-raw(col, b)
  if "at-least" in col { calc.max(v, col.at("at-least")) } else { v }
}

#let _composition-check(data) = {
  if _typeof(data) != dictionary {
    panic("core-rules.json, composition: the data must be a dictionary of limits, not "
      + repr(_typeof(data)))
  }
  _closed(data, _COMPOSITION_KEYS, "core-rules.json, composition")
  let mins = (:)
  for key in _COMPOSITION_CATEGORIES.keys() {
    let where = "core-rules.json, composition, " + key
    let c = _composition-part(data, key, "min and max")
    _closed(c, ("min", "max"), where)
    for k in ("min", "max") { if k in c { _roll-int(c, k, 1, 100, where) } }
    if "min" in c and "max" in c and c.min > c.max {
      panic(where + ": min " + str(c.min) + "% is above max " + str(c.max) + "%")
    }
    if "min" in c { mins.insert(key, c.min) }
  }
  // Every minimum has to be met at once, out of the one army.
  let total = mins.values().sum(default: 0)
  if total > 100 {
    panic("core-rules.json, composition, " + mins.keys().join(", ") + ": the minimums add up to "
      + str(total) + "%, more than the army's 100%")
  }

  let c = _composition-part(data, "cost-limit", "max")
  _closed(c, ("max",), "core-rules.json, composition, cost-limit")
  _roll-int(c, "max", 1, 100, "core-rules.json, composition, cost-limit")

  let where = "core-rules.json, composition, duplicates"
  let d = _composition-part(data, "duplicates", "band, print, special and rare")
  _closed(d, ("band", "print") + _COMPOSITION_COLUMNS, where)
  _troop-key(d, "band", "a whole number of at least 1", v => _whole(v, 1), where)
  _need(d, "print", array, "(from, to)", where)
  let p = d.print
  if p.len() != 2 or p.any(v => _typeof(v) != int) or p.first() < 0 or p.first() > p.last() {
    panic(where + ": print must be two whole numbers, from and to, with 0 <= from <= to, not "
      + repr(p))
  }
  for key in _COMPOSITION_COLUMNS {
    let at = where + ", " + key
    if key not in d { panic(at + ": the column is missing; both are required") }
    let col = d.at(key)
    if _typeof(col) != dictionary {
      panic(at + " must be a dictionary of formula and at-least, not " + repr(_typeof(col)))
    }
    _closed(col, ("formula", "at-least"), at)
    if "formula" not in col { panic(at + ": needs formula, a dictionary of base and bands") }
    // A limit does not fall as the game grows, and the last row prints this as +n.
    let n = if _typeof(col.formula) == dictionary { col.formula.at("bands", default: none) }
    if _typeof(n) == int and n < 1 {
      panic(at + ", formula: bands is " + _signed(n) + "; a limit grows with the game, by 1 or more")
    }
    _roll-formula(col.formula, ("bands",), at + ", formula")
    if "at-least" in col {
      _troop-key(col, "at-least", "a whole number of at least 1", v => _whole(v, 1), at)
    }
    for b in range(p.first(), p.last() + 1) {
      let v = _composition-limit(col, b)
      if v < 1 {
        panic(where + ": " + key + " at " + _composition-span(d, b) + " points comes out "
          + _signed(v) + "; a limit is 1 or more")
      }
    }
    // Past the chart a limit grows by its coefficient alone, so `at-least` must be spent.
    if "at-least" in col and _composition-raw(col, p.last()) < col.at("at-least") {
      panic(where + ": " + key + " at-least still holds at " + _composition-span(d, p.last())
        + " points, so the chart's last row would be wrong; print further")
    }
  }
}

#let composition(data, key) = {
  if _typeof(key) != str or key not in _COMPOSITION_KEYS {
    panic("composition: unknown key " + repr(key) + " (known: "
      + _COMPOSITION_KEYS.join(", ") + ")")
  }
  _composition-check(data)

  if key in _COMPOSITION_CATEGORIES {
    let c = data.at(key)
    let label = _COMPOSITION_CATEGORIES.at(key)
    let paras = ()
    if "min" in c {
      paras.push("You must spend a minimum of " + str(c.min) + "% of your points on " + label + ".")
    }
    if "max" in c {
      paras.push("You can spend up to " + str(c.max) + "% of your points on " + label + ".")
    } else {
      let unlike = _COMPOSITION_CATEGORIES.keys().filter(k => k != key)
        .all(k => "max" in data.at(k))
      paras.push((if unlike { "Unlike other types of units, there" } else { "There" })
        + " is no maximum to the proportion of your points that you can spend on "
        + label + ".")
    }
    return paras.join(parbreak())
  }
  if key == "cost-limit" {
    return ("No single character or unit in your army may cost more than "
      + str(data.at("cost-limit").max) + "% of your total points.")
  }
  let d = data.duplicates
  let cols = _COMPOSITION_COLUMNS.map(k => d.at(k))
  let rows = (("Points Level:", "Special Units:", "Rare Units:"),)
  for b in range(d.print.first(), d.print.last() + 1) {
    rows.push((_composition-span(d, b),) + cols.map(col => str(_composition-limit(col, b))))
  }
  rows.push(("Each +" + str(d.band),) + cols.map(col => "+" + str(col.formula.bands)))
  chart(rows)
}

// Content as the plain text it prints, for a check that reads a sentence the book writes.
#let _plain(c) = {
  if _typeof(c) == str { c } else if c.has("text") { c.text }
  else if c.has("children") { c.children.map(_plain).sum(default: "") }
  else if c.has("body") { _plain(c.body) } else if c.has("child") { _plain(c.child) }
  else if c.func() == [ ].func() { " " } else { "" }
}

// The example under the DUPLICATE CHOICES chart, set as a note: the book writes it, and
// at each points level it names, the one special and one rare unit it allows must be
// what `composition` gives, or the rulebook does not compile.
#let duplicates-example(data, body) = {
  _composition-check(data)
  let d = data.duplicates
  let text = _plain(body)
  // A points level as the example writes it, "2500 points" or "2,500 points".
  let levels = text.matches(regex("\\b(\\d[\\d,]*) points\\b"))
  if levels.len() == 0 {
    panic("rulebook, the DUPLICATE CHOICES example: it names no points level to hold to "
      + "core-rules.json's composition")
  }
  for (i, m) in levels.enumerate() {
    let part = text.slice(m.end, if i + 1 < levels.len() { levels.at(i + 1).start } else { text.len() })
    let points = int(m.captures.first().replace(",", ""))
    for key in _COMPOSITION_COLUMNS {
      let want = _composition-limit(d.at(key), calc.quo(points, d.band))
      let f = part.match(regex("(?i)\\b(\\w+) of (?:the same|each) " + key + " unit\\b"))
      let got = if f != none { _NUMBER_WORDS.position(w => w == lower(f.captures.first())) }
      if got != want {
        panic("rulebook, the DUPLICATE CHOICES example: at " + str(points) + " points it allows "
          + (if f == none { "no number" } else { f.captures.first() }) + " of one " + key
          + " unit, where core-rules.json's composition gives " + _word(want))
      }
    }
  }
  note(body)
}

// --- document ---------------------------------------------------------------

// `side` and `size` are the two dials of the measure, and every book in the
// corpus - the rulebook included - takes the defaults. The source books are set
// in 10pt Times inside 2cm margins, and the defaults are those two. Libertinus
// sets tighter than Times, so the line runs a few characters longer than the
// source's; that is accepted so the type sits at the size the source printed.
// The rulebook used to widen `side` for its one-column prose; it now shares
// the army books' page so the two read as one set.
#let book(title: "", side: 2.0cm, size: 10pt, body) = {
  set document(title: title)
  set page(
    paper: "a4",
    margin: (x: side, top: PAGE_MARGIN.top, bottom: PAGE_MARGIN.bottom),
    background: image("/assets/images/parchment.jpg", width: 100%, height: 100%),
    footer: context align(center, text(size: 10.5pt, fill: ink)[
      #counter(page).display()
    ]),
  )
  set text(font: body-font, size: size, fill: ink, lang: "en", hyphenate: true)
  // Off deliberately. Generated books pass their text as string literals, which
  // Typst never substitutes; a hand-written book passes markup, which it would.
  // Leaving it on would curl every apostrophe in text the colophon promises is
  // reproduced, and the word-bag gate cannot see punctuation change.
  set smartquote(enabled: false)
  // A blank line in the source is a paragraph break, and it is set a shade
  // wider than a line break so the eye can find where one point ends and the
  // next begins: 1em against 0.62em of leading is a third of a line more. A
  // block that names its own `above` or `below` keeps that gap, whatever a
  // paragraph beside it would bring, so this widens the space between
  // paragraphs and nothing else.
  set par(justify: true, leading: 0.62em, spacing: 1em)
  set heading(numbering: none)
  // The contents page: a chapter's line is set a half-point above the body and
  // bold, so the six sections under MAGIC ITEMS read as its children.
  show outline.entry.where(level: 1): set text(size: 10.5pt, weight: "bold")
  show outline: it => contents(
    title: if it.title == auto { [Contents] } else { it.title },
    depth: it.depth,
  )
  set list(marker: text(fill: hair)[•], indent: 0.5em, body-indent: 0.45em)
  show list: set block(above: 0.55em, below: 0.75em)
  set table(gutter: 0pt)

  // `width: 100%` is what makes `align(center)` mean the page. A block sizes to
  // its content unless told otherwise, so this one shrank to its widest child -
  // the rule beneath the title - and centred the title within that, hard
  // against the left margin; a title wider than the rule pushed the box wider
  // still and set itself flush left. Every chapter opening in the corpus was
  // centred on 189pt of a 595pt page. The rule takes the whole measure, as the
  // one beneath a level-2 heading does.
  //
  // In a page set in columns the title is floated to the head of the page in
  // the page's own scope, so it spans both columns as a chapter title should;
  // the break comes first so the float lands on the chapter's page and not
  // atop the tail of the one before.
  let title(it) = block(width: 100%, below: 1.1em, {
      // Both off for the reasons `namecost` has them off, which a chapter title
      // needed just as much and never had. Justification would space a title
      // that runs to two lines right across the measure, VIRTUES OF THE
      // CHIVALRIC / KNIGHT set as though it were a paragraph. And hyphenation
      // breaks a display title mid-word: three of Warriors of Chaos's chapters
      // opened KHORNE SPECIAL CHARAC- / TERS. Off, a title too long for the
      // measure breaks at a space, where a reader would break it.
      set par(justify: false)
      align(center)[
        #text(size: 30pt, weight: "bold", tracking: 0.11em, hyphenate: false)[#upper(it.body)]
        #v(-0.3em)
        #line(length: 100%, stroke: 1pt + hair)
      ]
    })
  show heading.where(level: 1): it => context {
    pagebreak(weak: true)
    if page.columns > 1 {
      place(top + center, scope: "parent", float: true, clearance: 1.1em,
        title(it))
    } else {
      title(it)
    }
  }

  //
  // Hyphenation off, as it is for a chapter title and for the same reason: a
  // heading too long for its column - THE MOVEMENT PHASE SEQUENCE in the
  // rulebook's - breaks at a space, not at SE-QUENCE. Justification off with
  // it, so the first line of a two-line heading is not spaced out across the
  // measure.
  show heading.where(level: 2): it => block(
    above: 1.9em, below: 0.5em, sticky: true,
  )[
    #set par(justify: false)
    #text(size: 14.5pt, weight: "bold", tracking: 0.05em, hyphenate: false)[#upper(it.body)]
    #v(-0.52em)
    #line(length: 100%, stroke: 0.6pt + hair)
  ]

  // Third tier, used only by the core rulebook: no rule beneath it, so the
  // hierarchy stays legible against the level-2 headings. The gaps above the
  // three tiers step down - 1.9em, 1.6em, RUNIN_GAP - so a heading stands off
  // the text above it by more than a paragraph break does, and by more the
  // higher its tier.
  show heading.where(level: 3): it => block(
    above: 1.6em, below: 0.35em, sticky: true,
    {
      set par(justify: false)
      text(size: 10.5pt, weight: "bold", tracking: 0.04em, hyphenate: false)[#upper(it.body)]
    },
  )

  body
}

// --- the army books' data ---------------------------------------------------

// An army book's `src/<slug>.json`, as docs/faction-source.md sets it out, set by `faction`.

#let _FACTION_KEYS = ("meta", "chapters", "credits")
#let _FACTION_META_KEYS = ("slug", "army", "version", "align", "cover", "based-on")
#let _CHAPTER_KEYS = (
  special-rules: ("kind", "title", "intro", "rules"),
  lore: ("kind", "title", "intro", "spells"),
  upgrades: ("kind", "title", "intro", "prose", "upgrades", "groups"),
  magic-items: ("kind", "title", "intro", "sections"),
  units: ("kind", "title", "category", "solo", "units"),
)
// The army-list slots; a `special-characters` chapter is solo unless it says `solo: false`.
#let UNIT_CATEGORIES = ("characters", "lords", "heroes", "mounts", "core", "special",
  "rare", "special-characters")
#let _F_RUN_KEYS = _RUN_KEYS + ("runin",)
#let _F_BLOCK_KEYS = (
  rule: ("rule", "body"),
  weapon: ("weapon",),
  armour: ("armour",),
  spell: ("spell",),
  chart-label: ("chart-label",),
  list: ("list", "tight"),
)
#let _F_PROFILES = (
  weapon: (cols: ("Range", "Strength", "Special Rules"), keys: ("range", "strength")),
  armour: (cols: ("Combat", "Missile", "Special Rules"), keys: ("combat", "missile")),
)
// The fields a unit writes as a list of names, as a string, and as a body.
#let _NAME_FIELDS = ("equipment", "special-rules")
#let _BODY_FIELDS = ("magic-items", "upgrades", "notes")
#let _UNIT_DATA_KEYS = (("name", "subtitle", "compact", "profiles") + _UNIT_KEYS
  + _UNIT_KEYS.map(k => k + "-body") + ("limits", "order", "labels"))
// A line as printed, then its typed keys (docs/faction-source.md), which print nothing.
#let _OPTION_KEYS = ("text", "cost", "per", "choices", "options", "kind", "name", "role",
  "slot", "select", "min", "max", "every-models", "applies-to", "condition", "replaces",
  "rule", "unit", "level", "level-delta", "limit", "item-types", "families", "family")
// What an option group is (docs/faction-source.md), one on every group line.
#let OPTION_KINDS = ("equipment", "mount", "command", "magic-standard", "magic-items",
  "battle-standard", "wizard-level", "faction-upgrade", "special-rule", "upgrade")
// The keys a menu's head, a line on its own and a menu's choice each may not take.
#let _OPTION_NOT_ON = (
  head: ("name", "every-models", "rule", "unit", "level", "level-delta"),
  single: ("select", "slot"),
  choice: ("kind", "role", "slot", "select", "min", "limit", "item-types", "families", "family"),
)
#let _OPTION_PLACES = (head: "a menu's head", single: "a line with no choices",
  choice: "a menu's choice")
// The keys only the lines of some kinds take, a menu's choices taking its kind.
#let _OPTION_KIND_KEYS = (
  role: ("command",), slot: ("equipment",),
  limit: ("magic-standard", "magic-items", "faction-upgrade"),
  item-types: ("magic-items",), families: ("magic-items",), family: ("faction-upgrade",),
  unit: ("mount",), level: ("wizard-level",), level-delta: ("wizard-level",),
  rule: ("special-rule", "upgrade"),
)
#let _OPTION_ROLES = ("champion", "musician", "standard-bearer")
// Text as a regex that matches it literally.
#let _regex-escape(t) = t.clusters().map(c => if c in "\\.^$|?*+()[]{}" { "\\" + c } else { c }).join()

// A rule's name as a reference to it: a bracketed parameter, case and a leading "The" aside.
#let _rule-key(name) = {
  lower(name.replace(regex("\\s*\\([^)]*\\)"), "").trim()).replace(regex("^the\\s+"), "")
}
// Whether `name` is one of the folded rule names `rules`, read singular or plural too.
#let _rule-known(name, rules) = {
  let b = _rule-key(name)
  let one = if b.ends-with("ies") { b.slice(0, -3) + "y" }
    else if b.ends-with("s") and not b.ends-with("ss") { b.slice(0, -1) } else { b }
  (b, one, b + "s").any(k => k in rules)
}
// The kinds whose line on its own has a name by default, its kind's or its role's.
#let _OPTION_NAMED = ("battle-standard", "magic-standard", "magic-items", "command")
#let _OPTION_SLOTS = ("melee-weapon", "missile-weapon", "armour", "shields", "equipment")
// A unit's limits, each type and the keys it takes (docs/faction-source.md).
#let _LIMIT_KEYS = (
  max: ("type", "max", "profile"),
  limited: ("type", "min", "max", "per-points"),
  per-slot: ("type", "per-slot", "section"),
  ratio: ("type", "requires", "requires-names", "requires-any", "requires-rule"),
  general: ("type", "must-be-general", "may-be-general"),
  handlers: ("type", "handlers", "profile"),
)

#let _is-block(b, key) = _typeof(b) == dictionary and key in b

// An array of names, every one of them set.
#let _names(v, what, where) = {
  if _typeof(v) != array or not v.all(n => _typeof(n) == str and n.trim() != "") {
    panic(where + ": " + what + " must be an array of names, not " + repr(v))
  }
  v
}

// A list item: a line, a line of runs, or a line over a nested list.
#let _f-item(it, at) = {
  if _typeof(it) == str {
    if it.trim() == "" { panic(at + " is empty") }
    list.item(it)
  } else if _typeof(it) == array {
    list.item(_runs(it, at, keys: _F_RUN_KEYS))
  } else if _typeof(it) == dictionary {
    _closed(it, ("text", "items"), at)
    if "text" not in it or _typeof(it.text) not in (str, array) {
      panic(at + ": needs text, a string or an array of runs")
    }
    _need(it, "items", array, "an array of items", at)
    if it.items.len() == 0 { panic(at + ": items needs at least one item") }
    let text = if _typeof(it.text) == str { it.text } else { _runs(it.text, at, keys: _F_RUN_KEYS) }
    list.item([#text#it.items.enumerate().map(((j, s)) =>
      _f-item(s, at + ", item " + str(j + 1))).join()])
  } else {
    panic(at + " must be a string, an array of runs or (text: .., items: ..), not "
      + repr(_typeof(it)))
  }
}

// One block of an army book's body; `body` is `_f-body`, for a spell's own body.
#let _f-block(b, where, body) = {
  if _typeof(b) == array { return _runs(b, where, keys: _F_RUN_KEYS) }
  if _typeof(b) != dictionary { return _data-block(b, where) }
  let kind = b.keys().find(k => k in _F_BLOCK_KEYS)
  if kind == none {
    if b.keys().any(k => k in _BLOCK_KEYS) { return _data-block(b, where) }
    panic(where + ": unknown block " + b.keys().join(", ") + " (known: "
      + (_BLOCK_KEYS.keys() + _F_BLOCK_KEYS.keys()).join(", ") + ")")
  }
  _closed(b, _F_BLOCK_KEYS.at(kind), where + ", " + kind)
  if kind == "list" {
    _need(b, "list", array, "an array of items", where)
    if b.list.len() == 0 { panic(where + ": list needs at least one item") }
    if "tight" in b { _need(b, "tight", bool, "true or false", where) }
    // A paragraph break between items sets a list loose, as a blank line did.
    b.list.enumerate().map(((i, it)) => _f-item(it, where + ": list item " + str(i + 1)))
      .join(if b.at("tight", default: true) { none } else { parbreak() })
  } else if kind in _F_PROFILES {
    let spec = _F_PROFILES.at(kind)
    let at = where + ", " + kind
    _need(b, kind, dictionary, "a dictionary of " + spec.keys.join(", ")
      + " and special-rules", where)
    let p = b.at(kind)
    _closed(p, spec.keys + ("special-rules",), at)
    for k in spec.keys { _need(p, k, str, "a string, as printed", at) }
    let rules = _names(p.at("special-rules", default: none), "special-rules", at)
    minitable(spec.cols, spec.keys.map(k => p.at(k))
      + (if rules.len() == 0 { "-" } else { rules.join(", ") },))
  } else if kind == "spell" {
    _need(b, "spell", dictionary, "a spell", where)
    _spell-data(b.spell, where + ", spell", body: body)
  } else if kind == "chart-label" {
    _need(b, "chart-label", str, "a string", where)
    chartlabel(b.at("chart-label"))
  } else {
    panic(where + ", rule " + repr(b.rule) + ": a rule block belongs in a unit's field body")
  }
}

// A body's blocks a paragraph apart; with `rules`, a run of rule blocks is one list.
#let _f-body(blocks, where, rules: false) = {
  let listing(b) = _is-block(b, "list") or _is-block(b, "rule")
  for i in range(1, blocks.len()) {
    let (a, b) = (blocks.at(i - 1), blocks.at(i))
    if listing(a) and listing(b) and not (_is-block(a, "rule") and _is-block(b, "rule")) {
      panic(where + ": two lists in a row print as one; put their items in one list block")
    }
  }
  let out = ()
  let named = ()
  for b in blocks {
    if rules and _is-block(b, "rule") {
      _closed(b, _F_BLOCK_KEYS.rule, where + ", rule")
      _need(b, "rule", str, "a string", where + ", rule")
      _need(b, "body", array, "an array of blocks", where + ", rule " + b.rule)
      named.push([*#b.rule:* #_f-body(b.body, where + ", rule " + b.rule)])
    } else {
      if named.len() > 0 { out.push(list(..named)); named = () }
      out.push([#_f-block(b, where, _f-body)])
    }
  }
  if named.len() > 0 { out.push(list(..named)) }
  out.join(parbreak())
}

// A unit field's body: rules alone pass as `rule(..)` records, as the markup wrote them.
#let _f-field-body(blocks, where) = {
  if _typeof(blocks) != array or blocks.len() == 0 {
    panic(where + ": must be an array of blocks, at least one")
  }
  if blocks.all(b => _is-block(b, "rule")) {
    blocks.map(b => {
      _closed(b, _F_BLOCK_KEYS.rule, where + ", rule")
      _need(b, "rule", str, "a string", where + ", rule")
      _need(b, "body", array, "an array of blocks", where + ", rule " + b.rule)
      rule(b.rule, _f-body(b.body, where + ", rule " + b.rule))
    })
  } else {
    _f-body(blocks, where, rules: true)
  }
}

// The price an option line ends on, in the one wording every line takes.
#let _price(cost, per) = {
  if cost == 0 { return "free" }
  ("+" + str(cost) + (if cost <= 1 { " point" } else { " points" })
    + (if per != none { "/" + per } else { "" }))
}

// An option line's typed keys; `ctx` holds the names they refer to, `menu` the kind of
// the menu a choice is under.
#let _f-option-keys(o, ctx, menu, at) = {
  let place = if menu != none { "choice" } else if "choices" in o { "head" } else { "single" }
  let kind = if menu != none { menu } else {
    _need(o, "kind", str, "one of " + OPTION_KINDS.join(", "), at)
    if o.kind not in OPTION_KINDS {
      panic(at + ": kind must be one of " + OPTION_KINDS.join(", ") + ", not " + repr(o.kind))
    }
    o.kind
  }
  for k in _OPTION_NOT_ON.at(place).filter(k => k in o) {
    panic(at + ": " + k + " is not for " + _OPTION_PLACES.at(place))
  }
  for (k, kinds) in _OPTION_KIND_KEYS {
    if k in o and kind not in kinds {
      panic(at + ": " + k + " is for a " + kinds.join(" or ") + " line, not " + kind)
    }
  }
  if place != "choice" and kind == "command" { _need(o, "role", str, _OPTION_ROLES.join(", "), at) }
  if place != "choice" and kind == "faction-upgrade" {
    _need(o, "family", str, "the title of an upgrades chapter", at)
  }
  for k in ("name", "condition", "replaces", "rule").filter(k => k in o) {
    _need(o, k, str, "a string", at)
    if o.at(k).trim() == "" { panic(at + ": " + k + " is empty") }
  }
  for (k, vs) in (("role", _OPTION_ROLES), ("slot", _OPTION_SLOTS), ("select", ("one", "any"))) {
    if k in o and o.at(k) not in vs {
      panic(at + ": " + k + " must be one of " + vs.join(", ") + ", not " + repr(o.at(k)))
    }
  }
  for (k, least) in (("min", 0), ("max", 1), ("every-models", 1), ("level", 1), ("level-delta", 1)) {
    if k in o and not _whole(o.at(k), least) {
      panic(at + ": " + k + " must be a whole number of at least " + str(least) + ", not "
        + repr(o.at(k)))
    }
  }
  if "level" in o and "level-delta" in o { panic(at + ": level or level-delta, not both") }
  if "limit" in o and not (o.limit == none or _whole(o.limit, 0)) {
    panic(at + ": limit must be a whole number of points, or null for no points limit, not "
      + repr(o.limit))
  }
  // A standard's or an allowance's limit is always stated, if only as none.
  if place != "choice" and kind in ("magic-standard", "magic-items") and "limit" not in o {
    panic(at + ": needs limit, the points limit, or null for a line that prints no points limit")
  }
  // A limit is the one the line prints: N in "up to N points", "worth up N points" or "total
  // of N points", the first of them; null where it prints "no points limit"; else none.
  if place != "choice" and kind in _OPTION_KIND_KEYS.limit {
    let printed = o.text.match(regex("\\b(?:up to|worth up|total of)\\s+(\\d+)\\s+points?\\b"))
    let want = if printed != none { int(printed.captures.first()) }
      else if o.text.contains("no points limit") { none } else { "absent" }
    let got = o.at("limit", default: "absent")
    if got != want {
      panic(at + ": limit must be what the line prints, " + (if want == "absent" { "none, so leave it out" }
        else { repr(want) }) + ", not " + (if got == "absent" { "left out" } else { repr(got) }))
    }
  }
  // A line that prices Magic Items is an allowance of them, or of a family beside them.
  if (o.text.match(regex("(?i)magic items.*?\\d+\\s*points")) != none
      and kind not in ("magic-items", "faction-upgrade")) {
    panic(at + ": a line that prices Magic Items is a magic-items or faction-upgrade line, not " + kind)
  }
  // A name is whole words of the line, as written there.
  if "name" in o and o.text.match(regex("(?:^|[^\\w])" + _regex-escape(o.name) + "(?:$|[^\\w])")) == none {
    panic(at + ": name " + repr(o.name) + " is not whole words of the line")
  }
  if "item-types" in o {
    let ts = _names(o.at("item-types"), "item-types", at)
    if ts.len() == 0 or ts.any(t => t not in MAGIC_ITEM_KINDS) {
      panic(at + ": item-types must name one or more of " + MAGIC_ITEM_KINDS.join(", "))
    }
  }
  // Null overrides a default: a command line that applies to no profile, a mount that is no unit.
  if o.at("applies-to", default: "") == none and (kind != "command" or place == "choice") {
    panic(at + ": applies-to is null only on a command line, where it says the line applies to "
      + "no profile; elsewhere leave it out")
  }
  // A reference is a printed name: a profile of the unit, a unit or an upgrades chapter of the book.
  for (k, names, what) in (("applies-to", ctx.profiles, "profile of the unit"),
      ("unit", ctx.units, "unit of the book"), ("family", ctx.families, "upgrades chapter of the book")) {
    if k in o and not (k in ("applies-to", "unit") and o.at(k) == none) {
      _need(o, k, str, "the name of a " + what, at)
      if o.at(k) not in names {
        panic(at + ": " + k + " " + repr(o.at(k)) + " names no " + what + " (" + names.join(", ") + ")")
      }
    }
  }
  if "families" in o {
    let fs = _names(o.families, "families", at)
    if fs.len() == 0 or fs.any(f => f not in ctx.families) {
      panic(at + ": families must name upgrades chapters of the book (" + ctx.families.join(", ") + ")")
    }
  }
  if "rule" in o and not _rule-known(o.rule, ctx.rules) {
    panic(at + ": rule " + repr(o.rule) + " is no rule the rulebook, the book's ARMY SPECIAL "
      + "RULES or the unit defines")
  }
  if "level" in o and o.level > 4 { panic(at + ": level must be from 1 to 4, not " + repr(o.level)) }
  if kind == "wizard-level" and place != "head" and "level" not in o and "level-delta" not in o {
    panic(at + ": a wizard-level line needs level, the level reached, or level-delta, the levels added")
  }
  // Only these kinds name a line on its own; any other writes its name, or its rule as its name.
  if place == "single" and kind not in _OPTION_NAMED and "name" not in o and "rule" not in o {
    panic(at + ": needs name, the thing offered, or rule; " + kind + " lines have no name of their own")
  }
  if place == "choice" and "choices" in o { panic(at + ": a menu's choice takes no choices of its own") }
  // The counts: a menu's head against its choices, a line on its own against itself.
  let n = if place == "head" { o.choices.len() } else { 1 }
  let select = o.at("select", default: "one")
  let most = o.at("max", default: if place == "single" or select == "one" { 1 } else { n })
  if place == "head" and select == "one" and most != 1 {
    panic(at + ": max must be 1 on a menu that selects one, not " + repr(most))
  }
  if place == "head" and most > n {
    panic(at + ": max " + repr(most) + " is more than the menu's " + str(n) + " choices")
  }
  if place != "choice" and "every-models" not in o and o.at("min", default: 0) > most {
    panic(at + ": min " + repr(o.min) + " is more than max " + repr(most))
  }
  // A mount is the unit of the book its name names, case aside, unless `unit` names one or is null.
  if kind == "mount" and place != "head" and "unit" not in o {
    let name = if "name" in o { o.name } else if "condition" in o or "applies-to" in o {
      o.text.replace(regex("\\s*\\([^()]*\\)\\s*$"), "") } else { o.text }
    if lower(name) not in ctx.units.map(lower) {
      panic(at + ": mount " + repr(name) + " names no unit of the book; write unit, the name of "
        + "the unit it is, or unit: null for none")
    }
  }
  kind
}

// OPTIONS as the markup list it was: each line, its price, then its `choices` or `options`.
#let _f-options(opts, where, ctx, menu: none) = {
  if _typeof(opts) != array or opts.len() == 0 {
    panic(where + ": must be an array of options, at least one")
  }
  opts.enumerate().map(((i, o)) => {
    let at = where + ", option " + str(i + 1)
    if _typeof(o) != dictionary { panic(at + " must be a dictionary, not " + repr(_typeof(o))) }
    let at = if _typeof(o.at("text", default: none)) == str { where + ", option " + repr(o.text) }
      else { at }
    _closed(o, _OPTION_KEYS, at)
    _need(o, "text", str, "the line as printed, without its price", at)
    if o.text.trim() == "" { panic(at + ": text is empty") }
    if "cost" in o and not (_typeof(o.cost) in (int, float) and o.cost >= 0) {
      panic(at + ": cost must be a number of points, 0 for free, not " + repr(o.cost))
    }
    if "per" in o {
      _need(o, "per", str, "what the price is per, \"model\"", at)
      if o.per.trim() == "" { panic(at + ": per is empty") }
      if "cost" not in o or o.cost == 0 { panic(at + ": per needs a cost above 0") }
    }
    if "choices" in o and "options" in o {
      panic(at + ": choices or options, not both")
    }
    let kind = _f-option-keys(o, ctx, menu, at)
    let line = if "cost" in o { o.text + " " + _price(o.cost, o.at("per", default: none)) }
      else { o.text }
    let subs = if "choices" in o { _f-options(o.choices, at, ctx, menu: kind) }
      else if "options" in o { _f-options(o.options, at, ctx) }
    list.item(if subs == none { line } else { [#line#subs] })
  }).join()
}

// A unit's limits: data the army builder reads, printed nowhere; the NOTES line says each.
#let _f-limits(ls, profiles, units, rules, where) = {
  if _typeof(ls) != array or ls.len() == 0 {
    panic(where + ": limits must be an array of limits, at least one")
  }
  for (i, l) in ls.enumerate() {
    let at = where + ", limit " + str(i + 1)
    if _typeof(l) != dictionary { panic(at + " must be a dictionary, not " + repr(_typeof(l))) }
    _need(l, "type", str, "one of " + _LIMIT_KEYS.keys().join(", "), at)
    if l.type not in _LIMIT_KEYS {
      panic(at + ": type must be one of " + _LIMIT_KEYS.keys().join(", ") + ", not " + repr(l.type))
    }
    let at = at + " (" + l.type + ")"
    _closed(l, _LIMIT_KEYS.at(l.type), at)
    let whole(d, k, least, at) = _troop-key(d, k, "a whole number of at least " + str(least),
      n => _whole(n, least), at)
    if l.type in ("max", "limited") { whole(l, "max", 1, at) }
    if "min" in l and not (_whole(l.min, 0) and l.min <= l.max) {
      panic(at + ": min must be a whole number no more than max, not " + repr(l.min))
    }
    if "per-points" in l { whole(l, "per-points", 1, at) }
    if l.type == "per-slot" {
      _need(l, "per-slot", dictionary, "(min: .., max: ..)", at)
      let s = l.at("per-slot")
      _closed(s, ("min", "max"), at + ", per-slot")
      whole(s, "min", 1, at + ", per-slot")
      whole(s, "max", s.min, at + ", per-slot")
      _troop-key(l, "section", "core, special or rare", v => v in ("core", "special", "rare"), at)
    }
    if l.type == "ratio" {
      if "requires-rule" in l {
        _need(l, "requires-rule", str, "a rule's name", at)
        if not _rule-known(l.at("requires-rule"), rules) {
          panic(at + ": requires-rule " + repr(l.at("requires-rule")) + " is no rule the "
            + "rulebook, the book's ARMY SPECIAL RULES or the unit defines")
        }
        for k in ("requires", "requires-names", "requires-any").filter(k => k in l) {
          panic(at + ": requires-rule or " + k + ", not both")
        }
      } else if l.at("requires", default: ()) == () {
        panic(at + ": needs requires, one or more units of the book, or requires-rule")
      }
      for n in _names(l.at("requires", default: ()), "requires", at).filter(n => n not in units) {
        panic(at + ": requires " + repr(n) + " names no unit of the book")
      }
      if "requires-names" in l { let _ = _names(l.at("requires-names"), "requires-names", at) }
      if "requires-any" in l { _need(l, "requires-any", bool, "true or false", at) }
    }
    if l.type == "general" and (("must-be-general" in l) == ("may-be-general" in l)
        or l.at("must-be-general", default: true) != true
        or l.at("may-be-general", default: false) != false) {
      panic(at + ": needs must-be-general: true or may-be-general: false, one of the two")
    }
    if l.type == "handlers" {
      _need(l, "handlers", dictionary, "(name: .., per: ..)", at)
      _closed(l.handlers, ("name", "per"), at + ", handlers")
      _need(l.handlers, "name", str, "the handler's name, as printed", at + ", handlers")
      whole(l.handlers, "per", 1, at + ", handlers")
    }
    if "profile" in l {
      _need(l, "profile", str, "the name of a profile of the unit", at)
      if l.profile not in profiles {
        panic(at + ": profile " + repr(l.profile) + " names no profile of the unit ("
          + profiles.join(", ") + ")")
      }
    }
  }
}

// One unit as `unit`'s call, its values printed as the strings the markup passed;
// `known` holds the troop types' singulars and the names a unit's typed keys refer to.
#let _f-unit(u, first, solo, known, at) = {
  if _typeof(u) != dictionary { panic(at + " must be a dictionary, not " + repr(_typeof(u))) }
  let where = if _typeof(u.at("name", default: none)) == str { "unit " + u.name } else { at }
  _closed(u, _UNIT_DATA_KEYS, where)
  _need(u, "name", str, "a string", where)
  // A block under no label would be dropped from the page without a word.
  for k in u.keys().filter(k => k.ends-with("-body") and k.slice(0, -5) not in u) {
    panic(where + ": " + k + " is set without " + k.slice(0, -5) + ", the field it belongs under")
  }
  _need(u, "profiles", array, "an array of rows", where)
  if u.profiles.len() == 0 { panic(where + ": profiles needs at least one row") }
  for (i, r) in u.profiles.enumerate() {
    if _typeof(r) != dictionary { panic(where + ": a profile row must be a dictionary") }
    _need(r, "name", str, "a string", where + ", profile row " + str(i + 1))
    for (k, v) in r {
      if k != "name" and _typeof(v) not in (int, float, str) {
        panic(where + ": profile " + k + " must be a number or a string, not " + repr(v))
      }
    }
    let _ = profile-row(r, where)
  }
  let profiles = u.profiles.map(r => r.name)
  // The rules a name may refer to: the rulebook's, the book's and the unit's own field bodies'.
  let rules = known.rules + (u.pairs().filter(((k, v)) => (k in _BODY_FIELDS
    or k.ends-with("-body")) and _typeof(v) == array and v.len() > 0
    and v.all(b => _is-block(b, "rule"))).map(((k, v)) => v.map(b => _rule-key(b.rule)))
    .flatten())
  if "limits" in u { _f-limits(u.limits, profiles, known.units, rules, where + ", limits") }
  let compact = u.at("compact", default: false)
  if "compact" in u { _need(u, "compact", bool, "true or false", where) }
  let args = (:)
  if first and not compact { args.insert("first", true) }
  if solo { args.insert("solo", true) }
  if compact { args.insert("compact", true) }
  if "subtitle" in u {
    _need(u, "subtitle", str, "a string", where)
    args.insert("subtitle", u.subtitle)
  }
  args.insert("profiles", u.profiles)
  let order = if "order" in u {
    _need(u, "order", array, "an array of field keys", where)
    u.order
  } else { _UNIT_KEYS }
  for key in order.filter(k => k in u) + _UNIT_KEYS.filter(k => k in u and k not in order) {
    let at = where + ", " + key
    let v = u.at(key)
    let body = u.at(key + "-body", default: none)
    let value = if key == "unit-size" {
      _need(u, key, dictionary, "(min: .., max: ..)", where)
      _closed(v, ("min", "max"), at)
      _troop-key(v, "min", "a whole number of at least 1", n => _whole(n, 1), at)
      if "max" not in v { panic(at + ": needs max, a number, or null for no maximum") }
      if v.max != none and not (_whole(v.max, 1) and v.max >= v.min) {
        panic(at + ": max must be a whole number no less than min, or null")
      }
      if v.max == v.min { str(v.min) } else if v.max == none { str(v.min) + "+" }
        else { str(v.min) + "-" + str(v.max) }
    } else if key == "troop-type" {
      if _typeof(v) == str { v } else {
        _need(u, key, dictionary, "(type: .., keywords: (..)) or a string", where)
        _closed(v, ("type", "keywords"), at)
        _need(v, "type", str, "a core troop type in the singular", at)
        if v.type not in known.singulars {
          panic(at + ": type must be one of " + known.singulars.join(", ") + ", not " + repr(v.type))
        }
        if "keywords" in v {
          let words = _names(v.keywords, "keywords", at)
          if words.len() == 0 { panic(at + ": keywords needs at least one; leave it out for none") }
          v.type + " (" + words.join(", ") + ")"
        } else { v.type }
      }
    } else if key in _NAME_FIELDS {
      let names = _names(v, key, at)
      for n in names {
        let depth = n.clusters().fold(0, (d, c) => if d < 0 { d } else if c == "(" { d + 1 }
          else if c == ")" { d - 1 } else { d })
        if depth != 0 { panic(at + ": " + repr(n) + " has a bracket that does not close") }
      }
      if names.len() == 0 and body == none {
        panic(at + ": no names and no " + key + "-body would print an empty label")
      }
      // No names over a block: the block is the field's value, as the markup wrote it.
      if names.len() == 0 and body != none {
        let b = _f-field-body(body, at + "-body")
        body = none
        b
      } else { names.join(", ") }
    } else if key in _BODY_FIELDS {
      _f-field-body(v, at)
    } else if key == "options" {
      _f-options(v, at, (profiles: profiles, units: known.units, families: known.families,
        rules: rules))
    } else {
      _need(u, key, str, "a string, as printed", where)
      v
    }
    // A field printed on its label's line has a body that opens on a list, a table or a
    // record: a paragraph there is the line itself wrapped into it, as the import left it.
    if (body != none and _typeof(value) == str and key != "unit-size" and _typeof(body) == array
        and body.len() > 0 and (_typeof(body.first()) in (str, array) or _is-block(body.first(), "note"))) {
      panic(at + "-body: opens on a paragraph, which is the field's own line wrapped into it; "
        + "the field's value holds the line")
    }
    args.insert(key, value)
    if body != none { args.insert(key + "-body", _f-field-body(body, at + "-body")) }
  }
  if "order" in u { args.insert("order", u.order) }
  if "labels" in u {
    _need(u, "labels", dictionary, "a dictionary of printed labels by field", where)
    args.insert("labels", u.labels)
  }
  unit(u.name, ..args)
}

// An upgrade, its `(who, price)` cost lines from `{who, price}` objects.
#let _f-upgrade(up, at) = {
  if _typeof(up) != dictionary { panic(at + " must be a dictionary, not " + repr(_typeof(up))) }
  let where = if _typeof(up.at("name", default: none)) == str { "upgrade " + up.name } else { at }
  _closed(up, ("name", "cost", "only", "bound", "one-use", "body"), where)
  _need(up, "name", str, "a string", where)
  if "cost" not in up { panic(where + ": needs cost, a number, an array or null") }
  _need(up, "body", array, "an array of blocks", where)
  if up.body.len() == 0 { panic(where + ": body needs at least one block") }
  let cost = if (_typeof(up.cost) == array and up.cost.len() > 0
      and up.cost.all(c => _typeof(c) == dictionary)) {
    up.cost.map(c => {
      _closed(c, ("who", "price"), where + ", cost")
      _need(c, "who", str, "a string", where + ", cost")
      _need(c, "price", str, "a string, as printed", where + ", cost")
      (c.who, c.price)
    })
  } else { up.cost }
  let args = (:)
  if "only" in up { _need(up, "only", str, "a string", where); args.insert("only", up.only) }
  if "bound" in up { args.insert("bound", up.bound) }
  if "one-use" in up {
    _need(up, "one-use", bool, "true or false", where)
    args.insert("one-use", up.at("one-use"))
  }
  upgrade(up.name, cost, _f-body(up.body, where), ..args)
}

// The upgrades of a chapter or a group, each set by `upgrade`.
#let _f-upgrades(ups, at) = {
  _need((upgrades: ups), "upgrades", array, "an array of upgrades", at)
  ups.enumerate().map(((i, up)) => _f-upgrade(up, at + ", upgrade " + str(i + 1)))
}

#let _f-chapter(c, i, known) = {
  let at = "chapter " + str(i + 1)
  if _typeof(c) != dictionary { panic(at + " must be a dictionary, not " + repr(_typeof(c))) }
  let where = if _typeof(c.at("title", default: none)) == str { "chapter " + c.title } else { at }
  _need(c, "kind", str, "one of " + _CHAPTER_KEYS.keys().join(", "), where)
  if c.kind not in _CHAPTER_KEYS {
    panic(where + ": kind must be one of " + _CHAPTER_KEYS.keys().join(", ") + ", not "
      + repr(c.kind))
  }
  _closed(c, _CHAPTER_KEYS.at(c.kind), where)
  _need(c, "title", str, "the title as printed", where)
  for k in ("intro", "prose") {
    if k in c {
      _need(c, k, array, "an array of blocks", where)
      if c.at(k).len() == 0 { panic(where + ": " + k + " needs at least one block") }
    }
  }
  let intro = if "intro" in c { _f-body(c.intro, where + ", intro") }
  if c.kind == "special-rules" {
    // Each rule its head and its body, kept on one column.
    _need(c, "rules", array, "an array of rules", where)
    let rules = c.rules.enumerate().map(((j, r)) => {
      let at = where + ", rule " + str(j + 1)
      if _typeof(r) != dictionary { panic(at + " must be a dictionary of name and body") }
      let at = if _typeof(r.at("name", default: none)) == str { "special rule " + r.name } else { at }
      _closed(r, _SPECIAL_RULE_KEYS, at)
      _need(r, "name", str, "a string", at)
      _need(r, "body", array, "an array of blocks", at)
      (namecost(r.name, ""),) + if r.body.len() > 0 { (_f-body(r.body, at),) } else { () }
    }).flatten()
    heading(level: 1, c.title)
    parbreak()
    balanced-columns(whole: true, ((intro,) + rules).filter(x => x != none).join(parbreak()))
  } else if c.kind == "lore" {
    _need(c, "spells", array, "an array of spells", where)
    if c.spells.len() == 0 { panic(where + ": spells needs at least one spell") }
    lore(c.title, intro: intro, c.spells.enumerate()
      .map(((j, s)) => _spell-data(s, where + ", spell " + str(j + 1), body: _f-body))
      .join(parbreak()))
  } else if c.kind == "upgrades" {
    _need(c, "upgrades", array, "an array of upgrades, empty if all are in groups", where)
    let parts = ()
    if "prose" in c { parts.push(_f-body(c.prose, where + ", prose")) }
    parts += _f-upgrades(c.upgrades, where)
    if "groups" in c {
      _need(c, "groups", array, "an array of groups", where)
      for (j, g) in c.groups.enumerate() {
        let at = where + ", group " + str(j + 1)
        if _typeof(g) != dictionary { panic(at + " must be a dictionary") }
        let at = if _typeof(g.at("name", default: none)) == str { "group " + g.name } else { at }
        _closed(g, ("name", "note", "intro", "upgrades"), at)
        _need(g, "name", str, "a string", at)
        if "note" in g { _need(g, "note", str, "a string, set in italics", at) }
        parts.push(group(g.name, note: if "note" in g { emph(g.note) }))
        if "intro" in g {
          _need(g, "intro", array, "an array of blocks", at)
          parts.push(_f-body(g.intro, at + ", intro"))
        }
        _need(g, "upgrades", array, "an array of upgrades, empty if it has none", at)
        parts += _f-upgrades(g.upgrades, at)
      }
    }
    upgrade-chapter(c.title, intro: intro, parts.join(parbreak()))
  } else if c.kind == "magic-items" {
    _need(c, "sections", array, "an array of sections", where)
    if c.sections.len() == 0 { panic(where + ": sections needs at least one section") }
    magic-item-chapter(title: c.title, intro: intro)
    let seen = ()
    for (j, s) in c.sections.enumerate() {
      parbreak()
      let at = where + ", section " + str(j + 1)
      if _typeof(s) != dictionary { panic(at + " must be a dictionary") }
      let at = if _typeof(s.at("category", default: none)) == str { where + ", section " + s.category }
        else { at }
      _closed(s, ("category", "intro", "prose", "items"), at)
      _need(s, "category", str, "one of " + MAGIC_ITEM_KINDS.join(", "), at)
      if s.category not in MAGIC_ITEM_KINDS {
        panic(at + ": category must be one of " + MAGIC_ITEM_KINDS.join(", "))
      }
      if s.category in seen { panic(at + ": category " + s.category + " is already a section") }
      seen.push(s.category)
      _need(s, "items", array, "an array of items", at)
      if s.items.len() == 0 { panic(at + ": items needs at least one item") }
      for k in ("intro", "prose") { if k in s { _need(s, k, array, "an array of blocks", at) } }
      let items = s.items.enumerate().map(((n, item)) => _magic-item-data(item, s.category,
        at + ", item " + str(n + 1), body: _f-body))
      let prose = if "prose" in s { (_f-body(s.prose, at + ", prose"),) } else { () }
      magic-item-section(s.category, first: j == 0,
        intro: if "intro" in s { _f-body(s.intro, at + ", intro") },
        (prose + items).join(parbreak()))
    }
  } else {
    _need(c, "category", str, "one of " + UNIT_CATEGORIES.join(", "), where)
    if c.category not in UNIT_CATEGORIES {
      panic(where + ": category must be one of " + UNIT_CATEGORIES.join(", ") + ", not "
        + repr(c.category))
    }
    if "solo" in c {
      _need(c, "solo", bool, "true or false", where)
      if c.category != "special-characters" {
        panic(where + ": solo is for a special-characters chapter")
      }
    }
    _need(c, "units", array, "an array of units", where)
    if c.units.len() == 0 { panic(where + ": units needs at least one unit") }
    let solo = c.category == "special-characters" and c.at("solo", default: true)
    heading(level: 1, c.title)
    parbreak()
    c.units.enumerate().map(((j, u)) =>
      _f-unit(u, j == 0, solo, known, where + ", unit " + str(j + 1))).join(parbreak())
  }
}

// CREDITS as the entries they were: the first line a subtitle, the rest run-in heads.
#let _f-credits(credits) = {
  _need((credits: credits), "credits", array, "an array of credits", "credits")
  heading(level: 1, "CREDITS")
  parbreak()
  credits.enumerate().map(((i, c)) => {
    let at = "credits, credit " + str(i + 1)
    if _typeof(c) != dictionary { panic(at + " must be a dictionary of head and lines") }
    _closed(c, ("head", "lines"), at)
    _need(c, "head", str, "a string", at)
    let lines = _names(c.at("lines", default: none), "lines", at)
    if lines.len() == 0 { panic(at + ": lines needs at least one line") }
    let rest = lines.slice(1).map(l => namecost(l, "")).join()
    unit(c.head, ..(if i == 0 { (first: true) } else { (:) }), subtitle: lines.first(),
      ..(if rest != none { (before: rest) } else { (:) }))
  }).join(parbreak())
}

#let faction(data, body) = {
  if _typeof(data) != dictionary {
    panic("faction: the data must be a dictionary of meta, chapters and credits, not "
      + repr(_typeof(data)))
  }
  _closed(data, _FACTION_KEYS, "faction")
  _need(data, "meta", dictionary, "a dictionary", "faction")
  let m = data.meta
  _closed(m, _FACTION_META_KEYS, "faction meta")
  for k in ("slug", "army", "version", "based-on") { _need(m, k, str, "a string", "faction meta") }
  for k in ("align", "cover") { if k in m { _need(m, k, str, "a string", "faction meta") } }
  _need(data, "chapters", array, "an array of chapters", "faction")
  _need(data, "credits", array, "an array of credits", "faction")
  let titles = data.chapters.map(c => if _typeof(c) == dictionary { c.at("title", default: none) })
  for (i, t) in titles.enumerate() {
    if t != none and t in titles.slice(0, i) { panic("chapter " + t + ": no two chapters share a title") }
  }
  let core = json("core-rules.json")
  // The core troop types in the singular, as `troop-types` names a model.
  let singulars = core.at("troop-types").types.map(t => {
    let p = t.name.split(" ").map(w => upper(w.first()) + lower(w.slice(w.first().len()))).join(" ")
    if "singular" in t { t.singular } else if p.ends-with("s") { p.slice(0, -1) } else { p }
  })
  // The book's units and upgrades chapters by name, which option lines and limits name.
  let of-kind(k) = data.chapters.filter(c => _typeof(c) == dictionary
    and c.at("kind", default: none) == k)
  let known = (singulars: singulars,
    units: of-kind("units").map(c => c.at("units", default: ())).filter(us => _typeof(us) == array)
      .flatten().filter(u => _typeof(u) == dictionary).map(u => u.at("name", default: none)),
    families: of-kind("upgrades").map(c => c.at("title", default: none)),
    // The rules a stored rule may name: the rulebook's and the book's ARMY SPECIAL RULES.
    rules: (core.at("special-rules").rules + core.at("special-rules").groups.map(g => g.rules)
      .flatten() + of-kind("special-rules").filter(c => upper(c.at("title", default: "")) ==
      "ARMY SPECIAL RULES").map(c => c.at("rules", default: ())).flatten())
      .filter(r => _typeof(r) == dictionary and _typeof(r.at("name", default: none)) == str)
      .map(r => _rule-key(r.name)))
  let army = m.army
  [#book-meta(slug: m.slug, army: army, version: m.version, layout: "army",
    ..(if "cover" in m { (cover: m.cover) } else { (:) }),
    ..(if "align" in m { (align: m.align) } else { (:) }))]
  book(title: "Warhammer Armies Revamped — " + army + " " + m.version, {
    cover(title: army, subtitle: "Warhammer Armies Revamped · " + m.version,
      art: if "cover" in m { "/assets/" + m.cover })
    parbreak()
    colophon((
      [*Warhammer Armies Revamped: #army*, version #m.version — an unofficial,
        non-commercial fan edition. It builds on *Warhammer Armies Project: #army*,
        version #m.at("based-on"), written and freely distributed by Mathias Eliasson.],
      [The rules text, army design and points values descend from his work and are
        used with gratitude; where this edition departs from them, the changes are
        its own and not his.],
      [Warhammer, Warhammer Fantasy Battle and all associated names, races and
        places are trademarks of Games Workshop Limited. This document is
        unofficial and unaffiliated, and no challenge to their status is intended.],
      [Typeset with Typst. Not for sale.],
    ))
    parbreak()
    outline(title: [Contents], depth: 2)
    for (i, c) in data.chapters.enumerate() {
      parbreak()
      _f-chapter(c, i, known)
    }
    if data.credits.len() > 0 {
      parbreak()
      _f-credits(data.credits)
    }
    body
  })
}
