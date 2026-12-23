"""Capture deterministic game packets on MyCPU and check them against the original ANSI output."""
import sys
import time
from pathlib import Path
from datetime import datetime
import statistics
import csv
import hashlib
from ram_tetris import BoardStream, image, upload, root, marker, decode, stats, serial

log = root / 'tools/tetris-metrics.csv'

def reference(mode):
    data = (root / 'tools/fixtures/tetris' / (mode+'.dat')).read_bytes()
    return [(decode(part), tuple(map(int, stats.search(part).groups())))
            for part in data.split(marker)[1:]]

def record(tag, baud, mode, stamps, sizes, lines, pieces=None):
    start = 2 if mode == 'T' else 1
    gaps = [1000*(stamps[i]-stamps[i-1]) for i in range(start,len(stamps))]
    avg = statistics.mean(gaps)
    row = [datetime.now().isoformat(timespec='seconds'), tag, hashlib.sha256(image.read_bytes()).hexdigest()[:12],
           baud, mode, len(gaps), round(avg,3), round(statistics.median(gaps),3),
           round(1000/avg,3), round(pieces/(stamps[-1]-stamps[0]),3) if pieces else (round(1000/avg,3) if mode == 'T' else ''),
           round(statistics.mean(sizes[start:]),2), lines]
    print(row,flush=True)
    new = not log.exists()
    with log.open('a',newline='') as out:
        writer=csv.writer(out)
        if new:
            writer.writerow('time,build,sha256_prefix,baud,mode,intervals,mean_ms,median_ms,frames_s,pieces_s,bytes_frame,lines'.split(','))
        writer.writerow(row)

def check(port, mode, baud, tag):
    expected = reference(mode)
    upload(port,image.read_bytes())
    stream = BoardStream()
    stamps, sizes = [], []
    try:
        if baud == 115200:
            from ram_tetris import high_speed
            high_speed(port)
        port.write(b'GT' if mode == 'T' else b'G')
        for i,want in enumerate(expected):
            header = port.read_until(stream.sync,2048)
            assert header.endswith(stream.sync), (i,header[-30:])
            flag = port.read(1)
            packet = stream.sync+flag+port.read(137 - (flag[0]-1)*10 if flag[0] else 11)
            stamps.append(time.perf_counter())
            sizes.append(len(packet))
            got=list(stream.feed(packet))
            assert got==[want],(i,packet[:20].hex(),got,want)
        record(tag,baud,mode,stamps,sizes,want[1][0])
    finally:
        port.write(b'Q')
        end=port.read_until(stream.quit,8192)
        print('quit',end.endswith(stream.quit),flush=True)
        port.baudrate=19200
        time.sleep(1)
        assert end.endswith(stream.quit)

if __name__=='__main__':
    with serial.Serial(None,19200,timeout=5,write_timeout=2) as p:
        p.port='COM4'
        p.dtr=p.rts=False
        p.open()
        for mode in ('I','T'):
            check(p,mode,int(sys.argv[1]),sys.argv[2])
