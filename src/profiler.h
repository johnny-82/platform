#ifndef PROFILER_H
#define PROFILER_H

/* Set to 1 to compile in profiling, 0 to compile it out (zero overhead). */
#define PROFILE 1

/* Set to 1 to draw a 5-number HUD overlay (top-left) each frame.
   Drawing the HUD costs ~3-4 fps on a 286/16 — disable when measuring
   real-game fps. */
#define PROFILE_HUD 0

/* Slot ids — keep in sync with prof_label[] in profiler.c */
#define PROF_BG       0   /* sfondo: tile nuovi, finestra, cancellazione sprite */
#define PROF_ENTITIES 1
#define PROF_FG       2
#define PROF_OVERLAY  3   /* messaggi e popup */
#define PROF_FLIP     4
#define PROF_SLOTS    5

#if PROFILE

void prof_begin(int slot);
void prof_end(int slot);

/* Roll per-frame accumulator into "last frame" snapshot. Call once/frame. */
void prof_frame(void);

/* Last completed frame's accumulated tick count for slot (raw PIT ticks). */
unsigned int prof_get_ticks(int slot);

/* Same value converted to microseconds (approx; tick = 0.838us). */
unsigned int prof_get_us(int slot);

/* Draw 5 small labels + ms values at top-left of buf.
   font is a BitmapFont* (void* used here to avoid include dependency). */
void prof_draw_hud(unsigned char *buf, void *font);

#else

#define prof_begin(s)         ((void)0)
#define prof_end(s)           ((void)0)
#define prof_frame()          ((void)0)
#define prof_get_ticks(s)     0
#define prof_get_us(s)        0
#define prof_draw_hud(b, f)   ((void)0)

#endif /* PROFILE */

#endif /* PROFILER_H */
