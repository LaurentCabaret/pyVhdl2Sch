#!/usr/bin/python
# -*- coding: utf-8 -*-

import json
import math
import os
import re
import struct

import typst
from colour import Color

from vhdl2sch.file_manager.lexer import plain
from vhdl2sch.tools.messages import report
from vhdl2sch.tools.options import MAX_PNG_SIDE
from vhdl2sch.vhdl_objects.wire import INTEGERS, ONE_WIRE, SIMULATION, VECTORS, integer_bounds

HERE = os.path.dirname(__file__)
TEMPLATE = os.path.join(HERE, "schematic.typ")
FONTS = os.path.join(os.path.dirname(HERE), "fonts")


def f32(x):
    """x rounded to a 32-bit float, as Rust's f32."""
    return struct.unpack("f", struct.pack("f", x))[0]


def png_ppi(width_pt, width_px):
    """The ppi that makes a page width_pt wide a PNG width_px wide."""
    return width_px * 72 / width_pt


def png_height(width_pt, height_pt, width_px):
    """Height in pixels of the PNG Typst draws: it computes in f32, rounds half away from zero, and draws at least 1 pixel."""
    pixels_per_pt = f32(f32(png_ppi(width_pt, width_px)) / 72)
    return max(1, math.floor(f32(pixels_per_pt * f32(height_pt)) + 0.5))


def lower_case(name):
    """name in small letters, but for its extended identifiers, whose case counts, as \\My T\\ in work.\\My T\\."""
    return re.sub(r"\\(?:[^\\]|\\\\)*\\|[^\\]+", lambda part: part[0] if part[0][0] == "\\" else part[0].lower(), name)


def label(wire):
    """The label of a port: its width as Wire.width gives it. When the width is not known:
    for an integer whose range holds a name, its type and its range, as natural 0 to DEPTH for
    natural range 0 to DEPTH;
    "????" for a vector with another range or a range the reader does not read, and for an integer with a range
    of other bounds, and the name of the type for a vector without a range, a type of SIMULATION or any other type,
    all with a message."""
    width = wire.width()
    # Drawn plain, as the names: \My T\ as My T, \N\-1 downto 0 as N.
    if width is not None:
        return plain(width) if isinstance(width, str) else width
    # The type is told by its name as written, in the case of the code: AxiStreamMasterType; \natural\ is not
    # natural.
    drawn = plain(wire.type_mark)
    # The type the port comes to, through a package: slv is a vector.
    declared = wire if wire.base is None else wire.base
    type_mark = lower_case(declared.type_mark)
    if is_simulation(wire):
        report("port %s: %s is not synthesisable, so it is drawn as a dashed line labelled %s"
              % (wire.name, wire.subtype(), drawn))
        return drawn
    # An integer, written as such, or through a package or the subtype of a generic, as g'subtype.
    integer = wire.standard().type_mark.rsplit(".", 1)[-1]
    if lower_case(integer) in INTEGERS:
        # Its bits depend on a name, as in natural range 0 to DEPTH: it is labelled with its type and its range,
        # natural 0 to DEPTH, which tells the values it takes, where 0 to DEPTH alone would read as wires.
        bounds = integer_bounds(wire.standard().integer_range or [])
        if bounds is not None:
            left, direction, right = bounds
            named = wire.standard().integer_type or integer
            return plain("%s %s %s %s" % (named, left.text(), direction, right.text()))
        report("port %s: the width of %s is not computed, so it is drawn as ????" % (wire.name, wire.subtype()))
        return "????"
    if type_mark.rsplit(".", 1)[-1] in VECTORS:
        # The reader did not read the range, as in "std_logic_vector range 7 downto 0".
        if declared.range_unread:
            report("port %s: the range after %s is not read, so it is drawn as ????" % (wire.name, wire.type_mark))
            return "????"
        # Its width is set where the entity is used.
        if declared.constraint is None:
            report("port %s: %s has no range, so it is labelled %s" % (wire.name, wire.subtype(), drawn))
            return drawn
        report("port %s: the width of %s is not computed, so it is drawn as ????" % (wire.name, wire.subtype()))
        return "????"
    report("port %s: the width of %s is not known, so it is labelled %s" % (wire.name, wire.subtype(), drawn))
    return drawn


def is_simulation(wire):
    """A port of a type of SIMULATION, or that takes the subtype of a generic of such a type, is drawn as one dashed
    line, labelled with its type."""
    return wire.standard().type_mark.lower().rsplit(".", 1)[-1] in SIMULATION


# After "clk" or "clock", a word that says the port is not the clock itself: clkEn, axiClkRst, qpllRefClkLost.
NOT_THE_CLOCK = {"en", "ena", "enable", "rst", "rstn", "reset", "lost", "active", "stable", "locked", "lock",
                 "sel", "select", "cnt", "count", "gap", "gen", "restart", "valid"}


def is_clock(wire):
    """A port is drawn as a clock when a word of its name has "clk" or "clock", and neither the rest of that word
    nor a word after it is in NOT_THE_CLOCK. The name is cut into words at "_", between a small letter or a digit
    and a capital, and where a letter and a digit meet."""
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])", "_", wire.name)
    words = [word for word in name.lower().split("_") if word]
    for i, word in enumerate(words):
        found = re.fullmatch(r".*(?:clk|clock)(.*)", word)
        if found and found.group(1) not in NOT_THE_CLOCK and not NOT_THE_CLOCK & set(words[i + 1:]):
            return True
    return False


def drawn_groups(entity, options):
    """The groups of ports to draw one under the other. All the ports are in one group when no side of the box has ports
    of two groups, as with the comments "inputs" and "outputs"."""
    lefts = sum(any(wire.dir == "in" for wire in wires) for wires in entity.groups)
    rights = sum(any(wire.dir != "in" for wire in wires) for wires in entity.groups)
    return entity.groups if options.groups and max(lefts, rights) > 1 else [entity.ports]


class PdfDrawer:
    """Draws the schematic of an entity, as PdfDrawer.data gives it, in filename, as PDF, SVG or PNG
    (options.format)."""

    def __init__(self, filename, data, options):
        # Only the fonts shipped with the package: the drawing is the same everywhere.
        compiler = typst.Compiler(TEMPLATE, font_paths=[FONTS], ignore_system_fonts=True,
                                  sys_inputs={"entity": json.dumps(data)})

        fmt = options.format.lower()
        if fmt == "png":
            size = json.loads(compiler.query("<size>", field="value", one=True))
            height = png_height(size["width"], size["height"], options.width)
            # Checked before drawing: out of memory, Typst would end the process.
            if height > MAX_PNG_SIDE:
                raise ValueError("%s would be %d pixels tall, more than %d: use a smaller -w"
                                 % (filename, height, MAX_PNG_SIDE))
            compiler.compile(output=filename, format="png", ppi=png_ppi(size["width"], options.width))
        else:
            compiler.compile(output=filename, format=fmt)

    @classmethod
    def data(cls, entity, options):
        """What the schematic of an entity shows, as schematic.typ reads it: two entities with the same data have the
        same schematic."""
        # The names are drawn plain: \ent A\ as ent A.
        return {
            "name": plain(entity.name),
            "fg": cls.hex_color(options.color, "foreground", "black"),
            "bg": cls.hex_color(options.background_color, "background", "white"),
            "generics": [plain(generic) for generic in entity.generics] if options.generics else [],
            "groups": [cls.group(wires) for wires in drawn_groups(entity, options)],
        }

    @classmethod
    def group(cls, wires):
        """The ports of a group, by side."""
        def drawn(*modes):
            return [cls.wire(wire) for mode in modes for wire in wires if wire.dir == mode]
        return {
            "inputs": drawn("in"),
            # A linkage port has no direction: it is drawn as an inout.
            "inouts": drawn("inout", "linkage"),
            "outputs": [cls.wire(wire) for wire in wires if wire.dir in ("out", "buffer")],
        }

    @staticmethod
    def hex_color(name, which, default):
        try:
            color = Color(name)
        except (ValueError, AttributeError):
            report("unknown %s color '%s': revert to %s" % (which, name, default))
            color = Color(default)
        return color.hex_l

    @staticmethod
    def wire(wire):
        nb_wires = label(wire)
        dashed = is_simulation(wire)
        # Only a type of one wire is drawn as one wire, or the subtype of a generic of such a type: a vector of one
        # element is a bus labelled 1.
        one_wire = wire.standard().type_mark.lower().rsplit(".", 1)[-1] in ONE_WIRE
        return {
            "name": plain(wire.name),
            "label": None if one_wire else "%s" % nb_wires,
            "bus": not one_wire and not dashed,
            "dashed": dashed,
            "clk": is_clock(wire),
        }
