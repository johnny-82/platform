#ifndef SPRITE_H
#define SPRITE_H

/* Maximum frames per sprite sheet */
#define SPR_MAX_FRAMES 16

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
    unsigned char *frames[SPR_MAX_FRAMES]; /* Pixel data per frame */
    int frame_size;                        /* width * height bytes */
} SpriteSheet;

/* Load .spr file (SPRT format) */
SpriteSheet* load_sprite(const char *filename);

/* Free sprite sheet and all frame data */
void free_sprite(SpriteSheet *spr);

/* Draw single frame to buffer with transparency (skip color 255) */
void draw_sprite(unsigned char *buf, SpriteSheet *spr, int frame,
                 int screen_x, int screen_y);

#endif /* SPRITE_H */
