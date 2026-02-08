#include <stdio.h>
#include <conio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <dos.h>
#include "video.h"
#include "keyboard.h"
#include "tilemap.h"
#include "sprite.h"

/* Sprite structure */
struct Sprite {
    int x, y;
    int vx, vy;
    int w, h;
};

/* Platform structure */
struct Platform {
    int x, y;  /* World coordinates (top-left corner) */
    int w, h;  /* Dimensions in pixels */
};

/* Physics constants */
#define GRAVITY 1           /* Accelerazione verso il basso (px/frame²) */
#define TERMINAL_VELOCITY 8 /* Velocità massima caduta (px/frame) */
#define JUMP_STRENGTH -8    /* Velocità iniziale salto (px/frame) */

/* Sky color (palette index for empty tile areas) */
#define SKY_COLOR 0

/* Hardcoded platform array for test level */
/* ALIGNED TO TILEMAP GRID: all platforms positioned at tile boundaries (multiples of 16) */
#define MAX_PLATFORMS 10
struct Platform platforms[MAX_PLATFORMS] = {
    {0, 176, 1024, 32},     /* Ground platform - full width (tile Y=11, y=176) */
    {80, 160, 80, 16},      /* Low platform (tile Y=10, y=160) - tiles 5-10 */
    {176, 144, 80, 16},     /* Mid platform (tile Y=9, y=144) - tiles 11-16 */
    {304, 128, 80, 16},     /* High platform (tile Y=8, y=128) - tiles 19-24 */
    {416, 160, 64, 16},     /* Gap left (tile Y=10, y=160) - tiles 26-30, 64px wide */
    {496, 160, 64, 16},     /* Gap right (tile Y=10, y=160) - tiles 31-35, 64px wide */
    {576, 144, 64, 16},     /* Staircase step 1 (tile Y=9, y=144) - tiles 36-40 */
    {656, 128, 64, 16},     /* Staircase step 2 (tile Y=8, y=128) - tiles 41-45 */
    {720, 112, 80, 16},     /* Staircase step 3 (tile Y=7, y=112) - tiles 45-50 */
    {0, 0, 0, 0}            /* Unused */
};
int platform_count = 9;

/* Player physics state */
int on_ground = 0;          /* 1 se player è a terra, 0 se in aria */

/* Tilemap */
Tilemap *tilemap = NULL;

/* FPS tracking */
int fps_display = 0;  /* Current displayed FPS value */

/* Copy rectangle from clean_bg to buffer (for erasing sprite trails) */
void restore_rect(unsigned char *dst, unsigned char *src,
                  int x, int y, int w, int h) {
    int row, x1, x2, by, count;

    for (row = 0; row < h; row++) {
        by = y + row;
        if (by < 0) continue;
        if (by >= SCREEN_HEIGHT) break;

        x1 = (x < 0) ? 0 : x;
        x2 = (x + w > SCREEN_WIDTH) ? SCREEN_WIDTH : x + w;
        count = x2 - x1;
        if (count <= 0) continue;

        memcpy(&dst[by * SCREEN_WIDTH + x1],
               &src[by * SCREEN_WIDTH + x1], count);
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

/* AABB collision detection between sprite and platform */
int check_platform_collision(struct Sprite *s, struct Platform *p) {
    return (s->x < p->x + p->w &&
            s->x + s->w > p->x &&
            s->y < p->y + p->h &&
            s->y + s->h > p->y);
}

/* Detect landing from above (not from below or sides) */
int is_landing_from_above(struct Sprite *s, struct Platform *p, int prev_y) {
    int player_bottom = s->y + s->h;
    int prev_bottom = prev_y + s->h;
    int platform_top = p->y;

    return (s->vy >= 0 &&
            prev_bottom <= platform_top &&
            player_bottom >= platform_top);
}

/* Draw platforms for debugging visualization (top edge only) */
void draw_platforms_debug(unsigned char *buf, int cam_x, int cam_y) {
    int i;

    for (i = 0; i < platform_count; i++) {
        struct Platform *p = &platforms[i];
        int screen_x = p->x - cam_x;
        int screen_y = p->y - cam_y;
        int screen_x2 = screen_x + p->w;

        /* Skip off-screen platforms */
        if (screen_x2 < 0 || screen_x >= 320 ||
            screen_y < 0 || screen_y >= 200) {
            continue;
        }

        /* Draw top edge line only (fast!) */
        draw_line(screen_x, screen_y, screen_x2, screen_y, 208);
    }
}

/* Update player physics and movement (call once per frame) */
void update_player_physics(struct Sprite *p, int player_speed) {
    int prev_y;
    int i;
    struct Platform *landing_platform;
    int lowest_platform_y;
    int sprite_center_x;

    prev_y = p->y;

    /* Apply gravity */
    if (!on_ground) {
        p->vy += GRAVITY;
        if (p->vy > TERMINAL_VELOCITY) {
            p->vy = TERMINAL_VELOCITY;
        }
    }

    /* Horizontal movement from input */
    if (is_key_pressed(KEY_LEFT) && p->x > 0) {
        p->vx = -player_speed;
    } else if (is_key_pressed(KEY_RIGHT) && p->x + p->w < 1024) {
        p->vx = player_speed;
    } else {
        p->vx = 0;
    }

    /* Jump */
    if (is_key_pressed(KEY_SPACE) && on_ground) {
        p->vy = JUMP_STRENGTH;
        on_ground = 0;
    }

    /* Apply velocity */
    p->x += p->vx;
    p->y += p->vy;

    /* Platform collision detection */
    on_ground = 0;

    landing_platform = NULL;
    lowest_platform_y = -1;
    sprite_center_x = p->x + p->w / 2;

    for (i = 0; i < platform_count; i++) {
        struct Platform *plat = &platforms[i];
        int sprite_over_platform = (sprite_center_x >= plat->x && sprite_center_x < plat->x + plat->w);
        int vertical_collision = (p->y < plat->y + plat->h && p->y + p->h > plat->y);

        if (sprite_over_platform && vertical_collision) {
            if (is_landing_from_above(p, plat, prev_y)) {
                if (plat->y > lowest_platform_y) {
                    landing_platform = plat;
                    lowest_platform_y = plat->y;
                }
            }
        }
    }

    if (landing_platform != NULL) {
        p->y = landing_platform->y - p->h;
        p->vy = 0;
        on_ground = 1;
    }

    /* Screen bounds */
    if (p->x < 0) p->x = 0;
    if (p->x + p->w > 1024) p->x = 1024 - p->w;
    if (p->y < 0) {
        p->y = 0;
        p->vy = 0;
    }
}

/* Demo with tilemap and animated sprite */
void demo_with_background(void) {
    unsigned int frame;
    struct Sprite player;
    int player_speed = 2;
    SpriteSheet *player_spr = NULL;
    unsigned char palette[768];
    unsigned char *clean_bg = NULL;  /* Pre-composed background (sky + tiles) */
    int current_frame = 0;
    int animation_counter = 0;
    int anim_delay = 5;
    int last_player_x = 0, last_player_y = 0;
    int camera_x = 0, camera_y = 0;
    int last_camera_x = -1, last_camera_y = -1;
    int old_screen_x = 0, old_screen_y = 0;  /* Previous frame sprite screen pos */
    int spr_w = 32, spr_h = 32;              /* Sprite dimensions (cached) */
    int bg_rebuild = 1;                       /* Force first-frame rebuild */
    int clean_bg_valid = 0;                    /* 0 = clean_bg needs rebuild */
    unsigned long fps_last_tick;               /* BIOS tick at last FPS update */
    int fps_frame_count = 0;                   /* Frames since last FPS update */
    unsigned long frame_tick;                  /* BIOS tick at start of frame */
    FILE *fp;
    int i, palette_loaded = 0;

    /* Try loading custom palette from file.
       If not found, Mode 13h default VGA palette is used (all 256 colors). */
    memset(palette, 0, 768);
    fp = fopen("ASSETS\\BG_PAL.RAW", "rb");
    if (fp == NULL) fp = fopen("ASSETS/BG_PAL.RAW", "rb");
    if (fp == NULL) fp = fopen("assets/bg_pal.raw", "rb");
    if (fp != NULL) {
        int pal_bytes = fread(palette, 1, 768, fp);
        fclose(fp);
        if (pal_bytes == 768) {
            palette_loaded = 1;
        }
    }

    /* Load tilemap from MAP file */
    if (tilemap == NULL) {
        tilemap = load_tilemap("level01.map", "assets/tileset.raw");
    }

    /* Apply palette to VGA if loaded */
    if (palette_loaded) {
        for (i = 0; i < 256; i++) {
            set_palette_entry(i, palette[i*3], palette[i*3+1], palette[i*3+2]);
        }
    }

    /* Load player sprite from .spr file */
    player_spr = load_sprite("ASSETS/PLAYER.SPR");
    if (player_spr == NULL) {
        player_spr = load_sprite("assets/player.spr");
    }
    if (player_spr != NULL) {
        if (player_spr->header.fps > 0) {
            anim_delay = 18 / player_spr->header.fps;
            if (anim_delay < 1) anim_delay = 1;
        }
    }

    /* Allocate clean background buffer (64000 bytes = 320x200) */
    clean_bg = (unsigned char *)malloc(64000u);
    if (clean_bg != NULL) {
        memset(clean_bg, SKY_COLOR, 64000u);
    }

    /* Initialize player sprite - centered on screen */
    player.w = (player_spr != NULL) ? player_spr->header.width : 32;
    player.h = (player_spr != NULL) ? player_spr->header.height : 32;
    player.x = 160 - player.w / 2;
    player.y = 100 - player.h / 2;
    player.vx = 0;
    player.vy = 0;
    on_ground = 1;
    last_player_x = player.x;
    last_player_y = player.y;
    spr_w = player.w;
    spr_h = player.h;

    /* Install keyboard handler */
    init_keyboard();
    using_buffer = 1;
    fps_last_tick = get_timer_ticks();

    /* Main game loop */
    for (frame = 0; frame < 50000u; frame++) {
        int screen_x, screen_y;

        if (is_key_pressed(KEY_ESC)) break;

        /* Record tick at frame start (for frame limiter) */
        frame_tick = get_timer_ticks();

        /* Store old position to detect movement */
        last_player_x = player.x;
        last_player_y = player.y;

        /* Update physics */
        update_player_physics(&player, player_speed);

        /* Update camera to follow player (centered) */
        camera_x = player.x - 160 + player.w / 2;
        camera_y = player.y - 100 + player.h / 2;

        /* Clamp camera to tilemap bounds */
        if (camera_x < 0) camera_x = 0;
        if (camera_x > 1024 - 320) camera_x = 1024 - 320;
        if (camera_y < 0) camera_y = 0;

        /* Player screen position (relative to camera) */
        screen_x = player.x - camera_x;
        screen_y = player.y - camera_y;

        /* === RENDERING === */

        if (camera_x != last_camera_x || camera_y != last_camera_y || bg_rebuild) {
            int dx = camera_x - last_camera_x;
            int dy = camera_y - last_camera_y;

            if (bg_rebuild || abs(dx) >= 160 || abs(dy) >= 100) {
                /* First frame or large jump: full redraw */
                memset(buffer, SKY_COLOR, 64000u);
                if (tilemap != NULL) {
                    draw_tilemap_layer(buffer, tilemap, 0, camera_x, camera_y);
                }
            } else {
                /* Incremental scroll: shift buffer and draw new strip */
                int row;

                /* Erase old sprite BEFORE shifting (clear + restore tiles) */
                {
                    int ey, ex1, ex2;
                    for (ey = 0; ey < spr_h; ey++) {
                        int by = old_screen_y + ey;
                        if (by < 0) continue;
                        if (by >= 200) break;
                        ex1 = (old_screen_x < 0) ? 0 : old_screen_x;
                        ex2 = (old_screen_x + spr_w > 320) ? 320 : old_screen_x + spr_w;
                        if (ex1 < ex2)
                            memset(&buffer[by * 320 + ex1], SKY_COLOR, ex2 - ex1);
                    }
                }
                if (tilemap != NULL) {
                    draw_tilemap_strip(buffer, tilemap, 0,
                                       last_camera_x, last_camera_y,
                                       old_screen_x, old_screen_y, spr_w, spr_h);
                }

                /* (FPS area restored after shift, see below) */

                if (dx != 0) {
                    /* Horizontal shift */
                    if (dx > 0) {
                        /* Scrolling right: shift buffer left */
                        for (row = 0; row < 200; row++) {
                            memmove(&buffer[row * 320],
                                    &buffer[row * 320 + dx],
                                    320 - dx);
                            /* Clear revealed strip on right */
                            memset(&buffer[row * 320 + 320 - dx], SKY_COLOR, dx);
                        }
                    } else {
                        /* Scrolling left: shift buffer right */
                        int adx = -dx;
                        for (row = 0; row < 200; row++) {
                            memmove(&buffer[row * 320 + adx],
                                    &buffer[row * 320],
                                    320 - adx);
                            /* Clear revealed strip on left */
                            memset(&buffer[row * 320], SKY_COLOR, adx);
                        }
                    }
                }

                if (dy != 0) {
                    /* Vertical shift */
                    if (dy > 0) {
                        /* Scrolling down: shift buffer up */
                        memmove(buffer, &buffer[dy * 320],
                                (unsigned)(200 - dy) * 320);
                        /* Clear revealed strip at bottom */
                        memset(&buffer[(200 - dy) * 320], SKY_COLOR,
                               (unsigned)dy * 320);
                    } else {
                        /* Scrolling up: shift buffer down */
                        int ady = -dy;
                        memmove(&buffer[ady * 320], buffer,
                                (unsigned)(200 - ady) * 320);
                        /* Clear revealed strip at top */
                        memset(buffer, SKY_COLOR, (unsigned)ady * 320);
                    }
                }

                /* Redraw tiles in the newly revealed strips */
                if (tilemap != NULL) {
                    if (dx > 0) {
                        /* New strip on the right edge */
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           320 - dx, 0, dx, 200);
                    } else if (dx < 0) {
                        /* New strip on the left edge */
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           0, 0, -dx, 200);
                    }
                    if (dy > 0) {
                        /* New strip at the bottom */
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           0, 200 - dy, 320, dy);
                    } else if (dy < 0) {
                        /* New strip at the top */
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           0, 0, 320, -dy);
                    }
                }

                /* Restore FPS area: clear shifted text, redraw tiles.
                   Must cover y=0 to 14+|dy| to catch shifted fragments. */
                {
                    int fy;
                    int fps_h = 14 + abs(dy);
                    if (fps_h > 30) fps_h = 30;
                    for (fy = 0; fy < fps_h; fy++) {
                        memset(&buffer[fy * 320 + 280], SKY_COLOR, 40);
                    }
                    if (tilemap != NULL) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           280, 0, 40, fps_h);
                    }
                }
            }

            /* Draw sprite */
            if (player_spr != NULL) {
                draw_sprite(buffer, player_spr, current_frame, screen_x, screen_y);
            }

            /* Layer 1: foreground tiles OVER sprite (secret passages) */
            if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                draw_tilemap_layer(buffer, tilemap, 1, camera_x, camera_y);
            }

            /* FPS counter */
            draw_number(289, 5, fps_display, 0);
            draw_number(288, 4, fps_display, 15);

            /* Full screen flip */
            flip_buffer();

            last_camera_x = camera_x;
            last_camera_y = camera_y;
            bg_rebuild = 0;

            /* Invalidate clean_bg (will rebuild when camera stops) */
            clean_bg_valid = 0;

        } else {
            /* Camera static: dirty rect optimization */

            /* Rebuild clean_bg once when transitioning from scrolling to static */
            if (!clean_bg_valid) {
                memset(clean_bg, SKY_COLOR, 64000u);
                if (tilemap != NULL) {
                    draw_tilemap_layer(clean_bg, tilemap, 0, camera_x, camera_y);
                    if (tilemap->header.layer_count >= 2) {
                        draw_tilemap_layer(clean_bg, tilemap, 1, camera_x, camera_y);
                    }
                }
                /* Copy clean_bg to buffer (one-time sync) */
                memcpy(buffer, clean_bg, 64000u);
                clean_bg_valid = 1;

                /* Draw sprite + FPS for this transition frame */
                if (player_spr != NULL) {
                    draw_sprite(buffer, player_spr, current_frame, screen_x, screen_y);
                }
                if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                    draw_fg_over_rect(buffer, tilemap, 1, camera_x, camera_y,
                                      screen_x, screen_y, spr_w, spr_h);
                }
                draw_number(289, 5, fps_display, 0);
                draw_number(288, 4, fps_display, 15);
                flip_buffer();
            } else {
                /* Normal dirty rect frame */

                /* 1. Erase old sprite by restoring from clean_bg */
                restore_rect(buffer, clean_bg, old_screen_x, old_screen_y, spr_w, spr_h);

                /* 2. Erase old FPS counter area */
                restore_rect(buffer, clean_bg, 288, 4, 32, 10);

                /* 3. Draw sprite at new position */
                if (player_spr != NULL) {
                    draw_sprite(buffer, player_spr, current_frame, screen_x, screen_y);
                }

                /* 4. Draw foreground tiles over new sprite area */
                if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                    draw_fg_over_rect(buffer, tilemap, 1, camera_x, camera_y,
                                      screen_x, screen_y, spr_w, spr_h);
                }

                /* 5. Draw FPS counter */
                draw_number(289, 5, fps_display, 0);
                draw_number(288, 4, fps_display, 15);

                /* 6. Partial flip: sprite dirty rect */
                {
                    int dx1, dy1, dx2, dy2;
                    dx1 = (old_screen_x < screen_x) ? old_screen_x : screen_x;
                    dy1 = (old_screen_y < screen_y) ? old_screen_y : screen_y;
                    dx2 = (old_screen_x > screen_x) ? old_screen_x + spr_w : screen_x + spr_w;
                    dy2 = (old_screen_y > screen_y) ? old_screen_y + spr_h : screen_y + spr_h;
                    flip_buffer_dirty(dx1, dy1, dx2, dy2);
                }

                /* 7. Partial flip: FPS counter dirty rect */
                flip_buffer_dirty(288, 4, 320, 14);
            }
        }

        /* Save sprite screen position for next frame */
        old_screen_x = screen_x;
        old_screen_y = screen_y;

        /* Animate sprite only if moving */
        if (player.x != last_player_x || player.y != last_player_y) {
            animation_counter++;
            if (animation_counter >= anim_delay) {
                animation_counter = 0;
                if (player_spr != NULL) {
                    current_frame = (current_frame + 1) % player_spr->header.frame_count;
                }
            }
        } else {
            current_frame = 0;
            animation_counter = 0;
        }

        /* Update FPS counter (every ~1 second = 18 BIOS ticks) */
        fps_frame_count++;
        {
            unsigned long now = get_timer_ticks();
            if (now - fps_last_tick >= 18) {
                fps_display = fps_frame_count;
                fps_frame_count = 0;
                fps_last_tick = now;
            }
        }

        /* Frame limiter: sync to BIOS timer (18.2 Hz) */
        while (get_timer_ticks() == frame_tick) {
            /* busy-wait until next BIOS tick (~55ms intervals) */
        }
    }

    /* Cleanup */
    cleanup_keyboard();
    if (clean_bg != NULL) free(clean_bg);
    free_sprite(player_spr);
}

int main(void) {
    set_mode_13h();
    init_buffer();
    demo_with_background();
    release_buffer();
    set_mode_text();
    return 0;
}
