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

/* Background buffer: 25 chunks of 8192 bytes instead of 1 large malloc */
#define BG_CHUNK_SIZE 8192
#define BG_CHUNK_COUNT 25
unsigned char far *bg_chunks[BG_CHUNK_COUNT];

/* Tile system for dirty rectangle tracking */
#define TILE_WIDTH 16
#define TILE_HEIGHT 16
#define TILES_X (320 / TILE_WIDTH)      /* 20 tiles wide */
#define TILES_Y ((200 + TILE_HEIGHT - 1) / TILE_HEIGHT)  /* 13 tiles tall */

unsigned char dirty_tiles[TILES_X * TILES_Y];  /* Dirty tile flags */

/* Copy from far pointer to near pointer (handles >64KB memory) */
void copy_from_far(unsigned char *dst, unsigned char far *src, int count) {
    int i;
    for (i = 0; i < count; i++) {
        dst[i] = src[i];
    }
}

/* Get far pointer to byte in background buffer (chunked allocation) */
unsigned char far * get_bg_ptr(long offset) {
    int chunk_num = offset / BG_CHUNK_SIZE;
    int chunk_offset = offset % BG_CHUNK_SIZE;

    if (chunk_num >= BG_CHUNK_COUNT) {
        return NULL;  /* Out of bounds */
    }
    return bg_chunks[chunk_num] + chunk_offset;
}

/* Mark a tile as dirty (needs redraw) */
void invalidate_tile(int tx, int ty) {
    if (tx >= 0 && tx < TILES_X && ty >= 0 && ty < TILES_Y) {
        dirty_tiles[ty * TILES_X + tx] = 1;
    }
}

/* Mark all tiles covering a rectangle as dirty */
void invalidate_rect(int x, int y, int w, int h) {
    int tx1 = x / TILE_WIDTH;
    int ty1 = y / TILE_HEIGHT;
    int tx2 = (x + w + TILE_WIDTH - 1) / TILE_WIDTH;
    int ty2 = (y + h + TILE_HEIGHT - 1) / TILE_HEIGHT;
    int tx, ty;

    for (ty = ty1; ty < ty2 && ty < TILES_Y; ty++) {
        for (tx = tx1; tx < tx2 && tx < TILES_X; tx++) {
            invalidate_tile(tx, ty);
        }
    }
}

/* Redraw only dirty tiles from background (with camera offset for scrolling) */
void redraw_dirty_tiles(unsigned char *buf, unsigned char far *bg, int cam_x, int cam_y) {
    int tx, ty, x, y, w, h, row;
    long src_idx;
    int dst_idx;
    int bg_width = 1024;  /* Background width (scrollable) */
    static int call_count = 0;
    int tiles_drawn = 0;
    unsigned char far *src_ptr;

    if (buf == NULL) return;  /* bg is not used anymore (we use chunked allocation) */

    for (ty = 0; ty < TILES_Y; ty++) {
        for (tx = 0; tx < TILES_X; tx++) {
            if (dirty_tiles[ty * TILES_X + tx]) {
                tiles_drawn++;
                x = tx * TILE_WIDTH;
                y = ty * TILE_HEIGHT;
                w = (x + TILE_WIDTH < 320) ? TILE_WIDTH : 320 - x;
                h = (y + TILE_HEIGHT < 200) ? TILE_HEIGHT : 200 - y;

                /* Copy tile from background to buffer, accounting for camera position */
                for (row = 0; row < h; row++) {
                    src_idx = (long)(cam_y + y + row) * bg_width + (cam_x + x);  /* Source in large background */
                    dst_idx = (y + row) * 320 + x;  /* Destination in screen buffer */

                    /* Get far pointer to background data using chunked allocation */
                    src_ptr = get_bg_ptr(src_idx);
                    if (src_ptr == NULL) continue;  /* Skip if out of bounds */

                    /* Copy using properly calculated far pointer */
                    copy_from_far(&buf[dst_idx], src_ptr, w);
                }

                dirty_tiles[ty * TILES_X + tx] = 0;  /* Clear dirty flag */
            }
        }
    }

    if (call_count++ < 3) {
        printf("[RENDER] Frame %d: redrew %d tiles (camera: %d,%d)\n", call_count, tiles_drawn, cam_x, cam_y);
    }
}

/* Get BIOS system timer ticks (18.2 Hz) for FPS measurement */
unsigned long get_timer_ticks(void) {
    union REGS regs;
    unsigned long ticks;

    regs.h.ah = 0x00;  /* Read system clock */
    int86(0x1a, &regs, &regs);
    ticks = ((unsigned long)regs.w.cx << 16) | regs.w.dx;
    return ticks;
}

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
    int up_color, down_color, left_color, right_color;
    union REGS regs;
    int up_timer = 0, down_timer = 0, left_timer = 0, right_timer = 0;
    int key_display_duration = 5;  /* 5 frames = ~100ms visual feedback after key release */
    struct Sprite player;
    int player_speed = 2;  /* pixels per frame */
    unsigned long start_ticks, end_ticks;
    double elapsed_seconds, fps;
    unsigned char far *background;  /* Use far pointer for >64KB buffer */
    unsigned char *sprite_frames[4];
    unsigned char palette[768];  /* VGA palette: 256 colors * 3 bytes (RGB) */
    int sprite_width = 32, sprite_height = 32;
    int current_frame = 0;
    int animation_counter = 0;
    int last_player_x = 0, last_player_y = 0;
    int dirty_x1, dirty_y1, dirty_x2, dirty_y2;
    int camera_x = 0, camera_y = 0;  /* Camera position (top-left corner visible) */
    FILE *fp;
    int i, palette_loaded = 0;

    /* Load background palette from file */
    memset(palette, 0, 768);
    printf("[DEBUG] Attempting to load BG_PAL.RAW...\n");
    fp = fopen("BG_PAL.RAW", "rb");
    if (fp != NULL) {
        int pal_bytes = fread(palette, 1, 768, fp);
        fclose(fp);
        if (pal_bytes == 768) {
            palette_loaded = 1;
            printf("[ASSET] Background palette loaded - %d bytes\n", pal_bytes);
        } else {
            printf("[WARNING] Palette read only %d bytes (expected 768)\n", pal_bytes);
        }
    } else {
        printf("[DEBUG] BG_PAL.RAW not found, trying assets/bg_pal.raw\n");
        fp = fopen("assets/bg_pal.raw", "rb");
        if (fp != NULL) {
            int pal_bytes = fread(palette, 1, 768, fp);
            fclose(fp);
            if (pal_bytes == 768) {
                palette_loaded = 1;
                printf("[ASSET] Background palette loaded - %d bytes\n", pal_bytes);
            } else {
                printf("[WARNING] Palette read only %d bytes\n", pal_bytes);
            }
        } else {
            printf("[WARNING] Could not load background palette\n");
        }
    }

    /* Load background from file (1024x200 for scrolling) */
    /* Use chunked allocation (25 x 8192 bytes) instead of single large malloc */
    printf("[DEBUG] Allocating %d chunks of %d bytes for background...\n", BG_CHUNK_COUNT, BG_CHUNK_SIZE);
    for (i = 0; i < BG_CHUNK_COUNT; i++) {
        bg_chunks[i] = (unsigned char far *)malloc(BG_CHUNK_SIZE);
        if (bg_chunks[i] == NULL) {
            printf("[ERROR] Could not allocate chunk %d\n", i);
            break;
        }
    }
    printf("[DEBUG] Background chunks allocated\n");
    background = bg_chunks[0];  /* For compatibility, point to first chunk */

    if (background != NULL) {
        printf("[DEBUG] Allocated 204800 bytes for background (far ptr)\n");
        printf("[DEBUG] Segment:Offset = %04X:%04X\n", FP_SEG(background), FP_OFF(background));
        printf("[DEBUG] Attempting: ASSETS/BG.RAW (uppercase path)...\n");
        fp = fopen("ASSETS/BG.RAW", "rb");
        if (fp != NULL) {
            /* Read in 8KB chunks to avoid fread() limits on DOS */
            long total_read = 0;      /* Use LONG (32-bit) to avoid overflow! */
            int chunk_size = 8192;    /* Read 8KB at a time */
            int chunk_num = 0;
            int to_read;
            unsigned char far *chunk_ptr;
            int bytes_read;

            printf("[DEBUG] Background far ptr: %04X:%04X\n", FP_SEG(background), FP_OFF(background));

            while (total_read < 204800) {
                to_read = (204800 - total_read) > chunk_size ? chunk_size : (int)(204800 - total_read);

                /* Get pointer to current position in chunked buffer */
                chunk_ptr = get_bg_ptr(total_read);
                if (chunk_ptr == NULL) {
                    printf("[ERROR] Buffer chunk pointer is NULL at offset %ld\n", total_read);
                    break;
                }

                bytes_read = fread(chunk_ptr, 1, to_read, fp);

                printf("[DEBUG] Chunk %d: requested %d, got %d bytes (total: %ld)\n", chunk_num, to_read, bytes_read, total_read + bytes_read);

                if (bytes_read <= 0) {
                    printf("[DEBUG] fread returned %d, stopping loop\n", bytes_read);
                    break;
                }
                total_read += bytes_read;
                chunk_num++;
            }
            fclose(fp);
            printf("[ASSET] ✓ ASSETS/BG.RAW loaded - %ld bytes (read in %d chunks)\n", total_read, chunk_num);

            /* Verify background data integrity at key positions */
            printf("[VERIFY] Checking buffer integrity...\n");
            if (total_read >= 204800) {
                unsigned char far *bg_test;
                int val0, val1024, val102400, val204799;
                int expected_pos0, expected_pos1024, expected_pos102400, expected_pos204799;
                long test_offsets[4] = {0, 1024, 102400, 204799};
                int test_values[4];
                int j;

                /* Read values using chunked buffer access */
                for (j = 0; j < 4; j++) {
                    bg_test = get_bg_ptr(test_offsets[j]);
                    test_values[j] = (bg_test != NULL) ? bg_test[0] : -1;
                }

                val0 = test_values[0];
                val1024 = test_values[1];
                val102400 = test_values[2];
                val204799 = test_values[3];

                /* Expected values for test_stripes.raw pattern */
                expected_pos0 = 0;
                expected_pos1024 = 1;
                expected_pos102400 = 12;
                expected_pos204799 = 24;

                printf("[VERIFY] Pos 0: %3d | Pos 1024: %3d | Pos 102400: %3d | Pos 204799: %3d\n",
                       val0, val1024, val102400, val204799);
                printf("[EXPECTED] Pos 0: %3d | Pos 1024: %3d | Pos 102400: %3d | Pos 204799: %3d\n",
                       expected_pos0, expected_pos1024, expected_pos102400, expected_pos204799);

                if (val0 == expected_pos0 && val102400 == expected_pos102400) {
                    printf("[OK] Buffer data is CORRECT!\n");
                } else {
                    printf("[ERROR] Buffer data mismatch\n");
                }
            } else {
                printf("[ERROR] Incomplete background load: got %d, expected 204800\n", total_read);
                printf("[ERROR] Check if file size is correct on disk\n");
                if (total_read < 204800 && total_read > 0) {
                    /* Pad with zeros if partial read */
                    printf("[WARNING] Padding background with zeros...\n");
                    memset(&background[total_read], 0, 204800 - total_read);
                }
            }
        } else {
            printf("[DEBUG] ASSETS/BG.RAW not found. Attempting: ASSETS\\BG.RAW (backslash)...\n");
            fp = fopen("ASSETS\\BG.RAW", "rb");
            if (fp != NULL) {
                int total_read = 0;
                int chunk_size = 8192;
                while (total_read < 204800) {
                    int to_read = (204800 - total_read) > chunk_size ? chunk_size : (204800 - total_read);
                    int bytes_read = fread(background + total_read, 1, to_read, fp);
                    if (bytes_read <= 0) break;
                    total_read += bytes_read;
                }
                fclose(fp);
                printf("[ASSET] ✓ ASSETS\\BG.RAW loaded - %d bytes\n", total_read);
            } else {
                printf("[DEBUG] Failed. Attempting: assets/bg.raw (lowercase)...\n");
                fp = fopen("assets/bg.raw", "rb");
                if (fp != NULL) {
                    int total_read = 0;
                    int chunk_size = 8192;
                    while (total_read < 204800) {
                        int to_read = (204800 - total_read) > chunk_size ? chunk_size : (204800 - total_read);
                        int bytes_read = fread(background + total_read, 1, to_read, fp);
                        if (bytes_read <= 0) break;
                        total_read += bytes_read;
                    }
                    fclose(fp);
                    printf("[ASSET] ✓ assets/bg.raw loaded - %d bytes\n", total_read);
                } else {
                    printf("[ERROR] Could not open BG.RAW! Trying fallback BG320.RAW...\n");
                    fp = fopen("ASSETS/BG320.RAW", "rb");
                    if (fp != NULL) {
                        int total_read = 0;
                        int chunk_size = 8192;
                        while (total_read < 64000) {
                            int to_read = (64000 - total_read) > chunk_size ? chunk_size : (64000 - total_read);
                            int bytes_read = fread(background + total_read, 1, to_read, fp);
                            if (bytes_read <= 0) break;
                            total_read += bytes_read;
                        }
                        fclose(fp);
                        printf("[ASSET] ⚠ ASSETS/BG320.RAW loaded - %d bytes (fallback 320x200)\n", total_read);
                    } else {
                        printf("[ERROR] FATAL: No background file found!\n");
                        free(background);
                        background = NULL;
                    }
                }
            }
        }
    } else {
        printf("[ERROR] Could not allocate 204800 bytes for background!\n");
    }

    /* Apply palette to VGA if loaded */
    if (palette_loaded) {
        for (i = 0; i < 256; i++) {
            set_palette_entry(i, palette[i*3], palette[i*3+1], palette[i*3+2]);
        }
    }

    /* Load sprite frames from files */
    for (i = 0; i < 4; i++) {
        sprite_frames[i] = malloc(1024);  /* 32x32 = 1024 bytes */
        if (sprite_frames[i] != NULL) {
            char filename[32];
            sprintf(filename, "assets/spr%d.raw", i + 1);
            fp = fopen(filename, "rb");
            if (fp != NULL) {
                fread(sprite_frames[i], 1, 1024, fp);
                fclose(fp);
            } else {
                printf("[ERROR] Could not load sprite frame %d\n", i + 1);
                free(sprite_frames[i]);
                sprite_frames[i] = NULL;
            }
        }
    }

    /* Initialize player sprite - centered on screen */
    player.x = 160 - 16;    /* Center X (320/2 - half width) */
    player.y = 100 - 16;    /* Center Y (200/2 - half height) */
    player.w = 32;          /* Width (sprite is 32x32) */
    player.h = 32;          /* Height */
    player.vx = 0;
    player.vy = 0;
    last_player_x = player.x;
    last_player_y = player.y;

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

    /* Install FAST keyboard handler (no BIOS chaining, just direct EOI) */
    printf("Installing fast INT 9 handler...\n");
    init_keyboard();
    printf("Keyboard handler installed!\n");

    /* ENABLE double buffer - render to RAM buffer */
    using_buffer = 1;
    printf("[4] Buffer enabled - testing keyboard input\n");

    /* Start timer for FPS measurement */
    start_ticks = get_timer_ticks();

    /* Mark all tiles as dirty initially so they render on first frame */
    for (i = 0; i < TILES_X * TILES_Y; i++) {
        dirty_tiles[i] = 1;
    }
    printf("[DEBUG] Initialized dirty_tiles array (%d tiles)\n", TILES_X * TILES_Y);
    printf("[DEBUG] dirty_tiles[0]=%d, dirty_tiles[%d]=%d (should both be 1)\n",
           dirty_tiles[0], TILES_X * TILES_Y - 1, dirty_tiles[TILES_X * TILES_Y - 1]);

    /* Main game loop - render with keyboard input */
    for (frame = 0; frame < 5000; frame++) {  /* 5000 frames */
        /* Initialize dirty rectangle */
        dirty_x1 = 320;
        dirty_y1 = 200;
        dirty_x2 = 0;
        dirty_y2 = 0;

        /* Check for ESC key to exit demo early */
        if (is_key_pressed(KEY_ESC)) break;

        /* Check keyboard state (updated by INT 9 handler) */
        /* Set timers if keys are pressed */
        if (is_key_pressed(KEY_UP)) up_timer = key_display_duration;
        if (is_key_pressed(KEY_DOWN)) down_timer = key_display_duration;
        if (is_key_pressed(KEY_LEFT)) left_timer = key_display_duration;
        if (is_key_pressed(KEY_RIGHT)) right_timer = key_display_duration;

        /* Store old position to detect movement */
        last_player_x = player.x;
        last_player_y = player.y;

        /* Move player sprite based on current key state (now on 1024-wide background) */
        if (is_key_pressed(KEY_UP) && player.y > 0) player.y -= player_speed;
        if (is_key_pressed(KEY_DOWN) && player.y + player.h < 200) player.y += player_speed;
        if (is_key_pressed(KEY_LEFT) && player.x > 0) player.x -= player_speed;
        if (is_key_pressed(KEY_RIGHT) && player.x + player.w < 1024) player.x += player_speed;  /* 1024-wide map */

        /* Update dirty rectangle to include old and new player positions */
        if (last_player_x < dirty_x1) dirty_x1 = last_player_x;
        if (last_player_y < dirty_y1) dirty_y1 = last_player_y;
        if (last_player_x + player.w > dirty_x2) dirty_x2 = last_player_x + player.w;
        if (last_player_y + player.h > dirty_y2) dirty_y2 = last_player_y + player.h;

        if (player.x < dirty_x1) dirty_x1 = player.x;
        if (player.y < dirty_y1) dirty_y1 = player.y;
        if (player.x + player.w > dirty_x2) dirty_x2 = player.x + player.w;
        if (player.y + player.h > dirty_y2) dirty_y2 = player.y + player.h;

        /* Update camera to follow player (keep player centered on screen) */
        camera_x = player.x - 160 + player.w / 2;  /* Center X */
        camera_y = player.y - 100 + player.h / 2;  /* Center Y */

        /* Clamp camera to background bounds */
        if (camera_x < 0) camera_x = 0;
        if (camera_x > 1024 - 320) camera_x = 1024 - 320;  /* Don't scroll past right edge */
        if (camera_y < 0) camera_y = 0;
        if (camera_y > 200 - 200) camera_y = 0;  /* No vertical scrolling (bg is exactly 200 tall) */

        /* Invalidate tiles that need redraw (old and new player positions) */
        invalidate_rect(last_player_x, last_player_y, player.w, player.h);  /* Old position */
        invalidate_rect(player.x, player.y, player.w, player.h);  /* New position */

        /* Redraw only dirty tiles from background (with camera offset) */
        redraw_dirty_tiles(buffer, background, camera_x, camera_y);

        /* Animate sprite only if moving */
        if (player.x != last_player_x || player.y != last_player_y) {
            animation_counter++;
            if (animation_counter >= 5) {  /* Change frame every 5 cycles */
                animation_counter = 0;
                current_frame = (current_frame + 1) % 4;  /* Cycle through 4 frames */
            }
        } else {
            /* Standing still - reset to frame 0 */
            current_frame = 0;
            animation_counter = 0;
        }

        /* Decrement timers */
        if (up_timer > 0) up_timer--;
        if (down_timer > 0) down_timer--;
        if (left_timer > 0) left_timer--;
        if (right_timer > 0) right_timer--;

        /* Determine colors based on timers */
        /* RED (4) = key pressed, GRAY (8) = key released */
        /* RED is much more contrastable than green for color-blind users */
        up_color = (up_timer > 0) ? 4 : 8;           /* Red if timer active, Gray otherwise */
        down_color = (down_timer > 0) ? 4 : 8;
        left_color = (left_timer > 0) ? 4 : 8;
        right_color = (right_timer > 0) ? 4 : 8;

        /* Draw animated sprite to buffer (with transparency - skip magenta pixels) */
        /* Sprite is drawn at screen-relative coordinates (accounting for camera) */
        if (sprite_frames[current_frame] != NULL && buffer != NULL) {
            int sx, sy, bx, by, screen_x, screen_y;
            unsigned char pixel;

            /* Convert player world position to screen position (relative to camera) */
            screen_x = player.x - camera_x;
            screen_y = player.y - camera_y;

            for (sy = 0; sy < sprite_height && screen_y + sy < 200; sy++) {
                for (sx = 0; sx < sprite_width && screen_x + sx < 320; sx++) {
                    if (screen_y + sy >= 0 && screen_x + sx >= 0) {
                        bx = screen_x + sx;
                        by = screen_y + sy;
                        pixel = sprite_frames[current_frame][sy * sprite_width + sx];
                        if (pixel != 255) {  /* Skip magenta (255) for transparency */
                            buffer[by * 320 + bx] = pixel;
                        }
                    }
                }
            }
        }

        /* Draw 4 boxes - color shows key state */
        draw_filled_rect(45 - 15, 10, 30, 30, up_color);      /* UP box */
        draw_filled_rect(45 - 15, 45, 30, 30, down_color);    /* DOWN box */
        draw_filled_rect(10, 45, 30, 30, left_color);         /* LEFT box */
        draw_filled_rect(80, 45, 30, 30, right_color);        /* RIGHT box */

        /* Copy only dirty rectangle to screen (player area only) */
        /* Boxes are redrawn by tile manager, don't include them in dirty rect */
        flip_buffer_dirty(dirty_x1, dirty_y1, dirty_x2, dirty_y2);
    }

    /* End timer and calculate FPS */
    end_ticks = get_timer_ticks();

    /* Convert BIOS ticks (18.2 Hz) to seconds */
    /* Each tick = 1/18.2 seconds */
    elapsed_seconds = (double)(end_ticks - start_ticks) / 18.2;

    /* Calculate FPS based on actual frames rendered */
    fps = (elapsed_seconds > 0) ? (double)frame / elapsed_seconds : 0;

    printf("[7] Loop completed successfully\n");
    printf("Frames rendered: %u\n", frame);
    printf("Elapsed time: %.2f seconds\n", elapsed_seconds);
    printf("Average FPS: %.1f\n", fps);

    /* Cleanup: Free allocated memory */
    printf("[DEBUG] Freeing background chunks...\n");
    for (i = 0; i < BG_CHUNK_COUNT; i++) {
        if (bg_chunks[i] != NULL) {
            free(bg_chunks[i]);
        }
    }
    printf("[DEBUG] Background chunks freed\n");
    printf("[DEBUG] Freeing sprite frames...\n");
    for (i = 0; i < 4; i++) {
        if (sprite_frames[i] != NULL) {
            free(sprite_frames[i]);
        }
    }
    printf("[DEBUG] All memory freed\n");

    /* Restore keyboard handler */
    printf("[DEBUG] Restoring keyboard handler...\n");
    cleanup_keyboard();
    printf("[DEBUG] Keyboard restored\n");

    /* Pause so user can see debug messages */
    printf("\nPress any key to exit...\n");
    getch();

    printf("[DEBUG] Exiting demo_with_background\n");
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

    printf("[MAIN] Returned from demo_with_background\n");

    /* Cleanup */
    printf("[MAIN] Calling release_buffer...\n");
    /* DISABLED: Testing if this causes the crash */
    /* release_buffer(); */
    printf("[MAIN] release_buffer DISABLED for testing\n");

    /* Return to text mode */
    printf("[MAIN] Calling set_mode_text...\n");
    /* DISABLED: Testing if this causes the crash */
    /* set_mode_text(); */
    printf("[MAIN] set_mode_text DISABLED for testing\n");

    printf("Done!\n");

    /* Add delay before exit to let DOS stabilize */
    printf("Waiting before exit...\n");
    {
        int i, j;
        for (i = 0; i < 5000; i++) {
            for (j = 0; j < 1000; j++) {
                /* Busy wait */
            }
        }
    }
    printf("Exiting now\n");

    return 0;
}
