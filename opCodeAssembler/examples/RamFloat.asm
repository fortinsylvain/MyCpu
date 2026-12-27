; Decimal floating point for MyCPU. Sign, exponent + 100, eight digits.
; U and V contain one leading carry digit, eight digits and two guards.
; Requests are op, ten bytes, ACK, ten bytes. Reply status then number.

; Start at MAIN to follow one transaction. The PC sends numeric bytes.
; MyCPU works in base 10, with one digit per byte. For example, -12.5
; is -1.2500000 times 10^1. Its sign is 1, stored exponent is 101,
; and the eight digit bytes are 1 2 5 0 0 0 0 0.
;
; RAM layout (hex)       sign   exp   carry   digits    guard digits
; U, also the result     0210   0211  0212    0213-1A   021B-1C
; V, the other operand   0220   0221  0222    0223-2A   022B-2C
; W holds a saved multiplier or quotient starting at 0231.
; U[0] is the extra digit before the leading digit U[1]. The decimal
; point sits between U[1] and U[2]. The same numbering applies to V.
; The two bytes 0206-0207 form a temporary 16-bit index, high byte first.
;
; Useful instructions when reading the loops
; LDA (base,X) reads memory at base + X. STA stores the accumulator.
; DECXL counts down the low byte of X. JNE repeats while it is nonzero.
; CMPA compares unsigned bytes. JRNC branches on less than, JRUGE on
; greater than or equal. The RAM variable CARRY is a decimal carry,
; separate from the CPU flag that CMPA changes.
OP        EQU 0x0048
TEMP      EQU 0x0049
COUNT     EQU 0x004A
CARRY     EQU 0x004B
INDEX     EQU 0x004C
TIMES     EQU 0x004D
DIGIT     EQU 0x004E
OUTBYTE   EQU 0x004F
USIGN     EQU 0x0010
UE        EQU 0x0011
U         EQU 0x0012
U1        EQU 0x0013
VSIGN     EQU 0x0020
VE        EQU 0x0021
V         EQU 0x0022
V1        EQU 0x0023
W         EQU 0x0030
STICKY    EQU 0x003E
BELOW     EQU 0x003F
; The loader calls 0400 with the UART at 19200 baud. Send ASCII F once
; so the PC knows that this program has taken control.
          ORG/0x0400
          LDA #0x46
          JSR TX

; Dispatch Q (quit), T/B (LCD rows) or an arithmetic operator.
; The PC sends only +, -, * and / as arithmetic commands.
MAIN
          JSR RX
          STA s.OP
          TEQA #0x51
          JEQ QUIT
          TEQA #0x54
          JEQ TOP
          TEQA #0x42
          JEQ BOTTOM
          LDX #0x0010

; Clear the digit arrays, guard digits and rounding flags. OP is below
; this region, so the requested operation survives the clear.
CLEAR
          CLRA
          STA (X)
          INCX
          TEQX #0x0040
          JNE CLEAR
          JSR RX
          STA s.USIGN
          JSR RX
          STA s.UE
          LDX #0x0013
; GET8 writes the eight digits at X. A period acknowledges the first
; operand before the PC sends the second, keeping bursts within the FIFO.
          JSR GET8
          JSR ACK
          JSR RX
          STA s.VSIGN
          JSR RX
          STA s.VE
          LDX #0x0023
          JSR GET8
          LDA s.OP
          TEQA #0x2F
          JEQ DIVIDE
          TEQA #0x2A
          JEQ MULTIPLY
          TEQA #0x2D
          JNE SUM
; For subtraction flip the sign of V. From here the same signed addition
; routine handles both a + b and a - b.
          LDA s.VSIGN
          XORA #0x01
          STA s.VSIGN
; Put larger magnitude in U before aligning and choosing sign.

; A zero operand needs special handling because zero uses exponent 100
; even when the other number is much smaller than one.
SUM
          LDA s.V1
          TEQA #0x00
          JEQ NORMAL
          LDA s.U1
          TEQA #0x00
          JEQ TAKEV
          LDA s.UE
          CMPA VE
          JEQ SAMEEXP
          JRNC SWAP
          JMP ALIGN

; When exponents match, compare the digits. Otherwise the larger
; exponent identifies the larger nonzero magnitude.
SAMEEXP
          JSR COMPARE
          JRUGE ALIGN

; Exchange sign, exponent, carry slot and eight digits. Guards are
; still zero. U now has the sign of the result unless it cancels to zero.
SWAP
          LDX #0x0000
SWAPLOOP
          LDA (0x0010,X)
          STA s.TEMP
          LDA (0x0020,X)
          STA (0x0010,X)
          LDA s.TEMP
          STA (0x0020,X)
          INCX
          TEQX #0x000B
          JNE SWAPLOOP

; Compute UE - VE as UE + (NOT VE + 1). The two biases cancel.
; For 12.5 + 0.75 the exponents differ by two. Shift 7.5000000 right
; twice to add 1.2500000 and 0.0750000 at the common exponent +1.
; At a gap of eleven or more even the guard positions are out of reach.
ALIGN
          LDA s.VE
          NOTA
          INCA
          ADDA UE
          STA s.COUNT
          TEQA #0x00
          JEQ COMBINE
          CMPA #0x0B
          JRUGE IGNORE

; Remember any nonzero digit that falls off the right. This matters
; when subtracting a value slightly larger than half a rounding unit.
ALIGNLOOP
          LDA s.0x2C
          TEQA #0x00
          JEQ SHIFTIN
          STA s.STICKY
SHIFTIN
          LDX #0x000A

; Copy V[9] to V[10] first, finishing with zero from V[0] to V[1].
; Copying in the opposite order would overwrite digits still needed.
VRIGHT
          LDA (0x0021,X)
          STA (0x0022,X)
          DECXL
          JNE VRIGHT
          LDA s.COUNT
          DECA
          STA s.COUNT
          JNE ALIGNLOOP

; Equal signs add magnitudes. Opposite signs subtract V from U.
; BELOW records that a discarded tail makes the exact difference smaller.
COMBINE
          LDA s.USIGN
          TEQA VSIGN
          JEQ PLUS
          LDA s.STICKY
          STA s.BELOW
          JSR SUBDIG
          JMP NORMAL
PLUS
          JSR ADDDIG
IGNORE
          JMP NORMAL

; U was zero. Copy the sign and exponent, then use 0 + V for the digits.
TAKEV
          LDA s.VSIGN
          STA s.USIGN
          LDA s.VE
          STA s.UE
          JSR ADDDIG
          JMP NORMAL
; Horner product, processing the least significant multiplier digit first.

; A negative result requires exactly one negative operand. The stored
; product exponent is UE + VE - 100. Adding 9C hex is subtracting 100
; in an eight-bit register. SAVEU copies U[1..8] to W and clears U.
MULTIPLY
          JSR SIGN
          LDA s.UE
          ADDA VE
          ADDA #0x9C
          STA s.UE
          LDX #0x0008
SAVEU
          LDA (0x0012,X)
          STA (0x0030,X)
          CLRA
          STA (0x0012,X)
          DECXL
          JNE SAVEU
          LDA #0x08
          STA s.INDEX

; Read W[INDEX] through X. Each digit specifies how many times to add V.
; For a multiplier 1.2, the last two useful passes add V twice, shift
; that sum right one decimal place, then add V once to get 1.2 times V.
MULNEXT
          LDA s.INDEX
          STA s.0x47
          CLRA
          STA s.0x46
          LDX s.0x46
          LDA (0x0030,X)
          STA s.TIMES
          TEQA #0x00
          JEQ MULDONE
MULLOOP
          JSR ADDDIG
          LDA s.TIMES
          DECA
          STA s.TIMES
          JNE MULLOOP

; Shift only between digits. After the leading digit, NORMAL handles
; any extra digit left in U[0] by a product of ten or greater.
MULDONE
          LDA s.INDEX
          DECA
          STA s.INDEX
          JEQ NORMAL
          JSR RIGHT
          JMP MULNEXT
SIGN
          LDA s.VSIGN
          TEQA USIGN
          JEQ POS
          LDA #0x01
          STA s.USIGN
          RTS
POS
          CLRA
          STA s.USIGN
          RTS
; Long division. The remainder in U stays below ten times V.

; Test the divisor first so 0 / 0 also reports division by zero.
; UE - VE + 100 is UE + (NOT VE) + 101. If U < V, multiply U by ten
; and decrease the exponent so the first quotient digit is nonzero.
DIVIDE
          LDA s.V1
          TEQA #0x00
          JEQ DIVZERO
          LDA s.U1
          TEQA #0x00
          JEQ ZERO
          JSR SIGN
          LDA s.VE
          NOTA
          ADDA #0x65
          ADDA UE
          STA s.UE
          JSR COMPARE
          JRUGE DIVSTART
          JSR LEFT
          LDA s.UE
          DECA
          STA s.UE

; Build nine quotient digits in W, eight to keep and one for rounding.
DIVSTART
          CLRA
          STA s.0x46
          LDA #0x01
          STA s.0x47

; Count successful subtractions for one digit. For 1 / 3 the adjusted
; first dividend is 10. Three subtractions leave 1. Shifting that
; remainder left gives 10 again, so the next digit is also 3.
DIVNEXT
          CLRA
          STA s.DIGIT
DIVLOOP
          JSR COMPARE
          JRNC STORE
          JSR SUBDIG
          LDA s.DIGIT
          INCA
          STA s.DIGIT
          JMP DIVLOOP

; The digit routines use X themselves. Reload the output index from
; 0206-0207 and save the incremented index before shifting the remainder.
STORE
          LDX s.0x46
          LDA s.DIGIT
          STA (0x0030,X)
          INCX
          STX 0x0046
          TEQX #0x000A
          JEQ QUOTIENT
          JSR LEFT
          JMP DIVNEXT

; Replace the remainder with W[1..9]. The exponent is already adjusted.
QUOTIENT
          CLRA
          STA s.U
          LDX #0x0009
QCOPY
          LDA (0x0030,X)
          STA (0x0012,X)
          DECXL
          JNE QCOPY
          JMP ROUND
; Compare most significant first. C=1 means U >= V.
COMPARE
          LDX #0x0000

; The first unequal pair decides the comparison. Equal arrays reach
; SCF explicitly, so the caller can always use the carry flag.
CMPLOOP
          LDA (0x0022,X)
          STA s.TEMP
          LDA (0x0012,X)
          CMPA TEMP
          JNE CMPEND
          INCX
          TEQX #0x000B
          JNE CMPLOOP
          SCF
CMPEND
          RTS
; Base ten addition. Subtraction adds the ten's complement.
ADDDIG
          CLRA
          STA s.CARRY
          STA s.COUNT
          JMP DIGITS

; Start with carry one and replace each V digit by 9 - V. For the
; units of 52 - 27 this gives 2 + (9 - 7) + 1 = 5. The tens give
; 5 + (9 - 2) + 0 = 12. Keep 2 and discard the final carry to get 25.
SUBDIG
          LDA #0x01
          STA s.CARRY
          STA s.COUNT

; X runs from 11 to 1. The bases are one byte before U and V, so
; the loop visits digit 10 through digit 0, least significant first.
; COUNT selects ordinary (0) or complemented (1) digits.
DIGITS
          LDX #0x000B
DLOOP
          LDA s.COUNT
          TEQA #0x00
          JEQ POSDIG
; The subtraction path computes 9 - digit by adding 10 to NOT digit.
          LDA (0x0021,X)
          NOTA
          ADDA #0x0A
          JMP COMMDIG
POSDIG
          LDA (0x0021,X)

; Add the incoming decimal carry and the U digit. A sum of 10..19
; needs a carry of one. Adding F6 hex subtracts ten modulo 256.
COMMDIG
          ADDA CARRY
          STA s.TEMP
          LDA (0x0011,X)
          ADDA TEMP
          CMPA #0x0A
          JRNC SMALL
          ADDA #0xF6
          STA (0x0011,X)
          LDA #0x01
          JMP SETC
SMALL
          STA (0x0011,X)
          CLRA
SETC
          STA s.CARRY
          DECXL
          JNE DLOOP
          RTS

; Divide the digit array by ten, moving the extra leading digit into
; U[1]. The caller decides whether the exponent also needs to change.
RIGHT
          LDX #0x000A
RSHIFT
          LDA (0x0011,X)
          STA (0x0012,X)
          DECXL
          JNE RSHIFT
          CLRA
          STA s.U
          RTS

; Multiply the digit array by ten. Copy from left to right and insert
; a zero at the right edge.
LEFT
          LDX #0x0000
LSHIFT
          LDA (0x0013,X)
          STA (0x0012,X)
          INCX
          TEQX #0x000A
          JNE LSHIFT
          CLRA
          STA s.0x1C
          RTS

; For 9 + 3 the digits start with 12. Shift right to 1.2 and increment
; the exponent. Subtraction can instead leave leading zeroes.
NORMAL
          LDA s.U
          TEQA #0x00
          JEQ CHECKLEAD
          JSR RIGHT
          LDA s.UE
          INCA
          STA s.UE
          JMP ROUND

; Check for exact cancellation before shifting. An all-zero array
; would otherwise keep shifting forever.
CHECKLEAD
          LDX #0x0013
SCAN
          LDA (X)
          TEQA #0x00
          JNE FOUND
          INCX
          TEQX #0x001D
          JNE SCAN
          JMP ZERO

; Each left shift costs one exponent step. For example 1.2 - 1.1
; leaves 0.1, which normalizes to 1.0 times 10^-1.
FOUND
          LDA s.U1
          TEQA #0x00
          JNE ROUND
          JSR LEFT
          LDA s.UE
          DECA
          STA s.UE
          JMP FOUND
; Round to nearest, with ties away from zero.

; 021B is the first omitted digit. Below five we can keep all eight
; digits unchanged. At exactly five, check for a discarded subtraction tail.
ROUND
          LDA s.0x1B
          CMPA #0x05
          JRNC RANGE
; If alignment discarded a nonzero tail of the subtrahend, a stored
; halfway result is actually just below the rounding boundary.
          JNE ROUNDUP
          LDA s.0x1C
          TEQA #0x00
          JNE ROUNDUP
          LDA s.BELOW
          TEQA #0x00
          JNE RANGE
ROUNDUP
          LDX #0x0008

; Increment from the right. Each 9 becomes 0 and passes a carry left.
; If all eight digits were 9, return 1.0000000 with exponent increased.
PROPAGATE
          LDA (0x0012,X)
          INCA
          TEQA #0x0A
          JNE RSTORE
          CLRA
          STA (0x0012,X)
          DECXL
          JNE PROPAGATE
          LDA #0x01
          STA s.U1
          LDA s.UE
          INCA
          STA s.UE
          JMP RANGE
RSTORE
          STA (0x0012,X)

; Biased exponents 51 through 149 represent -49 through +49 inclusive.
; Check after rounding because rounding can increase the exponent.
RANGE
          LDA s.UE
          CMPA #0x33
          JRNC UNDER
          CMPA #0x96
          JRUGE OVER
          JMP SEND
ZERO
          CLRA
          STA s.USIGN
          LDA #0x64
          STA s.UE

; Success is a period followed by sign, biased exponent and eight digits.
; Skip the internal carry slot and both guards when sending the result.
SEND
          JSR ACK
          LDA s.USIGN
          JSR TX
          LDA s.UE
          JSR TX
          LDX #0x0013
SLOOP
          LDA (X)
          JSR TX
          INCX
          TEQX #0x001B
          JNE SLOOP
          JMP MAIN

; Errors are single ASCII bytes U (underflow), O (overflow), Z (zero
; divisor). The host expects no numeric payload after an error.
UNDER
          LDA #0x55
          JMP ERROR
OVER
          LDA #0x4F
          JMP ERROR
DIVZERO
          LDA #0x5A
ERROR
          JSR TX
          JMP MAIN
GET8
          LDA #0x08
          STA s.COUNT
GLOOP
          JSR RX
          STA (X)
          INCX
          LDA s.COUNT
          DECA
          STA s.COUNT
          JNE GLOOP
          RTS

; LCD row addresses are 00 and 40 hex. Bit 7 sets the LCD address.
; The PC sends exactly 16 printable characters after the first ACK.
TOP
          LDA #0x80
          JMP ROW
BOTTOM
          LDA #0xC0
ROW
          STA 0x7C00
          LDA #0x10
          STA s.COUNT
          JSR ACK
CHAR
          JSR RX
          STA 0x7C01
          LDA s.COUNT
          DECA
          STA s.COUNT
          JNE CHAR
          JSR ACK
          JMP MAIN

; Acknowledge Q and return through the loader's original JSR.
QUIT
          JSR ACK
          RTS

; Poll UART line status bit 0 until a received byte is available.
RX
          LDA 0x7405
          ANDA #0x01
          TEQA #0x00
          JEQ RX
          LDA 0x7400
          RTS
ACK
          LDA #0x2E

; Save A because polling the UART overwrites it. Bit 5 means the
; transmitter holding register is empty. Restore the byte and send it.
TX
          STA s.OUTBYTE
WAITTX
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ WAITTX
          LDA s.OUTBYTE
          STA 0x7400
          RTS
