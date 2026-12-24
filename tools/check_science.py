"""Reference checks. Pass --hardware to replace the current RAM program."""
import math
import sys
from decimal import Decimal, localcontext, ROUND_HALF_UP
from science_math import Science
from float_link import Calculator, encode

class Reference:
    def calculate(self,a,op,b):
        encode(a)
        encode(b)
        with localcontext() as ctx:
            ctx.prec=8
            ctx.rounding=ROUND_HALF_UP
            a,b=Decimal(a),Decimal(b)
            result={'+':a.__add__, '-':a.__sub__, '*':a.__mul__, '/':a.__truediv__}[op](b)
            encode(str(result))
            return str(result)

cases=[('sqrt','2',1),('sin','30',1),('cos','60',1),('tan','45',1),
       ('ln','2',1),('log','123',1),('exp','1',1),('pow10','-1.5',1),
       ('sin','-0.5',0),('square','-3.5',1),('inv','7',1),('sqrt','1e-49',1),
       ('ln','0.99999999',1),('cos','180',1),('sin','270',1)]
if __name__=='__main__':
    hardware='--hardware' in sys.argv
    board=Calculator() if hardware else Reference()
    if not hardware:
        for fn in ('sqrt','ln','log','exp','pow10','sin','cos','tan'):
            for value in ('0.00001','0.8','1','1.001','3.1415927','4.89','22','42.1'):
                cases.append((fn,value,True))
        cases += [('tan',str(x),True) for x in (-360,-230,-89,0,89,100,350)]
        cases += [('sin','10000000',False),('cos','12345678',False)]
    try:
        for fn,text,degrees in cases:
            engine=Science(board)
            y=engine.calculate(fn,text,degrees)
            x=float(text)
            if fn in ('sin','cos','tan') and degrees:
                x=math.radians(x)
            reference={'log':math.log10,'ln':math.log,'square':lambda a:a*a,
                       'inv':lambda a:1/a,'pow10':lambda a:10**a}.get(fn,getattr(math,fn,None))(x)
            print(fn,text,y,engine.steps,flush=True)
            assert math.isclose(float(y),reference,rel_tol=2e-6,abs_tol=0 if fn=='sqrt' else 1e-14),reference
        for fn,text in [('sqrt','-1'),('tan','90'),('ln','0'),('pow10','50')]:
            try: Science(board).calculate(fn,text)
            except (ValueError,ArithmeticError): continue
            raise AssertionError(fn)
        print('PASS',len(cases),'values and 4 domain checks')
    finally:
        if hardware: board.close()
