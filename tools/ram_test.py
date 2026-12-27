"""Test the RAM at 0x2000 - 0x6FFF on MyCPU, about 45 seconds.
With the 8K option of DECODER.PLD in U30, this reports that only 8 KB is available."""
import argparse
from mycc import ROOT

IMAGE = ROOT/'opCodeAssembler/examples/RamTest.bin'


def report(read):
    """read() returns one byte. True if all RAM is good."""
    names = {b'W': 'Writing', b'V': 'Checking'}
    count = 0
    while True:
        kind = read()
        if kind in names:
            count += 1
            print(f'{names[kind]} 0x2000 - 0x6FFF   ({count} of 4)', flush=True)
        elif kind == b'K':
            print('PASS: 20 KB of extra RAM works. MyCPU now has 28 KB.')
            return True
        elif kind == b'E':
            high, low, want, got = (read()[0] for _ in range(4))
            address = high*256+low
            print(f'FAIL at 0x{address:04X}: wrote 0x{want:02X}, read 0x{got:02X}')
            if count == 2 and address < 0x2010: print('No RAM answers there. This is normal with the old 8 KB decoder.')
            elif count == 2: print('Some of the new RAM works. Check R26 and R27 and the chip in U71.')
            return False
        else: raise SystemExit(f'No answer from the test ({kind!r}). Reset the board and try again.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM4')
    args = parser.parse_args()
    import serial
    from upload import upload
    with serial.Serial(None, 19200, timeout=4, write_timeout=3) as port:
        port.port = args.port
        port.dtr = port.rts = False
        port.open()
        port.reset_input_buffer()
        upload(port, IMAGE.read_bytes())
        port.timeout = 25
        good = report(lambda: port.read(1))
    raise SystemExit(0 if good else 1)
