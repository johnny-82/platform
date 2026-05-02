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
    int sx, sy;
    int sx_start, sx_end, sy_start, sy_end;
    int row_w;
    int w, h;
    unsigned char pixel;
    unsigned char *frame_data;
    unsigned char *src_row;
    unsigned char *dst_row;

    if (buf == NULL || spr == NULL) return;
    if (frame < 0 || frame >= spr->header.frame_count) return;
    if (spr->frames[frame] == NULL) return;

    frame_data = spr->frames[frame];
    w = spr->header.width;
    h = spr->header.height;

    /* Clip to screen bounds once (avoid per-pixel branches) */
    sx_start = (screen_x < 0) ? -screen_x : 0;
    sx_end   = (screen_x + w > SCREEN_WIDTH) ? SCREEN_WIDTH - screen_x : w;
    sy_start = (screen_y < 0) ? -screen_y : 0;
    sy_end   = (screen_y + h > SCREEN_HEIGHT) ? SCREEN_HEIGHT - screen_y : h;
    if (sx_start >= sx_end || sy_start >= sy_end) return;
    row_w = sx_end - sx_start;

    /* Pre-compute row pointers; advance by w / SCREEN_WIDTH each row */
    src_row = frame_data + sy_start * w + sx_start;
    dst_row = buf + (screen_y + sy_start) * SCREEN_WIDTH + screen_x + sx_start;

    for (sy = sy_start; sy < sy_end; sy++) {
        for (sx = 0; sx < row_w; sx++) {
            pixel = src_row[sx];
            if (pixel != SPR_TRANSPARENT) {
                dst_row[sx] = pixel;
            }
        }
        src_row += w;
        dst_row += SCREEN_WIDTH;
    }
}
