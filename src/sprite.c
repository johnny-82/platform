#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sprite.h"
#include "video.h"

/* Load .spr file (SPRT header + concatenated frames) */
SpriteSheet* load_sprite(const char *filename) {
    SpriteSheet *spr;
    SpriteHeader header;
    FILE *fp;
    int i;

    fp = fopen(filename, "rb");
    if (fp == NULL) {
        printf("[ERROR] Could not open sprite: %s\n", filename);
        return NULL;
    }

    /* Read 16-byte header */
    if (fread(&header, sizeof(SpriteHeader), 1, fp) != 1) {
        printf("[ERROR] Could not read sprite header: %s\n", filename);
        fclose(fp);
        return NULL;
    }

    /* Validate magic */
    if (header.magic[0] != 'S' || header.magic[1] != 'P' ||
        header.magic[2] != 'R' || header.magic[3] != 'T') {
        printf("[ERROR] Invalid sprite magic: %.4s (%s)\n", header.magic, filename);
        fclose(fp);
        return NULL;
    }

    /* Validate version */
    if (header.version != 1) {
        printf("[ERROR] Unsupported sprite version: %d (%s)\n", header.version, filename);
        fclose(fp);
        return NULL;
    }

    /* Validate frame count */
    if (header.frame_count == 0 || header.frame_count > SPR_MAX_FRAMES) {
        printf("[ERROR] Invalid frame count: %d (%s)\n", header.frame_count, filename);
        fclose(fp);
        return NULL;
    }

    /* Allocate sprite sheet */
    spr = (SpriteSheet *)malloc(sizeof(SpriteSheet));
    if (spr == NULL) {
        printf("[ERROR] Could not allocate SpriteSheet\n");
        fclose(fp);
        return NULL;
    }

    memcpy(&spr->header, &header, sizeof(SpriteHeader));
    spr->frame_size = header.width * header.height;

    /* Initialize all frame pointers to NULL */
    for (i = 0; i < SPR_MAX_FRAMES; i++) {
        spr->frames[i] = NULL;
    }

    /* Load each frame */
    for (i = 0; i < header.frame_count; i++) {
        spr->frames[i] = (unsigned char *)malloc(spr->frame_size);
        if (spr->frames[i] == NULL) {
            printf("[ERROR] Could not allocate frame %d\n", i);
            fclose(fp);
            free_sprite(spr);
            return NULL;
        }

        if (fread(spr->frames[i], 1, spr->frame_size, fp) != spr->frame_size) {
            printf("[ERROR] Could not read frame %d data\n", i);
            fclose(fp);
            free_sprite(spr);
            return NULL;
        }
    }

    fclose(fp);

    printf("[OK] Sprite loaded: %s (%d frames, %dx%d, %d fps)\n",
           filename, header.frame_count, header.width, header.height, header.fps);

    return spr;
}

/* Free sprite sheet and all frame data */
void free_sprite(SpriteSheet *spr) {
    int i;

    if (spr == NULL) return;

    for (i = 0; i < SPR_MAX_FRAMES; i++) {
        if (spr->frames[i] != NULL) {
            free(spr->frames[i]);
        }
    }

    free(spr);
}

/* Draw single frame to buffer with transparency */
void draw_sprite(unsigned char *buf, SpriteSheet *spr, int frame,
                 int screen_x, int screen_y) {
    int sx, sy, bx, by;
    int w, h;
    unsigned char pixel;
    unsigned char *frame_data;

    if (buf == NULL || spr == NULL) return;
    if (frame < 0 || frame >= spr->header.frame_count) return;
    if (spr->frames[frame] == NULL) return;

    frame_data = spr->frames[frame];
    w = spr->header.width;
    h = spr->header.height;

    for (sy = 0; sy < h; sy++) {
        by = screen_y + sy;
        if (by < 0) continue;
        if (by >= SCREEN_HEIGHT) break;

        for (sx = 0; sx < w; sx++) {
            bx = screen_x + sx;
            if (bx < 0) continue;
            if (bx >= SCREEN_WIDTH) break;

            pixel = frame_data[sy * w + sx];
            if (pixel != SPR_TRANSPARENT) {
                buf[by * SCREEN_WIDTH + bx] = pixel;
            }
        }
    }
}
