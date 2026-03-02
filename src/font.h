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

/* Glyph pixel conventions:
   0            = transparent (not drawn)
   FONT_PX_BODY (228) = main body, drawn with 'color'
   FONT_PX_SHADOW (15) = shadow, drawn with 'shadow' (skipped if shadow == 0)
*/
#define FONT_PX_BODY   228
#define FONT_PX_SHADOW  15

/* Draw text string using bitmap font.
   spacing = extra pixels between each character (0 = tight)
   shadow  = palette index for shadow pixels (0 = no shadow) */
void draw_font_text(unsigned char *buf, BitmapFont *font,
                    int x, int y, const char *text, unsigned char color,
                    unsigned char shadow, int spacing);

/* Calculate total width of text string in pixels */
int get_text_width(BitmapFont *font, const char *text, int spacing);

#endif /* FONT_H */
