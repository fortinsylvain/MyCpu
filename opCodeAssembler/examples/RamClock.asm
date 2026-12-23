; PC sends T or B followed by 16 display bytes. Q returns to loader.
LCD_CMD   EQU 0x7C00
LCD_DATA  EQU 0x7C01
COUNT     EQU 0x0210
          ORG/0x0400
          JSR LCD_INIT
          JSR ACK
COMMAND
          JSR RX
          TEQA #0x51
          JEQ QUIT
          TEQA #0x54
          JEQ TOP
          TEQA #0x42
          JNE COMMAND
          LDA #0xC0
          JMP ROW
TOP
          LDA #0x80
ROW
          STA LCD_CMD
          LDA #0x10
          STA COUNT
CHAR
          JSR RX
          STA LCD_DATA
          LDA COUNT
          DECA
          STA COUNT
          TEQA #0x00
          JNE CHAR
          JSR ACK
          JMP COMMAND
QUIT
          JSR ACK
          RTS
RX
          LDA 0x7405
          ANDA #0x01
          TEQA #0x00
          JEQ RX
          LDA 0x7400
          RTS
ACK
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ ACK
          LDA #0x2E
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
