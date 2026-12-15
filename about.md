---
layout: page
title: About
permalink: /about/
---

pyVhdl2Sch reads the entity of a VHDL file (.vhd) and draws its schematic as a PDF, SVG or PNG file. It can also write the entity and its ports as JSON.

It is written in Python and draws with [Typst](https://typst.app), in the Jura font that it ships.

{% highlight vhdl %}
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
{% endhighlight %}
![fifo]({{ site.baseurl }}/images/fifo.png)

How to use
==========

Easy way: produce a black and white PDF
{% highlight bash %}
pyV2S fifo.vhd
{% endhighlight %}

Custom way: produce a red on blue PNG, 1000 pixels wide, and say what is done (-v)
{% highlight bash %}
pyV2S -v -ftpng -w1000 -fgred -bgblue fifo.vhd
{% endhighlight %}

pyV2S writes the schematic in the current folder, named after the entity. The PDF has a very narrow bounding box, so you can include it in a LaTeX document, for example.

Full usage
==========
  * `-h` or `--help` : show the usage
  * `-v` : verbose mode
  * `-fg<color>` : contour color, black by default (colors as in [colour](https://github.com/vaab/colour)), for example `-fgred`, `-fg#caf` or `-fg#cafe42`
  * `-bg<color>` : background color, white by default
  * `-ft<format>` : output format
    * `-ftpdf` : pdf (default)
    * `-ftpng` : png
    * `-ftsvg` : svg
    * `-ftjson` : json, the entity and its ports, without the drawing. Its format is version 0.0, which will change.
  * `-w<width>` : width of the PNG file, from 1 to 10000 pixels (default 500)

More
====

Install pyVhdl2Sch as the [README][pyVhdl2Sch] says. File all bugs and feature requests at [pyVhdl2Sch's GitHub repo][pyVhdl2Sch-gh].

[pyVhdl2Sch-gh]: https://github.com/LaurentCabaret/pyVhdl2Sch
[pyVhdl2Sch]:    https://github.com/LaurentCabaret/pyVhdl2Sch/blob/master/README.md
