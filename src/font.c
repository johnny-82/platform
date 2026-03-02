#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "font.h"
#include "video.h"

/* BFNT file header (18 bytes) */
typedef struct {
    char magic[4];              /* "BFNT" */
    unsigned short version;     /* 1 */
    unsigned short glyph_height;
    unsigned short default_width;
    unsigned short char_count;
    unsigned short flags;
    unsigned short line_spacing;
    unsigned short reserved;
} BFNTHeader;

/* Load BFNT font from file */
BitmapFont* load_font(const char *filename) {
    BitmapFont *font;
    BFNTHeader header;
    FILE *fp;
    int i;
    int pixel_count;

    fp = fopen(filename, "rb");
    if (fp == NULL) {
        printf("[ERROR] Could not open font: %s\n", filename);
        return NULL;
    }

    /* Read 18-byte header */
    if (fread(&header, sizeof(BFNTHeader), 1, fp) != 1) {
        printf("[ERROR] Could not read font header: %s\n", filename);
        fclose(fp);
        return NULL;
    }

    /* Validate magic */
    if (header.magic[0] != 'B' || header.magic[1] != 'F' ||
        header.magic[2] != 'N' || header.magic[3] != 'T') {
        printf("[ERROR] Invalid font magic: %.4s (%s)\n", header.magic, filename);
        fclose(fp);
        return NULL;
    }

    if (header.version != 1) {
        printf("[ERROR] Unsupported font version: %d (%s)\n", header.version, filename);
        fclose(fp);
        return NULL;
    }

    /* Allocate font structure */
    font = (BitmapFont *)malloc(sizeof(BitmapFont));
    if (font == NULL) {
        fclose(fp);
        return NULL;
    }

    font->glyph_height = header.glyph_height;
    font->default_width = header.default_width;
    font->glyph_count = header.char_count;
    font->line_spacing = header.line_spacing;
    font->glyphs = NULL;

    if (header.char_count == 0) {
        fclose(fp);
        return font;
    }

    /* Allocate glyph array */
    font->glyphs = (FontGlyph *)malloc(sizeof(FontGlyph) * header.char_count);
    if (font->glyphs == NULL) {
        fclose(fp);
        free(font);
        return NULL;
    }

    /* Read each glyph */
    for (i = 0; i < header.char_count; i++) {
        unsigned long cp;
        unsigned short gw;

        /* Read codepoint (4 bytes) + width (2 bytes) */
        if (fread(&cp, 4, 1, fp) != 1 || fread(&gw, 2, 1, fp) != 1) {
            printf("[ERROR] Could not read glyph %d header\n", i);
            fclose(fp);
            free_font(font);
            return NULL;
        }

        font->glyphs[i].codepoint = cp;
        font->glyphs[i].width = gw;

        /* Read pixel data */
        pixel_count = header.glyph_height * gw;
        if (pixel_count > 0) {
            font->glyphs[i].pixels = (unsigned char *)malloc(pixel_count);
            if (font->glyphs[i].pixels == NULL) {
                fclose(fp);
                free_font(font);
                return NULL;
            }
            if (fread(font->glyphs[i].pixels, 1, pixel_count, fp) != pixel_count) {
                printf("[ERROR] Could not read glyph %d pixels\n", i);
                fclose(fp);
                free_font(font);
                return NULL;
            }
        } else {
            font->glyphs[i].pixels = NULL;
        }
    }

    fclose(fp);

    printf("[OK] Font loaded: %s (%d glyphs, %dpx height)\n",
           filename, header.char_count, header.glyph_height);

    return font;
}

/* Free font and all glyph pixel data */
void free_font(BitmapFont *font) {
    int i;

    if (font == NULL) return;

    if (font->glyphs != NULL) {
        for (i = 0; i < font->glyph_count; i++) {
            if (font->glyphs[i].pixels != NULL) {
                free(font->glyphs[i].pixels);
            }
        }
        free(font->glyphs);
    }

    free(font);
}

/* Find glyph by codepoint (linear scan, fast enough for ASCII 32-126) */
static FontGlyph* find_glyph(BitmapFont *font, unsigned long cp) {
    int i;
    for (i = 0; i < font->glyph_count; i++) {
        if (font->glyphs[i].codepoint == cp) {
            return &font->glyphs[i];
        }
    }
    return NULL;
}

/* Draw text string using bitmap font */
void draw_font_text(unsigned char *buf, BitmapFont *font,
                    int x, int y, const char *text, unsigned char color,
                    unsigned char shadow, int spacing) {
    int cx, row, col;
    int bx, by;
    unsigned char pixel;
    FontGlyph *glyph;

    if (buf == NULL || font == NULL || text == NULL) return;

    cx = x;
    while (*text != '\0') {
        glyph = find_glyph(font, (unsigned long)(unsigned char)*text);
        text++;

        if (glyph == NULL || glyph->pixels == NULL) {
            /* Unknown char: advance by default width */
            cx += font->default_width;
            continue;
        }

        /* Draw glyph pixels */
        for (row = 0; row < font->glyph_height; row++) {
            by = y + row;
            if (by < 0) continue;
            if (by >= SCREEN_HEIGHT) break;

            for (col = 0; col < glyph->width; col++) {
                bx = cx + col;
                if (bx < 0) continue;
                if (bx >= SCREEN_WIDTH) break;

                pixel = glyph->pixels[row * glyph->width + col];
                if (pixel == FONT_PX_BODY) {
                    buf[by * SCREEN_WIDTH + bx] = color;
                } else if (pixel == FONT_PX_SHADOW && shadow != 0) {
                    buf[by * SCREEN_WIDTH + bx] = shadow;
                }
            }
        }

        cx += glyph->width + spacing;
    }
}

/* Calculate total width of text in pixels */
int get_text_width(BitmapFont *font, const char *text, int spacing) {
    int width = 0;
    int count = 0;
    FontGlyph *glyph;

    if (font == NULL || text == NULL) return 0;

    while (*text != '\0') {
        glyph = find_glyph(font, (unsigned long)(unsigned char)*text);
        if (glyph != NULL) {
            width += glyph->width;
        } else {
            width += font->default_width;
        }
        count++;
        text++;
    }

    if (count > 1) width += spacing * (count - 1);

    return width;
}
