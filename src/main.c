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
    unsigned char old_pic_mask;

    printf("TEST 12: Disable INT 9 from PIC to stop keyboard interrupts\n");
    printf("Rendering WITHOUT keyboard interrupt interference\n");
    printf("Press any key to start...\n");
    getch();

    /* Disable INT 9 (keyboard) from PIC (Programmable Interrupt Controller) */
    printf("Disabling keyboard interrupt from PIC...\n");
    old_pic_mask = inp(0x21);  /* Read current PIC mask */
    outp(0x21, old_pic_mask | 0x02);  /* Set bit 1 (IRQ1/INT 9) to disable */
    printf("Keyboard interrupts DISABLED!\n");

    /* ENABLE double buffer - render to RAM buffer */
    using_buffer = 1;

    printf("Starting animation loop (buffer + protected flip)...\n");
    printf("Watch for: smooth moving red pixel, frame counter\n");

    /* Animation loop - buffer + flip with full interrupt protection */
    for (frame = 0; frame < 50000; frame++) {
        /* Move pixel in oscillating pattern */
        current_x = 100 + (frame % 220);
        current_y = 50 + ((frame / 220) % 168);

        /* Clamp */
        if (current_x < 0) current_x = 0;
        if (current_x >= 320) current_x = 319;
        if (current_y < 0) current_y = 0;
        if (current_y >= 200) current_y = 199;

        /* CRITICAL SECTION: Disable interrupts for ENTIRE render+flip */
        __asm {
            cli
        }

        /* Clear buffer IN RAM (fast!) */
        if (buffer != NULL) {
            memset(buffer, 32, 320 * 200);
        }

        /* Draw ONE pixel in buffer */
        if (buffer != NULL) {
            int off = current_y * 320 + current_x;
            buffer[off] = 4;  /* Red pixel */
        }

        /* Flip buffer to screen - REP MOVSW - STILL PROTECTED */
        flip_buffer();

        /* Re-enable interrupts AFTER flip completes */
        __asm {
            sti
        }

        /* Print frame counter every 1000 frames */
        if ((frame % 1000) == 0 && frame > 0) {
            printf("Frame %d\n", frame);
        }
    }

    printf("Animation loop finished!\n");

    /* Restore keyboard interrupt */
    printf("Restoring keyboard interrupt...\n");
    outp(0x21, old_pic_mask);
    printf("Keyboard interrupts RESTORED!\n");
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
