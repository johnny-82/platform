#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "tilemap.h"
#include "video.h"

/* Tileset chunked allocation (same as background system) */
#define TILESET_CHUNK_SIZE 8192
#define TILESET_CHUNK_COUNT 8  /* 8 * 8KB = 64KB total */

static unsigned char far *tileset_chunks[TILESET_CHUNK_COUNT];

/* Get far pointer to byte in chunked tileset buffer */
static unsigned char far* get_tileset_ptr(int offset) {
    int chunk_num = offset / TILESET_CHUNK_SIZE;
    int chunk_offset = offset % TILESET_CHUNK_SIZE;

    if (chunk_num >= TILESET_CHUNK_COUNT) {
        return NULL;  /* Out of bounds */
    }
    return tileset_chunks[chunk_num] + chunk_offset;
}

/* Copy bytes from chunked tileset buffer, handling chunk boundaries */
static void copy_tileset_scanline(unsigned char *dst, int src_offset, int count) {
    int i = 0;
    while (i < count) {
        int chunk_num = (src_offset + i) / TILESET_CHUNK_SIZE;
        int chunk_offset = (src_offset + i) % TILESET_CHUNK_SIZE;
        int bytes_left_in_chunk = TILESET_CHUNK_SIZE - chunk_offset;
        int bytes_to_copy = (count - i > bytes_left_in_chunk) ? bytes_left_in_chunk : (count - i);

        unsigned char far *chunk_ptr = tileset_chunks[chunk_num] + chunk_offset;
        memcpy(&dst[i], chunk_ptr, bytes_to_copy);

        i += bytes_to_copy;
    }
}

/* Load tilemap from MAP file and tileset from RAW file */
Tilemap* load_tilemap(const char *map_file, const char *tileset_file) {
    Tilemap *map;
    FILE *fp;
    int i;
    long total_read;  /* Use long to avoid 16-bit int overflow */
    int map_size;
    int chunk_num, chunk_offset, to_read, bytes_read;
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

    if (header.version != 1) {
        printf("[ERROR] Unsupported map version: %d\n", header.version);
        fclose(fp);
        free(map);
        return NULL;
    }

    /* Copy header */
    memcpy(&map->header, &header, sizeof(MapHeader));
    map->tile_size = header.tile_size;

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

        printf("[DEBUG] Layer %d loaded: %d bytes tile IDs, %d bytes attributes\n", i, map_size, map_size);
        printf("[DEBUG] Last ground row (y=11): tile_id=%d attr=0x%02x\n",
               map->layers[i].tile_ids[(header.height-1) * header.width],
               map->layers[i].attributes[(header.height-1) * header.width]);
    }

    fclose(fp);
    printf("[OK] Map loaded: %dx%d, %d layer(s)\n", header.width, header.height, header.layer_count);

    /* Load tileset into chunked memory */
    printf("[DEBUG] Allocating tileset chunks...\n");
    for (i = 0; i < TILESET_CHUNK_COUNT; i++) {
        tileset_chunks[i] = (unsigned char far *)malloc(TILESET_CHUNK_SIZE);
        if (tileset_chunks[i] == NULL) {
            printf("[ERROR] Could not allocate tileset chunk %d\n", i);
            free_tilemap(map);
            return NULL;
        }
    }
    printf("[DEBUG] Tileset chunks allocated\n");

    printf("[DEBUG] Opening tileset file: %s\n", tileset_file);
    fp = fopen(tileset_file, "rb");

    /* Try alternative path if first fails */
    if (fp == NULL) {
        printf("[DEBUG] First path failed, trying ASSETS\\TILESET.RAW\n");
        fp = fopen("ASSETS\\TILESET.RAW", "rb");
    }

    if (fp == NULL) {
        printf("[DEBUG] Second path failed, trying ASSETS/TILESET.RAW\n");
        fp = fopen("ASSETS/TILESET.RAW", "rb");
    }

    if (fp == NULL) {
        printf("[ERROR] Could not open tileset file\n");
        free_tilemap(map);
        return NULL;
    }
    printf("[DEBUG] Tileset file opened, reading...\n");

    /* Read tileset in chunks (256x256 = 65536 bytes) */
    total_read = 0;
    printf("[DEBUG] Starting to read tileset file...\n");

    /* Try reading entire file in one go first */
    bytes_read = fread(tileset_chunks[0], 1, 65536, fp);
    printf("[DEBUG] fread() returned: %d bytes\n", bytes_read);

    if (bytes_read > 0) {
        total_read = bytes_read;
    } else {
        printf("[DEBUG] First fread failed, trying chunked read...\n");

        /* Fallback: read in chunks */
        total_read = 0;
        while (total_read < 65536) {
            unsigned char far *chunk_ptr;

            chunk_num = total_read / TILESET_CHUNK_SIZE;
            chunk_offset = total_read % TILESET_CHUNK_SIZE;
            to_read = TILESET_CHUNK_SIZE - chunk_offset;

            if (to_read > (65536 - total_read)) {
                to_read = 65536 - total_read;
            }

            chunk_ptr = tileset_chunks[chunk_num] + chunk_offset;
            bytes_read = fread(chunk_ptr, 1, to_read, fp);
            printf("[DEBUG]   chunk %d: read %d bytes\n", chunk_num, bytes_read);

            if (bytes_read <= 0) break;
            total_read += bytes_read;
        }
    }

    fclose(fp);
    printf("[DEBUG] Tileset file closed. Total read: %ld bytes\n", total_read);

    if (total_read != 65536) {
        printf("[WARNING] Tileset incomplete: %ld/65536 bytes\n", total_read);
    } else {
        printf("[OK] Tileset loaded: 256x256 (65536 bytes)\n");
    }

    map->tileset = tileset_chunks[0];  /* For compatibility */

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

/* Draw single tile to buffer at screen coordinates */
void draw_tilemap_tile(unsigned char *buf, Tilemap *map,
                       int tile_id, int screen_x, int screen_y) {
    int tile_size = map->tile_size;
    int tiles_per_row = 16;  /* Tileset is 256x256 (16x16 tile grid) */
    int src_tx, src_ty, src_x, src_y;
    int draw_w, draw_h, dst_x, dst_y;
    int row, src_offset, dst_offset;
    unsigned char far *src_ptr;
    static int tile_count = 0;

    if (tile_id == 0) return;  /* Skip empty tiles */

    /* Calculate source position in tileset */
    src_tx = tile_id % tiles_per_row;
    src_ty = tile_id / tiles_per_row;
    src_x = src_tx * tile_size;
    src_y = src_ty * tile_size;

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

    /* Debug disabled */
    /* if (++tile_count <= 10) {
        printf("[DEBUG] blit tile %d: src(%d,%d) dst(%d,%d) size(%dx%d)\n",
               tile_id, src_x, src_y, dst_x, dst_y, draw_w, draw_h);
    } */

    /* Blit tile row by row */
    for (row = 0; row < draw_h; row++) {
        /* Source offset in tileset (256 pixels wide) */
        src_offset = ((src_y + row) * 256) + src_x;
        /* Destination offset in buffer (320 pixels wide) */
        dst_offset = ((dst_y + row) * 320) + dst_x;

        /* Copy from chunked tileset buffer */
        src_ptr = get_tileset_ptr(src_offset);
        if (src_ptr == NULL) {
            if (tile_count <= 10) {
                printf("[DEBUG]   ERROR: get_tileset_ptr returned NULL for offset %d\n", src_offset);
            }
            break;
        }

        copy_tileset_scanline(&buf[dst_offset], src_offset, draw_w);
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
    static int frame_count = 0;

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

    tile_ids = map->layers[layer].tile_ids;

    /* Debug disabled - uncomment to see tile rendering
    if (++frame_count <= 3) {
        printf("[DEBUG] draw_tilemap: cam=(%d,%d) visible tiles: x=%d-%d y=%d-%d\n",
               cam_x, cam_y, start_tx, end_tx, start_ty, end_ty);
    }
    */

    /* Render only visible tiles */
    for (ty = start_ty; ty < end_ty; ty++) {
        for (tx = start_tx; tx < end_tx; tx++) {
            tile_idx = ty * width + tx;
            tile_id = tile_ids[tile_idx];

            if (tile_id == 0) continue;  /* Skip empty tiles */

            /* Screen position (relative to camera) */
            screen_x = (tx * tile_size) - cam_x;
            screen_y = (ty * tile_size) - cam_y;

            /* Debug disabled */
            /* if (frame_count <= 1) {
                printf("[DEBUG]   drawing tile %d at screen(%d,%d) world(%d,%d)\n",
                       tile_id, screen_x, screen_y, tx*tile_size, ty*tile_size);
            } */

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

/* Check if tile at world coordinates has SOLID attribute */
int is_tile_solid(Tilemap *map, int layer, int world_x, int world_y) {
    unsigned char attr = get_tile_attribute(map, layer, world_x, world_y);
    return (attr & TILE_SOLID) ? 1 : 0;
}

/* Check if tile at world coordinates has PLATFORM attribute */
int is_tile_platform(Tilemap *map, int layer, int world_x, int world_y) {
    unsigned char attr = get_tile_attribute(map, layer, world_x, world_y);
    return (attr & TILE_PLATFORM) ? 1 : 0;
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

/* Get the tile Y of the platform the sprite would land on, or -1 if none */
int get_platform_landing_tile_y(Tilemap *map, int layer,
                                 int x, int y, int w, int h,
                                 int prev_y, int vy) {
    int tile_size = map->tile_size;
    int width = map->header.width;
    int height = map->header.height;

    int left_tx, right_tx, bottom_ty, prev_ty;
    int tx, ty, tile_idx;
    int player_bottom, prev_bottom;
    unsigned char attr;

    if (vy < 0) return -1;  /* Moving up, can't land */

    player_bottom = y + h;
    prev_bottom = prev_y + h;

    /* Check bottom row of tiles */
    left_tx = x / tile_size;
    right_tx = (x + w - 1) / tile_size;
    bottom_ty = player_bottom / tile_size;

    /* Was player above this tile row in previous frame? */
    prev_ty = prev_bottom / tile_size;

    /* Allow landing if:
     * 1. Entering a new tile row from above (prev_ty < bottom_ty), OR
     * 2. Already in same tile row but moving down (prev_ty == bottom_ty && vy > 0)
     * Reject if moving up into higher tile row (prev_ty > bottom_ty)
     */
    if (prev_ty > bottom_ty) return -1;  /* Moving up, can't land */

    if (layer >= map->header.layer_count) {
        return -1;
    }

    /* Scan downward from sprite to find the first platform tile */
    for (ty = bottom_ty; ty < height; ty++) {
        for (tx = left_tx; tx <= right_tx; tx++) {
            if (tx < 0 || tx >= width) continue;

            tile_idx = ty * width + tx;
            attr = map->layers[layer].attributes[tile_idx];

            /* Found a solid or platform tile - return its Y */
            if (attr & (TILE_SOLID | TILE_PLATFORM)) {
                return ty;  /* Return the tile row with platform */
            }
        }
    }
    return -1;  /* No platform to land on */
}

/* Check if player can land on platform (landing from above only) */
int check_platform_landing(Tilemap *map, int layer,
                           int x, int y, int w, int h,
                           int prev_y, int vy) {
    return (get_platform_landing_tile_y(map, layer, x, y, w, h, prev_y, vy) != -1) ? 1 : 0;
}
