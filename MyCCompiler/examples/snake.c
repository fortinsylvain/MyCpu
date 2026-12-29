/* Snake for MyCPU, written in C.
 *
 * MyCPU runs the whole game. The PC only draws and sends keys.
 * NES controller: arrows turn, Start starts, pauses and begins a new game,
 * Select + Start quits.
 *   PC to MyCPU   U D L R turn, P pause, N new game, Q quit
 *   MyCPU to PC   pairs of bytes, a letter and a value
 *     N 0      new game, board empty     S score  points
 *     H cell   head moved here           X score  game over
 *     . cell   cell is empty again       W score  board full, you win
 *     F cell   food                      Q 0      back to the loader
 *     P 1      paused, P 0 goes on
 *
 * The board has 16 x 16 = 256 cells, so one byte names a cell:
 * row * 16 + column. Bytes wrap from 255 to 0, which makes body[] a ring.
 */
#include <stdint.h>

#define EMPTY 0
#define SNAKE 1
#define FOOD 2

#define PLAY 0
#define OVER 1
#define RESTART 2
#define QUIT 3

#define POLLS 70          /* length of one delay unit */
#define SLOWEST 8         /* delay units per step at the start */
#define FASTEST 3

uint8_t cell[256];        /* what each cell holds */
uint8_t body[256];        /* cells of the snake, from tail to head */
uint8_t head;             /* positions in body[] */
uint8_t tail;
uint8_t state;
uint8_t dir;              /* direction of the last step */
uint8_t next;             /* direction of the next step */
uint8_t later;            /* second turn pressed before the next step */
uint8_t score;
uint8_t best;
uint8_t delay;
uint8_t meals;            /* food eaten at this speed */
uint8_t seed;
uint8_t held;             /* controller buttons at the last look */

void send(uint8_t kind, uint8_t value) {
    uart_putc(kind);
    uart_putc(value);
}

void lcd_number(uint8_t n) {
    uint8_t digit = '0';
    while (n >= 100) { n -= 100; digit++; }
    lcd_putc(digit);
    digit = '0';
    while (n >= 10) { n -= 10; digit++; }
    lcd_putc(digit);
    lcd_putc('0' + n);
}

void show_score(void) {
    if (score > best) { best = score; }
    send('S', score);
    lcd_goto(0x40);
    lcd_print("Score ");
    lcd_number(score);
    lcd_print(" Hi ");
    lcd_number(best);
}

/* seed * 5 + 1 visits all 256 values before it repeats, so 256 tries
   find a free cell if there is one. */
uint8_t place_food(void) {
    uint8_t tries = 0;
    while (1) {
        seed = seed + seed + seed + seed + seed + 1;
        if (cell[seed] == EMPTY) {
            cell[seed] = FOOD;
            send('F', seed);
            return 1;
        }
        tries++;
        if (tries == 0) { return 0; }
    }
}

void grow(uint8_t pos) {
    head++;
    body[head] = pos;
    cell[pos] = SNAKE;
    send('H', pos);
}

uint8_t is_turn(uint8_t key) {
    return key == 'U' || key == 'D' || key == 'L' || key == 'R';
}

uint8_t opposite(uint8_t key) {
    if (key == 'U') { return 'D'; }
    if (key == 'D') { return 'U'; }
    if (key == 'L') { return 'R'; }
    return 'L';
}

/* A newly pressed controller button as a key, or 0. */
uint8_t pad_key(void) {
    uint8_t now = nes_read();
    if ((now & 0x30) == 0x30) { return 'Q'; }
    /* Worn pads press Up along with Left and Right. */
    if (now & 0x03) { now = now & 0xF7; }
    uint8_t fresh = now & ~held;
    held = now;
    if (fresh & 0x10) { return 'P'; }
    if (fresh & 0x02) { return 'L'; }
    if (fresh & 0x01) { return 'R'; }
    if (fresh & 0x04) { return 'D'; }
    if (fresh & 0x08) { return 'U'; }
    return 0;
}

/* A key from the PC or the controller, or 0. */
uint8_t any_key(void) {
    if (uart_ready()) { return uart_getc(); }
    return pad_key();
}

/* Quick double turns are kept for the following step. */
void turn(uint8_t key) {
    if (next != dir) { later = key; }
    else if (key != opposite(dir)) { next = key; }
}

void handle(uint8_t key) {
    if (key == 'P') {
        send('P', 1);
        key = any_key();
        while (key != 'P' && key != 'N' && key != 'Q' && !is_turn(key)) { key = any_key(); }
        send('P', 0);
    }
    if (is_turn(key)) { turn(key); }
    else if (key == 'N') { state = RESTART; }
    else if (key == 'Q') { state = QUIT; }
}

void wait_step(void) {
    for (uint8_t i = 0; i < delay && state == PLAY; i++) {
        uint8_t button = pad_key();
        if (button) {
            handle(button);
            seed += i;
        }
        for (uint8_t j = 0; j < POLLS; j++) {
            if (uart_ready()) {
                handle(uart_getc());
                seed += j;          /* the player's timing is the dice */
            }
        }
    }
}

void step(void) {
    uint8_t pos = body[head];
    uint8_t wall;
    dir = next;
    if (later) {
        turn(later);
        later = 0;
    }
    if (dir == 'U') { wall = pos < 16; pos -= 16; }
    else if (dir == 'D') { wall = pos >= 240; pos += 16; }
    else if (dir == 'L') { wall = (pos & 15) == 0; pos--; }
    else { wall = (pos & 15) == 15; pos++; }
    if (wall) { state = OVER; return; }

    if (cell[pos] == FOOD) {
        grow(pos);
        score++;
        show_score();
        meals++;
        if (meals == 5) {
            meals = 0;
            if (delay > FASTEST) { delay--; }
        }
        if (!place_food()) {
            send('W', score);
            state = OVER;
        }
        return;
    }
    /* The tail leaves first, so following it closely is allowed. */
    cell[body[tail]] = EMPTY;
    send('.', body[tail]);
    tail++;
    if (cell[pos] == SNAKE) { state = OVER; return; }
    grow(pos);
}

void new_game(void) {
    uint8_t i = 0;
    while (1) {
        cell[i] = EMPTY;
        i++;
        if (i == 0) { break; }
    }
    send('N', 0);
    state = PLAY;
    dir = 'R';
    next = 'R';
    later = 0;
    score = 0;
    meals = 0;
    delay = SLOWEST;
    head = 255;
    tail = 0;
    grow(0x82);
    grow(0x83);
    grow(0x84);
    show_score();
    place_food();
}

int main(void) {
    lcd_clear();
    lcd_print("Snake in C");
    held = 255;               /* buttons held now are not new */
    while (state != QUIT) {
        new_game();
        /* Wait for the first key. Count meanwhile to vary the food. */
        uint8_t key = 0;
        while (!is_turn(key) && key != 'P' && key != 'Q') {
            seed++;
            key = any_key();
        }
        if (key != 'P') { handle(key); }
        while (state == PLAY) {
            wait_step();
            if (state == PLAY) { step(); }
        }
        if (state == OVER) {
            send('X', score);
            while (state == OVER) {
                key = any_key();
                if (key == 'P') { key = 'N'; }
                if (key == 'N' || key == 'Q') { handle(key); }
            }
        }
    }
    send('Q', 0);
    return 0;
}
