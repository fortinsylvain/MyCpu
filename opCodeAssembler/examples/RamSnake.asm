; 32 cells at $0300. Nonzero body values count ticks until vacant.
; N new, R/L step, V change lane, Q return. Reply length or zero on hit.
LCD_CMD   EQU 0x7C00
LCD_DATA  EQU 0x7C01
HP        EQU 0x0010
HEAD      EQU 0x0011
FP        EQU 0x0012
FOOD      EQU 0x0013
SIZE      EQU 0x0014
LANE      EQU 0x0015
REPLY     EQU 0x0016
          ORG/0x0400
          JSR LCD_INIT
NEWGAME
          LDX #0x0300
          CLRA
CLEAR
          STA (X)
          INCX
          TEQX #0x0320
          JNE CLEAR
          LDA #0x01
          STA 0x0300
          LDA #0x02
          STA 0x0301
          STA s.HEAD
          LDA #0x03
          STA s.HP
          STA s.FP
          STA s.SIZE
          STA 0x0302
          LDA #0x09
          STA s.FOOD
          JMP DRAW
COMMAND
          JSR RX
          TEQA #0x51
          JEQ QUIT
          TEQA #0x4E
          JEQ NEWGAME
          TEQA #0x56
          JEQ VERTICAL
          TEQA #0x4C
          JEQ LEFT
          TEQA #0x52
          JNE COMMAND
          LDA s.HEAD
          INCA
          JMP WRAP
LEFT
          LDA s.HEAD
          DECA
WRAP
          ANDA #0x0F
          STA s.LANE
          LDA s.HEAD
          ANDA #0x10
          ADDA LANE
          JMP MOVE
VERTICAL
          LDA s.HEAD
          XORA #0x10
MOVE
          STA s.HEAD
          TEQA FOOD
          JEQ GROW
          LDX #0x0300
AGE
          LDA (X)
          TEQA #0x00
          JEQ SKIP
          DECA
          STA (X)
SKIP
          INCX
          TEQX #0x0320
          JNE AGE
          LDX s.HP
          LDA (X)
          TEQA #0x00
          JNE HIT
          LDA s.SIZE
          STA (X)
          JMP DRAW
GROW
          LDX s.HP
          LDA s.SIZE
          INCA
          STA s.SIZE
          STA (X)
          TEQA #0x20
          JEQ DRAW
; Advance by an odd stride so all 32 squares are reachable.
PLACE
          LDA s.FOOD
          ADDA #0x13
          ANDA #0x1F
          STA s.FOOD
          LDX s.FP
          LDA (X)
          TEQA #0x00
          JNE PLACE
DRAW
          LDA #0x80
          STA LCD_CMD
          LDX #0x0300
CELL
          TEQX #0x0310
          JNE READCELL
          LDA #0xC0
          STA LCD_CMD
READCELL
          LDA (X)
          TEQA SIZE
          JEQ FACE
          TEQA #0x00
          JEQ EMPTY
          LDA #0x6F
          JMP SHOW
FACE
          LDA #0x40
          JMP SHOW
EMPTY
          LDA #0x20
SHOW
          STA LCD_DATA
          INCX
          TEQX #0x0320
          JNE CELL
          LDA s.SIZE
          TEQA #0x20
          JEQ REPORT
          LDA s.FOOD
          ANDA #0x10
          TEQA #0x00
          JEQ UPPER
          LDA s.FOOD
          ADDA #0xB0
          JMP FRUIT
UPPER
          LDA s.FOOD
          ADDA #0x80
FRUIT
          STA LCD_CMD
          LDA #0x2A
          STA LCD_DATA
          LDA s.SIZE
REPORT
          JSR SEND
          JMP COMMAND
HIT
          CLRA
          JMP REPORT
QUIT
          LDA #0x51
          JSR SEND
          RTS
SEND
          STA s.REPLY
TXWAIT
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ TXWAIT
          LDA s.REPLY
          STA 0x7400
          RTS
RX
          LDA 0x7405
          ANDA #0x01
          TEQA #0x00
          JEQ RX
          LDA 0x7400
          RTS
LCD_INIT
          LDA #0xFF
LCD_POWER_WAIT
          DECA
          JNE LCD_POWER_WAIT
          LDA #0x38
          STA LCD_CMD
          LDA #0xF0
LCD_INIT_WAIT
          DECA
          JNE LCD_INIT_WAIT
          LDA #0x0C
          STA LCD_CMD
          LDA #0x06
          STA LCD_CMD
          LDA #0x01
          STA LCD_CMD
          LDA #0xFF
LCD_CLEAR_WAIT
          DECA
          JNE LCD_CLEAR_WAIT
          RTS

