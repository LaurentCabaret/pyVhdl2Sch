# The module, not the class: pytest would take TestBenchGenerator for a test class.
from pyvhdl2sch.decorator import tbGenerator
from pyvhdl2sch.file_manager.vhdl_reader import Vhdl_reader
from pyvhdl2sch.tools.options import Options


def test_ports_are_written_as_declared(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (\n"
                    "    a : in std_logic_vector(7 downto 0);\n"
                    "    b : in bit_vector(3 downto 0);\n"
                    "    n : in integer;\n"
                    "    z : in std_logic_vector(3 downto 3);\n"
                    "    d : inout std_logic_vector(0 to 7);\n"
                    "    q : out std_logic\n"
                    "  );\nend e;\n")
    entity = Vhdl_reader(str(path), Options()).entity
    text = tbGenerator.TestBenchGenerator(str(tmp_path / "tb_e.vhd"), entity).text
    assert ("PORT (\n"
            "    a : IN STD_LOGIC_VECTOR(7 downto 0);\n"
            "    b : IN BIT_VECTOR(3 downto 0);\n"
            "    n : IN INTEGER;\n"
            "    z : IN STD_LOGIC_VECTOR(3 downto 3);\n"
            "    d : INOUT STD_LOGIC_VECTOR(0 to 7);\n"
            "    q : OUT STD_LOGIC\n"
            ");\n") in text
