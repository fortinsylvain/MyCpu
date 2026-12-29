# Play with an NES controller

MyCPU reads an NES controller through spare pins of the PC16550 on the
[UART/LCD expansion](../Kicad/UART-LCD/). It needs no extra chip.

| NES controller | PC16550 (40-pin DIP) |
|---|---|
| Latch | Pin 34, OUT1, through 100 ohm |
| Clock | Pin 31, OUT2, through 100 ohm |
| Data (D0) | Pin 37, DSR, through 100 ohm, with a pull-up to +5 V |
| +5 V and GND | 0.1 uF between them at the connector |

The original controller has a 7-pin plug. D3 and D4 stay open. Check which
pins carry +5 V and GND with a meter before plugging the controller in.
On my breadboard, a 10 nF capacitor from Latch to GND on the controller side
of the resistor removed a false pulse that made the buttons misread.
The schematic in this repository does not show the controller yet.

## Test the wiring

With the [loader](UART_LOADER.md) ready and COM4 free, run this from the
repository root. The LCD shows a star under each button you press.

    .venv/Scripts/python.exe tools/upload.py opCodeAssembler/examples/RamNesPad.bin

Hold Select and Start alone for about a second to return to the loader.

## Games

| Game | Start it with | Controls |
|---|---|---|
| Car race | `Start-MyCPU-Race.cmd` | Left and Right steer, A speeds up, B brakes |
| Snake | `Start-MyCPU-Snake.cmd` | The arrows turn |
| Tetris | `.venv/Scripts/python.exe tools/ram_nes_tetris.py` | Left and Right move, A and B rotate, Down lowers the piece |

Start begins or pauses a game and Select + Start returns to the loader. The PC
keyboard works too. In this version of Tetris a piece only moves down when you
press Down. Tap for one row or hold to keep going.

## Read it from C

`nes_read()` returns the buttons held right now, one bit each.

| Bit | 7 | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
|---|---|---|---|---|---|---|---|---|
| Button | A | B | Select | Start | Up | Down | Left | Right |

```c
uint8_t held = 255;
while (1) {
    uint8_t now = nes_read();
    uint8_t fresh = now & ~held;      /* pressed since the last look */
    held = now;
    if (fresh & 0x80) { uart_print("A"); }
}
```

Worn controllers can press Up along with Left or Right. [snake.c](../MyCCompiler/examples/snake.c)
ignores Up in that case.

The simulator has a controller too. `MYCPU_PAD=1000-1100:10,1700-1760:04` holds
Start (hex 10) from 1000 to 1100 ms and Down (hex 04) from 1700 to 1760 ms.
