"""MyCPU Life protocol. The board sends only cells that change state."""
from pathlib import Path
import serial
from upload import upload

WIDTH, HEIGHT = 32, 24
IMAGE = Path(__file__).resolve().parents[1]/'opCodeAssembler/examples/RamLife.bin'


class Life:
    def __init__(self, name='COM4'):
        self.port = serial.Serial(None,19200,timeout=6,write_timeout=3)
        self.port.port = name
        self.port.dtr = self.port.rts = False
        self.port.open()
        try:
            self.port.reset_input_buffer()
            upload(self.port, IMAGE.read_bytes())
            self.expect(b'L')
        except Exception:
            self.port.close()
            raise
        self.cells = None

    def expect(self, value):
        if self.port.read(1) != value:
            raise IOError('Unexpected UART reply. Reset MyCPU and reopen Life.')

    def seed(self, cells):
        self.port.write(b'N')
        for y in range(HEIGHT):
            self.expect(b'.')
            row = sum(1 << x for x in range(WIDTH) if (x,y) in cells)
            self.port.write(row.to_bytes(4,'little'))
        received = self.changes()
        if received != cells:
            raise IOError('MyCPU returned a different starting pattern')
        self.cells = received
        return received

    def step(self):
        if self.cells is None:
            raise ValueError('Send a seed first')
        self.cells = self.cells ^ self.changes(b'S')
        return self.cells

    def changes(self, command=None):
        if command:
            self.port.write(command)
        result = set()
        while True:
            hi = self.port.read(1)
            if hi == b'\x00':
                return result
            if not hi:
                raise IOError('No generation received. Check COM port and loader.')
            lo = self.port.read(1)
            if not lo:
                raise IOError('Incomplete cell address')
            y,x = divmod(int.from_bytes(hi+lo,'big')-0x1023, WIDTH+2)
            if not (0 <= x < WIDTH and 0 <= y < HEIGHT) or (x,y) in result:
                raise IOError('Invalid cell in update stream')
            result.add((x,y))

    def close(self):
        try:
            self.port.write(b'Q')
            self.expect(b'\x04')
        finally:
            self.port.close()
