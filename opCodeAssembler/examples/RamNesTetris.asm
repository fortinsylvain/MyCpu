; NES controller version of RamTetris.asm. Start it with tools/ram_nes_tetris.py.
; Left/Right move, A and B rotate, Down lowers the piece, Start pauses.
; Pieces never fall on their own.
; Select+Start quits. Up is ignored on purpose, worn pads press it by accident.
; Wiring is described in RamNesPad.asm. The PC keys still work.
; ============================================================================
; MyCpu Tetris V12 - pseudo-random pieces, decimal statistics, 16550 UART
; Based on: MyCpu_Tetris_V6_FastLineAI.asm
; AI skips empty rows and scores from cached row counts.
; Hardware: 16550 UART base 0x7400; LEDs 0x7800; LCD commands 0x7C00, data 0x7C01.
; Board: 10 columns x 12 rows, stored at 0x0300 with 16-byte row stride.
; AI: 2 rotations x 10 columns, score row completion and row density.
; The graphical viewer requests divisor 1 with B, then incremental frames with G.
; Immediate numeric values (e.g. #0x04) remain where assembler lacks
; symbolic 8-bit immediate support. Such values are documented in comments.
; ============================================================================

; MYCPU TETRIS V12 - OPTIMIZED BOARD ADDRESSING / DECIMAL STATS / RANDOM PIECES
; 10x12 board, 16-byte stride, ANSI Tera Term, 19200 8N1
; Evaluate 2 rotations x 10 columns. Prefer complete / nearly complete rows.
; No full-board hole evaluation; temporary placement is undone after scoring.
; -----------------------------------------------------------------------------
; RAM VARIABLES - ascending address order
; -----------------------------------------------------------------------------
POSX             EQU 0x0010  ; Falling/candidate piece X position
POSY             EQU 0x0011  ; Falling/candidate piece Y position
COL              EQU 0x0012  ; Board column index
ROW              EQU 0x0013  ; Board row index
TMP              EQU 0x0014  ; General scratch byte
IDX              EQU 0x0015  ; General loop/index byte
VAL              EQU 0x0016  ; General scratch value
LINES            EQU 0x0017  ; Total cleared rows
TYPE             EQU 0x0018  ; Piece type 0..6
ROT              EQU 0x0019  ; Rotation index
CANDX            EQU 0x001A  ; Candidate X under evaluation
CANDROT          EQU 0x001B  ; Candidate rotation under evaluation
BESTX            EQU 0x001C  ; Chosen candidate X
BESTROT          EQU 0x001D  ; Chosen rotation
BESTY            EQU 0x001E  ; Chosen landing Y
FOUND            EQU 0x001F  ; 1 when a legal candidate was found
SHAPEPTR         EQU 0x0020  ; Big-endian pointer to RAM shape data
SHAPE_LO         EQU 0x0021  ; Low byte of SHAPEPTR
BLOCKS           EQU 0x0022  ; Remaining shape blocks to process
DX               EQU 0x0023  ; Block horizontal offset
DY               EQU 0x0024  ; Block vertical offset
CELLX            EQU 0x0025  ; Cell X scratch
CELLY            EQU 0x0026  ; Cell Y scratch
SAVEA            EQU 0x0027  ; Save accumulator
DIGIT            EQU 0x0028  ; Decimal digit scratch
TENS             EQU 0x0029  ; Decimal tens scratch
CURCOLOR         EQU 0x002A  ; Current ANSI foreground color
LCDTMP           EQU 0x002B  ; LCD temporary byte
LEDPAT           EQU 0x002C  ; LED activity pattern
SCORE            EQU 0x002D  ; Current candidate score
BESTSCORE        EQU 0x002E  ; Best score so far
SAVEROW          EQU 0x002F  ; Row scan scratch (reserved)
ROWCOUNT         EQU 0x0030  ; Number of occupied cells in evaluated row
TOTAL_LO         EQU 0x0031  ; Cumulative lines, low byte (base 256)
TOTAL_HI         EQU 0x0032  ; Cumulative lines, high byte
GAMES_LO         EQU 0x0033  ; Completed games, low byte
GAMES_HI         EQU 0x0034  ; Completed games, high byte
BEST_LINES       EQU 0x0035  ; Maximum lines completed in one game
ADDR_HI          EQU 0x0036  ; Fast board pointer: high byte (BOARD page)
ADDR_LO          EQU 0x0037  ; Fast board pointer: low byte = ROW*16+COL
DEC_HI           EQU 0x0038  ; Decimal conversion: remaining high byte
DEC_LO           EQU 0x0039  ; Decimal conversion: remaining low byte
DEC_DIGIT        EQU 0x003A  ; Decimal digit being calculated
RNG_STATE        EQU 0x003B  ; Nonzero 8-bit LFSR state
OLDROT           EQU 0x003E
SPEED            EQU 0x0040  ; AI only: 0 normal, 1 fast, 2 turbo
MANUAL           EQU 0x0041
OLDX             EQU 0x0042
BASE             EQU 0x0043
OFF0             EQU 0x0044
OFF1             EQU 0x0045
OFF2             EQU 0x0046
OFF3             EQU 0x0047
YOFF0            EQU 0x0048
YOFF1            EQU 0x0049
YOFF2            EQU 0x004A
YOFF3            EQU 0x004B
COUNT_HI         EQU 0x004C
COUNT_LO         EQU 0x004D
FIRST_ROW        EQU 0x004E
STARTY           EQU 0x004F
STARTBASE        EQU 0x0050
GRAPHICS         EQU 0x0051  ; nonzero after G from the graphical viewer
SNAPSHOT         EQU 0x0052  ; next update includes the locked board
KEYS             EQU 0x0053  ; A B Select Start Up Down Left Right, 1 = held
NEWK             EQU 0x0054  ; same bits, 1 = pressed since the last read
OLDK             EQU 0x0055
PADN             EQU 0x0056
REPEAT           EQU 0x0057  ; ticks before a held direction moves again
DOWNWAIT         EQU 0x0058  ; Down repeat: 0 = released, steps at 1
DROPLOCK         EQU 0x0059  ; Down must be released after each piece
HOLDING          EQU 0x005A  ; 0 = paused, 1 = game over

; -----------------------------------------------------------------------------
; GAME BOARD - RAM
; -----------------------------------------------------------------------------
BOARD            EQU 0x0300  ; First byte of the Tetris board in RAM

; -----------------------------------------------------------------------------
; MEMORY-MAPPED HARDWARE
; -----------------------------------------------------------------------------
UART_BASE        EQU 0x7400  ; 16550 register bank; A2:A0 select register
UART_RBR         EQU 0x7400  ; Controller input
UART_THR         EQU 0x7400  ; Transmit holding register
UART_DLL         EQU 0x7400  ; Divisor latch low when DLAB=1
UART_IER_DLM     EQU 0x7401  ; IER or divisor latch high when DLAB=1
UART_IIR_FCR     EQU 0x7402  ; Interrupt identification / FIFO control
UART_LCR         EQU 0x7403  ; Line control
UART_MCR         EQU 0x7404  ; Modem control
UART_LSR         EQU 0x7405  ; Line status
UART_MSR         EQU 0x7406  ; Modem status, bit 5 = pad data
LEDPORT          EQU 0x7800  ; 8-bit LED latch
LCD_CMD          EQU 0x7C00  ; LCD instruction register
LCD_DATA         EQU 0x7C01  ; LCD character register

; -----------------------------------------------------------------------------
; RAM TEXT AND SHAPE TABLES
; -----------------------------------------------------------------------------
SHAPES           EQU 0x1100  ; RAM table: tetromino shape coordinates

          ORG/0x0400

; -----------------------------------------------------------------------------
; START: Initialize UART, game counters, board, LCD and terminal.
; -----------------------------------------------------------------------------
START
          JSR HIDE_CURSOR
          CLRA
          STA s.MANUAL
          STA s.SPEED
          STA s.GRAPHICS
          STA s.TOTAL_LO       ; CPU reset: clear persistent counters once
          STA s.TOTAL_HI
          STA s.GAMES_LO
          STA s.GAMES_HI
          STA s.BEST_LINES
          LDA #0x01
          STA s.MANUAL
          LDA #0xFF         ; buttons held now are not new
          STA s.KEYS
          LDA #0xA5         ; Mixed on every pad tick, so play decides the pieces
          STA s.RNG_STATE
          LDX #BOARD
          STX ADDR_HI      ; Initialize the 16-bit pointer in RAM once
          JMP RESET_GAME

; RESET_GAME clears only the current game; persistent counters survive.
RESET_GAME
          CLRA
          STA s.LINES
          STA s.TYPE
          JSR CLEAR_BOARD
          JSR LCD_INIT
          JSR LCD_STATUS
          LDA s.GRAPHICS
          TEQA #0x00
          JNE NEW_PIECE
TERMINAL_TITLE
          JSR ANSI_CLEAR
          JSR ANSI_HOME
          LDX #TITLE_TEXT
          JSR UART_PRINT
          JSR UART_NEWLINE
          LDX #HELP_TEXT
          JSR UART_PRINT
          JSR UART_NEWLINE

; -----------------------------------------------------------------------------
; NEW_PIECE: Ask AI for a landing position, then animate the selected piece.
; -----------------------------------------------------------------------------
NEW_PIECE
          LDA #0x01
          STA s.SNAPSHOT
          LDA s.MANUAL
          TEQA #0x00
          JEQ AUTO_PLAY
          JSR NEXT_PIECE_TYPE
          LDA #0x01
          STA s.DROPLOCK
          CLRA
          STA s.POSY
          STA s.ROT
          LDA #0x03
          STA s.POSX
          JSR CHECK_PIECE
          TEQA #0x00
          JEQ GAME_END
          JSR LCD_STATUS
          JMP FALL_LOOP
AUTO_PLAY
          JSR LCD_SEARCH
          JSR NEXT_PIECE_TYPE
          JSR FIND_BEST
          JSR LCD_STATUS
          LDA s.FOUND
          TEQA #0x00
          JEQ GAME_END
          LDA s.BESTX
          STA s.POSX
          LDA s.BESTROT
          STA s.ROT
          LDA s.SPEED
          TEQA #0x02
          JNE SPAWN_TOP
          ; Turbo draws just the landing, using the last legal AI position.
          LDA s.BESTY
          STA s.POSY
          JMP FALL_LOOP
SPAWN_TOP
          CLRA
          STA s.POSY

; -----------------------------------------------------------------------------
; FALL_LOOP: Display the board and advance the piece by one row.
; -----------------------------------------------------------------------------
FALL_LOOP
          LDA s.POSY
          NOTA              ; LED port is active-low: invert the displayed row
          STA LEDPORT
          LDA s.GRAPHICS
          TEQA #0x00
          JNE GRAPH_FRAME
          ; Only legal positions reach FALL_LOOP. Game over bypasses this
          ; temporary overlay so a blocked spawn cannot erase locked cells.
          JSR PUT_PIECE
          JSR DRAW_BOARD
          JSR ERASE_PIECE
READ_KEY
          ; Read at most one key per redraw. All exits at stack depth zero.
          LDA UART_LSR
          ANDA #0x01
          TEQA #0x00
          JEQ PAD_TICK
          LDA UART_RBR
          TEQA #0x42
          JEQ BOOST
          TEQA #0x47
          JEQ CONNECT_VIEW
          TEQA #0x56
          JEQ CONNECT_ANSI
          TEQA #0x51
          JEQ EXIT_GAME
          TEQA #0x4D
          JEQ PLAYER_MODE
          TEQA #0x49
          JEQ DEMO_MODE
          TEQA #0x46
          JEQ FAST_MODE
          TEQA #0x54
          JEQ TURBO_MODE
          STA s.TMP
          LDA s.MANUAL
          TEQA #0x00
          JEQ STEP_PIECE
          LDA s.POSX
          STA s.OLDX
          LDA s.ROT
          STA s.OLDROT
          LDA s.TMP
          TEQA #0x41
          JEQ MOVE_LEFT
          TEQA #0x44
          JEQ MOVE_RIGHT
          TEQA #0x57
          JEQ TURN
          TEQA #0x53
          JEQ DROP
          JMP STEP_PIECE
EXIT_GAME
          LDX #CURSOR_ON
          JSR UART_PRINT
          LDA #0xFF
          STA LEDPORT
          LDA #0x04
          JSR UART_TX
          JSR RESTORE_BAUD
          RTS
PLAYER_MODE
          CLRA
          STA s.SPEED
          LDA #0x01
          STA s.MANUAL
          JMP RESET_GAME
DEMO_MODE
          CLRA
          JMP SET_SPEED
FAST_MODE
          LDA #0x01
          JMP SET_SPEED
TURBO_MODE
          LDA #0x02
SET_SPEED
          STA s.SPEED
          ; Keep the board between AI modes. Manual has no valid BESTY.
          LDA s.MANUAL
          TEQA #0x00
          JEQ STEP_PIECE
          CLRA
          STA s.MANUAL
          JMP RESET_GAME
MOVE_LEFT
          LDA s.POSX
          TEQA #0x00
          JEQ FALL_LOOP
          DECA
          STA s.POSX
          JMP VALIDATE
MOVE_RIGHT
          LDA s.POSX
          INCA
          STA s.POSX
          JMP VALIDATE
TURN
          LDA s.ROT
          INCA
          ANDA #0x03
          STA s.ROT
VALIDATE
          JSR CHECK_PIECE
          TEQA #0x00
          JNE FALL_LOOP     ; redraw only, Down lowers it
          LDA s.OLDX
          STA s.POSX
          LDA s.OLDROT
          STA s.ROT
          JMP FALL_LOOP
STEP_PIECE
          LDA s.SPEED
          TEQA #0x01
          JEQ DROP
          TEQA #0x02
          JNE ADVANCE
          LDA s.BESTY
          STA s.POSY
          JMP COMMIT
ADVANCE
          LDA s.POSY
          INCA
          STA s.POSY
          JSR CHECK_PIECE
          TEQA #0x00
          JEQ LOCK_PIECE
          JMP FALL_LOOP

; -----------------------------------------------------------------------------
; LOCK_PIECE: Commit landed piece to RAM board and remove completed rows.
; -----------------------------------------------------------------------------
LOCK_PIECE
          LDA s.POSY
          DECA
          STA s.POSY
COMMIT
          LDA #0xFF     ; All eight LEDs on when a piece locks
          NOTA          ; Active-low LEDs: output 0x00 to turn all on
          STA LEDPORT
          JSR PUT_PIECE
          ; Manual rotations and the AI winner can differ from the last trial.
          JSR SHAPE_START
          INCX
          LDA (X)
          STA s.YOFF0
          INCX
          INCX
          LDA (X)
          STA s.YOFF1
          INCX
          INCX
          LDA (X)
          STA s.YOFF2
          INCX
          INCX
          LDA (X)
          STA s.YOFF3
          INCX
          JSR ADD_COUNTS
          JSR CLEAR_LINES
          JSR LCD_STATUS
          JMP NEW_PIECE
DROP
          LDA s.POSY
          INCA
          STA s.POSY
          JSR CHECK_PIECE
          TEQA #0x00
          JEQ LOCK_PIECE
          JMP DROP

; -----------------------------------------------------------------------------
; NEXT_PIECE_TYPE: Advance an 8-bit maximal-length LFSR and choose TYPE 0..6.
; MyCpu exposes no free-running timer or player input to provide an entropy
; seed, so the fixed 0xA5 seed makes the pseudo-random sequence repeatable.
; The left-shift polynomial is x^8+x^6+x^5+x^4+1 (XOR 0x1D on old bit 7).
; The LFSR visits every nonzero byte. Reject 0xFD..0xFF, leaving 1..252
; (252 states, exactly 36 per piece); subtract one, then reduce modulo seven.
; This rejection step avoids modulo bias for the nonzero LFSR state space.
; Clobbers A and carry; preserves X and all game/statistics variables.
; -----------------------------------------------------------------------------
NEXT_PIECE_TYPE
LFSR_STEP
          LDA s.RNG_STATE
          SLLA
          JRNC LFSR_NO_TAP
          XORA #0x1D
LFSR_NO_TAP
          STA s.RNG_STATE
          CMPA #0xFD
          JRUGE LFSR_STEP
          DECA              ; Map accepted states 1..252 to values 0..251
LFSR_MOD7
          CMPA #0x07
          JRNC LFSR_DONE
          ADDA #0xF9        ; Add -7 modulo 256
          JMP LFSR_MOD7
LFSR_DONE
          STA s.TYPE
          RTS

; -----------------------------------------------------------------------------
; GAME_END: Display game over, then restart the program.
; -----------------------------------------------------------------------------
GAME_END
          JSR RECORD_GAME     ; Update best score and completed-game count
          JSR LCD_GAMEOVER
          LDA #0x01
          STA s.HOLDING
          LDA s.GRAPHICS
          TEQA #0x00
          JNE GAME_HOLD
          JSR DRAW_BOARD
          LDX #GAMEOVER_TEXT
          JSR UART_PRINT
          JMP GAME_HOLD

; RECORD_GAME: called exactly once for each finished game.
; BEST_LINES is an unsigned 8-bit value, matching LINES.
; GAMES_HI:GAMES_LO is a 16-bit count of completed games.
RECORD_GAME
          LDA s.LINES
          CMPA BEST_LINES
          JRUGE RECORD_BEST
          JMP RECORD_COUNT
RECORD_BEST
          STA s.BEST_LINES
RECORD_COUNT
          LDA s.GAMES_LO
          INCA
          STA s.GAMES_LO
          TEQA #0x00         ; Increment high byte on low-byte overflow
          JNE RECORD_DONE
          LDA s.GAMES_HI
          INCA
          STA s.GAMES_HI
RECORD_DONE
          RTS

; FAST SEARCH: two rotations and all ten columns (0..9).
; For each candidate, drop virtually until collision, keeping deepest landing.

; -----------------------------------------------------------------------------
; FIND_BEST: Evaluate twenty candidate landings (2 rotations x 10 columns).
; -----------------------------------------------------------------------------
FIND_BEST
          CLRA
          STA s.FOUND
          STA s.CANDROT
          ; Count empty rows from the top once per piece.
          STA s.FIRST_ROW
          LDX #0x6F00
FIND_TOP
          LDA (X)
          TEQA #0x00
          JNE SEARCH_ROT
          INCX
          LDA s.FIRST_ROW
          INCA
          STA s.FIRST_ROW
          TEQA #0x0C
          JNE FIND_TOP

; -----------------------------------------------------------------------------
; SEARCH_ROT: Begin evaluating a rotation.
; -----------------------------------------------------------------------------
SEARCH_ROT
          ; Resolve four byte offsets once for all ten columns.
          LDA s.CANDROT
          STA s.ROT
          JSR SHAPE_START
          LDA (X)
          STA s.DX
          INCX
          LDA (X)
          STA s.YOFF0
          SLLA
          SLLA
          SLLA
          SLLA
          ADDA DX
          STA s.OFF0
          INCX
          LDA (X)
          STA s.DX
          INCX
          LDA (X)
          STA s.YOFF1
          SLLA
          SLLA
          SLLA
          SLLA
          ADDA DX
          STA s.OFF1
          INCX
          LDA (X)
          STA s.DX
          INCX
          LDA (X)
          STA s.YOFF2
          SLLA
          SLLA
          SLLA
          SLLA
          ADDA DX
          STA s.OFF2
          INCX
          LDA (X)
          STA s.DX
          INCX
          LDA (X)
          STA s.YOFF3
          SLLA
          SLLA
          SLLA
          SLLA
          ADDA DX
          STA s.OFF3
          ; Deepest occupied offset sets the first landing worth testing.
          ; All earlier origins fit vertically, and X is checked on that probe.
          LDA s.YOFF0
          CMPA YOFF1
          JRUGE MAX_TWO
          LDA s.YOFF1
MAX_TWO
          CMPA YOFF2
          JRUGE MAX_THREE
          LDA s.YOFF2
MAX_THREE
          CMPA YOFF3
          JRUGE MAX_FOUR
          LDA s.YOFF3
MAX_FOUR
          STA s.TMP
          LDA s.FIRST_ROW
          CMPA TMP
          JRUGE SUB_HEIGHT
          CLRA
          JMP SKIP_READY
SUB_HEIGHT
          LDA s.TMP
          NOTA
          ADDA FIRST_ROW
          CMPA #0xFF
          JRUGE AT_TOP
          JMP SKIP_READY
AT_TOP
          CLRA
SKIP_READY
          STA s.STARTY
          SLLA
          SLLA
          SLLA
          SLLA
          STA s.STARTBASE
          CLRA
          STA s.CANDX
SEARCH_X
          LDA s.CANDX
          ADDA STARTBASE
          STA s.BASE
          LDA s.CANDX
          ORA #0x80
          NOTA
          STA LEDPORT
          LDA s.STARTY
          STA s.POSY
TRY_DOWN
          ; The right wall and floor are nonzero sentinels. Probe the same
          ; four cells as CHECK_PIECE, including at spawn and under overhangs.
          LDA s.BASE
          ADDA OFF0
          STA s.ADDR_LO
          LDX s.ADDR_HI
          LDA (X)
          TEQA #0x00
          JNE CAND_LANDED
          LDA s.BASE
          ADDA OFF1
          STA s.ADDR_LO
          LDX s.ADDR_HI
          LDA (X)
          TEQA #0x00
          JNE CAND_LANDED
          LDA s.BASE
          ADDA OFF2
          STA s.ADDR_LO
          LDX s.ADDR_HI
          LDA (X)
          TEQA #0x00
          JNE CAND_LANDED
          LDA s.BASE
          ADDA OFF3
          STA s.ADDR_LO
          LDX s.ADDR_HI
          LDA (X)
          TEQA #0x00
          JNE CAND_LANDED
          LDA s.BASE
          ADDA #0x10
          STA s.BASE
          LDA s.POSY
          INCA
          STA s.POSY
          JMP TRY_DOWN
CAND_LANDED
          LDA s.POSY
          TEQA STARTY
          JEQ NEXT_X
          DECA
          STA s.POSY
          JSR SCORE_CANDIDATE
          LDA s.FOUND
          TEQA #0x00
          JEQ NEW_BEST
          LDA s.SCORE
          CMPA BESTSCORE
          JRUGE SCORE_GE
          JMP NEXT_X
SCORE_GE
          TEQA BESTSCORE
          JNE NEW_BEST
          LDA s.POSY
          CMPA BESTY
          JRUGE NEW_BEST
          JMP NEXT_X

; -----------------------------------------------------------------------------
; NEW_BEST: Remember the highest scoring candidate and its landing position.
; -----------------------------------------------------------------------------
NEW_BEST
          LDA #0x01
          STA s.FOUND
          LDA s.SCORE
          STA s.BESTSCORE
          LDA s.POSY
          STA s.BESTY
          LDA s.CANDX
          STA s.BESTX
          LDA s.CANDROT
          STA s.BESTROT

; -----------------------------------------------------------------------------
; NEXT_X: Move to the next column; then the next rotation.
; -----------------------------------------------------------------------------
NEXT_X
          LDA s.CANDX
          INCA
          STA s.CANDX
          TEQA #0x0A
          JNE SEARCH_X
          LDA s.CANDROT
          INCA
          STA s.CANDROT
          TEQA #0x02
          JEQ SEARCH_DONE
          JMP SEARCH_ROT
SEARCH_DONE
          RTS
; Row totals live at $6F00..$6F0B, the row is the low address byte. Temporarily count all four blocks,
; then award 32 for a full row or 4 for 8-9 cells, once per block.
; Equal Y offsets deliberately share a counter. Restore before returning.
SCORE_CANDIDATE
          LDA s.POSY
          STA s.SCORE
          JSR ADD_COUNTS
          LDA s.POSY
          ADDA YOFF0
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ FULL0
          CMPA #0x08
          JRUGE NEAR0
          JMP SCORED0
FULL0
          LDA s.SCORE
          ADDA #0x20
          STA s.SCORE
          JMP SCORED0
NEAR0
          LDA s.SCORE
          ADDA #0x04
          STA s.SCORE
SCORED0
          LDA s.POSY
          ADDA YOFF1
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ FULL1
          CMPA #0x08
          JRUGE NEAR1
          JMP SCORED1
FULL1
          LDA s.SCORE
          ADDA #0x20
          STA s.SCORE
          JMP SCORED1
NEAR1
          LDA s.SCORE
          ADDA #0x04
          STA s.SCORE
SCORED1
          LDA s.POSY
          ADDA YOFF2
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ FULL2
          CMPA #0x08
          JRUGE NEAR2
          JMP SCORED2
FULL2
          LDA s.SCORE
          ADDA #0x20
          STA s.SCORE
          JMP SCORED2
NEAR2
          LDA s.SCORE
          ADDA #0x04
          STA s.SCORE
SCORED2
          LDA s.POSY
          ADDA YOFF3
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ FULL3
          CMPA #0x08
          JRUGE NEAR3
          JMP SCORED3
FULL3
          LDA s.SCORE
          ADDA #0x20
          STA s.SCORE
          JMP SCORED3
NEAR3
          LDA s.SCORE
          ADDA #0x04
          STA s.SCORE
SCORED3
          LDA s.POSY
          ADDA YOFF0
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          DECA
          STA (X)
          LDA s.POSY
          ADDA YOFF1
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          DECA
          STA (X)
          LDA s.POSY
          ADDA YOFF2
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          DECA
          STA (X)
          LDA s.POSY
          ADDA YOFF3
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          DECA
          STA (X)
          RTS
ADD_COUNTS
          LDA s.POSY
          ADDA YOFF0
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          INCA
          STA (X)
          LDA s.POSY
          ADDA YOFF1
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          INCA
          STA (X)
          LDA s.POSY
          ADDA YOFF2
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          INCA
          STA (X)
          LDA s.POSY
          ADDA YOFF3
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          INCA
          STA (X)
          RTS
; ERASE_PIECE: Undo the candidate placement so the board is unchanged.
; -----------------------------------------------------------------------------
ERASE_PIECE
          JSR SHAPE_START
          LDA #0x04
          STA s.BLOCKS
ERASE_BLOCK
          LDX s.SHAPEPTR
          LDA (X)
          STA s.DX
          INCX
          LDA (X)
          STA s.DY
          INCX
          STX SHAPEPTR
          LDA s.POSX
          ADDA DX
          STA s.COL
          LDA s.POSY
          ADDA DY
          STA s.ROW
          JSR CELL_ADDRESS
          CLRA
          STA (X)
          LDA s.BLOCKS
          DECA
          STA s.BLOCKS
          JNE ERASE_BLOCK
          RTS
; Each shape consists of 4 blocks, each with X,Y offsets.
; Each rotation occupies 8 bytes, each piece occupies 32 bytes.
; SHAPES is at a fixed RAM address; compute index TYPE*32+ROT*8.

; -----------------------------------------------------------------------------
; SHAPE_START: Locate TYPE and ROT data in RAM shape table.
; -----------------------------------------------------------------------------
SHAPE_START
          ; SHAPES is page aligned at $1100. Max offset (6*4+3)*8 = 216.
          ; All 224 coordinate bytes fit within the same 256-byte page.
          LDA #0x11
          STA s.SHAPEPTR
          LDA s.TYPE
          SLLA
          SLLA
          ADDA ROT
          SLLA
          SLLA
          SLLA
          STA s.SHAPE_LO
          LDX s.SHAPEPTR
          RTS
; Check current shape at POSX,POSY. Return A=1 valid, 0 blocked.

; -----------------------------------------------------------------------------
; CHECK_PIECE: Test four blocks for collisions; return A=1 or A=0.
; -----------------------------------------------------------------------------
CHECK_PIECE
          JSR SHAPE_START
          LDA #0x04
          STA s.BLOCKS
CHECK_BLOCK
          LDX s.SHAPEPTR
          LDA (X)
          STA s.DX
          INCX
          LDA (X)
          STA s.DY
          INCX
          STX SHAPEPTR
          LDA s.POSX
          ADDA DX
          STA s.COL
          LDA s.POSY
          ADDA DY
          STA s.ROW
          JSR GET_CELL
          TEQA #0x00
          JEQ PIECE_BLOCKED
          LDA s.BLOCKS
          DECA
          STA s.BLOCKS
          JNE CHECK_BLOCK
          LDA #0x01
          RTS
PIECE_BLOCKED
          CLRA
          RTS

; -----------------------------------------------------------------------------
; PUT_PIECE: Write all four blocks of the current piece to board RAM.
; -----------------------------------------------------------------------------
PUT_PIECE
          JSR SHAPE_START
          LDA #0x04
          STA s.BLOCKS
PUT_BLOCK
          LDX s.SHAPEPTR
          LDA (X)
          STA s.DX
          INCX
          LDA (X)
          STA s.DY
          INCX
          STX SHAPEPTR
          LDA s.POSX
          ADDA DX
          STA s.COL
          LDA s.POSY
          ADDA DY
          STA s.ROW
          JSR CELL_ADDRESS
          LDA s.TYPE
          INCA
          STA (X)
          LDA s.BLOCKS
          DECA
          STA s.BLOCKS
          JNE PUT_BLOCK
          RTS

; -----------------------------------------------------------------------------
; GET_CELL: Read a board cell, accounting for board bounds.
; -----------------------------------------------------------------------------
GET_CELL
          LDA s.ROW
          CMPA #0x0C
          JRUGE CELL_BLOCKED
          LDA s.COL
          CMPA #0x0A
          JRUGE CELL_BLOCKED
          JSR CELL_ADDRESS
          LDA (X)
          TEQA #0x00
          JNE CELL_BLOCKED
          LDA #0x01
          RTS
CELL_BLOCKED
          CLRA
          RTS

 ; -----------------------------------------------------------------------------
; CELL_ADDRESS: Fast board address calculation.
;
; Input: ROW (0..11), COL (0..9).
; Output: X = BOARD + ROW*16 + COL.
; Board is 0x0300..0x03BF, so the high address byte stays 0x03.
; ADDR_HI:ADDR_LO was initialized by STX #BOARD in START.
; No loop and no repeated INCX instructions: four shifts + one add.
; X is loaded from the two consecutive RAM bytes of the pointer.
; The caller must ensure ROW and COL are within the board.
; -----------------------------------------------------------------------------
CELL_ADDRESS
          LDA s.ROW
          SLLA              ; Multiply row by 2
          SLLA              ; Multiply row by 4
          SLLA              ; Multiply row by 8
          SLLA              ; Multiply row by 16 (ROW_STRIDE)
          ADDA COL          ; Add column offset; max result = 185
          STA s.ADDR_LO       ; Update low byte of board pointer
          LDX s.ADDR_HI       ; Load complete 16-bit pointer into X
          RTS

; -----------------------------------------------------------------------------
; CLEAR_BOARD: Reset the 10x12 playfield in RAM.
; -----------------------------------------------------------------------------
CLEAR_BOARD
          LDX #BOARD      ; Board base address, defined once in EQU section
          LDA #0xC0
          STA s.IDX
CLEAR_BOARD_LOOP
          CLRA
          STA (X)
          INCX
          LDA s.IDX
          DECA
          STA s.IDX
          JNE CLEAR_BOARD_LOOP
          ; Padded row stride allows three wall bytes; no shape is wider
          ; than four cells. Each orientation touches every intermediate row.
          LDA #0xFF
          STA 0x030A
          STA 0x030B
          STA 0x030C
          STA 0x031A
          STA 0x031B
          STA 0x031C
          STA 0x032A
          STA 0x032B
          STA 0x032C
          STA 0x033A
          STA 0x033B
          STA 0x033C
          STA 0x034A
          STA 0x034B
          STA 0x034C
          STA 0x035A
          STA 0x035B
          STA 0x035C
          STA 0x036A
          STA 0x036B
          STA 0x036C
          STA 0x037A
          STA 0x037B
          STA 0x037C
          STA 0x038A
          STA 0x038B
          STA 0x038C
          STA 0x039A
          STA 0x039B
          STA 0x039C
          STA 0x03AA
          STA 0x03AB
          STA 0x03AC
          STA 0x03BA
          STA 0x03BB
          STA 0x03BC
          STA 0x03C0
          STA 0x03C1
          STA 0x03C2
          STA 0x03C3
          STA 0x03C4
          STA 0x03C5
          STA 0x03C6
          STA 0x03C7
          STA 0x03C8
          STA 0x03C9
          STA 0x03CA
          STA 0x03CB
          STA 0x03CC
          LDA #0x6F
          STA s.COUNT_HI
          CLRA
          STA 0x6F00
          STA 0x6F01
          STA 0x6F02
          STA 0x6F03
          STA 0x6F04
          STA 0x6F05
          STA 0x6F06
          STA 0x6F07
          STA 0x6F08
          STA 0x6F09
          STA 0x6F0A
          STA 0x6F0B
          RTS

; -----------------------------------------------------------------------------
; CLEAR_LINES: Detect full rows, shift rows down, increment LINES.
; -----------------------------------------------------------------------------
CLEAR_LINES
          LDA #0x0B
          STA s.ROW
SCAN_ROW
          LDA s.ROW
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ ROW_FULL
          LDA s.ROW
          TEQA #0x00
          JEQ CLEAR_DONE
          DECA
          STA s.ROW
          JMP SCAN_ROW
ROW_FULL
          LDA s.LINES
          INCA
          STA s.LINES
          LDA s.TOTAL_LO      ; Count every completed row across all games
          INCA
          STA s.TOTAL_LO
          TEQA #0x00        ; Carry into the high byte on wraparound
          JNE SHIFT_ROW
          LDA s.TOTAL_HI
          INCA
          STA s.TOTAL_HI
SHIFT_ROW
          LDA s.ROW
          TEQA #0x00
          JEQ ZERO_TOP
          DECA
          STA s.COUNT_LO
          LDX s.COUNT_HI
          LDA (X)
          INCX
          STA (X)
          CLRA
          STA s.COL
SHIFT_COL
          LDA s.ROW
          DECA
          STA s.ROW
          JSR CELL_ADDRESS
          LDA (X)
          STA s.VAL
          LDA s.ROW
          INCA
          STA s.ROW
          JSR CELL_ADDRESS
          LDA s.VAL
          STA (X)
          LDA s.COL
          INCA
          STA s.COL
          TEQA #0x0A
          JNE SHIFT_COL
          LDA s.ROW
          DECA
          STA s.ROW
          JMP SHIFT_ROW
ZERO_TOP
          CLRA
          STA 0x6F00
          STA s.COL
ZERO_COL
          JSR CELL_ADDRESS
          CLRA
          STA (X)
          LDA s.COL
          INCA
          STA s.COL
          TEQA #0x0A
          JNE ZERO_COL
          LDA #0x0B
          STA s.ROW
          JMP SCAN_ROW
CLEAR_DONE
          RTS

; -----------------------------------------------------------------------------
; DRAW_BOARD: Render playfield and current piece to Tera Term.
; -----------------------------------------------------------------------------
DRAW_BOARD
          JSR ANSI_BOARD_POS
          LDA #0xFF
          STA s.CURCOLOR
          CLRA
          JSR SET_COLOR_A
          CLRA
          STA s.ROW
DRAW_ROW
          LDA #0x7C
          JSR UART_TX
          CLRA
          STA s.COL
          JSR CELL_ADDRESS  ; Resolve the 16-byte stride once per row.
DRAW_COL
          ; SET_COLOR_A and UART_TX preserve X.
          LDA (X)
          TEQA #0x00
          JNE DRAW_COLORED
          JSR SET_COLOR_A
          LDA #0x20
          JSR UART_TX
          JMP DRAW_NEXT
DRAW_COLORED
          JSR SET_COLOR_A
          LDA #0x23
          JSR UART_TX
DRAW_NEXT
          INCX
          LDA s.COL
          INCA
          STA s.COL
          TEQA #0x0A
          JNE DRAW_COL
          CLRA
          JSR SET_COLOR_A
          LDA #0x7C
          JSR UART_TX
          JSR UART_NEWLINE
          LDA s.ROW
          INCA
          STA s.ROW
          TEQA #0x0C
          JNE DRAW_ROW
          LDX #STATUS_TEXT
          JSR UART_PRINT
          JSR UART_NEWLINE
          LDX #LINES_TEXT
          JSR UART_PRINT
          LDA s.LINES
          STA s.DIGIT
          CLRA
          STA s.TENS
LINE_TENS_LOOP
          LDA s.DIGIT
          CMPA #0x0A
          JRUGE LINE_SUB_TEN
          JMP LINE_DIGITS
LINE_SUB_TEN
          ADDA #0xF6
          STA s.DIGIT
          LDA s.TENS
          INCA
          STA s.TENS
          JMP LINE_TENS_LOOP
LINE_DIGITS
          LDA s.TENS
          ADDA #0x30
          JSR UART_TX
          LDA s.DIGIT
          ADDA #0x30
          JSR UART_TX
          CLRA
          JSR SET_COLOR_A
          JSR UART_NEWLINE
          JSR DRAW_STATS     ; Print cumulative values below the board
          RTS
; A=0 for default text, 1..7 for piece colors (ANSI 31..37).
; Emit escape sequence only when color changes.

; -----------------------------------------------------------------------------
; -----------------------------------------------------------------------------
; DRAW_STATS: Print persistent counters in decimal (not hexadecimal).
; Counters are unchanged; only the UART presentation is different.
; Output is fixed-width decimal: TOTAL=00010 GAMES=00005 BEST=00002.
; UART_DEC16 supports the complete unsigned 16-bit range (0..65535).
; -----------------------------------------------------------------------------
DRAW_STATS
          LDX #STATS_TOTAL_TEXT
          JSR UART_PRINT
          LDA s.TOTAL_HI
          STA s.DEC_HI
          LDA s.TOTAL_LO
          STA s.DEC_LO
          JSR UART_DEC16
          LDX #STATS_GAMES_TEXT
          JSR UART_PRINT
          LDA s.GAMES_HI
          STA s.DEC_HI
          LDA s.GAMES_LO
          STA s.DEC_LO
          JSR UART_DEC16
          LDX #STATS_BEST_TEXT
          JSR UART_PRINT
          CLRA
          STA s.DEC_HI
          LDA s.BEST_LINES
          STA s.DEC_LO
          JSR UART_DEC16
          JSR UART_NEWLINE
          RTS

; UART_DEC16: Print unsigned 16-bit DEC_HI:DEC_LO in base 10.
; Repeatedly subtract each decimal place (10000,1000,100,10,1),
; counting at most nine subtractions per place. No division needed.
UART_DEC16
          JSR DEC_PLACE_10000
          JSR DEC_PLACE_1000
          JSR DEC_PLACE_100
          JSR DEC_PLACE_10
          JSR DEC_PLACE_1
          RTS

; Decimal place 10000: compare remaining value, subtract while >= 10000.
DEC_PLACE_10000
          CLRA
          STA s.DEC_DIGIT
DEC_10000_LOOP
          LDA s.DEC_HI
          CMPA #0x27       ; High byte of 10000
          JRUGE DEC_10000_HI_OK
          JMP DEC_10000_PRINT
DEC_10000_HI_OK
          TEQA #0x27
          JNE DEC_10000_SUB
          LDA s.DEC_LO
          CMPA #0x10       ; Low byte of 10000
          JRUGE DEC_10000_SUB
          JMP DEC_10000_PRINT
DEC_10000_SUB
          LDA s.DEC_LO
          CMPA #0x10       ; Detect low-byte borrow
          JRUGE DEC_10000_NO_BORROW
          LDA s.DEC_HI
          DECA
          STA s.DEC_HI
DEC_10000_NO_BORROW
          LDA s.DEC_LO
          ADDA #0xF0       ; Subtract low byte, modulo 256
          STA s.DEC_LO
          LDA s.DEC_HI
          ADDA #0xD9       ; Subtract high byte
          STA s.DEC_HI
          LDA s.DEC_DIGIT
          INCA
          STA s.DEC_DIGIT
          JMP DEC_10000_LOOP
DEC_10000_PRINT
          LDA s.DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; Decimal place 1000: compare remaining value, subtract while >= 1000.
DEC_PLACE_1000
          CLRA
          STA s.DEC_DIGIT
DEC_1000_LOOP
          LDA s.DEC_HI
          CMPA #0x03       ; High byte of 1000
          JRUGE DEC_1000_HI_OK
          JMP DEC_1000_PRINT
DEC_1000_HI_OK
          TEQA #0x03
          JNE DEC_1000_SUB
          LDA s.DEC_LO
          CMPA #0xE8       ; Low byte of 1000
          JRUGE DEC_1000_SUB
          JMP DEC_1000_PRINT
DEC_1000_SUB
          LDA s.DEC_LO
          CMPA #0xE8       ; Detect low-byte borrow
          JRUGE DEC_1000_NO_BORROW
          LDA s.DEC_HI
          DECA
          STA s.DEC_HI
DEC_1000_NO_BORROW
          LDA s.DEC_LO
          ADDA #0x18       ; Subtract low byte, modulo 256
          STA s.DEC_LO
          LDA s.DEC_HI
          ADDA #0xFD       ; Subtract high byte
          STA s.DEC_HI
          LDA s.DEC_DIGIT
          INCA
          STA s.DEC_DIGIT
          JMP DEC_1000_LOOP
DEC_1000_PRINT
          LDA s.DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; Decimal place 100: compare remaining value, subtract while >= 100.
DEC_PLACE_100
          CLRA
          STA s.DEC_DIGIT
DEC_100_LOOP
          LDA s.DEC_HI
          CMPA #0x00       ; High byte of 100
          JRUGE DEC_100_HI_OK
          JMP DEC_100_PRINT
DEC_100_HI_OK
          TEQA #0x00
          JNE DEC_100_SUB
          LDA s.DEC_LO
          CMPA #0x64       ; Low byte of 100
          JRUGE DEC_100_SUB
          JMP DEC_100_PRINT
DEC_100_SUB
          LDA s.DEC_LO
          CMPA #0x64       ; Detect low-byte borrow
          JRUGE DEC_100_NO_BORROW
          LDA s.DEC_HI
          DECA
          STA s.DEC_HI
DEC_100_NO_BORROW
          LDA s.DEC_LO
          ADDA #0x9C       ; Subtract low byte, modulo 256
          STA s.DEC_LO
          LDA s.DEC_HI
          ADDA #0x00       ; Subtract high byte
          STA s.DEC_HI
          LDA s.DEC_DIGIT
          INCA
          STA s.DEC_DIGIT
          JMP DEC_100_LOOP
DEC_100_PRINT
          LDA s.DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; Decimal place 10: compare remaining value, subtract while >= 10.
DEC_PLACE_10
          CLRA
          STA s.DEC_DIGIT
DEC_10_LOOP
          LDA s.DEC_HI
          CMPA #0x00       ; High byte of 10
          JRUGE DEC_10_HI_OK
          JMP DEC_10_PRINT
DEC_10_HI_OK
          TEQA #0x00
          JNE DEC_10_SUB
          LDA s.DEC_LO
          CMPA #0x0A       ; Low byte of 10
          JRUGE DEC_10_SUB
          JMP DEC_10_PRINT
DEC_10_SUB
          LDA s.DEC_LO
          CMPA #0x0A       ; Detect low-byte borrow
          JRUGE DEC_10_NO_BORROW
          LDA s.DEC_HI
          DECA
          STA s.DEC_HI
DEC_10_NO_BORROW
          LDA s.DEC_LO
          ADDA #0xF6       ; Subtract low byte, modulo 256
          STA s.DEC_LO
          LDA s.DEC_HI
          ADDA #0x00       ; Subtract high byte
          STA s.DEC_HI
          LDA s.DEC_DIGIT
          INCA
          STA s.DEC_DIGIT
          JMP DEC_10_LOOP
DEC_10_PRINT
          LDA s.DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; Decimal place 1: compare remaining value, subtract while >= 1.
DEC_PLACE_1
          CLRA
          STA s.DEC_DIGIT
DEC_1_LOOP
          LDA s.DEC_HI
          CMPA #0x00       ; High byte of 1
          JRUGE DEC_1_HI_OK
          JMP DEC_1_PRINT
DEC_1_HI_OK
          TEQA #0x00
          JNE DEC_1_SUB
          LDA s.DEC_LO
          CMPA #0x01       ; Low byte of 1
          JRUGE DEC_1_SUB
          JMP DEC_1_PRINT
DEC_1_SUB
          LDA s.DEC_LO
          CMPA #0x01       ; Detect low-byte borrow
          JRUGE DEC_1_NO_BORROW
          LDA s.DEC_HI
          DECA
          STA s.DEC_HI
DEC_1_NO_BORROW
          LDA s.DEC_LO
          ADDA #0xFF       ; Subtract low byte, modulo 256
          STA s.DEC_LO
          LDA s.DEC_HI
          ADDA #0x00       ; Subtract high byte
          STA s.DEC_HI
          LDA s.DEC_DIGIT
          INCA
          STA s.DEC_DIGIT
          JMP DEC_1_LOOP
DEC_1_PRINT
          LDA s.DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; UART_HEX_BYTE: print A as two hexadecimal digits.
; LCDTMP holds the original byte while the high nibble is printed.
UART_HEX_BYTE
          STA s.LCDTMP
          SRLA
          SRLA
          SRLA
          SRLA
          JSR UART_HEX_DIGIT
          LDA s.LCDTMP
          JSR UART_HEX_DIGIT
          RTS

; UART_HEX_DIGIT: print low nibble of A as 0..9 or A..F.
UART_HEX_DIGIT
          ANDA #0x0F
          CMPA #0x0A
          JRUGE UART_HEX_LETTER
          ADDA #0x30       ; ASCII digit '0' offset
          JSR UART_TX
          RTS
UART_HEX_LETTER
          ADDA #0x37       ; ASCII letter 'A' offset
          JSR UART_TX
          RTS

; SET_COLOR_A: Set ANSI color only when different from current color.
; -----------------------------------------------------------------------------
SET_COLOR_A
          STA s.SAVEA
          TEQA CURCOLOR
          JEQ COLOR_DONE
          LDA s.SAVEA
          STA s.CURCOLOR
          LDA #0x1B
          JSR UART_TX
          LDA #0x5B
          JSR UART_TX
          LDA s.SAVEA
          TEQA #0x00
          JEQ COLOR_DEFAULT
          LDA #0x33
          JSR UART_TX
          LDA s.SAVEA
          ADDA #0x30
          JSR UART_TX
          JMP COLOR_END
COLOR_DEFAULT
          LDA #0x30
          JSR UART_TX
COLOR_END
          LDA #0x6D
          JSR UART_TX
COLOR_DONE
          RTS
; DEC private mode 25. The terminal may attach after the PC uploader exits.
HIDE_CURSOR
          LDX #CURSOR_OFF
          JMP UART_PRINT
CURSOR_OFF
          DB 0x1B
          .ASCII "[?25l"
CURSOR_ON
          DB 0x1B
          .ASCII "[?25h"
ANSI_CLEAR
          LDA #0x1B
          JSR UART_TX
          LDA #0x5B
          JSR UART_TX
          LDA #0x32
          JSR UART_TX
          LDA #0x4A
          JSR UART_TX
          RTS
ANSI_HOME
          LDA #0x1B
          JSR UART_TX
          LDA #0x5B
          JSR UART_TX
          LDA #0x48
          JSR UART_TX
          RTS
ANSI_BOARD_POS
          JSR HIDE_CURSOR
          LDA #0x1B
          JSR UART_TX
          LDA #0x5B
          JSR UART_TX
          LDA #0x33
          JSR UART_TX
          LDA #0x3B
          JSR UART_TX
          LDA #0x31
          JSR UART_TX
          LDA #0x48
          JSR UART_TX
          RTS

; -----------------------------------------------------------------------------
; UART_PRINT: Send a zero-terminated RAM string over UART.
; -----------------------------------------------------------------------------
UART_PRINT
UART_PRINT_NEXT
          LDA (X)
          TEQA #0x00
          JEQ UART_PRINT_DONE
          JSR UART_TX
          INCX
          JMP UART_PRINT_NEXT
UART_PRINT_DONE
          RTS

; -----------------------------------------------------------------------------
; UART_NEWLINE: Send carriage return and line feed.
; -----------------------------------------------------------------------------
UART_NEWLINE
          LDA #0x0D
          JSR UART_TX
          LDA #0x0A
          JSR UART_TX
          RTS
; LCD dashboard. LCD command/data are memory-mapped.
; The short delay loops follow the proven diagnostic program.

; -----------------------------------------------------------------------------
; LCD_INIT: Initialize LCD controller and clear its display.
; -----------------------------------------------------------------------------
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
          JSR LCD_CLEAR_WAIT
          RTS
LCD_CLEAR_WAIT
          LDA #0xFF
LCD_CLEAR_LOOP
          DECA
          JNE LCD_CLEAR_LOOP
          RTS
LCD_ROW1
          LDA #0x80
          STA LCD_CMD
          RTS
LCD_ROW2
          LDA #0xC0
          STA LCD_CMD
          RTS
; Print a zero-terminated RAM string using X.
LCD_PRINT
          LDA (X)
          TEQA #0x00
          JEQ LCD_PRINT_DONE
          STA LCD_DATA
          INCX
          JMP LCD_PRINT
LCD_PRINT_DONE
          RTS
; Print one hex digit from A, preserving neither A nor X.
LCD_HEX_DIGIT
          ANDA #0x0F
          CMPA #0x0A
          JRUGE LCD_HEX_LETTER
          ADDA #0x30
          STA LCD_DATA
          RTS
LCD_HEX_LETTER
          ADDA #0x37
          STA LCD_DATA
          RTS
LCD_HEX_BYTE
          STA s.LCDTMP
          SRLA
          SRLA
          SRLA
          SRLA
          JSR LCD_HEX_DIGIT
          LDA s.LCDTMP
          JSR LCD_HEX_DIGIT
          RTS
; Show current piece number 0..6 and total lines as two hex digits.

; -----------------------------------------------------------------------------
; LCD_STATUS: Show piece identity and cleared line count on LCD.
; -----------------------------------------------------------------------------
LCD_STATUS
          JSR LCD_ROW1
          LDX #LCD_PIECE_TEXT
          JSR LCD_PRINT
          LDA s.TYPE
          ADDA #0x31
          STA LCD_DATA
          JSR LCD_ROW2
          LDX #LCD_LINES_TEXT
          JSR LCD_PRINT
          LDA s.LINES
          JSR LCD_HEX_BYTE
          LDX #LCD_SUFFIX_TEXT
          JSR LCD_PRINT
          RTS

; -----------------------------------------------------------------------------
; LCD_SEARCH: Show search activity while AI computes.
; -----------------------------------------------------------------------------
LCD_SEARCH
          JSR LCD_ROW1
          LDX #LCD_SEARCH_TEXT
          JSR LCD_PRINT
          RTS

; -----------------------------------------------------------------------------
; LCD_GAMEOVER: Show game-over message on LCD.
; -----------------------------------------------------------------------------
LCD_GAMEOVER
          JSR LCD_ROW1
          LDX #LCD_OVER_TEXT
          JSR LCD_PRINT
          RTS

; -----------------------------------------------------------------------------
; 16550 setup and transmit routines.
; 1.8432 MHz input clock / (16 * divisor 6) = 19200 baud.
; 8 data bits, no parity, one stop bit; polling mode, no interrupts.
; -----------------------------------------------------------------------------
UART_INIT
          LDA #0x80       ; Enable divisor latch access (DLAB)
          STA UART_LCR
          LDA #0x06       ; Divisor low byte: 1.8432 MHz / (16 * 19200)
          STA UART_DLL
          CLRA
          STA UART_IER_DLM ; Divisor high byte = 0
          LDA #0x03       ; DLAB=0, 8N1
          STA UART_LCR
          LDA #0x07       ; Enable and clear both FIFOs, 14-byte trigger
          STA UART_IIR_FCR
          RTS

; Input A = character. Wait for LSR.THRE, then write the byte to THR.
; Preserves the input byte while polling; UART hardware generates the frame.
UART_TX
          PSHA
UART_TX_WAIT
          LDA UART_LSR
          ANDA #0x20      ; Transmitter holding register empty (THRE)
          TEQA #0x00
          JEQ UART_TX_WAIT
          POPA
          STA UART_THR
          RTS
TITLE_TEXT
          .ASCII "MYCPU TETRIS V12 RAM"
HELP_TEXT
          .ASCII "M PLAY / I NORMAL / F FAST / T TURBO / Q QUIT"
GAMEOVER_TEXT
          .ASCII " GAME OVER - RESTARTING "
STATUS_TEXT
          .ASCII "+----------+"
LINES_TEXT
          .ASCII "LINES: "
STATS_TOTAL_TEXT
          .ASCII " TOTAL="
STATS_GAMES_TEXT
          .ASCII " GAMES="
STATS_BEST_TEXT
          .ASCII " BEST="
          ORG/0x1100
; I rotation 0
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x02
          DB 0x00
          DB 0x03
          DB 0x00
; I rotation 1
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x02
          DB 0x00
          DB 0x03
; I rotation 2
          DB 0x03
          DB 0x00
          DB 0x02
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
; I rotation 3
          DB 0x00
          DB 0x03
          DB 0x00
          DB 0x02
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x00
; O rotation 0
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x01
; O rotation 1
          DB 0x01
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x01
; O rotation 2
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
; O rotation 3
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x00
; T rotation 0
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x02
          DB 0x01
; T rotation 1
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x02
; T rotation 2
          DB 0x01
          DB 0x01
          DB 0x02
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
; T rotation 3
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x02
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x00
; L rotation 0
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x02
          DB 0x01
          DB 0x02
; L rotation 1
          DB 0x02
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x01
; L rotation 2
          DB 0x01
          DB 0x02
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
; L rotation 3
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x02
          DB 0x01
          DB 0x02
          DB 0x00
; J rotation 0
          DB 0x01
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x02
          DB 0x01
          DB 0x02
; J rotation 1
          DB 0x02
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x01
; J rotation 2
          DB 0x00
          DB 0x02
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
; J rotation 3
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x02
          DB 0x01
          DB 0x02
          DB 0x00
; S rotation 0
          DB 0x01
          DB 0x00
          DB 0x02
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x01
; S rotation 1
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x02
          DB 0x00
          DB 0x00
          DB 0x00
          DB 0x01
; S rotation 2
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x01
          DB 0x02
          DB 0x00
          DB 0x01
          DB 0x00
; S rotation 3
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x02
          DB 0x01
          DB 0x01
; Z rotation 0
          DB 0x00
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x02
          DB 0x01
; Z rotation 1
          DB 0x01
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x01
          DB 0x00
          DB 0x02
; Z rotation 2
          DB 0x02
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x00
          DB 0x00
          DB 0x00
; Z rotation 3
          DB 0x00
          DB 0x02
          DB 0x00
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x01
          DB 0x00
; B at 19200 acknowledges with !, then waits at divisor 1 for the next
; viewer command. TEMT protects the final byte on both transitions.
BOOST
          LDA #0x21
          JSR UART_TX
          LDA #0x01
          JSR SET_BAUD
WAIT_VIEW
          LDA UART_LSR
          ANDA #0x01
          TEQA #0x00
          JEQ WAIT_VIEW
          JMP READ_KEY
RESTORE_BAUD
          LDA #0x06
SET_BAUD
          STA s.TMP
TX_DRAIN
          LDA UART_LSR
          ANDA #0x40
          TEQA #0x00
          JEQ TX_DRAIN
          LDA #0x80
          STA UART_LCR
          LDA s.TMP
          STA UART_DLL
          LDA #0x03
          STA UART_LCR
          RTS
; A terminal can reconnect with V. G requests an immediate snapshot even
; halfway through a fall. ANSI remains at 19200 unless B is requested.
CONNECT_ANSI
          JSR RESTORE_BAUD
          CLRA
          STA s.GRAPHICS
          JMP FALL_LOOP
CONNECT_VIEW
          LDA #0x01
          STA s.GRAPHICS
          STA s.SNAPSHOT
GRAPH_FRAME
          ; 0 = moving piece only. For snapshots send 1 + leading empty
          ; rows. Manual mode does not run the AI height scan.
          LDA s.SNAPSHOT
          TEQA #0x00
          JEQ SEND_HEADER
          LDA s.MANUAL
          TEQA #0x00
          JNE SEND_HEADER
          LDA s.FIRST_ROW
          INCA
          STA s.SNAPSHOT
SEND_HEADER
          ; FF FE, snapshot flag, zero-based type, X, Y, 4 pairs of DX/DY.
          LDA #0xFF
          JSR UART_TX
          LDA #0xFE
          JSR UART_TX
          LDA s.SNAPSHOT
          JSR UART_TX
          LDA s.TYPE
          JSR UART_TX
          LDA s.POSX
          JSR UART_TX
          LDA s.POSY
          JSR UART_TX
          JSR SHAPE_START
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA s.SNAPSHOT
          TEQA #0x00
          JEQ READ_KEY
          ; Counters and the locked board change only between pieces.
          LDA s.LINES
          JSR UART_TX
          LDA s.TOTAL_HI
          JSR UART_TX
          LDA s.TOTAL_LO
          JSR UART_TX
          LDA s.GAMES_HI
          JSR UART_TX
          LDA s.GAMES_LO
          JSR UART_TX
          LDA s.BEST_LINES
          JSR UART_TX
          LDA s.SNAPSHOT
          DECA
          STA s.ROW
          TEQA #0x0C
          JEQ SNAP_DONE
          CLRA
          STA s.COL
SNAP_ROW
          JSR CELL_ADDRESS
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA (X)
          JSR UART_TX
          INCX
          LDA s.ROW
          INCA
          STA s.ROW
          TEQA #0x0C
          JNE SNAP_ROW
SNAP_DONE
          CLRA
          STA s.SNAPSHOT
          JMP READ_KEY
LCD_PIECE_TEXT
          .ASCII "PIECE: "
LCD_LINES_TEXT
          .ASCII "LINES: "
LCD_SUFFIX_TEXT
          .ASCII " HEX  "
LCD_SEARCH_TEXT
          .ASCII "AI SEARCH...    "
LCD_OVER_TEXT
          .ASCII "GAME OVER       "
LCD_PAUSE_TEXT
          .ASCII "PAUSED          "
; One tick without a PC key. Only the player's game uses the pad.
PAD_TICK
          LDA s.MANUAL
          TEQA #0x00
          JEQ STEP_PIECE
          JSR PAD_READ
          LDA s.KEYS
          ANDA #0xF0
          TEQA #0x30
          JEQ EXIT_GAME
          LDA s.NEWK
          ANDA #0x10
          TEQA #0x00
          JNE PAUSE
          LDA s.NEWK
          ANDA #0x80
          TEQA #0x00
          JNE PAD_TURN
          LDA s.NEWK
          ANDA #0x40
          TEQA #0x00
          JNE PAD_TURN_BACK
          LDA s.KEYS
          ANDA #0x04
          TEQA #0x00
          JNE PAD_SIDE
          STA s.DROPLOCK
          STA s.DOWNWAIT
PAD_SIDE
          LDA s.KEYS
          ANDA #0x03
          TEQA #0x00
          JEQ PAD_FALL
          TEQA #0x03
          JEQ PAD_BOTH
          LDA s.NEWK
          ANDA #0x03
          TEQA #0x00
          JNE PAD_FIRST
          LDA s.REPEAT
          DECA
          STA s.REPEAT
          TEQA #0x00
          JNE PAD_FALL
          LDA #0x04
          JMP PAD_MOVE
PAD_FIRST
          LDA #0x0C
PAD_MOVE
          STA s.REPEAT
          JSR SAVE_POSITION
          LDA s.KEYS
          ANDA #0x02
          TEQA #0x00
          JNE MOVE_LEFT
          JMP MOVE_RIGHT
PAD_BOTH
          LDA #0x04
          STA s.REPEAT
; One row per press. Held, Down repeats after 12 ticks, then every 2 ticks.
PAD_FALL
          LDA s.KEYS
          ANDA #0x04
          TEQA #0x00
          JEQ READ_KEY
          LDA s.DROPLOCK
          TEQA #0x00
          JNE READ_KEY
          LDA s.DOWNWAIT
          TEQA #0x00
          JEQ PAD_DOWN_FIRST
          DECA
          STA s.DOWNWAIT
          TEQA #0x01
          JNE READ_KEY
          LDA #0x03
          JMP PAD_DOWN
PAD_DOWN_FIRST
          LDA #0x0D
PAD_DOWN
          STA s.DOWNWAIT
          JMP ADVANCE
PAD_TURN
          JSR SAVE_POSITION
          JMP TURN
PAD_TURN_BACK
          JSR SAVE_POSITION
          LDA s.ROT
          ADDA #0x03
          ANDA #0x03
          STA s.ROT
          JMP VALIDATE
SAVE_POSITION
          LDA s.POSX
          STA s.OLDX
          LDA s.ROT
          STA s.OLDROT
          RTS
PAUSE
          CLRA
          STA s.HOLDING
          JSR LCD_ROW1
          LDX #LCD_PAUSE_TEXT
          JSR LCD_PRINT
; Wait for Start, after a pause or a finished game.
GAME_HOLD
          JSR PAD_READ
          LDA s.KEYS
          ANDA #0xF0
          TEQA #0x30
          JEQ EXIT_GAME
          LDA s.NEWK
          ANDA #0x10
          TEQA #0x00
          JNE HOLD_END
          LDA UART_LSR
          ANDA #0x01
          TEQA #0x00
          JEQ GAME_HOLD
          LDA UART_RBR
          TEQA #0x51
          JEQ EXIT_GAME
          TEQA #0x4D
          JEQ PLAYER_MODE
          JMP GAME_HOLD
HOLD_END
          LDA s.HOLDING
          TEQA #0x00
          JNE RESET_GAME
          JSR LCD_STATUS
          JMP READ_KEY
; Read the pad once, wait for the rest of the tick and mix the random state.
PAD_READ
          LDA s.KEYS
          STA s.OLDK
          CLRA
          STA s.KEYS
          STA s.NEWK
          LDA #0x02
          STA UART_MCR
          LDA #0x06
          STA UART_MCR
          LDA #0x08
          STA s.PADN
PAD_BIT
          LDA s.KEYS
          SLLA
          STA s.KEYS
          LDA s.NEWK
          SLLA
          STA s.NEWK
          LDA UART_MSR
          ANDA #0x20
          TEQA #0x00
          JEQ PAD_NEXT
          LDA s.KEYS
          INCA
          STA s.KEYS
          LDA s.OLDK
          ANDA #0x80
          TEQA #0x00
          JNE PAD_NEXT
          LDA s.NEWK
          INCA
          STA s.NEWK
PAD_NEXT
          LDA s.OLDK
          SLLA
          STA s.OLDK
          LDA #0x0E
          STA UART_MCR
          LDA #0x06
          STA UART_MCR
          LDA s.PADN
          DECA
          STA s.PADN
          TEQA #0x00
          JNE PAD_BIT
          LDA #0x40
PAD_WAIT
          DECA
          JNE PAD_WAIT
          LDA s.RNG_STATE
          SLLA
          JRNC PAD_MIXED
          XORA #0x1D
PAD_MIXED
          STA s.RNG_STATE
          RTS
