import sys

PROG = "vhdl2sch"

# The VHDL file being read or drawn, which the messages name.
current_file = None
# The entity being read or drawn, when its file has more than one.
current_entity = None


def report(message):
    """An error or a warning, on stderr as GNU asks: "vhdl2sch: a.vhd: message" while a file is read or drawn,
    "vhdl2sch: a.vhd: fifo: message" when it has several entities, "vhdl2sch: message" otherwise. The normal output
    stays on stdout, written first to keep the order in a pipe."""
    sys.stdout.flush()
    if current_entity is not None:
        message = "%s: %s" % (current_entity, message)
    if current_file is not None:
        message = "%s: %s" % (current_file, message)
    print("%s: %s" % (PROG, message), file=sys.stderr)
