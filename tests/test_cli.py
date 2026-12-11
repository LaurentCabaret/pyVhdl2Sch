import re
import shutil
import struct
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "pyvhdl2sch" / "demo.vhd"


def run(script, *args, cwd):
    """Run the script file itself, as the README does; it writes its output in cwd."""
    return subprocess.run([str(ROOT / script)] + list(args), cwd=cwd, capture_output=True, text=True)


def stroke_colors(svg):
    """Distinct stroke colors as (r, g, b) in 0..255.

    Cairo writes them in percent, with float noise: rgb(0%, 50.196078%, 0.000000000000016719%).
    """
    colors = set()
    for value in re.findall(r'stroke="rgb\(([^)]*)\)"', svg.read_text()):
        colors.add(tuple(round(float(part.rstrip("%")) * 255 / 100) for part in value.split(",")))
    return colors


def png_size(png):
    """Width and height of a PNG file: bytes 16 to 24, as big-endian integers."""
    return struct.unpack(">II", png.read_bytes()[16:24])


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


def test_testbench_of_a_dashed_file_name(tmp_path):
    shutil.copy(DEMO, tmp_path / "uart-rx.vhd")
    result = run("pyV2TB.py", "uart-rx.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "tb_InputGate.vhd").is_file(), result.stdout + result.stderr


def test_demo_from_any_folder(tmp_path):
    result = run("pyV2S.py", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "InputGate.pdf").is_file(), result.stdout + result.stderr


# CSS green is #008000, and #caf is #ccaaff.
@pytest.mark.parametrize("arg, rgb", [
    ("-fggreen", (0, 128, 0)),
    ("-fg#caf", (204, 170, 255)),
    ("-fgred", (255, 0, 0)),
])
def test_svg_drawn_in_the_fg_color(tmp_path, arg, rgb):
    result = run("pyV2S.py", "-ftsvg", arg, str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert stroke_colors(tmp_path / "InputGate.svg") == {rgb}


# colour raises ValueError for an unknown name and AttributeError for a malformed hex code.
@pytest.mark.parametrize("arg, warning", [
    ("-fgpasunecouleur", "Unknown foreground color 'pasunecouleur': revert to black"),
    ("-fg#12345", "Unknown foreground color '#12345': revert to black"),
    ("-bgpasunecouleur", "Unknown background color 'pasunecouleur': revert to white"),
])
def test_unknown_color_is_reported(tmp_path, arg, warning):
    result = run("pyV2S.py", arg, str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert warning in result.stdout


@pytest.mark.parametrize("script", ["pyV2S.py", "pyV2TB.py"])
def test_no_file_is_a_usage_error(tmp_path, script):
    result = run(script, "-v", cwd=tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    assert result.stdout.startswith("No vhdl file given\n")
    assert "Usage" in result.stdout


@pytest.mark.parametrize("script", ["pyV2S.py", "pyV2TB.py"])
@pytest.mark.parametrize("path", ["absent.vhd", "rtl"])
def test_unreadable_file_is_reported(tmp_path, script, path):
    (tmp_path / "rtl").mkdir()
    result = run(script, path, cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "'%s'" % path in result.stdout
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("script, output", [("pyV2S.py", "InputGate.pdf"), ("pyV2TB.py", "tb_InputGate.vhd")])
def test_files_after_an_unreadable_one_are_processed(tmp_path, script, output):
    result = run(script, "absent.vhd", str(DEMO), cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert (tmp_path / output).is_file(), result.stdout + result.stderr


def test_png_taller_than_10000_pixels(tmp_path):
    write_tall_entity(tmp_path)
    result = run("pyV2S.py", "-ftpng", "-w600", "tall.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    width, height = png_size(tmp_path / "tall.png")
    assert width == 600 and height > 10000


def test_png_has_the_requested_width(tmp_path):
    result = run("pyV2S.py", "-ftpng", "-w10", str(DEMO), cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert png_size(tmp_path / "InputGate.png") == (10, 5)


def test_png_of_a_wide_entity_is_at_least_1_pixel_tall(tmp_path):
    name = "an_entity_with_a_long_name_and_one_port"
    (tmp_path / "wide.vhd").write_text("entity %s is\n  port (\n    x : in std_logic\n  );\nend %s;\n" % (name, name))
    result = run("pyV2S.py", "-ftpng", "-w3", "wide.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert png_size(tmp_path / (name + ".png")) == (3, 1)


# At -w3000, tall.vhd would be more than 32767 pixels tall.
def test_too_tall_png_is_reported(tmp_path):
    write_tall_entity(tmp_path)
    result = run("pyV2S.py", "-ftpng", "-w3000", "tall.vhd", str(DEMO), cwd=tmp_path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "tall.png would be" in result.stdout
    assert "Traceback" not in result.stderr
    assert not (tmp_path / "tall.png").exists()
    assert (tmp_path / "InputGate.png").is_file(), result.stdout + result.stderr


# The page of tall.vhd, written as a PNG, is longer than its PDF and its PS.
@pytest.mark.parametrize("fmt", ["pdf", "ps"])
def test_pdf_and_ps_end_with_eof(tmp_path, fmt):
    write_tall_entity(tmp_path)
    result = run("pyV2S.py", "-ft" + fmt, "tall.vhd", cwd=tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / ("tall." + fmt)).read_bytes().rstrip().endswith(b"%%EOF")
