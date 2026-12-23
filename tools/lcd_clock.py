"""Run from project root. Use --stop before another UART upload."""
import sys
import time
from datetime import datetime
from pathlib import Path
import serial
from upload import upload

root = Path(__file__).resolve().parents[1]
stop = root / "tools/clock.stop"


def ack(port):
    if port.read(1) != b".":
        raise IOError("Clock did not acknowledge. Reset MyCPU.")


def display(port, row, text):
    frame = row + text.center(16).encode("ascii")
    assert len(frame) == 17
    port.write(frame[:9])
    port.write(frame[9:])
    ack(port)


def run():
    with serial.Serial(None, 19200, timeout=2, write_timeout=2) as port:
        port.port = "COM4"
        port.dtr = port.rts = False
        port.open()
        stop.unlink(missing_ok=True)
        upload(port, (root / "opCodeAssembler/examples/RamClock.bin").read_bytes())
        ack(port)
        date = None
        ticks = 0
        try:
            while not stop.exists():
                now = datetime.now()
                today = now.strftime("%a %d %b %Y")
                if today != date:
                    display(port, b"T", today)
                    date = today
                display(port, b"B", now.strftime("%H:%M:%S"))
                if ticks < 5:
                    print(now.isoformat(timespec="seconds"), flush=True)
                    ticks += 1
                time.sleep(1 - time.time() % 1)
        finally:
            port.write(b"Q")
            ack(port)
            stop.unlink(missing_ok=True)


if __name__ == "__main__":
    if "--stop" in sys.argv:
        stop.touch()
    else:
        run()
