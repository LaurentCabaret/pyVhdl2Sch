# -*- coding: utf-8 -*-

import os
import re
import sys

from vhdl2sch.file_manager.library import Library
from vhdl2sch.file_manager.lexer import plain
from vhdl2sch.file_manager.vhdl_reader import Vhdl_reader
from vhdl2sch.decorator.jsonwriter import document, write_json
from vhdl2sch.decorator.pdfdrawer import PdfDrawer
from vhdl2sch.tools import messages
from vhdl2sch.tools.messages import report
from vhdl2sch.tools.options import Options


"""
vhdl2sch takes a .vhd file and return a pdf for each of its entities : name_of_the_entity.pdf.
"""


def output_name(entity_name, fmt):
    """The file of an entity: its name, plain, where any character other than a letter, a digit or _ becomes _.
    \\Fifo Top\\ gives Fifo_Top.pdf, and \\a/b\\ cannot make a path."""
    return "%s.%s" % (re.sub(r"\W", "_", plain(entity_name)), fmt)


def file_id(path):
    """The identity of the file at path, whatever the name that leads to it: Top.pdf and top.pdf are one file on macOS
    and Windows. None without a file."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_dev, status.st_ino


def main():
    options = Options()
    files = []

    options.analyse_args(sys.argv)

    # The packages of the files given, then those of the folders of -L: the first package of a name is kept.
    library = Library()
    for filename in options.files:
        try:
            library.read_file(filename)
        except OSError:
            # Reported below, with the file.
            pass
    for folder in options.libraries:
        library.read_folder(folder)

    status = 0
    # The files written, by file_id: the VHDL file each one comes from, and what it shows.
    written = {}
    for i in range(0, len(options.files)):
        filename = options.files[i]
        messages.current_file = filename
        try:
            reader = Vhdl_reader(filename, options, library)
        except OSError as error:
            report(error.strerror or error)
            status = 1
            continue

        # A file without an entity, as a package: nothing to write, and no error.
        if not reader.entities:
            report("no entity, so nothing is written")
        for entity in reader.entities:
            messages.current_entity = None
            # An entity without ports, as a test bench, has nothing to show: no file, in any format, as for a file
            # without an entity.
            if not entity.ports:
                report("%s has no ports, so nothing is written" % entity.name)
                continue

            if len(reader.entities) > 1:
                messages.current_entity = entity.name
            options.filename = output_name(entity.name, options.format)
            as_json = options.format.lower() == "json"
            data = document(entity) if as_json else PdfDrawer.data(entity, options)
            # An entity can be declared in several files, as one for each family of FPGA. The first one is kept: the
            # same schematic is not written again, and another one does not replace it.
            first, first_data = written.get(file_id(options.filename), (None, None))
            if first is not None:
                if data != first_data:
                    report("%s is not written: it would replace the one of %s, which is different; draw this file from "
                           "another folder" % (options.filename, first))
                    status = 1
                continue
            try:
                if as_json:
                    write_json(options.filename, data)
                else:
                    PdfDrawer(options.filename, data, options)
            except ValueError as error:
                report(error)
                status = 1
                continue
            # A file that cannot be written, as in a folder without write access, does not stop the others.
            except OSError as error:
                report("%s is not written: %s" % (options.filename, error.strerror or error))
                status = 1
                continue

            written[file_id(options.filename)] = filename, data
            print(options.filename)
        messages.current_entity = None

    sys.exit(status)
