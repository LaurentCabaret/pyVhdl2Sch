#!/usr/bin/python
# -*- coding: utf-8 -*-

import os
import re
import sys
from vhdl2sch.file_manager.lexer import clean, hide, key, read_text, show, uses_of
from vhdl2sch.file_manager.library import Library
from vhdl2sch.vhdl_objects.entity import Entity
from vhdl2sch.vhdl_objects.wire import INTEGERS, ONE_WIRE, SIMULATION, VECTORS, Wire
from vhdl2sch.tools import messages
from vhdl2sch.tools.messages import report
from vhdl2sch.tools.options import Options

# What hide_literals leaves of a comment alone on its line.
MARK = "\1"

# The types whose width the drawing knows, or that it draws dashed.
STANDARD = ONE_WIRE + INTEGERS + VECTORS + SIMULATION


def entity_declaration(words):
    """The index of the word "entity" that starts the declaration "entity name is" in the lowercase words of a
    statement, or None."""
    for i in range(len(words) - 2):
        if words[i] == "entity" and words[i + 2] == "is":
            return i
    return None


class Vhdl_reader:

    """
    Vhdl_reader take the .vhd file and return its entities, in the order of the file
    """

    def __init__(self, filename, options, library=None):
        self.long_file_name = filename
        self.extract_file_name(self.long_file_name)

        self.text = self.read_file()
        # The packages that declare the types of the ports: by default, those of the file itself.
        if library is None:
            library = Library()
            library.read_text(self.text)
        self.library = library

        self.entities = []
        declarations = self.parse_vhdl_file()
        unread = []
        # The entity being read; what precedes it since the entity before it; its declaration, its ";" kept as words,
        # up to the ";" before its first word "end"; its generic and port clauses, a statement per line; and its
        # declaration as the code writes it, without its comments.
        for declaration in declarations:
            self.entity, self.lib_part, self.header_part, self.entity_part, self.source = declaration
            if len(declarations) > 1:
                messages.current_entity = self.entity.name
            # The generic constants of the entity, by name, whose subtype a port can take.
            self.generics = {}
            self.uses = self.context_uses()
            self.parse_generics()
            self.entity.generics = self.written_generics()
            self.parse_entity_part()
            unread += [package for package in self.unread_packages() if package not in unread]
            self.entities.append(self.entity)
        messages.current_entity = None
        self.report_unread_packages(unread)
        # The first entity, or one without a name when the file has none.
        self.entity = self.entities[0] if self.entities else Entity()

        if options.verbose is True:
            self.verbose()

    def extract_file_name(self, long_file_name):
        self.filename = long_file_name.split("/")[-1]

    def parse_vhdl_file(self):
        """The entities declared in the file, each one with the text to read its generics and its ports in: a list of
        [entity, lib_part, header_part, entity_part, source]. entity_part keeps the marks of the comments."""
        declarations = []
        state, lib_part = "start_parsing", ""
        vhdl_part = ""
        hidden = self.hide_literals(self.text)
        for raw_line in hidden.split("\n"):
            # add spaces around some symbols
            raw_line = self.clean_line(raw_line)
            # put all the file on one line
            vhdl_part = vhdl_part + raw_line

        # split the line at each ;
        # clean_line keeps each ";": the statements of hidden, as the code writes them, are the same ones.
        for source, marked_line in zip(hidden.replace(MARK, " ").split(";"), vhdl_part.split(";")):
            raw_line = marked_line.replace(MARK, " ")
            # split the line at each space
            real_words = raw_line.split()
            # the same but  with lowercase
            clean_words = raw_line.lower().split()

            # remove blank line (just in case)
            # need to find a case
            if len(clean_words) == 0:
                continue

            # now the file looks better we can parse it much easier
            # look at it if you want
            # print raw_line
            if state == "start_parsing":
                # An entity is declared by "entity name is": "entity work.child port map" in an architecture, or
                # "use entity work.comp" in a configuration, instantiates one.
                locate_entity = entity_declaration(clean_words)
                if locate_entity is not None:
                    entity = Entity()
                    entity.set_name(self.show_literals(real_words[locate_entity + 1]))
                    header_part = " ".join(real_words[locate_entity:]) + " ; "
                    entity_part = ""
                    # and look for port definitions
                    # Without generic and port clauses, "entity tb is" is followed by "end" or "begin".
                    if clean_words[locate_entity + 3:locate_entity + 4] not in (["end"], ["begin"]):
                        state = "parse_entity"

                    # if port definition is just after entity (eg no
                    # Generic)

                    if "port" in clean_words:
                        marked_words = marked_line.split()
                        locate_port = [word.lower() for word in marked_words].index("port")
                        entity_part = " ".join(marked_words[locate_port:]) + " \n"
                    declarations.append([entity, lib_part, header_part, entity_part, source])
                    lib_part = ""
                else:
                    lib_part += raw_line + "\n"
            elif "end" in clean_words:
                state = "start_parsing"
            else:
                declarations[-1][2] += raw_line + " ; "
                declarations[-1][3] += marked_line + "\n"
                declarations[-1][4] += ";" + source
        return declarations

    def parse_generics(self):
        """
        Reads the generic constants of the entity, as g : std_logic_vector(7 downto 0) := x"00", whose subtype a port
        can take, as in d : out g'subtype. A generic type, subprogram or package is not read.
        """
        words = self.header_part.split()
        lower = [word.lower() for word in words]
        if "generic" not in lower:
            return
        clause = self.constraint(words[lower.index("generic") + 1:])
        if clause is None:
            return
        for declaration in self.cut_declarations(clause):
            declaration = " ".join(declaration)
            first = declaration.split()[:1]
            if first and first[0].lower() in ("type", "function", "procedure", "impure", "pure", "package"):
                continue
            names, colon, subtype = declaration.partition(":")
            names = names.split()
            if names[:1] and names[0].lower() == "constant":
                names = names[1:]
            words = subtype.split()
            if words[:1] and words[0].lower() == "in":
                words = words[1:]
            # A declaration without a subtype after ":", or of another mode than in, is not valid VHDL.
            if (not colon or not words or words[0].lower() in ("out", "inout", "buffer", "linkage")
                    or not (self.is_name(self.show_literals(words[0])) or words[0] == "(")):
                continue
            for name in " ".join(names).split(","):
                if len(name.split()) == 1:
                    wire = self.read_declaration(name + " : " + subtype)[0]
                    self.resolve(wire)
                    self.generics[self.key(wire.name)] = wire

    def written_generics(self):
        """The declarations of the generics of the entity, of any kind, as the code writes them, each one on one line:
        "WIDTH, DEPTH : positive := 8"."""
        start = re.search(r"\bentity\s+\S+\s+is\s+generic\s*(?=\()", self.source, re.IGNORECASE)
        clause = self.constraint(re.findall(r"[();]|[^();]+", self.source[start.end():])) if start else None
        declarations = [" ".join("".join(words).split()) for words in self.cut_declarations(clause or [])]
        # VHDL-2019 allows a ";" after the last one.
        return [self.show_literals(declaration) for declaration in declarations if declaration]

    def cut_declarations(self, words):
        """The words of each declaration of a generic clause, cut at the ";" outside parentheses: a ";" inside them
        parts the parameters of a generic subprogram."""
        declarations, depth = [[]], 0
        for word in words:
            depth += word.count("(") - word.count(")")
            if word == ";" and depth == 0:
                declarations.append([])
            else:
                declarations[-1].append(word)
        return declarations

    def key(self, name):
        """name as VHDL compares it: a basic identifier without its case, an extended identifier as written."""
        return key(name)

    def parse_entity_part(self):
        state = "start_parsing"
        for raw_line in self.entity_part.split("\n"):
            raw_line = self.clean_line(raw_line)
            clean_words = raw_line.lower().split()
            # Generic not used so we neglect it
            if state == "start_parsing":
                if "port" in clean_words:
                    state = "parse_port"
                    raw_line = self.remove_port_from_text(raw_line)
                    depth = 1

            if state == "parse_port":
                # A comment alone on its line, before a port, begins a group.
                if MARK in raw_line.partition(":")[0]:
                    self.entity.begin_group()
                clean_words = self.clean_line(raw_line.replace(MARK, " ")).split()
                # The clause ends at the ")" of "port (": a constant or an assertion after it is no port. This
                # ")" can also come alone, after the ";" that VHDL-2019 allows after the last port.
                for i, word in enumerate(clean_words):
                    depth += word.count("(") - word.count(")")
                    if depth == 0:
                        clean_words, state = clean_words[:i], "after_port"
                        break
                raw_line = " ".join(clean_words)

                if len(clean_words) > 0:
                    if clean_words[0].lower() == "signal":
                        raw_line = self.remove_signal_from_text(raw_line)
                    names, colon, declaration = raw_line.partition(":")
                    # The names are followed by ":", and not by the ":" of ":=", which clean_line cuts as ": =", the
                    # "=" glued to the value or not: "a, b in bit" lacks it, which VHDL refuses.
                    if not colon or declaration.lstrip().startswith("="):
                        report('%s: ":" is expected after the names, so it is not read as a port'
                              % self.show_literals(" ".join(raw_line.split())).replace(": =", ":="))
                    else:
                        for name in names.split(","):
                            # A name is one word: "a b : in bit" lacks a comma, which VHDL refuses.
                            if len(name.split()) > 1:
                                report('%s: one name is expected before ":", so it is not read as a port'
                                      % " ".join(self.show_literals(word) for word in name.split()))
                                continue
                            self.extract_wire(name + " " + colon + declaration)
                if state == "after_port":
                    break

        pass

    def remove_port_from_text(self, text):
        words_lower = text.split()
        index = words_lower.index("(")
        words = words_lower[index + 1:]
        return " ".join(words)

    def remove_signal_from_text(self, text):
        return text.split(None, 1)[1]

    def extract_wire(self, vhdl_wire_line):
        """
        Extract a port from a line of VHDL code: its name, mode, resolution, type and constraint, as written
        """
        wire, mode = self.read_declaration(vhdl_wire_line)
        self.resolve(wire)
        if mode == "in":
            self.entity.add_input(wire)

        if mode == "out" or mode == "buffer":
            self.entity.add_output(wire, mode)

        if mode == "inout":
            self.entity.add_inout(wire)

        if mode == "linkage":
            self.entity.add_linkage(wire)

    def read_declaration(self, vhdl_wire_line):
        """
        The Wire of a port or a generic constant declared in a line of VHDL code, "name : mode subtype", and its mode,
        in small letters: "in" when the line has none.
        """
        return self.read_words([self.show_literals(word) for word in vhdl_wire_line.split()])

    def read_words(self, vhdl_wire_words):
        """read_declaration, for the words of the line, with their literals."""
        vhdl_wire_words = list(vhdl_wire_words)
        # A port declared without a mode is an input.
        if vhdl_wire_words[2].lower() not in ("in", "out", "inout", "buffer", "linkage"):
            vhdl_wire_words.insert(2, "in")
        resolution = None
        # A resolution function can come before the type, as in "p : out x_res std_logic": two names then follow
        # each other, since a type is followed only by "(", "range", "bus", ":=" or nothing.
        if len(vhdl_wire_words) > 4 and self.is_name(vhdl_wire_words[3]) and self.is_name(vhdl_wire_words[4]):
            resolution = vhdl_wire_words.pop(3)
        # So can a resolution between parentheses, from VHDL-2008, as in "a : in (resolved) std_ulogic_vector".
        elements = self.constraint(vhdl_wire_words[3:])
        if elements is not None and len(vhdl_wire_words) > 5 + len(elements):
            resolution = "(%s)" % " ".join(elements)
            del vhdl_wire_words[3:5 + len(elements)]
        after_type = vhdl_wire_words[4:]
        constraint = self.constraint(after_type)
        # The elements of an array can be constrained after it, at each level, as in t_arr(0 to 3)(7 downto 0).
        element_constraints = []
        rest = after_type[len(constraint) + 2:] if constraint is not None else []
        level = self.constraint(rest)
        while level is not None:
            element_constraints.append(level)
            rest = rest[len(level) + 2:]
            level = self.constraint(rest)
        # An integer can have a range, as "natural range 0 to 7", up to ":=", cut as ": =", "bus" or the end; so can
        # a type of a package, which may come to an integer.
        integer_range = None
        type_name = vhdl_wire_words[3].lower().rsplit(".", 1)[-1]
        if ((type_name in INTEGERS or type_name not in STANDARD) and after_type[:1]
                and after_type[0].lower() == "range"):
            ends = [i for i, word in enumerate(after_type) if word.lower() in (":", "bus")]
            integer_range = after_type[1:ends[0] if ends else len(after_type)]
        # Without a constraint, the type is followed by ":=", cut as ": =", by "bus" or by nothing. Other words, as
        # "range 7 downto 0" after a vector or a "(" never closed, are a range the reader does not read.
        range_unread = (constraint is None and integer_range is None and len(after_type) > 0
                        and after_type[0].lower() not in (":", "bus"))
        wire = Wire(vhdl_wire_words[0], vhdl_wire_words[3], constraint, resolution, range_unread, integer_range,
                    element_constraints)
        # The type can be the subtype of a generic constant, as in d : out g'subtype.
        prefix, tick, attribute = vhdl_wire_words[3].rpartition("'")
        if tick and attribute.lower() == "subtype":
            wire.subtype_of = self.generics.get(self.key(prefix))
        return wire, vhdl_wire_words[2].lower()

    def context_uses(self):
        """The (library, package, item) of the use clauses that precede the entity, after the end of any design unit
        before it."""
        uses = []
        for statement in self.lib_part.split("\n"):
            words = [self.show_literals(word) for word in statement.split()]
            lower = [word.lower() for word in words]
            if lower[:1] == ["use"]:
                uses += uses_of(words[1:])
            elif lower[:1] in (["end"], ["package"], ["architecture"], ["configuration"]):
                uses = []
        return uses

    def resolve(self, wire):
        """When the type of wire is declared in a package of the library, made visible by the use clauses of the
        entity, sets wire.base to a Wire of the standard type it comes to, with the constraint that applies:
        that of wire, or else that of the declaration. A type that does not come to one wire, a vector of one wire
        elements or an integer, as a record, an enumeration or an array of vectors, is left as it is."""
        if (wire.subtype_of is not None or "'" in wire.type_mark
                or wire.type_mark.lower().rsplit(".", 1)[-1] in STANDARD):
            return
        self.integer_type = None
        found = self.base_type(wire.type_mark, self.uses, wire.constraint, wire.integer_range, 0)
        if found is None:
            return
        type_mark, constraint, integer_range = found
        range_unread = wire.range_unread and constraint is None
        # A range written after a type that comes to a vector, as slv range 7 downto 0, is not read.
        if wire.integer_range is not None and type_mark.lower().rsplit(".", 1)[-1] not in INTEGERS:
            range_unread, integer_range = constraint is None, None
        wire.base = Wire(wire.name, type_mark, constraint, None, range_unread, integer_range, wire.element_constraints)
        wire.base.integer_type = self.integer_type

    def base_type(self, type_mark, uses, constraint, integer_range, depth):
        """The standard type that type_mark comes to, through the declarations of the library, with the constraint
        and the integer range that apply, the outer ones first: (type, constraint, integer range), or None.
        An array of one wire elements comes to std_logic_vector; a type of integer range to integer, of real range
        to real, a physical type to time."""
        if type_mark.lower().rsplit(".", 1)[-1] in STANDARD:
            return type_mark, constraint, integer_range
        # A declaration that names itself, directly or not, is not followed forever.
        if depth > 16:
            return None
        found = self.library.find(type_mark, uses)
        if found is None:
            return None
        words, package = found
        lower = [word.lower() for word in words]
        if lower[:1] == ["array"]:
            index = self.constraint(words[1:])
            rest = words[len(index) + 3:] if index is not None else []
            # An array of more than one index, as array (natural range <>, natural range <>) of std_logic, is not a
            # vector: it keeps its name.
            if len(rest) < 2 or rest[0].lower() != "of" or not self.is_name(rest[1]) or self.top_level_comma(index):
                return None
            # The index is a range of integers, as (0 to 7), (natural range <>) or (natural range 0 to 7); an index
            # of an enumeration, as (state) or (state range idle to run), keeps the name of the array.
            lower_index = [word.lower() for word in index]
            if "range" in lower_index:
                if lower_index.index("range") != 1 or lower_index[0].rsplit(".", 1)[-1] not in INTEGERS:
                    return None
            elif "to" not in lower_index and "downto" not in lower_index:
                return None
            elif any(word.startswith("'") or key(word) in self.library.literals for word in index):
                return None
            element = self.read_words(["e", ":", "in"] + rest[1:])[0]
            base = self.base_type(element.type_mark, package.scope(), element.constraint, element.integer_range,
                                  depth + 1)
            if base is None or base[0].lower().rsplit(".", 1)[-1] not in ONE_WIRE:
                return None
            # Without "<>", the index gives the range, unless the port gives its own.
            if "<>" not in index and constraint is None:
                constraint = index
            return "std_logic_vector", constraint, None
        if lower[:1] == ["range"]:
            if "units" in lower:
                return "time", None, None
            # A bound written as a real literal, as 5.0; work.c.MAXV is a name.
            if any("." in word and word.lstrip("+-")[:1].isdigit() for word in words[1:]):
                return "real", None, None
            # The first type of integer range met, as lvl for type lvl is range 0 to N: the port is of that type,
            # not of integer.
            if self.integer_type is None:
                self.integer_type = type_mark.rsplit(".", 1)[-1]
            return "integer", None, integer_range if integer_range is not None else words[1:]
        if not words or not self.is_name(words[0]) or lower[0] in ("record", "access", "file", "protected"):
            return None
        subtype = self.read_words(["e", ":", "in"] + words)[0]
        return self.base_type(subtype.type_mark, package.scope(),
                              constraint if constraint is not None else subtype.constraint,
                              integer_range if integer_range is not None else subtype.integer_range, depth + 1)

    def top_level_comma(self, words):
        """True when words hold a "," outside parentheses, as the two indexes of (0 to 3, 7 downto 0)."""
        depth = 0
        for word in words:
            for character in word:
                depth += {"(": 1, ")": -1}.get(character, 0)
                if character == "," and depth == 0:
                    return True
        return False

    def unread_packages(self):
        """The packages that the entity uses and that are not read, outside the libraries ieee and std, when a port has
        a type that no package read declares: they may declare it."""
        types = [wire.standard().type_mark for wire in self.entity.ports]
        if all(type_mark.lower().rsplit(".", 1)[-1] in STANDARD or "'" in type_mark
               or self.library.find(type_mark, self.uses) is not None for type_mark in types):
            return []
        unread = []
        for library, package, item in self.uses:
            if (library.lower() not in ("ieee", "std") and package.lower() != "all"
                    and key(package) not in self.library.packages and key(package) not in self.library.instances
                    and package not in unread):
                unread.append(package)
        return unread

    def report_unread_packages(self, unread):
        """A message on the packages of unread_packages, for all the entities of the file."""
        if len(unread) == 1:
            report("package %s is not read, so the types it may declare are drawn by their names: give its file, "
                   "or its folder with -L" % unread[0])
        elif unread:
            report("packages %s are not read, so the types they may declare are drawn by their names: give their "
                   "files, or their folders with -L" % ", ".join(unread))

    def is_name(self, word):
        """
        True when word is a name, as of a type or a function: it begins with a letter or is an extended identifier,
        and is not "range" or "bus", which can follow a type.
        """
        return (word[:1].isalpha() or word[:1] == "\\") and word.lower() not in ("range", "bus")

    def constraint(self, words):
        """
        The words between the "(" that starts words and its ")", or None when words does not start with "("
        or this ")" is missing.
        """
        if words[:1] != ["("]:
            return None
        depth = 0
        for i, word in enumerate(words):
            # clean_line can glue a parenthesis to a sign, as in ")-1".
            depth += word.count("(") - word.count(")")
            if depth == 0:
                return words[1:i]
        return None

    def hide_literals(self, text):
        """
        text without its comments, and with its strings, characters and extended identifiers hidden in
        self.literals: each one is replaced by its number in the list, between two NUL characters. A comment alone on
        its line leaves a MARK.
        """
        text = re.sub(r"^[ \t]*(?=--)", " %s " % MARK, text.replace(MARK, " "), flags=re.MULTILINE)
        hidden, self.literals = hide(text)
        return hidden

    def show_literals(self, word):
        """word with the literals that hide_literals hid in it."""
        return show(word, self.literals)

    def clean_line(self, text):
        return clean(text)

    def verbose(self):
        """The ports read, on stderr: stdout keeps only the names of the files written."""
        sys.stdout.flush()
        print("input file: %s" % self.filename, file=sys.stderr)
        for entity in self.entities or [self.entity]:
            print("entity name: %s" % entity.name, file=sys.stderr)
            for mode, wires in (("inputs", entity.inputs), ("outputs", entity.outputs), ("inouts", entity.inouts),
                                ("linkages", entity.linkages)):
                print("%d %s" % (len(wires), mode), file=sys.stderr)
                for wire in wires:
                    wire.verbose()

    def read_file(self):
        """
        The text of the file, as read_text of lexer.py gives it. Sets self.encoding, the one that decoded it.
        """
        text, self.encoding = read_text(self.long_file_name)
        return text
