"""Mandelbrot set calculated by a C program on MyCPU. This window only colours the points.
--sim uses the simulator instead of the hardware."""
import argparse
import colorsys
import queue
import threading
from time import monotonic
import tkinter as tk
from c_snake import open_port

BG, TEXT, MUTED, ACCENT, WARN = '#0d1624', '#eef4fb', '#8fa5ba', '#63e4d7', '#ffb45e'
COLUMNS, ROWS, LIMIT, SCALE = 128, 97, 32, 6
START, END = 255, 254

# Order in which MyCPU sends the points: (row, column, size of the square to paint)
POINTS = [(r, c, s) for s in (8, 4, 2, 1) for r in range(0, 49, s) for c in range(0, COLUMNS, s)
          if s == 8 or (r | c) & (2*s-1)]


def colour(n):
    if n >= LIMIT: return '#05070d'
    t = (n/LIMIT)**.6
    return '#%02x%02x%02x' % tuple(round(255*v) for v in colorsys.hsv_to_rgb((.62+.75*t) % 1, .85-.45*t, .25+.75*t))


COLOURS = [colour(n) for n in range(LIMIT+1)]


class Window:
    def __init__(self, root, name, sim):
        self.root, self.inbox, self.port = root, queue.Queue(), None
        self.count, self.begin, self.closing = 0, None, False
        root.title('MyCPU | Mandelbrot in C')
        root.configure(bg=BG, padx=16, pady=14)
        root.resizable(False, False)
        self.image = tk.PhotoImage(width=COLUMNS*SCALE, height=ROWS*SCALE)
        self.image.put('#101b29', to=(0, 0, COLUMNS*SCALE, ROWS*SCALE))
        tk.Label(root, image=self.image, bd=0).pack()
        self.status = tk.Label(root, bg=BG, fg=ACCENT, font=('Segoe UI', 11, 'bold'), anchor='w', text='Compiling and loading\u2026')
        self.status.pack(fill='x', pady=(10, 0))
        tk.Label(root, bg=BG, fg=MUTED, font=('Segoe UI', 9), anchor='w',
                 text='R  draw again when finished      Esc  quit      MyCPU calculates the upper half, the lower half is its mirror image').pack(fill='x')
        root.bind('<Escape>', lambda e: self.close())
        root.bind('<r>', lambda e: self.again())
        root.protocol('WM_DELETE_WINDOW', self.close)
        threading.Thread(target=self.receive, args=(name, sim), daemon=True).start()
        self.tick()

    def receive(self, name, sim):
        try:
            self.port = open_port(name, sim, 'mandelbrot')
            while True:
                for value in self.port.read(1):
                    self.inbox.put(value)
                    if value == END: return
        except Exception as error:
            self.inbox.put(str(error).strip().splitlines()[-1] if str(error).strip() else repr(error))

    def again(self):
        if self.count == len(POINTS) and self.port and not self.closing: self.send(b'R')

    def send(self, data):
        try: self.port.write(data)
        except Exception as error: self.inbox.put(str(error))

    def paint(self, value):
        row, column, size = POINTS[self.count]
        self.count += 1
        x = column*SCALE
        for r in {row, ROWS-1-row}:
            # Coarse squares are centred on their point and must not cover finer ones.
            top = r if r <= 48 else r-size+1
            self.image.put(COLOURS[min(value, LIMIT)], to=(x, max(top, 0)*SCALE, min(column+size, COLUMNS)*SCALE, min(top+size, ROWS)*SCALE))

    def tick(self):
        for _ in range(400):
            if self.inbox.empty(): break
            value = self.inbox.get()
            if isinstance(value, str) or value == END or value != START and self.count >= len(POINTS):
                if self.port: self.port.close()
                self.port = None
                if value == END or self.closing: return self.root.destroy()
                self.status.config(text=value if isinstance(value, str) else 'Unexpected data. Reset the board and try again.', fg=WARN)
                return
            if value == START: self.count, self.begin = 0, monotonic()
            else: self.paint(value)
        if self.begin and not self.closing:
            seconds = monotonic()-self.begin
            if self.count < len(POINTS):
                size = POINTS[self.count][2]
                self.status.config(text=f'MyCPU is calculating   pass {(8, 4, 2, 1).index(size)+1} of 4   {self.count*100//len(POINTS)} %   {seconds//60:.0f}:{seconds%60:02.0f}')
            else:
                self.status.config(text=f'Finished in {seconds//60:.0f}:{seconds%60:02.0f}   {len(POINTS)} points')
                self.begin = None
        self.root.after(20, self.tick)

    def close(self):
        if self.closing or not self.port: return self.root.destroy()
        self.closing = True
        self.send(b'Q')
        self.status.config(text='Returning to the loader\u2026')
        self.root.after(2500, self.root.destroy)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM4')
    parser.add_argument('--sim', action='store_true')
    args = parser.parse_args()
    root = tk.Tk()
    Window(root, args.port, args.sim)
    root.mainloop()
