; Mandelbrot renderer for MyCPU. All coordinates are signed 16-bit words
; with 8 fractional bits. For example FF80 represents -128/256 = -0.5.
; The serial host sends a scanline. MyCPU returns one escape count per pixel.
CXH       EQU 0x0010
CXL       EQU 0x0011
CYH       EQU 0x0012
CYL       EQU 0x0013
DX        EQU 0x0014
WIDTH     EQU 0x0015
LIMIT     EQU 0x0016
ITER      EQU 0x0017
XHI       EQU 0x0018
XLO       EQU 0x0019
YHI       EQU 0x001A
YLO       EQU 0x001B
XXH       EQU 0x001C
XXL       EQU 0x001D
YYH       EQU 0x001E
YYL       EQU 0x001F
RH        EQU 0x0020
RL        EQU 0x0021
PTR       EQU 0x0022
PTRLO     EQU 0x0023
TEMP      EQU 0x0024
SQH       EQU 0x0025
SQM       EQU 0x0026
SQL       EQU 0x0027
DH        EQU 0x0028
DM        EQU 0x0029
DL        EQU 0x002A
          ORG/0x0400
; Build round(i*i/256) for -768 <= i < 768 using first differences.
; Starting at i=-768, square+128 = 090080, delta = 2*i+1 = FFFA01.
; The low and high byte tables are 0600 apart. Zero is at 0C00.
          LDA #0x09
          STA s.SQH
          CLRA
          STA s.SQM
          LDA #0x80
          STA s.SQL
          LDA #0xFF
          STA s.DH
          LDA #0xFA
          STA s.DM
          LDA #0x01
          STA s.DL
          LDX #0x0900
BUILD
          LDA s.SQM
          STA (X)
          LDA s.SQH
          STA (0x0600,X)
          LDA s.SQL
          ADDA DL
          STA s.SQL
          LDA s.SQM
          ADCA DM
          STA s.SQM
          LDA s.SQH
          ADCA DH
          STA s.SQH
          LDA s.DL
          ADDA #0x02
          STA s.DL
          LDA s.DM
          ADCA #0x00
          STA s.DM
          LDA s.DH
          ADCA #0x00
          STA s.DH
          INCX
          TEQX #0x0F00
          JNE BUILD
          LDA #0x4D
          JSR TX
COMMAND
          JSR RX
          TEQA #0x51
          JEQ QUIT
          TEQA #0x52
          JNE COMMAND
; R, real start (big endian), imaginary part, stride, width, limit.
          LDX #0x0010
PARAMS
          JSR RX
          STA (X)
          INCX
          TEQX #0x0017
          JNE PARAMS
PIXEL
; Start at z1 = c. The first iteration is the first escape test.
          LDA s.CXH
          STA s.XHI
          LDA s.CXL
          STA s.XLO
          LDA s.CYH
          STA s.YHI
          LDA s.CYL
          STA s.YLO
          LDA #0x01
          STA s.ITER
LOOP
; Reject components outside [-2,3) before indexing the square table.
          LDA s.XHI
          ADDA #0x02
          CMPA #0x05
          JRUGE FAR
          ADDA #0x0A
          STA s.PTR
          LDA s.XLO
          STA s.PTRLO
          LDX s.PTR
          LDA (X)
          STA s.XXL
          LDA (0x0600,X)
          STA s.XXH
          LDA s.YHI
          ADDA #0x02
          CMPA #0x05
          JRUGE FAR
          ADDA #0x0A
          STA s.PTR
          LDA s.YLO
          STA s.PTRLO
          LDX s.PTR
          LDA (X)
          STA s.YYL
          ADDA XXL
          STA s.RL
          LDA (0x0600,X)
          STA s.YYH
          ADCA XXH
          STA s.RH
; Escape only for radius squared > 4. The point (-2,0) stays bounded.
          CMPA #0x04
          JRNC INSIDE
          JNE FAR
          LDA s.RL
          TEQA #0x00
          JEQ INSIDE
FAR
          LDA s.ITER
          JMP OUTPUT
INSIDE
          LDA s.ITER
          TEQA LIMIT
          JEQ BOUNDED
          INCA
          STA s.ITER
; Inside the circle, |x+y| <= sqrt(8), so this index fits the table.
          LDA s.XLO
          ADDA YLO
          STA s.PTRLO
          LDA s.XHI
          ADCA YHI
          ADDA #0x0C
          STA s.PTR
          LDX s.PTR
; Compute y' = (x+y)^2 - (x^2+y^2) + cy using complement plus carry.
          LDA s.RL
          NOTA
          SCF
          ADCA CYL
          STA s.YLO
          LDA s.RH
          NOTA
          ADCA CYH
          STA s.YHI
          LDA (X)
          ADDA YLO
          STA s.YLO
          LDA (0x0600,X)
          ADCA YHI
          STA s.YHI
; Compute x' = x^2 - y^2 + cx using the previous squares.
          LDA s.YYL
          NOTA
          SCF
          ADCA CXL
          STA s.XLO
          LDA s.YYH
          NOTA
          ADCA CXH
          STA s.XHI
          LDA s.XLO
          ADDA XXL
          STA s.XLO
          LDA s.XHI
          ADCA XXH
          STA s.XHI
          JMP LOOP
BOUNDED
          CLRA
OUTPUT
          JSR TX
          LDA s.CXL
          ADDA DX
          STA s.CXL
          LDA s.CXH
          ADCA #0x00
          STA s.CXH
          LDA s.WIDTH
          DECA
          STA s.WIDTH
          JNE PIXEL
          JMP COMMAND
QUIT
          LDA #0x04
          JSR TX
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
