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
                    "    f : in ufixed(-1 downto -8);\n"
                    "    q : out std_logic\n"
                    "  );\nend e;\n")
    reader = Vhdl_reader(str(path), Options())
    text = tbGenerator.TestBenchGenerator(str(tmp_path / "tb_e.vhd"), reader.entity, reader.encoding).text
    assert ("PORT (\n"
            "    a : IN STD_LOGIC_VECTOR(7 downto 0);\n"
            "    b : IN BIT_VECTOR(3 downto 0);\n"
            "    n : IN INTEGER;\n"
            "    z : IN STD_LOGIC_VECTOR(3 downto 3);\n"
            "    f : IN UFIXED(-1 downto -8);\n"
            "    d : INOUT STD_LOGIC_VECTOR(0 to 7);\n"
            "    q : OUT STD_LOGIC\n"
            ");\n") in text


# GHDL reads ISO 8859-1, and refuses an "é" written in UTF-8 in an identifier.
def test_written_in_the_encoding_of_the_file(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_bytes("entity entité is\n  port (données : in std_logic);\nend;\n".encode("latin-1"))
    reader = Vhdl_reader(str(path), Options())
    tbGenerator.TestBenchGenerator(str(tmp_path / "tb.vhd"), reader.entity, reader.encoding)
    text = (tmp_path / "tb.vhd").read_bytes()
    assert "COMPONENT entité\nPORT (\n    données : IN STD_LOGIC\n".encode("latin-1") in text


def test_type_with_a_letter_without_capital(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_bytes("entity e is\n  port (a : in t_ÿ; b : in t_ß);\nend;\n".encode("latin-1"))
    reader = Vhdl_reader(str(path), Options())
    tbGenerator.TestBenchGenerator(str(tmp_path / "tb.vhd"), reader.entity, reader.encoding)
    text = (tmp_path / "tb.vhd").read_bytes()
    assert "    a : IN T_ÿ;\n    b : IN T_ß\n".encode("latin-1") in text


# The resolution, between parentheses or named, is written as declared, in the component and for the signal.
def test_resolution_is_written(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in (resolved) std_ulogic_vector(0 to 1); b : inout ((resolved)) t_arr;\n"
                    "    p : out x_res std_logic);\nend;\n")
    reader = Vhdl_reader(str(path), Options())
    text = tbGenerator.TestBenchGenerator(str(tmp_path / "tb.vhd"), reader.entity, reader.encoding).text
    assert ("    a : IN (resolved) STD_ULOGIC_VECTOR(0 to 1);\n"
            "    b : INOUT (( resolved )) T_ARR;\n"
            "    p : OUT x_res STD_LOGIC\n") in text
    assert "    signal a : (resolved) STD_ULOGIC_VECTOR(0 to 1);\n" in text
    assert "    signal p : x_res STD_LOGIC;\n" in text


def test_type_named_by_an_extended_identifier(tmp_path):
    path = tmp_path / "e.vhd"
    path.write_text("entity e is\n  port (a : in \\my t\\; v : in \\my v\\(1 downto 0); s : in work.p.\\my t\\);\nend;\n")
    reader = Vhdl_reader(str(path), Options())
    text = tbGenerator.TestBenchGenerator(str(tmp_path / "tb.vhd"), reader.entity, reader.encoding).text
    assert "    a : IN \\my t\\;\n    v : IN \\my v\\(1 downto 0);\n    s : IN work.p.\\my t\\\n" in text
