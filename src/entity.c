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
            e->running = 0;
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

#define ENEMY_WALLS (TILE_SOLID | TILE_BREAKABLE)
#define ENEMY_FLOOR (TILE_SOLID | TILE_PLATFORM | TILE_BREAKABLE)

/* Appoggia l'entità sul pavimento */
void place_on_floor(Entity *e, Tilemap *map) {
    int ts, world_h, start_y;

    if (e == NULL || map == NULL) return;
    ts = map->tile_size;
    world_h = map->header.height * ts;

    /* Piedi sul bordo superiore di una riga di tile */
    e->y = (e->y + e->h) / ts * ts - e->h;
    start_y = e->y;

    /* Dentro un muro: sale, al massimo della propria altezza */
    while (check_tilemap_collision(map, 0, e->x, e->y, e->w, e->h, ENEMY_WALLS)) {
        if (e->y - ts < 0 || start_y - e->y >= e->h) {
            e->y = start_y;
            return;
        }
        e->y -= ts;
    }
    /* Sospesa: scende fino al primo pavimento */
    while (e->y + e->h < world_h &&
           !check_tilemap_collision(map, 0, e->x, e->y + e->h, e->w, 1, ENEMY_FLOOR))
        e->y += ts;
}

/* Pattuglia: cammina e si gira davanti a muri e bordi */
void update_enemy(Entity *e, Tilemap *map) {
    int speed, nx, front;

    if (e == NULL || map == NULL) return;

    if (e->timer > 0) {
        e->timer--;
        e->vx = 0;
        return;
    }

    speed = (e->subtype > 0) ? e->subtype : 1;
    e->vx = e->facing ? -speed : speed;
    nx = e->x + e->vx;
    front = e->facing ? nx : nx + e->w - 1;

    if (nx < 0 || nx + e->w > map->header.width * map->tile_size ||
        check_tilemap_collision(map, 0, nx, e->y, e->w, e->h, ENEMY_WALLS) ||
        !check_tilemap_collision(map, 0, front, e->y + e->h, 1, 1, ENEMY_FLOOR)) {
        e->facing = !e->facing;
        e->timer = e->param3;
        e->vx = 0;
        return;
    }
    e->x = nx;
}

/* Update player animation based on state */
void update_player_animation(Entity *p) {
    static int idle_steps = 0;      /* passi trascorsi da fermo */
    int idle;

    if (p == NULL || p->type == ENT_NONE || !p->active) return;
    idle = idle_steps;
    idle_steps = 0;                 /* riprende solo se si arriva in fondo */

    /* Interact animation: hold frame until timer expires */
    if (p->timer > 0) {
        p->timer--;
        return;
    }

    /* Climbing ladder */
    if (p->on_ladder) {
        if (p->current_frame < PFRAME_CLIMB || p->current_frame >= PFRAME_CLIMB + PFRAME_CLIMB_N) {
            /* Appena salito */
            p->current_frame = PFRAME_CLIMB;
            p->anim_counter = 0;
        } else if (p->vy != 0) {
            p->anim_counter++;
            if (p->anim_counter >= CLIMB_ANIM_DELAY) {
                p->anim_counter = 0;
                p->current_frame = PFRAME_CLIMB + ((p->current_frame - PFRAME_CLIMB + 1) % PFRAME_CLIMB_N);
            }
        }
        /* Fermo sulla scala: resta il frame corrente */
        return;
    }

    /* Crouching: KEY_DOWN + on_ground + not moving horizontally */
    if (is_key_pressed(KEY_DOWN) && p->on_ground && p->vx == 0) {
        p->current_frame = PFRAME_CROUCH;
        p->anim_counter = 0;
        return;
    }
    /* Ci si rialza al secondo passo senza il tasto: un rilascio di un solo
       passo (ripetizione automatica) farebbe lampeggiare la posa in piedi */
    if (p->current_frame == PFRAME_CROUCH && p->on_ground && p->vx == 0 &&
        p->anim_counter == 0) {
        p->anim_counter = 1;
        return;
    }

    /* Walking / running */
    if (p->vx != 0) {
        int first = PFRAME_WALK, count = PFRAME_WALK_N, delay = p->anim_delay;

        if (p->running && p->sprite != NULL &&
            p->sprite->header.frame_count >= PFRAME_RUN + PFRAME_RUN_N) {
            first = PFRAME_RUN;
            count = PFRAME_RUN_N;
            delay = RUN_ANIM_DELAY;
        }
        p->anim_counter++;
        if (p->anim_counter >= delay) {
            p->anim_counter = 0;
            /* Cycle within the walk or run range */
            if (p->current_frame < first || p->current_frame >= first + count)
                p->current_frame = first;
            else
                p->current_frame = first + ((p->current_frame - first + 1) % count);
        }
        return;
    }

    /* Idle */
    p->current_frame = PFRAME_STAND;
    p->anim_counter = 0;

    /* Dopo un po' l'animazione di attesa: una volta, poi si ricomincia a
       contare. Qualsiasi comando la interrompe. */
    if (p->on_ground && p->sprite != NULL &&
        !is_key_pressed(KEY_LEFT) && !is_key_pressed(KEY_RIGHT) &&
        !is_key_pressed(KEY_UP) && !is_key_pressed(KEY_DOWN) &&
        !is_key_pressed(KEY_SPACE) && !is_key_pressed(KEY_CTRL) &&
        !is_key_pressed(KEY_ALT)) {
        int count = (int)p->sprite->header.frame_count - PFRAME_WAIT;
        int f = (idle - WAIT_START) / WAIT_ANIM_DELAY;

        if (idle >= WAIT_START && f >= count)
            return;
        if (idle >= WAIT_START)
            p->current_frame = PFRAME_WAIT + f;
        idle_steps = idle + 1;
    }
}
