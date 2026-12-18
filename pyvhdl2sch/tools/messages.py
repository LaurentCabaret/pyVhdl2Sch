import sys

PROG = "pyV2S"

# The VHDL file being read or drawn, which the messages name.
current_file = None


def report(message):
    """An error or a warning, on stderr as GNU asks: "pyV2S: a.vhd: message" while a file is read or drawn,
    "pyV2S: message" otherwise. The normal output stays on stdout, written first to keep the order in a pipe."""
    sys.stdout.flush()
    if current_file is not None:
        message = "%s: %s" % (current_file, message)
    print("%s: %s" % (PROG, message), file=sys.stderr)
