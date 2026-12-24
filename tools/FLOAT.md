# MyCPU decimal calculator

Follow the [Python and loader setup](SCIENTIFIC.md#run-it-on-windows) first.
With COM4 free and the loader ready, double-click
[Start-MyCPU-Calculator.cmd](../Start-MyCPU-Calculator.cmd).
Alternatively run the following from the project directory.

    .venv/Scripts/python.exe tools/ram_float.py --port COM4

The app replaces the current RAM program. It starts with 355 divided by
113 and sends the result to the board LCD. Closing the window requests
a normal RTS to the loader. The Python side uses Tk and pyserial.

## Controls

Use the keypad or type digits, a decimal point, +, -, * or / and Enter.
Escape clears, Backspace edits, and F9 changes the sign. For a tiny number
like 4.2 times ten to the minus six, type 4.2e-6. Use the sign button for
a negative mantissa before pressing EXP. Select another operator to chain
results left to right. Double-click a history row to recall its value.
The timing includes the serial request and response, excluding LCD updates.

## Arithmetic

RamFloat.asm implements decimal floating point in MyCPU instructions.
The host parses input and formats output. Each operand is a sign byte,
a base-10 exponent biased by 100, and eight unpacked decimal digits in
most-significant-first order. Nonzero values are normalized to a leading
digit from 1 through 9. The scientific exponent ranges from -49 to +49.
Zero has sign 0 and exponent byte 100. Inputs over eight significant
digits are rejected. Results round to nearest, with ties away from zero.
There are no subnormals, infinities or NaNs.

The board aligns exponents for addition, uses ten's complement for
subtraction, accumulates shifted partial products for multiplication and
uses decimal long division. Workspace occupies $0206 through $023F,
after the loader transfer area. The program starts at $0400.

## Serial protocol

19200 8N1. The program sends F when ready. Send the ASCII operator and
the ten-byte left operand, wait for a period, then send the ten-byte right
operand. A period followed by ten bytes means success. Z, U or O alone
mean divide by zero, underflow or overflow. T and B select an LCD row.
Wait for a period, send 16 ASCII bytes and expect another period. Q
acknowledges with a period and returns to the loader.

## Rebuild and test

    opCodeAssembler/bin/Release/Assembler.exe opCodeAssembler/examples/RamFloat.asm --ram --no-pause --output opCodeAssembler/examples
    .venv/Scripts/python.exe tools/check_float.py

Close the calculator before the hardware test. It uploads a fresh copy
to COM4 and checks board results against a separate Python Decimal
reference, then returns to the loader.
