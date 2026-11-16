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
