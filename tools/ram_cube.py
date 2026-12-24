"""Live cube viewer. Drag to send angle changes to the C program."""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from time import perf_counter
from cube_draw import render, W, H, BG, ICE, MINT
from PIL import ImageTk
from cube_link import Cube


class Window:
    def __init__(self,win,port):
        self.win=win
        win.title('MyCPU   /   3D rotation in C')
        win.configure(bg=BG)
        win.resizable(False,False)
        win.protocol('WM_DELETE_WINDOW',self.exit)
        self.canvas=tk.Canvas(win,width=W,height=H,highlightthickness=0,bg=BG,cursor='fleur')
        self.canvas.pack()
        self.tile=self.canvas.create_image(0,0,anchor='nw')
        bar=tk.Frame(win,bg=BG)
        bar.pack(fill='x',padx=16,pady=(0,14))
        def button(title,fn):
            widget=tk.Button(bar,text=title,bg='#203650',fg=ICE,relief='flat',bd=0,
                             font=('Segoe UI',10,'bold'),cursor='hand2',padx=9,pady=5,
                             takefocus=False,command=fn)
            widget.pack(side='left',padx=(0,6))
            return widget
        self.play=button('Pause',self.toggle)
        self.style=button('Wireframe',self.switch)
        self.rate=button('Speed  1x',self.speed)
        button('Exit to loader',lambda:self.exit())
        self.status=tk.Label(bar,bg=BG,fg=MINT,font=('Consolas',11),text='Compiling cube.c and loading RAM...')
        self.status.pack(side='right')
        self.mode='solid'
        self.factor=1
        self.board=None
        self.packet=None
        self.auto=True
        self.closing=False
        self.da=self.db=0
        self.pool=ThreadPoolExecutor(max_workers=1)
        self.job=self.pool.submit(Cube,port)
        self.frames=0
        self.start=None
        self.canvas.bind('<Button-1>',self.grab)
        self.canvas.bind('<B1-Motion>',self.drag)
        win.bind('<space>',lambda e:self.toggle())
        win.bind('<w>',lambda e:self.switch())
        win.bind('<Escape>',lambda e:self.exit())
        for key,a,b in [('Left',-3,0),('Right',3,0),('Up',0,3),('Down',0,-3)]:
            win.bind('<'+key+'>',lambda e,x=a,y=b:self.rotate(x,y))
        win.after(10,self.tick)

    def exit(self):
        self.closing=True

    def toggle(self):
        self.auto=not self.auto
        self.play.config(text='Pause' if self.auto else 'Spin')
        self.start=None
        if not self.auto:self.status.config(text='Drag or use arrow keys')

    def rotate(self,da,db):
        if self.auto:self.toggle()
        self.da+=da
        self.db+=db

    def grab(self,e):
        self.last=(e.x,e.y)
        self.rotate(0,0)

    def drag(self,e):
        x,y=self.last
        self.rotate(round((e.x-x)/2),round((y-e.y)/2))
        self.last=e.x,e.y

    def switch(self):
        self.mode='wire' if self.mode=='solid' else 'solid'
        self.style.config(text='Solid' if self.mode=='wire' else 'Wireframe')
        if self.packet:self.draw()

    def speed(self):
        self.factor={1:2,2:3,3:1}[self.factor]
        self.rate.config(text=f'Speed  {self.factor}x')

    def draw(self):
        picture=render(self.packet,self.mode,live=True)
        self.photo=ImageTk.PhotoImage(picture)
        self.canvas.itemconfigure(self.tile,image=self.photo)

    def tick(self):
        try:
            draw=False
            if self.job and self.job.done():
                task,self.job=self.job,None
                if self.board is None:
                    self.board=task.result()
                else:
                    self.packet=task.result()
                    draw=True
            if not self.job:
                if self.closing:
                    if self.board:self.board.close()
                    self.pool.shutdown(wait=False)
                    self.win.destroy()
                    return
                if self.board and (self.auto or self.da or self.db or self.packet is None):
                    a,b=(self.factor,self.factor//2) if self.auto else (self.da,self.db)
                    half=self.auto and self.factor%2==1
                    self.da=self.db=0
                    # Overlap painting the previous frame with the next UART exchange.
                    self.job=self.pool.submit(self.board.frame,a,b,half)
            if draw:
                self.draw()
                now=perf_counter()
                if self.start is None:
                    self.frames=0
                    self.start=now
                    print('Board frame',self.packet.hex(),flush=True)
                self.frames+=1
                if self.auto and now-self.start>=2:
                    fps=self.frames/(now-self.start)
                    self.status.config(text=f'MyCPU  {fps:.1f} fps   /   Drag to rotate')
                    if not hasattr(self,'reported'):
                        print('MyCPU fps',fps,flush=True)
                        self.reported=True
                    self.start=now
                    self.frames=0
        except Exception as exc:
            if self.board:self.board.uart.close()
            print(exc,flush=True)
            self.status.config(text='Connection failed. Check COM4 and reset.')
            self.pool.shutdown(wait=False)
            self.win.protocol('WM_DELETE_WINDOW',self.win.destroy)
            self.exit=self.win.destroy
            self.win.bind('<Escape>',lambda e:self.win.destroy())
            return
        self.win.after(1 if self.job else 8,self.tick)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',default='COM4')
    window=tk.Tk()
    Window(window,parser.parse_args().port)
    # Request fine timer resolution while the viewer is open on Windows.
    if sys.platform=='win32':
        from ctypes import windll
        timer=windll.winmm.timeBeginPeriod(1)==0
    try:
        window.mainloop()
    finally:
        if sys.platform=='win32' and timer:windll.winmm.timeEndPeriod(1)
