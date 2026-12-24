"""Build regression checks. --hardware replaces the current MyCPU RAM program."""
from pathlib import Path
from math import comb
from tempfile import TemporaryDirectory
import argparse
import re
import time
from mycc import build_tools, compile_ram, COMPILER


def tests(hardware):
    build_tools()
    with TemporaryDirectory() as folder:
        work=Path(folder)
        src=work/'check.c'
        for invalid in ('uint8_t x; return x;', 'return missing;', 'return 256;',
                        'uint16_t x;', 'uart_print(1);', 'wrong();',
                        'uint8_t n; if (1) { n=3; } return n;',
                        'if (1) { uint8_t n=3; } return n;',
                        'uint8_t x; uint8_t x;', 'return 1 * 2;'):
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
        print('Compiler checks passed')
        if not hardware: return
        import serial
        from upload import upload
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
        with serial.Serial(None,19200,timeout=12,write_timeout=3) as port:
            port.port='COM4'
            port.dtr=port.rts=False
            port.open()
            for image,expected in [(check,all_bytes),(functions,rectangles),(hello,greeting),(hello,greeting),(fib,chart),(triangle,picture)]:
                upload(port,image)
                reply=port.read(len(expected))
                if reply!=expected:
                    raise AssertionError((len(reply),reply[-60:]))
                time.sleep(.8)
                if port.in_waiting: raise AssertionError('Extra output')
                print('Verified',len(reply),'bytes from MyCPU')
        print('Nested calls, all byte values, loops, wraparound, branches, masks, repeated launches and both charts passed')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hardware', action='store_true')
    tests(parser.parse_args().hardware)
