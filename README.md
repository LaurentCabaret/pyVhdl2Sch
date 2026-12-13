pyVhdl2Sch
==========
pyVhdl2Sch is a documentation generator. It reads the entity of a VHDL file (.vhd) and draws its schematic as a PDF, SVG, PS or PNG file.

pyVhdl2Sch is written in Python and draws with Cairo. It is a rewrite of Vhdl2Sch, which was based on Qt and LaTeX.

Install
=======
The CI tests pyVhdl2Sch on Ubuntu. Other systems, Windows and macOS among them, are not tested.

On Debian or Ubuntu:

    git clone https://github.com/LaurentCabaret/pyVhdl2Sch.git
    cd pyVhdl2Sch
    sh reqs/linux.sh

`reqs/linux.sh` installs cairocffi, colour, the Jura font used by the schematics, and PyQt5 for the GUI.

To use pyV2S and pyV2TB from any folder, install them with pipx (`sudo apt install pipx`):

    pipx install .
    pipx ensurepath

Then open a new terminal.

How to use
==========
From the repository:

    ./pyV2S.py myVhdlfile.vhd

or, once installed with pipx, from any folder:

    pyV2S myVhdlfile.vhd

pyV2S reads the entity of each file it is given and writes its schematic in the current folder, named after the entity: `myEntity.pdf` by default. Without any argument, pyV2S draws a demo entity.

The PDF has a very narrow bounding box, so you can include it in a LaTeX document, for example.

Options
-------
  * `-h` or `--help` : show the usage
  * `-v` : verbose mode
  * `-fg<color>` : contour color, black by default (colors as in https://github.com/vaab/colour)
    * example `-fgred`, `-fg#caf` or `-fg#cafe42`
  * `-bg<color>` : background color, white by default
  * `-ft<format>` : output format
    * `-ftpdf` : pdf (default)
    * `-ftpng` : png
    * `-ftsvg` : svg
    * `-ftps` : ps
  * `-w<width>` : width of the png file, from 1 to 32767 pixels (default 500)
    * example `-w1000`

Example:

    ./pyV2S.py -v -ftpng -w1000 -fgred -bgblue myVhdlfile.vhd

Test bench
----------
pyV2TB writes a test bench for the entity of each file, named `tb_myEntity.vhd`, in the current folder:

    ./pyV2TB.py myVhdlfile.vhd

GUI
---
The GUI takes VHDL code, pasted or loaded from a file, and shows its test bench and its schematic. It also writes them in the current folder. pipx does not install it. From the root of the repository:

    make gui

Tests
=====
The tests need pytest (`sudo apt install python3-pytest`). From the root of the repository:

    make test
