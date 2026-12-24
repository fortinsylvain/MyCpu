"""Palette and lossless PNG output for MyCPU escape counts."""
from pathlib import Path
import struct
import zlib

OUT = Path(__file__).resolve().parents[1]/'captures'/'mandelbrot'
WIDTH, HEIGHT = 104,73
OVERVIEW = (-144,0,8)
LIMIT = 24
PALETTES = {
    'Lagoon': ['112041','183969','155a89','1388a0','29b9b2','8ae4c3','fff0af','ffb45a','f56a46','c63359','702d75','453573'],
    'Ember': ['221638','441e54','762760','a73258','d43f49','f56a3e','ff9e49','ffcf71','fff0b4','ffe3ac','cc677b','673568'],
    'Phosphor': ['082320','0b4032','146041','218656','39b668','6be386','b4faac','f0ffda','a7ea98','4ac36e','239249','086448']
}


def colors(name):
    return [bytes.fromhex('040916')] + [bytes.fromhex(c) for c in PALETTES[name]]*2


def overview():
    raw = (OUT/'overview.raw').read_bytes()
    if len(raw)!=WIDTH*37 or max(raw)>LIMIT:
        raise ValueError('Incomplete capture')
    upper = [raw[i:i+WIDTH] for i in range(0,len(raw),WIDTH)]
    return upper+upper[-2::-1]


def png(path,rows,palette='Lagoon',scale=10):
    # Nearest-neighbour enlargement preserves each individual board pixel.
    lut=colors(palette)
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    body=b''.join((b'\0'+b''.join(lut[v]*scale for v in row))*scale for row in rows)
    header=struct.pack('>IIBBBBB',WIDTH*scale,HEIGHT*scale,8,2,0,0,0)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+
                     chunk(b'IDAT',zlib.compress(body,9))+chunk(b'IEND',b''))


if __name__=='__main__':
    png(OUT/'MyCPU-Mandelbrot.png',overview())
