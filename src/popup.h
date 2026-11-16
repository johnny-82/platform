#ifndef POPUP_H
#define POPUP_H

#include "font.h"

#define POPUP_MAX_LINES   6
#define POPUP_MAX_OPTIONS 4
#define POPUP_LINE_LEN    36

typedef struct {
    /* Content */
    char lines[POPUP_MAX_LINES][POPUP_LINE_LEN];
    int line_count;

    /* Interactive options (0 = message only, close with any key) */
    char options[POPUP_MAX_OPTIONS][POPUP_LINE_LEN];
    int option_count;
    int selected;           /* highlighted option index */

    /* State */
    int active;             /* 1 = popup visible, game loop paused */
    int result;             /* -1 = waiting, 0..N = option chosen */

    /* Layout (auto-calculated) */
    int x, y, w, h;
} Popup;

/* Show simple message (close with SPACE/ENTER/ESC) */
void popup_message(const char *line1, const char *line2, const char *line3);

/* Show popup with selectable options */
void popup_choice(const char *title,
                  const char **options, int option_count);

/* Update: handle input. Returns 1 if popup was closed this frame. */
int popup_update(void);

/* Render popup onto buffer */
void popup_draw(unsigned char *buf, BitmapFont *font);

/* State queries */
int popup_is_active(void);
int popup_get_result(void);

/* Rettangolo occupato sullo schermo, ombra compresa (dopo popup_draw) */
void popup_get_rect(int *x, int *y, int *w, int *h);

/* Force close */
void popup_close(void);

#endif /* POPUP_H */
