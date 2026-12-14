import re

# The width of a port, by its type.
ONE_WIRE = ("std_logic", "std_ulogic", "x01", "x01z", "ux01", "ux01z", "bit", "boolean")
INTEGERS = ("integer", "natural", "positive")
VECTORS = ("std_logic_vector", "std_ulogic_vector", "bit_vector", "boolean_vector",
           "unsigned", "signed", "u_unsigned", "u_signed", "unresolved_unsigned", "unresolved_signed",
           "ufixed", "sfixed", "u_ufixed", "u_sfixed", "unresolved_ufixed", "unresolved_sfixed")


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


class Wire:
    """A port as declared: its name, its type, the words of its constraint, between parentheses after the type
    (None without them), its resolution, as "x_res" or "(resolved)" (None without one), and whether the type is
    followed by a range the reader does not read, as "range 7 downto 0" or a "(" never closed. Entity sets its dir.
    The words are cut as the reader cuts them: a parenthesis is a word, but "+" and "-" stay with their
    neighbours, as in "N-1" or ")-1"."""

    def __init__(self, name, type_mark, constraint, resolution, range_unread):
        self.name = name
        self.type_mark = type_mark
        self.constraint = constraint
        self.resolution = resolution
        self.range_unread = range_unread
        pass

    def width(self):
        """The number of wires: 1 for a std_logic, 32 for an integer, and for a vector, the width of its range
        "a downto b" or "a to b", as text when a bound has names. None when it is not known."""
        # A type can be written with its package, as ieee.std_logic_1164.std_logic.
        name = self.type_mark.lower().rsplit(".", 1)[-1]
        if name in ONE_WIRE:
            return 1
        if name in INTEGERS:
            return 32
        bounds = self.constraint or []
        if name in VECTORS and len(bounds) == 3:
            if bounds[1].lower() == "downto":
                return range_width(bounds[0], bounds[2])
            if bounds[1].lower() == "to":
                return range_width(bounds[2], bounds[0])
        return None

    def subtype(self):
        """The type and its constraint, as "std_logic_vector(7 downto 0)"."""
        if self.constraint is None:
            return self.type_mark
        return "%s(%s)" % (self.type_mark, " ".join(self.constraint))

    def verbose(self):
        sentence = " Wire: "
        sentence += self.name
        sentence += " - dir: %s" % self.dir
        sentence += " - type: %s" % self.subtype()
        print(sentence)
