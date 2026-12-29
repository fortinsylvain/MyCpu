/* Car race for MyCPU, written in C. Collect coins, buy better cars, beat the rival.
 *
 * MyCPU runs the whole game. The PC draws, sends keys and keeps the savings.
 * NES controller, garage: Left and Right choose a car, A or Start buys or starts.
 * Race: Left and Right steer, A speeds up, B brakes, Start pauses.
 * Select + Start quits.
 *
 *   PC to MyCPU   first 6 bytes: money (2), cars owned, car, best time (2)
 *                 then one byte per change: keys held on the PC, bits as nes_read()
 *   MyCPU to PC   about 20 frames per second, see send_frame()
 *
 * The road is a chain of segments, each 16 units long. The screen is 256
 * units wide. The player's car stays at height 40 on the screen.
 */
#include <stdint.h>

#define LENGTH 600        /* segments from start to finish */
#define ROAD 112          /* road width, 4 lanes of 28 */
#define AHEAD 14          /* newest segment, counted from the player */
#define GRASS_SPEED 40
#define TRAFFIC 4         /* units per tick of the other cars */
#define PLAYER_Y 40
#define TICKS 20          /* per second */
#define DELAY 8           /* fills up one tick */
#define PRIZE 20          /* coins for beating the rival */
#define JUMP 14           /* ticks in the air after a bump */
#define JUMP_SPEED 60     /* slower cars just roll over it */
#define MODELS 6
#define TRUCK 4           /* this one is not slowed down by grass */

#define GARAGE 0
#define RACING 1
#define CRASHED 2
#define PAUSED 3
#define FINISHED 4
#define QUIT 5

const uint8_t price[6] = {0, 30, 80, 150, 200, 250};
const uint8_t top_speed[6] = {120, 128, 136, 146, 136, 160};   /* sixteenths of a unit per tick */

uint8_t edge[16];         /* left side of the road for each segment */
uint8_t car_y[3];         /* other cars, 0 = none */
uint8_t car_lane[3];
uint8_t coin_y[2];
uint8_t coin_lane[2];
uint8_t diamond[2];       /* 1 = worth 10 coins */
uint8_t state;
uint8_t keys;             /* held on the PC */
uint8_t held;             /* all buttons at the last tick */
uint8_t x;                /* middle of the player's car */
uint8_t speed;
uint8_t part;             /* sixteenths of a unit left over */
uint8_t pos;              /* units into the segment */
uint8_t crash;            /* ticks until the car can go again */
uint8_t gap;              /* ticks until the next car */
uint8_t coin_gap;
uint8_t newest;           /* side of the newest segment */
uint8_t bend;             /* 1 left, 2 right, otherwise straight */
uint8_t bend_size;
uint8_t bend_left;        /* segments left in this bend */
uint8_t owned;            /* one bit per model */
uint8_t model;
int16_t lead;             /* units the rival is ahead of the player */
uint8_t rival_x;          /* middle of the rival, from the side of the road */
uint8_t rival_lane;       /* where it wants to be */
uint8_t rival_speed;
uint8_t rival_part;
uint8_t rival_done;       /* 1 = the rival finished first */
uint8_t rival_crash;      /* ticks until the rival can go again */
uint8_t rival_air;
uint8_t air;              /* ticks left in the air */
uint8_t touch;            /* the two cars rubbed sides in this tick */
uint8_t dents;            /* rubs since the last crash of the rival */
uint8_t bump_y;           /* 0 = none */
uint8_t bump_lane;        /* a bump covers this lane and the next */
uint8_t bump_gap;
uint16_t money;
uint16_t segment;         /* distance driven */
uint16_t ticks;
uint16_t best;
uint16_t dice;

uint8_t roll(void) {
    dice = dice + (dice << 2) + 0x3619;
    return dice >> 8;
}

void send_word(uint16_t w) {
    uart_putc(w >> 8);
    uart_putc(w);
}

void send_frame(void) {
    uart_putc(0xA5);
    if (crash && state == RACING) { uart_putc(CRASHED); }
    else { uart_putc(state); }
    uart_putc(x);
    uart_putc(pos);
    send_word(segment);
    uart_putc(newest);
    uart_putc(speed);
    uart_putc(car_y[0]);
    uart_putc(car_y[1]);
    uart_putc(car_y[2]);
    uart_putc(car_lane[0] | (car_lane[1] << 2) | (car_lane[2] << 4));
    send_word(ticks);
    send_word(best);
    send_word(money);
    uart_putc(owned);
    uart_putc(model);
    uart_putc(coin_y[0]);
    uart_putc(coin_y[1]);
    uart_putc(coin_lane[0] | (coin_lane[1] << 2) | (diamond[0] << 4) | (diamond[1] << 5) | (bump_lane << 6));
    send_word(lead);
    uart_putc(rival_x);
    uart_putc(rival_done | ((rival_crash > 0) << 1) | (touch << 2));
    uart_putc(bump_y);
    uart_putc(air | (rival_air << 4));
}

void new_race(void) {
    for (uint8_t i = 0; i < 16; i++) { edge[i] = 72; }
    for (uint8_t c = 0; c < 3; c++) { car_y[c] = 0; }
    coin_y[0] = 0;
    coin_y[1] = 0;
    newest = 72;
    x = 114;
    speed = 0;
    part = 0;
    pos = 0;
    crash = 0;
    gap = 20;
    coin_gap = 10;
    bend = 0;
    bend_left = 6;
    segment = 0;
    ticks = 0;
    lead = 0;
    rival_x = 98;
    rival_lane = 3;
    rival_speed = 0;
    rival_part = 0;
    rival_done = 0;
    rival_crash = 0;
    rival_air = 0;
    air = 0;
    touch = 0;
    dents = 0;
    bump_y = 0;
    bump_lane = 0;
    bump_gap = 50;
    state = GARAGE;
}

/* The road continues at the far end. */
void new_segment(void) {
    if (bend_left == 0) {
        bend = roll() & 3;
        bend_size = 1 + (roll() & 3);
        bend_left = 5 + (roll() & 15);
    }
    bend_left--;
    if (bend == 1) {
        if (newest > 12) { newest -= bend_size; } else { bend_left = 0; }
    }
    if (bend == 2) {
        if (newest < 132) { newest += bend_size; } else { bend_left = 0; }
    }
    edge[(segment + AHEAD) & 15] = newest;
}

void lcd_number(uint16_t value) {
    uint8_t digit = '0';
    while (value >= 1000) { value -= 1000; digit++; }
    lcd_putc(digit);
    digit = '0';
    while (value >= 100) { value -= 100; digit++; }
    lcd_putc(digit);
    digit = '0';
    while (value >= 10) { value -= 10; digit++; }
    lcd_putc(digit);
    lcd_putc('0' + value);
}

void show_money(void) {
    lcd_goto(0x40);
    lcd_print("Pieces ");
    lcd_number(money);
}

void finish(void) {
    state = FINISHED;
    speed = 0;
    if (ticks < best) { best = ticks; }
    if (!rival_done && money < 9000) { money += PRIZE; }
    show_money();
}

uint8_t lane_middle(uint8_t side, uint8_t lane) {
    side += 14;
    while (lane) { side += 28; lane--; }
    return side;
}

void player_crash(void) {
    crash = TICKS;
    speed = 0;
    if (money > 3) { money -= 3; } else { money = 0; }
}

void traffic(uint8_t step, uint8_t side) {
    if (gap) { gap--; }
    for (uint8_t k = 0; k < 3; k++) {
        uint8_t y = car_y[k];
        if (y == 0) {
            if (gap == 0 && step > TRAFFIC) {
                y = 246;
                car_lane[k] = roll() & 3;
                gap = 12 + (roll() & 15);
            }
        }
        else if (y > 248 || y + TRAFFIC < step + 6) { y = 0; }
        else {
            y = y + TRAFFIC - step;
            if (air == 0 && y > PLAYER_Y - 24 && y < PLAYER_Y + 24) {
                uint8_t other = lane_middle(side, car_lane[k]);
                if (x < other + 14 && other < x + 14) {
                    player_crash();
                    y = 0;
                }
            }
        }
        car_y[k] = y;
    }
}

void coins(uint8_t step, uint8_t side) {
    if (coin_gap) { coin_gap--; }
    for (uint8_t n = 0; n < 2; n++) {
        uint8_t h = coin_y[n];
        if (h == 0) {
            if (coin_gap == 0 && step) {
                h = 246;
                coin_lane[n] = roll() & 3;
                diamond[n] = (roll() & 15) == 0;
                coin_gap = 6 + (roll() & 7);
            }
        }
        else if (h < step + 6) { h = 0; }
        else {
            h -= step;
            if (h > PLAYER_Y - 20 && h < PLAYER_Y + 20) {
                uint8_t middle = lane_middle(side, coin_lane[n]);
                if (x < middle + 15 && middle < x + 15) {
                    h = 0;
                    if (money < 9000) {
                        if (diamond[n]) { money += 10; } else { money++; }
                    }
                }
            }
        }
        coin_y[n] = h;
    }
}

/* A bump throws fast cars into the air, above the traffic. */
void bumps(uint8_t step, uint8_t side) {
    if (bump_y == 0) {
        if (bump_gap) { bump_gap--; }
        else if (step) {
            bump_y = 246;
            bump_lane = roll() & 3;
            if (bump_lane == 3) { bump_lane = 1; }
            bump_gap = 40 + (roll() & 63);
        }
    }
    else if (bump_y < step + 6) { bump_y = 0; }
    else {
        bump_y -= step;
        if (air == 0 && bump_y > PLAYER_Y - 6 && bump_y < PLAYER_Y + 6) {
            uint8_t from = side;
            for (uint8_t j = 0; j < bump_lane; j++) { from += 28; }
            if (x >= from && x <= from + 56) {
                if (speed >= JUMP_SPEED) { air = JUMP; }
                else if (speed > 24) { speed -= 4; }
            }
        }
    }
}

/* Is something at height c in the way of the rival at height y? */
uint8_t in_the_way(uint8_t c, uint8_t y) {
    if (c > y) { return c - y < 75; }
    return y - c < 28;
}

uint8_t blocked(uint8_t lane, uint8_t y, uint8_t side) {
    for (uint8_t b = 0; b < 3; b++) {
        if (car_y[b] && car_lane[b] == lane) {
            if (in_the_way(car_y[b], y)) { return 1; }
        }
    }
    uint8_t mid = lane_middle(side, lane);
    if (x < mid + 20 && mid < x + 20) { return in_the_way(PLAYER_Y, y); }
    return 0;
}

/* The computer's car. It changes lanes before it reaches something, and
   it eases off when it is far ahead. */
void rival(uint8_t step, uint8_t side) {
    uint8_t limit = top_speed[model] - 14;
    if (lead > 150) { limit -= 40; }
    if (lead < -300) { limit += 12; }
    if (lead > -36 && lead < 206) {
        uint8_t y = lead + PLAYER_Y;
        if (blocked(rival_lane, y, side)) {
            if (rival_lane > 0 && !blocked(rival_lane - 1, y, side)) { rival_lane--; }
            else if (rival_lane < 3 && !blocked(rival_lane + 1, y, side)) { rival_lane++; }
            else { limit = 50; }
        }
        if (rival_air == 0 && bump_y && bump_y < y + 6 && y < bump_y + 6) {
            uint8_t r = 0;
            for (uint8_t q = 0; q < bump_lane; q++) { r += 28; }
            if (rival_x >= r && rival_x <= r + 56 && rival_speed >= JUMP_SPEED) { rival_air = JUMP; }
        }
        uint8_t mine = side + rival_x;
        if (lead > -26 && lead < 26 && air == 0 && rival_air == 0 && x < mine + 15 && mine < x + 15) {
            if (lead >= 18) {             /* the player drove into the rival */
                if (crash == 0) { player_crash(); }
                lead += 12;
            }
            else if (lead <= -18) {       /* the rival drove into the player */
                rival_crash = TICKS;
                rival_speed = 0;
                lead -= 12;
            }
            else {                        /* side by side: both bounce away */
                touch = 1;
                dents++;
                if (dents == 4) {         /* enough, the rival spins out */
                    dents = 0;
                    rival_crash = TICKS;
                    rival_speed = 0;
                }
                if (speed > 40) { speed -= 8; }
                if (rival_speed > 40) { rival_speed -= 8; }
                if (x < mine) {
                    if (x > 20) { x -= 8; }
                    if (rival_x < 90) { rival_x += 8; } else { rival_x = 98; }
                }
                else {
                    if (x < 236) { x += 8; }
                    if (rival_x > 22) { rival_x -= 8; } else { rival_x = 14; }
                }
            }
        }
    }
    if (rival_air) { rival_air--; }
    if (rival_crash) { rival_crash--; }
    else if (rival_speed > limit + 6) { rival_speed -= 6; }
    else if (rival_speed < limit) { rival_speed += 2; }

    uint8_t goal = lane_middle(0, rival_lane);
    if (rival_x > goal + 2) { rival_x -= 3; }
    else if (rival_x + 2 < goal) { rival_x += 3; }

    rival_part += rival_speed;
    lead += rival_part >> 4;
    lead -= step;
    rival_part = rival_part & 15;
    if ((int16_t)(segment << 4) + pos + lead >= LENGTH * 16) { rival_done = 1; }
}

void drive(uint8_t now) {
    ticks++;
    touch = 0;
    if (crash) {
        crash--;
        now = 0;
    }
    if (air) { air--; }           /* no grip in the air, but it still steers */
    else if (now & 0x40) {
        if (speed > 6) { speed -= 6; } else { speed = 0; }
    }
    else if (now & 0x80) {
        if (speed < top_speed[model]) { speed += 2; }
    }
    else if (speed) { speed--; }

    if (speed >= 16) {
        if (now & 0x02) { if (x > 14) { x -= 4; } }
        else if (now & 0x01) { if (x < 242) { x += 4; } }
    }

    uint8_t at = segment;
    if (pos >= 8) { at++; }
    uint8_t side = edge[at & 15];
    if (model != TRUCK && air == 0 && speed > GRASS_SPEED) {
        if (x < side + 6 || x > side + ROAD - 6) { speed -= 6; }
    }

    part += speed;
    uint8_t step = part >> 4;
    part = part & 15;
    pos += step;
    if (pos >= 16) {
        pos -= 16;
        segment++;
        new_segment();
        if (segment >= LENGTH) { finish(); }
    }
    bumps(step, side);
    traffic(step, side);
    coins(step, side);
    if (state == RACING) { rival(step, side); }
}

void garage(uint8_t fresh) {
    dice++;                       /* the player's timing shapes the road */
    if (fresh & 0x02) {
        if (model) { model--; } else { model = MODELS - 1; }
    }
    else if (fresh & 0x01) {
        model++;
        if (model == MODELS) { model = 0; }
    }
    else if (fresh & 0x90) {
        uint8_t bit = 1;
        for (uint8_t m = 0; m < model; m++) { bit += bit; }
        if (owned & bit) { state = RACING; }
        else if (money >= price[model]) {
            money -= price[model];
            owned = owned | bit;
            show_money();
        }
    }
}

int main(void) {
    lcd_clear();
    lcd_print("Course MyCPU");
    money = uart_getc();
    money = (money << 8) + uart_getc();
    owned = uart_getc() | 1;
    model = uart_getc();
    best = uart_getc();
    best = (best << 8) + uart_getc();
    show_money();
    held = 255;                   /* buttons held now are not new */
    new_race();
    while (state != QUIT) {
        while (uart_ready()) { keys = uart_getc(); }
        uint8_t now = nes_read() | keys;
        uint8_t fresh = now & ~held;
        held = now;
        if ((now & 0x30) == 0x30) { state = QUIT; }
        else if (state == RACING) {
            if (fresh & 0x10) { state = PAUSED; } else { drive(now); }
        }
        else if (state == GARAGE) { garage(fresh); }
        else if (fresh & 0x10) {
            if (state == PAUSED) { state = RACING; } else { new_race(); }
        }
        send_frame();
        for (uint8_t w = 0; w < DELAY; w++) { uart_ready(); }
    }
    return 0;
}
