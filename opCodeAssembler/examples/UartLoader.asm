; PC16550, 19200 control, optional 115200 upload. See tools/UART_LOADER.md
DATAREG   EQU 0x7400
IER       EQU 0x7401
FCR       EQU 0x7402
LCR       EQU 0x7403
LSR       EQU 0x7405
COUNT     EQU 0x0300
TEMP      EQU 0x0301
FAST      EQU 0x0303
DELAY     EQU 0x0302
LCD_CMD   EQU 0x7C00
LCD_DATA  EQU 0x7C01

          ORG/0x8000
START
          JSR UART_INIT
          JSR LCD_INIT
          LDX #BOOT_MSG
          JSR NOTICE
READY
          CLRA
          STA FAST
          LDX #READY_MSG
          JSR STATUS
          JMP SYNC
UART_INIT
          LDA #0x80
          STA LCR
          LDA #0x06
          STA DATAREG
          CLRA
          STA IER
          LDA #0x03
          STA LCR
          CLRA
          STA IER
          LDA #0x07
          STA FCR
          RTS
SYNC
          JSR RECEIVE
          TEQA #0x7E
          JEQ NEGOTIATE
          TEQA #0x3F
          JNE SYNC
          ; Show loading before M4, while the host waits. X is free here.
          LDX #LOAD_MSG
          JSR NOTICE
          LDA #0x4D
          JSR SEND
          LDA #0x34
          JSR SEND
          LDX #0x0400
NEXT
          JSR RECEIVE
          TEQA #0x42
          JNE ABORT
          TEQX #0x7000
          JEQ ABORT
          LDA #0x10
          STA COUNT
BLOCK
          ; Inline polling keeps the FIFO draining at divisor 1. Check
          ; line errors before every RBR read and echo actual RAM contents.
          LDA LSR
          ANDA #0x1F
          TEQA #0x00
          JEQ BLOCK
          TEQA #0x01
          JNE FAULT
          LDA DATAREG
          STA (X)
ECHO_WAIT
          LDA LSR
          STA TEMP
          ANDA #0x1E
          TEQA #0x00
          JNE FAULT
          LDA TEMP
          ANDA #0x20
          TEQA #0x00
          JEQ ECHO_WAIT
          LDA (X)
          STA DATAREG
          INCX
          LDA COUNT
          DECA
          JNE MORE
          JSR RECEIVE
          TEQA #0x47
          JNE COMMAND
          JSR RECEIVE
          TEQA #0x4F
          JNE ABORT
          LDA FAST
          TEQA #0x00
          JEQ LEGACY_RUN
          ; Host verified the entire readback. Drain @ before changing baud.
          LDA #0x40
          JSR SEND
          JSR WAIT_TX
          JSR UART_INIT
          JSR RECEIVE
          TEQA #0x52
          JNE ABORT
          LDX #RUN_MSG
          JSR STATUS
          JMP LAUNCH
LEGACY_RUN
          LDX #RUN_MSG
          JSR NOTICE
LAUNCH
          JSR LCD_CLEAR
          LDX #0x0400
          LDA #0x21
          JSR SEND
          JSR 0x0400
          JSR WAIT_TX
          JMP RETURNED
WAIT_TX
DRAIN
          LDA LSR
          ANDA #0x40
          TEQA #0x00
          JEQ DRAIN
          RTS
RETURNED
          ; Restore both peripherals after an application returns.
          JSR UART_INIT
          JSR LCD_INIT
          LDX #STOP_MSG
          JSR STATUS
          JMP READY
MORE
          STA COUNT
          JMP BLOCK
COMMAND
          TEQA #0x2B
          JEQ NEXT
          JMP ABORT
NEGOTIATE
          ; M3 (fast) and M4 also tell the host that the RAM map is the 1.4 one:
          ; stack at 0x0100, CPU registers in page 2, programs from 0x0400 to 0x6FFF.
          JSR RECEIVE
          TEQA #0x3F
          JNE SYNC
          LDX #HIGH_MSG
          JSR STATUS
          LDA #0x4D
          JSR SEND
          LDA #0x33
          JSR SEND
          JSR WAIT_TX
          LDA #0x80
          STA LCR
          LDA #0x01
          STA DATAREG
          STA FAST
          LDA #0x03
          STA LCR
          LDX #0x0400
          JMP NEXT
ABORT
          JSR UART_INIT
          JMP READY
RECEIVE
          LDA LSR
          STA TEMP
          ANDA #0x1E
          TEQA #0x00
          JNE FAULT
          LDA TEMP
          ANDA #0x01
          TEQA #0x00
          JEQ RECEIVE
          LDA DATAREG
          RTS
FAULT
          LDX #ERR_MSG
          JSR STATUS
HALT
          JMP HALT      ; fail closed until hardware reset
SEND
          STA TEMP
TXWAIT
          LDA LSR
          ANDA #0x20
          TEQA #0x00
          JEQ TXWAIT
          LDA TEMP
          STA DATAREG
          RTS
; The assembler null-terminates .ASCII. Pad each row to clear stale text.
NOTICE
          JSR STATUS
          LDA #0x18
          STA DELAY
OUTER
          CLRA
INNER
          DECA
          JNE INNER
          LDA DELAY
          DECA
          STA DELAY
          TEQA #0x00
          JNE OUTER
          RTS
STATUS
          LDA #0x80
          STA LCD_CMD
          JSR LCD_PRINT
          INCX
          LDA #0xC0
          STA LCD_CMD
          JMP LCD_PRINT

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
LCD_CLEAR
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

BOOT_MSG
          .ASCII "MyCPU Loader 1.4"
          .ASCII " Hello Sylvain! "
READY_MSG
          .ASCII "MyCPU Loader 1.4"
          .ASCII "Ready for upload"
LOAD_MSG
          .ASCII "Loading program "
          .ASCII "UART 19200 baud "
HIGH_MSG
          .ASCII "Loading program "
          .ASCII "UART 115200 baud"
RUN_MSG
          .ASCII "Program running "
          .ASCII "RAM at $0400    "
STOP_MSG
          .ASCII "Program stopped "
          .ASCII "Back to loader  "
ERR_MSG
          .ASCII "UART error      "
          .ASCII "Reset MyCPU     "
          ORG/0xFFFE
          DB 0x80
          DB 0x00

