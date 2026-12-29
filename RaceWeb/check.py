"""Check that Course.html follows the same rules as MyCCompiler/examples/race.c.
The C program runs in the MyCPU simulator, one key byte per tick. The same keys then go through the
JavaScript rules in a hidden Edge window. Every field of every frame must be the same."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'tools'), str(HERE.parent/'tools/chess')]
from c_race import CRASHED, FINISHED, FRAME, GARAGE, LENGTH, PAUSED, QUIT, RACING, Frame, Road, start_message
from link import Simulator
from mycc import COMPILER, build_tools, compile_ram

EDGE = Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
A, B, START, LEFT, RIGHT = 0x80, 0x40, 0x10, 0x02, 0x01

PAGE = '''<!DOCTYPE html><meta charset="utf-8"><pre id="out">no result</pre><script>
%s
const hex = s => s.match(/../g).map(h => parseInt(h, 16));
function frame(g) {
  const w = v => [v >> 8 & 255, v & 255], [a, b, c] = g.carLane, [d, e] = g.coinLane, [p, q] = g.diamond;
  return [0xA5, g.crash && g.state === RACING ? 2 : g.state, g.x, g.pos, ...w(g.segment), g.newest, g.speed, ...g.carY, a | b << 2 | c << 4,
    ...w(g.ticks), ...w(g.best), ...w(g.money), g.owned, g.model, ...g.coinY, d | e << 2 | p << 4 | q << 5 | g.bumpLane << 6,
    ...w(g.lead), g.rivalX, g.rivalDone | (g.rivalCrash > 0) << 1 | g.touch << 2, g.bumpY, g.air | g.rivalAir << 4];
}
let out = '';
try {
  for (const run of %s) {
    const g = new Game(run.save, 0), keys = hex(run.keys), want = hex(run.frames);
    let bad = -1;
    for (let i = 0; i < keys.length && bad < 0; i++) {
      g.tick(keys[i]);
      const f = frame(g), w = want.slice(i * %d, (i + 1) * %d);
      if (f.join() !== w.join()) { bad = i; out += `tick ${i} differs\\n  js ${f}\\n  c  ${w}\\n`; }
    }
    if (bad < 0) out += `same ${keys.length}\\n`;
  }
} catch (e) { out += 'error ' + e.stack; }
document.getElementById('out').textContent = out;
</script>'''


def drive(f, road, rnd, style):
    side = road.at(f, 48)
    if style == 'chase':
        error = side+f.rival_x-f.x
        gas = B if f.lead < -30 else A
    elif style == 'wild':                       # over the grass, into everything
        error = rnd.choice((-9, 0, 9)) if rnd.random() < .5 else 0
        gas = rnd.choice((A, A, A, A, B, 0))
    else:
        cost = [abs(side+14+28*n-f.x)/20 for n in range(4)]
        for n in range(4):
            for y, lane in f.cars: cost[n] += 40*(14 < y < 150 and lane == n)
            for y, lane, _ in f.coins: cost[n] -= 6*(45 < y < 200 and lane == n)
        error, gas = side+14+28*cost.index(min(cost))-f.x, A
    return gas | (LEFT if error < -4 else RIGHT if error > 4 else 0)


def record(image, seed):
    """Play on the simulated MyCPU: garage, races in several styles, pauses. Returns the keys and the frames."""
    rnd = random.Random(seed)
    save = dict(money=rnd.randrange(400), owned=rnd.randrange(64) | 1, model=seed % 6, best=rnd.choice((65535, 1500)))
    board, road, keys, frames = Simulator(image), Road(), bytearray(), bytearray()
    board.write(start_message(save))
    seen = dict(finish=0, crash=0, jump=0, rub=0, rival_crash=0, rival_jump=0, pause=0, grass=0)
    last = None

    def tick(k):
        nonlocal last
        board.write(bytes([k]))
        data = board.read(FRAME)
        keys.append(k)
        frames.extend(data)
        f = Frame(data)
        road.add(f)
        if last:
            for name, now, old in (('finish', f.state == FINISHED, last.state == FINISHED), ('crash', f.state == CRASHED, last.state == CRASHED),
                                   ('jump', f.air, last.air), ('rub', f.touch, 0), ('rival_crash', f.rival_crash, last.rival_crash),
                                   ('rival_jump', f.rival_air, last.rival_air), ('pause', f.state == PAUSED, last.state == PAUSED)):
                seen[name] += bool(now and not old)
            side = road.at(f, 40)
            seen['grass'] += f.state == RACING and f.speed > 40 and not side+6 <= f.x <= side+106
        last = f
        return f

    f = tick(0)
    for race, style in enumerate(('careful', 'chase', 'wild')):
        for _ in range(rnd.randrange(10, 40)): f = tick(rnd.choice((0, 0, LEFT, RIGHT, A)) if f.state == GARAGE else 0)
        while f.state == GARAGE:                # walk to a car that is owned or affordable
            tick(0)
            f = tick(A)
            if f.state == GARAGE:
                tick(0)
                f = tick(LEFT)
        end = len(keys)+(3000 if race == 0 else 900)
        while f.state in (RACING, CRASHED) and len(keys) < end:
            if rnd.random() < .003:
                f = tick(0)
                f = tick(START)
                for _ in range(5): f = tick(rnd.choice((0, A, LEFT)))
                f = tick(START)
            else: f = tick(drive(f, road, rnd, style))
        if race == 0: assert f.state == FINISHED and f.segment == LENGTH, vars(f)
        if f.state != FINISHED: break           # only a finished race leads back to the garage
        tick(0)
        f = tick(START)
        assert f.state == GARAGE
    while f.state != FINISHED and len(keys) < 6000: f = tick(drive(f, road, rnd, 'wild' if len(keys) % 400 < 150 else 'chase'))
    board.write(b'\x30')
    assert Frame(board.read(FRAME)).state == QUIT
    board.p.wait(5)
    return dict(save=save, keys=keys.hex(), frames=frames.hex()), seen


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--first', type=int, default=0)
    parser.add_argument('--runs', type=int, default=6, help='each run starts with another car')
    args = parser.parse_args()
    build_tools()
    page = (HERE/'race.template.html').read_text(encoding='utf-8')
    rules = page.split('/*RULES*/')[1].split('/*END RULES*/')[0]
    assert rules.strip() == (HERE/'Course.html').read_text(encoding='utf-8').split('/*RULES*/')[1].split('/*END RULES*/')[0].strip(), 'run build.py'
    text = (COMPILER/'examples/race.c').read_text()
    old = 'while (uart_ready()) { keys = uart_getc(); }'
    assert text.count(old) == 1
    text = text.replace(old, 'keys = uart_getc();')
    total, runs = {}, []
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        (folder/'lockstep.c').write_text(text)
        compile_ram(folder/'lockstep.c', folder)
        with ThreadPoolExecutor(3) as pool:
            for run, seen in pool.map(lambda seed: record(folder/'lockstep.bin', seed), range(args.first, args.first+args.runs)):
                runs.append(run)
                for k, v in seen.items(): total[k] = total.get(k, 0)+v
        (folder/'check.html').write_text(PAGE % (rules, json.dumps(runs), FRAME, FRAME), encoding='utf-8')
        dom = subprocess.run([EDGE, '--headless', '--disable-gpu', f'--user-data-dir={folder/"edge"}', '--virtual-time-budget=20000', '--dump-dom',
                              (folder/'check.html').as_uri()], capture_output=True, timeout=60).stdout.decode('utf-8', 'replace')
    result = dom.split('<pre id="out">')[1].split('</pre>')[0]
    print(result.strip())
    print('covered:', total)
    assert result.count('same') == args.runs and 'differs' not in result and 'error' not in result
    assert all(total.values()), 'something was never tried'
    print('Course.html and race.c agree on every tick')
