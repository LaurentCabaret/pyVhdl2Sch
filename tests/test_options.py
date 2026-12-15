import pytest

from pyvhdl2sch.tools.options import Options


def analyse(*args):
    options = Options()
    options.analyse_args(["pyV2S.py"] + list(args))
    return options


def test_file_only_keeps_defaults():
    options = analyse("demo.vhd")
    assert options.files == ["demo.vhd"]
    assert (options.verbose, options.format, options.width, options.color) == (False, "pdf", 500, "black")


def test_usage_example():
    options = analyse("-v", "-ftpng", "-w1000", "-fgred", "-bgblue", "testfile.vhd")
    assert options.files == ["testfile.vhd"]
    assert (options.verbose, options.format, options.width) == (True, "png", 1000)
    assert (options.color, options.background_color) == ("red", "blue")


# Names that contain an option prefix: "-v" in top-v2.vhd, "-w" in my-work/a.vhd.
@pytest.mark.parametrize("path", ["a-b/demo.vhd", "uart-rx.vhd", "top-v2.vhd", "my-work/a.vhd"])
def test_dash_inside_a_file_name(path):
    options = analyse(path)
    assert options.files == [path]
    assert options.verbose is False


# Colors that start with "f" or "g", or end with "f"; red and #123456 are the help examples.
@pytest.mark.parametrize("arg, color", [
    ("-fgred", "red"),
    ("-fg#123456", "#123456"),
    ("-fg#caf", "#caf"),
    ("-fggreen", "green"),
    ("-fgfuchsia", "fuchsia"),
])
def test_fg_color(arg, color):
    assert analyse(arg, "demo.vhd").color == color


# Except -x, each argument contains an option but does not start with it.
@pytest.mark.parametrize("arg", ["-x", "-verbose", "--fgred", "--bgblue", "--ftsvg", "--width=800"])
def test_unknown_option_is_a_usage_error(capsys, arg):
    with pytest.raises(SystemExit) as error:
        analyse(arg, "demo.vhd")
    assert error.value.code == 2
    assert "Unknown option: %s" % arg in capsys.readouterr().out


# Help wins over the other arguments, valid or not.
@pytest.mark.parametrize("args", [["-h"], ["--help"], ["-ftjpg", "--help", "demo.vhd"]])
def test_help_exits_with_0(capsys, args):
    with pytest.raises(SystemExit) as error:
        analyse(*args)
    assert error.value.code == 0
    out = capsys.readouterr().out
    assert "Usage" in out
    assert "Unknown" not in out


@pytest.mark.parametrize("arg, message", [
    ("-fg", "Missing value: -fg"),
    ("-bg", "Missing value: -bg"),
    ("-ft", "Missing value: -ft"),
    ("-w", "Missing value: -w"),
    ("-ftjpg", "Unknown format: -ftjpg"),
    ("-ftps", "Unknown format: -ftps"),
    ("-wabc", "Invalid width: -wabc"),
    ("-w0", "Invalid width: -w0"),
    ("-w-5", "Invalid width: -w-5"),
    ("-w1.5", "Invalid width: -w1.5"),
    ("-w10001", "Invalid width: -w10001"),
    pytest.param("-w" + "1" * 5000, "Invalid width: -w111", id="width of 5000 digits"),
])
def test_invalid_value_is_a_usage_error(capsys, arg, message):
    with pytest.raises(SystemExit) as error:
        analyse(arg, "demo.vhd")
    assert error.value.code == 2
    assert message in capsys.readouterr().out


@pytest.mark.parametrize("arg, width", [
    ("-w1", 1), ("-w10000", 10000), pytest.param("-w" + "0" * 5000 + "1", 1, id="1 after 5000 zeros"),
    pytest.param("-w\u0660\u0660\u0660\u0661\u0660\u0660", 100, id="000100 in Arabic-Indic digits")])
def test_width_limits(arg, width):
    assert analyse(arg, "demo.vhd").width == width


def test_format_case_is_ignored():
    assert analyse("-ftSVG", "demo.vhd").format == "SVG"
