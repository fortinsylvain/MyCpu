"""Run a MyCPU PC tool against the simulator instead of the board.
Usage: on_sim.py <script.py> [arguments]
Every serial port the script opens is a simulated MyCPU that starts from the real
loader image, UartLoader.bin. Build tools/mycpu_sim first, see check_mycc.py."""
import os, runpy, subprocess, sys, threading, time
from pathlib import Path
import serial

ROOT = Path(__file__).resolve().parents[1]
SIM = ROOT/'tools/mycpu_sim/bin/Release/net9.0'
ROM = ROOT/'opCodeAssembler/examples/UartLoader.bin'


class SimSerial:
    def __init__(self, port=None, baudrate=19200, timeout=None, write_timeout=None, rom=ROM, **_):
        self.port, self.baudrate, self.timeout, self.write_timeout, self.rom = port, baudrate, timeout, write_timeout, rom
        self.dtr = self.rts = False
        self.p = None
        self.data = bytearray()
        self.more = threading.Condition()
        self.log = ''
        if port: self.open()

    def open(self):
        self.p = subprocess.Popen([SIM/'MyCpuSim.exe', 'run', self.rom, SIM/'cycles.txt'], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        threading.Thread(target=self._receive, daemon=True).start()
        threading.Thread(target=self._watch, daemon=True).start()

    def _receive(self):
        while chunk := self.p.stdout.read1(4096):
            with self.more:
                self.data += chunk
                self.more.notify_all()

    def _watch(self):
        for line in self.p.stderr:
            if not line.startswith((b'idle', b'exit')):
                self.log += line.decode(errors='replace')
                print('simulator:', line.decode(errors='replace').rstrip(), file=sys.stderr)

    @property
    def is_open(self): return self.p is not None

    @property
    def in_waiting(self): return len(self.data)

    def read(self, size=1):
        end = None if self.timeout is None else time.monotonic()+self.timeout
        with self.more:
            while len(self.data) < size:
                left = None if end is None else end-time.monotonic()
                if left is not None and left <= 0: break
                self.more.wait(left)
            out = bytes(self.data[:size])
            del self.data[:size]
        return out

    def readline(self):
        out = b''
        while not out.endswith(b'\n') and (c := self.read(1)): out += c
        return out

    def write(self, data):
        self.p.stdin.write(bytes(data))
        self.p.stdin.flush()
        return len(data)

    def flush(self): pass
    def reset_output_buffer(self): pass

    def reset_input_buffer(self):
        with self.more: self.data.clear()

    def close(self):
        if self.p: self.p.kill()
        self.p = None

    def __enter__(self):
        if self.port and not self.p: self.open()
        return self

    def __exit__(self, *_): self.close()


if __name__ == '__main__':
    if len(sys.argv) < 2: raise SystemExit(__doc__)
    serial.Serial = SimSerial
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script), *sys.argv[2:]]
    sys.path.insert(0, str(script.parent))
    runpy.run_path(str(script), run_name='__main__')
