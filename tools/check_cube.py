"""Check every MyCPU vertex against an independent floating point rotation."""
from math import sin,cos,tau
from time import perf_counter
from cube_link import Cube
from mycc import ROOT


def check(frame):
    a=frame[0]*tau/256
    b=(frame[1]+frame[2]/2)*tau/256
    errors=[]
    for i in range(8):
        x,y,z=(56 if i&bit else -56 for bit in (1,2,4))
        x,z=x*cos(a)+z*sin(a),z*cos(a)-x*sin(a)
        y,z=y*cos(b)-z*sin(b),z*cos(b)+y*sin(b)
        actual=frame[3+3*i:6+3*i]
        errors.extend(abs(v-128-w) for v,w in zip(actual,(x,y,z)))
    # Each projected coordinate sums at most three rounded table entries.
    if max(errors)>1.500001:
        raise AssertionError((frame.hex(),max(errors)))
    return max(errors)


if __name__=='__main__':
    board=Cube()
    frames=[]
    start=perf_counter()
    try:
        for i in range(512):
            frame=board.frame(1,0,True)
            check(frame)
            frames.append(frame)
            if i%64==63: print(i+1,'frames',round(perf_counter()-start,2),'s',flush=True)
        elapsed=perf_counter()-start
        print('Max error',max(map(check,frames)),'fps',512/elapsed)
        check(board.frame(-24,-14))
        check(board.frame(-64,-64))
    finally:
        board.close()
    folder=ROOT/'captures/cube'
    folder.mkdir(exist_ok=True,parents=True)
    (folder/'orbit.bin').write_bytes(b''.join(frames))
