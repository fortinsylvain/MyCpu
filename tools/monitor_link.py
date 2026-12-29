"""Serial client for RamMonitor. All addresses are byte addresses."""
from pathlib import Path
import serial
from upload import upload

EXAMPLES = Path(__file__).resolve().parents[1] / "opCodeAssembler/examples"
MARK = b"\xffM"
ENTRY = 0x400
END = 0x1600


class Monitor:
    def __init__(self, name="COM4"):
        self.port = serial.Serial(None, 19200, timeout=3, write_timeout=3)
        self.port.port = name
        self.port.dtr = self.port.rts = False
        self.port.open()
        self.state = "loading"
        self.loaded = False
        self.pending = bytearray()
        self.output = bytearray()
        self.regs = None

    def boot(self):
        self.port.reset_input_buffer()
        upload(self.port, (EXAMPLES / "RamMonitor.bin").read_bytes())
        if self.exact(3) != MARK + b"M":
            raise IOError("No monitor signature. Reset MyCPU.")
        self.state = "ready"

    def exact(self, size):
        data = self.port.read(size)
        if len(data) != size:
            raise IOError(f"UART timeout ({len(data)}/{size} bytes). Reset MyCPU.")
        return data

    def read(self, addr, size):
        if self.state not in ("ready", "paused", "returned"):
            raise ValueError("Wait for a checkpoint or RTS.")
        if size <= 0 or not (0 <= addr < addr+size <= 0x1800 or
                             0x8000 <= addr < addr+size <= 0x10000):
            raise ValueError("Read RAM 0000–17FF or ROM 8000–FFFF only.")
        result = bytearray()
        for base in range(addr & ~7, addr+size, 8):
            self.port.write(b"R" + base.to_bytes(2, "big"))
            result.extend(self.exact(8))
        return result[addr % 8:addr % 8 + size]

    def write(self, addr, data):
        if self.state not in ("ready", "paused", "returned"):
            raise ValueError("CPU busy")
        if not (0x300 <= addr < addr+len(data) <= END or 0 <= addr < addr+len(data) <= 0x100):
            raise ValueError("Writes limited to RAM 0000–00FF and 0300–15FF.")
        for base in range(addr & ~7, addr+len(data), 8):
            lo, hi = max(addr, base), min(addr+len(data), base+8)
            block = self.read(base, 8) if hi-lo < 8 else bytearray(8)
            block[lo-base:hi-base] = data[lo-addr:hi-addr]
            self.port.write(b"W" + base.to_bytes(2, "big") + block)
            if self.exact(8) != block:
                raise IOError(f"Readback failed at {base:04X}")

    def load(self, image):
        if self.state == "paused":
            raise ValueError("Finish the paused program first.")
        self.loaded = False
        self.write(ENTRY, image)
        self.loaded = True
        self.state = "ready"
        self.regs = None
        self.output.clear()

    def run(self):
        if not self.loaded or self.state not in ("ready", "returned", "paused"):
            raise ValueError("Load a RAM application first.")
        self.port.write(b"C" if self.state == "paused" else b"G")
        self.state = "running"

    def poll(self):
        if self.state != "running":
            return
        self.pending.extend(self.port.read(self.port.in_waiting))
        while self.pending:
            pos = self.pending.find(MARK)
            if pos < 0:
                pos = len(self.pending) - int(self.pending.endswith(b"\xff"))
            self.output.extend(self.pending[:pos])
            del self.output[:-4096]
            del self.pending[:pos]
            if len(self.pending) < 3:
                return
            if self.pending[2] not in b"BD":
                self.output.append(self.pending.pop(0))
                continue
            self.state = "paused" if self.pending[2] == 66 else "returned"
            del self.pending[:3]
            a, h, l, e, c, sp = self.read(0x17c5, 6)
            pc = None
            if self.state == "paused":
                pc = int.from_bytes(self.read(0x100+sp-2, 2), "big")
            self.regs = (a, h*256+l, e&1, c&1, sp, pc)
            return

    def quit(self):
        if self.state in ("ready", "paused", "returned"):
            self.port.write(b"Q")
            if self.exact(1) != b"\x04":
                raise IOError("Missing quit acknowledgement")
            self.state = "loader"
