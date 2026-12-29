"""Check examples/snake.c in the simulator.
rules: an independent model predicts every byte, including food, up to a full board.
live:  real-time steps, turn timing, pause and quit.
pad:   a game played with a simulated NES controller."""
import argparse
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
import time

sys.path.insert(0, str(Path(__file__).resolve().parent/'chess'))
from link import Simulator
from c_snake import Mirror
from mycc import COMPILER, compile_ram

SOURCE = COMPILER/'examples/snake.c'
MOVE = dict(U=(0, -1), D=(0, 1), L=(-1, 0), R=(1, 0))
BACK = dict(zip('UDLR', 'DURL'))


class Model:
    """Same rules on (x, y) cells and Python lists."""
    def __init__(self, seed): self.seed, self.out = seed, bytearray()

    def say(self, kind, value): self.out += bytes([ord(kind), value])

    def food(self):
        for _ in range(256):
            self.seed = (self.seed*5+1) % 256
            p = self.seed % 16, self.seed//16
            if p not in self.snake:
                self.apple = p
                self.say('F', self.seed)
                return True
        return False

    def new(self):
        self.snake, self.dir, self.keys, self.score, self.over = [(2, 8), (3, 8), (4, 8)], 'R', [], 0, False
        self.say('N', 0)
        for x, y in self.snake: self.say('H', y*16+x)
        self.say('S', 0)
        self.food()

    def step(self, keys):
        # At most two turns are kept: the first valid one, then the latest.
        first, last = self.keys[0] if self.keys else None, None
        for k in keys:
            if first: last = k
            elif k not in (self.dir, BACK[self.dir]): first = k
        self.dir = first or self.dir
        self.keys = [last] if last and last not in (self.dir, BACK[self.dir]) else []
        x, y = self.snake[-1][0]+MOVE[self.dir][0], self.snake[-1][1]+MOVE[self.dir][1]
        if not (0 <= x < 16 and 0 <= y < 16): return self.end()
        if (x, y) == self.apple:
            self.snake.append((x, y))
            self.score += 1
            self.say('H', y*16+x)
            self.say('S', self.score)
            if not self.food():
                self.say('W', self.score)
                self.end()
            return
        tx, ty = self.snake.pop(0)
        self.say('.', ty*16+tx)
        if (x, y) in self.snake: return self.end()
        self.snake.append((x, y))
        self.say('H', y*16+x)

    def end(self):
        self.over = True
        self.say('X', self.score)


def cycle(p):
    """Direction that walks all 256 cells: down the rows, back up column 0."""
    x, y = p
    if x == 0: return 'U' if y else 'R'
    if y == 15: return 'L' if x > 0 else 'U'
    if y % 2 == 0: return 'R' if x < 15 else 'D'
    return 'L' if x > 1 else 'D'


def rules(seed):
    """Lockstep: the delay is replaced by waiting for a T byte."""
    rnd = random.Random(seed)
    text = SOURCE.read_text()
    a, b = text.index('void wait_step(void) {'), text.index('void step(void) {')
    text = text[:a]+"void wait_step(void) {\n    uint8_t k = uart_getc();\n    while (k != 'T') { handle(k); k = uart_getc(); }\n}\n\n"+text[b:]
    text = text.replace('            seed++;\n            key = any_key();', '            key = any_key();').replace('    if (uart_ready()) { return uart_getc(); }\n    return pad_key();', '    return uart_getc();').replace('uint8_t seed;', f'uint8_t seed = {rnd.randrange(256)};')
    start = int(text.split('uint8_t seed = ')[1].split(';')[0])
    with TemporaryDirectory() as folder:
        src = Path(folder)/'lockstep.c'
        src.write_text(text)
        compile_ram(src, Path(folder))
        board, model, mirror = Simulator(src.with_suffix('.bin')), Model(start), Mirror()

        def compare():
            want, model.out = bytes(model.out), bytearray()
            got = board.read(len(want))
            assert got == want, (got, want, model.snake, model.dir)
            for i in range(0, len(got), 2): mirror.apply(chr(got[i]), got[i+1])
            assert mirror.body == [y*16+x for x, y in model.snake] or model.over
        model.new()
        compare()
        steps = 0
        for game in range(12):
            perfect = game == 11
            board.write(b'R')
            first = 'R'
            while not model.over:
                if perfect: keys = cycle(model.snake[-1])
                else:
                    # Mostly sensible, sometimes several keys in one step.
                    x, y = model.snake[-1]
                    ax, ay = model.apple
                    good = [k for k, (dx, dy) in MOVE.items() if 0 <= x+dx < 16 and 0 <= y+dy < 16 and (x+dx, y+dy) not in model.snake[1:]]
                    good.sort(key=lambda k: abs(x+MOVE[k][0]-ax)+abs(y+MOVE[k][1]-ay))
                    keys = good[0] if good else ''
                    if rnd.random() < .06: keys = ''.join(rnd.choice('UDLR') for _ in range(rnd.randrange(4)))
                    if rnd.random() < .02: keys += 'P'+rnd.choice(['P', 'xP'])
                board.write(keys.encode()+b'T')
                if 'P' in keys:
                    model.say('P', 1)
                    model.say('P', 0)
                turns = [k for k in keys if k in MOVE]
                model.step(turns)
                compare()
                steps += 1
            if perfect: assert model.score == 253 and mirror.won, model.score
            board.write(b'TUN')
            model.new()
            compare()
        board.write(b'Q')
        assert board.read(2) == b'Q\0'
        board.p.wait(5)
        print(f'rules {seed}: {steps} steps identical, full board reached, best {mirror.best}, stack ${board.stack}')


def live(board=None):
    from c_snake import open_port
    board = board or open_port(None, True)
    mirror = Mirror()

    def until(kind):
        while True:
            data = board.read(2)
            assert len(data) == 2, 'MyCPU is silent'
            mirror.apply(chr(data[0]), data[1])
            if chr(data[0]) == kind: return data[1]
    until('F')
    time.sleep(.3)
    assert not board.in_waiting, 'must wait for the first key'
    board.write(b'U')
    assert until('H') == 0x74
    start = time.perf_counter()
    board.write(b'LD')                       # both turns must be used, one per step
    cells = [until('H') for _ in range(4)]
    pace = (time.perf_counter()-start)/4
    assert cells == [0x73, 0x83, 0x93, 0xA3], cells
    board.write(b'P')
    time.sleep(.5)
    held = board.in_waiting
    time.sleep(1)
    assert board.in_waiting == held, 'pause must hold the snake'
    board.write(b'P')
    until('X')
    board.write(b'N')
    until('F')
    board.write(b'R')
    until('H')
    start = time.perf_counter()
    board.write(b'Q')
    until('Q')
    print(f'live: {pace*1000:.0f} ms per step at the start, quit in {time.perf_counter()-start:.2f} s')
    return board


def pad():
    """A whole game with the simulated NES controller, no PC key."""
    import os
    plan = ['1000-1100:10',                  # Start: begin, moving right
            '1700-1760:04',                  # Down
            '2000-2060:0A',                  # Left, with Up pressed by a worn pad
            '2400-2460:10', '3400-3460:10',  # pause and go on, then hit the wall
            '8000-8100:10', '9000-9100:10',  # new game, begin
            '10000-10100:30']                # Select + Start
    with TemporaryDirectory() as folder:
        compile_ram(SOURCE, Path(folder))
        os.environ['MYCPU_PAD'] = ','.join(plan)
        try: board = Simulator(Path(folder)/'snake.bin', live=5)
        finally: del os.environ['MYCPU_PAD']
        mirror, log = Mirror(), []
        while not log or log[-1][0] != 'Q':
            a, b = board.read(2)
            log.append((chr(a), b))
            mirror.apply(chr(a), b)
        board.p.wait(5)
    games = ''.join(k for k, _ in log if k in 'NXPQ')
    assert games == 'NPPXNQ', games
    first = [v for k, v in log[:[k for k, _ in log].index('X')] if k == 'H'][3:]
    assert first == [0x85, 0x86, 0x96, 0x95, 0x94, 0x93, 0x92, 0x91, 0x90], [hex(v) for v in first]
    print('pad: start, turns, pause, new game and quit work')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('what', choices=['rules', 'live', 'pad', 'hardware'])
    parser.add_argument('seed', type=int, nargs='?', default=1)
    parser.add_argument('--port', default='COM4')
    args = parser.parse_args()
    if args.what == 'rules': rules(args.seed)
    elif args.what == 'live': live()
    elif args.what == 'pad': pad()
    else:
        from c_snake import open_port
        port = open_port(args.port, False)
        port.timeout = 3
        live(port)
        port.close()
