"""Compile cube.c, load it into MyCPU, then request projected vertices."""
import serial
from mycc import COMPILER, build_tools, compile_ram
from upload import upload


class Cube:
    def __init__(self,port='COM4'):
        build_tools()
        image=compile_ram(COMPILER/'examples/cube.c',COMPILER/'bin/ram')
        self.uart=serial.Serial(None,19200,timeout=3,write_timeout=3)
        self.uart.port=port
        self.uart.dtr=self.uart.rts=False
        self.uart.open()
        try:
            self.uart.reset_input_buffer()
            upload(self.uart,image)
            if self.uart.read(1)!=b'C':
                raise IOError('No response from cube.c')
        except Exception:
            self.uart.close()
            raise
        self.a,self.b,self.half=24,14,0

    def frame(self,da,db,half=False):
        self.uart.write(bytes((2 if half else 1,da&255,db&255)))
        data=self.uart.read(27)
        carry,self.half=divmod(self.half+int(half),2)
        self.a,self.b=(self.a+da)&255,(self.b+db+carry)&255
        if len(data)!=27 or data[:3]!=bytes((self.a,self.b,self.half)):
            raise IOError('Lost frame synchronization on COM4')
        return data

    def close(self):
        try:
            self.uart.write(b'\0')
            if self.uart.read(1)!=b'\x04':
                raise IOError('Missing exit acknowledgement')
        finally:
            self.uart.close()
