"""Hardware integration test. Replaces the current RAM program."""
import time
from monitor_link import Monitor, EXAMPLES


def wait_event(m):
    deadline = time.monotonic() + 4
    while m.state == "running":
        m.poll()
        if time.monotonic() > deadline:
            raise TimeoutError("No stop event")
        time.sleep(.005)


def check():
    m = Monitor()
    try:
        m.boot()
        print("Monitor online", m.read(0x1600, 8).hex(), flush=True)
        assert m.read(0x8000, 32) == (EXAMPLES/'UartLoader.bin').read_bytes()[:32]
        m.load((EXAMPLES/'RamTrace.bin').read_bytes())
        a, b = 0, 1
        for n in range(16):
            m.run()
            wait_event(m)
            print(n, m.state, m.regs, flush=True)
            assert m.state == 'paused' and m.regs[-1] == 0x413
            assert m.regs[:2] == (a, 0x310+n) and m.read(0x310+n, 1)[0] == a
            a, b = b, (a+b)&255
        m.run()
        wait_event(m)
        assert m.state == 'returned'
        print('Fibonacci', m.read(0x310,16).hex(' '))
        m.load((EXAMPLES/'RamHello.bin').read_bytes())
        m.run()
        wait_event(m)
        assert m.output == b'Hello from RAM!\r\n'
        print('Hello verified')
    finally:
        try:
            m.quit()
        finally:
            m.port.close()


if __name__ == '__main__':
    check()
