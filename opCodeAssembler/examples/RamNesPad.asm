; NES controller test on spare PC16550 pins. Upload to RAM with tools/upload.py.
; Wiring, see MyCpu-IO-Expansion/DESIGN_NOTES.md:
;   Latch = U1 pin 34 (OUT1), Clock = U1 pin 31 (OUT2), Data = U1 pin 37 (DSR)
; Row 1 names the buttons, row 2 shows * when pressed:
;   A B s=Select S=Start Up Down Left Right
; Last character: + = pad found, ? = no pad (some copies also show ?)
; Hold Select and Start alone for about a second to return to the loader.
MCR       EQU 0x7404
MSR       EQU 0x7406
LCD_CMD   EQU 0x7C00
LCD_DATA  EQU 0x7C01
HOLD      EQU 0x0060
KEY_SEL   EQU 0x0312
KEY_STA   EQU 0x0313
KEY_NINTH EQU 0x0318

          ORG/0x0400
          CLRA
          STA s.HOLD
          JSR LCD_INIT
          LDA #0x80
          STA LCD_CMD
          LDX #NAMES
          JSR LCD_PRINT
LOOP
          ; The outputs are inverted. 02 = latch high, 06 = latch low and
          ; clock high, 0E = clock low. Bit 1 keeps RTS active.
          LDA #0x02
          STA MCR
          LDA #0x06
          STA MCR
          LDX #0x0310
READBIT
          LDA MSR
          ANDA #0x20
          STA (X)
          LDA #0x0E
          STA MCR
          LDA #0x06
          STA MCR
          INCX
          TEQX #0x0319
          JNE READBIT

          LDA #0xC0
          STA LCD_CMD
          LDX #0x0310
SHOWKEY
          LDA (X)
          TEQA #0x00
          JEQ RELEASED
          LDA #0x2A
          JMP PUTKEY
RELEASED
          LDA #0x2D
PUTKEY
          STA LCD_DATA
          LDA #0x20
          STA LCD_DATA
          INCX
          TEQX #0x0318
          JNE SHOWKEY

          ; An original pad pulls Data low after its 8 buttons.
          LDA #0xCF
          STA LCD_CMD
          LDA KEY_NINTH
          TEQA #0x00
          JEQ NOPAD
          LDA #0x2B
          JMP PUTPAD
NOPAD
          LDA #0x3F
PUTPAD
          STA LCD_DATA

          ; Bad wiring can read as several buttons at once. Exit only when
          ; Select and Start alone are held for 64 reads in a row.
          LDX #0x0310
CHECKKEY
          TEQX #KEY_SEL
          JEQ MUSTHOLD
          TEQX #KEY_STA
          JEQ MUSTHOLD
          LDA (X)
          TEQA #0x00
          JNE NOEXIT
          JMP CHECKNEXT
MUSTHOLD
          LDA (X)
          TEQA #0x00
          JEQ NOEXIT
CHECKNEXT
          INCX
          TEQX #0x0318
          JNE CHECKKEY
          LDA s.HOLD
          INCA
          STA s.HOLD
          TEQA #0x40
          JNE LOOP
          JMP QUIT
NOEXIT
          CLRA
          STA s.HOLD
          JMP LOOP
QUIT
          CLRA
          STA MCR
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

NAMES
          .ASCII "A B s S U D L R "
