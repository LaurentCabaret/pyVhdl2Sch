vhdl2sch
========
vhdl2sch is a documentation generator. It reads the entities of a VHDL file (.vhd) and draws the schematic of each one as a PDF, SVG or PNG file.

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

`vhdl2sch fifo.vhd` draws this schematic in `fifo.pdf`. The width of a port comes from its type. A width set by a generic, or by a constant of a package, keeps its name, as `WIDTH`, or its expression, computed as far as it goes: `(2 * N)-1 downto 0` gives `2*N`; `natural range 0 to 255` gives 8 bits, and `natural range 0 to DEPTH`, whose bits depend on a name, is labelled with its type and its range, `natural 0 to DEPTH`: the values it takes, not a count of wires. `clk` is marked as a clock, from its name.

vhdl2sch is written in Python and draws with [Typst](https://typst.app), in the Jura font that it ships (`vhdl2sch/fonts`, under the SIL Open Font License 1.1). It is a rewrite of the first Vhdl2Sch, which was based on Qt and LaTeX. Until 0.4.0, it was named pyVhdl2Sch, its command pyV2S, and its JSON format `pyvhdl2sch-entity`.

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

    $ vhdl2sch --format svg adc_model.vhd
    vhdl2sch: adc_model.vhd: port vin: real is not synthesisable, so it is drawn as a dashed line labelled real
    vhdl2sch: adc_model.vhd: port status: the width of adc_status_t is not known, so it is labelled adc_status_t
    adc_model.svg

<img src="https://laurentcabaret.github.io/pyVhdl2Sch/images/adc_model.svg" width="450" alt="The schematic of the entity adc_model">

A port of type `real`, `time` or `delay_length` is drawn as a dashed line. A port of a type declared in a package that vhdl2sch does not read, as `adc_status_t`, is labelled with the name of its type. A type drawn by its name is written as the code writes it, capitals included: `REAL`, `Natural 0 to DEPTH`. An inout is drawn on the right, under the outputs, with a head at each end of its wire: it drives and reads.

Groups of ports
---------------
```vhdl
entity fifo_groups is
  generic (
    WIDTH : positive := 8
  );
  port (
    -- Control
    clk   : in  std_logic;
    rst   : in  std_logic;
    -- Write interface
    wr_en : in  std_logic;
    din   : in  std_logic_vector(WIDTH-1 downto 0);
    full  : out std_logic;
    -- Read interface
    rd_en : in  std_logic;
    dout  : out std_logic_vector(WIDTH-1 downto 0);
    empty : out std_logic
  );
end fifo_groups;
```

<img src="https://laurentcabaret.github.io/pyVhdl2Sch/images/fifo_groups.svg" width="350" alt="The schematic of the entity fifo_groups, its ports in three groups">

`vhdl2sch fifo_groups.vhd` draws three groups of ports, one under the other, with a space between them. The inputs of a group face its outputs. Two rules make the groups:

  1. A comment `--` alone on its line begins a group, which goes on to the next one. Its text does not matter, and it is not drawn: a line of dashes or a port commented out begins a group too. A comment after some code, on the same line, begins none, and neither does an empty line.
  2. When the comments only part the inputs from the outputs, as `-- inputs` and `-- outputs`, the ports are drawn without groups: the two sides of the box tell it already.

To draw the ports without groups, whatever the comments, use `--no-groups`:

    vhdl2sch --no-groups fifo_groups.vhd

<img src="https://laurentcabaret.github.io/pyVhdl2Sch/images/fifo_groups-no-groups.svg" width="350" alt="The schematic of the entity fifo_groups, its ports without groups">

All the inputs are then together on the left, and all the outputs on the right, for every entity of the command. To remove one group only, move its comment to the end of the line of a port.

Colors
------
    vhdl2sch --format svg --foreground-color '#1f4e79' --background-color '#eef4fb' fifo.vhd

<img src="https://laurentcabaret.github.io/pyVhdl2Sch/images/fifo-colors.svg" width="350" alt="The schematic of the entity fifo, dark blue on light blue">

JSON
----
`vhdl2sch --format json fifo.vhd` writes the entity and its ports in `fifo.json`, without the drawing. Two of its nine ports:

```
{
  "format": "vhdl2sch-entity",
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
The CI tests vhdl2sch on Ubuntu 24.04 and 26.04, and on macOS 15 and 26 on Apple Silicon. Other systems, Windows and Intel Macs among them, are not tested.

vhdl2sch needs Python 3.11 or later. pip installs what it needs with it: Typst and colour.

To use vhdl2sch from any folder, install it with pipx (on Debian or Ubuntu: `sudo apt install pipx`; on macOS: `brew install pipx`):

    pipx install vhdl2sch
    pipx ensurepath

Then open a new terminal.

To work in the repository, clone it and use a virtual environment (on Debian or Ubuntu: `sudo apt install python3-venv`):

    git clone https://github.com/LaurentCabaret/pyVhdl2Sch.git
    cd pyVhdl2Sch
    python3 -m venv .venv
    . .venv/bin/activate
    python3 -m pip install -e . pytest

How to use
==========
Once installed with pipx, from any folder:

    vhdl2sch myVhdlfile.vhd

or, from the repository, in the virtual environment:

    ./pyV2S.py myVhdlfile.vhd

Where vhdl2sch is installed with pip, `python3 -m vhdl2sch myVhdlfile.vhd` runs it too.

vhdl2sch reads the entities of each file it is given and writes the schematic of each one in the current folder, named after the entity: `myEntity.pdf` by default. An extended identifier is drawn without the backslashes around it, and a doubled one inside stands for one. The name of the file is the one drawn, where any character other than a letter, a digit or `_` becomes `_`: `\Fifo Top\` is drawn as `Fifo Top` in `Fifo_Top.pdf`. The VHDL files can be in UTF-8, in UTF-16 or in ISO 8859-1. A file without an entity, as a package, is skipped with a message; its packages are still read for the types they declare. An entity without ports, as a test bench, is skipped with a message too. When several files declare an entity of the same name, as one for each family of FPGA, the first schematic is kept: one that is different is not written, and vhdl2sch says so and ends with the status 1.

The standard output gets the names of the files written, one per line, and nothing else. A name comes from the entity, not from the VHDL file, so a script reads it there: `vhdl2sch *.vhd | xargs -I{} cp {} doc/images/`. The errors and the warnings, as a port of unknown width or a file not found, go to the standard error, as `vhdl2sch: myVhdlfile.vhd: message`, with the name of the entity when the file has several, and so do the ports listed by `-v`: `vhdl2sch *.vhd > list` keeps them on the screen.

vhdl2sch knows the width of the usual types, such as `std_logic`, `bit`, `boolean`, their vectors, `signed`, `unsigned`, `sfixed`, `ufixed`, `integer`, `natural` and `positive`.

A type declared in a package of the project is drawn as its declaration says, when vhdl2sch reads that package: give its file with the others, or its folder with `-L`. With the surf library, `vhdl2sch -L surf UartWrapper.vhd` draws `sl`, which surf declares as a subtype of `std_logic`, as one wire, and `slv(7 downto 0)` as a bus of 8. Only the packages that the entity uses, in its `use` clauses, count, as in VHDL. vhdl2sch follows the subtypes, the arrays with one index of one-wire elements and the integer ranges. The width of a vector set by a constant of a package keeps its name, as `N` in `N-1 downto 0`, even when vhdl2sch reads the package. A record, an enumeration or an array of vectors keeps the name of its type, and vhdl2sch says so; when the entity uses a package that is not read, it says that too.

The PDF has a very narrow bounding box, so you can include it in a LaTeX document, for example.

Options
-------
  * `-h`, `--help` : show the usage
  * `--version` : show the version, its copyright and its licence
  * `-v`, `--verbose` : list the ports read, on the standard error
  * `-L FOLDER`, `--library FOLDER` : read the packages of the VHDL files of FOLDER and of its subfolders, for the types of the ports. It can be given more than once. When two packages have the same name, the first one read is kept: those of the files given, then those of the folders, in the order of their names.
  * `--format FORMAT` : output format
    * `pdf` (default)
    * `png`
    * `svg`
    * `json` : the entity and its ports, without the drawing. Its format is version 0.0, which will change.
  * `--no-groups` : draw all the ports together, without the groups that the comments between them make (see [Groups of ports](#groups-of-ports))
  * `-w WIDTH`, `--width WIDTH` : width of the png file, from 1 to 10000 pixels (default 500). A PNG taller than 10000 pixels is refused: use a smaller width.
  * `--foreground-color COLOR` : contour color, black by default (colors as in https://github.com/vaab/colour)
    * example `red`, `'#caf'` or `'#cafe42'`. Quote a color that starts with `#`: the shell reads `#` as the start of a comment.
  * `--background-color COLOR` : background color, white by default

The options changed in v0.4.0: `-fgred` is now `--foreground-color red`, `-bgblue` is `--background-color blue` and `-ftpng` is `--format png`. Given the old form, vhdl2sch stops and gives the new one.

An option takes its value as the next argument or after `=`: `--format png` or `--format=png`, `-w 1000` or `-w1000`. Options and files can come in any order; `--` ends the options, for a file whose name starts with `-`.

Example:

    vhdl2sch -v --format png -w 1000 --foreground-color red --background-color blue myVhdlfile.vhd

Tests
=====
In the virtual environment above, from the root of the repository:

    make test
