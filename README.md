pyVhdl2Sch
==========
pyVhdl2Sch is a documentation generator. It reads the entity of a VHDL file (.vhd) and draws its schematic as a PDF, SVG or PNG file.

```vhdl
entity fifo is
  generic (
    WIDTH : positive := 8;
    DEPTH : positive := 16
  );
  port (
    clk, rst    : in  std_logic;
    wr_en       : in  std_logic;
    din         : in  std_logic_vector(WIDTH-1 downto 0);
    rd_en       : in  std_logic;
    dout        : out std_logic_vector(WIDTH-1 downto 0);
    level       : out natural range 0 to 255;
    full, empty : out std_logic
  );
end fifo;
```

<img src="https://laurentcabaret.github.io/pyVhdl2Sch/images/fifo.svg" width="350" alt="The schematic of the entity fifo">

`pyV2S fifo.vhd` draws this schematic in `fifo.pdf`. The width of a port comes from its type. A width set by a generic keeps its name, as `WIDTH`, and `natural range 0 to 255` gives 8 bits. `clk` is marked as a clock, from its name.

pyVhdl2Sch is written in Python and draws with [Typst](https://typst.app), in the Jura font that it ships (`pyvhdl2sch/fonts`, under the SIL Open Font License 1.1). It is a rewrite of Vhdl2Sch, which was based on Qt and LaTeX.

Examples
========

Simulation types, package types and inouts
------------------------------------------
```vhdl
entity adc_model is
  generic (
    BITS : positive := 12
  );
  port (
    vin    : in    real;
    clk    : in    std_logic;
    start  : in    std_logic;
    code   : out   unsigned(BITS-1 downto 0);
    busy   : out   std_logic;
    status : out   adc_status_t;
    scl    : in    std_logic;
    sda    : inout std_logic
  );
end adc_model;
```

    $ pyV2S -ftsvg adc_model.vhd
    Port vin: real is not synthesisable, so it is drawn as a dashed line labelled real
    Port status: the width of adc_status_t is not known, so it is labelled adc_status_t
    The schematic was generated and named : adc_model.svg

<img src="https://laurentcabaret.github.io/pyVhdl2Sch/images/adc_model.svg" width="450" alt="The schematic of the entity adc_model">

A port of type `real`, `time` or `delay_length` is drawn as a dashed line. A port of a type declared in a package of the project, as `adc_status_t`, is labelled with the name of its type. The inouts are drawn on the left, under the inputs.

Colors
------
    pyV2S -ftsvg -fg#1f4e79 -bg#eef4fb fifo.vhd

<img src="https://laurentcabaret.github.io/pyVhdl2Sch/images/fifo-colors.svg" width="350" alt="The schematic of the entity fifo, dark blue on light blue">

JSON
----
`pyV2S -ftjson fifo.vhd` writes the entity and its ports in `fifo.json`, without the drawing. Two of its nine ports:

```
{
  "format": "pyvhdl2sch-entity",
  "version": "0.0",
  "entity": "fifo",
  "ports": [
    ...
    {
      "name": "din",
      "mode": "in",
      "type": "std_logic_vector",
      "constraint": "WIDTH-1 downto 0",
      "element_constraints": [],
      "width": "WIDTH"
    },
    ...
    {
      "name": "level",
      "mode": "out",
      "type": "natural",
      "constraint": "range 0 to 255",
      "element_constraints": [],
      "width": 8
    },
    ...
  ]
}
```

LaTeX
-----
The page of the PDF is the size of the drawing, so it goes in a LaTeX document as it is:

```latex
\documentclass{article}
\usepackage{graphicx}
\begin{document}
\includegraphics{fifo.pdf}
\end{document}
```

Install
=======
The CI tests pyVhdl2Sch on Ubuntu 24.04 and 26.04, and on macOS 15 and 26 on Apple Silicon. Other systems, Windows and Intel Macs among them, are not tested.

pyVhdl2Sch needs Python 3.11 or later. pip installs what it needs with it: Typst and colour.

To use pyV2S from any folder, install it with pipx (on Debian or Ubuntu: `sudo apt install pipx`; on macOS: `brew install pipx`):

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

pyV2S knows the width of the usual types, such as `std_logic`, `bit`, `boolean`, their vectors, `signed`, `unsigned`, `sfixed`, `ufixed`, `integer`, `natural` and `positive`. A port of another type, such as a type declared in a package of the project, is labelled with the name of its type, and pyV2S says so.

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
    * `-ftjson` : json, the entity and its ports, without the drawing. Its format is version 0.0, which will change.
  * `-w<width>` : width of the png file, from 1 to 10000 pixels (default 500). A PNG taller than 10000 pixels is refused: use a smaller width.
    * example `-w1000`

Example:

    ./pyV2S.py -v -ftpng -w1000 -fgred -bgblue myVhdlfile.vhd

Tests
=====
In the virtual environment above, from the root of the repository:

    make test
