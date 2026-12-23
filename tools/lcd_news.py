"""Show stationary NASA news pages. Use --stop to return to the UART loader."""
import sys
import time
from itertools import cycle
import serial
from lcd_clock import root, display, ack
from upload import upload

# Local sample headlines. Keep each line within 16 LCD characters.
pages = [
    ("MyCPU NEWS", "UART online"),
    ("Tetris AI", "4.49 pieces/sec"),
    ("New loader", "115200 baud"),
    ("Try Mini Snake", "on the LCD"),
]
stop = root / "tools/news.stop"


def run():
    with serial.Serial(None, 19200, timeout=2, write_timeout=2) as port:
        port.port = "COM4"
        port.dtr = port.rts = False
        port.open()
        stop.unlink(missing_ok=True)
        upload(port, (root / "opCodeAssembler/examples/RamClock.bin").read_bytes())
        ack(port)
        try:
            for index, (top, bottom) in enumerate(cycle(pages)):
                display(port, b"T", top)
                display(port, b"B", bottom)
                if index < len(pages):
                    print(time.strftime("%H:%M:%S"), top, bottom, flush=True)
                deadline = time.monotonic() + 4
                while time.monotonic() < deadline and not stop.exists():
                    time.sleep(0.1)
                if stop.exists():
                    break
        finally:
            port.write(b"Q")
            ack(port)
            stop.unlink(missing_ok=True)


if __name__ == "__main__":
    if "--stop" in sys.argv:
        stop.touch()
    else:
        run()
