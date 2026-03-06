#include <string.h>
#include "entity.h"
#include "keyboard.h"
#include "video.h"

/* Global entity array */
Entity entities[MAX_ENTITIES];

/* Pushable tile group data (indexed by entity slot) */
PushableGroup push_groups[MAX_ENTITIES];

/* Initialize all entity slots to empty */
void init_entities(void) {
    memset(entities, 0, sizeof(entities));
    memset(push_groups, 0, sizeof(push_groups));
}

/* Spawn entity in first free slot */
Entity* spawn_entity(int type, int x, int y, SpriteSheet *spr) {
    int i;
    Entity *e;

    for (i = 0; i < MAX_ENTITIES; i++) {
        if (entities[i].type == ENT_NONE) {
            e = &entities[i];
            e->type = type;
            e->subtype = 0;
            e->x = x;
            e->y = y;
            e->vx = 0;
            e->vy = 0;
            e->active = 1;
            e->on_ground = 0;
            e->on_ladder = 0;
            e->facing = 0;
            e->current_frame = 0;
            e->anim_counter = 0;
            e->anim_delay = 5;
            e->state = 0;
            e->health = 1;
            e->timer = 0;
            e->param1 = 0;
            e->param2 = 0;
            e->param3 = 0;
            e->flags = 0;
            e->sprite = spr;

            if (spr != NULL) {
                e->w = spr->header.width;
                e->h = spr->header.height;
                if (spr->header.fps > 0) {
                    e->anim_delay = 18 / spr->header.fps;
                    if (e->anim_delay < 1) e->anim_delay = 1;
                }
            } else {
                e->w = 16;
                e->h = 16;
            }

            return e;
        }
    }

    return NULL;  /* No free slots */
}

/* Advance animation frame if entity is moving */
void update_entity_animation(Entity *e) {
    if (e == NULL || e->type == ENT_NONE || !e->active) return;
    if (e->sprite == NULL) return;

    if (e->vx != 0 || e->vy != 0) {
        e->anim_counter++;
        if (e->anim_counter >= e->anim_delay) {
            e->anim_counter = 0;
            e->current_frame = (e->current_frame + 1) % e->sprite->header.frame_count;
        }
    } else {
        e->current_frame = 0;
        e->anim_counter = 0;
    }
}

/* Update player animation based on state */
void update_player_animation(Entity *p) {
    if (p == NULL || p->type == ENT_NONE || !p->active) return;

    /* Interact animation: hold frame until timer expires */
    if (p->timer > 0) {
        p->timer--;
        return;
    }

    /* Climbing ladder */
    if (p->on_ladder) {
        if (p->vy != 0) {
            p->anim_counter++;
            if (p->anim_counter >= p->anim_delay) {
                p->anim_counter = 0;
                if (p->current_frame < PFRAME_CLIMB || p->current_frame >= PFRAME_CLIMB + PFRAME_CLIMB_N)
                    p->current_frame = PFRAME_CLIMB;
                else
                    p->current_frame = PFRAME_CLIMB + ((p->current_frame - PFRAME_CLIMB + 1) % PFRAME_CLIMB_N);
            }
        } else {
            /* On ladder but not moving: hold current climb frame */
            if (p->current_frame < PFRAME_CLIMB || p->current_frame >= PFRAME_CLIMB + PFRAME_CLIMB_N)
                p->current_frame = PFRAME_CLIMB;
        }
        return;
    }

    /* Crouching: KEY_DOWN + on_ground + not moving horizontally */
    if (is_key_pressed(KEY_DOWN) && p->on_ground && p->vx == 0) {
        p->current_frame = p->facing ? PFRAME_CROUCH_L : PFRAME_CROUCH_R;
        p->anim_counter = 0;
        return;
    }

    /* Walking */
    if (p->vx != 0) {
        int base, count;
        if (p->facing) {
            base = PFRAME_WALK_L;
            count = PFRAME_WALK_L_N;
        } else {
            base = PFRAME_WALK_R;
            count = PFRAME_WALK_R_N;
        }
        p->anim_counter++;
        if (p->anim_counter >= p->anim_delay) {
            p->anim_counter = 0;
            /* Cycle within walk range */
            if (p->current_frame < base || p->current_frame >= base + count)
                p->current_frame = base;
            else
                p->current_frame = base + ((p->current_frame - base + 1) % count);
        }
        return;
    }

    /* Idle */
    p->current_frame = p->facing ? PFRAME_STAND_L : PFRAME_STAND_R;
    p->anim_counter = 0;
}

/* Draw all active entities to buffer */
void draw_entities(unsigned char *buf, Tilemap *map, int cam_x, int cam_y) {
    int i;
    Entity *e;
    int screen_x, screen_y;

    for (i = 0; i < MAX_ENTITIES; i++) {
        e = &entities[i];
        if (e->type == ENT_NONE || !e->active) continue;

        /* ENT_DOOR/ENT_SWITCH: visuals are tilemap tiles */
        if (e->type == ENT_DOOR) continue;
        if (e->type == ENT_SWITCH) continue;

        /* Hidden items (inside closed wardrobe) are not drawn */
        if (e->type == ENT_ITEM && (e->flags & ITEM_HIDDEN)) continue;

        screen_x = e->x - cam_x;
        screen_y = e->y - cam_y;

        /* Skip if completely off-screen */
        if (screen_x + e->w < 0 || screen_x >= SCREEN_WIDTH) continue;
        if (screen_y + e->h < 0 || screen_y >= SCREEN_HEIGHT) continue;

        /* Tile-based item: draw tile from tileset instead of sprite */
        if (e->type == ENT_ITEM && e->sprite == NULL && e->param2 > 0 && map != NULL) {
            int tid = e->param2;
            if (e->flags & ITEM_ANIMATED) {
                tid = e->param2 + map->anim_frame;
            }
            draw_tilemap_tile_transparent(buf, map, tid, screen_x, screen_y);
            continue;
        }

        /* ENT_PUSHABLE / ENT_ELEVATOR: draw all tiles from group */
        if ((e->type == ENT_PUSHABLE || e->type == ENT_ELEVATOR) && map != NULL) {
            PushableGroup *pg = &push_groups[i];
            int ti;
            for (ti = 0; ti < pg->count; ti++) {
                int tx = screen_x + pg->rel_tx[ti] * map->tile_size;
                int ty = screen_y + pg->rel_ty[ti] * map->tile_size;
                if (pg->tile_ids[ti] > 0)
                    draw_tilemap_tile_transparent(buf, map, pg->tile_ids[ti], tx, ty);
            }
            continue;
        }

        if (e->sprite == NULL) continue;

        draw_sprite(buf, e->sprite, e->current_frame, screen_x, screen_y);
    }
}

/* Draw FG layer tiles over each active entity's screen rect */
void draw_fg_over_entities(unsigned char *buf, Tilemap *map, int layer,
                           int cam_x, int cam_y) {
    int i;
    Entity *e;
    int screen_x, screen_y;
    int ew, eh;

    if (map == NULL || layer >= map->header.layer_count) return;

    for (i = 0; i < MAX_ENTITIES; i++) {
        e = &entities[i];
        if (e->type == ENT_NONE || !e->active) continue;
        if (e->type == ENT_DOOR) continue;
        if (e->type == ENT_SWITCH) continue;
        if (e->type == ENT_ITEM && (e->flags & ITEM_HIDDEN)) continue;

        /* Determine size: use sprite dimensions or tile_size for tile-based items/pushables */
        if (e->sprite != NULL) {
            ew = e->w;
            eh = e->h;
        } else if (e->type == ENT_ITEM && e->param2 > 0) {
            ew = map->tile_size;
            eh = map->tile_size;
        } else if (e->type == ENT_PUSHABLE || e->type == ENT_ELEVATOR) {
            ew = e->w;
            eh = e->h;
        } else {
            continue;
        }

        screen_x = e->x - cam_x;
        screen_y = e->y - cam_y;

        /* Skip if completely off-screen */
        if (screen_x + ew < 0 || screen_x >= SCREEN_WIDTH) continue;
        if (screen_y + eh < 0 || screen_y >= SCREEN_HEIGHT) continue;

        draw_fg_over_rect(buf, map, layer, cam_x, cam_y,
                          screen_x, screen_y, ew, eh);
    }
}
