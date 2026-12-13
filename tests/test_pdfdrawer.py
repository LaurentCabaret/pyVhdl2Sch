import math

from pyvhdl2sch.decorator.pdfdrawer import png_height


# Typst computes the size of the PNG in 32-bit floats. The page of limit.vhd in
# test_png_of_10001_pixels_is_refused is 288.056 x 304 points: at -w9476, it would be
# 10000.4999 pixels tall in 64-bit floats, rounded to 10000; Typst draws 10001.
def test_png_height_is_computed_in_32_bit_floats():
    width_pt, height_pt = 288.05600000000004, 304.0
    assert math.floor(height_pt * 9476 / width_pt + 0.5) == 10000
    assert png_height(width_pt, height_pt, 9476) == 10001

