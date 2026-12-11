#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys

from pyvhdl2sch.file_manager.vhdl_reader import Vhdl_reader
from pyvhdl2sch.decorator.tbGenerator import TestBenchGenerator
from pyvhdl2sch.tools.options import Options


"""
pyVhdl2Sch takes a .vhd file and return a testbench : tb_name_of_the_entity.vhd.
"""


def main():
    options = Options()
    files = []

    options.analyse_args(sys.argv)

    for i in range(0, len(options.files)):
        filename = options.files[i]
        try:
            reader = Vhdl_reader(filename, options)
        except OSError as error:
            print(error)
            sys.exit(1)

        options.filename = "%s." % reader.entity.name + "%s" % options.format

        testbench = TestBenchGenerator(
            "tb_%s" % reader.entity.name + ".vhd", reader.entity)

        print(("The testbench was generated and named : tb_%s." % reader.entity.name + "vhd"))


if __name__ == "__main__":
    main()
