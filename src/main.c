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

/* Physics constants */
#define GRAVITY 2            /* Downward acceleration (px/frame^2) */
#define TERMINAL_VELOCITY 10 /* Max fall speed (px/frame) */
#define JUMP_STRENGTH -11    /* Initial jump velocity (odd = no zero-stall at peak) */
#define LADDER_SPEED 2       /* Climbing speed (px/frame) */

/* Sky color (palette index for empty areas) */
#define SKY_COLOR 0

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
    tw = get_text_width(game_font, hud_msg);
    tx = (SCREEN_WIDTH - tw) / 2;
    draw_font_text(buf, game_font, tx + 1, SCREEN_HEIGHT - 15, hud_msg, 0);
    draw_font_text(buf, game_font, tx, SCREEN_HEIGHT - 16, hud_msg, 14);
}

/* Sprite save-under buffer for fast sprite erase during scrolling.
   Saves the BG+FG composited area under the sprite before it's drawn,
   so next frame we restore with one memcpy instead of re-rendering tiles. */
static unsigned char sprite_under[32 * 32];
static int sprite_under_valid = 0;

/* Save rectangle from buffer to sprite_under */
void save_sprite_under(unsigned char *buf, int x, int y, int w, int h) {
    int row, by, x1, x2, count, pad_left;

    for (row = 0; row < h; row++) {
        by = y + row;
        if (by < 0 || by >= SCREEN_HEIGHT) {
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
        if (by < 0 || by >= SCREEN_HEIGHT) continue;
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
        if (p->vy > 0 && check_tilemap_collision(tilemap, 0, narrow_x, p->y, narrow_w, p->h, TILE_SOLID)) {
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
            if (check_tilemap_collision(tilemap, 0, p->x, p->y + 1, p->w, p->h, TILE_SOLID | TILE_PLATFORM)) {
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
            /* Identify top tile row before snapping */
            int head_ty  = p->y / tile_size;
            int left_tx  = p->x / tile_size;
            int right_tx = (p->x + p->w - 1) / tile_size;
            int btx;

            /* Push down to bottom of ceiling tile */
            p->y = ((p->y / tile_size) + 1) * tile_size;
            p->vy = 0;

            /* Break any BREAKABLE tiles along the player's top edge */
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
                            if (gid > 0)
                                tilemap->group_hp[gid] = 0;
                            break_tile_at(tilemap, 0, btx, head_ty);
                        }
                    }
                }
            }
        }
    }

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
    unsigned long fps_last_tick = 0;
    unsigned long frame_tick = 0;
    int fps_frame_count = 0;
    int palette_loaded = 0;
    int player_ammo = 30;
    int shoot_cooldown = 0;
    int anim_ticked = 0;
    FILE *fp = NULL;
    int i = 0;
    int world_w = 0;
    int world_h = 0;

    /* Try loading custom palette */
    memset(palette, 0, 768);
    memset(old_bul_act, 0, sizeof(old_bul_act));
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
                    door->param1 = obj->param1;  /* Door ID (0=unlocked) */
                    door->param2 = obj->param2;  /* group_id of tiles */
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
                    item->param2 = obj->param2;
                    item->flags = obj->flags;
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

        if (is_key_pressed(KEY_ESC)) break;
        if (player == NULL) break;

        frame_tick = get_timer_ticks();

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

        /* Update physics */
        update_player_physics(player, player_speed);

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

        /* === Key pickup: collect ENT_ITEM keys on AABB overlap === */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            if (e->type != ENT_ITEM || !e->active) continue;
            if (e->subtype != ITEM_KEY) continue;
            /* AABB overlap test */
            if (player->x < e->x + e->w && player->x + player->w > e->x &&
                player->y < e->y + e->h && player->y + player->h > e->y) {
                int tx = e->x / tilemap->tile_size;
                int ty = e->y / tilemap->tile_size;
                int idx = ty * tilemap->header.width + tx;
                player_keys[(unsigned char)e->param1]++;
                e->active = 0;
                e->type = ENT_NONE;
                /* Clear FG tile at key position (keep BG intact) */
                if (tilemap != NULL && tx >= 0 && ty >= 0 &&
                    tx < tilemap->header.width && ty < tilemap->header.height) {
                    if (tilemap->header.layer_count >= 2)
                        tilemap->layers[1].tile_ids[idx] = 0;
                }
                bg_rebuild = 1;
                clean_bg_valid = 0;
                show_hud_message("Chiave raccolta!");
            }
        }

        /* === Door interaction: ALT pressed === */
        if (is_key_pressed(KEY_ALT)) {
            for (i = 0; i < MAX_ENTITIES; i++) {
                Entity *e = &entities[i];
                if (e->type != ENT_DOOR || !e->active) continue;
                if (e->state != DOOR_CLOSED) continue;
                /* Proximity check: player AABB expanded by 8px margin */
                if (player->x - 8 < e->x + e->w && player->x + player->w + 8 > e->x &&
                    player->y - 8 < e->y + e->h && player->y + player->h + 8 > e->y) {
                    unsigned char door_id = (unsigned char)e->param1;
                    if (door_id == 0 || player_keys[door_id] > 0) {
                        /* Consume key if locked */
                        if (door_id > 0) player_keys[door_id]--;
                        e->state = DOOR_OPENING;
                        e->timer = DOOR_ANIM_FRAMES * DOOR_ANIM_SPEED;
                        show_hud_message("Porta aperta!");
                    } else {
                        show_hud_message("Porta bloccata, serve una chiave");
                    }
                }
            }
        }

        /* === Door animation update === */
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            if (e->type != ENT_DOOR || !e->active) continue;
            if (e->state != DOOR_OPENING) continue;
            e->timer--;
            /* Advance tile every DOOR_ANIM_SPEED ticks */
            if (e->timer > 0 && (e->timer % DOOR_ANIM_SPEED) == 0) {
                advance_door_tiles(tilemap, (unsigned char)e->param2);
            }
            if (e->timer <= 0) {
                e->state = DOOR_OPEN;
                clear_door_solid(tilemap, (unsigned char)e->param2);
            }
        }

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
                        if (by >= 200) break;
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
                            if (row < 0 || row >= 200) continue;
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
            draw_entities(buffer, camera_x, camera_y);

            /* Draw bullets (over sprites, under FG layer) */
            draw_bullets(buffer, camera_x, camera_y);

            /* FG layer over entities (secret passages) */
            if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
            }

            /* FPS counter */
            draw_fps(buffer, fps_display);
            draw_hud_message(buffer);

            /* Full screen flip */
            flip_buffer();

            last_camera_x = camera_x;
            last_camera_y = camera_y;
            bg_rebuild = 0;
            clean_bg_valid = 0;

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

                /* Draw entities + bullets + FG overlay for transition frame */
                draw_entities(buffer, camera_x, camera_y);
                draw_bullets(buffer, camera_x, camera_y);
                if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                    draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
                }
                draw_fps(buffer, fps_display);
            draw_hud_message(buffer);
                flip_buffer();
            } else {
                /* Normal dirty rect frame */

                /* 1. Erase old sprite by restoring from clean_bg */
                restore_rect(buffer, clean_bg, old_screen_x, old_screen_y, spr_w, spr_h);

                /* 2. Erase old FPS counter area */
                restore_rect(buffer, clean_bg, 288, 4, 32, 10);

                /* 2a. Erase old HUD message area */
                restore_rect(buffer, clean_bg, 0, SCREEN_HEIGHT - 18, SCREEN_WIDTH, 18);

                /* 2b. Erase old bullet positions from clean_bg */
                for (i = 0; i < MAX_BULLETS; i++) {
                    if (old_bul_act[i]) {
                        restore_rect(buffer, clean_bg,
                                     old_bul_sx[i] - 2, old_bul_sy[i] - 2, 5, 5);
                    }
                }

                /* 2c. Animated tile refresh: update buffer from clean_bg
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
                draw_entities(buffer, camera_x, camera_y);

                /* Draw bullets */
                draw_bullets(buffer, camera_x, camera_y);

                /* 4. Draw FG over entities */
                if (tilemap != NULL && tilemap->header.layer_count >= 2) {
                    draw_fg_over_entities(buffer, tilemap, 1, camera_x, camera_y);
                }

                /* 5. FPS counter */
                draw_fps(buffer, fps_display);
            draw_hud_message(buffer);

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

                    /* 7. Partial flip: FPS area */
                    flip_buffer_dirty(288, 4, 320, 14);

                    /* 7b. Partial flip: HUD message area */
                    flip_buffer_dirty(0, SCREEN_HEIGHT - 18, SCREEN_WIDTH, SCREEN_HEIGHT);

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
                }
            }
        }

        /* Save sprite screen position for next frame */
        old_screen_x = screen_x;
        old_screen_y = screen_y;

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
