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
        # The same ports, by group, as the comments between them part them.
        self.groups = [[]]
        # The declarations of the generics, as the code writes them: "WIDTH : positive := 8".
        self.generics = []
        self.is_generic = False
        pass

    def set_name(self, name):
        self.name = name
        pass

    def begin_group(self):
        """The ports added from now on are in a new group."""
        if self.groups[-1]:
            self.groups.append([])

    def add_port(self, wire):
        self.ports.append(wire)
        self.groups[-1].append(wire)

    def add_input(self, wire):
        wire.dir = "in"
        self.inputs.append(wire)
        self.add_port(wire)
        pass

    def add_output(self, wire, mode="out"):
        """An output, of mode "out" or "buffer", as written: both are drawn on the right."""
        wire.dir = mode
        self.outputs.append(wire)
        self.add_port(wire)
        pass

    def add_inout(self, wire):
        wire.dir = "inout"
        self.inouts.append(wire)
        self.add_port(wire)
        pass

    def add_linkage(self, wire):
        wire.dir = "linkage"
        self.linkages.append(wire)
        self.add_port(wire)
