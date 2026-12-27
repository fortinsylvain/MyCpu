# MyCPU UART loader

Program the full 32 KiB opCodeAssembler/examples/UartLoader.bin into the
application EEPROM once. Preserve the previous image for rollback. Reset
MyCPU. Wait for "Ready for upload". Use the existing COM4 connection at
19200 8N1, no flow control. Close any serial terminal before uploading.
The 1.4 loader starts at 19200 and negotiates 115200 for RAM transfers.
Use --legacy for 19200 throughout.

## Chips that go together

Loader 1.4 belongs to the microcode of 2026-12-26, with the stack at $0100,
the CPU registers in page 2 and the instructions LDA s. and STA s. Program
all three chips in a programmer, with the board off while you swap them.

| Chip | File |
|---|---|
| U18 | uCodeAssembler/urom_msb.bin |
| U19 | uCodeAssembler/urom_lsb.bin |
| U70 | opCodeAssembler/examples/UartLoader.bin |

U30 needs the 28K option of [DECODER.PLD](../GAL/Decoder/DECODER.PLD), with a
62256 in U71, R26 and R27 fitted and R28 not fitted. Check the RAM with
`.venv/Scripts/python.exe tools/ram_test.py`.

The uploader refuses a 1.3 or older loader, because current programs do not
run on the old microcode. The last version of this repository for the old
chips is commit c8453dc.

## LCD status

Reset shows "Hello Sylvain!" then "Ready for upload". During transfer the
LCD indicates the baud rate. Launch clears the display and homes the cursor.
The high-speed notices can be too short to read. Returning with RTS restores
the ready screen. A stalled transfer or line error may require RESET.

From the repository root in PowerShell, run this twice without resetting.
Both runs should print Hello from RAM!

    .venv/Scripts/python.exe tools/upload.py opCodeAssembler/examples/RamHello.bin --hello

The Python environment needs pyserial. Override COM4 with --port COMx.
For another program omit --hello and supply its RAM binary.

## Building

    dotnet build opCodeAssembler/Assembler.csproj -c Release -p:FrameworkPathOverride=C:\Windows\Microsoft.NET\Framework\v4.0.30319 --no-restore
    opCodeAssembler/bin/Release/Assembler.exe opCodeAssembler/examples/UartLoader.asm --output opCodeAssembler/examples --no-pause
    opCodeAssembler/bin/Release/Assembler.exe opCodeAssembler/examples/RamHello.asm --ram --output opCodeAssembler/examples --no-pause
    .venv/Scripts/python.exe tools/test_loader.py

Start RAM code at ORG/0x0400. Omit reset vectors. Reassemble absolute
addresses for RAM. Program and data may use $0400 through $6FFF.
Gaps and the last partial 16-byte block are zero filled. Keep variables
clear of the loaded image. The loader uses $0300-$0303 during transfer.
Leave the stack at $0100-$01FF and the CPU registers in page 2 alone. The
loader calls $0400 with JSR. Return with RTS with stack balanced and UART in
normal mode (DLAB clear) to allow another upload. Reset after a nonreturning
program, timeout, UART error or interrupted transfer. RAM programs are volatile.

## Wire protocol

Start at 19200. ~? is answered with M3, which means switch to 115200. ? alone
is answered with M4 and stays at 19200. Older loaders answered M2 and M1.
The first 16-byte block starts with B. Each following block starts with +B.
The ROM echoes RAM readback. At 115200 the host sends at most 16 wire
bytes including prefixes, then checks the corresponding data echoes
before continuing. This bounds pending input to the FIFO capacity.
Do not send an unpaced stream. On this board it failed verification.

After all readbacks match, send GO. With M3, wait for @, switch to 19200
and send R. Both paths now return ! at 19200 before entering the program.
The app may negotiate another rate. The client is responsible for checking
the echo. Use a trusted serial connection.

Run tools/test_loader.py for simulation. tools/on_sim.py runs any of the PC
tools against the simulated board, starting from this loader image. With COM4 free and the loader ready,
tools/bench_loader.py uploads disposable RTS payloads and RamHello, logging
elapsed time from the handshake through the launch acknowledgement to
tools/loader-metrics.csv. This overwrites the current RAM application.
