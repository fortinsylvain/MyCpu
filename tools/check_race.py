"""Drive examples/race.c with an autopilot and check its rules.
sim:      whole race, garage, crash and pause in the simulator.
hardware: the same on the board, and the real frame rate."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

sys.path.insert(0, str(Path(__file__).resolve().parent/'chess'))
from link import Simulator
from c_race import (AHEAD, CRASHED, FINISHED, FRAME, GARAGE, LENGTH, MODELS, PAUSED, QUIT, RACING, TICKS,
                    Frame, Road, start_message)
from mycc import COMPILER, build_tools, compile_ram

A, LEFT, RIGHT, START = 0x80, 0x02, 0x01, 0x10


class Player:
    def __init__(self, port, save):
        self.port, self.road, self.keys, self.last = port, Road(), 0, None
        self.crashes = self.earned = self.lanes = self.jumps = self.touches = self.rival_crashes = 0
        port.write(start_message(save))

    def press(self, keys):
        if keys != self.keys: self.port.write(bytes([keys]))
        self.keys = keys

    def frame(self):
        data = b''
        while len(data) < FRAME:
            more = self.port.read(FRAME-len(data))
            assert more, 'MyCPU is silent'
            data += more
        f, p = Frame(data), self.last
        self.road.add(f)
        assert f.pos < 16 and f.model < 6 and 8 <= f.newest <= 136 and 10 <= f.x <= 246, vars(f)
        if p and p.state in (RACING, CRASHED) and f.state in (RACING, CRASHED, FINISHED):
            step = (f.segment-p.segment)*16+f.pos-p.pos
            assert 0 <= step <= 10 and f.ticks == p.ticks+1, (step, vars(p), vars(f))
            assert abs(f.x-p.x) in ((0, 4, 8, 12) if f.touch else (0, 4)), (vars(p), vars(f))
            assert f.air == p.air-1 or not p.air and f.air in (0, 14), (p.air, f.air)
            if f.air == 14:
                self.jumps += 1
                assert abs(f.bump_y-40) < 6 and p.speed >= 58
            if p.air > 1: assert f.state != CRASHED, 'crash in the air'
            self.touches += f.touch
            self.rival_crashes += f.rival_crash and not p.rival_crash
            assert f.speed <= max(160, p.speed)
            if f.state == CRASHED and p.state == RACING:
                self.crashes += 1
                assert f.speed == 0 and f.money >= p.money-3
            elif f.state != CRASHED:
                prize = 20 if f.state == FINISHED and not f.rival_done else 0
                assert f.money-p.money-prize in (0, 1, 2, 10, 11, 20), (vars(p), vars(f))
            assert abs(f.lead-p.lead) <= 24 and 14 <= f.rival_x <= 98 and abs(f.rival_x-p.rival_x) <= (12 if f.touch else 3), vars(f)
            if f.rival_done and not p.rival_done: assert f.segment*16+f.pos+f.lead >= LENGTH*16
            self.lanes += f.rival_x != p.rival_x
            if f.money > p.money: self.earned += f.money-p.money
        self.last = f
        return f

    def until(self, state, limit=200):
        for _ in range(limit):
            f = self.frame()
            if f.state == state: return f
        raise AssertionError(f'state {state} not reached, now {f.state}')

    def tap(self, keys):
        self.press(keys)
        self.settle()
        self.press(0)
        return self.settle()

    def settle(self):
        for _ in range(12): f = self.frame()
        return f

    def steer(self, f):
        side = self.road.at(f, 48)
        best = None
        for lane in range(4):
            cost = abs(side+14+28*lane-f.x)/20
            for y, other in f.cars:
                if 14 < y < 170 and abs(other-lane) < 1: cost += 40 if y < 110 else 12
            y = 40+f.lead
            if 14 < y < 130 and abs(14+28*lane-f.rival_x) < 20: cost += 20
            for y, other, diamond in f.coins:
                if 45 < y < 200 and other == lane: cost -= 12 if diamond else 5
            if best is None or cost < best[0]: best = cost, lane
        error = side+14+28*best[1]-f.x
        return A | (LEFT if error < -4 else RIGHT if error > 4 else 0)


def play(port, rate):
    player = Player(port, dict(money=100, owned=1, model=0, best=65535))
    f = player.settle()
    assert (f.state, f.money, f.owned, f.model, f.best) == (GARAGE, 100, 1, 0, 65535), vars(f)
    f = player.tap(LEFT)
    assert f.model == 5
    f = player.tap(A)
    assert f.state == GARAGE and f.money == 100 and f.owned == 1, 'too expensive'
    player.tap(RIGHT)
    player.tap(RIGHT)
    f = player.tap(RIGHT)
    assert f.model == 2
    f = player.tap(A)
    assert f.state == GARAGE and f.money == 100-MODELS[2][1] and f.owned == 5, vars(f)
    player.press(START)
    f = player.until(RACING)
    player.press(0)
    player.settle()
    f = player.tap(START)
    assert f.state == PAUSED
    held = f.segment, f.pos, f.ticks
    f = player.settle()
    assert held == (f.segment, f.pos, f.ticks), 'pause must stop the race'
    player.press(START)
    player.until(RACING)
    begin, first = time.perf_counter(), f.ticks
    while f.state != FINISHED:
        player.press(player.steer(f))
        f = player.frame()
        assert f.ticks < 6000, 'race too long'
    seconds = time.perf_counter()-begin
    assert f.segment == LENGTH and f.best == f.ticks
    print(f'race: {f.ticks/TICKS:.1f} s, {player.earned} coins, {player.crashes} crashes'
          + (f', {(f.ticks-first)/seconds:.2f} frames per second' if rate else ''))
    print('rival:', 'first' if f.rival_done else 'second', f'{abs(f.lead)} units apart, {player.lanes} ticks changing lanes, '
          f'{player.jumps} jumps, {player.touches} rubs, {player.rival_crashes} rival crashes')
    assert player.jumps, 'no bump was used'
    assert player.lanes, 'the rival never changed lanes'
    player.press(0)
    player.settle()
    f = player.tap(START)
    assert f.state == GARAGE and f.segment == 0 and f.model == 2 and f.owned == 5
    # Chase the rival and hit it. No rule may break.
    player.press(START)
    player.until(RACING)
    player.touches = player.rival_crashes = 0
    f = player.last
    for _ in range(500):
        error = player.road.at(f, 40)+f.rival_x-f.x
        # Wait for the rival when it is behind.
        player.press((0x40 if f.lead < -30 else A) | (LEFT if error < -4 else RIGHT if error > 4 else 0))
        f = player.frame()
    print(f'chasing the rival: {player.touches} rubs, {player.rival_crashes} rival crashes, {player.crashes} crashes in total')
    assert player.touches >= 4 and player.rival_crashes, 'the rival never crashed'
    player.press(0x30)
    player.until(QUIT)


def prices():
    """The price list exists on both sides."""
    text = (COMPILER/'examples/race.c').read_text()
    assert [int(v) for v in text.split('price[6] = {')[1].split('}')[0].split(',')] == [m[1] for m in MODELS]
    for name, value in (('LENGTH', LENGTH), ('AHEAD', AHEAD), ('TICKS', TICKS)):
        assert int(text.split(f'#define {name} ')[1].split()[0]) == value, name


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('what', choices=['sim', 'hardware'])
    parser.add_argument('--port', default='COM4')
    args = parser.parse_args()
    prices()
    if args.what == 'sim':
        build_tools()
        with TemporaryDirectory() as folder:
            data = compile_ram(COMPILER/'examples/race.c', Path(folder))
            print(f'{len(data)} bytes')
            board = Simulator(Path(folder)/'race.bin', live=8)
            play(board, False)
            board.p.wait(5)
    else:
        from c_snake import open_port
        port = open_port(args.port, False, 'race')
        port.timeout = 3
        try: play(port, True)
        finally: port.close()
