# MyCPU serial monitor

With the loader ready and COM4 free, double-click Start-MyCPU-Monitor.cmd.
This uploads a volatile monitor and runs the Fibonacci demonstration. The
initial upload replaces RAM from $0400 through $170F, including the gap
between the entry jump and the monitor. EEPROM is unchanged.

To open without the demo, run this in the project directory with Python,
Tk and pyserial available.

    .venv/Scripts/python.exe tools/ram_monitor.py --port COM4

## Try it

1. Select Fibonacci demo. During automatic tracing, click Pause trace.
   Execution stops at the next checkpoint. F5 advances to the next stop.
2. Inspect $0310 through $031F. The board writes one byte per stop.
   Gold marks changes since the last read. X points at the byte just
   written. Resume $0413 is the instruction after the checkpoint.
3. Try changing $0301 while paused. Double-click the hex byte, enter 05
   and press F5. The next Fibonacci value follows your edit. The monitor
   verifies writes by reading the eight-byte block back from the CPU.
4. Select Auto trace to finish. After RTS, select Load .bin, choose
   opCodeAssembler/examples/RamHello.bin and press F5. Look for
   Hello from RAM! in the serial output pane.
5. Return to loader exits the monitor, even from a paused checkpoint.
   Closing during running code can require a board reset.

## Debug an application

Assemble a RAM binary starting at $0400. Reserve $1600 through $17FF
for the monitor. Load up to 4608 bytes, including gaps. Keep the stack
balanced and leave space for the monitor's calls. Keep the UART at
19200 8N1 with DLAB clear. Use RTS to return. For example, insert

    JSR 0x1603

after a store. This call pauses on real hardware. A, X, E and C are
saved and restored. Displayed SP includes the checkpoint return address,
which occupies SP-2 and SP-1. Do not run an instrumented program without
the resident monitor. F5 resumes to the next checkpoint or return.
There is no asynchronous halt or instruction-level stepping.

Type a hex address and press Enter to view 128 bytes. Navigation steps
by $80. Use At memory to decode instructions from the displayed address,
or At PC to follow the saved return address. Decoding is linear and
will interpret data as instructions. F6 refreshes while stopped.

The viewer reads $0000–$17FF and $8000–$FFFF. Edits are restricted by
the PC client to $0010–$00FF and $0300–$15FF. Stack and monitor workspace can change
during inspection. Loading an application writes its own bytes only.
The demo also clears the 16 output bytes. Other RAM may retain old data.
Only use trusted RAM binaries and the supplied client.

## Serial interface

While running, input sends up to 16 ASCII bytes without a newline. Output
retains the last 4096 bytes. This viewer is intended for text programs.
The binary sequences FF 4D 42 and FF 4D 44 signal break and return.
Avoid programs that transmit these sequences, change baud rate or require
a separate viewer. Drain application input before reaching a checkpoint.

While stopped, the PC sends R plus a big-endian address to read eight
bytes, or W plus the address and eight bytes to write and read back.
G calls $0400, C resumes a breakpoint, and Q acknowledges with 04 then
unwinds to the loader. FF 4D 4D announces startup. The monitor trusts
the host to validate addresses. Reset after a protocol timeout.

## Rebuild and test

From PowerShell in the project directory, with the opcode assembler built,

    foreach ($name in 'RamMonitor','RamTrace') {
        opCodeAssembler/bin/Release/Assembler.exe "opCodeAssembler/examples/$name.asm" --ram --no-pause --output opCodeAssembler/examples
    }

With the viewer closed and the loader ready, the hardware test replaces
the RAM program, compares the ROM header against UartLoader.bin, checks
16 stops, verifies RamHello output and returns to the loader.

    .venv/Scripts/python.exe tools/check_monitor.py
