# MyCPU scientific calculator

## Run it on Windows

Use Python 3.12 with Tk, a MyCPU board and the [UART loader](UART_LOADER.md).
The [940-byte firmware image](../opCodeAssembler/examples/RamFloat.bin) is
included. To set up the Python environment once, run these commands from
the repository root in PowerShell.

    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r tools\requirements.txt

Close other applications using COM4. Wait for **Ready for upload** on
the LCD, then double-click [Start-MyCPU-Scientific.cmd](../Start-MyCPU-Scientific.cmd).
For a different port, run the following command with the desired port name.

    .venv\Scripts\python.exe tools\ram_scientific.py --port COM3

The calculator replaces the current RAM program and computes the square
root of 2. Closing the window finishes any pending calculation and returns
to the loader.

![The scientific calculator after its startup calculation](../docs/calculator.png)

## Try the keypad

* Enter 30 and click sin. The initial mode is degrees. Click DEG to switch
  to radians and RAD to switch back. In radians, try the pi key and cos.
* Enter 2, +, 9, then the square-root key and =. The result is 5.
* Enter 1000 and click log for base ten. Use ln for natural logarithms.
* EXP enters a decimal exponent. The e-to-x key computes the exponential.
  For 4.2 times ten to the minus six, type 4.2e-6.
* MS stores the displayed number. MR recalls it. Double-click a history
  entry to reuse its value. The history and memory last for this session.
* Escape clears. F9 changes sign. Enter evaluates pending arithmetic.
  Binary operations evaluate left to right. Wait for a scientific operation
  to finish before entering the next number.

## How it works

The PC handles the keypad, input conversion, constants, sign and decimal
exponent adjustments, range reduction and sequencing. The board performs
each arithmetic step requested by `Science.op` using the original decimal
firmware. The step count measures serial arithmetic requests. A shortcut
such as sin(90 degrees) uses one round trip to confirm the exact value.

For sqrt(2), start with a guess of 2. MyCPU divides 2 by the guess, adds
the guess, and multiplies by 0.5. The next guess is 1.5. Iterating this
Newton update gives 1.4142136. For trig functions, reduce the angle to
within 45 degrees of an axis, then evaluate a polynomial by repeated
multiplication and addition. The comments in [science_math.py](science_math.py) explain
the analogous reductions for logarithms and exponentials.

Eight significant digits are available per operation. Scientific results
are approximations and repeated rounding can affect the last digits.
Angles are limited to magnitude 100000000. Rounded multiples of pi/2
through one revolution in radians are treated as exact axes. Tangent
is undefined at odd quarter turns. See [FLOAT.md](FLOAT.md) for numeric limits.

## Tests

    .venv/Scripts/python.exe tools/check_science.py
    .venv/Scripts/python.exe tools/check_science.py --hardware

The first command uses an eight-digit decimal reference backend. The
second requires COM4 free and the loader ready. It replaces the current
RAM application and compares board-backed calculations with Python math.
