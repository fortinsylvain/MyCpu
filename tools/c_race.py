"""Car race with coins and a garage, written in C, on MyCPU.
The board runs the game, this window draws it and keeps the savings.
--sim plays against the simulator instead of the hardware."""
import argparse
from collections import deque
from copy import copy
import ctypes
import json
import math
from pathlib import Path
import queue
import threading
import time
import tkinter as tk

from c_snake import open_port

SAVE = Path(__file__).resolve().parent/'race_save.json'
PICTURES = Path(__file__).resolve().parent/'race_cars'   # made by draw_race_cars.py
LENGTH, ROAD, AHEAD, PLAYER_Y, TICKS, FRAME = 600, 112, 14, 40, 20, 29
GARAGE, RACING, CRASHED, PAUSED, FINISHED, QUIT = range(6)
JUMP = 14                                  # ticks in the air
S, W, H = 3.2, 256, 232                     # pixels per unit, screen in units
KEYS = dict(Left=0x02, Right=0x01, Up=0x80, a=0x80, space=0x80, Down=0x40, b=0x40, Return=0x10)
BG, TEXT, MUTED, GOLD = '#0d1624', '#eef4fb', '#8fa5ba', '#ffd23f'
MODELS = [('La Rouge', 0, '#ff4d5a', 'Ta première voiture'), ('Le Taxi', 30, '#ffc93c', 'Un peu plus rapide'),
          ('La Police', 80, '#4d8dff', 'Rapide'), ('La Formule 1', 150, '#ff8a2b', 'Très rapide'),
          ('Le Monster Truck', 200, '#5fd068', "L'herbe ne le ralentit pas"), ('La Fusée', 250, '#c77dff', 'La plus rapide de toutes !')]
# ground, second ground, road, border, name
WORLDS = [('#4fa34a', '#479642', '#555b66', '#f4f4f4', 'La campagne'), ('#8b909a', '#828791', '#3c4049', '#ffcf40', 'La ville'),
          ('#120f2e', '#171338', '#3b2f73', '#4deeea', "L'espace")]


class Frame:
    def __init__(self, d):
        if d[0] != 0xA5 or d[1] > QUIT: raise IOError('Données inattendues. Fais un reset de MyCPU et relance le jeu.')
        self.state, self.x, self.pos = d[1:4]
        self.segment, self.newest, self.speed = d[4]*256+d[5], d[6], d[7]
        self.cars = [(d[8+i], d[11] >> 2*i & 3) for i in range(3)]
        self.ticks, self.best, self.money = d[12]*256+d[13], d[14]*256+d[15], d[16]*256+d[17]
        self.owned, self.model = d[18], d[19]
        self.lead = (d[23]*256+d[24]+32768) % 65536-32768
        self.rival_x, self.rival_done, self.rival_crash, self.touch = d[25], d[26] & 1, d[26] >> 1 & 1, d[26] >> 2
        self.bump_y, self.bump_lane, self.air, self.rival_air = d[27], d[22] >> 6, d[28] & 15, d[28] >> 4
        self.dist = self.segment*16+self.pos
        self.coins = [(d[20+i], d[22] >> 2*i & 3, d[22] >> 4+i & 1) for i in range(2)]


def between(a, b, t):
    """The scene at a moment between two frames from the board."""
    v = copy(a)
    if a.state not in (RACING, CRASHED) or b.state not in (RACING, CRASHED, FINISHED) or not 0 <= b.dist-a.dist <= 12: return v
    mix = lambda p, q: p+(q-p)*t
    v.dist, v.x, v.lead, v.rival_x = mix(a.dist, b.dist), mix(a.x, b.x), mix(a.lead, b.lead), mix(a.rival_x, b.rival_x)
    # Something that is gone in the next frame keeps its place on the road.
    fall = lambda p, q: mix(p, q) if p and q and p-12 <= q <= p+6 else p and p-(b.dist-a.dist)*t
    v.cars = [(fall(p, q), lane) for (p, lane), (q, _) in zip(a.cars, b.cars)]
    v.coins = [(fall(p[0], q[0]), *p[1:]) for p, q in zip(a.coins, b.coins)]
    v.bump_y = fall(a.bump_y, b.bump_y)
    v.air, v.rival_air = max(a.air-t, 0), max(a.rival_air-t, 0)
    return v


class Clock:
    """Turns uneven arrivals into an even flow of board frames, slightly delayed."""
    DELAY = 1.4                                 # frames, hides the jitter of the USB adapter

    def __init__(self): self.n, self.time, self.period, self.last = -1, None, 1/TICKS, 0

    def arrive(self, t):
        self.n += 1
        late = 1 if self.time is None else t-self.time-self.period
        if abs(late) > .2: self.time = t
        else:
            self.time += self.period+late*.1
            self.period = min(max(self.period+late*.004, .04), .07)

    def now(self, t):
        """Frame number to show, with a fraction. Never runs backwards."""
        self.last = max(self.last, min(self.n+(t-self.time)/self.period-self.DELAY, self.n))
        return self.last


class Road:
    """Edges of the road, collected one segment at a time."""
    def __init__(self): self.edge = {}

    def add(self, f):
        if f.segment == 0: self.edge = {i: 72 for i in range(-4, AHEAD+1)}
        self.edge[f.segment+AHEAD] = f.newest

    def at(self, f, y):
        """Left edge at screen height y."""
        n, r = divmod(f.dist+y-PLAYER_Y, 16)
        a = self.edge.get(n, f.newest)
        return a+(self.edge.get(n+1, a)-a)*r/16


def start_message(save):
    m, b = save['money'], save['best']
    return bytes([m >> 8, m & 255, save['owned'], save['model'], b >> 8, b & 255])


def load():
    save = dict(money=0, owned=1, model=0, best=65535)
    try: save.update({k: int(v) for k, v in json.loads(SAVE.read_text()).items() if k in save})
    except (OSError, ValueError): pass
    save.update(money=min(max(save['money'], 0), 9999), owned=save['owned'] & 63 | 1,
                model=save['model'] % 6, best=min(max(save['best'], 0), 65535))
    return save


class Window:
    def __init__(self, root, name, sim):
        self.root, self.port, self.closing = root, None, False
        self.inbox, self.road, self.frame, self.keys = queue.Queue(), Road(), None, 0
        self.clock, self.recent, self.shown, self.line = Clock(), deque(maxlen=8), None, None
        self.save, self.keep = load(), not sim
        self.pictures = {p.stem: tk.PhotoImage(file=p) for p in PICTURES.glob('*.png')}
        root.title('MyCPU | Course')
        root.configure(bg=BG, padx=14, pady=10)
        root.resizable(False, False)
        self.hud = tk.Label(root, bg=BG, fg=GOLD, font=('Segoe UI', 15, 'bold'), text='Course MyCPU')
        self.hud.pack(pady=(0, 6))
        self.canvas = tk.Canvas(root, width=W*S, height=H*S, bg='#14212f', highlightthickness=0)
        self.canvas.pack()
        self.canvas.create_text(W*S/2, H*S/2, text='Chargement...', fill=TEXT, font=('Segoe UI', 22, 'bold'))
        tk.Label(root, bg=BG, fg=MUTED, font=('Segoe UI', 10), justify='left',
                 text='Manette :  gauche / droite   tourner      A   accélérer      B   freiner      Start   pause      Select + Start   quitter\n'
                      'Clavier :  flèches   conduire      Entrée   comme Start      Échap   quitter').pack(anchor='w', pady=(6, 0))
        root.bind('<KeyPress>', lambda e: self.key(e, True))
        root.bind('<KeyRelease>', lambda e: self.key(e, False))
        root.bind('<FocusOut>', lambda e: self.send(0))
        root.protocol('WM_DELETE_WINDOW', self.close)
        threading.Thread(target=self.receive, args=(name, sim), daemon=True).start()

    def run(self):
        """Instead of mainloop, whose timers are too coarse for 60 pictures per second."""
        timer = getattr(ctypes, 'windll', None) and ctypes.windll.winmm
        if timer: timer.timeBeginPeriod(1)      # sleep in steps of 1 ms
        due = time.perf_counter()
        try:
            while self.root.winfo_exists():
                self.tick()
                self.root.update()
                due = max(due+1/60, time.perf_counter()-.01)
                while (left := due-time.perf_counter()) > 0: time.sleep(.001 if left > .002 else 0)
        except tk.TclError: pass                # the window is gone
        finally:
            if timer: timer.timeEndPeriod(1)

    def receive(self, name, sim):
        try:
            port = open_port(name, sim, 'race')
            port.write(start_message(self.save))
            self.port = port
            while True:
                data, limit = b'', time.monotonic()+4
                while len(data) < FRAME:
                    data += port.read(FRAME-len(data))
                    if time.monotonic() > limit: raise IOError('MyCPU ne répond plus. Fais un reset et relance le jeu.')
                f = Frame(data)
                f.arrived = time.perf_counter()
                self.inbox.put(f)
                if f.state == QUIT: return
        except Exception as error: self.inbox.put(str(error) or repr(error))

    def key(self, event, down):
        if event.keysym == 'Escape': return self.close()
        bit = KEYS.get(event.keysym, 0)
        self.send(self.keys | bit if down else self.keys & ~bit)

    def send(self, keys):
        if keys == self.keys or not self.port or self.closing: return
        self.keys = keys
        try: self.port.write(bytes([keys]))
        except Exception as error: self.inbox.put(str(error))

    def close(self):
        if self.closing or not self.port: return self.root.destroy()
        self.send(0x30)
        self.closing = True
        self.root.after(2500, self.root.destroy)

    def tick(self):
        while not self.inbox.empty():
            f = self.inbox.get()
            if isinstance(f, str):
                if self.port: self.port.close()
                self.port = None
                self.recent.clear()
                self.hud.config(text=f.strip().splitlines()[-1][:90], fg='#ffb45e')
                return
            self.road.add(f)
            self.frame = f
            self.recent.append(f)
            self.clock.arrive(f.arrived)
            self.store(f)
            if f.state == QUIT:
                self.port.close()
                return self.root.destroy()
        if self.recent: self.show()

    def show(self):
        at = self.clock.now(time.perf_counter())-self.clock.n+len(self.recent)-1
        i = min(max(int(at), 0), len(self.recent)-1)
        a, b = self.recent[i], self.recent[min(i+1, len(self.recent)-1)]
        view = between(a, b, min(max(at-i, 0), 1))
        still = {k: v for k, v in vars(view).items() if k != 'arrived'}
        if still == self.shown: return
        self.shown = still
        self.draw(view)
        self.root.update_idletasks()

    def store(self, f):
        now = dict(money=f.money, owned=f.owned, model=f.model, best=f.best)
        if not self.keep or f.state in (RACING, CRASHED) or now == self.save: return
        self.save = now
        part = SAVE.with_suffix('.tmp')
        part.write_text(json.dumps(now))
        part.replace(SAVE)

    # Drawing. Units become pixels here, y grows upwards.
    def box(self, x, y, w, h, color, **k):
        self.canvas.create_rectangle((x-w/2)*S, (H-y-h/2)*S, (x+w/2)*S, (H-y+h/2)*S, fill=color, outline='', **k)

    def oval(self, x, y, w, h, color, outline=''):
        self.canvas.create_oval((x-w/2)*S, (H-y-h/2)*S, (x+w/2)*S, (H-y+h/2)*S, fill=color, outline=outline, width=2)

    def poly(self, points, color):
        self.canvas.create_polygon([v for x, y in points for v in (x*S, (H-y)*S)], fill=color, outline='')

    def text(self, x, y, text, size, color=TEXT):
        self.canvas.create_text(x*S, (H-y)*S, text=text, fill=color, font=('Segoe UI', size, 'bold'))

    def flying(self, x, y, name, air):
        """A car, higher in the middle of its jump."""
        up = math.sin(math.pi*air/JUMP) if air else 0
        if up > .05: self.car(x+9*up, y-9*up, 'shadow_small')
        self.car(x, y+5*up, f'{name}_jump{min(int(up*3.6), 3)}' if up > .28 else f'{name}_small')

    def car(self, x, y, name):
        self.canvas.create_image(x*S, (H-y)*S, image=self.pictures[name])

    def coin(self, x, y, diamond):
        self.car(x, y, 'diamond_small' if diamond else 'coin_small')

    def bump(self, f):
        """A striped ramp across two lanes."""
        a, b = self.road.at(f, f.bump_y-6)+28*f.bump_lane, self.road.at(f, f.bump_y+6)+28*f.bump_lane
        y = f.bump_y
        self.poly([(a+2, y-8), (a+58, y-8), (b+58, y+4), (b+2, y+4)], '#1a1c22')
        for i in range(8):
            c = '#ffcf40' if i % 2 else '#23262e'
            self.poly([(a+i*7, y-6), (a+i*7+7, y-6), (b+i*7+7, y+6), (b+i*7, y+6)], c)
        self.poly([(b, y+4), (b+56, y+4), (b+56, y+6), (b, y+6)], '#fff3c4')
        self.poly([(a, y-6), (a+56, y-6), (a+56, y-4.5), (a, y-4.5)], '#8a6a12')

    def decor(self, n, y, left, world):
        """Something beside the road, always the same for one segment."""
        h = (n*40503 ^ n*977 >> 3) & 0xFFFF
        for side in (0, 1):
            h = h*25173+13849 & 0xFFFF
            room = left-14 if side == 0 else W-left-ROAD-14
            if room < 10 or h >> 8 & 3 == 3 and world != 2: continue
            x = (h & 255)/255*(room-6)+3
            if side: x = W-x
            if world == 0:
                self.car(x, y, f'tree{h >> 10 & 1}_small')
            elif world == 1:
                self.car(x, y, f'building{(h >> 10) % 3}_small')
            elif h >> 9 & 7 == 0: self.car(x, y, f'planet{h >> 12 & 1}_small')
            else: self.oval(x, y, 2.5, 2.5, '#ffffff')

    def draw(self, f):
        self.canvas.delete('all')
        place = '2e' if f.lead > 0 or f.rival_done else '1er'
        line = (f'Pièces  {f.money}' + ('' if f.state == GARAGE else
                        f'        {place}        {f.ticks/TICKS:.0f} s        {f.speed*3//2} km/h') +
                        (f'        Record  {f.best/TICKS:.1f} s' if f.best != 65535 else ''))
        if line != self.line: self.hud.config(fg=GOLD, text=line)
        self.line = line
        if f.state == GARAGE: return self.garage(f)
        base = f.dist-PLAYER_Y
        first, decor = int(base//16), []
        for n in range(first, first+17):
            y0, y1 = n*16-base, n*16+16-base
            a = self.road.edge.get(n, f.newest)
            b = self.road.edge.get(n+1, a)
            world = min(max(n, 0)*3//LENGTH, 2)
            ground, second, road, border, _ = WORLDS[world]
            self.poly([(0, y0), (W, y0), (W, y1+.5), (0, y1+.5)], ground if n//2 % 2 else second)
            edge = border if n % 2 else ('#e5484d' if world == 0 else road)
            self.poly([(a-4, y0), (a+ROAD+4, y0), (b+ROAD+4, y1+.5), (b-4, y1+.5)], edge)
            self.poly([(a, y0), (a+ROAD, y0), (b+ROAD, y1+.5), (b, y1+.5)], road)
            if n % 2:
                for lane in (28, 56, 84): self.poly([(a+lane-1, y0), (a+lane+1, y0), (b+lane+1, y1), (b+lane-1, y1)], '#e8ebf0')
            if n in (LENGTH, LENGTH+1):
                for i in range(14): self.box(a+i*8+4, y0+4, 8, 8, '#ffffff' if (i+n) % 2 else '#111111'); self.box(a+i*8+4, y0+12, 8, 8, '#111111' if (i+n) % 2 else '#ffffff')
            if n % 2 == 0: decor.append((n, y0+8, min(a, b), world))
        for item in reversed(decor): self.decor(*item)
        if f.bump_y: self.bump(f)
        for y, lane, diamond in f.coins:
            if y: self.coin(self.road.at(f, y)+14+28*lane, y, diamond)
        for i, (y, lane) in enumerate(f.cars):
            if y: self.car(self.road.at(f, y)+14+28*lane, y, f'other{i}_small')
        y = PLAYER_Y+f.lead
        if -30 < y < H+30:
            x = self.road.at(f, y)+f.rival_x
            self.flying(x, y, 'rival', f.rival_air)
            if f.rival_crash: self.car(x, y+8, 'boom_small')
            self.text(x, y+(28 if f.rival_air else 20), 'IA', 11, '#3dff8f')
            if f.touch: self.car((x+f.x)/2, PLAYER_Y+f.lead/2, 'boom_small')
        self.flying(f.x, PLAYER_Y, f'car{f.model}', f.air)
        # Progress along the top.
        self.box(W/2, H-5, 200, 4, '#0d1624')
        done = min(f.segment/LENGTH, 1)*200
        self.box(28+done/2, H-5, done, 4, GOLD)
        there = min(max((f.dist+f.lead)/(LENGTH*16), 0), 1)*200
        self.oval(28+there, H-5, 6, 6, '#3dff8f', '#0d1624')
        for n in range(3):
            if n*LENGTH//3 <= f.segment < n*LENGTH//3+16 and f.state == RACING: self.title(WORLDS[n][4])
        if f.state == CRASHED:
            self.car(f.x, PLAYER_Y+10, 'boom_small')
            self.sign('BOUM !', 'Tu perds 3 pièces', 130)
        elif f.state == PAUSED: self.sign('Pause', 'Start pour continuer', 130)
        elif f.state == FINISHED:
            self.sign('2e !  La rivale a gagné' if f.rival_done else 'Tu as gagné !  +20 pièces',
                      ('Nouveau record !      ' if f.ticks == f.best else '') + f'{f.ticks/TICKS:.1f} secondes      {f.money} pièces\nStart pour aller au garage', 130)

    def title(self, text):
        """No panel here, the road must stay visible."""
        self.text(W/2+.6, H-24.6, text, 26, '#0d1624')
        self.text(W/2, H-24, text, 26, GOLD)

    def sign(self, title, line, y):
        self.box(W/2, y, 190, 52 if line else 26, '#0d1624')
        self.text(W/2, y+(12 if line else 0), title, 24, GOLD)
        if line: self.canvas.create_text(W/2*S, (H-y+11)*S, text=line, fill=TEXT, justify='center', font=('Segoe UI', 13, 'bold'))

    def garage(self, f):
        name, price, color, about = MODELS[f.model]
        mine = f.owned >> f.model & 1
        self.text(W/2, H-18, 'LE GARAGE', 26, GOLD)
        self.oval(W/2, 128, 150, 104, '#1d3044')
        self.car(W/2, 130, f'car{f.model}_large')
        self.text(24, 128, '◀', 34)
        self.text(W-24, 128, '▶', 34)
        self.text(W/2, 66, name, 22, color)
        self.text(W/2, 52, about, 13, MUTED)
        if mine: line, tint = 'A pour faire la course !', '#63e4d7'
        elif f.money >= price: line, tint = f'{price} pièces      A pour acheter', GOLD
        else: line, tint = f'{price} pièces      Il te manque {price-f.money} pièces', '#ffb45e'
        self.text(W/2, 36, line, 16, tint)
        for i, m in enumerate(MODELS):
            x = W/2+(i-2.5)*20
            self.box(x, 14, 14, 10, m[2] if f.owned >> i & 1 else '#33475a')
            if i == f.model: self.box(x, 5, 14, 2, TEXT)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM4')
    parser.add_argument('--sim', action='store_true')
    args = parser.parse_args()
    root = tk.Tk()
    Window(root, args.port, args.sim).run()
