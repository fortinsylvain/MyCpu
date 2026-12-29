"""Play Snake, written in C, on MyCPU. The board runs the game, this window draws it.
Play with the NES controller or the PC keyboard.
--sim plays against the simulator instead of the hardware."""
import argparse
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk

sys.path.insert(0, str(Path(__file__).resolve().parent/'chess'))
from link import Simulator
from mycc import COMPILER, build_tools, compile_ram

BG, PANEL, TEXT, MUTED, ACCENT, WARN = '#0d1624', '#14212f', '#eef4fb', '#8fa5ba', '#63e4d7', '#ffb45e'
SIZE = 30
KEYS = dict(Up='U', Down='D', Left='L', Right='R', w='U', s='D', a='L', d='R', space='P', p='P', n='N', Return='N')


class Mirror:
    """The game as told by MyCPU, two bytes per message."""
    def __init__(self):
        self.body, self.food, self.score, self.best, self.over, self.won, self.games = [], None, 0, 0, False, False, 0
        self.waiting, self.paused = True, False

    def apply(self, kind, value):
        if kind == 'N':
            self.body, self.food, self.over, self.won = [], None, False, False
            self.games += 1
            self.waiting, self.paused = True, False
        elif kind == 'P': self.waiting, self.paused = False, bool(value)
        elif kind == 'H':
            if self.food is not None: self.waiting = False
            self.body.append(value)
            if value == self.food: self.food = None
        elif kind == '.':
            self.waiting = False
            if not self.body or self.body.pop(0) != value: raise IOError(f'Cell {value} is not the tail')
        elif kind == 'F': self.food = value
        elif kind == 'S': self.score, self.best = value, max(self.best, value)
        elif kind == 'W': self.won = True
        elif kind == 'X': self.over = True
        elif kind != 'Q': raise IOError(f'Unexpected message {kind!r}. Reset the board and reopen Snake.')


def open_port(name, sim, program='snake'):
    build_tools()
    image = compile_ram(COMPILER/f'examples/{program}.c', COMPILER/'bin/ram')
    if sim: return Simulator(COMPILER/f'bin/ram/{program}.bin', live=1)
    import serial
    from upload import upload
    port = serial.Serial(None, 19200, timeout=.5, write_timeout=3)
    port.port = name
    port.dtr = port.rts = False
    port.open()
    try:
        port.reset_input_buffer()
        port.timeout = 4
        upload(port, image)
        port.timeout = .5
    except Exception:
        port.close()
        raise
    return port


class Window:
    def __init__(self, root, port_name, sim):
        self.root, self.inbox, self.port = root, queue.Queue(), None
        self.game, self.closing = Mirror(), False
        root.title('MyCPU | Snake in C')
        root.configure(bg=BG, padx=16, pady=14)
        root.resizable(False, False)
        top = tk.Frame(root, bg=BG)
        top.pack(fill='x', pady=(0, 10))
        tk.Label(top, text='Snake', bg=BG, fg=ACCENT, font=('Segoe UI', 18, 'bold')).pack(side='left')
        self.score = tk.Label(top, bg=BG, fg=TEXT, font=('Segoe UI', 14, 'bold'))
        self.score.pack(side='right')
        self.canvas = tk.Canvas(root, width=16*SIZE, height=16*SIZE, bg=PANEL, highlightthickness=0)
        self.canvas.pack()
        self.status = tk.Label(root, bg=BG, fg=ACCENT, font=('Segoe UI', 11, 'bold'), anchor='w', text='Compiling and loading\u2026')
        self.status.pack(fill='x', pady=(10, 0))
        tk.Label(root, bg=BG, fg=MUTED, font=('Segoe UI', 9), anchor='w',
                 text='NES pad:  arrows  turn      Start  start, pause, new game      Select + Start  quit\n'
                      'Keyboard:  arrows  turn      Space  pause      N  new game      Esc  quit', justify='left').pack(fill='x')
        root.bind('<Key>', self.key)
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.draw()
        threading.Thread(target=self.receive, args=(port_name, sim), daemon=True).start()
        self.tick()

    def receive(self, name, sim):
        try:
            self.port = open_port(name, sim)
            data = b''
            while data != b'Q\0':
                data = b''
                while len(data) < 2: data += self.port.read(2-len(data))
                self.inbox.put((chr(data[0]), data[1]))
        except Exception as error:
            self.inbox.put(('error', str(error).strip().splitlines()[-1] if str(error).strip() else repr(error)))

    def key(self, event):
        if event.keysym == 'Escape': return self.close()
        k = KEYS.get(event.keysym) or KEYS.get(event.keysym.lower())
        if not k or not self.game.body or self.closing: return
        if self.game.over and k != 'N': return
        if self.game.waiting and k in 'PN': return
        self.send(k)


    def send(self, k):
        try: self.port.write(k.encode())
        except Exception as error: self.inbox.put(('error', str(error)))

    def tick(self):
        changed = False
        while not self.inbox.empty():
            kind, value = self.inbox.get()
            if kind == 'error' or kind == 'Q':
                self.game.body = []
                if self.port: self.port.close()
                self.port = None
                if kind == 'Q' or self.closing: return self.root.destroy()
                self.status.config(text=value, fg=WARN)
                return
            try: self.game.apply(kind, value)
            except IOError as error:
                self.inbox.put(('error', str(error)))
                break
            changed = True
        if changed: self.draw()
        self.root.after(10, self.tick)

    def close(self):
        if self.closing or not self.port: return self.root.destroy()
        self.closing = True
        self.send('Q')
        self.status.config(text='Returning to the loader\u2026')
        self.root.after(2500, self.root.destroy)

    def draw(self):
        c, g, s = self.canvas, self.game, SIZE
        c.delete('all')
        for i in range(256):
            if (i+(i >> 4)) % 2: c.create_rectangle(i % 16*s, i//16*s, i % 16*s+s, i//16*s+s, fill='#172637', outline='')
        middle = lambda i: (i % 16*s+s/2, i//16*s+s/2)
        if g.food is not None:
            x, y = middle(g.food)
            c.create_oval(x-s*.32, y-s*.32, x+s*.32, y+s*.32, fill='#ff6574', outline='')
        if g.body:
            color = '#7a8b9c' if g.over and not g.won else ACCENT
            points = [middle(i) for i in g.body]
            if len(points) > 1: c.create_line(points, fill=color, width=s*.7, capstyle='round', joinstyle='round')
            x, y = points[-1]
            c.create_oval(x-s*.42, y-s*.42, x+s*.42, y+s*.42, fill=color, outline='')
            for dx in (-.15, .15): c.create_oval(x+dx*s-3, y-s*.1-3, x+dx*s+3, y-s*.1+3, fill=BG, outline='')
        self.score.config(text=f'Score {g.score}     Best {g.best}')
        if g.body:
            text = ('You filled the board!' if g.won else 'Game over')+'   Start or N for a new game' if g.over else \
                   'Press Start or an arrow to begin' if g.waiting else 'Paused' if g.paused else 'MyCPU is running the game'
            self.status.config(text=text, fg=WARN if g.over else ACCENT)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM4')
    parser.add_argument('--sim', action='store_true')
    args = parser.parse_args()
    root = tk.Tk()
    Window(root, args.port, args.sim)
    root.mainloop()
