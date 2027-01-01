#ifndef SPRITE_H
#define SPRITE_H

/* Maximum frames per sprite sheet */
#define SPR_MAX_FRAMES 64

/* Transparent color index (magenta in VGA palette) */
#define SPR_TRANSPARENT 255

/* .spr file header (16 bytes, matches editor's SpriteFormat) */
typedef struct {
    char magic[4];              /* "SPRT" identifier */
    unsigned short version;     /* Version 1 */
    unsigned short width;       /* Frame width in pixels */
    unsigned short height;      /* Frame height in pixels */
    unsigned short frame_count; /* Number of animation frames */
    unsigned short fps;         /* Animation speed (frames per second) */
    unsigned short flags;       /* Reserved */
} SpriteHeader;

/* Loaded sprite sheet */
typedef struct {
    SpriteHeader header;
    /* Di ogni frame si tiene solo il rettangolo che contiene pixel visibili:
       meno memoria e molto meno lavoro a ogni disegno. NULL = frame vuoto.
       I frame uguali condividono la stessa memoria. */
    unsigned char *frames[SPR_MAX_FRAMES]; /* cw * ch byte, passo cw */
    int cx[SPR_MAX_FRAMES], cy[SPR_MAX_FRAMES]; /* posizione nel frame intero */
    int cw[SPR_MAX_FRAMES], ch[SPR_MAX_FRAMES]; /* dimensioni ritagliate */
    int frame_size;                        /* width * height del frame nel file */
} SpriteSheet;

/* Load .spr file (SPRT format) */
SpriteSheet* load_sprite(const char *filename);

/* Free sprite sheet and all frame data */
void free_sprite(SpriteSheet *spr);

#endif /* SPRITE_H */
