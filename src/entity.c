#include <string.h>
#include "entity.h"
#include "video.h"

/* Global entity array */
Entity entities[MAX_ENTITIES];

/* Initialize all entity slots to empty */
void init_entities(void) {
    memset(entities, 0, sizeof(entities));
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

/* Draw all active entities to buffer */
void draw_entities(unsigned char *buf, Tilemap *map, int cam_x, int cam_y) {
    int i;
    Entity *e;
    int screen_x, screen_y;

    for (i = 0; i < MAX_ENTITIES; i++) {
        e = &entities[i];
        if (e->type == ENT_NONE || !e->active) continue;

        /* ENT_DOOR has no sprite — door visuals are tilemap tiles */
        if (e->type == ENT_DOOR) continue;

        /* Hidden items (inside closed wardrobe) are not drawn */
        if (e->type == ENT_ITEM && (e->flags & ITEM_HIDDEN)) continue;

        screen_x = e->x - cam_x;
        screen_y = e->y - cam_y;

        /* Skip if completely off-screen */
        if (screen_x + e->w < 0 || screen_x >= SCREEN_WIDTH) continue;
        if (screen_y + e->h < 0 || screen_y >= SCREEN_HEIGHT) continue;

        /* Tile-based item: draw tile from tileset instead of sprite */
        if (e->type == ENT_ITEM && e->sprite == NULL && e->param2 > 0 && map != NULL) {
            draw_tilemap_tile_transparent(buf, map, e->param2, screen_x, screen_y);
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
        if (e->type == ENT_ITEM && (e->flags & ITEM_HIDDEN)) continue;

        /* Determine size: use sprite dimensions or tile_size for tile-based items */
        if (e->sprite != NULL) {
            ew = e->w;
            eh = e->h;
        } else if (e->type == ENT_ITEM && e->param2 > 0) {
            ew = map->tile_size;
            eh = map->tile_size;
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
