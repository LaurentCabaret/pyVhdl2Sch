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


# A bound, read as tokens: an integer literal, with its base and its exponent, as 16#F# or 1E+1; an extended
# identifier, as \N\; a name, with its library and its package, as work.p.c, and its attributes, as a'length; "**";
# or one of + - * / ( ) ,.
EXTENDED = r"\\(?:[^\\]|\\\\)*\\"
TOKEN = re.compile(r"(\d[\d_]*(?:#[\w.]*#)?(?:[eE][-+]?[\d_]+)?"
                   r"|%s|[a-zA-Z]\w*(?:\.(?:[a-zA-Z]\w*|%s))*(?:'[a-zA-Z]\w*)*"
                   r"|\*\*|[-+*/(),])" % (EXTENDED, EXTENDED))
# A conversion to one of these types keeps the value of the bound, as integer(ceil(x)) is ceil(x).
CONVERSIONS = ("integer", "natural", "positive", "real")
# These functions of a real give a whole number, which a conversion to integer keeps, as in integer(ceil(log2(x))).
WHOLE = ("ceil", "floor", "round", "trunc")


def outside(text, operators):
    """Whether one of the operators is written in text outside parentheses, as "/" in N/2 but not in f(N/2)."""
    depth = 0
    for part in re.findall(EXTENDED + r"|\*\*|.", text):
        if part == "(":
            depth += 1
        elif part == ")":
            depth -= 1
        elif depth == 0 and part in operators:
            return True
    return False


def key(name):
    """A name as VHDL compares it: in small letters, but for its extended identifiers, whose case counts."""
    return re.sub(EXTENDED + r"|[^\\]+", lambda part: part[0] if part[0][0] == "\\" else part[0].lower(), name)


class Sum:
    """A sum of terms with integer coefficients, as 2*N+4: a term is a product of names, () for the number alone.
    A name can be a whole expression that is not computed, as ceil(log2(N)) or N/8; it is shown as written.
    real says that the sum holds a real, as real(N)/real(M), which a conversion to integer rounds; argument is the
    sum that a conversion to real is given, as N in real(N), else None; whole says that it is a call that gives a
    whole number, as ceil(x)."""

    def __init__(self, coefficients=None, shown=None, real=False):
        self.coefficients = coefficients or {}
        # By the key of a term: the term as it was first written, as N*M for (m, n), and whether its coefficient was
        # written after it, as in N*8.
        self.shown = shown or {}
        self.real = real
        self.argument = None
        self.whole = False

    @staticmethod
    def name(text, real=False):
        return Sum({(key(text),): 1}, {(key(text),): (text, False)}, real)

    @staticmethod
    def number(value):
        return Sum({(): value})

    def number_alone(self):
        """The value of the sum, when it has no name; else None."""
        return self.coefficients.get((), 0) if all(term == () for term in self.coefficients) else None

    def add(self, other, sign=1):
        """Adds sign times other to this sum, in place."""
        for term, value in other.coefficients.items():
            value = self.coefficients.get(term, 0) + sign * value
            if value:
                self.coefficients[term] = value
            else:
                self.coefficients.pop(term, None)
            if term in other.shown:
                self.shown.setdefault(term, other.shown[term])
        self.real = self.real or other.real
        return self

    def times(self, other):
        # A sum is expanded by a number only, as 2*(N+1); (N+1)*M stays as written.
        if (len(self.coefficients) > 1 and other.number_alone() is None or
                len(other.coefficients) > 1 and self.number_alone() is None):
            return Sum.name("%s*%s" % (self.text(True), other.text(True, ("/",))), self.real or other.real)
        product = Sum(real=self.real or other.real)
        for term, value in self.coefficients.items():
            for term2, value2 in other.coefficients.items():
                (text, after), (text2, after2) = self.shown.get(term, ("", False)), other.shown.get(term2, ("", False))
                both = tuple(sorted(term + term2))
                # A number written after the names keeps its place, as the 8 of N*8.
                after = (after or after2) if text and text2 else (text != "" or after2)
                # M*(N/2) is not M*N/2, which divides M*N.
                if text and outside(text2, ("/",)):
                    text2 = "(%s)" % text2
                written = ("*".join(part for part in (text, text2) if part), after)
                product.add(Sum({both: value * value2}, {both: written} if both else {}))
        return product

    def text(self, operand=False, strict=()):
        """The sum as text, as 2*N+4 or N*8+4, its terms in the order they were first written. As the operand of an
        expression not computed, between parentheses when it has more than one term or a sign, as (N+1)/2, or one of
        the operators strict outside parentheses, as the 2*M of N/(2*M)."""
        text = ""
        for term, value in self.coefficients.items():
            if term == ():
                text += "%+d" % value
                continue
            name, after = self.shown[term]
            if abs(value) != 1:
                # 2*(N/2) is not 2*N/2, which divides 2*N.
                if not after and outside(name, ("/",)):
                    name = "(%s)" % name
                name = "%s*%d" % (name, abs(value)) if after else "%d*%s" % (abs(value), name)
            text += ("-" if value < 0 else "+") + name
        text = text.lstrip("+") or "0"
        if operand and (len(self.coefficients) > 1 or text[0] == "-" or outside(text, strict)):
            return "(%s)" % text
        return text


class Bound:
    """Reads the tokens of a bound as a Sum. Raises ValueError on what it does not read."""

    def __init__(self, text):
        self.tokens, i, text = [], 0, text.strip()
        while i < len(text):
            match = TOKEN.match(text, i)
            if not match:
                raise ValueError(text[i:])
            self.tokens.append(match[1])
            i = match.end()
            while i < len(text) and text[i].isspace():
                i += 1
        self.i = 0

    def read(self):
        value = self.expression()
        if self.i != len(self.tokens):
            raise ValueError(self.tokens[self.i])
        return value

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def take(self, expected=None):
        token = self.peek()
        if token is None or (expected is not None and token != expected):
            raise ValueError(expected)
        self.i += 1
        return token

    def expression(self):
        sign = 1
        if self.peek() in ("+", "-"):
            sign = 1 if self.take() == "+" else -1
        value = self.term()
        if sign == 1 and self.peek() not in ("+", "-"):
            # A term alone is given as read: the argument of a call can be a conversion, as real(N) in log2(real(N)).
            return value
        value = Sum().add(value, sign)
        while self.peek() in ("+", "-"):
            sign = 1 if self.take() == "+" else -1
            value.add(self.term(), sign)
        return value

    def term(self):
        value = self.factor()
        while self.peek() in ("*", "/"):
            if self.take() == "*":
                value = value.times(self.factor())
                continue
            divisor = self.factor()
            a, b = value.number_alone(), divisor.number_alone()
            if a is not None and b:
                # VHDL divides integers toward zero.
                value = Sum.number((abs(a) // abs(b)) * (1 if (a < 0) == (b < 0) else -1))
            else:
                value = Sum.name("%s/%s" % (value.text(True), divisor.text(True, ("*", "/"))),
                                 value.real or divisor.real)
        return value

    def factor(self):
        value = self.primary()
        if self.peek() == "**":
            self.take()
            exponent = self.primary()
            a, b = value.number_alone(), exponent.number_alone()
            # Computed only when it fits in an integer of VHDL, without computing a huge power first.
            if a is not None and b is not None and 0 <= b <= 64 and abs(a ** b) < 2 ** 63:
                return Sum.number(a ** b)
            return Sum.name("%s**%s" % (value.text(True, ("*", "/", "**")), exponent.text(True, ("*", "/", "**"))),
                            value.real or exponent.real)
        return value

    def primary(self):
        token = self.take()
        if token == "(":
            value = self.expression()
            self.take(")")
            return value
        if token[0].isdigit():
            value = integer(token)
            # A literal VHDL refuses, or that does not fit in 63 bits, stays as written.
            return Sum.name(token) if value is None else Sum.number(value)
        if token in ("+", "-", "*", "/", "**", ")", ","):
            raise ValueError(token)
        if self.peek() != "(":
            return Sum.name(token)
        self.take()
        arguments = [self.expression()]
        while self.peek() == ",":
            self.take()
            arguments.append(self.expression())
        self.take(")")
        if key(token) in CONVERSIONS and len(arguments) == 1:
            (argument,) = arguments
            # A conversion to real is kept but as the argument of a call, as in log2(real(N)), or of a conversion to
            # integer, as in integer(real(N)), whose value it does not change. A conversion to integer is dropped,
            # but around a real that it rounds, as integer(real(N)/real(M)).
            if key(token) == "real":
                converted = Sum.name("real(%s)" % argument.text(), True)
                converted.argument = argument
                return converted
            if argument.argument is not None:
                return argument.argument
            if not argument.real or argument.whole:
                return argument
        # A function of a real gives a real, as log2(real(N)), which a conversion to integer rounds; a conversion
        # kept, as natural(real(N)/real(M)), gives an integer.
        real = key(token) not in CONVERSIONS and any(argument.real for argument in arguments)
        arguments = [argument if argument.argument is None else argument.argument for argument in arguments]
        called = Sum.name("%s(%s)" % (token, ",".join(argument.text() for argument in arguments)), real)
        called.whole = key(token) in WHOLE
        return called


def range_width(up, low):
    """up - low + 1, for bounds written as expressions of integers and names, with + - * / ** and calls, as
    (2 * N)-1: a number when the names cancel out or there are none, as in 16#8#-1 downto 0 or N-1 downto N-8, 0
    for a null range; else text, as 2*N, where what is not computed stays as written, as N/8 or ceil(log2(N)).
    None for a bound it does not read, as N mod 4."""
    try:
        width = Sum().add(Bound(up).read()).add(Bound(low).read(), -1).add(Sum.number(1))
    # Too many parentheses, one inside the other, exceed the depth of the Python stack.
    except (ValueError, RecursionError):
        return None
    number = width.number_alone()
    return width.text() if number is None else max(number, 0)


def depth_zero(words):
    """The indexes of the words outside parentheses. The words are cut as the reader cuts them: "(" is a word, but
    ")-1" is one too."""
    depth, indexes = 0, []
    for i, word in enumerate(words):
        if depth == 0:
            indexes.append(i)
        bare = re.sub(EXTENDED, "", word)
        depth += bare.count("(") - bare.count(")")
    return indexes


def vector_width(words):
    """The width of the range of a vector, as the words of its constraint give it: "a downto b" or "a to b", after
    the type of its index or not, as in (natural range 7 downto 0). None when it is not one range."""
    outside = depth_zero(words)
    ranges = [i for i in outside if words[i].lower() == "range"]
    if ranges:
        words = words[ranges[-1] + 1:]
        outside = depth_zero(words)
    directions = [i for i in outside if words[i].lower() in ("to", "downto")]
    if len(directions) != 1:
        return None
    i = directions[0]
    up, low = " ".join(words[:i]), " ".join(words[i + 1:])
    if words[i].lower() == "to":
        up, low = low, up
    return range_width(up, low)


def integer_bounds(words):
    """The bounds of the range of an integer, as the words "0 to DEPTH" give it: (left, direction, right), the
    bounds read as Sums, as range_width reads those of a vector. None when it is not one range, or a bound is not
    read."""
    directions = [i for i in depth_zero(words) if words[i].lower() in ("to", "downto")]
    if len(directions) != 1:
        return None
    i = directions[0]
    try:
        left, right = Bound(" ".join(words[:i])).read(), Bound(" ".join(words[i + 1:])).read()
    # Too many parentheses, one inside the other, exceed the depth of the Python stack.
    except (ValueError, RecursionError):
        return None
    return left, words[i].lower(), right


def range_bits(words):
    """The fewest bits that hold every value of a range of integers, as the words "0 to 64" (7), "-128 to 127" (8)
    or "0 to 2**8-1" (8): unsigned when no bound is negative, else in two's complement; 0 for a null range.
    None when a bound is not a number, as in "0 to DEPTH", or the range has no "to" or "downto"."""
    directions = [i for i, word in enumerate(words) if word.lower() in ("to", "downto")]
    if not directions:
        return None
    i = directions[0]
    left, right = integer("".join(words[:i])), integer("".join(words[i + 1:]))
    if left is None or right is None:
        bounds = integer_bounds(words)
        if bounds is None:
            return None
        left, right = bounds[0].number_alone(), bounds[2].number_alone()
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
        self.integer_type = None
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
        if name in VECTORS and self.constraint:
            return vector_width(self.constraint)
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
