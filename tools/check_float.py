"""Integration test for a physical MyCPU at the loader prompt."""
from decimal import Decimal, localcontext, ROUND_HALF_UP
import operator
import random
import time
from float_link import Calculator

OPS = {'+':operator.add, '-':operator.sub, '*':operator.mul, '/':operator.truediv}


def cases():
    # Follow the fixed corner cases with repeatable signed input pairs.
    # In particular, 5e-9 and 5.001e-9 exercise opposite sides of the
    # rounding boundary immediately below 1 when subtracted from 1.
    for expression in ('0.1 + 0.2','1 - 3','2 * 3','1 / 3','355 / 113',
                       '1 / 7','-4 / -5','99999999 + 1','1 - 0.99999999',
                       '1 - 5e-9','1 - 5.001e-9','1 - 5.001e-8','1 + 5.001e-8',
                       '-1 + 5.001e-9','1 - 6e-9','-2.5 * 4.001','1e49 - 1e49',
                       '0 + -4','0 - -2','0 * 1e49','0 / 3','1e49 + 1e-49',
                       '99999999 * 99999999','1e-49 / 1e-49','9.9999999 + 5e-8',
                       '0.0025 / 123.456','3.1415927 * 2','12.345678 + 0.0000005'):
        yield expression.split()
    rng = random.Random(6502)
    for i in range(32):
        def num():
            return f'{rng.randint(-99999999,99999999)}e{rng.randint(-20,6)}'
        yield num(), list(OPS)[i%4], num()


if __name__ == '__main__':
    board = Calculator()
    try:
        board.lcd('MyCPU DECIMAL','Hardware test')
        with localcontext() as ctx:
            # This independent reference runs only in the test. ROUND_HALF_UP
            # matches the firmware's rule for ties, including negative values.
            ctx.prec = 8
            ctx.rounding = ROUND_HALF_UP
            for i,(a,op,b) in enumerate(cases(),1):
                expected = OPS[op](Decimal(a),Decimal(b))
                start = time.monotonic()
                value = board.calculate(a,op,b)
                print(i,a,op,b,'=',value,round(time.monotonic()-start,3),flush=True)
                assert Decimal(value) == expected, expected
        # Error replies contain a status byte alone. Check each one without
        # resetting the board so a protocol mismatch affects the next case.
        for a,op,b,error in [('1','/','0','Divide by zero'),('1e49','*','10','Overflow'),
                             ('1e-49','/','10','Underflow')]:
            try:
                board.calculate(a,op,b)
            except ArithmeticError as exc:
                assert str(exc) == error
            else:
                raise AssertionError(error)
        print('Hardware checks passed')
    finally:
        board.close()
