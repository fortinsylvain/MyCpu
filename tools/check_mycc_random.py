"""Random C programs: compile, run in tools/mycpu_sim, compare with a Python interpreter.
Usage: check_mycc_random.py [seconds] [seed]. Uses the compiler built by check_mycc.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
import random, subprocess, sys, time
from mycc import compile_ram, ROOT

SIM = ROOT/'tools/mycpu_sim/bin/Release/net9.0'
# name: (type, elements). Types are 1 uint8_t, 2 uint16_t, -2 int16_t.
TYPES = {1: "uint8_t", 2: "uint16_t", -2: "int16_t"}
ARRAYS = dict(small=(1, 8), page=(1, 256), odd=(1, 100), preset=(1, 16), words=(2, 40), wide=(-2, 128), start=(2, 8), pairs=(-2, 16))
LARGE = [dict(large=(1, 600)), dict(large=(2, 300)), dict(large=(-2, 300)), {},
         dict(filler=(1, 2016), large=(2, 3000)), dict(filler=(1, 2016), large=(1, 5000)), dict(filler=(1, 2016), large=(-2, 300))]
RING = '+-*&|^'
COMPARE = ['==', '!=', '<', '>', '<=', '>=']


def run_sim(image, data=b''):
    """Return (UART output, clocks)."""
    p = subprocess.run([SIM/'MyCpuSim.exe', 'run', image, SIM/'cycles.txt'], input=data, capture_output=True, timeout=40)
    last = p.stderr.decode().strip().splitlines()[-1].split()
    assert last[0] == 'exit', p.stderr.decode()[-300:]
    return p.stdout, int(last[2])


class Stop(Exception): pass
class Break(Exception): pass
class Continue(Exception): pass
class Invalid(Exception): pass


def quotient(x, y):
    q = abs(x)//abs(y)
    return q if (x < 0) == (y < 0) else -q


def signed(v): return v-65536 if v > 32767 else v


def fold(e):
    """Exact value of a constant expression, or None. Invalid if the compiler must refuse it."""
    if e[0] == 'n': return e[1]
    if e[0] == '~':
        v = fold(e[1])
        return None if v is None else -v-1
    if e[0] not in ('+', '-', '*', '&', '|', '^', '/', '%', '<<', '>>'): return None
    x, y = fold(e[1]), fold(e[2])
    if e[0] in ('/', '%') and y == 0: raise Invalid
    if e[0] in ('<<', '>>') and y is not None and y < 0: raise Invalid
    if x is None or y is None: return None
    v = {'+': lambda: x+y, '-': lambda: x-y, '*': lambda: x*y, '&': lambda: x & y, '|': lambda: x | y, '^': lambda: x ^ y,
         '/': lambda: quotient(x, y), '%': lambda: x-y*quotient(x, y), '<<': lambda: x << min(y, 40), '>>': lambda: x >> min(y, 40)}[e[0]]()
    if abs(v) > 65535: raise Invalid
    return v


class Program:
    def __init__(self, rnd):
        self.r = rnd
        self.count = 0
        self.arrays = dict(ARRAYS)
        self.arrays.update(rnd.choice(LARGE))
        self.arrays['table'] = 1, rnd.choice([16, 32, 256, 300])
        self.arrays['wtable'] = rnd.choice([2, -2]), rnd.choice([16, 128, 200])
        self.data = {a: [rnd.randrange(256**abs(w)) for _ in range(n)] for a, (w, n) in self.arrays.items() if a in ('preset', 'start', 'pairs', 'table', 'wtable')}
        self.width = dict(g0=1, g1=1, g2=1, h0=2, h1=2, K=2, a=1, b=1, c=1, x=2, y=2, s0=-2, s1=-2, z=-2)
        self.ginit = dict(g0=0, g1=rnd.randrange(256), g2=7, h0=0, h1=rnd.randrange(65536), K=rnd.randrange(65536), s0=0, s1=rnd.randrange(65536))
        self.funcs = {}
        self.names = list(self.ginit)
        self.fixed = {'K'}              # constants and loop counters must not be assigned
        self.inside = False
        for i in range(3):
            params = [f'p{i}{j}' for j in range(rnd.randrange(1, 4))]
            for p in params: self.width[p] = rnd.choice([1, 2, -2])
            w = rnd.choice([1, 2, -2])
            keep, self.names, self.inside = self.names, params[:], True
            body = self.block(rnd.randrange(3), 1, False)
            result = self.fit(self.expr(2), w)
            self.inside = False
            self.funcs[f'f{i}'] = (params, body, result, w)
            self.names = keep
        self.names = self.names+['a', 'b', 'c', 'x', 'y', 'z']
        self.body = self.block(rnd.randrange(4, 10), 2, False)

    # ('n', value) ('v', name) ('i', array, index) (operator, left, right) ('!', x) ('~', x) ('cast', x, width) ('f', name, args)
    def expr(self, depth):
        e = self.any(depth)
        try:
            fold(e)
            self.mixed(e)
        except Invalid: return ('v', self.r.choice(self.names))
        return e

    def any(self, depth):
        r = self.r
        if depth <= 0 or r.random() < .2:
            if r.random() < .35:
                return ('n', r.choice([0, 1, 2, 3, 8, 10, 15, 16, 127, 128, 254, 255, r.randrange(256), 256, 1000, 32768, 65535, r.randrange(65536)]))
            return ('v', r.choice(self.names))
        k = r.random()
        if k < .38: return (r.choice(RING), self.expr(depth-1), self.expr(depth-1))
        if k < .46: return (r.choice(['<<', '>>']), self.expr(depth-1), ('n', r.randrange(18)) if r.random() < .7 else ('&', self.expr(depth-2), ('n', 15)))
        if k < .54:
            by = ('n', r.choice([1, 2, 3, 7, 10, 16, 100, 255, 256, 1000, 4096])) if r.random() < .5 else ('|', self.expr(depth-2), ('n', r.choice([1, 1, 128, 256])))
            return (r.choice('/%'), self.expr(depth-1), by)
        if k < .66: return (r.choice(COMPARE), self.expr(depth-1), self.expr(depth-1))
        if k < .73: return (r.choice(['&&', '||']), self.expr(depth-1), self.expr(depth-1))
        if k < .76: return ('!', self.expr(depth-1))
        if k < .80: return ('~', self.expr(depth-1))
        if k < .85: return ('cast', self.expr(depth-1), r.choice([1, 2, -2]))
        if k < .94 or not self.funcs:
            a = r.choice(['table', 'wtable'] if self.inside else list(self.arrays))
            return ('i', a, self.index(a, depth-1))
        f = r.choice(list(self.funcs))
        return ('f', f, [self.fit(self.expr(depth-2), self.width[p]) for p in self.funcs[f][0]])

    def fit(self, e, w):
        """A plain constant must fit its destination."""
        if w < 0 and e[0] == 'n': return ('n', e[1] & 32767)
        return ('n', e[1] & 255) if w == 1 and e[0] == 'n' else e

    def index(self, array, depth):
        size = self.arrays[array][1]
        e = self.expr(depth)
        if self.r.random() < .3 or fold(e) is not None: return ('n', self.r.randrange(size))
        if size == 256: return e
        return ('%', ('cast', e, 2), ('n', size)) if size in (300, 600) or self.r.random() < .1 else ('&', e, ('n', 2**(size.bit_length()-1)-1))

    def block(self, n, depth, loop):
        out = []
        names = self.names[:]
        for _ in range(n):
            r, k = self.r, self.r.random()
            v = r.choice([v for v in self.names if v not in self.fixed])
            if k < .4 or depth == 0:
                out.append(('=', ('v', v), self.fit(self.expr(3), self.width[v])))
            elif k < .5: out.append((r.choice(['++', '--', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>=']), ('v', v), self.expr(2)))
            elif k < .66 and not self.inside:
                a = r.choice([a for a in self.arrays if 'table' not in a])
                kind = r.choice(['=', '=', '++', '-=', '|=', '*='])
                hold, self.funcs = self.funcs, {} if kind != '=' else self.funcs
                place = ('i', a, self.index(a, 2))
                self.funcs = hold
                out.append((kind, place, self.fit(self.expr(3), self.arrays[a][0])))
            elif k < .72:
                self.count += 1
                name = f'n{self.count}'
                self.width[name] = r.choice([1, 2, -2])
                out.append(('new', name, self.fit(self.expr(2), self.width[name])))
                self.names.append(name)
            elif k < .88:
                kind = r.choice(['if', 'else', 'elif'])
                out.append((kind, self.expr(3), self.expr(2), [self.block(r.randrange(1, 3), depth-1, loop) for _ in range(3)]))
            elif k < .93 and loop:
                out.append(('leave', self.expr(2), r.choice(['break', 'continue'])))
            else:
                self.count += 1
                name = f'i{self.count}'
                self.width[name] = r.choice([1, 2, -2])
                kind = r.choice(['for', 'while', 'endless', 'down'])
                self.names.append(name)
                self.fixed.add(name)
                body = self.block(r.randrange(1, 3), depth-1, True)
                out.append((kind, name, r.randrange(0, 5), body))
                self.names.remove(name)
        self.names = names
        good = []
        for s in out:
            if len(s[0]) > 1 and s[0][-1] == '=':
                try:
                    fold((s[0][:-1], s[1], s[2]))
                    self.mixed((s[0][:-1], s[1], s[2]))
                except Invalid: continue
                if s[0] in ('/=', '%='): s = (s[0], s[1], ('|', s[2], ('n', 1)))
            good.append(s)
        return good

    # ---- C text
    LEVEL = {'||': 0, '&&': 1, '|': 2, '^': 3, '&': 4, '==': 5, '!=': 5, '<': 6, '>': 6, '<=': 6, '>=': 6, '<<': 7, '>>': 7,
             '+': 8, '-': 8, '*': 9, '/': 9, '%': 9}

    def c(self, e, level=0):
        op = e[0]
        if op == 'n': return self.r.choice([str(e[1]), f'0x{e[1]:X}'])
        if op == 'v': return e[1]
        if op == 'i': return f'{e[1]}[{self.c(e[2])}]'
        if op == 'f': return f'{e[1]}({", ".join(self.c(a) for a in e[2])})'
        if op in '!~': return op+self.c(e[1], 10)
        if op == 'cast': return f'({TYPES[e[2]]}){self.c(e[1], 10)}'
        l = self.LEVEL[op]
        text = f'{self.c(e[1], l)} {op} {self.c(e[2], l+1)}'       # parentheses only where needed
        return f'({text})' if l < level else text

    def type(self, name): return f'{TYPES[self.width[name]]} {name}'

    def cblock(self, body, pad):
        out = []
        for s in body:
            k = s[0]
            if k in ('++', '--'): out.append(self.c(s[1])+k+';')
            elif k[-1] == '=': out.append(f'{self.c(s[1])} {k} {self.c(s[2])};')
            elif k == 'new': out.append(f'{self.type(s[1])} = {self.c(s[2])};')
            elif k == 'leave': out.append(f'if ({self.c(s[1])}) {{ {s[2]}; }}')
            elif k in ('if', 'else', 'elif'):
                t = f'if ({self.c(s[1])}) {{\n{self.cblock(s[3][0], pad+1)}}}'
                if k == 'elif': t += f' else if ({self.c(s[2])}) {{\n{self.cblock(s[3][1], pad+1)}}}'
                if k != 'if': t += f' else {{\n{self.cblock(s[3][2], pad+1)}}}'
                out.append(t)
            else:
                _, n, limit, body2 = s
                inner, t = self.cblock(body2, pad+1), self.type(n)
                if k == 'for': out.append(f'for ({t} = 0; {n} < {limit}; {n}++) {{\n{inner}}}')
                elif k == 'down': out.append(f'for ({t} = {limit}; {n} != 0; {n} -= 1) {{\n{inner}}}')
                elif k == 'while': out.append(f'{t} = 0;\nwhile ({n} < {limit}) {{\n{n}++;\n{inner}}}')
                else: out.append(f'{t} = 0;\nwhile (1) {{\nif ({n} >= {limit}) {{ break; }}\n{n} += 1;\n{inner}}}')
        return ''.join('    '*pad+x+'\n' for x in '\n'.join(out).split('\n') if x)

    def source(self):
        t = '#include <stdint.h>\n#define ODD (10 * 10)\n'
        for a, (w, n) in self.arrays.items():
            size = 'ODD' if a == 'odd' else n
            values = f' = {{{", ".join(str(signed(v) if w < 0 else v) for v in self.data[a])}}}' if a in self.data else ''
            t += f'{"const " if "table" in a else ""}{TYPES[w]} {a}[{size}]{values};\n'
        for g, v in self.ginit.items(): t += f'{"const " if g == "K" else ""}{self.type(g)}{f" = {signed(v) if self.width[g] < 0 else v}" if v else ""};\n'
        for f, (params, body, result, w) in self.funcs.items():
            t += f'{TYPES[w]} {f}({", ".join(map(self.type, params))}) {{\n{self.cblock(body, 1)}    return {self.c(result)};\n}}\n'
        t += 'void send(uint16_t v) {\n    uart_putc(v >> 8);\n    uart_putc(v);\n}\n'
        t += 'int main(void) {\n    uint8_t a = 1;\n    uint8_t b = 200;\n    uint8_t c = 0;\n    uint16_t x = 1000;\n    uint16_t y = 65535;\n    int16_t z = -1000;\n'+self.cblock(self.body, 1)
        for v in (*self.ginit, *'abcxyz'): t += f'    uart_print_{"int" if self.width[v] < 0 else "uint"}({v});\n    uart_putc(32);\n'
        for a, (w, n) in self.arrays.items():
            if 'table' not in a: t += f'    for (uint16_t i = 0; i < {n}; i++) {{ {"send" if w != 1 else "uart_putc"}({a}[i]); }}\n'
        return t+'    return 0;\n}\n'

    # ---- reference
    def kind(self, e):
        """'s' or 'u' if the number is known to be signed or unsigned, otherwise ''."""
        v = fold(e)
        if v is not None: return 'u' if v > 32767 else ''
        if self.wide(e) == 1: return ''
        op = e[0]
        if op in 'vif' or op == 'cast':
            t = self.width[e[1]] if op == 'v' else self.arrays[e[1]][0] if op == 'i' else self.funcs[e[1]][3] if op == 'f' else e[2]
            return 's' if t < 0 else 'u'
        both = self.kind(e[1])+('' if op in ('~', '<<', '>>') else self.kind(e[2]))
        return 'u' if 'u' in both else 's' if both else ''

    def mixed(self, e):
        if e[0] in ('/', '%', '<', '>', '<=', '>=') and {self.kind(e[1]), self.kind(e[2])} == {'s', 'u'}: raise Invalid

    def wide(self, e):
        """Bytes this expression needs by itself."""
        v = fold(e)
        if v is not None: return 1 if abs(v) < 256 else 2
        op = e[0]
        if op == 'v': return abs(self.width[e[1]])
        if op == 'i': return abs(self.arrays[e[1]][0])
        if op == 'f': return abs(self.funcs[e[1]][3])
        if op == 'cast': return abs(e[2])
        if op in ('~', '<<', '>>'): return self.wide(e[1])
        if op == '!' or op in COMPARE or op in ('&&', '||'): return 1
        return max(self.wide(e[1]), self.wide(e[2]))

    def true(self, e, env): return self.val(e, env, 1) != 0

    def to(self, e, env, t):
        """Value stored in type t."""
        return self.val(e, env, abs(t), t < 0) & 256**abs(t)-1

    def val(self, e, env, want, sign=False):
        """Value of e calculated in the wider of its own width and want bytes.
        sign tells how to treat numbers that could be either."""
        self.steps += 1
        if self.steps > 40000: raise Stop
        w = max(want, self.wide(e))
        mask = 256**w-1
        v = fold(e)
        if v is not None: return v & mask
        op = e[0]
        sign = (self.kind(e) or ('s' if sign else '')) == 's'
        if op == 'v': return env[e[1]] if e[1] in env else self.g[e[1]]
        if op == 'i': return self.mem[e[1]][self.at(e, env)]
        if op == '!': return int(not self.true(e[1], env))
        if op == '~': return ~self.val(e[1], env, w, sign) & mask
        if op == 'cast': return self.to(e[1], env, e[2])
        if op == 'f':
            params, body, result, size = self.funcs[e[1]]
            inner = {p: self.to(a, env, self.width[p]) for p, a in zip(params, e[2])}
            self.exec(body, inner)
            return self.to(result, inner, size)
        if op == '&&': return int(self.true(e[1], env) and self.true(e[2], env))
        if op == '||': return int(self.true(e[1], env) or self.true(e[2], env))
        if op in COMPARE:
            w = max(self.wide(e[1]), self.wide(e[2]))
            sign = 's' in (self.kind(e[1]), self.kind(e[2]))
            x, y = self.val(e[1], env, w, sign), self.val(e[2], env, w, sign)
            if sign: x, y = signed(x), signed(y)
            return int({'==': x == y, '!=': x != y, '<': x < y, '>': x > y, '<=': x <= y, '>=': x >= y}[op])
        x = self.val(e[1], env, w, sign)
        sign = sign and w == 2
        if op in ('<<', '>>'):
            n = self.val(e[2], env, 1) if fold(e[2]) is None else fold(e[2])
            if fold(e[2]) is None: n &= 255
            return x << n & mask if op == '<<' else (signed(x) if sign else x) >> n & mask
        y = self.val(e[2], env, w, sign)
        if op in '/%':
            if y == 0: raise Stop
            if sign: x, y = signed(x), signed(y)
            return (quotient(x, y) if op == '/' else x-y*quotient(x, y)) & mask
        return {'+': lambda: x+y, '-': lambda: x-y, '*': lambda: x*y, '&': lambda: x & y, '|': lambda: x | y, '^': lambda: x ^ y}[op]() & mask

    def at(self, e, env):
        big = self.arrays[e[1]][1] > 256
        return self.val(e[2], env, 1+big) & (65535 if big else 255)

    def put(self, place, value, env):
        name = place[1]
        if place[0] == 'i': self.mem[name][self.at(place, env)] = value & 256**abs(self.arrays[name][0])-1
        else: (env if name in env else self.g)[name] = value & 256**abs(self.width[name])-1

    def exec(self, body, env):
        for s in body:
            k = s[0]
            if k in ('++', '--') or k[-1] == '=':
                e = s[2] if k == '=' else (k[0], s[1], ('n', 1)) if k in ('++', '--') else (k[:-1], s[1], s[2])
                self.put(s[1], self.to(e, env, self.width[s[1][1]] if s[1][0] == 'v' else self.arrays[s[1][1]][0]), env)
            elif k == 'new': env[s[1]] = self.to(s[2], env, self.width[s[1]])
            elif k == 'leave':
                if self.true(s[1], env): raise Break if s[2] == 'break' else Continue
            elif k in ('if', 'else', 'elif'):
                if self.true(s[1], env): self.exec(s[3][0], env)
                elif k == 'elif' and self.true(s[2], env): self.exec(s[3][1], env)
                elif k != 'if': self.exec(s[3][2], env)
            else:
                _, n, limit, inner = s
                order = range(limit, 0, -1) if k == 'down' else range(limit) if k == 'for' else range(1, limit+1)
                for v in order:
                    env[n] = v
                    try: self.exec(inner, env)
                    except Continue: pass
                    except Break: break

    def expected(self):
        self.steps = 0
        self.g = dict(self.ginit)
        self.mem = {a: list(self.data.get(a, [0]*n)) for a, (w, n) in self.arrays.items()}
        env = dict(a=1, b=200, c=0, x=1000, y=65535, z=64536)
        self.exec(self.body, env)
        out = b''.join(b'%d ' % (signed if self.width[v] < 0 else int)(env[v] if v in env else self.g[v]) for v in (*self.ginit, *'abcxyz'))
        for a, (w, n) in self.arrays.items():
            if 'table' not in a: out += b''.join(v.to_bytes(abs(w), 'big') for v in self.mem[a])
        return out


if __name__ == '__main__':
    seconds, seed = float(sys.argv[1]) if len(sys.argv) > 1 else 30, int(sys.argv[2]) if len(sys.argv) > 2 else 1
    end = time.monotonic()+seconds
    good = large = 0
    with TemporaryDirectory() as folder:
        src = Path(folder)/'fuzz.c'
        while time.monotonic() < end:
            seed += 1000
            p = Program(random.Random(seed))
            try: want = p.expected()
            except Stop: continue
            src.write_text(p.source())
            try: compile_ram(src, Path(folder))
            except (RuntimeError, ValueError) as error:
                if 'too large' in str(error) or 'space exhausted' in str(error):
                    large += 1
                    continue
                print(src.read_text())
                raise SystemExit(f'seed {seed}: {str(error)[:1500]}')
            got, _ = run_sim(Path(folder)/'fuzz.bin')
            if got != want:
                print(src.read_text())
                raise SystemExit(f'seed {seed}: first difference at output {next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))}\n got {got[:90]}\nwant {want[:90]}')
            good += 1
    print(f'{good} random programs correct, {large} too large')
