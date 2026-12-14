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
