# Mandelbrot explorer

The [373-byte program](../opCodeAssembler/examples/RamMandel.asm) runs on
MyCPU. The [desktop viewer](ram_mandel.py) sends scanline requests and
colors the escape counts it receives over the UART.

## Inspect the original capture

[Open the PNG](../docs/mandelbrot/MyCPU-Mandelbrot.png) or download the
[raw escape counts](../docs/mandelbrot/overview.raw). The raw file contains
37 rows of 104 bytes, including the real axis. The grid starts at
`(-560/256, 288/256)` with a spacing of `8/256` in each direction.
The capture took 97.75 seconds including serial transfer and reference
checks, after the board finished building its table. It was made with an
earlier 449-byte version of the program.

## Run on MyCPU

Set up the [RAM loader](UART_LOADER.md) and the Python environment described
in the [README](../README.md). With the loader ready and COM4 free,
double-click Start-MyCPU-Mandelbrot.cmd.
For another port run .venv/Scripts/python.exe tools/ram_mandel.py --port COM3.
The viewer loads the assembly program and shows the previous verified
overview from captures/mandelbrot/overview.raw when available. Render again
requests a fresh calculation. Select a point on the gold edge to explore the boundary.

* Click a boundary to zoom by two, up to 8x. Right-click for the overview.
* Pause takes effect after the active scanline. Click Lagoon to cycle palettes.
* Save PNG writes a 10x pixel enlargement to captures/mandelbrot.
* Escape finishes the current scanline and returns to the RAM loader.

## How three lookups replace multiplication

The renderer uses signed 16-bit coordinates in units of 1/256. At startup
MyCPU builds a table of rounded squares by repeated addition. The identity `(i+1)^2 = i^2 + 2i + 1` lets the board build
1,536 entries with additions. The program stores the low and high bytes
in separate tables, using 3,072 bytes of RAM in addition to the program.

The board looks up the squares of x, y and their sum. The third lookup
supplies the cross term because `(x+y)^2 - x^2 - y^2 = 2xy`.

    next_x = x^2 - y^2 + cx
    next_y = (x+y)^2 - x^2 - y^2 + cy


It returns the first iteration with rounded squared magnitude greater than
four, or zero if none escaped in 24 iterations. Dark pixels can include
slowly escaping points. Quantization changes fine boundary details.

Each request is R, two signed big-endian words for cx and cy, then one byte
each for horizontal step, pixel count and iteration limit. The board sends
one byte per pixel. For views centered on the real axis the viewer mirrors
the top 37 rows to exploit symmetry. Off-axis zooms request all 73 rows.
The temporary image fills gaps from the most recent row above until all
interlaced passes finish. The initial overview took about 98 seconds.
Dense zooms can take several minutes.

## Reproduce the capture

With the viewer closed, rebuild and test from the project root.

    opCodeAssembler/bin/Release/Assembler.exe opCodeAssembler/examples/RamMandel.asm --ram --no-pause --output opCodeAssembler/examples
    .venv/Scripts/python.exe tools/check_mandel.py
    .venv/Scripts/python.exe tools/capture_mandel.py
    .venv/Scripts/python.exe tools/mandel_image.py

The two hardware scripts replace the current RAM application and compare
the board's replies with an independent implementation of the same rounded
integer equations. The capture script replaces the saved overview. The
final command converts it to MyCPU-Mandelbrot.png without using the port.
