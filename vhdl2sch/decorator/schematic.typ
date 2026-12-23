// The schematic of one entity, drawn by Typst.
// pdfdrawer.py passes the entity as JSON in sys.inputs.entity:
//   name, fg, bg (hex colors), generics, a list of texts drawn above the box, one per line, and groups, drawn one
//   under the other: a list of {inputs, inouts, outputs}, lists of {name, label, bus, dashed, clk}, where label is
//   the bus width or the type as text, or none for one wire; bus says to draw the bus slash, and dashed to draw the
//   wire dashed.
// Lengths are in points.

#let e = json(bytes(sys.inputs.entity))
#let fg = rgb(e.fg)

#let radius = 3pt
// 18 points between the rows: the bus slash, which goes 3 points under its wire, clears by 2 points the label over
// the wire under it, even a label set higher because it goes under its baseline (_, parentheses).
#let rank-separation = 18pt
#let rank-top-margin = 20pt
// Between two groups, on top of the space between two rows.
#let group-separation = 10pt
// Between the lines of the generics, and between the last one and the box.
#let generic-separation = 12pt
#let generics-bottom-margin = 6pt
#let default-line-length = 35pt
#let margin = 7pt
#let symbol-size = 6pt
#let arrow-length = 6pt
#let arrow-half-width = 3pt
#let name-margin = 8pt

#set page(width: auto, height: auto, margin: 0pt)
// The names are in Jura Medium, the title in Jura Bold.
// VHDL names are drawn letter by letter: no ligatures, no hyphenation.
#set text(font: "Jura", weight: "medium", size: 12pt, fill: fg, ligatures: false, hyphenate: false)

// Text placed with its baseline at (x, y); align: left, or right to end at x.
#let at-baseline(x, y, body, align: left) = context {
  let width = measure(body).width
  let ascent = measure(text(top-edge: "bounds", bottom-edge: "baseline", body)).height
  let dx = if align == right { x - width } else { x }
  place(dx: dx, dy: y - ascent, text(top-edge: "bounds", bottom-edge: "baseline", body))
}

#let wire-stroke = (paint: fg, thickness: 1pt)

#let wire(w, y, x, side, line-length) = {
  let toward = if side == left { -1 } else { 1 }
  let stroke = if w.dashed { wire-stroke + (dash: "dashed") } else { wire-stroke }
  place(line(start: (x, y), end: (x + toward * line-length, y), stroke: stroke))
  // An inout both drives and reads: one head at the outer end points out, one at the box points in.
  if w.dir == "inout" {
    let head(tip, toward) = place(curve(fill: fg, stroke: none,
      curve.move((tip, y)),
      curve.line((tip - toward * arrow-length, y - arrow-half-width)),
      curve.line((tip - toward * arrow-length, y + arrow-half-width)),
      curve.close()))
    head(x + toward * line-length, toward)
    head(x, -toward)
  }
  if w.clk and side == left {
    place(curve(stroke: wire-stroke,
      curve.move((x, y - 5pt)), curve.line((x + 5pt, y)), curve.line((x, y + 5pt))))
  }
  if w.label != none {
    let middle = x + toward * line-length / 2
    if w.bus {
      place(line(start: (middle + symbol-size / 2, y - symbol-size / 2),
                 end: (middle - symbol-size / 2, y + symbol-size / 2), stroke: wire-stroke))
    }
    let label = text(size: 8pt, w.label)
    context {
      let ink = measure(text(top-edge: "bounds", bottom-edge: "bounds", label)).height
      at-baseline(middle - measure(label).width / 2, y - ink, label)
    }
  }
  if side == left {
    at-baseline(x + name-margin, y + symbol-size / 2, text(w.name))
  } else {
    at-baseline(x - name-margin, y + symbol-size / 2, text(w.name), align: right)
  }
}

#context {
  let advance(body) = measure(body).width
  // An inout drives the outside, as an output: it is drawn on the right, under the outputs.
  let groups = e.groups.map(g => (
    left: g.inputs.map(w => w + (dir: "in")),
    right: g.outputs.map(w => w + (dir: "out")) + g.inouts.map(w => w + (dir: "inout")),
  ))
  let widest(wires) = calc.max(-1pt, ..wires.map(w => advance(text(w.name))))

  // The title, in bold: Jura has no italic.
  let title = text(weight: "bold", e.name)
  // The box: wide enough for the longest names on both sides of each group, or for the title.
  let width = calc.max(advance(title) + 20pt, ..groups.map(g => widest(g.left) + widest(g.right) + 20pt))
  // The generics are above the box.
  let generics = e.generics.map(g => text(size: 8pt, g))
  let generics-height = if generics.len() > 0 { generics.len() * generic-separation + generics-bottom-margin } else { 0pt }
  // The groups go down from the top. In each one, the first input and the first output are on the same row.
  let height = rank-top-margin
  let tops = ()
  for g in groups {
    if tops.len() > 0 { height += group-separation }
    tops.push(generics-height + height + rank-separation)
    height += calc.max(g.left.len(), g.right.len()) * rank-separation
  }

  // The wires are long enough for their bus width. The labels are drawn in 8 points,
  // but measured in 10, which leaves room around them.
  let labels = groups.map(g => g.left + g.right).flatten().filter(w => w.label != none)
  let line-length = calc.max(default-line-length, ..labels.map(w => advance(text(size: 10pt, w.label))))

  let x = margin + line-length
  let y = margin + generics-height
  // A generic longer than the box and its wires widens the page.
  let page-width = calc.max(width + 2 * line-length + 2 * margin,
    ..generics.map(g => x - radius + advance(g) + margin))
  let page-height = generics-height + height + 2 * margin
  let ink = text(top-edge: "bounds", bottom-edge: "bounds", title)

  [#metadata((width: page-width / 1pt, height: page-height / 1pt)) <size>]
  box(width: page-width, height: page-height, fill: rgb(e.bg), {
    // The baseline of a generic is 3 points above the bottom of its line.
    for (i, g) in generics.enumerate() { at-baseline(x - radius, margin + (i + 1) * generic-separation - 3pt, g) }
    place(dx: x - radius, dy: y - radius,
      rect(width: width + 2 * radius, height: height + 2 * radius, radius: radius, stroke: 2pt + fg))
    // The baseline of the title is one ink height below the top of the box.
    let ink-height = measure(ink).height
    at-baseline(x + width / 2 - advance(title) / 2, y + ink-height, title)
    for (g, top) in groups.zip(tops) {
      for (i, w) in g.left.enumerate() { wire(w, top + i * rank-separation, x - radius, left, line-length) }
      for (i, w) in g.right.enumerate() { wire(w, top + i * rank-separation, x + width + radius, right, line-length) }
    }
  })
}
