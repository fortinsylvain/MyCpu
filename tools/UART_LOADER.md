# MyCPU UART loader

Program the full 32 KiB opCodeAssembler/examples/UartLoader.bin into the
application EEPROM once. Preserve the previous image for rollback. Reset
MyCPU. Wait for "Ready for upload". Use the existing COM4 connection at
19200 8N1, no flow control. Close any serial terminal before uploading.
The 1.3 loader starts at 19200 and negotiates 115200 for RAM transfers.
The current uploader also works with 1.1. Use --legacy for 19200 throughout.
Keep a copy of your previous EEPROM image before programming.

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
addresses for RAM. The 5088-byte window ends at $17DF inclusive.
Gaps and the last partial 16-byte block are zero filled. Keep variables
clear of the loaded image. The loader uses $0200-$0203 during transfer.
Preserve the CPU stack and internal registers. The loader calls $0400
with JSR. Return with RTS with stack balanced and UART in normal mode
(DLAB clear) to allow another upload. Reset after a nonreturning program,
timeout, UART error or interrupted transfer. RAM programs are volatile.

## Wire protocol

Start at 19200. A legacy client sends ? and receives M1. The new client
sends ~? and accepts M1 from older ROMs. M2 means switch to 115200.
The first 16-byte block starts with B. Each following block starts with +B.
The ROM echoes RAM readback. At 115200 the host sends at most 16 wire
bytes including prefixes, then checks the corresponding data echoes
before continuing. This bounds pending input to the FIFO capacity.
Do not send an unpaced stream. On this board it failed verification.

After all readbacks match, send GO. With M2, wait for @, switch to 19200
and send R. Both paths now return ! at 19200 before entering the program.
The app may negotiate another rate. The client is responsible for checking
the echo. Use a trusted serial connection.

Run tools/test_loader.py for simulation. With COM4 free and the loader ready,
tools/bench_loader.py uploads disposable RTS payloads and RamHello, logging
elapsed time from the handshake through the launch acknowledgement to
tools/loader-metrics.csv. This overwrites the current RAM application.
