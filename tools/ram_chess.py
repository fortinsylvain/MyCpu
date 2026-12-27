"""Play chess against MyCPU. The board makes every decision, this window only draws.
--sim plays against the simulator instead of the hardware."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import sys
import threading
from time import monotonic, sleep
import tkinter as tk

sys.path.insert(0, str(Path(__file__).resolve().parent/'chess'))
from link import Engine, Position, Simulator, name, open_board

BG, PANEL, TEXT, MUTED, ACCENT, WARN = '#0d1624', '#14212f', '#eef4fb', '#8fa5ba', '#63e4d7', '#ffb45e'
LIGHT, DARK, LAST, PICK = '#c9d6e2', '#5b7c99', '#e2c25a', '#63e4d7'
GLYPH = dict(K='\u265a', Q='\u265b', R='\u265c', B='\u265d', N='\u265e', P='\u265f')
LEVELS = {'Easy': (1, 10), 'Normal': (2, 25), 'Hard': (3, 90), 'Expert': (5, 300)}   # depth, seconds


class Game:
    """Moves, history and notation. Legal moves always come from MyCPU."""
    def __init__(self, position=None):
        self.now = position or Position()
        self.past = []          # (position, legal, check, move, text)
        self.legal, self.check = set(), False

    def notation(self, a, b, promo):
        s = self.now.squares
        piece = s[a].upper()
        if piece == 'K' and abs(a-b) == 2: return 'O-O' if b > a else 'O-O-O'
        take = 'x' if s[b] or (piece == 'P' and (a-b) % 8) else ''
        if piece == 'P':
            return ('abcdefgh'[a & 7]+'x' if take else '')+name(b)+('='+promo if b >> 3 in (0, 7) else '')
        others = [x for x, y in self.legal if y == b and x != a and s[x] == s[a]]
        mark = ''
        if others:
            if all(x & 7 != a & 7 for x in others): mark = name(a)[0]
            elif all(x >> 3 != a >> 3 for x in others): mark = name(a)[1]
            else: mark = name(a)
        return piece+mark+take+name(b)

    def push(self, a, b, promo, legal, check):
        text = self.notation(a, b, promo)
        self.past.append((self.now, self.legal, self.check, (a, b), text+('#' if check and not legal else '+' if check else '')))
        self.now, self.legal, self.check = self.now.play(a, b, promo), legal, check

    def pop(self): self.now, self.legal, self.check, *_ = self.past.pop()

    def result(self):
        if not self.legal:
            return ('Black' if self.now.white else 'White')+' wins by checkmate' if self.check else 'Draw by stalemate'
        if self.now.dead(): return 'Draw, too few pieces left'
        if self.now.clock >= 100: return 'Draw by the fifty-move rule'
        if Counter([p[0].key() for p in self.past]+[self.now.key()])[self.now.key()] >= 3: return 'Draw by repetition'
        return None


class Window:
    def __init__(self, win, port, sim):
        self.win, self.sim = win, sim
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.engine = None
        self.job = self.done = None
        self.stop = threading.Event()
        self.progress = None
        self.game = Game()
        self.human = True               # human plays white
        self.flipped = False
        self.level = 'Normal'
        self.picked = self.drag = None
        self.closing = self.fault = False
        self.thinking = False
        self.over = None
        self.mine = None                # MyCPU's previous move, reversed
        self.score = ''
        win.title('MyCPU | Chess')
        win.configure(bg=BG, padx=16, pady=12)
        win.resizable(False, False)
        win.protocol('WM_DELETE_WINDOW', self.close)
        self.size = max(48, min(76, (win.winfo_screenheight()-230)//8))
        def label(parent, text='', color=TEXT, size=10, **more):
            return tk.Label(parent, text=text, bg=parent['bg'], fg=color, font=('Segoe UI', size, 'bold'), anchor='w', **more)
        def button(parent, text, fn, bright=False):
            return tk.Button(parent, text=text, command=fn, bg=ACCENT if bright else '#203b4c', fg=BG if bright else TEXT,
                             bd=0, padx=8, pady=5, relief='flat', cursor='hand2', activebackground=WARN,
                             activeforeground=BG, disabledforeground='#5a7082', font=('Segoe UI', 10, 'bold'), takefocus=False)
        top = tk.Frame(win, bg=BG)
        top.pack(fill='x', pady=(0, 8))
        label(top, 'MyCPU', ACCENT, 17).pack(side='left')
        label(top, '   /   Chess', TEXT, 17).pack(side='left')
        label(top, 'Simulator' if sim else port, MUTED).pack(side='right')
        body = tk.Frame(win, bg=BG)
        body.pack()
        n = self.size*8
        self.canvas = tk.Canvas(body, width=n, height=n, bg=BG, highlightthickness=0)
        self.canvas.pack(side='left')
        self.canvas.bind('<Button-1>', self.press)
        self.canvas.bind('<B1-Motion>', self.motion)
        self.canvas.bind('<ButtonRelease-1>', self.release)
        side = tk.Frame(body, bg=PANEL, padx=12, pady=10, width=270, height=n)
        side.pack(side='right', fill='y', padx=(12, 0))
        side.pack_propagate(False)
        self.status = label(side, 'Loading chess into MyCPU...', ACCENT, 13, wraplength=245, justify='left')
        self.status.pack(fill='x')
        self.detail = label(side, '', MUTED, 10, wraplength=245, justify='left')
        self.detail.pack(fill='x', pady=(2, 8))
        label(side, 'LEVEL', MUTED, 9).pack(fill='x')
        row = tk.Frame(side, bg=PANEL)
        row.pack(fill='x', pady=(2, 8))
        self.levels = {}
        for i, k in enumerate(LEVELS):
            b = button(row, k, lambda k=k: self.choose(k))
            b.config(padx=2, font=('Segoe UI', 9, 'bold'))
            b.grid(row=0, column=i, sticky='ew', padx=(0, 4))
            row.columnconfigure(i, weight=1)
            self.levels[k] = b
        label(side, 'MOVES', MUTED, 9).pack(fill='x')
        self.moves = tk.Text(side, bg=BG, fg=TEXT, bd=0, font=('Consolas', 11), width=10, height=5, padx=8, pady=6,
                             state='disabled', cursor='arrow', takefocus=False)
        buttons = tk.Frame(side, bg=PANEL)
        buttons.pack(side='bottom', fill='x', pady=(8, 0))
        self.moves.pack(fill='both', expand=True, pady=(2, 0))
        self.now_button = button(buttons, 'Move now', self.hurry, True)
        self.undo_button = button(buttons, 'Undo', self.undo)
        items = [self.now_button, self.undo_button, button(buttons, 'New: White', lambda: self.new(True)),
                 button(buttons, 'New: Black', lambda: self.new(False)), button(buttons, 'Flip board', self.flip),
                 button(buttons, 'Exit to loader', self.close)]
        for i, b in enumerate(items):
            b.grid(row=i//2, column=i % 2, sticky='ew', padx=2, pady=2)
            buttons.columnconfigure(i % 2, weight=1)
        win.bind('<Escape>', lambda e: self.unpick())
        self.choose(self.level)
        self.draw()
        self.run(lambda: Engine(Simulator() if sim else open_board(port)), self.connected)
        win.after(30, self.tick)

    # One worker owns the serial port. Only one job runs at a time.
    def run(self, work, done):
        self.done = done
        self.job = self.pool.submit(work)

    def tick(self):
        try:
            if self.job and self.job.done():
                job, self.job = self.job, None
                self.done(job.result())
            elif self.thinking: self.show_thinking()
            if self.closing and not self.job:
                if self.engine and not self.fault:
                    engine, self.engine = self.engine, None
                    self.run(lambda: (engine.quit(), engine.port.close()), lambda _: None)
                else:
                    self.pool.shutdown(wait=False)
                    self.win.destroy()
                    return
        except Exception as error:
            print(error, flush=True)
            self.fault, self.thinking = True, False
            if self.engine:
                try: self.engine.port.close()
                except Exception: pass
            self.say(str(error), color=WARN)
        self.win.after(30, self.tick)

    def say(self, text, detail='', color=ACCENT):
        self.status.config(text=text, fg=color)
        self.detail.config(text=detail)

    def connected(self, engine):
        self.engine = engine
        print('Connected', flush=True)
        self.new(True)

    # ---- game flow
    def new(self, human):
        if self.closing or self.fault or not self.engine: return
        if self.job:
            if self.thinking:                    # finish the search first
                self.stop.set()
                self.done = lambda _: (setattr(self, 'thinking', False), self.new(human))
            return
        self.human, self.flipped = human, not human
        self.begin(Game())

    def begin(self, game):
        self.game, self.over, self.picked, self.mine, self.score = game, None, None, None, ''
        position = game.now
        self.say('Setting up the board...')
        self.draw()
        self.run(lambda: (self.engine.setup(position), self.engine.legal())[1], self.ready)

    def ready(self, reply):
        self.game.legal, self.game.check = reply
        self.turn()

    def turn(self):
        self.over = self.game.result()
        self.draw()
        if self.over:
            self.say(self.over, 'Start a new game or undo to try something else.', WARN)
            print(self.over, flush=True)
        elif self.game.now.white == self.human:
            self.say('Your move'+(', you are in check' if self.game.check else ''), self.score,
                     WARN if self.game.check else ACCENT)
        else:
            depth, seconds = LEVELS[self.level]
            if len(self.game.legal) == 1: depth = 1
            self.stop.clear()
            self.progress = None
            self.thinking, self.started = True, monotonic()
            self.draw()
            self.run(lambda: self.search(depth, seconds), self.thought)

    def search(self, depth, seconds):
        """Worker thread. MyCPU has no clock, so the PC tells it when time is up."""
        e = self.engine
        e.start(depth, random.randrange(256), self.mine)
        end = monotonic()+seconds
        asked = 0
        first = None
        while True:
            if e.port.in_waiting:
                m = e.message()
                if m['kind'] == 'best':
                    if m['move'] is None: raise IOError('MyCPU found no move')
                    a, b = m['move']
                    if not e.move(a, b): raise IOError('MyCPU refused its own move')
                    return m, e.legal()
                self.progress = m
                continue
            t = monotonic()
            if (t > end or self.stop.is_set()) and t > asked+1:
                e.stop()                         # repeated because early requests are ignored
                asked = t
                first = first or t
                if t > first+45: raise IOError('MyCPU stopped answering. Reset the board and reopen Chess.')
            sleep(.01)

    def show_thinking(self):
        t = int(monotonic()-self.started)
        p = self.progress
        text = f'{t} s'
        if p: text += f'   looking {p["depth"]} deep\nBest so far {name(p["move"][0])}-{name(p["move"][1])}   {self.judge(p["score"])}'
        self.say('MyCPU is thinking...', text)

    def judge(self, score):
        if abs(score) > 0x6000*5:
            return 'MyCPU sees a mate' if score > 0 else 'MyCPU sees it is losing'
        return f'MyCPU {score/100:+.1f}'

    def thought(self, reply):
        self.thinking = False
        m, (legal, check) = reply
        a, b = m['move']
        self.score = f'{self.judge(m["score"])}   ({m["nodes"]} positions, {monotonic()-self.started:.0f} s)'
        self.game.push(a, b, 'Q', legal, check)
        self.mine = (b, a)
        print('MyCPU', self.game.past[-1][4], self.score, flush=True)
        self.turn()

    def play(self, a, b):
        promo = 'Q'
        if self.game.now.squares[a] in 'Pp' and b >> 3 in (0, 7): promo = self.ask_promotion()
        self.picked = None
        def work():
            if not self.engine.move(a, b, promo): raise IOError('MyCPU refused the move')
            return self.engine.legal()
        def done(reply):
            self.game.push(a, b, promo, *reply)
            self.turn()
        self.run(work, done)
        self.draw()

    def ask_promotion(self):
        box = tk.Toplevel(self.win, bg=PANEL, padx=12, pady=10)
        box.title('Promote to')
        box.transient(self.win)
        box.resizable(False, False)
        answer = tk.StringVar(value='Q')
        for p in 'QRBN':
            tk.Button(box, text=GLYPH[p], font=('Segoe UI Symbol', 30), bg='#203b4c', fg=TEXT, bd=0, width=2,
                      command=lambda p=p: (answer.set(p), box.destroy())).pack(side='left', padx=3)
        box.geometry(f'+{self.win.winfo_rootx()+120}+{self.win.winfo_rooty()+200}')
        box.grab_set()
        self.win.wait_window(box)
        return answer.get()

    def hurry(self):
        if self.thinking: self.stop.set()

    def undo(self):
        if self.job or self.fault or self.closing or not self.game.past: return
        g = self.game
        g.pop()
        while g.past and g.now.white != self.human: g.pop()
        self.begin(g)

    def choose(self, level):
        self.level = level
        for k, b in self.levels.items(): b.config(bg=ACCENT if k == level else '#203b4c', fg=BG if k == level else TEXT)

    def flip(self):
        self.flipped = not self.flipped
        self.draw()

    def close(self):
        if self.closing: return
        self.closing = True
        if self.thinking:
            self.stop.set()
            self.done = lambda _: setattr(self, 'thinking', False)
        self.say('Returning to the loader...')

    # ---- board
    def at(self, e):
        x, y = e.x//self.size, e.y//self.size
        if not (0 <= x < 8 and 0 <= y < 8): return None
        return y*8+7-x if self.flipped else (7-y)*8+x

    def corner(self, sq):
        x, y = sq & 7, 7-(sq >> 3)
        if self.flipped: x, y = 7-x, 7-y
        return x*self.size, y*self.size

    def my_turn(self):
        return not (self.job or self.over or self.fault or self.closing or not self.engine) and self.game.now.white == self.human

    def press(self, e):
        if not self.my_turn(): return
        sq = self.at(e)
        if self.picked is not None and (self.picked, sq) in self.game.legal:
            self.play(self.picked, sq)
            return
        c = self.game.now.squares[sq] if sq is not None else None
        self.picked = sq if c and c.isupper() == self.human else None
        self.drag = None
        self.draw()

    def motion(self, e):
        if self.picked is not None and self.my_turn():
            self.drag = (e.x, e.y)
            self.draw()

    def release(self, e):
        if self.drag is None: return
        self.drag = None
        sq = self.at(e)
        if self.picked is not None and self.my_turn() and (self.picked, sq) in self.game.legal: self.play(self.picked, sq)
        else: self.draw()

    def unpick(self):
        self.picked = self.drag = None
        self.draw()

    def draw(self):
        c, s, now = self.canvas, self.size, self.game.now
        c.delete('all')
        last = self.game.past[-1][3] if self.game.past else ()
        for sq in range(64):
            x, y = self.corner(sq)
            dark = ((sq >> 3)+sq) % 2 == 0
            color = PICK if sq == self.picked else LAST if sq in last else DARK if dark else LIGHT
            if self.game.check and now.squares[sq] == ('K' if now.white else 'k'): color = '#ff6574'
            c.create_rectangle(x, y, x+s, y+s, fill=color, outline='')
            ink = LIGHT if dark else DARK
            if y == 7*s: c.create_text(x+s-6, y+s-8, text='abcdefgh'[sq & 7], fill=ink, font=('Segoe UI', 8, 'bold'))
            if x == 0: c.create_text(7, y+9, text=str((sq >> 3)+1), fill=ink, font=('Segoe UI', 8, 'bold'))
        for sq, p in enumerate(now.squares):
            if p and not (self.drag and sq == self.picked):
                x, y = self.corner(sq)
                self.piece(x+s/2, y+s/2, p)
        for a, b in self.game.legal if self.picked is not None else ():
            if a == self.picked:
                x, y = self.corner(b)
                r = s*.13
                if now.squares[b]: c.create_oval(x+3, y+3, x+s-3, y+s-3, outline='#17806f', width=4)
                else: c.create_oval(x+s/2-r, y+s/2-r, x+s/2+r, y+s/2+r, fill='#17806f', outline='')
        if self.drag: self.piece(*self.drag, now.squares[self.picked])
        self.moves.config(state='normal')
        self.moves.delete('1.0', 'end')
        texts = [p[4] for p in self.game.past]
        self.moves.insert('end', '\n'.join(f'{i//2+1:3}. {texts[i]:8}{texts[i+1] if i+1 < len(texts) else ""}'
                                           for i in range(0, len(texts), 2)))
        self.moves.see('end')
        self.moves.config(state='disabled')
        self.now_button.config(state='normal' if self.thinking else 'disabled')
        self.undo_button.config(state='normal' if self.game.past and not self.thinking else 'disabled')

    def piece(self, x, y, p):
        white = p.isupper()
        font = ('Segoe UI Symbol', -int(self.size*.8))
        edge = '#16202c' if white else '#dfe9f2'
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            self.canvas.create_text(x+dx, y+dy, text=GLYPH[p.upper()], font=font, fill=edge)
        self.canvas.create_text(x, y, text=GLYPH[p.upper()], font=font, fill='#ffffff' if white else '#101820')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM4')
    parser.add_argument('--sim', action='store_true')
    args = parser.parse_args()
    root = tk.Tk()
    Window(root, args.port, args.sim)
    root.mainloop()

