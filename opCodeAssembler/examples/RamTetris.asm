; RAM port of MyCpu_Tetris_Random_16550.asm. Inherits loader UART.
; ============================================================================
; MyCpu Tetris V12 - pseudo-random pieces, decimal statistics, 16550 UART
; Based on: MyCpu_Tetris_V6_FastLineAI.asm
; AI skips empty rows and scores from cached row counts.
; Hardware: 16550 UART base 0x7400; LEDs 0x7800; LCD commands 0x7C00, data 0x7C01.
; Board: 10 columns x 12 rows, stored at 0x0200 with 16-byte row stride.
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
FIRST_ROW        EQU 0x013E
STARTY           EQU 0x013F
STARTBASE        EQU 0x0140
COUNT_HI         EQU 0x013C
COUNT_LO         EQU 0x013D
BASE             EQU 0x0133
OFF0             EQU 0x0134
YOFF0            EQU 0x0138
OFF1             EQU 0x0135
YOFF1            EQU 0x0139
OFF2             EQU 0x0136
YOFF2            EQU 0x013A
OFF3             EQU 0x0137
YOFF3            EQU 0x013B
GRAPHICS         EQU 0x0141  ; nonzero after G from the graphical viewer
SNAPSHOT         EQU 0x0142  ; next update includes the locked board
SPEED            EQU 0x0130  ; AI only: 0 normal, 1 fast, 2 turbo
MANUAL           EQU 0x0131
OLDX             EQU 0x0132
OLDROT           EQU 0x012E
POSX             EQU 0x0100  ; Falling/candidate piece X position
POSY             EQU 0x0101  ; Falling/candidate piece Y position
COL              EQU 0x0102  ; Board column index
ROW              EQU 0x0103  ; Board row index
TMP              EQU 0x0104  ; General scratch byte
IDX              EQU 0x0105  ; General loop/index byte
VAL              EQU 0x0106  ; General scratch value
LINES            EQU 0x0107  ; Total cleared rows
TYPE             EQU 0x0108  ; Piece type 0..6
ROT              EQU 0x0109  ; Rotation index
CANDX            EQU 0x010A  ; Candidate X under evaluation
CANDROT          EQU 0x010B  ; Candidate rotation under evaluation
BESTX            EQU 0x010C  ; Chosen candidate X
BESTROT          EQU 0x010D  ; Chosen rotation
BESTY            EQU 0x010E  ; Chosen landing Y
FOUND            EQU 0x010F  ; 1 when a legal candidate was found
SHAPEPTR         EQU 0x0110  ; Big-endian pointer to RAM shape data
SHAPE_LO         EQU 0x0111  ; Low byte of SHAPEPTR
BLOCKS           EQU 0x0112  ; Remaining shape blocks to process
DX               EQU 0x0113  ; Block horizontal offset
DY               EQU 0x0114  ; Block vertical offset
CELLX            EQU 0x0115  ; Cell X scratch
CELLY            EQU 0x0116  ; Cell Y scratch
SAVEA            EQU 0x0117  ; Save accumulator
DIGIT            EQU 0x0118  ; Decimal digit scratch
TENS             EQU 0x0119  ; Decimal tens scratch
CURCOLOR         EQU 0x011A  ; Current ANSI foreground color
LCDTMP           EQU 0x011B  ; LCD temporary byte
LEDPAT           EQU 0x011C  ; LED activity pattern
SCORE            EQU 0x011D  ; Current candidate score
BESTSCORE        EQU 0x011E  ; Best score so far
SAVEROW          EQU 0x011F  ; Row scan scratch (reserved)
ROWCOUNT         EQU 0x0120  ; Number of occupied cells in evaluated row
TOTAL_LO         EQU 0x0121  ; Cumulative lines, low byte (base 256)
TOTAL_HI         EQU 0x0122  ; Cumulative lines, high byte
GAMES_LO         EQU 0x0123  ; Completed games, low byte
GAMES_HI         EQU 0x0124  ; Completed games, high byte
BEST_LINES       EQU 0x0125  ; Maximum lines completed in one game
ADDR_HI          EQU 0x0126  ; Fast board pointer: high byte (BOARD page)
ADDR_LO          EQU 0x0127  ; Fast board pointer: low byte = ROW*16+COL
DEC_HI           EQU 0x0128  ; Decimal conversion: remaining high byte
DEC_LO           EQU 0x0129  ; Decimal conversion: remaining low byte
DEC_DIGIT        EQU 0x012A  ; Decimal digit being calculated
RNG_STATE        EQU 0x012B  ; Nonzero 8-bit LFSR state

; -----------------------------------------------------------------------------
; GAME BOARD - RAM
; -----------------------------------------------------------------------------
BOARD            EQU 0x0200  ; First byte of the Tetris board in RAM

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
          STA MANUAL
          STA SPEED
          STA GRAPHICS
          STA TOTAL_LO       ; CPU reset: clear persistent counters once
          STA TOTAL_HI
          STA GAMES_LO
          STA GAMES_HI
          STA BEST_LINES
          LDA #0xA5         ; Fixed nonzero seed: no timer/input entropy is exposed
          STA RNG_STATE
          LDX #BOARD
          STX ADDR_HI      ; Initialize the 16-bit pointer in RAM once
          JMP RESET_GAME

; RESET_GAME clears only the current game; persistent counters survive.
RESET_GAME
          CLRA
          STA LINES
          STA TYPE
          JSR CLEAR_BOARD
          JSR LCD_INIT
          JSR LCD_STATUS
          LDA GRAPHICS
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
          STA SNAPSHOT
          LDA MANUAL
          TEQA #0x00
          JEQ AUTO_PLAY
          JSR NEXT_PIECE_TYPE
          CLRA
          STA POSY
          STA ROT
          LDA #0x03
          STA POSX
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
          LDA FOUND
          TEQA #0x00
          JEQ GAME_END
          LDA BESTX
          STA POSX
          LDA BESTROT
          STA ROT
          LDA SPEED
          TEQA #0x02
          JNE SPAWN_TOP
          ; Turbo draws just the landing, using the last legal AI position.
          LDA BESTY
          STA POSY
          JMP FALL_LOOP
SPAWN_TOP
          CLRA
          STA POSY

; -----------------------------------------------------------------------------
; FALL_LOOP: Display the board and advance the piece by one row.
; -----------------------------------------------------------------------------
FALL_LOOP
          LDA POSY
          NOTA              ; LED port is active-low: invert the displayed row
          STA LEDPORT
          LDA GRAPHICS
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
          JEQ STEP_PIECE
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
          STA TMP
          LDA MANUAL
          TEQA #0x00
          JEQ STEP_PIECE
          LDA POSX
          STA OLDX
          LDA ROT
          STA OLDROT
          LDA TMP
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
          STA SPEED
          LDA #0x01
          STA MANUAL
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
          STA SPEED
          ; Keep the board between AI modes. Manual has no valid BESTY.
          LDA MANUAL
          TEQA #0x00
          JEQ STEP_PIECE
          CLRA
          STA MANUAL
          JMP RESET_GAME
MOVE_LEFT
          LDA POSX
          TEQA #0x00
          JEQ STEP_PIECE
          DECA
          STA POSX
          JMP VALIDATE
MOVE_RIGHT
          LDA POSX
          INCA
          STA POSX
          JMP VALIDATE
TURN
          LDA ROT
          INCA
          ANDA #0x03
          STA ROT
VALIDATE
          JSR CHECK_PIECE
          TEQA #0x00
          JNE STEP_PIECE
          LDA OLDX
          STA POSX
          LDA OLDROT
          STA ROT
STEP_PIECE
          LDA SPEED
          TEQA #0x01
          JEQ DROP
          TEQA #0x02
          JNE ADVANCE
          LDA BESTY
          STA POSY
          JMP COMMIT
ADVANCE
          LDA POSY
          INCA
          STA POSY
          JSR CHECK_PIECE
          TEQA #0x00
          JEQ LOCK_PIECE
          JMP FALL_LOOP

; -----------------------------------------------------------------------------
; LOCK_PIECE: Commit landed piece to RAM board and remove completed rows.
; -----------------------------------------------------------------------------
LOCK_PIECE
          LDA POSY
          DECA
          STA POSY
COMMIT
          LDA #0xFF     ; All eight LEDs on when a piece locks
          NOTA          ; Active-low LEDs: output 0x00 to turn all on
          STA LEDPORT
          JSR PUT_PIECE
          ; Manual rotations and the AI winner can differ from the last trial.
          JSR SHAPE_START
          INCX
          LDA (X)
          STA YOFF0
          INCX
          INCX
          LDA (X)
          STA YOFF1
          INCX
          INCX
          LDA (X)
          STA YOFF2
          INCX
          INCX
          LDA (X)
          STA YOFF3
          INCX
          JSR ADD_COUNTS
          JSR CLEAR_LINES
          JSR LCD_STATUS
          JMP NEW_PIECE
DROP
          LDA POSY
          INCA
          STA POSY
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
          LDA RNG_STATE
          SLLA
          JRNC LFSR_NO_TAP
          XORA #0x1D
LFSR_NO_TAP
          STA RNG_STATE
          CMPA #0xFD
          JRUGE LFSR_STEP
          DECA              ; Map accepted states 1..252 to values 0..251
LFSR_MOD7
          CMPA #0x07
          JRNC LFSR_DONE
          ADDA #0xF9        ; Add -7 modulo 256
          JMP LFSR_MOD7
LFSR_DONE
          STA TYPE
          RTS

; -----------------------------------------------------------------------------
; GAME_END: Display game over, then restart the program.
; -----------------------------------------------------------------------------
GAME_END
          JSR RECORD_GAME     ; Update best score and completed-game count
          JSR LCD_GAMEOVER
          LDA GRAPHICS
          TEQA #0x00
          JNE RESET_GAME
          JSR DRAW_BOARD
          LDX #GAMEOVER_TEXT
          JSR UART_PRINT
          JMP RESET_GAME     ; Do not reset cumulative statistics

; RECORD_GAME: called exactly once for each finished game.
; BEST_LINES is an unsigned 8-bit value, matching LINES.
; GAMES_HI:GAMES_LO is a 16-bit count of completed games.
RECORD_GAME
          LDA LINES
          CMPA BEST_LINES
          JRUGE RECORD_BEST
          JMP RECORD_COUNT
RECORD_BEST
          STA BEST_LINES
RECORD_COUNT
          LDA GAMES_LO
          INCA
          STA GAMES_LO
          TEQA #0x00         ; Increment high byte on low-byte overflow
          JNE RECORD_DONE
          LDA GAMES_HI
          INCA
          STA GAMES_HI
RECORD_DONE
          RTS

; FAST SEARCH: two rotations and all ten columns (0..9).
; For each candidate, drop virtually until collision, keeping deepest landing.

; -----------------------------------------------------------------------------
; FIND_BEST: Evaluate twenty candidate landings (2 rotations x 10 columns).
; -----------------------------------------------------------------------------
FIND_BEST
          CLRA
          STA FOUND
          STA CANDROT
          ; Count empty rows from the top once per piece.
          STA FIRST_ROW
          LDX #0x0300
FIND_TOP
          LDA (X)
          TEQA #0x00
          JNE SEARCH_ROT
          INCX
          LDA FIRST_ROW
          INCA
          STA FIRST_ROW
          TEQA #0x0C
          JNE FIND_TOP

; -----------------------------------------------------------------------------
; SEARCH_ROT: Begin evaluating a rotation.
; -----------------------------------------------------------------------------
SEARCH_ROT
          ; Resolve four byte offsets once for all ten columns.
          LDA CANDROT
          STA ROT
          JSR SHAPE_START
          LDA (X)
          STA DX
          INCX
          LDA (X)
          STA YOFF0
          SLLA
          SLLA
          SLLA
          SLLA
          ADDA DX
          STA OFF0
          INCX
          LDA (X)
          STA DX
          INCX
          LDA (X)
          STA YOFF1
          SLLA
          SLLA
          SLLA
          SLLA
          ADDA DX
          STA OFF1
          INCX
          LDA (X)
          STA DX
          INCX
          LDA (X)
          STA YOFF2
          SLLA
          SLLA
          SLLA
          SLLA
          ADDA DX
          STA OFF2
          INCX
          LDA (X)
          STA DX
          INCX
          LDA (X)
          STA YOFF3
          SLLA
          SLLA
          SLLA
          SLLA
          ADDA DX
          STA OFF3
          ; Deepest occupied offset sets the first landing worth testing.
          ; All earlier origins fit vertically, and X is checked on that probe.
          LDA YOFF0
          CMPA YOFF1
          JRUGE MAX_TWO
          LDA YOFF1
MAX_TWO
          CMPA YOFF2
          JRUGE MAX_THREE
          LDA YOFF2
MAX_THREE
          CMPA YOFF3
          JRUGE MAX_FOUR
          LDA YOFF3
MAX_FOUR
          STA TMP
          LDA FIRST_ROW
          CMPA TMP
          JRUGE SUB_HEIGHT
          CLRA
          JMP SKIP_READY
SUB_HEIGHT
          LDA TMP
          NOTA
          ADDA FIRST_ROW
          CMPA #0xFF
          JRUGE AT_TOP
          JMP SKIP_READY
AT_TOP
          CLRA
SKIP_READY
          STA STARTY
          SLLA
          SLLA
          SLLA
          SLLA
          STA STARTBASE
          CLRA
          STA CANDX
SEARCH_X
          LDA CANDX
          ADDA STARTBASE
          STA BASE
          LDA CANDX
          ORA #0x80
          NOTA
          STA LEDPORT
          LDA STARTY
          STA POSY
TRY_DOWN
          ; The right wall and floor are nonzero sentinels. Probe the same
          ; four cells as CHECK_PIECE, including at spawn and under overhangs.
          LDA BASE
          ADDA OFF0
          STA ADDR_LO
          LDX ADDR_HI
          LDA (X)
          TEQA #0x00
          JNE CAND_LANDED
          LDA BASE
          ADDA OFF1
          STA ADDR_LO
          LDX ADDR_HI
          LDA (X)
          TEQA #0x00
          JNE CAND_LANDED
          LDA BASE
          ADDA OFF2
          STA ADDR_LO
          LDX ADDR_HI
          LDA (X)
          TEQA #0x00
          JNE CAND_LANDED
          LDA BASE
          ADDA OFF3
          STA ADDR_LO
          LDX ADDR_HI
          LDA (X)
          TEQA #0x00
          JNE CAND_LANDED
          LDA BASE
          ADDA #0x10
          STA BASE
          LDA POSY
          INCA
          STA POSY
          JMP TRY_DOWN
CAND_LANDED
          LDA POSY
          TEQA STARTY
          JEQ NEXT_X
          DECA
          STA POSY
          JSR SCORE_CANDIDATE
          LDA FOUND
          TEQA #0x00
          JEQ NEW_BEST
          LDA SCORE
          CMPA BESTSCORE
          JRUGE SCORE_GE
          JMP NEXT_X
SCORE_GE
          TEQA BESTSCORE
          JNE NEW_BEST
          LDA POSY
          CMPA BESTY
          JRUGE NEW_BEST
          JMP NEXT_X

; -----------------------------------------------------------------------------
; NEW_BEST: Remember the highest scoring candidate and its landing position.
; -----------------------------------------------------------------------------
NEW_BEST
          LDA #0x01
          STA FOUND
          LDA SCORE
          STA BESTSCORE
          LDA POSY
          STA BESTY
          LDA CANDX
          STA BESTX
          LDA CANDROT
          STA BESTROT

; -----------------------------------------------------------------------------
; NEXT_X: Move to the next column; then the next rotation.
; -----------------------------------------------------------------------------
NEXT_X
          LDA CANDX
          INCA
          STA CANDX
          TEQA #0x0A
          JNE SEARCH_X
          LDA CANDROT
          INCA
          STA CANDROT
          TEQA #0x02
          JEQ SEARCH_DONE
          JMP SEARCH_ROT
SEARCH_DONE
          RTS
; Row totals live at $0300..$030B. Temporarily count all four blocks,
; then award 32 for a full row or 4 for 8-9 cells, once per block.
; Equal Y offsets deliberately share a counter. Restore before returning.
SCORE_CANDIDATE
          LDA POSY
          STA SCORE
          JSR ADD_COUNTS
          LDA POSY
          ADDA YOFF0
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ FULL0
          CMPA #0x08
          JRUGE NEAR0
          JMP SCORED0
FULL0
          LDA SCORE
          ADDA #0x20
          STA SCORE
          JMP SCORED0
NEAR0
          LDA SCORE
          ADDA #0x04
          STA SCORE
SCORED0
          LDA POSY
          ADDA YOFF1
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ FULL1
          CMPA #0x08
          JRUGE NEAR1
          JMP SCORED1
FULL1
          LDA SCORE
          ADDA #0x20
          STA SCORE
          JMP SCORED1
NEAR1
          LDA SCORE
          ADDA #0x04
          STA SCORE
SCORED1
          LDA POSY
          ADDA YOFF2
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ FULL2
          CMPA #0x08
          JRUGE NEAR2
          JMP SCORED2
FULL2
          LDA SCORE
          ADDA #0x20
          STA SCORE
          JMP SCORED2
NEAR2
          LDA SCORE
          ADDA #0x04
          STA SCORE
SCORED2
          LDA POSY
          ADDA YOFF3
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ FULL3
          CMPA #0x08
          JRUGE NEAR3
          JMP SCORED3
FULL3
          LDA SCORE
          ADDA #0x20
          STA SCORE
          JMP SCORED3
NEAR3
          LDA SCORE
          ADDA #0x04
          STA SCORE
SCORED3
          LDA POSY
          ADDA YOFF0
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          DECA
          STA (X)
          LDA POSY
          ADDA YOFF1
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          DECA
          STA (X)
          LDA POSY
          ADDA YOFF2
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          DECA
          STA (X)
          LDA POSY
          ADDA YOFF3
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          DECA
          STA (X)
          RTS
ADD_COUNTS
          LDA POSY
          ADDA YOFF0
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          INCA
          STA (X)
          LDA POSY
          ADDA YOFF1
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          INCA
          STA (X)
          LDA POSY
          ADDA YOFF2
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          INCA
          STA (X)
          LDA POSY
          ADDA YOFF3
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          INCA
          STA (X)
          RTS
; ERASE_PIECE: Undo the candidate placement so the board is unchanged.
; -----------------------------------------------------------------------------
ERASE_PIECE
          JSR SHAPE_START
          LDA #0x04
          STA BLOCKS
ERASE_BLOCK
          LDX SHAPEPTR
          LDA (X)
          STA DX
          INCX
          LDA (X)
          STA DY
          INCX
          STX SHAPEPTR
          LDA POSX
          ADDA DX
          STA COL
          LDA POSY
          ADDA DY
          STA ROW
          JSR CELL_ADDRESS
          CLRA
          STA (X)
          LDA BLOCKS
          DECA
          STA BLOCKS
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
          STA SHAPEPTR
          LDA TYPE
          SLLA
          SLLA
          ADDA ROT
          SLLA
          SLLA
          SLLA
          STA SHAPE_LO
          LDX SHAPEPTR
          RTS
; Check current shape at POSX,POSY. Return A=1 valid, 0 blocked.

; -----------------------------------------------------------------------------
; CHECK_PIECE: Test four blocks for collisions; return A=1 or A=0.
; -----------------------------------------------------------------------------
CHECK_PIECE
          JSR SHAPE_START
          LDA #0x04
          STA BLOCKS
CHECK_BLOCK
          LDX SHAPEPTR
          LDA (X)
          STA DX
          INCX
          LDA (X)
          STA DY
          INCX
          STX SHAPEPTR
          LDA POSX
          ADDA DX
          STA COL
          LDA POSY
          ADDA DY
          STA ROW
          JSR GET_CELL
          TEQA #0x00
          JEQ PIECE_BLOCKED
          LDA BLOCKS
          DECA
          STA BLOCKS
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
          STA BLOCKS
PUT_BLOCK
          LDX SHAPEPTR
          LDA (X)
          STA DX
          INCX
          LDA (X)
          STA DY
          INCX
          STX SHAPEPTR
          LDA POSX
          ADDA DX
          STA COL
          LDA POSY
          ADDA DY
          STA ROW
          JSR CELL_ADDRESS
          LDA TYPE
          INCA
          STA (X)
          LDA BLOCKS
          DECA
          STA BLOCKS
          JNE PUT_BLOCK
          RTS

; -----------------------------------------------------------------------------
; GET_CELL: Read a board cell, accounting for board bounds.
; -----------------------------------------------------------------------------
GET_CELL
          LDA ROW
          CMPA #0x0C
          JRUGE CELL_BLOCKED
          LDA COL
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
; Board is 0x0200..0x02BF, so the high address byte stays 0x02.
; ADDR_HI:ADDR_LO was initialized by STX #BOARD in START.
; No loop and no repeated INCX instructions: four shifts + one add.
; X is loaded from the two consecutive RAM bytes of the pointer.
; The caller must ensure ROW and COL are within the board.
; -----------------------------------------------------------------------------
CELL_ADDRESS
          LDA ROW
          SLLA              ; Multiply row by 2
          SLLA              ; Multiply row by 4
          SLLA              ; Multiply row by 8
          SLLA              ; Multiply row by 16 (ROW_STRIDE)
          ADDA COL          ; Add column offset; max result = 185
          STA ADDR_LO       ; Update low byte of board pointer
          LDX ADDR_HI       ; Load complete 16-bit pointer into X
          RTS

; -----------------------------------------------------------------------------
; CLEAR_BOARD: Reset the 10x12 playfield in RAM.
; -----------------------------------------------------------------------------
CLEAR_BOARD
          LDX #BOARD      ; Board base address, defined once in EQU section
          LDA #0xC0
          STA IDX
CLEAR_BOARD_LOOP
          CLRA
          STA (X)
          INCX
          LDA IDX
          DECA
          STA IDX
          JNE CLEAR_BOARD_LOOP
          ; Padded row stride allows three wall bytes; no shape is wider
          ; than four cells. Each orientation touches every intermediate row.
          LDA #0xFF
          STA 0x020A
          STA 0x020B
          STA 0x020C
          STA 0x021A
          STA 0x021B
          STA 0x021C
          STA 0x022A
          STA 0x022B
          STA 0x022C
          STA 0x023A
          STA 0x023B
          STA 0x023C
          STA 0x024A
          STA 0x024B
          STA 0x024C
          STA 0x025A
          STA 0x025B
          STA 0x025C
          STA 0x026A
          STA 0x026B
          STA 0x026C
          STA 0x027A
          STA 0x027B
          STA 0x027C
          STA 0x028A
          STA 0x028B
          STA 0x028C
          STA 0x029A
          STA 0x029B
          STA 0x029C
          STA 0x02AA
          STA 0x02AB
          STA 0x02AC
          STA 0x02BA
          STA 0x02BB
          STA 0x02BC
          STA 0x02C0
          STA 0x02C1
          STA 0x02C2
          STA 0x02C3
          STA 0x02C4
          STA 0x02C5
          STA 0x02C6
          STA 0x02C7
          STA 0x02C8
          STA 0x02C9
          STA 0x02CA
          STA 0x02CB
          STA 0x02CC
          LDA #0x03
          STA COUNT_HI
          CLRA
          STA 0x0300
          STA 0x0301
          STA 0x0302
          STA 0x0303
          STA 0x0304
          STA 0x0305
          STA 0x0306
          STA 0x0307
          STA 0x0308
          STA 0x0309
          STA 0x030A
          STA 0x030B
          RTS

; -----------------------------------------------------------------------------
; CLEAR_LINES: Detect full rows, shift rows down, increment LINES.
; -----------------------------------------------------------------------------
CLEAR_LINES
          LDA #0x0B
          STA ROW
SCAN_ROW
          LDA ROW
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          TEQA #0x0A
          JEQ ROW_FULL
          LDA ROW
          TEQA #0x00
          JEQ CLEAR_DONE
          DECA
          STA ROW
          JMP SCAN_ROW
ROW_FULL
          LDA LINES
          INCA
          STA LINES
          LDA TOTAL_LO      ; Count every completed row across all games
          INCA
          STA TOTAL_LO
          TEQA #0x00        ; Carry into the high byte on wraparound
          JNE SHIFT_ROW
          LDA TOTAL_HI
          INCA
          STA TOTAL_HI
SHIFT_ROW
          LDA ROW
          TEQA #0x00
          JEQ ZERO_TOP
          DECA
          STA COUNT_LO
          LDX COUNT_HI
          LDA (X)
          INCX
          STA (X)
          CLRA
          STA COL
SHIFT_COL
          LDA ROW
          DECA
          STA ROW
          JSR CELL_ADDRESS
          LDA (X)
          STA VAL
          LDA ROW
          INCA
          STA ROW
          JSR CELL_ADDRESS
          LDA VAL
          STA (X)
          LDA COL
          INCA
          STA COL
          TEQA #0x0A
          JNE SHIFT_COL
          LDA ROW
          DECA
          STA ROW
          JMP SHIFT_ROW
ZERO_TOP
          CLRA
          STA 0x0300
          STA COL
ZERO_COL
          JSR CELL_ADDRESS
          CLRA
          STA (X)
          LDA COL
          INCA
          STA COL
          TEQA #0x0A
          JNE ZERO_COL
          LDA #0x0B
          STA ROW
          JMP SCAN_ROW
CLEAR_DONE
          RTS

; -----------------------------------------------------------------------------
; DRAW_BOARD: Render playfield and current piece to Tera Term.
; -----------------------------------------------------------------------------
DRAW_BOARD
          JSR ANSI_BOARD_POS
          LDA #0xFF
          STA CURCOLOR
          CLRA
          JSR SET_COLOR_A
          CLRA
          STA ROW
DRAW_ROW
          LDA #0x7C
          JSR UART_TX
          CLRA
          STA COL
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
          LDA COL
          INCA
          STA COL
          TEQA #0x0A
          JNE DRAW_COL
          CLRA
          JSR SET_COLOR_A
          LDA #0x7C
          JSR UART_TX
          JSR UART_NEWLINE
          LDA ROW
          INCA
          STA ROW
          TEQA #0x0C
          JNE DRAW_ROW
          LDX #STATUS_TEXT
          JSR UART_PRINT
          JSR UART_NEWLINE
          LDX #LINES_TEXT
          JSR UART_PRINT
          LDA LINES
          STA DIGIT
          CLRA
          STA TENS
LINE_TENS_LOOP
          LDA DIGIT
          CMPA #0x0A
          JRUGE LINE_SUB_TEN
          JMP LINE_DIGITS
LINE_SUB_TEN
          ADDA #0xF6
          STA DIGIT
          LDA TENS
          INCA
          STA TENS
          JMP LINE_TENS_LOOP
LINE_DIGITS
          LDA TENS
          ADDA #0x30
          JSR UART_TX
          LDA DIGIT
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
          LDA TOTAL_HI
          STA DEC_HI
          LDA TOTAL_LO
          STA DEC_LO
          JSR UART_DEC16
          LDX #STATS_GAMES_TEXT
          JSR UART_PRINT
          LDA GAMES_HI
          STA DEC_HI
          LDA GAMES_LO
          STA DEC_LO
          JSR UART_DEC16
          LDX #STATS_BEST_TEXT
          JSR UART_PRINT
          CLRA
          STA DEC_HI
          LDA BEST_LINES
          STA DEC_LO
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
          STA DEC_DIGIT
DEC_10000_LOOP
          LDA DEC_HI
          CMPA #0x27       ; High byte of 10000
          JRUGE DEC_10000_HI_OK
          JMP DEC_10000_PRINT
DEC_10000_HI_OK
          TEQA #0x27
          JNE DEC_10000_SUB
          LDA DEC_LO
          CMPA #0x10       ; Low byte of 10000
          JRUGE DEC_10000_SUB
          JMP DEC_10000_PRINT
DEC_10000_SUB
          LDA DEC_LO
          CMPA #0x10       ; Detect low-byte borrow
          JRUGE DEC_10000_NO_BORROW
          LDA DEC_HI
          DECA
          STA DEC_HI
DEC_10000_NO_BORROW
          LDA DEC_LO
          ADDA #0xF0       ; Subtract low byte, modulo 256
          STA DEC_LO
          LDA DEC_HI
          ADDA #0xD9       ; Subtract high byte
          STA DEC_HI
          LDA DEC_DIGIT
          INCA
          STA DEC_DIGIT
          JMP DEC_10000_LOOP
DEC_10000_PRINT
          LDA DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; Decimal place 1000: compare remaining value, subtract while >= 1000.
DEC_PLACE_1000
          CLRA
          STA DEC_DIGIT
DEC_1000_LOOP
          LDA DEC_HI
          CMPA #0x03       ; High byte of 1000
          JRUGE DEC_1000_HI_OK
          JMP DEC_1000_PRINT
DEC_1000_HI_OK
          TEQA #0x03
          JNE DEC_1000_SUB
          LDA DEC_LO
          CMPA #0xE8       ; Low byte of 1000
          JRUGE DEC_1000_SUB
          JMP DEC_1000_PRINT
DEC_1000_SUB
          LDA DEC_LO
          CMPA #0xE8       ; Detect low-byte borrow
          JRUGE DEC_1000_NO_BORROW
          LDA DEC_HI
          DECA
          STA DEC_HI
DEC_1000_NO_BORROW
          LDA DEC_LO
          ADDA #0x18       ; Subtract low byte, modulo 256
          STA DEC_LO
          LDA DEC_HI
          ADDA #0xFD       ; Subtract high byte
          STA DEC_HI
          LDA DEC_DIGIT
          INCA
          STA DEC_DIGIT
          JMP DEC_1000_LOOP
DEC_1000_PRINT
          LDA DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; Decimal place 100: compare remaining value, subtract while >= 100.
DEC_PLACE_100
          CLRA
          STA DEC_DIGIT
DEC_100_LOOP
          LDA DEC_HI
          CMPA #0x00       ; High byte of 100
          JRUGE DEC_100_HI_OK
          JMP DEC_100_PRINT
DEC_100_HI_OK
          TEQA #0x00
          JNE DEC_100_SUB
          LDA DEC_LO
          CMPA #0x64       ; Low byte of 100
          JRUGE DEC_100_SUB
          JMP DEC_100_PRINT
DEC_100_SUB
          LDA DEC_LO
          CMPA #0x64       ; Detect low-byte borrow
          JRUGE DEC_100_NO_BORROW
          LDA DEC_HI
          DECA
          STA DEC_HI
DEC_100_NO_BORROW
          LDA DEC_LO
          ADDA #0x9C       ; Subtract low byte, modulo 256
          STA DEC_LO
          LDA DEC_HI
          ADDA #0x00       ; Subtract high byte
          STA DEC_HI
          LDA DEC_DIGIT
          INCA
          STA DEC_DIGIT
          JMP DEC_100_LOOP
DEC_100_PRINT
          LDA DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; Decimal place 10: compare remaining value, subtract while >= 10.
DEC_PLACE_10
          CLRA
          STA DEC_DIGIT
DEC_10_LOOP
          LDA DEC_HI
          CMPA #0x00       ; High byte of 10
          JRUGE DEC_10_HI_OK
          JMP DEC_10_PRINT
DEC_10_HI_OK
          TEQA #0x00
          JNE DEC_10_SUB
          LDA DEC_LO
          CMPA #0x0A       ; Low byte of 10
          JRUGE DEC_10_SUB
          JMP DEC_10_PRINT
DEC_10_SUB
          LDA DEC_LO
          CMPA #0x0A       ; Detect low-byte borrow
          JRUGE DEC_10_NO_BORROW
          LDA DEC_HI
          DECA
          STA DEC_HI
DEC_10_NO_BORROW
          LDA DEC_LO
          ADDA #0xF6       ; Subtract low byte, modulo 256
          STA DEC_LO
          LDA DEC_HI
          ADDA #0x00       ; Subtract high byte
          STA DEC_HI
          LDA DEC_DIGIT
          INCA
          STA DEC_DIGIT
          JMP DEC_10_LOOP
DEC_10_PRINT
          LDA DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; Decimal place 1: compare remaining value, subtract while >= 1.
DEC_PLACE_1
          CLRA
          STA DEC_DIGIT
DEC_1_LOOP
          LDA DEC_HI
          CMPA #0x00       ; High byte of 1
          JRUGE DEC_1_HI_OK
          JMP DEC_1_PRINT
DEC_1_HI_OK
          TEQA #0x00
          JNE DEC_1_SUB
          LDA DEC_LO
          CMPA #0x01       ; Low byte of 1
          JRUGE DEC_1_SUB
          JMP DEC_1_PRINT
DEC_1_SUB
          LDA DEC_LO
          CMPA #0x01       ; Detect low-byte borrow
          JRUGE DEC_1_NO_BORROW
          LDA DEC_HI
          DECA
          STA DEC_HI
DEC_1_NO_BORROW
          LDA DEC_LO
          ADDA #0xFF       ; Subtract low byte, modulo 256
          STA DEC_LO
          LDA DEC_HI
          ADDA #0x00       ; Subtract high byte
          STA DEC_HI
          LDA DEC_DIGIT
          INCA
          STA DEC_DIGIT
          JMP DEC_1_LOOP
DEC_1_PRINT
          LDA DEC_DIGIT
          ADDA #0x30       ; ASCII '0'
          JSR UART_TX
          RTS

; UART_HEX_BYTE: print A as two hexadecimal digits.
; LCDTMP holds the original byte while the high nibble is printed.
UART_HEX_BYTE
          STA LCDTMP
          SRLA
          SRLA
          SRLA
          SRLA
          JSR UART_HEX_DIGIT
          LDA LCDTMP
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
          STA SAVEA
          TEQA CURCOLOR
          JEQ COLOR_DONE
          LDA SAVEA
          STA CURCOLOR
          LDA #0x1B
          JSR UART_TX
          LDA #0x5B
          JSR UART_TX
          LDA SAVEA
          TEQA #0x00
          JEQ COLOR_DEFAULT
          LDA #0x33
          JSR UART_TX
          LDA SAVEA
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
          STA LCDTMP
          SRLA
          SRLA
          SRLA
          SRLA
          JSR LCD_HEX_DIGIT
          LDA LCDTMP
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
          LDA TYPE
          ADDA #0x31
          STA LCD_DATA
          JSR LCD_ROW2
          LDX #LCD_LINES_TEXT
          JSR LCD_PRINT
          LDA LINES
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
          STA TMP
TX_DRAIN
          LDA UART_LSR
          ANDA #0x40
          TEQA #0x00
          JEQ TX_DRAIN
          LDA #0x80
          STA UART_LCR
          LDA TMP
          STA UART_DLL
          LDA #0x03
          STA UART_LCR
          RTS
; A terminal can reconnect with V. G requests an immediate snapshot even
; halfway through a fall. ANSI remains at 19200 unless B is requested.
CONNECT_ANSI
          JSR RESTORE_BAUD
          CLRA
          STA GRAPHICS
          JMP FALL_LOOP
CONNECT_VIEW
          LDA #0x01
          STA GRAPHICS
          STA SNAPSHOT
GRAPH_FRAME
          ; 0 = moving piece only. For snapshots send 1 + leading empty
          ; rows. Manual mode does not run the AI height scan.
          LDA SNAPSHOT
          TEQA #0x00
          JEQ SEND_HEADER
          LDA MANUAL
          TEQA #0x00
          JNE SEND_HEADER
          LDA FIRST_ROW
          INCA
          STA SNAPSHOT
SEND_HEADER
          ; FF FE, snapshot flag, zero-based type, X, Y, 4 pairs of DX/DY.
          LDA #0xFF
          JSR UART_TX
          LDA #0xFE
          JSR UART_TX
          LDA SNAPSHOT
          JSR UART_TX
          LDA TYPE
          JSR UART_TX
          LDA POSX
          JSR UART_TX
          LDA POSY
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
          LDA SNAPSHOT
          TEQA #0x00
          JEQ READ_KEY
          ; Counters and the locked board change only between pieces.
          LDA LINES
          JSR UART_TX
          LDA TOTAL_HI
          JSR UART_TX
          LDA TOTAL_LO
          JSR UART_TX
          LDA GAMES_HI
          JSR UART_TX
          LDA GAMES_LO
          JSR UART_TX
          LDA BEST_LINES
          JSR UART_TX
          LDA SNAPSHOT
          DECA
          STA ROW
          TEQA #0x0C
          JEQ SNAP_DONE
          CLRA
          STA COL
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
          LDA ROW
          INCA
          STA ROW
          TEQA #0x0C
          JNE SNAP_ROW
SNAP_DONE
          ; Manual play keeps full snapshots for its keyboard input cadence.
          LDA MANUAL
          STA SNAPSHOT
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
