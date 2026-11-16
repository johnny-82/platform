#ifndef TILEMAP_H
#define TILEMAP_H

/* Tile attribute bitflags */
#define TILE_SOLID       0x01  /* Full collision block */
#define TILE_PLATFORM    0x02  /* One-way platform (land from above) */
#define TILE_DAMAGE      0x04  /* Damages player */
#define TILE_LADDER      0x08  /* Climbable */
#define TILE_BREAKABLE   0x10  /* Destructible: transitions to break_result tile */
#define TILE_ANIMATED    0x20  /* Cycles through ANIM_FRAME_COUNT consecutive tiles */
#define TILE_FOREGROUND  0x40  /* Draw in front of player */
#define TILE_RESERVED    0x80  /* Future use */

/* TILE_ANIMATED convention:
   Frames are consecutive tiles in the tileset, groups aligned to ANIM_FRAME_COUNT.
   Example with ANIM_FRAME_COUNT=4: tiles 4-7 form one animation group.
   The map always stores the base (first) tile of the group. */
#define ANIM_FRAME_COUNT 4   /* Frames per animation group (must be power of 2) */
#define ANIM_FRAME_MASK  3   /* ANIM_FRAME_COUNT - 1, for masking */
#define ANIM_SPEED       8   /* Game ticks between frame advances */

/* TILE_BREAKABLE: broken tile = original tile_id + BREAK_TILE_OFFSET.
   Draw the "broken" variant at that offset in the tileset.
   Example with offset 4: tile 20 breaks into tile 24. */
#define BREAK_TILE_OFFSET 4

/* Map file header structure (16 bytes) */
typedef struct {
    char magic[4];              /* "TMAP" identifier */
    unsigned short version;     /* Version 1, 2 or 3 */
    unsigned short width;       /* Tiles wide (e.g., 64) */
    unsigned short height;      /* Tiles tall (e.g., 12) */
    unsigned short tile_size;   /* Pixels per tile (16) */
    unsigned short layer_count; /* Number of layers (1 or 2) */
    unsigned short reserved;    /* Padding/future use */
} MapHeader;

/* Single tilemap layer */
typedef struct {
    unsigned char *tile_ids;    /* Array[width*height] of tile indices (0-255) */
    unsigned char *attributes;  /* Array[width*height] of tile attribute flags */
    unsigned char *group_ids;   /* Array[width*height] of break group IDs (v3) */
} TileLayer;

/* Map object entry (14 bytes, matches file format) */
typedef struct {
    unsigned char type;         /* ENT_PLAYER, ENT_ENEMY, ENT_ITEM, etc. */
    unsigned char subtype;      /* Variant */
    unsigned short x;           /* World X in pixels */
    unsigned short y;           /* World Y in pixels */
    short param1;               /* Entity-specific */
    short param2;               /* Entity-specific */
    short param3;               /* Entity-specific */
    unsigned char flags;
    unsigned char reserved;
} MapObject;

#define MAX_MAP_OBJECTS 64

/* Complete tilemap structure */
typedef struct {
    MapHeader header;
    TileLayer layers[2];        /* Support up to 2 layers (background + foreground) */
    unsigned char far *tileset; /* Chunked allocation for tileset (far pointer) */
    int tile_size;              /* Cached tile size in pixels (16) */
    MapObject objects[MAX_MAP_OBJECTS]; /* Object spawn data (v2) */
    int object_count;           /* Number of objects loaded */

    /* Animation state */
    int anim_frame;             /* Current frame offset (0..ANIM_FRAME_COUNT-1) */
    int anim_counter;           /* Ticks since last frame advance */

    /* Break results: for each tile ID, what tile it becomes when broken (0=empty).
       For multi-tile groups, each member maps to its own broken counterpart.
       Typical setup: broken_tile_id = original_tile_id + break_offset. */
    unsigned char break_result[256];

    /* Break group HP: runtime hit points per group ID (1-255).
       Initialized by init_break_groups() from per-cell group_ids.
       group_hp[gid] = number of cells in that group (requires N hits to break).
       0 = group fully broken or unused. */
    unsigned char group_hp[256];

    /* Set to 1 by break_tile_at() so the game loop knows to rebuild the bg */
    int modified;
} Tilemap;

/* Tilemap loading and management */
Tilemap* load_tilemap(const char *map_file, const char *tileset_file);
void free_tilemap(Tilemap *map);

/* Animation: call once per game tick in the main loop */
void update_tilemap_animation(Tilemap *map);

/* Tile mutation: replace tile at (tx,ty) with its break_result entry.
   Sets map->modified = 1 so the game loop can rebuild the background. */
void break_tile_at(Tilemap *map, int layer, int tx, int ty);

/* Convenience: set what tile_id becomes when broken (0 = empty) */
void set_break_result(Tilemap *map, int tile_id, unsigned char result_id);

/* Initialize break group HP from per-cell group_ids on layer 0.
   Counts how many cells belong to each group ID → group_hp[gid] = count. */
void init_break_groups(Tilemap *map);

/* Door helpers: advance tile_id by +step for all cells with matching group_id.
   step = door width in tiles (e.g. 2 for a 2-wide door). */
void advance_door_tiles(Tilemap *map, int layer, unsigned char group_id, int step);

/* Revert tile_id by -step for all cells with matching group_id (close door) */
void revert_door_tiles(Tilemap *map, int layer, unsigned char group_id, int step);

/* Move all tiles with matching group_id by (dx,dy) in tile coordinates.
   Moves tile_ids on specified layer, attributes and group_ids on layer 0. */
void move_group_tiles(Tilemap *map, int layer, unsigned char group_id, int dx, int dy);

/* Rendering */
void draw_tilemap_layer(unsigned char *buf, Tilemap *map, int layer,
                        int cam_x, int cam_y);
void draw_tilemap_tile(unsigned char *buf, Tilemap *map,
                       int tile_id, int screen_x, int screen_y);

/* Draw tile with transparency (pixel 0 = transparent, not drawn).
   Used for foreground layer overlay so BG/sprites show through. */
void draw_tilemap_tile_transparent(unsigned char *buf, Tilemap *map,
                                   int tile_id, int screen_x, int screen_y);

/* Resolve tile_id to current animation frame given attribute byte. */
int tilemap_resolve_anim(Tilemap *map, int tile_id, unsigned char attr);

/* Accesso diretto al tileset per il disegno in Mode X (vx.c). */
unsigned char far *tilemap_tile_ptr(int tile_id);
unsigned int tilemap_row_mask(int tile_id);

/* Redraw only TILE_ANIMATED tiles in the visible area.
   Used after incremental scroll to update animation frames without a full redraw. */
void draw_animated_tiles_only(unsigned char *buf, Tilemap *map, int layer,
                              int cam_x, int cam_y);

/* Draw foreground tiles from a layer, only within a screen rectangle.
   Used to redraw foreground tiles over sprite area (secret passages). */
void draw_fg_over_rect(unsigned char *buf, Tilemap *map, int layer,
                       int cam_x, int cam_y,
                       int rect_x, int rect_y, int rect_w, int rect_h);

/* Draw tiles from a layer only within a screen-space strip/rectangle.
   Used for incremental scrolling (draw newly revealed tiles only). */
void draw_tilemap_strip(unsigned char *buf, Tilemap *map, int layer,
                        int cam_x, int cam_y,
                        int strip_x, int strip_y, int strip_w, int strip_h);

/* Same as draw_tilemap_strip, but only tiles with TILE_FOREGROUND attribute
   are drawn. Used for FG-over-entity passes to avoid covering the player
   with non-foreground tiles like doors and ladders. */
void draw_tilemap_strip_fg_only(unsigned char *buf, Tilemap *map, int layer,
                                int cam_x, int cam_y,
                                int strip_x, int strip_y,
                                int strip_w, int strip_h);

/* Collision detection - tile queries */
int get_tile_at_world(Tilemap *map, int layer, int world_x, int world_y);
unsigned char get_tile_attribute(Tilemap *map, int layer, int world_x, int world_y);

/* Collision detection - sprite rect collision */
int check_tilemap_collision(Tilemap *map, int layer,
                            int x, int y, int w, int h,
                            unsigned char attr_mask);

#endif /* TILEMAP_H */
