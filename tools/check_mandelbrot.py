"""Compare every point of examples/mandelbrot.c with a Python calculation.
sim checks the whole picture, hardware the first passes for a minute."""
import argparse
import subprocess
from time import perf_counter
from c_mandelbrot import POINTS, LIMIT, START, END
from c_snake import open_port
from check_mycc_random import SIM
from mycc import COMPILER, compile_ram

SQUARE = [n*n//256 for n in range(725)]


def escape(row, column):
    """The plain loop, without the shortcut for the solid areas."""
    cx, cy = column*6-568, (row-48)*6
    x, y = cx, cy
    for n in range(LIMIT):
        if abs(x) > 512 or abs(y) > 512: return n
        xx, yy = SQUARE[abs(x)], SQUARE[abs(y)]
        if xx+yy > 1024: return n
        x, y = xx-yy+cx, SQUARE[abs(x+y)]-xx-yy+cy
    return LIMIT


def compare(values):
    for (row, column, _), value in zip(POINTS, values):
        if escape(row, column) != value: raise AssertionError((row, column, value))


def simulator():
    compile_ram(COMPILER/'examples/mandelbrot.c', COMPILER/'bin/ram')
    p = subprocess.Popen([SIM/'MyCpuSim.exe', 'run', COMPILER/'bin/ram/mandelbrot.bin', SIM/'cycles.txt'],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    data = p.stdout.read(1+len(POINTS))
    assert data[0] == START
    compare(data[1:])
    seconds = float(p.stderr.readline().split()[2])/5e6
    p.stdin.write(b'Q')
    p.stdin.close()
    assert p.stdout.read() == bytes([END])
    p.wait(5)
    print(f'{len(POINTS)} Mandelbrot points correct, {seconds:.0f} s at 5 MHz')


def hardware(name):
    port = open_port(name, False, 'mandelbrot')
    port.timeout = 5
    try:
        assert port.read(1) == bytes([START])
        start, values = perf_counter(), b''
        while perf_counter()-start < 50: values += port.read(1)
        port.write(b'Q')
        rest = port.read_until(bytes([END]))
        assert rest[-1:] == bytes([END]), 'No answer to quit'
        compare(values+rest[:-1])
        print(f'{len(values)} Mandelbrot points correct on MyCPU in 50 s')
    finally: port.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('what', choices=['sim', 'hardware'])
    parser.add_argument('--port', default='COM4')
    args = parser.parse_args()
    simulator() if args.what == 'sim' else hardware(args.port)
