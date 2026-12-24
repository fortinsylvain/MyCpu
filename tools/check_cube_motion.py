"""Measure motion directly from the captured MyCPU packets."""
from math import dist
from pathlib import Path
from check_cube import check


if __name__=='__main__':
    data=(Path(__file__).resolve().parents[1]/'captures/cube/orbit.bin').read_bytes()
    assert len(data)==512*27
    frames=[data[i:i+27] for i in range(0,len(data),27)]
    peak=0
    for i,packet in enumerate(frames):
        check(packet)
        # The orbit wraps exactly once in pitch and twice in yaw.
        prev=frames[i-1]
        assert (packet[0]-prev[0])%256==1
        assert (2*(packet[1]-prev[1])+packet[2]-prev[2])%512==1
        for k in range(3,27,3):
            peak=max(peak,dist(packet[k:k+2],prev[k:k+2])*1.92)
            opposite=3+21-(k-3)
            assert all(packet[k+j]+packet[opposite+j]==256 for j in range(3))
    print('Largest corner step in pixels:',peak)
