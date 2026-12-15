#!/usr/bin/python
# -*- coding: utf-8 -*-


class Entity:

    def __init__(self):
        self.name = None
        self.inputs = []
        self.outputs = []
        self.inouts = []
        self.linkages = []
        # Every port, in the order of the file.
        self.ports = []
        self.is_generic = False
        pass

    def set_name(self, name):
        self.name = name
        pass

    def add_input(self, wire):
        wire.dir = "in"
        self.inputs.append(wire)
        self.ports.append(wire)
        pass

    def add_output(self, wire, mode="out"):
        """An output, of mode "out" or "buffer", as written: both are drawn on the right."""
        wire.dir = mode
        self.outputs.append(wire)
        self.ports.append(wire)
        pass

    def add_inout(self, wire):
        wire.dir = "inout"
        self.inouts.append(wire)
        self.ports.append(wire)
        pass

    def add_linkage(self, wire):
        wire.dir = "linkage"
        self.linkages.append(wire)
        self.ports.append(wire)
