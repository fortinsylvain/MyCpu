"""Build RamChess.bin from chess.s.

chess.s uses MyCPU mnemonics plus expressions, reserved variables and small
macros. This script expands it to opCodeAssembler/examples/RamChess.asm, which
the normal MyCPU assembler turns into the binary. The script also assembles the
image itself and requires both results to be identical.
"""
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXAMPLES = ROOT / 'opCodeAssembler/examples'
ASSEMBLER = ROOT / 'opCodeAssembler/bin/Release/Assembler.exe'

NONE = dict(INCA=3, INCX=5, RTS=7, NOP=9, SRLA=0xD, SLLA=0xE, RRCA=0x10, RCF=0x11, SCF=0x12,
            DECXL=0x13, NOTA=0x19, CLRX=0x1E, DECA=0x20, PSHA=0x24, POPA=0x25, CLRA=0x26)
IMM = dict(ORA=0x17, XORA=0x18, TEQA=0x21, CMPA=0x2D, ADCA=0x2E, ADDA=0x2F, LDA=0x30, ANDA=0x33)
ABS = dict(JSR=6, RRC=0x14, SRL=0x15, STX=0x16, CMPA=0x1F, TEQA=0x22, ADCA=0x28, ADDA=0x29,
           LDA=0x2A, JNE=0x2B, JEQ=0x2C, STA=0x31, JMP=0x32, LDX=0x34)
REL = dict(JRNC=0xF, JRUGE=0x23)
SHORT = dict(LDA=0x37, STA=0x38, LDX=0x1B)     # one-byte address, used for VARS in page 0
LIMIT = 0x1800-0x400                            # move stacks start there

# Piece values and square bonuses in units of 5 centipawns, rank 8 first.
BASE = dict(P=20, N=64, B=66, R=100, Q=180, K=40, E=40)
PST = dict(
 P='''0 0 0 0 0 0 0 0  12 12 12 12 12 12 12 12  4 4 5 6 6 5 4 4  2 2 3 5 5 3 2 2
      0 0 1 4 4 1 0 0  1 -1 -1 0 0 -1 -1 1  1 2 2 -4 -4 2 2 1  0 0 0 0 0 0 0 0''',
 N='''-10 -8 -6 -6 -6 -6 -8 -10  -8 -4 0 0 0 0 -4 -8  -6 0 2 3 3 2 0 -6  -6 1 3 4 4 3 1 -6
      -6 0 3 4 4 3 0 -6  -6 1 2 3 3 2 1 -6  -8 -4 0 1 1 0 -4 -8  -10 -8 -6 -6 -6 -6 -8 -10''',
 B='''-4 -2 -2 -2 -2 -2 -2 -4  -2 0 0 0 0 0 0 -2  -2 0 1 2 2 1 0 -2  -2 1 1 2 2 1 1 -2
      -2 0 2 2 2 2 0 -2  -2 2 2 2 2 2 2 -2  -2 1 0 0 0 0 1 -2  -4 -2 -2 -2 -2 -2 -2 -4''',
 R='''0 0 0 0 0 0 0 0  1 2 2 2 2 2 2 1  -1 0 0 0 0 0 0 -1  -1 0 0 0 0 0 0 -1
      -1 0 0 0 0 0 0 -1  -1 0 0 0 0 0 0 -1  -1 0 0 0 0 0 0 -1  0 0 0 1 1 0 0 0''',
 Q='''-4 -2 -2 -1 -1 -2 -2 -4  -2 0 0 0 0 0 0 -2  -2 0 1 1 1 1 0 -2  -1 0 1 1 1 1 0 -1
      0 0 1 1 1 1 0 -1  -2 1 1 1 1 1 0 -2  -2 0 1 0 0 0 0 -2  -4 -2 -2 -1 -1 -2 -2 -4''',
 K='''-6 -8 -8 -10 -10 -8 -8 -6  -6 -8 -8 -10 -10 -8 -8 -6  -6 -8 -8 -10 -10 -8 -8 -6
      -6 -8 -8 -10 -10 -8 -8 -6  -4 -6 -6 -8 -8 -6 -6 -4  -2 -4 -4 -4 -4 -4 -4 -2
      4 4 0 0 0 0 4 4  4 6 2 0 0 2 6 4''',
 E='''-10 -8 -6 -4 -4 -6 -8 -10  -6 -4 -2 0 0 -2 -4 -6  -6 -2 4 6 6 4 -2 -6
      -6 -2 6 8 8 6 -2 -6  -6 -2 6 8 8 6 -2 -6  -6 -2 4 6 6 4 -2 -6
      -6 -6 0 0 0 0 -6 -6  -10 -6 -6 -6 -6 -6 -6 -10''')
# Square = rank*16 + file. Two tables share each 128 bytes: files use bits 0-2,
# bit 3 and bit 7 choose the table.
SLOT = dict(P=(0, 0x00), N=(0, 0x08), B=(0, 0x80), R=(0, 0x88), Q=(1, 0x00), K=(1, 0x08), E=(1, 0x80))


def value_pages():
    pages = [bytearray(256), bytearray(256)]
    for piece, (page, slot) in SLOT.items():
        rows = [int(v) for v in PST[piece].split()]
        assert len(rows) == 64, piece
        for rank in range(8):
            for file in range(8):
                pages[page][slot | rank*16 | file] = BASE[piece] + rows[(7-rank)*8+file]
    order = ' PNBRQK '
    for t, p in enumerate(order):
        if p != ' ':
            pages[1][0x88 + t] = SLOT[p][1]          # table selector
            pages[1][0x98 + t] = SLOT[p][0]          # table page, builder adds base
            pages[1][0xA8 + t] = dict(N=3, B=3, R=5, Q=9).get(p, 0)  # game phase weight
    return pages


class Source:
    def __init__(self, text):
        self.sym = {}
        self.page0 = set()
        self.lines = []          # (label, mnemonic, operand, comment)
        self.macros = {}
        self.count = 0
        self.var = 0
        self.expand(text.splitlines())

    def expand(self, rows, names=None, tag=''):
        it = iter(rows)
        for raw in it:
            code, _, note = raw.partition(';')
            for k, v in (names or {}).items():
                code = re.sub(rf'\b{re.escape(k)}\b', v, code)
            if tag:
                code = code.replace('?', tag)
            if not code.strip():
                if note and not tag:
                    self.lines.append((None, None, None, ';'+note))
                continue
            if code[0] not in ' \t' and code.split()[0] not in ('VARS', 'MACRO'):
                label, _, rest = code.strip().partition(' ')
                rest = rest.strip()
                if rest.startswith('EQU'):
                    self.sym[label] = self.value(rest[3:])
                    self.lines.append((label, 'EQU', self.sym[label], note))
                    continue
                if rest.startswith('RES'):
                    self.sym[label] = self.var
                    if self.var < 0x100: self.page0.add(label)
                    self.lines.append((label, 'EQU', self.var, note))
                    self.var += self.value(rest[3:])
                    continue
                self.lines.append((label, None, None, note))
                if not rest:
                    continue
                code = rest
            op, _, arg = code.strip().partition(' ')
            arg = arg.strip()
            if op == 'VARS':
                self.var = self.value(arg)
            elif op == 'MACRO':
                name, *params = arg.split()
                body = []
                for line in it:
                    if line.strip() == 'ENDM':
                        break
                    body.append(line)
                self.macros[name] = (params, body)
            elif op in self.macros:
                params, body = self.macros[op]
                args = arg.split()
                assert len(args) == len(params), code
                self.count += 1
                self.expand(body, dict(zip(params, args)), f'_{self.count}')
            elif op in ('SAVE', 'LOAD'):      # copy N consecutive bytes to/from (X)+
                start, n = arg.split()
                for i in range(self.value(n)):
                    a = f'{start}+{i}' if i else start
                    for l in ([('LDA', a), ('STA', '(X)')] if op == 'SAVE' else [('LDA', '(X)'), ('STA', a)]):
                        self.lines.append((None, *l, ''))
                    self.lines.append((None, 'INCX', '', ''))
            else:
                self.lines.append((None, op, arg, note))

    def value(self, expr, strict=True):
        expr = expr.strip()
        part = None
        if expr[0] in '<>':
            part, expr = expr[0], expr[1:]
        expr = re.sub(r"'(.)'", lambda m: str(ord(m[1])), expr)
        def name(m):
            if m[0] in self.sym:
                return str(self.sym[m[0]])
            if strict:
                raise KeyError(m[0])
            return '0'
        v = eval(re.sub(r'\b[A-Za-z_][\w]*\b', name, expr), {'__builtins__': {}})
        return v & 255 if part == '<' else v >> 8 if part == '>' else v

    def short(self, op, arg):
        name = re.match(r'[A-Za-z_]\w*', arg)
        return op in SHORT and name and name[0] in self.page0

    def size(self, op, arg):
        if self.short(op, arg): return 2
        if op in NONE: return 1
        if op == 'DB': return len(arg.split(','))
        if op == 'TEXT': return len(arg)-1
        if op == 'PAGES': return 512
        if arg == '(X)': return 1
        if op in REL or (arg.startswith('#') and op not in ('LDX', 'TEQX')): return 2
        return 3

    def assemble(self):
        pc = 0
        for label, op, arg, _ in self.lines:
            if op == 'EQU': continue
            if label:
                assert label not in self.sym, 'Duplicate '+label
                self.sym[label] = pc
            if op == 'ORG': pc = self.value(arg)
            elif op: pc += self.size(op, arg)
        # An operand patched in place must keep its two-byte address.
        patched = {m[1] for _, op, arg, _ in self.lines if op in ('STA', 'STX') and (m := re.fullmatch(r'(\w+)\+[12]', arg or ''))}
        last = None
        for label, op, arg, _ in self.lines:
            last = label or last
            if op and op != 'EQU':
                assert not (last in patched and last not in self.page0 and self.short(op, arg)), last
                last = None
        image, out = bytearray(), []
        pc = 0
        def emit(text, *data, note=''):
            nonlocal pc
            for b in data:
                assert 0 <= b < 256, (text, data)
                image.append(b)
            pc += len(data)
            out.append(f'          {text:<22}' + (f';{note}' if note.strip() else ''))
            out[-1] = out[-1].rstrip()
        for label, op, arg, note in self.lines:
            if op == 'EQU':
                out.append(f'{label:<10}EQU 0x{arg:04X}' + (f'  ;{note}' if note.strip() else ''))
                continue
            if label: out.append(label)
            if op is None:
                if note and not label: out.append(note.rstrip())
                elif note.strip(): out.append('; '+note.strip())
                continue
            try:
                if op == 'ORG':
                    new = self.value(arg)
                    if image:
                        assert new >= pc, f'ORG {new:04X} below {pc:04X}'
                        image.extend(bytes(new-pc))
                    pc = new
                    out.append(f'          ORG/0x{pc:04X}')
                elif op == 'DB':
                    for a in arg.split(','):
                        v = self.value(a) & 255
                        emit(f'DB 0x{v:02X}', v, note=note)
                        note = ''
                elif op == 'TEXT':
                    emit(f'.ASCII {arg}', *arg[1:-1].encode(), 0)
                elif op == 'PAGES':
                    first, second = value_pages()
                    for t in range(1, 7): second[0x98+t] += pc >> 8
                    for v in first+second: emit(f'DB 0x{v:02X}', v)
                elif op in NONE: emit(op, NONE[op], note=note)
                elif arg == '(X)': emit(f'{op} (X)', dict(LDA=0xA, STA=0xB)[op], note=note)
                elif op in ('LDX', 'TEQX') and arg.startswith('#'):
                    v = self.value(arg[1:])
                    emit(f'{op} #0x{v:04X}', dict(LDX=4, TEQX=0x1A)[op], v >> 8, v & 255, note=note)
                elif arg.startswith('#'):
                    v = self.value(arg[1:]) & 255
                    emit(f'{op} #0x{v:02X}', IMM[op], v, note=note)
                elif op in REL:
                    d = self.value(arg)-pc-2
                    assert -128 <= d < 128, f'Branch to {arg} out of range ({d})'
                    emit(f'{op} {arg}', REL[op], d & 255, note=note)
                else:
                    v = self.value(arg)
                    text = arg if re.fullmatch(r'[A-Za-z_]\w*', arg) else f'0x{v:04X}'
                    if self.short(op, arg): emit(f'{op} s.{text if text == arg else f"0x{v:02X}"}', SHORT[op], v, note=note)
                    else: emit(f'{op} {text}', ABS[op], v >> 8, v & 255, note=note)
            except (AssertionError, KeyError, IndexError) as error:
                raise SystemExit(f'chess.s: {op} {arg}: {error!r}')
        return bytes(image), '\n'.join(out)+'\n'


def build(verbose=True):
    source = Source((HERE/'chess.s').read_text())
    image, text = source.assemble()
    if len(image) > LIMIT:
        raise SystemExit(f'{len(image)} bytes, limit is {LIMIT}')
    (EXAMPLES/'RamChess.asm').write_text(text)
    log = subprocess.run([ASSEMBLER, EXAMPLES/'RamChess.asm', '--ram', '--no-pause', '--output', EXAMPLES],
                         capture_output=True, text=True, errors='replace').stdout
    if any(f'Number of errors in Pass {p} = 0' not in log for p in (1, 2)):
        raise SystemExit(log[-3000:])
    official = (EXAMPLES/'RamChess.bin').read_bytes()
    if official != image:
        bad = next((i for i, p in enumerate(zip(official, image)) if p[0] != p[1]), min(len(official), len(image)))
        raise SystemExit(f'Assemblers disagree at ${0x400+bad:04X} ({len(official)}/{len(image)} bytes)')
    if verbose:
        print(f'RamChess.bin {len(image)} of {LIMIT} bytes')
    return source


if __name__ == '__main__':
    build()


