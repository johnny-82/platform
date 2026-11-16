#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "tilemap.h"
#include "video.h"

/* Tileset in 8 x 8KB chunks (near heap, compatible with fread) */
#define TILESET_CHUNK_SIZE 8192
#define TILESET_CHUNK_COUNT 8
/* Bit-shift constants for fast chunk indexing (no division!) */
#define TILESET_SHIFT 13        /* 8192 = 2^13 */
#define TILESET_MASK  0x1FFF    /* 8192 - 1 */

static unsigned char far *tileset_chunks[TILESET_CHUNK_COUNT];

/* Pre-computed row masks for transparent tile drawing.
   Bit N set = row N of tile has at least one non-zero pixel. */
static unsigned int tile_row_masks[256];

/* Load tilemap from MAP file and tileset from RAW file */
Tilemap* load_tilemap(const char *map_file, const char *tileset_file) {
    Tilemap *map;
    FILE *fp;
    int i;
    long total_read;  /* Use long to avoid 16-bit int overflow */
    int map_size;
    int to_read, bytes_read;
    MapHeader header;

    /* Allocate tilemap structure */
    map = (Tilemap *)malloc(sizeof(Tilemap));
    if (map == NULL) {
        printf("[ERROR] Could not allocate tilemap structure\n");
        return NULL;
    }

    /* Load MAP file */
    fp = fopen(map_file, "rb");
    if (fp == NULL) {
        printf("[ERROR] Could not open map file: %s\n", map_file);
        free(map);
        return NULL;
    }

    /* Read header */
    if (fread(&header, sizeof(MapHeader), 1, fp) != 1) {
        printf("[ERROR] Could not read map header\n");
        fclose(fp);
        free(map);
        return NULL;
    }

    /* Validate header */
    if (header.magic[0] != 'T' || header.magic[1] != 'M' ||
        header.magic[2] != 'A' || header.magic[3] != 'P') {
        printf("[ERROR] Invalid map magic: %.4s\n", header.magic);
        fclose(fp);
        free(map);
        return NULL;
    }

    if (header.version != 1 && header.version != 2 && header.version != 3) {
        printf("[ERROR] Unsupported map version: %d\n", header.version);
        fclose(fp);
        free(map);
        return NULL;
    }

    /* Copy header */
    memcpy(&map->header, &header, sizeof(MapHeader));
    map->tile_size = header.tile_size;

    /* Initialize animation and break state */
    map->anim_frame   = 0;
    map->anim_counter = 0;
    map->modified     = 0;
    memset(map->break_result, 0, sizeof(map->break_result));
    memset(map->group_hp,     0, sizeof(map->group_hp));

    /* Allocate layer data */
    map_size = header.width * header.height;

    for (i = 0; i < header.layer_count; i++) {
        /* Allocate tile IDs */
        map->layers[i].tile_ids = (unsigned char *)malloc(map_size);
        if (map->layers[i].tile_ids == NULL) {
            printf("[ERROR] Could not allocate layer %d tile IDs\n", i);
            fclose(fp);
            free(map);
            return NULL;
        }

        /* Allocate attributes */
        map->layers[i].attributes = (unsigned char *)malloc(map_size);
        if (map->layers[i].attributes == NULL) {
            printf("[ERROR] Could not allocate layer %d attributes\n", i);
            free(map->layers[i].tile_ids);
            fclose(fp);
            free(map);
            return NULL;
        }

        /* Allocate group_ids */
        map->layers[i].group_ids = (unsigned char *)malloc(map_size);
        if (map->layers[i].group_ids == NULL) {
            printf("[ERROR] Could not allocate layer %d group_ids\n", i);
            free(map->layers[i].attributes);
            free(map->layers[i].tile_ids);
            fclose(fp);
            free(map);
            return NULL;
        }

        /* Read layer data */
        if (fread(map->layers[i].tile_ids, 1, map_size, fp) != map_size) {
            printf("[ERROR] Could not read layer %d tile IDs\n", i);
            fclose(fp);
            free(map);
            return NULL;
        }

        if (fread(map->layers[i].attributes, 1, map_size, fp) != map_size) {
            printf("[ERROR] Could not read layer %d attributes\n", i);
            fclose(fp);
            free(map);
            return NULL;
        }

        /* Read group_ids for layer 0 (v3), or zero-fill */
        if (header.version >= 3 && i == 0) {
            if (fread(map->layers[i].group_ids, 1, map_size, fp) != map_size) {
                printf("[ERROR] Could not read layer %d group_ids\n", i);
                fclose(fp);
                free(map);
                return NULL;
            }
        } else {
            memset(map->layers[i].group_ids, 0, map_size);
        }

    }

    /* Read objects section (v2) */
    map->object_count = 0;
    if (header.version >= 2) {
        unsigned short obj_count;
        if (fread(&obj_count, 2, 1, fp) == 1 && obj_count > 0) {
            if (obj_count > MAX_MAP_OBJECTS) obj_count = MAX_MAP_OBJECTS;
            if (fread(map->objects, 14, obj_count, fp) == obj_count) {
                map->object_count = obj_count;
            }
        }
    }

    fclose(fp);

    /* Allocate tileset in 8 x 8KB chunks (near heap, works with fread) */
    for (i = 0; i < TILESET_CHUNK_COUNT; i++) {
        tileset_chunks[i] = (unsigned char far *)malloc(TILESET_CHUNK_SIZE);
        if (tileset_chunks[i] == NULL) {
            printf("[ERROR] Could not allocate tileset chunk %d\n", i);
            free_tilemap(map);
            return NULL;
        }
    }

    fp = fopen(tileset_file, "rb");
    if (fp == NULL) fp = fopen("ASSETS\\TILESET.RAW", "rb");
    if (fp == NULL) fp = fopen("ASSETS/TILESET.RAW", "rb");
    if (fp == NULL) {
        printf("Could not open tileset file\n");
        free_tilemap(map);
        return NULL;
    }

    /* Read tileset chunk by chunk */
    total_read = 0;
    for (i = 0; i < TILESET_CHUNK_COUNT && total_read < 65536L; i++) {
        to_read = TILESET_CHUNK_SIZE;
        if ((long)to_read > 65536L - total_read) {
            to_read = (int)(65536L - total_read);
        }
        bytes_read = fread(tileset_chunks[i], 1, to_read, fp);
        if (bytes_read <= 0) break;
        total_read += bytes_read;
    }
    fclose(fp);

    map->tileset = tileset_chunks[0];

    /* Pre-compute row masks for fast transparent tile drawing */
    {
        int tile, row, col;
        unsigned long soff;
        unsigned char far *sp;

        memset(tile_row_masks, 0, sizeof(tile_row_masks));

        for (tile = 1; tile < 256; tile++) {
            int base_x = (tile & 0x0F) << 4;  /* * 16 */
            int base_y = (tile >> 4) << 4;
            for (row = 0; row < 16; row++) {
                soff = ((unsigned long)(base_y + row) << 8) + base_x;
                sp = tileset_chunks[soff >> TILESET_SHIFT]
                     + (unsigned int)(soff & TILESET_MASK);
                for (col = 0; col < 16; col++) {
                    if (sp[col] != 0) {
                        tile_row_masks[tile] |= (1u << row);
                        break;
                    }
                }
            }
        }
    }

    return map;
}

/* Free tilemap and all allocated memory */
void free_tilemap(Tilemap *map) {
    int i;

    if (map == NULL) return;

    /* Free layers */
    for (i = 0; i < 2; i++) {
        if (map->layers[i].tile_ids != NULL) {
            free(map->layers[i].tile_ids);
        }
        if (map->layers[i].attributes != NULL) {
            free(map->layers[i].attributes);
        }
        if (map->layers[i].group_ids != NULL) {
            free(map->layers[i].group_ids);
        }
    }

    /* Free tileset chunks */
    for (i = 0; i < TILESET_CHUNK_COUNT; i++) {
        if (tileset_chunks[i] != NULL) {
            free(tileset_chunks[i]);
            tileset_chunks[i] = NULL;
        }
    }

    /* Free map structure */
    free(map);
}

/* Advance tile animation by one tick */
void update_tilemap_animation(Tilemap *map) {
    if (map == NULL) return;
    map->anim_counter++;
    if (map->anim_counter >= ANIM_SPEED) {
        map->anim_counter = 0;
        map->anim_frame = (map->anim_frame + 1) & ANIM_FRAME_MASK;
    }
}

/* Internal: break a single cell without triggering group scan */
static void break_cell(Tilemap *map, int layer, int idx) {
    unsigned char old_id = map->layers[layer].tile_ids[idx];
    map->layers[layer].tile_ids[idx]   = map->break_result[old_id];
    map->layers[layer].attributes[idx] = 0;  /* broken cell: no physics */
}

/* Break tile at grid (tx, ty).
   If the cell has a per-cell group_id > 0, ALL cells with that group_id
   are broken simultaneously (used when group_hp reaches 0).
   If group_id == 0, breaks immediately (standalone tile). */
void break_tile_at(Tilemap *map, int layer, int tx, int ty) {
    int idx, map_size, i;
    unsigned char old_id, gid;

    if (map == NULL) return;
    if (tx < 0 || ty < 0 || tx >= map->header.width || ty >= map->header.height) return;
    if (layer >= map->header.layer_count) return;

    idx    = ty * map->header.width + tx;
    old_id = map->layers[layer].tile_ids[idx];
    if (old_id == 0) return;  /* already empty */

    gid = map->layers[0].group_ids[idx];

    /* Break the hit tile */
    break_cell(map, layer, idx);

    /* If part of a per-cell group, break all cells with the same group_id */
    if (gid > 0) {
        map_size = map->header.width * map->header.height;
        for (i = 0; i < map_size; i++) {
            if (i != idx && map->layers[0].group_ids[i] == gid) {
                /* Break on whichever layer has a tile */
                if (map->header.layer_count >= 2 &&
                    map->layers[1].tile_ids[i] != 0)
                    break_cell(map, 1, i);
                else if (map->layers[0].tile_ids[i] != 0)
                    break_cell(map, 0, i);
                /* Clear the attribute so it's no longer breakable */
                map->layers[0].attributes[i] = 0;
            }
        }
    }

    map->modified = 1;
}

/* Set break_result entry for one tile */
void set_break_result(Tilemap *map, int tile_id, unsigned char result_id) {
    if (map == NULL || tile_id < 0 || tile_id > 255) return;
    map->break_result[tile_id] = result_id;
}

/* Initialize break group HP from per-cell group_ids on layer 0.
   First propagates TILE_BREAKABLE + TILE_SOLID to ALL cells in a group
   if at least one cell has TILE_BREAKABLE, then counts total cells per group.
   Also configures break_result for newly-propagated cells. */
void init_break_groups(Tilemap *map) {
    int i, map_size;
    unsigned char group_has_break[256];  /* 1 if any cell in group is BREAKABLE */
    if (map == NULL) return;
    memset(map->group_hp, 0, sizeof(map->group_hp));
    memset(group_has_break, 0, sizeof(group_has_break));
    map_size = map->header.width * map->header.height;

    /* Pass 1: find which groups contain at least one BREAKABLE cell */
    for (i = 0; i < map_size; i++) {
        unsigned char gid = map->layers[0].group_ids[i];
        if (gid > 0 && (map->layers[0].attributes[i] & TILE_BREAKABLE))
            group_has_break[gid] = 1;
    }

    /* Pass 2: propagate BREAKABLE+SOLID to all cells in breakable groups,
       configure break_result, and count total cells for HP */
    for (i = 0; i < map_size; i++) {
        unsigned char gid = map->layers[0].group_ids[i];
        unsigned char tid;
        if (gid == 0 || !group_has_break[gid]) continue;

        /* Ensure this cell has BREAKABLE (platform-like, not solid) */
        map->layers[0].attributes[i] |= TILE_BREAKABLE;

        /* Configure break_result if not already set */
        tid = (map->header.layer_count >= 2 && map->layers[1].tile_ids[i] != 0)
              ? map->layers[1].tile_ids[i]
              : map->layers[0].tile_ids[i];
        if (tid != 0 && map->break_result[tid] == 0) {
            if (tid + BREAK_TILE_OFFSET <= 255)
                map->break_result[tid] = tid + BREAK_TILE_OFFSET;
        }

        if (map->group_hp[gid] < 255)
            map->group_hp[gid]++;
    }
}

/* Advance tile_id by +step for all layer-0 cells with matching group_id.
   step = door width in tiles (e.g. 2 for a 2-wide door).
   Used for door opening animation (one step per call). */
void advance_door_tiles(Tilemap *map, int layer, unsigned char group_id, int step) {
    int i, map_size;
    if (map == NULL || group_id == 0 || step < 1) return;
    if (layer < 0 || layer >= map->header.layer_count) return;
    map_size = map->header.width * map->header.height;
    for (i = 0; i < map_size; i++) {
        /* Always use layer 0 group_ids as index (group_ids only stored on BG) */
        if (map->layers[0].group_ids[i] == group_id) {
            if (map->layers[layer].tile_ids[i] + step <= 255)
                map->layers[layer].tile_ids[i] += step;
        }
    }
    map->modified = 1;
}

/* Move all tiles with matching group_id by (dx,dy) in tile coordinates.
   2-pass: collect, clear old, write new. Max 16 tiles per group. */
void move_group_tiles(Tilemap *map, int layer, unsigned char group_id, int dx, int dy) {
    int i, n, map_size, width;
    int positions[16];   /* indices of matching cells */
    unsigned char tids[16];
    unsigned char attrs[16];
    if (map == NULL || group_id == 0) return;
    if (layer < 0 || layer >= map->header.layer_count) return;

    width = map->header.width;
    map_size = width * map->header.height;
    n = 0;

    /* Pass 1: collect all cells in group */
    for (i = 0; i < map_size && n < 16; i++) {
        if (map->layers[0].group_ids[i] == group_id) {
            positions[n] = i;
            tids[n] = map->layers[layer].tile_ids[i];
            attrs[n] = map->layers[0].attributes[i];
            n++;
        }
    }

    /* Pass 2: clear old positions */
    for (i = 0; i < n; i++) {
        map->layers[layer].tile_ids[positions[i]] = 0;
        map->layers[0].attributes[positions[i]] = 0;
        map->layers[0].group_ids[positions[i]] = 0;
    }

    /* Pass 3: write at new positions */
    for (i = 0; i < n; i++) {
        int old_tx = positions[i] % width;
        int old_ty = positions[i] / width;
        int new_tx = old_tx + dx;
        int new_ty = old_ty + dy;
        int new_idx;
        if (new_tx < 0 || new_tx >= width ||
            new_ty < 0 || new_ty >= map->header.height) continue;
        new_idx = new_ty * width + new_tx;
        map->layers[layer].tile_ids[new_idx] = tids[i];
        map->layers[0].attributes[new_idx] = attrs[i];
        map->layers[0].group_ids[new_idx] = group_id;
    }

    map->modified = 1;
}

/* Revert tile_id by -step for all cells with matching group_id (close door).
   Mirror of advance_door_tiles. */
void revert_door_tiles(Tilemap *map, int layer, unsigned char group_id, int step) {
    int i, map_size;
    if (map == NULL || group_id == 0 || step < 1) return;
    if (layer < 0 || layer >= map->header.layer_count) return;
    map_size = map->header.width * map->header.height;
    for (i = 0; i < map_size; i++) {
        /* Always use layer 0 group_ids as index (group_ids only stored on BG) */
        if (map->layers[0].group_ids[i] == group_id) {
            if (map->layers[layer].tile_ids[i] >= step)
                map->layers[layer].tile_ids[i] -= step;
        }
    }
    map->modified = 1;
}


/* Resolve animated tile: returns the actual tile_id to draw this frame.
   Inline helper used by all rendering paths. */
static int resolve_anim(Tilemap *map, int tile_id, unsigned char attr) {
    if ((attr & TILE_ANIMATED) && tile_id >= ANIM_FRAME_COUNT) {
        return (tile_id & ~ANIM_FRAME_MASK) | map->anim_frame;
    }
    return tile_id;
}

/* Public wrapper for use by other translation units (e.g. entity.c). */
int tilemap_resolve_anim(Tilemap *map, int tile_id, unsigned char attr) {
    return resolve_anim(map, tile_id, attr);
}

/* Draw single tile to buffer at screen coordinates */
void draw_tilemap_tile(unsigned char *buf, Tilemap *map,
                       int tile_id, int screen_x, int screen_y) {
    int tile_size = map->tile_size;
    int src_x, src_y;
    int draw_w, draw_h, dst_x, dst_y;
    int row;
    unsigned long src_offset;
    int dst_offset;
    unsigned char far *src_ptr;

    if (tile_id == 0) return;  /* Skip empty tiles */

    /* Calculate source position in tileset (16 tiles per row, 256px wide) */
    /* Use bitwise ops: tile_id & 0x0F = % 16, tile_id >> 4 = / 16 */
    src_x = (tile_id & 0x0F) * tile_size;
    src_y = (tile_id >> 4) * tile_size;

    /* Clip to screen bounds */
    draw_w = tile_size;
    draw_h = tile_size;
    dst_x = screen_x;
    dst_y = screen_y;

    if (dst_x < 0) {
        src_x -= dst_x;
        draw_w += dst_x;
        dst_x = 0;
    }
    if (dst_y < 0) {
        src_y -= dst_y;
        draw_h += dst_y;
        dst_y = 0;
    }
    if (dst_x + draw_w > 320) {
        draw_w = 320 - dst_x;
    }
    if (dst_y + draw_h > 200) {
        draw_h = 200 - dst_y;
    }

    if (draw_w <= 0 || draw_h <= 0) return;  /* Completely off-screen */

    /* Blit tile row by row — bit-shift chunk lookup (no division) */
    for (row = 0; row < draw_h; row++) {
        /* Source: tileset is 256px wide, use shift instead of multiply */
        src_offset = ((unsigned long)(src_y + row) << 8) + src_x;
        dst_offset = ((dst_y + row) * 320) + dst_x;

        /* Fast chunk lookup: shift + mask instead of / and % */
        src_ptr = tileset_chunks[src_offset >> TILESET_SHIFT]
                  + (unsigned int)(src_offset & TILESET_MASK);

        /* Copy tile row from far tileset to buffer */
        _fmemcpy(&buf[dst_offset], src_ptr, draw_w);
    }
}

/* Draw single tile with transparency (pixel 0 = skip).
   Used for foreground layer so BG and sprites show through.
   Optimized: pre-computed row masks skip empty rows,
   near-buffer copy avoids repeated far pointer access. */
void draw_tilemap_tile_transparent(unsigned char *buf, Tilemap *map,
                                   int tile_id, int screen_x, int screen_y) {
    int tile_size = map->tile_size;
    int src_x, src_y;
    int draw_w, draw_h, dst_x, dst_y;
    int row, col;
    unsigned long src_offset;
    unsigned char far *src_ptr;
    unsigned char *dst_ptr;
    unsigned char pixel;
    unsigned int rmask;
    int tile_row_start;  /* first tile-internal row after clipping */
    unsigned char row_buf[16]; /* near buffer for one tile row */

    if (tile_id == 0) return;

    /* Quick check: tile entirely transparent in tileset? */
    rmask = tile_row_masks[tile_id];
    if (rmask == 0) return;

    src_x = (tile_id & 0x0F) * tile_size;
    src_y = (tile_id >> 4) * tile_size;

    draw_w = tile_size;
    draw_h = tile_size;
    dst_x = screen_x;
    dst_y = screen_y;
    tile_row_start = 0;

    if (dst_x < 0) { src_x -= dst_x; draw_w += dst_x; dst_x = 0; }
    if (dst_y < 0) { tile_row_start = -screen_y; src_y -= dst_y; draw_h += dst_y; dst_y = 0; }
    if (dst_x + draw_w > 320) draw_w = 320 - dst_x;
    if (dst_y + draw_h > 200) draw_h = 200 - dst_y;
    if (draw_w <= 0 || draw_h <= 0) return;

    /* Shift mask to skip already-clipped top rows */
    rmask >>= tile_row_start;

    for (row = 0; row < draw_h; row++) {
        /* Skip rows with no non-zero pixels (pre-computed) */
        if (!(rmask & (1u << row))) continue;

        src_offset = ((unsigned long)(src_y + row) << 8) + src_x;
        src_ptr = tileset_chunks[src_offset >> TILESET_SHIFT]
                  + (unsigned int)(src_offset & TILESET_MASK);

        /* Copy tile row from far tileset to near stack buffer */
        _fmemcpy(row_buf, src_ptr, draw_w);

        /* Process from near memory - no segment override per pixel */
        dst_ptr = &buf[(dst_y + row) * 320 + dst_x];
        for (col = 0; col < draw_w; col++) {
            pixel = row_buf[col];
            if (pixel != 0) {
                dst_ptr[col] = pixel;
            }
        }
    }
}

/* Render tilemap layer to buffer with camera offset */
void draw_tilemap_layer(unsigned char *buf, Tilemap *map, int layer,
                        int cam_x, int cam_y) {
    int tile_size = map->tile_size;
    int width = map->header.width;
    int height = map->header.height;
    int screen_w = 320;
    int screen_h = 200;

    int start_tx, start_ty, end_tx, end_ty;
    int tx, ty, tile_idx, tile_id;
    int screen_x, screen_y;
    unsigned char *tile_ids;
    unsigned char *base_attrs;  /* layer-0 master attributes (editor stores all flags here) */

    if (layer >= map->header.layer_count) return;

    /* Calculate visible tile range */
    start_tx = cam_x / tile_size;
    start_ty = cam_y / tile_size;
    end_tx = (cam_x + screen_w + tile_size - 1) / tile_size;
    end_ty = (cam_y + screen_h + tile_size - 1) / tile_size;

    /* Clamp to map bounds */
    if (start_tx < 0) start_tx = 0;
    if (start_ty < 0) start_ty = 0;
    if (end_tx > width) end_tx = width;
    if (end_ty > height) end_ty = height;

    tile_ids   = map->layers[layer].tile_ids;
    base_attrs = map->layers[0].attributes;  /* always layer 0: editor stores all attrs here */

    /* Render only visible tiles */
    for (ty = start_ty; ty < end_ty; ty++) {
        for (tx = start_tx; tx < end_tx; tx++) {
            tile_idx = ty * width + tx;
            tile_id = tile_ids[tile_idx];

            if (tile_id == 0) continue;  /* Skip empty tiles */

            /* Resolve animation frame */
            tile_id = resolve_anim(map, tile_id, base_attrs[tile_idx]);

            /* Screen position (relative to camera) */
            screen_x = (tx * tile_size) - cam_x;
            screen_y = (ty * tile_size) - cam_y;

            if (layer >= 1) {
                draw_tilemap_tile_transparent(buf, map, tile_id, screen_x, screen_y);
            } else {
                draw_tilemap_tile(buf, map, tile_id, screen_x, screen_y);
            }
        }
    }
}

/* Redraw only TILE_ANIMATED tiles in the visible area.
   Much cheaper than a full layer redraw: skips all non-animated tiles. */
void draw_animated_tiles_only(unsigned char *buf, Tilemap *map, int layer,
                              int cam_x, int cam_y) {
    int tile_size = map->tile_size;
    int width = map->header.width;
    int height = map->header.height;
    int start_tx, start_ty, end_tx, end_ty;
    int tx, ty, tile_idx, tile_id;
    int screen_x, screen_y;
    unsigned char *tile_ids;
    unsigned char *base_attrs;

    if (layer >= map->header.layer_count) return;

    start_tx = cam_x / tile_size;
    start_ty = cam_y / tile_size;
    end_tx = (cam_x + 320 + tile_size - 1) / tile_size;
    end_ty = (cam_y + 200 + tile_size - 1) / tile_size;

    if (start_tx < 0) start_tx = 0;
    if (start_ty < 0) start_ty = 0;
    if (end_tx > width) end_tx = width;
    if (end_ty > height) end_ty = height;

    tile_ids   = map->layers[layer].tile_ids;
    base_attrs = map->layers[0].attributes;

    for (ty = start_ty; ty < end_ty; ty++) {
        for (tx = start_tx; tx < end_tx; tx++) {
            tile_idx = ty * width + tx;
            if (!(base_attrs[tile_idx] & TILE_ANIMATED)) continue;

            tile_id = tile_ids[tile_idx];
            if (tile_id == 0) continue;

            tile_id = resolve_anim(map, tile_id, base_attrs[tile_idx]);

            screen_x = (tx * tile_size) - cam_x;
            screen_y = (ty * tile_size) - cam_y;

            if (layer >= 1)
                draw_tilemap_tile_transparent(buf, map, tile_id, screen_x, screen_y);
            else
                draw_tilemap_tile(buf, map, tile_id, screen_x, screen_y);
        }
    }
}

/* Get tile ID at world coordinates */
int get_tile_at_world(Tilemap *map, int layer, int world_x, int world_y) {
    int tile_size = map->tile_size;
    int width = map->header.width;
    int height = map->header.height;
    int tx, ty, tile_idx;

    tx = world_x / tile_size;
    ty = world_y / tile_size;

    if (tx < 0 || ty < 0 || tx >= width || ty >= height) {
        return 0;  /* Out of bounds */
    }

    if (layer >= map->header.layer_count) {
        return 0;
    }

    tile_idx = ty * width + tx;
    return map->layers[layer].tile_ids[tile_idx];
}

/* Get tile attribute flags at world coordinates */
unsigned char get_tile_attribute(Tilemap *map, int layer, int world_x, int world_y) {
    int tile_size = map->tile_size;
    int width = map->header.width;
    int height = map->header.height;
    int tx, ty, tile_idx;

    tx = world_x / tile_size;
    ty = world_y / tile_size;

    if (tx < 0 || ty < 0 || tx >= width || ty >= height) {
        return 0;  /* Out of bounds */
    }

    if (layer >= map->header.layer_count) {
        return 0;
    }

    tile_idx = ty * width + tx;
    return map->layers[layer].attributes[tile_idx];
}

/* Check collision between sprite rect and tiles with given attributes */
int check_tilemap_collision(Tilemap *map, int layer,
                            int x, int y, int w, int h,
                            unsigned char attr_mask) {
    int tile_size = map->tile_size;
    int width = map->header.width;
    int height = map->header.height;

    int left_tx, right_tx, top_ty, bottom_ty;
    int tx, ty, tile_idx;
    unsigned char attr;

    /* Get tile corners of sprite rect */
    left_tx = x / tile_size;
    right_tx = (x + w - 1) / tile_size;
    top_ty = y / tile_size;
    bottom_ty = (y + h - 1) / tile_size;

    /* Check all tiles overlapping the rect */
    for (ty = top_ty; ty <= bottom_ty; ty++) {
        for (tx = left_tx; tx <= right_tx; tx++) {
            /* Bounds check */
            if (tx < 0 || ty < 0 || tx >= width || ty >= height) {
                continue;
            }

            if (layer >= map->header.layer_count) {
                continue;
            }

            tile_idx = ty * width + tx;
            attr = map->layers[layer].attributes[tile_idx];

            /* Check if tile has any of the requested attributes */
            if (attr & attr_mask) {
                return 1;  /* Collision detected */
            }
        }
    }

    return 0;  /* No collision */
}

/* Draw foreground tiles from a layer, only within a screen rectangle.
   Iterates only over tiles that overlap the given rect (max 3x3 tiles for a 32x32 sprite).
   Used after drawing a sprite to let foreground tiles cover it. */
void draw_fg_over_rect(unsigned char *buf, Tilemap *map, int layer,
                       int cam_x, int cam_y,
                       int rect_x, int rect_y, int rect_w, int rect_h) {
    int tile_size = map->tile_size;
    int width = map->header.width;
    int height = map->header.height;
    int start_tx, start_ty, end_tx, end_ty;
    int tx, ty, tile_idx, tile_id;
    int screen_x, screen_y;
    unsigned char *tile_ids;

    if (layer >= map->header.layer_count) return;

    /* Convert screen rect to world coords, then to tile range */
    start_tx = (cam_x + rect_x) / tile_size;
    start_ty = (cam_y + rect_y) / tile_size;
    end_tx = (cam_x + rect_x + rect_w + tile_size - 1) / tile_size;
    end_ty = (cam_y + rect_y + rect_h + tile_size - 1) / tile_size;

    /* Clamp to map bounds */
    if (start_tx < 0) start_tx = 0;
    if (start_ty < 0) start_ty = 0;
    if (end_tx > width) end_tx = width;
    if (end_ty > height) end_ty = height;

    tile_ids = map->layers[layer].tile_ids;

    for (ty = start_ty; ty < end_ty; ty++) {
        for (tx = start_tx; tx < end_tx; tx++) {
            unsigned char attr0;
            tile_idx = ty * width + tx;
            tile_id = tile_ids[tile_idx];

            if (tile_id == 0) continue;

            /* All attribute flags live on layer 0 (master) */
            attr0 = map->layers[0].attributes[tile_idx];
            if (!(attr0 & TILE_FOREGROUND)) continue;

            tile_id  = resolve_anim(map, tile_id, attr0);
            screen_x = (tx * tile_size) - cam_x;
            screen_y = (ty * tile_size) - cam_y;

            draw_tilemap_tile_transparent(buf, map, tile_id, screen_x, screen_y);
        }
    }
}

/* Draw tiles from a layer only within a screen-space strip/rectangle.
   Used for incremental scrolling: draws ONLY the pixels inside the strip,
   clipping each tile to the strip bounds. For a 2px scroll, this draws
   2px-wide slivers instead of full 16x16 tiles (8x less work).

   attr_filter: when non-zero, only tiles whose layer-0 attribute byte has
   ALL bits in attr_filter set are drawn. Pass 0 to disable filtering. */
static void draw_tilemap_strip_inner(unsigned char *buf, Tilemap *map, int layer,
                                     int cam_x, int cam_y,
                                     int strip_x, int strip_y,
                                     int strip_w, int strip_h,
                                     unsigned char attr_filter) {
    int tile_size = map->tile_size;
    int width = map->header.width;
    int height = map->header.height;
    int start_tx, start_ty, end_tx, end_ty;
    int tx, ty, tile_idx, tile_id;
    int screen_x, screen_y;
    unsigned char *tile_ids;
    unsigned char *base_attrs;
    int is_fg;

    /* Strip clip bounds (clamped to screen) */
    int clip_x1 = strip_x;
    int clip_y1 = strip_y;
    int clip_x2 = strip_x + strip_w;
    int clip_y2 = strip_y + strip_h;

    if (layer >= map->header.layer_count) return;

    if (clip_x1 < 0) clip_x1 = 0;
    if (clip_y1 < 0) clip_y1 = 0;
    if (clip_x2 > 320) clip_x2 = 320;
    if (clip_y2 > 200) clip_y2 = 200;
    if (clip_x1 >= clip_x2 || clip_y1 >= clip_y2) return;

    /* Convert screen strip to world coords, then to tile range */
    start_tx = (cam_x + strip_x) / tile_size;
    start_ty = (cam_y + strip_y) / tile_size;
    end_tx = (cam_x + strip_x + strip_w + tile_size - 1) / tile_size;
    end_ty = (cam_y + strip_y + strip_h + tile_size - 1) / tile_size;

    /* Clamp to map bounds */
    if (start_tx < 0) start_tx = 0;
    if (start_ty < 0) start_ty = 0;
    if (end_tx > width) end_tx = width;
    if (end_ty > height) end_ty = height;

    tile_ids   = map->layers[layer].tile_ids;
    base_attrs = map->layers[0].attributes;
    is_fg = (layer >= 1);

    for (ty = start_ty; ty < end_ty; ty++) {
        for (tx = start_tx; tx < end_tx; tx++) {
            /* Tile source in tileset */
            int src_x, src_y;
            /* Clipped draw region on screen */
            int dx1, dy1, dx2, dy2, dw, dh;
            int row;
            unsigned long src_offset;
            unsigned char far *src_ptr;
            unsigned char attr0;

            tile_idx = ty * width + tx;
            tile_id = tile_ids[tile_idx];
            if (tile_id == 0) continue;

            attr0 = base_attrs[tile_idx];
            if (attr_filter && !(attr0 & attr_filter)) continue;

            /* Resolve animation frame (attributes always from layer 0) */
            tile_id = resolve_anim(map, tile_id, attr0);

            screen_x = (tx * tile_size) - cam_x;
            screen_y = (ty * tile_size) - cam_y;

            /* Intersect tile rect with strip clip bounds */
            dx1 = (screen_x > clip_x1) ? screen_x : clip_x1;
            dy1 = (screen_y > clip_y1) ? screen_y : clip_y1;
            dx2 = (screen_x + tile_size < clip_x2) ? screen_x + tile_size : clip_x2;
            dy2 = (screen_y + tile_size < clip_y2) ? screen_y + tile_size : clip_y2;

            dw = dx2 - dx1;
            dh = dy2 - dy1;
            if (dw <= 0 || dh <= 0) continue;

            /* Source offset within tile */
            src_x = (tile_id & 0x0F) * tile_size + (dx1 - screen_x);
            src_y = (tile_id >> 4) * tile_size + (dy1 - screen_y);

            if (is_fg) {
                /* Transparent draw clipped to strip */
                unsigned int rmask = tile_row_masks[tile_id];
                int tile_row_start = dy1 - screen_y;
                unsigned char row_buf[16];
                unsigned char *dst_row = &buf[dy1 * 320 + dx1];

                if (rmask == 0) continue;
                rmask >>= tile_row_start;

                for (row = 0; row < dh; row++) {
                    int col;
                    unsigned char pixel;

                    if (!(rmask & (1u << row))) {
                        dst_row += 320;
                        continue;
                    }

                    src_offset = ((unsigned long)(src_y + row) << 8) + src_x;
                    src_ptr = tileset_chunks[src_offset >> TILESET_SHIFT]
                              + (unsigned int)(src_offset & TILESET_MASK);

                    _fmemcpy(row_buf, src_ptr, dw);

                    for (col = 0; col < dw; col++) {
                        pixel = row_buf[col];
                        if (pixel != 0) {
                            dst_row[col] = pixel;
                        }
                    }
                    dst_row += 320;
                }
            } else {
                /* Opaque draw clipped to strip */
                unsigned char *dst_row = &buf[dy1 * 320 + dx1];
                for (row = 0; row < dh; row++) {
                    src_offset = ((unsigned long)(src_y + row) << 8) + src_x;
                    src_ptr = tileset_chunks[src_offset >> TILESET_SHIFT]
                              + (unsigned int)(src_offset & TILESET_MASK);
                    _fmemcpy(dst_row, src_ptr, dw);
                    dst_row += 320;
                }
            }
        }
    }
}

void draw_tilemap_strip(unsigned char *buf, Tilemap *map, int layer,
                        int cam_x, int cam_y,
                        int strip_x, int strip_y, int strip_w, int strip_h) {
    draw_tilemap_strip_inner(buf, map, layer, cam_x, cam_y,
                             strip_x, strip_y, strip_w, strip_h, 0);
}

void draw_tilemap_strip_fg_only(unsigned char *buf, Tilemap *map, int layer,
                                int cam_x, int cam_y,
                                int strip_x, int strip_y,
                                int strip_w, int strip_h) {
    draw_tilemap_strip_inner(buf, map, layer, cam_x, cam_y,
                             strip_x, strip_y, strip_w, strip_h,
                             TILE_FOREGROUND);
}

/* Puntatore al primo pixel di un tile nel tileset (256 byte per riga:
   la riga successiva del tile sta 256 byte più avanti). Un tile non è
   mai a cavallo di due blocchi da 8 KB. */
unsigned char far *tilemap_tile_ptr(int tile_id) {
    unsigned long soff = ((unsigned long)(tile_id >> 4) << 12) + ((tile_id & 0x0F) << 4);
    return tileset_chunks[soff >> TILESET_SHIFT] + (unsigned int)(soff & TILESET_MASK);
}

/* Bit N = la riga N del tile contiene almeno un pixel non trasparente. */
unsigned int tilemap_row_mask(int tile_id) {
    return tile_row_masks[tile_id & 0xFF];
}
