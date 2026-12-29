"""Hardware regression test. Replaces the current RAM application."""
from collections import Counter
import random
from time import perf_counter
from life_link import Life, WIDTH, HEIGHT


def reference(cells):
    # Independent rule implementation for verification only.
    counts = Counter((x+dx,y+dy) for x,y in cells
                     for dx in (-1,0,1) for dy in (-1,0,1) if dx or dy)
    return {p for p,n in counts.items() if (n==3 or n==2 and p in cells)
            and 0<=p[0]<WIDTH and 0<=p[1]<HEIGHT}


if __name__=='__main__':
    rng = random.Random(1970)
    full = {(x,y) for x in range(WIDTH) for y in range(HEIGHT)}
    cases = [('empty',set(),1),('block',{(0,0),(0,1),(1,0),(1,1)},2),
             ('blinker',{(14,11),(15,11),(16,11)},4),
             ('glider',{(1,0),(2,1),(0,2),(1,2),(2,2)},8),
             ('edge',{(31,23),(30,23),(29,23)},3),
             ('random',{p for p in sorted(full) if rng.random()<.25},6),
             ('full',full,2)]
    board=Life()
    try:
        for name,cells,n in cases:
            board.seed(cells)
            for i in range(n):
                cells=reference(cells)
                start=perf_counter()
                actual=board.step()
                print(name,i+1,len(actual),round(perf_counter()-start,3),flush=True)
                if actual!=cells:
                    raise AssertionError(sorted(actual^cells)[:10])
        print('PASS',sum(c[2] for c in cases),'generations')
    finally:
        board.close()
