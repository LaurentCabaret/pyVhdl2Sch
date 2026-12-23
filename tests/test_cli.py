import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tomllib
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "datas" / "test_files" / "demo.vhd"


def run(script, *args, cwd):
    """Run the script file itself, as the README does; it writes its output in cwd."""
    return subprocess.run([str(ROOT / script)] + list(args), cwd=cwd, capture_output=True, text=True)


def stroke_colors(svg):
    """Distinct stroke colors as (r, g, b) in 0..255. Typst writes them in hex: stroke="#008000"."""
    return {tuple(bytes.fromhex(value)) for value in re.findall(r'stroke="#([0-9a-f]{6})"', svg.read_text())}


def fill_colors(svg):
    """Distinct fill colors as (r, g, b) in 0..255, without fill="none"."""
    return {tuple(bytes.fromhex(value)) for value in re.findall(r'fill="#([0-9a-f]{6})"', svg.read_text())}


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
    """Write tall.vhd, an entity with 168 ports, in folder."""
    ports = "".join("    i%d : in std_logic;\n" % n for n in range(167))
    (folder / "tall.vhd").write_text("entity tall is\n  port (\n%s    q : out std_logic\n  );\nend tall;\n" % ports)


@pytest.mark.parametrize("path", ["a-b/demo.vhd", "uart-rx.vhd", "top-v2.vhd", "my-work/a.vhd"])
def test_schematic_of_a_dashed_file_name(tmp_path, path):
    (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(DEMO, tmp_path / path)
    result = run("pyV2S.py", path, cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "InputGate.pdf").is_file(), result.stdout + result.stderr


def test_only_vhdl2sch_is_installed():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert project["project"]["scripts"] == {"vhdl2sch": "vhdl2sch.cli:main"}
    assert "py-modules" not in project["tool"]["setuptools"]


def test_python_m_vhdl2sch_draws(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    result = subprocess.run([sys.executable, "-m", "vhdl2sch", str(DEMO)], cwd=tmp_path, env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "InputGate.pdf").is_file()


# Without any argument, the help goes to stderr, as for an error, and nothing is written.
def test_no_argument_gives_the_help(tmp_path):
    result = run("pyV2S.py", cwd=tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    assert result.stdout == ""
    assert result.stderr.startswith("usage: vhdl2sch")
    assert "Report bugs to:" in result.stderr
    assert list(tmp_path.iterdir()) == []


# CSS green is #008000, and #caf is #ccaaff. The text and the heads of the inout of demo.vhd are filled in it, and
# the background in white.
@pytest.mark.parametrize("color, rgb", [
    ("green", (0, 128, 0)),
    ("#caf", (204, 170, 255)),
    ("red", (255, 0, 0)),
])
def test_svg_drawn_in_the_foreground_color(tmp_path, color, rgb):
    result = run("pyV2S.py", "--format", "svg", "--foreground-color", color, str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert stroke_colors(tmp_path / "InputGate.svg") == {rgb}
    assert fill_colors(tmp_path / "InputGate.svg") == {rgb, (255, 255, 255)}


# colour raises ValueError for an unknown name and AttributeError for a malformed hex code.
@pytest.mark.parametrize("args, warning", [
    (["--foreground-color", "pasunecouleur"], "unknown foreground color 'pasunecouleur': revert to black"),
    (["--foreground-color", "#12345"], "unknown foreground color '#12345': revert to black"),
    (["--background-color", "pasunecouleur"], "unknown background color 'pasunecouleur': revert to white"),
])
def test_unknown_color_is_reported(tmp_path, args, warning):
    result = run("pyV2S.py", *args, str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == "vhdl2sch: %s: %s\n" % (DEMO, warning)


def test_linkage_port_is_drawn_as_an_inout(tmp_path):
    for mode in ("linkage", "inout"):
        (tmp_path / mode).mkdir()
        (tmp_path / mode / "e.vhd").write_text("entity e is\n  port (a : in std_logic; vref : %s std_logic);\nend;\n" % mode)
        result = run("pyV2S.py", "--format", "svg", "e.vhd", cwd=tmp_path / mode)
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout == "e.svg\n"
    assert (tmp_path / "linkage" / "e.svg").read_bytes() == (tmp_path / "inout" / "e.svg").read_bytes()


# An inout drives the outside, as an output: it is drawn on the right, on the row under the outputs. Its wire has a head
# at each end: at the outer end, it points out; at the box, it points in.
def test_inout_is_drawn_on_the_right_with_a_head_at_each_end(tmp_path):
    (tmp_path / "e.vhd").write_text("entity e is\n  port (a : in bit; b : out bit; c : inout bit_vector(7 downto 0));\n"
                                    "end e;\n")
    result = run("pyV2S.py", "--format", "svg", "e.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    svg = (tmp_path / "e.svg").read_text()
    # The wires, in the order drawn: a on the left, then b and c on the right, as (x at the box, y, signed length).
    wires = [tuple(map(float, wire)) for wire in
             re.findall(r'transform="translate\(([\d.]+) ([\d.]+)\)" d="M 0 0h (-?[\d.]+)"', svg)]
    assert len(wires) == 3
    (ax, ay, a), (bx, by, b), (cx, cy, c) = wires
    assert a < 0 < b == c and bx == cx > ax and cy == by + 18
    # The heads, as (tip x, tip y, x of the base from the tip).
    heads = [tuple(map(float, head)) for head in
             re.findall(r'<path fill="#000000" fill-rule="nonzero" d="M 0 0m ([\d.]+) ([\d.]+)l (-?\d+) -3v 6', svg)]
    assert heads == [(cx + c, cy, -6), (cx, cy, 6)]
    # The bus slash is on the wire of c.
    assert re.findall(r'transform="translate\(([\d.]+) [\d.]+\)" d="M 0 0l -6 6"', svg) == ["%g" % (cx + c / 2 + 3)]


# An inout takes the room an output would take: the same width for its name, the same number of rows.
def test_inout_takes_the_room_of_an_output(tmp_path):
    sizes = {}
    for mode in ("out", "inout"):
        (tmp_path / mode).mkdir()
        (tmp_path / mode / "e.vhd").write_text(
            "entity e is\n  port (a : in bit; b : out bit; data_bus_name : %s bit_vector(7 downto 0));\nend e;\n" % mode)
        result = run("pyV2S.py", "--format", "svg", "e.vhd", cwd=tmp_path / mode)
        assert result.returncode == 0, result.stdout + result.stderr
        sizes[mode] = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', (tmp_path / mode / "e.svg").read_text()).groups()
    assert sizes["inout"] == sizes["out"]


# The bus slash of a wire, which goes 3 points under it, does not touch the label of the wire under it, even a label
# with an underscore or parentheses, which is set higher, as its ink goes under the baseline.
def test_bus_slash_does_not_touch_the_label_under_it(tmp_path):
    (tmp_path / "e.vhd").write_text(
        "entity e is\n  generic (WIDTH : positive := 8; g_BUS_WIDTH : positive := 8; N : positive := 5);\n"
        "  port (a : in std_logic_vector(WIDTH-1 downto 0);\n"
        "        b : in std_logic_vector(g_BUS_WIDTH-1 downto 0);\n"
        "        c : in std_logic_vector(integer(ceil(log2(real(N))))-1 downto 0);\n"
        "        d : in std_logic_vector(7 downto 0);\n"
        "        dout : out std_logic_vector(WIDTH-1 downto 0);\n"
        "        level : out natural range 0 to 255);\nend e;\n")
    result = run("pyV2S.py", "--format", "svg", "e.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    svg = (tmp_path / "e.svg").read_text()
    wires = [tuple(map(float, w)) for w in re.findall(r'translate\(([\d.]+) ([\d.]+)\)" d="M 0 0h (-?[\d.]+)"', svg)]
    # A slash is drawn from 3 points over its wire to 3 points under it, 1 point thick.
    slashes = {float(y) + 3 for y in re.findall(r'translate\([\d.]+ ([\d.]+)\)" d="M 0 0l -6 6"', svg)}
    texts = [tuple(map(float, t)) for t in re.findall(r'<g transform="matrix\(1 0 0 -1 ([\d.]+) ([\d.]+)\)"', svg)]
    gaps = []
    for (x, y, length), (x2, y2, length2) in zip(wires, wires[1:]):
        if length * length2 < 0 or y not in slashes:
            continue
        # The label of the wire under it: over that wire, between its ends. Its baseline is one ink height, descent
        # included, over the wire, and its top at most one ink height over its baseline.
        left, right = sorted((x2, x2 + length2))
        (baseline,) = [ty for tx, ty in texts if y2 - 12 < ty < y2 and left <= tx <= right]
        gaps.append(baseline - (y2 - baseline) - (y + 3 + 0.5))
    assert len(gaps) == 4 and min(gaps) > 0, gaps


def test_no_file_is_a_usage_error(tmp_path):
    result = run("pyV2S.py", "-v", cwd=tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    assert result.stderr.startswith("usage: vhdl2sch")
    assert result.stderr.endswith("vhdl2sch: error: no VHDL file given\n")


@pytest.mark.parametrize("path, message", [("absent.vhd", "No such file or directory"), ("rtl", "Is a directory")])
def test_unreadable_file_is_reported(tmp_path, path, message):
    (tmp_path / "rtl").mkdir()
    result = run("pyV2S.py", path, cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert result.stderr == "vhdl2sch: %s: %s\n" % (path, message)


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
    # Typst adds "(os error 21)" for svg.
    assert re.fullmatch(r"vhdl2sch: %s: InputGate\.%s is not written: Is a directory.*\n" % (re.escape(str(DEMO)), fmt),
                        result.stderr)
    assert (tmp_path / ("b." + fmt)).is_file(), result.stdout + result.stderr


# At -w400, tall.vhd is about 9060 pixels tall.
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
    assert png_size(tmp_path / "InputGate.png") == (10, 8)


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
    assert re.fullmatch(r"vhdl2sch: tall\.vhd: tall\.png would be \d+ pixels tall, more than 10000: use a smaller -w\n", result.stderr)
    assert not (tmp_path / "tall.png").exists()
    assert (tmp_path / "InputGate.png").is_file(), result.stdout + result.stderr


# At -w9476, this entity is 10001 pixels tall: see test_png_height_is_computed_in_32_bit_floats.
def test_png_of_10001_pixels_is_refused(tmp_path):
    ports = "".join("    %s%d : in std_logic;\n" % ("a" * 23, n) for n in range(15))
    (tmp_path / "limit.vhd").write_text("entity limit is\n  port (\n%s    q : out std_logic\n  );\nend limit;\n" % ports)
    result = run("pyV2S.py", "--format", "png", "-w9476", "limit.vhd", cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert result.stderr == "vhdl2sch: limit.vhd: limit.png would be 10001 pixels tall, more than 10000: use a smaller -w\n"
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
    assert result.stdout == "e.json\n"
    assert json.loads((tmp_path / "e.json").read_text(encoding="utf-8")) == {
        "format": "vhdl2sch-entity", "version": "0.0", "entity": "e", "ports": [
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


# Each message names its file, and comes before the line of the file written, even when both outputs go to a pipe.
def test_messages_name_their_file_in_order(tmp_path):
    (tmp_path / "a.vhd").write_text("entity a is\n  port (d : in t_rec);\nend a;\n")
    (tmp_path / "b.vhd").write_text("entity b is\n  port (r : in real);\nend b;\n")
    result = subprocess.run([str(ROOT / "pyV2S.py"), "--format", "svg", "a.vhd", "b.vhd"], cwd=tmp_path,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert result.stdout.splitlines() == [
        "vhdl2sch: a.vhd: port d: the width of t_rec is not known, so it is labelled t_rec",
        "a.svg",
        "vhdl2sch: b.vhd: port r: real is not synthesisable, so it is drawn as a dashed line labelled real",
        "b.svg"]


# The ports read go to stderr, so that stdout keeps only the names of the files written, in order with them.
def test_verbose_mode_writes_on_stderr(tmp_path):
    for name in ("a", "b"):
        (tmp_path / ("%s.vhd" % name)).write_text("entity %s is\n  port (d : in bit);\nend %s;\n" % (name, name))
    result = run("pyV2S.py", "-v", "--format", "svg", "a.vhd", "b.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "a.svg\nb.svg\n"
    merged = subprocess.run([str(ROOT / "pyV2S.py"), "-v", "--format", "svg", "a.vhd", "b.vhd"], cwd=tmp_path,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert merged.stdout.splitlines() == [
        "input file: a.vhd", "entity name: a", "1 inputs", " Wire: d - dir: in - type: bit", "0 outputs", "0 inouts",
        "0 linkages", "a.svg",
        "input file: b.vhd", "entity name: b", "1 inputs", " Wire: d - dir: in - type: bit", "0 outputs", "0 inouts",
        "0 linkages", "b.svg"]


# A file without an entity, as a package, gives no file and no error; the files after it are drawn.
@pytest.mark.parametrize("fmt", ["svg", "json"])
def test_file_without_an_entity(tmp_path, fmt):
    (tmp_path / "p.vhd").write_text("package p is\n  constant N : natural := 8;\nend package;\n")
    (tmp_path / "e.vhd").write_text("entity e is\n  port (a : in std_logic);\nend e;\n")
    result = run("pyV2S.py", "--format", fmt, "p.vhd", "e.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == "vhdl2sch: p.vhd: no entity, so nothing is written\n"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["e.%s" % fmt, "e.vhd", "p.vhd"]


# Every entity of a file is drawn, in a file of its name. The messages name the entity, and an entity without ports, or
# that cannot be written, does not stop the next ones.
def test_every_entity_of_a_file(tmp_path):
    (tmp_path / "bus.vhd").write_text(
        "entity bus_switch is\n  port (a : in t);\nend;\nentity tb is\nend;\n"
        "entity bus_reg is\n  port (a : in bit);\nend;\nentity bus_gate is\n  port (a : in bit; b : out bit);\nend;\n")
    (tmp_path / "bus_reg.json").mkdir()
    result = run("pyV2S.py", "--format", "json", "bus.vhd", cwd=tmp_path)
    assert (result.returncode, result.stdout) == (1, "bus_switch.json\nbus_gate.json\n")
    assert result.stderr == ("vhdl2sch: bus.vhd: tb has no ports, so nothing is written\n"
                             "vhdl2sch: bus.vhd: bus_reg: bus_reg.json is not written: Is a directory\n")
    ports = {name: json.loads((tmp_path / (name + ".json")).read_text())["ports"] for name in ("bus_switch", "bus_gate")}
    assert {name: len(ports[name]) for name in ports} == {"bus_switch": 1, "bus_gate": 2}
    result = run("pyV2S.py", "--format", "svg", "bus.vhd", cwd=tmp_path)
    assert (result.returncode, result.stdout) == (0, "bus_switch.svg\nbus_reg.svg\nbus_gate.svg\n")
    assert result.stderr.splitlines()[0] == ("vhdl2sch: bus.vhd: bus_switch: port a: the width of t is not known, so it "
                                             "is labelled t")


# Two files can declare an entity of the same name. The first schematic is kept: a different one does not replace it,
# with a message and the status 1; the same one is not written again, and is no error.
@pytest.mark.parametrize("fmt", ["pdf", "svg", "json"])
def test_entities_of_the_same_name(tmp_path, fmt):
    entity = "entity adc is\n  port (a : in bit; q : out %s);\nend;\narchitecture %s of adc is\nbegin\nend;\n"
    for name, q in (("series7", "bit"), ("ultrascale", "bit_vector(1 downto 0)"), ("dummy", "bit")):
        (tmp_path / (name + ".vhd")).write_text(entity % (q, name))
    alone = run("pyV2S.py", "--format", "json", "series7.vhd", cwd=tmp_path)
    assert (alone.returncode, alone.stdout, alone.stderr) == (0, "adc.json\n", "")
    document = (tmp_path / "adc.json").read_bytes()
    result = run("pyV2S.py", "--format", fmt, "series7.vhd", "dummy.vhd", cwd=tmp_path)
    assert (result.returncode, result.stdout, result.stderr) == (0, "adc.%s\n" % fmt, "")
    result = run("pyV2S.py", "--format", fmt, "series7.vhd", "ultrascale.vhd", "dummy.vhd", cwd=tmp_path)
    assert (result.returncode, result.stdout) == (1, "adc.%s\n" % fmt)
    assert result.stderr == ("vhdl2sch: ultrascale.vhd: adc.%s is not written: it would replace the one of series7.vhd, "
                             "which is different; draw this file from another folder\n" % fmt)
    assert fmt != "json" or (tmp_path / "adc.json").read_bytes() == document
    # The file of an earlier run is replaced.
    result = run("pyV2S.py", "--format", fmt, "ultrascale.vhd", cwd=tmp_path)
    assert (result.returncode, result.stdout, result.stderr) == (0, "adc.%s\n" % fmt, "")


# Two names that differ by their case are two files, but on a file system without case, as that of macOS.
def test_entities_whose_names_differ_by_their_case(tmp_path):
    (tmp_path / "a.vhd").write_text("entity Top is\n  port (a : in bit);\nend;\n")
    (tmp_path / "b.vhd").write_text("entity top is\n  port (a : in bit);\nend;\n")
    without_case = (tmp_path / "A.VHD").exists()
    result = run("pyV2S.py", "--format", "svg", "a.vhd", "b.vhd", cwd=tmp_path)
    assert (result.returncode, result.stdout) == ((1, "Top.svg\n") if without_case else (0, "Top.svg\ntop.svg\n"))


# An entity without ports, as a test bench, gives no file and no error; the files after it are drawn.
@pytest.mark.parametrize("fmt", ["pdf", "svg", "json"])
def test_entity_without_ports(tmp_path, fmt):
    (tmp_path / "tb_fifo.vhd").write_text(
        "entity tb_fifo is\nend tb_fifo;\narchitecture sim of tb_fifo is\nbegin\nend sim;\n")
    (tmp_path / "tb_g.vhd").write_text("entity \\tb g\\ is\n  generic (runner_cfg : string);\nend entity;\n")
    (tmp_path / "fifo.vhd").write_text("entity fifo is\n  port (clk : in std_logic);\nend fifo;\n")
    result = run("pyV2S.py", "--format", fmt, "tb_fifo.vhd", "tb_g.vhd", "fifo.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == "fifo.%s\n" % fmt
    assert result.stderr == ("vhdl2sch: tb_fifo.vhd: tb_fifo has no ports, so nothing is written\n"
                             "vhdl2sch: tb_g.vhd: \\tb g\\ has no ports, so nothing is written\n")
    assert sorted(path.name for path in tmp_path.iterdir()) == ["fifo.%s" % fmt, "fifo.vhd", "tb_fifo.vhd", "tb_g.vhd"]


# The types of the ports are read in the packages of the files given, and of the folders given with -L, as surf
# declares sl and slv in StdRtlPkg. Without them, a message names the packages that are not read.
def test_types_read_in_the_packages(tmp_path):
    (tmp_path / "base").mkdir()
    (tmp_path / "base" / "StdRtlPkg.vhd").write_text(
        "library ieee;\nuse ieee.std_logic_1164.all;\npackage StdRtlPkg is\n  subtype sl is std_logic;\n"
        "  subtype slv is std_logic_vector;\nend package StdRtlPkg;\n")
    (tmp_path / "UartTx.vhd").write_text(
        "library ieee;\nuse ieee.std_logic_1164.all;\nlibrary surf;\nuse surf.StdRtlPkg.all;\n"
        "entity UartTx is\n  port (clk : in sl; wrData : in slv(7 downto 0); tx : out sl);\nend entity UartTx;\n")

    def ports(*args):
        result = run("pyV2S.py", "--format", "json", *args, cwd=tmp_path)
        assert result.returncode == 0, result.stdout + result.stderr
        document = json.loads((tmp_path / "UartTx.json").read_text())
        return [port["width"] for port in document["ports"]], result.stderr

    assert ports("-L", "base", "UartTx.vhd") == ([1, 8, 1], "")
    assert ports("UartTx.vhd", "base/StdRtlPkg.vhd") == (
        [1, 8, 1], "vhdl2sch: base/StdRtlPkg.vhd: no entity, so nothing is written\n")
    widths, messages = ports("UartTx.vhd")
    assert widths == [None, None, None]
    assert messages.splitlines()[0] == ("vhdl2sch: UartTx.vhd: package StdRtlPkg is not read, so the types it may "
                                        "declare are drawn by their names: give its file, or its folder with -L")


def test_library_that_is_not_a_folder(tmp_path):
    (tmp_path / "e.vhd").write_text("entity e is\n  port (a : in std_logic);\nend e;\n")
    result = run("pyV2S.py", "-L", "nowhere", "e.vhd", cwd=tmp_path)
    assert result.returncode == 2
    assert result.stderr.splitlines()[-1] == "vhdl2sch: error: argument -L/--library: not a folder: nowhere"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["e.vhd"]


# The file of an extended identifier takes its plain name, where any character other than a letter, a digit or _
# becomes _: no backslash for a shell to read, no "/" to make a path. The JSON keeps the name as declared.
@pytest.mark.parametrize("entity, name", [("\\ent A\\", "ent_A"), ("\\a/b\\", "a_b"), ("\\it's\\", "it_s"),
                                          ("\\état\\", "état"), ("\\a\\\\b\\", "a_b"), ("\\\\\\\\", "_"),
                                          ("\\a  b\\", "a__b")])
def test_file_of_an_extended_identifier(tmp_path, entity, name):
    (tmp_path / "e.vhd").write_text("entity %s is\n  port (a : in bit);\nend entity;\n" % entity, encoding="utf-8")
    for fmt in ("svg", "json"):
        result = run("pyV2S.py", "--format", fmt, "e.vhd", cwd=tmp_path)
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout == "%s.%s\n" % (name, fmt)
    assert json.loads((tmp_path / (name + ".json")).read_text(encoding="utf-8"))["entity"] == entity
    assert sorted(path.name for path in tmp_path.iterdir()) == sorted(["e.vhd", name + ".svg", name + ".json"])


# The drawing shows the plain names: the backslashes around an extended identifier only allow a space or another
# character, and a doubled one inside stands for one.
def test_drawing_of_extended_identifiers(tmp_path, monkeypatch):
    from vhdl2sch import cli
    from vhdl2sch.decorator import pdfdrawer
    from vhdl2sch.tools import messages
    # main names the file in the messages: the other tests must not see it.
    monkeypatch.setattr(messages, "current_file", None)
    drawn, compiler = [], pdfdrawer.typst.Compiler

    def spy(*args, **kwargs):
        drawn.append(json.loads(kwargs["sys_inputs"]["entity"]))
        return compiler(*args, **kwargs)
    monkeypatch.setattr(pdfdrawer.typst, "Compiler", spy)
    # Two doubled backslashes in a name: plain applied twice would draw abc for a\b\c.
    (tmp_path / "e.vhd").write_text("entity \\ent A\\\\B\\\\C\\ is\n  port (\\my port\\ : in bit; \\a\\\\b\\\\c\\ : in bit;\n"
                                    "        q : out work.p.\\My\\\\T\\\\U\\);\nend entity;\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["vhdl2sch", "e.vhd"])
    with pytest.raises(SystemExit) as end:
        cli.main()
    assert end.value.code == 0
    assert [entity["name"] for entity in drawn] == ["ent A\\B\\C"]
    (group,) = drawn[0]["groups"]
    assert [(port["name"], port["label"]) for port in group["inputs"] + group["outputs"]] == [
        ("my port", None), ("a\\b\\c", None), ("q", "work.p.My\\T\\U")]
    assert (tmp_path / "ent_A_B_C.pdf").is_file()


GROUPS = """entity e is
  port (
    -- Control
    clk : in bit;
    rst : in bit;
    -- Write
    wr   : in bit;
    full : out bit;
    -- Read
    rd    : in bit;
    empty : out bit;
    dout  : out bit
  );
end;
"""


# The groups are drawn one under the other, with a space of 10 points between them. In a group, the first output is on
# the row of the first input. The text of the comments is not drawn.
def test_groups_are_drawn_one_under_the_other(tmp_path):
    (tmp_path / "e.vhd").write_text(GROUPS)
    result = run("pyV2S.py", "--format", "svg", "e.vhd", cwd=tmp_path)
    assert (result.returncode, result.stderr) == (0, "")
    svg = (tmp_path / "e.svg").read_text()
    wires = [(float(y), float(length) < 0) for y, length in
             re.findall(r'translate\([\d.]+ ([\d.]+)\)" d="M 0 0h (-?[\d.]+)"', svg)]
    top = min(wires)[0]
    # The rows, from the top: clk and rst; wr and full; rd and empty, dout.
    assert [y - top for y, left in wires if left] == [0, 18, 46, 74]
    assert [y - top for y, left in wires if not left] == [46, 74, 92]
    # One text for the name of the entity, and one for each port.
    assert svg.count('<g transform="matrix(1 0 0 -1 ') == 8


# With --no-groups, or when the comments part nothing on either side, the drawing is the one without the comments.
@pytest.mark.parametrize("options, text", [
    (["--no-groups"], GROUPS),
    ([], "entity e is\n  port (\n    -- Inputs\n    clk, rst, wr, rd : in bit;\n    -- Outputs\n"
         "    full, empty, dout : out bit\n  );\nend;\n"),
], ids=["--no-groups", "inputs and outputs"])
def test_ports_drawn_without_groups(tmp_path, options, text):
    (tmp_path / "plain").mkdir()
    (tmp_path / "e.vhd").write_text(text)
    (tmp_path / "plain" / "e.vhd").write_text(re.sub(" *--.*\n", "", text))
    for folder, arguments in (tmp_path, options), (tmp_path / "plain", []):
        result = run("pyV2S.py", "--format", "svg", *arguments, "e.vhd", cwd=folder)
        assert (result.returncode, result.stderr) == (0, "")
    assert (tmp_path / "e.svg").read_bytes() == (tmp_path / "plain" / "e.svg").read_bytes()


def size(svg):
    """Width and height of an SVG, in points."""
    return tuple(map(float, re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg.read_text()).groups()))


GENERICS = """entity generic_fifo is
  generic (WIDTH : positive := 8; N : natural);
  port (a : in bit; q : out bit);
end;
"""


# The generics are drawn above the box, a line of 12 points for each one, and 6 points under them. The box, the wires and
# the names are the ones drawn without them.
def test_generics_are_drawn_above_the_box(tmp_path):
    (tmp_path / "e.vhd").write_text(GENERICS)
    drawn = []
    for options in [], ["--no-generics"]:
        result = run("pyV2S.py", "--format", "svg", *options, "e.vhd", cwd=tmp_path)
        assert (result.returncode, result.stderr) == (0, "")
        svg = tmp_path / "generic_fifo.svg"
        drawn.append((size(svg), [(float(x), round(float(y), 3)) for x, y in re.findall(
            r'(?:translate\(|matrix\(1 0 0 -1 )(-?[\d.]+) (-?[\d.]+)\)', svg.read_text())]))
    ((width, height), above), ((plain_width, plain_height), plain) = drawn
    assert (width, height) == (plain_width, plain_height + 30)
    # The two generics come first, one under the other; then all the rest, 30 points lower.
    (x, first), (x_second, second) = above[:2]
    assert (first, x_second, second) == (16, x, 28)
    assert [(x, round(y - 30, 3)) for x, y in above[2:]] == plain


# With --no-generics, the drawing is the one of the entity without its generic clause.
def test_drawing_without_the_generics(tmp_path):
    (tmp_path / "plain").mkdir()
    (tmp_path / "e.vhd").write_text(GENERICS)
    (tmp_path / "plain" / "e.vhd").write_text(re.sub("  generic.*\n", "", GENERICS))
    for folder, arguments in (tmp_path, ["--no-generics"]), (tmp_path / "plain", []):
        result = run("pyV2S.py", "--format", "svg", *arguments, "e.vhd", cwd=folder)
        assert (result.returncode, result.stderr) == (0, "")
    assert (tmp_path / "generic_fifo.svg").read_bytes() == (tmp_path / "plain" / "generic_fifo.svg").read_bytes()


# A generic longer than the box and its wires widens the page, and the PNG has the height of that page.
def test_long_generic_widens_the_page(tmp_path):
    sizes = {}
    for length in 10, 60:
        (tmp_path / "e.vhd").write_text("entity e is\n  generic (S : string := \"%s\");\n  port (a : in bit);\nend;\n"
                                        % ("m" * length))
        assert run("pyV2S.py", "--format", "svg", "e.vhd", cwd=tmp_path).returncode == 0
        sizes[length] = width, height = size(tmp_path / "e.svg")
        assert run("pyV2S.py", "--format", "png", "-w", "1000", "e.vhd", cwd=tmp_path).returncode == 0
        assert abs(png_size(tmp_path / "e.png")[1] - 1000 * height / width) < 1
    assert sizes[60][0] > 60 * 6 and sizes[60][1] == sizes[10][1]


# The space between the groups is in the height that is checked before drawing.
def test_height_of_a_png_with_groups(tmp_path):
    (tmp_path / "e.vhd").write_text(GROUPS)
    for options in [], ["--no-groups"]:
        assert run("pyV2S.py", "--format", "svg", *options, "e.vhd", cwd=tmp_path).returncode == 0
        width, height = size(tmp_path / "e.svg")
        assert run("pyV2S.py", "--format", "png", "-w", "1000", *options, "e.vhd", cwd=tmp_path).returncode == 0
        assert abs(png_size(tmp_path / "e.png")[1] - 1000 * height / width) < 1


# Typst markup in the names (#, $, *, @, _) is drawn as text, not run.
def test_names_are_drawn_as_text(tmp_path):
    ports = "    #x : in std_logic;\n    a*b_ : in std_logic;\n    $c : out std_logic;\n    @d : out std_logic\n"
    (tmp_path / "odd.vhd").write_text("entity odd is\n  port (\n%s  );\nend odd;\n" % ports)
    result = run("pyV2S.py", "odd.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "odd.pdf").is_file(), result.stdout + result.stderr


# The PDF embeds the Jura shipped with vhdl2sch, whatever the fonts of the system.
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
