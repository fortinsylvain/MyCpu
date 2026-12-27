/* Prime numbers below 4000 with the sieve of Eratosthenes.
 *
 * Only odd numbers are stored: composite[n / 2] belongs to n.
 */
#include <stdint.h>

#define LIMIT 4000

uint8_t composite[LIMIT / 2];

int main(void) {
    uart_print("Primes below ");
    uart_print_uint(LIMIT);
    uart_print("\r\n\r\n");
    for (uint16_t n = 3; n * n < LIMIT; n += 2) {
        if (!composite[n / 2]) {
            /* Mark n * n, n * (n + 2) and so on. Smaller multiples have a
               smaller factor. The next odd multiple is n entries further. */
            for (uint16_t i = n * n / 2; i < LIMIT / 2; i += n) { composite[i] = 1; }
        }
    }

    uart_print("2");
    uint16_t count = 1;
    uint8_t column = 1;
    uint16_t sum = 2;
    for (uint16_t n = 3; n < LIMIT; n += 2) {
        if (composite[n / 2]) { continue; }
        if (column == 12) { uart_print("\r\n"); column = 0; } else { uart_putc(' '); }
        column++;
        uart_print_uint(n);
        count++;
        sum += n;
    }
    uart_print("\r\n\r\nCount ");
    uart_print_uint(count);
    uart_print("\r\nSum modulo 65536 ");
    uart_print_uint(sum);
    uart_print("\r\n");
    return 0;
}
