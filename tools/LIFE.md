# Conway's Game of Life on MyCPU

Double-click Start-MyCPU-Life.cmd with COM4 free and the loader ready.
For a different port use .venv/Scripts/python.exe tools/ram_life.py --port COM3.
The viewer uploads RamLife.bin to RAM and starts the pulsar oscillator.

## Controls

* Space toggles run and pause. N advances one generation. R restores the seed.
* Click a starting pattern to replace the grid. Random creates a new seed.
* Pause and select Clear to draw from scratch. Drag from a dead cell to
  draw, or drag from a live cell to erase. Right-drag always erases.
  Editing makes the new grid generation zero. Press Run or Step to upload it.
* Gold marks births, green marks survivors and blue trails mark past deaths.
  Trails are a display effect and do not count as live cells.
* Speed adds a delay after each generation. Max runs at the board's pace.
* Escape or Exit to loader waits for the current reply, then sends Q.

## How it works

The grid is 32 by 24 with a one-cell dead border. There is no wraparound.
A dead cell with three live neighbours becomes alive. A live cell survives
with two or three neighbours. Each decision uses the same previous grid.

The 384-byte RAM program starts at $0400. Each cell at $1023 + 34*y + x
stores its neighbour count plus $10 if alive. For example, $03 means a
birth, $12 and $13 mean survival, and $14 means death from overcrowding.
SCAN records addresses to toggle in a list at $0900. APPLY then toggles
bit 4 and increments or decrements the eight surrounding counts. The
border absorbs updates but is never scanned. No second grid is needed.

At 19200 baud the firmware sends L on entry. N clears the board and
requests 24 rows with one period per row. Each row is four bytes, leftmost
cell first in bit zero. The firmware replies with the seed's live addresses.
S steps once and returns the addresses of changes. Both replies use
big-endian addresses terminated by one zero byte. The viewer toggles
those coordinates and checks for repeats across up to 128 saved states.
Q returns byte 04 and executes RTS.

## Rebuild and verify

    opCodeAssembler/bin/Release/Assembler.exe opCodeAssembler/examples/RamLife.asm --ram --no-pause --output opCodeAssembler/examples
    .venv/Scripts/python.exe tools/check_life.py

Close the viewer first. The hardware test replaces the RAM program and
compares each generation with an independent neighbour-count reference.
It returns to the loader when finished.
