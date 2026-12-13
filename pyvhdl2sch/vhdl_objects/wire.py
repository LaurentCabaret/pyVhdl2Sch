class Wire:
    """A port as declared: its name, its type, and the words of its constraint, between parentheses after the
    type (None without them). Entity sets its dir. The words are cut as the reader cuts them: a parenthesis is a
    word, but "+" and "-" stay with their neighbours, as in "N-1" or ")-1"."""

    def __init__(self, name, type_mark, constraint):
        self.name = name
        self.type_mark = type_mark
        self.constraint = constraint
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
