"""Launch the MyCPU scientific calculator. The four basic operations run on COM4."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from queue import SimpleQueue
import time
import tkinter as tk

from float_link import Calculator, decode, encode
from ram_float import Keypad, BG, MINT, AMBER, INK, MUTED, SIGNS
from science_math import Science

FUNCTIONS = {'sin':'sin','cos':'cos','tan':'tan','√x':'sqrt','x²':'square',
             '1/x':'inv','ln':'ln','log':'log','eˣ':'exp','10ˣ':'pow10'}
CONSTANTS = {'π':'3.1415927','e':'2.7182818'}


class Scientific(Keypad):
    def extra_keys(self, keys):
        # Use the original keypad's number editing, history and serial link.
        self.win.title('MyCPU   /   Scientific calculator')
        header = self.win.winfo_children()[0]
        header.winfo_children()[0].config(text='MyCPU    /    SCIENTIFIC')
        self.degrees = True
        self.memory = '0'
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.events = SimpleQueue()
        self.busy = False
        self.closing = False
        self.buttons = {}
        names = ['DEG','π','e','sin','cos','tan','√x','x²','1/x','ln','log','eˣ','10ˣ','MS','MR']
        for i,key in enumerate(names):
            btn = tk.Button(keys,text=key,font=('Segoe UI',13,'bold'),width=5,
                            bg='#1b3547',fg=MINT if key in FUNCTIONS else AMBER,
                            relief='flat',bd=0,cursor='hand2',takefocus=False,
                            activebackground=MINT,activeforeground=BG,
                            command=lambda k=key:self.press(k))
            btn.grid(row=i//3,column=4+i%3,padx=(10 if i%3==0 else 3,3),pady=3,sticky='nsew')
            self.buttons[key]=btn
        self.mode = tk.Label(self.win,text='DEGREES    •    Enter a value, then select a function',
                             anchor='w',bg=BG,fg=MUTED,font=('Segoe UI',10))
        self.mode.pack(fill='x',pady=(7,0))

    def connect(self, port):
        try:
            self.board = Calculator(port)
            self.entry,self.fresh = '2',False
            self.press('√x')
        except OSError as err:
            self.fail(err)

    def recall(self,event):
        if not self.busy:
            super().recall(event)
            self.render()

    def press(self,key):
        if self.busy or not self.board: return
        try:
            if key == 'DEG':
                self.degrees = not self.degrees
                self.buttons[key].config(text='DEG' if self.degrees else 'RAD')
                self.mode.config(text=('DEGREES' if self.degrees else 'RADIANS')+
                                 '    •    Enter a value, then select a function')
            elif key=='MS':
                encode(self.entry)
                self.memory=self.entry
                self.status.config(text='Stored in memory    /    '+self.memory,fg=MINT)
            elif key=='MR' or key in CONSTANTS:
                self.entry=self.memory if key=='MR' else CONSTANTS[key]
                self.fresh=not self.op
                self.render()
            elif key in FUNCTIONS:
                if self.op and self.fresh:
                    raise ValueError('Enter the second operand first')
                encode(self.entry)
                fn=FUNCTIONS[key]
                unit=(' deg' if self.degrees else ' rad') if fn in ('sin','cos','tan') else ''
                self.expr=f'{fn}({self.entry}{unit})'
                self.busy=True
                self.started=time.perf_counter()
                self.status.config(text='Computing on MyCPU…',fg=MINT)
                self.render(self.expr)
                # Serial calls block. One worker owns the port until the
                # whole function completes, while Tk handles screen updates.
                self.future=self.worker.submit(self.compute,fn,self.entry,self.degrees)
                self.win.after(40,self.poll)
            else:
                super().press(key)
        except ValueError as err:
            self.status.config(text=str(err),fg=AMBER)

    def compute(self,fn,text,degrees):
        def progress(n,op):
            self.events.put((n,op))
        engine=Science(self.board,progress)
        self.board.lcd('MyCPU Scientific',fn+' ...')
        try:
            value=decode(encode(engine.calculate(fn,text,degrees)))
        except (ValueError,ArithmeticError) as err:
            self.board.lcd(fn,'Input error' if isinstance(err,ValueError) else str(err))
            raise
        self.board.lcd(self.expr if len(self.expr)<=16 else 'MyCPU '+fn,value.rjust(16))
        return value,engine.steps

    def poll(self):
        while not self.events.empty():
            count,op=self.events.get()
            self.status.config(text=f'MyCPU    /    Step {count}    •    {SIGNS[op]}    •    {self.expr}')
        if not self.future.done():
            self.win.after(40,self.poll)
            return
        self.busy=False
        try:
            value,steps=self.future.result()
            elapsed=time.perf_counter()-self.started
            print(f'{self.expr} = {value}  ({steps} operations, {elapsed:.2f}s)',flush=True)
            self.entry=value
            # In 2 + sqrt(9), keep the pending addition until equals.
            self.fresh=not self.op
            self.history.insert(0,value)
            self.tape.insert(0,f'{self.expr} = {value}')
            self.tape.yview_moveto(0)
            self.render(None if self.op else self.expr+' =')
            self.status.config(text=f'{steps} MyCPU operations    /    {elapsed:.2f} s including LCD updates',fg=MINT)
        except (ArithmeticError,ValueError) as err:
            self.status.config(text=str(err),fg=AMBER)
            self.render()
        except OSError as err:
            self.fail(err)
            return
        if self.closing: self.close()

    def close(self):
        if self.busy:
            self.closing=True
            self.mode.config(text='Finishing the current operation before returning to the loader…')
            return
        self.worker.shutdown(wait=False)
        super().close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',default='COM4')
    root=tk.Tk()
    Scientific(root,parser.parse_args().port)
    root.mainloop()
