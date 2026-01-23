#include <stdio.h>
#include <conio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <dos.h>
#include "video.h"
#include "keyboard.h"

/* Sprite structure */
struct Sprite {
    int x, y;
    int vx, vy;
    int w, h;
};

/* Get executable file modification time - DISABLED for Open Watcom compatibility */
void print_executable_time(void) {
    printf("(Build info disabled for Open Watcom)\n");
}

/* Draw timing bars INTO buffer (before flip) */
void draw_timing_bars(unsigned char *buf, unsigned long m, unsigned long d, unsigned long f) {
    int x, y, bar_height;
    int bar_base = 195;  /* Bottom of bars */
    int bar_width = 12;
    int bar_x1 = 274, bar_x2 = 290, bar_x3 = 306;

    if (buf == NULL) return;

    /* Bar 1: Memset - White (255) */
    bar_height = (m > 300) ? 25 : (m / 10);
    if (bar_height > 40) bar_height = 40;
    for (y = bar_base - bar_height; y < bar_base; y++) {
        for (x = bar_x1; x < bar_x1 + bar_width && x < 320; x++) {
            if (y >= 0 && y < 200) {
                buf[y * 320 + x] = 255;  /* White */
            }
        }
    }

    /* Bar 2: Draw - Red (4) */
    bar_height = (d > 300) ? 25 : (d / 10);
    if (bar_height > 40) bar_height = 40;
    for (y = bar_base - bar_height; y < bar_base; y++) {
        for (x = bar_x2; x < bar_x2 + bar_width && x < 320; x++) {
            if (y >= 0 && y < 200) {
                buf[y * 320 + x] = 4;  /* Red */
            }
        }
    }

    /* Bar 3: Flip - Yellow (14) */
    bar_height = (f > 1500) ? 25 : (f / 50);
    if (bar_height > 40) bar_height = 40;
    for (y = bar_base - bar_height; y < bar_base; y++) {
        for (x = bar_x3; x < bar_x3 + bar_width && x < 320; x++) {
            if (y >= 0 && y < 200) {
                buf[y * 320 + x] = 14;  /* Yellow */
            }
        }
    }
}

/* Demo with background and animated sprite */
void demo_with_background(void) {
    int frame;
    int i, current_x, current_y;

    printf("DIAGNOSTIC TEST 8: MEMSET ONCE + pixels only\n");
    printf("Minimal rendering test\n");
    printf("Press any key to start...\n");
    getch();

    /* DISABLE double buffer - render directly to video_mem */
    using_buffer = 0;

    /* Clear screen ONCE before loop */
    printf("Clearing screen...\n");
    if (video_mem != NULL) {
        memset(video_mem, 32, 320 * 200);
    }
    printf("Screen cleared! Starting animation loop...\n");
    printf("Watch for: smooth moving red pixel\n");

    /* Animation loop - tight and minimal */
    for (frame = 0; frame < 50000; frame++) {
        /* Move pixel in oscillating pattern */
        current_x = 100 + (frame % 220);
        current_y = 50 + ((frame / 220) % 168);

        /* Clamp */
        if (current_x < 0) current_x = 0;
        if (current_x >= 320) current_x = 319;
        if (current_y < 0) current_y = 0;
        if (current_y >= 200) current_y = 199;

        /* Clear screen every 10 frames to see performance */
        if ((frame % 10) == 0) {
            __asm {
                cli
            }
            if (video_mem != NULL) {
                memset(video_mem, 32, 320 * 200);
            }
            __asm {
                sti
            }
        }

        /* Draw ONE pixel only at moving position */
        __asm {
            cli
        }

        if (video_mem != NULL) {
            int off = current_y * 320 + current_x;
            video_mem[off] = 4;  /* Red pixel */
        }

        __asm {
            sti
        }

        /* Print frame counter every 1000 frames */
        if ((frame % 1000) == 0 && frame > 0) {
            printf("Frame %d\n", frame);
        }
    }

    printf("Animation loop finished!\n");
}

int main(void) {
    printf("DOS Platformer Engine - Phase 3\n");
    printf("================================\n");
    printf("\n");
    printf("Background + Animated Sprite with Dirty Rectangles\n");
    printf("\n");

    /* Debug: show executable build time and file info */
    print_executable_time();
    printf("\n");
    printf("Asset files should be in: C:\\PLATFORM\\ASSETS\\\n");
    printf("Looking for: BG320.RAW, SPR1.RAW, SPR2.RAW, SPR3.RAW, SPR4.RAW\n");
    printf("\n");
    printf("Press any key to start...\n");

    getch();

    /* Enter graphics mode */
    set_mode_13h();

    /* Initialize buffer (for clean rendering) */
    init_buffer();

    /* Run demo */
    demo_with_background();

    /* Cleanup */
    release_buffer();

    /* Return to text mode */
    set_mode_text();

    printf("Done!\n");

    return 0;
}
