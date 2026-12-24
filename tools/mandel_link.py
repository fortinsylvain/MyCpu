"""Serial interface to MyCPU's fixed-point Mandelbrot renderer."""
from pathlib import Path
import struct
import serial
from upload import upload

IMAGE = Path(__file__).resolve().parents[1]/'opCodeAssembler/examples/RamMandel.bin'


class Mandel:
    def __init__(self, name='COM4'):
        self.port = serial.Serial(None, 19200, timeout=12, write_timeout=3)
        self.port.port = name
        self.port.dtr = self.port.rts = False
        self.port.open()
        try:
            self.port.reset_input_buffer()
            upload(self.port, IMAGE.read_bytes())
            if self.port.read(1) != b'M':
                raise IOError('No square table ready signal')
        except Exception:
            self.port.close()
            raise

    def row(self, x, y, dx, width, limit):
        if not (1 <= width <= 255 and 1 <= dx <= 255 and 1 <= limit <= 255):
            raise ValueError('Invalid scanline')
        self.port.write(struct.pack('>chhBBB', b'R', x, y, dx, width, limit))
        line = bytearray()
        while len(line)<width:
            chunk = self.port.read(self.port.in_waiting or 1)
            if not chunk or len(line)+len(chunk)>width or max(chunk)>limit:
                raise IOError(f'Invalid scanline after {len(line)} pixels')
            line.extend(chunk)
        return bytes(line)

    def close(self):
        try:
            self.port.write(b'Q')
            if self.port.read(1)!=b'\x04':
                raise IOError('No exit acknowledgement')
        finally:
            self.port.close()
