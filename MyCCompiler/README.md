# MyCCompiler for the RAM loader

On Windows, install Python 3.12 and a .NET SDK with the .NET 8 runtime.
The opcode assembler also uses the Windows .NET Framework assemblies.
From PowerShell in the project root, set up Python once if needed.

    python -m venv .venv
    .venv\Scripts\python.exe -m pip install -r tools/requirements.txt

Compile [hello.c](examples/hello.c) without connecting a board.

    .\mycc.cmd MyCCompiler\examples\hello.c

With the loader ready and COM4 free, compile, upload and capture UART output with

    .\mycc.cmd MyCCompiler\examples\hello.c --run

The hardware run replaces the current RAM application and returns through
RTS. The loader clears the LCD when it returns, so the LCD greeting is
brief. Expected serial output is

    Hello from C!
    1 2 3 4 5 6 7 8 9 10
    Sum = 55

## Draw a Fibonacci chart

    .\mycc.cmd MyCCompiler\examples\fibonacci.c --run

[Fibonacci](examples/fibonacci.c) uses one loop to advance the sequence
and a second loop to print one # per unit. The bars stop at 55 to fit
an 80-column terminal. The program prints the next three terms as numbers,
then shows what happens when 144 + 233 exceeds one byte. The mathematical
sum is 377 and the stored byte is 121 because 377 − 256 = 121.

## Draw a Sierpinski triangle

    .\mycc.cmd MyCCompiler\examples\triangle.c --run

[Triangle](examples/triangle.c) draws a star wherever Pascal's triangle
has an odd number. Try changing the height from 32 to 16 or 8. The star
counts are 243, 81 and 27. At height 32 use a terminal at least 65 columns
wide. The board computes each position using a byte mask.

## Write your own functions

[functions.c](examples/functions.c) computes rectangle perimeters. With
the loader ready and COM4 free, run this from the repository root.

    .\mycc.cmd MyCCompiler\examples\functions.c --run

The board prints

    10 x 20  perimeter = 60
    5 x 7  perimeter = 24

Follow the second call, `show(add(2, 3), add(4, add(1, 2)))`. MyCPU
computes 5 and 7, then `show` calls `perimeter`, which calls `add` twice.
In the generated assembly, find the `; Function` comments. Each `JSR`
saves a return address on the hardware stack. A byte result comes back
in register A when the callee executes `RTS`.

Arguments are evaluated left to right and passed by value. When a later
argument contains a call, the compiler saves the arguments in temporary
RAM before copying them to the callee. This keeps the inner `add` from
overwriting the outer call's first argument. Each function has separate
RAM for its parameters, locals and temporaries. These fixed addresses
rule out recursion, including indirect cycles. The compiler limits call
chains to 120 functions including main to leave stack space for the
loader and built-ins.

## Rotate a cube in compiled C

![A rotation captured on MyCPU](../captures/cube/MyCPU-3D.gif)

Double-click [Start-MyCPU-Cube.cmd](../Start-MyCPU-Cube.cmd) with the
loader ready and COM4 available. This viewer needs Pillow as well as
pyserial. Both are included in `tools/requirements.txt`.
Drag the cube or use the arrow keys to steer. Space toggles automatic
rotation, W switches to wireframe and Escape returns to the loader.

Every rotation frame uses the eight XYZ triples from one MyCPU packet.
The C function `send_vertex` transmits one triple per call.
The PC scales the coordinates to the window, draws faces or edges and
prints the same bytes in hex. The gold dot marks vertex 7.

[cube.c](examples/cube.c) uses five 256-byte sine tables. The board
rotates the diagonals of the XZ square, applies pitch using product-to-sum
identities and computes opposite vertices by symmetry around 128.
At 1x, yaw advances 1/256 turn and pitch advances 1/512 turn per frame.
Pitch uses a half-step flag, displayed as hexadecimal .0 or .8.

The viewer sends a command followed by yaw and pitch increments.
Command 1 uses whole steps, 2 adds half a pitch step, and a single
zero byte exits. Each 27-byte frame contains yaw, pitch, the half-step
flag and eight XYZ triples. The generic `--run` listener cannot drive
this binary protocol.

Close the viewer before running `tools/check_cube.py` on COM4. It checks
512 frames against floating-point rotations and saves the orbit in
`captures/cube/orbit.bin`. Run `tools/check_cube_motion.py` to verify
symmetry and measure corner jumps. Run `tools/cube_draw.py` to export
every fourth hardware frame as a looping GIF at 10 frames per second.

## Build and upload options

The driver builds both tools and places .asm, .lst and .bin files under
MyCCompiler/bin/ram. Use --out DIR to change the destination, --port COM3
to choose another serial port or --idle 5 to wait for five seconds of
silence. The idle timeout only closes the listener. It cannot halt MyCPU
or prove that a program returned. Diagnostics go to stderr. Serial output
goes to stdout. A failed build never uploads an older image.

The Windows launcher uses .venv/Scripts/python.exe, pyserial for --run,
a .NET SDK with the .NET 8 runtime and the Windows .NET Framework
assemblies used by opCodeAssembler.

## Supported subset

* One int main(void) or int main() function. Falling off the end returns 0.
* Define helpers with `uint8_t` or `void` results and zero or more named
  `uint8_t` parameters. Definitions can precede or follow main. Put global
  tables before all functions. Separate prototypes are unsupported.
  Byte functions must return a value on every path. Void functions can
  use `return;` or fall through. Calls may be nested in expressions.
* uint8_t locals, declarations with optional initialization, assignments,
  decimal and hexadecimal literals from 0 to 255, parentheses, + and -.
  Arithmetic wraps at eight bits, including intermediate expressions.
  Use decimal literals without leading zeros. There are no C integer promotions.
* Braced if statements with an optional braced else. A nonzero byte is
  true. Bitwise & binds less tightly than addition and subtraction.
  MyCPU has immediate AND only, so a variable mask uses a shared RAM
  routine whose immediate operand is written before each call.
* Counted loops of the form for (uint8_t i = 0; i < n; i++) { ... }.
  The bound must be a byte literal or initialized byte variable. Nested
  loops are allowed. Choose distinct names for active variables.
* uart_print("text"), uart_putc(byte), uart_print_uint(byte),
  lcd_clear() and lcd_print("text"). Strings support printable ASCII,
  escaped double quote, backslash, tab, carriage return and newline.
  The loader initializes the LCD. Use up to 16 characters for one row.
* Braced while loops, blocking uart_getc() expressions and global
  const uint8_t lookup tables of exactly 256 literal bytes. Subscripts
  use byte arithmetic. The compiler reserves $03F4 and $03F5 for indexing.
* The exact include lines in examples/hello.c are built-in declarations.
  There is no general preprocessor, linker, recursion,
  wide arithmetic, multiply, divide, pointers or writable arrays yet.

## Follow the generated program

The lexer produces tokens and Parser.ParseProgram builds an abstract syntax
tree. RamCodeGen emits MyCPU assembly. In hello.asm, total lives at $0300
and i at $0301. The loop compares i with 11 and branches to BODY0 when
i is smaller. ADDA adds i into total. PRINTDEC converts the accumulator
to decimal digits and TX polls UART status before sending each character.

The RAM target reserves $0300 through $03EF for parameters, locals and expression
temporaries and $03F0 through $03F3 for output routines. Code and strings
start at $0400. The assembler enforces the loader limit of $17DF. The
application returns a byte in A and leaves the loader's return address
on the stack for RTS.

## Tests

    .venv\Scripts\python.exe tools\check_mycc.py
    .venv\Scripts\python.exe tools\check_mycc.py --hardware

The second command overwrites the RAM program on COM4. It compares all
nested calls, rectangle perimeters, 256 decimal outputs, nested loops, zero-trip loops and byte arithmetic,
then verifies the greeting twice and checks every byte of the Fibonacci
chart and Sierpinski triangle without resetting the board.
