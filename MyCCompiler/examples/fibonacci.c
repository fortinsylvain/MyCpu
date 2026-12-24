#include <stdint.h>
#include <mycpu.h>

// MyCPU computes the sequence and sends the entire chart to the terminal.
// Each # represents one unit. Stop the bars at 55 to fit an 80-column screen.
int main(void) {
    lcd_clear();
    lcd_print("Fibonacci in C");
    uart_print("MyCPU  /  Fibonacci\r\n");
    uart_print("One # per unit\r\n\r\n");

    // At the start of row n, a = F(n) and b = F(n + 1).
    uint8_t a = 0;
    uint8_t b = 1;
    for (uint8_t n = 0; n < 11; n++) {
        uart_print("  |");
        for (uint8_t column = 0; column < a; column++) {
            uart_putc(35);  // ASCII '#'
        }
        uart_print(" ");
        uart_print_uint(a);
        uart_print("\r\n");

        // Save the sum before replacing either of the two previous terms.
        uint8_t next = a + b;
        a = b;
        b = next;
    }

    // Now a = 89 and b = 144. Their sum is the last term that fits a byte.
    uint8_t last = a + b;
    uart_print("\r\nNext terms: ");
    uart_print_uint(a);
    uart_print(", ");
    uart_print_uint(b);
    uart_print(", ");
    uart_print_uint(last);

    // The next mathematical value is 377. Only the low eight bits survive.
    uint8_t wrapped = b + last;
    uart_print("\r\n8-bit wrap: ");
    uart_print_uint(b);
    uart_print(" + ");
    uart_print_uint(last);
    uart_print(" = ");
    uart_print_uint(wrapped);
    uart_print(" (mod 256)\r\n");
    return 0;
}
