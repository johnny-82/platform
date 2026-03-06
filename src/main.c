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
#include "bullet.h"
#include "popup.h"

/* Physics constants */
#define GRAVITY 2            /* Downward acceleration (px/frame^2) */
#define TERMINAL_VELOCITY 10 /* Max fall speed (px/frame) */
#define JUMP_STRENGTH -11    /* Initial jump velocity (odd = no zero-stall at peak) */
#define LADDER_SPEED 2       /* Climbing speed (px/frame) */

/* Sky color (palette index for empty areas) */
#define SKY_COLOR 0

/* Status bar layout */
#define STATUSBAR_H   16    /* Status bar height */
#define VIEWPORT_H    (SCREEN_HEIGHT - STATUSBAR_H)  /* 184 = game area */
#define STATUSBAR_Y   VIEWPORT_H                     /* Y start of status bar */
#define CAMERA_BIAS   32    /* Camera offset: show more above player */
#define PLAYER_MAX_HP 5     /* Max player health */

/* Tilemap */
Tilemap *tilemap = NULL;

/* Font */
BitmapFont *game_font = NULL;

/* FPS tracking */
int fps_display = 0;

/* HUD message system */
#define HUD_MSG_LEN 40
#define HUD_MSG_DURATION 54  /* ~3 seconds at 18 ticks/sec */
static char hud_msg[HUD_MSG_LEN];
static int hud_msg_timer = 0;

void show_hud_message(const char *text) {
    int i;
    for (i = 0; i < HUD_MSG_LEN - 1 && text[i] != '\0'; i++)
        hud_msg[i] = text[i];
    hud_msg[i] = '\0';
    hud_msg_timer = HUD_MSG_DURATION;
}

void draw_hud_message(unsigned char *buf) {
    int tw, tx;
    if (hud_msg_timer <= 0 || game_font == NULL) return;
    tw = get_text_width(game_font, hud_msg, 0);
    tx = (SCREEN_WIDTH - tw) / 2;
    draw_font_text(buf, game_font, tx + 1, VIEWPORT_H - 15, hud_msg, 0, 0, 0);
    draw_font_text(buf, game_font, tx, VIEWPORT_H - 16, hud_msg, 14, 0, 0);
}

/* Convert integer to string (no sprintf for DOS) */
static void int_to_str(int val, char *out) {
    int i, len;
    char tmp;
    if (val <= 0) { out[0] = '0'; out[1] = '\0'; return; }
    len = 0;
    while (val > 0) { out[len++] = '0' + (val % 10); val /= 10; }
    out[len] = '\0';
    for (i = 0; i < len / 2; i++) {
        tmp = out[i]; out[i] = out[len - 1 - i]; out[len - 1 - i] = tmp;
    }
}

/* Status bar cache: render once, blit every frame */
static unsigned char sb_cache[SCREEN_WIDTH * STATUSBAR_H];
static int sb_prev_hp = -1;
static int sb_prev_ammo = -1;
static int sb_prev_keys = -1;
static int sb_prev_fps = -1;

/* Render status bar content into sb_cache (offset-relative, Y=0..15) */
static void sb_render(int hp, int max_hp, int ammo,
                      int key_count, int fps_val) {
    int x, y, row, col;
    int bar_x, bar_w, bar_fill, bar_h;
    unsigned char bar_color;
    char str[16];

    /* Clear to dark background (palette 1) */
    memset(sb_cache, 1, sizeof(sb_cache));
    /* Top border (palette 8) */
    memset(sb_cache, 8, SCREEN_WIDTH);

    y = 3;  /* relative Y inside the 16px bar */

    /* HP label + bar */
    x = 4;
    draw_font_text(sb_cache, game_font, x + 1, y + 1, "HP", 0, 0, 0);
    draw_font_text(sb_cache, game_font, x, y, "HP", 15, 0, 0);

    bar_x = x + 18;
    bar_w = 50;
    bar_h = 6;
    /* Outline (horizontal) */
    for (col = bar_x - 1; col <= bar_x + bar_w; col++) {
        sb_cache[(y - 1) * SCREEN_WIDTH + col] = 8;
        sb_cache[(y + bar_h) * SCREEN_WIDTH + col] = 8;
    }
    /* Outline (vertical) */
    for (row = y; row < y + bar_h; row++) {
        sb_cache[row * SCREEN_WIDTH + bar_x - 1] = 8;
        sb_cache[row * SCREEN_WIDTH + bar_x + bar_w] = 8;
    }
    /* Fill */
    bar_fill = (max_hp > 0) ? (bar_w * hp) / max_hp : 0;
    if (bar_fill < 0) bar_fill = 0;
    if (bar_fill > bar_w) bar_fill = bar_w;
    if (hp * 100 / max_hp > 60) bar_color = 10;
    else if (hp * 100 / max_hp > 30) bar_color = 14;
    else bar_color = 4;
    for (row = y; row < y + bar_h; row++) {
        if (bar_fill > 0)
            memset(&sb_cache[row * SCREEN_WIDTH + bar_x], bar_color, bar_fill);
    }

    /* AMMO */
    x = 80;
    draw_font_text(sb_cache, game_font, x + 1, y + 1, "AMMO:", 0, 0, 0);
    draw_font_text(sb_cache, game_font, x, y, "AMMO:", 15, 0, 0);
    int_to_str(ammo, str);
    x += get_text_width(game_font, "AMMO:", 0) + 2;
    draw_font_text(sb_cache, game_font, x + 1, y + 1, str, 0, 0, 0);
    draw_font_text(sb_cache, game_font, x, y, str, 14, 0, 0);

    /* KEYS */
    if (key_count > 0) {
        x = 155;
        draw_font_text(sb_cache, game_font, x + 1, y + 1, "KEY:", 0, 0, 0);
        draw_font_text(sb_cache, game_font, x, y, "KEY:", 15, 0, 0);
        int_to_str(key_count, str);
        x += get_text_width(game_font, "KEY:", 0) + 2;
        draw_font_text(sb_cache, game_font, x + 1, y + 1, str, 0, 0, 0);
        draw_font_text(sb_cache, game_font, x, y, str, 14, 0, 0);
    }

    /* FPS */
    int_to_str(fps_val, str);
    {
        int fw = get_text_width(game_font, str, 0);
        int fx = SCREEN_WIDTH - fw - 4;
        draw_font_text(sb_cache, game_font, fx + 1, y + 1, str, 0, 0, 0);
        draw_font_text(sb_cache, game_font, fx, y, str, 10, 0, 0);
    }
}

/* Draw status bar: re-render only when values change, otherwise blit cache */
void draw_status_bar(unsigned char *buf, int hp, int max_hp, int ammo,
                     unsigned char *keys, int fps_val) {
    int k, key_count = 0;
    int row;

    if (game_font == NULL) return;

    /* Count keys */
    for (k = 1; k < 256; k++) {
        if (keys[k] > 0) key_count += keys[k];
    }

    /* Check if anything changed */
    if (hp != sb_prev_hp || ammo != sb_prev_ammo ||
        key_count != sb_prev_keys || fps_val != sb_prev_fps) {
        sb_render(hp, max_hp, ammo, key_count, fps_val);
        sb_prev_hp = hp;
        sb_prev_ammo = ammo;
        sb_prev_keys = key_count;
        sb_prev_fps = fps_val;
    }

    /* Fast blit: copy cached bar into framebuffer */
    for (row = 0; row < STATUSBAR_H; row++) {
        memcpy(&buf[(STATUSBAR_Y + row) * SCREEN_WIDTH],
               &sb_cache[row * SCREEN_WIDTH], SCREEN_WIDTH);
    }
}

/* Sprite save-under buffer for fast sprite erase during scrolling.
   Saves the BG+FG composited area under the sprite before it's drawn,
   so next frame we restore with one memcpy instead of re-rendering tiles. */
static unsigned char sprite_under[64 * 64];
static int sprite_under_valid = 0;

/* Save rectangle from buffer to sprite_under */
void save_sprite_under(unsigned char *buf, int x, int y, int w, int h) {
    int row, by, x1, x2, count, pad_left;

    for (row = 0; row < h; row++) {
        by = y + row;
        if (by < 0 || by >= VIEWPORT_H) {
            memset(&sprite_under[row * w], SKY_COLOR, w);
            continue;
        }
        x1 = x; x2 = x + w; pad_left = 0;
        if (x1 < 0) { pad_left = -x1; x1 = 0; }
        if (x2 > SCREEN_WIDTH) x2 = SCREEN_WIDTH;
        count = x2 - x1;
        if (count <= 0) {
            memset(&sprite_under[row * w], SKY_COLOR, w);
            continue;
        }
        if (pad_left > 0) memset(&sprite_under[row * w], SKY_COLOR, pad_left);
        memcpy(&sprite_under[row * w + pad_left], &buf[by * SCREEN_WIDTH + x1], count);
        if (pad_left + count < w)
            memset(&sprite_under[row * w + pad_left + count], SKY_COLOR,
                   w - pad_left - count);
    }
}

/* Restore sprite_under back to buffer at saved position */
void restore_sprite_under(unsigned char *buf, int x, int y, int w, int h) {
    int row, by, x1, x2, count, pad_left;

    for (row = 0; row < h; row++) {
        by = y + row;
        if (by < 0 || by >= VIEWPORT_H) continue;
        x1 = x; x2 = x + w; pad_left = 0;
        if (x1 < 0) { pad_left = -x1; x1 = 0; }
        if (x2 > SCREEN_WIDTH) x2 = SCREEN_WIDTH;
        count = x2 - x1;
        if (count <= 0) continue;
        memcpy(&buf[by * SCREEN_WIDTH + x1],
               &sprite_under[row * w + pad_left], count);
    }
}

/* Copy rectangle from clean_bg to buffer (for erasing sprite trails) */
void restore_rect(unsigned char *dst, unsigned char *src,
                  int x, int y, int w, int h) {
    int row, x1, x2, by, count;

    for (row = 0; row < h; row++) {
        by = y + row;
        if (by < 0) continue;
        if (by >= VIEWPORT_H) break;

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

/* Check if a point overlaps a LADDER tile on layer 0 */
int point_on_ladder(int world_x, int world_y) {
    unsigned char attr;
    if (tilemap == NULL) return 0;
    attr = get_tile_attribute(tilemap, 0, world_x, world_y);
    return (attr & TILE_LADDER) ? 1 : 0;
}

/* Check if player center overlaps a LADDER tile */
int player_on_ladder(Entity *p) {
    int cx = p->x + p->w / 2;
    int cy = p->y + p->h / 2;
    return point_on_ladder(cx, cy);
}

/* Check if there's a LADDER tile at player's feet */
int ladder_at_feet(Entity *p) {
    int cx = p->x + p->w / 2;
    int foot_y = p->y + p->h;  /* just below feet */
    return point_on_ladder(cx, foot_y);
}

/* Check if there's a LADDER tile above player's head */
int ladder_above_head(Entity *p) {
    int cx = p->x + p->w / 2;
    int head_y = p->y - 1;  /* just above head */
    return point_on_ladder(cx, head_y);
}

/* Update player physics with tilemap-based collisions */
void update_player_physics(Entity *p, int player_speed) {
    int prev_x, prev_y;
    int tile_size;
    int world_w, world_h;
    int narrow_x, narrow_w;
    int center_ty, ladder_top_y;
    int step_y, lead_x, did_step_up;

    if (tilemap == NULL) return;

    tile_size = tilemap->tile_size;
    world_w = tilemap->header.width * tile_size;
    world_h = tilemap->header.height * tile_size;

    prev_x = p->x;
    prev_y = p->y;

    /* Narrow collision column: 1 tile wide around player center */
    narrow_x = p->x + p->w / 2 - tile_size / 2;
    narrow_w = tile_size;

    /* === LADDER STATE === */
    if (p->on_ladder) {
        p->vx = 0;
        p->vy = 0;

        /* Vertical movement */
        if (is_key_pressed(KEY_UP)) {
            p->vy = -LADDER_SPEED;
        }
        if (is_key_pressed(KEY_DOWN)) {
            p->vy = LADDER_SPEED;
        }

        /* Horizontal movement */
        if (is_key_pressed(KEY_LEFT)) {
            p->vx = -player_speed;
            p->facing = 1;
        }
        if (is_key_pressed(KEY_RIGHT)) {
            p->vx = player_speed;
            p->facing = 0;
        }

        /* Exit ladder: jump off */
        if (is_key_pressed(KEY_SPACE)) {
            p->on_ladder = 0;
            p->vy = JUMP_STRENGTH;
            p->on_ground = 0;
            goto world_bounds;
        }

        /* Apply vertical movement */
        p->y += p->vy;

        /* Vertical checks (narrow column) */
        narrow_x = p->x + p->w / 2 - tile_size / 2;
        if (p->vy > 0 && check_tilemap_collision(tilemap, 0, narrow_x, p->y, narrow_w, p->h, TILE_SOLID | TILE_BREAKABLE)) {
            /* Hit floor: land and exit ladder */
            p->y = ((p->y + p->h) / tile_size) * tile_size - p->h;
            p->on_ladder = 0;
            p->vy = 0;
            p->on_ground = 1;
            goto world_bounds;
        }
        if (p->vy < 0 && !player_on_ladder(p)) {
            /* Reached top of ladder: block like a ceiling */
            p->y = prev_y;
            p->vy = 0;
        }
        if (p->vy < 0 && check_tilemap_collision(tilemap, 0, narrow_x, p->y, narrow_w, p->h, TILE_SOLID)) {
            /* Hit actual ceiling: block */
            p->y = prev_y;
            p->vy = 0;
        }

        /* Apply horizontal movement */
        p->x += p->vx;

        /* Horizontal SOLID check (full bbox) */
        if (p->vx != 0 && check_tilemap_collision(tilemap, 0, p->x, p->y, p->w, p->h, TILE_SOLID)) {
            if (p->vx > 0) {
                p->x = ((p->x + p->w) / tile_size) * tile_size - p->w;
            } else {
                p->x = ((p->x / tile_size) + 1) * tile_size;
            }
            p->vx = 0;
        }

        /* Walked off ladder horizontally → exit */
        if (p->vx != 0 && !player_on_ladder(p)) {
            p->on_ladder = 0;
            p->vy = 0;
            /* Check ground under feet */
            if (check_tilemap_collision(tilemap, 0, p->x, p->y + p->h, p->w, 1, TILE_SOLID | TILE_PLATFORM | TILE_BREAKABLE)) {
                p->on_ground = 1;
            }
        }

        goto world_bounds;
    }

    /* === NORMAL (non-ladder) STATE === */

    /* Check for ladder entry: UP on a ladder tile */
    if (is_key_pressed(KEY_UP) && player_on_ladder(p)) {
        p->on_ladder = 1;
        p->vy = 0;
        p->vx = 0;
        p->on_ground = 0;
        goto world_bounds;
    }

    /* Also enter ladder by pressing DOWN when standing on top of a ladder */
    if (is_key_pressed(KEY_DOWN) && p->on_ground && ladder_at_feet(p)) {
        p->on_ladder = 1;
        p->vy = 0;
        p->vx = 0;
        p->on_ground = 0;
        /* Move down a couple pixels to enter the ladder */
        p->y += LADDER_SPEED;
        goto world_bounds;
    }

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
    did_step_up = 0;

    if (p->vx != 0) {
        /* Horizontal collision uses narrow center box (1 tile wide)
           matching actual sprite width, avoids catching adjacent steps */
        narrow_x = p->x + p->w / 2 - tile_size / 2;
        narrow_w = tile_size;

        if (check_tilemap_collision(tilemap, 0, narrow_x, p->y, narrow_w, p->h, TILE_SOLID)) {
            /* Try step-up: on ground, not jumping, body fits, ground exists */
            step_y = p->y - tile_size;
            if (p->on_ground && p->vy >= 0 &&
                step_y >= 0 &&
                !check_tilemap_collision(tilemap, 0, narrow_x, step_y, narrow_w, p->h, TILE_SOLID) &&
                check_tilemap_collision(tilemap, 0, narrow_x, step_y + p->h, narrow_w, 1, TILE_SOLID)) {
                p->y = step_y;
                p->vy = 0;
                did_step_up = 1;
            } else {
                /* Wall: snap back (aligned to narrow box) */
                if (p->vx > 0) {
                    narrow_x = ((narrow_x + narrow_w) / tile_size) * tile_size - narrow_w;
                } else {
                    narrow_x = ((narrow_x / tile_size) + 1) * tile_size;
                }
                p->x = narrow_x - (p->w / 2 - tile_size / 2);
                p->vx = 0;
            }
        }
    }

    /* === Vertical movement + collision === */
    p->y += p->vy;
    p->on_ground = 0;

    /* Foot hitbox: narrow center for normal, full width after step-up */
    {
    int foot_x = did_step_up ? p->x : p->x + p->w / 2 - 4;
    int foot_w = did_step_up ? p->w : 8;

    if (p->vy >= 0) {
        /* Falling or stationary: check SOLID landing.
           Check 1px below feet (not full body) to prevent catching
           wall tiles at body level when walking off ledges. */
        if (check_tilemap_collision(tilemap, 0, foot_x, p->y + p->h, foot_w, 1, TILE_SOLID)) {
            /* Snap to top of solid tile */
            p->y = ((p->y + p->h) / tile_size) * tile_size - p->h;
            p->vy = 0;
            p->on_ground = 1;
        }
        /* Check PLATFORM landing (standard) */
        else if (check_tilemap_collision(tilemap, 0, foot_x, p->y + p->h - 1, foot_w, 1, TILE_PLATFORM)) {
            int bottom_ty = (p->y + p->h - 1) / tile_size;
            int platform_top = bottom_ty * tile_size;
            int prev_bottom = prev_y + p->h;

            if (prev_bottom <= platform_top) {
                p->y = platform_top - p->h;
                p->vy = 0;
                p->on_ground = 1;
            }
        }
        /* Check BREAKABLE landing: only land on TOP tiles of a group
           (no same-group tile directly above) */
        else if (check_tilemap_collision(tilemap, 0, foot_x, p->y + p->h - 1, foot_w, 1, TILE_BREAKABLE)) {
            int bottom_ty = (p->y + p->h - 1) / tile_size;
            int left_tx  = foot_x / tile_size;
            int right_tx = (foot_x + foot_w - 1) / tile_size;
            int platform_top = bottom_ty * tile_size;
            int prev_bottom = prev_y + p->h;
            int can_land = 0;

            if (prev_bottom <= platform_top) {
                int ctx;
                for (ctx = left_tx; ctx <= right_tx; ctx++) {
                    int idx, above_idx;
                    unsigned char gid;
                    if (ctx < 0 || ctx >= tilemap->header.width ||
                        bottom_ty < 0 || bottom_ty >= tilemap->header.height) continue;
                    idx = bottom_ty * tilemap->header.width + ctx;
                    if (!(tilemap->layers[0].attributes[idx] & TILE_BREAKABLE)) continue;
                    gid = tilemap->layers[0].group_ids[idx];
                    /* Standalone tile (no group) → always landable */
                    if (gid == 0) { can_land = 1; break; }
                    /* Grouped: only if no same-group tile directly above */
                    if (bottom_ty > 0) {
                        above_idx = (bottom_ty - 1) * tilemap->header.width + ctx;
                        if (tilemap->layers[0].group_ids[above_idx] == gid) continue;
                    }
                    can_land = 1; break;
                }
            }
            if (can_land) {
                p->y = platform_top - p->h;
                p->vy = 0;
                p->on_ground = 1;
            }
        }
    } else {
        /* Jumping up: check ceiling with narrow center strip (8px)
           to avoid catching adjacent step tiles at foot level */
        if (check_tilemap_collision(tilemap, 0, p->x + p->w / 2 - 4, p->y, 8, p->h, TILE_SOLID)) {
            /* Push down to bottom of ceiling tile */
            p->y = ((p->y / tile_size) + 1) * tile_size;
            p->vy = 0;
        }
        /* Break any BREAKABLE tiles along the player's top edge (head hit) */
        if (check_tilemap_collision(tilemap, 0, p->x, p->y, p->w, p->h, TILE_BREAKABLE)) {
            int head_ty  = p->y / tile_size;
            int left_tx  = p->x / tile_size;
            int right_tx = (p->x + p->w - 1) / tile_size;
            int btx;

            for (btx = left_tx; btx <= right_tx; btx++) {
                if (btx >= 0 && btx < tilemap->header.width &&
                    head_ty >= 0 && head_ty < tilemap->header.height) {
                    int bidx = head_ty * tilemap->header.width + btx;
                    if (tilemap->layers[0].attributes[bidx] & TILE_BREAKABLE) {
                        unsigned char gid = tilemap->layers[0].group_ids[bidx];
                        if (gid > 0 && tilemap->group_hp[gid] > 1) {
                            /* Group hit absorbed: decrement HP, keep cell breakable */
                            tilemap->group_hp[gid]--;
                        } else {
                            if (gid > 0) {
                                tilemap->group_hp[gid] = 0;
                                /* Reveal items hidden inside this breakable group */
                                {
                                    int ri;
                                    for (ri = 0; ri < MAX_ENTITIES; ri++) {
                                        Entity *re = &entities[ri];
                                        if (re->type == ENT_ITEM && re->active &&
                                            (re->flags & ITEM_IN_BREAKABLE) &&
                                            (unsigned char)re->param3 == gid) {
                                            re->flags &= ~ITEM_HIDDEN;
                                        }
                                    }
                                }
                            }
                            break_tile_at(tilemap, 0, btx, head_ty);
                        }
                    }
                }
            }
        }
    }
    } /* end foot hitbox block */

world_bounds:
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

/* Saved passage tiles for reversible switch actions */
static PassageSave passage_saves[MAX_PASSAGES];

static void passage_clear_group(Tilemap *map, unsigned char group_id) {
    int j, n, map_s, layer;
    PassageSave *ps = NULL;
    int pi;
    for (pi = 0; pi < MAX_PASSAGES; pi++) {
        if (passage_saves[pi].group_id == 0 ||
            passage_saves[pi].group_id == group_id) {
            ps = &passage_saves[pi];
            break;
        }
    }
    if (ps == NULL) return;
    map_s = map->header.width * map->header.height;
    n = 0;
    for (j = 0; j < map_s && n < MAX_PASSAGE_TILES; j++) {
        if (map->layers[0].group_ids[j] == group_id) {
            ps->tx[n] = (short)(j % map->header.width);
            ps->ty[n] = (short)(j / map->header.width);
            layer = (map->header.layer_count >= 2 &&
                     map->layers[1].tile_ids[j] != 0) ? 1 : 0;
            ps->layer[n] = (unsigned char)layer;
            ps->tile_ids[n] = map->layers[layer].tile_ids[j];
            ps->attrs[n] = map->layers[0].attributes[j];
            map->layers[layer].tile_ids[j] = 0;
            map->layers[0].attributes[j] = 0;
            n++;
        }
    }
    ps->count = n;
    ps->group_id = group_id;
}

static void passage_restore_group(Tilemap *map, unsigned char group_id) {
    int j;
    PassageSave *ps = NULL;
    int pi;
    for (pi = 0; pi < MAX_PASSAGES; pi++) {
        if (passage_saves[pi].group_id == group_id) {
            ps = &passage_saves[pi];
            break;
        }
    }
    if (ps == NULL) return;
    for (j = 0; j < ps->count; j++) {
        int idx = ps->ty[j] * map->header.width + ps->tx[j];
        int layer = ps->layer[j];
        map->layers[layer].tile_ids[idx] = ps->tile_ids[j];
        map->layers[0].attributes[idx] = ps->attrs[j];
    }
    ps->group_id = 0;
}

static void switch_activate(Entity *sw, int new_state, Tilemap *map) {
    int j;
    unsigned char action = sw->flags & SWACT_MASK;
    unsigned char target = (unsigned char)sw->param1;

    switch (action) {
    case SWACT_DOOR:
        for (j = 0; j < MAX_ENTITIES; j++) {
            Entity *d = &entities[j];
            if (d->type != ENT_DOOR || !d->active) continue;
            if ((unsigned char)d->param1 == target) {
                if (new_state) d->flags |= DOOR_UNLOCKED;
                else d->flags &= ~DOOR_UNLOCKED;
            }
        }
        break;
    case SWACT_ELEVATOR:
        for (j = 0; j < MAX_ENTITIES; j++) {
            Entity *d = &entities[j];
            if (d->type != ENT_ELEVATOR || !d->active) continue;
            if ((unsigned char)d->param1 == target) {
                if (new_state) d->flags &= ~ELEV_FROZEN;
                else d->flags |= ELEV_FROZEN;
            }
        }
        break;
    case SWACT_PASSAGE:
        if (new_state) passage_clear_group(map, target);
        else passage_restore_group(map, target);
        break;
    }
}

/* Main game demo */
void demo_with_background(void) {
    unsigned int frame = 0;
    Entity *player = NULL;
    SpriteSheet *player_spr = NULL;
    unsigned char palette[768];
    unsigned char *clean_bg = NULL;
    unsigned char player_keys[256];
    int old_bul_sx[MAX_BULLETS];
    int old_bul_sy[MAX_BULLETS];
    int old_bul_act[MAX_BULLETS];
    int elev_prev_x[MAX_ENTITIES];
    int elev_prev_y[MAX_ENTITIES];
    int old_ent_sx[MAX_ENTITIES];
    int old_ent_sy[MAX_ENTITIES];
    int old_ent_w[MAX_ENTITIES];
    int old_ent_h[MAX_ENTITIES];
    int old_ent_vis[MAX_ENTITIES];
    int player_speed = 2;
    int last_player_x = 0;
    int last_player_y = 0;
    int camera_x = 0;
    int camera_y = 0;
    int last_camera_x = -1;
    int last_camera_y = -1;
    int old_screen_x = 0;
    int old_screen_y = 0;
    int spr_w = 32;
    int spr_h = 32;
    int bg_rebuild = 1;
    int clean_bg_valid = 0;

    /* Dirty tile queue: tiles changed at runtime that need redraw */
    #define MAX_DIRTY_TILES 16
    struct { int tx, ty; } dirty_tiles[MAX_DIRTY_TILES];
    int dirty_count = 0;
    #define MARK_DIRTY(TX,TY) do { if (dirty_count < MAX_DIRTY_TILES) { \
        dirty_tiles[dirty_count].tx = (TX); \
        dirty_tiles[dirty_count].ty = (TY); dirty_count++; } } while(0)
    unsigned long fps_last_tick = 0;
    unsigned long frame_tick = 0;
    int fps_frame_count = 0;
    int palette_loaded = 0;
    int player_ammo = 30;
    int player_hp = PLAYER_MAX_HP;
    int player_lives = 3;
    int shoot_cooldown = 0;
    int anim_ticked = 0;
    FILE *fp = NULL;
    int i = 0;
    int world_w = 0;
    int world_h = 0;

    /* Try loading custom palette */
    memset(palette, 0, 768);
    memset(old_bul_act, 0, sizeof(old_bul_act));
    memset(old_ent_vis, 0, sizeof(old_ent_vis));
    memset(player_keys, 0, sizeof(player_keys));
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

    /* Auto-configure break_result for BREAKABLE tiles:
       Use FG tile if present, otherwise BG tile.  This avoids
       accidentally configuring sky/background tiles as breakable. */
    if (tilemap != NULL) {
        int j, nlayers;
        int map_size = tilemap->header.width * tilemap->header.height;
        nlayers = tilemap->header.layer_count;
        if (nlayers > 2) nlayers = 2;
        for (j = 0; j < map_size; j++) {
            if (tilemap->layers[0].attributes[j] & TILE_BREAKABLE) {
                unsigned char tid = 0;
                /* Prefer FG tile; fall back to BG */
                if (nlayers >= 2)
                    tid = tilemap->layers[1].tile_ids[j];
                if (tid == 0)
                    tid = tilemap->layers[0].tile_ids[j];
                if (tid != 0 && tilemap->break_result[tid] == 0) {
                    if (tid + BREAK_TILE_OFFSET <= 255)
                        tilemap->break_result[tid] = tid + BREAK_TILE_OFFSET;
                }
            }
        }
        /* Initialize per-cell break group HP from group_ids (v3) */
        init_break_groups(tilemap);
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

    /* Initialize entity and bullet systems */
    init_entities();
    init_bullets();

    /* Spawn entities from map objects (v2) */
    player = NULL;
    if (tilemap != NULL && tilemap->object_count > 0) {
        for (i = 0; i < tilemap->object_count; i++) {
            MapObject *obj = &tilemap->objects[i];
            if (obj->type == ENT_PLAYER && player == NULL) {
                player = spawn_entity(ENT_PLAYER, obj->x, obj->y, player_spr);
                if (player != NULL) {
                    player->subtype = obj->subtype;
                    player->param1 = obj->param1;
                    player->param2 = obj->param2;
                    player->flags = obj->flags;
                }
            }
            /* Spawn doors (no sprite — visuals are tilemap tiles) */
            if (obj->type == ENT_DOOR) {
                Entity *door = spawn_entity(ENT_DOOR, obj->x, obj->y, NULL);
                if (door != NULL) {
                    door->subtype = obj->subtype;
                    door->param1 = obj->param1;  /* Door ID (also teleport pair) */
                    door->param2 = obj->param2;  /* Tile group ID */
                    door->flags = obj->flags;
                    door->state = DOOR_CLOSED;
                }
            }
            /* Spawn items (keys, etc.) */
            if (obj->type == ENT_ITEM) {
                Entity *item = spawn_entity(ENT_ITEM, obj->x, obj->y, NULL);
                if (item != NULL) {
                    item->subtype = obj->subtype;
                    item->param1 = obj->param1;  /* Door ID this key opens */
                    item->param2 = obj->param2;  /* Tile ID for visual (0=sprite) */
                    item->param3 = obj->param3;  /* Wardrobe door_id (0=free) */
                    item->flags = obj->flags;
                    /* Items inside a wardrobe or breakable start hidden */
                    if (item->param3 > 0) {
                        item->flags |= ITEM_HIDDEN;
                    }
                }
            }
            /* Spawn elevators (pixel-based, tiles extracted from tilemap) */
            if (obj->type == ENT_ELEVATOR) {
                Entity *elev = spawn_entity(ENT_ELEVATOR, obj->x, obj->y, NULL);
                if (elev != NULL) {
                    int elev_idx = (int)(elev - entities);
                    int gid = obj->param1;
                    int map_s = tilemap->header.width * tilemap->header.height;
                    int min_tx, min_ty, max_tx, max_ty, n, j;
                    PushableGroup *pg = &push_groups[elev_idx];

                    elev->subtype = obj->subtype;  /* speed in px/frame */
                    elev->param1 = obj->param1;    /* group_id of tiles */
                    elev->param2 = obj->param2;    /* travel distance in tiles */
                    elev->param3 = obj->param3;    /* pause ticks at endpoints */
                    elev->flags = obj->flags;
                    elev->state = ELEV_MOVING_FWD;
                    elev->health = 0;  /* current pixel offset */

                    /* Scan tilemap for group tiles */
                    min_tx = tilemap->header.width;
                    min_ty = tilemap->header.height;
                    max_tx = 0; max_ty = 0;
                    n = 0;
                    for (j = 0; j < map_s && n < MAX_PUSH_TILES; j++) {
                        if (tilemap->layers[0].group_ids[j] == (unsigned char)gid) {
                            int ctx = j % tilemap->header.width;
                            int cty = j / tilemap->header.width;
                            if (tilemap->header.layer_count >= 2 &&
                                tilemap->layers[1].tile_ids[j] != 0)
                                pg->tile_ids[n] = tilemap->layers[1].tile_ids[j];
                            else
                                pg->tile_ids[n] = tilemap->layers[0].tile_ids[j];
                            pg->rel_tx[n] = (signed char)ctx;
                            pg->rel_ty[n] = (signed char)cty;
                            if (ctx < min_tx) min_tx = ctx;
                            if (ctx > max_tx) max_tx = ctx;
                            if (cty < min_ty) min_ty = cty;
                            if (cty > max_ty) max_ty = cty;
                            n++;
                        }
                    }
                    pg->count = n;

                    if (n > 0) {
                        elev->x = min_tx * tilemap->tile_size;
                        elev->y = min_ty * tilemap->tile_size;
                        elev->w = (max_tx - min_tx + 1) * tilemap->tile_size;
                        elev->h = (max_ty - min_ty + 1) * tilemap->tile_size;
                        for (j = 0; j < n; j++) {
                            pg->rel_tx[j] -= (signed char)min_tx;
                            pg->rel_ty[j] -= (signed char)min_ty;
                        }
                    }

                    /* Remove tiles from tilemap (keep BG for background) */
                    for (j = 0; j < map_s; j++) {
                        if (tilemap->layers[0].group_ids[j] == (unsigned char)gid) {
                            if (tilemap->header.layer_count >= 2) {
                                if (tilemap->layers[1].tile_ids[j] != 0)
                                    tilemap->layers[1].tile_ids[j] = 0;
                                else
                                    tilemap->layers[0].tile_ids[j] = 0;
                            } else {
                                tilemap->layers[0].tile_ids[j] = 0;
                            }
                            tilemap->layers[0].attributes[j] = 0;
                            tilemap->layers[0].group_ids[j] = 0;
                        }
                    }
                }
            }
            /* Spawn pushables (group-based, multi-tile) */
            if (obj->type == ENT_PUSHABLE) {
                Entity *push = spawn_entity(ENT_PUSHABLE, obj->x, obj->y, NULL);
                if (push != NULL) {
                    int push_idx = (int)(push - entities);
                    int gid = obj->param1;
                    int map_s = tilemap->header.width * tilemap->header.height;
                    int min_tx, min_ty, max_tx, max_ty, n, j;
                    PushableGroup *pg = &push_groups[push_idx];

                    push->param1 = gid;  /* group_id */
                    push->flags = obj->flags;
                    push->state = PUSH_IDLE;
                    push->on_ground = 0;

                    /* Scan tilemap for group tiles */
                    min_tx = tilemap->header.width;
                    min_ty = tilemap->header.height;
                    max_tx = 0; max_ty = 0;
                    n = 0;
                    for (j = 0; j < map_s && n < MAX_PUSH_TILES; j++) {
                        if (tilemap->layers[0].group_ids[j] == (unsigned char)gid) {
                            int ctx = j % tilemap->header.width;
                            int cty = j / tilemap->header.width;
                            /* Get tile from FG if present, else BG */
                            if (tilemap->header.layer_count >= 2 &&
                                tilemap->layers[1].tile_ids[j] != 0)
                                pg->tile_ids[n] = tilemap->layers[1].tile_ids[j];
                            else
                                pg->tile_ids[n] = tilemap->layers[0].tile_ids[j];
                            pg->rel_tx[n] = (signed char)ctx;
                            pg->rel_ty[n] = (signed char)cty;
                            if (ctx < min_tx) min_tx = ctx;
                            if (ctx > max_tx) max_tx = ctx;
                            if (cty < min_ty) min_ty = cty;
                            if (cty > max_ty) max_ty = cty;
                            n++;
                        }
                    }
                    pg->count = n;

                    /* Convert to relative coords, set entity position */
                    if (n > 0) {
                        push->x = min_tx * tilemap->tile_size;
                        push->y = min_ty * tilemap->tile_size;
                        push->w = (max_tx - min_tx + 1) * tilemap->tile_size;
                        push->h = (max_ty - min_ty + 1) * tilemap->tile_size;
                        for (j = 0; j < n; j++) {
                            pg->rel_tx[j] -= (signed char)min_tx;
                            pg->rel_ty[j] -= (signed char)min_ty;
                        }
                    }

                    /* Check breakable: copy group HP */
                    if (gid > 0 && tilemap->group_hp[(unsigned char)gid] > 0)
                        push->health = tilemap->group_hp[(unsigned char)gid];
                    else
                        push->health = 0;

                    /* Remove group tiles from tilemap (keep BG for background) */
                    for (j = 0; j < map_s; j++) {
                        if (tilemap->layers[0].group_ids[j] == (unsigned char)gid) {
                            if (tilemap->header.layer_count >= 2) {
                                if (tilemap->layers[1].tile_ids[j] != 0)
                                    tilemap->layers[1].tile_ids[j] = 0;
                                else
                                    tilemap->layers[0].tile_ids[j] = 0;
                            } else {
                                tilemap->layers[0].tile_ids[j] = 0;
                            }
                            tilemap->layers[0].attributes[j] = 0;
                            tilemap->layers[0].group_ids[j] = 0;
                        }
                    }
                }
            }
            /* Spawn switches */
            if (obj->type == ENT_SWITCH) {
                Entity *sw = spawn_entity(ENT_SWITCH, obj->x, obj->y, NULL);
                if (sw != NULL) {
                    int stx, sty, sidx;
                    sw->subtype = obj->subtype;  /* 0=pressure, 1=lever */
                    sw->param1 = obj->param1;    /* target id */
                    sw->param2 = obj->param2;    /* tile_id OFF */
                    sw->param3 = obj->param3;    /* tile_id ON */
                    sw->flags = obj->flags;      /* bits 0-2 = action type */
                    sw->state = SWITCH_OFF;
                    sw->w = 16;
                    sw->h = 16;
                    stx = obj->x / tilemap->tile_size;
                    sty = obj->y / tilemap->tile_size;
                    /* Auto-detect OFF tile from tilemap if not specified */
                    if (sw->param2 == 0 && stx >= 0 && sty >= 0 &&
                        stx < tilemap->header.width && sty < tilemap->header.height) {
                        sidx = sty * tilemap->header.width + stx;
                        if (tilemap->header.layer_count >= 2 &&
                            tilemap->layers[1].tile_ids[sidx] > 0)
                            sw->param2 = tilemap->layers[1].tile_ids[sidx];
                        else if (tilemap->layers[0].tile_ids[sidx] > 0)
                            sw->param2 = tilemap->layers[0].tile_ids[sidx];
                    }
                    /* Write OFF tile to tilemap so it's visible */
                    if (stx >= 0 && sty >= 0 &&
                        stx < tilemap->header.width && sty < tilemap->header.height &&
                        sw->param2 > 0) {
                        sidx = sty * tilemap->header.width + stx;
                        if (tilemap->header.layer_count >= 2)
                            tilemap->layers[1].tile_ids[sidx] = (unsigned char)sw->param2;
                        else
                            tilemap->layers[0].tile_ids[sidx] = (unsigned char)sw->param2;
                    }
                }
            }
        }
    }

    /* Fallback: spawn player at default position if no map object */
    if (player == NULL) {
        player = spawn_entity(ENT_PLAYER, 160 - 16, 100 - 16, player_spr);
    }

    if (player != NULL) {
        spr_w = player->w;
        spr_h = player->h;
        player->on_ground = 0;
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
        static int riding_elev = -1;

        if (player == NULL) break;

        frame_tick = get_timer_ticks();

        /* Popup blocks the game */
        if (popup_is_active()) {
            if (popup_update()) {
                /* Popup closed — handle pause menu "Esci" (option 1) */
                if (popup_get_result() == 1) break;
                /* Immediate full redraw to erase popup from buffer */
                memset(buffer, SKY_COLOR, 64000u);
                if (tilemap != NULL) {
                    draw_tilemap_layer(buffer, tilemap, 0, camera_x, camera_y);
                    if (tilemap->header.layer_count >= 2)
                        draw_tilemap_layer(buffer, tilemap, 1, camera_x, camera_y);
                }
                draw_entities(buffer, tilemap, camera_x, camera_y);
                draw_bullets(buffer, camera_x, camera_y);
                if (tilemap != NULL && tilemap->header.layer_count >= 2)
                    draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
                draw_status_bar(buffer, player_hp, PLAYER_MAX_HP, player_ammo,
                                player_keys, fps_display);
                flip_buffer();
                clean_bg_valid = 0;
                while (get_timer_ticks() == frame_tick) {}
                continue;
            }
            popup_draw(buffer, game_font);
            flip_buffer();
            while (get_timer_ticks() == frame_tick) {}
            continue;
        }

        /* ESC: pause menu */
        if (is_key_pressed(KEY_ESC)) {
            static const char *pause_opts[] = {"Continua", "Esci"};
            popup_choice("PAUSA", pause_opts, 2);
        }

        /* Tick HUD message timer */
        if (hud_msg_timer > 0) hud_msg_timer--;

        /* Store old position */
        last_player_x = player->x;
        last_player_y = player->y;

        /* Update tile animation */
        anim_ticked = 0;
        if (tilemap != NULL) {
            update_tilemap_animation(tilemap);
            /* anim_counter resets to 0 the frame the animation advances */
            anim_ticked = (tilemap->anim_counter == 0);
            /* A tile was broken: force full background rebuild */
            if (tilemap->modified) {
                tilemap->modified = 0;
                clean_bg_valid = 0;
                bg_rebuild = 1;
            }
        }

        /* Save elevator positions before update */
        {
            int ei;
            for (ei = 0; ei < MAX_ENTITIES; ei++) {
                elev_prev_x[ei] = entities[ei].x;
                elev_prev_y[ei] = entities[ei].y;
            }
        }

        /* Update elevators (before physics for smooth riding) */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            int speed, max_off, edx, edy;
            if (e->type != ENT_ELEVATOR || !e->active) continue;
            if (e->flags & ELEV_FROZEN) continue;
            speed = (e->subtype > 0) ? e->subtype : 1;
            max_off = e->param2 * tilemap->tile_size;

            switch (e->state) {
            case ELEV_MOVING_FWD:
                edx = 0; edy = 0;
                if (e->flags & ELEV_HORIZONTAL)
                    edx = (e->flags & ELEV_INVERT) ? -speed : speed;
                else
                    edy = (e->flags & ELEV_INVERT) ? -speed : speed;
                e->x += edx;
                e->y += edy;
                e->health += speed;
                if (e->health >= max_off) {
                    e->health = max_off;
                    if (e->param3 > 0) {
                        e->state = ELEV_PAUSE_FWD;
                        e->timer = e->param3;
                    } else {
                        e->state = ELEV_MOVING_BACK;
                    }
                }
                break;
            case ELEV_PAUSE_FWD:
                e->timer--;
                if (e->timer <= 0) e->state = ELEV_MOVING_BACK;
                break;
            case ELEV_MOVING_BACK:
                edx = 0; edy = 0;
                if (e->flags & ELEV_HORIZONTAL)
                    edx = (e->flags & ELEV_INVERT) ? speed : -speed;
                else
                    edy = (e->flags & ELEV_INVERT) ? speed : -speed;
                e->x += edx;
                e->y += edy;
                e->health -= speed;
                if (e->health <= 0) {
                    e->health = 0;
                    if (e->param3 > 0) {
                        e->state = ELEV_PAUSE_BACK;
                        e->timer = e->param3;
                    } else {
                        e->state = ELEV_MOVING_FWD;
                    }
                }
                break;
            case ELEV_PAUSE_BACK:
                e->timer--;
                if (e->timer <= 0) e->state = ELEV_MOVING_FWD;
                break;
            }
        }

        /* Pre-physics: keep player attached to riding elevator.
           Two paths:
           1) riding_elev >= 0: player already on elevator, stay attached
              unless jumped (vy < 0) or lost X overlap.
           2) riding_elev < 0: scan for new elevator under feet, but only
              if no solid tilemap ground beneath (prevents distant hook). */
        if (player != NULL && riding_elev >= 0) {
            /* Fast path: already riding */
            Entity *re = &entities[riding_elev];
            int margin = player->w / 4;
            if (re->type != ENT_ELEVATOR || !re->active || player->vy < 0) {
                riding_elev = -1;
            } else if (player->x + margin < re->x || player->x + player->w - margin >= re->x + re->w) {
                /* 3/4 of body walked off the side */
                riding_elev = -1;
            } else {
                int edx = re->x - elev_prev_x[riding_elev];
                int edy = re->y - elev_prev_y[riding_elev];
                player->x += edx;
                player->y += edy;
                player->vy = 0;
                player->on_ground = 1;
            }
        }
        if (player != NULL && riding_elev < 0 && player->on_ground &&
            !check_tilemap_collision(tilemap, 0, player->x, player->y + player->h,
                                     player->w, 1, TILE_SOLID | TILE_PLATFORM | TILE_BREAKABLE)) {
            for (i = 0; i < MAX_ENTITIES; i++) {
                Entity *e = &entities[i];
                int feet;
                if (e->type != ENT_ELEVATOR || !e->active) continue;
                feet = player->y + player->h;
                if (feet >= elev_prev_y[i] - 1 && feet <= elev_prev_y[i] + 1 &&
                    player->x + player->w > elev_prev_x[i] &&
                    player->x < elev_prev_x[i] + e->w) {
                    int edx = e->x - elev_prev_x[i];
                    int edy = e->y - elev_prev_y[i];
                    player->x += edx;
                    player->y += edy;
                    player->vy = 0;
                    player->on_ground = 1;
                    riding_elev = i;
                    break;
                }
            }
        }

        /* Update physics */
        update_player_physics(player, player_speed);

        /* Post-physics: re-establish on_ground for elevator rider.
           Physics resets on_ground=0 but elevator floor isn't in tilemap,
           so the normal floor check can't detect it.
           Detach if: jumped (vy<0), landed on solid ground, or lost overlap. */
        if (riding_elev >= 0 && player != NULL) {
            if (player->vy < 0 || player->on_ground) {
                /* Jumped off, or physics found solid ground → detach */
                riding_elev = -1;
            } else {
                Entity *re = &entities[riding_elev];
                if (re->type == ENT_ELEVATOR && re->active &&
                    player->x + player->w - player->w / 4 > re->x &&
                    player->x + player->w / 4 < re->x + re->w) {
                    player->y = re->y - player->h;
                    player->vy = 0;
                    player->on_ground = 1;
                } else {
                    riding_elev = -1;
                }
            }
        }

        /* ── Shooting ─────────────────────────────────────────────────── */
        if (shoot_cooldown > 0) shoot_cooldown--;

        if (player_ammo > 0 && shoot_cooldown == 0 &&
            is_key_pressed(KEY_CTRL)) {

            /* Bullet origin: center of player horizontally.
               DOWN held → crouch shot (2/3 height), UP → shoot upward,
               otherwise normal gun height (1/3). */
            int bx = player->x + player->w / 2;
            int by;
            int vx = 0, vy = 0;

            if (is_key_pressed(KEY_DOWN)) {
                by = player->y + (player->h * 2) / 3;
                vx = (player->facing == 0) ? BULLET_SPEED : -BULLET_SPEED;
            } else if (is_key_pressed(KEY_UP)) {
                by = player->y + player->h / 3;
                vy = -BULLET_SPEED_V;
            } else {
                by = player->y + player->h / 3;
                vx = (player->facing == 0) ? BULLET_SPEED : -BULLET_SPEED;
            }

            if (spawn_bullet(bx, by, vx, vy, BULLET_OWNER_PLAYER,
                             BULLET_DAMAGE) != NULL) {
                player_ammo--;
                shoot_cooldown = SHOOT_COOLDOWN;
            }
        }

        /* Update bullet positions and collisions */
        update_bullets(tilemap);

        /* === Item pickup: collect ENT_ITEM on AABB overlap === */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            if (e->type != ENT_ITEM || !e->active) continue;
            if (e->subtype == ITEM_GENERIC) continue;  /* Generic only collected via wardrobe */
            if (e->flags & ITEM_HIDDEN) continue;  /* Inside wardrobe/breakable, not yet revealed */
            if (e->param3 > 0 && !(e->flags & ITEM_IN_BREAKABLE)) continue;  /* Wardrobe items: ALT only */
            /* AABB overlap test */
            if (player->x < e->x + e->w && player->x + player->w > e->x &&
                player->y < e->y + e->h && player->y + player->h > e->y) {
                int tx = e->x / tilemap->tile_size;
                int ty = e->y / tilemap->tile_size;
                int idx = ty * tilemap->header.width + tx;
                /* Apply effect based on subtype */
                if (e->subtype == ITEM_KEY) {
                    player_keys[(unsigned char)e->param1]++;
                    show_hud_message("Chiave raccolta!");
                } else if (e->subtype == ITEM_MEDICINE) {
                    if (player_hp < PLAYER_MAX_HP) {
                        player_hp++;
                        show_hud_message("Salute ripristinata!");
                    } else {
                        continue;  /* Don't collect if already full HP */
                    }
                } else if (e->subtype == ITEM_LIFE) {
                    player_lives++;
                    show_hud_message("Vita extra!");
                } else {
                    continue;  /* Unknown subtype, skip */
                }
                e->active = 0;
                e->type = ENT_NONE;
                /* Clear FG tile at item position (keep BG intact) */
                if (tilemap != NULL && tx >= 0 && ty >= 0 &&
                    tx < tilemap->header.width && ty < tilemap->header.height) {
                    if (tilemap->header.layer_count >= 2)
                        tilemap->layers[1].tile_ids[idx] = 0;
                    MARK_DIRTY(tx, ty);
                }
                clean_bg_valid = 0;
            }
        }

        /* === Door interaction: ALT pressed === */
        if (is_key_pressed(KEY_ALT)) {
            for (i = 0; i < MAX_ENTITIES; i++) {
                Entity *e = &entities[i];
                if (e->type != ENT_DOOR || !e->active) continue;
                /* Proximity check: player AABB expanded by 8px margin */
                if (!(player->x - 8 < e->x + e->w && player->x + player->w + 8 > e->x &&
                      player->y - 8 < e->y + e->h && player->y + player->h + 8 > e->y))
                    continue;

                if (e->state == DOOR_CLOSED) {
                    unsigned char door_id = (unsigned char)e->param1;
                    /* Wardrobes always open without a key */
                    if ((e->flags & DOOR_WARDROBE) ||
                        door_id == 0 || (e->flags & DOOR_UNLOCKED) || player_keys[door_id] > 0) {
                        /* Consume key if locked (not wardrobe, not unlocked) */
                        if (door_id > 0 && !(e->flags & DOOR_WARDROBE) && !(e->flags & DOOR_UNLOCKED))
                            player_keys[door_id]--;
                        e->state = DOOR_OPENING;
                        e->timer = DOOR_ANIM_FRAMES * DOOR_ANIM_SPEED;
                        player->current_frame = PFRAME_INTERACT;
                        player->timer = 8;
                    } else {
                        popup_message("Porta bloccata.", "Ti serve una chiave.", NULL);
                    }
                } else if (e->state == DOOR_OPEN && (e->flags & DOOR_WARDROBE)) {
                    /* Wardrobe is open: collect items inside */
                    int j;
                    unsigned char wid = (unsigned char)e->param1;
                    for (j = 0; j < MAX_ENTITIES; j++) {
                        Entity *item = &entities[j];
                        if (item->type != ENT_ITEM || !item->active) continue;
                        if (item->flags & ITEM_HIDDEN) continue;
                        if ((unsigned char)item->param3 != wid) continue;
                        /* Collect item */
                        if (item->subtype == ITEM_KEY) {
                            player_keys[(unsigned char)item->param1]++;
                            show_hud_message("Chiave raccolta!");
                        } else if (item->subtype == ITEM_MEDICINE) {
                            if (player_hp < PLAYER_MAX_HP)
                                player_hp++;
                            show_hud_message("Salute ripristinata!");
                        } else if (item->subtype == ITEM_LIFE) {
                            player_lives++;
                            show_hud_message("Vita extra!");
                        } else {
                            show_hud_message("Oggetto raccolto!");
                        }
                        item->active = 0;
                        item->type = ENT_NONE;
                        bg_rebuild = 1;
                        clean_bg_valid = 0;
                        break;
                    }
                }
            }

        }

        /* === Door animation update === */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            int door_layer;
            int door_step;
            if (e->type != ENT_DOOR || !e->active) continue;

            door_layer = 1;  /* All doors animate on FG layer */
            door_step = e->subtype > 0 ? e->subtype : 1;

            if (e->state == DOOR_OPENING) {
                e->timer--;
                /* Advance tile every DOOR_ANIM_SPEED ticks */
                if (e->timer >= 0 && (e->timer % DOOR_ANIM_SPEED) == 0) {
                    advance_door_tiles(tilemap, door_layer,
                                       (unsigned char)e->param2, door_step);
                    bg_rebuild = 1;
                    clean_bg_valid = 0;
                }
                if (e->timer <= 0) {
                    e->state = DOOR_OPEN;
                    if (e->flags & DOOR_WARDROBE) {
                        /* Wardrobe: reveal hidden items, stay open */
                        int j;
                        unsigned char wid = (unsigned char)e->param1;
                        for (j = 0; j < MAX_ENTITIES; j++) {
                            if (entities[j].type == ENT_ITEM && entities[j].active &&
                                (unsigned char)entities[j].param3 == wid) {
                                entities[j].flags &= ~ITEM_HIDDEN;
                            }
                        }
                        e->timer = 0; /* Stay open indefinitely */
                        bg_rebuild = 1;
                        clean_bg_valid = 0;
                    } else {
                        /* Normal door: pause then teleport */
                        e->timer = DOOR_OPEN_PAUSE;
                    }
                }
            } else if (e->state == DOOR_OPEN) {
                if (e->flags & DOOR_WARDROBE) {
                    /* Wardrobe stays open — nothing to do */
                } else {
                    e->timer--;
                    if (e->timer <= 0) {
                        /* Pause over: teleport player to matching door */
                        unsigned char door_id = (unsigned char)e->param1;
                        if (door_id > 0 && player != NULL) {
                            int j;
                            for (j = 0; j < MAX_ENTITIES; j++) {
                                Entity *dest = &entities[j];
                                if (dest == e) continue;
                                if (dest->type != ENT_DOOR || !dest->active) continue;
                                if ((unsigned char)dest->param1 == door_id) {
                                    dest->flags |= DOOR_UNLOCKED;
                                    e->flags |= DOOR_UNLOCKED;
                                    player->x = dest->x;
                                    player->y = dest->y;
                                    bg_rebuild = 1;
                                    clean_bg_valid = 0;
                                    break;
                                }
                            }
                        }
                        /* Start closing animation (reverse) */
                        e->state = DOOR_CLOSING;
                        e->timer = DOOR_ANIM_FRAMES * DOOR_ANIM_SPEED;
                    }
                }
            } else if (e->state == DOOR_CLOSING) {
                e->timer--;
                /* Revert tile every DOOR_ANIM_SPEED ticks */
                if (e->timer >= 0 && (e->timer % DOOR_ANIM_SPEED) == 0) {
                    revert_door_tiles(tilemap, door_layer,
                                      (unsigned char)e->param2, door_step);
                    bg_rebuild = 1;
                    clean_bg_valid = 0;
                }
                if (e->timer <= 0) {
                    e->state = DOOR_CLOSED;
                    bg_rebuild = 1;
                    clean_bg_valid = 0;
                }
            }
        }

        /* === Player landing on elevator from above === */
        if (player != NULL && player->vy >= 0 && !player->on_ground) {
            for (i = 0; i < MAX_ENTITIES; i++) {
                Entity *e = &entities[i];
                if (e->type != ENT_ELEVATOR || !e->active) continue;
                if (!(player->x + player->w > e->x && player->x < e->x + e->w))
                    continue;
                if (last_player_y + player->h <= e->y &&
                    player->y + player->h > e->y) {
                    player->y = e->y - player->h;
                    player->vy = 0;
                    player->on_ground = 1;
                    riding_elev = i;
                    break;
                }
            }
        }

        /* === Pushable update (sliding + gravity) === */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            int ts;
            if (e->type != ENT_PUSHABLE || !e->active) continue;
            ts = tilemap->tile_size;

            if (e->state == PUSH_SLIDING) {
                /* Continue smooth slide toward grid position */
                e->x += e->vx;
                e->y += e->vy;
                e->timer -= (e->vx != 0) ? abs(e->vx) : abs(e->vy);
                if (e->timer <= 0) {
                    /* Snap to grid */
                    e->x = ((e->x + ts / 2) / ts) * ts;
                    e->y = ((e->y + ts / 2) / ts) * ts;
                    e->vx = 0;
                    e->vy = 0;
                    e->state = PUSH_IDLE;
                    /* Check ground after slide */
                    if (!check_tilemap_collision(tilemap, 0, e->x, e->y + e->h, e->w, 1,
                                                TILE_SOLID | TILE_PLATFORM))
                        e->on_ground = 0;
                }
            } else {
                /* IDLE: apply gravity */
                if (!e->on_ground) {
                    e->vy += GRAVITY;
                    if (e->vy > TERMINAL_VELOCITY) e->vy = TERMINAL_VELOCITY;
                    e->y += e->vy;
                    if (e->vy >= 0) {
                        if (check_tilemap_collision(tilemap, 0, e->x, e->y + e->h - 1,
                                                    e->w, 1, TILE_SOLID | TILE_PLATFORM)) {
                            e->y = ((e->y + e->h) / ts) * ts - e->h;
                            e->vy = 0;
                            e->on_ground = 1;
                        }
                    }
                }
            }
        }

        /* === Player push/pull interaction (grid-snap sliding) === */
        if (player != NULL) {
            for (i = 0; i < MAX_ENTITIES; i++) {
                Entity *e = &entities[i];
                int player_left, push_dir;
                if (e->type != ENT_PUSHABLE || !e->active) continue;
                /* Check AABB overlap */
                if (!(player->x < e->x + e->w && player->x + player->w > e->x &&
                      player->y < e->y + e->h && player->y + player->h > e->y))
                    continue;

                /* Determine which side player is on */
                player_left = (player->x + player->w / 2 < e->x + e->w / 2);

                /* Try to start push/pull if pushable is idle */
                if (e->state == PUSH_IDLE) {
                    push_dir = 0;
                    /* PUSH: player moving toward pushable */
                    if (player->vx > 0 && player_left) push_dir = 1;
                    else if (player->vx < 0 && !player_left) push_dir = -1;
                    /* PULL: ALT + moving away from pushable */
                    if (push_dir == 0 && (e->flags & PUSH_PULLABLE) &&
                        is_key_pressed(KEY_ALT)) {
                        if (player->vx > 0 && !player_left) push_dir = 1;
                        else if (player->vx < 0 && player_left) push_dir = -1;
                    }
                    if (push_dir != 0) {
                        int target_x = e->x + push_dir * tilemap->tile_size;
                        if (!check_tilemap_collision(tilemap, 0, target_x, e->y,
                                                     e->w, e->h, TILE_SOLID)) {
                            e->state = PUSH_SLIDING;
                            e->vx = push_dir * player_speed;
                            e->vy = 0;
                            e->timer = tilemap->tile_size;
                        }
                    }
                }

                /* Resolve overlap: push player to edge of pushable */
                if (player_left)
                    player->x = e->x - player->w;
                else
                    player->x = e->x + e->w;
                player->vx = 0;
            }
        }

        /* === Player landing on pushable === */
        if (player != NULL && player->vy >= 0 && !player->on_ground) {
            for (i = 0; i < MAX_ENTITIES; i++) {
                Entity *e = &entities[i];
                int push_top, prev_bottom;
                if (e->type != ENT_PUSHABLE || !e->active) continue;
                push_top = e->y;
                prev_bottom = last_player_y + player->h;
                if (prev_bottom <= push_top &&
                    player->y + player->h > push_top &&
                    player->x + player->w > e->x &&
                    player->x < e->x + e->w) {
                    player->y = push_top - player->h;
                    player->vy = 0;
                    player->on_ground = 1;
                    break;
                }
            }
        }

        /* === Player head-hit breakable pushable === */
        if (player != NULL && player->vy < 0) {
            for (i = 0; i < MAX_ENTITIES; i++) {
                Entity *e = &entities[i];
                if (e->type != ENT_PUSHABLE || !e->active) continue;
                if (e->health <= 0) continue;  /* Not breakable */
                /* Check head collision: player top inside pushable, horizontal overlap */
                if (player->y < e->y + e->h && player->y > e->y &&
                    player->x + player->w > e->x && player->x < e->x + e->w) {
                    e->health--;
                    player->vy = 0;
                    if (e->health <= 0) {
                        /* Break: reveal hidden items, deactivate entity */
                        int ri;
                        unsigned char gid = (unsigned char)e->param1;
                        for (ri = 0; ri < MAX_ENTITIES; ri++) {
                            Entity *re = &entities[ri];
                            if (re->type == ENT_ITEM && re->active &&
                                (re->flags & ITEM_IN_BREAKABLE) &&
                                (unsigned char)re->param3 == gid) {
                                re->flags &= ~ITEM_HIDDEN;
                            }
                        }
                        e->active = 0;
                        e->type = ENT_NONE;
                        bg_rebuild = 1;
                        clean_bg_valid = 0;
                    }
                    break;
                }
            }
        }

        /* === Switch update === */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            int tx, ty, idx, was_on, is_on, j;
            if (e->type != ENT_SWITCH || !e->active) continue;

            tx = e->x / tilemap->tile_size;
            ty = e->y / tilemap->tile_size;
            if (tx < 0 || ty < 0 || tx >= tilemap->header.width || ty >= tilemap->header.height)
                continue;
            idx = ty * tilemap->header.width + tx;

            if (e->subtype == SWITCH_PRESSURE) {
                was_on = e->state;
                is_on = 0;
                /* Check player overlap */
                if (player != NULL &&
                    player->x < e->x + e->w && player->x + player->w > e->x &&
                    player->y < e->y + e->h && player->y + player->h > e->y)
                    is_on = 1;
                /* Check pushable overlap */
                if (!is_on) {
                    for (j = 0; j < MAX_ENTITIES; j++) {
                        Entity *p = &entities[j];
                        if (p->type != ENT_PUSHABLE || !p->active) continue;
                        if (p->x < e->x + e->w && p->x + p->w > e->x &&
                            p->y < e->y + e->h && p->y + p->h > e->y) {
                            is_on = 1; break;
                        }
                    }
                }
                if (is_on != was_on) {
                    e->state = is_on ? SWITCH_ON : SWITCH_OFF;
                    /* Swap switch tile in tilemap */
                    if (tilemap->header.layer_count >= 2)
                        tilemap->layers[1].tile_ids[idx] = is_on ? (unsigned char)e->param3 : (unsigned char)e->param2;
                    else
                        tilemap->layers[0].tile_ids[idx] = is_on ? (unsigned char)e->param3 : (unsigned char)e->param2;
                    MARK_DIRTY(tx, ty);
                    switch_activate(e, is_on, tilemap);
                    clean_bg_valid = 0;
                }
            } else if (e->subtype == SWITCH_LEVER) {
                /* Lever toggle handled in ALT input section below */
            }
        }

        /* === Lever interaction (ALT pressed) === */
        if (is_key_pressed(KEY_ALT) && player != NULL) {
            for (i = 0; i < MAX_ENTITIES; i++) {
                Entity *e = &entities[i];
                int tx, ty, idx, j, new_state;
                if (e->type != ENT_SWITCH || !e->active) continue;
                if (e->subtype != SWITCH_LEVER) continue;
                /* Proximity check */
                if (!(player->x - 8 < e->x + e->w && player->x + player->w + 8 > e->x &&
                      player->y - 8 < e->y + e->h && player->y + player->h + 8 > e->y))
                    continue;
                /* Only toggle once per press (use timer as cooldown) */
                if (e->timer > 0) continue;
                e->timer = 10;  /* cooldown ticks */
                e->state ^= 1;
                new_state = e->state;
                tx = e->x / tilemap->tile_size;
                ty = e->y / tilemap->tile_size;
                idx = ty * tilemap->header.width + tx;
                /* Swap switch tile */
                if (tilemap->header.layer_count >= 2)
                    tilemap->layers[1].tile_ids[idx] = new_state ? (unsigned char)e->param3 : (unsigned char)e->param2;
                else
                    tilemap->layers[0].tile_ids[idx] = new_state ? (unsigned char)e->param3 : (unsigned char)e->param2;
                MARK_DIRTY(tx, ty);
                switch_activate(e, new_state, tilemap);
                clean_bg_valid = 0;
                player->current_frame = PFRAME_INTERACT;
                player->timer = 8;
            }
        }
        /* Lever cooldown tick-down */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            if (e->type == ENT_SWITCH && e->subtype == SWITCH_LEVER && e->timer > 0)
                e->timer--;
        }

        /* Door/elevator tiles changed: force background rebuild this frame */
        if (tilemap != NULL && tilemap->modified) {
            tilemap->modified = 0;
            clean_bg_valid = 0;
            bg_rebuild = 1;
        }

        /* Update animation for all entities */
        for (i = 0; i < MAX_ENTITIES; i++) {
            if (entities[i].type != ENT_NONE && entities[i].active) {
                if (entities[i].type == ENT_PLAYER)
                    update_player_animation(&entities[i]);
                else
                    update_entity_animation(&entities[i]);
            }
        }

        /* Camera follows player */
        camera_x = player->x - 160 + player->w / 2;
        camera_y = player->y - VIEWPORT_H / 2 - CAMERA_BIAS + player->h / 2;

        /* Clamp camera to world bounds */
        if (camera_x < 0) camera_x = 0;
        if (camera_x > world_w - 320) camera_x = world_w - 320;
        if (camera_y < 0) camera_y = 0;
        if (camera_y > world_h - VIEWPORT_H) camera_y = world_h - VIEWPORT_H;

        /* Player screen position */
        screen_x = player->x - camera_x;
        screen_y = player->y - camera_y;

        /* === RENDERING === */

        if (camera_x != last_camera_x || camera_y != last_camera_y || bg_rebuild) {
            int dx = camera_x - last_camera_x;
            int dy = camera_y - last_camera_y;

            if ((bg_rebuild && dx == 0 && dy == 0) || abs(dx) >= 160 || abs(dy) >= VIEWPORT_H / 2) {
                /* Full redraw: BG + FG composited */
                sprite_under_valid = 0;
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

                /* Erase old sprite BEFORE shifting: use save-under if valid */
                if (sprite_under_valid) {
                    restore_sprite_under(buffer, old_screen_x, old_screen_y,
                                         spr_w, spr_h);
                } else {
                    /* First frame or mode transition: full tile redraw */
                    int ey, ex1, ex2;
                    for (ey = 0; ey < spr_h; ey++) {
                        int by = old_screen_y + ey;
                        if (by < 0) continue;
                        if (by >= VIEWPORT_H) break;
                        ex1 = (old_screen_x < 0) ? 0 : old_screen_x;
                        ex2 = (old_screen_x + spr_w > 320) ? 320 : old_screen_x + spr_w;
                        if (ex1 < ex2)
                            memset(&buffer[by * 320 + ex1], SKY_COLOR, ex2 - ex1);
                    }
                    if (tilemap != NULL) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           last_camera_x, last_camera_y,
                                           old_screen_x, old_screen_y, spr_w, spr_h);
                        if (tilemap->header.layer_count >= 2) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               last_camera_x, last_camera_y,
                                               old_screen_x, old_screen_y, spr_w, spr_h);
                        }
                    }
                }

                if (dx != 0) {
                    if (dx > 0) {
                        for (row = 0; row < VIEWPORT_H; row++) {
                            memmove(&buffer[row * 320],
                                    &buffer[row * 320 + dx],
                                    320 - dx);
                            memset(&buffer[row * 320 + 320 - dx], SKY_COLOR, dx);
                        }
                    } else {
                        int adx = -dx;
                        for (row = 0; row < VIEWPORT_H; row++) {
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
                                (unsigned)(VIEWPORT_H - dy) * 320);
                        memset(&buffer[(VIEWPORT_H - dy) * 320], SKY_COLOR,
                               (unsigned)dy * 320);
                    } else {
                        int ady = -dy;
                        memmove(&buffer[ady * 320], buffer,
                                (unsigned)(VIEWPORT_H - ady) * 320);
                        memset(buffer, SKY_COLOR, (unsigned)ady * 320);
                    }
                }

                /* Redraw BG tiles in newly revealed strips */
                if (tilemap != NULL) {
                    if (dx > 0) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           320 - dx, 0, dx, VIEWPORT_H);
                    } else if (dx < 0) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           0, 0, -dx, VIEWPORT_H);
                    }
                    if (dy > 0) {
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y,
                                           0, VIEWPORT_H - dy, 320, dy);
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
                                               320 - dx, 0, dx, VIEWPORT_H);
                        } else if (dx < 0) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y,
                                               0, 0, -dx, VIEWPORT_H);
                        }
                        if (dy > 0) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y,
                                               0, VIEWPORT_H - dy, 320, dy);
                        } else if (dy < 0) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y,
                                               0, 0, 320, -dy);
                        }
                    }
                }

                /* Erase old bullet ghosts (shifted by scroll delta).
                   Must clear to SKY_COLOR first because draw_tilemap_strip
                   skips tile_id==0 areas, leaving ghost pixels on empty sky. */
                for (i = 0; i < MAX_BULLETS; i++) {
                    if (old_bul_act[i] && tilemap != NULL) {
                        int gx = old_bul_sx[i] - dx - 3;
                        int gy = old_bul_sy[i] - dy - 3;
                        int gw = 7, gh = 7;
                        int row, cx1, cx2;
                        /* Clear rect to sky */
                        for (row = gy; row < gy + gh; row++) {
                            if (row < 0 || row >= VIEWPORT_H) continue;
                            cx1 = (gx < 0) ? 0 : gx;
                            cx2 = (gx + gw > 320) ? 320 : gx + gw;
                            if (cx1 < cx2)
                                memset(&buffer[row * 320 + cx1], SKY_COLOR, cx2 - cx1);
                        }
                        /* Redraw tiles over cleared area */
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y, gx, gy, gw, gh);
                        if (tilemap->header.layer_count >= 2)
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y, gx, gy, gw, gh);
                    }
                }

                /* Erase old entity ghosts (shifted by scroll delta).
                   Clear old rect to SKY + redraw BG only (skip FG —
                   draw_fg_over_entities handles it at the new position). */
                for (i = 0; i < MAX_ENTITIES; i++) {
                    if (old_ent_vis[i] && tilemap != NULL) {
                        int gx = old_ent_sx[i] - dx;
                        int gy = old_ent_sy[i] - dy;
                        int gw = old_ent_w[i];
                        int gh = old_ent_h[i];
                        int nsx = entities[i].x - camera_x;
                        int nsy = entities[i].y - camera_y;
                        int row, cx1, cx2;
                        /* Skip if entity didn't move (no ghost),
                           unless it was removed or is an animated item */
                        if (nsx == gx && nsy == gy) {
                            if (entities[i].type == ENT_NONE) {
                                /* Entity removed: must erase ghost */
                            } else if (anim_ticked && entities[i].type == ENT_ITEM &&
                                       (entities[i].flags & ITEM_ANIMATED)) {
                                /* Animated item: must redraw */
                            } else {
                                continue;
                            }
                        }
                        for (row = gy; row < gy + gh; row++) {
                            if (row < 0 || row >= VIEWPORT_H) continue;
                            cx1 = (gx < 0) ? 0 : gx;
                            cx2 = (gx + gw > 320) ? 320 : gx + gw;
                            if (cx1 < cx2)
                                memset(&buffer[row * 320 + cx1], SKY_COLOR, cx2 - cx1);
                        }
                        draw_tilemap_strip(buffer, tilemap, 0,
                                           camera_x, camera_y, gx, gy, gw, gh);
                        /* Redraw FG strip if entity was removed (collected item etc.) */
                        if (entities[i].type == ENT_NONE && tilemap->header.layer_count >= 2) {
                            draw_tilemap_strip(buffer, tilemap, 1,
                                               camera_x, camera_y, gx, gy, gw, gh);
                        }
                    }
                }

                /* Redraw dirty tiles (switch toggled, item collected, etc.) */
                if (dirty_count > 0 && tilemap != NULL) {
                    int ts = tilemap->tile_size;
                    for (i = 0; i < dirty_count; i++) {
                        int sx = dirty_tiles[i].tx * ts - camera_x;
                        int sy = dirty_tiles[i].ty * ts - camera_y;
                        if (sx + ts > 0 && sx < 320 && sy + ts > 0 && sy < VIEWPORT_H) {
                            draw_tilemap_strip(buffer, tilemap, 0,
                                               camera_x, camera_y, sx, sy, ts, ts);
                            if (tilemap->header.layer_count >= 2)
                                draw_tilemap_strip(buffer, tilemap, 1,
                                                   camera_x, camera_y, sx, sy, ts, ts);
                        }
                    }
                }

                /* Redraw only animated tiles after incremental scroll */
                if (anim_ticked && tilemap != NULL) {
                    draw_animated_tiles_only(buffer, tilemap, 0,
                                             camera_x, camera_y);
                    if (tilemap->header.layer_count >= 2) {
                        draw_animated_tiles_only(buffer, tilemap, 1,
                                                 camera_x, camera_y);
                    }
                }
            }

            /* Save BG+FG under sprite position for next frame's fast erase */
            save_sprite_under(buffer, screen_x, screen_y, spr_w, spr_h);
            sprite_under_valid = 1;

            /* Draw all entities (sprites) */
            draw_entities(buffer, tilemap, camera_x, camera_y);

            /* Draw bullets (over sprites, under FG layer) */
            draw_bullets(buffer, camera_x, camera_y);

            /* FG layer over entities (secret passages) */
            if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
            }

            /* Status bar */
            draw_status_bar(buffer, player_hp, PLAYER_MAX_HP, player_ammo,
                            player_keys, fps_display);

            /* Full screen flip */
            flip_buffer();

            last_camera_x = camera_x;
            last_camera_y = camera_y;
            bg_rebuild = 0;
            clean_bg_valid = 0;
            memset(old_ent_vis, 0, sizeof(old_ent_vis));

        } else {
            /* Camera static: dirty rect optimization */
            sprite_under_valid = 0;  /* Invalidate on mode transition */

            /* When animation ticks, update only animated tiles in clean_bg */
            if (anim_ticked && clean_bg_valid && tilemap != NULL) {
                draw_animated_tiles_only(clean_bg, tilemap, 0,
                                         camera_x, camera_y);
                if (tilemap->header.layer_count >= 2) {
                    draw_animated_tiles_only(clean_bg, tilemap, 1,
                                             camera_x, camera_y);
                }
            }

            /* Rebuild clean_bg when transitioning from scrolling to static */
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
                memset(old_ent_vis, 0, sizeof(old_ent_vis));

                /* Draw entities + bullets + FG overlay for transition frame */
                draw_entities(buffer, tilemap, camera_x, camera_y);
                draw_bullets(buffer, camera_x, camera_y);
                if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                    draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
                }
                draw_status_bar(buffer, player_hp, PLAYER_MAX_HP, player_ammo,
                                player_keys, fps_display);
                flip_buffer();
            } else {
                /* Normal dirty rect frame */

                /* 1. Erase old sprite by restoring from clean_bg */
                restore_rect(buffer, clean_bg, old_screen_x, old_screen_y, spr_w, spr_h);

                /* 2a. Erase old bullet positions from clean_bg */
                for (i = 0; i < MAX_BULLETS; i++) {
                    if (old_bul_act[i]) {
                        restore_rect(buffer, clean_bg,
                                     old_bul_sx[i] - 2, old_bul_sy[i] - 2, 5, 5);
                    }
                }

                /* 2b. Erase old entity positions from clean_bg */
                for (i = 0; i < MAX_ENTITIES; i++) {
                    if (old_ent_vis[i]) {
                        restore_rect(buffer, clean_bg, old_ent_sx[i], old_ent_sy[i],
                                     old_ent_w[i], old_ent_h[i]);
                    }
                }

                /* 2c. Redraw dirty tiles in both clean_bg and buffer */
                if (dirty_count > 0 && tilemap != NULL) {
                    int ts = tilemap->tile_size;
                    for (i = 0; i < dirty_count; i++) {
                        int sx = dirty_tiles[i].tx * ts - camera_x;
                        int sy = dirty_tiles[i].ty * ts - camera_y;
                        if (sx + ts > 0 && sx < 320 && sy + ts > 0 && sy < VIEWPORT_H) {
                            draw_tilemap_strip(clean_bg, tilemap, 0,
                                               camera_x, camera_y, sx, sy, ts, ts);
                            if (tilemap->header.layer_count >= 2)
                                draw_tilemap_strip(clean_bg, tilemap, 1,
                                                   camera_x, camera_y, sx, sy, ts, ts);
                            draw_tilemap_strip(buffer, tilemap, 0,
                                               camera_x, camera_y, sx, sy, ts, ts);
                            if (tilemap->header.layer_count >= 2)
                                draw_tilemap_strip(buffer, tilemap, 1,
                                                   camera_x, camera_y, sx, sy, ts, ts);
                        }
                    }
                }

                /* 2d. Animated tile refresh: update buffer from clean_bg
                   (which was already patched above on anim_ticked) */
                if (anim_ticked && tilemap != NULL) {
                    draw_animated_tiles_only(buffer, tilemap, 0,
                                             camera_x, camera_y);
                    if (tilemap->header.layer_count >= 2) {
                        draw_animated_tiles_only(buffer, tilemap, 1,
                                                 camera_x, camera_y);
                    }
                }

                /* 3. Draw all entities */
                draw_entities(buffer, tilemap, camera_x, camera_y);

                /* Draw bullets */
                draw_bullets(buffer, camera_x, camera_y);

                /* 4. Draw FG over entities */
                if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                    draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
                }

                /* 5. Status bar */
                draw_status_bar(buffer, player_hp, PLAYER_MAX_HP, player_ammo,
                                player_keys, fps_display);

                if (anim_ticked) {
                    /* Animation frame changed: full flip to show all updated tiles */
                    flip_buffer();
                } else {
                    /* 6. Partial flip: sprite dirty rect */
                    {
                        int dx1, dy1, dx2, dy2;
                        dx1 = (old_screen_x < screen_x) ? old_screen_x : screen_x;
                        dy1 = (old_screen_y < screen_y) ? old_screen_y : screen_y;
                        dx2 = (old_screen_x > screen_x) ? old_screen_x + spr_w : screen_x + spr_w;
                        dy2 = (old_screen_y > screen_y) ? old_screen_y + spr_h : screen_y + spr_h;
                        flip_buffer_dirty(dx1, dy1, dx2, dy2);
                    }

                    /* 7. Partial flip: status bar */
                    flip_buffer_dirty(0, STATUSBAR_Y, SCREEN_WIDTH, SCREEN_HEIGHT);

                    /* 8. Partial flip: bullet dirty rects */
                    for (i = 0; i < MAX_BULLETS; i++) {
                        if (old_bul_act[i]) {
                            flip_buffer_dirty(old_bul_sx[i] - 3, old_bul_sy[i] - 3,
                                              old_bul_sx[i] + 4, old_bul_sy[i] + 4);
                        }
                        if (bullets[i].active) {
                            flip_buffer_dirty(bullets[i].x - camera_x - 3,
                                              bullets[i].y - camera_y - 3,
                                              bullets[i].x - camera_x + 4,
                                              bullets[i].y - camera_y + 4);
                        }
                    }

                    /* 9. Partial flip: entity dirty rects (single union) */
                    {
                        int ux1 = 320, uy1 = VIEWPORT_H, ux2 = 0, uy2 = 0;
                        for (i = 0; i < MAX_ENTITIES; i++) {
                            if (old_ent_vis[i]) {
                                if (old_ent_sx[i] < ux1) ux1 = old_ent_sx[i];
                                if (old_ent_sy[i] < uy1) uy1 = old_ent_sy[i];
                                if (old_ent_sx[i] + old_ent_w[i] > ux2) ux2 = old_ent_sx[i] + old_ent_w[i];
                                if (old_ent_sy[i] + old_ent_h[i] > uy2) uy2 = old_ent_sy[i] + old_ent_h[i];
                            }
                            if (entities[i].type != ENT_NONE && entities[i].active &&
                                entities[i].type != ENT_DOOR && entities[i].type != ENT_SWITCH &&
                                !(entities[i].type == ENT_ITEM && (entities[i].flags & ITEM_HIDDEN)) &&
                                &entities[i] != player) {
                                int nsx = entities[i].x - camera_x;
                                int nsy = entities[i].y - camera_y;
                                if (nsx < ux1) ux1 = nsx;
                                if (nsy < uy1) uy1 = nsy;
                                if (nsx + entities[i].w > ux2) ux2 = nsx + entities[i].w;
                                if (nsy + entities[i].h > uy2) uy2 = nsy + entities[i].h;
                            }
                        }
                        if (ux2 > ux1 && uy2 > uy1)
                            flip_buffer_dirty(ux1, uy1, ux2, uy2);
                    }
                }
            }
        }

        /* Clear dirty tile queue */
        dirty_count = 0;

        /* Save sprite screen position for next frame */
        old_screen_x = screen_x;
        old_screen_y = screen_y;

        /* Save entity screen positions for next frame's dirty rect erase */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            if (e->type != ENT_NONE && e->active &&
                e->type != ENT_DOOR && e->type != ENT_SWITCH &&
                !(e->type == ENT_ITEM && (e->flags & ITEM_HIDDEN)) &&
                e != player) {
                old_ent_vis[i] = 1;
                old_ent_sx[i] = e->x - camera_x;
                old_ent_sy[i] = e->y - camera_y;
                old_ent_w[i] = e->w;
                old_ent_h[i] = e->h;
            } else {
                old_ent_vis[i] = 0;
            }
        }

        /* Save bullet screen positions for next frame's ghost erasure */
        for (i = 0; i < MAX_BULLETS; i++) {
            old_bul_act[i] = bullets[i].active;
            old_bul_sx[i] = bullets[i].x - camera_x;
            old_bul_sy[i] = bullets[i].y - camera_y;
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
