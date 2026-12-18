import json
import re
import shutil
import struct
import subprocess
import tomllib
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "pyvhdl2sch" / "demo.vhd"


def run(script, *args, cwd):
    """Run the script file itself, as the README does; it writes its output in cwd."""
    return subprocess.run([str(ROOT / script)] + list(args), cwd=cwd, capture_output=True, text=True)


def stroke_colors(svg):
    """Distinct stroke colors as (r, g, b) in 0..255. Typst writes them in hex: stroke="#008000"."""
    return {tuple(bytes.fromhex(value)) for value in re.findall(r'stroke="#([0-9a-f]{6})"', svg.read_text())}


def png_size(png):
    """Width and height of a PNG file: bytes 16 to 24, as big-endian integers."""
    return struct.unpack(">II", png.read_bytes()[16:24])


def png_first_pixel(png):
    """The first pixel of a PNG, as its bytes: whatever the filter of its row, the first pixel is written as is."""
    data, idat, i = png.read_bytes(), b"", 8
    while i < len(data):
        length, kind = struct.unpack(">I4s", data[i:i + 8])
        if kind == b"IDAT":
            idat += data[i + 8:i + 8 + length]
        i += 12 + length
    # 8 bits per sample; colour type 6: red, green, blue and alpha.
    assert data[24:26] == bytes([8, 6])
    return tuple(zlib.decompress(idat)[1:5])


def write_tall_entity(folder):
    """Write tall.vhd, an entity with 201 ports, in folder."""
    ports = "".join("    i%d : in std_logic;\n" % n for n in range(200))
    (folder / "tall.vhd").write_text("entity tall is\n  port (\n%s    q : out std_logic\n  );\nend tall;\n" % ports)


@pytest.mark.parametrize("path", ["a-b/demo.vhd", "uart-rx.vhd", "top-v2.vhd", "my-work/a.vhd"])
def test_schematic_of_a_dashed_file_name(tmp_path, path):
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(DEMO, tmp_path / path)
    result = run("pyV2S.py", path, cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "InputGate.pdf").is_file(), result.stdout + result.stderr


def test_only_pyV2S_is_installed():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert project["project"]["scripts"] == {"pyV2S": "pyV2S:main"}
    assert project["tool"]["setuptools"]["py-modules"] == ["pyV2S"]


def test_demo_from_any_folder(tmp_path):
    result = run("pyV2S.py", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "InputGate.pdf").is_file(), result.stdout + result.stderr


# CSS green is #008000, and #caf is #ccaaff.
@pytest.mark.parametrize("color, rgb", [
    ("green", (0, 128, 0)),
    ("#caf", (204, 170, 255)),
    ("red", (255, 0, 0)),
])
def test_svg_drawn_in_the_foreground_color(tmp_path, color, rgb):
    result = run("pyV2S.py", "--format", "svg", "--foreground-color", color, str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert stroke_colors(tmp_path / "InputGate.svg") == {rgb}


# colour raises ValueError for an unknown name and AttributeError for a malformed hex code.
@pytest.mark.parametrize("args, warning", [
    (["--foreground-color", "pasunecouleur"], "Unknown foreground color 'pasunecouleur': revert to black"),
    (["--foreground-color", "#12345"], "Unknown foreground color '#12345': revert to black"),
    (["--background-color", "pasunecouleur"], "Unknown background color 'pasunecouleur': revert to white"),
])
def test_unknown_color_is_reported(tmp_path, args, warning):
    result = run("pyV2S.py", *args, str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert warning in result.stdout


def test_linkage_port_is_drawn_as_an_inout(tmp_path):
    for mode in ("linkage", "inout"):
        (tmp_path / mode).mkdir()
        (tmp_path / mode / "e.vhd").write_text("entity e is\n  port (a : in std_logic; vref : %s std_logic);\nend;\n" % mode)
        result = run("pyV2S.py", "--format", "svg", "e.vhd", cwd=tmp_path / mode)
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout == "The schematic was generated and named : e.svg\n"
    assert (tmp_path / "linkage" / "e.svg").read_bytes() == (tmp_path / "inout" / "e.svg").read_bytes()


def test_no_file_is_a_usage_error(tmp_path):
    result = run("pyV2S.py", "-v", cwd=tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    assert result.stderr.startswith("usage: pyV2S")
    assert result.stderr.endswith("pyV2S: error: no VHDL file given\n")


@pytest.mark.parametrize("path", ["absent.vhd", "rtl"])
def test_unreadable_file_is_reported(tmp_path, path):
    (tmp_path / "rtl").mkdir()
    result = run("pyV2S.py", path, cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "'%s'" % path in result.stdout
    assert "Traceback" not in result.stderr


def test_files_after_an_unreadable_one_are_processed(tmp_path):
    result = run("pyV2S.py", "absent.vhd", str(DEMO), cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert (tmp_path / "InputGate.pdf").is_file(), result.stdout + result.stderr


# An output that cannot be written, here because a folder has its name, is reported; the next file is processed.
@pytest.mark.parametrize("fmt", ["svg", "json"])
def test_output_that_cannot_be_written(tmp_path, fmt):
    (tmp_path / ("InputGate." + fmt)).mkdir()
    (tmp_path / "b.vhd").write_text("entity b is\n  port (a : in std_logic);\nend b;\n")
    result = run("pyV2S.py", "--format", fmt, str(DEMO), "b.vhd", cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert re.search(r"InputGate\.%s is not written: Is a directory" % fmt, result.stdout), result.stdout
    assert "Traceback" not in result.stderr
    assert (tmp_path / ("b." + fmt)).is_file(), result.stdout + result.stderr


# At -w400, tall.vhd is about 9050 pixels tall.
def test_png_up_to_10000_pixels_tall(tmp_path):
    write_tall_entity(tmp_path)
    result = run("pyV2S.py", "--format", "png", "-w400", "tall.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    width, height = png_size(tmp_path / "tall.png")
    assert width == 400 and 9000 < height <= 10000


# Without --background-color, the background of a PNG is white and opaque, as -h says.
def test_png_background_is_white_by_default(tmp_path):
    result = run("pyV2S.py", "--format", "png", str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert png_first_pixel(tmp_path / "InputGate.png") == (255, 255, 255, 255)
    # argparse folds the help to the width of the terminal.
    usage = " ".join(run("pyV2S.py", "-h", cwd=tmp_path).stdout.split())
    assert "background color, white by default" in usage and "transparent" not in usage


def test_png_has_the_requested_width(tmp_path):
    result = run("pyV2S.py", "--format", "png", "-w10", str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert png_size(tmp_path / "InputGate.png") == (10, 5)


def test_png_of_a_wide_entity_is_at_least_1_pixel_tall(tmp_path):
    name = "an_entity_with_a_long_name_and_one_port"
    (tmp_path / "wide.vhd").write_text("entity %s is\n  port (\n    x : in std_logic\n  );\nend %s;\n" % (name, name))
    result = run("pyV2S.py", "--format", "png", "-w3", "wide.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert png_size(tmp_path / (name + ".png")) == (3, 1)


# At -w600, tall.vhd would be about 13600 pixels tall.
def test_too_tall_png_is_reported(tmp_path):
    write_tall_entity(tmp_path)
    result = run("pyV2S.py", "--format", "png", "-w600", "tall.vhd", str(DEMO), cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert re.search(r"tall\.png would be \d+ pixels tall, more than 10000: use a smaller -w", result.stdout)
    assert "Traceback" not in result.stderr
    assert not (tmp_path / "tall.png").exists()
    assert (tmp_path / "InputGate.png").is_file(), result.stdout + result.stderr


# At -w9476, this entity is 10001 pixels tall: see test_png_height_is_computed_in_32_bit_floats.
def test_png_of_10001_pixels_is_refused(tmp_path):
    ports = "".join("    %s%d : in std_logic;\n" % ("a" * 23, n) for n in range(18))
    (tmp_path / "limit.vhd").write_text("entity limit is\n  port (\n%s    q : out std_logic\n  );\nend limit;\n" % ports)
    result = run("pyV2S.py", "--format", "png", "-w9476", "limit.vhd", cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "limit.png would be 10001 pixels tall, more than 10000" in result.stdout
    assert not (tmp_path / "limit.png").exists()


# A port of a type for simulation is one dashed line, without the bus slash: here, two dashed lines and the slash of d,
# all in the --foreground-color.
def test_types_for_simulation_are_dashed(tmp_path):
    ports = "t : in time; d : in bit_vector(7 downto 0); r : out real"
    (tmp_path / "sim.vhd").write_text("entity sim is\n  port (%s);\nend sim;\n" % ports)
    result = run("pyV2S.py", "--format", "svg", "--foreground-color", "red", "sim.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    svg = (tmp_path / "sim.svg").read_text()
    assert svg.count("stroke-dasharray") == 2
    assert svg.count('d="M 0 0l -6 6"') == 1
    assert stroke_colors(tmp_path / "sim.svg") == {(255, 0, 0)}


# Without the drawing, and with what the drawing does not say: an unknown width, the mode of a linkage port, the
# constraint of the elements, the order of the file.
def test_json_of_the_ports(tmp_path):
    ports = ("clk : in std_logic; d : in std_logic_vector(N-1 downto 0); r : out t_rec; "
             "b : inout bit_vector(0 to 7); vref : linkage std_logic; c : buffer natural; "
             "n : out natural range 0 to 255; m : out integer range 0 to DEPTH; t : in t_arr(0 to 3)(7 downto 0)")
    (tmp_path / "e.vhd").write_text("entity e is\n  port (%s);\nend e;\n" % ports)
    result = run("pyV2S.py", "--format", "json", "e.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "The JSON was generated and named : e.json\n"
    assert json.loads((tmp_path / "e.json").read_text(encoding="utf-8")) == {
        "format": "pyvhdl2sch-entity", "version": "0.0", "entity": "e", "ports": [
        {"name": "clk", "mode": "in", "type": "std_logic", "constraint": None, "element_constraints": [],
         "width": 1},
        {"name": "d", "mode": "in", "type": "std_logic_vector", "constraint": "N-1 downto 0", "element_constraints": [],
         "width": "N"},
        {"name": "r", "mode": "out", "type": "t_rec", "constraint": None, "element_constraints": [], "width": None},
        {"name": "b", "mode": "inout", "type": "bit_vector", "constraint": "0 to 7", "element_constraints": [],
         "width": 8},
        {"name": "vref", "mode": "linkage", "type": "std_logic", "constraint": None, "element_constraints": [],
         "width": 1},
        {"name": "c", "mode": "buffer", "type": "natural", "constraint": None, "element_constraints": [], "width": 31},
        {"name": "n", "mode": "out", "type": "natural", "constraint": "range 0 to 255", "element_constraints": [],
         "width": 8},
        {"name": "m", "mode": "out", "type": "integer", "constraint": "range 0 to DEPTH", "element_constraints": [],
         "width": None},
        {"name": "t", "mode": "in", "type": "t_arr", "constraint": "0 to 3", "element_constraints": ["7 downto 0"],
         "width": None}]}
    assert sorted(path.name for path in tmp_path.iterdir()) == ["e.json", "e.vhd"]


# A file without an entity, as a package, gives no file and no error; the files after it are drawn.
@pytest.mark.parametrize("fmt", ["svg", "json"])
def test_file_without_an_entity(tmp_path, fmt):
    (tmp_path / "p.vhd").write_text("package p is\n  constant N : natural := 8;\nend package;\n")
    (tmp_path / "e.vhd").write_text("entity e is\n  port (a : in std_logic);\nend e;\n")
    result = run("pyV2S.py", "--format", fmt, "p.vhd", "e.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.splitlines()[0] == "No entity in p.vhd: nothing is written"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["e.%s" % fmt, "e.vhd", "p.vhd"]


# Typst markup in the names (#, $, *, @, _) is drawn as text, not run.
def test_names_are_drawn_as_text(tmp_path):
    ports = "    #x : in std_logic;\n    a*b_ : in std_logic;\n    $c : out std_logic;\n    @d : out std_logic\n"
    (tmp_path / "odd.vhd").write_text("entity odd is\n  port (\n%s  );\nend odd;\n" % ports)
    result = run("pyV2S.py", "odd.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "odd.pdf").is_file(), result.stdout + result.stderr


# The PDF embeds the Jura shipped with pyVhdl2Sch, whatever the fonts of the system.
def test_pdf_embeds_jura(tmp_path):
    result = run("pyV2S.py", str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    pdf = (tmp_path / "InputGate.pdf").read_bytes()
    assert b"+Jura-Medium" in pdf and b"+Jura-Bold" in pdf


# The page of tall.vhd, written as a PNG, is longer than its PDF.
def test_pdf_ends_with_eof(tmp_path):
    write_tall_entity(tmp_path)
    result = run("pyV2S.py", "--format", "pdf", "tall.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "tall.pdf").read_bytes().rstrip().endswith(b"%%EOF")
