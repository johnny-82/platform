#ifndef BULLET_H
#define BULLET_H

#include "tilemap.h"

#define MAX_BULLETS     16
#define BULLET_SPEED    16   /* pixels per frame (horizontal) */
#define BULLET_SPEED_V  6    /* pixels per frame (vertical, for up/down shots) */
#define BULLET_DAMAGE   1    /* default damage to entities */
#define SHOOT_COOLDOWN  15   /* frames between shots */

/* Bullet owner tags */
#define BULLET_OWNER_PLAYER 0
#define BULLET_OWNER_ENEMY  1

typedef struct {
    int x, y;              /* world position (pixel center) */
    int vx, vy;            /* velocity in pixels/frame */
    int active;
    unsigned char owner;   /* BULLET_OWNER_PLAYER or BULLET_OWNER_ENEMY */
    unsigned char damage;
} Bullet;

extern Bullet bullets[MAX_BULLETS];

/* Initialize: clear all bullet slots */
void init_bullets(void);

/* Spawn a bullet; returns pointer to slot or NULL if pool is full */
Bullet *spawn_bullet(int x, int y, int vx, int vy,
                     unsigned char owner, unsigned char damage);

/* Move all bullets and resolve tile/entity collisions.
   Sets map->modified if a breakable tile is hit. */
void update_bullets(Tilemap *map);

/* Draw all active bullets to the framebuffer */
void draw_bullets(unsigned char *buf, int cam_x, int cam_y);

/* Returns 1 if at least one bullet is active */
int any_bullet_active(void);

#endif /* BULLET_H */
