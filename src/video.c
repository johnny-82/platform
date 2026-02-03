#include "video.h"
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <conio.h>
#include <dos.h>

/* Video memory address (segment 0xA000, offset 0) */
#define VIDEO_SEG 0xA000
#define VIDEO_OFS 0x0000

/* Double buffering */
unsigned char *buffer = NULL;
unsigned char far *video_mem = NULL;
static int buffer_size = SCREEN_WIDTH * SCREEN_HEIGHT;
int using_buffer = 0;

/* Set VGA Mode 13h (320x200, 256 colors) */
void set_mode_13h(void) {
    union REGS regs;

    memset(&regs, 0, sizeof(regs));
    regs.h.ah = 0x00;  /* Set video mode */
    regs.h.al = 0x13;  /* Mode 13h */

    int86(0x10, &regs, &regs);

    /* Set video memory pointer to segment 0xA000 */
    video_mem = (unsigned char far *)MK_FP(VIDEO_SEG, VIDEO_OFS);
}

/* Return to text mode */
void set_mode_text(void) {
    union REGS regs;

    memset(&regs, 0, sizeof(regs));
    regs.h.ah = 0x00;  /* Set video mode */
    regs.h.al = 0x03;  /* Mode 3 (text) */

    int86(0x10, &regs, &regs);
}

/* Draw a single pixel (uses buffer if available) */
void put_pixel(int x, int y, Color color) {
    int offset;

    if (x >= 0 && x < SCREEN_WIDTH && y >= 0 && y < SCREEN_HEIGHT) {
        offset = y * SCREEN_WIDTH + x;

        if (using_buffer && buffer != NULL) {
            buffer[offset] = color;
        } else if (video_mem != NULL) {
            video_mem[offset] = color;
        }
    }
}

/* Clear entire screen with color */
void clear_screen(Color color) {
    if (video_mem != NULL) {
        memset(video_mem, color, buffer_size);
    }
}

/* Draw line using Bresenham algorithm */
void draw_line(int x1, int y1, int x2, int y2, Color color) {
    int dx, dy, sx, sy, err, e2;
    int x = x1, y = y1;

    dx = (x2 > x1) ? (x2 - x1) : (x1 - x2);
    dy = (y2 > y1) ? (y2 - y1) : (y1 - y2);
    sx = (x1 < x2) ? 1 : -1;
    sy = (y1 < y2) ? 1 : -1;
    err = dx - dy;

    while (1) {
        put_pixel(x, y, color);

        if (x == x2 && y == y2) break;

        e2 = 2 * err;
        if (e2 > -dy) {
            err = err - dy;
            x = x + sx;
        }
        if (e2 < dx) {
            err = err + dx;
            y = y + sy;
        }
    }
}

/* Draw rectangle outline */
void draw_rect(int x, int y, int w, int h, Color color) {
    /* Top line */
    draw_line(x, y, x + w - 1, y, color);
    /* Bottom line */
    draw_line(x, y + h - 1, x + w - 1, y + h - 1, color);
    /* Left line */
    draw_line(x, y, x, y + h - 1, color);
    /* Right line */
    draw_line(x + w - 1, y, x + w - 1, y + h - 1, color);
}

/* Draw filled rectangle */
void draw_filled_rect(int x, int y, int w, int h, Color color) {
    int i, j;

    for (j = 0; j < h; j++) {
        for (i = 0; i < w; i++) {
            put_pixel(x + i, y + j, color);
        }
    }
}

/* Set single palette entry (0-255) */
/* r, g, b are 0-63 (6-bit VGA palette) */
void set_palette_entry(int index, int r, int g, int b) {
    union REGS regs;

    index = index & 0xFF;

    memset(&regs, 0, sizeof(regs));
    regs.h.ah = 0x10;  /* Palette function */
    regs.h.al = 0x10;  /* Set palette entry */
    regs.w.bx = index;
    regs.h.dh = r & 0x3F;
    regs.h.ch = g & 0x3F;
    regs.h.cl = b & 0x3F;

    int86(0x10, &regs, &regs);
}

/* Set palette from RGB array */
void set_palette_rgb(int index, unsigned char rgb[3]) {
    set_palette_entry(index, rgb[0], rgb[1], rgb[2]);
}

/* Load grayscale palette (for testing) */
void load_grayscale_palette(void) {
    int i;
    int intensity;

    /* 256 levels of grayscale */
    for (i = 0; i < 256; i++) {
        intensity = (i * 63) / 255;  /* Scale 0-255 to 0-63 */
        set_palette_entry(i, intensity, intensity, intensity);
    }
}

/* Initialize double buffer */
void init_buffer(void) {
    buffer = (unsigned char *)malloc(buffer_size);
    if (buffer != NULL) {
        using_buffer = 1;
        memset(buffer, 0, buffer_size);
    }
}

/* Clear double buffer */
void clear_buffer(Color color) {
    if (using_buffer && buffer != NULL) {
        memset(buffer, color, buffer_size);
    }
}

/* Wait for vertical blank (retrace) - prevents flicker/glitch */
/* Added timeout to prevent infinite loop on buggy hardware */
void wait_for_vblank(void) {
    /* Port 0x3DA is VGA Input Status Register
       Bit 3 = 0x08 is the vertical retrace bit (1 = in vertical retrace) */

    int timeout = 10000;  /* Prevent infinite loop */
    int count = 0;

    /* Wait for vertical retrace to START (with timeout) */
    while ((inp(0x3DA) & 0x08) == 0 && count++ < timeout);

    count = 0;
    /* Wait until retrace ends (with timeout) */
    while ((inp(0x3DA) & 0x08) != 0 && count++ < timeout);
}

/* Copy buffer to screen using word (16-bit) copy for speed */
/* Optimized with inline assembler to minimize interrupt exposure */
void flip_buffer(void) {
    unsigned char far *dst;
    unsigned char *src;

    if (using_buffer && buffer != NULL && video_mem != NULL) {
        /* Copy entire screen as 16-bit words (160 words per row = 320 bytes) */
        src = buffer;
        dst = video_mem;

        /* Copy 320*200 bytes as 160*200 words = 32000 operations */
        /* Much faster than byte-by-byte or even row-by-row memcpy */
        __asm {
            push    ds
            push    es

            /* Set ES to video memory segment (0xA000) */
            mov     ax, VIDEO_SEG
            mov     es, ax
            xor     di, di          /* DI = 0 (start of video memory) */

            /* Set DS to buffer segment and SI to offset */
            lds     si, dword ptr src   /* Load DS:SI from src pointer */

            /* Copy 32000 words (64000 bytes) */
            mov     cx, 32000       /* CX = word count */
            cld                     /* Clear direction flag (copy forward) */
            rep     movsw           /* Repeat move word: Copy ES:DI from DS:SI, increment both */

            pop     es
            pop     ds
        }
    }
}

/* Copy only dirty rectangle from buffer to video memory (for optimization) */
void flip_buffer_dirty(int x1, int y1, int x2, int y2) {
    unsigned char *src;
    unsigned char far *dst;
    int y, row_bytes, x;

    if (using_buffer && buffer != NULL && video_mem != NULL) {
        /* Clamp rectangle to screen bounds */
        if (x1 < 0) x1 = 0;
        if (y1 < 0) y1 = 0;
        if (x2 > SCREEN_WIDTH) x2 = SCREEN_WIDTH;
        if (y2 > SCREEN_HEIGHT) y2 = SCREEN_HEIGHT;

        if (x1 >= x2 || y1 >= y2) return;  /* Empty rectangle */

        row_bytes = x2 - x1;

        /* Copy each row of the dirty rectangle */
        /* Use byte-by-byte copy for far pointer safety (memcpy doesn't work well with far pointers) */
        for (y = y1; y < y2; y++) {
            src = buffer + (y * SCREEN_WIDTH + x1);
            dst = video_mem + (y * SCREEN_WIDTH + x1);

            /* Copy row byte-by-byte */
            for (x = 0; x < row_bytes; x++) {
                dst[x] = src[x];
            }
        }
    }
}

/* Release double buffer memory */
void release_buffer(void) {
    if (buffer != NULL) {
        free(buffer);
        buffer = NULL;
        using_buffer = 0;
    }
}

/* Load bitmap from RAW file */
struct Bitmap* load_bitmap(const char *filename, int w, int h) {
    FILE *fp;
    struct Bitmap *bmp;
    int size;

    fp = fopen(filename, "rb");
    if (fp == NULL) {
        return NULL;
    }

    bmp = (struct Bitmap *)malloc(sizeof(struct Bitmap));
    if (bmp == NULL) {
        fclose(fp);
        return NULL;
    }

    size = w * h;
    bmp->data = (unsigned char *)malloc(size);
    if (bmp->data == NULL) {
        free(bmp);
        fclose(fp);
        return NULL;
    }

    bmp->width = w;
    bmp->height = h;

    if (fread(bmp->data, 1, size, fp) != size) {
        free(bmp->data);
        free(bmp);
        fclose(fp);
        return NULL;
    }

    fclose(fp);
    return bmp;
}

/* Draw bitmap at screen position */
void draw_bitmap(int x, int y, struct Bitmap *bmp) {
    int i, j;
    int src_off, dst_off;

    if (bmp == NULL || bmp->data == NULL) return;

    for (j = 0; j < bmp->height; j++) {
        if (y + j < 0 || y + j >= SCREEN_HEIGHT) continue;

        for (i = 0; i < bmp->width; i++) {
            if (x + i < 0 || x + i >= SCREEN_WIDTH) continue;

            src_off = j * bmp->width + i;
            dst_off = (y + j) * SCREEN_WIDTH + (x + i);

            if (using_buffer && buffer != NULL) {
                buffer[dst_off] = bmp->data[src_off];
            } else if (video_mem != NULL) {
                video_mem[dst_off] = bmp->data[src_off];
            }
        }
    }
}

/* Draw bitmap with color masking (transparency) */
void draw_bitmap_masked(int x, int y, struct Bitmap *bmp, Color mask) {
    int i, j;
    int src_off, dst_off;
    Color pixel;

    if (bmp == NULL || bmp->data == NULL) return;

    for (j = 0; j < bmp->height; j++) {
        if (y + j < 0 || y + j >= SCREEN_HEIGHT) continue;

        for (i = 0; i < bmp->width; i++) {
            if (x + i < 0 || x + i >= SCREEN_WIDTH) continue;

            src_off = j * bmp->width + i;
            pixel = bmp->data[src_off];

            if (pixel == mask) continue;

            dst_off = (y + j) * SCREEN_WIDTH + (x + i);

            if (using_buffer && buffer != NULL) {
                buffer[dst_off] = pixel;
            } else if (video_mem != NULL) {
                video_mem[dst_off] = pixel;
            }
        }
    }
}

/* Free bitmap memory */
void free_bitmap(struct Bitmap *bmp) {
    if (bmp != NULL) {
        if (bmp->data != NULL) {
            free(bmp->data);
        }
        free(bmp);
    }
}

/* Create animation structure */
struct Animation* create_animation(int frame_count, int delay) {
    struct Animation *anim;

    if (frame_count > 8) frame_count = 8;

    anim = (struct Animation *)malloc(sizeof(struct Animation));
    if (anim == NULL) return NULL;

    anim->frame_count = frame_count;
    anim->current_frame = 0;
    anim->frame_delay = delay;
    anim->frame_timer = 0;

    return anim;
}

/* Update animation frame */
void update_animation(struct Animation *anim) {
    if (anim == NULL) return;

    anim->frame_timer++;
    if (anim->frame_timer >= anim->frame_delay) {
        anim->frame_timer = 0;
        anim->current_frame++;
        if (anim->current_frame >= anim->frame_count) {
            anim->current_frame = 0;
        }
    }
}

/* Draw current animation frame */
void draw_animation_frame(int x, int y, struct Animation *anim) {
    if (anim == NULL) return;
    if (anim->current_frame < anim->frame_count) {
        draw_bitmap(x, y, &anim->frames[anim->current_frame]);
    }
}

/* Free animation memory */
void free_animation(struct Animation *anim) {
    int i;

    if (anim != NULL) {
        for (i = 0; i < anim->frame_count; i++) {
            free_bitmap(&anim->frames[i]);
        }
        free(anim);
    }
}

/* Simple 8x8 bitmap font for digits 0-9 and text */
static const unsigned char font_bitmap[] = {
    /* Space (32): 8 bytes */
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    /* 0: 8 bytes */
    0x3C, 0x66, 0x66, 0x66, 0x66, 0x66, 0x3C, 0x00,
    /* 1: 8 bytes */
    0x18, 0x38, 0x18, 0x18, 0x18, 0x18, 0x3C, 0x00,
    /* 2: 8 bytes */
    0x3C, 0x66, 0x06, 0x0C, 0x18, 0x30, 0x7E, 0x00,
    /* 3: 8 bytes */
    0x3C, 0x66, 0x06, 0x1C, 0x06, 0x66, 0x3C, 0x00,
    /* 4: 8 bytes */
    0x0C, 0x1C, 0x3C, 0x6C, 0x7E, 0x0C, 0x0C, 0x00,
    /* 5: 8 bytes */
    0x7E, 0x60, 0x7C, 0x06, 0x06, 0x66, 0x3C, 0x00,
    /* 6: 8 bytes */
    0x3C, 0x66, 0x60, 0x7C, 0x66, 0x66, 0x3C, 0x00,
    /* 7: 8 bytes */
    0x7E, 0x06, 0x0C, 0x18, 0x30, 0x60, 0x60, 0x00,
    /* 8: 8 bytes */
    0x3C, 0x66, 0x66, 0x3C, 0x66, 0x66, 0x3C, 0x00,
    /* 9: 8 bytes */
    0x3C, 0x66, 0x66, 0x3E, 0x06, 0x66, 0x3C, 0x00,
};

/* Draw a single character at position (x, y) */
static void draw_char(int x, int y, char ch, Color color) {
    int row, col, char_idx, bit;
    unsigned char byte_val;
    int idx = 0;

    if (ch == ' ') idx = 0;
    else if (ch >= '0' && ch <= '9') idx = ch - '0' + 1;
    else return;  /* Only digits and space supported */

    for (row = 0; row < 8; row++) {
        byte_val = font_bitmap[idx * 8 + row];
        for (col = 0; col < 8; col++) {
            bit = (byte_val >> (7 - col)) & 1;
            if (bit) {
                put_pixel(x + col, y + row, color);
            }
        }
    }
}

/* Draw text string (supports digits and space) */
void draw_text(int x, int y, const char *text, Color color) {
    int i = 0;
    int pos_x = x;

    if (text == NULL) return;

    while (text[i] != '\0') {
        draw_char(pos_x, y, text[i], color);
        pos_x += 8;  /* Each character is 8 pixels wide */
        i++;

        if (pos_x >= SCREEN_WIDTH) break;  /* Off-screen */
    }
}

/* Draw number (supports 0-9) */
void draw_number(int x, int y, int number, Color color) {
    char buffer[16];
    int i, len;

    if (number < 0) number = 0;

    len = 0;
    if (number == 0) {
        buffer[0] = '0';
        len = 1;
    } else {
        int temp = number;
        while (temp > 0) {
            buffer[len++] = '0' + (temp % 10);
            temp /= 10;
        }
        /* Reverse the string */
        for (i = 0; i < len / 2; i++) {
            char tmp = buffer[i];
            buffer[i] = buffer[len - 1 - i];
            buffer[len - 1 - i] = tmp;
        }
    }

    buffer[len] = '\0';
    draw_text(x, y, buffer, color);
}
