"""Run the uploader against the assembled ROM. Ideal UART, no cycle timing."""
from pathlib import Path
from upload import LIMIT, upload

examples = Path(__file__).resolve().parents[1] / "opCodeAssembler/examples"
rom = (examples / "UartLoader.bin").read_bytes()
hello = (examples / "RamHello.bin").read_bytes()
assert len(rom) == 32768 and rom[-2:] == b"\x80\0"


class Board:
    def __init__(self):
        self.mem = bytearray(32768) + rom
        self.rx = bytearray()
        self.cpu = self.execute()
        self.corrupt = False
        self.screens = []
        self.line_error = False

    def write(self, data):
        self.rx.extend(data)

    def read(self, n):
        return bytes(next(self.cpu) for _ in range(n))

    def execute(self):
        m = self.mem
        pc = 0x8000
        stack = []
        a = x = z = 0
        lcd = bytearray(b" " * 128)
        cursor = 0
        for _ in range(1000000):
            if pc == 0x0400:
                assert cursor == 0 and lcd == b" " * 128, "LCD not clear at app entry"
            op = m[pc]
            pc += 1
            if op in (4, 6, 0x1a, 0x2a, 0x2b, 0x2c, 0x31, 0x32):
                arg = m[pc]*256 + m[pc+1]
                pc += 2
            elif op in (0x21, 0x30, 0x33):
                arg = m[pc]
                pc += 1
            if op == 4: x = arg
            elif op == 5: x += 1
            elif op == 6:
                stack.append(pc)
                pc = arg
            elif op == 7: pc = stack.pop()
            elif op == 10: a = m[x]
            elif op == 11:
                assert 0x400 <= x < 0x17e0
                m[x] = a ^ self.corrupt
            elif op == 0x1a: z = x == arg
            elif op == 0x20:
                a = (a-1) & 255
                z = a == 0
            elif op == 0x21: z = a == arg
            elif op == 0x26: a = 0
            elif op == 0x2a:
                if arg == 0x7405: a = 0x60 | bool(self.rx) | (2 if self.line_error else 0)
                elif arg == 0x7400: a = self.rx.pop(0)
                else: a = m[arg]
            elif op == 0x2b:
                if not z: pc = arg
            elif op == 0x2c:
                if z: pc = arg
            elif op == 0x30: a = arg
            elif op == 0x31:
                if arg == 0x7400 and not m[0x7403] & 128:
                    yield a
                elif arg == 0x7c00:
                    if a == 1:
                        lcd[:] = b" " * 128
                        cursor = 0
                    elif a & 128:
                        cursor = a & 127
                elif arg == 0x7c01:
                    lcd[cursor] = a
                    cursor += 1
                    if cursor == 80:
                        self.screens.append((lcd[:16].decode().rstrip(), lcd[64:80].decode().rstrip()))
                else: m[arg] = a
            elif op == 0x32: pc = arg
            elif op == 0x33: a &= arg
            else: raise AssertionError(hex(op))
        raise TimeoutError()


if __name__ == "__main__":
    board = Board()
    for data in (hello, hello + bytes(range(256)), hello.ljust(LIMIT, b"X")):
        upload(board, data)
        assert board.screens[-4:] == [
            ("MyCPU Loader 1.3", " Hello Sylvain!") if len(board.screens) == 4 else
            ("Program stopped", "Back to loader"),
            ("MyCPU Loader 1.3", "Ready for upload"),
            ("Loading program", "UART 115200 baud"),
            ("Program running", "RAM at $0400"),
        ], board.screens
        assert board.mem[1024:1024+len(data)] == data
        assert board.read(17) == b"Hello from RAM!\r\n"
    upload(board, hello, legacy=True)
    assert board.read(17) == b"Hello from RAM!\r\n"
    assert board.screens[-2][1] == "UART 19200 baud"
    for bad in (b"", bytes(LIMIT+1)):
        try:
            upload(board, bad)
        except ValueError:
            continue
        raise AssertionError("invalid size accepted")
    board.corrupt = True
    try:
        upload(board, hello)
    except IOError as error:
        assert "verification failed" in str(error) and not board.rx
    else:
        raise AssertionError("corruption accepted")
    fault = Board()
    fault.line_error = True
    try:
        fault.read(1)
    except TimeoutError:
        assert fault.screens[-1] == ("UART error", "Reset MyCPU")
    else:
        raise AssertionError("Line error ignored")
    print("Loader tests passed")
