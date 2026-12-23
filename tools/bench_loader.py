"""Measure installed loader on COM4 with a one-byte RTS and known padding."""
from pathlib import Path
from time import perf_counter, sleep
import csv
import serial
from upload import upload
from datetime import datetime

root = Path(__file__).resolve().parents[1]
examples = root / 'opCodeAssembler/examples'

def measure(port, size, legacy):
    # Single RTS followed by known bytes spanning all byte values.
    payload=b'\x07'+(bytes(range(256))*20)[:size-1]
    start=perf_counter()
    rate=upload(port,payload,legacy=legacy)
    elapsed=perf_counter()-start
    tag='installed'
    print(tag,size,rate,round(elapsed,4),flush=True)
    log=root/'tools/loader-metrics.csv'
    new=not log.exists()
    with log.open('a',newline='') as file:
        w=csv.writer(file)
        if new:
            w.writerow(['time','loader','bytes','baud','verified_start_s'])
        w.writerow([datetime.now().isoformat(timespec='seconds'),tag,size,rate,round(elapsed,5)])
    sleep(0.75)

if __name__=='__main__':
    with serial.Serial(None,19200,timeout=3,write_timeout=3) as port:
        port.port='COM4'
        port.dtr=port.rts=False
        port.open()
        measure(port,4064,True)
        for n in (46,4064,5088):
            measure(port,n,False)
        upload(port,(examples/'RamHello.bin').read_bytes())
        assert port.readline()==b'Hello from RAM!\r\n'
        print('RamHello passed')
