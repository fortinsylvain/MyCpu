"""Measure sustained Normal play including AI searches and board snapshots."""
import time
from ram_tetris import serial, upload, image, BoardStream, high_speed
from bench_graphics import record

def run(port, pieces=20):
    start = time.perf_counter()
    baud = upload(port, image.read_bytes())
    print("Upload", len(image.read_bytes()), baud, time.perf_counter() - start, flush=True)
    stream = BoardStream()
    stamps, sizes, spawn = [], [], []
    try:
        high_speed(port)
        port.write(b'G')
        while len(spawn) <= pieces:
            header = port.read_until(stream.sync, 2048)
            assert header.endswith(stream.sync)
            flag = port.read(1)[0]
            size = 14 if not flag else 140 - (flag - 1)*10
            packet = stream.sync + bytes([flag]) + port.read(size-3)
            stamps.append(time.perf_counter())
            sizes.append(size)
            [(rows, scores)] = stream.feed(packet)
            if flag:
                spawn.append(stamps[-1])
            occupied = sum(bool(v) for row in rows for v in row)
            assert occupied + scores[0]*10 == 4*len(spawn), (len(spawn), scores, occupied)
        record("sustained", 115200, "normal", stamps, sizes, scores[0], pieces)
        print("frames",len(stamps),"pieces",pieces,"lines",scores[0],flush=True)
    finally:
        port.write(b'Q')
        end = port.read_until(stream.quit, 8192)
        port.baudrate = 19200
        time.sleep(1)
        assert end.endswith(stream.quit)

if __name__ == '__main__':
    with serial.Serial(None,19200,timeout=5,write_timeout=2) as p:
        p.port='COM4'
        p.dtr=p.rts=False
        p.open()
        run(p)
