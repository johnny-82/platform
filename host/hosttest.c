/* Banco di prova su Linux per vx.c: emula i quattro piani della VGA,
   ricompone lo schermo da indirizzo di partenza e spostamento fine, e
   lo confronta pixel per pixel con un disegno di riferimento fatto nel
   modo più ingenuo possibile. vx.c in più controlla da sé di non
   scrivere mai fuori dalla zona della pagina.

   Da lanciare nella cartella del progetto:  make test */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/vx.h"

extern unsigned char vga_mem[4][65536L];
extern unsigned vga_start, vga_pan;
extern long vx_stat_moves, vx_stat_refresh, vx_stat_full, vx_stat_ahead;
extern int vx_stat_maxrows, vx_stat_rows;

#define W 320
#define H 184
static unsigned char ref[H][W], scr[H][W];
static Tilemap *map;
static int cx, cy;

static int tile_px(int id, int x, int y) {
    return tilemap_tile_ptr(id)[y * 256 + x];
}

static void ids(int tx, int ty, int *bg, int *fg, int *attr) {
    int idx;
    *bg = *fg = *attr = 0;
    if (tx >= map->header.width || ty >= map->header.height) return;
    idx = ty * map->header.width + tx;
    *attr = map->layers[0].attributes[idx];
    *bg = tilemap_resolve_anim(map, map->layers[0].tile_ids[idx], *attr);
    *fg = tilemap_resolve_anim(map, map->layers[1].tile_ids[idx], *attr);
}

static void ref_bg(void) {
    int x, y, bg, fg, attr, c;
    for (y = 0; y < H; y++)
        for (x = 0; x < W; x++) {
            int wx = cx + x, wy = cy + y;
            ids(wx >> 4, wy >> 4, &bg, &fg, &attr);
            c = bg ? tile_px(bg, wx & 15, wy & 15) : 0;
            if (fg && tile_px(fg, wx & 15, wy & 15))
                c = tile_px(fg, wx & 15, wy & 15);
            ref[y][x] = c;
        }
}

static void ref_blit(const unsigned char *s, int stride, int w, int h,
                     int wx, int wy, int key) {
    int x, y;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++) {
            int sx = wx + x - cx, sy = wy + y - cy;
            if (sx < 0 || sy < 0 || sx >= W || sy >= H) continue;
            if (key >= 0 && s[y * stride + x] == key) continue;
            ref[sy][sx] = s[y * stride + x];
        }
}

static void ref_fg(int wx, int wy, int w, int h) {
    int x, y, bg, fg, attr;
    /* solo la parte visibile, poi allargata a celle intere */
    int x0 = wx < cx ? cx : wx, y0 = wy < cy ? cy : wy;
    int x1 = wx + w > cx + W ? cx + W : wx + w, y1 = wy + h > cy + H ? cy + H : wy + h;
    if (x0 >= x1 || y0 >= y1) return;
    wx = x0 & ~15; wy = y0 & ~15;
    w = ((x1 + 15) & ~15) - wx; h = ((y1 + 15) & ~15) - wy;
    for (y = 0; y < h; y++)
        for (x = 0; x < w; x++) {
            int px = wx + x, py = wy + y, sx = px - cx, sy = py - cy;
            if (sx < 0 || sy < 0 || sx >= W || sy >= H) continue;
            ids(px >> 4, py >> 4, &bg, &fg, &attr);
            if ((attr & TILE_FOREGROUND) && fg && tile_px(fg, px & 15, py & 15))
                ref[sy][sx] = tile_px(fg, px & 15, py & 15);
        }
}

static void compose(void) {
    int x, y;
    for (y = 0; y < H; y++)
        for (x = 0; x < W; x++) {
            unsigned X = vga_pan + x;
            unsigned long off = (unsigned long)vga_start + y * 84 + (X >> 2);
            if (off >= 65536L) { printf("lo schermo supera i 64 KB\n"); exit(1); }
            scr[y][x] = vga_mem[X & 3][off];
        }
}

static void dump(const char *fn, unsigned char img[H][W]) {
    FILE *f = fopen(fn, "wb");
    int x, y;
    fprintf(f, "P6 %d %d 255\n", W, H);
    for (y = 0; y < H; y++)
        for (x = 0; x < W; x++) {
            unsigned char c = img[y][x];
            fputc(c * 7, f); fputc(c * 13, f); fputc(c * 29, f);
        }
    fclose(f);
}

#define NSPR 6
static struct { int x, y, vx, vy, w, h; unsigned char pix[32 * 32]; } spr[NSPR];
static unsigned char mirror[32 * 32];
static unsigned char overlay[320 * 200];
static unsigned char bar[320 * 16];

int main(void) {
    int frame, i, x, y, world_w, world_h, vx = 3, vy = 0, errors = 0;
    long checked = 0;

    map = load_tilemap("level01.map", "assets/tileset.raw");
    if (!map || !vx_init(map)) { printf("caricamento fallito\n"); return 1; }
    world_w = map->header.width * 16;
    world_h = map->header.height * 16;
    srand(286);

    for (i = 0; i < NSPR; i++) {
        spr[i].w = (i & 1) ? 16 : 32;
        spr[i].h = (i & 2) ? 16 : 32;
        spr[i].x = 100 + i * 40; spr[i].y = 80 + i * 20;
        spr[i].vx = i - 2; spr[i].vy = (i * 7) % 5 - 2;
        for (x = 0; x < 32 * 32; x++)
            spr[i].pix[x] = (rand() % 3 == 0) ? 255 : 1 + rand() % 250;
    }
    for (x = 0; x < 320 * 200; x++) overlay[x] = (rand() & 3) ? 255 : 14;
    for (x = 0; x < 320 * 16; x++) bar[x] = rand();

    vx_statusbar(bar);
    for (y = 0; y < 16; y++)            /* aggiornamento parziale */
        for (x = 280; x < 320; x++) bar[y * 320 + x] = rand();
    vx_statusbar_part(bar, 280, 40);
    for (y = 0; y < 16; y++)
        for (x = 0; x < 320; x++)
            if (vga_mem[x & 3][y * 84 + (x >> 2)] != bar[y * 320 + x]) {
                printf("barra di stato sbagliata a %d,%d\n", x, y);
                return 1;
            }

    cx = 0; cy = 0;
    for (frame = 0; frame < 30000; frame++) {
        /* camera: cammino casuale, lunghe salite e discese, teletrasporti */
        if (rand() % 40 == 0) vx = rand() % 17 - 8;
        if (rand() % 60 == 0) vy = rand() % 17 - 8;
        if (frame % 3000 > 2000) vy = (frame % 6000 > 3000) ? 5 : -5;
        /* ogni tanto come nel gioco: cadute e salite regolari, pause */
        if (frame % 5000 >= 4000) {
            int t = frame % 200;
            vx = (frame / 1000) % 3 - 1;
            vy = t < 70 ? 5 : t < 110 ? 0 : t < 180 ? -5 : 0;
            if (vy == 0) vx = 0;
        }
        cx += vx; cy += vy;
        if (rand() % 500 == 0) { cx = rand() % world_w; cy = rand() % world_h; }
        if (cx < 0) cx = 0;
        if (cy < 0) cy = 0;
        if (cx > world_w - W) cx = world_w - W;
        if (cy > world_h - H) cy = world_h - H;

        /* mappa che cambia: tile sostituiti e animazioni */
        if (rand() % 7 == 0) {
            int tx = (cx >> 4) + rand() % 20, ty = (cy >> 4) + rand() % 12;
            int idx = ty * map->header.width + tx;
            if (tx < map->header.width && ty < map->header.height) {
                map->layers[rand() & 1].tile_ids[idx] = rand() % 200;
                if (rand() % 4 == 0) map->layers[0].attributes[idx] ^= TILE_FOREGROUND;
                vx_tiles_changed();
            }
        }
        if (frame % 8 == 0) {
            map->anim_frame = (map->anim_frame + 1) & ANIM_FRAME_MASK;
            vx_tiles_changed();
        }

        ref_bg();
        vx_begin(cx, cy);
        for (i = 0; i < NSPR; i++) {
            spr[i].x += spr[i].vx; spr[i].y += spr[i].vy;
            if (spr[i].x < -40 || spr[i].x > 360) spr[i].vx = -spr[i].vx;
            if (spr[i].y < -40 || spr[i].y > 220) spr[i].vy = -spr[i].vy;
            x = cx + spr[i].x; y = cy + spr[i].y;
            if (x < 0 || y < 0) continue;
            if (i == 4 && (frame & 1)) {    /* immagine piena, già in piani */
                static unsigned char lin[32 * 32], pl[32 * 32];
                int iw = 4 * (1 + frame % 8), k;
                for (k = 0; k < iw * 32; k++) lin[k] = spr[4].pix[k];
                vx_solid_make(pl, lin, iw, 32);
                vx_solid(pl, iw, 32, x, y);
                ref_blit(lin, iw, iw, 32, x, y, -1);
            } else if (i == 5) {               /* tile trasparente fuori griglia */
                int id = 1 + frame % 200;
                vx_tile(id, x, y);
                ref_blit(tilemap_tile_ptr(id), 256, 16, 16, x, y, 0);
            } else {
                /* metà delle volte specchiato: il riferimento si
                   calcola girando prima l'immagine */
                int flip = ((frame >> 3) + i) & 1, mx, my;
                for (my = 0; my < spr[i].h; my++)
                    for (mx = 0; mx < spr[i].w; mx++)
                        mirror[my * 32 + mx] =
                            spr[i].pix[my * 32 + (flip ? spr[i].w - 1 - mx : mx)];
                vx_sprite(spr[i].pix, 32, spr[i].w, spr[i].h, x, y, 255, flip);
                ref_blit(mirror, 32, spr[i].w, spr[i].h, x, y, 255);
            }
        }
        for (i = 0; i < 3; i++) {       /* proiettile */
            x = cx + (frame * 5 + i) % 340 - 10; y = cy + 90;
            vx_pixel(x, y, 15);
            if (x >= cx && x < cx + W) ref[90][x - cx] = 15;
        }
        vx_note(cx + (frame * 5) % 340 - 10, cy + 90, 3, 1);
        for (i = 0; i < NSPR; i++) {
            x = cx + spr[i].x; y = cy + spr[i].y;
            if (x < 0 || y < 0) continue;
            vx_fg_over(x, y, spr[i].w, spr[i].h);
            ref_fg(x, y, spr[i].w, spr[i].h);
        }
        if (frame % 200 < 120) {        /* scritta in sovrimpressione */
            vx_overlay(overlay + 60 * 320 + 50, 50, 60, 201, 43, 255);
            ref_blit(overlay + 60 * 320 + 50, 320, 201, 43, cx + 50, cy + 60, 255);
        }
        vx_end(1);

        compose();
        checked++;
        if (memcmp(scr, ref, sizeof ref) != 0) {
            for (y = 0; y < H && errors < 5; y++)
                for (x = 0; x < W && errors < 5; x++)
                    if (scr[y][x] != ref[y][x]) {
                        printf("fotogramma %d camera %d,%d: pixel %d,%d = %d, atteso %d\n",
                               frame, cx, cy, x, y, scr[y][x], ref[y][x]);
                        errors++;
                    }
            dump("build/vx_scr.ppm", scr);
            dump("build/vx_ref.ppm", ref);
            return 1;
        }
        if (getenv("CADUTA") && frame % 5000 >= 4000 && frame < 10000)
            printf("%d cy %d righe %d intere %ld\n", frame, cy, vx_stat_rows, vx_stat_full);
        if (frame == 1500) dump("build/vx_frame.ppm", scr);
    }
    /* ricontrollo rimandato: dopo pochi fotogrammi lo schermo è a posto */
    for (i = 0; i < 200; i++) {
        int k, idx = (cy / 16 + 2 + rand() % 8) * map->header.width + cx / 16 + 1 + rand() % 18;
        map->layers[0].tile_ids[idx] = 1 + rand() % 200;
        vx_tiles_check();
        for (k = 0; k < 6; k++) {
            if (k < 2 && cx + W + 16 < world_w) cx += 16;
            else if (k < 2) cx = 0;
            vx_begin(cx, cy);
            vx_end(1);
        }
        ref_bg();
        compose();
        if (memcmp(scr, ref, sizeof ref) != 0) {
            printf("ricontrollo rimandato: schermo sbagliato (giro %d)\n", i);
            return 1;
        }
    }
    printf("%ld fotogrammi confrontati, tutti identici al riferimento\n", checked);
    printf("finestre riportate indietro: %ld, pagine ricopiate per intero: %ld\n",
           vx_stat_full, vx_stat_refresh);
    printf("finestre preparate in anticipo: %ld, al massimo %d righe per volta\n",
           vx_stat_ahead, vx_stat_maxrows);
    return 0;
}
