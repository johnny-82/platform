#ifndef ENTITY_H
#define ENTITY_H

#include "sprite.h"
#include "tilemap.h"

#define MAX_ENTITIES 16

/* Entity types */
#define ENT_NONE    0
#define ENT_PLAYER  1
#define ENT_ENEMY   2
#define ENT_ITEM    3

typedef struct {
    int type;              /* ENT_NONE = slot is free */
    int x, y;              /* World position */
    int vx, vy;            /* Velocity */
    int w, h;              /* Bounding box (from sprite header) */
    SpriteSheet *sprite;   /* Pointer to loaded sprite */
    int current_frame;     /* Current animation frame */
    int anim_counter;      /* Counter for animation delay */
    int anim_delay;        /* Frames between animation steps */
    int on_ground;         /* 1 = on ground, 0 = in air */
    int facing;            /* 0 = right, 1 = left (for future flip) */
    int active;            /* 1 = active, 0 = deactivated */
} Entity;

/* Global entity array */
extern Entity entities[MAX_ENTITIES];

/* Initialize all entity slots to empty */
void init_entities(void);

/* Spawn entity in first free slot, returns pointer or NULL if full */
Entity* spawn_entity(int type, int x, int y, SpriteSheet *spr);

/* Advance animation frame if entity is moving */
void update_entity_animation(Entity *e);

/* Draw all active entities to buffer */
void draw_entities(unsigned char *buf, int cam_x, int cam_y);

/* Draw FG layer tiles over each active entity's screen rect */
void draw_fg_over_entities(unsigned char *buf, Tilemap *map, int layer,
                           int cam_x, int cam_y);

#endif /* ENTITY_H */
