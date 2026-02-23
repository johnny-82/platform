#include <string.h>
#include "bullet.h"
#include "tilemap.h"
#include "entity.h"
#include "video.h"

Bullet bullets[MAX_BULLETS];

void init_bullets(void) {
    memset(bullets, 0, sizeof(bullets));
}

Bullet *spawn_bullet(int x, int y, int vx, int vy,
                     unsigned char owner, unsigned char damage) {
    int i;
    for (i = 0; i < MAX_BULLETS; i++) {
        if (!bullets[i].active) {
            bullets[i].x      = x;
            bullets[i].y      = y;
            bullets[i].vx     = vx;
            bullets[i].vy     = vy;
            bullets[i].owner  = owner;
            bullets[i].damage = damage;
            bullets[i].active = 1;
            return &bullets[i];
        }
    }
    return NULL;  /* pool full */
}

/* ── Collision helpers ─────────────────────────────────────────────────── */

/* Kill a bullet and return 1 (for early-out) */
static int kill_bullet(Bullet *b) {
    b->active = 0;
    return 1;
}

/* Check bullet against all active entities; returns 1 if it hit one */
static int bullet_hit_entity(Bullet *b) {
    int i;
    if (b->owner == BULLET_OWNER_PLAYER) {
        for (i = 0; i < MAX_ENTITIES; i++) {
            Entity *e = &entities[i];
            if (!e->active || e->type == ENT_NONE || e->type == ENT_PLAYER || e->type == ENT_DOOR) continue;
            /* Simple AABB */
            if (b->x >= e->x && b->x < e->x + e->w &&
                b->y >= e->y && b->y < e->y + e->h) {
                e->health -= b->damage;
                if (e->health <= 0) {
                    e->active = 0;
                    e->type   = ENT_NONE;
                }
                return 1;
            }
        }
    }
    return 0;
}

/* ── Update ────────────────────────────────────────────────────────────── */

void update_bullets(Tilemap *map) {
    int i, steps, s;
    int sx, sy;
    int world_w, world_h;
    unsigned char attr;

    if (map == NULL) return;

    world_w = map->header.width  * map->tile_size;
    world_h = map->header.height * map->tile_size;

    for (i = 0; i < MAX_BULLETS; i++) {
        Bullet *b = &bullets[i];
        if (!b->active) continue;

        /* Sub-step movement: check each pixel step to avoid tunneling
           through thin walls at high speed. Steps = max(|vx|, |vy|). */
        steps = b->vx < 0 ? -b->vx : b->vx;
        {
            int ay = b->vy < 0 ? -b->vy : b->vy;
            if (ay > steps) steps = ay;
        }
        if (steps == 0) steps = 1;

        for (s = 0; s < steps; s++) {
            /* Advance one sub-pixel step */
            sx = b->x + (b->vx > 0 ? 1 : (b->vx < 0 ? -1 : 0));
            sy = b->y + (b->vy > 0 ? 1 : (b->vy < 0 ? -1 : 0));

            /* World bounds */
            if (sx < 0 || sx >= world_w || sy < 0 || sy >= world_h) {
                kill_bullet(b);
                break;
            }

            b->x = sx;
            b->y = sy;

            /* Tile collision: attributes always on layer 0 (master) */
            attr = get_tile_attribute(map, 0, b->x, b->y);

            if (attr & TILE_BREAKABLE) {
                int tx = b->x / map->tile_size;
                int ty = b->y / map->tile_size;
                int idx = ty * map->header.width + tx;
                unsigned char gid = map->layers[0].group_ids[idx];

                if (gid > 0 && map->group_hp[gid] > 1) {
                    /* Group hit absorbed: decrement HP but keep the cell
                       breakable so any tile in the group can be hit again. */
                    map->group_hp[gid]--;
                    kill_bullet(b);
                    break;
                }

                /* gid==0 (standalone) or group_hp reached 1 → break now */
                if (gid > 0) {
                    int ri;
                    map->group_hp[gid] = 0;
                    /* Reveal items hidden inside this breakable group */
                    for (ri = 0; ri < MAX_ENTITIES; ri++) {
                        Entity *re = &entities[ri];
                        if (re->type == ENT_ITEM && re->active &&
                            (re->flags & ITEM_IN_BREAKABLE) &&
                            (unsigned char)re->param3 == gid) {
                            re->flags &= ~ITEM_HIDDEN;
                        }
                    }
                }

                /* Break FG tile if present, otherwise BG */
                if (map->header.layer_count >= 2 &&
                    map->layers[1].tile_ids[idx] != 0)
                    break_tile_at(map, 1, tx, ty);
                else
                    break_tile_at(map, 0, tx, ty);
                /* Clear the master attribute */
                map->layers[0].attributes[idx] = 0;
                kill_bullet(b);
                break;
            }

            if (attr & TILE_SOLID) {
                kill_bullet(b);
                break;
            }

            /* Entity collision */
            if (bullet_hit_entity(b)) {
                kill_bullet(b);
                break;
            }
        }
    }
}

/* ── Draw ──────────────────────────────────────────────────────────────── */

/* Write one pixel to an explicit buffer with bounds check */
static void blit_pixel(unsigned char *buf, int x, int y, unsigned char color) {
    if (x >= 0 && x < SCREEN_WIDTH && y >= 0 && y < SCREEN_HEIGHT) {
        buf[y * SCREEN_WIDTH + x] = color;
    }
}

void draw_bullets(unsigned char *buf, int cam_x, int cam_y) {
    int i;
    for (i = 0; i < MAX_BULLETS; i++) {
        Bullet *b = &bullets[i];
        int sx, sy;
        if (!b->active) continue;

        sx = b->x - cam_x;
        sy = b->y - cam_y;

        /* 3-pixel tracer streak in travel direction.
           Color 15 = bright white (head), 14 = yellow (trail). */
        if (b->vx > 0) {           /* moving right */
            blit_pixel(buf, sx - 2, sy, 14);
            blit_pixel(buf, sx - 1, sy, 14);
            blit_pixel(buf, sx,     sy, 15);
        } else if (b->vx < 0) {    /* moving left */
            blit_pixel(buf, sx,     sy, 15);
            blit_pixel(buf, sx + 1, sy, 14);
            blit_pixel(buf, sx + 2, sy, 14);
        } else if (b->vy < 0) {    /* moving up */
            blit_pixel(buf, sx, sy + 2, 14);
            blit_pixel(buf, sx, sy + 1, 14);
            blit_pixel(buf, sx, sy,     15);
        } else {                   /* moving down */
            blit_pixel(buf, sx, sy - 2, 14);
            blit_pixel(buf, sx, sy - 1, 14);
            blit_pixel(buf, sx, sy,     15);
        }
    }
}
