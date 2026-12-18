#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys

from pyvhdl2sch.file_manager.vhdl_reader import Vhdl_reader
from pyvhdl2sch.decorator.jsonwriter import write_json
from pyvhdl2sch.decorator.pdfdrawer import PdfDrawer
from pyvhdl2sch.tools import messages
from pyvhdl2sch.tools.messages import report
from pyvhdl2sch.tools.options import Options


"""
pyVhdl2Sch takes a .vhd file and return a pdf : name_of_the_entity.pdf.
"""


def main():
    options = Options()
    files = []

    options.analyse_args(sys.argv)

    status = 0
    for i in range(0, len(options.files)):
        filename = options.files[i]
        messages.current_file = filename
        try:
            reader = Vhdl_reader(filename, options)
        except OSError as error:
            report(error.strerror or error)
            status = 1
            continue

        # A file without an entity, as a package: nothing to write, and no error.
        if reader.entity.name is None:
            report("no entity, so nothing is written")
            continue

        options.filename = "%s." % reader.entity.name + "%s" % options.format
        try:
            if options.format.lower() == "json":
                write_json(options.filename, reader.entity)
                print("The JSON was generated and named : %s" % options.filename)
                continue
            drawer = PdfDrawer("%s." % reader.entity.name + "%s" %
                               options.format, reader.entity, options)
        except ValueError as error:
            report(error)
            status = 1
            continue
        # A file that cannot be written, as in a folder without write access, does not stop the others.
        except OSError as error:
            report("%s is not written: %s" % (options.filename, error.strerror or error))
            status = 1
            continue

        print(("The schematic was generated and named : %s." % reader.entity.name + "%s" % options.format))

    sys.exit(status)


if __name__ == "__main__":
    main()
