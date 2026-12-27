"""Position bookkeeping and serial protocol for MyCPU Chess.

MyCPU decides which moves are legal and which move to play. This side only
mirrors the board so that it can be drawn, undone and checked for draws.
"""
from pathlib import Path
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[2]
IMAGE = ROOT / 'opCodeAssembler/examples/RamChess.bin'
SIM = ROOT / 'tools/mycpu_sim/bin/Release/net9.0'
START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
TYPES = ' PNBRQK'
NO_EP = 0x88


def sq88(sq): return (sq >> 3)*16 + (sq & 7)
def sq64(sq): return (sq >> 4)*8 + (sq & 7)
def name(sq): return 'abcdefgh'[sq & 7] + str((sq >> 3) + 1)


class Position:
    """Squares are 0..63 from a1 to h8."""
    def __init__(self, fen=START):
        board, side, castle, ep, *rest = fen.split()
        self.squares = [None]*64
        for r, row in enumerate(board.split('/')):
            f = 0
            for c in row:
                if c.isdigit(): f += int(c)
                else:
                    self.squares[(7-r)*8+f] = c
                    f += 1
        self.white = side == 'w'
        self.castle = castle.replace('-', '')
        self.ep = None if ep == '-' else 'abcdefgh'.index(ep[0]) + 8*(int(ep[1])-1)
        self.clock = int(rest[0]) if rest else 0

    def copy(self):
        p = object.__new__(Position)
        p.__dict__.update(self.__dict__)
        p.squares = self.squares[:]
        return p

    def play(self, a, b, promo='Q'):
        """Return the position after a legal move."""
        p = self.copy()
        s = p.squares
        piece, taken = s[a], s[b]
        s[a], s[b], p.ep = None, piece, None
        if piece in 'Pp':
            if b == self.ep: s[b-8 if self.white else b+8], taken = None, 'p'
            if abs(b-a) == 16: p.ep = (a+b)//2
            if b >> 3 in (0, 7): s[b] = promo.upper() if self.white else promo.lower()
        if piece in 'Kk' and abs(b-a) == 2:
            rook, to = (b+1, b-1) if b > a else (b-2, b+1)
            s[to], s[rook] = s[rook], None
        gone = {4: 'KQ', 0: 'Q', 7: 'K', 60: 'kq', 56: 'q', 63: 'k'}
        for sq in (a, b):
            for c in gone.get(sq, ''): p.castle = p.castle.replace(c, '')
        p.clock = 0 if taken or piece in 'Pp' else self.clock+1
        p.white = not self.white
        return p

    def key(self):
        # An en passant square only matters when a pawn can use it.
        ep = None
        if self.ep is not None:
            pawn, back = ('P', -8) if self.white else ('p', 8)
            for d in (-1, 1):
                f = (self.ep & 7)+d
                if 0 <= f < 8 and self.squares[self.ep+back+d] == pawn: ep = self.ep
        return tuple(self.squares), self.white, ''.join(sorted(self.castle)), ep

    def dead(self):
        """Only kings, or kings and one minor piece."""
        left = [c.upper() for c in self.squares if c and c.upper() != 'K']
        return not left or left in (['N'], ['B'])

    def encode(self):
        out = bytearray()
        rooks = {'K': 7, 'Q': 0, 'k': 63, 'q': 56}
        free = {rooks[c] for c in self.castle}
        free |= {4 if c.isupper() else 60 for c in self.castle}
        for sq, c in enumerate(self.squares):
            out.append(0 if c is None else (0x10 if c.isupper() else 0x20) | TYPES.index(c.upper()) | (8 if sq in free else 0))
        return bytes(out), bytes([0x10 if self.white else 0x20, NO_EP if self.ep is None else sq88(self.ep)])


class Simulator:
    """Runs the same image in tools/mycpu_sim. Looks like a serial port."""
    def __init__(self, image=IMAGE, live=0):
        mode = ['live', image, SIM/'cycles.txt', str(live)] if live else ['run', image, SIM/'cycles.txt']
        self.p = subprocess.Popen([SIM/'MyCpuSim.exe', *mode], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.clocks = 0
        self.stack = ''
        self.problem = ''
        self.idle = threading.Condition()
        self.marks = 0
        self.buffer = bytearray()
        self.ended = False
        self.data = threading.Condition()
        threading.Thread(target=self.watch, daemon=True).start()
        threading.Thread(target=self.receive, daemon=True).start()

    def receive(self):
        while chunk := self.p.stdout.read1(4096):
            with self.data:
                self.buffer += chunk
                self.data.notify_all()
        with self.data:
            self.ended = True
            self.data.notify_all()

    @property
    def in_waiting(self): return len(self.buffer)

    def watch(self):
        for line in self.p.stderr:
            w = line.decode(errors='replace').split()
            with self.idle:
                if w and w[0] in ('idle', 'exit'):
                    self.clocks, self.stack = int(w[2]), w[3]
                    self.marks += 1
                else: self.problem += line.decode(errors='replace')
                self.idle.notify_all()

    def write(self, data):
        self.p.stdin.write(data)
        self.p.stdin.flush()

    def read(self, n):
        with self.data:
            self.data.wait_for(lambda: len(self.buffer) >= n or self.ended)
            if len(self.buffer) < n: raise IOError('Simulator stopped. '+self.problem)
            data = bytes(self.buffer[:n])
            del self.buffer[:n]
            return data

    def close(self):
        self.p.stdin.close()
        self.p.wait(5)


def open_board(name='COM4'):
    import serial
    sys.path.insert(0, str(ROOT/'tools'))
    from upload import upload
    port = serial.Serial(None, 19200, timeout=4, write_timeout=3)
    port.port = name
    port.dtr = port.rts = False
    port.open()
    try:
        port.reset_input_buffer()
        upload(port, IMAGE.read_bytes())
    except Exception:
        port.close()
        raise
    return port


class Engine:
    def __init__(self, port):
        self.port = port
        self.expect(b'C')

    def get(self, n=1):
        data = self.port.read(n)
        if len(data) != n:
            raise IOError('MyCPU did not answer. Reset the board and reopen Chess.')
        return data

    def expect(self, value):
        reply = self.get()
        if reply != value:
            raise IOError(f'Unexpected reply {reply!r}, wanted {value!r}')

    def setup(self, position):
        squares, tail = position.encode()
        self.port.write(b'P')
        for i in range(0, 64, 8):
            self.expect(b'.')
            self.port.write(squares[i:i+8])
        self.port.write(tail)
        self.expect(b'.')

    def legal(self):
        """Return ({(from, to)}, in_check)."""
        self.port.write(b'L')
        moves = []
        while (a := self.get()[0]) != 0xFF:
            moves.append((sq64(a), sq64(self.get()[0])))
        if len(set(moves)) != len(moves): raise IOError('Repeated move in list')
        return set(moves), self.get() != b'\0'

    def move(self, a, b, promo='Q'):
        self.port.write(bytes([ord('M'), sq88(a), sq88(b), TYPES.index(promo.upper())]))
        return self.get() == b'Y'

    def start(self, depth, seed=0, avoid=None):
        a, b = (sq88(avoid[0]), sq88(avoid[1])) if avoid else (0xFF, 0xFF)
        self.port.write(bytes([ord('G'), depth, seed & 255, a, b]))

    def message(self):
        """Next progress or result record from a running search."""
        kind = self.get()
        if kind == b'i':
            d, a, b, hi, lo = self.get(5)
            return dict(kind='info', depth=d, move=(sq64(a), sq64(b)), score=(hi*256+lo-0x8000)*5)
        if kind == b'b':
            a, b, hi, lo, *n = self.get(7)
            return dict(kind='best', move=None if a == 0xFF else (sq64(a), sq64(b)), score=(hi*256+lo-0x8000)*5,
                        nodes=int.from_bytes(bytes(n), 'big'))
        raise IOError(f'Unexpected search record {kind!r}')

    def think(self, depth, seed=0, avoid=None):
        self.start(depth, seed, avoid)
        while (m := self.message())['kind'] != 'best': pass
        return m

    def stop(self): self.port.write(b'S')

    def quit(self):
        self.port.write(b'Q')
        self.expect(b'\x04')
