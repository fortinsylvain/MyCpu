"""Transport and decimal display conversion for the MyCPU floating point unit."""
from decimal import Decimal, InvalidOperation
from pathlib import Path
import serial
from upload import upload

IMAGE = Path(__file__).resolve().parents[1] / 'opCodeAssembler/examples/RamFloat.bin'


def encode(text):
    """Convert a typed number to the ten bytes expected by RamFloat.asm."""
    # Parse the original decimal text directly. Converting through a binary
    # float first could introduce extra digits before the board sees them.
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise ValueError("Enter a number") from None
    if not number.is_finite():
        raise ValueError("Enter a finite number")
    if not number:
        # All forms of zero share one representation, including -0.00.
        return bytes([0, 100]) + bytes(8)
    sign, digits, _ = number.as_tuple()
    # Extra trailing zeros are harmless. Reject any loss of input precision.
    if any(digits[8:]):
        raise ValueError("Use at most 8 significant digits")
    # For -12.5 the first digit is in the tens position, so adjusted() is 1.
    # On the wire this becomes 01 65 01 02 05 00 00 00 00 00 in hex.
    exponent = number.adjusted()
    if not -49 <= exponent <= 49:
        raise ValueError("Exponent outside -49 to +49")
    return bytes([sign, 100 + exponent]) + bytes(digits[:8]).ljust(8, b'\0')


def decode(data):
    """Format the board's already rounded result for the keypad and LCD."""
    sign, exp, *digits = data
    if sign > 1 or not 51 <= exp <= 149 or max(digits) > 9:
        raise IOError("Invalid decimal response")
    # Decimal treats the eight digits as an integer. Remove the bias of 100
    # and move the point seven places left to put it after the first digit.
    value = Decimal((sign, tuple(digits), exp - 107)).normalize()
    return format(value, 'f') if -6 <= value.adjusted() < 10 else format(value, 'E')


class Calculator:
    """Own the serial port from the loader handshake until the final RTS."""
    def __init__(self, name='COM4'):
        self.port = serial.Serial(None,19200,timeout=8,write_timeout=3)
        self.port.port = name
        self.port.dtr = self.port.rts = False
        self.port.open()
        try:
            self.port.reset_input_buffer()
            upload(self.port, IMAGE.read_bytes())
            # The loader confirmed the upload. F comes from the calculator
            # itself and confirms that execution reached its entry point.
            self.expect(b'F')
        except Exception:
            self.port.close()
            raise

    def expect(self, token=b'.'):
        if self.port.read(1) != token:
            raise IOError("Lost MyCPU connection")

    def calculate(self, a, op, b):
        """Send one operation and wait for SEND or ERROR in the firmware."""
        if op not in ('+', '-', '*', '/'):
            raise ValueError("Unknown operation")
        # Validate both operands before starting a transaction. Otherwise an
        # invalid second number could leave MyCPU waiting for ten more bytes.
        left, right = encode(a), encode(b)
        self.port.write(op.encode() + left)
        # The UART FIFO holds 16 bytes. Wait for MyCPU to consume the first
        # 11 before sending the remaining 10.
        self.expect()
        self.port.write(right)
        status = self.port.read(1)
        errors = {b'Z':'Divide by zero', b'U':'Underflow', b'O':'Overflow'}
        if status in errors:
            raise ArithmeticError(errors[status])
        if status != b'.':
            raise IOError("No result from MyCPU")
        data = self.port.read(10)
        if len(data) != 10:
            raise IOError("Short response from MyCPU")
        return decode(data)

    def lcd(self, top, bottom):
        # Each row has two acknowledgements. The first invites the 16-byte
        # transfer. The second confirms that the last character was written.
        for command, line in [(b'T',top),(b'B',bottom)]:
            self.port.write(command)
            self.expect()
            self.port.write(line[:16].ljust(16).encode('ascii','replace'))
            self.expect()

    def close(self):
        # QUIT acknowledges before RTS hands control back to the loader.
        try:
            self.port.write(b'Q')
            self.expect()
        finally:
            self.port.close()
