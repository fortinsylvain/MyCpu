# UART/LCD expansion board

This board adds a 16550 UART and an LCD to MyCPU. Programs can then be uploaded into RAM with the [RAM loader](../../tools/UART_LOADER.md).

- KiCad project: [MyCpu-IO-Expansion.kicad_pro](MyCpu-IO-Expansion.kicad_pro)
- Read and write signals of the UART: [GAL/UARTLOCAL.PLD](GAL/UARTLOCAL.PLD)
- Address decoder of the CPU board, U30: [GAL/DECODER.PLD](GAL/DECODER.PLD)

## How MyCPU reads the UART

**[Open the interactive chronogram](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/read-cycle/)**

[![Timing diagram of one UART status read. Click to open the interactive version.](../../docs/uart-read-cycle.png)](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/read-cycle/)

This is one read of the UART line status register, `LDA $7405`, measured with a logic analyzer on the breadboard prototype. MyCPU runs at 5 MHz. The diagram shows the two clocks, the microcode, the CPU control lines, the address and both sides of the data bus. In the interactive version, move the mouse over it to read every signal.
