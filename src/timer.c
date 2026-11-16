#include <conio.h>
#include <dos.h>
#include "timer.h"

#ifndef HOST

/* Il BIOS programma il canale 0 in modo 3 (onda quadra), in cui il
   contatore scende di 2 alla volta e non dice in quale metà del periodo
   si è. In modo 2 scende di 1 da 65535 a 0: l'IRQ0 resta a 18,2 Hz. */
void timer_init(void) {
    _disable();
    outp(0x43, 0x34);
    outp(0x40, 0);
    outp(0x40, 0);
    _enable();
}

void timer_done(void) {
    _disable();
    outp(0x43, 0x36);
    outp(0x40, 0);
    outp(0x40, 0);
    _enable();
}

unsigned long timer_now(void) {
    volatile unsigned short far *bios = (volatile unsigned short far *)MK_FP(0x40, 0x6C);
    unsigned short t1, t2, cnt;

    do {
        t1 = *bios;
        outp(0x43, 0x00);                   /* congela il contatore 0 */
        cnt  = (unsigned short)inp(0x40);
        cnt |= (unsigned short)inp(0x40) << 8;
        t2 = *bios;
    } while (t1 != t2);                     /* è scattato un tick: rileggi */
    return ((unsigned long)t1 << 16) | (unsigned short)(0u - cnt);
}

#endif
