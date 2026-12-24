"""Interactive MyCPU Mandelbrot display. No fractal calculation on the PC."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from time import perf_counter
import tkinter as tk

from mandel_image import OUT, WIDTH, HEIGHT, OVERVIEW, LIMIT, PALETTES, colors, overview, png
from mandel_link import Mandel

BG, FG, DIM, AQUA = '#091425','#e4effd','#a2b8d0','#63e2cb'


class Viewer:
    def __init__(self,win,port):
        self.win=win
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.board=None
        self.closing=False
        self.paused=False
        self.future=None
        self.view=OVERVIEW
        self.pending=None
        self.palette='Lagoon'
        self.todo=[]
        self.rows=[None]*HEIGHT
        self.scale=max(3,min(10,(win.winfo_screenheight()-240)//HEIGHT,
                             (win.winfo_screenwidth()-80)//WIDTH))
        win.title('MyCPU   /   Mandelbrot explorer')
        win.configure(bg=BG,padx=14,pady=10)
        win.resizable(False,False)
        win.protocol('WM_DELETE_WINDOW',self.close)
        def label(parent,value,color=FG,size=10):
            return tk.Label(parent,text=value,bg=BG,fg=color,font=('Segoe UI',size,'bold'),anchor='w')
        top=tk.Frame(win,bg=BG)
        top.pack(fill='x',pady=(0,8))
        label(top,'MyCPU',AQUA,16).pack(side='left')
        label(top,'    Mandelbrot',FG,16).pack(side='left')
        label(top,f'{port}    /    104 × 73    /    24 iterations',DIM).pack(side='right')
        self.canvas=tk.Canvas(win,width=WIDTH*self.scale,height=HEIGHT*self.scale,
                              highlightthickness=0,bg='#111f33',cursor='crosshair')
        self.canvas.pack()
        self.item=self.canvas.create_image(0,0,anchor='nw')
        self.canvas.bind('<Button-1>',self.zoom)
        self.canvas.bind('<Button-3>',lambda e:self.home())
        self.canvas.bind('<Motion>',self.position)
        self.info=label(win,'Connecting to MyCPU…',AQUA)
        self.info.pack(fill='x',pady=(5,0))
        self.coords=label(win,'Click to zoom    /    Right-click for overview',DIM)
        self.coords.pack(fill='x')
        bar=tk.Frame(win,bg=BG)
        bar.pack(fill='x',pady=(6,0))
        def button(title,action):
            widget=tk.Button(bar,text=title,command=action,relief='flat',bd=0,
                             font=('Segoe UI',10,'bold'),bg='#203651',fg=FG,
                             activebackground=AQUA,padx=9,pady=5,cursor='hand2')
            widget.pack(side='left',padx=(0,5))
            return widget
        button('Overview',self.home)
        button('Render again',lambda:self.request(self.view))
        self.pause_button=button('Pause',self.pause)
        self.color_button=button('Lagoon',self.recolor)
        self.save_button=button('Save PNG',self.save)
        button('Exit to loader',self.close)
        win.bind('<Escape>',lambda e:self.close())
        self.cached=None
        try:
            self.cached=overview()
            self.rows=self.cached.copy()
        except (OSError,ValueError):
            pass
        self.paint()
        self.start('connect',Mandel,port)
        win.after(40,self.tick)

    def start(self,kind,fn,*args):
        self.kind=kind
        self.future=self.pool.submit(fn,*args)

    def paint(self):
        lut=['#'+c.hex() for c in colors(self.palette)]
        image=tk.PhotoImage(width=WIDTH,height=HEIGHT)
        # During interlacing, fill unseen rows with the preceding sample.
        # Only completed renders can be exported.
        last=['#111f33']*WIDTH
        lines=[]
        for row in self.rows:
            if row is not None: last=[lut[n] for n in row]
            lines.append('{'+' '.join(last)+'}')
        image.put(' '.join(lines))
        self.image=image.zoom(self.scale)
        self.canvas.itemconfig(self.item,image=self.image)
        self.save_button.config(state='normal' if None not in self.rows else 'disabled')

    def position(self,event):
        x,y,s=self.view
        a=x+(event.x//self.scale-WIDTH//2)*s
        b=y+(HEIGHT//2-event.y//self.scale)*s
        self.coords.config(text=f'{a/256:+.5f}  {b/256:+.5f}i     /     Click to zoom    •    Right-click for overview')

    def zoom(self,event):
        x,y,s=self.view
        if s==1:
            self.coords.config(text='Maximum zoom    /    One pixel equals 1/256. Right-click for overview.')
            return
        self.request((x+(event.x//self.scale-WIDTH//2)*s,
                      y+(HEIGHT//2-event.y//self.scale)*s,s//2))

    def home(self):
        self.request(OVERVIEW,True)

    def request(self,view,cache=False):
        # Wait for a complete scanline before sending another request.
        self.pending=(view,cache)
        self.paused=False
        self.pause_button.config(text='Pause')
        self.info.config(text='Waiting for the current UART transaction…')

    def begin(self,view,cache):
        self.view=view
        self.todo=[]
        if cache and self.cached:
            self.rows=self.cached.copy()
            self.info.config(text='Overview    /    Saved hardware render    /    Click a detail to zoom')
        else:
            self.rows=[None]*HEIGHT
            # Interlace the image to show the whole silhouette early.
            h=37 if view[1]==0 else HEIGHT
            self.todo=[i for offset,stride in [(0,4),(2,4),(1,2)] for i in range(offset,h,stride)]
            self.total=h
            self.started=perf_counter()
            self.info.config(text='Rendering on MyCPU…')
        self.paint()

    def pause(self):
        if self.todo or (self.future and self.kind=='row'):
            self.paused=not self.paused
            self.pause_button.config(text='Resume' if self.paused else 'Pause')

    def recolor(self):
        names=list(PALETTES)
        self.palette=names[(names.index(self.palette)+1)%len(names)]
        self.color_button.config(text=self.palette)
        self.paint()

    def save(self):
        OUT.mkdir(exist_ok=True,parents=True)
        path=OUT/datetime.now().strftime('MyCPU-%Y%m%d-%H%M%S-%f.png')
        png(path,self.rows,self.palette)
        self.info.config(text='Saved    /    captures/mandelbrot/'+path.name)

    def complete(self,result):
        if self.kind=='connect':
            self.board=result
            if not self.pending: self.begin(OVERVIEW,True)
        elif self.kind=='row':
            self.rows[self.index]=result
            if self.view[1]==0: self.rows[HEIGHT-1-self.index]=result
            self.paint()
            elapsed=perf_counter()-self.started
            self.info.config(text=f'{8//self.view[2]}×     /     {self.total-len(self.todo)} of {self.total} hardware rows     /     {elapsed:.1f} s')
            if not self.todo:
                print('Complete',self.view,round(elapsed,2),flush=True)
                if self.view==OVERVIEW: self.cached=self.rows.copy()

    def tick(self):
        try:
            if self.future and self.future.done():
                job,self.future=self.future,None
                self.complete(job.result())
            if not self.future:
                if self.closing:
                    if self.board: self.board.close()
                    self.pool.shutdown(wait=False)
                    self.win.destroy()
                    return
                if self.pending:
                    self.begin(*self.pending)
                    self.pending=None
                if self.board and self.todo and not self.paused:
                    self.index=self.todo.pop(0)
                    x,y,s=self.view
                    self.start('row',self.board.row,x-WIDTH//2*s,y+(HEIGHT//2-self.index)*s,s,WIDTH,LIMIT)
        except Exception as err:
            if self.board: self.board.port.close()
            self.board=None
            self.todo=[]
            self.info.config(text=str(err),fg='#ffba78')
            print(err,flush=True)
        self.win.after(40,self.tick)

    def close(self):
        self.closing=True
        self.info.config(text='Finishing scanline and returning to loader…')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',default='COM4')
    window=tk.Tk()
    Viewer(window,parser.parse_args().port)
    window.mainloop()
