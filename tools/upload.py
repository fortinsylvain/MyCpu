"""Upload a raw MyCPU RAM image assembled at $0400. Needs loader 1.4."""
import argparse
import time
from pathlib import Path
import serial

LIMIT = 0x7000 - 0x0400


def upload(port, image, *, legacy=False):
    if not 1 <= len(image) <= LIMIT:
        raise ValueError(f"Expected 1..{LIMIT} bytes assembled at $0400")
    port.write(b"?" if legacy else b"~?")
    version = port.read(2)
    if version in (b"M1", b"M2"):
        # Any byte but B sends the old loader back to its ready screen.
        if version == b"M2":
            port.baudrate = 115200
            time.sleep(0.01)
        port.write(b"X")
        port.flush()
        time.sleep(0.05)
        port.baudrate = 19200
        raise IOError("This MyCPU still has the old loader and microcode. Program the loader 1.4 EEPROM "
                      "and both microcode EEPROMs, see tools/UART_LOADER.md, then reset.")
    if version not in (b"M3", b"M4"):
        raise IOError("Loader did not respond. Check ROM, port and reset.")
    fast = version == b"M3"
    try:
        if fast:
            port.baudrate = 115200
            time.sleep(0.01)  # let the CPU drain M3 and change its divisor
        # Account for B/+B inside the 16-byte FIFO budget. Every burst
        # ends with payload, so its last echo also acknowledges the prefix.
        padded = image + bytes(-len(image) % 16)
        offset = 0
        while offset < len(padded):
            start = offset
            wire = bytearray()
            while offset < len(padded):
                prefix = (b"+B" if offset else b"B") if offset % 16 == 0 else b""
                room = (16 if fast else 18) - len(wire) - len(prefix)
                if room <= 0:
                    break
                n = min(room, 16 - offset % 16)
                wire += prefix + padded[offset:offset+n]
                offset += n
                if not fast:
                    break
            port.write(wire)
            payload = padded[start:offset]
            echo = port.read(len(payload))
            if echo != payload:
                bad = next((i for i, pair in enumerate(zip(echo, payload))
                            if pair[0] != pair[1]), len(echo))
                raise IOError(f"RAM verification failed at offset {start+bad} "
                              f"({len(echo)}/{len(payload)} echoed). Reset before retrying.")
        port.write(b"GO")
        if fast and port.read(1) != b"@":
            raise IOError("Transfer not acknowledged. Reset before retrying.")
    finally:
        if fast:
            port.baudrate = 19200
    if fast:
        time.sleep(0.01)
        port.write(b"R")
    if port.read(1) != b"!":
        raise IOError("Start unconfirmed. Program may be running.")
    return 115200 if fast else 19200


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--port", default="COM4")
    parser.add_argument("--hello", action="store_true", help="require RamHello reply")
    parser.add_argument("--legacy", action="store_true", help="force 19200 baud throughout")
    args = parser.parse_args()
    try:
        data = args.image.read_bytes()
        with serial.Serial(None, 19200, timeout=2, write_timeout=2) as uart:
            uart.port = args.port
            uart.dtr = uart.rts = False
            uart.open()
            uart.reset_input_buffer()
            baud = upload(uart, data, legacy=args.legacy)
            print(f"Verified {len(data)} bytes at {baud} baud. Start acknowledged.")
            if args.hello:
                if uart.readline() != b"Hello from RAM!\r\n":
                    raise IOError("Missing RamHello reply")
                print("Hello from RAM!")
    except (OSError, ValueError) as error:
        parser.error(str(error))
