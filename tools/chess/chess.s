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
SQOF      EQU 0x0000   ; [id] square, 80 = captured. Ids are 10-2F, so it takes 0x0010-0x002F
BOARD     EQU 0x2000   ; [square] 0 empty, 40 border, 10-1F white id, 20-2F black id
TYPE      EQU 0x0300   ; [id] 1-6 = P N B R Q K, +8 = may still castle
KILL      EQU 0x0340   ; [ply*2] quiet move that refuted the previous one
QSTACK    EQU 0x1800   ; quiet moves: from, to
CSTACK    EQU 0x1C00   ; captures: order, from, to
FRAMES    EQU 0x1E00
; Page 0: LDA, STA and LDX use the short instructions for these
VARS 0x0030
; One search node. SAVE and LOAD copy these 27 bytes when changing ply.
NODEVARS  RES 0
ALPHA     RES 2
BETA      RES 2
SCORE     RES 2        ; 8000 = equal, side to move, 1 unit = 5 centipawns
DEPTH     RES 1
EPSQ      RES 1
INCHK     RES 1
LEGAL     RES 1
CB        RES 2
CE        RES 2
QC        RES 2
QE        RES 2
FROM      RES 1
TO        RES 1
ID        RES 1
OT        RES 1        ; type before the move
CAPID     RES 1
CAPSQ     RES 1
SPEC      RES 1        ; castling: 2 king side, 6 queen side
QLVL      RES 1        ; 1 below the first capture of a capture search
LT        RES 1        ; square the last move went to
; Shared scratch
FP        RES 2
PLY       RES 1
SIDE      RES 1        ; 10 white, 20 black
GENSIDE   RES 1
NT        RES 1        ; type after the move
VCAP      RES 1
TFROM     RES 1
NEW       RES 2
NEWEP     RES 1
VAL       RES 2
KCF       RES 1
QONLY     RES 1
CHECKIT   RES 1
PROMO     RES 1
TXT       RES 1
T1        RES 1
T2        RES 1
T3        RES 1
ASQ       RES 1
BP        RES 2
MF        RES 1
MT        RES 1
LMODE     RES 1
MAXD      RES 1
SEED      RES 1
AVF       RES 1
AVT       RES 1
IDEPTH    RES 1
BESTF     RES 1
BESTT     RES 1
BESTS     RES 2
NODES     RES 3
STOPPED   RES 1
PHASE     RES 1
ROOTS     RES 2
WCNT      RES 1
BCNT      RES 1

MACRO BGT P1 P2 P3
          LDA P2
          CMPA P1
          JRNC Y?
          JNE N?
          LDA P2+1
          CMPA P1+1
          JRUGE N?
Y?
          JMP P3
N?
ENDM

          ORG 0x0400
          JMP START
RX
          LDA LSR
          ANDA #1
          TEQA #0
          JEQ RX
          LDA RBR
          RTS
TX
          STA TXT
TXW
          LDA LSR
          ANDA #0x20
          TEQA #0
          JEQ TXW
          LDA TXT
          STA RBR
          RTS
; Print the string at X on LCD row A
LCD
          STA LCDCMD
LCD1
          LDA (X)
          TEQA #0
          JEQ LCD2
          STA LCDDATA
          INCX
          JMP LCD1
LCD2
          RTS
; Square A as text, e.g. e4
LCDSQ
          STA T1
          ANDA #7
          ADDA #'a'
          STA LCDDATA
          LDA T1
          SRLA
          SRLA
          SRLA
          SRLA
          ADDA #'1'
          STA LCDDATA
          RTS
TITLE
          TEXT "  MyCPU Chess   "
YOURS
          TEXT "Your move       "
THINK
          TEXT "Thinking        "
; Rays share one list: rook 0-3, bishop 4-7. Queen and king use all eight.
RAYS
          DB 0x10,0x01,0xF0,0xFF,0x0F,0x11,0xEF,0xF1,0
ROOKS
          DB 0x10,0x01,0xF0,0xFF,0
LEAPS
          DB 0x0E,0x12,0x1F,0x21,0xEE,0xF2,0xDF,0xE1,0
; Side to move changes. Patch the square mirror used by the value tables.
FLIP
          LDA SIDE
          XORA #0x30
          STA SIDE
          LDA MIRO+1
          XORA #0x70
          STA MIRO+1
          LDA MIRE+1
          XORA #0x70
          STA MIRE+1
          RTS

          ORG 0x0500
VALUES
          PAGES
VALUES2   EQU 0x0600
; Rows 88, 98 and A8 of the second page are indexed by piece type.

START
          LDX #TITLE
          LDA #0x80
          JSR LCD
          CLRA
          STA GENSIDE
          STA MIRO+1
          LDA #0x70
          STA MIRE+1
          LDA #0x10
          STA SIDE
          LDA #'C'
          JSR TX
IDLE
          LDX #YOURS
          LDA #0xC0
          JSR LCD
IDLE1
          JSR RX
          TEQA #'P'
          JEQ SETUP
          TEQA #'L'
          JEQ LIST
          TEQA #'M'
          JEQ PLAY
          TEQA #'G'
          JEQ GO
          TEQA #'Q'
          JNE IDLE1
          LDA #4
          JSR TX
          RTS

; P + 64 squares (a1, b1 ... h8), side, en passant square.
; A period before every 8 squares paces the host inside the UART FIFO.
SETUP
          CLRA
          STA TYPE
          LDX #BOARD
SET1
          LDA #0x40
          STA (X)
          INCX
          TEQX #BOARD+0x100
          JNE SET1
          LDX #SQOF+0x10
SET2
          LDA #0x80
          STA (X)
          INCX
          TEQX #SQOF+0x30
          JNE SET2
          LDA #0x11
          STA WCNT
          LDA #0x21
          STA BCNT
          CLRA
          STA ASQ
SET3
          LDA ASQ
          ANDA #7
          TEQA #0
          JNE SET4
          LDA #'.'
          JSR TX
SET4
          JSR RX
          STA T1
          TEQA #0
          JEQ SETPUT
          ANDA #7
          TEQA #6
          JNE SET5
          LDA T1
          ANDA #0x30
          JMP SETID
SET5
          LDA T1
          ANDA #0x10
          TEQA #0
          JEQ SETBLK
          LDA WCNT
          INCA
          STA WCNT
          DECA
          JMP SETID
SETBLK
          LDA BCNT
          INCA
          STA BCNT
          DECA
SETID
          STA SETS+2
          STA SETT+2
          STA T2
          LDA ASQ
SETS
          STA SQOF
          LDA T1
          ANDA #0x0F
SETT
          STA TYPE
          LDA T2
SETPUT
          STA T2
          LDA ASQ
          STA SETB+2
          LDA T2
SETB
          STA BOARD
          LDA ASQ
          INCA
          STA ASQ
          ANDA #8
          TEQA #0
          JEQ SET3
          LDA ASQ
          ADDA #8
          STA ASQ
          TEQA #0x80
          JNE SET3
          JSR RX
          TEQA SIDE
          JEQ SET6
          JSR FLIP
SET6
          JSR RX
          STA EPSQ
          LDA #'.'
          JSR TX
          JMP IDLE1

; L lists legal moves as from,to pairs, then FF and the check flag.
LIST
          CLRA
          STA LMODE
          JMP ROOT
; M from to promotion. Y if legal, otherwise N.
PLAY
          JSR RX
          STA MF
          JSR RX
          STA MT
          JSR RX
          STA PROMO
          LDA #1
          STA LMODE
ROOT
          CLRA
          STA PLY
          STA QONLY
          LDX #QSTACK
          STX QE
          STX QC
          LDX #CSTACK
          STX CE
          STX CB
          LDA SIDE
          JSR KINGSAFE
          STA INCHK
          JSR GEN
ROOT1
          JSR PICK
          TEQA #0
          JEQ ROOTEND
          LDA LMODE
          TEQA #0
          JEQ ROOT2
          LDA FROM
          TEQA MF
          JNE ROOT1
          LDA TO
          TEQA MT
          JNE ROOT1
ROOT2
          JSR PREP
          JSR MAKE
          JSR ILLEGAL
          TEQA #0
          JEQ ROOT3
          JSR UNMAKE
          JMP ROOT1
ROOT3
          LDA LMODE
          TEQA #0
          JNE ROOT4
          JSR UNMAKE
          LDA FROM
          JSR TX
          LDA TO
          JSR TX
          JMP ROOT1
ROOT4
          JSR FLIP
          LDA NEWEP
          STA EPSQ
          LDA #'Y'
          JSR TX
          JMP IDLE1
ROOTEND
          LDA LMODE
          TEQA #0
          JNE ROOTNO
          LDA #0xFF
          JSR TX
          LDA INCHK
          JSR TX
          JMP IDLE1
ROOTNO
          LDA #'N'
          JSR TX
          JMP IDLE1

; G depth seed avoidfrom avoidto
; Progress: i depth from to score(2). Result: b from to score(2) nodes(3).
GO
          JSR RX
          STA MAXD
          JSR RX
          STA SEED
          JSR RX
          STA AVF
          JSR RX
          STA AVT
          LDX #THINK
          LDA #0xC0
          JSR LCD
          LDA #5
          STA PROMO
          JSR EVAL
          CLRA
          STA NODES
          STA NODES+1
          STA NODES+2
          STA STOPPED
          STA PLY
          LDX #KILL
GO1
          CLRA
          STA (X)
          INCX
          TEQX #KILL+0x40
          JNE GO1
          LDA #0xFF
          STA BESTF
          LDA #1
          STA IDEPTH
          LDX SCORE
          STX ROOTS
ITER
          LDX #0x0100
          STX ALPHA
          LDX #0xFF00
          STX BETA
          LDX ROOTS
          STX SCORE
          LDX #QSTACK
          STX QE
          LDX #CSTACK
          STX CE
          LDX #FRAMES
          STX FP
          CLRA
          STA QLVL
          LDA IDEPTH
          STA DEPTH
          JMP NODE
ITERDONE
          LDA STOPPED
          TEQA #0
          JNE GOEND
; A forced mate will not improve with more depth.
          LDA BESTS
          CMPA #0xE0
          JRUGE GOEND1
          CMPA #0x20
          JRNC GOEND1
          LDA IDEPTH
          TEQA MAXD
          JEQ GOEND
          INCA
          STA IDEPTH
          JMP ITER
GOEND1
          JMP GOEND
GOEND
          LDX ROOTS
          STX SCORE
          LDA #'b'
          JSR TX
          LDX #BESTF
SENDB
          LDA (X)
          JSR TX
          INCX
          TEQX #NODES+3
          JNE SENDB
          LDA #0x80
          STA LCDCMD
          LDX #MYMOVE
          JSR LCD1
          LDA BESTF
          JSR LCDSQ
          LDA BESTT
          JSR LCDSQ
          JMP IDLE
MYMOVE
          TEXT "I play      "

; ---------------------------------------------------------------- search
NODE
          LDA NODES+2
          INCA
          STA NODES+2
          JNE NODE1
          LDA NODES+1
          INCA
          STA NODES+1
          JNE NODE1
          LDA NODES
          INCA
          STA NODES
NODE1
          LDA LSR
          ANDA #1
          TEQA #0
          JEQ NODE2
          LDA RBR
          TEQA #'S'
          JNE NODE2
          LDA BESTF
          TEQA #0xFF
          JEQ NODE2      ; no move yet, finish the first one
          STA STOPPED
          JMP ABORT
NODE2
          LDX QE
          STX QC
          LDX CE
          STX CB
          CLRA
          STA LEGAL
          STA QONLY
          STA INCHK
          LDA DEPTH
          TEQA #0
          JNE FULL
; Leaf: the side to move may stop capturing and accept the current score.
          BGT BETA SCORE LEAF1
          JMP LEAFCUT
LEAF1
          BGT SCORE ALPHA LEAF2
          JMP LEAF3
LEAF2
          LDX SCORE
          STX ALPHA
LEAF3
          LDA PLY
          CMPA #14
          JRUGE LEAFX
          LDA CE
          CMPA #0x1D
          JRUGE LEAFX
; Later captures only answer on the same square. Stop early if none can.
          LDA QLVL
          TEQA #0
          JEQ LEAF4
          LDA SIDE
          XORA #0x30
          STA SIDE
          LDA LT
          JSR ATTACKED
          STA T2
          LDA SIDE
          XORA #0x30
          STA SIDE
          LDA T2
          TEQA #0
          JEQ RETURN
LEAF4
          LDA #1
          STA QONLY
          JMP GENERATE
LEAFX
          JMP RETURN
LEAFCUT
          LDX SCORE
          STX ALPHA
          JMP RETURN
FULL
          LDA SIDE
          JSR KINGSAFE
          STA INCHK
          LDA QE
          CMPA #0x1B
          JRUGE FULLQ
          LDA DEPTH
          TEQA #1
          JNE GENERATE
          LDA PLY
          CMPA #2
          JRNC FULL1
          LDA INCHK
          TEQA #0
          JNE GENERATE
; One ply left: if the best quiet gain cannot reach alpha, skip quiet moves.
          LDA SCORE+1
          ADDA #14
          STA NEW+1
          LDA SCORE
          ADCA #0
          STA NEW
          BGT NEW ALPHA GENERATE
          LDA #1
          STA LEGAL
FULLQ
          LDA #1
          STA QONLY
FULL1
GENERATE
          JSR GEN
          LDA KCF
          TEQA #0
          JNE RETKING
          LDA QONLY
          TEQA #0
          JNE NEXT
          JSR HINT
NEXT
          JSR PICK
          TEQA #0
          JEQ NOMORE
          JSR PREP
          LDA DEPTH
          TEQA #0
          JEQ NEXTQ
; Decide whether this move needs an explicit legality test. Other illegal
; moves are caught one ply later when the king can be captured.
          LDA INCHK
          TEQA #0
          JNE TESTED
          LDA NT
          TEQA #6
          JEQ TESTED
          LDA PLY
          TEQA #0
          JEQ TESTED
          TEQA #1
          JNE UNTESTED
          LDA LEGAL
          TEQA #0
          JNE UNTESTED
TESTED
          JSR MAKE
          JSR ILLEGAL
          TEQA #0
          JEQ TESTED1
          JSR UNMAKE
          JMP NEXT
TESTED1
          LDA #1
          STA LEGAL
          LDA DEPTH
          TEQA #1
          JNE DESCEND
          BGT NEW ALPHA DESCEND
          JSR UNMAKE
          JMP NEXT
UNTESTED
          LDA DEPTH
          TEQA #1
          JNE GOMAKE
          BGT NEW ALPHA GOMAKE
          LDA #1
          STA LEGAL
          JMP NEXT
; Capture search: skip moves that cannot reach alpha, and captures that
; give up a bigger piece to a pawn.
NEXTQ
          BGT NEW ALPHA NEXTQ1
          JMP NEXT
NEXTQ1
          LDA QLVL
          TEQA #0
          JEQ NEXTQ4
          LDA TO
          TEQA LT
          JNE NEXT
NEXTQ4
          LDA VCAP
          ADDA #8
          CMPA TFROM
          JRUGE GOMAKE1
          LDA SIDE
          XORA #0x30
          STA EPM+1
          TEQA #0x10
          JEQ NEXTQ2
          LDA #0x10
          JMP NEXTQ3
NEXTQ2
          LDA #0xF0
NEXTQ3
          ADDA TO
          STA T3
          ADDA #1
          JSR ENEMYP
          TEQA #1
          JEQ NEXT
          LDA T3
          ADDA #0xFF
          JSR ENEMYP
          TEQA #1
          JEQ NEXT
GOMAKE1
GOMAKE
          JSR MAKE
DESCEND
          LDX FP
          SAVE NODEVARS 27
          STX FP
          LDA PLY
          INCA
          STA PLY
          JSR FLIP
; alpha' = -beta, beta' = -alpha, score' = -new. With the 8000 bias this
; is a plain two's complement negation.
          LDA ALPHA+1
          NOTA
          ADDA #1
          STA T1
          LDA ALPHA
          NOTA
          ADCA #0
          STA T2
          LDA BETA+1
          NOTA
          ADDA #1
          STA ALPHA+1
          LDA BETA
          NOTA
          ADCA #0
          STA ALPHA
          LDA T1
          STA BETA+1
          LDA T2
          STA BETA
          LDA NEW+1
          NOTA
          ADDA #1
          STA SCORE+1
          LDA NEW
          NOTA
          ADCA #0
          STA SCORE
          LDA NEWEP
          STA EPSQ
          LDA TO
          STA LT
          CLRA
          STA QLVL
          LDA DEPTH
          TEQA #0
          JEQ DESCQ
          DECA
          STA DEPTH
          JMP NODE
DESCQ
          LDA #1
          STA QLVL
          JMP NODE
NOMORE
          LDA DEPTH
          TEQA #0
          JEQ RETURN
          LDA LEGAL
          TEQA #0
          JNE RETURN
          LDA INCHK
          TEQA #0
          JEQ STALE
          LDA #0x10
          STA ALPHA
          LDA PLY
          STA ALPHA+1
          JMP RETURN
STALE
          LDX #0x8000
          STX ALPHA
RETURN
          CLRA
          STA KCF
RETKING
          LDX ALPHA
          STX VAL
          LDA PLY
          TEQA #0
          JEQ ITERDONE
          JSR POP
          LDA KCF
          TEQA #0
          JNE NEXT
          LDA #1
          STA LEGAL
          LDA VAL+1
          NOTA
          ADDA #1
          STA VAL+1
          LDA VAL
          NOTA
          ADCA #0
          STA VAL
          BGT VAL ALPHA BETTER
          JMP NEXT
BETTER
          LDX VAL
          STX ALPHA
          LDA PLY
          TEQA #0
          JEQ NEWBEST
          BGT BETA VAL NEXT
; Refuted. Remember a quiet refutation for sibling nodes.
          LDA CAPID
          TEQA #0
          JNE RETURN
          LDA DEPTH
          TEQA #0
          JEQ RETURN
          LDA PLY
          SLLA
          ADDA #<KILL
          STA KS1+2
          INCA
          STA KS2+2
          LDA FROM
KS1
          STA KILL
          LDA TO
KS2
          STA KILL
          JMP RETURN
NEWBEST
          STX BESTS
          LDA FROM
          STA BESTF
          LDA TO
          STA BESTT
          LDA #'i'
          JSR TX
          LDA IDEPTH
          JSR TX
          LDX #BESTF
SENDI
          LDA (X)
          JSR TX
          INCX
          TEQX #BESTF+4
          JNE SENDI
          JMP NEXT
ABORT
          LDA PLY
          TEQA #0
          JEQ ITERDONE
          JSR POP
          JMP ABORT
; Back to the parent node and take its move back
POP
          LDA PLY
          DECA
          STA PLY
          LDA FP+1
          ADDA #0xE5
          STA FP+1
          LDA FP
          ADCA #0xFF
          STA FP
          LDX FP
          LOAD NODEVARS 27
          JSR FLIP
          JMP UNMAKE

; A = 1 when an enemy pawn stands on square A
ENEMYP
          STA EP1+2
EP1
          LDA BOARD
          STA EP2+2
EPM
          ANDA #0x20
          TEQA #0
          JEQ EPNO
EP2
          LDA TYPE
          RTS
EPNO
          CLRA
          RTS

; Move the hint (previous best at the root, killer elsewhere) to the front.
HINT
          LDA PLY
          TEQA #0
          JNE HINT1
          LDA BESTF
          STA T1
          LDA BESTT
          STA T2
          LDA #0xFF
          JMP HINT2
HINT1
          SLLA
          ADDA #<KILL
          STA KL1+2
          INCA
          STA KL2+2
KL1
          LDA KILL
          STA T1
KL2
          LDA KILL
          STA T2
          TEQA T1
          JEQ HINTX      ; empty slot
          LDA #0x0F      ; after piece captures, about level with pawn captures
HINT2
          STA T3
          LDX QE
          STX HQ+1
          LDX QC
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
          TEQX #QSTACK
          JNE HQ1
; Not a quiet move. At the root it may be a capture.
          LDA PLY
          TEQA #0
          JNE HINTX
          LDX CE
          STX HC+1
          LDX CB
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
          LDX BP
          LDA T3
          STA (X)
          RTS
HC2
          INCX
HC
          TEQX #CSTACK
          JNE HC1
HINTX
          RTS
; X points at the matching TO byte. Overwrite it with the first quiet move
; and add the hint to the captures.
HQHIT
          STX BP
          LDX QC
          LDA (X)
          STA MF
          INCX
          LDA (X)
          STA MT
          INCX
          STX QC
          LDX BP
          LDA MT
          STA (X)
          LDA BP+1         ; FROM is the even byte just before it
          DECA
          STA BP+1
          LDX BP
          LDA MF
          STA (X)
          LDX CE
          LDA T3
          STA (X)
          INCX
          LDA T1
          STA (X)
          INCX
          LDA T2
          STA (X)
          INCX
          STX CE
          RTS

; Next move into FROM/TO. A = 0 when the lists are empty.
PICK
          LDA CB+1
          TEQA CE+1
          JNE PICKC
          LDA CB
          TEQA CE
          JEQ PICKQ
PICKC
          LDX CE
          STX PC3+1
          LDX CB
          STX BP
          CLRA
          STA T1
PC1
          LDA (X)
          CMPA T1
          JRNC PC2
          STA T1
          STX BP
PC2
          INCX
          INCX
          INCX
PC3
          TEQX #CSTACK
          JNE PC1
          LDX CB
          LDA (X)
          STA T1
          INCX
          LDA (X)
          STA T2
          INCX
          LDA (X)
          STA T3
          INCX
          STX CB
          LDX BP
          LDA T1
          STA (X)
          INCX
          LDA (X)
          STA FROM
          LDA T2
          STA (X)
          INCX
          LDA (X)
          STA TO
          LDA T3
          STA (X)
          LDA #1
          RTS
PICKQ
          LDA QC+1
          TEQA QE+1
          JNE PICKQ1
          LDA QC
          TEQA QE
          JNE PICKQ1
          CLRA
          RTS
PICKQ1
          LDX QC
          LDA (X)
          STA FROM
          INCX
          LDA (X)
          STA TO
          INCX
          STX QC
          LDA #1
          RTS

; ------------------------------------------------- score and make a move
; Collect everything about FROM/TO and compute the score after the move.
PREP
          CLRA
          STA SPEC
          LDA #0x88
          STA NEWEP
          LDA FROM
          STA PR1+2
PR1
          LDA BOARD
          STA ID
          STA PR2+2
PR2
          LDA TYPE
          STA OT
          ANDA #7
          STA NT
          LDA TO
          STA CAPSQ
          STA PR3+2
PR3
          LDA BOARD
          STA CAPID
          JSR OWNTAB
          LDA FROM
          JSR OWNVAL
          STA TFROM
          LDA NT
          TEQA #1
          JEQ PRPAWN
          TEQA #6
          JEQ PRKING
PRTO
          LDA TO
          JSR OWNVAL
; new = score + value(to) - value(from) + captured value
          ADDA SCORE+1
          STA NEW+1
          LDA SCORE
          ADCA #0
          STA NEW
          LDA TFROM
          NOTA
          SCF
          ADCA NEW+1
          STA NEW+1
          LDA NEW
          ADCA #0xFF
          STA NEW
          LDA CAPID
          TEQA #0
          JEQ PRNOCAP
          STA PR4+2
PR4
          LDA TYPE
          ANDA #7
          ORA #0x88
          STA PR5+2
          ORA #0x10
          STA PR6+2
PR5
          LDA VALUES2
          STA PR7+1
PR6
          LDA VALUES2
          STA PR8+1
          LDA CAPSQ
MIRE
          XORA #0x70
PR7
          ORA #0
          STA PR8+2
PR8
          LDA VALUES
          STA VCAP
          ADDA NEW+1
          STA NEW+1
          LDA NEW
          ADCA #0
          STA NEW
PRNOCAP
          LDA PLY
          TEQA #0
          JEQ PRROOT
          RTS
; Small seeded variation between root moves, and a penalty for undoing the
; previous move, so games differ and do not shuffle.
PRROOT
          LDA FROM
          SLLA
          ADDA TO
          ADDA SEED
          STA T1
          SRLA
          SRLA
          SRLA
          ADDA T1
          ANDA #3
          ADDA NEW+1
          STA NEW+1
          LDA NEW
          ADCA #0
          STA NEW
          LDA FROM
          TEQA AVF
          JNE PRX
          LDA TO
          TEQA AVT
          JNE PRX
          LDA NEW+1
          ADDA #0xF8
          STA NEW+1
          LDA NEW
          ADCA #0xFF
          STA NEW
PRX
          RTS
PRPAWN
          LDA CAPID
          TEQA #0
          JNE PRP1
          LDA TO
          TEQA EPSQ
          JNE PRP1
          XORA #0x10
          STA CAPSQ
          STA PR9+2
PR9
          LDA BOARD
          STA CAPID
PRP1
          LDA FROM
          STA PRP2+1
          LDA TO
          NOTA
PRP2
          ADDA #0          ; from - to - 1
          TEQA #0x1F
          JEQ PRDBL
          TEQA #0xDF
          JEQ PRDBL
          LDA TO
          ANDA #0x70
          TEQA #0
          JEQ PRPROM
          TEQA #0x70
          JNE PRTO
PRPROM
          LDA PROMO
          STA NT
          JSR OWNTAB
          JMP PRTO
PRDBL
          LDA FROM
          XORA #0x30
          STA NEWEP
          JMP PRTO
PRKING
          LDA OT
          TEQA #6
          JEQ PRTO
          LDA FROM
          ANDA #7
          STA PRK1+1
          LDA TO
          ANDA #7
          NOTA
PRK1
          ADDA #0          ; file distance - 1
          TEQA #1
          JEQ PRLONG
          TEQA #0xFD
          JNE PRTO
          LDA #2
          STA SPEC
          JMP PRTO
PRLONG
          LDA #6
          STA SPEC
          JMP PRTO
; Select the value table for piece type NT, then read it for square A
OWNTAB
          LDA NT
          ORA #0x88
          STA OW1+2
          ORA #0x10
          STA OW2+2
OW1
          LDA VALUES2
          STA OW3+1
OW2
          LDA VALUES2
          STA OW4+1
          RTS
OWNVAL
MIRO
          XORA #0
OW3
          ORA #0
          STA OW4+2
OW4
          LDA VALUES
          RTS

MAKE
          LDA FROM
          STA MK1+2
          CLRA
MK1
          STA BOARD
          LDA CAPID
          TEQA #0
          JEQ MK5
          STA MK2+2
          LDA #0x80
MK2
          STA SQOF
          LDA CAPSQ
          STA MK3+2
          CLRA
MK3
          STA BOARD
MK5
          LDA ID
          STA MK7+2
          STA MK8+2
          LDA TO
          STA MK6+2
MK7
          STA SQOF
          LDA ID
MK6
          STA BOARD
          LDA NT
MK8
          STA TYPE
          LDA SPEC
          TEQA #0
          JNE MKROOK
          RTS
MKROOK
          LDA #0x04
          STA T3
          JSR ROOKSQ
          JMP RKMOVE
; T1 = rook home, T2 = square next to the king's home
ROOKSQ
          LDA SPEC
          TEQA #2
          JNE RSLONG
          LDA FROM
          ADDA #1
          STA T2
          ADDA #2
          STA T1
          RTS
RSLONG
          LDA FROM
          ADDA #0xFF
          STA T2
          ADDA #0xFD
          STA T1
          RTS
; Move the rook T1 -> T2 and give it type T3
RKMOVE
          LDA T1
          STA RK1+2
          STA RK2+2
          LDA T2
          STA RK3+2
RK1
          LDA BOARD
          STA RK4+2
          STA RK5+2
RK3
          STA BOARD
          CLRA
RK2
          STA BOARD
          LDA T2
RK4
          STA SQOF
          LDA T3
RK5
          STA TYPE
          RTS
UNMAKE
          LDA TO
          STA UM1+2
          CLRA
UM1
          STA BOARD
          LDA ID
          STA UM3+2
          STA UM4+2
          LDA FROM
          STA UM2+2
UM3
          STA SQOF
          LDA ID
UM2
          STA BOARD
          LDA OT
UM4
          STA TYPE
          LDA CAPID
          TEQA #0
          JEQ UM7
          STA UM6+2
          LDA CAPSQ
          STA UM5+2
UM6
          STA SQOF
          LDA CAPID
UM5
          STA BOARD
UM7
          LDA SPEC
          TEQA #0
          JNE UMROOK
          RTS
UMROOK
          JSR ROOKSQ
          LDA T1
          STA T3
          LDA T2
          STA T1
          LDA T3
          STA T2
          LDA #0x0C
          STA T3
          JMP RKMOVE

; ------------------------------------------------------------ attack tests
; A = nonzero when the move just made is illegal. SIDE still made it.
ILLEGAL
          LDA SPEC
          TEQA #0
          JEQ ILL1
          JSR ROOKSQ
          LDA T2
          JSR ATTACKED
          TEQA #0
          JEQ ILL1
          RTS
ILL1
          LDA SIDE
; King of side A: nonzero when attacked
KINGSAFE
          STA KG1+2
KG1
          LDA SQOF
; Is square A attacked by the side not in SIDE?
ATTACKED
          STA ASQ
          LDA SIDE
          XORA #0x30
          STA AT4+1
          STA AT8+1
          LDA SIDE
          ANDA #0x20
          SLLA
          SLLA
          STA T3           ; 80 when own pawns move down the board
          LDX #RAYS
          LDA #4
          STA AT6+1
; X walks the direction list. LDA (X) is the cheapest load there is.
AT1
          LDA (X)
          STA AT3+1
          LDA ASQ
AT3
          ADDA #0x10
          STA AT5+2
AT5
          LDA BOARD
          TEQA #0
          JNE AT4
          LDA AT5+2
          JMP AT3
AT4
          ANDA #0x20
          TEQA #0
          JEQ AT9
          LDA AT5+2
          STA AT10+2
AT10
          LDA BOARD
          STA AT11+2
AT11
          LDA TYPE
          ANDA #7
AT6
          TEQA #4
          JEQ ATYES
          TEQA #5
          JEQ ATYES
          TEQA #2
          JEQ AT9
          STA T1
; Kings and pawns only reach the adjacent square
          LDA AT3+1
          ADDA ASQ
          TEQA AT5+2
          JNE AT9
          LDA T1
          TEQA #6
          JEQ ATYES
          TEQA #1
          JNE AT9
          LDA AT6+1
          TEQA #3
          JNE AT9
          LDA AT3+1
          ANDA #0x80
          TEQA T3
          JEQ ATYES
AT9
          INCX
          TEQX #RAYS+4
          JNE AT12
          LDA #3
          STA AT6+1
          JMP AT1
AT12
          TEQX #RAYS+8
          JNE AT1
          LDX #LEAPS
AT13
          LDA (X)
          STA AT14+1
          LDA ASQ
AT14
          ADDA #0
          STA AT15+2
AT15
          LDA BOARD
AT8
          ANDA #0x20
          TEQA #0
          JEQ AT17
          LDA AT15+2
          STA AT18+2
AT18
          LDA BOARD
          STA AT16+2
AT16
          LDA TYPE
          TEQA #2
          JEQ ATYES
AT17
          INCX
          TEQX #LEAPS+8
          JNE AT13
          CLRA
          RTS
ATYES
          LDA #1
          RTS

; --------------------------------------------------------- move generator
; Pseudo-legal moves for SIDE. X stays on the quiet list for the whole scan.
; QONLY limits the output to captures and promotions. KCF reports that the
; enemy king can be captured, so the previous move was illegal.
GEN
          CLRA
          STA KCF
          LDA SIDE
          TEQA GENSIDE
          JEQ GN1
          JSR GENPATCH
GN1
          LDA QONLY
          TEQA #0
          JNE GN2
          LDX #GSQ
          STX GSJ+1
          LDX #GLQ
          STX GLJ+1
          JMP GN3
GN2
          LDX #GSSKIP
          STX GSJ+1
          LDX #GLD
          STX GLJ+1
GN3
          LDX QE
          LDA SIDE
          STA GP+2
          STA GT+2
GP
          LDA SQOF
          TEQA #0x80
          JEQ GNEXT
          STA FROM
GT
          LDA TYPE
          STA OT
          ANDA #7
          TEQA #1
          JEQ GPAWN
          STA T1
          NOTA
          ADDA #8
          STA GOR+1        ; cheaper attackers first
          LDA T1
          TEQA #2
          JEQ GKNIGHT
          TEQA #6
          JEQ GKING
          TEQA #4
          JEQ GROOK
          TEQA #5
          JEQ GQUEEN
          LDA #<RAYS+4
          JMP GS0
GROOK
          LDA #<ROOKS
          JMP GS0
GQUEEN
          LDA #<RAYS
GS0
          STA GSD+2
GSD
          LDA RAYS
          TEQA #0
          JEQ GNEXT
          STA GSA+1
          LDA GSD+2
          INCA
          STA GSD+2
          LDA FROM
GSA
          ADDA #0x10
          STA GSB+2
GSB
          LDA BOARD
          TEQA #0
GSJ
          JEQ GSQ
GSM
          ANDA #0x20
          TEQA #0
          JEQ GSD
          LDA GSB+2
          JSR ADDCAP
          JMP GSD
GSQ
          LDA FROM
          STA (X)
          INCX
          LDA GSB+2
          STA (X)
          INCX
          JMP GSA
GSSKIP
          LDA GSB+2
          JMP GSA
GNEXT
          LDA GP+2
          INCA
          STA GP+2
          STA GT+2
          ANDA #0x0F
          TEQA #0
          JNE GP
          STX QE
          RTS
GKNIGHT
          LDA #<LEAPS
          JMP GL0
GKING
          LDA #<RAYS
GL0
          STA GLD+2
GLD
          LDA RAYS
          TEQA #0
          JEQ GLEND
          STA GLA+1
          LDA GLD+2
          INCA
          STA GLD+2
          LDA FROM
GLA
          ADDA #0
          STA GLB+2
GLB
          LDA BOARD
          TEQA #0
GLJ
          JEQ GLQ
GLM
          ANDA #0x20
          TEQA #0
          JEQ GLD
          LDA GLB+2
          JSR ADDCAP
          JMP GLD
GLQ
          LDA FROM
          STA (X)
          INCX
          LDA GLB+2
          STA (X)
          INCX
          JMP GLD
; Castling. The squares the king crosses are tested when the move is made.
GLEND
          LDA OT
          TEQA #0x0E
          JNE GNEXT
          LDA QONLY
          TEQA #0
          JNE GNEXT
          LDA INCHK
          TEQA #0
          JNE GNEXT
          LDA FROM
          ADDA #1
          STA GC1+2
          ADDA #1
          STA GC2+2
          ADDA #1
          STA GC3+2
GC1
          LDA BOARD
          TEQA #0
          JNE GCQ
GC2
          LDA BOARD
          TEQA #0
          JNE GCQ
GC3
          LDA BOARD
          STA GC4+2
GC4
          LDA TYPE
          TEQA #0x0C
          JNE GCQ
          LDA FROM
          STA (X)
          INCX
          ADDA #2
          STA (X)
          INCX
GCQ
          LDA FROM
          ADDA #0xFF
          STA GC5+2
          ADDA #0xFF
          STA GC6+2
          ADDA #0xFF
          STA GC7+2
          ADDA #0xFF
          STA GC8+2
GC5
          LDA BOARD
          TEQA #0
          JNE GNEXT
GC6
          LDA BOARD
          TEQA #0
          JNE GNEXT
GC7
          LDA BOARD
          TEQA #0
          JNE GNEXT
GC8
          LDA BOARD
          STA GC9+2
GC9
          LDA TYPE
          TEQA #0x0C
          JNE GNEXT
          LDA FROM
          STA (X)
          INCX
          ADDA #0xFE
          STA (X)
          INCX
          JMP GNEXT
GPAWN
          LDA #6
          STA GOR+1
          LDA FROM
GPF
          ADDA #0x10
          STA GPB+2
GPB
          LDA BOARD
          TEQA #0
          JNE GPCAP
          LDA GPB+2
          ANDA #0x70
GPR
          TEQA #0x70
          JEQ GPPROM
          LDA QONLY
          TEQA #0
          JNE GPCAP
          LDA FROM
          STA (X)
          INCX
          LDA GPB+2
          STA (X)
          INCX
          LDA FROM
          ANDA #0x70
GPS
          TEQA #0x10
          JNE GPCAP
          LDA GPB+2
GPG
          ADDA #0x10
          STA GPH+2
GPH
          LDA BOARD
          TEQA #0
          JNE GPCAP
          LDA FROM
          STA (X)
          INCX
          LDA GPH+2
          STA (X)
          INCX
          JMP GPCAP
GPPROM
          LDA GPB+2
          STA TO
          LDA #0x28        ; ordered like winning a queen
          JSR ADDX
GPCAP
          LDA FROM
GPA
          ADDA #0x0F
          STA GPI+2
GPI
          LDA BOARD
GPM1
          ANDA #0x20
          TEQA #0
          JEQ GPE1
          LDA GPI+2
          JSR ADDCAP
          JMP GPC0
GPE1
          LDA GPI+2
          TEQA EPSQ
          JNE GPC0
          JSR ADDEP
GPC0
          LDA FROM
GPC
          ADDA #0x11
          STA GPJ+2
GPJ
          LDA BOARD
GPM2
          ANDA #0x20
          TEQA #0
          JEQ GPE2
          LDA GPJ+2
          JSR ADDCAP
          JMP GNEXT
GPE2
          LDA GPJ+2
          TEQA EPSQ
          JNE GNEXT
          JSR ADDEP
          JMP GNEXT
ADDEP
          STA TO
          LDA #0x0E
          JMP ADDX
; Capture on square A. Order = victim type * 8 + preference for cheap attackers.
ADDCAP
          STA TO
          STA AC1+2
AC1
          LDA BOARD
          STA AC2+2
          ANDA #0x0F
          TEQA #0
          JEQ KINGHIT
AC2
          LDA TYPE
          ANDA #7
          SLLA
          SLLA
          SLLA
GOR
          ORA #0
ADDX
          STX QE
          LDX CE
          STA (X)
          INCX
          LDA FROM
          STA (X)
          INCX
          LDA TO
          STA (X)
          INCX
          STX CE
          LDX QE
          RTS
KINGHIT
          POPA             ; leave GEN directly
          POPA
          LDA #1
          STA KCF
          RTS
GENPATCH
          STA GENSIDE
          XORA #0x30
          STA GSM+1
          STA GLM+1
          STA GPM1+1
          STA GPM2+1
          TEQA #0x10
          JEQ GPBLACK
          LDA #0x10
          STA GPF+1
          STA GPG+1
          STA GPS+1
          LDA #0x0F
          STA GPA+1
          LDA #0x11
          STA GPC+1
          LDA #0x70
          STA GPR+1
          RTS
GPBLACK
          LDA #0xF0
          STA GPF+1
          STA GPG+1
          LDA #0x60
          STA GPS+1
          LDA #0xEF
          STA GPA+1
          LDA #0xF1
          STA GPC+1
          CLRA
          STA GPR+1
          RTS

; ------------------------------------------------------------- evaluation
; Full recount for the root. The search only applies differences.
EVAL
          CLRA
          STA PHASE
          LDX #SQOF+0x10
          LDA #0x10
          STA EV1+2
EVP
          LDA (X)
          TEQA #0x80
          JEQ EVP1
EV1
          LDA TYPE
          ANDA #7
          ORA #0xA8
          STA EV2+2
EV2
          LDA VALUES2
          ADDA PHASE
          STA PHASE
EVP1
          LDA EV1+2
          INCA
          STA EV1+2
          INCX
          TEQX #SQOF+0x30
          JNE EVP
; With few pieces left the king should walk to the center.
          LDA PHASE
          CMPA #27
          LDA #0x08
          JRUGE EV3
          LDA #0x80
EV3
          STA VALUES2+0x8E
          LDX #0x8000
          STX SCORE
          LDX #SQOF+0x10
          LDA #0x10
          STA EV4+2
          LDA MIRO+1
          STA MF
EVS
          LDA (X)
          TEQA #0x80
          JEQ EVS3
EV4
          LDA TYPE
          ANDA #7
          STA NT
          JSR OWNTAB
          LDA EV4+2
          ANDA #0x20
          TEQA #0
          JEQ EV5
          LDA #0x70
EV5
          STA MIRO+1
          LDA (X)
          JSR OWNVAL
          STA T1
          LDA EV4+2
          ANDA #0x30
          TEQA SIDE
          JNE EVS2
          LDA T1
          ADDA SCORE+1
          STA SCORE+1
          LDA SCORE
          ADCA #0
          STA SCORE
          JMP EVS3
EVS2
          LDA T1
          NOTA
          SCF
          ADCA SCORE+1
          STA SCORE+1
          LDA SCORE
          ADCA #0xFF
          STA SCORE
EVS3
          LDA EV4+2
          INCA
          STA EV4+2
          INCX
          TEQX #SQOF+0x30
          JNE EVS
          LDA MF
          STA MIRO+1
          RTS
