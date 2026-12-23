; 16x2 LCD flyby. CGRAM slots 1,2 = exhaust, 3,4 = rocket.
LCD_CMD   EQU 0x7C00
LCD_DATA  EQU 0x7C01
LAPS      EQU 0x0210
TICKS     EQU 0x0211
POS       EQU 0x0212
          ORG/0x0400
          JSR LCD_INIT
          LDA #0x48
          STA LCD_CMD
          LDX #GLYPHS
DEFINE
          LDA (X)
          STA LCD_DATA
          INCX
          TEQX #ENDGLYPHS
          JNE DEFINE
          LDA #0x80
          STA LCD_CMD
          LDX #TITLE
          JSR LCD_PRINT
          LDA #0x03
          STA LAPS
LAP
          LDA #0xC0
          STA POS
FRAME
          LDA #0xC0
          STA LCD_CMD
          LDX #SKY
          JSR LCD_PRINT
          LDA POS
          STA LCD_CMD
          ANDA #0x01
          INCA
          STA LCD_DATA
          LDA #0x03
          STA LCD_DATA
          LDA #0x04
          STA LCD_DATA
          LDA #0x12
          STA TICKS
WAITFRAME
          CLRA
INNER
          DECA
          JNE INNER
          LDA TICKS
          DECA
          STA TICKS
          TEQA #0x00
          JNE WAITFRAME
          LDA POS
          INCA
          STA POS
          TEQA #0xCE
          JNE FRAME
          LDA LAPS
          DECA
          STA LAPS
          TEQA #0x00
          JNE LAP
          LDA #0xC0
          STA LCD_CMD
          LDX #FINISH
          JSR LCD_PRINT
TX
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ TX
          LDA #0x44
          STA 0x7400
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
LCD_PRINT
          LDA (X)
          TEQA #0x00
          JEQ LCD_PRINT_DONE
          STA LCD_DATA
          INCX
          JMP LCD_PRINT
LCD_PRINT_DONE
          RTS


TITLE
          .ASCII " MyCPU in orbit!"
SKY
          .ASCII "  .  *   .   *  "
FINISH
          .ASCII "  Hello Sylvain!"
GLYPHS
          DB 0x00
          DB 0x00
          DB 0x03
          DB 0x1F
          DB 0x07
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x09
          DB 0x07
          DB 0x11
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x18
          DB 0x0F
          DB 0x1F
          DB 0x1F
          DB 0x1F
          DB 0x0F
          DB 0x18
          DB 0x00
          DB 0x00
          DB 0x10
          DB 0x0C
          DB 0x17
          DB 0x0C
          DB 0x10
          DB 0x00
          DB 0x00
ENDGLYPHS
          DB 0x00
