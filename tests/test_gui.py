import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_gui_reads_an_entity_closed_by_end_alone(tmp_path, monkeypatch):
    pytest.importorskip("PyQt5")
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    # test.py loads gui.ui from the current directory, and the GUI writes its test bench there.
    monkeypatch.chdir(ROOT)
    spec = importlib.util.spec_from_file_location("gui", ROOT / "test.py")
    gui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gui)
    monkeypatch.chdir(tmp_path)
    window = gui.PyVHDL_TOOLS()
    window.ui.textEdit_Input.setPlainText("entity e is\n  port (a : in std_logic);\nend;\n")
    window.Analyse_vhdl_code()
    assert "a : IN STD_LOGIC" in window.ui.textEdit_TB.toPlainText()
