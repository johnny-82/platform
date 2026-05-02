#ifndef VIDEO_H
#define VIDEO_H

/* VGA Mode 13h definitions */
#define SCREEN_WIDTH  320
#define SCREEN_HEIGHT 200

/* Color type - 8-bit value for 256-color palette */
typedef unsigned char Color;

/* Buffer variables accessible from other modules */
extern unsigned char *buffer;
extern unsigned char far *video_mem;
extern int using_buffer;

/* Function declarations */
void set_mode_13h(void);
void set_mode_text(void);
void put_pixel(int x, int y, Color color);
void clear_screen(Color color);
void draw_line(int x1, int y1, int x2, int y2, Color color);
void draw_rect(int x, int y, int w, int h, Color color);
void draw_filled_rect(int x, int y, int w, int h, Color color);

/* Palette control */
void set_palette_entry(int index, int r, int g, int b);
void set_palette_rgb(int index, unsigned char rgb[3]);
void load_grayscale_palette(void);

/* Double buffering */
void init_buffer(void);
void clear_buffer(Color color);
void wait_for_vblank(void);
void flip_buffer(void);
void flip_buffer_dirty(int x1, int y1, int x2, int y2);
void release_buffer(void);

/* Fast scroll: shift back buffer rows. Faster than memmove because
   no overlap check (forward copy is safe in our usage) and uses
   _fmemcpy (rep movsw) instead of rep movsb. row_count rows are
   shifted; exposed strip is filled with sky_color. */
void scroll_buffer_h(int dx, int row_count, Color sky_color);
void scroll_buffer_v(int dy, int row_count, Color sky_color);

/* Bitmap structures and functions */
struct Bitmap {
    unsigned char *data;
    int width;
    int height;
};

struct Animation {
    struct Bitmap frames[8];
    int frame_count;
    int current_frame;
    int frame_delay;
    int frame_timer;
};

/* Bitmap loading and drawing */
struct Bitmap* load_bitmap(const char *filename, int w, int h);
void draw_bitmap(int x, int y, struct Bitmap *bmp);
void draw_bitmap_masked(int x, int y, struct Bitmap *bmp, Color mask);
void free_bitmap(struct Bitmap *bmp);

/* Animation */
struct Animation* create_animation(int frame_count, int delay);
void update_animation(struct Animation *anim);
void draw_animation_frame(int x, int y, struct Animation *anim);
void free_animation(struct Animation *anim);

#endif
