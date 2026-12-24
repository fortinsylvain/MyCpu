#include <stdint.h>
#include <mycpu.h>

// Sierpinski triangle from the odd numbers in Pascal's triangle.
// Try heights 8, 16 or 32. Each row needs at most twice the height.
int main(void) {
    uint8_t height = 16;
    uint8_t stars = 0;
    lcd_clear();
    lcd_print("Sierpinski");
    uart_print("MyCPU  /  Sierpinski triangle\r\n\r\n");

    for (uint8_t row = 0; row < height; row++) {
        uint8_t margin = height - row - 1;
        for (uint8_t pad = 0; pad < margin; pad++) {
            uart_putc(32);  // Space
        }

        // Adding column and opposite gives row. A carry in any bit
        // means the Pascal coefficient is even, so leave a hole.
        uint8_t width = row + 1;
        for (uint8_t column = 0; column < width; column++) {
            uint8_t opposite = row - column;
            if (column & opposite) {
                uart_print("  ");
            } else {
                uart_print("* ");
                stars = stars + 1;
            }
        }
        uart_print("\r\n");
    }
    uart_print("\r\nStars: ");
    uart_print_uint(stars);
    uart_print("\r\n");
    return 0;
}
