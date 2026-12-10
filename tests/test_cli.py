import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "datas" / "test_files" / "demo.vhd"


def run(script, *args, cwd):
    """Run the script file itself, as the README does; it writes its output in cwd."""
    return subprocess.run([str(ROOT / script)] + list(args), cwd=cwd, capture_output=True, text=True)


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
