#include <string.h>
#include "popup.h"
#include "video.h"
#include "keyboard.h"

/* Palette indices for popup appearance */
#define POPUP_COLOR_SHADOW  1
#define POPUP_COLOR_BG     63
#define POPUP_COLOR_BORDER 47
#define POPUP_COLOR_TEXT   27
#define POPUP_COLOR_HILITE 31
#define POPUP_COLOR_ARROW  31
#define POPUP_COLOR_TXSHAD  1   /* text shadow (from glyph FONT_PX_SHADOW pixels) */

/* Extra pixels between characters */
#define POPUP_SPACING 1

/* Layout constants */
#define POPUP_PAD_X   8
#define POPUP_PAD_Y   6
#define POPUP_SHADOW  2
#define POPUP_OPT_GAP 2   /* extra pixels between text lines and options */

static Popup popup;

/* Previous key state for edge detection */
static unsigned char prev_key[5];
#define PK_UP    0
#define PK_DOWN  1
#define PK_ENTER 2
#define PK_SPACE 3
#define PK_ESC   4

static void snapshot_keys(void) {
    prev_key[PK_UP]    = (unsigned char)is_key_pressed(KEY_UP);
    prev_key[PK_DOWN]  = (unsigned char)is_key_pressed(KEY_DOWN);
    prev_key[PK_ENTER] = (unsigned char)is_key_pressed(KEY_ENTER);
    prev_key[PK_SPACE] = (unsigned char)is_key_pressed(KEY_SPACE);
    prev_key[PK_ESC]   = (unsigned char)is_key_pressed(KEY_ESC);
}

static int key_just_pressed(int scancode, int idx) {
    int cur = is_key_pressed(scancode);
    int edge = cur && !prev_key[idx];
    prev_key[idx] = (unsigned char)cur;
    return edge;
}

static void calc_layout(BitmapFont *font) {
    int max_w = 0;
    int tw;
    int i;
    int total_h;
    int line_h;

    if (font == NULL) {
        popup.x = 60; popup.y = 60; popup.w = 200; popup.h = 80;
        return;
    }

    line_h = font->glyph_height + font->line_spacing;

    /* Measure widest line */
    for (i = 0; i < popup.line_count; i++) {
        tw = get_text_width(font, popup.lines[i], POPUP_SPACING);
        if (tw > max_w) max_w = tw;
    }
    for (i = 0; i < popup.option_count; i++) {
        /* Account for "> " prefix on options */
        tw = get_text_width(font, popup.options[i], POPUP_SPACING) + get_text_width(font, "> ", POPUP_SPACING);
        if (tw > max_w) max_w = tw;
    }

    popup.w = max_w + POPUP_PAD_X * 2;
    total_h = popup.line_count * line_h;
    if (popup.option_count > 0) {
        total_h += POPUP_OPT_GAP + popup.option_count * line_h;
    }
    popup.h = total_h + POPUP_PAD_Y * 2;

    /* Center on screen */
    popup.x = (SCREEN_WIDTH - popup.w) / 2;
    popup.y = (SCREEN_HEIGHT - popup.h) / 2;
}

void popup_message(const char *line1, const char *line2, const char *line3) {
    memset(&popup, 0, sizeof(popup));
    snapshot_keys();
    popup.active = 1;
    popup.result = -1;
    popup.line_count = 0;

    if (line1 != NULL) {
        strncpy(popup.lines[popup.line_count], line1, POPUP_LINE_LEN - 1);
        popup.line_count++;
    }
    if (line2 != NULL) {
        strncpy(popup.lines[popup.line_count], line2, POPUP_LINE_LEN - 1);
        popup.line_count++;
    }
    if (line3 != NULL) {
        strncpy(popup.lines[popup.line_count], line3, POPUP_LINE_LEN - 1);
        popup.line_count++;
    }
}

void popup_choice(const char *title, const char **options, int option_count) {
    int i;
    memset(&popup, 0, sizeof(popup));
    snapshot_keys();
    popup.active = 1;
    popup.result = -1;
    popup.selected = 0;

    if (title != NULL) {
        strncpy(popup.lines[0], title, POPUP_LINE_LEN - 1);
        popup.line_count = 1;
    }

    if (option_count > POPUP_MAX_OPTIONS) option_count = POPUP_MAX_OPTIONS;
    popup.option_count = option_count;
    for (i = 0; i < option_count; i++) {
        strncpy(popup.options[i], options[i], POPUP_LINE_LEN - 1);
    }
}

int popup_update(void) {
    int up, down, enter, space, esc;

    if (!popup.active) return 0;

    up    = key_just_pressed(KEY_UP,    PK_UP);
    down  = key_just_pressed(KEY_DOWN,  PK_DOWN);
    enter = key_just_pressed(KEY_ENTER, PK_ENTER);
    space = key_just_pressed(KEY_SPACE, PK_SPACE);
    esc   = key_just_pressed(KEY_ESC,   PK_ESC);

    if (popup.option_count == 0) {
        /* Simple message: any confirm key closes */
        if (enter || space || esc) {
            popup.result = 0;
            popup.active = 0;
            return 1;
        }
    } else {
        /* Choice popup: navigate and select */
        if (up && popup.selected > 0) {
            popup.selected--;
        }
        if (down && popup.selected < popup.option_count - 1) {
            popup.selected++;
        }
        if (enter || space) {
            popup.result = popup.selected;
            popup.active = 0;
            return 1;
        }
        if (esc) {
            popup.result = -1;
            popup.active = 0;
            return 1;
        }
    }

    return 0;
}

void popup_draw(unsigned char *buf, BitmapFont *font) {
    int i, tx, ty;
    int line_h;

    if (!popup.active || font == NULL) return;

    /* Calculate layout on every draw (font may not be available at popup_message time) */
    calc_layout(font);

    line_h = font->glyph_height + font->line_spacing;

    /* Shadow */
    draw_filled_rect(popup.x + POPUP_SHADOW, popup.y + POPUP_SHADOW,
                     popup.w, popup.h, POPUP_COLOR_SHADOW);
    /* Background */
    draw_filled_rect(popup.x, popup.y, popup.w, popup.h, POPUP_COLOR_BG);
    /* Border */
    draw_rect(popup.x, popup.y, popup.w, popup.h, POPUP_COLOR_BORDER);

    /* Text lines (centered) */
    ty = popup.y + POPUP_PAD_Y;
    for (i = 0; i < popup.line_count; i++) {
        int tw = get_text_width(font, popup.lines[i], POPUP_SPACING);
        tx = popup.x + (popup.w - tw) / 2;
        draw_font_text(buf, font, tx, ty, popup.lines[i], POPUP_COLOR_TEXT, POPUP_COLOR_TXSHAD, POPUP_SPACING);
        ty += line_h;
    }

    /* Options */
    if (popup.option_count > 0) {
        ty += POPUP_OPT_GAP;
        for (i = 0; i < popup.option_count; i++) {
            unsigned char color = (i == popup.selected) ? POPUP_COLOR_HILITE : POPUP_COLOR_TEXT;
            int arrow_w = get_text_width(font, "> ", POPUP_SPACING);
            int opt_w = get_text_width(font, popup.options[i], POPUP_SPACING);
            int total_w = arrow_w + opt_w;
            tx = popup.x + (popup.w - total_w) / 2;

            if (i == popup.selected) {
                draw_font_text(buf, font, tx, ty, ">", POPUP_COLOR_ARROW, POPUP_COLOR_TXSHAD, POPUP_SPACING);
            }
            draw_font_text(buf, font, tx + arrow_w, ty, popup.options[i], color, POPUP_COLOR_TXSHAD, POPUP_SPACING);
            ty += line_h;
        }
    }
}

int popup_is_active(void) {
    return popup.active;
}

int popup_get_result(void) {
    return popup.result;
}

void popup_close(void) {
    popup.active = 0;
    popup.result = -1;
}

/* Rettangolo occupato sullo schermo, ombra compresa (valido dopo popup_draw). */
void popup_get_rect(int *x, int *y, int *w, int *h) {
    *x = popup.x;
    *y = popup.y;
    *w = popup.w + POPUP_SHADOW;
    *h = popup.h + POPUP_SHADOW;
}
