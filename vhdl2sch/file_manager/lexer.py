"""The words of a VHDL text: its comments, strings, characters and extended identifiers, and its names."""
import codecs
import re

# The reserved words of the operators, of a range and of a conditional expression: a ' right after one of them
# begins a character.
BEFORE_A_CHARACTER = ("abs", "and", "downto", "else", "mod", "nand", "nor", "not", "or", "range", "rem", "rol", "ror",
                      "sla", "sll", "sra", "srl", "to", "when", "xnor", "xor")
# A comment, a string, a character, or an extended identifier, which can hold spaces, ";" or "--".
# A comment ends at the end of the line, which a vertical tab or a form feed also marks; Python already reads a
# carriage return as a new line.
# The ' after a name or a ")" is that of an attribute or a qualified expression, as in t'('0'); after one of these
# reserved words, it begins a character, as in true and';', range'a' to'z' or ';' when b else';'.
LEXEMES = re.compile(r'--[^\n\v\f]*|/\*[\s\S]*?\*/|"(?:[^"\n]|"")*"|\\(?:[^\\\n]|\\\\)*\\|\'(?:(?<![\w)\]\\]\')|%s).\''
                     % "|".join(r"(?<=\b%s')" % word for word in BEFORE_A_CHARACTER), re.IGNORECASE)


def plain(text):
    """text with each extended identifier as its name: the backslashes around it only allow a space or another
    character, and a doubled one inside stands for one. \\ent A\\ gives ent A, \\a\\\\b\\ gives a\\b. A string, a
    character or a comment keeps its backslashes, as LEXEMES tells them."""
    return LEXEMES.sub(lambda part: part[0][1:-1].replace("\\\\", "\\") if part[0][0] == "\\" else part[0], text)


def read_text(path):
    """The text of the file, in UTF-16 when it starts with its byte order mark, in UTF-8 or else in ISO 8859-1, the
    character set of the VHDL standard, and the encoding that decoded it. The byte order mark is not part of the
    text."""
    with open(path, "rb") as file:
        encoding = "utf-16" if file.read(2) in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else "utf-8"
    try:
        with open(path, encoding=encoding) as file:
            text = file.read().removeprefix("\ufeff")
    except UnicodeDecodeError:
        encoding = "latin-1"
        with open(path, encoding=encoding) as file:
            text = file.read()
    # hide marks the text with NUL characters. A file in UTF-16 without a byte order mark has one beside each letter.
    return text.replace("\0", ""), encoding


def hide(text):
    """text without its comments, and with its strings, characters and extended identifiers hidden, and the list of
    them: each one is replaced by its number in the list, between two NUL characters."""
    literals = []

    def hide_one(match):
        if match.group().startswith("--"):
            return ""
        # A comment between two words keeps them apart.
        if match.group().startswith("/*"):
            return " "
        literals.append(match.group())
        return "\0%d\0" % (len(literals) - 1)
    return LEXEMES.sub(hide_one, text), literals


def show(word, literals):
    """word with the literals that hide hid in it."""
    return re.sub("\0([0-9]+)\0", lambda match: literals[int(match.group(1))], word)


def clean(text):
    """text on one line, cut into words: a parenthesis and ":" are words, but "+" and "-" stay with their
    neighbours, as in "N-1" or ")-1", and ";" with the word before it."""
    clean_line = " ".join(text.split()) + " "
    clean_line = clean_line.replace(':', ' : ')
    clean_line = clean_line.replace('(', ' ( ')
    clean_line = clean_line.replace(')', ' ) ')
    clean_line = clean_line.replace(' -', '-')
    clean_line = clean_line.replace('- ', '-')
    clean_line = clean_line.replace(' +', '+')
    clean_line = clean_line.replace('+ ', '+')
    clean_line = clean_line.replace(' ;', ';')
    clean_line = clean_line.replace('\n', '')
    # A bound glued to the word before it, by its sign as in "(-1 downto -8)" or "range -128 to 127", or as a
    # character hidden by hide, as in "range'a' to'z'", is set apart from that word.
    clean_line = re.sub(r"(?i)(\(|\bdownto|\bto|\brange)([-+\0])", r"\1 \2", clean_line)
    return clean_line


def key(name):
    """name as VHDL compares it: a basic identifier without its case, an extended identifier as written."""
    return name if name.startswith("\\") else name.lower()


def uses_of(words):
    """The (library, package, item) of each name of a use clause, its words after "use": "surf.StdRtlPkg.all" gives
    ("surf", "StdRtlPkg", "all"). "work.p" makes the name of the package visible, not its types: it gives
    ("work", "p", None), and "work.all" gives ("work", "all", None). A name of another length is left out."""
    uses = []
    for name in "".join(words).split(","):
        parts = name.split(".")
        if len(parts) == 3:
            uses.append(tuple(parts))
        elif len(parts) == 2:
            uses.append((parts[0], parts[1], None))
    return uses
