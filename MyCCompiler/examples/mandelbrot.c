/* Mandelbrot set for MyCPU, written in C.
 *
 * Numbers are fixed point: 256 stands for 1.0. Neighbouring points are
 * 6 / 256 apart. MyCPU has no multiply instruction, so a table holds the
 * squares and 2xy comes from (x + y) * (x + y) - x * x - y * y.
 *
 * The picture has 128 x 97 points and is symmetric, so rows 0 to 48 are
 * calculated and the PC mirrors them. Points come in four passes, from every
 * 8th point to all of them. For each one MyCPU sends the number of steps
 * before it escapes, or LIMIT if it stays.
 *   MyCPU to PC   255 start, then one byte per point, 254 back to the loader
 *   PC to MyCPU   R draw again (when finished), Q quit
 */
#include <stdint.h>

#define LIMIT 32
#define COLUMNS 128
#define ROWS 49
#define TWO 512                 /* 2.0 */
#define FOUR 1024               /* 4.0 */

uint16_t square[725];           /* n * n / 256 */

/* (n + 1) * (n + 1) = n * n + 2n + 1, so additions are enough. */
void make_squares(void) {
    uint16_t whole = 0;
    uint16_t rest = 0;
    for (uint16_t n = 0; n < 725; n++) {
        square[n] = whole;
        rest += n + n + 1;
        whole += rest >> 8;
        rest &= 255;
    }
}

uint16_t squared(int16_t x) {
    if (x < 0) { x = -x; }
    return square[x];
}

/* Points in the circle around -1 and in the heart-shaped middle never escape.
   Recognising them saves most of the time. */
uint8_t inside(int16_t cx, int16_t cy) {
    uint16_t yy = squared(cy);
    if (squared(cx + 256) + yy < 16) { return 1; }
    int16_t a = cx - 64;
    uint16_t q = squared(a) + yy;
    if (q > 180) { return 0; }                  /* keeps q * r below 65536 */
    int16_t r = a + q;
    return r <= 0 || q * r < yy * 64;
}

uint8_t escape(int16_t cx, int16_t cy) {
    if (inside(cx, cy)) { return LIMIT; }
    int16_t x = cx;
    int16_t y = cy;
    for (uint8_t n = 0; n < LIMIT; n++) {
        uint16_t size = x;
        if (x < 0) { size = -x; }
        if (size > TWO) { return n; }
        uint16_t xx = square[size];
        size = y;
        if (y < 0) { size = -y; }
        if (size > TWO) { return n; }
        uint16_t yy = square[size];
        uint16_t sum = xx + yy;
        if (sum > FOUR) { return n; }
        y += x;
        size = y;
        if (y < 0) { size = -y; }
        y = square[size] - sum + cy;
        x = xx - yy + cx;
    }
    return LIMIT;
}

/* Returns 0 if the PC asked to quit. */
uint8_t draw(void) {
    uart_putc(255);
    uint8_t pass = '1';
    for (uint8_t step = 8; step != 0; step >>= 1) {
        lcd_goto(0x40);
        lcd_print("Pass ");
        lcd_putc(pass);
        lcd_print(" of 4");
        pass++;
        uint8_t done = step + step - 1;
        for (uint8_t row = 0; row < ROWS; row += step) {
            int16_t cy = (row - 48) * 6;
            for (uint8_t column = 0; column < COLUMNS; column += step) {
                /* Earlier passes have sent every second point of every second row. */
                if (step != 8 && ((row | column) & done) == 0) { continue; }
                if (uart_ready()) {
                    if (uart_getc() == 'Q') { return 0; }
                }
                uart_putc(escape(column * 6 - 568, cy));
            }
        }
    }
    return 1;
}

int main(void) {
    lcd_clear();
    lcd_print("Mandelbrot in C");
    make_squares();
    while (draw()) {
        lcd_goto(0x40);
        lcd_print("Finished   ");
        uint8_t key = uart_getc();
        while (key != 'R' && key != 'Q') { key = uart_getc(); }
        if (key == 'Q') { break; }
    }
    uart_putc(254);
    return 0;
}
