"""Compare hardware scanlines against independent integer arithmetic."""
from time import perf_counter
from mandel_link import Mandel


def reference(cx, cy, limit):
    x,y = cx,cy
    for n in range(1,limit+1):
        xx,yy = (x*x+128)//256,(y*y+128)//256
        if xx+yy > 1024:
            return n
        x,y = cx+xx-yy,cy+((x+y)**2+128)//256-xx-yy
    return 0


if __name__=='__main__':
    start=perf_counter()
    board=Mandel()
    print('ready',perf_counter()-start,flush=True)
    try:
        for x,y,d,w,n in [(-768,0,64,25,12),(-548,192,12,64,20),(-548,63,12,64,20),(-211,-34,1,32,24)]:
            start=perf_counter()
            line=board.row(x,y,d,w,n)
            expected=bytes(reference(x+i*d,y,n) for i in range(w))
            print(y,round(perf_counter()-start,3),line.hex(),flush=True)
            if line!=expected: raise AssertionError(expected.hex())
        print('All pixels verified')
    finally:
        board.close()
