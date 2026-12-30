# MyCPU timing

Bus cycles measured with a logic analyzer, with MyCPU running at 5 MHz.

## Reading the UART of the UART/LCD expansion board

**[Open the interactive chronogram](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/read-cycle/)**

[![Timing diagram of one UART status read. Click to open the interactive version.](uart-read-cycle.png)](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/read-cycle/)

This is one read of the UART line status register, `LDA $7405`, measured on the breadboard prototype of the [expansion board](../Kicad/UART-LCD/). The diagram shows the two clocks, the microcode, the CPU control lines, the address and both sides of the data bus. In the interactive version, move the mouse over it to read every signal.

## Writing to the UART of the UART/LCD expansion board

**[Open the interactive chronogram](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/write-cycle/)**

[![Timing diagram of one UART write. Click to open the interactive version.](uart-write-cycle.png)](https://fortinsylvain.github.io/MyCpu/uart-lcd-board/write-cycle/)

This is `STA $7400`: the RAM loader sends the letter M ($4D). MyCPU first reads the character from register A, which is kept in RAM, then sets the address and writes. The WR pulse lasts 116 ns, and the data stays driven for 56 ns after it.
