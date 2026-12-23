"""Hardware comparison. Run with COM4 free and MyCPU waiting in its loader."""
from bench_graphics import record
import time
import statistics
from ram_tetris import root, image, serial, upload, decode, marker, stats

def run(port, mode, count):
    upload(port, image.read_bytes())
    if mode != 'I':
        port.write(mode.encode())
    frames, stamps = [], []
    try:
        for _ in range(count):
            frame = port.read_until(b'BEST=', 2048) + port.read(7)
            stamps.append(time.perf_counter())
            assert stats.search(frame) and decode(frame.rsplit(marker, 1)[1]), frame[-120:]
            frames.append(frame)
        elapsed = [b-a for a,b in zip(stamps, stamps[1:])]
        if mode == 'T':
            elapsed = elapsed[1:]
        print(mode, 'mean', round(statistics.mean(elapsed), 5), 'median', round(statistics.median(elapsed), 5), 'lines', stats.search(frames[-1])[1], flush=True)
        saved = root/'tools/fixtures/tetris'/f'{mode}.dat'
        assert saved.read_bytes() == b''.join(frames), 'output changed'
        record('ansi',19200,mode,stamps,list(map(len,frames)),int(stats.search(frames[-1])[1]))
    finally:
        port.write(b'Q')
        assert port.read_until(b'\x04',8192).endswith(b'\x1b[?25h\x04')
        time.sleep(1)

if __name__ == '__main__':
    with serial.Serial(None,19200,timeout=6,write_timeout=2) as p:
        p.port='COM4'
        p.dtr=p.rts=False
        p.open()
        run(p,'I',11)
        run(p,'T',18)
