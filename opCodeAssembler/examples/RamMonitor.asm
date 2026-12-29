; MyCPU serial monitor. Entry $0400, resident code $1600, workspace $17C0.
; R/W transfer eight bytes. Only the host sends commands while paused.
PTR       EQU 0x17C0
LOPTR     EQU 0x17C1
COUNT     EQU 0x17C2
TMP       EQU 0x17C3
BASESP    EQU 0x17C4
SAVA      EQU 0x17C5
SAVX      EQU 0x17C6
SAVEQ     EQU 0x17C8
SAVC      EQU 0x17C9
SAVSP     EQU 0x17CA
STATE     EQU 0x17CB
          ORG/0x0400
          JMP BOOT
          ORG/0x1600
          JMP BOOT
          JMP BREAKPOINT
BOOT
          LDA 0x02F0
          STA BASESP
          LDA #0x4D
          STA STATE
          JMP EVENT
BREAKPOINT
          JSR CAPTURE
          LDA #0x42
          STA STATE
EVENT
          LDA #0xFF
          JSR TX
          LDA #0x4D
          JSR TX
          LDA STATE
          JSR TX
COMMAND
          JSR RX
          TEQA #0x52
          JEQ READ
          TEQA #0x57
          JEQ WRITE
          TEQA #0x51
          JEQ QUIT
          TEQA #0x47
          JEQ GO
          TEQA #0x43
          JEQ CONTINUE
          JMP COMMAND
ADDRESS
          JSR RX
          STA PTR
          JSR RX
          STA LOPTR
SETUP
          LDX PTR
          LDA #0x08
          STA COUNT
          RTS
WRITE
          JSR ADDRESS
WLOOP
          JSR RX
          STA (X)
          INCX
          LDA COUNT
          DECA
          STA COUNT
          JNE WLOOP
          JSR SETUP
          JMP RLOOP
READ
          JSR ADDRESS
RLOOP
          LDA (X)
          JSR TX
          INCX
          LDA COUNT
          DECA
          STA COUNT
          JNE RLOOP
          JMP COMMAND
GO
          LDA STATE
          TEQA #0x42
          JEQ EVENT
          JSR 0x0400
          JSR CAPTURE
          LDA #0x44
          STA STATE
          JMP EVENT
CAPTURE
          STA SAVA
          STX SAVX
          LDA 0x02FA
          STA SAVEQ
          LDA 0x02FB
          STA SAVC
          LDA 0x02F0
          DECA
          DECA
          STA SAVSP
          RTS
CONTINUE
          LDA STATE
          TEQA #0x42
          JNE EVENT
          LDX SAVX
          LDA SAVC
          STA 0x02FB
          LDA SAVEQ
          STA 0x02FA
          LDA SAVA
          RTS
QUIT
          LDA #0x04
          JSR TX
          LDA BASESP
          STA 0x02F0
          RTS
RX
          LDA 0x7405
          ANDA #0x01
          TEQA #0x00
          JEQ RX
          LDA 0x7400
          RTS
TX
          STA TMP
WAITTX
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ WAITTX
          LDA TMP
          STA 0x7400
          RTS
