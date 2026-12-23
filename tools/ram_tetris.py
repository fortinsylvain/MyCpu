"""Upload the RAM port and display MyCPU's ANSI board. --stop asks it to exit."""
from pathlib import Path
import re
import sys
import time
import tkinter as tk
import serial
from upload import upload

root = Path(__file__).resolve().parents[1]
stop = root / "tools/tetris.stop"
image = root / "opCodeAssembler/examples/RamTetris.bin"
colors = ["#182639", "#ff6574", "#64e3a3", "#ffd563", "#739aff",
          "#d590ff", "#4adcea", "#f2f4fb"]
marker = b"\x1b[3;1H"
modes = {"m": "Manual", "i": "Normal AI", "f": "Fast AI", "t": "Turbo AI"}
stats = re.compile(rb"LINES: (..)\r\n TOTAL=(\d+) GAMES=(\d+) BEST=(\d+)\r\n")


def decode(frame):
    rows = []
    for line in frame.split(b"\r\n")[:12]:
        cells = []
        ink = 0
        for code, char in re.findall(rb"\x1b\[(\d+)m|([ #])", line):
            if code:
                ink = int(code) % 10
            else:
                cells.append(ink if char == b"#" else 0)
        if len(cells) != 10:
            return None
        rows.append(cells)
    return rows if len(rows) == 12 else None


def high_speed(port):
    port.write(b"B")
    if not port.read_until(b"!", 4096).endswith(b"!"):
        raise IOError("Missing baud change acknowledgement")
    port.baudrate = 115200


class BoardStream:
    """Decode full boards and moving-piece updates sent by GRAPH_FRAME."""
    sync = b"\xff\xfe"
    quit = b"\x1b[?25h\x04"

    def __init__(self):
        self.buffer = b""
        self.locked = None
        self.closed = False

    def feed(self, data):
        self.buffer += data
        while True:
            start = self.buffer.find(self.sync)
            if start < 0:
                self.closed = self.quit in self.buffer
                self.buffer = self.buffer[-len(self.quit):]
                return
            self.buffer = self.buffer[start:]
            if len(self.buffer) < 14:
                return
            full, piece, x, y = self.buffer[2:6]
            if full > 13:
                self.buffer = self.buffer[2:]
                self.locked = None
                continue
            size = 140 - (full-1)*10 if full else 14
            if len(self.buffer) < size:
                return
            packet, self.buffer = self.buffer[:size], self.buffer[size:]
            cells = [(x + packet[i], y + packet[i+1]) for i in range(6, 14, 2)]
            if (piece > 6 or len(set(cells)) != 4 or
                    any(c >= 10 or r >= 12 for c, r in cells)):
                self.locked = None
                continue
            if full:
                if max(packet[20:], default=0) > 7:
                    self.locked = None
                    continue
                self.score = (packet[14], int.from_bytes(packet[15:17], 'big'),
                              int.from_bytes(packet[17:19], 'big'), packet[19])
                self.locked = [[0]*10 for _ in range(full-1)]
                self.locked.extend(list(packet[i:i+10]) for i in range(20, size, 10))
            if self.locked is None:
                continue
            rows = [row.copy() for row in self.locked]
            for col, row in cells:
                rows[row][col] = piece + 1
            yield rows, self.score


class Viewer:
    def __init__(self, win, port):
        self.win, self.port = win, port
        self.stream = BoardStream()
        self.last = [[-1]*10 for _ in range(12)]
        self.closing = False
        self.frames = 0
        self.mode = modes["i"]
        self.sent = False
        win.title("MyCPU | Tetris")
        win.configure(bg="#0d1624", padx=20, pady=14)
        win.resizable(False, False)
        def label(text, size, color):
            item = tk.Label(win, text=text, font=("Segoe UI", size, "bold"),
                            bg="#0d1624", fg=color)
            item.pack(pady=3)
            return item
        label("MyCPU   /   TETRIS", 17, "#63e4d7")
        self.state = label("Waiting for MyCPU...", 12, "white")
        c = tk.Canvas(win, width=300, height=360, bg="#0d1624", highlightthickness=0)
        c.pack(pady=8)
        self.canvas = c
        self.cells = [c.create_rectangle(x+1, y+1, x+29, y+29, outline="", fill=colors[0])
                      for y in range(0, 360, 30) for x in range(0, 300, 30)]
        self.score = label("COM4", 10, "#b9cce1")
        self.metrics = label("Measuring refresh rate...", 10, "#b9cce1")
        self.started = time.perf_counter()
        self.updates = self.received = 0
        label("I   Normal      F   Fast      T   Turbo", 11, "#63e4d7")
        label("M   Manual / restart      Q   Quit", 10, "white")
        label("Left / Right   Move    Up   Rotate    Down   Drop", 10, "white")
        win.bind("<KeyPress>", self.control)
        win.protocol("WM_DELETE_WINDOW", self.quit)
        win.after(150, win.focus_force)
        win.after(25, self.poll)

    def control(self, event):
        key = event.keysym.lower()
        if key in ("q", "escape"):
            self.quit()
        elif not self.closing:
            key = {"left":"a", "right":"d", "up":"w", "down":"s", "space":"s"}.get(key, key)
            if key in modes:
                if key != "m" and self.mode == modes[key]:
                    return
                self.mode = modes[key]
                self.sent = False
                self.port.write(key.upper().encode())
            elif key in ("a", "w", "s", "d") and self.mode == "Manual" and not self.sent:
                self.port.write(key.upper().encode())
                self.sent = True

    def quit(self):
        if not self.closing:
            self.closing = True
            self.port.write(b"Q")
            self.state.config(text="Returning to loader...")
            self.win.after(12000, self.win.destroy)

    def poll(self):
        if stop.exists():
            self.quit()
        data = self.port.read(self.port.in_waiting)
        self.received += len(data)
        for rows, (lines, total, games, best) in self.stream.feed(data):
            self.updates += 1
            for y, row in enumerate(rows):
                for x, value in enumerate(row):
                    if self.last[y][x] != value:
                        self.canvas.itemconfigure(self.cells[10*y+x], fill=colors[value])
            self.last = rows
            if not self.closing:
                self.state.config(text=f"{self.mode}     /     Lines {lines:02}")
                self.sent = False
            self.score.config(text=f"Total {total}       Games {games}       Best {best}")
            self.frames += 1
            if self.frames <= 3:
                print("Board received", self.frames, flush=True)
        if self.stream.closed:
            print("Exit acknowledged", flush=True)
            self.win.destroy()
            return
        now = time.perf_counter()
        elapsed = now - self.started
        if elapsed >= 2:
            rate = self.updates / elapsed
            self.metrics.config(text=f"{rate:.1f} fps    {self.received/elapsed:.0f} B/s    {self.port.baudrate} baud")
            self.started = now
            self.updates = self.received = 0
        self.win.after(6, self.poll)


if __name__ == "__main__":
    if "--stop" in sys.argv:
        stop.touch()
        sys.exit()
    with serial.Serial(None, 19200, timeout=2, write_timeout=2) as port:
        port.port = "COM4"
        port.dtr = port.rts = False
        port.open()
        stop.unlink(missing_ok=True)
        win = tk.Tk()
        win.withdraw()
        if "--attach" not in sys.argv and "--attach-high" not in sys.argv:
            upload(port, image.read_bytes())
        if "--standard" not in sys.argv:
            if "--attach-high" in sys.argv:
                port.baudrate = 115200
            else:
                port.timeout = 6
                high_speed(port)
                port.timeout = 2
        viewer = Viewer(win, port)
        port.write(b"G")
        if "--turbo" in sys.argv:
            port.write(b"T")
            viewer.mode = modes["t"]
        win.deiconify()
        win.mainloop()
        stop.unlink(missing_ok=True)
