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
    int y, row_bytes;

    if (using_buffer && buffer != NULL && video_mem != NULL) {
        /* Clamp rectangle to screen bounds */
        if (x1 < 0) x1 = 0;
        if (y1 < 0) y1 = 0;
        if (x2 > SCREEN_WIDTH) x2 = SCREEN_WIDTH;
        if (y2 > SCREEN_HEIGHT) y2 = SCREEN_HEIGHT;

        if (x1 >= x2 || y1 >= y2) return;  /* Empty rectangle */

        row_bytes = x2 - x1;

        /* Copy each row using _fmemcpy (rep movsb) instead of byte-by-byte */
        for (y = y1; y < y2; y++) {
            src = buffer + (y * SCREEN_WIDTH + x1);
            dst = video_mem + (y * SCREEN_WIDTH + x1);
            _fmemcpy(dst, (unsigned char far *)src, row_bytes);
        }
    }
}

/* Fast horizontal scroll of back buffer.
   dx > 0: shift content left by dx (camera moved right). Forward path
           uses inline rep movsw — about 2x faster than memmove (rep movsb).
   dx < 0: shift content right by |dx|. Falls back to memmove for now.
   Exposed strip on the freed edge is filled with sky_color. */
void scroll_buffer_h(int dx, int row_count, Color sky_color) {
    if (dx == 0 || row_count <= 0 || buffer == NULL) return;

    if (dx > 0) {
        unsigned int copy_bytes = SCREEN_WIDTH - dx;
        unsigned int word_count = copy_bytes >> 1;
        /* After rep movsw + movsb, SI/DI advanced by copy_bytes+1 bytes.
           To reach next row's start, add (320 - copy_bytes - 1) = dx - 1. */
        unsigned int next_row_inc = (unsigned int)(dx - 1);
        unsigned int rows_left = (unsigned int)row_count;
        unsigned char *src = buffer + dx;
        unsigned char *dst = buffer;
        int row;
        unsigned char *p;

        /* movsb after rep movsw covers the odd byte when copy_bytes is odd.
           When copy_bytes is even the extra movsb writes one byte into the
           freed strip (which is overwritten by the sky-fill below). */
        __asm {
            push    ds
            push    es
            cld

            mov     dx, rows_left
            mov     bx, next_row_inc
            mov     ax, word_count

            lds     si, dword ptr src
            les     di, dword ptr dst

        fwd_row:
            mov     cx, ax
            rep     movsw
            movsb

            add     si, bx
            add     di, bx

            dec     dx
            jnz     fwd_row

            pop     es
            pop     ds
        }

        /* Fill exposed strip on the right edge */
        p = buffer + copy_bytes;
        for (row = 0; row < row_count; row++) {
            _fmemset(p, sky_color, dx);
            p += SCREEN_WIDTH;
        }
    } else {
        /* Backward path: shift content right by adx.
           Use std + rep movsw starting from each row's last word. */
        int adx = -dx;
        unsigned int copy_bytes = SCREEN_WIDTH - adx;
        unsigned int word_count;
        unsigned int rows_left = (unsigned int)row_count;
        unsigned int row_stride = SCREEN_WIDTH;
        unsigned char *src;
        unsigned char *dst;
        int row;
        unsigned char *p;

        if (copy_bytes & 1) {
            /* Odd: do final byte first via movsb, then rep movsw. SI/DI
               start at last byte (offset copy_bytes-1) and decrement. */
            word_count = (copy_bytes - 1) >> 1;
            src = buffer + copy_bytes - 1;
            dst = buffer + adx + copy_bytes - 1;

            __asm {
                push    ds
                push    es
                std

                mov     dx, rows_left
                mov     bx, row_stride
                mov     ax, word_count

                lds     si, dword ptr src
                les     di, dword ptr dst

            bwd_odd_row:
                push    si
                push    di

                movsb                   /* copy last byte; si,di -=1 */
                dec     si              /* re-align: word LSB at pos-2 from start */
                dec     di
                mov     cx, ax
                rep     movsw

                pop     di
                pop     si

                add     si, bx
                add     di, bx

                dec     dx
                jnz     bwd_odd_row

                cld
                pop     es
                pop     ds
            }
        } else {
            /* Even: SI/DI start at LSB of last word (offset copy_bytes-2). */
            word_count = copy_bytes >> 1;
            src = buffer + copy_bytes - 2;
            dst = buffer + adx + copy_bytes - 2;

            __asm {
                push    ds
                push    es
                std

                mov     dx, rows_left
                mov     bx, row_stride
                mov     ax, word_count

                lds     si, dword ptr src
                les     di, dword ptr dst

            bwd_even_row:
                push    si
                push    di

                mov     cx, ax
                rep     movsw

                pop     di
                pop     si

                add     si, bx
                add     di, bx

                dec     dx
                jnz     bwd_even_row

                cld
                pop     es
                pop     ds
            }
        }

        /* Fill exposed strip on the left edge */
        p = buffer;
        for (row = 0; row < row_count; row++) {
            _fmemset(p, sky_color, adx);
            p += SCREEN_WIDTH;
        }
    }
}

/* Fast vertical scroll of back buffer.
   dy > 0: shift content up by dy (camera moved down).
   dy < 0: shift content down by |dy|.
   row_count limits the affected area (e.g. VIEWPORT_H to skip the status bar).
   Forward path: single rep movsw block. Backward path: std + rep movsw from
   the end of the area. Byte counts are always even (row_count*320), so no
   odd-byte handling needed. */
void scroll_buffer_v(int dy, int row_count, Color sky_color) {
    if (dy == 0 || row_count <= 0 || buffer == NULL) return;

    if (dy > 0) {
        int rows_kept = row_count - dy;
        unsigned int word_count;
        unsigned char *src;
        unsigned char *dst;
        if (rows_kept <= 0) {
            _fmemset(buffer, sky_color, (unsigned)row_count * SCREEN_WIDTH);
            return;
        }
        /* rows_kept * 320 bytes is always < 64K for row_count <= 200 */
        word_count = (unsigned int)rows_kept * (SCREEN_WIDTH / 2);
        src = buffer + dy * SCREEN_WIDTH;
        dst = buffer;

        __asm {
            push    ds
            push    es
            cld

            mov     cx, word_count
            lds     si, dword ptr src
            les     di, dword ptr dst

            rep     movsw

            pop     es
            pop     ds
        }

        _fmemset(&buffer[rows_kept * SCREEN_WIDTH], sky_color,
                 (unsigned)dy * SCREEN_WIDTH);
    } else {
        int ady = -dy;
        int rows_kept = row_count - ady;
        unsigned int word_count;
        unsigned char *src;
        unsigned char *dst;
        if (rows_kept <= 0) {
            _fmemset(buffer, sky_color, (unsigned)row_count * SCREEN_WIDTH);
            return;
        }
        word_count = (unsigned int)rows_kept * (SCREEN_WIDTH / 2);
        /* Last word's LSB byte: src ends at rows_kept*320, last word LSB at -2 */
        src = buffer + rows_kept * SCREEN_WIDTH - 2;
        dst = buffer + row_count * SCREEN_WIDTH - 2;

        __asm {
            push    ds
            push    es
            std

            mov     cx, word_count
            lds     si, dword ptr src
            les     di, dword ptr dst

            rep     movsw

            cld
            pop     es
            pop     ds
        }

        _fmemset(buffer, sky_color, (unsigned)ady * SCREEN_WIDTH);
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

