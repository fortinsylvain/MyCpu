; Generate 16 Fibonacci bytes modulo 256. Pause after each store.
PREV      EQU 0x0300
CURR      EQU 0x0301
NEXTVAL   EQU 0x0302
          ORG/0x0400
          CLRA
          STA PREV
          LDA #0x01
          STA CURR
          LDX #0x0310
LOOP
          LDA PREV
          STA (X)
          JSR 0x1603
          LDA PREV
          ADDA CURR
          STA NEXTVAL
          LDA CURR
          STA PREV
          LDA NEXTVAL
          STA CURR
          INCX
          TEQX #0x0320
          JNE LOOP
          RTS
          .ASCII "MyCPU  /  Fibonacci"
