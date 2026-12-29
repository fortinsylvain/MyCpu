# MyCPU RAM Tetris

The [RAM image](../opCodeAssembler/examples/RamTetris.bin) is included.
On Windows, install Python 3.12 with Tk and run these setup commands once
from the repository root.

    python -m venv .venv
    .venv/Scripts/python.exe -m pip install -r tools/requirements.txt

Close other applications using COM4. When the [loader](UART_LOADER.md)
shows "Ready for upload", run the following command to replace the RAM
program and start the game.

    .venv/Scripts/python.exe tools/ram_tetris.py

The graphical console starts in Normal mode. Use I for Normal, F for Fast,
T for Turbo, M for a fresh manual game and Q to quit to the loader. Use
arrow keys or A/D to move, W to rotate and S or Space to drop. The live
counters show decoded board updates per second, received bytes per second
and baud rate. Updates may arrive in batches over USB.

Use --standard to run the graphical game at 19200. Use --attach for a
running 19200 ANSI game after closing the terminal, or --attach-high
for an already running 115200 game. Use --stop to ask the viewer to quit.
For direct ANSI play, upload RamTetris.bin using tools/upload.py, then
connect Tera Term at 19200 8N1 and use uppercase letters.

## Play with an NES controller

    .venv/Scripts/python.exe tools/ram_nes_tetris.py

[RamNesTetris.asm](../opCodeAssembler/examples/RamNesTetris.asm) reads the
controller on MyCPU. Pieces only move down when you press Down.
[NES.md](NES.md) has the wiring and the controls.

## Rebuild

    opCodeAssembler/bin/Release/Assembler.exe opCodeAssembler/examples/RamTetris.asm --ram --no-pause --output opCodeAssembler/examples

The loader negotiates its transfer speed separately. Game entry is at
19200. The GUI sends B, waits for ! and switches to 115200, then sends G.
A graphical frame starts with FF FE, a flag, type, X, Y and four DX/DY
pairs. A zero flag sends only these 14 bytes. Otherwise, flag minus one
is the number of empty leading rows. Six bytes give lines, two big-endian
16-bit totals (lines and games), then best lines. Remaining rows are ten
bytes each. Manual play sends full snapshots. G requests resynchronization.
Q restores the cursor and sends EOT before restoring divisor 6. V returns
to ANSI at 19200. Reset and reopen the port on a lost connection.

## Reproduce the measurements

Quit the viewer first. Each benchmark replaces the current RAM program.
Run with the same CPU clock and USB adapter for a fair comparison.

    .venv/Scripts/python.exe tools/bench_tetris.py
    .venv/Scripts/python.exe tools/bench_graphics.py 115200 packed
    .venv/Scripts/python.exe tools/bench_normal.py
    .venv/Scripts/python.exe tools/bench_loader.py

Results append to tetris-metrics.csv and loader-metrics.csv. Times are
host observations including USB buffering. I measures ten intervals
during the initial fall. T measures sixteen consecutive placements after
the mode transition. The sustained run covers twenty pieces including
the AI search. Only compare matching workloads. Reference ANSI captures
are in [fixtures/tetris](fixtures/tetris).
The short runs compare every board and score with those captures. The
sustained run checks occupancy against four blocks per piece and ten per
cleared row until the end of the sample.

The AI tests the same candidate order and scoring as the original. It
uses row counts at $6F00-$6F0B, a padded board with collision sentinels,
and the first occupied row to skip empty air. All decisions, collisions,
line clearing and scores run on MyCPU. The PC displays the result.
