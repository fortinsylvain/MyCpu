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

## Play Snake written in C

Double-click [Start-MyCPU-Snake.cmd](../Start-MyCPU-Snake.cmd) with the
loader ready and COM4 free. To play without the board, run

    .venv\Scripts\python.exe tools\c_snake.py --sim

[snake.c](examples/snake.c) runs the whole game on MyCPU: movement,
collisions, food, speed and score. Play with the NES controller or the PC
keyboard. Start begins, pauses and restarts, Select + Start quits. The PC
draws the cells it is told about. The 16 x 16 board has 256 cells, so one
byte names a cell and a 256-byte ring holds the body. The LCD shows the score.

## Race cars in C

Double-click [Start-MyCPU-Race.cmd](../Start-MyCPU-Race.cmd) with the
loader ready and COM4 free. To play without the board, run

    .venv\Scripts\python.exe tools\c_race.py --sim

The simulator is built the first time you run `tools\check_mycc.py`.

[race.c](examples/race.c) computes the road, traffic, bumps, coins and a
rival car 20 times per second and sends the PC 29 bytes each time.
[NES.md](../tools/NES.md) explains how to connect the controller.
`tools\check_race.py sim` drives a whole race and checks the rules.

[Course.html](../RaceWeb/Course.html) is the same game in one web page,
without MyCPU. Edit [race.template.html](../RaceWeb/race.template.html), then
run `RaceWeb\build.py` (needs Pillow). `RaceWeb\check.py` plays the same
keys through race.c in the simulator and through the web page, and compares
every tick. The [online copy](https://fortinsylvain.github.io/MyCpu/race/) is
on the `gh-pages` branch.

## List prime numbers

    .\mycc.cmd MyCCompiler\examples\primes.c --run --idle 4

[primes.c](examples/primes.c) prints the 550 primes below 4000 using
16-bit variables and a 2000-byte array.

    .\mycc.cmd MyCCompiler\examples\sieve.c --run --idle 8

[sieve.c](examples/sieve.c) finds the 4288 primes below 40960 in about 35
seconds with a 20 KB array. It needs the 28K option of DECODER.PLD in U30.

## Draw the Mandelbrot set

Double-click [Start-MyCPU-Mandelbrot-C.cmd](../Start-MyCPU-Mandelbrot-C.cmd)
with the loader ready and COM4 free. Without the board, run

    .venv\Scripts\python.exe tools\c_mandelbrot.py --sim

[mandelbrot.c](examples/mandelbrot.c) uses int16_t fixed-point numbers,
where 256 stands for 1.0, and a table of squares instead of
multiplication. A rough picture appears first and gets sharper in four
passes. The whole picture takes 3 minutes 19 seconds on the board.
`tools\check_mandelbrot.py sim` compares every point with Python.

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
pyserial. Install it with .venv\Scripts\python.exe -m pip install Pillow if missing.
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
* Define helpers with `uint8_t`, `uint16_t`, `int16_t` or `void` results
  and zero or more named parameters of the three number types. Definitions can precede or follow main. Put global
  tables before all functions. Separate prototypes are unsupported.
  Functions with a result must return one on every path. Void functions can
  use `return;` or fall through. Calls may be nested in expressions.
* uint8_t (0 to 255), uint16_t (0 to 65535) and int16_t (-32768 to 32767)
  locals, declarations with optional initialization, assignments, decimal, hexadecimal and character
  literals, parentheses. Use decimal literals without leading zeros.
* Operators + - * / % & | ^ ~ << >> == != < > <= >= && || ! and unary
  minus, with the C precedence. The statements ++ -- += -= *= /= %= &= |=
  ^= <<= and >>= work on variables and array elements. Comparisons and
  logic give 0 or 1. && and || skip the right side when the left side
  decides.
* Calculations with an int16_t are signed: / rounds toward zero, % has the
  sign of the left side and >> keeps the sign. < > <= >= / and % refuse to
  mix int16_t and uint16_t. Cast one side, for example (int16_t)count.
  Bytes work with both. A calculation with bytes only is unsigned, so with
  uint8_t a and b, a - b < 0 is never true. Write (int16_t)a - b < 0.
* A calculation uses 16 bits when its destination or any operand is
  uint16_t or int16_t, otherwise 8 bits. With uint8_t a = 200 and b = 100,
  uint16_t sum = a + b; is 300, but uint8_t half = (a + b) / 2; is 22
  because the sum wraps to 44 first, and a + b > 250 is false. Write
  (uint16_t)a + b to force 16 bits. This is where the compiler differs from
  standard C, which would calculate both in a wider int.
* Storing a 16-bit value in a uint8_t keeps the low byte. value >> 8 is
  the high byte and costs nothing extra on a variable.
* Constant expressions such as 60 * 60 are calculated exactly by the compiler
  and may reach 65535. Shifting by the width or more gives 0. Dividing by a
  variable that is zero gives a meaningless result.
* Braced if, else if and else. Braced while and for loops with break and
  continue. Every part of for (init; condition; step) is optional.
  Choose distinct names for active variables.
* Global uint8_t, uint16_t and int16_t variables and arrays. Write them before
  the functions. Arrays and the program share 27648 bytes. Those of
  up to 256 bytes are fastest.
  An array of at most 256 elements uses the low byte of its index. They start at zero unless given values, for example
  uint8_t list[4] = {1, 2};. An array with values lives in the program image
  and is only reset when the program is uploaded again. Global const tables
  may leave the size out. A constant index is checked by the compiler. A
  computed index is not, so an index past the end changes other data.
* #define NAME value for constants. // and /* */ comments.
* uart_print("text"), uart_putc(byte), uart_print_uint(byte),
  lcd_clear() and lcd_print("text"). Strings support printable ASCII,
  escaped double quote, backslash, tab, carriage return and newline.
  The loader initializes the LCD. Use up to 16 characters for one row.
* uart_print_uint also prints uint16_t values. uart_print_int prints an
  int16_t with its minus sign.
* nes_read() returns the buttons held on the [NES controller](../tools/NES.md),
  from bit 7 to bit 0: A, B, Select, Start, Up, Down, Left, Right.
* uart_getc() waits for a byte. uart_ready() is 1 when a byte is waiting.
  lcd_goto(position) moves the LCD cursor, 0 for the first row and 0x40 for
  the second. lcd_putc(byte) writes one character there.
* The exact include lines in examples/hello.c are built-in declarations.
  There is no general preprocessor, linker, recursion, 32-bit
  arithmetic, pointers or local arrays yet.
* Errors name the source line.

## Follow the generated program

The lexer produces tokens and Parser.ParseProgram builds an abstract syntax
tree. RamCodeGen emits MyCPU assembly. In hello.asm, total lives at $0026
and i at $0027. The loop compares i with 11 and branches to BODY0 when
i is smaller. ADDA adds i into total. PRINTDEC converts the accumulator
to decimal digits and TX polls UART status before sending each character.

The program starts at $0400 and may reach $6FFF, together with its arrays.
The compiler uses $0010 through $0025 for multiplication, division, output
and indexing. Parameters, locals and expression temporaries follow from
$0026, then the global variables that still fit in page 0, where LDA, STA
and LDX use the short one-byte address. The other globals use $0300 through
$03FF. A program with more than 218 bytes of locals gets $0300 through $03FF
for them, or the last pages of the RAM. The stack is $0100 through $01FF
and page 2 belongs to the CPU.

Arrays without initial values are placed from $6FFF down. The comments at
the top of the .asm file show where everything went. Arrays of up to 256
bytes stay inside one page. Clearing 27 KB of arrays at the start of a
program takes a little over one second. 16-bit values are stored high byte
first. The application returns a byte in A and leaves the loader's return
address on the stack for RTS.

## Speed

Typical times at 5 MHz for variables, from the simulator.

| Operation | 8-bit | 16-bit |
|---|---|---|
| a + b | 0.12 ms | 0.25 ms |
| a * 10 | 0.18 ms | 1.0 ms |
| a * b | 1.5 ms | 4.8 ms |
| a / b or a % b | 4.2 ms | 7 to 9 ms |

Multiplying, dividing or taking the remainder by 2, 4, 8 and so on uses
shifts and masks, which are much faster.

## Tests

    .venv\Scripts\python.exe tools\check_mycc.py
    .venv\Scripts\python.exe tools\check_mycc.py --hardware

The first command runs every program in the simulator in tools/mycpu_sim,
tries each operator on 6900 number pairs,
then compares random C programs with a Python interpreter.
`tools\check_mycc_random.py 60 7` runs more of them, for 60 seconds from
seed 7. `tools\check_snake.py rules` checks Snake byte by byte against a
second implementation of its rules.

The second command overwrites the RAM program on COM4. It compares all
nested calls, rectangle perimeters, 256 decimal outputs, nested loops, zero-trip loops and byte arithmetic,
then verifies the greeting twice and checks every byte of the Fibonacci
chart and Sierpinski triangle without resetting the board.
