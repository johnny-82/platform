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
    unsigned int frame;  /* FIXED: Use unsigned int for frame counter (frame goes up to 50000) */
    int box_size, box_spacing, box_start_x, box_start_y;
    int up_x, down_x, left_x, right_x;
    int up_y, down_y, left_y, right_y;
    int timeout_bar_x = 10;
    int timeout_bar_y = 180;
    int timeout_bar_h = 10;

    printf("[1] Starting demo_with_background\n");
    printf("FINAL SOLUTION: FAST INT 9 handler WITHOUT BIOS chaining\n");
    printf("Rendering with optimized keyboard interrupt handler\n");
    printf("Handler reads scancode + updates state ONLY (no BIOS overhead)\n");
    printf("Red box (280,10) = Timeout released a stuck key\n");
    printf("Timeout counter bar (bottom-left) = timeout_call_count value\n");
    printf("[2] About to call getch()...\n");
    printf("Press any key to start...\n");
    getch();
    printf("[3] After getch(), about to install keyboard\n");

    /* Install FAST keyboard handler (no BIOS chaining) */
    printf("Installing fast INT 9 handler...\n");
    printf("[DISABLED] Skipping init_keyboard() to test if it's the culprit\n");
    /* init_keyboard();  /* TEMPORARILY DISABLED FOR TESTING */
    printf("Keyboard handler SKIPPED! Testing without INT 9 override\n");

    /* ENABLE double buffer - render to RAM buffer */
    using_buffer = 1;
    printf("[4] Buffer enabled\n");

    /* DEBUG: Draw a test line to verify buffer rendering works */
    /* DISABLED: draw_line() might have infinite loop bug */
    /*
    if (buffer != NULL) {
        draw_line(0, 0, 319, 199, 255);  // White diagonal line corner-to-corner
        draw_line(0, 199, 319, 0, 14);   // Yellow diagonal line other direction
    }
    */

    /* Keyboard state indicator boxes - top left corner */
    printf("[5] Setting up box variables\n");
    box_size = 30;
    box_spacing = 35;
    box_start_x = 10;
    box_start_y = 10;
    up_x = box_start_x + box_spacing;           /* Center of UP box */
    down_x = box_start_x + box_spacing;         /* Center of DOWN box */
    left_x = box_start_x;                        /* Left box */
    right_x = box_start_x + box_spacing * 2;   /* Right box */
    up_y = box_start_y;                          /* UP box */
    down_y = box_start_y + box_spacing;         /* DOWN box */
    left_y = box_start_y + box_spacing;         /* Left and right boxes */
    right_y = box_start_y + box_spacing;
    printf("[6] About to enter main game loop\n");

    /* Main game loop - just draw keyboard state indicators */
    /* DISABLED: printf() in graphics mode causes hang */
    /* printf("Entering main loop...\n"); */
    for (frame = 0; frame < 10; frame++) {
        /* TEST 1: Try memset only */
        if (buffer != NULL) {
            memset(buffer, 32, 320 * 200);
        }
    }

    /* Pause before exit - draw "Press any key" message to screen */
    if (buffer != NULL) {
        memset(buffer, 32, 320 * 200);  /* Clear buffer */
        /* We can't use printf() in graphics mode, so just wait */
    }

    /* Wait 3 seconds before exiting (simple delay loop) */
    {
        unsigned int delay_count;
        for (delay_count = 0; delay_count < 3000000; delay_count++) {
            /* Just burn CPU cycles */
        }
    }

    printf("[7] Loop completed successfully - exiting\n");

    /* Cleanup keyboard handler */
    cleanup_keyboard();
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
    printf("About to enter Mode 13h graphics...\n");
    printf("If screen goes black, try ESC to exit\n");
    printf("\n");
    printf("Press any key to start...\n");

    getch();

    /* Enter graphics mode */
    printf("Setting video mode 13h...\n");
    set_mode_13h();
    printf("Mode 13h set.\n");

    /* Initialize buffer (for clean rendering) */
    printf("Initializing buffer...\n");
    init_buffer();
    printf("Buffer initialized.\n");

    /* Run demo */
    printf("Starting demo...\n");
    demo_with_background();

    /* Cleanup */
    release_buffer();

    /* Return to text mode */
    set_mode_text();

    printf("Done!\n");

    return 0;
}
