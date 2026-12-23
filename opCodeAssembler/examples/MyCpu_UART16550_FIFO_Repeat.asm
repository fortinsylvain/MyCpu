; Repeating receive FIFO diagnostic, 19200 8N1 at 2.5 or 5 MHz.
; Wait for RX READY once. Send 1-16 bytes in one write without CR/LF.
; Wait for the complete LCD update before the next burst. No TX or IRQ.
; $0208 increments after each report (mod 256). No FIFO flush between bursts.
UART_RBR  EQU 0x7400
UART_IER  EQU 0x7401
UART_FCR  EQU 0x7402
UART_LCR  EQU 0x7403
UART_LSR  EQU 0x7405
LCD_CMD   EQU 0x7C00
LCD_DATA  EQU 0x7C01
TMP       EQU 0x0200
COUNT     EQU 0x0201
ERRBITS   EQU 0x0202
FIRSTLSR  EQU 0x0203
LASTLSR   EQU 0x0204
FIFOBITS  EQU 0x0205
DELAY     EQU 0x0206
LEFT      EQU 0x0207
REPORTS   EQU 0x0208
PAIRS     EQU 0x0210

          ORG/0x8000
START
          JSR LCD_INIT
          LDA #0x80
          STA UART_LCR
          LDA #0x06
          STA UART_RBR    ; DLAB set, DLL
          CLRA
          STA UART_IER    ; DLM
          LDA #0x03
          STA UART_LCR
          CLRA
          STA UART_IER
          STA REPORTS
          LDA #0x07
          STA UART_FCR
          LDA UART_FCR    ; IIR when read
          ANDA #0xC0
          STA FIFOBITS
          TEQA #0xC0
          JNE BAD_FIFO
          LDA UART_LCR
          TEQA #0x03
          JNE BAD_LCR
          LDX #READY_MSG
          JSR LCD_PRINT

WAIT_RX
          LDA UART_LSR
          STA TMP
          ANDA #0x01
          TEQA #0x00
          JEQ WAIT_RX
          ; Preserve the last report in RAM until new data arrives.
          CLRA
          STA COUNT
          STA ERRBITS
          LDA TMP
          STA FIRSTLSR
          STA LASTLSR
          JSR SAVE_ERR
          ; 8192 DECA/JNE pairs. Even five clocks per pair exceed
          ; the 5.73 ms needed for the remaining eleven frames.
          LDA #0x20
          STA DELAY
OUTER_WAIT
          CLRA
INNER_WAIT
          DECA
          JNE INNER_WAIT
          LDA DELAY
          DECA
          STA DELAY
          TEQA #0x00
          JNE OUTER_WAIT

          LDX #PAIRS
DRAIN
          LDA UART_LSR
          STA LASTLSR
          JSR SAVE_ERR
          LDA LASTLSR
          ANDA #0x01
          TEQA #0x00
          JEQ REPORT
          LDA LASTLSR
          STA (X)
          INCX
          LDA UART_RBR
          STA (X)
          INCX
          LDA COUNT
          INCA
          STA COUNT
          TEQA #0x10
          JNE DRAIN
          ; Sixteen entries maximum. Preserve final status without RBR.
          LDA UART_LSR
          STA LASTLSR
          JSR SAVE_ERR
REPORT
          LDA #0x80
          STA LCD_CMD
          LDX #RESULT_MSG
          JSR LCD_PRINT
          LDA #0x83
          STA LCD_CMD
          LDA COUNT
          JSR LCD_HEX_BYTE
          LDA #0x88
          STA LCD_CMD
          LDA ERRBITS
          JSR LCD_HEX_BYTE
          LDA #0x8D
          STA LCD_CMD
          LDA FIFOBITS
          JSR LCD_HEX_BYTE
          LDA #0xC0
          STA LCD_CMD
          LDX #PAIRS
          LDA COUNT
          STA LEFT
          TEQA #0x00
          JEQ PAD_ROW
SHOW_BYTE
          INCX
          LDA (X)
          STA LCD_DATA
          INCX
          LDA LEFT
          DECA
          STA LEFT
          TEQA #0x00
          JNE SHOW_BYTE
; Overwrite stale characters when a short burst follows a long one.
PAD_ROW
          LDA COUNT
PAD_NEXT
          TEQA #0x10
          JEQ COMPLETE
          INCA
          STA LEFT
          LDA #0x20
          STA LCD_DATA
          LDA LEFT
          JMP PAD_NEXT
COMPLETE
          LDA REPORTS
          INCA
          STA REPORTS
          JMP WAIT_RX

; Stop only on a UART setup failure.
DONE
          JMP DONE

; Keep the first nonzero LSR error mask, including FIFO error and OE.
SAVE_ERR
          LDA ERRBITS
          TEQA #0x00
          JNE ERR_DONE
          LDA LASTLSR
          ANDA #0x9E
          STA ERRBITS
ERR_DONE
          RTS
BAD_FIFO
          LDX #FIFO_MSG
          JSR LCD_PRINT
          JMP DONE
BAD_LCR
          LDX #LCR_MSG
          JSR LCD_PRINT
          JMP DONE

LCD_HEX_BYTE
          STA TMP
          SRLA
          SRLA
          SRLA
          SRLA
          JSR LCD_HEX_DIGIT
          LDA TMP
          JSR LCD_HEX_DIGIT
          RTS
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

READY_MSG
          .ASCII "RX READY 19200"
          DB 0x00
RESULT_MSG
          .ASCII "RX:00 E:00 F:00 "
          DB 0x00
FIFO_MSG
          .ASCII "FIFO CHECK FAIL"
          DB 0x00
LCR_MSG
          .ASCII "LCR CHECK FAIL"
          DB 0x00

          ORG/0xFFFE
          DB 0x80
          DB 0x00
