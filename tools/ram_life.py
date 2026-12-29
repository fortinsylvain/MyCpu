"""Conway's Game of Life on MyCPU. Tk displays hardware updates and edits seeds."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import random
from time import perf_counter
import tkinter as tk
from life_link import Life, WIDTH, HEIGHT

BG, PANEL, DEAD = '#09141d', '#112531', '#172d39'
TEXT, MUTED, LIVE, BIRTH = '#ecf6f5', '#9db6c4', '#49dab9', '#ffcf79'
FADE = ['#1b3947','#204958','#276074','#398197']


def pattern(rows, x=None, y=None):
    if x is None: x=(WIDTH-max(map(len,rows)))//2
    if y is None: y=(HEIGHT-len(rows))//2
    return {(x+i,y+j) for j,row in enumerate(rows) for i,ch in enumerate(row) if ch=='#'}


def pulsar():
    # The eight arms of a period-three oscillator, reflected around its centre.
    cells=set()
    for a in (2,3,4):
        for b in (1,6):
            for dx,dy in ((a,b),(b,a)):
                for sx in (-1,1):
                    for sy in (-1,1):
                        cells.add((15+sx*dx,11+sy*dy))
    return cells


PRESETS = {
    'Pulsar':pulsar(),
    'Glider':pattern(['.#.','..#','###'],2,2),
    'Spaceship':pattern(['.####','#...#','....#','#..#.'],2,10),
    'R-pentomino':pattern(['.##','##.','.#.']),
    'Acorn':pattern(['.#.....','...#...','##..###']),
    'Beacon':pattern(['##..','##..','..##','..##']),
}



class Viewer:
    def __init__(self,win,port):
        self.win=win
        self.board=None
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.job=None
        self.deferred=None
        self.closing=False
        self.running=False
        self.dirty=True
        self.fault=False
        self.generation=0
        self.history={}
        self.seed=set()
        self.cells=set()
        self.trails={}
        self.born=set()
        self.paint=None
        self.delay=0
        self.due=0
        self.name='Pulsar'
        self.last_period=''
        win.title('MyCPU   /   Conway’s Game of Life')
        win.configure(bg=BG,padx=16,pady=12)
        win.resizable(False,False)
        win.protocol('WM_DELETE_WINDOW',self.close)
        self.size=max(13,min(26,(win.winfo_screenheight()-235)//HEIGHT,
                             (win.winfo_screenwidth()-310)//WIDTH))
        def label(parent,text,color=TEXT,size=10):
            return tk.Label(parent,text=text,bg=parent['bg'],fg=color,font=('Segoe UI',size,'bold'),anchor='w')
        def button(parent,text,fn,bright=False):
            return tk.Button(parent,text=text,command=fn,bg=LIVE if bright else '#203b4c',
                      fg=BG if bright else TEXT,bd=0,padx=10,pady=5,relief='flat',
                      cursor='hand2',activebackground=BIRTH,activeforeground=BG,
                      font=('Segoe UI',10,'bold'),takefocus=False)
        top=tk.Frame(win,bg=BG)
        top.pack(fill='x',pady=(0,10))
        label(top,'MyCPU',LIVE,17).pack(side='left')
        label(top,'   /   Game of Life',TEXT,17).pack(side='left')
        label(top,port+'    •    32 × 24    /    B3 S23',MUTED).pack(side='right')
        body=tk.Frame(win,bg=BG)
        body.pack(fill='x')
        self.canvas=tk.Canvas(body,width=WIDTH*self.size,height=HEIGHT*self.size,
                              bg=BG,highlightthickness=0,cursor='crosshair')
        self.canvas.pack(side='left',anchor='n')
        self.tiles={}
        for y in range(HEIGHT):
            for x in range(WIDTH):
                i,j=x*self.size,y*self.size
                self.tiles[x,y]=self.canvas.create_rectangle(i+1,j+1,i+self.size,j+self.size,
                                                              fill=DEAD,outline='')
        for key in ('1','3'):
            self.canvas.bind('<Button-'+key+'>',self.begin_draw)
            self.canvas.bind('<B'+key+'-Motion>',self.draw)
        side=tk.Frame(body,bg=PANEL,padx=12,pady=7)
        side.pack(side='right',fill='both',expand=True,padx=(12,0))
        label(side,'GENERATION',MUTED,9).pack(fill='x')
        self.counter=label(side,'000000',LIVE,21)
        self.counter.pack(fill='x')
        self.stats=label(side,'',TEXT,10)
        self.stats.pack(fill='x')
        self.cycle=label(side,'',BIRTH,10)
        self.cycle.pack(fill='x',pady=(0,5))
        label(side,'STARTING PATTERN',MUTED,9).pack(fill='x')
        group=tk.Frame(side,bg=PANEL)
        group.pack(pady=4)
        self.options={}
        for i,name in enumerate([*PRESETS,'Random','Clear']):
            b=button(group,name,lambda n=name:self.select(n))
            b.config(padx=4,pady=3,font=('Segoe UI',9,'bold'))
            b.grid(row=i//2,column=i%2,padx=2,pady=2,sticky='ew')
            self.options[name]=b
        label(side,'●  Newborn',BIRTH).pack(fill='x')
        label(side,'●  Survivor',LIVE).pack(fill='x')
        self.show_trails=tk.BooleanVar(value=True)
        tk.Checkbutton(side,text='Fading trails',variable=self.show_trails,command=self.render,
            bg=PANEL,fg=TEXT,selectcolor=BG,activebackground=PANEL,activeforeground=TEXT,
            font=('Segoe UI',10),takefocus=False).pack(anchor='w')
        controls=tk.Frame(win,bg=BG)
        controls.pack(fill='x',pady=(10,4))
        self.play=button(controls,'Run',self.toggle,True)
        self.play.config(width=8)
        self.play.pack(side='left')
        for name,fn in [('Step',self.single),('Restart',self.restart),('Speed: Max',self.speed)]:
            b=button(controls,name,fn)
            b.pack(side='left',padx=(5,0))
            if name.startswith('Speed'): self.rate=b
        button(controls,'Exit to loader',self.close).pack(side='right')
        self.status=label(win,'Loading RamLife into MyCPU…',LIVE)
        self.status.pack(fill='x')
        label(win,'Space  Run / pause     •     N  Step     •     R  Restart     •     Drag to draw or erase',MUTED,9).pack(fill='x')
        win.bind('<space>',lambda e:self.toggle())
        win.bind('<n>',lambda e:self.single())
        win.bind('<r>',lambda e:self.restart())
        win.bind('<Escape>',lambda e:self.close())
        self.select('Pulsar')
        self.submit('boot',Life,port)
        win.after(25,self.tick)

    def submit(self,kind,fn,*args):
        # Never issue another UART request before the current one completes.
        self.kind=kind
        self.started=perf_counter()
        self.job=self.pool.submit(fn,*args)

    def select(self,name):
        if self.closing: return
        if self.job:
            self.deferred=lambda:self.select(name)
            return
        self.name=name
        if name=='Random':
            self.seed={p for p in self.tiles if random.random()<.23}
        else:
            self.seed=PRESETS.get(name,set()).copy()
        self.restart()

    def restart(self):
        if self.closing: return
        if self.job:
            self.deferred=self.restart
            return
        self.cells=self.seed.copy()
        self.reset_trace()
        self.render()
        if self.board:
            self.status.config(text='Seed ready   /   Run or step to send it to MyCPU')

    def reset_trace(self):
        self.generation=0
        self.last_period=''
        self.history={frozenset(self.cells):0}
        self.trails.clear()
        self.born=set()
        self.dirty=True
        self.due=0

    def begin_draw(self,event):
        self.paint=None
        if self.closing: return
        self.running=False
        if self.job:
            self.deferred=lambda:self.begin_draw(event)
            return
        pos=(event.x//self.size,event.y//self.size)
        self.paint=event.num==1 and pos not in self.cells
        self.draw(event)

    def draw(self,event):
        if self.job or self.closing or self.paint is None: return
        p=event.x//self.size,event.y//self.size
        if p not in self.tiles: return
        if self.paint: self.cells.add(p)
        else: self.cells.discard(p)
        self.name='Custom'
        self.seed=self.cells.copy()
        self.reset_trace()
        self.render()
        self.status.config(text='Editing   /   Run or step to send the new seed')

    def toggle(self):
        if not self.board or self.closing or self.fault: return
        self.running=not self.running
        self.render()

    def speed(self):
        self.delay={0:.3,.3:1,1:0}[self.delay]
        self.rate.config(text='Speed: '+{0:'Max',.3:'Medium',1:'Slow'}[self.delay])

    def single(self):
        if self.closing or self.fault or not self.board: return
        self.running=False
        self.render()
        if self.job: return
        self.advance()

    def advance(self):
        # Editing replaces generation zero. Verify the full seed before S.
        if self.dirty:
            self.status.config(text='Verifying seed on MyCPU…')
            self.submit('seed',self.board.seed,self.cells.copy())
        else:
            self.submit('step',self.board.step)

    def update(self,cells):
        self.generation+=1
        self.born=cells-self.cells
        deaths=self.cells-cells
        self.trails={p:v-1 for p,v in self.trails.items() if v>1 and p not in cells}
        self.trails.update({p:len(FADE) for p in deaths})
        self.cells=cells
        # Detection is display-only. Each new grid comes from the board.
        key=frozenset(cells)
        period=self.generation-self.history.get(key,self.generation)
        self.last_period=('Extinct' if not cells else 'Still life' if period==1 else
                          f'Period {period}' if period else 'Evolving')
        if period==1 or not cells: self.running=False
        self.history[key]=self.generation
        if len(self.history)>128: del self.history[next(iter(self.history))]
        elapsed=perf_counter()-self.started
        self.status.config(text=f'{self.name}    /    +{len(self.born)} births    −{len(deaths)} deaths    /    {elapsed:.2f} s per generation')
        if self.generation<=3 or self.generation%100==0:
            print(self.name,self.generation,len(cells),self.last_period,flush=True)
        self.due=perf_counter()+self.delay
        self.render()

    def render(self):
        for p,tile in self.tiles.items():
            color=BIRTH if p in self.born else LIVE if p in self.cells else DEAD
            if p in self.trails and self.show_trails.get(): color=FADE[self.trails[p]-1]
            self.canvas.itemconfig(tile,fill=color)
        self.counter.config(text=f'{self.generation:06}')
        self.stats.config(text=f'{len(self.cells)} live cells')
        self.cycle.config(text=self.last_period or self.name)
        self.play.config(text='Pause' if self.running else 'Run')
        for name,b in self.options.items():
            b.config(fg=LIVE if name==self.name else TEXT)

    def tick(self):
        try:
            if self.job and self.job.done():
                job,self.job=self.job,None
                result=job.result()
                if self.kind=='boot':
                    self.board=result
                    self.running=True
                    self.render()
                elif self.kind=='seed':
                    self.dirty=False
                    if not self.closing and not self.deferred: self.advance()
                elif self.kind=='step':
                    self.update(result)
                elif self.kind=='quit':
                    self.pool.shutdown(wait=False)
                    self.win.destroy()
                    return
            if not self.job:
                if self.closing:
                    if self.board and not self.fault:
                        self.submit('quit',self.board.close)
                    else:
                        self.pool.shutdown(wait=False)
                        self.win.destroy()
                        return
                elif self.deferred:
                    action,self.deferred=self.deferred,None
                    action()
                elif self.running and perf_counter()>=self.due:
                    self.advance()
        except Exception as exc:
            self.running=False
            self.fault=True
            if self.board: self.board.port.close()
            self.status.config(text=str(exc),fg=BIRTH)
            print(exc,flush=True)
        self.win.after(25,self.tick)

    def close(self):
        self.running=False
        self.closing=True
        self.status.config(text='Finishing transfer and returning to the loader…')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',default='COM4')
    win=tk.Tk()
    Viewer(win,parser.parse_args().port)
    win.mainloop()
