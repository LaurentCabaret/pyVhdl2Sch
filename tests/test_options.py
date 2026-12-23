from pathlib import Path

import pytest

from vhdl2sch import __version__
from vhdl2sch.tools.options import Options


def analyse(*args):
    options = Options()
    options.analyse_args(["pyV2S.py"] + list(args))
    return options


def test_file_only_keeps_defaults():
    options = analyse("demo.vhd")
    assert options.files == ["demo.vhd"]
    assert (options.verbose, options.format, options.width, options.color) == (False, "pdf", 500, "black")
    assert options.groups
    assert options.generics


def test_usage_example():
    options = analyse("-v", "--format", "png", "-w", "1000", "--foreground-color", "red",
                      "--background-color", "blue", "testfile.vhd")
    assert options.files == ["testfile.vhd"]
    assert (options.verbose, options.format, options.width) == (True, "png", 1000)
    assert (options.color, options.background_color) == ("red", "blue")


def test_long_options_take_their_value_after_equals():
    options = analyse("--verbose", "--format=svg", "--width=800", "--foreground-color=#caf",
                      "--background-color=#123456", "demo.vhd")
    assert (options.verbose, options.format, options.width) == (True, "svg", 800)
    assert (options.color, options.background_color) == ("#caf", "#123456")


def test_no_groups():
    options = analyse("--no-groups", "demo.vhd")
    assert (options.groups, options.generics) == (False, True)


def test_no_generics():
    options = analyse("--no-generics", "demo.vhd")
    assert (options.groups, options.generics) == (True, False)


def test_short_options_can_be_grouped():
    options = analyse("-vw1000", "demo.vhd")
    assert (options.verbose, options.width) == (True, 1000)


def test_options_can_follow_the_files():
    options = analyse("a.vhd", "--format", "svg", "b.vhd")
    assert (options.files, options.format) == (["a.vhd", "b.vhd"], "svg")


# After "--", even "-h" and "-v" are files.
@pytest.mark.parametrize("args, files", [
    (["--", "-odd.vhd", "-h", "-v"], ["-odd.vhd", "-h", "-v"]),
    (["a.vhd", "--", "-b.vhd", "-v"], ["a.vhd", "-b.vhd", "-v"]),
])
def test_double_dash_ends_the_options(args, files):
    options = analyse(*args)
    assert (options.files, options.verbose) == (files, False)


# Names that contain an option prefix: "-v" in top-v2.vhd, "-w" in my-work/a.vhd.
@pytest.mark.parametrize("path", ["a-b/demo.vhd", "uart-rx.vhd", "top-v2.vhd", "my-work/a.vhd"])
def test_dash_inside_a_file_name(path):
    options = analyse(path)
    assert options.files == [path]
    assert options.verbose is False


@pytest.mark.parametrize("arg", ["-x", "--fgred", "--width800"])
def test_unknown_option_is_a_usage_error(capsys, arg):
    with pytest.raises(SystemExit) as error:
        analyse(arg, "demo.vhd")
    assert error.value.code == 2
    assert "vhdl2sch: error: unrecognized arguments: %s" % arg in capsys.readouterr().err


def test_syntax_before_v0_4_0_gives_the_new_one(capsys):
    with pytest.raises(SystemExit) as error:
        analyse("-v", "-fgred", "-bg#eef4fb", "-ftpng", "-w1000", "-fg", "-fg=red", "-ftjpg", "demo.vhd")
    assert error.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("usage: vhdl2sch")
    assert err.splitlines()[-6:] == [
        "vhdl2sch: error: -fgred is the syntax before v0.4.0, use --foreground-color=red",
        "vhdl2sch: error: -bg#eef4fb is the syntax before v0.4.0, use --background-color=#eef4fb",
        "vhdl2sch: error: -ftpng is the syntax before v0.4.0, use --format=png",
        "vhdl2sch: error: -fg is the syntax before v0.4.0, use --foreground-color COLOR",
        "vhdl2sch: error: -fg=red is the syntax before v0.4.0, use --foreground-color=red",
        "vhdl2sch: error: -ftjpg is the syntax before v0.4.0, use --format FORMAT",
    ]


def test_file_after_double_dash_is_not_an_old_option():
    assert analyse("--", "-fgate.vhd").files == ["-fgate.vhd"]


# Help wins over the other arguments, valid or not.
@pytest.mark.parametrize("args", [["-h"], ["--help"], ["--format", "jpg", "--help", "demo.vhd"]])
def test_help_exits_with_0(capsys, args):
    with pytest.raises(SystemExit) as error:
        analyse(*args)
    assert error.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: vhdl2sch")
    assert "error" not in out
    assert out.splitlines()[-2:] == ["Report bugs to: <https://github.com/LaurentCabaret/pyVhdl2Sch/issues>",
                                     "vhdl2sch home page: <https://laurentcabaret.github.io/pyVhdl2Sch/>"]


# The option is last: before a file, it would take the file as its value.
@pytest.mark.parametrize("args, message", [
    (["--format"], "argument --format: expected one argument"),
    (["--foreground-color"], "argument --foreground-color: expected one argument"),
    (["--background-color"], "argument --background-color: expected one argument"),
    (["-w"], "argument -w/--width: expected one argument"),
    (["--foreground-color="], "argument --foreground-color: empty color"),
    (["--background-color", ""], "argument --background-color: empty color"),
    (["--format", "jpg"], "argument --format: unknown format: jpg (choose from pdf, svg, png, json)"),
    (["--format", "ps"], "unknown format: ps"),
    (["-wabc"], "argument -w/--width: invalid width: abc (from 1 to 10000)"),
    (["-w0"], "invalid width: 0"),
    (["-w-5"], "invalid width: -5"),
    (["-w", "-5"], "invalid width: -5"),
    (["-w1.5"], "invalid width: 1.5"),
    (["-w10001"], "invalid width: 10001"),
    pytest.param(["-w" + "1" * 5000], "invalid width: 111", id="width of 5000 digits"),
])
def test_invalid_value_is_a_usage_error(capsys, args, message):
    with pytest.raises(SystemExit) as error:
        analyse("demo.vhd", *args)
    assert error.value.code == 2
    assert message in capsys.readouterr().err


# Version wins over the other arguments, valid or not.
@pytest.mark.parametrize("args", [["--version"], ["--format", "jpg", "--version", "demo.vhd"]])
def test_version_exits_with_0(capsys, args):
    with pytest.raises(SystemExit) as error:
        analyse(*args)
    assert error.value.code == 0
    licence = (Path(__file__).parent.parent / "LICENCE").read_text().splitlines()[0]
    assert capsys.readouterr().out.splitlines() == [
        "vhdl2sch %s" % __version__, licence,
        "License BSD-2-Clause: <https://opensource.org/license/bsd-2-clause>"]


def test_version_after_double_dash_is_a_file():
    assert analyse("--", "--version").files == ["--version"]


@pytest.mark.parametrize("arg, width", [
    ("-w1", 1), ("-w10000", 10000), pytest.param("-w" + "0" * 5000 + "1", 1, id="1 after 5000 zeros"),
    pytest.param("-w\u0660\u0660\u0660\u0661\u0660\u0660", 100, id="000100 in Arabic-Indic digits")])
def test_width_limits(arg, width):
    assert analyse(arg, "demo.vhd").width == width


def test_format_case_is_ignored():
    assert analyse("--format", "SVG", "demo.vhd").format == "SVG"
