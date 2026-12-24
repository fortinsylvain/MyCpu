"""Build regression checks. --hardware replaces the current MyCPU RAM program."""
from pathlib import Path
from math import comb
from tempfile import TemporaryDirectory
import argparse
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
        src.write_text(r'''
int main(void) {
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
}''')
        check=compile_ram(src,work)
        hello=compile_ram(COMPILER/'examples/hello.c',work)
        fib=compile_ram(COMPILER/'examples/fibonacci.c',work)
        triangle=compile_ram(COMPILER/'examples/triangle.c',work)
        print('Compiler checks passed')
        if not hardware: return
        import serial
        from upload import upload
        all_bytes=' '.join(map(str,range(256))).encode()+b'\r\n6 255 10\r\n2\r\n'
        greeting=b'Hello from C!\r\n1 2 3 4 5 6 7 8 9 10 \r\nSum = 55\r\n'
        chart=b'MyCPU  /  Fibonacci\r\nOne # per unit\r\n\r\n'
        for value in (0,1,1,2,3,5,8,13,21,34,55):
            chart += b'  |' + b'#'*value + f' {value}\r\n'.encode()
        chart += b'\r\nNext terms: 89, 144, 233\r\n8-bit wrap: 144 + 233 = 121 (mod 256)\r\n'
        picture=b'MyCPU  /  Sierpinski triangle\r\n\r\n'
        for row in range(32):
            picture += b' '*(31-row)
            picture += b''.join(b'* ' if comb(row,k)%2 else b'  ' for k in range(row+1))
            picture += b'\r\n'
        picture += b'\r\nStars: 243\r\n'
        with serial.Serial(None,19200,timeout=12,write_timeout=3) as port:
            port.port='COM4'
            port.dtr=port.rts=False
            port.open()
            for image,expected in [(check,all_bytes),(hello,greeting),(hello,greeting),(fib,chart),(triangle,picture)]:
                upload(port,image)
                reply=port.read(len(expected))
                if reply!=expected:
                    raise AssertionError((len(reply),reply[-60:]))
                time.sleep(.8)
                if port.in_waiting: raise AssertionError('Extra output')
                print('Verified',len(reply),'bytes from MyCPU')
        print('All byte values, loops, wraparound, branches, masks, repeated launches and both charts passed')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--hardware', action='store_true')
    tests(parser.parse_args().hardware)
