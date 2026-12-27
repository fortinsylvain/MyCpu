          ORG/0x0400
          LDX #MESSAGE
PRINT
          LDA (X)
          TEQA #0x00
          JEQ DONE
WAITTX
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ WAITTX
          LDA (X)
          STA 0x7400
          INCX
          JMP PRINT
DONE
          RTS
MESSAGE
          DB 0x48
          DB 0x65
          DB 0x6C
          DB 0x6C
          DB 0x6F
          DB 0x20
          DB 0x66
          DB 0x72
          DB 0x6F
          DB 0x6D
          DB 0x20
          DB 0x52
          DB 0x41
          DB 0x4D
          DB 0x21
          DB 0x0D
          DB 0x0A
          DB 0x00

