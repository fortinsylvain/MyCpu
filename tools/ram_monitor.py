"""MyCPU serial workbench. Run with --demo for an automatic hardware trace."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from monitor_link import Monitor, EXAMPLES

# Indexed by opcode. b/w = byte/word, r = signed displacement, i/j = immediate.
OPS = """? ? ? INCA LDX:j INCX JSR:w RTS STOP NOP LDA:x STA:x JRA:r SRLA SLLA JRNC:r
RRCA RCF SCF DECXL RRC:w SRL:w STX:w ORA:i XORA:i NOTA TEQX:j LDX:s LDA:y STA:y CLRX CMPA:w
DECA TEQA:i TEQA:w JRUGE:r PSHA POPA CLRA LDA:p ADCA:w ADDA:w LDA:w JNE:w JEQ:w CMPA:i ADCA:i ADDA:i
LDA:i STA:w JMP:w ANDA:i LDX:w JRNE:r""".split()


def decode(addr, data):
    while data:
        op = data[0]
        name, _, mode = (OPS[op] if op < len(OPS) else '?').partition(':')
        n = 1 + (2 if mode in ('j','w','y') else 1 if mode and mode != 'x' else 0)
        if name == '?' or n > len(data):
            name, mode, n = '.DB', '', 1
        value = int.from_bytes(data[1:n], 'big')
        operand = {'x':'(X)', 'w':f'${value:04X}', 'i':f'#${value:02X}',
                   'j':f'#${value:04X}', 's':f's.${value:02X}', 'p':f'(SP-${value:02X})',
                   'y':f'(${value:04X},X)', 'r':f'${(addr+2+value-256*(value>=128))&65535:04X}',
                   '':f'${op:02X}' if name == '.DB' else ''}[mode]
        yield addr, f'{addr:04X}  {data[:n].hex(" ").upper():8}  {name:5} {operand}'
        addr += n
        data = data[n:]


BG, PANEL, FG, DIM = '#0a1421','#122337','#e2edf8','#99b2c8'
MINT, GOLD, BLUE = '#57e7bf','#ffc571','#83bdff'
FONT = ('Consolas', 11)


class Console:
    def __init__(self, root, args):
        self.root, self.args = root, args
        self.link = None
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.auto = False
        self.demo = False
        self.cache = {}
        self.addr = 0x400
        self.code = 0x400
        self.steps = 0
        root.title('MyCPU   /   Serial monitor')
        root.configure(bg=BG, padx=14, pady=10)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.report_callback_exception = lambda typ, err, tb: self.error(err)
        def row(parent=root):
            widget = tk.Frame(parent, bg=BG)
            widget.pack(fill='x', pady=3)
            return widget
        def label(parent, value, color=DIM, size=10):
            w = tk.Label(parent, text=value, bg=BG, fg=color, font=('Segoe UI',size,'bold'))
            w.pack(side='left', padx=(0,10))
            return w
        def btn(parent, title, action, bright=False):
            w = tk.Button(parent, text=title, command=action, relief='flat', bd=0,
                          bg=MINT if bright else '#223953', fg=BG if bright else FG,
                          activebackground=BLUE, cursor='hand2', padx=9, pady=4,
                          font=('Segoe UI',10,'bold'))
            w.pack(side='left', padx=(0,5))
            return w
        def entry(parent, width):
            e = tk.Entry(parent, width=width, bg=PANEL, fg=FG, insertbackground=FG,
                         relief='flat', font=FONT)
            e.pack(side='left', padx=(0,6), ipady=4)
            return e
        def screen(parent, width, height):
            t = tk.Text(parent, width=width, height=height, bg=PANEL, fg=FG, font=FONT,
                        relief='flat', padx=10, pady=8, wrap='none', spacing1=2, state='disabled')
            t.pack(fill='both', expand=True)
            for tag, color in [('addr',BLUE), ('dim',DIM), ('hot',GOLD), ('pc',MINT)]:
                t.tag_config(tag, foreground=color)
            return t
        head = row()
        label(head,'MyCPU',MINT,18)
        label(head,'SERIAL MONITOR   /   '+args.port+'   ·   19200',DIM)
        self.status = label(head,'Connecting…',GOLD,11)
        bar = row()
        btn(bar,'Load .bin',self.choose)
        btn(bar,'Fibonacci demo',self.start_demo)
        self.runbtn = btn(bar,'Run   F5',self.run,True)
        self.autobtn = btn(bar,'Auto trace',self.toggle)
        btn(bar,'Refresh   F6',self.refresh)
        btn(bar,'Return to loader',self.close)
        self.reg = label(row(),'Waiting for hardware',FG,11)
        main = row()
        left = tk.Frame(main,bg=BG)
        left.pack(side='left',padx=(0,12))
        right = tk.Frame(main,bg=BG)
        right.pack(side='left',fill='both',expand=True)
        nav = row(left)
        label(nav,'MEMORY',BLUE)
        self.location = entry(nav,5)
        self.location.bind('<Return>',lambda e:self.jump())
        btn(nav,'Go',self.jump)
        btn(nav,'−80',lambda:self.page(-128))
        btn(nav,'+80',lambda:self.page(128))
        btn(nav,'RAM',lambda:self.page(0,0x400))
        btn(nav,'ROM',lambda:self.page(0,0x8000))
        btn(nav,'Edit byte',self.edit)
        self.hex = screen(left,71,10)
        self.hex.bind('<Double-Button-1>',self.hit)
        nav = row(right)
        label(nav,'DISASSEMBLY',BLUE)
        btn(nav,'At memory',self.at_memory)
        btn(nav,'At PC',self.at_pc)
        self.asm = screen(right,34,10)
        lower = row()
        left = tk.Frame(lower,bg=BG)
        left.pack(side='left',padx=(0,12))
        right = tk.Frame(lower,bg=BG)
        right.pack(side='left',fill='both',expand=True)
        label(row(left),'CHECKPOINT HISTORY   /   HEX',BLUE)
        self.trace = screen(left,52,6)
        label(row(right),'SERIAL OUTPUT   /   ASCII',BLUE)
        self.term = screen(right,53,6)
        foot = row()
        label(foot,'Send ASCII while running')
        self.input = entry(foot,28)
        self.input.bind('<Return>',lambda e:self.send())
        btn(foot,'Send',self.send)
        self.note = label(foot,'',GOLD)
        label(row(),'Double-click a hex byte to edit.   Gold = changed byte    •    Green = resume address    •    F5 continues to the next JSR $1603 or RTS.',DIM,9)
        root.bind('<F5>',lambda e:self.run())
        root.bind('<F6>',lambda e:self.refresh())
        self.setaddr(0x400)
        self.job(self.connect, self.ready, 'Uploading monitor to RAM…')
        root.after(35,self.tick)

    def connect(self):
        self.link = Monitor(self.args.port)
        self.link.boot()

    def ready(self):
        if self.args.demo:
            self.start_demo()
        else:
            self.refresh()

    def job(self, task, done, msg):
        self.status.config(text=msg)
        self.done = done
        self.future = self.worker.submit(task)

    def error(self, err):
        self.automatic(False)
        self.status.config(text=str(err)[:64],fg=GOLD)
        print('Monitor:',err,flush=True)
        if isinstance(err,OSError) and self.link:
            self.link.state = 'fault'

    def tick(self):
        try:
            if self.future and self.future.done():
                f,self.future = self.future,None
                f.result()
                self.done()
            elif not self.future and self.link and self.link.state == 'running':
                m = self.link
                before = bytes(m.output)
                m.poll()
                if before != m.output:
                    self.replace(self.term,m.output.decode('ascii','replace').replace('\r',''))
                if m.state != 'running':
                    self.stopped()
        except Exception as err:
            self.error(err)
        self.root.after(35,self.tick)

    def idle(self):
        return not self.future and self.link and self.link.state in ('paused','ready','returned')

    def replace(self,t,value):
        t.config(state='normal')
        t.delete('1.0','end')
        t.insert('end',value)
        t.see('end')
        t.config(state='disabled')

    def setaddr(self,addr):
        self.addr=addr
        self.location.delete(0,'end')
        self.location.insert(0,f'{addr:04X}')

    def jump(self):
        self.page(0,int(self.location.get().lstrip('$'),16))

    def page(self,delta,addr=None):
        if not self.idle(): return
        addr = self.addr+delta if addr is None else addr
        if not (0<=addr<0x1800 or 0x8000<=addr<=0xffff):
            raise ValueError('Choose RAM 0000–17FF or ROM 8000–FFFF')
        self.setaddr(min(addr,0x1780 if addr<0x1800 else 0xff80))
        self.refresh()

    def at_memory(self):
        if self.idle():
            self.code=self.addr
            self.refresh()

    def at_pc(self):
        if self.idle():
            self.code=(self.link.regs and self.link.regs[-1]) or 0x400
            self.refresh()

    def refresh(self):
        if not self.idle(): return
        m=self.link
        self.status.config(text=m.state.upper()+'   /   '+getattr(self,'name','Monitor'),fg=MINT)
        raw=m.read(self.addr,128)
        t=self.hex
        t.config(state='normal')
        t.delete('1.0','end')
        t.insert('end','      '+''.join(f'{i:02X} ' for i in range(16))+' ASCII\n','dim')
        for i in range(0,128,16):
            t.insert('end',f'{self.addr+i:04X}  ','addr')
            for j,b in enumerate(raw[i:i+16]):
                a=self.addr+i+j
                tag='hot' if self.cache.get(a,b)!=b else ''
                t.insert('end',f'{b:02X} ',tag)
                self.cache[a]=b
            t.insert('end',' '+''.join(chr(b) if 32<=b<=126 else '.' for b in raw[i:i+16])+'\n','dim')
        t.config(state='disabled')
        pc=m.regs[-1] if m.regs else None
        t=self.asm
        t.config(state='normal')
        t.delete('1.0','end')
        end=0x1800 if self.code<0x1800 else 0x10000
        code=m.read(self.code,min(32,end-self.code))
        for i,(a,line) in enumerate(decode(self.code,code)):
            if i>=10: break
            t.insert('end',('> ' if a==pc else '  ')+line+('\n' if i<9 else ''),'pc' if a==pc else '')
        t.config(state='disabled')
        if not m.regs:
            self.reg.config(text='Load a RAM binary at $0400 or try the Fibonacci demo.')
        self.runbtn.config(text='Continue   F5' if m.state=='paused' else 'Run   F5')

    def hit(self,event):
        row,col=map(int,self.hex.index(f'@{event.x},{event.y}').split('.'))
        if 2<=row<=9 and 6<=col<54:
            self.edit(self.addr+16*(row-2)+(col-6)//3)
        return 'break'

    def edit(self,addr=None):
        if not self.idle(): return
        self.automatic(False)
        if addr is None:
            value=simpledialog.askstring('RAM edit','Address in hex (0010–00FF, 0300–15FF)',initialvalue=self.location.get())
            if not value: return
            addr=int(value,16)
        if not (0x10<=addr<0x100 or 0x300<=addr<0x1600):
            raise ValueError('Only RAM 0010–00FF and 0300–15FF is editable.')
        old=self.link.read(addr,1)[0]
        value=simpledialog.askstring('Write RAM',f'${addr:04X} contains {old:02X}. New hex byte?')
        if not value: return
        self.link.write(addr,bytes([int(value,16)]))
        self.refresh()
        self.note.config(text=f'Verified ${addr:04X}')

    def choose(self):
        if not self.idle() or self.link.state=='paused': return
        path=filedialog.askopenfilename(initialdir=EXAMPLES,filetypes=[('RAM binary','*.bin')])
        if path: self.load(Path(path),False)

    def start_demo(self):
        if self.idle() and self.link.state!='paused':
            self.load(EXAMPLES/'RamTrace.bin',True)

    def load(self,path,demo):
        data=path.read_bytes()
        self.demo=demo
        self.automatic(False)
        def loaded():
            self.name=path.name
            self.steps=0
            self.code=0x400
            self.setaddr(0x300 if demo else 0x400)
            self.replace(self.trace,'')
            self.replace(self.term,'')
            self.refresh()
            if demo:
                self.automatic(True)
                self.run()
        def transfer():
            self.link.load(data)
            if demo:
                self.link.write(0x310,bytes(16))
        self.job(transfer,loaded,'Loading and verifying '+path.name)

    def run(self):
        if not self.idle(): return
        if self.link.state!='paused':
            self.steps=0
            self.link.output.clear()
            self.replace(self.term,'')
        self.link.run()
        self.status.config(text='RUNNING   /   '+self.name,fg=GOLD)

    def automatic(self,value):
        self.auto=value
        self.autobtn.config(text='Pause trace' if value else 'Auto trace')

    def toggle(self):
        if self.future or not self.link or not self.link.loaded: return
        self.automatic(not self.auto)
        if self.auto: self.run()

    def stopped(self):
        a,x,e,c,sp,pc=self.link.regs
        if pc is not None:
            self.steps+=1
            self.code=pc
        else:
            self.automatic(False)
            self.code=0x400
        pos=f'{pc:04X}' if pc is not None else 'RTS '
        stats=f'A {a:02X}    X {x:04X}    E {e}    C {c}    SP {sp:02X}'
        self.reg.config(text=f'RESUME   {pos}      {stats}      /      {self.steps} checkpoints')
        line=f'{self.steps:03}  {pos}  {stats}'
        print(line,flush=True)
        self.replace(self.trace,(self.trace.get('1.0','end-1c')+'\n'+line)[-4096:])
        self.refresh()
        if self.auto:
            self.root.after(420,lambda:self.run() if self.auto and self.link.state=='paused' else None)

    def send(self):
        if self.link and self.link.state=='running':
            data=self.input.get().encode('ascii')
            if len(data)>16: raise ValueError('Send at most 16 ASCII bytes at a time.')
            self.link.port.write(data)
            self.input.delete(0,'end')

    def close(self):
        if self.future: return
        if self.link and self.link.state=='running':
            if not messagebox.askyesno('Program running','Disconnect while the CPU is running? You will need to reset MyCPU to return to the loader.'):
                return
        try:
            if self.link: self.link.quit()
        finally:
            if self.link: self.link.port.close()
            self.worker.shutdown(wait=False)
            self.root.destroy()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', default='COM4')
    parser.add_argument('--demo', action='store_true')
    root=tk.Tk()
    Console(root,parser.parse_args())
    root.mainloop()
