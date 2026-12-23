import time

import pytest

from vhdl2sch.decorator import pdfdrawer
from vhdl2sch.file_manager.lexer import plain
from vhdl2sch.file_manager.library import Library
from vhdl2sch.file_manager.vhdl_reader import Vhdl_reader
from vhdl2sch.tools.options import Options
from vhdl2sch.vhdl_objects import wire as wire_module


def read_ports(tmp_path, ports):
    """(name, dir, label) of each port of an entity whose port clause holds ports, as the drawing labels it."""
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (\n%s\n  );\nend e;\n" % ports)
    entity = Vhdl_reader(str(path), Options()).entity
    return [(wire.name, wire.dir, pdfdrawer.label(wire)) for wire in entity.inputs + entity.outputs + entity.inouts]


def test_entity_closed_by_end_alone(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in std_logic);\nend;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert (entity.name, [wire.name for wire in entity.inputs]) == ("e", ["a"])


# The ports that follow, of a component, an instance or the next entity, are not the entity's.
@pytest.mark.parametrize("rest", [
    "architecture sim of tb is\n  component dut\n    port (a : in std_logic; q : out std_logic);\n"
    "  end component;\nbegin\nend sim;\n",
    "architecture sim of tb is\nbegin\n  u : entity work.dut port map (r => r);\nend sim;\n",
    "entity other is\n  port (a : in std_logic);\nend other;\n",
], ids=["component", "instance", "next entity"])
@pytest.mark.parametrize("entity", ["entity tb is\nend tb;\n", "entity tb is\nbegin\nend tb;\n",
                                    "entity tb is /* test bench */ end tb;\n"], ids=["end", "begin", "comment"])
def test_entity_without_ports(tmp_path, entity, rest):
    path = tmp_path / "tb.vhd"
    path.write_text(entity + "\n" + rest)
    entity = Vhdl_reader(str(path), Options()).entity
    assert (entity.name, entity.inputs + entity.outputs + entity.inouts) == ("tb", [])


# An "end" in the generic clause does not end the entity.
@pytest.mark.parametrize("generic", ['G : string := "at end of frame"', "G : integer := 1 /* end */",
                                     'N : integer := 1; G : string := "at end of frame"'],
                         ids=["string", "comment", "string in a second generic"])
def test_end_in_the_generic_clause(tmp_path, generic):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  generic (%s);\n  port (a : in std_logic);\nend e;\n" % generic)
    entity = Vhdl_reader(str(path), Options()).entity
    assert (entity.name, [wire.name for wire in entity.inputs]) == ("e", ["a"])


# Every entity of the file is read, in its order, with its own ports and generics. An instance is no entity.
def test_every_entity_is_read(tmp_path, capsys):
    path = tmp_path / "e.vhd"
    path.write_text("entity first is\n  generic (g : bit_vector(3 downto 0));\n  port (a : out g'subtype);\nend first;\n\n"
                    "architecture rtl of first is\nbegin\n  u : entity work.second port map (b => a);\nend rtl;\n\n"
                    "entity second is\n  port (b : in bit; c : out g'subtype);\nend second;\n\n"
                    "entity third is\nend third;\n")
    entities = Vhdl_reader(str(path), Options()).entities
    assert [(entity.name, [(wire.name, wire.dir, wire.width()) for wire in entity.ports]) for entity in entities] == [
        ("first", [("a", "out", 4)]), ("second", [("b", "in", 1), ("c", "out", None)]), ("third", [])]
    assert capsys.readouterr().err == ""


# The use clauses before an entity are its own: those of the first entity are not those of the second, nor those of an
# architecture between them.
def test_each_entity_has_its_use_clauses(tmp_path, capsys):
    path = tmp_path / "e.vhd"
    path.write_text("package p is\n  subtype t is bit;\nend;\npackage q is\n  subtype t is bit_vector(1 downto 0);\nend;\n"
                    "use work.p.all;\nentity a is\n  port (x : in t);\nend a;\n"
                    "architecture rtl of a is\n  use work.p.all;\nbegin\nend rtl;\n"
                    "use work.q.all;\nentity b is\n  port (x : in t);\nend b;\n"
                    "entity c is\n  port (x : in t);\nend c;\n")
    entities = Vhdl_reader(str(path), Options()).entities
    assert [(entity.name, entity.ports[0].width()) for entity in entities] == [("a", 1), ("b", 2), ("c", None)]


# The package that two entities use is named once; a message on a port names its entity when the file has several.
def test_messages_of_several_entities(tmp_path, capsys):
    path = tmp_path / "e.vhd"
    entity = "use work.p.all;\nentity %s is\n  port (x : in t; %s : in bit);\nend;\n"
    path.write_text(entity % ("a", "y") + entity % ("b", "y z"))
    Vhdl_reader(str(path), Options())
    assert capsys.readouterr().err.splitlines() == [
        'vhdl2sch: b: y z: one name is expected before ":", so it is not read as a port',
        "vhdl2sch: package p is not read, so the types it may declare are drawn by their names: give its file, or its "
        "folder with -L"]


# Only "entity name is" declares an entity: an instance in an architecture or a configuration, or a word "entity" at
# the end of a statement, is none.
@pytest.mark.parametrize("text", [
    "architecture rtl of top is\nbegin\n  u1 : entity work.child port map (a => b);\nend rtl;\n",
    "configuration c of top is\n  for rtl\n    for u1 : comp use entity work.comp;\n    end for;\n  end for;\n"
    "end configuration;\n",
    "x is entity;\n"])
def test_an_instance_is_no_entity(tmp_path, capsys, text):
    path = tmp_path / "a.vhd"
    path.write_text(text)
    entity = Vhdl_reader(str(path), Options()).entity
    assert (entity.name, capsys.readouterr().err) == (None, "")


def test_keywords_in_any_case(tmp_path):
    ports = read_ports(tmp_path, "SIGNAL a : IN std_logic; b : Out std_logic; "
                                 "c : BUFFER std_logic; d : InOut std_logic")
    assert ports == [("a", "in", 1), ("b", "out", 1), ("c", "buffer", 1), ("d", "inout", 1)]


def test_comment_right_after_a_semicolon(tmp_path):
    ports = read_ports(tmp_path, "a : in std_logic;-- note\nq : out std_logic")
    assert ports == [("a", "in", 1), ("q", "out", 1)]


def test_names_declared_together(tmp_path):
    ports = read_ports(tmp_path, "a, b : in std_logic; c,d : out std_logic_vector(3 downto 0)")
    assert ports == [("a", "in", 1), ("b", "in", 1), ("c", "out", 4), ("d", "out", 4)]


def test_port_without_a_mode_is_an_input(tmp_path):
    ports = read_ports(tmp_path, "a : std_logic; q : out std_logic")
    assert ports == [("a", "in", 1), ("q", "out", 1)]


# -v counts and lists each mode, linkage too.
def test_verbose_lists_the_linkage_ports(tmp_path, capsys):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in std_logic; v : linkage std_logic);\nend e;\n")
    Vhdl_reader(str(path), Options()).verbose()
    assert capsys.readouterr().err.splitlines()[-2:] == ["1 linkages", " Wire: v - dir: linkage - type: std_logic"]


# Two names without a comma between them are not VHDL: the port is not read, with a line that says so. The other
# names of the list are read.
def test_names_without_a_comma(tmp_path, capsys):
    assert read_ports(tmp_path, "a b : in std_logic; c, \\d e\\ f : in bit; q : out std_logic") == [
        ("c", "in", 1), ("q", "out", 1)]
    assert capsys.readouterr().err.splitlines() == [
        'vhdl2sch: a b: one name is expected before ":", so it is not read as a port',
        'vhdl2sch: \\d e\\ f: one name is expected before ":", so it is not read as a port']


# A declaration without the ":" after its names is not VHDL either: none of its names is read, with a line.
def test_declaration_without_a_colon(tmp_path, capsys):
    ports = "g in bit; h bit; i, j in bit; k, l in bit := '0'; m; n, o in integer:=3; p in bit:='0'; q : out std_logic"
    assert read_ports(tmp_path, ports) == [("q", "out", 1)]
    assert capsys.readouterr().err.splitlines() == [
        'vhdl2sch: g in bit: ":" is expected after the names, so it is not read as a port',
        'vhdl2sch: h bit: ":" is expected after the names, so it is not read as a port',
        'vhdl2sch: i, j in bit: ":" is expected after the names, so it is not read as a port',
        "vhdl2sch: k, l in bit := '0': \":\" is expected after the names, so it is not read as a port",
        'vhdl2sch: m: ":" is expected after the names, so it is not read as a port',
        'vhdl2sch: n, o in integer :=3: ":" is expected after the names, so it is not read as a port',
        "vhdl2sch: p in bit :='0': \":\" is expected after the names, so it is not read as a port"]


# The integer literals of VHDL: based, with underscores, with an exponent, as in L10.vhd. The cases that
# VHDL refuses, or that do not fit in 63 bits, are not read: the width falls back to text.
@pytest.mark.parametrize("bounds, width", [
    ("16#F# downto 0", 16),
    # A null range has no element.
    ("0 downto 7", 0),
    ("7 to 0", 0),
    ("0 downto 1", 0),
    # Terms that fold to a number give a number, as a literal does.
    ("16#1#-1 downto 0", 1),
    ("8-1 downto 0", 8),
    ("16#1#-1 downto 5", 0),
    ("16#1# downto 16#1#+1", 0),
    ("1_023 downto 0", 1024),
    ("0 to 2#111#", 8),
    ("1E1 downto 1", 10),
    ("N+16#F# downto 0", "N+16"),
    ("16#F_F# downto 0", 256),
    ("1_6#F# downto 0", 16),
    ("1E0_1 downto 0", 11),
    ("1E+1 downto 0", 11),
    ("N+1E+1 downto 0", "N+11"),
    ("N+2#1#E+2 downto 0", "N+5"),
    # A literal that is a factor is computed too, as 1E+1 in 1E+1*2 or 2*1E+1; W1E is a name.
    ("1E+1*2 downto 0", 21),
    ("N+1E+1/2 downto 0", "N+6"),
    ("2*1E+1 downto 0", 21),
    ("2*1E+1 downto 5", 16),
    ("N*1E+1 downto 0", "N*10+1"),
    ("W1E+1 downto 0", "W1E+2"),
    ("2#3# downto 0", "2#3#+1"),
    ("20#F# downto 0", "20#F#+1"),
    ("0#10# downto 0", "0#10#+1"),
    ("1E64 downto 0", "1E64+1"),
    ("1E5000 downto 0", "1E5000+1"),
    # The largest value GHDL accepts is read; the one after, which it refuses, is not.
    ("16#7FFF_FFFF_FFFF_FFFF# downto 0", 2 ** 63),
    ("16#8000_0000_0000_0000# downto 0", "16#8000_0000_0000_0000#+1"),
    # An exponent above 64 is not computed, even when the mantissa is 0.
    ("0E100 downto 0", "0E100+1"),
    # Python refuses to convert more than 4300 digits: that refusal stays inside the fallback. The two cases
    # are named, as pytest would otherwise repeat the whole literal in the name of the test.
    pytest.param("1E" + "1" * 4301 + " downto 0", "1E" + "1" * 4301 + "+1", id="exponent of 4301 digits"),
    pytest.param("2" + "0" * 4300 + "#1# downto 0", "2" + "0" * 4300 + "#1#+1", id="base of 4301 digits"),
])
def test_width_of_a_range_of_literals(tmp_path, bounds, width):
    assert read_ports(tmp_path, "a : in std_logic_vector(%s)" % bounds) == [("a", "in", width)]


@pytest.mark.parametrize("bounds, width", [
    ("N downto 0", "N+1"),
    ("7 downto N", "8-N"),
    ("N + M - 1 downto M", "N"),
    ("3 to N-1", "N-3"),
    ("N/2-1 downto 0", "N/2"),
    ("N+N-1 downto 0", "2*N"),
    # Spaces, parentheses, products and powers, as students write them; a number keeps its place in a product.
    ("2 * N-1 downto 0", "2*N"),
    ("(2 * N)-1 downto 0", "2*N"),
    ("(N-1) downto 0", "N"),
    ("(CHARS_PER_LINE * 8) -1 downto 0", "CHARS_PER_LINE*8"),
    ("(8 * CHARS_PER_LINE) -1 downto 0", "8*CHARS_PER_LINE"),
    ("((VSIZE*2)+3) downto 0", "VSIZE*2+4"),
    ("VSIZE * 2+3 downto 0", "VSIZE*2+4"),
    ("(2*4)-1 downto 0", 8),
    ("2 ** n-1 downto 0", "2**n"),
    ("2**3-1 downto 0", 8),
    ("(N+1)/2-1 downto 0", "(N+1)/2"),
    ("-N downto -2*N", "N+1"),
    # A call is not computed; a conversion to an integer or a real keeps the value it is given.
    ("integer(ceil(log2(real(NUM_INPUTS))))-1 downto 0", "ceil(log2(NUM_INPUTS))"),
    ("INTEGER(ceil(log2(real(2*WIDTH+1)))) -1 downto 0", "ceil(log2(2*WIDTH+1))"),
    ("f(N, M)-1 downto 0", "f(N,M)"),
    ("a'length-1 downto 0", "a'length"),
    # VHDL compares names in any case, but extended identifiers as written.
    ("N-1 downto n-8", 8),
    ("\\N\\-1 downto \\n\\-8", "N+8-n"),
    # The names cancel out: the width is a number.
    ("N-1 downto N-8", 8),
    ("N downto N", 1),
    # The range after the type of the index.
    ("natural range 7 downto 0", 8),
    ("INTEGER RANGE 0 TO 3", 4),
    ("work.p.index_t range 7 downto 0", 8),
    ("natural range N-1 downto 0", "N"),
])
def test_width_of_a_symbolic_range(tmp_path, bounds, width):
    ports = read_ports(tmp_path, "a : in std_logic_vector(%s)" % bounds)
    assert ports == [("a", "in", width)]


# What is not computed keeps the parentheses its value needs; a sum is expanded by a number only.
@pytest.mark.parametrize("bounds, width", [
    ("2**(2*N)-1 downto 0", "2**(2*N)"),
    ("2**(N+1)-1 downto 0", "2**(N+1)"),
    ("(N*2)**2-1 downto 0", "(N*2)**2"),
    ("(N+1)**2-1 downto 0", "(N+1)**2"),
    ("N/(2*M)-1 downto 0", "N/(2*M)"),
    ("N/(M+1)-1 downto 0", "N/(M+1)"),
    ("2*(N/2)-1 downto 0", "2*(N/2)"),
    ("M*(N/2)-1 downto 0", "M*(N/2)"),
    ("N/2+N/2-1 downto 0", "2*(N/2)"),
    ("(N+1)*(M+1)-1 downto 0", "(N+1)*(M+1)"),
    ("8*(N+1)-1 downto 0", "8*N+8"),
    ("(-7)/2 downto -4", 2),
    ("8/0 downto 0", "8/0+1"),
    ("2**63-1 downto 0", "2**63"),
    ("2**(-1) downto 0", "2**(-1)+1"),
    ("natural(N)-1 downto 0", "N"),
    ("positive(N)-1 downto 0", "N"),
    ("n+N-1 downto 0", "2*n"),
    ("N*M-1 downto M*N-4", 4),
    ("N*M-1 downto 0", "N*M"),
    ("M*(N*2)-1 downto 0", "M*N*2"),
    # A conversion to integer rounds a real: it is kept around one, as a conversion to real is but in a call.
    ("integer(real(N)/real(M))-1 downto 0", "integer(real(N)/real(M))"),
    ("integer(real(N))-1 downto 0", "N"),
    ("log2(real(N))-1 downto 0", "log2(N)"),
    # A function of a real gives a real, which a conversion to integer rounds; ceil, floor, round and trunc give a
    # whole number.
    ("integer(log2(real(N)))-1 downto 0", "integer(log2(N))"),
    ("integer(sqrt(real(N)))-1 downto 0", "integer(sqrt(N))"),
    ("integer(floor(log2(real(N))))-1 downto 0", "floor(log2(N))"),
    ("integer(natural(real(N)/real(M)))-1 downto 0", "natural(real(N)/real(M))"),
    # A real stays one in a sum, a product or a power.
    ("integer(real(N)/real(M)+real(1))-1 downto 0", "integer(real(N)/real(M)+real(1))"),
    ("integer(real(N)/real(M)*real(2))-1 downto 0", "integer(real(N)/real(M)*real(2))"),
    ("integer((real(N)+real(1))*(real(M)/real(2)))-1 downto 0", "integer((real(N)+real(1))*(real(M)/real(2)))"),
    ("integer((real(N)/real(M))**2)-1 downto 0", "integer((real(N)/real(M))**2)"),
    ("(N+1)*(M/2)-1 downto 0", "(N+1)*(M/2)"),
])
def test_width_of_an_expression(tmp_path, bounds, width):
    assert read_ports(tmp_path, "a : in std_logic_vector(%s)" % bounds) == [("a", "in", width)]


# A product of sums is not expanded: 16 of them would give more than a million terms.
def test_product_of_sums_is_read_at_once(tmp_path):
    bounds = "*".join("(A%d+B%d)" % (i, i) for i in range(16))
    start = time.time()
    assert read_ports(tmp_path, "a : in std_logic_vector(%s downto 0)" % bounds)[0][2].startswith("(A0+B0)*(A1+B1)")
    assert time.time() - start < 1


@pytest.mark.parametrize("bounds", ["N mod 4 downto 0", "N-1 downto (0",
                                    pytest.param("(" * 3000 + "N" + ")" * 3000 + "-1 downto 0", id="3000 parentheses")])
def test_unsupported_range_is_reported(tmp_path, bounds):
    ports = read_ports(tmp_path, "b : in std_logic_vector(%s); a : in std_logic" % bounds)
    assert ports == [("b", "in", "????"), ("a", "in", 1)]


# The message says why, without calling the VHDL wrong.
def test_message_of_a_width_drawn_as_unknown(tmp_path, capsys):
    assert read_ports(tmp_path, "b : in std_logic_vector(t'range)") == [("b", "in", "????")]
    assert capsys.readouterr().err == ("vhdl2sch: port b: the width of std_logic_vector(t'range) is not computed, "
                                       "so it is drawn as ????\n")


# A range the reader does not read, which GHDL refuses, is said so.
def test_message_of_a_range_not_read(tmp_path, capsys):
    ports = read_ports(tmp_path, "a : in STD_LOGIC_VECTOR range 7 downto 0; q : out std_logic")
    assert ports == [("a", "in", "????"), ("q", "out", 1)]
    assert capsys.readouterr().err == "vhdl2sch: port a: the range after STD_LOGIC_VECTOR is not read, so it is drawn as ????\n"


# A vector without a range, as in T6.vhd: its width is set where the entity is used.
def test_vector_without_a_range(tmp_path, capsys):
    ports = read_ports(tmp_path, "a : in unsigned; q : out STD_LOGIC_VECTOR")
    assert ports == [("a", "in", "unsigned"), ("q", "out", "STD_LOGIC_VECTOR")]
    assert capsys.readouterr().err.splitlines() == [
        "vhdl2sch: port a: unsigned has no range, so it is labelled unsigned",
        "vhdl2sch: port q: STD_LOGIC_VECTOR has no range, so it is labelled STD_LOGIC_VECTOR"]



# A type of one wire is told whatever its case, as VHDL does: STD_LOGIC, Std_uLogic and BOOLEAN are drawn as one wire,
# without a label.
def test_type_of_one_wire_whatever_its_case(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in STD_LOGIC; b : out Std_uLogic; c : in BOOLEAN);\nend e;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [(d["label"], d["bus"]) for d in map(pdfdrawer.PdfDrawer.wire, entity.ports)] == [(None, False)] * 3

# A type the reader does not know, as a record of a package not given, is labelled with its name in the case of the
# code: AxiStreamMasterType reads better than axistreammastertype.
def test_unknown_type_keeps_the_case_of_the_code(tmp_path, capsys):
    ports = read_ports(tmp_path, "m : in AxiStreamMasterType; s : out work.AxiPkg.AxiStreamSlaveType")
    assert ports == [("m", "in", "AxiStreamMasterType"), ("s", "out", "work.AxiPkg.AxiStreamSlaveType")]
    assert capsys.readouterr().err.splitlines()[0] == (
        "vhdl2sch: port m: the width of AxiStreamMasterType is not known, so it is labelled AxiStreamMasterType")


# The same, with a default value or "bus" after the type, and with its package.
@pytest.mark.parametrize("subtype, label", [
    ('std_logic_vector := "0000"', "std_logic_vector"),
    ("std_logic_vector bus", "std_logic_vector"),
    ("IEEE.NUMERIC_STD.UNSIGNED", "IEEE.NUMERIC_STD.UNSIGNED"),
])
def test_vector_without_a_range_followed(tmp_path, subtype, label):
    assert read_ports(tmp_path, "a : in %s; q : out std_logic" % subtype) == [("a", "in", label), ("q", "out", 1)]


# A range the reader does not read is not the lack of a range: it is drawn as ????.
@pytest.mark.parametrize("subtype", ["std_logic_vector(7 downto 0", "std_logic_vector 7 downto 0",
                                     "std_logic_vector range 7 downto 0"])
def test_range_not_read(tmp_path, subtype):
    assert read_ports(tmp_path, "a : in %s; q : out std_logic" % subtype) == [("a", "in", "????"), ("q", "out", 1)]


# GHDL does not synthesise a port of these types: each is labelled with its type, with one line.
def test_types_for_simulation(tmp_path, capsys):
    ports = read_ports(tmp_path, "t : in time; r : in REAL; d : out std.standard.delay_length")
    assert ports == [("t", "in", "time"), ("r", "in", "REAL"), ("d", "out", "std.standard.delay_length")]
    assert capsys.readouterr().err.splitlines() == [
        "vhdl2sch: port t: time is not synthesisable, so it is drawn as a dashed line labelled time",
        "vhdl2sch: port r: REAL is not synthesisable, so it is drawn as a dashed line labelled REAL",
        "vhdl2sch: port d: std.standard.delay_length is not synthesisable, so it is drawn as a dashed line labelled "
        "std.standard.delay_length"]


# The template gets such a port labelled with its type, without the slash, dashed.
def test_type_for_simulation_given_to_the_template(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (t : in time);\nend e;\n")
    wire = Vhdl_reader(str(path), Options()).entity.inputs[0]
    assert pdfdrawer.PdfDrawer.wire(wire) == {"name": "t", "label": "time", "bus": False, "dashed": True, "clk": False}


# A vector of one element is a bus labelled 1; a type of one wire, with its package or not, is one wire.
def test_vector_of_one_element_is_a_bus(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (v : in std_logic_vector(0 downto 0); w : in unsigned(N downto N);\n"
                    "    a : in ieee.std_logic_1164.std_logic; b : in bit);\nend e;\n")
    wires = [pdfdrawer.PdfDrawer.wire(wire) for wire in Vhdl_reader(str(path), Options()).entity.inputs]
    assert [(wire["name"], wire["label"], wire["bus"]) for wire in wires] == [
        ("v", "1", True), ("w", "1", True), ("a", None, False), ("b", None, False)]


# An integer has the bits of its range, as synthesis encodes it, bounds computed when they are numbers; with a name
# in a bound, its width is not known.
@pytest.mark.parametrize("subtype, width", [
    ("integer", 32), ("natural", 31), ("std.standard.positive", 31), ("integer range 0 to 64", 7),
    ("natural range 7 downto 0", 3), ("INTEGER RANGE 0 TO 16#FF#", 8), ("integer range 0 to 3 := 0", 2),
    ("natural range 0 to 0", 0), ("integer range 5 to 3", 0), ("integer range -128 to 127", 8),
    ("INTEGER RANGE - 8 TO 7", 4), ("integer range-129 to 0", 9), ("natural range +0 to 7", 3),
    ("natural range 0 to 2**8-1", 8), ("integer range -(2**7) to 2**7-1", 8), ("integer range -N to N - 1", None),
    ("integer range 1 to 2 ** (W)", None), ("natural range 0 to W - 1", None), ("natural range t'range", None),
])
def test_width_of_an_integer(tmp_path, subtype, width):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in %s; q : out std_logic);\nend;\n" % subtype)
    assert Vhdl_reader(str(path), Options()).entity.inputs[0].width() == width


# With negative bounds, in two's complement.
@pytest.mark.parametrize("words, bits", [
    (["-128", "to", "127"], 8), (["-1", "to", "0"], 1), (["0", "downto", "-8"], 4), (["-", "8", "to", "7"], 4),
])
def test_bits_of_a_range(words, bits):
    assert wire_module.range_bits(words) == bits


# A negative bound after "range" is not taken for the type.
def test_real_with_a_negative_bound(tmp_path, capsys):
    ports = read_ports(tmp_path, "r : in real range -1.0 to 1.0; q : out std_logic")
    assert ports == [("r", "in", "real"), ("q", "out", 1)]
    assert capsys.readouterr().err == "vhdl2sch: port r: real is not synthesisable, so it is drawn as a dashed line labelled real\n"


# An integer whose range holds a name is labelled with its type and its range, as a vector with a name keeps it,
# without a message: the type tells the values it takes, where the range alone would read as wires. A bound that is
# not read is drawn as ????.
def test_integer_with_a_name_in_its_range_is_labelled_with_its_type_and_range(tmp_path, capsys):
    ports = read_ports(tmp_path, "w : in integer range 1 to 2 ** (W); d : in natural range DEPTH downto 0; "
                                 "c : in natural range 0 to integer(ceil(log2(real(N)))); "
                                 "e : in natural range 0 to \\N\\-1; q : out std_logic")
    assert ports == [("w", "in", "integer 1 to 2**W"), ("d", "in", "natural DEPTH downto 0"),
                     ("c", "in", "natural 0 to ceil(log2(N))"), ("e", "in", "natural 0 to N-1"), ("q", "out", 1)]
    assert capsys.readouterr().err == ""
    ports = read_ports(tmp_path, "w : in integer range N mod 4 to 7; q : out std_logic")
    assert ports == [("w", "in", "????"), ("q", "out", 1)]
    assert capsys.readouterr().err == "vhdl2sch: port w: the width of integer range N mod 4 to 7 is not computed, so it is drawn as ????\n"


# The width alone, without the drawing: None when it is not known, and no message.
def test_width_of_a_port(tmp_path, capsys):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in std_logic; n : in natural; v : in unsigned(N-1 downto 0);\n"
                    "    c : in std_logic_vector(t'range); u : in unsigned; r : in t_rec; t : in time);\nend;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [wire.width() for wire in entity.inputs] == [1, 31, "N", None, None, None, None]
    assert capsys.readouterr() == ("", "")


def test_first_port_of_a_type_of_the_project(tmp_path):
    ports = read_ports(tmp_path, "r : in t_rec; q : out std_logic")
    assert ports == [("r", "in", "t_rec"), ("q", "out", 1)]


def test_linkage_port(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in std_logic; vref : linkage std_logic);\nend;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [(wire.name, wire.dir) for wire in entity.linkages] == [("vref", "linkage")]


# What follows the port clause in the entity is no port, as in E4.vhd and E5.vhd.
@pytest.mark.parametrize("rest", [
    "  constant DEPTH : integer := 4;\n  attribute keep : boolean;\n  attribute keep of q : signal is true;\n",
    "begin\n  assert DEPTH > 0 report \"DEPTH must be positive\" severity failure;\n",
], ids=["declarations", "statements"])
def test_after_the_port_clause(tmp_path, rest):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in std_logic; q : out std_logic_vector(7 downto 0));\n" + rest + "end e;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    ports = [(wire.name, wire.dir, wire.subtype()) for wire in entity.inputs + entity.outputs + entity.inouts]
    assert ports == [("a", "in", "std_logic"), ("q", "out", "std_logic_vector(7 downto 0)")]


def test_message_of_a_type_of_unknown_width(tmp_path, capsys):
    assert read_ports(tmp_path, "d : in t_bytes(0 to 3)") == [("d", "in", "t_bytes")]
    assert capsys.readouterr().err == "vhdl2sch: port d: the width of t_bytes(0 to 3) is not known, so it is labelled t_bytes\n"


# plain gives each extended identifier as its name; a string, a character or a comment keeps its backslashes.
@pytest.mark.parametrize("text, expected", [
    ("\\ent A\\", "ent A"), ("\\a\\\\b\\", "a\\b"), ("work.p.\\My T\\", "work.p.My T"), ("\\a\\ & \\b\\", "a & b"),
    ('x := "C:\\dir\\" & \\b\\', 'x := "C:\\dir\\" & b'), ("'\\' to \\b\\", "'\\' to b"),
    ("a -- \\x\\", "a -- \\x\\"), ("fifo", "fifo")])
def test_plain(text, expected):
    assert plain(text) == expected


# The case of an extended identifier counts: \My T\ and \my t\ are two types. The rest of the name keeps the
# case of the code too. The label is plain, as the names: without the backslashes around an extended identifier, and a
# doubled one inside stands for one, once: \A\\B\\C\ is A\B\C, not ABC. The type is told by its name as written:
# \natural\ and \unsigned\ are not natural and unsigned.
def test_label_of_an_extended_identifier(tmp_path, capsys):
    ports = read_ports(tmp_path, "a : in \\My T\\; b : in WORK.P.\\My T\\; c : in \\A\\\\B\\\\C\\; "
                                 "d : in std_logic_vector(\\N\\\\M\\\\K\\-1 downto 0); "
                                 "n : in work.p.\\natural\\; u : in work.p.\\unsigned\\(3 downto 0); "
                                 "w : in work.\\p q\\.unsigned; t : in work.\\p q\\.time")
    assert ports == [("a", "in", "My T"), ("b", "in", "WORK.P.My T"), ("c", "in", "A\\B\\C"), ("d", "in", "N\\M\\K"),
                     ("n", "in", "work.p.natural"), ("u", "in", "work.p.unsigned"), ("w", "in", "work.p q.unsigned"),
                     ("t", "in", "work.p q.time")]
    assert capsys.readouterr().err.splitlines()[0] == (
        "vhdl2sch: port a: the width of \\My T\\ is not known, so it is labelled My T")


# The other IEEE types, and a type written with its package.
@pytest.mark.parametrize("ports, expected", [
    ("a : in bit; b : in boolean", [("a", "in", 1), ("b", "in", 1)]),
    ("a : in std_ulogic_vector(7 downto 0); b : in bit_vector(0 to 3)", [("a", "in", 8), ("b", "in", 4)]),
    ("a : in u_unsigned(5 downto 0); b : in u_signed(5 downto 0)", [("a", "in", 6), ("b", "in", 6)]),
    ("a : in x01; b : in ux01z; c : in unresolved_unsigned(7 downto 0); d : in u_sfixed(3 downto -4); "
     "e : in boolean_vector(3 downto 0)",
     [("a", "in", 1), ("b", "in", 1), ("c", "in", 8), ("d", "in", 8), ("e", "in", 4)]),
    ("a : in sfixed(7 downto -8); b : in ufixed(-1 downto -8); c : in sfixed(N-1 downto -M)",
     [("a", "in", 16), ("b", "in", 8), ("c", "in", "N+M")]),
    ("a : in UFIXED(-8 TO -1)", [("a", "in", 8)]),
    ("a : in ieee.std_logic_1164.std_logic; b : in ieee.numeric_std.unsigned(3 downto 0)",
     [("a", "in", 1), ("b", "in", 4)]),
], ids=["bit and boolean", "vectors", "numeric_std of 2008", "other names", "fixed point", "upper case", "package"])
def test_ieee_types(tmp_path, ports, expected):
    assert read_ports(tmp_path, ports) == expected


# VHDL-2019 allows a ";" after the last port.
@pytest.mark.parametrize("ports, expected", [
    ("a : in std_logic;\nq : out std_logic;", [("a", "in", 1), ("q", "out", 1)]),
    ("q : out std_logic_vector(7 downto 0); -- last", [("q", "out", 8)]),
], ids=["bit", "vector and comment"])
def test_semicolon_after_the_last_port(tmp_path, ports, expected):
    assert read_ports(tmp_path, ports) == expected


def test_semicolon_after_the_last_port_on_one_line(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is port (a : in std_logic;); end;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert (entity.name, [wire.name for wire in entity.inputs]) == ("e", ["a"])


# A string, a character or an extended identifier can hold ";", "--" or spaces.
@pytest.mark.parametrize("ports, expected", [
    ('s : in string(1 to 3) := "a;b"; q : out std_logic', [("s", "in", "string"), ("q", "out", 1)]),
    ('s : in string(1 to 3) := "a"";"; q : out std_logic', [("s", "in", "string"), ("q", "out", 1)]),
    ("c : in character := ';'; q : out std_logic", [("c", "in", "character"), ("q", "out", 1)]),
    ("c : in character := character'(';'); q : out std_logic", [("c", "in", "character"), ("q", "out", 1)]),
    ("s : in \\my t\\ := \\my t\\'(';'); q : out std_logic", [("s", "in", "my t"), ("q", "out", 1)]),
    ("s : in boolean := true and';' = ';'; q : out std_logic", [("s", "in", 1), ("q", "out", 1)]),
    ("s : in boolean := TRUE AND';' = ';'; q : out std_logic", [("s", "in", 1), ("q", "out", 1)]),
    ("c : in character range ';' to';'; q : out std_logic", [("c", "in", "character"), ("q", "out", 1)]),
    ("c : in character range';' to ';' := ';'; q : out std_logic", [("c", "in", "character"), ("q", "out", 1)]),
    ("c : in character range'a' to 'z'; q : out std_logic", [("c", "in", "character"), ("q", "out", 1)]),
    ("c : in t(character range';' to 'z'); q : out std_logic", [("c", "in", "t"), ("q", "out", 1)]),
    ("c : in character := ';' when true else';'; q : out std_logic", [("c", "in", "character"), ("q", "out", 1)]),
    ("c : in character := ';' when';' = ';' else ';'; q : out std_logic", [("c", "in", "character"), ("q", "out", 1)]),
    ("c : in character := my_to'(';'); q : out std_logic", [("c", "in", "character"), ("q", "out", 1)]),
    ('a : in std_logic_vector(1 downto 0) := "--";\nb : in std_logic', [("a", "in", 2), ("b", "in", 1)]),
    ("\\data bus\\ : in std_logic_vector(7 downto 0)", [("\\data bus\\", "in", 8)]),
    ("\\a\\\\b c\\ : in std_logic", [("\\a\\\\b c\\", "in", 1)]),
], ids=["string", "doubled quote", "character", "qualified expression", "qualified by an extended identifier",
    "after an operator", "after an operator in capitals", "after to", "after range", "after range, of letters",
    "after range, in a constraint", "after else", "after when",
    "qualified by a name that ends with to", "comment in a string", "extended identifier", "doubled backslash"])
def test_literals(tmp_path, ports, expected):
    assert read_ports(tmp_path, ports) == expected


# A form feed, a vertical tab or a carriage return ends a comment, as a new line does.
@pytest.mark.parametrize("end", ["\f", "\v", "\r"], ids=["form feed", "vertical tab", "carriage return"])
def test_end_of_a_comment(tmp_path, end):
    assert read_ports(tmp_path, "a : in std_logic; -- c%sq : out std_logic" % end) == [("a", "in", 1), ("q", "out", 1)]


# VHDL-2008 comments, which can span lines and hold ";", "--" or a quote, as in L1.vhd.
@pytest.mark.parametrize("ports, expected", [
    ("a : in std_logic;\n/* b : in std_logic; */\nq : out std_logic", [("a", "in", 1), ("q", "out", 1)]),
    ("a : in std_logic; /* b : in std_logic;\n-- c : in std_logic; \" */ q : out std_logic", [("a", "in", 1), ("q", "out", 1)]),
    ("q : out/**/std_logic_vector(7 downto 0)", [("q", "out", 8)]),
], ids=["port", "lines", "between two words"])
def test_block_comments(tmp_path, ports, expected):
    assert read_ports(tmp_path, ports) == expected


# As in L2.vhd.
def test_block_comment_before_the_entity(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("/* This entity is the top of the design */\nentity e is\n  port (a : in std_logic);\nend;\n")
    assert Vhdl_reader(str(path), Options()).entity.name == "e"


def test_extended_identifier_as_entity_name(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity \\top level\\ is\n  port (a : in std_logic);\nend;\n")
    assert Vhdl_reader(str(path), Options()).entity.name == "\\top level\\"


# A file in ISO 8859-1, the character set of the VHDL standard, or in UTF-8.
@pytest.mark.parametrize("encoding", ["latin-1", "utf-8"])
@pytest.mark.parametrize("text, name", [
    ("-- Entrée\nentity e is\n  port (a : in std_logic);\nend;\n", "e"),
    ("entity entité is\n  port (a : in std_logic);\nend;\n", "entité"),
], ids=["comment", "identifier"])
def test_encoding(tmp_path, text, name, encoding):
    path = tmp_path / "e.vhd"
    path.write_bytes(text.encode(encoding))
    reader = Vhdl_reader(str(path), Options())
    assert (reader.entity.name, [wire.name for wire in reader.entity.inputs], reader.encoding) == (name, ["a"], encoding)


# A byte order mark at the start of a file, in UTF-8 or in UTF-16, is not part of the text: the entity is read, and so
# are the packages. A file in UTF-16 without it is read too.
@pytest.mark.parametrize("mark, encoding, name", [
    (b"\xef\xbb\xbf", "utf-8", "utf-8"),
    (b"\xff\xfe", "utf-16-le", "utf-16"),
    (b"\xfe\xff", "utf-16-be", "utf-16"),
    (b"", "utf-16-le", "latin-1"),
    (b"", "utf-16-be", "latin-1"),
], ids=["utf-8", "utf-16-le", "utf-16-be", "utf-16-le without mark", "utf-16-be without mark"])
def test_byte_order_mark(tmp_path, mark, encoding, name):
    package, path = tmp_path / "p.vhd", tmp_path / "e.vhd"
    package.write_bytes(mark + "package p is\r\n  subtype byte is bit_vector(7 downto 0);\r\nend;\r\n".encode(encoding))
    path.write_bytes(mark + "entity entité is -- 8\r\n  port (a : in work.p.byte);\r\nend;\r\n".encode(encoding))
    library = Library()
    library.read_file(str(package))
    reader = Vhdl_reader(str(path), Options(), library)
    assert (reader.entity.name, reader.encoding) == ("entité", name)
    assert [(wire.name, pdfdrawer.label(wire)) for wire in reader.entity.ports] == [("a", 8)]


# VHDL-2008 can write a resolution between parentheses before the type, as in T11.vhd. t_arr is an array of
# std_ulogic_vector(7 downto 0).
@pytest.mark.parametrize("port, subtype", [
    ("a : in (resolved) std_ulogic_vector(7 downto 0)", "std_ulogic_vector(7 downto 0)"),
    ("b : in ((resolved)) t_arr(0 to 3)", "t_arr(0 to 3)"),
], ids=["vector", "array of vectors"])
def test_resolution_between_parentheses(tmp_path, port, subtype):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (%s);\nend;\n" % port)
    assert [wire.subtype() for wire in Vhdl_reader(str(path), Options()).entity.inputs] == [subtype]


# A resolution with no type after it is not valid VHDL: the port and the next ones are still read.
def test_resolution_without_a_type(tmp_path):
    assert [port[0] for port in read_ports(tmp_path, "a : in (resolved); q : out std_logic")] == ["a", "q"]


# As in C9.vhd. "range" and "bus" follow a type, and are not one.
@pytest.mark.parametrize("ports, expected", [
    ("p : out x_res STD_LOGIC; v : out x_res std_logic_vector(3 downto 0)", [("p", "out", 1), ("v", "out", 4)]),
    ("p : out x_res bit; v : in x_res std_ulogic_vector(7 downto 0); r : in x_res t_rec",
     [("v", "in", 8), ("r", "in", "t_rec"), ("p", "out", 1)]),
    ("p : in \\my res\\ bit", [("p", "in", 1)]),
    ("a : in natural range 0 to 7; b : in std_logic bus", [("a", "in", 3), ("b", "in", 1)]),
], ids=["std_logic and std_logic_vector", "other types", "extended identifier", "range and bus"])
def test_resolution_function_before_the_type(tmp_path, ports, expected):
    assert read_ports(tmp_path, ports) == expected


# A word of the name with "clk" or "clock" marks a clock, unless the word or a word after it says it is not the clock.
# The type, the constraint and the default value do not count.
@pytest.mark.parametrize("name, clock", [
    ("clk", True), ("Clock", True), ("axiClk", True), ("clk_i", True), ("i_clk", True), ("aclk", True),
    ("STABLE_CLOCK", True), ("clk125MHz", True), ("bitClkInv", True), ("refClk2Rst", False),
    ("clkEn", False), ("clk_en", False), ("CLKEN", False), ("axiClkRst", False), ("qpllRefClkLost", False),
    ("PLLREFCLKLOST", False), ("rxUsrClkActive", False), ("data", False),
])
def test_clock_mark_by_name(tmp_path, name, clock):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (%s : in std_logic; q : out std_logic);\nend;\n" % name)
    entity = Vhdl_reader(str(path), Options()).entity
    assert [(wire.name, pdfdrawer.is_clock(wire)) for wire in entity.inputs] == [(name, clock)]


def test_clock_mark_not_by_type(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (s : in t_clk_sel; v : in std_logic_vector(clk_w-1 downto 0);\n"
                    "        d : in std_logic := clk_x; q : out std_logic);\nend;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [(wire.name, pdfdrawer.is_clock(wire)) for wire in entity.inputs] == [("s", False), ("v", False), ("d", False)]


# The reader glues a sign to a parenthesis, as in ")-1": the constraint still ends at its own ")".
def test_constraint_with_a_function_call(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in std_logic_vector(log2ceil(N)-1 downto 0); q : out std_logic);\nend;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [wire.subtype() for wire in entity.inputs] == ["std_logic_vector(log2ceil ( N )-1 downto 0)"]


# A port can take the subtype of a generic constant, as in T14.vhd: its width is that of the constant. A generic type
# or subprogram is not a constant, nor are the parameters of a subprogram, and a name that is not a generic keeps its
# label.
def test_subtype_of_a_generic(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  generic (type T; constant W : positive range 1 to 32 := 8;\n"
                    "           \\Big G\\ : std_logic_vector(W-1 downto 0);\n"
                    "           impure function f (x : T; w : bit) return T; a, b : bit_vector(0 to 3) := \"0000\";\n"
                    "           function \"<\" (x, a : T) return boolean;\n"
                    "           s : string := \"a;b:c\"; u : \\my t\\ := 0);\n"
                    "  port (p : in \\Big G\\'subtype; q : out A'SUBTYPE; r : out w'subtype; v : out s'subtype;\n"
                    "        y : out u'subtype; z : out k'subtype);\nend;\n")
    reader = Vhdl_reader(str(path), Options())
    assert sorted(reader.generics) == ["\\Big G\\", "a", "b", "s", "u", "w"]
    assert [(wire.name, wire.width(), pdfdrawer.label(wire)) for wire in reader.entity.ports] == [
        ("p", "W", "W"), ("q", 4, 4), ("r", 6, 6), ("v", None, "s'subtype"), ("y", None, "u'subtype"),
        ("z", None, "k'subtype")]


# A port that takes the subtype of a generic of one wire is drawn as one wire, and of a type of simulation as a dashed
# line, as a port of that type.
def test_subtype_of_a_generic_is_drawn_as_its_type(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  generic (c : std_logic := '0'; t : time := 1 ns; v : bit_vector(0 to 0));\n"
                    "  port (x : out c'subtype; y : out t'subtype; z : out v'subtype);\nend;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    drawn = [pdfdrawer.PdfDrawer.wire(wire) for wire in entity.ports]
    assert [(port["name"], port["label"], port["bus"], port["dashed"]) for port in drawn] == [
        ("x", None, False, False), ("y", "t'subtype", False, True), ("z", "1", True, False)]


# A generic that is not valid VHDL, without a subtype or of another mode than in, does not stop the reader.
def test_generic_without_a_subtype(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  generic (g : in; h : ; k; m : inout; n : out bit; o : buffer; p : linkage);\n"
                    "  port (a : in std_logic; d : out g'subtype; e : out n'subtype);\nend;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [(wire.name, wire.width()) for wire in entity.ports] == [("a", 1), ("d", None), ("e", None)]


# VHDL-2008 can constrain the elements of an array after its index, at each level, as in g08.vhd: every level is
# read, and a default value is not one. The label stays the name of the type.
def test_constraint_of_the_elements(tmp_path, capsys):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in t_arr(0 to 3)(7 downto 0); b : in t_arr(open)(N-1 downto 0);\n"
                    "        c : in t_cube(0 to 1)(0 to 3)(7 downto 0) := (others => (others => x\"00\"));\n"
                    "        d : in t_arr(0 to 3) := (others => (others => '0')));\nend;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [(wire.subtype(), pdfdrawer.label(wire)) for wire in entity.inputs] == [
        ("t_arr(0 to 3)(7 downto 0)", "t_arr"), ("t_arr(open)(N-1 downto 0)", "t_arr"),
        ("t_cube(0 to 1)(0 to 3)(7 downto 0)", "t_cube"), ("t_arr(0 to 3)", "t_arr")]
    message = "vhdl2sch: port a: the width of t_arr(0 to 3)(7 downto 0) is not known, so it is labelled t_arr"
    assert message in capsys.readouterr().err


# The types that a package declares, made visible by a use clause, are drawn as their declarations say: a subtype of
# std_logic as one wire, of a vector by its range, an array of one wire elements as a vector, an integer by the bits
# of its range, a subtype of real dashed. A record, an enumeration or an array of more than one index keeps its name.
PACKAGE = """library ieee;
use ieee.std_logic_1164.all;
package p is
  subtype sl is std_logic;
  subtype slv is std_logic_vector;
  subtype word is slv(31 downto 0);
  type bits is array (natural range <>) of sl;
  type byte is array (0 to 7) of std_ulogic;
  subtype count is natural range 0 to 15;
  type level is range 0 to 255;
  subtype volt is real range 0.0 to 5.0;
  type rec is record
    a : sl;
    b : slv(3 downto 0);
  end record;
  type state is (idle, run);
  type matrix is array (natural range <>, natural range <>) of sl;
  function f (a : sl; b : slv) return sl;
end package p;
"""


def test_types_of_a_package(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text(PACKAGE + "library ieee;\nuse ieee.std_logic_1164.all;\nuse work.p.all;\n"
                    "entity e is\n  port (a : in sl; b : in slv(7 downto 0); c : in word; d : in bits(0 to 2);\n"
                    "        g : in byte; h : in count; i : in level; j : in volt; k : in rec; m : in state;\n"
                    "        n : in matrix(0 to 1, 0 to 3); q : out work.p.sl);\nend e;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    drawn = [pdfdrawer.PdfDrawer.wire(wire) for wire in entity.ports]
    assert [(port["name"], port["label"], port["bus"], port["dashed"]) for port in drawn] == [
        ("a", None, False, False), ("b", "8", True, False), ("c", "32", True, False), ("d", "3", True, False),
        ("g", "8", True, False), ("h", "4", True, False), ("i", "8", True, False), ("j", "volt", False, True),
        ("k", "rec", True, False), ("m", "state", True, False), ("n", "matrix", True, False), ("q", None, False, False)]


# Without a use clause that makes them visible, the types of a package keep their names; the use clauses of a design
# unit before the entity are not the entity's. work.p.sl names its package; p.sl needs "use work.p" or "use work.all",
# as GHDL asks.
@pytest.mark.parametrize("use, labels", [("", ["sl", "p.sl", 1]), ("use work.p;\n", ["sl", 1, 1]),
                                         ("use work.all;\n", ["sl", 1, 1])])
def test_types_of_a_package_need_a_use_clause(tmp_path, use, labels):
    path = tmp_path / "e.vhd"
    path.write_text(PACKAGE + "use work.p.all;\npackage q is\nend package q;\n" + use +
                    "entity e is\n  port (a : in sl; b : in p.sl; c : in work.p.sl);\nend e;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [pdfdrawer.label(wire) for wire in entity.ports] == labels


# A use clause can name one type only; a package can use the types of another one.
def test_types_of_a_package_through_another_one(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text(PACKAGE + "use work.p.all;\npackage q is\n  subtype nibble is slv(3 downto 0);\nend;\n"
                    "use work.q.nibble, work.p.sl;\n"
                    "entity e is\n  port (a : in nibble; b : in sl; c : in word);\nend e;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [pdfdrawer.label(wire) for wire in entity.ports] == [4, 1, "word"]


# The packages of other files are given in a Library; the first package of a name is kept.
def test_types_of_a_package_of_another_file(tmp_path):
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "p.vhd").write_text(PACKAGE)
    (tmp_path / "lib" / "z.vhdl").write_text("package p is\n  subtype sl is std_logic_vector(1 downto 0);\nend;\n")
    path = tmp_path / "e.vhd"
    path.write_text("library mylib;\nuse mylib.p.all;\nentity e is\n  port (a : in sl; b : out slv(N-1 downto 0));\n"
                    "end e;\n")
    library = Library()
    library.read_folder(str(tmp_path / "lib"))
    entity = Vhdl_reader(str(path), Options(), library).entity
    assert [pdfdrawer.label(wire) for wire in entity.ports] == [1, "N"]
    assert [wire.width() for wire in entity.ports] == [1, "N"]


# A width set by a constant of a package keeps its name, as the README says, even when the package is read: in the
# file of the entity, or in a folder given with -L.
@pytest.mark.parametrize("apart", [False, True])
def test_constant_of_a_package_keeps_its_name(tmp_path, apart):
    package = "package c is\n  constant N : integer := 8;\nend;\n"
    text = ("library ieee;\nuse ieee.std_logic_1164.all;\nuse work.c.all;\nentity e is\n"
            "  port (a : in std_logic_vector(N-1 downto 0); b : out std_logic_vector(N*2+3 downto 0));\nend e;\n")
    library = None
    if apart:
        library = Library()
        (tmp_path / "lib").mkdir()
        (tmp_path / "lib" / "c.vhd").write_text(package)
        library.read_folder(str(tmp_path / "lib"))
    else:
        text = package + text
    path = tmp_path / "e.vhd"
    path.write_text(text)
    entity = Vhdl_reader(str(path), Options(), library).entity
    assert [pdfdrawer.label(wire) for wire in entity.ports] == ["N", "N*2+4"]


# A declaration that names itself is not followed forever.
def test_type_that_names_itself(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("package p is\n  subtype a is b;\n  subtype b is a;\nend;\nuse work.p.all;\n"
                    "entity e is\n  port (x : in a);\nend e;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    assert [pdfdrawer.label(wire) for wire in entity.ports] == ["a"]


# A package body, a package instantiated from a generic one, and the declarations of a function body or of a record
# are not read as the types of the package.
def test_what_is_not_a_type_of_the_package(tmp_path):
    library = Library()
    names = library.read_text("package p is\n  type r is record\n    x : bit;\n  end record r;\n  subtype s is bit;\n"
                              "end package;\npackage body p is\n  subtype t is bit;\nend package body;\n"
                              "package g is new work.gen generic map (N => 4);\n")
    assert names == ["p"]
    assert sorted(library.packages["p"].types) == ["r", "s"]


def labels_and_dashes(tmp_path, text, library=None):
    """(label, dashed) of each port of the entity of text, as the drawing gives them."""
    path = tmp_path / "e.vhd"
    path.write_text(text)
    entity = Vhdl_reader(str(path), Options(), library).entity
    return [(pdfdrawer.label(wire), pdfdrawer.PdfDrawer.wire(wire)["dashed"]) for wire in entity.ports]


# A record, a component, a protected type, a physical type or a mode view ends with "end": the declarations after it
# are read. A physical type is dashed, as time; a type of real range too, but an integer range is not. An array of
# vectors keeps its name. A package declared in a package has types of its own.
def test_declarations_after_an_inner_end(tmp_path):
    text = ("package p is\n  type dist is range 0 to 1000\n    units um;\n    mm = 1000 um;\n  end units;\n"
            "  component c is\n    port (a : in bit);\n  end component;\n"
            "  type pt is protected\n    procedure inc;\n  end protected;\n"
            "  view v of r is\n    a : in;\n  end view;\n"
            "  package inner is\n    subtype s is bit_vector(1 downto 0);\n  end package inner;\n"
            "  subtype sl is bit;\n  type re is range 0.0 to 1.0;\n  type lvl is range 0 to 255;\n"
            "  type mem is array (0 to 3) of bit_vector(7 downto 0);\nend;\nuse work.p.all;\n"
            "entity e is\n  port (a : in dist; b : in sl; c : in re; d : in lvl; f : in mem; g : in s);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [("dist", True), (1, False), ("re", True), (8, False),
                                                 ("mem", False), ("s", False)]


# The generic constants follow the types of a package too, and the ports that take their subtype.
def test_generic_of_a_type_of_a_package(tmp_path):
    text = ("package p is\n  subtype slv is bit_vector;\n  subtype count is natural range 0 to 15;\nend;\n"
            "use work.p.all;\nentity e is\n  generic (g : slv(7 downto 0));\n"
            "  port (d : out g'subtype; n : in count; m : in natural range 0 to 7);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [(8, False), (4, False), (3, False)]


# The range written on the port counts, for an integer of a package as for natural; after a vector, it is not read.
def test_range_of_the_port_on_a_type_of_a_package(tmp_path):
    text = ("package p is\n  subtype count is natural range 0 to 15;\n  type lvl is range 0 to 255;\n"
            "  subtype slv is bit_vector;\nend;\nuse work.p.all;\nentity e is\n  generic (N : natural);\n"
            "  port (a : in count range 0 to 3; b : in lvl range 0 to 3; c : in count range 0 to N;\n"
            "        d : in slv range 7 downto 0);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [(2, False), (2, False), ("natural 0 to N", False), ("????", False)]


# A bound that names a constant is not a real; an array indexed by an enumeration keeps its name.
def test_integer_range_with_a_name_and_array_of_an_enumeration(tmp_path):
    text = ("package c is\n  constant MAXV : integer := 255;\nend;\n"
            "package p is\n  type lvl is range 0 to work.c.MAXV;\n  type state is (idle, run, stop);\n"
            "  type flags is array (state) of bit;\n  type flags2 is array (state range idle to run) of bit;\n"
            "  type flags3 is array (state range <>) of bit;\nend;\nuse work.p.all;\n"
            "entity e is\n  port (a : in lvl; b : in flags; c : in flags2; d : in flags3(idle to run));\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [("lvl 0 to work.c.MAXV", False), ("flags", False),
                                                 ("flags2", False), ("flags3", False)]


# A port that takes the subtype of an integer generic whose range holds a name is labelled with its type and range.
def test_subtype_of_an_integer_generic_with_a_name_in_its_range(tmp_path):
    text = ("entity e is\n  generic (DEPTH : natural := 8; g : natural range 0 to DEPTH := 0);\n"
            "  port (a : out g'subtype);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [("natural 0 to DEPTH", False)]


# A port of a type of integer range, as type lvl is range 0 to N, is of that type, not of integer: an integer signal
# cannot be joined to it. Its label names it, lvl 0 to N; a subtype of natural is named natural, as a natural signal
# can be joined to it.
def test_a_type_of_integer_range_is_labelled_with_its_name(tmp_path):
    text = ("package p is\n  constant N : natural := 8;\n  type lvl is range 0 to N;\n"
            "  subtype small_lvl is lvl range 0 to N/2;\n  subtype word_count is natural range 0 to N;\nend;\n"
            "use work.p.all;\nentity e is\n  generic (g : lvl := 0);\n"
            "  port (a : in lvl; b : in small_lvl; c : in lvl range 0 to N-1; d : in word_count; e : out g'subtype);\n"
            "end e;\n")
    assert [label for label, _ in labels_and_dashes(tmp_path, text)] == [
        "lvl 0 to N", "lvl 0 to N/2", "lvl 0 to N-1", "natural 0 to N", "lvl 0 to N"]


# The name of a type of integer range is written as on the port, in the case of the code, without its library:
# WORK.P.Lvl, for type LvL is range 0 to N, gives Lvl 0 to N.
def test_the_name_of_a_type_of_integer_range_in_the_case_of_the_code_without_its_library(tmp_path):
    text = ("package p is\n  constant N : natural := 8;\n  type LvL is range 0 to N;\nend;\n"
            "use work.p.all;\nentity e is\n  port (a : in WORK.P.Lvl; b : in LVL range 0 to N-1);\nend e;\n")
    assert [label for label, _ in labels_and_dashes(tmp_path, text)] == ["Lvl 0 to N", "LVL 0 to N-1"]


# The type before the range is written in the case of the code, without its library: Natural and
# std.standard.INTEGER give Natural and INTEGER.
def test_the_type_before_the_range_in_the_case_of_the_code_without_its_library(tmp_path):
    ports = read_ports(tmp_path, "f : in Natural range 0 to N; g : in std.standard.INTEGER range -N to N")
    assert ports == [("f", "in", "Natural 0 to N"), ("g", "in", "INTEGER -N to N")]


# A declaration that is not valid VHDL is not followed, and does not stop the reader.
def test_invalid_declaration_of_a_package(tmp_path):
    text = ("package p is\n  subtype s is ;\n  subtype t is (;\n  type a is array (0 to 1) of ;\n"
            "  type b is array (0 to 1);\n  subtype u is bit;\nend;\nuse work.p.all;\n"
            "entity e is\n  port (w : in s; x : in t; y : in a; z : in b; v : in u);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [("s", False), ("t", False), ("a", False), ("b", False), (1, False)]


# No message on the packages that are not read when every type is known, or declared in a package read; the use
# clauses before a package instantiated from a generic one are not those of the next package.
def test_message_on_the_packages_not_read(tmp_path, capsys):
    library = Library()
    library.read_text("use work.q.all;\npackage g is new work.gen generic map (N => 4);\n"
                      "package axi is\n  type m is record\n    a : bit;\n  end record;\n  subtype t is u;\nend;\n")
    assert library.packages["axi"].uses == []
    text = "library unisim;\nuse unisim.vcomponents.all;\nuse work.axi.all;\nentity e is\n  port (a : in m);\nend e;\n"
    assert labels_and_dashes(tmp_path, text, library) == [("m", False)]
    path = tmp_path / "k.vhd"
    path.write_text("library mylib;\nuse mylib.pk.all;\nentity k is\n  port (a : in bit);\nend k;\n")
    Vhdl_reader(str(path), Options())
    assert "is not read" not in capsys.readouterr().err
    path.write_text("library mylib;\nuse mylib.pk.all, mylib.pk2.all;\nentity k is\n  port (a : in t2);\nend k;\n")
    Vhdl_reader(str(path), Options())
    assert ("vhdl2sch: packages pk, pk2 are not read, so the types they may declare are drawn by their names: give "
            "their files, or their folders with -L") in capsys.readouterr().err


# An index of enumeration literals or characters, without its type, keeps the name of the array.
def test_array_indexed_by_enumeration_literals(tmp_path):
    text = ("package p is\n  type state is (idle, run, stop);\n  type f4 is array (idle to run) of bit;\n"
            "  type f5 is array ('a' to 'c') of bit;\n  type f6 is array (0 to 3) of bit;\nend;\nuse work.p.all;\n"
            "entity e is\n  port (a : in f4; b : in f5; c : in f6);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [("f4", False), ("f5", False), (4, False)]


# A package declared as the first declaration of another one has types of its own: s2 is not visible.
def test_package_declared_first_in_a_package(tmp_path):
    text = ("package p is\n  package inner is\n    subtype s is bit_vector(1 downto 0);\n"
            "    subtype s2 is bit_vector(2 downto 0);\n  end package inner;\n  subtype sl is bit;\nend;\n"
            "use work.p.all;\nentity e is\n  port (a : in sl; b : in s2);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [(1, False), ("s2", False)]


# A package instantiated from a generic one is not read, so the message does not ask for its file.
def test_no_advice_for_an_instantiated_package(tmp_path, capsys):
    text = ("package g is generic (W : natural);\n  subtype w_t is bit_vector(W-1 downto 0);\nend;\n"
            "package gi is new work.g generic map (W => 8);\nuse work.gi.all;\n"
            "entity e is\n  port (x : in w_t);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [("w_t", False)]
    assert "is not read" not in capsys.readouterr().err


# -L reads the files .vhdl too, as PoC names all its files; "use mylib.all" names a library, not a package.
def test_library_reads_vhdl_files_and_names_only_packages(tmp_path, capsys):
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "p.vhdl").write_text("package p is\n  subtype sl is bit;\nend;\n")
    library = Library()
    library.read_folder(str(tmp_path / "lib"))
    text = ("library mylib;\nuse mylib.all;\nuse mylib.p.all;\nuse mylib.pk.all;\n"
            "entity e is\n  port (a : in sl; b : in t);\nend e;\n")
    assert labels_and_dashes(tmp_path, text, library) == [(1, False), ("t", False)]
    assert capsys.readouterr().err.splitlines()[0] == (
        "vhdl2sch: package pk is not read, so the types it may declare are drawn by their names: give its file, "
        "or its folder with -L")


# Every literal of an enumeration is known, not only its first one: (run to stop) keeps the name of the array.
def test_array_indexed_from_the_second_literal(tmp_path):
    text = ("package p is\n  type state is (idle, run, stop);\n  type f8 is array (run to stop) of bit;\nend;\n"
            "use work.p.all;\nentity e is\n  port (a : in f8);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [("f8", False)]


# A package instantiated as the first declaration of a package ends with its ";": the next declarations are read.
def test_package_instantiated_first_in_a_package(tmp_path):
    text = ("package g is generic (W : natural);\nend;\n"
            "package p is package gi is new work.g generic map (W => 8);\n  subtype sl is bit;\nend;\n"
            "use work.p.all;\nentity e is\n  port (a : in sl);\nend e;\n")
    assert labels_and_dashes(tmp_path, text) == [(1, False)]


def read_entity(tmp_path, ports):
    """The entity whose port clause holds ports."""
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  -- Before the ports\n  port (\n%s\n  );\n  -- After the ports\nend e;\n" % ports)
    return Vhdl_reader(str(path), Options()).entity


def names(groups):
    """The names of the ports of each group, as "a b"."""
    return [" ".join(wire.name for wire in wires) for wires in groups]


# A comment "--" alone on its line begins a group, whatever its text. Nothing else does.
@pytest.mark.parametrize("ports, groups", [
    ("a : in bit; -- first\nb : in bit", ["a b"]),
    ("-- A\na, b : in bit;\n-- C\nc : in bit", ["a b", "c"]),
    ("a : in bit;\n-- B\nb : in bit", ["a", "b"]),
    ("a : in bit;\n------------\n-- B\n-- more\n\n-- more\n------------\nb : in bit", ["a", "b"]),
    ("a : in bit;\n\t-- b : out bit;\nc : in bit;\n--\nd : in bit", ["a", "c", "d"]),
    ("-- A\na : in bit;\n\nb : in bit;\n  \n-- C\n\nc : in bit", ["a b", "c"]),
    # A comment after the last port, or in the type of a port, is before no port.
    ("a : in bit;\nb : in bit_vector(\n-- eight\n7 downto 0\n);\nc : in bit\n-- end", ["a b c"]),
    ("a : in bit;\n/* B */\nb : in bit", ["a b"]),
    # The character that marks the comments, in the file itself.
    ("a : in bit_vector(7 downto 0);\n\x01g\x01 : in bit;\n-- B\n\x01b : in bit", ["a g", "b"]),
])
def test_groups_of_ports(tmp_path, ports, groups):
    assert names(read_entity(tmp_path, ports).groups) == groups


# Two entities of a file do not share their groups.
def test_groups_of_each_entity(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (\n    -- A\n    a : in bit);\nend;\n"
                    "entity f is\n  port (\n    b : in bit;\n    c : in bit;\n    -- D\n    d : in bit);\nend;\n")
    assert [names(entity.groups) for entity in Vhdl_reader(str(path), Options()).entities] == [["a"], ["b c", "d"]]


# The comments outside the ports change nothing: before "end" in a test bench, before a use clause, in the generics.
def test_comments_outside_the_ports(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("package p is\n  subtype sl is bit;\nend;\n-- Types\nuse\n-- of p\nwork.p.all;\n-- Entity\nentity\n-- e\n"
                    "e is\n  -- Widths\n  generic (\n    -- G\n    g : bit_vector(\n    -- eight\n    7 downto 0));\n"
                    "  -- Ports\n  port (\n    a : in sl;\n    b : in g'subtype);\nend;\n"
                    "entity tb is\n  -- No port\nend;\narchitecture a of tb is\n  component c is\n    port (d : in bit);\n"
                    "  end component;\nbegin\nend;\n")
    e, tb = Vhdl_reader(str(path), Options()).entities
    assert [(wire.name, pdfdrawer.label(wire)) for wire in e.ports] == [("a", 1), ("b", 8)]
    assert names(e.groups) == ["a b"]
    assert tb.ports == []


# The groups are drawn when they tell more than the sides of the box: when one side has ports of two groups.
@pytest.mark.parametrize("ports, groups", [
    ("-- A\na, b : in bit;\n-- C\nc : in bit", ["a b", "c"]),
    ("-- A\na : in bit;\nb : out bit;\n-- C\nc : inout bit", ["a b", "c"]),
    ("-- Inputs\na, b : in bit;\n-- Outputs\nc, d : out bit", ["a b c d"]),
    ("-- Ports\na, b : in bit;\nc : out bit", ["a b c"]),
])
def test_groups_drawn(tmp_path, ports, groups):
    assert names(pdfdrawer.drawn_groups(read_entity(tmp_path, ports), Options())) == groups


# The declarations of the generics are kept as the code writes them, of any kind, each one on one line and without its
# comments.
@pytest.mark.parametrize("clause, generics", [
    ("WIDTH : positive := 8; DEPTH   :\tpositive", ["WIDTH : positive := 8", "DEPTH : positive"]),
    ("A, B:integer:=-1; Reset_G : bit := '1'", ["A, B:integer:=-1", "Reset_G : bit := '1'"]),
    ("V : bit_vector(2*(N+1) - 1 downto 0) := (others => '0')", ["V : bit_vector(2*(N+1) - 1 downto 0) := (others => '0')"]),
    ("-- Widths\nW : positive -- bits; (\n  := 8;\n/* X : bit; */ D : positive\n-- end\n",
     ["W : positive := 8", "D : positive"]),
    ("S : string := \"a;  b -- (\"; C : character := ';'", ["S : string := \"a;  b -- (\"", "C : character := ';'"]),
    ("\\Big  G;\\ : natural", ["\\Big  G;\\ : natural"]),
    ("type T; function f (a : T; b : T) return T; G : T;", ["type T", "function f (a : T; b : T) return T", "G : T"]),
])
def test_generics_as_written(tmp_path, clause, generics):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  GENERIC(%s);\n  port (a : in bit);\nend;\n" % clause)
    assert Vhdl_reader(str(path), Options()).entity.generics == generics


# Each entity has its own generics. Those of a component, or of a package declared in the entity, are not its generics.
def test_generics_of_each_entity(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  -- Size\n  generic (N : natural);\n  port (a : in bit);\nend;\n"
                    "architecture a of e is\n  component c is\n    generic (C : natural);\n  end component;\nbegin\nend;\n"
                    "entity f is\n  port (b : in bit);\n  package p is generic (M : natural); end;\nend;\n"
                    "entity g is generic (G : natural; H : bit); port (c : in bit); end;\n")
    entities = Vhdl_reader(str(path), Options()).entities
    assert [entity.generics for entity in entities] == [["N : natural"], [], ["G : natural", "H : bit"]]


# An extended identifier is drawn without its backslashes; a string keeps its own.
def test_generics_drawn(tmp_path):
    path, options = tmp_path / "e.vhd", Options()
    path.write_text("entity e is\n  generic (\\my N\\ : string := \"a \\b\\\");\n  port (a : in bit);\nend;\n")
    entity = Vhdl_reader(str(path), options).entity
    assert pdfdrawer.PdfDrawer.data(entity, options)["generics"] == ['my N : string := "a \\b\\"']
    options.generics = False
    assert pdfdrawer.PdfDrawer.data(entity, options)["generics"] == []
