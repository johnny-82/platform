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
#include "font.h"
#include "entity.h"

/* Physics constants */
#define GRAVITY 2            /* Downward acceleration (px/frame^2) */
#define TERMINAL_VELOCITY 10 /* Max fall speed (px/frame) */
#define JUMP_STRENGTH -11    /* Initial jump velocity (odd = no zero-stall at peak) */

/* Sky color (palette index for empty areas) */
#define SKY_COLOR 0

/* Tilemap */
Tilemap *tilemap = NULL;

/* Font */
BitmapFont *game_font = NULL;

/* FPS tracking */
int fps_display = 0;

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

    regs.h.ah = 0x00;
    int86(0x1a, &regs, &regs);
    ticks = ((unsigned long)regs.w.cx << 16) | regs.w.dx;
    return ticks;
}

/* Draw FPS counter using bitmap font (with shadow) */
void draw_fps(unsigned char *buf, int fps_val) {
    char fps_str[16];
    int len, i;

    /* Convert number to string */
    if (fps_val <= 0) {
        fps_str[0] = '0';
        fps_str[1] = '\0';
    } else {
        len = 0;
        i = fps_val;
        while (i > 0) {
            fps_str[len++] = '0' + (i % 10);
            i /= 10;
        }
        fps_str[len] = '\0';
        /* Reverse */
        for (i = 0; i < len / 2; i++) {
            char tmp = fps_str[i];
            fps_str[i] = fps_str[len - 1 - i];
            fps_str[len - 1 - i] = tmp;
        }
    }

    if (game_font != NULL) {
        draw_font_text(buf, game_font, 289, 5, fps_str, 0);   /* Shadow */
        draw_font_text(buf, game_font, 288, 4, fps_str, 15);  /* White */
    }
}

/* Update player physics with tilemap-based collisions */
void update_player_physics(Entity *p, int player_speed) {
    int prev_y;
    int tile_size;
    int world_w, world_h;

    if (tilemap == NULL) return;

    tile_size = tilemap->tile_size;
    world_w = tilemap->header.width * tile_size;
    world_h = tilemap->header.height * tile_size;

    prev_y = p->y;

    /* Apply gravity */
    if (!p->on_ground) {
        p->vy += GRAVITY;
        if (p->vy > TERMINAL_VELOCITY) {
            p->vy = TERMINAL_VELOCITY;
        }
    }

    /* Horizontal movement from input */
    if (is_key_pressed(KEY_LEFT) && p->x > 0) {
        p->vx = -player_speed;
        p->facing = 1;
    } else if (is_key_pressed(KEY_RIGHT) && p->x + p->w < world_w) {
        p->vx = player_speed;
        p->facing = 0;
    } else {
        p->vx = 0;
    }

    /* Jump */
    if (is_key_pressed(KEY_SPACE) && p->on_ground) {
        p->vy = JUMP_STRENGTH;
        p->on_ground = 0;
    }

    /* === Horizontal movement + collision === */
    p->x += p->vx;

    if (p->vx != 0 && check_tilemap_collision(tilemap, 0, p->x, p->y, p->w, p->h, TILE_SOLID)) {
        /* Push back to tile boundary */
        if (p->vx > 0) {
            /* Moving right: snap left edge of blocking tile */
            p->x = ((p->x + p->w) / tile_size) * tile_size - p->w;
        } else {
            /* Moving left: snap right edge of blocking tile */
            p->x = ((p->x / tile_size) + 1) * tile_size;
        }
        p->vx = 0;
    }

    /* === Vertical movement + collision === */
    p->y += p->vy;
    p->on_ground = 0;

    if (p->vy >= 0) {
        /* Falling or stationary: check SOLID landing */
        if (check_tilemap_collision(tilemap, 0, p->x, p->y, p->w, p->h, TILE_SOLID)) {
            /* Snap to top of solid tile */
            p->y = ((p->y + p->h) / tile_size) * tile_size - p->h;
            p->vy = 0;
            p->on_ground = 1;
        }
        /* Check PLATFORM landing: only if sprite bottom actually overlaps a
           PLATFORM tile AND previous bottom was above that tile's top edge */
        else if (check_tilemap_collision(tilemap, 0, p->x, p->y, p->w, p->h, TILE_PLATFORM)) {
            int bottom_ty = (p->y + p->h - 1) / tile_size;
            int platform_top = bottom_ty * tile_size;
            int prev_bottom = prev_y + p->h;

            /* Only land if previous bottom was at or above the platform top */
            if (prev_bottom <= platform_top) {
                p->y = platform_top - p->h;
                p->vy = 0;
                p->on_ground = 1;
            }
        }
    } else {
        /* Jumping up: check ceiling (SOLID only) */
        if (check_tilemap_collision(tilemap, 0, p->x, p->y, p->w, p->h, TILE_SOLID)) {
            /* Push down to bottom of ceiling tile */
            p->y = ((p->y / tile_size) + 1) * tile_size;
            p->vy = 0;
        }
    }

    /* World bounds */
    if (p->x < 0) p->x = 0;
    if (p->x + p->w > world_w) p->x = world_w - p->w;
    if (p->y < 0) {
        p->y = 0;
        p->vy = 0;
    }
    if (p->y + p->h > world_h) {
        p->y = world_h - p->h;
        p->vy = 0;
        p->on_ground = 1;
    }
}

/* Main game demo */
void demo_with_background(void) {
    unsigned int frame;
    Entity *player;
    int player_speed = 2;
    SpriteSheet *player_spr = NULL;
    unsigned char palette[768];
    unsigned char *clean_bg = NULL;
    int last_player_x = 0, last_player_y = 0;
    int camera_x = 0, camera_y = 0;
    int last_camera_x = -1, last_camera_y = -1;
    int old_screen_x = 0, old_screen_y = 0;
    int spr_w = 32, spr_h = 32;
    int bg_rebuild = 1;
    int clean_bg_valid = 0;
    unsigned long fps_last_tick;
    int fps_frame_count = 0;
    unsigned long frame_tick;
    FILE *fp;
    int i, palette_loaded = 0;
    int world_w, world_h;

    /* Try loading custom palette */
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

    /* Load tilemap */
    if (tilemap == NULL) {
        tilemap = load_tilemap("level01.map", "assets/tileset.raw");
    }

    /* Apply palette */
    if (palette_loaded) {
        for (i = 0; i < 256; i++) {
            set_palette_entry(i, palette[i*3], palette[i*3+1], palette[i*3+2]);
        }
    }

    /* Load font */
    game_font = load_font("ASSETS/FONT.FNT");
    if (game_font == NULL) {
        game_font = load_font("assets/font.fnt");
    }

    /* Load player sprite */
    player_spr = load_sprite("ASSETS/PLAYER.SPR");
    if (player_spr == NULL) {
        player_spr = load_sprite("assets/player.spr");
    }

    /* Initialize entity system */
    init_entities();

    /* Spawn player as entity 0 */
    player = spawn_entity(ENT_PLAYER, 160, 100, player_spr);
    if (player != NULL) {
        spr_w = player->w;
        spr_h = player->h;
        player->on_ground = 1;
        /* Center player on screen */
        player->x = 160 - player->w / 2;
        player->y = 100 - player->h / 2;
    }

    /* Calculate world bounds from tilemap */
    if (tilemap != NULL) {
        world_w = tilemap->header.width * tilemap->tile_size;
        world_h = tilemap->header.height * tilemap->tile_size;
    } else {
        world_w = 1024;
        world_h = 200;
    }

    /* Allocate clean background buffer */
    clean_bg = (unsigned char *)malloc(64000u);
    if (clean_bg != NULL) {
        memset(clean_bg, SKY_COLOR, 64000u);
    }

    /* Install keyboard handler */
    init_keyboard();
    using_buffer = 1;
    fps_last_tick = get_timer_ticks();

    /* Main game loop */
    for (frame = 0; frame < 50000u; frame++) {
        int screen_x, screen_y;

        if (is_key_pressed(KEY_ESC)) break;
        if (player == NULL) break;

        frame_tick = get_timer_ticks();

        /* Store old position */
        last_player_x = player->x;
        last_player_y = player->y;

        /* Update physics */
        update_player_physics(player, player_speed);

        /* Update animation for all entities */
        for (i = 0; i < MAX_ENTITIES; i++) {
            if (entities[i].type != ENT_NONE && entities[i].active) {
                update_entity_animation(&entities[i]);
            }
        }

        /* Camera follows player */
        camera_x = player->x - 160 + player->w / 2;
        camera_y = player->y - 100 + player->h / 2;

        /* Clamp camera to world bounds */
        if (camera_x < 0) camera_x = 0;
        if (camera_x > world_w - 320) camera_x = world_w - 320;
        if (camera_y < 0) camera_y = 0;
        if (camera_y > world_h - 200) camera_y = world_h - 200;

        /* Player screen position */
        screen_x = player->x - camera_x;
        screen_y = player->y - camera_y;

        /* === RENDERING === */

        if (camera_x != last_camera_x || camera_y != last_camera_y || bg_rebuild) {
            int dx = camera_x - last_camera_x;
            int dy = camera_y - last_camera_y;

            if (bg_rebuild || abs(dx) >= 160 || abs(dy) >= 100) {
                /* Full redraw: BG + FG composited */
                memset(buffer, SKY_COLOR, 64000u);
                if (tilemap != NULL) {
                    draw_tilemap_layer(buffer, tilemap, 0, camera_x, camera_y);
                    if (tilemap->header.layer_count >= 2) {
                        draw_tilemap_layer(buffer, tilemap, 1, camera_x, camera_y);
                    }
                }
            } else {
                /* Incremental scroll */
                int row;

                /* Erase old sprite BEFORE shifting */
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
                /* Restore BG tiles over erased sprite area */
                if (tilemap != NULL) {
                    draw_tilemap_strip(buffer, tilemap, 0,
                                       last_camera_x, last_camera_y,
                                       old_screen_x, old_screen_y, spr_w, spr_h);
                    /* Also restore FG tiles in old sprite area (for composited buffer) */
                    if (tilemap->header.layer_count >= 2) {
                        draw_tilemap_strip(buffer, tilemap, 1,
                                           last_camera_x, last_camera_y,
                                           old_screen_x, old_screen_y, spr_w, spr_h);
                    }
                }

                if (dx != 0) {
                    if (dx > 0) {
                        for (row = 0; row < 200; row++) {
                            memmove(&buffer[row * 320],
                                    &buffer[row * 320 + dx],
                                    320 - dx);
                            memset(&buffer[row * 320 + 320 - dx], SKY_COLOR, dx);
                        }
                    } else {
                        int adx = -dx;
                        for (row = 0; row < 200; row++) {
                            memmove(&buffer[row * 320 + adx],
                                    &buffer[row * 320],
                                    320 - adx);
                            memset(&buffer[row * 320], SKY_COLOR, adx);
                        }
                    }
                }

                if (dy != 0) {
                    if (dy > 0) {
                        memmove(buffer, &buffer[dy * 320],
                                (unsigned)(200 - dy) * 320);
                        memset(&buffer[(200 - dy) * 320], SKY_COLOR,
                               (unsigned)dy * 320);
                    } else {
                        int ady = -dy;
                        memmove(&buffer[ady * 320], buffer,
                                (unsigned)(200 - ady) * 320);
                        memset(buffer, SKY_COLOR, (unsigned)ady * 320);
                    }
                }

                /* Redraw BG tiles in newly revealed strips */
                if (tilemap != NULL) {
                    if (dx > 0) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           320 - dx, 0, dx, 200);
                    } else if (dx < 0) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           0, 0, -dx, 200);
                    }
                    if (dy > 0) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           0, 200 - dy, 320, dy);
                    } else if (dy < 0) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           0, 0, 320, -dy);
                    }

                    /* Redraw FG tiles in newly revealed strips (incremental FG) */
                    if (tilemap->header.layer_count >= 2) {
                        if (dx > 0) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y,
                                               320 - dx, 0, dx, 200);
                        } else if (dx < 0) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y,
                                               0, 0, -dx, 200);
                        }
                        if (dy > 0) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y,
                                               0, 200 - dy, 320, dy);
                        } else if (dy < 0) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y,
                                               0, 0, 320, -dy);
                        }
                    }
                }

                /* Restore FPS area after shift */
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
                        if (tilemap->header.layer_count >= 2) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y,
                                               280, 0, 40, fps_h);
                        }
                    }
                }
            }

            /* Draw all entities (sprites) */
            draw_entities(buffer, camera_x, camera_y);

            /* FG layer over entities (secret passages) */
            if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
            }

            /* FPS counter */
            draw_fps(buffer, fps_display);

            /* Full screen flip */
            flip_buffer();

            last_camera_x = camera_x;
            last_camera_y = camera_y;
            bg_rebuild = 0;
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
                memcpy(buffer, clean_bg, 64000u);
                clean_bg_valid = 1;

                /* Draw entities + FG overlay for transition frame */
                draw_entities(buffer, camera_x, camera_y);
                if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                    draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
                }
                draw_fps(buffer, fps_display);
                flip_buffer();
            } else {
                /* Normal dirty rect frame */

                /* 1. Erase old sprite by restoring from clean_bg */
                restore_rect(buffer, clean_bg, old_screen_x, old_screen_y, spr_w, spr_h);

                /* 2. Erase old FPS counter area */
                restore_rect(buffer, clean_bg, 288, 4, 32, 10);

                /* 3. Draw all entities */
                draw_entities(buffer, camera_x, camera_y);

                /* 4. Draw FG over entities */
                if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                    draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
                }

                /* 5. FPS counter */
                draw_fps(buffer, fps_display);

                /* 6. Partial flip: sprite dirty rect */
                {
                    int dx1, dy1, dx2, dy2;
                    dx1 = (old_screen_x < screen_x) ? old_screen_x : screen_x;
                    dy1 = (old_screen_y < screen_y) ? old_screen_y : screen_y;
                    dx2 = (old_screen_x > screen_x) ? old_screen_x + spr_w : screen_x + spr_w;
                    dy2 = (old_screen_y > screen_y) ? old_screen_y + spr_h : screen_y + spr_h;
                    flip_buffer_dirty(dx1, dy1, dx2, dy2);
                }

                /* 7. Partial flip: FPS area */
                flip_buffer_dirty(288, 4, 320, 14);
            }
        }

        /* Save sprite screen position for next frame */
        old_screen_x = screen_x;
        old_screen_y = screen_y;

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

        /* Frame limiter */
        while (get_timer_ticks() == frame_tick) {
            /* busy-wait */
        }
    }

    /* Cleanup */
    cleanup_keyboard();
    if (clean_bg != NULL) free(clean_bg);
    free_font(game_font);
    /* Free sprites from entities before releasing */
    if (player_spr != NULL) free_sprite(player_spr);
}

int main(void) {
    set_mode_13h();
    init_buffer();
    demo_with_background();
    release_buffer();
    set_mode_text();
    return 0;
}
