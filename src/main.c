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
    struct Bitmap *background = NULL;
    struct Animation *player_anim = NULL;
    struct Sprite player;
    struct Bitmap *f0, *f1, *f2, *f3;
    int frame;
    int i, j, x, y, off, frame_idx;
    int speed, moved, current_x, current_y;

    printf("Loading assets...\n");

    /* Background: Use procedural (memory-efficient) */
    printf("Using procedural background.\n");
    printf("✓ Ready to display.\n");

    /* Create animation with 4 frames */
    player_anim = create_animation(4, 5);
    if (player_anim == NULL) {
        printf("ERROR: Could not create animation!\n");
        free_bitmap(background);
        getch();
        return;
    }

    /* Load animation frames */
    printf("Loading sprite frames...\n");
    f0 = load_bitmap("ASSETS\\SPR1.RAW", 32, 32);
    f1 = load_bitmap("ASSETS\\SPR2.RAW", 32, 32);
    f2 = load_bitmap("ASSETS\\SPR3.RAW", 32, 32);
    f3 = load_bitmap("ASSETS\\SPR4.RAW", 32, 32);

    if (f0 == NULL || f1 == NULL || f2 == NULL || f3 == NULL) {
        printf("Note: Some sprite files not found. Creating procedural sprites...\n");

        /* Generate simple sprite frames procedurally */
        for (frame_idx = 0; frame_idx < 4; frame_idx++) {
            player_anim->frames[frame_idx].width = 32;
            player_anim->frames[frame_idx].height = 32;
            player_anim->frames[frame_idx].data = (unsigned char *)malloc(32 * 32);

            if (player_anim->frames[frame_idx].data != NULL) {
                for (y = 0; y < 32; y++) {
                    for (x = 0; x < 32; x++) {
                        off = y * 32 + x;
                        if (y >= 4 && y < 12 && x >= 8 && x < 24) {
                            player_anim->frames[frame_idx].data[off] = 15; /* Head */
                        } else if (y >= 12 && y < 20 && x >= 6 && x < 26) {
                            player_anim->frames[frame_idx].data[off] = 196; /* Body */
                        } else if (y >= 20 && y < 28 && x >= 8 && x < 24) {
                            player_anim->frames[frame_idx].data[off] = 1; /* Legs */
                        } else {
                            player_anim->frames[frame_idx].data[off] = 255; /* Transparent */
                        }
                    }
                }
            }
        }
        printf("✓ Procedural sprites created.\n");
    } else {
        player_anim->frames[0] = *f0;
        player_anim->frames[1] = *f1;
        player_anim->frames[2] = *f2;
        player_anim->frames[3] = *f3;
        free(f0);
        free(f1);
        free(f2);
        free(f3);
        printf("✓ Animation frames loaded from files.\n");
    }

    /* Initialize player */
    player.x = 100;
    player.y = 80;
    player.vx = 0;
    player.vy = 0;
    player.w = 32;
    player.h = 32;

    printf("Drawing background...\n");

    /* ENABLE buffer for smooth animation */
    using_buffer = 1;

    /* Draw complete background before animation starts */
    for (i = 0; i < 200; i++) {
        int j;
        for (j = 0; j < 320; j++) {
            Color pixel = (((j >> 4) + (i >> 4)) & 1) ?
                         (32 + (i >> 3)) : (48 + (i >> 3));
            int off = i * 320 + j;
            if (buffer != NULL) {
                buffer[off] = pixel;
            }
        }
    }

    printf("✓ Background ready.\n");
    printf("Animation running. Press ESC to stop.\n");

    /* DIAGNOSTIC TEST 2: Disable double buffer - render directly to video_mem */
    printf("DIAGNOSTIC MODE 2: DIRECT VIDEO MEMORY RENDERING\n");
    printf("No double buffer, no INT 9 handler\n");
    printf("If this is smooth, problem is in buffer/flip logic\n");
    printf("If this stutters, problem is in rendering or delay\n");
    printf("Press any key to start...\n");
    getch();

    /* DISABLE double buffer - render directly to video_mem */
    using_buffer = 0;

    printf("Running DIRECT video memory rendering...\n");
    printf("Sprite will animate automatically.\n");
    printf("Watch for: smoothness, flicker, stutter\n");

    /* No INT 9 handler, no double buffer - simplest possible rendering */

    /* Animation loop - render to buffer, flip without artificial delay */
    for (frame = 0; frame < 5000; frame++) {
        unsigned long t1, t2, t3, t4, t5, t6;
        unsigned long frame_time;

        t1 = clock();

        speed = 2; /* pixels per frame */
        moved = 0;

        /* Move sprite automatically in a pattern (no input needed) */
        player.x = 100 + (frame % 220);  /* Oscillate between x=100 and x=320 */
        player.y = 50 + ((frame / 220) % 168);  /* Oscillate between y=50 and y=218 */
        moved = 1;

        /* Clamp position */
        if (player.x < 0) player.x = 0;
        if (player.x + player.w > 320) player.x = 320 - player.w;
        if (player.y < 0) player.y = 0;
        if (player.y + player.h > 200) player.y = 200 - player.h;

        /* Snapshot current position to avoid INT 9 race condition during rendering */
        current_x = player.x;
        current_y = player.y;

        t2 = clock();

        /* DIRECT rendering to video_mem - NO interrupts disable needed */
        /* Clear screen (in VRAM) */
        if (video_mem != NULL) {
            memset(video_mem, 32, 320 * 200);
        }

        t3 = clock();

        /* Draw a simple 32x32 square at SNAPSHOTTED player position */
        for (i = 0; i < 32; i++) {
            for (j = 0; j < 32; j++) {
                int px = current_x + j;
                int py = current_y + i;
                if (px >= 0 && px < 320 && py >= 0 && py < 200) {
                    int off = py * 320 + px;
                    if (video_mem != NULL) {
                        video_mem[off] = 4;  /* Red color */
                    }
                }
            }
        }

        /* Also draw a test square at fixed position (50, 50) */
        for (i = 0; i < 16; i++) {
            for (j = 0; j < 16; j++) {
                int off = (50 + i) * 320 + (50 + j);
                if (video_mem != NULL) {
                    video_mem[off] = 2;  /* Green test square */
                }
            }
        }

        t4 = clock();

        /* Draw timing bars DIRECTLY to video_mem */
        if (video_mem != NULL) {
            int x, y, bar_height;
            int bar_base = 195;
            int bar_width = 12;
            int bar_x1 = 274, bar_x2 = 290, bar_x3 = 306;

            /* Bar 1: memset time (white) */
            bar_height = ((t3 - t2) > 300) ? 25 : ((t3 - t2) / 10);
            if (bar_height > 40) bar_height = 40;
            for (y = bar_base - bar_height; y < bar_base; y++) {
                for (x = bar_x1; x < bar_x1 + bar_width && x < 320; x++) {
                    if (y >= 0 && y < 200) {
                        video_mem[y * 320 + x] = 255;
                    }
                }
            }

            /* Bar 2: draw time (red) */
            bar_height = ((t4 - t3) > 300) ? 25 : ((t4 - t3) / 10);
            if (bar_height > 40) bar_height = 40;
            for (y = bar_base - bar_height; y < bar_base; y++) {
                for (x = bar_x2; x < bar_x2 + bar_width && x < 320; x++) {
                    if (y >= 0 && y < 200) {
                        video_mem[y * 320 + x] = 4;
                    }
                }
            }

            /* Bar 3: delay (yellow) */
            bar_height = 5;  /* Fixed height to show if delay is happening */
            for (y = bar_base - bar_height; y < bar_base; y++) {
                for (x = bar_x3; x < bar_x3 + bar_width && x < 320; x++) {
                    if (y >= 0 && y < 200) {
                        video_mem[y * 320 + x] = 14;
                    }
                }
            }
        }

        t5 = clock();

        /* No ESC check - keyboard handler is disabled for this diagnostic */

        /* Adaptive frame rate: Cap at ~60 FPS */
        frame_time = clock() - t1;
        /* Target: 16ms per frame (60 FPS) = ~438 clicks at 27MHz */
        if (frame_time < 438) {
            delay(1);  /* Minimal delay */
        }
    }

    /* Cleanup - keyboard handler was NOT installed, so skip cleanup */

    /* Cleanup */
    free_bitmap(background);
    free_animation(player_anim);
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
