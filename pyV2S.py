#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys

from pyvhdl2sch.file_manager.vhdl_reader import Vhdl_reader
from pyvhdl2sch.decorator.pdfdrawer import PdfDrawer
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
        try:
            reader = Vhdl_reader(filename, options)
        except OSError as error:
            print(error)
            status = 1
            continue

        options.filename = "%s." % reader.entity.name + "%s" % options.format
        try:
            drawer = PdfDrawer("%s." % reader.entity.name + "%s" %
                               options.format, reader.entity, options)
        except ValueError as error:
            print(error)
            status = 1
            continue

        print(("The schematic was generated and named : %s." % reader.entity.name + "%s" % options.format))

    sys.exit(status)


if __name__ == "__main__":
    main()
