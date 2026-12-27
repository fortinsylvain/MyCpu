#include <stdint.h>

// Sieve of Eratosthenes for the odd numbers below 40960.
// The array uses 20 KB, so U30 needs the 28K option of DECODER.PLD.
#define SIZE 20480

uint8_t crossed[SIZE];      // crossed[i] belongs to the number 2 * i + 1
uint16_t last[10];          // the ten largest primes found

int main(void) {
    uart_print("Primes below 40960\r\n");
    for (uint16_t i = 1; i < 101; i++) {
        if (!crossed[i]) {
            uint16_t step = 2 * i + 1;
            for (uint16_t j = 2 * i * (i + 1); j < SIZE; j += step) { crossed[j] = 1; }
            uart_putc('.');
        }
    }
    uint16_t count = 1;     // 2 is the only even prime
    uint8_t slot = 0;
    for (uint16_t i = 1; i < SIZE; i++) {
        if (!(i & 1023)) { uart_putc('.'); }
        if (!crossed[i]) {
            count++;
            last[slot] = 2 * i + 1;
            slot++;
            if (slot == 10) { slot = 0; }
        }
    }
    uart_print("\r\nCount ");
    uart_print_uint(count);
    uart_print("\r\nLargest");
    for (uint8_t i = 0; i < 10; i++) {
        uart_putc(' ');
        uart_print_uint(last[slot]);
        slot++;
        if (slot == 10) { slot = 0; }
    }
    uart_print("\r\n");
    return 0;
}
