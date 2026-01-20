#include <stdio.h>
#include <conio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <dos.h>
#include <dir.h>
#include "video.h"
#include "keyboard.h"

/* Sprite structure */
struct Sprite {
    int x, y;
    int vx, vy;
    int w, h;
};

/* Get executable file modification time */
void print_executable_time(void) {
    struct ffblk fileinfo;

    /* Find GAME.EXE in current directory */
    if (findfirst("GAME.EXE", &fileinfo, 0) == 0) {
        /* Convert DOS time/date to readable format */
        /* fileinfo.ff_ftime and fileinfo.ff_fdate contain the modification time */

        /* Extract time components from DOS packed format */
        int dos_time = fileinfo.ff_ftime;
        int dos_date = fileinfo.ff_fdate;

        /* Unpack time: bits 0-4=seconds/2, 5-10=minutes, 11-15=hours */
        int seconds = ((dos_time & 0x1F) * 2);
        int minutes = ((dos_time >> 5) & 0x3F);
        int hours = ((dos_time >> 11) & 0x1F);

        /* Unpack date: bits 0-4=day, 5-8=month, 9-15=year (from 1980) */
        int day = (dos_date & 0x1F);
        int month = ((dos_date >> 5) & 0x0F);
        int year = ((dos_date >> 9) & 0x7F) + 1980;

        printf("Executable built: %02d/%02d/%04d %02d:%02d:%02d\n",
               month, day, year, hours, minutes, seconds);
    } else {
        printf("Could not read executable timestamp\n");
    }
}

/* Demo with background and animated sprite */
void demo_with_background(void) {
    struct Bitmap *background = NULL;
    struct Animation *player_anim = NULL;
    struct Sprite player;
    struct Bitmap *f0, *f1, *f2, *f3;
    int frame;
    int old_x, old_y;
    int dirty_x1, dirty_y1, dirty_x2, dirty_y2;
    int margin = 5;
    int i, x, y, off, frame_idx;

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

    old_x = player.x;
    old_y = player.y;

    printf("Drawing background...\n");

    /* Draw complete background before animation starts */
    for (i = 0; i < 200; i++) {
        int j;
        for (j = 0; j < 320; j++) {
            Color pixel = (((j >> 4) + (i >> 4)) & 1) ?
                         (32 + (i >> 3)) : (48 + (i >> 3));
            int off = i * 320 + j;
            if (using_buffer && buffer != NULL) {
                buffer[off] = pixel;
            } else if (video_mem != NULL) {
                video_mem[off] = pixel;
            }
        }
    }

    /* Flip to show background */
    if (using_buffer && buffer != NULL) {
        flip_buffer();
    }

    printf("✓ Background ready.\n");
    printf("Animation running. Press ESC to stop.\n");

    /* Initialize keyboard handler */
    init_keyboard();

    getch();

    /* Animation loop */
    for (frame = 0; frame < 5000; frame++) {
        int speed = 2; /* pixels per frame */
        int moved = 0;

        /* Read keyboard input and move player */
        if (is_key_pressed(KEY_UP)) {
            player.y -= speed;
            moved = 1;
        }
        if (is_key_pressed(KEY_DOWN)) {
            player.y += speed;
            moved = 1;
        }
        if (is_key_pressed(KEY_LEFT)) {
            player.x -= speed;
            moved = 1;
        }
        if (is_key_pressed(KEY_RIGHT)) {
            player.x += speed;
            moved = 1;
        }

        /* Clamp position */
        if (player.x < 0) player.x = 0;
        if (player.x + player.w > 320) player.x = 320 - player.w;
        if (player.y < 0) player.y = 0;
        if (player.y + player.h > 200) player.y = 200 - player.h;

        /* Calculate dirty region */
        dirty_x1 = (old_x < player.x) ? old_x : player.x;
        dirty_y1 = (old_y < player.y) ? old_y : player.y;
        dirty_x2 = (old_x + player.w > player.x + player.w) ?
                   old_x + player.w : player.x + player.w;
        dirty_y2 = (old_y + player.h > player.y + player.h) ?
                   old_y + player.h : player.y + player.h;

        dirty_x1 -= margin;
        dirty_y1 -= margin;
        dirty_x2 += margin;
        dirty_y2 += margin;

        if (dirty_x1 < 0) dirty_x1 = 0;
        if (dirty_y1 < 0) dirty_y1 = 0;
        if (dirty_x2 > 320) dirty_x2 = 320;
        if (dirty_y2 > 200) dirty_y2 = 200;

        /* Redraw background in dirty area */
        for (i = dirty_y1; i < dirty_y2; i++) {
            int j;
            for (j = dirty_x1; j < dirty_x2; j++) {
                Color pixel;
                int dst_off = i * 320 + j;

                /* Use loaded background or generate pattern */
                if (background != NULL && background->data != NULL) {
                    int src_off = i * 320 + j;
                    pixel = background->data[src_off];
                } else {
                    /* Generate simple checkerboard pattern */
                    pixel = (((j >> 4) + (i >> 4)) & 1) ?
                           (32 + (i >> 3)) : (48 + (i >> 3));
                }

                if (using_buffer && buffer != NULL) {
                    buffer[dst_off] = pixel;
                } else if (video_mem != NULL) {
                    video_mem[dst_off] = pixel;
                }
            }
        }

        /* Update animation only when moving */
        if (moved) {
            update_animation(player_anim);
        }

        /* Draw current animation frame */
        draw_bitmap_masked(player.x, player.y,
                          &player_anim->frames[player_anim->current_frame], 255);

        /* Flip buffer to screen */
        flip_buffer();

        /* Frame rate limiter: 50ms = ~20 FPS */
        delay(50);

        old_x = player.x;
        old_y = player.y;

        /* Exit on ESC */
        if (is_key_pressed(KEY_ESC)) {
            break;
        }
    }

    /* Cleanup keyboard handler */
    cleanup_keyboard();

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
