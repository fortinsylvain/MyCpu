; MyCPU Chess. The board generates moves, checks legality and searches.
; Search: iterative deepening alpha-beta with a capture search at the leaves.
; Squares are rank*16+file inside one page with a border, so any step off the
; board lands on a border byte. Many operands are patched in place because
; MyCPU has no absolute AND/XOR, and indexed loads cost twice a patched one.
; Commands: P position, L legal moves, M move, G think, S stop, Q quit.
RBR       EQU 0x7400
LSR       EQU 0x7405
LCDCMD    EQU 0x7C00
LCDDATA   EQU 0x7C01
SQOF      EQU 0x0000  ; [id] square, 80 = captured. Ids are 10-2F, so it takes 0x0010-0x002F
BOARD     EQU 0x2000  ; [square] 0 empty, 40 border, 10-1F white id, 20-2F black id
TYPE      EQU 0x0300  ; [id] 1-6 = P N B R Q K, +8 = may still castle
KILL      EQU 0x0340  ; [ply*2] quiet move that refuted the previous one
QSTACK    EQU 0x1800  ; quiet moves: from, to
CSTACK    EQU 0x1C00  ; captures: order, from, to
FRAMES    EQU 0x1E00
; Page 0: LDA, STA and LDX use the short instructions for these
; One search node. SAVE and LOAD copy these 27 bytes when changing ply.
NODEVARS  EQU 0x0030
ALPHA     EQU 0x0030
BETA      EQU 0x0032
SCORE     EQU 0x0034  ; 8000 = equal, side to move, 1 unit = 5 centipawns
DEPTH     EQU 0x0036
EPSQ      EQU 0x0037
INCHK     EQU 0x0038
LEGAL     EQU 0x0039
CB        EQU 0x003A
CE        EQU 0x003C
QC        EQU 0x003E
QE        EQU 0x0040
FROM      EQU 0x0042
TO        EQU 0x0043
ID        EQU 0x0044
OT        EQU 0x0045  ; type before the move
CAPID     EQU 0x0046
CAPSQ     EQU 0x0047
SPEC      EQU 0x0048  ; castling: 2 king side, 6 queen side
QLVL      EQU 0x0049  ; 1 below the first capture of a capture search
LT        EQU 0x004A  ; square the last move went to
; Shared scratch
FP        EQU 0x004B
PLY       EQU 0x004D
SIDE      EQU 0x004E  ; 10 white, 20 black
GENSIDE   EQU 0x004F
NT        EQU 0x0050  ; type after the move
VCAP      EQU 0x0051
TFROM     EQU 0x0052
NEW       EQU 0x0053
NEWEP     EQU 0x0055
VAL       EQU 0x0056
KCF       EQU 0x0058
QONLY     EQU 0x0059
CHECKIT   EQU 0x005A
PROMO     EQU 0x005B
TXT       EQU 0x005C
T1        EQU 0x005D
T2        EQU 0x005E
T3        EQU 0x005F
ASQ       EQU 0x0060
BP        EQU 0x0061
MF        EQU 0x0063
MT        EQU 0x0064
LMODE     EQU 0x0065
MAXD      EQU 0x0066
SEED      EQU 0x0067
AVF       EQU 0x0068
AVT       EQU 0x0069
IDEPTH    EQU 0x006A
BESTF     EQU 0x006B
BESTT     EQU 0x006C
BESTS     EQU 0x006D
NODES     EQU 0x006F
STOPPED   EQU 0x0072
PHASE     EQU 0x0073
ROOTS     EQU 0x0074
WCNT      EQU 0x0076
BCNT      EQU 0x0077
          ORG/0x0400
          JMP START
RX
          LDA LSR
          ANDA #0x01
          TEQA #0x00
          JEQ RX
          LDA RBR
          RTS
TX
          STA s.TXT
TXW
          LDA LSR
          ANDA #0x20
          TEQA #0x00
          JEQ TXW
          LDA s.TXT
          STA RBR
          RTS
; Print the string at X on LCD row A
LCD
          STA LCDCMD
LCD1
          LDA (X)
          TEQA #0x00
          JEQ LCD2
          STA LCDDATA
          INCX
          JMP LCD1
LCD2
          RTS
; Square A as text, e.g. e4
LCDSQ
          STA s.T1
          ANDA #0x07
          ADDA #0x61
          STA LCDDATA
          LDA s.T1
          SRLA
          SRLA
          SRLA
          SRLA
          ADDA #0x31
          STA LCDDATA
          RTS
TITLE
          .ASCII "  MyCPU Chess   "
YOURS
          .ASCII "Your move       "
THINK
          .ASCII "Thinking        "
; Rays share one list: rook 0-3, bishop 4-7. Queen and king use all eight.
RAYS
          DB 0x10
          DB 0x01
          DB 0xF0
          DB 0xFF
          DB 0x0F
          DB 0x11
          DB 0xEF
          DB 0xF1
          DB 0x00
ROOKS
          DB 0x10
          DB 0x01
          DB 0xF0
          DB 0xFF
          DB 0x00
LEAPS
          DB 0x0E
          DB 0x12
          DB 0x1F
          DB 0x21
          DB 0xEE
          DB 0xF2
          DB 0xDF
          DB 0xE1
          DB 0x00
; Side to move changes. Patch the square mirror used by the value tables.
FLIP
          LDA s.SIDE
          XORA #0x30
          STA s.SIDE
          LDA 0x1072
          XORA #0x70
          STA 0x1072
          LDA 0x0F82
          XORA #0x70
          STA 0x0F82
          RTS
          ORG/0x0500
VALUES
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x36
          DB 0x38
          DB 0x3A
          DB 0x3A
          DB 0x3A
          DB 0x3A
          DB 0x38
          DB 0x36
          DB 0x15
          DB 0x16
          DB 0x16
          DB 0x10
          DB 0x10
          DB 0x16
          DB 0x16
          DB 0x15
          DB 0x38
          DB 0x3C
          DB 0x40
          DB 0x41
          DB 0x41
          DB 0x40
          DB 0x3C
          DB 0x38
          DB 0x15
          DB 0x13
          DB 0x13
          DB 0x14
          DB 0x14
          DB 0x13
          DB 0x13
          DB 0x15
          DB 0x3A
          DB 0x41
          DB 0x42
          DB 0x43
          DB 0x43
          DB 0x42
          DB 0x41
          DB 0x3A
          DB 0x14
          DB 0x14
          DB 0x15
          DB 0x18
          DB 0x18
          DB 0x15
          DB 0x14
          DB 0x14
          DB 0x3A
          DB 0x40
          DB 0x43
          DB 0x44
          DB 0x44
          DB 0x43
          DB 0x40
          DB 0x3A
          DB 0x16
          DB 0x16
          DB 0x17
          DB 0x19
          DB 0x19
          DB 0x17
          DB 0x16
          DB 0x16
          DB 0x3A
          DB 0x41
          DB 0x43
          DB 0x44
          DB 0x44
          DB 0x43
          DB 0x41
          DB 0x3A
          DB 0x18
          DB 0x18
          DB 0x19
          DB 0x1A
          DB 0x1A
          DB 0x19
          DB 0x18
          DB 0x18
          DB 0x3A
          DB 0x40
          DB 0x42
          DB 0x43
          DB 0x43
          DB 0x42
          DB 0x40
          DB 0x3A
          DB 0x20
          DB 0x20
          DB 0x20
          DB 0x20
          DB 0x20
          DB 0x20
          DB 0x20
          DB 0x20
          DB 0x38
          DB 0x3C
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x3C
          DB 0x38
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x14
          DB 0x36
          DB 0x38
          DB 0x3A
          DB 0x3A
          DB 0x3A
          DB 0x3A
          DB 0x38
          DB 0x36
          DB 0x3E
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x3E
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x65
          DB 0x65
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x40
          DB 0x43
          DB 0x42
          DB 0x42
          DB 0x42
          DB 0x42
          DB 0x43
          DB 0x40
          DB 0x63
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x63
          DB 0x40
          DB 0x44
          DB 0x44
          DB 0x44
          DB 0x44
          DB 0x44
          DB 0x44
          DB 0x40
          DB 0x63
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x63
          DB 0x40
          DB 0x42
          DB 0x44
          DB 0x44
          DB 0x44
          DB 0x44
          DB 0x42
          DB 0x40
          DB 0x63
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x63
          DB 0x40
          DB 0x43
          DB 0x43
          DB 0x44
          DB 0x44
          DB 0x43
          DB 0x43
          DB 0x40
          DB 0x63
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x63
          DB 0x40
          DB 0x42
          DB 0x43
          DB 0x44
          DB 0x44
          DB 0x43
          DB 0x42
          DB 0x40
          DB 0x63
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x63
          DB 0x40
          DB 0x42
          DB 0x42
          DB 0x42
          DB 0x42
          DB 0x42
          DB 0x42
          DB 0x40
          DB 0x65
          DB 0x66
          DB 0x66
          DB 0x66
          DB 0x66
          DB 0x66
          DB 0x66
          DB 0x65
          DB 0x3E
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x40
          DB 0x3E
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0x64
          DB 0xB0
          DB 0xB2
          DB 0xB2
          DB 0xB3
          DB 0xB3
          DB 0xB2
          DB 0xB2
          DB 0xB0
          DB 0x2C
          DB 0x2E
          DB 0x2A
          DB 0x28
          DB 0x28
          DB 0x2A
          DB 0x2E
          DB 0x2C
          DB 0xB2
          DB 0xB4
          DB 0xB5
          DB 0xB4
          DB 0xB4
          DB 0xB4
          DB 0xB4
          DB 0xB2
          DB 0x2C
          DB 0x2C
          DB 0x28
          DB 0x28
          DB 0x28
          DB 0x28
          DB 0x2C
          DB 0x2C
          DB 0xB2
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB4
          DB 0xB2
          DB 0x26
          DB 0x24
          DB 0x24
          DB 0x24
          DB 0x24
          DB 0x24
          DB 0x24
          DB 0x26
          DB 0xB4
          DB 0xB4
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB4
          DB 0xB3
          DB 0x24
          DB 0x22
          DB 0x22
          DB 0x20
          DB 0x20
          DB 0x22
          DB 0x22
          DB 0x24
          DB 0xB3
          DB 0xB4
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB4
          DB 0xB3
          DB 0x22
          DB 0x20
          DB 0x20
          DB 0x1E
          DB 0x1E
          DB 0x20
          DB 0x20
          DB 0x22
          DB 0xB2
          DB 0xB4
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB5
          DB 0xB4
          DB 0xB2
          DB 0x22
          DB 0x20
          DB 0x20
          DB 0x1E
          DB 0x1E
          DB 0x20
          DB 0x20
          DB 0x22
          DB 0xB2
          DB 0xB4
          DB 0xB4
          DB 0xB4
          DB 0xB4
          DB 0xB4
          DB 0xB4
          DB 0xB2
          DB 0x22
          DB 0x20
          DB 0x20
          DB 0x1E
          DB 0x1E
          DB 0x20
          DB 0x20
          DB 0x22
          DB 0xB0
          DB 0xB2
          DB 0xB2
          DB 0xB3
          DB 0xB3
          DB 0xB2
          DB 0xB2
          DB 0xB0
          DB 0x22
          DB 0x20
          DB 0x20
          DB 0x1E
          DB 0x1E
          DB 0x20
          DB 0x20
          DB 0x22
          DB 0x1E
          DB 0x22
          DB 0x22
          DB 0x22
          DB 0x22
          DB 0x22
          DB 0x22
          DB 0x1E
          DB 0x00
          DB 0x00
          DB 0x08
          DB 0x80
          DB 0x88
          DB 0x00
          DB 0x08
          DB 0x00
          DB 0x22
          DB 0x22
          DB 0x28
          DB 0x28
          DB 0x28
          DB 0x28
          DB 0x22
          DB 0x22
          DB 0x00
          DB 0x05
          DB 0x05
          DB 0x05
          DB 0x05
          DB 0x06
          DB 0x06
          DB 0x00
          DB 0x22
          DB 0x26
          DB 0x2C
          DB 0x2E
          DB 0x2E
          DB 0x2C
          DB 0x26
          DB 0x22
          DB 0x00
          DB 0x00
          DB 0x03
          DB 0x03
          DB 0x05
          DB 0x09
          DB 0x00
          DB 0x00
          DB 0x22
          DB 0x26
          DB 0x2E
          DB 0x30
          DB 0x30
          DB 0x2E
          DB 0x26
          DB 0x22
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x22
          DB 0x26
          DB 0x2E
          DB 0x30
          DB 0x30
          DB 0x2E
          DB 0x26
          DB 0x22
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x22
          DB 0x26
          DB 0x2C
          DB 0x2E
          DB 0x2E
          DB 0x2C
          DB 0x26
          DB 0x22
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x22
          DB 0x24
          DB 0x26
          DB 0x28
          DB 0x28
          DB 0x26
          DB 0x24
          DB 0x22
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x1E
          DB 0x20
          DB 0x22
          DB 0x24
          DB 0x24
          DB 0x22
          DB 0x20
          DB 0x1E
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
VALUES2   EQU 0x0600
; Rows 88, 98 and A8 of the second page are indexed by piece type.
START
          LDX #0x0449
          LDA #0x80
          JSR LCD
          CLRA
          STA s.GENSIDE
          STA 0x1072
          LDA #0x70
          STA 0x0F82
          LDA #0x10
          STA s.SIDE
          LDA #0x43
          JSR TX
IDLE
          LDX #0x045A
          LDA #0xC0
          JSR LCD
IDLE1
          JSR RX
          TEQA #0x50
          JEQ SETUP
          TEQA #0x4C
          JEQ LIST
          TEQA #0x4D
          JEQ PLAY
          TEQA #0x47
          JEQ GO
          TEQA #0x51
          JNE IDLE1
          LDA #0x04
          JSR TX
          RTS
; P + 64 squares (a1, b1 ... h8), side, en passant square.
; A period before every 8 squares paces the host inside the UART FIFO.
SETUP
          CLRA
          STA TYPE
          LDX #0x2000
SET1
          LDA #0x40
          STA (X)
          INCX
          TEQX #0x2100
          JNE SET1
          LDX #0x0010
SET2
          LDA #0x80
          STA (X)
          INCX
          TEQX #0x0030
          JNE SET2
          LDA #0x11
          STA s.WCNT
          LDA #0x21
          STA s.BCNT
          CLRA
          STA s.ASQ
SET3
          LDA s.ASQ
          ANDA #0x07
          TEQA #0x00
          JNE SET4
          LDA #0x2E
          JSR TX
SET4
          JSR RX
          STA s.T1
          TEQA #0x00
          JEQ SETPUT
          ANDA #0x07
          TEQA #0x06
          JNE SET5
          LDA s.T1
          ANDA #0x30
          JMP SETID
SET5
          LDA s.T1
          ANDA #0x10
          TEQA #0x00
          JEQ SETBLK
          LDA s.WCNT
          INCA
          STA s.WCNT
          DECA
          JMP SETID
SETBLK
          LDA s.BCNT
          INCA
          STA s.BCNT
          DECA
SETID
          STA 0x07B9
          STA 0x07C0
          STA s.T2
          LDA s.ASQ
SETS
          STA SQOF
          LDA s.T1
          ANDA #0x0F
SETT
          STA TYPE
          LDA s.T2
SETPUT
          STA s.T2
          LDA s.ASQ
          STA 0x07CE
          LDA s.T2
SETB
          STA BOARD
          LDA s.ASQ
          INCA
          STA s.ASQ
          ANDA #0x08
          TEQA #0x00
          JEQ SET3
          LDA s.ASQ
          ADDA #0x08
          STA s.ASQ
          TEQA #0x80
          JNE SET3
          JSR RX
          TEQA SIDE
          JEQ SET6
          JSR FLIP
SET6
          JSR RX
          STA s.EPSQ
          LDA #0x2E
          JSR TX
          JMP IDLE1
; L lists legal moves as from,to pairs, then FF and the check flag.
LIST
          CLRA
          STA s.LMODE
          JMP ROOT
; M from to promotion. Y if legal, otherwise N.
PLAY
          JSR RX
          STA s.MF
          JSR RX
          STA s.MT
          JSR RX
          STA s.PROMO
          LDA #0x01
          STA s.LMODE
ROOT
          CLRA
          STA s.PLY
          STA s.QONLY
          LDX #0x1800
          STX QE
          STX QC
          LDX #0x1C00
          STX CE
          STX CB
          LDA s.SIDE
          JSR KINGSAFE
          STA s.INCHK
          JSR GEN
ROOT1
          JSR PICK
          TEQA #0x00
          JEQ ROOTEND
          LDA s.LMODE
          TEQA #0x00
          JEQ ROOT2
          LDA s.FROM
          TEQA MF
          JNE ROOT1
          LDA s.TO
          TEQA MT
          JNE ROOT1
ROOT2
          JSR PREP
          JSR MAKE
          JSR ILLEGAL
          TEQA #0x00
          JEQ ROOT3
          JSR UNMAKE
          JMP ROOT1
ROOT3
          LDA s.LMODE
          TEQA #0x00
          JNE ROOT4
          JSR UNMAKE
          LDA s.FROM
          JSR TX
          LDA s.TO
          JSR TX
          JMP ROOT1
ROOT4
          JSR FLIP
          LDA s.NEWEP
          STA s.EPSQ
          LDA #0x59
          JSR TX
          JMP IDLE1
ROOTEND
          LDA s.LMODE
          TEQA #0x00
          JNE ROOTNO
          LDA #0xFF
          JSR TX
          LDA s.INCHK
          JSR TX
          JMP IDLE1
ROOTNO
          LDA #0x4E
          JSR TX
          JMP IDLE1
; G depth seed avoidfrom avoidto
; Progress: i depth from to score(2). Result: b from to score(2) nodes(3).
GO
          JSR RX
          STA s.MAXD
          JSR RX
          STA s.SEED
          JSR RX
          STA s.AVF
          JSR RX
          STA s.AVT
          LDX #0x046B
          LDA #0xC0
          JSR LCD
          LDA #0x05
          STA s.PROMO
          JSR EVAL
          CLRA
          STA s.NODES
          STA s.0x70
          STA s.0x71
          STA s.STOPPED
          STA s.PLY
          LDX #0x0340
GO1
          CLRA
          STA (X)
          INCX
          TEQX #0x0380
          JNE GO1
          LDA #0xFF
          STA s.BESTF
          LDA #0x01
          STA s.IDEPTH
          LDX s.SCORE
          STX ROOTS
ITER
          LDX #0x0100
          STX ALPHA
          LDX #0xFF00
          STX BETA
          LDX s.ROOTS
          STX SCORE
          LDX #0x1800
          STX QE
          LDX #0x1C00
          STX CE
          LDX #0x1E00
          STX FP
          CLRA
          STA s.QLVL
          LDA s.IDEPTH
          STA s.DEPTH
          JMP NODE
ITERDONE
          LDA s.STOPPED
          TEQA #0x00
          JNE GOEND
; A forced mate will not improve with more depth.
          LDA s.BESTS
          CMPA #0xE0
          JRUGE GOEND1
          CMPA #0x20
          JRNC GOEND1
          LDA s.IDEPTH
          TEQA MAXD
          JEQ GOEND
          INCA
          STA s.IDEPTH
          JMP ITER
GOEND1
          JMP GOEND
GOEND
          LDX s.ROOTS
          STX SCORE
          LDA #0x62
          JSR TX
          LDX #0x006B
SENDB
          LDA (X)
          JSR TX
          INCX
          TEQX #0x0072
          JNE SENDB
          LDA #0x80
          STA LCDCMD
          LDX #0x0974
          JSR LCD1
          LDA s.BESTF
          JSR LCDSQ
          LDA s.BESTT
          JSR LCDSQ
          JMP IDLE
MYMOVE
          .ASCII "I play      "
; ---------------------------------------------------------------- search
NODE
          LDA s.0x71
          INCA
          STA s.0x71
          JNE NODE1
          LDA s.0x70
          INCA
          STA s.0x70
          JNE NODE1
          LDA s.NODES
          INCA
          STA s.NODES
NODE1
          LDA LSR
          ANDA #0x01
          TEQA #0x00
          JEQ NODE2
          LDA RBR
          TEQA #0x53
          JNE NODE2
          LDA s.BESTF
          TEQA #0xFF
          JEQ NODE2             ; no move yet, finish the first one
          STA s.STOPPED
          JMP ABORT
NODE2
          LDX s.QE
          STX QC
          LDX s.CE
          STX CB
          CLRA
          STA s.LEGAL
          STA s.QONLY
          STA s.INCHK
          LDA s.DEPTH
          TEQA #0x00
          JNE FULL
; Leaf: the side to move may stop capturing and accept the current score.
          LDA s.SCORE
          CMPA BETA
          JRNC Y_1
          JNE N_1
          LDA s.0x35
          CMPA 0x0033
          JRUGE N_1
Y_1
          JMP LEAF1
N_1
          JMP LEAFCUT
LEAF1
          LDA s.ALPHA
          CMPA SCORE
          JRNC Y_2
          JNE N_2
          LDA s.0x31
          CMPA 0x0035
          JRUGE N_2
Y_2
          JMP LEAF2
N_2
          JMP LEAF3
LEAF2
          LDX s.SCORE
          STX ALPHA
LEAF3
          LDA s.PLY
          CMPA #0x0E
          JRUGE LEAFX
          LDA s.CE
          CMPA #0x1D
          JRUGE LEAFX
; Later captures only answer on the same square. Stop early if none can.
          LDA s.QLVL
          TEQA #0x00
          JEQ LEAF4
          LDA s.SIDE
          XORA #0x30
          STA s.SIDE
          LDA s.LT
          JSR ATTACKED
          STA s.T2
          LDA s.SIDE
          XORA #0x30
          STA s.SIDE
          LDA s.T2
          TEQA #0x00
          JEQ RETURN
LEAF4
          LDA #0x01
          STA s.QONLY
          JMP GENERATE
LEAFX
          JMP RETURN
LEAFCUT
          LDX s.SCORE
          STX ALPHA
          JMP RETURN
FULL
          LDA s.SIDE
          JSR KINGSAFE
          STA s.INCHK
          LDA s.QE
          CMPA #0x1B
          JRUGE FULLQ
          LDA s.DEPTH
          TEQA #0x01
          JNE GENERATE
          LDA s.PLY
          CMPA #0x02
          JRNC FULL1
          LDA s.INCHK
          TEQA #0x00
          JNE GENERATE
; One ply left: if the best quiet gain cannot reach alpha, skip quiet moves.
          LDA s.0x35
          ADDA #0x0E
          STA s.0x54
          LDA s.SCORE
          ADCA #0x00
          STA s.NEW
          LDA s.ALPHA
          CMPA NEW
          JRNC Y_3
          JNE N_3
          LDA s.0x31
          CMPA 0x0054
          JRUGE N_3
Y_3
          JMP GENERATE
N_3
          LDA #0x01
          STA s.LEGAL
FULLQ
          LDA #0x01
          STA s.QONLY
FULL1
GENERATE
          JSR GEN
          LDA s.KCF
          TEQA #0x00
          JNE RETKING
          LDA s.QONLY
          TEQA #0x00
          JNE NEXT
          JSR HINT
NEXT
          JSR PICK
          TEQA #0x00
          JEQ NOMORE
          JSR PREP
          LDA s.DEPTH
          TEQA #0x00
          JEQ NEXTQ
; Decide whether this move needs an explicit legality test. Other illegal
; moves are caught one ply later when the king can be captured.
          LDA s.INCHK
          TEQA #0x00
          JNE TESTED
          LDA s.NT
          TEQA #0x06
          JEQ TESTED
          LDA s.PLY
          TEQA #0x00
          JEQ TESTED
          TEQA #0x01
          JNE UNTESTED
          LDA s.LEGAL
          TEQA #0x00
          JNE UNTESTED
TESTED
          JSR MAKE
          JSR ILLEGAL
          TEQA #0x00
          JEQ TESTED1
          JSR UNMAKE
          JMP NEXT
TESTED1
          LDA #0x01
          STA s.LEGAL
          LDA s.DEPTH
          TEQA #0x01
          JNE DESCEND
          LDA s.ALPHA
          CMPA NEW
          JRNC Y_4
          JNE N_4
          LDA s.0x31
          CMPA 0x0054
          JRUGE N_4
Y_4
          JMP DESCEND
N_4
          JSR UNMAKE
          JMP NEXT
UNTESTED
          LDA s.DEPTH
          TEQA #0x01
          JNE GOMAKE
          LDA s.ALPHA
          CMPA NEW
          JRNC Y_5
          JNE N_5
          LDA s.0x31
          CMPA 0x0054
          JRUGE N_5
Y_5
          JMP GOMAKE
N_5
          LDA #0x01
          STA s.LEGAL
          JMP NEXT
; Capture search: skip moves that cannot reach alpha, and captures that
; give up a bigger piece to a pawn.
NEXTQ
          LDA s.ALPHA
          CMPA NEW
          JRNC Y_6
          JNE N_6
          LDA s.0x31
          CMPA 0x0054
          JRUGE N_6
Y_6
          JMP NEXTQ1
N_6
          JMP NEXT
NEXTQ1
          LDA s.QLVL
          TEQA #0x00
          JEQ NEXTQ4
          LDA s.TO
          TEQA LT
          JNE NEXT
NEXTQ4
          LDA s.VCAP
          ADDA #0x08
          CMPA TFROM
          JRUGE GOMAKE1
          LDA s.SIDE
          XORA #0x30
          STA 0x0DC1
          TEQA #0x10
          JEQ NEXTQ2
          LDA #0x10
          JMP NEXTQ3
NEXTQ2
          LDA #0xF0
NEXTQ3
          ADDA TO
          STA s.T3
          ADDA #0x01
          JSR ENEMYP
          TEQA #0x01
          JEQ NEXT
          LDA s.T3
          ADDA #0xFF
          JSR ENEMYP
          TEQA #0x01
          JEQ NEXT
GOMAKE1
GOMAKE
          JSR MAKE
DESCEND
          LDX s.FP
          LDA s.NODEVARS
          STA (X)
          INCX
          LDA s.0x31
          STA (X)
          INCX
          LDA s.0x32
          STA (X)
          INCX
          LDA s.0x33
          STA (X)
          INCX
          LDA s.0x34
          STA (X)
          INCX
          LDA s.0x35
          STA (X)
          INCX
          LDA s.0x36
          STA (X)
          INCX
          LDA s.0x37
          STA (X)
          INCX
          LDA s.0x38
          STA (X)
          INCX
          LDA s.0x39
          STA (X)
          INCX
          LDA s.0x3A
          STA (X)
          INCX
          LDA s.0x3B
          STA (X)
          INCX
          LDA s.0x3C
          STA (X)
          INCX
          LDA s.0x3D
          STA (X)
          INCX
          LDA s.0x3E
          STA (X)
          INCX
          LDA s.0x3F
          STA (X)
          INCX
          LDA s.0x40
          STA (X)
          INCX
          LDA s.0x41
          STA (X)
          INCX
          LDA s.0x42
          STA (X)
          INCX
          LDA s.0x43
          STA (X)
          INCX
          LDA s.0x44
          STA (X)
          INCX
          LDA s.0x45
          STA (X)
          INCX
          LDA s.0x46
          STA (X)
          INCX
          LDA s.0x47
          STA (X)
          INCX
          LDA s.0x48
          STA (X)
          INCX
          LDA s.0x49
          STA (X)
          INCX
          LDA s.0x4A
          STA (X)
          INCX
          STX FP
          LDA s.PLY
          INCA
          STA s.PLY
          JSR FLIP
; alpha' = -beta, beta' = -alpha, score' = -new. With the 8000 bias this
; is a plain two's complement negation.
          LDA s.0x31
          NOTA
          ADDA #0x01
          STA s.T1
          LDA s.ALPHA
          NOTA
          ADCA #0x00
          STA s.T2
          LDA s.0x33
          NOTA
          ADDA #0x01
          STA s.0x31
          LDA s.BETA
          NOTA
          ADCA #0x00
          STA s.ALPHA
          LDA s.T1
          STA s.0x33
          LDA s.T2
          STA s.BETA
          LDA s.0x54
          NOTA
          ADDA #0x01
          STA s.0x35
          LDA s.NEW
          NOTA
          ADCA #0x00
          STA s.SCORE
          LDA s.NEWEP
          STA s.EPSQ
          LDA s.TO
          STA s.LT
          CLRA
          STA s.QLVL
          LDA s.DEPTH
          TEQA #0x00
          JEQ DESCQ
          DECA
          STA s.DEPTH
          JMP NODE
DESCQ
          LDA #0x01
          STA s.QLVL
          JMP NODE
NOMORE
          LDA s.DEPTH
          TEQA #0x00
          JEQ RETURN
          LDA s.LEGAL
          TEQA #0x00
          JNE RETURN
          LDA s.INCHK
          TEQA #0x00
          JEQ STALE
          LDA #0x10
          STA s.ALPHA
          LDA s.PLY
          STA s.0x31
          JMP RETURN
STALE
          LDX #0x8000
          STX ALPHA
RETURN
          CLRA
          STA s.KCF
RETKING
          LDX s.ALPHA
          STX VAL
          LDA s.PLY
          TEQA #0x00
          JEQ ITERDONE
          JSR POP
          LDA s.KCF
          TEQA #0x00
          JNE NEXT
          LDA #0x01
          STA s.LEGAL
          LDA s.0x57
          NOTA
          ADDA #0x01
          STA s.0x57
          LDA s.VAL
          NOTA
          ADCA #0x00
          STA s.VAL
          LDA s.ALPHA
          CMPA VAL
          JRNC Y_7
          JNE N_7
          LDA s.0x31
          CMPA 0x0057
          JRUGE N_7
Y_7
          JMP BETTER
N_7
          JMP NEXT
BETTER
          LDX s.VAL
          STX ALPHA
          LDA s.PLY
          TEQA #0x00
          JEQ NEWBEST
          LDA s.VAL
          CMPA BETA
          JRNC Y_8
          JNE N_8
          LDA s.0x57
          CMPA 0x0033
          JRUGE N_8
Y_8
          JMP NEXT
N_8
; Refuted. Remember a quiet refutation for sibling nodes.
          LDA s.CAPID
          TEQA #0x00
          JNE RETURN
          LDA s.DEPTH
          TEQA #0x00
          JEQ RETURN
          LDA s.PLY
          SLLA
          ADDA #0x40
          STA 0x0CF6
          INCA
          STA 0x0CFB
          LDA s.FROM
KS1
          STA KILL
          LDA s.TO
KS2
          STA KILL
          JMP RETURN
NEWBEST
          STX BESTS
          LDA s.FROM
          STA s.BESTF
          LDA s.TO
          STA s.BESTT
          LDA #0x69
          JSR TX
          LDA s.IDEPTH
          JSR TX
          LDX #0x006B
SENDI
          LDA (X)
          JSR TX
          INCX
          TEQX #0x006F
          JNE SENDI
          JMP NEXT
ABORT
          LDA s.PLY
          TEQA #0x00
          JEQ ITERDONE
          JSR POP
          JMP ABORT
; Back to the parent node and take its move back
POP
          LDA s.PLY
          DECA
          STA s.PLY
          LDA s.0x4C
          ADDA #0xE5
          STA s.0x4C
          LDA s.FP
          ADCA #0xFF
          STA s.FP
          LDX s.FP
          LDA (X)
          STA s.NODEVARS
          INCX
          LDA (X)
          STA s.0x31
          INCX
          LDA (X)
          STA s.0x32
          INCX
          LDA (X)
          STA s.0x33
          INCX
          LDA (X)
          STA s.0x34
          INCX
          LDA (X)
          STA s.0x35
          INCX
          LDA (X)
          STA s.0x36
          INCX
          LDA (X)
          STA s.0x37
          INCX
          LDA (X)
          STA s.0x38
          INCX
          LDA (X)
          STA s.0x39
          INCX
          LDA (X)
          STA s.0x3A
          INCX
          LDA (X)
          STA s.0x3B
          INCX
          LDA (X)
          STA s.0x3C
          INCX
          LDA (X)
          STA s.0x3D
          INCX
          LDA (X)
          STA s.0x3E
          INCX
          LDA (X)
          STA s.0x3F
          INCX
          LDA (X)
          STA s.0x40
          INCX
          LDA (X)
          STA s.0x41
          INCX
          LDA (X)
          STA s.0x42
          INCX
          LDA (X)
          STA s.0x43
          INCX
          LDA (X)
          STA s.0x44
          INCX
          LDA (X)
          STA s.0x45
          INCX
          LDA (X)
          STA s.0x46
          INCX
          LDA (X)
          STA s.0x47
          INCX
          LDA (X)
          STA s.0x48
          INCX
          LDA (X)
          STA s.0x49
          INCX
          LDA (X)
          STA s.0x4A
          INCX
          JSR FLIP
          JMP UNMAKE
; A = 1 when an enemy pawn stands on square A
ENEMYP
          STA 0x0DBC
EP1
          LDA BOARD
          STA 0x0DC9
EPM
          ANDA #0x20
          TEQA #0x00
          JEQ EPNO
EP2
          LDA TYPE
          RTS
EPNO
          CLRA
          RTS
; Move the hint (previous best at the root, killer elsewhere) to the front.
HINT
          LDA s.PLY
          TEQA #0x00
          JNE HINT1
          LDA s.BESTF
          STA s.T1
          LDA s.BESTT
          STA s.T2
          LDA #0xFF
          JMP HINT2
HINT1
          SLLA
          ADDA #0x40
          STA 0x0DED
          INCA
          STA 0x0DF2
KL1
          LDA KILL
          STA s.T1
KL2
          LDA KILL
          STA s.T2
          TEQA T1
          JEQ HINTX             ; empty slot
          LDA #0x0F             ; after piece captures, about level with pawn captures
HINT2
          STA s.T3
          LDX s.QE
          STX 0x0E1A
          LDX s.QC
          JMP HQ
HQ1
          LDA (X)
          INCX
          TEQA T1
          JNE HQ2
          LDA (X)
          TEQA T2
          JEQ HQHIT
HQ2
          INCX
HQ
          TEQX #0x1800
          JNE HQ1
; Not a quiet move. At the root it may be a capture.
          LDA s.PLY
          TEQA #0x00
          JNE HINTX
          LDX s.CE
          STX 0x0E4B
          LDX s.CB
          JMP HC
HC1
          STX BP
          INCX
          LDA (X)
          INCX
          TEQA T1
          JNE HC2
          LDA (X)
          TEQA T2
          JNE HC2
          LDX s.BP
          LDA s.T3
          STA (X)
          RTS
HC2
          INCX
HC
          TEQX #0x1C00
          JNE HC1
HINTX
          RTS
; X points at the matching TO byte. Overwrite it with the first quiet move
; and add the hint to the captures.
HQHIT
          STX BP
          LDX s.QC
          LDA (X)
          STA s.MF
          INCX
          LDA (X)
          STA s.MT
          INCX
          STX QC
          LDX s.BP
          LDA s.MT
          STA (X)
          LDA s.0x62            ; FROM is the even byte just before it
          DECA
          STA s.0x62
          LDX s.BP
          LDA s.MF
          STA (X)
          LDX s.CE
          LDA s.T3
          STA (X)
          INCX
          LDA s.T1
          STA (X)
          INCX
          LDA s.T2
          STA (X)
          INCX
          STX CE
          RTS
; Next move into FROM/TO. A = 0 when the lists are empty.
PICK
          LDA s.0x3B
          TEQA 0x003D
          JNE PICKC
          LDA s.CB
          TEQA CE
          JEQ PICKQ
PICKC
          LDX s.CE
          STX 0x0EAE
          LDX s.CB
          STX BP
          CLRA
          STA s.T1
PC1
          LDA (X)
          CMPA T1
          JRNC PC2
          STA s.T1
          STX BP
PC2
          INCX
          INCX
          INCX
PC3
          TEQX #0x1C00
          JNE PC1
          LDX s.CB
          LDA (X)
          STA s.T1
          INCX
          LDA (X)
          STA s.T2
          INCX
          LDA (X)
          STA s.T3
          INCX
          STX CB
          LDX s.BP
          LDA s.T1
          STA (X)
          INCX
          LDA (X)
          STA s.FROM
          LDA s.T2
          STA (X)
          INCX
          LDA (X)
          STA s.TO
          LDA s.T3
          STA (X)
          LDA #0x01
          RTS
PICKQ
          LDA s.0x3F
          TEQA 0x0041
          JNE PICKQ1
          LDA s.QC
          TEQA QE
          JNE PICKQ1
          CLRA
          RTS
PICKQ1
          LDX s.QC
          LDA (X)
          STA s.FROM
          INCX
          LDA (X)
          STA s.TO
          INCX
          STX QC
          LDA #0x01
          RTS
; ------------------------------------------------- score and make a move
; Collect everything about FROM/TO and compute the score after the move.
PREP
          CLRA
          STA s.SPEC
          LDA #0x88
          STA s.NEWEP
          LDA s.FROM
          STA 0x0F0A
PR1
          LDA BOARD
          STA s.ID
          STA 0x0F12
PR2
          LDA TYPE
          STA s.OT
          ANDA #0x07
          STA s.NT
          LDA s.TO
          STA s.CAPSQ
          STA 0x0F22
PR3
          LDA BOARD
          STA s.CAPID
          JSR OWNTAB
          LDA s.FROM
          JSR OWNVAL
          STA s.TFROM
          LDA s.NT
          TEQA #0x01
          JEQ PRPAWN
          TEQA #0x06
          JEQ PRKING
PRTO
          LDA s.TO
          JSR OWNVAL
; new = score + value(to) - value(from) + captured value
          ADDA 0x0035
          STA s.0x54
          LDA s.SCORE
          ADCA #0x00
          STA s.NEW
          LDA s.TFROM
          NOTA
          SCF
          ADCA 0x0054
          STA s.0x54
          LDA s.NEW
          ADCA #0xFF
          STA s.NEW
          LDA s.CAPID
          TEQA #0x00
          JEQ PRNOCAP
          STA 0x0F66
PR4
          LDA TYPE
          ANDA #0x07
          ORA #0x88
          STA 0x0F75
          ORA #0x10
          STA 0x0F7B
PR5
          LDA VALUES2
          STA 0x0F84
PR6
          LDA VALUES2
          STA 0x0F89
          LDA s.CAPSQ
MIRE
          XORA #0x70
PR7
          ORA #0x00
          STA 0x0F8A
PR8
          LDA VALUES
          STA s.VCAP
          ADDA 0x0054
          STA s.0x54
          LDA s.NEW
          ADCA #0x00
          STA s.NEW
PRNOCAP
          LDA s.PLY
          TEQA #0x00
          JEQ PRROOT
          RTS
; Small seeded variation between root moves, and a penalty for undoing the
; previous move, so games differ and do not shuffle.
PRROOT
          LDA s.FROM
          SLLA
          ADDA TO
          ADDA SEED
          STA s.T1
          SRLA
          SRLA
          SRLA
          ADDA T1
          ANDA #0x03
          ADDA 0x0054
          STA s.0x54
          LDA s.NEW
          ADCA #0x00
          STA s.NEW
          LDA s.FROM
          TEQA AVF
          JNE PRX
          LDA s.TO
          TEQA AVT
          JNE PRX
          LDA s.0x54
          ADDA #0xF8
          STA s.0x54
          LDA s.NEW
          ADCA #0xFF
          STA s.NEW
PRX
          RTS
PRPAWN
          LDA s.CAPID
          TEQA #0x00
          JNE PRP1
          LDA s.TO
          TEQA EPSQ
          JNE PRP1
          XORA #0x10
          STA s.CAPSQ
          STA 0x0FF3
PR9
          LDA BOARD
          STA s.CAPID
PRP1
          LDA s.FROM
          STA 0x0FFF
          LDA s.TO
          NOTA
PRP2
          ADDA #0x00            ; from - to - 1
          TEQA #0x1F
          JEQ PRDBL
          TEQA #0xDF
          JEQ PRDBL
          LDA s.TO
          ANDA #0x70
          TEQA #0x00
          JEQ PRPROM
          TEQA #0x70
          JNE PRTO
PRPROM
          LDA s.PROMO
          STA s.NT
          JSR OWNTAB
          JMP PRTO
PRDBL
          LDA s.FROM
          XORA #0x30
          STA s.NEWEP
          JMP PRTO
PRKING
          LDA s.OT
          TEQA #0x06
          JEQ PRTO
          LDA s.FROM
          ANDA #0x07
          STA 0x103F
          LDA s.TO
          ANDA #0x07
          NOTA
PRK1
          ADDA #0x00            ; file distance - 1
          TEQA #0x01
          JEQ PRLONG
          TEQA #0xFD
          JNE PRTO
          LDA #0x02
          STA s.SPEC
          JMP PRTO
PRLONG
          LDA #0x06
          STA s.SPEC
          JMP PRTO
; Select the value table for piece type NT, then read it for square A
OWNTAB
          LDA s.NT
          ORA #0x88
          STA 0x1066
          ORA #0x10
          STA 0x106C
OW1
          LDA VALUES2
          STA 0x1074
OW2
          LDA VALUES2
          STA 0x1079
          RTS
OWNVAL
MIRO
          XORA #0x00
OW3
          ORA #0x00
          STA 0x107A
OW4
          LDA VALUES
          RTS
MAKE
          LDA s.FROM
          STA 0x1084
          CLRA
MK1
          STA BOARD
          LDA s.CAPID
          TEQA #0x00
          JEQ MK5
          STA 0x1093
          LDA #0x80
MK2
          STA SQOF
          LDA s.CAPSQ
          STA 0x109C
          CLRA
MK3
          STA BOARD
MK5
          LDA s.ID
          STA 0x10AC
          STA 0x10B6
          LDA s.TO
          STA 0x10B1
MK7
          STA SQOF
          LDA s.ID
MK6
          STA BOARD
          LDA s.NT
MK8
          STA TYPE
          LDA s.SPEC
          TEQA #0x00
          JNE MKROOK
          RTS
MKROOK
          LDA #0x04
          STA s.T3
          JSR ROOKSQ
          JMP RKMOVE
; T1 = rook home, T2 = square next to the king's home
ROOKSQ
          LDA s.SPEC
          TEQA #0x02
          JNE RSLONG
          LDA s.FROM
          ADDA #0x01
          STA s.T2
          ADDA #0x02
          STA s.T1
          RTS
RSLONG
          LDA s.FROM
          ADDA #0xFF
          STA s.T2
          ADDA #0xFD
          STA s.T1
          RTS
; Move the rook T1 -> T2 and give it type T3
RKMOVE
          LDA s.T1
          STA 0x10F5
          STA 0x1102
          LDA s.T2
          STA 0x10FE
RK1
          LDA BOARD
          STA 0x1107
          STA 0x110C
RK3
          STA BOARD
          CLRA
RK2
          STA BOARD
          LDA s.T2
RK4
          STA SQOF
          LDA s.T3
RK5
          STA TYPE
          RTS
UNMAKE
          LDA s.TO
          STA 0x1116
          CLRA
UM1
          STA BOARD
          LDA s.ID
          STA 0x1126
          STA 0x1130
          LDA s.FROM
          STA 0x112B
UM3
          STA SQOF
          LDA s.ID
UM2
          STA BOARD
          LDA s.OT
UM4
          STA TYPE
          LDA s.CAPID
          TEQA #0x00
          JEQ UM7
          STA 0x1142
          LDA s.CAPSQ
          STA 0x1147
UM6
          STA SQOF
          LDA s.CAPID
UM5
          STA BOARD
UM7
          LDA s.SPEC
          TEQA #0x00
          JNE UMROOK
          RTS
UMROOK
          JSR ROOKSQ
          LDA s.T1
          STA s.T3
          LDA s.T2
          STA s.T1
          LDA s.T3
          STA s.T2
          LDA #0x0C
          STA s.T3
          JMP RKMOVE
; ------------------------------------------------------------ attack tests
; A = nonzero when the move just made is illegal. SIDE still made it.
ILLEGAL
          LDA s.SPEC
          TEQA #0x00
          JEQ ILL1
          JSR ROOKSQ
          LDA s.T2
          JSR ATTACKED
          TEQA #0x00
          JEQ ILL1
          RTS
ILL1
          LDA s.SIDE
; King of side A: nonzero when attacked
KINGSAFE
          STA 0x1182
KG1
          LDA SQOF
; Is square A attacked by the side not in SIDE?
ATTACKED
          STA s.ASQ
          LDA s.SIDE
          XORA #0x30
          STA 0x11B9
          STA 0x1233
          LDA s.SIDE
          ANDA #0x20
          SLLA
          SLLA
          STA s.T3              ; 80 when own pawns move down the board
          LDX #0x047C
          LDA #0x04
          STA 0x11D1
; X walks the direction list. LDA (X) is the cheapest load there is.
AT1
          LDA (X)
          STA 0x11A6
          LDA s.ASQ
AT3
          ADDA #0x10
          STA 0x11AC
AT5
          LDA BOARD
          TEQA #0x00
          JNE AT4
          LDA 0x11AC
          JMP AT3
AT4
          ANDA #0x20
          TEQA #0x00
          JEQ AT9
          LDA 0x11AC
          STA 0x11C7
AT10
          LDA BOARD
          STA 0x11CD
AT11
          LDA TYPE
          ANDA #0x07
AT6
          TEQA #0x04
          JEQ ATYES
          TEQA #0x05
          JEQ ATYES
          TEQA #0x02
          JEQ AT9
          STA s.T1
; Kings and pawns only reach the adjacent square
          LDA 0x11A6
          ADDA ASQ
          TEQA 0x11AC
          JNE AT9
          LDA s.T1
          TEQA #0x06
          JEQ ATYES
          TEQA #0x01
          JNE AT9
          LDA 0x11D1
          TEQA #0x03
          JNE AT9
          LDA 0x11A6
          ANDA #0x80
          TEQA T3
          JEQ ATYES
AT9
          INCX
          TEQX #0x0480
          JNE AT12
          LDA #0x03
          STA 0x11D1
          JMP AT1
AT12
          TEQX #0x0484
          JNE AT1
          LDX #0x048A
AT13
          LDA (X)
          STA 0x122B
          LDA s.ASQ
AT14
          ADDA #0x00
          STA 0x1231
AT15
          LDA BOARD
AT8
          ANDA #0x20
          TEQA #0x00
          JEQ AT17
          LDA 0x1231
          STA 0x1241
AT18
          LDA BOARD
          STA 0x1247
AT16
          LDA TYPE
          TEQA #0x02
          JEQ ATYES
AT17
          INCX
          TEQX #0x0492
          JNE AT13
          CLRA
          RTS
ATYES
          LDA #0x01
          RTS
; --------------------------------------------------------- move generator
; Pseudo-legal moves for SIDE. X stays on the quiet list for the whole scan.
; QONLY limits the output to captures and promotions. KCF reports that the
; enemy king can be captured, so the previous move was illegal.
GEN
          CLRA
          STA s.KCF
          LDA s.SIDE
          TEQA GENSIDE
          JEQ GN1
          JSR GENPATCH
GN1
          LDA s.QONLY
          TEQA #0x00
          JNE GN2
          LDX #0x1307
          STX 0x12F5
          LDX #0x1369
          STX 0x1357
          JMP GN3
GN2
          LDX #0x1313
          STX 0x12F5
          LDX #0x1338
          STX 0x1357
GN3
          LDX s.QE
          LDA s.SIDE
          STA 0x1295
          STA 0x129F
GP
          LDA SQOF
          TEQA #0x80
          JEQ GNEXT
          STA s.FROM
GT
          LDA TYPE
          STA s.OT
          ANDA #0x07
          TEQA #0x01
          JEQ GPAWN
          STA s.T1
          NOTA
          ADDA #0x08
          STA 0x14D6            ; cheaper attackers first
          LDA s.T1
          TEQA #0x02
          JEQ GKNIGHT
          TEQA #0x06
          JEQ GKING
          TEQA #0x04
          JEQ GROOK
          TEQA #0x05
          JEQ GQUEEN
          LDA #0x80
          JMP GS0
GROOK
          LDA #0x85
          JMP GS0
GQUEEN
          LDA #0x7C
GS0
          STA 0x12D8
GSD
          LDA RAYS
          TEQA #0x00
          JEQ GNEXT
          STA 0x12EB
          LDA 0x12D8
          INCA
          STA 0x12D8
          LDA s.FROM
GSA
          ADDA #0x10
          STA 0x12F1
GSB
          LDA BOARD
          TEQA #0x00
GSJ
          JEQ GSQ
GSM
          ANDA #0x20
          TEQA #0x00
          JEQ GSD
          LDA 0x12F1
          JSR ADDCAP
          JMP GSD
GSQ
          LDA s.FROM
          STA (X)
          INCX
          LDA 0x12F1
          STA (X)
          INCX
          JMP GSA
GSSKIP
          LDA 0x12F1
          JMP GSA
GNEXT
          LDA 0x1295
          INCA
          STA 0x1295
          STA 0x129F
          ANDA #0x0F
          TEQA #0x00
          JNE GP
          STX QE
          RTS
GKNIGHT
          LDA #0x8A
          JMP GL0
GKING
          LDA #0x7C
GL0
          STA 0x133A
GLD
          LDA RAYS
          TEQA #0x00
          JEQ GLEND
          STA 0x134D
          LDA 0x133A
          INCA
          STA 0x133A
          LDA s.FROM
GLA
          ADDA #0x00
          STA 0x1353
GLB
          LDA BOARD
          TEQA #0x00
GLJ
          JEQ GLQ
GLM
          ANDA #0x20
          TEQA #0x00
          JEQ GLD
          LDA 0x1353
          JSR ADDCAP
          JMP GLD
GLQ
          LDA s.FROM
          STA (X)
          INCX
          LDA 0x1353
          STA (X)
          INCX
          JMP GLD
; Castling. The squares the king crosses are tested when the move is made.
GLEND
          LDA s.OT
          TEQA #0x0E
          JNE GNEXT
          LDA s.QONLY
          TEQA #0x00
          JNE GNEXT
          LDA s.INCHK
          TEQA #0x00
          JNE GNEXT
          LDA s.FROM
          ADDA #0x01
          STA 0x139D
          ADDA #0x01
          STA 0x13A5
          ADDA #0x01
          STA 0x13AD
GC1
          LDA BOARD
          TEQA #0x00
          JNE GCQ
GC2
          LDA BOARD
          TEQA #0x00
          JNE GCQ
GC3
          LDA BOARD
          STA 0x13B3
GC4
          LDA TYPE
          TEQA #0x0C
          JNE GCQ
          LDA s.FROM
          STA (X)
          INCX
          ADDA #0x02
          STA (X)
          INCX
GCQ
          LDA s.FROM
          ADDA #0xFF
          STA 0x13D9
          ADDA #0xFF
          STA 0x13E1
          ADDA #0xFF
          STA 0x13E9
          ADDA #0xFF
          STA 0x13F1
GC5
          LDA BOARD
          TEQA #0x00
          JNE GNEXT
GC6
          LDA BOARD
          TEQA #0x00
          JNE GNEXT
GC7
          LDA BOARD
          TEQA #0x00
          JNE GNEXT
GC8
          LDA BOARD
          STA 0x13F7
GC9
          LDA TYPE
          TEQA #0x0C
          JNE GNEXT
          LDA s.FROM
          STA (X)
          INCX
          ADDA #0xFE
          STA (X)
          INCX
          JMP GNEXT
GPAWN
          LDA #0x06
          STA 0x14D6
          LDA s.FROM
GPF
          ADDA #0x10
          STA 0x1416
GPB
          LDA BOARD
          TEQA #0x00
          JNE GPCAP
          LDA 0x1416
          ANDA #0x70
GPR
          TEQA #0x70
          JEQ GPPROM
          LDA s.QONLY
          TEQA #0x00
          JNE GPCAP
          LDA s.FROM
          STA (X)
          INCX
          LDA 0x1416
          STA (X)
          INCX
          LDA s.FROM
          ANDA #0x70
GPS
          TEQA #0x10
          JNE GPCAP
          LDA 0x1416
GPG
          ADDA #0x10
          STA 0x1449
GPH
          LDA BOARD
          TEQA #0x00
          JNE GPCAP
          LDA s.FROM
          STA (X)
          INCX
          LDA 0x1449
          STA (X)
          INCX
          JMP GPCAP
GPPROM
          LDA 0x1416
          STA s.TO
          LDA #0x28             ; ordered like winning a queen
          JSR ADDX
GPCAP
          LDA s.FROM
GPA
          ADDA #0x0F
          STA 0x146E
GPI
          LDA BOARD
GPM1
          ANDA #0x20
          TEQA #0x00
          JEQ GPE1
          LDA 0x146E
          JSR ADDCAP
          JMP GPC0
GPE1
          LDA 0x146E
          TEQA EPSQ
          JNE GPC0
          JSR ADDEP
GPC0
          LDA s.FROM
GPC
          ADDA #0x11
          STA 0x1494
GPJ
          LDA BOARD
GPM2
          ANDA #0x20
          TEQA #0x00
          JEQ GPE2
          LDA 0x1494
          JSR ADDCAP
          JMP GNEXT
GPE2
          LDA 0x1494
          TEQA EPSQ
          JNE GNEXT
          JSR ADDEP
          JMP GNEXT
ADDEP
          STA s.TO
          LDA #0x0E
          JMP ADDX
; Capture on square A. Order = victim type * 8 + preference for cheap attackers.
ADDCAP
          STA s.TO
          STA 0x14C2
AC1
          LDA BOARD
          STA 0x14CF
          ANDA #0x0F
          TEQA #0x00
          JEQ KINGHIT
AC2
          LDA TYPE
          ANDA #0x07
          SLLA
          SLLA
          SLLA
GOR
          ORA #0x00
ADDX
          STX QE
          LDX s.CE
          STA (X)
          INCX
          LDA s.FROM
          STA (X)
          INCX
          LDA s.TO
          STA (X)
          INCX
          STX CE
          LDX s.QE
          RTS
KINGHIT
          POPA                  ; leave GEN directly
          POPA
          LDA #0x01
          STA s.KCF
          RTS
GENPATCH
          STA s.GENSIDE
          XORA #0x30
          STA 0x12F8
          STA 0x135A
          STA 0x1470
          STA 0x1496
          TEQA #0x10
          JEQ GPBLACK
          LDA #0x10
          STA 0x1410
          STA 0x1443
          STA 0x143B
          LDA #0x0F
          STA 0x1468
          LDA #0x11
          STA 0x148E
          LDA #0x70
          STA 0x1422
          RTS
GPBLACK
          LDA #0xF0
          STA 0x1410
          STA 0x1443
          LDA #0x60
          STA 0x143B
          LDA #0xEF
          STA 0x1468
          LDA #0xF1
          STA 0x148E
          CLRA
          STA 0x1422
          RTS
; ------------------------------------------------------------- evaluation
; Full recount for the root. The search only applies differences.
EVAL
          CLRA
          STA s.PHASE
          LDX #0x0010
          LDA #0x10
          STA 0x1552
EVP
          LDA (X)
          TEQA #0x80
          JEQ EVP1
EV1
          LDA TYPE
          ANDA #0x07
          ORA #0xA8
          STA 0x155C
EV2
          LDA VALUES2
          ADDA PHASE
          STA s.PHASE
EVP1
          LDA 0x1552
          INCA
          STA 0x1552
          INCX
          TEQX #0x0030
          JNE EVP
; With few pieces left the king should walk to the center.
          LDA s.PHASE
          CMPA #0x1B
          LDA #0x08
          JRUGE EV3
          LDA #0x80
EV3
          STA 0x068E
          LDX #0x8000
          STX SCORE
          LDX #0x0010
          LDA #0x10
          STA 0x1598
          LDA 0x1072
          STA s.MF
EVS
          LDA (X)
          TEQA #0x80
          JEQ EVS3
EV4
          LDA TYPE
          ANDA #0x07
          STA s.NT
          JSR OWNTAB
          LDA 0x1598
          ANDA #0x20
          TEQA #0x00
          JEQ EV5
          LDA #0x70
EV5
          STA 0x1072
          LDA (X)
          JSR OWNVAL
          STA s.T1
          LDA 0x1598
          ANDA #0x30
          TEQA SIDE
          JNE EVS2
          LDA s.T1
          ADDA 0x0035
          STA s.0x35
          LDA s.SCORE
          ADCA #0x00
          STA s.SCORE
          JMP EVS3
EVS2
          LDA s.T1
          NOTA
          SCF
          ADCA 0x0035
          STA s.0x35
          LDA s.SCORE
          ADCA #0xFF
          STA s.SCORE
EVS3
          LDA 0x1598
          INCA
          STA 0x1598
          INCX
          TEQX #0x0030
          JNE EVS
          LDA s.MF
          STA 0x1072
          RTS
