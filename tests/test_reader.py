from file_manager.vhdl_reader import Vhdl_reader
from tools.options import Options


def read_ports(tmp_path, ports):
    """(name, dir, nb_wires) of each port of an entity whose port clause holds ports."""
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (\n%s\n  );\nend e;\n" % ports)
    entity = Vhdl_reader(str(path), Options()).entity
    return [(wire.name, wire.dir, wire.nb_wires) for wire in entity.inputs + entity.outputs + entity.inouts]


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
