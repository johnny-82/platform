#include <conio.h>
#include <string.h>
#include <stddef.h>
#include "profiler.h"
#include "video.h"

#if PROFILE

#include "font.h"

/* PIT counter 0: 1.193182 MHz, counts down 65535..0..65535. */

static unsigned int  slot_start[PROF_SLOTS];
static unsigned long slot_accum[PROF_SLOTS];
static unsigned long slot_last[PROF_SLOTS];


static unsigned int read_pit(void) {
    unsigned int v;
    outp(0x43, 0x00);                       /* latch counter 0 */
    v  = (unsigned int)inp(0x40);           /* LSB */
    v |= ((unsigned int)inp(0x40)) << 8;    /* MSB */
    return v;
}

void prof_begin(int slot) {
    slot_start[slot] = read_pit();
}

void prof_end(int slot) {
    unsigned int now   = read_pit();
    unsigned int delta = (unsigned int)(slot_start[slot] - now); /* mod 65536 */
    slot_accum[slot]  += delta;
}

void prof_frame(void) {
    int i;
    for (i = 0; i < PROF_SLOTS; i++) {
        slot_last[i]  = slot_accum[i];
        slot_accum[i] = 0;
    }
}

unsigned int prof_get_ticks(int slot) {
    return (slot_last[slot] > 65535UL) ? 65535U : (unsigned int)slot_last[slot];
}

unsigned int prof_get_us(int slot) {
    /* tick * 1000 / 1193 ~= microseconds (1 tick = 0.838 us) */
    unsigned long us = slot_last[slot] * 1000UL / 1193UL;
    return (us > 65535UL) ? 65535U : (unsigned int)us;
}

#endif /* PROFILE */
