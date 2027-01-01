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
#include "profiler.h"
#include "vx.h"
#include "timer.h"

/* Physics constants */
#define GRAVITY 2            /* Downward acceleration (px/frame^2) */
#define TERMINAL_VELOCITY 10 /* Max fall speed (px/frame) */
#define RUN_SPEED 4          /* Con Shift: il doppio della camminata, 2 px esatti a fotogramma */
#define JUMP_STRENGTH -11    /* Initial jump velocity (odd = no zero-stall at peak) */
#define LADDER_SPEED 2       /* Climbing speed (px/frame) */

/* Sky color (palette index for empty areas) */
#define SKY_COLOR 0

/* Status bar layout */
#define STATUSBAR_H   16    /* Status bar height */
#define VIEWPORT_H    (SCREEN_HEIGHT - STATUSBAR_H)  /* 184 = game area */
#define STATUSBAR_Y   VIEWPORT_H                     /* Y start of status bar */
/* Camera in verticale (vedi camera_step): righe contate dall'alto dello schermo */
#define CAM_FEET      156   /* qui tornano i piedi quando si è a terra */
#define CAM_FEET_MAX  164   /* in aria i piedi non scendono più in basso di così */
#define CAM_FEET_FALL 120   /* in una caduta lunga salgono fin qui: si vede dove si atterra */
#define CAM_FALL_STEP 4     /* ... di tanti pixel per passo */
#define CAM_HEAD_MIN  24    /* ... e la testa non sale più in alto di così */
#define CAM_EASE_MAX  6     /* pixel per passo, al massimo, nel riallinearsi */
#define PLAYER_MAX_HP 5     /* Max player health */
#define INVULN_TICKS  27    /* Invulnerabilità dopo un colpo: ~1,5 s */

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
#define HUD_CACHE_H 14
static unsigned char hud_cache[SCREEN_WIDTH * HUD_CACHE_H];
static int hud_cache_w = 0;     /* 0 = da ridisegnare */

void show_hud_message(const char *text) {
    int i;
    for (i = 0; i < HUD_MSG_LEN - 1 && text[i] != '\0'; i++)
        hud_msg[i] = text[i];
    hud_msg[i] = '\0';
    hud_msg_timer = HUD_MSG_DURATION;
    hud_cache_w = 0;
}

/* Messaggio in sovrimpressione sulla pagina video (Mode X) */
static void vx_hud_message(void) {
    int h;
    if (hud_msg_timer <= 0 || game_font == NULL) return;
    h = game_font->glyph_height + 1;
    if (h > HUD_CACHE_H) h = HUD_CACHE_H;
    if (hud_cache_w == 0) {
        memset(hud_cache, SPR_TRANSPARENT, sizeof(hud_cache));
        draw_font_text(hud_cache, game_font, 1, 1, hud_msg, 0, 0, 0);
        draw_font_text(hud_cache, game_font, 0, 0, hud_msg, 14, 0, 0);
        hud_cache_w = get_text_width(game_font, hud_msg, 0) + 1;
        if (hud_cache_w > SCREEN_WIDTH) hud_cache_w = SCREEN_WIDTH;
    }
    vx_overlay(hud_cache, (SCREEN_WIDTH - hud_cache_w) / 2, VIEWPORT_H - 16,
               hud_cache_w, h, SPR_TRANSPARENT);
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

/* La barra è divisa in campi indipendenti: ridisegnarla tutta costa
   ~35 ms su un 286 e fa scattare il gioco, quindi si aggiorna solo il
   campo che cambia. Posizioni e larghezze multiple di 4 (Mode X). */
#define SB_HP    0x01
#define SB_AMMO  0x02
#define SB_KEYS  0x04
#define SB_FPS   0x08
#define SB_FIELDS 4
static const int sb_field_x[SB_FIELDS] = {  0, 80, 152, 280 };
static const int sb_field_w[SB_FIELDS] = { 80, 72, 128,  40 };

/* Sfondo di un campo: bordo in alto (8) e fondo scuro (1) */
static void sb_clear(int x, int w) {
    int row;
    memset(&sb_cache[x], 8, w);
    for (row = 1; row < STATUSBAR_H; row++)
        memset(&sb_cache[row * SCREEN_WIDTH + x], 1, w);
}

/* Render status bar content into sb_cache (offset-relative, Y=0..15) */
static void sb_render(int what, int hp, int max_hp, int ammo,
                      int key_count, int fps_val) {
    int x, y, row, col;
    int bar_x, bar_w, bar_fill, bar_h;
    unsigned char bar_color;
    char str[16];

    for (x = 0; x < SB_FIELDS; x++) {
        if (what & (1 << x)) sb_clear(sb_field_x[x], sb_field_w[x]);
    }

    y = 3;  /* relative Y inside the 16px bar */

    /* HP label + bar */
    if (what & SB_HP) {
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
    }

    /* AMMO */
    if (what & SB_AMMO) {
        x = 80;
        draw_font_text(sb_cache, game_font, x + 1, y + 1, "AMMO:", 0, 0, 0);
        draw_font_text(sb_cache, game_font, x, y, "AMMO:", 15, 0, 0);
        int_to_str(ammo, str);
        x += get_text_width(game_font, "AMMO:", 0) + 2;
        draw_font_text(sb_cache, game_font, x + 1, y + 1, str, 0, 0, 0);
        draw_font_text(sb_cache, game_font, x, y, str, 14, 0, 0);
    }

    /* KEYS */
    if ((what & SB_KEYS) && key_count > 0) {
        x = 155;
        draw_font_text(sb_cache, game_font, x + 1, y + 1, "KEY:", 0, 0, 0);
        draw_font_text(sb_cache, game_font, x, y, "KEY:", 15, 0, 0);
        int_to_str(key_count, str);
        x += get_text_width(game_font, "KEY:", 0) + 2;
        draw_font_text(sb_cache, game_font, x + 1, y + 1, str, 0, 0, 0);
        draw_font_text(sb_cache, game_font, x, y, str, 14, 0, 0);
    }

    /* FPS */
    if (what & SB_FPS) {
        int fw, fx;
        int_to_str(fps_val, str);
        fw = get_text_width(game_font, str, 0);
        fx = SCREEN_WIDTH - fw - 4;
        draw_font_text(sb_cache, game_font, fx + 1, y + 1, str, 0, 0, 0);
        draw_font_text(sb_cache, game_font, fx, y, str, 10, 0, 0);
    }
}

/* Draw status bar: re-render only when values change, otherwise blit cache */
void draw_status_bar(int hp, int max_hp, int ammo,
                     unsigned char *keys, int fps_val) {
    int k, key_count = 0, what = 0;

    if (game_font == NULL) return;

    /* Count keys */
    for (k = 1; k < 256; k++) {
        if (keys[k] > 0) key_count += keys[k];
    }

    /* Check which fields changed (all of them the first time) */
    if (hp != sb_prev_hp)          what |= SB_HP;
    if (ammo != sb_prev_ammo)      what |= SB_AMMO;
    if (key_count != sb_prev_keys) what |= SB_KEYS;
    if (fps_val != sb_prev_fps)    what |= SB_FPS;
    if (what) {
        sb_render(what, hp, max_hp, ammo, key_count, fps_val);
        sb_prev_hp = hp;
        sb_prev_ammo = ammo;
        sb_prev_keys = key_count;
        sb_prev_fps = fps_val;
        /* La barra sta in una zona fissa della memoria video, mostrata
           con lo schermo diviso: si riscrive solo quando cambia. */
        for (k = 0; k < SB_FIELDS; k++) {
            if (what & (1 << k))
                vx_statusbar_part(sb_cache, sb_field_x[k], sb_field_w[k]);
        }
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

/* Ascensore su cui si trova il giocatore, -1 = nessuno */
static int riding_elev = -1;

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
        p->running = 0;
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

    /* Corsa con Shift: si decide a terra, in aria resta lo slancio del salto */
    if (p->on_ground)
        p->running = is_key_pressed(KEY_LSHIFT) || is_key_pressed(KEY_RSHIFT);
    if (p->running) player_speed = RUN_SPEED;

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
    /* Piattaforme: si guarda il pixel sotto i piedi, altrimenti chi è fermo
       risulta a terra solo un passo sì e uno no. Non in ascensore: passando
       accanto a una piattaforma se ne scenderebbe. */
    int foot_y = p->y + p->h - (riding_elev >= 0 ? 1 : 0);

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
        else if (check_tilemap_collision(tilemap, 0, foot_x, foot_y, foot_w, 1, TILE_PLATFORM)) {
            int bottom_ty = foot_y / tile_size;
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
        else if (check_tilemap_collision(tilemap, 0, foot_x, foot_y, foot_w, 1, TILE_BREAKABLE)) {
            int bottom_ty = foot_y / tile_size;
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

/* Ascensore che regge la cassa in questo passo, -1 = nessuno.
   ex, ey = posizioni degli ascensori prima del loro movimento;
   fall = discesa della cassa nel passo (0 = appoggiata). */
static int crate_elevator(Entity *c, const int *ex, const int *ey, int fall) {
    int i, bottom = c->y + c->h;

    for (i = 0; i < MAX_ENTITIES; i++) {
        Entity *el = &entities[i];
        if (el->type != ENT_ELEVATOR || !el->active) continue;
        if (c->x + c->w <= ex[i] || c->x >= ex[i] + el->w) continue;
        /* già appoggiata, oppure i due si incontrano in questo passo */
        if (bottom == ey[i] || (bottom < ey[i] && bottom + fall >= el->y))
            return i;
    }
    return -1;
}

/* Sposta la cassa con l'ascensore, insieme a chi ci sta sopra in piedi.
   Restituisce 0 se non può seguirlo (soffitto, o pavimento sotto). */
static int crate_ride(Entity *c, Entity *el, int dx, Entity *player,
                      int *last_player_y) {
    int ny = el->y - c->h, dy = ny - c->y, nx = c->x + dx;

    if (dy > 0 && check_tilemap_collision(tilemap, 0, c->x, c->y + c->h, c->w, 1,
                                          TILE_SOLID | TILE_PLATFORM))
        return 0;
    if (check_tilemap_collision(tilemap, 0, nx, c->y, c->w, c->h, TILE_SOLID))
        nx = c->x;
    dx = nx - c->x;
    if (dy < 0 && check_tilemap_collision(tilemap, 0, nx, ny, c->w, c->h, TILE_SOLID))
        return 0;
    if (player != NULL && player->vy >= 0 && !player->on_ladder &&
        *last_player_y + player->h == c->y &&
        player->x + player->w > c->x && player->x < c->x + c->w &&
        !check_tilemap_collision(tilemap, 0, player->x + dx + player->w / 2 - 4,
                                 c->y + dy - player->h, 8, player->h, TILE_SOLID)) {
        player->x += dx;
        player->y = c->y + dy - player->h;
        player->vy = 0;
        *last_player_y = player->y;     /* l'atterraggio sulla cassa fa il resto */
    }
    c->x = nx;
    c->y = ny;
    return 1;
}

/* ── Disegno ─────────────────────────────────────────────────────────
   La logica gira a 18,2 Hz come prima; i fotogrammi si disegnano più
   spesso, interpolando le posizioni fra il tick precedente e l'attuale
   (alpha = 0..256). */
#define NO_PREV (-32768)
static int prev_ex[MAX_ENTITIES], prev_ey[MAX_ENTITIES];
static int prev_bx[MAX_BULLETS], prev_by[MAX_BULLETS];
static int bench_mode = 0;      /* "game -t": misure automatiche */
static int bench_on = 0;        /* camera guidata dalla prova */
static int bench_cx, bench_cy;
static int player_invuln = 0;   /* tick rimasti; il giocatore lampeggia */

/* Casse e ascensori composti in un'immagine sola: un disegno al posto di
   uno per tile. NULL = memoria finita o gruppo troppo grande, si disegna
   un tile alla volta. */
static unsigned char *group_img[MAX_ENTITIES];
static unsigned char group_solid[MAX_ENTITIES];     /* 1 = senza trasparenze */

static void build_group_images(void) {
    int i, k, x, y;

    for (i = 0; i < MAX_ENTITIES; i++) {
        Entity *e = &entities[i];
        PushableGroup *pg = &push_groups[i];
        unsigned char *img, *planes;
        unsigned size, n;

        group_img[i] = NULL;
        group_solid[i] = 0;
        if (e->type != ENT_PUSHABLE && e->type != ENT_ELEVATOR) continue;
        if (pg->count == 0 || (long)e->w * e->h > 8192L) continue;
        size = (unsigned)e->w * (unsigned)e->h;
        img = (unsigned char *)malloc(size);
        if (img == NULL) continue;
        memset(img, 0, size);
        for (k = 0; k < pg->count; k++) {
            const unsigned char far *t = tilemap_tile_ptr(pg->tile_ids[k]);
            unsigned char *d = img + (unsigned)pg->rel_ty[k] * 16 * e->w + pg->rel_tx[k] * 16;
            if (pg->tile_ids[k] == 0) continue;
            for (y = 0; y < 16; y++)
                for (x = 0; x < 16; x++)
                    d[y * e->w + x] = t[y * 256 + x];
        }
        group_img[i] = img;
        for (n = 0; n < size && img[n] != 0; n++) ;
        if (n < size) continue;                     /* ha parti trasparenti */
        planes = (unsigned char *)malloc(size);
        if (planes == NULL) continue;
        vx_solid_make(planes, img, e->w, e->h);
        free(img);
        group_img[i] = planes;
        group_solid[i] = 1;
    }
}

static int lerp(int a, int b, int alpha) {
    int d = b - a;
    if (a == NO_PREV || d > 48 || d < -48) return b;    /* comparsa o teletrasporto */
    return a + ((d * alpha) >> 8);
}

/* Camera in verticale, come in BioMenace: in aria resta ferma finché il
   giocatore non si avvicina a un bordo, a terra si riallinea con calma.
   Un salto normale così non muove lo schermo, e ogni riga che non scorre
   è lavoro in meno per la scheda video. */
static int camera_y, prev_camera_y;
static int camera_valid = 0;            /* 0 = al prossimo passo va dritta al posto */

/* Da chiamare alla fine di ogni passo di logica */
static void camera_step(Entity *p, int world_h) {
    static int last_x, last_y, was_carried, falling;
    int feet = p->y + p->h;
    int carried = p->on_ladder || riding_elev >= 0;
    int d;

    if (!camera_valid || abs(p->x - last_x) > 48 || abs(p->y - last_y) > 48) {
        camera_y = feet - CAM_FEET;             /* inizio o teletrasporto */
        camera_valid = 1;
        falling = 0;
    } else {
        /* su scale e ascensori si muove insieme al giocatore */
        if (carried && was_carried) camera_y += p->y - last_y;
        if (carried || p->on_ground) {
            d = feet - CAM_FEET - camera_y;
            if (d > CAM_EASE_MAX * 4) d = CAM_EASE_MAX;
            else if (d < -CAM_EASE_MAX * 4) d = -CAM_EASE_MAX;
            else if (d > 0) d = (d + 3) / 4;
            else d = -((3 - d) / 4);
            camera_y += d;
        }
        /* caduta più lunga di un salto: la camera passa avanti */
        if (carried || p->on_ground || p->vy <= 0) {
            falling = 0;
        } else if (falling) {
            d = feet - CAM_FEET_FALL - camera_y;    /* quanto manca */
            if (d > p->y - last_y + CAM_FALL_STEP) d = p->y - last_y + CAM_FALL_STEP;
            if (d > 0) camera_y += d;
        }
        if (camera_y < feet - CAM_FEET_MAX) {
            camera_y = feet - CAM_FEET_MAX;
            if (!p->on_ground && !carried && p->vy > 0) falling = 1;
        }
        if (camera_y > p->y - CAM_HEAD_MIN) camera_y = p->y - CAM_HEAD_MIN;
    }
    if (camera_y > world_h - VIEWPORT_H) camera_y = world_h - VIEWPORT_H;
    if (camera_y < 0) camera_y = 0;
    last_x = p->x;
    last_y = p->y;
    was_carried = carried;
}

/* Da chiamare prima di ogni passo di logica */
static void snapshot_positions(void) {
    int i;
    prev_camera_y = camera_y;
    for (i = 0; i < MAX_ENTITIES; i++) {
        if (entities[i].type != ENT_NONE && entities[i].active) {
            prev_ex[i] = entities[i].x;
            prev_ey[i] = entities[i].y;
        } else {
            prev_ex[i] = NO_PREV;
        }
    }
    for (i = 0; i < MAX_BULLETS; i++) {
        if (bullets[i].active) {
            prev_bx[i] = bullets[i].x;
            prev_by[i] = bullets[i].y;
        } else {
            prev_bx[i] = NO_PREV;
        }
    }
}

/* ── Ritmo dei fotogrammi ────────────────────────────────────────────
   Bloccato (normale): ogni fotogramma dura due quadri della VGA (35 al
   secondo) e un passo di logica dura esattamente due fotogrammi. Chi si
   muove di 2 pixel per passo avanza così di 1 pixel per fotogramma,
   sempre. Il passo diventa di 4 quadri, ~57 ms invece di 55: il gioco va
   il 4% più piano, ma senza i saltelli dovuti alla differenza fra 18,2 Hz
   e 70/4 Hz.
   Libero (F2): si disegna più in fretta possibile, con ritmo irregolare.
   Tempi in unità di timer_now (0,838 us). */
#define STEP_TICKS 65536L               /* un tick del BIOS */
static int frame_lock = 1;              /* F2 */
static unsigned vga_period = 17024;     /* un quadro a 70,09 Hz */
static unsigned long last_flip = 0;
static unsigned long draw_time = 0;     /* durata dell'ultimo disegno */
static unsigned long draw_prev = 0;     /* e di quello prima */
static unsigned long vclock = 0;        /* tempo contato in quadri interi */
static int vframes = 2;                 /* quadri previsti per il fotogramma */

/* Durata di un passo di logica */
static long step_ticks(void) {
    /* solo se lo schermo va davvero a circa 70 Hz */
    if (frame_lock && vga_period > 16300 && vga_period < 17800)
        return 4L * vga_period;
    return STEP_TICKS;
}

/* Misura la durata di un quadro; se il risultato non è credibile resta
   il valore standard. Va chiamata dopo timer_init. */
static void measure_vga_period(void) {
    unsigned long t0 = 0, dt;
    unsigned n;
    int i;

    for (i = 0; i <= 8; i++) {
        for (n = 0; (inp(0x3DA) & 0x08) && n < 60000u; n++) ;
        for (n = 0; !(inp(0x3DA) & 0x08) && n < 60000u; n++) ;
        if (i == 0) t0 = timer_now();
    }
    dt = (timer_now() - t0) >> 3;
    if (dt > 14000UL && dt < 25000UL)   /* 48-85 Hz */
        vga_period = (unsigned)dt;
}

/* Istante a cui riferire le posizioni del prossimo fotogramma. Nel modo
   bloccato si contano quadri interi, così le posizioni non risentono
   delle piccole variazioni nei tempi di disegno. */
static unsigned long frame_time(void) {
    unsigned long need;

    if (!frame_lock) return timer_now();
    /* Previsione: il più breve degli ultimi due disegni. Un picco isolato
       (una colonna di tile che entra) non dice nulla sul prossimo. */
    need = timer_now() + (draw_time < draw_prev ? draw_time : draw_prev) - last_flip;
    /* disegno troppo lungo: apparirà uno o due quadri dopo. Oltre i 4
       (meno di 18 fps) è il gioco a rallentare. */
    for (vframes = 2; vframes < 4 && need > (unsigned long)vframes * vga_period; )
        vframes++;
    return vclock + (unsigned long)vframes * vga_period;
}

/* ── Misure durante il gioco ("game -m") ─────────────────────────────
   Per ogni situazione: quanti fotogrammi hanno richiesto più di due
   quadri, e dove va il tempo (media e massimo). Scrive TEST.TXT all'uscita. */
#define LOG_KINDS 5
#define LOG_COLS  8     /* logica, disegno, poi le voci del profiler */
static int log_mode = 0;
static unsigned long log_end = 0;       /* fine del fotogramma precedente, 0 = nessuno */
static struct {
    unsigned n, slow, very_slow;
    unsigned long sum[LOG_COLS];
    unsigned long max[LOG_COLS];
} log_st[LOG_KINDS];

static void log_frame(Entity *p, unsigned long logic, unsigned long draw,
                      unsigned long total) {
    static const int slots[LOG_COLS - 2] = {
        PROF_BG, PROF_TILES, PROF_MOVE, PROF_ENTITIES, PROF_FG, PROF_OVERLAY };
    unsigned long v[LOG_COLS];
    int k, i;

    if (p->on_ladder) k = 4;
    else if (!p->on_ground && p->vy > 0) k = p->vx ? 3 : 2;
    else if (!p->on_ground) k = 4;
    else k = p->vx ? 1 : 0;
    v[0] = logic;
    v[1] = draw;
    for (i = 2; i < LOG_COLS; i++) v[i] = prof_get_ticks(slots[i - 2]);
    log_st[k].n++;
    if (total > 2UL * vga_period + (vga_period >> 1)) log_st[k].slow++;
    if (total > 3UL * vga_period + (vga_period >> 1)) log_st[k].very_slow++;
    for (i = 0; i < LOG_COLS; i++) {
        log_st[k].sum[i] += v[i];
        if (v[i] > log_st[k].max[i]) log_st[k].max[i] = v[i];
    }
}

static void log_write(void) {
    static const char *names[LOG_KINDS] = {
        "fermo            ", "cammina / corre  ", "caduta verticale ",
        "caduta diagonale ", "salto e scala    " };
    FILE *out = fopen("TEST.TXT", "w");
    int k, i;

    if (out == NULL) return;
    fprintf(out, "Misure durante il gioco: media/massimo in ms, un quadro = %u us\n",
            (unsigned)(vga_period * 838UL / 1000UL));
    fprintf(out, "situazione         fotogr.  3 quadri  4+   logica     disegno    sfondo     (tile)     (sposta)   entita'    primo p.   scritte\n");
    for (k = 0; k < LOG_KINDS; k++) {
        if (log_st[k].n == 0) continue;
        fprintf(out, "%s %7u %8u %5u", names[k], log_st[k].n,
                log_st[k].slow - log_st[k].very_slow, log_st[k].very_slow);
        for (i = 0; i < LOG_COLS; i++) {
            unsigned long a = log_st[k].sum[i] / log_st[k].n * 838UL / 1000UL;
            unsigned long m = log_st[k].max[i] * 838UL / 1000UL;
            fprintf(out, "  %2lu.%lu/%2lu.%lu", a / 1000, a % 1000 / 100,
                    m / 1000, m % 1000 / 100);
        }
        fprintf(out, "\n");
    }
    fclose(out);
}

static void render_frame(Entity *player, int alpha, int world_w, int world_h,
                         int vsync) {
    static int rx[MAX_ENTITIES], ry[MAX_ENTITIES], rw[MAX_ENTITIES], rh[MAX_ENTITIES];
    int nvis = 0;
    int i, pi, px, cam_x, cam_y;
    unsigned long t_start = timer_now(), t_flip;

    pi = (int)(player - entities);
    px = lerp(prev_ex[pi], player->x, alpha);
    cam_x = px - 160 + player->w / 2;
    cam_y = lerp(prev_camera_y, camera_y, alpha);
    if (bench_on) { cam_x = bench_cx; cam_y = bench_cy; }
    if (cam_x > world_w - 320) cam_x = world_w - 320;
    if (cam_y > world_h - VIEWPORT_H) cam_y = world_h - VIEWPORT_H;
    if (cam_x < 0) cam_x = 0;
    if (cam_y < 0) cam_y = 0;

    prof_begin(PROF_BG);
    vx_begin(cam_x, cam_y);
    prof_end(PROF_BG);

    prof_begin(PROF_ENTITIES);
    for (i = 0; i < MAX_ENTITIES; i++) {
        Entity *e = &entities[i];
        int ex, ey, ew, eh, cf = 0, flip = 0;

        if (e->type == ENT_NONE || !e->active) continue;
        if (e->type == ENT_DOOR || e->type == ENT_SWITCH) continue;     /* sono tile */
        if (e->type == ENT_ITEM && (e->flags & ITEM_HIDDEN)) continue;
        if (e == player && (player_invuln & 2)) continue;               /* lampeggio */

        if (e->sprite != NULL) {
            ew = e->w; eh = e->h;
        } else if (e->type == ENT_ITEM && e->param2 > 0) {
            ew = tilemap->tile_size; eh = tilemap->tile_size;
        } else if (e->type == ENT_PUSHABLE || e->type == ENT_ELEVATOR) {
            ew = e->w; eh = e->h;
        } else {
            continue;
        }
        ex = lerp(prev_ex[i], e->x, alpha);
        ey = lerp(prev_ey[i], e->y, alpha);
        if (e->sprite != NULL) {
            /* Frame non ancora disegnato: si usa il primo (da fermo) */
            cf = e->current_frame;
            if (cf < 0 || cf >= (int)e->sprite->header.frame_count) cf = 0;
            if (e->sprite->frames[cf] == NULL) continue;    /* vuoto */
            /* Sulla scala si è di spalle: niente specchio */
            flip = e->facing && !e->on_ladder;
            /* Da qui in poi conta solo la parte visibile */
            ex += flip ? (int)e->sprite->header.width - e->sprite->cx[cf] - e->sprite->cw[cf]
                       : e->sprite->cx[cf];
            ey += e->sprite->cy[cf];
            ew = e->sprite->cw[cf];
            eh = e->sprite->ch[cf];
        }
        if (ex + ew <= cam_x || ex >= cam_x + 320) continue;
        if (ey + eh <= cam_y || ey >= cam_y + VIEWPORT_H) continue;

        rx[nvis] = ex; ry[nvis] = ey; rw[nvis] = ew; rh[nvis] = eh;
        nvis++;

        if (e->type == ENT_ITEM && e->sprite == NULL) {
            int tid = e->param2;
            if (e->flags & ITEM_ANIMATED) tid += tilemap->anim_frame;
            vx_tile(tid, ex, ey);
        } else if (e->type == ENT_PUSHABLE || e->type == ENT_ELEVATOR) {
            PushableGroup *pg = &push_groups[i];
            int ti;
            if (group_img[i] != NULL && group_solid[i])
                vx_solid(group_img[i], ew, eh, ex, ey);
            else if (group_img[i] != NULL)
                vx_sprite(group_img[i], ew, ew, eh, ex, ey, 0, 0);
            else for (ti = 0; ti < pg->count; ti++)
                vx_tile(pg->tile_ids[ti],
                        ex + pg->rel_tx[ti] * tilemap->tile_size,
                        ey + pg->rel_ty[ti] * tilemap->tile_size);
        } else {
            vx_sprite(e->sprite->frames[cf], ew, ew, eh, ex, ey,
                      SPR_TRANSPARENT, flip);
        }
    }

    /* Proiettili: scia di 3 pixel nel verso del moto */
    for (i = 0; i < MAX_BULLETS; i++) {
        Bullet *b = &bullets[i];
        int bx, by;
        if (!b->active) continue;
        bx = lerp(prev_bx[i], b->x, alpha);
        by = lerp(prev_bx[i] == NO_PREV ? NO_PREV : prev_by[i], b->y, alpha);
        if (b->vx > 0) {
            vx_pixel(bx - 2, by, 14); vx_pixel(bx - 1, by, 14); vx_pixel(bx, by, 15);
        } else if (b->vx < 0) {
            vx_pixel(bx, by, 15); vx_pixel(bx + 1, by, 14); vx_pixel(bx + 2, by, 14);
        } else if (b->vy < 0) {
            vx_pixel(bx, by + 2, 14); vx_pixel(bx, by + 1, 14); vx_pixel(bx, by, 15);
        } else {
            vx_pixel(bx, by - 2, 14); vx_pixel(bx, by - 1, 14); vx_pixel(bx, by, 15);
        }
        vx_note(bx - 2, by - 2, 5, 5);
    }
    prof_end(PROF_ENTITIES);

    /* Primo piano sopra le entità (passaggi segreti) */
    prof_begin(PROF_FG);
    for (i = 0; i < nvis; i++)
        vx_fg_over(rx[i], ry[i], rw[i], rh[i]);
    prof_end(PROF_FG);

    prof_begin(PROF_OVERLAY);
    vx_hud_message();
    if (popup_is_active()) {
        int x, y, w, h;
        memset(buffer, SPR_TRANSPARENT, 64000u);
        popup_draw(buffer, game_font);
        popup_get_rect(&x, &y, &w, &h);
        if (x < 0) { w += x; x = 0; }
        if (y < 0) { h += y; y = 0; }
        if (x + w > SCREEN_WIDTH) w = SCREEN_WIDTH - x;
        if (y + h > VIEWPORT_H) h = VIEWPORT_H - y;
        if (w > 0 && h > 0)
            vx_overlay(buffer + y * SCREEN_WIDTH + x, x, y, w, h, SPR_TRANSPARENT);
    }
    prof_end(PROF_OVERLAY);

    prof_begin(PROF_FLIP);
    draw_prev = draw_time;
    draw_time = timer_now() - t_start;
    if (vsync && frame_lock) {
        /* Salta il primo quadro: si aspetta fino a metà del secondo, poi
           vx_end attende il ritorno verticale che lo conclude */
        unsigned long wait = vga_period + (vga_period >> 1);
        while (timer_now() - last_flip < wait) ;
    }
    vx_end(vsync);
    t_flip = last_flip;
    last_flip = timer_now();
    vclock += (unsigned long)vframes * vga_period;
    prof_end(PROF_FLIP);
    prof_frame();
    if (log_mode) {
        if (log_end != 0 && !popup_is_active())
            log_frame(player, t_start - log_end, draw_time, last_flip - t_flip);
        log_end = popup_is_active() ? 0 : timer_now();
    }
}

/* Cerca il punto in cui il giocatore è coperto da più tile di primo piano */
static int bench_find_fg(Entity *player, int *px, int *py) {
    int tx, ty, i, j, n, best = 0;
    int w = tilemap->header.width, h = tilemap->header.height;
    int tw = player->w >> 4, th = player->h >> 4;

    if (tilemap->header.layer_count < 2) return 0;
    for (ty = 0; ty + th <= h; ty++) {
        for (tx = 0; tx + tw <= w; tx++) {
            n = 0;
            for (j = 0; j < th; j++)
                for (i = 0; i < tw; i++) {
                    int idx = (ty + j) * w + tx + i;
                    if ((tilemap->layers[0].attributes[idx] & TILE_FOREGROUND) &&
                        tilemap->layers[1].tile_ids[idx] != 0) n++;
                }
            if (n > best) { best = n; *px = tx << 4; *py = ty << 4; }
        }
    }
    return best;
}

/* Prova automatica: la camera percorre la mappa da sola, senza aspettare
   il ritorno verticale, e i tempi finiscono in TEST.TXT. */
static void run_bench(Entity *player, int world_w, int world_h) {
    static const struct { const char *name; int dx, dy; } ph[] = {
        { "camera ferma          ", 0, 0 },
        { "orizzontale 2 px      ", 2, 0 },
        { "orizzontale 8 px      ", 8, 0 },
        { "verticale 2 px        ", 0, 2 },
        { "verticale 8 px        ", 0, 8 },
        { "diagonale 3+2 px      ", 3, 2 },
        { "spinta di una cassa   ", 1, 0 },     /* sempre penultima */
        { "dietro al primo piano ", 0, 0 },     /* sempre per ultima */
    };
    #define BENCH_FRAMES 150
    FILE *out;
    int p, f, s, dx, dy;
    Entity *crate = NULL;
    unsigned long t0, dt, us, sum[PROF_SLOTS];

    out = fopen("TEST.TXT", "w");
    if (out == NULL) return;
    fprintf(out, "Platform in Mode X: %d fotogrammi per prova, senza attesa del ritorno verticale\n",
            BENCH_FRAMES);
    fprintf(out, "prova                    ms/fot.   fps   sfondo entita' primo p. scritte  flip  (tile) (sposta)\n");

    fprintf(out, "autoverifica assembly/C: %d differenze su 400 prove\n", vx_selftest());

    bench_on = 1;
    for (p = 0; p < (int)(sizeof(ph) / sizeof(ph[0])); p++) {
        dx = ph[p].dx; dy = ph[p].dy;
        bench_cx = world_w / 4;
        bench_cy = world_h / 4;
        if (p == (int)(sizeof(ph) / sizeof(ph[0])) - 1) {
            int fx, fy;
            if (!bench_find_fg(player, &fx, &fy)) break;
            bench_cx = fx + player->w / 2 - 160;
            bench_cy = fy + player->h / 2 - VIEWPORT_H / 2;
            if (bench_cx < 0) bench_cx = 0;
            if (bench_cy < 0) bench_cy = 0;
            if (bench_cx > world_w - 320) bench_cx = world_w - 320;
            if (bench_cy > world_h - VIEWPORT_H) bench_cy = world_h - VIEWPORT_H;
        }
        crate = NULL;
        if (p == (int)(sizeof(ph) / sizeof(ph[0])) - 2)
            for (f = 0; f < MAX_ENTITIES; f++)
                if (entities[f].type == ENT_PUSHABLE) crate = &entities[f];
        for (s = 0; s < PROF_SLOTS; s++) sum[s] = 0;
        render_frame(player, 256, world_w, world_h, 0);     /* due fotogrammi a vuoto: */
        render_frame(player, 256, world_w, world_h, 0);     /* le pagine si allineano  */
        t0 = timer_now();
        for (f = 0; f < BENCH_FRAMES; f++) {
            bench_cx += dx; bench_cy += dy;
            if (bench_cx < 0 || bench_cx > world_w - 320) { dx = -dx; bench_cx += 2 * dx; }
            if (bench_cy < 0 || bench_cy > world_h - VIEWPORT_H) { dy = -dy; bench_cy += 2 * dy; }
            /* il giocatore resta al centro dello schermo */
            player->x = bench_cx + 160 - player->w / 2;
            player->y = bench_cy + VIEWPORT_H / 2 - player->h / 2;
            if (crate != NULL) {
                crate->x = player->x + player->w;
                crate->y = player->y + player->h - crate->h;
            }
            snapshot_positions();
            /* come nel gioco: la mappa si ricontrolla a ogni passo di
               logica (qui uno ogni 3 fotogrammi), l'animazione ogni 8 passi */
            if (f % 3 == 0) {
                tilemap->anim_frame = (f / 24) & ANIM_FRAME_MASK;
                vx_tiles_check();
            }
            render_frame(player, 256, world_w, world_h, 0);
            for (s = 0; s < PROF_SLOTS; s++) sum[s] += prof_get_ticks(s);
        }
        dt = timer_now() - t0;
        us = dt / BENCH_FRAMES * 838UL / 1000UL;            /* microsecondi per fotogramma */
        fprintf(out, "%s %4lu.%lu  %5lu", ph[p].name, us / 1000, (us % 1000) / 100,
                us ? 1000000UL / us : 0);
        for (s = 0; s < PROF_SLOTS; s++) {
            unsigned long v = sum[s] / BENCH_FRAMES * 838UL / 1000UL;
            fprintf(out, "  %4lu.%lu", v / 1000, (v % 1000) / 100);
        }
        fprintf(out, "\n");
    }
    bench_on = 0;
    fclose(out);
}

/* Y del pavimento di una porta: il bordo inferiore del suo gruppo di
   tile. Se la porta non ha tile, vale la vecchia regola (due tile sotto
   la posizione dell'oggetto). */
static int door_floor_y(Tilemap *map, Entity *door) {
    unsigned char gid = (unsigned char)door->param2;
    int map_size = map->header.width * map->header.height;
    int i;

    if (gid != 0) {
        for (i = map_size - 1; i >= 0; i--) {
            if (map->layers[0].group_ids[i] == gid)
                return (i / map->header.width + 1) * map->tile_size;
        }
    }
    return door->y + 2 * map->tile_size;
}

/* Main game demo */
void demo_with_background(void) {
    unsigned int frame = 0;
    Entity *player = NULL;
    SpriteSheet *player_spr = NULL;
    SpriteSheet *enemy_spr = NULL;
    unsigned char palette[768];
    unsigned char player_keys[256];
    int elev_prev_x[MAX_ENTITIES];
    int elev_prev_y[MAX_ENTITIES];
    int player_speed = 2;
    int last_player_x = 0;
    int last_player_y = 0;

    unsigned long fps_last_tick = 0;
    unsigned long step_start = 0;   /* inizio del passo di logica in corso */
    int f2_prev = 0;
    int fps_frame_count = 0;
    int palette_loaded = 0;
    int player_ammo = 30;
    int player_hp = PLAYER_MAX_HP;
    int player_lives = 3;
    int start_x, start_y;           /* punto di ripartenza */
    int game_over = 0;
    int shoot_cooldown = 0;
    FILE *fp = NULL;
    int i = 0;
    int world_w = 0;
    int world_h = 0;

    /* Try loading custom palette */
    memset(palette, 0, 768);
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

    /* Mode X: va attivato prima della palette (cambia modo video) */
    if (tilemap == NULL || !vx_init(tilemap)) {
        set_mode_text();
        printf("Mappa o tileset mancanti, oppure memoria insufficiente.\n");
        exit(1);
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

    /* Sprite dei nemici (rivolti a destra) */
    enemy_spr = load_sprite("ASSETS/NEMICO01.SPR");
    if (enemy_spr == NULL) {
        enemy_spr = load_sprite("assets/nemico01.spr");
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
            /* Nemici: senza sprite sarebbero invisibili, quindi si saltano */
            if (obj->type == ENT_ENEMY && enemy_spr != NULL) {
                Entity *en = spawn_entity(ENT_ENEMY, obj->x, obj->y, enemy_spr);
                if (en != NULL) {
                    en->subtype = obj->subtype;  /* velocità in px/tick */
                    en->health = (obj->param1 > 0) ? obj->param1 : 1;
                    en->param3 = obj->param3;    /* pausa quando si gira */
                    en->flags = obj->flags;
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

    start_x = start_y = 0;
    if (player != NULL) {
        player->on_ground = 0;
        start_x = player->x;
        start_y = player->y;
    }

    /* Solo ora la mappa è definitiva (ascensori e casse estratti) */
    for (i = 0; i < MAX_ENTITIES; i++) {
        if (entities[i].type == ENT_ENEMY)
            place_on_floor(&entities[i], tilemap);
    }

    build_group_images();

    /* Calculate world bounds from tilemap */
    if (tilemap != NULL) {
        world_w = tilemap->header.width * tilemap->tile_size;
        world_h = tilemap->header.height * tilemap->tile_size;
    } else {
        world_w = 1024;
        world_h = 200;
    }

    timer_init();
    measure_vga_period();
    camera_valid = 0;
    if (player != NULL) camera_step(player, world_h);
    snapshot_positions();
    if (bench_mode && player != NULL) {
        run_bench(player, world_w, world_h);
        player = NULL;      /* salta il ciclo di gioco */
    }

    /* Install keyboard handler */
    init_keyboard();
    using_buffer = 1;
    fps_last_tick = get_timer_ticks();

    /* Main game loop: un giro = un passo di logica (circa 18
       al secondo, vedi step_ticks) seguito da tutti i fotogrammi che cadono nel passo */
    for (frame = 0; ; frame++) {
        if (player == NULL) break;

        /* Popup blocks the game */
        if (popup_is_active()) {
            if (popup_update()) {
                /* Popup closed — handle pause menu "Esci" (option 1) */
                if (popup_get_result() == 1 || game_over) break;
                snapshot_positions();   /* il riquadro sparisce da solo al prossimo fotogramma */
                continue;
            }
            render_frame(player, 256, world_w, world_h, 1);
            continue;
        }

        /* Il passo comincia dove finisce il precedente. Se si è rimasti
           indietro (pausa, PC lento, mezzanotte) si riparte da adesso. */
        {
            unsigned long t = frame_time();
            long d = (long)(t - step_start);
            long len = step_ticks();
            if (d >= len && d < 2 * len)
                step_start += len;
            else
                step_start = t;
            /* Un fotogramma da 3 quadri sfasa i passi rispetto ai
               fotogrammi, e lo sfasamento resterebbe. Appena si torna a 2
               quadri si riallinea, cedendo un quadro di tempo di gioco. */
            if (frame_lock && vframes == 2 && len == 4L * vga_period &&
                (((long)(t - step_start) + (vga_period >> 1)) / vga_period) & 1)
                step_start += vga_period;
        }
        snapshot_positions();

        /* F2: fotogrammi liberi / bloccati */
        if (is_key_pressed(KEY_F2)) {
            if (!f2_prev) {
                frame_lock = !frame_lock;
                step_start = frame_time();      /* cambia l'orologio */
                show_hud_message(frame_lock ? "35 FPS fissi" : "FPS liberi");
            }
            f2_prev = 1;
        } else {
            f2_prev = 0;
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
        if (tilemap != NULL) {
            update_tilemap_animation(tilemap);
            /* A tile was broken: force full background rebuild */
            if (tilemap->modified) {
                tilemap->modified = 0;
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
            } else if (player->x + player->w - margin <= re->x || player->x + margin >= re->x + re->w) {
                /* 3/4 of body walked off the side (stessa regola del
                   controllo dopo la fisica, o ai bordi si sale e scende) */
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

        /* Nemici: prima dei proiettili, che così colpiscono la posizione attuale */
        for (i = 0; i < MAX_ENTITIES; i++) {
            if (entities[i].type == ENT_ENEMY && entities[i].active)
                update_enemy(&entities[i], tilemap);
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
                }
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
                                    /* piedi sulla soglia della porta di arrivo,
                                       qualunque sia l'altezza del personaggio */
                                    player->y = door_floor_y(tilemap, dest) - player->h;
                                    player->vy = 0;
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
                }
                if (e->timer <= 0) {
                    e->state = DOOR_CLOSED;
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
                    player->y + player->h >= e->y) {
                    player->y = e->y - player->h;
                    player->vy = 0;
                    player->on_ground = 1;
                    riding_elev = i;
                    break;
                }
            }
        }

        /* === Pushable update (sliding + gravity + elevators) === */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            int ts, el, fall;
            if (e->type != ENT_PUSHABLE || !e->active) continue;
            ts = tilemap->tile_size;

            /* Gravity (not while sliding) */
            fall = 0;
            if (e->state != PUSH_SLIDING && !e->on_ground) {
                e->vy += GRAVITY;
                if (e->vy > TERMINAL_VELOCITY) e->vy = TERMINAL_VELOCITY;
                fall = e->vy;
            }
            el = crate_elevator(e, elev_prev_x, elev_prev_y, fall);
            if (el >= 0) {
                if (crate_ride(e, &entities[el], entities[el].x - elev_prev_x[el],
                               player, &last_player_y)) {
                    e->vy = 0;
                    e->on_ground = 1;
                    fall = 0;
                } else {
                    el = -1;
                }
            }

            if (e->state == PUSH_SLIDING) {
                /* Continue smooth slide toward grid position */
                e->x += e->vx;
                e->timer -= abs(e->vx);
                if (e->timer <= 0) {
                    /* Snap to grid (un ascensore può essere fuori griglia) */
                    if (el < 0) {
                        e->x = ((e->x + ts / 2) / ts) * ts;
                        e->y = ((e->y + ts / 2) / ts) * ts;
                    }
                    e->vx = 0;
                    e->vy = 0;
                    e->state = PUSH_IDLE;
                }
            } else if (fall > 0) {
                e->y += fall;
                if (check_tilemap_collision(tilemap, 0, e->x, e->y + e->h - 1,
                                            e->w, 1, TILE_SOLID | TILE_PLATFORM)) {
                    e->y = ((e->y + e->h) / ts) * ts - e->h;
                    e->vy = 0;
                    e->on_ground = 1;
                }
            }
            /* Ancora appoggiata? Conta la posizione attuale dell'ascensore */
            if (e->state == PUSH_IDLE && e->on_ground &&
                !check_tilemap_collision(tilemap, 0, e->x, e->y + e->h, e->w, 1,
                                         TILE_SOLID | TILE_PLATFORM)) {
                for (el = 0; el < MAX_ENTITIES; el++)
                    if (entities[el].type == ENT_ELEVATOR && entities[el].active &&
                        e->y + e->h == entities[el].y &&
                        e->x + e->w > entities[el].x &&
                        e->x < entities[el].x + entities[el].w)
                        break;
                if (el == MAX_ENTITIES) e->on_ground = 0;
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
                    player->y + player->h >= push_top &&    /* = : fermo sopra */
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
                    switch_activate(e, is_on, tilemap);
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
                switch_activate(e, new_state, tilemap);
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

        /* === Danno al giocatore: tile TILE_DAMAGE e contatto coi nemici === */
        if (player_invuln > 0) {
            player_invuln--;
        } else {
            /* Colonna stretta, come nella fisica. Un pixel in più in basso
               fa funzionare anche le punte solide su cui si cammina. */
            int hx = player->x + player->w / 2 - 8;
            int hurt = check_tilemap_collision(tilemap, 0, hx, player->y,
                                               16, player->h + 1, TILE_DAMAGE);
            for (i = 0; i < MAX_ENTITIES && !hurt; i++) {
                Entity *e = &entities[i];
                if (e->type != ENT_ENEMY || !e->active) continue;
                if (hx < e->x + e->w && hx + 16 > e->x &&
                    player->y < e->y + e->h && player->y + player->h > e->y)
                    hurt = 1;
            }
            if (hurt) {
                player_hp--;
                player_invuln = INVULN_TICKS;
                if (player_hp <= 0) {
                    player_hp = 0;
                    player_lives--;
                    if (player_lives <= 0) {
                        game_over = 1;
                        popup_message("GAME OVER", NULL, NULL);
                    } else {
                        char msg[HUD_MSG_LEN];
                        player_hp = PLAYER_MAX_HP;
                        player->x = start_x;
                        player->y = start_y;
                        player->vx = 0;
                        player->vy = 0;
                        player->on_ladder = 0;
                        player->on_ground = 0;
                        player->timer = 0;
                        riding_elev = -1;
                        sprintf(msg, "Vite rimaste: %d", player_lives);
                        show_hud_message(msg);
                    }
                }
            }
        }

        /* Door/elevator tiles changed: force background rebuild this frame */
        if (tilemap != NULL && tilemap->modified) {
            tilemap->modified = 0;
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




        camera_step(player, world_h);

        /* === RENDERING === */
        /* La mappa può essere cambiata (porte, tile rotti, animazioni):
           il confronto con ciò che è a schermo costa poco e non
           dimentica nulla, quindi si fa a ogni passo di logica. */
        vx_tiles_check();
        draw_status_bar(player_hp, PLAYER_MAX_HP, player_ammo,
                        player_keys, fps_display);

        do {
            long d = (long)(frame_time() - step_start);
            long len = step_ticks();
            int alpha = (d >= len) ? 256 : (d <= 0) ? 0 : (int)((d << 8) / len);
            /* A passi di 1/32: a 35 fps il mezzo passo deve valere 128 esatto,
               con 127 si perderebbe un pixel e il moto diventerebbe irregolare */
            alpha = (alpha + 4) & ~7;
            render_frame(player, alpha, world_w, world_h, 1);
            fps_frame_count++;
        } while ((long)(frame_time() - step_start) < step_ticks());

        /* Update FPS counter (every ~1 second = 18 BIOS ticks) */
        {
            unsigned long now = get_timer_ticks();
            if (now - fps_last_tick >= 18) {
                fps_display = fps_frame_count;
                fps_frame_count = 0;
                fps_last_tick = now;
            }
        }
    }

    if (log_mode) log_write();
    timer_done();
    vx_shutdown();

    /* Cleanup */
    cleanup_keyboard();
    free_font(game_font);
    for (i = 0; i < MAX_ENTITIES; i++)
        if (group_img[i] != NULL) free(group_img[i]);
    /* Free sprites from entities before releasing */
    if (player_spr != NULL) free_sprite(player_spr);
    if (enemy_spr != NULL) free_sprite(enemy_spr);
}

int main(int argc, char **argv) {
    if (argc > 1 && argv[1][0] == '-' && (argv[1][1] == 't' || argv[1][1] == 'T'))
        bench_mode = 1;
    if (argc > 1 && argv[1][0] == '-' && (argv[1][1] == 'm' || argv[1][1] == 'M'))
        log_mode = 1;
    set_mode_13h();
    init_buffer();
    demo_with_background();
    release_buffer();
    set_mode_text();
    return 0;
}
