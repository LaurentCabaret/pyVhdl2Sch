#!/usr/bin/python
# -*- coding: utf-8 -*-

import os
import re
from pyvhdl2sch.vhdl_objects.entity import Entity
from pyvhdl2sch.vhdl_objects.wire import Wire
from pyvhdl2sch.vhdl_objects.library import Library
from pyvhdl2sch.tools.options import Options


class Vhdl_reader:

    """
    Vhdl_reader take the .vhd file and return a full entity
    """

    def __init__(self, filename, options):
        self.state = "start_parsing"
        self.lib_part = ""
        self.entity_part = ""

        self.long_file_name = filename
        self.extract_file_name(self.long_file_name)

        self.file = None
        self.entity = None

        self.nb_wires = 0

        self.wire_upper_val = 0
        self.wire_lower_val = 0

        self.open_file()
        self.entity = Entity()
        self.parse_vhdl_file()
        self.parse_entity_part()



        if options.verbose is True:
            self.verbose()
        self.close_file()

    def set_to_32(self, nope):
        self.nb_wires = 32
        self.wire_upper_val = 31
        self.wire_lower_val = 0
        self.to = True

    def set_to_1(self, nope):
        self.nb_wires = 1
        self.to = True

    def set_to_n(self, vhdl_wire_words):
        upper_val = 0
        lower_val = 0
        bus_direction = vhdl_wire_words[6].lower()
        bus_description = vhdl_wire_words[5:8]
        if bus_direction == "downto":
            up = False
            upper_val = bus_description[0]
            lower_val = bus_description[2]
            try:  # if upper_val and lower_val are integers
                self.nb_wires = int(upper_val) - int(lower_val) + 1
            except:
                self.nb_wires = self.compute_wire_number(
                    upper_val, lower_val)

        elif bus_direction == "to":
            up = True
            upper_val = bus_description[2]
            lower_val = bus_description[0]
            try:  # if upper_val and lower_val are integers
                self.nb_wires = int(upper_val) - int(lower_val) + 1
            except:
                self.nb_wires = self.compute_wire_number(
                    upper_val, lower_val)
        else:
            raise ValueError("Unsupported range: %s" % " ".join(bus_description))

        self.wire_upper_val = upper_val
        self.wire_lower_val = lower_val
        self.to = up

    def extract_file_name(self, long_file_name):
        self.filename = long_file_name.split("/")[-1]

    def parse_vhdl_file(self):
        vhdl_part = ""
        for raw_line in self.file:
            # remove comemnts and add spaces around some symbols
            raw_line = self.clean_line(raw_line)
            # put all the file on one line
            vhdl_part = vhdl_part + raw_line

        # split the line at each ;
        for raw_line in vhdl_part.split(";"):
            # split the line at each space
            real_words = raw_line.split()
            # the same but  with lowercase
            clean_words = raw_line.lower().split()

            # remove blank line (just in case)
            # need to find a case
            if len(clean_words) == 0:
                continue

            # now the file looks better we can parse it much easier
            # look at it if you want
            # print raw_line
            if self.state == "start_parsing":
                if "entity" in clean_words:
                    if "is" in clean_words:
                        # ok we just found the start of the entity so locate
                        # entity name
                        locate_entity = clean_words.index("entity")
                        self.entity.set_name(real_words[locate_entity + 1])
                        # and look for port definitions
                        self.state = "parse_entity"
                        # Without generic and port clauses, "entity tb is" is followed by "end" or "begin".
                        if clean_words[locate_entity + 3:locate_entity + 4] in (["end"], ["begin"]):
                            self.state = "after_entity"

                        # if port definition is just after entity (eg no
                        # Generic)

                        if "port" in clean_words:
                            locate_port = clean_words.index("port")
                            for i in range(locate_port, len(clean_words)):
                                self.entity_part += real_words[i] + " "
                            self.entity_part += "\n"
                else:
                    self.lib_part += raw_line + "\n"
            else:
                if self.state == "parse_entity":
                    if "end" in clean_words:
                        locate_end = clean_words.index("end")
                        self.state = "after_entity"
                    else:
                        self.entity_part += raw_line + "\n"

    def parse_entity_part(self):
        state = "start_parsing"
        for raw_line in self.entity_part.split("\n"):
            raw_line = self.clean_line(raw_line)
            clean_words = raw_line.lower().split()
            # Generic not used so we neglect it
            if state == "start_parsing":
                if "port" in clean_words:
                    state = "parse_port"
                    raw_line = self.remove_port_from_text(raw_line)

            if state == "parse_port":
                clean_words = self.clean_line(raw_line).split()

                if len(clean_words) == 0:
                    continue
                if clean_words[0].lower() == "signal":
                    raw_line = self.remove_signal_from_text(raw_line)
                names, colon, declaration = raw_line.partition(":")
                for name in names.split(","):
                    self.extract_wire(name + " " + colon + declaration)

        pass

    def remove_port_from_text(self, text):
        words_lower = text.split()
        index = words_lower.index("(")
        words = words_lower[index + 1:]
        return " ".join(words)

    def remove_signal_from_text(self, text):
        return text.split(None, 1)[1]

    def extract_wire(self, vhdl_wire_line):
        """
        Extract a wire details from a line of VHDL code
        """
        upper_val = 0
        lower_val = 0
        up = False
        wire_property = self.wire_is_a_clock(vhdl_wire_line)

        vhdl_wire_words = vhdl_wire_line.split()
        # A port declared without a mode is an input.
        if vhdl_wire_words[2].lower() not in ("in", "out", "inout", "buffer", "linkage"):
            vhdl_wire_words.insert(2, "in")

        self.wire_types = {
            "integer": self.set_to_32,
            "natural": self.set_to_32,
            "positive": self.set_to_32,
            "std_logic": self.set_to_1,
            "std_ulogic": self.set_to_1,
            "std_logic_vector": self.set_to_n,
            "unsigned": self.set_to_n,
            "signed": self.set_to_n,
        }
        # A resolution function can come before the type, as in "p : out x_res std_logic".
        if len(vhdl_wire_words) > 4 and vhdl_wire_words[4].lower() in self.wire_types:
            del vhdl_wire_words[3]
        wire_type = vhdl_wire_words[3].lower()

        keys = sorted(self.wire_types.keys())

        if wire_type in keys:
            try:
                self.wire_types[wire_type](vhdl_wire_words)
            except:
                self.nb_wires = "????"
                print("!!!!!! Your entity is not well formated. Please check it !!!!!")
                print(("guilty sentence: %s" % vhdl_wire_words))
        else:
            self.nb_wires = wire_type
            print(wire_type)
            print("Warning - a special port type is used or your entity is not well formated.")
            print("by default I used your type name as a wire name")
            print("Here is the official supported type list :")
            for key in sorted(self.wire_types.keys()):
                print(("- " + key))

        mode = vhdl_wire_words[2].lower()
        if mode == "in":
            self.entity.add_input(Wire(vhdl_wire_words[0],
                                       self.nb_wires,
                                       wire_property,
                                       vhdl_wire_words[2].upper(),
                                       vhdl_wire_words[3].upper(),
                                       self.wire_upper_val,
                                       self.wire_lower_val,
                                       self.to))

        if mode == "out" or mode == "buffer":
            self.entity.add_output(Wire(vhdl_wire_words[0],
                                        self.nb_wires,
                                        wire_property,
                                        vhdl_wire_words[2].upper(),
                                        vhdl_wire_words[3].upper(),
                                        self.wire_upper_val,
                                        self.wire_lower_val,
                                        self.to))

        if mode == "inout":
            self.entity.add_inout(Wire(vhdl_wire_words[0], self.nb_wires, wire_property, vhdl_wire_words[
                                  2].upper(), vhdl_wire_words[3].upper(), self.wire_upper_val, self.wire_lower_val, up))

    def wire_is_a_clock(self, vhdl_line):
        """
        Check if clk is present in the line.
        Should be improved with a joint Entity/Structure analisys
        """
        if "clk" in vhdl_line.lower():
            wire_property = "clk"
        else:
            wire_property = "classic"
        return wire_property

    def compute_wire_number(self, up, low):
        """up - low + 1, for bounds that add and subtract integers and other terms, as N/2+M-1."""
        coefficients = {}
        for sign, bound in ((1, up), (-1, low), (1, "1")):
            for minus, term in re.findall(r"(-?)([^+-]+)", bound):
                value = -sign if minus else sign
                if term.isdigit():
                    term, value = "", value * int(term)
                coefficients[term] = coefficients.get(term, 0) + value
        width = ""
        for term, value in coefficients.items():
            if term:
                width += (("-" if value < 0 else "+") + term) * abs(value)
            elif value:
                width += "%+d" % value
        return width.lstrip("+")

    def clean_line(self, text):
        clean_line = self.remove_comment(text)
        clean_line = clean_line.replace(':', ' : ')
        clean_line = clean_line.replace('(', ' ( ')
        clean_line = clean_line.replace(')', ' ) ')
        clean_line = clean_line.replace(' -', '-')
        clean_line = clean_line.replace('- ', '-')
        clean_line = clean_line.replace(' +', '+')
        clean_line = clean_line.replace('+ ', '+')
        clean_line = clean_line.replace(' ;', ';')
        clean_line = clean_line.replace('\n', '')
        return clean_line

    def remove_comment(self, text):
        words = text.split("--")[0].split()
        clean_line = ""
        for i in range(0, len(words)):
            clean_line += words[i] + " "
        return clean_line

    def verbose(self):
        print(("input file: %s" % self.filename))
        print(("entity name: %s" % self.entity.name))
        print(("%d inputs" % len(self.entity.inputs)))
        for i in range(0, len(self.entity.inputs)):
            self.entity.inputs[i].verbose()

        print(("%d outputs" % len(self.entity.outputs)))
        for i in range(0, len(self.entity.outputs)):
            self.entity.outputs[i].verbose()

        print(("%d inouts" % len(self.entity.inouts)))
        for i in range(0, len(self.entity.inouts)):
            self.entity.inouts[i].verbose()

        pass

    def open_file(self):
        self.file = open(self.long_file_name, "r")
        pass

    def close_file(self):
        self.file.close()
        pass
