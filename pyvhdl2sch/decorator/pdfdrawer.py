#!/usr/bin/python
# -*- coding: utf-8 -*-

import json
import math
import os
import re
import struct

import typst
from colour import Color

from pyvhdl2sch.tools.options import MAX_PNG_SIDE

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


# The width of a port, by its type.
ONE_WIRE = ("std_logic", "std_ulogic", "x01", "x01z", "ux01", "ux01z", "bit", "boolean")
INTEGERS = ("integer", "natural", "positive")
VECTORS = ("std_logic_vector", "std_ulogic_vector", "bit_vector", "boolean_vector",
           "unsigned", "signed", "u_unsigned", "u_signed", "unresolved_unsigned", "unresolved_signed",
           "ufixed", "sfixed", "u_ufixed", "u_sfixed", "unresolved_ufixed", "unresolved_sfixed")
# GHDL 6.1.0 does not synthesise a port of these types.
SIMULATION = ("real", "time", "delay_length")


def width(wire):
    """Number of wires of a port: 1 for a std_logic, 32 for an integer, and for a vector, the width of its range
    "a downto b" or "a to b", as text when a bound has names. "????" for a vector with another range or a range
    the reader does not read, and the name of the type for a vector without a range, a type of SIMULATION or any
    other type, all with a message."""
    type_mark = wire.type_mark.lower()
    # A type can be written with its package, as ieee.std_logic_1164.std_logic.
    name = type_mark.rsplit(".", 1)[-1]
    if name in ONE_WIRE:
        return 1
    if name in INTEGERS:
        return 32
    if is_simulation(wire):
        print("Port %s: %s is not synthesisable, so it is drawn as a dashed line labelled %s"
              % (wire.name, wire.subtype(), type_mark))
        return type_mark
    if name in VECTORS:
        # The reader did not read the range, as in "std_logic_vector range 7 downto 0".
        if wire.range_unread:
            print("Port %s: the range after %s is not read, so it is drawn as ????" % (wire.name, wire.type_mark))
            return "????"
        # Its width is set where the entity is used.
        if wire.constraint is None:
            print("Port %s: %s has no range, so it is labelled %s" % (wire.name, wire.subtype(), type_mark))
            return type_mark
        bounds = wire.constraint
        if len(bounds) == 3 and bounds[1].lower() == "downto":
            return range_width(bounds[0], bounds[2])
        if len(bounds) == 3 and bounds[1].lower() == "to":
            return range_width(bounds[2], bounds[0])
        print("Port %s: the width of %s is not computed, so it is drawn as ????" % (wire.name, wire.subtype()))
        return "????"
    print(type_mark)
    print("Warning - a special port type is used or your entity is not well formated.")
    print("by default I used your type name as a wire name")
    print("Here is the official supported type list :")
    for key in sorted(ONE_WIRE + INTEGERS + VECTORS):
        print(("- " + key))
    return type_mark


def integer(literal):
    """The value of a VHDL integer literal, with its sign, as -8, 1_024, 16#FF# or 1E3; None for anything else,
    and for a value that does not fit in 63 bits."""
    match = re.fullmatch(r"([-+]?)(?:(\d+(?:_\d+)*)#([0-9a-f]+(?:_[0-9a-f]+)*)#|(\d+(?:_\d+)*))(?:e\+?(\d+(?:_\d+)*))?", literal.lower())
    if not match:
        return None
    try:
        base = int(match[2].replace("_", "")) if match[2] else 10
        exponent = int((match[5] or "0").replace("_", ""))
        # VHDL refuses a base outside 2 to 16; and computing a power above 64 would take a long time
        # and much memory, for a width no real range has. None, before computing it.
        if not 2 <= base <= 16 or exponent > 64:
            return None
        value = int((match[3] or match[4]).replace("_", ""), base) * base ** exponent
    except ValueError:
        # A digit too large for its base, as in 2#3#; or more than 4300 digits, which int() refuses.
        return None
    # GHDL refuses a literal beyond integer bounds, as 1E64 or 16#FFFFFFFFFFFFFFFF#.
    if value >= 2 ** 63:
        return None
    return -value if match[1] == "-" else value


def range_width(up, low):
    """up - low + 1: a number when both bounds are, else text, for bounds that add and subtract integers and
    other terms, as N/2+M-1."""
    upper, lower = integer(up), integer(low)
    if upper is not None and lower is not None:
        return upper - lower + 1
    coefficients = {}
    for sign, bound in ((1, up), (-1, low), (1, "1")):
        # A literal keeps its exponent and its "+", as in the 1E+1 of N+1E+1, but only when it is the whole
        # term: in 1E+1*2 the 1E+1 is a factor, and folding it would leave the *2 without a number.
        for minus, term in re.findall(r"(-?)(\d[\w#]*[eE]\+\d[\d_]*(?=[+-]|$)|[^+-]+)", bound):
            value = -sign if minus else sign
            literal = integer(term)
            if literal is not None:
                term, value = "", value * literal
            coefficients[term] = coefficients.get(term, 0) + value
    width = ""
    for term, value in coefficients.items():
        if term:
            width += (("-" if value < 0 else "+") + term) * abs(value)
        elif value:
            width += "%+d" % value
    return width.lstrip("+")


def is_simulation(wire):
    """A port of a type of SIMULATION is drawn as one dashed line, labelled with its type."""
    return wire.type_mark.lower().rsplit(".", 1)[-1] in SIMULATION


def is_clock(wire):
    """A port is drawn as a clock when "clk" is in its name, its type or its constraint."""
    return "clk" in " ".join([wire.name, wire.type_mark] + (wire.constraint or [])).lower()


class PdfDrawer:
    """Draws the schematic of an entity in filename, as PDF, SVG or PNG (options.format)."""

    def __init__(self, filename, entity, options):
        data = {
            "name": entity.name,
            "fg": self.hex_color(options.color, "foreground", "black"),
            "bg": self.hex_color(options.background_color, "background", "white", options.transparency),
            "inputs": [self.wire(w) for w in entity.inputs],
            "inouts": [self.wire(w) for w in entity.inouts],
            "outputs": [self.wire(w) for w in entity.outputs],
        }
        for wire in entity.linkages:
            print("Port %s: its mode, linkage, is not drawn" % wire.name)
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

    def hex_color(self, name, which, default, alpha=1):
        try:
            color = Color(name)
        except (ValueError, AttributeError):
            print(" **** Unknown %s color '%s': revert to %s **** " % (which, name, default))
            color = Color(default)
        return color.hex_l + "%02x" % round(alpha * 255)

    @staticmethod
    def wire(wire):
        nb_wires = width(wire)
        dashed = is_simulation(wire)
        return {
            "name": wire.name,
            "label": None if nb_wires == 1 else "%s" % nb_wires,
            "bus": nb_wires != 1 and not dashed,
            "dashed": dashed,
            "clk": is_clock(wire),
        }
