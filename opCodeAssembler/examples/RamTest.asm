; Test the RAM at 0x2000 - 0x6FFF opened by the 28K option of DECODER.PLD.
; Fill every cell with (high address + low address), check, then repeat with
; all bits inverted. The sum differs for any single wrong address line.
; Sends W before each fill, V before each check, then K if all is well,
; or E, address high, address low, expected, read.
UART_DATA EQU 0x7400
UART_LSR  EQU 0x7405
ADDR      EQU 0x0310
ADDRLOW   EQU 0x0311
WANT      EQU 0x0312
GOT       EQU 0x0313
INVERT    EQU 0x0314
CHAR      EQU 0x0315
          ORG/0x0400
          CLRA
          STA INVERT
ROUND
          LDA #0x57
          JSR SEND
          LDX #0x2000
FILL
          JSR PATTERN
          STA (X)
          INCX
          TEQX #0x7000
          JNE FILL
          LDA #0x56
          JSR SEND
          LDX #0x2000
CHECK
          LDA (X)
          STA GOT
          JSR PATTERN
          TEQA GOT
          JNE BAD
          INCX
          TEQX #0x7000
          JNE CHECK
          LDA INVERT
          TEQA #0x00
          JNE GOOD
          LDA #0x01
          STA INVERT
          JMP ROUND
GOOD
          LDA #0x4B
          JMP SEND
BAD
          LDA #0x45
          JSR SEND
          LDA ADDR
          JSR SEND
          LDA ADDRLOW
          JSR SEND
          LDA WANT
          JSR SEND
          LDA GOT
          JMP SEND
PATTERN              ; value for the cell at X, also kept in WANT
          STX ADDR
          LDA INVERT
          TEQA #0x00
          JNE FLIP
          LDA ADDR
          ADDA ADDRLOW
          STA WANT
          RTS
FLIP
          LDA ADDR
          ADDA ADDRLOW
          NOTA
          STA WANT
          RTS
SEND
          STA CHAR
READY
          LDA UART_LSR
          ANDA #0x20
          TEQA #0x00
          JEQ READY
          LDA CHAR
          STA UART_DATA
          RTS
