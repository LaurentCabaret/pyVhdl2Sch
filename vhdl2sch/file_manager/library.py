import os

from vhdl2sch.file_manager.lexer import clean, hide, key, read_text, show, uses_of

# The words that end a declaration inside a package, as "end record": any other "end" ends the package.
INNER_ENDS = ("record", "component", "protected", "units", "view")
# The words that begin a design unit, or the end of one: the use clauses read before them are not those of the next
# package.
UNIT_STARTS = ("entity", "architecture", "configuration", "end")


class Package:
    """A package declaration: its name, its use clauses, as (library, package, item), and the words that follow
    "is" in each of its type and subtype declarations, by name, as ["std_logic"] for "subtype sl is std_logic"."""

    def __init__(self, name, uses):
        self.name = name
        self.uses = list(uses)
        self.types = {}

    def scope(self):
        """The names visible in the package: its own declarations, then those of its use clauses."""
        return [("work", self.name, "all")] + self.uses


class Library:
    """The packages of a project, read for the types and subtypes they declare, so that a port of such a type is drawn
    as its declaration says: sl, a subtype of std_logic, as one wire, and slv(7 downto 0), of a subtype of
    std_logic_vector, as a bus of 8. When two packages have the same name, the first one read is kept."""

    def __init__(self):
        self.packages = {}
        # The literals of the enumerations read, as idle for type state is (idle, run): (idle to run) is not a
        # range of integers.
        self.literals = set()
        # The packages instantiated from a generic one, which are not read.
        self.instances = set()

    def read_file(self, path):
        """Reads the packages of a VHDL file; the names of those it declares."""
        return self.read_text(read_text(path)[0])

    def read_folder(self, folder):
        """Reads the packages of the VHDL files of folder and of its subfolders, in the order of their names. A file
        that cannot be read is left out."""
        for root, folders, files in os.walk(folder):
            folders.sort()
            for name in sorted(files):
                if name.lower().endswith((".vhd", ".vhdl")):
                    try:
                        self.read_file(os.path.join(root, name))
                    except OSError:
                        pass

    def read_text(self, text):
        """Reads the package declarations of a VHDL text; the names of those it declares. A package body, a package
        instantiated from a generic one and the rest of the text are left out."""
        hidden, literals = hide(text)
        # nested counts the packages declared inside the package being read: their types are not its own.
        names, uses, package, nested = [], [], None, 0
        for statement in clean(hidden).split(";"):
            words = [show(word, literals) for word in statement.split()]
            lower = [word.lower() for word in words]
            if not words:
                continue
            if package is None:
                if lower[0] == "use":
                    uses += uses_of(words[1:])
                elif (lower[0] == "package" and len(words) > 2 and lower[1] != "body" and lower[2] == "is"
                      and lower[3:4] != ["new"]):
                    package = Package(words[1], uses)
                    names.append(package.name)
                    self.packages.setdefault(key(package.name), package)
                    uses = []
                    # The first declaration follows "is", before the first ";": it can begin a package.
                    if lower[3:4] == ["package"] and lower[5:6] == ["is"] and lower[6:7] != ["new"]:
                        nested = 1
                    else:
                        self.declare(package, words[3:])
                elif lower[0] in UNIT_STARTS or lower[0] == "package":
                    if lower[0] == "package" and lower[2:4] == ["is", "new"]:
                        self.instances.add(key(words[1]))
                    uses = []
            elif lower[0] == "package" and lower[2:3] == ["is"] and lower[3:4] != ["new"]:
                nested += 1
            elif lower[0] == "end" and lower[1:2] not in [[word] for word in INNER_ENDS]:
                if nested:
                    nested -= 1
                else:
                    package = None
            elif not nested:
                self.declare(package, words)
        return names

    def declare(self, package, words):
        """Keeps a type or subtype declaration of package, and the names a use clause in it makes visible."""
        lower = [word.lower() for word in words]
        if lower[:1] == ["use"]:
            package.uses += uses_of(words[1:])
        elif lower[:1] in (["type"], ["subtype"]) and lower[2:3] == ["is"]:
            if lower[3:4] == ["("]:
                self.literals.update(key(name.strip()) for name in " ".join(words[4:-1]).split(","))
            package.types.setdefault(key(words[1]), (words[3:], package))

    def find(self, type_mark, uses):
        """The words that follow "is" in the declaration of the type named type_mark, as uses make it visible, and the
        package that declares it; None when no package read declares it. A selected name names its package:
        work.pkg.t, or pkg.t when a use clause, as "use work.pkg" or "use work.all", makes the name pkg visible."""
        parts = type_mark.split(".")
        if len(parts) == 2 and not any(item is None and key(package) in (key(parts[0]), "all")
                                       for library, package, item in uses):
            return None
        if len(parts) > 1:
            uses = [("work", parts[-2], parts[-1])]
        name = key(parts[-1])
        for library, package, item in uses:
            found = self.packages.get(key(package))
            if (found is not None and item is not None and (item.lower() == "all" or key(item) == name)
                    and name in found.types):
                return found.types[name]
        return None
