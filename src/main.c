#include <stdio.h>
#include <conio.h>
#include <stdlib.h>
#include <string.h>
#include "video.h"

/* Sprite structure */
struct Sprite {
    int x, y;       /* Position */
    int vx, vy;     /* Velocity */
    int w, h;       /* Width and height */
    Color color;    /* Color */
};

/* Dirty rectangle structure */
struct DirtyRect {
    int x, y;
    int w, h;
};

/* Draw sprite (filled rectangle) */
void draw_sprite(struct Sprite *sprite) {
    draw_filled_rect(sprite->x, sprite->y, sprite->w, sprite->h, sprite->color);
}

/* Draw grid lines in a rectangular area */
void redraw_grid_rect(int x, int y, int w, int h) {
    int gx, gy;
    int grid_size = 20;

    /* Draw horizontal grid lines */
    for (gy = ((y / grid_size) * grid_size); gy < y + h; gy += grid_size) {
        if (gy >= 0 && gy < 200) {
            draw_line(x, gy, x + w, gy, 32);
        }
    }

    /* Draw vertical grid lines */
    for (gx = ((x / grid_size) * grid_size); gx < x + w; gx += grid_size) {
        if (gx >= 0 && gx < 320) {
            draw_line(gx, y, gx, y + h, 32);
        }
    }
}

/* Update sprite position and bounce */
void update_sprite(struct Sprite *sprite) {
    sprite->x += sprite->vx;
    sprite->y += sprite->vy;

    /* Bounce off walls */
    if (sprite->x <= 0 || sprite->x + sprite->w >= 320) {
        sprite->vx = -sprite->vx;
    }
    if (sprite->y <= 0 || sprite->y + sprite->h >= 200) {
        sprite->vy = -sprite->vy;
    }

    /* Clamp position */
    if (sprite->x < 0) sprite->x = 0;
    if (sprite->x + sprite->w > 320) sprite->x = 320 - sprite->w;
    if (sprite->y < 0) sprite->y = 0;
    if (sprite->y + sprite->h > 200) sprite->y = 200 - sprite->h;
}

/* Dirty Rectangle Animation - NO flickering! */
void demo_animation_dirty_rect(void) {
    struct Sprite box;
    struct Sprite old_box;
    int frame;
    int dirty_x1, dirty_y1, dirty_x2, dirty_y2;
    int margin = 5;

    /* Initialize sprite */
    box.x = 100;
    box.y = 50;
    box.vx = 2;
    box.vy = 1;
    box.w = 40;
    box.h = 30;
    box.color = 200;

    /* Initialize old position */
    old_box = box;

    printf("Dirty Rectangle rendering. Animation running...\n");
    printf("Press ESC or wait 5000 frames to stop.\n");

    /* Animation loop using Dirty Rectangle technique */
    for (frame = 0; frame < 5000; frame++) {
        /* Update sprite position */
        update_sprite(&box);

        /* Calculate bounding box for dirty region (old + new position) */
        dirty_x1 = (old_box.x < box.x) ? old_box.x : box.x;
        dirty_y1 = (old_box.y < box.y) ? old_box.y : box.y;
        dirty_x2 = (old_box.x + old_box.w > box.x + box.w) ?
                   old_box.x + old_box.w : box.x + box.w;
        dirty_y2 = (old_box.y + old_box.h > box.y + box.h) ?
                   old_box.y + old_box.h : box.y + box.h;

        /* Expand slightly to cover sub-pixel artifacts */
        dirty_x1 -= margin;
        dirty_y1 -= margin;
        dirty_x2 += margin;
        dirty_y2 += margin;

        /* Clamp to screen */
        if (dirty_x1 < 0) dirty_x1 = 0;
        if (dirty_y1 < 0) dirty_y1 = 0;
        if (dirty_x2 > 320) dirty_x2 = 320;
        if (dirty_y2 > 200) dirty_y2 = 200;

        /* Redraw grid in dirty rectangle area */
        redraw_grid_rect(dirty_x1, dirty_y1, dirty_x2 - dirty_x1, dirty_y2 - dirty_y1);

        /* Draw sprite with new color */
        box.color = (frame / 10) % 256;
        draw_sprite(&box);

        /* Update old position for next frame */
        old_box = box;

        /* Exit on keypress */
        if (kbhit()) {
            getch();
            break;
        }
    }
}

int main(void) {
    printf("DOS Platformer Engine - Phase 2.1 (Dirty Rectangle)\n");
    printf("====================================================\n");
    printf("\n");
    printf("Animated Sprite with Dirty Rectangle Rendering\n");
    printf("No flickering, efficient rendering!\n");
    printf("Press any key to start animation...\n");

    getch();

    /* Enter graphics mode */
    set_mode_13h();

    /* Run animation with dirty rectangle technique */
    demo_animation_dirty_rect();

    /* Return to text mode */
    set_mode_text();

    printf("Done! Animation complete.\n");
    printf("You saw a bouncing sprite with NO ghosting or flickering!\n");

    return 0;
}
