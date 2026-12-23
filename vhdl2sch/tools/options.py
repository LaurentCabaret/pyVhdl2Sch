#!/usr/bin/python
# -*- coding: utf-8 -*-

import argparse
import os
import sys

from vhdl2sch import __version__
from vhdl2sch.tools.messages import PROG

# A PNG is at most 10000 pixels on each side: drawing one takes about
# 8 bytes per pixel, so 800 MB at most.
MAX_PNG_SIDE = 10000

FORMATS = ("pdf", "svg", "png", "json")

# The version, its copyright and its licence, as GNU asks; the copyright is the first line of LICENCE.
VERSION = ("vhdl2sch %s\n"
           "Copyright (c) 2014-2026, Laurent Cabaret\n"
           "License BSD-2-Clause: <https://opensource.org/license/bsd-2-clause>" % __version__)

# The options before v0.4.0, which glued their value, as -fgred, and the options and values that replace them.
OLD_OPTIONS = {"-fg": ("--foreground-color", "COLOR"), "-bg": ("--background-color", "COLOR"),
               "-ft": ("--format", "FORMAT")}


def old_syntax(args):
    """A message for each argument written as before v0.4.0: "-fgred" gives "-fgred is the syntax ..."."""
    messages = []
    for arg in args:
        for old, (new, metavar) in OLD_OPTIONS.items():
            if arg.startswith(old):
                # "-fg=red" gives "--foreground-color=red"; "-ftjpg", a format vhdl2sch cannot write, gives
                # "--format FORMAT".
                value = arg[len(old):].lstrip("=")
                if old == "-ft" and value.lower() not in FORMATS:
                    value = ""
                # After "=", a color as #caf is not read by the shell as a comment.
                use = "%s=%s" % (new, value) if value else "%s %s" % (new, metavar)
                messages.append("%s is the syntax before v0.4.0, use %s" % (arg, use))
    return messages


def output_format(value):
    """The format as given, whatever its case: "SVG" gives "SVG", which names the output file."""
    if value.lower() not in FORMATS:
        raise argparse.ArgumentTypeError("unknown format: %s (choose from %s)" % (value, ", ".join(FORMATS)))
    return value


def png_width(value):
    """The width as an int, from 1 to MAX_PNG_SIDE."""
    # The digits in ASCII, as int() reads any decimal digit, without their leading zeros. A width with more digits
    # than MAX_PNG_SIDE is too large: it is refused before int(), which refuses more than 4300 digits.
    digits = "".join(str(int(digit)) for digit in value if digit.isdecimal()).lstrip("0")
    if (not value.isdecimal() or len(digits) > len(str(MAX_PNG_SIDE))
            or not 1 <= int(digits or "0") <= MAX_PNG_SIDE):
        raise argparse.ArgumentTypeError("invalid width: %s (from 1 to %d)" % (value, MAX_PNG_SIDE))
    return int(digits)


def color(value):
    """The color as given; "" is refused, as colour reads it as black without an error."""
    if not value:
        raise argparse.ArgumentTypeError("empty color")
    return value


def folder(value):
    """The folder as given; a path that is not a folder is refused."""
    if not os.path.isdir(value):
        raise argparse.ArgumentTypeError("not a folder: %s" % value)
    return value


def make_parser():
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="For each VHDL FILE, draw the schematic of each of its entities in the current folder,\n"
                    "in a file named after the entity: myEntity.pdf by default.\n"
                    "The types of the ports are read in the packages of the files given,\n"
                    "and of the folders given with -L.",
        epilog="example:\n  vhdl2sch -v --format png -w 1000 --foreground-color red \\\n"
               "        --background-color blue myVhdlfile.vhd\n\n"
               # Where to report bugs and the home page, as GNU asks.
               "Report bugs to: <https://github.com/LaurentCabaret/pyVhdl2Sch/issues>\n"
               "vhdl2sch home page: <https://laurentcabaret.github.io/pyVhdl2Sch/>",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", metavar="FILE", help="VHDL file")
    parser.add_argument("-L", "--library", type=folder, action="append", default=[], metavar="FOLDER",
                        help="read the packages of the VHDL files of FOLDER and of its subfolders, for the types "
                             "of the ports; can be given more than once")
    parser.add_argument("-v", "--verbose", action="store_true", help="list the ports read, on stderr")
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--format", type=output_format, default="pdf",
                        help="output format: pdf (default), svg, png, or json for the entity and its ports, "
                             "without the drawing")
    parser.add_argument("--no-groups", dest="groups", action="store_false",
                        help="draw all the ports together. By default, a comment alone on its line, between two ports, "
                             "begins a group of ports, drawn apart from the ones above")
    parser.add_argument("--no-generics", dest="generics", action="store_false",
                        help="draw the box without the generics above it")
    parser.add_argument("-w", "--width", type=png_width, default=500,
                        help="width of the PNG file, from 1 to %d pixels (default 500)" % MAX_PNG_SIDE)
    parser.add_argument("--foreground-color", type=color, metavar="COLOR", default="black",
                        help="color of the lines and the text, black by default")
    parser.add_argument("--background-color", type=color, metavar="COLOR", default="white",
                        help="background color, white by default")
    return parser


class Options:

    def __init__(self):
        self.color = "black"
        self.verbose = False
        self.background_color = "white"
        self.filename = ""
        self.format = "pdf"
        self.groups = True
        self.generics = True
        self.width = 500
        self.files = []
        self.libraries = []
        pass

    def analyse_args(self, args):
        parser = make_parser()
        # Without any argument, the help, as an error: nothing is written.
        if len(args) == 1:
            parser.print_help(sys.stderr)
            sys.exit(2)
        # Help, then version, win over the other arguments, valid or not, as GNU asks; after "--", they are files.
        options = args[1:args.index("--")] if "--" in args else args[1:]
        if "-h" in options or "--help" in options:
            parser.print_help()
            sys.exit(0)
        if "--version" in options:
            parser.parse_args(["--version"])
        messages = old_syntax(options)
        if messages:
            parser.print_usage(sys.stderr)
            parser.exit(2, "".join("%s: error: %s\n" % (parser.prog, message) for message in messages))
        # Intermixed: options may also follow the files, as in "vhdl2sch a.vhd --format svg b.vhd". The arguments after
        # "--" are files: they are kept out of argparse, which reads them as options in Python 3.11, in 3.12 before
        # 3.12.8 and in 3.13.0.
        namespace = parser.parse_intermixed_args(options)
        files = namespace.files + args[len(options) + 2:]
        if not files:
            parser.error("no VHDL file given")
        self.files = files
        self.libraries = namespace.library
        self.verbose = namespace.verbose
        self.format = namespace.format
        self.groups = namespace.groups
        self.generics = namespace.generics
        self.width = namespace.width
        self.color = namespace.foreground_color
        self.background_color = namespace.background_color
