#include <stdint.h>
#include <mycpu.h>

// Arguments are byte copies. Addition wraps at 256 on MyCPU.
uint8_t add(uint8_t a, uint8_t b) {
    uint8_t sum = a + b;
    return sum;
}

// Compute the perimeter of a rectangle by doubling its half-perimeter.
uint8_t perimeter(uint8_t width, uint8_t height) {
    uint8_t half = add(width, height);
    return add(half, half);
}

// A void function can send output without returning a number.
void show(uint8_t width, uint8_t height) {
    uart_print_uint(width);
    uart_print(" x ");
    uart_print_uint(height);
    uart_print("  perimeter = ");
    uart_print_uint(perimeter(width, height));
    uart_print("\r\n");
}

int main(void) {
    show(10, 20);
    show(add(2, 3), add(4, add(1, 2)));
    return 0;
}
