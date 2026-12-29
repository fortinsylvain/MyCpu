; Conway's Life, 32 x 24 with a permanently dead one-cell border.
; Each cell holds its live neighbour count (0..8), plus 16 if alive.
; Updating only the neighbours of flipped cells saves work on sparse boards.
; Memory: $0900..$0F01 change list, $1000..$1373 padded 34 x 26 grid.
CELL      EQU 0x0010
CELLLO    EQU 0x0011
TAIL      EQU 0x0012
CURSOR    EQU 0x0014
ROWS      EQU 0x0016
COLS      EQU 0x0017
BITS      EQU 0x0018
PACKED    EQU 0x0019
TEMP      EQU 0x001A
          ORG/0x0400
          LDA #0x4C
          JSR TX
IDLE
          JSR RX
          TEQA #0x51
          JEQ QUIT
          TEQA #0x4E
          JEQ NEW
          TEQA #0x53
          JEQ STEP
          JMP IDLE
QUIT
          LDA #0x04
          JSR TX
          RTS

; N receives 24 rows of 4 bytes, low bit first. Request each row with
; a period, keeping the host safely inside the UART's 16-byte FIFO.
NEW
          JSR INITLIST
          LDX #0x1000
          CLRA
CLEAR
          STA (X)
          INCX
          TEQX #0x1374
          JNE CLEAR
          LDX #0x1023
SEEDROW
          LDA #0x2E
          JSR TX
          LDA #0x04
          STA s.COLS
SEEDBYTE
          JSR RX
          STA s.PACKED
          LDA #0x08
          STA s.BITS
SEEDBIT
          LDA s.PACKED
          SRLA
          STA s.PACKED
          JRNC OFF
          JSR APPEND
OFF
          INCX
          LDA s.BITS
          DECA
          STA s.BITS
          JNE SEEDBIT
          LDA s.COLS
          DECA
          STA s.COLS
          JNE SEEDBYTE
          INCX
          INCX
          LDA s.ROWS
          DECA
          STA s.ROWS
          JNE SEEDROW
          JMP APPLY

; S computes one generation. Decide every change before touching the grid
; so that every cell observes the same generation of neighbours.
STEP
          JSR INITLIST
          LDX #0x1023
NEXTROW
          LDA #0x20
          STA s.COLS
SCAN
          LDA (X)
          TEQA #0x03
          JEQ CHANGE
          CMPA #0x10
          JRNC SKIP
; Alive with two or three neighbours (hex 12 or 13) survives.
          TEQA #0x12
          JEQ SKIP
          TEQA #0x13
          JEQ SKIP
CHANGE
          JSR APPEND
SKIP
          INCX
          LDA s.COLS
          DECA
          STA s.COLS
          JNE SCAN
          INCX
          INCX
          LDA s.ROWS
          DECA
          STA s.ROWS
          JNE NEXTROW

; A zero high byte terminates the list. Addresses always start with
; 10..13 hex. Sending the list lets the viewer redraw just the changes.
APPLY
          LDX s.TAIL
          CLRA
          STA (X)
          LDX #0x0900
READLIST
          LDA (X)
          JSR TX
          TEQA #0x00
          JEQ IDLE
          STA s.CELL
          INCX
          LDA (X)
          STA s.CELLLO
          JSR TX
          INCX
          STX CURSOR
          LDX s.CELL
          LDA (X)
          XORA #0x10
          STA (X)
          ANDA #0x10
          TEQA #0x00
          JEQ DIED
; The eight offsets are -35,-34,-33,-1,+1,+33,+34,+35.
; Negative offsets use 16-bit wraparound in indexed addressing.
BORN
          LDA (0xFFDD,X)
          INCA
          STA (0xFFDD,X)
          LDA (0xFFDE,X)
          INCA
          STA (0xFFDE,X)
          LDA (0xFFDF,X)
          INCA
          STA (0xFFDF,X)
          LDA (0xFFFF,X)
          INCA
          STA (0xFFFF,X)
          LDA (0x0001,X)
          INCA
          STA (0x0001,X)
          LDA (0x0021,X)
          INCA
          STA (0x0021,X)
          LDA (0x0022,X)
          INCA
          STA (0x0022,X)
          LDA (0x0023,X)
          INCA
          STA (0x0023,X)
          JMP ADVANCE
DIED
          LDA (0xFFDD,X)
          DECA
          STA (0xFFDD,X)
          LDA (0xFFDE,X)
          DECA
          STA (0xFFDE,X)
          LDA (0xFFDF,X)
          DECA
          STA (0xFFDF,X)
          LDA (0xFFFF,X)
          DECA
          STA (0xFFFF,X)
          LDA (0x0001,X)
          DECA
          STA (0x0001,X)
          LDA (0x0021,X)
          DECA
          STA (0x0021,X)
          LDA (0x0022,X)
          DECA
          STA (0x0022,X)
          LDA (0x0023,X)
          DECA
          STA (0x0023,X)
ADVANCE
          LDX s.CURSOR
          JMP READLIST

INITLIST
          LDX #0x0900
          STX TAIL
          LDA #0x18
          STA s.ROWS
          RTS
APPEND
          STX CELL
          LDX s.TAIL
          LDA s.CELL
          STA (X)
          INCX
          LDA s.CELLLO
          STA (X)
          INCX
          STX TAIL
          LDX s.CELL
          RTS
RX
          LDA 0x7405
          ANDA #0x01
          TEQA #0x00
          JEQ RX
          LDA 0x7400
          RTS
TX
          STA s.TEMP
WAITTX
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ WAITTX
          LDA s.TEMP
          STA 0x7400
          RTS
