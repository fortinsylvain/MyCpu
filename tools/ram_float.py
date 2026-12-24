"""A desktop keypad for RamFloat, with tap-to-reuse calculation history."""
import argparse
import time
import tkinter as tk
from tkinter import messagebox
from float_link import Calculator, encode

BG = '#142332'
INK = '#edf5f6'
MINT = '#70e3bc'
SLATE = '#263d51'
AMBER = '#ffbd70'
MUTED = '#aac2cf'
SIGNS = {'*':'×', '/':'÷', '-':'−', '+':'+'}


class Keypad:
    """Track the pending operation and the number being edited on screen."""
    def __init__(self, win, port):
        self.win = win
        self.board = None
        self.entry = '0'
        self.left = self.op = None
        # After an operator or result, the next digit starts a new number.
        # During editing, digits append to entry. left and op remember the
        # first operand and operator while the user enters the second one.
        self.fresh = True
        self.history = []
        win.title('MyCPU   /   Decimal calculator')
        win.configure(bg=BG, padx=16, pady=14)
        win.resizable(False, False)
        win.protocol('WM_DELETE_WINDOW', self.close)
        head = tk.Frame(win,bg=BG)
        head.pack(fill='x',pady=(0,12))
        tk.Label(head,text='MyCPU   /   DECIMAL  08',bg=BG,fg=INK,
                 font=('Segoe UI',13,'bold')).pack(side='left')
        tk.Label(head,text=port+'   •   RAM',bg=BG,fg=MINT,font=('Consolas',11)).pack(side='right')
        screen = tk.Frame(win,bg='#dbeedb',padx=10,pady=6)
        screen.pack(fill='x')
        self.expression = tk.Label(screen,bg='#dbeedb',fg='#405f56',anchor='e',
                                   font=('Consolas',12),width=32)
        self.expression.pack(fill='x')
        self.display = tk.Label(screen,bg='#dbeedb',fg='#13392f',anchor='e',
                                font=('Consolas',24,'bold'),width=17)
        self.display.pack(fill='x')
        self.status = tk.Label(win,text='Uploading calculator…',bg=BG,fg=MINT,
                               font=('Segoe UI',10),anchor='w')
        self.status.pack(fill='x',pady=5)
        keys = tk.Frame(win,bg=BG)
        keys.pack(fill='x')
        for i,key in enumerate(['AC','⌫','±','/','7','8','9','*','4','5','6','-',
                                '1','2','3','+','0','.','EXP','=']):
            color = MINT if key=='=' else '#355269' if key in SIGNS else SLATE
            fg = BG if key=='=' else AMBER if key in ('AC','⌫') else INK
            tk.Button(keys,text=SIGNS.get(key,key),font=('Segoe UI',14,'bold'),
                      width=5,pady=5,bg=color,fg=fg,bd=0,relief='flat',cursor='hand2',
                      takefocus=False,activebackground=MINT,activeforeground=BG,
                      command=lambda k=key:self.press(k)).grid(row=i//4,column=i%4,
                                                               padx=3,pady=3,sticky='ew')
        for i in range(4):
            keys.columnconfigure(i,weight=1)
        self.extra_keys(keys)
        tk.Label(win,text='HISTORY    /    Double-click a result to reuse it',bg=BG,
                 fg=MUTED,font=('Segoe UI',10),anchor='w').pack(fill='x',pady=(10,4))
        self.tape = tk.Listbox(win,width=42,height=5,bg='#0d1925',fg=INK,
                               font=('Consolas',10),bd=0,highlightthickness=0,
                               selectbackground=SLATE,selectforeground=MINT,takefocus=False)
        self.tape.pack(fill='x')
        self.tape.bind('<Double-1>',self.recall)
        win.bind('<KeyPress>',self.keyboard)
        self.render()
        # Let Tk draw the window before the serial upload starts.
        win.after(100,lambda:self.connect(port))

    def extra_keys(self, keys):
        """The scientific keypad adds columns beside the decimal keys."""

    def connect(self, port):
        try:
            self.board = Calculator(port)
            # The startup example follows the same path as pressing equals.
            self.left,self.op,self.entry,self.fresh = '355','/','113',False
            self.press('=')
        except OSError as exc:
            self.fail(exc)

    def render(self, expression=None):
        if expression is None:
            expression = f'{self.left} {SIGNS[self.op]}' if self.op else ''
        self.expression.config(text=expression)
        self.display.config(text=self.entry)

    def keyboard(self,event):
        # Translate key names into the same commands as the on-screen buttons.
        key = {'Return':'=', 'KP_Enter':'=', 'Escape':'AC','BackSpace':'⌫',
               'Delete':'AC','F9':'±','e':'EXP','E':'EXP'}.get(event.keysym,event.char)
        if key in ['AC','⌫','±','EXP'] or (key and key in '0123456789.+-*/='):
            self.press(key)
            return 'break'

    def recall(self,event):
        # Both lists are newest first. Recall the numeric value alone so it
        # can also serve as the second operand of a pending calculation.
        if not self.history: return
        self.entry = self.history[self.tape.nearest(event.y)]
        self.fresh = False
        self.render()

    def evaluate(self):
        """Calculate on MyCPU, then update the LCD, history and desktop."""
        expr = f'{self.left} {SIGNS[self.op]} {self.entry}'
        encode(self.entry)
        self.status.config(text='MyCPU is calculating…',fg=MINT)
        self.win.update_idletasks()
        # Time the request and reply separately from the two LCD transfers.
        start = time.perf_counter()
        value = self.board.calculate(self.left,self.op,self.entry)
        ms = (time.perf_counter()-start)*1000
        print(f'{expr} = {value}  {ms:.0f} ms', flush=True)
        # The physical display has only 16 columns per row.
        top = expr if len(expr)<=16 else 'MyCPU  '+self.op+'  RESULT'
        self.board.lcd(top,value.rjust(16))
        self.status.config(text=f'Hardware result    /    {ms:.0f} ms including serial transfer',fg=MINT)
        self.history.insert(0,value)
        self.tape.insert(0,f'{expr} = {value}' if len(expr+value)<38 else f'= {value}')
        self.tape.yview_moveto(0)
        self.entry,self.left,self.op,self.fresh = value,None,None,True
        self.render(expr+' =')

    def press(self,key):
        """Handle one command from either the keyboard or the keypad."""
        if not self.board: return
        try:
            if key=='AC':
                self.entry,self.left,self.op,self.fresh = '0',None,None,True
                self.board.lcd('MyCPU DECIMAL','0'.rjust(16))
                self.status.config(text='Ready    /    8 significant digits',fg=MINT)
            elif key=='⌫':
                if self.fresh: return
                self.entry = self.entry[:-1] or '0'
                if self.entry=='-': self.entry='0'
            elif key=='±' or (key in ('-','+') and not self.fresh and self.entry.endswith('E')):
                if self.fresh and self.op: self.entry='0'
                if 'E' in self.entry and not self.fresh:
                    # In scientific notation the exponent has its own sign.
                    # Changing 4.2E6 to 4.2E-6 leaves the mantissa unchanged.
                    mant,exp=self.entry.split('E')
                    exp = exp[1:] if exp.startswith('-') else '-'+exp.lstrip('+')
                    if key=='+': exp=exp.lstrip('-') or '0'
                    self.entry=mant+'E'+exp
                else:
                    self.entry=self.entry[1:] if self.entry.startswith('-') else '-'+self.entry
                self.fresh=False
            elif key in SIGNS or key=='=':
                # Immediate execution, like a pocket calculator. For 2 + 3 *
                # calculate 5 now, then use it as the left operand of *.
                # Two operators in a row simply replace the pending operator.
                if self.op and not self.fresh:
                    self.evaluate()
                    if key=='=': return
                if key=='=': return
                encode(self.entry)
                self.left,self.op,self.fresh=self.entry,key,True
            elif key=='EXP':
                if self.fresh and self.op: self.entry='1'
                if 'E' not in self.entry:
                    self.entry+='E'
                    self.fresh=False
            else:
                if self.fresh: self.entry='0'
                self.fresh=False
                if key=='.' and ('.' in self.entry or 'E' in self.entry): return
                if len(self.entry)>=16: return
                if self.entry in ('0','-0') and key!='.':
                    self.entry=self.entry[:-1]
                self.entry+=key
            self.render()
        except ValueError as exc:
            self.status.config(text=str(exc),fg=AMBER)
        except ArithmeticError as exc:
            # The board reported a numeric error and is ready for another
            # operation. Keep the serial session open and clear the operands.
            self.status.config(text=str(exc)+'    /    Enter a new calculation',fg=AMBER)
            self.left,self.op,self.fresh=None,None,True
            self.entry='0'
            self.render(str(exc))
        except OSError as exc:
            self.fail(exc)

    def fail(self,exc):
        if self.board:
            self.board.port.close()
            self.board=None
        messagebox.showerror('MyCPU connection',str(exc)+'\nCheck the port and reset MyCPU to the loader.')
        self.win.destroy()

    def close(self):
        try:
            if self.board: self.board.close()
        finally:
            self.win.destroy()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',default='COM4')
    args=parser.parse_args()
    window=tk.Tk()
    Keypad(window,args.port)
    window.mainloop()
