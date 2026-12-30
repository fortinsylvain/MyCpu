# UART/LCD expansion board: bus measurements

The board adds a 16550 UART and an LCD to MyCPU. These are signals measured with a logic analyzer on the breadboard prototype, with MyCPU running at 5 MHz.

## Reading the UART

**[Open the interactive chronogram](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/read-cycle/)**

[![Timing diagram of one UART status read. Click to open the interactive version.](read-cycle.png)](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/read-cycle/)

This is one read of the UART line status register, `LDA $7405`. The diagram shows the two clocks, the microcode, the CPU control lines, the address and both sides of the data bus. In the interactive version, move the mouse over it to read every signal.
