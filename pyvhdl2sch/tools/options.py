#!/usr/bin/python
# -*- coding: utf-8 -*-

import os
import sys

# A PNG is at most 10000 pixels on each side: drawing one takes about
# 8 bytes per pixel, so 800 MB at most.
MAX_PNG_SIDE = 10000


class Options:

    def __init__(self):
        self.color = "black"
        self.verbose = False
        self.background_color = "white"
        self.transparency = 1
        self.filename = ""
        self.format = "pdf"
        self.width = 500
        self.files = []
        pass

    def no_args_go_demo(self):
        print("No vhdl file given !")
        print("Usage : \n pyV2S.py filename.vhd")

        print(" **** Enter Demo Mode **** ")
        self.files.append(os.path.join(os.path.dirname(os.path.dirname(__file__)), "demo.vhd"))

    def analyse_args(self, args):
        nb_args = len(args)
        if nb_args == 1:
            self.no_args_go_demo()
        elif "-h" in args or "--help" in args:
            self.print_usage()
            sys.exit(0)
        else:
            for i in range(1, nb_args):

                if args[i].startswith("-"):
                    if args[i] == "-v":
                        self.verbose = True

                    elif args[i] in ("-fg", "-bg", "-ft", "-w"):
                        self.usage_error("Missing value: %s" % args[i])

                    elif args[i].startswith("-fg"):
                        self.color = args[i].replace("-fg", "")

                    elif args[i].startswith("-bg"):
                        self.background_color = args[i].replace("-bg", "")
                        self.transparency = 1

                    elif args[i].startswith("-ft"):
                        self.format = args[i].replace("-ft", "")
                        if self.format.lower() not in ("pdf", "svg", "png", "json"):
                            self.usage_error("Unknown format: %s" % args[i])

                    elif args[i].startswith("-w"):
                        width = args[i].replace("-w", "")
                        # The digits in ASCII, as int() reads any decimal digit, without their leading zeros. A width
                        # with more digits than MAX_PNG_SIDE is too large: it is refused before int(), which refuses
                        # more than 4300 digits.
                        digits = "".join(str(int(digit)) for digit in width if digit.isdecimal()).lstrip("0")
                        if (not width.isdecimal() or len(digits) > len(str(MAX_PNG_SIDE))
                                or not 1 <= int(digits or "0") <= MAX_PNG_SIDE):
                            self.usage_error("Invalid width: %s" % args[i])
                        self.width = int(digits)

                    else:
                        self.usage_error("Unknown option: %s" % args[i])

                else:
                    self.files.append(args[i])

        if len(self.files) == 0:
            self.usage_error("No vhdl file given")

    def usage_error(self, message):
        print(message)
        self.print_usage()
        sys.exit(2)

    def print_usage(self):
        print(" --- Usage: ----")
        print(" -h : this help, also --help")
        print(" -v : verbose mode")
        print("-fg : foreground color -- example '-fgred' or '-fg#123456'")
        print("-bg : background color -- example '-bgred' or '-bg#123456'")
        print("      !! important if -bg is not present background is transparent in png mode")
        print("-ft : format mode, pdf, svg, png, json -- example : '-ftpng'")
        print(" -w : width of the image in pixels -- only usefull for png format")
        print("")
        print("example : ")
        print("     ./pyV2S.py -v -ftpng -w1000 -fgred -bgblue testfile.vhd")
