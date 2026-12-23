"""Instruction-level smoke test of the assembled FIFO image. No hardware I/O."""
from pathlib import Path

rom = (Path(__file__).resolve().parents[1]/'opCodeAssembler/examples/MyCpu_UART16550_FIFO.bin').read_bytes()
assert len(rom)==32768 and rom[-2:]==bytes.fromhex('8000')

def run(data, fifo=0xc1, lcr=3, error=0, *, following=None):
    repeat=following is not None
    image=rom
    if repeat:
        image=(Path(__file__).resolve().parents[1]/'opCodeAssembler/examples/MyCpu_UART16550_FIFO_Repeat.bin').read_bytes()
        assert len(image)==32768 and image[-2:]==bytes.fromhex('8000')
    m=bytearray(32768)+image
    stack=[]
    pc=0x8000
    a=x=z=ge=cursor=reads=0
    lcd=bytearray(b' '*128)
    writes=[]
    reports=idle=started=0
    for step in range(100000+25000*len(following or [])):
        old=pc
        op=m[pc]
        pc+=1
        if op in (4,6,0x2a,0x2b,0x2c,0x31,0x32):
            arg=m[pc]*256+m[pc+1]
            pc+=2
        elif op in (0x21,0x23,0x2d,0x2f,0x30,0x33):
            arg=m[pc]
            pc+=1
        if op==4:x=arg
        elif op==5:x+=1
        elif op==6:stack.append(pc);pc=arg
        elif op==7:pc=stack.pop()
        elif op==10:a=m[x]
        elif op==11:m[x]=a
        elif op==13:a>>=1
        elif op==3:a=(a+1)&255
        elif op==0x20:a=(a-1)&255;z=a==0
        elif op==0x21:z=a==arg
        elif op==0x23:pc+=arg if ge else 0
        elif op==0x26:a=0
        elif op==0x2a:
            if arg==0x7402:a=fifo
            elif arg==0x7403:a=lcr
            elif arg==0x7405:
                if not reports:assert lcd[:14]==b'RX READY 19200'
                if idle:
                    assert lcd[:16]==first and lcd[64:80]==second
                    assert m[0x201]==reads and m[0x202]==error
                    idle-=1
                    if idle:
                        a=0x60
                        continue
                    if reports>len(following):break
                    data,error=following[reports-1]
                    reads=0
                    started=step
                a=0x60 | int(reads<len(data)) | (error if not reads else 0)
                if not data:return
            elif arg==0x7400:
                assert step-started>16000 and reads<len(data)
                a=data[reads]
                reads+=1
            else:a=m[arg]
        elif op==0x2b:pc=arg if not z else pc
        elif op==0x2c:pc=arg if z else pc
        elif op==0x2d:ge=a>=arg
        elif op==0x2f:a=(a+arg)&255
        elif op==0x30:a=arg
        elif op==0x31:
            if arg==0x7c00:cursor=0 if a<128 else a&127
            elif arg==0x7c01:lcd[cursor]=a;cursor+=1
            elif 0x7400<=arg<=0x7407:writes.append((arg&7,a))
            elif repeat and arg==0x208 and reads:
                reports+=1
                assert a==reports%256 and not stack
                m[arg]=a
                assert reads==len(data)==m[0x201] and m[0x211:0x211+2*reads:2]==data
                first=f'RX:{reads:02X} E:{error:02X} F:C0 '.encode()
                second=data.ljust(16,b' ')
                assert lcd[:16]==first and lcd[64:80]==second
                idle=5
            else:m[arg]=a
        elif op==0x32:
            if old==arg:break
            pc=arg
        elif op==0x33:a&=arg
        else:raise ValueError((hex(old),hex(op)))
    else:raise AssertionError('No halt loop')
    assert writes==[(3,128),(0,6),(1,0),(3,3),(1,0),(2,7)]
    if fifo&192!=192:assert lcd.startswith(b'FIFO CHECK FAIL')
    elif lcr!=3:assert lcd.startswith(b'LCR CHECK FAIL')
    else:
        if repeat:assert reports==1+len(following)
        assert reads==len(data)==m[0x201] and m[0x211:0x211+2*reads:2]==data
        assert lcd[:15]==f'RX:{reads:02X} E:{error:02X} F:C0'.encode()
        assert lcd[64:64+reads]==data
    print(lcd[:16].decode(),lcd[64:80].decode())

if __name__=='__main__':
    for count in (0,1,12,16):run(b'ABCDEFGHIJKLMNOP'[:count])
    run(b'A',error=2)
    run(b'A',fifo=1)
    run(b'A',lcr=128)
    run(b'A',fifo=1,following=[])
    run(b'A',lcr=128,following=[])
    run(b'ABCDEFGHIJKL',following=[(b'ABCDEFGHIJKLMNOP',2),(b'B',0),
                                   (b'ABCDEFGHIJKL',0)]*86)
