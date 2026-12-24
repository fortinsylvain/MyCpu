"""Capture the upper half of the default Mandelbrot view on real hardware."""
from pathlib import Path
from time import perf_counter
from mandel_link import Mandel
from check_mandel import reference

OUT = Path(__file__).resolve().parents[1]/'captures'/'mandelbrot'
if __name__ == '__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    board=Mandel()
    start=perf_counter()
    try:
        with (OUT/'overview.raw').open('wb') as f:
            for i in range(37):
                y=288-i*8
                data=board.row(-560,y,8,104,24)
                if data!=bytes(reference(-560+8*x,y,24) for x in range(104)):
                    raise ValueError(f'Board mismatch in row {i}')
                f.write(data)
                f.flush()
                print(i+1,round(perf_counter()-start,2),flush=True)
    finally:
        board.close()
