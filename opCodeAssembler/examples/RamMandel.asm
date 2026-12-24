; Mandelbrot renderer for MyCPU. All coordinates are signed 16-bit words
; with 8 fractional bits. For example FF80 represents -128/256 = -0.5.
; The serial host sends a scanline. MyCPU returns one escape count per pixel.
CXH       EQU 0x0210
CXL       EQU 0x0211
CYH       EQU 0x0212
CYL       EQU 0x0213
DX        EQU 0x0214
WIDTH     EQU 0x0215
LIMIT     EQU 0x0216
ITER      EQU 0x0217
XHI       EQU 0x0218
XLO       EQU 0x0219
YHI       EQU 0x021A
YLO       EQU 0x021B
XXH       EQU 0x021C
XXL       EQU 0x021D
YYH       EQU 0x021E
YYL       EQU 0x021F
RH        EQU 0x0220
RL        EQU 0x0221
PTR       EQU 0x0222
PTRLO     EQU 0x0223
TEMP      EQU 0x0224
SQH       EQU 0x0225
SQM       EQU 0x0226
SQL       EQU 0x0227
DH        EQU 0x0228
DM        EQU 0x0229
DL        EQU 0x022A
          ORG/0x0400
; Build round(i*i/256) for -768 <= i < 768 using first differences.
; Starting at i=-768, square+128 = 090080, delta = 2*i+1 = FFFA01.
; The low and high byte tables are 0600 apart. Zero is at 0C00.
          LDA #0x09
          STA SQH
          CLRA
          STA SQM
          LDA #0x80
          STA SQL
          LDA #0xFF
          STA DH
          LDA #0xFA
          STA DM
          LDA #0x01
          STA DL
          LDX #0x0900
BUILD
          LDA SQM
          STA (X)
          LDA SQH
          STA (0x0600,X)
          LDA SQL
          ADDA DL
          STA SQL
          LDA SQM
          ADCA DM
          STA SQM
          LDA SQH
          ADCA DH
          STA SQH
          LDA DL
          ADDA #0x02
          STA DL
          LDA DM
          ADCA #0x00
          STA DM
          LDA DH
          ADCA #0x00
          STA DH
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
          LDX #0x0210
PARAMS
          JSR RX
          STA (X)
          INCX
          TEQX #0x0217
          JNE PARAMS
PIXEL
; Start at z1 = c. The first iteration is the first escape test.
          LDA CXH
          STA XHI
          LDA CXL
          STA XLO
          LDA CYH
          STA YHI
          LDA CYL
          STA YLO
          LDA #0x01
          STA ITER
LOOP
; Reject components outside [-2,3) before indexing the square table.
          LDA XHI
          ADDA #0x02
          CMPA #0x05
          JRUGE FAR
          ADDA #0x0A
          STA PTR
          LDA XLO
          STA PTRLO
          LDX PTR
          LDA (X)
          STA XXL
          LDA (0x0600,X)
          STA XXH
          LDA YHI
          ADDA #0x02
          CMPA #0x05
          JRUGE FAR
          ADDA #0x0A
          STA PTR
          LDA YLO
          STA PTRLO
          LDX PTR
          LDA (X)
          STA YYL
          ADDA XXL
          STA RL
          LDA (0x0600,X)
          STA YYH
          ADCA XXH
          STA RH
; Escape only for radius squared > 4. The point (-2,0) stays bounded.
          CMPA #0x04
          JRNC INSIDE
          JNE FAR
          LDA RL
          TEQA #0x00
          JEQ INSIDE
FAR
          LDA ITER
          JMP OUTPUT
INSIDE
          LDA ITER
          TEQA LIMIT
          JEQ BOUNDED
          INCA
          STA ITER
; Inside the circle, |x+y| <= sqrt(8), so this index fits the table.
          LDA XLO
          ADDA YLO
          STA PTRLO
          LDA XHI
          ADCA YHI
          ADDA #0x0C
          STA PTR
          LDX PTR
; Compute y' = (x+y)^2 - (x^2+y^2) + cy using complement plus carry.
          LDA RL
          NOTA
          SCF
          ADCA CYL
          STA YLO
          LDA RH
          NOTA
          ADCA CYH
          STA YHI
          LDA (X)
          ADDA YLO
          STA YLO
          LDA (0x0600,X)
          ADCA YHI
          STA YHI
; Compute x' = x^2 - y^2 + cx using the previous squares.
          LDA YYL
          NOTA
          SCF
          ADCA CXL
          STA XLO
          LDA YYH
          NOTA
          ADCA CXH
          STA XHI
          LDA XLO
          ADDA XXL
          STA XLO
          LDA XHI
          ADCA XXH
          STA XHI
          JMP LOOP
BOUNDED
          CLRA
OUTPUT
          JSR TX
          LDA CXL
          ADDA DX
          STA CXL
          LDA CXH
          ADCA #0x00
          STA CXH
          LDA WIDTH
          DECA
          STA WIDTH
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
          STA TEMP
WAITTX
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ WAITTX
          LDA TEMP
          STA 0x7400
          RTS
