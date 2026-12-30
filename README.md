# MyCPU - a homebuilt processor with a 1-bit ALU

I built this CPU at home using 74LS logic ICs, EEPROMs, RAMs and GALs, driven by curiosity and a desire to understand processor design at a fundamental level.

---

![Assembled MyCPU board](MyCPU_PCBWay.jpg)

## A Mandelbrot fractal on a 1-bit ALU

When I drew the first MyCPU schematic in 1995, I was working with pen and paper. Three decades later, I asked that same CPU design to draw this.

<p align="center">
  <img src="docs/mandelbrot/MyCPU-Mandelbrot-C.png" width="768" alt="Mandelbrot set rendered by MyCPU, black against purple bands with a yellow and green edge">
  <br>
  <em>128 &times; 97 pixels, enlarged to show each pixel. The board took 3 minutes 19 seconds.</em>
</p>

It is a [C program](MyCCompiler/examples/mandelbrot.c), built with the [C compiler](MyCCompiler/README.md) I wrote for MyCPU. The CPU has no multiply instruction. The trick is that consecutive squares differ by consecutive odd numbers. MyCPU starts at zero and keeps adding the next odd number to build a table of squares in RAM. It then uses three lookups per iteration to do the work of multiplication.

MyCPU computed **6,272 points** using 16-bit fixed-point arithmetic, with up to 32 iterations per point. A rough picture appears first and gets sharper in four passes. The PC received the results over the serial port, mirrored the upper half across the real axis and added color. Every pixel matched an independent check using the same rounding rules.

With the loader ready, double-click [Start-MyCPU-Mandelbrot-C.cmd](Start-MyCPU-Mandelbrot-C.cmd) to watch it draw. The [interactive explorer](tools/MANDELBROT.md) uses a 373-byte [assembly program](opCodeAssembler/examples/RamMandel.asm) and zooms up to 8&times;.

## A rotating 3D cube in C

![Cube rotation captured over the serial port](captures/cube/MyCPU-3D.gif)

MyCPU computes all eight XYZ coordinates for each frame. The [C program](MyCCompiler/examples/cube.c) uses sine tables and cube symmetry to rotate the corners, then calls `send_vertex(x, y, z)` eight times. The PC draws the received vertices without interpolating motion. This preview shows every fourth frame from a 512-frame hardware capture.

[Run the interactive cube](MyCCompiler/README.md#rotate-a-cube-in-compiled-c) or [try a smaller example with nested function calls](MyCCompiler/examples/functions.c).

## Play chess against MyCPU

<p align="center">
  <img src="docs/chess.png" width="760" alt="A chess game against MyCPU, with the board on the left and the move list on the right">
</p>

MyCPU finds the legal moves, checks yours and searches for its own. The [assembly program](tools/chess/chess.s) fits in **4,595 bytes**. It uses an alpha-beta search and follows captures to the end of an exchange before judging a position. The PC draws the board, keeps the move list and tells MyCPU when its time is up.

With the loader ready, double-click [Start-MyCPU-Chess.cmd](Start-MyCPU-Chess.cmd). There are four levels, from Easy to Expert.

## A car race with an NES controller

<p align="center">
  <img src="docs/race.png" width="560" alt="Car race on MyCPU, seen from above, with an orange race car, traffic, a coin, a striped bump and the black rival car">
</p>

Collect coins, buy faster cars in the garage and beat the rival to the finish line. Hit a bump fast enough and your car jumps over the traffic. The race crosses the countryside, a city and space. The text in the game is in French.

**[Play it in your browser](https://fortinsylvain.github.io/MyCpu/race/)**, on a computer, tablet or phone. This version has sound and touch buttons and does not need MyCPU. It follows the same rules as the C program.

MyCPU runs the race 20 times per second: the winding road, traffic, collisions, coins and the rival, which changes lanes to avoid other cars. The [C program](MyCCompiler/examples/race.c) compiles to **4,030 bytes**. The PC draws the scene, fills in the motion between two updates and saves your coins.

An [NES controller](tools/NES.md) connects to spare pins of the UART, with no extra chip. The PC keyboard works too. With the loader ready, double-click [Start-MyCPU-Race.cmd](Start-MyCPU-Race.cmd).

## Snake, written in C

<p align="center">
  <img src="docs/snake.png" width="400" alt="Snake running on MyCPU, with a long turquoise snake and a red piece of food">
</p>

The whole game runs on MyCPU: movement, collisions, food, speed and score. The [C source](MyCCompiler/examples/snake.c) compiles to **1,586 bytes**. The board has 256 cells, so one byte names a cell. The PC draws the cells it is told about. Play with the [NES controller](tools/NES.md) or the PC keyboard. The LCD shows the score.

With the loader ready, double-click [Start-MyCPU-Snake.cmd](Start-MyCPU-Snake.cmd).

## Watch MyCPU play Tetris

<p align="center">
  <img src="docs/tetris.png" width="340" alt="MyCPU playing Tetris in Normal AI mode with a green square falling on the right">
</p>

MyCPU chooses where to put each piece. The [assembly program](opCodeAssembler/examples/RamTetris.asm) tests possible placements, checks collisions, clears rows and keeps score. The PC draws the board updates it receives over the serial port and sends back keystrokes.

[Launch Tetris](tools/TETRIS.md) to watch the AI play. Press **T** for Turbo or **M** to start a manual game. Use the arrow keys to move, rotate and drop pieces. Press **Q** to return to the loader. Another version is [played with an NES controller](tools/NES.md).

## Conway's Game of Life

<p align="center">
  <img src="docs/life.png" width="640" alt="Game of Life on MyCPU at generation 61, with newborn cells in gold, survivors in green and fading blue trails">
</p>

The [assembly program](opCodeAssembler/examples/RamLife.asm) takes **384 bytes**. MyCPU keeps a neighbor count for every cell of the 32 &times; 24 grid and only updates the cells around a change. In this picture, a generation took 0.43 seconds, including the serial transfer. Choose a starting pattern or draw your own.

With the loader ready, double-click [Start-MyCPU-Life.cmd](Start-MyCPU-Life.cmd). The [guide](tools/LIFE.md) explains how it works.

## A scientific calculator powered by MyCPU

![MyCPU scientific calculator showing the square root of 2 after 15 operations](docs/calculator.png)

On startup, the calculator computes the square root of 2 and displays **√2 ≈ 1.4142136**. Starting with a guess of 2, MyCPU divides 2 by the guess, adds the guess and multiplies by 0.5. Five rounds take 15 arithmetic requests over the serial port.

The [850-byte assembly program](opCodeAssembler/examples/RamFloat.asm) adds, subtracts, multiplies and divides decimal numbers with eight significant digits. The PC handles the [keypad](tools/ram_scientific.py), [range reduction](tools/science_math.py) and the sequence of arithmetic requests for roots, trigonometry, logarithms and exponentials.

[Run the scientific calculator](tools/SCIENTIFIC.md) or [explore the decimal format and serial protocol](tools/FLOAT.md).

## Look inside a running program

<p align="center">
  <img src="docs/monitor.png" width="760" alt="MyCPU serial monitor paused at a checkpoint, showing registers, memory, disassembly and the checkpoint history">
</p>

The serial monitor pauses a program at the checkpoints you put in it. You can then read the registers and memory, disassemble the code and change bytes in RAM before continuing. The demo stops 16 times while MyCPU computes Fibonacci numbers.

With the loader ready, double-click [Start-MyCPU-Monitor.cmd](Start-MyCPU-Monitor.cmd), or read the [monitor guide](tools/MONITOR.md) to debug your own program.

## From C source to a fractal on real hardware

I wrote a [C compiler](MyCCompiler/README.md) for MyCPU. The [Sierpinski triangle](MyCCompiler/examples/triangle.c) compiles to **388 bytes**. MyCPU decides where each star goes with a single bitwise test. If the column and its distance from the right edge have a set bit in common, the program prints a gap.

```c
uint8_t opposite = row - column;
if (column & opposite) {
    uart_print("  ");
} else {
    uart_print("* ");
    stars = stars + 1;
}
```

The first eight rows from the serial port look like this, with the left margin trimmed.

```text
       *
      * *
     *   *
    * * * *
   *       *
  * *     * *
 *   *   *   *
* * * * * * * *
```

The full 32 rows contain **243 stars**. I checked all 1,663 bytes returned by the board against a reference built from the odd entries in Pascal's triangle.

With the [compiler prerequisites](MyCCompiler/README.md) installed and the [RAM loader](tools/UART_LOADER.md) ready on COM4, one command compiles, assembles, uploads and displays the result.

```powershell
.\mycc.cmd MyCCompiler\examples\triangle.c --run
```

Omit `--run` to build without hardware. The compiler supports 8-bit and 16-bit numbers, signed 16-bit numbers, arrays, functions, loops, all the usual operators and UART/LCD input and output. Programs and their arrays can use 27,648 bytes of RAM. Pointers, recursion and 32-bit numbers are not supported. Start with [Hello from C](MyCCompiler/examples/hello.c), then try the [prime number sieve](MyCCompiler/examples/sieve.c), which uses a 20 KB array. The [compiler guide](MyCCompiler/README.md) has the details.

## Start here

Follow the [datapath](datapath.svg) or open the [CPU schematic](Kicad/MyCPU_Schematic.pdf).
The [UART/LCD expansion](Kicad/UART-LCD/) lets you upload programs into RAM.
See [how MyCPU reads its UART](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/read-cycle/), measured signal by signal.
With the loader installed, try [RamHello](opCodeAssembler/examples/RamHello.asm) first.
It prints a greeting and returns to the loader for another upload.

> **Updating an older MyCPU:** the RAM map changed on 2026-12-26. The microcode in U18 and U19, the loader in U70 and the address decoder in U30 go together. The [loader guide](tools/UART_LOADER.md#chips-that-go-together) lists the files.

### Test without hardware

Run these commands from the repository root in Windows PowerShell with Python 3.12.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r tools/requirements.txt
.venv/Scripts/python.exe tools/test_loader.py
.venv/Scripts/python.exe tools/test_fifo_image.py
.venv/Scripts/python.exe tools/check_mycc.py
```

The last command builds the C compiler, the assembler and a simulator of MyCPU, then compares many small programs with the expected results. It needs the .NET 9 SDK or newer and the .NET 8 runtime.
The FIFO test deliberately injects errors. Expect FIFO and LCR failure messages during those cases.
These simulations do not measure physical bus timing.

### Build and run

The [loader guide](tools/UART_LOADER.md) covers building the opcode assembler with the .NET SDK and Windows .NET Framework, programming the EEPROM and uploading over serial.
Use the RAM window in that guide for loader programs.

To rebuild the microcode, use the .NET SDK with the .NET 5 runtime and targeting pack.
The microassembler still targets the unsupported .NET 5 release.
This command overwrites both EEPROM images and writes a listing.

```powershell
dotnet run --project uCodeAssembler/UctMicroAssembler -- uCodeAssembler
```

The [microcode source](uCodeAssembler/urom.src) is the same with or without the expansion board. [Kicad/UART-LCD/microcode](Kicad/UART-LCD/microcode/) holds a copy.

## 🔧 Project Overview
My goal was to create a **fully functional CPU** using a **1-bit ALU**. While this results in relatively slow execution speeds, it allows me to explore the control and datapath mechanisms in detail.

- All **microcode** for the CPU is stored in **two binary files** programmed into 2864 EEPROM chips.
- A custom **microassembler** generates these micro-instructions.

---

## 🧠 Custom CPU PCB Update

After validating the core architecture on a wire-wrap prototype, the custom PCB version of the CPU is now complete. The boards were professionally fabricated by PCBWay, thanks to a generous sponsorship offered by Liam from their marketing team, who discovered the project on GitHub. This support helped transition the design from a hand-built prototype to a professionally produced PCB.



## 🛠️ PCBWay Manufacturing Review

I’m happy to share my experience working with PCBWay for manufacturing the custom PCB version of my CPU project. Here's a quick summary of how it went:

First, I transferred the handwritten schematic into KiCad, then completed the routing for each required part. I was able to find all the necessary components on AliExpress. After carefully checking my Gerber files, it was time to send the design to the factory.

🔁 I was genuinely impressed by PCBWay’s one-click KiCad integration — all design files were submitted automatically to the PCBWay factory with a single click. No file packaging, no ZIP uploads — just click and go! The ordering process was fast and seamless.

🌐 The web interface was intuitive and transparent, allowing me to track each step of the production process in real time.

📦 The PCBs arrived astonishingly quickly, properly boxed and well-protected with excellent packaging. Although I ordered 5 boards, PCBWay generously included 6 — a thoughtful bonus!

The soldering process went smoothly. I used footprints optimized for hand soldering, with larger pads to make it easier to work with. Only a couple of 0603 surface-mount resistors are present on the board.

🔌 First power-on: the board worked on the first try!
I reused the same microcode and program EEPROM, along with the GAL, that were previously tested on the wire-wrap prototype — total success.

Since the new board has a solid ground plane, I expect it will run faster than the prototype, with improved signal integrity. I plan to validate this with an oscilloscope soon — stay tuned for updates!

🌍 There’s a strong online community around PCBWay, full of shared open-source hardware projects — very inspiring!

## 🧠 Board design files
[Download Schematic PDF](Kicad/MyCPU_Schematic.pdf)

## 🧵 Wire-Wrap Prototype

Before moving to a PCB, I built a **wire-wrap prototype** to test the design on real hardware. This stage was essential for debugging the microcode, verifying timing, and refining the instruction set.

![Wire-Wrap CPU](cpuPicture1.jpg)

Here’s a picture of the back — a lot of patience was required!
Amazingly, it's still holding together and executing code after 30 years.

![Wire-Wrap CPU](cpuPicture_back.jpg)

Wire-wrapping made it easier to make changes during development while still providing a reliable and compact way to interconnect components.

---

## Microcode and Assembler

💾 [Download Microcode Listing](uCodeAssembler/urom.lst)  
💾 [Download Microcode Assembler](uCodeAssembler/UctMicroAssembler/Program.cs)  
💾 [Download Opcode Assembler](opCodeAssembler/Program.cs)  
💾 [Download Diagnostic Program](opCodeAssembler/examples/diag.asm)  

---
## GAL source files
In the PCB version of MyCPU i make use of programmable logic devices (GALs) for clock phase generation, address decoding, and microcode ROM decoding tables.
The source files were compiled using WinCupl, and the chips were programmed using a TL866II Plus programmer.

💾 [Download GAL22V10 Clock](GAL/Clock/CLOCK.PLD)
💾 [Download GAL22V10 Decoder](GAL/Decoder/DECODER.PLD)
💾 [Download GAL16V8 ROM0](GAL/Rom0/ROM0.PLD)
💾 [Download GAL16V8 ROM1](GAL/Rom1/ROM1.PLD)

## 🧠 Register Implementation on RAM

The design uses address-mapped RAM to support the CPU’s operation. This approach saves chip count, though at the cost of execution speed.

The following registers are implemented in RAM:
- Instruction Pointer
- Register A
- Carry Flag
- Equal Flag
- Index Register
- Stack Pointer
- The Stack

### RAM map

This map is in use since 2026-12-26, with the 28K option of [DECODER.PLD](GAL/Decoder/DECODER.PLD).

| Address | Use |
|---|---|
| 0000H - 000FH | Virtual registers, a convention of the assembly programs |
| 0010H - 00FFH | Fast variables. `LDA s.`, `STA s.` and `LDX s.` reach page 0 with a one-byte address |
| 0100H - 01FFH | Stack, 256 bytes |
| 0200H - 02EBH | Reserved for future CPU registers |
| 02ECH - 02FFH | CPU registers, see below |
| 0300H - 03FFH | Normal variables |
| 0400H - 6FFFH | Programs and arrays, 27,648 bytes |
| 7000H - 73FFH | Unused |
| 7400H - 7407H | UART 16550 |
| 7800H | LED port |
| 7C00H - 7C01H | LCD |
| 8000H - FFFFH | EEPROM for the loader or another application program |

The microcode keeps these registers in RAM.

| Address | Name | Register |
|---|---|---|
| 02ECH - 02EFH | TEMP0-3 | Scratch bytes of the microcode |
| 02F0H | SP | Stack Pointer, 8 bits. The stack is always in page 1 |
| 02F1H | JSH | Temporary storage for the JSR address, MSB |
| 02F2H | JSL | Temporary storage for the JSR address, LSB |
| 02F3H | XH | Index Register MSB |
| 02F4H | XL | Index Register LSB |
| 02FAH | E | Equal status, bit 0 |
| 02FBH | C | Carry status, bit 0 |
| 02FCH | A | Register A |
| 02FEH | IPH | Instruction Pointer MSB |
| 02FFH | IPL | Instruction Pointer LSB |

The earlier microcode had its stack at 00A0H - 00FFH and its registers at 1FECH - 1FFFH, in the middle of the RAM. Moving them down leaves one free block for programs. Assembly programs written for the old map need their addresses changed.

---

## System Overview

### Top-Level Architecture Diagram  
![MyCPU datapath showing how the one-bit ALU builds an eight-bit XOR result in Q](datapath.svg)

In the [XORA microcode](uCodeAssembler/urom.src#L819-L841), R0 holds the immediate byte and R1 holds a copy of the accumulator from RAM. The one-bit A latch holds just one operand bit. Each XOR writes one position in Q. After eight positions, the CPU copies Q into R0 and writes the result back to the accumulator through DATA.

[View the original hand-drawn diagram](topDiagram.jpg).

### Hand-Written CPU Schematic  
When I started this project back in 1995, I didn’t have access to schematic capture software or a decent computer that could run it. I only had an IBM Personal Computer XT, so I used pen and paper to sketch how the electronic components were connected.

![CPU Schematic](cpuSchematic.jpg)

### CPU Board Layout View  
![CPU Board Layout](cpuBoardLayout.jpg)

---

## Microcode and Control ROMs

The microcode is stored in two 2864 EEPROM ICs.
Originally, a BASIC program was used to translate a text file of micro-instructions into a .hex file.
A homemade EEPROM programmer was built to write these files via the parallel port of an IBM PC XT.

Today, a modern C# program performs the same translation into .hex format for programming.

The ROM decoding table encodes how data moves between components. This reduces the number of control bits required by expanding microcode control using external PROMs.

- ROM chips: **IC20** and **IC21** (74S188, 256×1 Open Collector PROMs)
- These are *one-time programmable* PROMs.
- Several chips were sacrificed before the correct decoding table was finalized.

![Decoder ROM Table](decoderRomTable.jpg)

In the PCB version of the board, two GAL16V8 replaces the PROMs to implement the decoding table, offering greater flexibility and eliminating the need for one-time programmable chips.

---

## I/O Board Schematic
Wire wrap proto required a second board to include the following:
- RAM
- EEPROM (for application program)
- LEDs for visual feedback

The PCB version includes all of these components on a single board.

![I/O Schematic](ioSchematic.jpg)

---

## Debugging Setup

Initially, I was single-stepping using push switches, LEDs, and a pair of classic TIL311 hex displays to monitor the 8-bit data bus on the wire-wrap prototype, but it quickly stopped being fun. When bugs like stack corruption became too tricky to debug, I decided to get an Agilent 1670G Logic Analyzer. I found one on eBay for 510 CAD, which seemed like a reasonable price—I never thought I’d own one! It’s the color LCD version, so now I get to see the word in color.

With the analyzer, I can trigger on specific conditions and even do some reverse assembly of the microcode using basic symbolic decoding. It allow recording of detailed intructions traces. Quite cool!

### Final Wire-Wrap Assembly with Logic Analyzer  
Here the Logic analyzer connected to **MyCpu** for a debug session.
![Wire-Wrap and Logic Analyzer](cpuPicture2.jpg)

### Microcode View on Logic Analyzer  
![Microcode Disassembly](ucodeLogicAnalyzerDebug.jpg)

---

# MyCPU Instruction Set

This document describes the instruction set of the **MyCPU homebrew processor**.

---

# 📘 Overview

- 8-bit accumulator architecture (A, X registers)
- 16-bit addressing support
- Flags: E (equal/zero), C (carry)
- Stack support (SP-based)

---

# 📑 Instruction Set

---

## Data Movement

| Mnemonic | OpCode | Bytes | Mode | Flags | Description |
|----------|--------|-------|------|-------|-------------|
| LDA #0x** | 0x30 | 1 | Hex | - | Load immediate into A |
| LDA 0x**** | 0x2A | 2 | Hex | - | Load A from memory (absolute) |
| LDA @ | 0x2A | 2 | Symbol | - | Load A from memory (symbolic) |
| LDA (X) | 0x0A | 0 | Hex | - | Load A from memory indexed by X |
| LDA s.0x** | 0x37 | 1 | Hex | - | Load A from an address in page 0 |
| LDA s.@ | 0x37 | 1 | Symbol | - | Load A from a symbolic address in page 0 |
| STA 0x**** | 0x31 | 2 | Hex | - | Store A into memory (absolute) |
| STA @ | 0x31 | 2 | Symbol | - | Store A into memory (symbolic) |
| STA s.0x** | 0x38 | 1 | Hex | - | Store A to an address in page 0 |
| STA s.@ | 0x38 | 1 | Symbol | - | Store A to a symbolic address in page 0 |
| LDX 0x**** | 0x34 | 2 | Hex | - | Load X from memory |
| LDX @ | 0x34 | 2 | Symbol | - | Load X from symbolic address |
| LDX s.0x** | 0x1B | 1 | Hex | - | Load X from an address in page 0 |
| LDX s.@ | 0x1B | 1 | Symbol | - | Load X from a symbolic address in page 0 |
| STX 0x**** | 0x16 | 2 | Hex | - | Store X into memory |
| STX @ | 0x16 | 2 | Symbol | - | Store X into memory |

---

## Arithmetic / Logic

| Mnemonic | OpCode | Bytes | Mode | Flags | Description |
|----------|--------|-------|------|-------|-------------|
| ADDA #0x** | 0x2F | 1 | Hex | C | Add immediate to A |
| ADDA 0x**** | 0x29 | 2 | Hex | C | Add memory to A |
| ADDA @ | 0x29 | 2 | Symbol | C | Add memory to A (symbolic) |
| ADCA #0x** | 0x2E | 1 | Hex | C | Add immediate + carry |
| ADCA 0x**** | 0x28 | 2 | Hex | C | Add memory + carry |
| ANDA #0x** | 0x33 | 1 | Hex | - | Logical AND with A |
| ORA #0x** | 0x17 | 1 | Hex | - | Logical OR with A |
| XORA #0x** | 0x18 | 1 | Hex | - | Logical XOR with A |
| NOTA | 0x19 | 0 | Hex | - | Bitwise NOT A |
| INCA | 0x03 | 0 | Hex | E | Increment A |
| DECA | 0x20 | 0 | Hex | E | Decrement A |
| CMPA #0x** | 0x2D | 1 | Hex | E,C | Compare A with immediate |

---

## Control Flow

| Mnemonic | OpCode | Bytes | Mode | Flags | Description |
|----------|--------|-------|------|-------|-------------|
| JMP 0x**** | 0x32 | 2 | Hex | - | Unconditional jump |
| JMP @ | 0x32 | 2 | Symbol | - | Unconditional jump (symbolic) |
| JEQ 0x**** | 0x2C | 2 | Hex | - | Jump if equal |
| JEQ @ | 0x2C | 2 | Symbol | - | Jump if equal (symbolic) |
| JNE 0x**** | 0x2B | 2 | Hex | - | Jump if not equal |
| JNE @ | 0x2B | 2 | Symbol | - | Jump if not equal |
| JRA 0x** | 0x0C | 1 | Hex | - | Relative jump |
| JRA @ | 0x0C | 1 | Relative | - | Relative jump (symbol) |
| JRNC @ | 0x0F | 1 | Relative | - | Jump if no carry |
| JRUGE @ | 0x23 | 1 | Relative | - | Jump if unsigned ≥ |

---

## Stack & Subroutines

| Mnemonic | OpCode | Bytes | Mode | Flags | Description |
|----------|--------|-------|------|-------|-------------|
| JSR 0x**** | 0x06 | 2 | Hex | - | Jump to subroutine |
| JSR @ | 0x06 | 2 | Symbol | - | Jump to subroutine |
| RTS | 0x07 | 0 | Hex | - | Return from subroutine |
| PSHA | 0x24 | 0 | Hex | - | Push A to stack |
| POPA | 0x25 | 0 | Hex | - | Pop stack into A |

---

## Shift / Bit Operations

| Mnemonic | OpCode | Bytes | Mode | Flags | Description |
|----------|--------|-------|------|-------|-------------|
| SLLA | 0x0E | 0 | Hex | C | Shift left logical |
| SRLA | 0x0D | 0 | Hex | C | Shift right logical |
| RRCA | 0x10 | 0 | Hex | C | Rotate right through carry |
| RRC @ | 0x14 | 2 | Symbol | C | Rotate memory right |
| SRL @ | 0x15 | 2 | Symbol | C | Shift memory right |

---

## System / Misc

| Mnemonic | OpCode | Bytes | Mode | Flags | Description |
|----------|--------|-------|------|-------|-------------|
| NOP | 0x09 | 0 | Hex | - | No operation |
| STOP | 0x08 | 0 | Hex | - | Halt execution |
| SCF | 0x12 | 0 | Hex | C | Set carry flag |
| RCF | 0x11 | 0 | Hex | C | Reset carry flag |
| CLRA | 0x26 | 0 | Hex | E | Clear A |
| CLRX | 0x1E | 0 | Hex | E | Clear X |

---

## Memory / Data

| Mnemonic | OpCode | Bytes | Mode | Flags | Description |
|----------|--------|-------|------|-------|-------------|
| DB 0x** | 0x00 | 0 | Hex | - | Define byte |
| .ASCII "@" | 0x00 | 0 | Ascii | - | Store ASCII string |
| EQU 0x**** | 0x00 | 0 | Hex | - | Define constant |

---

# 🧠 Notes

- `E` = equality / zero flag
- `C` = carry flag
- `@` = symbolic addressing
- `0x****` = 16-bit address
- `#0x**` = immediate value

---

# 🚀 Generated by MyCPU Assembler

---

## Inspiration and Community

I began documenting this project after discovering **other wonderful homebrew machines** featured on:

👉 [Homebuilt CPUs WebRing](https://www.homebrewcpuring.org)

### Join the Ring!

Interested in joining the Homebuilt CPUs WebRing?

- Contact **Warren** (email address is obfuscated—replace `[at]` with `@`)
- Mention your page URL and request to join
- Add the WebRing code fragment to your site

📌 **Note:** The ring is for *actual home-built CPUs*. Emulations of commercial parts are OK.  
However, projects must be *partially or fully built*—**paper designs don’t qualify**.  
Technologies used can include **relays**, **TTL**, **CMOS**, **FPGAs**, etc.

## License
This project is licensed under the MIT License – see the [LICENSE](license.txt) file for details.
