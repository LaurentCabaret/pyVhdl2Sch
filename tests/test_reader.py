import pytest

from pyvhdl2sch.file_manager.vhdl_reader import Vhdl_reader
from pyvhdl2sch.tools.options import Options


def read_ports(tmp_path, ports):
    """(name, dir, nb_wires) of each port of an entity whose port clause holds ports."""
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (\n%s\n  );\nend e;\n" % ports)
    entity = Vhdl_reader(str(path), Options()).entity
    return [(wire.name, wire.dir, wire.nb_wires) for wire in entity.inputs + entity.outputs + entity.inouts]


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
@pytest.mark.parametrize("entity", ["entity tb is\nend tb;\n", "entity tb is\nbegin\nend tb;\n"], ids=["end", "begin"])
def test_entity_without_ports(tmp_path, entity, rest):
    path = tmp_path / "tb.vhd"
    path.write_text(entity + "\n" + rest)
    entity = Vhdl_reader(str(path), Options()).entity
    assert (entity.name, entity.inputs + entity.outputs + entity.inouts) == ("tb", [])


# An "end" in the generic clause does not end the entity.
@pytest.mark.parametrize("generic", ['G : string := "at end of frame"', "G : integer := 1 /* end */"],
                         ids=["string", "comment"])
def test_end_in_the_generic_clause(tmp_path, generic):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  generic (%s);\n  port (a : in std_logic);\nend e;\n" % generic)
    entity = Vhdl_reader(str(path), Options()).entity
    assert (entity.name, [wire.name for wire in entity.inputs]) == ("e", ["a"])


def test_keywords_in_any_case(tmp_path):
    ports = read_ports(tmp_path, "SIGNAL a : IN std_logic; b : Out std_logic; "
                                 "c : BUFFER std_logic; d : InOut std_logic")
    assert ports == [("a", "in", 1), ("b", "out", 1), ("c", "out", 1), ("d", "inout", 1)]


def test_comment_right_after_a_semicolon(tmp_path):
    ports = read_ports(tmp_path, "a : in std_logic;-- note\nq : out std_logic")
    assert ports == [("a", "in", 1), ("q", "out", 1)]


def test_names_declared_together(tmp_path):
    ports = read_ports(tmp_path, "a, b : in std_logic; c,d : out std_logic_vector(3 downto 0)")
    assert ports == [("a", "in", 1), ("b", "in", 1), ("c", "out", 4), ("d", "out", 4)]


def test_port_without_a_mode_is_an_input(tmp_path):
    ports = read_ports(tmp_path, "a : std_logic; q : out std_logic")
    assert ports == [("a", "in", 1), ("q", "out", 1)]


@pytest.mark.parametrize("bounds, width", [
    ("N downto 0", "N+1"),
    ("7 downto N", "8-N"),
    ("N + M - 1 downto M", "N"),
    ("3 to N-1", "N-3"),
    ("N/2-1 downto 0", "N/2"),
    ("N+N-1 downto 0", "N+N"),
])
def test_width_of_a_symbolic_range(tmp_path, bounds, width):
    ports = read_ports(tmp_path, "a : in std_logic_vector(%s)" % bounds)
    assert ports == [("a", "in", width)]


# b comes second: a first port refused ends on an AttributeError.
@pytest.mark.parametrize("bounds", ["(N-1) downto 0", "2 * N - 1 downto 0"])
def test_unsupported_range_is_reported(tmp_path, bounds):
    ports = read_ports(tmp_path, "a : in std_logic; b : in std_logic_vector(%s)" % bounds)
    assert ports == [("a", "in", 1), ("b", "in", "????")]


# As in C9.vhd.
def test_resolution_function_before_the_type(tmp_path):
    ports = read_ports(tmp_path, "p : out x_res STD_LOGIC; v : out x_res std_logic_vector(3 downto 0)")
    assert ports == [("p", "out", 1), ("v", "out", 4)]
