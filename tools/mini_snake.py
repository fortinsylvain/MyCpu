"""LCD Mini Snake controller. Run with --test for a hardware smoke test."""
import sys
from pathlib import Path
import tkinter as tk
import serial
from upload import upload

root = Path(__file__).resolve().parents[1]
stop = root / "tools/snake.stop"


def exchange(command=b""):
    if command:
        port.write(command)
    value = port.read(1)
    if not value:
        raise IOError("No response from MyCPU")
    return value[0]


def test():
    for command, expected in [(b"L", 0), (b"N", 3), (b"V", 3), (b"V", 0),
                              (b"N", 3), *[(b"R", 3)] * 6, (b"R", 4),
                              (b"V", 4), (b"R", 4), (b"R", 4), (b"R", 5)]:
        actual = exchange(command)
        print(command, actual, flush=True)
        if actual != expected:
            raise ValueError(f"Expected {expected}, got {actual}")


def play():
    window = tk.Tk()
    window.title("MyCPU | Mini Snake")
    window.configure(bg="#101d23", padx=32, pady=22)
    window.resizable(False, False)
    def label(text, size, color):
        item = tk.Label(window, text=text, bg="#101d23", fg=color,
                        font=("Segoe UI", size, "bold"))
        item.pack(pady=5)
        return item

    label("MINI SNAKE    /    MyCPU LCD", 17, "#82edc6")
    status = label("Space to start", 21, "white")
    label("A / D   steer left or right     W / S   switch rows", 11, "#d0dfe5")
    label("Arrow keys also work    ?    Collect *    ?    Edges wrap", 10, "#d0dfe5")
    label("Space   pause     R   restart     Q   quit", 10, "#82edc6")
    direction, lane, pending, size = "R", 0, None, 3
    running = ended = False

    def key(event):
        nonlocal running, ended, direction, lane, pending, size
        k = event.keysym.lower()
        if k in ("q", "escape"):
            window.destroy()
        elif k == "r" or (k == "space" and ended):
            size = exchange(b"N")
            direction, lane, pending, running, ended = "R", 0, None, False, False
            status.config(text="Space to start")
        elif k == "space":
            running = not running
            status.config(text="Playing" if running else "Paused")
        elif running:
            if k in ("a", "left"):
                pending = "L"
            elif k in ("d", "right"):
                pending = "R"
            elif k in (("s", "down") if lane == 0 else ("w", "up")):
                pending = "V"

    def tick():
        nonlocal running, ended, direction, lane, pending, size
        if stop.exists():
            window.destroy()
            return
        if running:
            move = pending or direction
            pending = None
            if move == "V":
                lane ^= 1
            else:
                direction = move
            result = exchange(move.encode())
            size = result or size
            ended = result in (0, 32)
            running = not ended
            state = "You win!" if result == 32 else "Game over" if ended else "Playing"
            status.config(text=f"{state}   |   Score {size-3}")
        window.after(max(180, 440 - (size-3)*10), tick)

    window.bind("<KeyPress>", key)
    window.after(100, window.focus_force)
    tick()
    window.mainloop()


if __name__ == "__main__":
    if "--stop" in sys.argv:
        stop.touch()
        sys.exit()
    with serial.Serial(None, 19200, timeout=2, write_timeout=2) as port:
        port.port = "COM4"
        port.dtr = port.rts = False
        port.open()
        stop.unlink(missing_ok=True)
        upload(port, (root / "opCodeAssembler/examples/RamSnake.bin").read_bytes())
        try:
            if exchange() != 3:
                raise IOError("Bad initial length")
            print("LCD ready", flush=True)
            test() if "--test" in sys.argv else play()
        finally:
            if exchange(b"Q") != 81:
                raise IOError("Quit failed")
            stop.unlink(missing_ok=True)
