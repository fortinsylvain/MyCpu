"""Scientific functions driven by MyCPU decimal operations.

The host chooses ranges and coefficients. Each call to op sends exactly
one arithmetic instruction to RamFloat over the serial connection.
"""
from decimal import Decimal as D, localcontext, ROUND_HALF_UP
from float_link import encode

PI = D('3.141592653589793238462643383')
LN10 = D('2.302585092994045684017991455')
LN2 = D('0.6931471805599453094172321215')


def rounded(x):
    # Round only when crossing the eight-digit firmware interface.
    with localcontext() as ctx:
        ctx.prec = 8
        ctx.rounding = ROUND_HALF_UP
        return +x


class Science:
    def __init__(self, board, progress=lambda *args: None):
        self.board = board
        self.progress = progress
        self.steps = 0

    def op(self, a, symbol, b):
        self.steps += 1
        self.progress(self.steps, symbol)
        return D(self.board.calculate(str(a), symbol, str(b)))

    def poly(self, x, coefficients):
        # Horner evaluation, highest power first. Each term costs one
        # multiply and one add, without forming high powers explicitly.
        result = D(coefficients[0])
        for c in coefficients[1:]:
            result = self.op(self.op(x, '*', result), '+', D(c))
        return result

    def sqrt(self, x):
        if x < 0:
            raise ValueError('Square root needs a nonnegative input')
        if not x:
            return D(0)
        # An even decimal exponent lets us halve it exactly. Newton steps
        # on a mantissa in [1,100) avoid very large or tiny intermediates.
        n = x.adjusted() // 2
        m = x.scaleb(-2*n)
        guess = D(next(g for g in range(1,11) if g*g >= m))
        for _ in range(5):
            q = self.op(m, '/', guess)
            new = self.op(self.op(guess, '+', q), '*', D('.5'))
            if new == guess:
                break
            guess = new
        return new.scaleb(n)

    def trig(self, x, fn, degrees):
        # Reduce to the nearest quarter turn on the PC before rounding.
        # On this interval the sine and cosine series converge quickly.
        if abs(x) > D('1e8'):
            raise ValueError('Use an angle within ±100000000')
        quarter = D(90) if degrees else PI/2
        k = int((x/quarter).to_integral_value(rounding=ROUND_HALF_UP))
        r = x - k*quarter
        if degrees:
            r = r*PI/180
        elif 0 < abs(k) <= 4 and x == rounded(k*quarter):
            # Recognize the keypad's rounded pi and half-pi at the axes.
            r = D(0)
        r = rounded(r)
        if r and abs(r) < D('1e-49'):
            raise ArithmeticError('Angle below board range')
        if fn == 'tan' and k%2 and not r:
            raise ValueError('Tangent undefined at this angle')
        z = self.op(r, '*', r) if abs(r) >= D('0.0001') else D(0)

        def component(cosine):
            quadrant = (k + int(cosine)) % 4
            if quadrant % 2:
                v = self.poly(z, ['-2.7557319e-7','2.4801587e-5','-0.0013888889',
                                  '0.041666667','-0.5','1']) if z else D(1)
            elif z:
                p = self.poly(z, ['-2.5052108e-8','2.7557319e-6','-0.00019841270',
                                  '0.0083333333','-0.16666667','1'])
                v = self.op(r,'*',p)
            else:
                v = r
            return -v if quadrant >= 2 else v

        if fn == 'tan':
            return self.op(component(False),'/',component(True))
        return component(fn == 'cos')

    def logarithm(self, x, common):
        if x <= 0:
            raise ValueError('Logarithms need a positive input')
        # x = m * 2^k * 10^n. Choose m near 1 so |z| < 0.172 in
        # ln(m) = 2 z (1 + z^2/3 + z^4/5 + ...), z = (m-1)/(m+1).
        n = x.adjusted()
        m = x.scaleb(-n)
        if m > 7:
            m = m.scaleb(-1)
            n += 1
        k = 0
        while m > D('1.4142136'):
            m /= 2
            k += 1
        m = rounded(m)
        result = D(0)
        if m != 1:
            z = self.op(self.op(m,'-',1),'/',self.op(m,'+',1))
            if abs(z) < D('0.0001'):
                result = self.op(2,'*',z)
            else:
                t = self.op(z,'*',z)
                p = self.poly(t,['0.11111111','0.14285714','0.2','0.33333333','1'])
                result = self.op(self.op(2,'*',z),'*',p)
        if k:
            result = self.op(result,'+',self.op(k,'*',rounded(LN2)))
        if common:
            return self.op(n,'+',self.op(result,'/',rounded(LN10)))
        return self.op(result,'+',self.op(n,'*',rounded(LN10))) if n else result

    def exp(self, x, base10=False):
        # Split off the power of ten. Evaluate exp(r/4) with |r/4| <=
        # 0.288 and square twice. Scaling the decimal exponent is exact.
        if base10:
            x *= LN10
        if x >= 50*LN10: raise ArithmeticError('Overflow')
        if x < -49*LN10: raise ArithmeticError('Underflow')
        n = int((x/LN10).to_integral_value(rounding=ROUND_HALF_UP))
        r = rounded((x-n*LN10)/4)
        if abs(r) < D('1e-10'):
            return D(1).scaleb(n)
        p = self.poly(r,['0.00019841270','0.0013888889','0.0083333333',
                         '0.041666667','0.16666667','0.5','1','1'])
        p = self.op(p,'*',p)
        return self.op(p,'*',p).scaleb(n)

    def calculate(self, fn, text, degrees=True):
        self.steps = 0
        encode(text)
        x = D(text)
        if fn in ('sin','cos','tan'):
            y = self.trig(x,fn,degrees)
        elif fn == 'sqrt': y = self.sqrt(x)
        elif fn == 'square': y = self.op(x,'*',x)
        elif fn == 'inv': y = self.op(1,'/',x)
        elif fn in ('ln','log'): y = self.logarithm(x,fn=='log')
        elif fn in ('exp','pow10'): y = self.exp(x,fn=='pow10')
        else: raise ValueError('Unknown function')
        if y and not -49 <= y.adjusted() <= 49:
            raise ArithmeticError('Result outside board range')
        # Exact shortcuts (e.g. sin 90 degrees) still round-trip through
        # the board. The final value always uses the calculator wire format.
        if not self.steps:
            y = self.op(y,'+',0)
        return str(y.normalize()) if y else '0'
