"""Draw only from the eight vertices received from the hardware."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
from PIL import Image, ImageDraw, ImageFont
from functools import lru_cache

W,H=760,460
BG='#081423'
ICE='#d6edf5'
MINT='#53efcf'
LOW='#819eb9'
GOLD='#ffbb6d'
# Opposite faces have complementary colours. Corner bits identify X, Y, Z.
FACES=[((0,2,6,4),'#287de6'),((1,3,7,5),'#fa8749'),
       ((0,1,5,4),'#7d63ea'),((2,3,7,6),'#18d1bc'),
       ((0,1,3,2),'#ec496d'),((4,5,7,6),'#32b5ed')]


@lru_cache(None)
def font(name,size):
    return ImageFont.truetype('C:/Windows/Fonts/'+name+'.ttf',size)


def shade(color,v):
    return tuple(int(int(color[i:i+2],16)*v) for i in (1,3,5))


def render(packet,mode='solid',scale=2,*,live=False):
    s=scale
    img=Image.new('RGB',(W*s,H*s),BG)
    d=ImageDraw.Draw(img)
    def pt(p):return tuple(round(v*s) for v in p)
    def text(x,y,value,size,color=ICE,face='consola'):
        d.text(pt((x,y)),value,font=font(face,size*s),fill=color,anchor='lt')
    def line(points,color,width=1):
        d.line([pt(p) for p in points],color,max(1,round(width*s)),joint='curve')
    def dot(p,r,color):
        x,y=p
        d.ellipse((*pt((x-r,y-r)),*pt((x+r,y+r))),fill=color)
    for x in range(22,443,20):
        for y in range(20,445,20):
            dot((x,y),.8,'#21384d')
    line([(462,22),(462,438)],'#233950')
    for x,y,dx,dy in [(22,20,1,1),(442,20,-1,1),(22,440,1,-1),(442,440,-1,-1)]:
        line([(x+dx*12,y),(x,y),(x,y+dy*12)],'#52708e',1.5)
    vertices=[tuple(packet[i:i+3]) for i in range(3,27,3)]
    points=[(232+(x-128)*1.92,230-(y-128)*1.92) for x,y,z in vertices]
    # Edge endpoints differ by exactly one bit. Draw the far edges first.
    edges=[(i,i^b) for i in range(8) for b in (1,2,4) if not i&b]
    for i,j in edges:
        line([points[i],points[j]],'#2b536b',1.5)
    near=set()
    for face,color in sorted(FACES,key=lambda f:sum(vertices[i][2] for i in f[0])):
        depth=sum(vertices[i][2] for i in face)/4-128
        if depth<=0:continue
        near.update(face)
        corners=[points[i] for i in face]
        if mode!='wire':
            d.polygon([pt(p) for p in corners],shade(color,min(1,.55+depth/145)))
        line(corners+corners[:1],ICE if mode=='solid' else MINT,1.4 if mode=='solid' else 2.5)
    for i in sorted(near):dot(points[i],2.5,ICE)
    dot(points[7],5,BG)
    dot(points[7],3.4,GOLD)
    text(490,32,'MyCPU',32,MINT,'segoeuib')
    text(490,79,'3D rotation in C',23,ICE,'segoeuib')
    text(490,118,'1-bit ALU   /   8-bit data',14,LOW)
    line([(490,150),(730,150)],'#233950')
    text(490,166,'YAW   %02X     PITCH   %02X.%X'%(packet[0],packet[1],8*packet[2]),17,MINT)
    text(490,208,'VTX    X    Y    Z   HEX',15,LOW)
    for i,(x,y,z) in enumerate(vertices):
        text(490,236+i*23,f' {i}    {x:02X}   {y:02X}   {z:02X}',16,GOLD if i==7 else ICE)
    return img.resize((W,H),Image.Resampling.BOX if live else Image.Resampling.LANCZOS)


if __name__=='__main__':
    folder=ROOT/'captures/cube'
    data=(folder/'orbit.bin').read_bytes()
    if len(data)!=27*512:raise ValueError('Run check_cube.py to capture a full rotation')
    # Use every fourth hardware frame for a compact 10 fps preview.
    frames=[render(data[i:i+27]) for i in range(0,len(data),108)]
    frames[0].save(folder/'cube.png')
    frames[0].save(folder/'MyCPU-3D.gif',save_all=True,append_images=frames[1:],
                   duration=100,loop=0,optimize=False)
