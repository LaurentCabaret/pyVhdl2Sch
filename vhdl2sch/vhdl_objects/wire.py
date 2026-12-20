import re
import sys

# The width of a port, by its type.
ONE_WIRE = ("std_logic", "std_ulogic", "x01", "x01z", "ux01", "ux01z", "bit", "boolean")
INTEGERS = ("integer", "natural", "positive")
VECTORS = ("std_logic_vector", "std_ulogic_vector", "bit_vector", "boolean_vector",
           "unsigned", "signed", "u_unsigned", "u_signed", "unresolved_unsigned", "unresolved_signed",
           "ufixed", "sfixed", "u_ufixed", "u_sfixed", "unresolved_ufixed", "unresolved_sfixed")
# GHDL 6.1.0 does not synthesise a port of these types.
SIMULATION = ("real", "time", "delay_length")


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
    """up - low + 1, for bounds that add and subtract integers and other terms, as N/2+M-1: a number when the terms
    fold to an integer alone, as in 16#8#-1 downto 0 or N-1 downto N-8, 0 for a null range, else text. A product
    of literals, as 2*4, is a term that is not computed: it stays text."""
    upper, lower = integer(up), integer(low)
    if upper is not None and lower is not None:
        return max(upper - lower + 1, 0)
    coefficients = {}
    for sign, bound in ((1, up), (-1, low), (1, "1")):
        # A literal keeps its exponent and its "+" inside its term, as in the 1E+1 of N+1E+1, 1E+1*2 or 2*1E+1,
        # and not inside a name, as W1E+1. A term is folded only when it is a literal alone.
        for minus, term in re.findall(r"(-?)((?:(?<![\w#])\d[\w#]*[eE]\+\d[\d_]*|[^+-])+)", bound):
            value = -sign if minus else sign
            literal = integer(term)
            if literal is not None:
                term, value = "", value * literal
            coefficients[term] = coefficients.get(term, 0) + value
    if not any(value for term, value in coefficients.items() if term):
        return max(coefficients.get("", 0), 0)
    width = ""
    for term, value in coefficients.items():
        if term:
            width += (("-" if value < 0 else "+") + term) * abs(value)
        elif value:
            width += "%+d" % value
    return width.lstrip("+")


def range_bits(words):
    """The fewest bits that hold every value of a range of integer literals, as the words "0 to 64" (7) or
    "-128 to 127" (8): unsigned when no bound is negative, else in two's complement; 0 for a null range.
    None when a bound is not an integer literal, or the range has no "to" or "downto"."""
    directions = [i for i, word in enumerate(words) if word.lower() in ("to", "downto")]
    if not directions:
        return None
    i = directions[0]
    left, right = integer("".join(words[:i])), integer("".join(words[i + 1:]))
    if left is None or right is None:
        return None
    low, high = (left, right) if words[i].lower() == "to" else (right, left)
    if low > high:
        return 0
    if low >= 0:
        return high.bit_length()
    return max((-low - 1).bit_length(), high.bit_length()) + 1


class Wire:
    """A port as declared: its name, its type, the words of its constraint, between parentheses after the type
    (None without them), its resolution, as "x_res" or "(resolved)" (None without one), whether the type is
    followed by a range the reader does not read, as "range 7 downto 0" after a vector or a "(" never closed,
    for an integer, the words of its range after "range", as ["0", "to", "7"] (None without one), and the words of
    the constraints of its elements that follow its constraint, a list per level, as [["7", "downto", "0"]] for
    t_arr(0 to 3)(7 downto 0) ([] without them). The reader sets subtype_of, the generic constant whose subtype the
    port takes, as g in d : out g'subtype (None without one), and base, the Wire of the standard type that a type
    declared in a package comes to, as std_logic for sl, with the constraint that applies (None without one); Entity
    sets its dir.
    The words are cut as the reader cuts them: a parenthesis is a word, but "+" and "-" stay with their
    neighbours, as in "N-1" or ")-1"."""

    def __init__(self, name, type_mark, constraint, resolution, range_unread, integer_range=None,
                 element_constraints=()):
        self.name = name
        self.type_mark = type_mark
        self.constraint = constraint
        self.element_constraints = list(element_constraints)
        self.subtype_of = None
        self.base = None
        self.resolution = resolution
        self.range_unread = range_unread
        self.integer_range = integer_range
        pass

    def width(self):
        """The number of wires: 1 for a std_logic; for an integer, the bits of its range, as synthesis encodes
        them: 32 for integer, 31 for natural and positive, the bits of range_bits with a range; and for a vector,
        the width of its range "a downto b" or "a to b", after the type of its index or not, as text when it does
        not fold to a number; for the subtype of a generic constant, as g'subtype, the width of that constant, and
        for a type of a package, the width of its base. None when it is not known."""
        if self.subtype_of is not None:
            return self.subtype_of.width()
        if self.base is not None:
            return self.base.width()
        # A type can be written with its package, as ieee.std_logic_1164.std_logic.
        name = self.type_mark.lower().rsplit(".", 1)[-1]
        if name in ONE_WIRE:
            return 1
        if name in INTEGERS:
            if self.integer_range is None:
                return 32 if name == "integer" else 31
            return range_bits(self.integer_range)
        bounds = self.constraint or []
        # The range can follow the type of the index, as in (natural range 7 downto 0).
        if len(bounds) == 5 and bounds[1].lower() == "range":
            bounds = bounds[2:]
        if name in VECTORS and len(bounds) == 3:
            if bounds[1].lower() == "downto":
                return range_width(bounds[0], bounds[2])
            if bounds[1].lower() == "to":
                return range_width(bounds[2], bounds[0])
        return None

    def declared(self):
        """The Wire whose type is written as a name: the generic constant whose subtype the port takes, as g for
        d : out g'subtype, else the port itself."""
        return self if self.subtype_of is None else self.subtype_of.declared()

    def standard(self):
        """The Wire whose type is a standard one, as std_logic: the base of the type written as a name, when a package
        declares it, else that Wire."""
        declared = self.declared()
        return declared if declared.base is None else declared.base

    def subtype(self):
        """The type and its constraints, as "std_logic_vector(7 downto 0)", "t_arr(0 to 3)(7 downto 0)" or
        "natural range 0 to 7"."""
        if self.integer_range is not None:
            return "%s range %s" % (self.type_mark, " ".join(self.integer_range))
        if self.constraint is None:
            return self.type_mark
        levels = [self.constraint] + self.element_constraints
        return self.type_mark + "".join("(%s)" % " ".join(level) for level in levels)

    def verbose(self):
        sentence = " Wire: "
        sentence += self.name
        sentence += " - dir: %s" % self.dir
        sentence += " - type: %s" % self.subtype()
        print(sentence, file=sys.stderr)
