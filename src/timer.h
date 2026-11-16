#ifndef TIMER_H
#define TIMER_H

/* Orologio di precisione: tick del BIOS (18,2 Hz) nella parte alta,
   contatore del PIT nella parte bassa. Un'unità = 0,838 microsecondi,
   65536 unità = un tick del BIOS. */
void timer_init(void);
void timer_done(void);
unsigned long timer_now(void);

#endif
