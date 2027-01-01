#ifndef PROFILER_H
#define PROFILER_H

/* Set to 1 to compile in profiling, 0 to compile it out (zero overhead). */
#define PROFILE 1

/* Slot ids */
#define PROF_BG       0   /* sfondo: tile nuovi, finestra, cancellazione sprite */
#define PROF_ENTITIES 1
#define PROF_FG       2
#define PROF_OVERLAY  3   /* messaggi e popup */
#define PROF_FLIP     4
#define PROF_TILES    5   /* dentro PROF_BG: tile nuovi composti in RAM */
#define PROF_MOVE     6   /* dentro PROF_BG: finestra riportata indietro */
#define PROF_SLOTS    7

#if PROFILE

void prof_begin(int slot);
void prof_end(int slot);

/* Roll per-frame accumulator into "last frame" snapshot. Call once/frame. */
void prof_frame(void);

/* Last completed frame's accumulated tick count for slot (raw PIT ticks). */
unsigned int prof_get_ticks(int slot);

/* Same value converted to microseconds (approx; tick = 0.838us). */
unsigned int prof_get_us(int slot);

#else

#define prof_begin(s)         ((void)0)
#define prof_end(s)           ((void)0)
#define prof_frame()          ((void)0)
#define prof_get_ticks(s)     0
#define prof_get_us(s)        0

#endif /* PROFILE */

#endif /* PROFILER_H */
