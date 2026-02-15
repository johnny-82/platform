#ifndef FONT_H
#define FONT_H

/* Single glyph in bitmap font */
typedef struct {
    unsigned long codepoint;   /* Unicode codepoint (ASCII 32-126 typical) */
    unsigned short width;      /* Glyph width in pixels */
    unsigned char *pixels;     /* height * width bytes, palette indices */
} FontGlyph;

/* Bitmap font loaded from .fnt (BFNT format) */
typedef struct {
    unsigned short glyph_height;   /* Height of all glyphs */
    unsigned short default_width;  /* Default glyph width */
    unsigned short glyph_count;    /* Number of glyphs in font */
    unsigned short line_spacing;   /* Pixels between lines */
    FontGlyph *glyphs;            /* Array of glyph_count glyphs */
} BitmapFont;

/* Load BFNT font from file */
BitmapFont* load_font(const char *filename);

/* Free font and all glyph data */
void free_font(BitmapFont *font);

/* Draw text string using bitmap font.
   Glyph pixels: 0 = transparent (not drawn), nonzero = replaced with color */
void draw_font_text(unsigned char *buf, BitmapFont *font,
                    int x, int y, const char *text, unsigned char color);

/* Calculate total width of text string in pixels */
int get_text_width(BitmapFont *font, const char *text);

#endif /* FONT_H */
