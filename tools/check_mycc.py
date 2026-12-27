"""Build regression checks. Programs run in tools/mycpu_sim.
--hardware also runs them on the board and replaces its current RAM program."""
from pathlib import Path
from math import comb
from tempfile import TemporaryDirectory
import argparse
import re
import time
import subprocess
import sys
import random
from mycc import build_tools, compile_ram, command, COMPILER, ROOT
from check_mycc_random import run_sim, SIM

# Side effects, short circuits, loop exits, array edges and zeroed memory.
FEATURES = r'''
#include <stdint.h>
#define COUNT 5          // used as a size and a limit
#define LAST (COUNT - 1)
const uint8_t primes[] = {2, 3, 5, 7, 11};
uint8_t list[COUNT] = {9, 'A', 0x10};   /* the rest is zero */
uint8_t page[256];
uint8_t calls;
uint8_t start = 250;
uint8_t yes(uint8_t x) { calls++; return x; }
void show(uint8_t x) { uart_print_uint(x); uart_putc(' '); }
uint8_t find(uint8_t want) {
    for (uint8_t i = 0; i < COUNT; i++) { if (primes[i] == want) { return i; } }
    return 255;
}
int main(void) {
    show(page[0]); show(page[255]); show(calls); show(start);
    if (yes(0) && yes(1)) { show(99); }
    if (yes(1) || yes(1)) { show(calls); }
    show(find(11)); show(find(4));
    for (uint8_t i = 0; i < COUNT; i++) { show(list[i]); }
    list[LAST]--; list[1] += primes[2]; show(list[4]); show(list[1]);
    uint8_t n = 0;
    while (1) { page[n] = 0 - n; n++; if (n == 0) { break; } }
    show(page[1]); show(page[255]); show(page[page[200]]);
    for (uint8_t i = 10; i > 0; i--) {
        if (i == 8) { continue; }
        for (uint8_t j = 0; ; j++) { if (j >= i) { break; } n++; }
        if (i <= 5) { break; }
    }
    show(n);
    if (n < 10) { show(1); } else if (n >= 32 && !(n == 40)) { show(2); } else { show(3); }
    show(-1); show(!n); show(3 > 2 == 1); show(1 + 1 == 2 & 7);
    if (!uart_ready()) { uart_print("quiet"); }
    return 0;
}'''
# n = 10 + 9 + 7 + 6 + 5 = 37
# Every operator on number pairs sent by the PC.
ARITHMETIC = r'''
uint16_t get(void) { uint16_t v = (uint16_t)uart_getc() << 8; return v | uart_getc(); }
void send(uint16_t v) { uart_putc(v >> 8); uart_putc(v); }
int main(void) {
    while (uart_getc()) {
        uint16_t a = get();
        uint16_t b = get();
        uint8_t n = b & 15;
        uint8_t c = a;
        uint8_t d = b;
        send(a + b); send(a - b); send(a * b);
        if (b) { send(a / b); send(a % b); }
        send(a << n); send(a >> n); send((a < b) + (a <= b) * 2 + (a == b) * 4);
        send((uint16_t)c * d); uart_putc(c * d);
        if (d) { uart_putc(c / d); uart_putc(c % d); }
        uart_putc(c << (d & 7)); uart_putc(c >> (d & 7));
    }
    return 0;
}'''


# Arrays from 0x0C00 to 0x6FFF. Steps of 61 reach every page.
MEMORY = r'''
uint16_t words[9000];
uint8_t bytes[2300];
uint8_t low[5000];
uint16_t bad;
int main(void) {
    for (uint16_t i = 0; i < 9000; i += 61) { if (words[i]) { bad++; } words[i] = i * 7 + 1; }
    for (uint16_t i = 0; i < 2300; i += 61) { if (bytes[i]) { bad++; } bytes[i] = i ^ (i >> 4); }
    for (uint16_t i = 0; i < 5000; i += 61) { if (low[i]) { bad++; } low[i] = i + 3; }
    words[8999] = 0xA55A; bytes[2299] = 77; low[4999] = 88;
    uint16_t sum = 0;
    for (uint16_t i = 0; i < 9000; i += 61) { if (words[i] != i * 7 + 1) { bad++; } sum += words[i]; }
    for (uint16_t i = 0; i < 2300; i += 61) { sum += bytes[i]; }
    for (uint16_t i = 0; i < 5000; i += 61) { sum += low[i]; }
    uart_print_uint(bad); uart_putc(' '); uart_print_uint(sum); uart_putc(' ');
    uart_print_uint(words[8999]); uart_putc(' '); uart_print_uint(bytes[2299]); uart_putc(' '); uart_print_uint(low[4999]);
    return 0;
}'''


SIGNED = r'''
int16_t get(void) { uint16_t v = (uint16_t)uart_getc() << 8; return v | uart_getc(); }
void send(int16_t v) { uart_putc(v >> 8); uart_putc(v); }
int main(void) {
    while (uart_getc()) {
        int16_t a = get();
        int16_t b = get();
        uint8_t n = b & 15;
        uint8_t c = a;
        uint8_t d = b;
        if (b) { send(a / b); send(a % b); }
        send(a >> n); send(a >> 3); send(a >> 11); send(a / 16); send(a / -7); send(a % 8);
        send((a < b) + (a <= b) * 2 + (a < 0) * 4 + (a >= -5) * 8 + (a > 100) * 16 + (0 < b) * 32);
        send((c - d) / 2);
        uart_print_int(a);
    }
    return 0;
}'''


def signed_arithmetic(pairs):
    data, want = b'', b''
    signed = lambda v: (v+32768 & 65535)-32768
    divide = lambda x, y: abs(x)//abs(y)*(1 if (x < 0) == (y < 0) else -1)
    for a, b in pairs:
        data += bytes([1, a >> 8, a & 255, b >> 8, b & 255])
        d = (a & 255)-(b & 255)
        a, b = signed(a), signed(b)
        words = [divide(a, b), a-b*divide(a, b)] if b else []
        words += [a >> (b & 15), a >> 3, a >> 11, divide(a, 16), divide(a, -7), a-8*divide(a, 8)]
        words += [(a < b)+(a <= b)*2+(a < 0)*4+(a >= -5)*8+(a > 100)*16+(0 < b)*32, divide(d, 2)]
        want += b''.join((w & 65535).to_bytes(2, 'big') for w in words)+str(a).encode()
    return data+b'\0', want


def arithmetic(pairs):
    data, want = b'', b''
    for a, b in pairs:
        n, c, d = b & 15, a & 255, b & 255
        data += bytes([1, a >> 8, c, b >> 8, d])
        words = [a+b, a-b, a*b]+([a//b, a % b] if b else [])+[a << n, a >> n, (a < b)+(a <= b)*2+(a == b)*4, c*d]
        want += b''.join((w & 65535).to_bytes(2, 'big') for w in words)
        want += bytes(v & 255 for v in [c*d]+([c//d, c % d] if d else [])+[c << (d & 7), c >> (d & 7)])
    return data+b'\0', want


EDGES = [0, 1, 2, 3, 7, 9, 10, 15, 16, 99, 127, 128, 129, 254, 255, 256, 257, 511, 512, 1000, 4095, 4096, 10000,
         32767, 32768, 32769, 65279, 65280, 65534, 65535]
FEATURES_OUT = b'0 0 0 250 2 4 255 9 65 16 0 0 255 70 255 1 200 37 2 255 0 1 1 quiet'


def build_simulator():
    if not (SIM/'cycles.txt').exists():
        command('dotnet','build',ROOT/'tools/mycpu_sim','-c','Release')
        command(SIM/'MyCpuSim.exe','verify',ROOT/'uCodeAssembler/urom.lst')


def random_programs():
    # Independent processes with different seeds.
    script=ROOT/'tools/check_mycc_random.py'
    jobs=[subprocess.Popen([sys.executable,script,'20',str(seed)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) for seed in (1,2,3,4)]
    failed=''
    for job in jobs:
        out=job.communicate(timeout=90)[0]
        if job.returncode: failed+=out
        else: print(out.strip())
    if failed: raise AssertionError(failed)


def tests(hardware):
    with TemporaryDirectory() as folder:
        work=Path(folder)
        src=work/'check.c'
        for invalid in ('uint8_t x; return x;', 'return missing;', 'return 256;',
                        'uint32_t x;', 'uart_print(1);', 'wrong();',
                        'uint8_t n; if (1) { n=3; } return n;',
                        'if (1) { uint8_t n=3; } return n;',
                        'uint8_t x; uint8_t x;', 'return 1 ? 2 : 3;'):
            src.write_text('int main(void) { '+invalid+' }')
            try:
                compile_ram(src,work)
            except RuntimeError:
                continue
            raise AssertionError(invalid)
        # Reject unsafe calls before the assembler or hardware sees them.
        for invalid, message in [
            ('void f(void) {} int main(){ return f(); }', 'has no value'),
            ('uint8_t f(uint8_t a){return a;} int main(){f();}', 'argument count'),
            ('void f(){f();} int main(){}', 'Recursive'),
            ('void f(){g();} void g(){f();} int main(){}', 'Recursive'),
            ('uint8_t f(uint8_t x){if(x){return x;}} int main(){}', 'Missing return'),
            ('void f(){return 1;} int main(){}', 'Invalid return'),
            ('uint8_t f(){return;} int main(){}', 'Invalid return'),
            ('void f(){} void f(){} int main(){}', 'Duplicate'),
            ('void f(uint8_t x,uint8_t x){} int main(){}', 'Duplicate'),
            ('void f(){uint8_t x=1;} int main(){return x;}', 'Undeclared'),
            ('void uart_putc(){} int main(){}', 'reserved'),
            ('int main(){\n\n x = 1;}', 'line 3'),
            ('uint8_t a[4]; int main(){ a[4] = 1; }', 'outside'),
            ('uint8_t a[4]; int main(){ return a; }', 'needs an index'),
            ('uint8_t a[2] = {1,2,3}; int main(){}', ''),
            ('uint8_t a[27649]; int main(){}', 'size'),
            ('uint16_t a[13825]; int main(){}', 'size'),
            ('uint8_t a = 256; int main(){}', 'from 0 to 255'),
            ('int16_t a = 32768; int main(){}', 'to 32767'),
            ('int main(){ int16_t x = 40000; }', 'int16_t'),
            ('int main(){ int16_t x = 1; uint16_t y = 1; if (x < y) { } }', 'mixes'),
            ('int main(){ int16_t x = 1; uint16_t y = 1; y = y / x; }', 'mixes'),
            ('uint8_t f(uint8_t x){return x;} int main(){ f(256); }', 'does not fit'),
            ('int main(){ uint8_t x = 65536; }', '65535'),
            ('int main(){ uint16_t x = 256 * 256; }', '16 bits'),
            ('int main(){ uint8_t x = 1; x = x / 0; }', 'Division by zero'),
            ('int main(){ uint16_t x = 1; x %= 3 - 3; }', 'Division by zero'),
            ('uint16_t f(uint16_t x){ if (x) { return x; } } int main(){}', 'Missing return'),
            ('uint16_t a[3]; int main(){ return a[1 + 2]; }', 'outside'),
            ('uint8_t a; uint8_t a; int main(){}', 'Duplicate'),
            ('uint8_t a; int main(){ uint8_t a = 1; }', 'shadowed'),
            ('const uint8_t a[2] = {1,2}; int main(){ a[0] = 1; }', 'cannot be changed'),
            ('const uint8_t a = 1; int main(){ a++; }', 'cannot be changed'),
            ('int main(){ break; }', 'outside a loop'),
            ('int main(){ continue; }', 'outside a loop'),
            ('int main(){ uint8_t x; while (1) { if (uart_getc()) { break; } x = 1; } return x; }', 'Uninitialized'),
            ('uint8_t f(){ while (1) { break; } } int main(){}', 'Missing return'),
            (''.join(f'uint8_t b{i}[256]; ' for i in range(109))+'int main(){}', 'No RAM left'),
            ('uint8_t a[20480]; uint8_t b[7169]; int main(){}', 'No RAM left'),
        ]:
            src.write_text(invalid)
            try:
                compile_ram(src,work)
            except RuntimeError as error:
                if message not in str(error): raise
                continue
            raise AssertionError(invalid)
        src.write_text(r'''
void send(uint8_t x) {
    if (x) { uart_print_uint(x); return; }
    uart_putc(48);
}
int main(void) {
    uint8_t x = 9;
    send(sub(100, sub(7, 2)) + sub(x, 1));
    send(choose(0));
    send(choose(1));
    send(x);
    uart_print("\r\n");
    for (uint8_t i=0; i<255; i++) {
        uart_print_uint(i);
        uart_putc(32);
    }
    uart_print_uint(255);
    uart_print("\r\n");
    uint8_t n = 0;
    for (uint8_t i=0; i<0; i++) { n = 1; }
    for (uint8_t i=0; i<2; i++) {
        for (uint8_t j=0; j<3; j++) { n = n + 1; }
    }
    uart_print_uint(n);
    uart_print(" ");
    uint8_t wrap = 0 - 1;
    uart_print_uint(wrap);
    uart_print(" ");
    uart_print_uint((n + 9) - (2 + 3));
    uart_print("\r\n");
    uint8_t mask;
    if (n & 2) { mask = 15; } else { mask = 0; }
    uart_print_uint((n & mask) & (mask & 3));
    uart_print("\r\n");
    return 0;
}
uint8_t sub(uint8_t x, uint8_t y) {
    uint8_t saved = x;
    x = 0;
    return saved - y;
}
uint8_t choose(uint8_t x) {
    if (x) { return sub(0, 1); } else { return 0; }
}''')
        check=compile_ram(src,work)
        functions=compile_ram(COMPILER/'examples/functions.c',work)
        compile_ram(COMPILER/'examples/cube.c',work)
        hello=compile_ram(COMPILER/'examples/hello.c',work)
        fib=compile_ram(COMPILER/'examples/fibonacci.c',work)
        triangle=compile_ram(COMPILER/'examples/triangle.c',work)
        compile_ram(COMPILER/'examples/snake.c',work)
        src.write_text(FEATURES)
        features=compile_ram(src,work)
        all_bytes=b'10302559\r\n'+' '.join(map(str,range(256))).encode()+b'\r\n6 255 10\r\n2\r\n'
        rectangles=b'10 x 20  perimeter = 60\r\n5 x 7  perimeter = 24\r\n'
        greeting=b'Hello from C!\r\n1 2 3 4 5 6 7 8 9 10 \r\nSum = 55\r\n'
        chart=b'MyCPU  /  Fibonacci\r\nOne # per unit\r\n\r\n'
        for value in (0,1,1,2,3,5,8,13,21,34,55):
            chart += b'  |' + b'#'*value + f' {value}\r\n'.encode()
        chart += b'\r\nNext terms: 89, 144, 233\r\n8-bit wrap: 144 + 233 = 121 (mod 256)\r\n'
        picture=b'MyCPU  /  Sierpinski triangle\r\n\r\n'
        source=(COMPILER/'examples/triangle.c').read_text()
        height=int(re.search(r'uint8_t\s+height\s*=\s*(\d+)\s*;',source).group(1))
        for row in range(height):
            picture += b' '*(height-1-row)
            picture += b''.join(b'* ' if comb(row,k)%2 else b'  ' for k in range(row+1))
            picture += b'\r\n'
        picture += f'\r\nStars: {picture.count(b"*") % 256}\r\n'.encode()
        src.write_text('uint8_t a[27648]; int main(){ return a[0]; }')
        try: compile_ram(src,work)
        except ValueError as error: assert 'bytes too large' in str(error)
        else: raise AssertionError('Program and array overlap')
        src.write_text(''.join(f'uint8_t f{i}(uint8_t x) {{ return x / {i%200+3} * 7 + {i%256}; }}\n' for i in range(1500))+'int main(){}')
        try: compile_ram(src,work)
        except ValueError as error: assert 'bytes too large' in str(error)
        else: raise AssertionError('Program too large accepted')
        # Far over the 5088 bytes of the old loader, with a table that ends near the arrays.
        table=[(i*37+i//256)&255 for i in range(6000)]
        text=f'const uint8_t table[6000] = {{{",".join(map(str,table))}}};\nuint8_t work[4000];\n'
        for i in range(130): text+=f'uint16_t f{i}(uint16_t x) {{ work[{i*10}] = {i&255}; return (x ^ {i*131&65535}) + table[x & 4095] * 3; }}\n'
        text+='int main(void) {\n    uint16_t x = 1;\n'+''.join(f'    x = f{i}(x);\n' for i in range(130))
        text+='    uint16_t sum = 0;\n    for (uint16_t i = 0; i < 4000; i++) { sum += work[i]; }\n    uart_print_uint(x);\n    uart_putc(32);\n    uart_print_uint(sum);\n    uart_putc(32);\n    uart_print_uint(table[5999]);\n    return 0;\n}\n'
        src.write_text(text)
        large=compile_ram(src,work)
        assert len(large)>15000, len(large)
        x=1
        for i in range(130): x=(x^(i*131&65535))+table[x&4095]*3&65535
        large_out=f'{x} {sum(i&255 for i in range(130))} {table[5999]}'.encode()
        print('Large program:',len(large),'bytes')
        # More locals than page 0 holds, and globals in both places.
        text=''.join(f'uint16_t g{i} = {i*500};\n' for i in range(110))+'int main(void) {\n'+''.join(f'    uint16_t v{i} = g{i} + {i};\n' for i in range(110))
        text+='    uint16_t sum = 0;\n'+''.join(f'    g{i} = v{i} * 2;\n' for i in range(110))+''.join(f'    sum += v{i} ^ g{i};\n' for i in range(110))+'    uart_print_uint(sum);\n    return 0;\n}\n'
        src.write_text(text)
        crowded=compile_ram(src,work)
        crowded_out=str(sum((i*501)^(i*1002&65535) for i in range(110))%65536).encode()
        src.write_text(MEMORY)
        memory=compile_ram(src,work)
        total=sum(i*7+1 for i in range(0,9000,61))+sum((i^i>>4)&255 for i in range(0,2300,61))+sum(i+3&255 for i in range(0,5000,61))
        memory_out=f'0 {total%65536} {0xA55A} 77 88'.encode()
        sieve=compile_ram(COMPILER/'examples/sieve.c',work)
        odd=[n for n in range(3,40960,2) if all(n%d for d in range(3,int(n**.5)+1,2))]
        dots='.'*(sum(n<202 for n in odd)+19)
        sieve_out=f'Primes below 40960\r\n{dots}\r\nCount {len(odd)+1}\r\nLargest {" ".join(map(str,odd[-10:]))}\r\n'.encode()
        primes=compile_ram(COMPILER/'examples/primes.c',work)
        found=[n for n in range(2,4000) if all(n%d for d in range(2,int(n**.5)+1))]
        rows='\r\n'.join(' '.join(map(str,found[i:i+12])) for i in range(0,len(found),12))
        listing=f'Primes below 4000\r\n\r\n{rows}\r\n\r\nCount {len(found)}\r\nSum modulo 65536 {sum(found)%65536}\r\n'.encode()
        src.write_text(ARITHMETIC)
        calculator=compile_ram(src,work)
        rnd=random.Random(1)
        pairs=[(x,y) for x in EDGES for y in EDGES]
        pairs+=[(rnd.randrange(2**rnd.randrange(1,17)),rnd.randrange(2**rnd.randrange(1,17))) for _ in range(6000)]
        data,want=arithmetic(pairs)
        reply,_=run_sim(src.with_suffix('.bin'),data)
        if reply!=want: raise AssertionError('Arithmetic differs')
        src.write_text(SIGNED)
        signed_calculator=compile_ram(src,work)
        data,want=signed_arithmetic(pairs)
        reply,_=run_sim(src.with_suffix('.bin'),data)
        if reply!=want: raise AssertionError('Signed arithmetic differs')
        print(len(pairs),'number pairs correct for every operator, unsigned and signed')
        cases=[(check,all_bytes),(features,FEATURES_OUT),(functions,rectangles),(hello,greeting),(hello,greeting),(fib,chart),(triangle,picture),(primes,listing),(memory,memory_out),(large,large_out),(crowded,crowded_out),(sieve,sieve_out)]
        for image,expected in cases:
            src.with_suffix('.bin').write_bytes(image)
            reply,_=run_sim(src.with_suffix('.bin'))
            if reply!=expected: raise AssertionError((reply[-80:],expected[-80:]))
        print('Compiler checks passed, output verified in the simulator')
        if not hardware: return
        import serial
        from upload import upload
        with serial.Serial(None,19200,timeout=60,write_timeout=3) as port:
            port.port='COM4'
            port.dtr=port.rts=False
            port.open()
            for image,expected in cases:
                upload(port,image)
                reply=port.read(len(expected))
                if reply!=expected:
                    raise AssertionError((len(reply),reply[-60:]))
                time.sleep(.8)
                if port.in_waiting: raise AssertionError('Extra output')
                print('Verified',len(reply),'bytes from MyCPU')
            # One pair at a time, so the 16-byte receive FIFO cannot overflow.
            for image,model in [(calculator,arithmetic),(signed_calculator,signed_arithmetic)]:
                port.timeout=2
                upload(port,image)
                sample=rnd.sample(pairs,250)
                for pair in sample:
                    data,want=model([pair])
                    port.write(data[:-1])
                    reply=port.read(len(want))
                    if reply!=want: raise AssertionError((pair,reply.hex(),want.hex()))
                port.write(b'\0')
                time.sleep(.2)
                print(len(sample),'number pairs correct on MyCPU,',model.__name__.replace('_',' '))
        print('Nested calls, all byte values, loops, wraparound, branches, masks, repeated launches and both charts passed')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hardware', action='store_true')
    hardware=parser.parse_args().hardware
    build_tools()
    build_simulator()
    tests(hardware)
    random_programs()
