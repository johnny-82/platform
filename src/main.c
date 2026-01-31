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
    int box_size, box_spacing, box_start_x, box_start_y;
    int up_x, down_x, left_x, right_x;
    int up_y, down_y, left_y, right_y;
    int timeout_bar_x = 10;
    int timeout_bar_y = 180;
    int timeout_bar_h = 10;

    printf("FINAL SOLUTION: FAST INT 9 handler WITHOUT BIOS chaining\n");
    printf("Rendering with optimized keyboard interrupt handler\n");
    printf("Handler reads scancode + updates state ONLY (no BIOS overhead)\n");
    printf("Red box (280,10) = Timeout released a stuck key\n");
    printf("Timeout counter bar (bottom-left) = timeout_call_count value\n");
    printf("Press any key to start...\n");
    getch();

    /* Install FAST keyboard handler (no BIOS chaining) */
    printf("Installing fast INT 9 handler...\n");
    init_keyboard();
    printf("Keyboard handler INSTALLED! (fast, no BIOS chaining)\n");

    /* ENABLE double buffer - render to RAM buffer */
    using_buffer = 1;

    /* Keyboard state indicator boxes - top left corner */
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

    /* Main game loop - just draw keyboard state indicators */
    for (frame = 0; frame < 50000; frame++) {
        /* ESC key exits loop */
        if (is_key_pressed(KEY_ESC)) {
            printf("ESC pressed - exiting...\n");
            break;
        }

        /* CRITICAL SECTION: Disable interrupts for ENTIRE render+flip */
        __asm {
            cli
        }

        /* Clear buffer IN RAM */
        if (buffer != NULL) {
            memset(buffer, 32, 320 * 200);
        }


        /* Draw 4 keyboard indicator boxes */
        /* UP box - center top */
        if (is_key_pressed(KEY_UP)) {
            draw_filled_rect(up_x - box_size/2, up_y, box_size, box_size, 10);  /* Green */
        } else {
            draw_filled_rect(up_x - box_size/2, up_y, box_size, box_size, 8);   /* Gray */
        }

        /* DOWN box - center bottom */
        if (is_key_pressed(KEY_DOWN)) {
            draw_filled_rect(down_x - box_size/2, down_y, box_size, box_size, 10);  /* Green */
        } else {
            draw_filled_rect(down_x - box_size/2, down_y, box_size, box_size, 8);   /* Gray */
        }

        /* LEFT box - left */
        if (is_key_pressed(KEY_LEFT)) {
            draw_filled_rect(left_x, left_y, box_size, box_size, 10);  /* Green */
        } else {
            draw_filled_rect(left_x, left_y, box_size, box_size, 8);   /* Gray */
        }

        /* RIGHT box - right */
        if (is_key_pressed(KEY_RIGHT)) {
            draw_filled_rect(right_x, right_y, box_size, box_size, 10);  /* Green */
        } else {
            draw_filled_rect(right_x, right_y, box_size, box_size, 8);   /* Gray */
        }

        /* CRITICAL: Draw red box BEFORE flip_buffer to ensure visibility */
        /* This indicator shows when the timeout mechanism released a stuck key */
        if (last_timeout_release >= 0) {
            draw_filled_rect(280, 10, 10, 10, 4);  /* Red box = timeout activated */
            last_timeout_release = -1;  /* Reset for next check */
        }

        /* Draw timeout counter status bar (shows how many times update_keyboard_timeouts was called) */
        /* Bar grows from left as timeout_call_count increases (shows /100 for visibility) */
        {
            int bar_width = (timeout_call_count / 100) % 305;  /* Mod 305 to keep onscreen */
            if (bar_width > 0) {
                draw_filled_rect(timeout_bar_x, timeout_bar_y, bar_width, timeout_bar_h, 14);  /* Yellow = timeout counter */
            }
            /* Draw border around the bar */
            draw_rect(timeout_bar_x, timeout_bar_y, 305, timeout_bar_h, 7);  /* White border */
        }

        /* Flip buffer to screen - REP MOVSW - STILL PROTECTED */
        flip_buffer();

        /* Re-enable interrupts AFTER flip completes */
        __asm {
            sti
        }

        /* Update keyboard timeouts - auto-release stuck keys that didn't get release events */
        update_keyboard_timeouts();
    }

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
