#include "video.h"
#include <stdlib.h>
#include <string.h>
#include <dos.h>

/* Video memory address (segment 0xA000, offset 0) */
#define VIDEO_SEG 0xA000
#define VIDEO_OFS 0x0000

/* Double buffering */
static unsigned char *buffer = NULL;
static unsigned char far *video_mem = NULL;
static int buffer_size = SCREEN_WIDTH * SCREEN_HEIGHT;
static int using_buffer = 0;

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
    regs.x.bx = index;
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

/* Copy buffer to screen */
void flip_buffer(void) {
    if (using_buffer && buffer != NULL && video_mem != NULL) {
        memcpy(video_mem, buffer, buffer_size);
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
