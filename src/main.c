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

/* Copy bytes from chunked background buffer, handling chunk boundaries */
void copy_scanline_from_bg(unsigned char *dst, long src_offset, int count) {
    int i;
    int chunk_num, chunk_offset, bytes_left_in_chunk, bytes_to_copy;
    unsigned char far *chunk_ptr;

    i = 0;
    while (i < count) {
        chunk_num = (src_offset + i) / BG_CHUNK_SIZE;
        chunk_offset = (src_offset + i) % BG_CHUNK_SIZE;
        bytes_left_in_chunk = BG_CHUNK_SIZE - chunk_offset;
        bytes_to_copy = (count - i > bytes_left_in_chunk) ? bytes_left_in_chunk : (count - i);

        chunk_ptr = bg_chunks[chunk_num] + chunk_offset;

        /* Use memcpy for speed when copying from chunked far buffer */
        memcpy(&dst[i], chunk_ptr, bytes_to_copy);

        i += bytes_to_copy;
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

/* Draw background rect (for clearing sprite trails and scrolling) */
void draw_background_rect(unsigned char *buf, int screen_x, int screen_y, int w, int h, int cam_x, int cam_y) {
    int row;
    long src_idx;
    int y, dst_idx;
    int bg_width = 1024;

    if (buf == NULL) return;

    /* Clamp to screen bounds */
    if (screen_x < 0) screen_x = 0;
    if (screen_y < 0) screen_y = 0;
    if (screen_x + w > 320) w = 320 - screen_x;
    if (screen_y + h > 200) h = 200 - screen_y;
    if (w <= 0 || h <= 0) return;

    for (row = 0; row < h; row++) {
        y = screen_y + row;
        /* Calculate source offset in background (1024x200) */
        src_idx = (long)(cam_y + y) * bg_width + (cam_x + screen_x);
        dst_idx = y * 320 + screen_x;

        /* Copy scanline from background buffer, handling chunk boundaries safely */
        copy_scanline_from_bg(&buf[dst_idx], src_idx, w);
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
    int last_camera_x = -1, last_camera_y = -1;  /* Track camera movement (init to -1 to force first frame redraw) */
    FILE *fp;
    int i, palette_loaded = 0;

    /* Load background palette from file */
    memset(palette, 0, 768);
    fp = fopen("BG_PAL.RAW", "rb");
    if (fp != NULL) {
        int pal_bytes = fread(palette, 1, 768, fp);
        fclose(fp);
        if (pal_bytes == 768) {
            palette_loaded = 1;
            printf("[OK] Palette loaded\n");
        }
    } else {
        fp = fopen("assets/bg_pal.raw", "rb");
        if (fp != NULL) {
            int pal_bytes = fread(palette, 1, 768, fp);
            fclose(fp);
            palette_loaded = (pal_bytes == 768);
        }
    }

    /* Load background from file (1024x200 for scrolling) */
    /* Use chunked allocation (25 x 8192 bytes) instead of single large malloc */
    for (i = 0; i < BG_CHUNK_COUNT; i++) {
        bg_chunks[i] = (unsigned char far *)malloc(BG_CHUNK_SIZE);
        if (bg_chunks[i] == NULL) {
            printf("[ERROR] Could not allocate background chunk %d\n", i);
            break;
        }
    }
    background = bg_chunks[0];  /* For compatibility, point to first chunk */

    if (background != NULL) {
        fp = fopen("ASSETS/BG.RAW", "rb");
        if (fp != NULL) {
            /* Read in 8KB chunks to avoid fread() limits on DOS */
            long total_read = 0;
            int chunk_size = 8192;
            int to_read;
            unsigned char far *chunk_ptr;
            int bytes_read;

            while (total_read < 204800) {
                to_read = (204800 - total_read) > chunk_size ? chunk_size : (int)(204800 - total_read);
                chunk_ptr = get_bg_ptr(total_read);
                if (chunk_ptr == NULL) break;
                bytes_read = fread(chunk_ptr, 1, to_read, fp);
                if (bytes_read <= 0) break;
                total_read += bytes_read;
            }
            fclose(fp);
            printf("[OK] Background loaded: %ld bytes\n", total_read);
        } else {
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
            } else {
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
                } else {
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
                        printf("[FALLBACK] Using BG320.RAW (320x200)\n");
                    } else {
                        printf("[ERROR] No background file found!\n");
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

    printf("Starting demo with background scrolling...\n");
    printf("Press ESC to exit, arrow keys to move\n");
    getch();

    /* Install keyboard handler */
    init_keyboard();
    using_buffer = 1;
    start_ticks = get_timer_ticks();

    /* Mark all tiles as dirty initially for first-frame rendering */
    for (i = 0; i < TILES_X * TILES_Y; i++) {
        dirty_tiles[i] = 1;
    }

    /* Main game loop - render with keyboard input */
    for (frame = 0; frame < 5000; frame++) {  /* 5000 frames */
        /* Initialize dirty rectangle (will be updated with scroll region later) */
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

        /* Update camera to follow player (keep player centered on screen) */
        camera_x = player.x - 160 + player.w / 2;  /* Center X */
        camera_y = player.y - 100 + player.h / 2;  /* Center Y */

        /* Clamp camera to background bounds */
        if (camera_x < 0) camera_x = 0;
        if (camera_x > 1024 - 320) camera_x = 1024 - 320;  /* Don't scroll past right edge */
        if (camera_y < 0) camera_y = 0;
        if (camera_y > 200 - 200) camera_y = 0;  /* No vertical scrolling (bg is exactly 200 tall) */

        /* RENDERING: Draw background behind sprite */
        if (last_camera_x < 0) {
            /* First frame: draw entire screen */
            draw_background_rect(buffer, 0, 0, 320, 200, camera_x, camera_y);
            last_camera_x = camera_x;
            last_camera_y = camera_y;
        } else if (camera_x != last_camera_x || camera_y != last_camera_y) {
            /* Camera moved: shift buffer and draw only the exposed edge */
            int delta_x = camera_x - last_camera_x;

            if (delta_x > 0) {
                /* Scrolled RIGHT: shift buffer left, draw right edge */
                memmove(buffer, buffer + delta_x, (320 - delta_x) * 200);
                draw_background_rect(buffer, 320 - delta_x, 0, delta_x, 200, camera_x, camera_y);
                /* Mark right edge as dirty */
                dirty_x1 = 320 - delta_x;
                dirty_y1 = 0;
                dirty_x2 = 320;
                dirty_y2 = 200;
            } else if (delta_x < 0) {
                /* Scrolled LEFT: shift buffer right, draw left edge */
                delta_x = -delta_x;
                memmove(buffer + delta_x, buffer, (320 - delta_x) * 200);
                draw_background_rect(buffer, 0, 0, delta_x, 200, camera_x, camera_y);
                /* Mark left edge as dirty */
                dirty_x1 = 0;
                dirty_y1 = 0;
                dirty_x2 = delta_x;
                dirty_y2 = 200;
            }

            last_camera_x = camera_x;
            last_camera_y = camera_y;
        }

        /* Update dirty rect with sprite movement (converted to screen coordinates) */
        if (last_player_x != player.x || last_player_y != player.y) {
            int old_screen_x = last_player_x - camera_x;
            int old_screen_y = last_player_y - camera_y;
            int new_screen_x = player.x - camera_x;
            int new_screen_y = player.y - camera_y;

            if (old_screen_x < dirty_x1) dirty_x1 = old_screen_x;
            if (old_screen_y < dirty_y1) dirty_y1 = old_screen_y;
            if (old_screen_x + player.w > dirty_x2) dirty_x2 = old_screen_x + player.w;
            if (old_screen_y + player.h > dirty_y2) dirty_y2 = old_screen_y + player.h;

            if (new_screen_x < dirty_x1) dirty_x1 = new_screen_x;
            if (new_screen_y < dirty_y1) dirty_y1 = new_screen_y;
            if (new_screen_x + player.w > dirty_x2) dirty_x2 = new_screen_x + player.w;
            if (new_screen_y + player.h > dirty_y2) dirty_y2 = new_screen_y + player.h;
        }

        /* Clamp dirty rect to screen bounds */
        if (dirty_x1 < 0) dirty_x1 = 0;
        if (dirty_y1 < 0) dirty_y1 = 0;
        if (dirty_x2 > 320) dirty_x2 = 320;
        if (dirty_y2 > 200) dirty_y2 = 200;

        /* Clear sprite's old position by redrawing background there */
        if (last_player_x != player.x || last_player_y != player.y) {
            draw_background_rect(buffer, last_player_x - camera_x, last_player_y - camera_y,
                                player.w, player.h, camera_x, camera_y);
        }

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

        /* Copy only dirty rectangle to video memory */
        if (dirty_x1 < dirty_x2 && dirty_y1 < dirty_y2) {
            flip_buffer_dirty(dirty_x1, dirty_y1, dirty_x2, dirty_y2);
        }
    }

    /* End timer and calculate FPS */
    end_ticks = get_timer_ticks();
    elapsed_seconds = (double)(end_ticks - start_ticks) / 18.2;
    fps = (elapsed_seconds > 0) ? (double)frame / elapsed_seconds : 0;

    printf("Frames: %u | Time: %.2f sec | FPS: %.1f\n", frame, elapsed_seconds, fps);

    /* Cleanup */
    for (i = 0; i < BG_CHUNK_COUNT; i++) {
        if (bg_chunks[i] != NULL) {
            free(bg_chunks[i]);
        }
    }
    for (i = 0; i < 4; i++) {
        if (sprite_frames[i] != NULL) {
            free(sprite_frames[i]);
        }
    }

    cleanup_keyboard();
    printf("Press any key to exit...\n");
    getch();
}

int main(void) {
    printf("DOS Platformer Engine - Scrolling Demo\n");
    printf("Background: 1024x200 | Sprite: 32x32\n");
    printf("Assets: BG.RAW, SPR1-4.RAW, BG_PAL.RAW\n\n");

    getch();

    set_mode_13h();
    init_buffer();
    demo_with_background();
    release_buffer();
    set_mode_text();

    printf("Done!\n");
    return 0;
}
