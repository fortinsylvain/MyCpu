#include <stdint.h>
#include <mycpu.h>

// Compute the sum of 1 through 10 on MyCPU.
int main(void) {
    lcd_clear();
    lcd_print("Hello from C!");
    uart_print("Hello from C!\r\n");
    uint8_t total = 0;
    for (uint8_t i = 1; i < 11; i++) {
        total = total + i;
        uart_print_uint(i);
        uart_print(" ");
    }
    uart_print("\r\nSum = ");
    uart_print_uint(total);
    uart_print("\r\n");
    return 0;
}
