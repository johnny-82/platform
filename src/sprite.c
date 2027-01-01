#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "sprite.h"
#include "video.h"

/* Salva nel frame i la sola parte visibile di pix. 0 = memoria finita */
static int store_trimmed(SpriteSheet *spr, int i, const unsigned char *pix) {
    int w = spr->header.width, h = spr->header.height;
    int x, y, j, x0 = w, y0 = h, x1 = -1, y1 = -1;
    const unsigned char *p = pix;
    unsigned char *d;

    for (y = 0; y < h; y++) {
        for (x = 0; x < w; x++, p++) {
            if (*p == SPR_TRANSPARENT) continue;
            if (x < x0) x0 = x;
            if (x > x1) x1 = x;
            if (y < y0) y0 = y;
            y1 = y;
        }
    }
    spr->cx[i] = spr->cy[i] = spr->cw[i] = spr->ch[i] = 0;
    if (x1 < 0) return 1;               /* frame vuoto: niente da disegnare */

    spr->cx[i] = x0;
    spr->cy[i] = y0;
    spr->cw[i] = x1 - x0 + 1;
    spr->ch[i] = y1 - y0 + 1;
    d = (unsigned char *)malloc(spr->cw[i] * spr->ch[i]);
    if (d == NULL) return 0;
    spr->frames[i] = d;
    for (y = y0; y <= y1; y++) {
        memcpy(d, pix + y * w + x0, spr->cw[i]);
        d += spr->cw[i];
    }
    /* Uguale a un frame precedente (animazioni che si ripetono)? */
    for (j = 0; j < i; j++) {
        if (spr->frames[j] != NULL &&
            spr->cw[j] == spr->cw[i] && spr->ch[j] == spr->ch[i] &&
            memcmp(spr->frames[j], spr->frames[i], spr->cw[i] * spr->ch[i]) == 0) {
            free(spr->frames[i]);
            spr->frames[i] = spr->frames[j];
            break;
        }
    }
    return 1;
}

/* Load .spr file (SPRT header + concatenated frames) */
SpriteSheet* load_sprite(const char *filename) {
    SpriteSheet *spr;
    SpriteHeader header;
    unsigned char *tmp;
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

    tmp = (unsigned char *)malloc(spr->frame_size);
    if (tmp == NULL) {
        printf("[ERROR] Could not allocate frame buffer\n");
        fclose(fp);
        free_sprite(spr);
        return NULL;
    }

    /* Load each frame */
    for (i = 0; i < header.frame_count; i++) {
        if (fread(tmp, 1, spr->frame_size, fp) != spr->frame_size) {
            printf("[ERROR] Could not read frame %d data\n", i);
            break;
        }
        if (!store_trimmed(spr, i, tmp)) {
            printf("[ERROR] Could not allocate frame %d\n", i);
            break;
        }
    }
    free(tmp);
    if (i < header.frame_count) {
        fclose(fp);
        free_sprite(spr);
        return NULL;
    }

    fclose(fp);

    printf("[OK] Sprite loaded: %s (%d frames, %dx%d, %d fps)\n",
           filename, header.frame_count, header.width, header.height, header.fps);

    return spr;
}

/* Free sprite sheet and all frame data */
void free_sprite(SpriteSheet *spr) {
    int i, j;

    if (spr == NULL) return;

    for (i = 0; i < SPR_MAX_FRAMES; i++) {
        if (spr->frames[i] == NULL) continue;
        for (j = i + 1; j < SPR_MAX_FRAMES; j++)    /* memoria condivisa */
            if (spr->frames[j] == spr->frames[i]) spr->frames[j] = NULL;
        free(spr->frames[i]);
    }

    free(spr);
}
