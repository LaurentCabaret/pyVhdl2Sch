pyVhdl2Sch
==========
pyVhdl2Sch is a documentation generator. It reads the entity of a VHDL file (.vhd) and draws its schematic as a PDF, SVG or PNG file.

pyVhdl2Sch is written in Python and draws with [Typst](https://typst.app), in the Jura font that it ships (`pyvhdl2sch/fonts`, under the SIL Open Font License 1.1). It is a rewrite of Vhdl2Sch, which was based on Qt and LaTeX.

Install
=======
The CI tests pyVhdl2Sch on Ubuntu 24.04 and 26.04, and on macOS 15 and 26 on Apple Silicon. Other systems, Windows and Intel Macs among them, are not tested.

pyVhdl2Sch needs Python 3.11 or later. pip installs what it needs with it: Typst and colour.

To use pyV2S and pyV2TB from any folder, install them with pipx (on Debian or Ubuntu: `sudo apt install pipx`; on macOS: `brew install pipx`):

    git clone https://github.com/LaurentCabaret/pyVhdl2Sch.git
    cd pyVhdl2Sch
    pipx install .
    pipx ensurepath

Then open a new terminal.

To work in the repository, use a virtual environment (on Debian or Ubuntu: `sudo apt install python3-venv`):

    python3 -m venv .venv
    . .venv/bin/activate
    python3 -m pip install -e . pytest

How to use
==========
From the repository, in the virtual environment:

    ./pyV2S.py myVhdlfile.vhd

or, once installed with pipx, from any folder:

    pyV2S myVhdlfile.vhd

pyV2S reads the entity of each file it is given and writes its schematic in the current folder, named after the entity: `myEntity.pdf` by default. A file without an entity, as a package, is skipped with a message. Without any argument, pyV2S draws a demo entity.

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
    * `-ftjson` : json, the entity and its ports, without the drawing
  * `-w<width>` : width of the png file, from 1 to 10000 pixels (default 500). A PNG taller than 10000 pixels is refused: use a smaller width.
    * example `-w1000`

Example:

    ./pyV2S.py -v -ftpng -w1000 -fgred -bgblue myVhdlfile.vhd

Test bench
----------
pyV2TB is deprecated and will be removed in version 0.3.0.

pyV2TB writes a test bench for the entity of each file, named `tb_myEntity.vhd`, in the current folder:

    ./pyV2TB.py myVhdlfile.vhd

Tests
=====
In the virtual environment above, from the root of the repository:

    make test
