/* VX - grafica in Mode X con scorrimento hardware (vedi vx.h) */
#include <stdlib.h>
#include <string.h>
#include "vx.h"

#define STRIDE      84                  /* byte per riga = 21 tile */
#define COLS        21                  /* finestra, in tile */
#define ROWS        13
#define WINH        (ROWS * 16)         /* 208 righe */
#define WINBYTES    ((unsigned)STRIDE * WINH)   /* 17472 */
#define BAR_ROWS    16
#define ARENA0      1536u
#define ARENA1      33536u
#define ARENA_SIZE  31996u
#define SLACK       (ARENA_SIZE - WINBYTES)     /* margine per lo scorrimento */
#define MAXRECT     128

typedef struct { int x, y, w, h; } Rect;

typedef struct {
    unsigned base;          /* inizio della zona di memoria video */
    unsigned win;           /* indirizzo dell'angolo della finestra */
    int tx0, ty0;           /* tile nell'angolo della finestra */
    int valid;              /* la finestra contiene lo sfondo giusto */
    int full;               /* troppe zone toccate: va ricopiata tutta */
    int nrect;              /* zone toccate da sprite e scritte */
    Rect r[MAXRECT];
} Page;

static Page pages[2];
static int hidden;                      /* pagina su cui si disegna */
static Tilemap *vmap;

/* sfondo pulito in RAM: 4 piani, a toro (cella = tx % 21, ty % 13) */
static unsigned char far *mpl[4];
static int m_tx0, m_ty0, m_valid;
static unsigned char m_bg[COLS * ROWS]; /* tile mostrati in ogni cella */
static unsigned char m_fg[COLS * ROWS];
static int tiles_dirty;

static int cam_x, cam_y;                /* camera del fotogramma */
static int w_x0, w_y0;                  /* angolo della finestra, in pixel */

/* ------------------------------------------------- accesso alla VGA */
#ifdef HOST

#include <assert.h>
unsigned char vga_mem[4][65536L];
unsigned vga_start, vga_pan;
long vx_stat_moves, vx_stat_refresh;   /* per il banco di prova */
static int v_cur;                       /* piano selezionato, 4 = tutti */
static unsigned long g_lo, g_hi;        /* zona in cui è lecito scrivere */

static void v_guard(unsigned long lo, unsigned long hi) { g_lo = lo; g_hi = hi; }
static void V_PLANE(int q) { v_cur = q; }
/* puntatore nel piano selezionato, per "extent" byte a partire da off */
static unsigned char *vp(unsigned long off, unsigned long extent) {
    assert(off >= g_lo && off + extent <= g_hi && v_cur < 4);
    return vga_mem[v_cur] + off;
}
static void v_move(unsigned long dst, unsigned long src, unsigned n) {
    int q;
    vx_stat_moves++;
    assert(dst >= g_lo && dst + n <= g_hi && src >= g_lo && src + n <= g_hi);
    for (q = 0; q < 4; q++)
        memmove(vga_mem[q] + dst, vga_mem[q] + src, n);
}
static void v_setup(void) { memset(vga_mem, 0x55, sizeof vga_mem); }
static void v_flip(unsigned start, int pan, int vsync) {
    (void)vsync;
    vga_start = start;
    vga_pan = pan;
}

#else

#include <conio.h>
#include <dos.h>

static unsigned char far *vram;

#define v_guard(lo, hi)     ((void)0)
#define V_PLANE(q)          outpw(0x3C4, (0x0100 << (q)) | 0x02)
#define vp(off, extent)     (vram + (off))

/* Copia dentro la memoria video, tutti e quattro i piani insieme: in
   scrittura modo 1 ogni byte letto riempie i latch e ogni byte scritto
   li scarica. Deve andare a byte (mai a word) e nel verso giusto. */
static void v_move(unsigned dst, unsigned src, unsigned n) {
    outpw(0x3C4, 0x0F02);
    outpw(0x3CE, 0x4105);
    if (dst < src) {
        __asm {
            push    ds
            push    es
            push    si
            push    di
            mov     si, src
            mov     di, dst
            mov     cx, n
            mov     ax, 0A000h
            mov     ds, ax
            mov     es, ax
            cld
            rep     movsb
            pop     di
            pop     si
            pop     es
            pop     ds
        }
    } else {
        __asm {
            push    ds
            push    es
            push    si
            push    di
            mov     si, src
            mov     di, dst
            mov     cx, n
            add     si, cx
            add     di, cx
            dec     si
            dec     di
            mov     ax, 0A000h
            mov     ds, ax
            mov     es, ax
            std
            rep     movsb
            cld
            pop     di
            pop     si
            pop     es
            pop     ds
        }
    }
    outpw(0x3CE, 0x4005);
}

static void v_setup(void) {
    union REGS r;
    unsigned char v;

    vram = (unsigned char far *)MK_FP(0xA000, 0);
    r.w.ax = 0x0013;
    int86(0x10, &r, &r);
    outpw(0x3C4, 0x0604);           /* chain 4 spento: quattro piani */
    outpw(0x3D4, 0x0014);           /* niente indirizzamento a dword */
    outpw(0x3D4, 0xE317);           /* indirizzamento a byte */
    outpw(0x3C4, 0x0F02);
    _fmemset(vram, 0, 0x8000u);
    _fmemset(vram + 0x8000u, 0, 0x8000u);

    outpw(0x3D4, ((STRIDE / 2) << 8) | 0x13);   /* riga logica di 84 byte */

    /* schermo diviso alla riga 184 (linea di scansione 368): da lì in
       giù si vede la memoria dall'indirizzo 0, cioè la barra di stato */
    outp(0x3D4, 0x11);
    v = (unsigned char)inp(0x3D5);
    outp(0x3D5, v & 0x7F);          /* sblocca i registri 0-7 */
    outp(0x3D4, 0x18);
    outp(0x3D5, (VX_VIEW_H * 2 - 1) & 0xFF);
    outp(0x3D4, 0x07);
    v = (unsigned char)inp(0x3D5);
    outp(0x3D5, v | 0x10);          /* bit 8 del line compare */
    outp(0x3D4, 0x09);
    v = (unsigned char)inp(0x3D5);
    outp(0x3D5, v & ~0x40);         /* bit 9 */

    /* lo spostamento fine non deve valere per la parte sotto */
    inp(0x3DA);
    outp(0x3C0, 0x10 | 0x20);
    v = (unsigned char)inp(0x3C1);
    outp(0x3C0, v | 0x20);
}

static void v_flip(unsigned start, int pan, int vsync) {
    unsigned n;
    int late;

    /* l'indirizzo di partenza viene letto all'inizio del ritorno
       verticale, lo spostamento fine vale subito: il primo si scrive
       mentre il quadro è in corso, il secondo appena comincia il ritorno */
    if (vsync)
        for (n = 0; (inp(0x3DA) & 0x08) && n < 60000u; n++) ;
    /* Se il ritorno comincia proprio durante la scrittura, la scheda può
       aver letto l'indirizzo vecchio: la pagina che stiamo per riusare
       resterebbe a schermo e si vedrebbero gli sprite cancellati e
       ridisegnati. In quel caso si aspetta il ritorno successivo. */
    _disable();
    outpw(0x3D4, (start & 0xFF00) | 0x0C);
    outpw(0x3D4, (start << 8) | 0x0D);
    late = inp(0x3DA) & 0x08;
    _enable();
    if (vsync && late)
        for (n = 0; (inp(0x3DA) & 0x08) && n < 60000u; n++) ;
    if (vsync)
        for (n = 0; !(inp(0x3DA) & 0x08) && n < 60000u; n++) ;
    inp(0x3DA);
    outp(0x3C0, 0x13 | 0x20);
    outp(0x3C0, pan << 1);
}

#endif

/* ------------------------------------------------------ cicli interni
   Versioni in C: su Linux sono quelle usate dal banco di prova, sotto
   DOS servono solo a controllare le gemelle in assembly (vxa.asm). */
static void c_copy(unsigned char far *dst, const unsigned char far *src,
                   unsigned n, unsigned rows) {
    unsigned i;
    while (rows--) {
        for (i = 0; i < n; i++) dst[i] = src[i];
        dst += STRIDE;
        src += STRIDE;
    }
}

static void c_blit(unsigned char far *dst, const unsigned char far *src,
                   unsigned sstride, unsigned count, unsigned rows, int key) {
    unsigned i;
    unsigned char c;
    while (rows--) {
        for (i = 0; i < count; i++) {
            c = src[i * 4];
            if (key < 0 || c != (unsigned char)key) dst[i] = c;
        }
        dst += STRIDE;
        src += sstride;
    }
}

/* Sorgente letta all'indietro (sprite specchiati), sempre con trasparenza */
static void c_blit_rev(unsigned char far *dst, const unsigned char far *src,
                       unsigned sstride, unsigned count, unsigned rows, int key) {
    unsigned i;
    unsigned char c;
    while (rows--) {
        for (i = 0; i < count; i++) {
            c = *(src - i * 4);
            if (c != (unsigned char)key) dst[i] = c;
        }
        dst += STRIDE;
        src += sstride;
    }
}

/* Righe di n byte già pronte per un piano, passo sstride */
static void c_plane(unsigned char far *dst, const unsigned char far *src,
                    unsigned sstride, unsigned n, unsigned rows) {
    unsigned i;
    while (rows--) {
        for (i = 0; i < n; i++) dst[i] = src[i];
        dst += STRIDE;
        src += sstride;
    }
}

static void c_cell(unsigned char far *d, const unsigned char far *s) {
    int row;
    for (row = 0; row < 16; row++) {
        d[0] = s[0]; d[1] = s[4]; d[2] = s[8]; d[3] = s[12];
        s += 256;
        d += STRIDE;
    }
}

static void c_cell_key(unsigned char far *d, const unsigned char far *s,
                       unsigned mask) {
    int row;
    unsigned char c;
    for (row = 0; row < 16; row++) {
        if (mask & (1u << row)) {
            if ((c = s[0])  != 0) d[0] = c;
            if ((c = s[4])  != 0) d[1] = c;
            if ((c = s[8])  != 0) d[2] = c;
            if ((c = s[12]) != 0) d[3] = c;
        }
        s += 256;
        d += STRIDE;
    }
}

static void c_cell_zero(unsigned char far *d) {
    int row;
    for (row = 0; row < 16; row++) {
        d[0] = d[1] = d[2] = d[3] = 0;
        d += STRIDE;
    }
}

#ifdef HOST
#define X_COPY      c_copy
#define X_BLIT      c_blit
#define X_BLIT_REV  c_blit_rev
#define X_PLANE     c_plane
#define X_CELL      c_cell
#define X_CELL_KEY  c_cell_key
#define X_CELL_ZERO c_cell_zero
#else
extern void __cdecl vxa_copy(unsigned char far *dst, const unsigned char far *src,
                             unsigned n, unsigned rows);
extern void __cdecl vxa_blit(unsigned char far *dst, const unsigned char far *src,
                             unsigned sstride, unsigned count, unsigned rows, int key);
extern void __cdecl vxa_blit_rev(unsigned char far *dst, const unsigned char far *src,
                                 unsigned sstride, unsigned count, unsigned rows, int key);
extern void __cdecl vxa_plane(unsigned char far *dst, const unsigned char far *src,
                              unsigned sstride, unsigned n, unsigned rows);
extern void __cdecl vxa_cell(unsigned char far *dst, const unsigned char far *src);
extern void __cdecl vxa_cell_key(unsigned char far *dst, const unsigned char far *src,
                                 unsigned mask);
extern void __cdecl vxa_cell_zero(unsigned char far *dst);
#define X_COPY      vxa_copy
#define X_BLIT      vxa_blit
#define X_BLIT_REV  vxa_blit_rev
#define X_PLANE     vxa_plane
#define X_CELL      vxa_cell
#define X_CELL_KEY  vxa_cell_key
#define X_CELL_ZERO vxa_cell_zero
#endif

/* ------------------------------------------------- zone da ripristinare */
static void add_rect(Page *p, int x, int y, int w, int h) {
    Rect *r;

    if (p->nrect >= MAXRECT) {
        p->full = 1;
        return;
    }
    r = &p->r[p->nrect++];
    r->x = x; r->y = y; r->w = w; r->h = h;
}

/* --------------------------------------------------- sfondo in RAM */
/* Disegna una cella dello sfondo: cielo o tile di fondo, poi il tile
   del secondo livello con il colore 0 trasparente. */
static void m_cell(int tx, int ty, int bg, int fg) {
    int cx = tx % COLS, cy = ty % ROWS;
    unsigned off = (unsigned)cy * (16 * STRIDE) + cx * 4;
    unsigned mask = fg ? tilemap_row_mask(fg) : 0;
    const unsigned char far *sb = bg ? tilemap_tile_ptr(bg) : 0;
    const unsigned char far *sf = mask ? tilemap_tile_ptr(fg) : 0;
    int q;

    m_bg[cy * COLS + cx] = (unsigned char)bg;
    m_fg[cy * COLS + cx] = (unsigned char)fg;

    for (q = 0; q < 4; q++) {
        if (sb)
            X_CELL(mpl[q] + off, sb + q);
        else
            X_CELL_ZERO(mpl[q] + off);
        if (sf)
            X_CELL_KEY(mpl[q] + off, sf + q, mask);
    }
}

/* Porta lo sfondo sulla finestra che comincia al tile (tx0, ty0):
   disegna le celle appena entrate e, se la mappa è cambiata, quelle
   che ora mostrano tile diversi (segnalandole alle due pagine). */
static int check_wait = 0;      /* il ricontrollo può aspettare un fotogramma scarico */
static int check_late = 0;      /* fotogrammi già rimandati */
static int step_frame = 0;      /* 1 = primo fotogramma dopo un passo di logica */

static void m_update(int tx0, int ty0) {
    int mw = (int)vmap->header.width, mh = (int)vmap->header.height;
    const unsigned char *l0 = vmap->layers[0].tile_ids;
    const unsigned char *at = vmap->layers[0].attributes;
    const unsigned char *l1 = (vmap->header.layer_count >= 2)
                              ? vmap->layers[1].tile_ids : 0;
    int af = vmap->anim_frame;
    int tx, ty, bg, fg, ci, cy, all, inside, in_y, idx, dirty;

    all = !m_valid || abs(tx0 - m_tx0) >= COLS || abs(ty0 - m_ty0) >= ROWS;
    dirty = tiles_dirty;
    /* Il ricontrollo di tutte le celle è pesante: se può aspettare non
       si fa nel fotogramma del passo di logica (il primo) né in uno in
       cui entrano nuovi tile, nello sfondo o nella pagina nascosta. */
    if (!all && dirty && check_wait &&
        (check_late == 0 ||
         ((tx0 != m_tx0 || ty0 != m_ty0 ||
           tx0 != pages[hidden].tx0 || ty0 != pages[hidden].ty0) &&
          check_late < 3))) {
        check_late++;
        dirty = 0;
    }
    if (!all && !dirty && tx0 == m_tx0 && ty0 == m_ty0)
        return;

    for (ty = ty0; ty < ty0 + ROWS; ty++) {
        in_y = !all && ty >= m_ty0 && ty < m_ty0 + ROWS;
        if (in_y && !dirty && tx0 == m_tx0)
            continue;
        cy = (ty % ROWS) * COLS;
        idx = ty * mw + tx0;
        for (tx = tx0; tx < tx0 + COLS; tx++, idx++) {
            inside = in_y && tx >= m_tx0 && tx < m_tx0 + COLS;
            if (inside && !dirty)
                continue;
            /* tile mostrati nella cella, con l'animazione già risolta */
            bg = fg = 0;
            if (ty < mh && tx < mw) {
                bg = l0[idx];
                if (l1) fg = l1[idx];
                if (at[idx] & TILE_ANIMATED) {
                    if (bg >= ANIM_FRAME_COUNT) bg = (bg & ~ANIM_FRAME_MASK) | af;
                    if (fg >= ANIM_FRAME_COUNT) fg = (fg & ~ANIM_FRAME_MASK) | af;
                }
            }
            if (inside) {
                ci = cy + tx % COLS;
                if (m_bg[ci] == bg && m_fg[ci] == fg)
                    continue;
                add_rect(&pages[0], tx << 4, ty << 4, 16, 16);
                add_rect(&pages[1], tx << 4, ty << 4, 16, 16);
            }
            m_cell(tx, ty, bg, fg);
        }
    }
    m_tx0 = tx0;
    m_ty0 = ty0;
    m_valid = 1;
    if (all || dirty) tiles_dirty = 0;
}

/* ------------------------------------------------------- pagine video */
/* Copia dallo sfondo alla pagina un rettangolo allineato al byte:
   bx = colonna in byte (pixel / 4), y = riga, entrambi del mondo e
   dentro la finestra. */
static void pg_copy(Page *p, int bx, int y, int nb, int nrows) {
    unsigned dst = p->win + (unsigned)(y - w_y0) * STRIDE + (bx - (w_x0 >> 2));
    unsigned mcol = bx % STRIDE;
    unsigned mrow = y % WINH;
    unsigned n1 = STRIDE - mcol, n2;
    unsigned r1 = WINH - mrow, r2;      /* il toro si riavvolge in entrambi i versi */
    unsigned so = mrow * STRIDE;
    unsigned ext1, ext2;
    int q;

    if (n1 > (unsigned)nb) n1 = nb;
    n2 = nb - n1;
    if (r1 > (unsigned)nrows) r1 = nrows;
    r2 = nrows - r1;
    ext1 = (r1 - 1) * STRIDE;
    ext2 = r2 ? (r2 - 1) * STRIDE : 0;

    for (q = 0; q < 4; q++) {
        V_PLANE(q);
        X_COPY(vp(dst, ext1 + n1), mpl[q] + so + mcol, n1, r1);
        if (n2)
            X_COPY(vp(dst + n1, ext1 + n2), mpl[q] + so, n2, r1);
        if (r2) {
            X_COPY(vp(dst + r1 * STRIDE, ext2 + n1), mpl[q] + mcol, n1, r2);
            if (n2)
                X_COPY(vp(dst + r1 * STRIDE + n1, ext2 + n2), mpl[q], n2, r2);
        }
    }
}

/* Porta la finestra della pagina su quella dello sfondo. */
static void pg_window(Page *p) {
    int dtx = m_tx0 - p->tx0, dty = m_ty0 - p->ty0;
    unsigned lo = p->base, hi = p->base + SLACK;
    long nw, from;
    int delta;

    if (p->valid && !p->full && abs(dtx) < COLS && abs(dty) < ROWS) {
        if (dtx == 0 && dty == 0)
            return;
        delta = dty * (16 * STRIDE) + dtx * 4;
        nw = (long)p->win + delta;
        if (nw < (long)lo || nw > (long)hi) {
            /* fuori dalla zona: riporta la finestra indietro, lasciando
               più spazio nel verso in cui si sta scorrendo */
            nw = (delta < 0) ? lo + SLACK / 4 * 3 : lo + SLACK / 4;
            from = nw - delta;
            if (from < (long)lo || from > (long)hi)
                goto refresh;
            v_move((unsigned)from, p->win, WINBYTES);
        }
        p->win = (unsigned)nw;
        p->tx0 = m_tx0;
        p->ty0 = m_ty0;
        if (dtx > 0)
            pg_copy(p, (m_tx0 + COLS - dtx) * 4, w_y0, dtx * 4, WINH);
        else if (dtx < 0)
            pg_copy(p, m_tx0 * 4, w_y0, -dtx * 4, WINH);
        if (dty > 0)
            pg_copy(p, w_x0 >> 2, (m_ty0 + ROWS - dty) * 16, STRIDE, dty * 16);
        else if (dty < 0)
            pg_copy(p, w_x0 >> 2, w_y0, STRIDE, -dty * 16);
        return;
    }
refresh:
#ifdef HOST
    vx_stat_refresh++;
#endif
    p->win = lo + SLACK / 2;
    p->tx0 = m_tx0;
    p->ty0 = m_ty0;
    p->valid = 1;
    p->full = 0;
    p->nrect = 0;
    pg_copy(p, w_x0 >> 2, w_y0, STRIDE, WINH);
}

/* Disegno ritagliato su [cx0,cx1) x [cy0,cy1) nella pagina nascosta. */
static void blit(const unsigned char far *src, int stride, int w, int h,
                 int wx, int wy, int key,
                 int cx0, int cy0, int cx1, int cy1, int record, int flip) {
    Page *p = &pages[hidden];
    int x0 = wx, y0 = wy, x1 = wx + w, y1 = wy + h;
    int cw, ch, q, i0;
    unsigned base, d0, count;

    if (x0 < cx0) x0 = cx0;
    if (y0 < cy0) y0 = cy0;
    if (x1 > cx1) x1 = cx1;
    if (y1 > cy1) y1 = cy1;
    cw = x1 - x0;
    ch = y1 - y0;
    if (cw <= 0 || ch <= 0)
        return;

    src += (unsigned)(y0 - wy) * (unsigned)stride +
           (flip ? w - 1 - (x0 - wx) : x0 - wx);
    base = p->win + (unsigned)(y0 - w_y0) * STRIDE - (w_x0 >> 2);

    for (q = 0; q < 4; q++) {
        i0 = (q - x0) & 3;              /* primo pixel che cade nel piano q */
        if (i0 >= cw)
            continue;
        count = (unsigned)(cw - i0 + 3) >> 2;
        d0 = base + ((x0 + i0) >> 2);
        V_PLANE(q);
        if (flip)
            X_BLIT_REV(vp(d0, (unsigned)(ch - 1) * STRIDE + count), src - i0,
                       stride, count, ch, key);
        else
            X_BLIT(vp(d0, (unsigned)(ch - 1) * STRIDE + count), src + i0,
                   stride, count, ch, key);
    }
    if (record)
        add_rect(p, x0, y0, cw, ch);
}

/* ------------------------------------------------------------ pubblico */
int vx_init(Tilemap *map) {
    int q;

    vmap = map;
    for (q = 0; q < 4; q++) {
        mpl[q] = (unsigned char far *)malloc(WINBYTES);
        if (mpl[q] == 0)
            return 0;
    }
    memset(pages, 0, sizeof pages);
    pages[0].base = ARENA0;
    pages[1].base = ARENA1;
    hidden = 0;
    m_valid = 0;
    tiles_dirty = 0;
    v_setup();
    return 1;
}

void vx_shutdown(void) {
    int q;

    for (q = 0; q < 4; q++) {
        if (mpl[q]) free(mpl[q]);
        mpl[q] = 0;
    }
}

void vx_tiles_changed(void) {
    tiles_dirty = 1;
    check_wait = 0;
}

void vx_tiles_check(void) {
    step_frame = 1;
    if (tiles_dirty)
        return;                 /* già in attesa: non si rimanda all'infinito */
    tiles_dirty = 1;
    check_wait = 1;
    check_late = 0;
}

/* Prima colonna di tile della finestra. Con la camera allineata al tile
   la finestra, larga un tile più dello schermo, va bene in due
   posizioni: la colonna in più sta a destra o a sinistra, non visibile.
   Se ne approfitta per non far entrare una colonna nel fotogramma che
   segue la logica, già carico: si aspetta il prossimo, oppure la si
   carica in anticipo in quello prima. */
static int window_tx(int cx) {
    int tx = cx >> 4;

    if ((cx & 15) == 0 && tx > 0 && m_valid &&
        (m_tx0 == tx || m_tx0 == tx - 1)) {
        if (step_frame || cx == cam_x)
            return m_tx0;
        if (cx < cam_x)
            return tx - 1;
    }
    return tx;
}

void vx_begin(int cx, int cy) {
    Page *p = &pages[hidden];
    Rect *r;
    int i, x0, y0, x1, y1;
    int tx0 = window_tx(cx);

    step_frame = 0;
    cam_x = cx;
    cam_y = cy;
    w_x0 = tx0 << 4;
    w_y0 = cy & ~15;
    v_guard(p->base, (unsigned long)p->base + ARENA_SIZE);

    m_update(tx0, cy >> 4);
    pg_window(p);

    /* cancella sprite e scritte lasciati su questa pagina */
    for (i = 0; i < p->nrect; i++) {
        r = &p->r[i];
        x0 = r->x; y0 = r->y; x1 = r->x + r->w; y1 = r->y + r->h;
        if (x0 < w_x0) x0 = w_x0;
        if (y0 < w_y0) y0 = w_y0;
        if (x1 > w_x0 + COLS * 16) x1 = w_x0 + COLS * 16;
        if (y1 > w_y0 + WINH) y1 = w_y0 + WINH;
        if (x0 < x1 && y0 < y1)
            pg_copy(p, x0 >> 2, y0, ((x1 - 1) >> 2) - (x0 >> 2) + 1, y1 - y0);
    }
    p->nrect = 0;
}

void vx_sprite(const unsigned char far *src, int stride, int w, int h,
               int wx, int wy, int key, int flip) {
    blit(src, stride, w, h, wx, wy, key,
         cam_x, cam_y, cam_x + VX_VIEW_W, cam_y + VX_VIEW_H, 1, flip);
}

void vx_solid_make(unsigned char far *planes, const unsigned char far *src,
                   int w, int h) {
    unsigned n = (unsigned)w * (unsigned)h, i;
    int q;

    for (q = 0; q < 4; q++)
        for (i = q; i < n; i += 4)
            *planes++ = src[i];
}

void vx_solid(const unsigned char far *planes, int w, int h, int wx, int wy) {
    Page *p = &pages[hidden];
    int x0 = wx, y0 = wy, x1 = wx + w, y1 = wy + h;
    int cw, ch, q, i0, col;
    unsigned base, count, stride = (unsigned)w >> 2;

    if (x0 < cam_x) x0 = cam_x;
    if (y0 < cam_y) y0 = cam_y;
    if (x1 > cam_x + VX_VIEW_W) x1 = cam_x + VX_VIEW_W;
    if (y1 > cam_y + VX_VIEW_H) y1 = cam_y + VX_VIEW_H;
    cw = x1 - x0;
    ch = y1 - y0;
    if (cw <= 0 || ch <= 0)
        return;

    planes += (unsigned)(y0 - wy) * stride;
    base = p->win + (unsigned)(y0 - w_y0) * STRIDE - (w_x0 >> 2);
    for (q = 0; q < 4; q++) {
        i0 = (q - x0) & 3;
        if (i0 >= cw)
            continue;
        col = x0 - wx + i0;             /* colonna dell'immagine */
        count = (unsigned)(cw - i0 + 3) >> 2;
        V_PLANE(q);
        X_PLANE(vp(base + ((x0 + i0) >> 2), (unsigned)(ch - 1) * STRIDE + count),
                planes + (unsigned)(col & 3) * stride * (unsigned)h + (col >> 2),
                stride, count, ch);
    }
    add_rect(p, x0, y0, cw, ch);
}

void vx_tile(int tile_id, int wx, int wy) {
    if (tile_id <= 0 || tilemap_row_mask(tile_id) == 0)
        return;
    blit(tilemap_tile_ptr(tile_id), 256, 16, 16, wx, wy, 0,
         cam_x, cam_y, cam_x + VX_VIEW_W, cam_y + VX_VIEW_H, 1, 0);
}

void vx_fg_over(int wx, int wy, int w, int h) {
    /* Si ridisegnano celle intere, con la routine veloce dello sfondo.
       Non serve ritagliare: la finestra della pagina è allineata ai tile
       e contiene tutte le celle visibili. Fuori dal rettangolo si
       riscrive ciò che c'è già, o si copre altro che sta comunque
       dietro al primo piano. */
    #define FG_MAX 32
    static const unsigned char far *src[FG_MAX];
    static unsigned dst[FG_MAX], mask[FG_MAX];
    int x0 = wx, y0 = wy, x1 = wx + w, y1 = wy + h;
    int tx, ty, idx, id, n = 0, q, k;
    unsigned base;
    unsigned char attr;

    if (vmap->header.layer_count < 2)
        return;
    if (x0 < cam_x) x0 = cam_x;
    if (y0 < cam_y) y0 = cam_y;
    if (x1 > cam_x + VX_VIEW_W) x1 = cam_x + VX_VIEW_W;
    if (y1 > cam_y + VX_VIEW_H) y1 = cam_y + VX_VIEW_H;
    if (x0 >= x1 || y0 >= y1)
        return;
    x1 = (x1 - 1) >> 4;
    y1 = (y1 - 1) >> 4;
    if (x1 >= (int)vmap->header.width)  x1 = vmap->header.width - 1;
    if (y1 >= (int)vmap->header.height) y1 = vmap->header.height - 1;
    base = pages[hidden].win - (w_x0 >> 2);

    for (ty = y0 >> 4; ty <= y1; ty++) {
        idx = ty * vmap->header.width + (x0 >> 4);
        for (tx = x0 >> 4; tx <= x1; tx++, idx++) {
            attr = vmap->layers[0].attributes[idx];
            if (!(attr & TILE_FOREGROUND))
                continue;
            id = vmap->layers[1].tile_ids[idx];
            if (id == 0)
                continue;
            id = tilemap_resolve_anim(vmap, id, attr);
            mask[n] = tilemap_row_mask(id);
            if (mask[n] == 0)
                continue;
            src[n] = tilemap_tile_ptr(id);
            dst[n] = base + (unsigned)((ty << 4) - w_y0) * STRIDE + (tx << 2);
            n++;
            if (n == FG_MAX) {
                for (q = 0; q < 4; q++) {
                    V_PLANE(q);
                    for (k = 0; k < n; k++)
                        X_CELL_KEY(vp(dst[k], 15 * STRIDE + 4), src[k] + q, mask[k]);
                }
                n = 0;
            }
        }
    }
    if (n == 0)
        return;
    /* Un solo cambio di piano per tutte le celle */
    for (q = 0; q < 4; q++) {
        V_PLANE(q);
        for (k = 0; k < n; k++)
            X_CELL_KEY(vp(dst[k], 15 * STRIDE + 4), src[k] + q, mask[k]);
    }
}

void vx_pixel(int wx, int wy, unsigned char color) {
    Page *p = &pages[hidden];

    if (wx < cam_x || wx >= cam_x + VX_VIEW_W ||
        wy < cam_y || wy >= cam_y + VX_VIEW_H)
        return;
    V_PLANE(wx & 3);
    *vp(p->win + (unsigned)(wy - w_y0) * STRIDE + ((wx >> 2) - (w_x0 >> 2)), 1) = color;
}

void vx_note(int wx, int wy, int w, int h) {
    int x1 = wx + w, y1 = wy + h;

    if (wx < cam_x) wx = cam_x;
    if (wy < cam_y) wy = cam_y;
    if (x1 > cam_x + VX_VIEW_W) x1 = cam_x + VX_VIEW_W;
    if (y1 > cam_y + VX_VIEW_H) y1 = cam_y + VX_VIEW_H;
    if (wx < x1 && wy < y1)
        add_rect(&pages[hidden], wx, wy, x1 - wx, y1 - wy);
}

void vx_overlay(const unsigned char far *src, int sx, int sy, int w, int h,
                int key) {
    vx_sprite(src, 320, w, h, cam_x + sx, cam_y + sy, key, 0);
}

void vx_end(int vsync) {
    Page *p = &pages[hidden];
    unsigned start = p->win + (unsigned)(cam_y - w_y0) * STRIDE +
                     ((cam_x >> 2) - (w_x0 >> 2));

    v_flip(start, cam_x & 3, vsync);
    hidden ^= 1;
}

void vx_statusbar(const unsigned char *bar) {
    vx_statusbar_part(bar, 0, 320);
}

void vx_statusbar_part(const unsigned char *bar, int x, int w) {
    int q;

    v_guard(0, BAR_ROWS * STRIDE);
    for (q = 0; q < 4; q++) {
        V_PLANE(q);
        X_BLIT(vp(x >> 2, (BAR_ROWS - 1) * STRIDE + (w >> 2)), bar + x + q,
               320, w >> 2, BAR_ROWS, -1);
    }
}

/* Confronta le routine in assembly con le gemelle in C su dati casuali.
   Restituisce il numero di prove in cui i risultati differiscono.
   Va chiamata prima del primo fotogramma (sporca lo sfondo in RAM). */
int vx_selftest(void) {
#ifdef HOST
    return 0;
#else
    #define ST_SIZE (STRIDE * 20 + 100)
    static unsigned char a[ST_SIZE], b[ST_SIZE];
    unsigned long seed = 286;
    unsigned i, t, n, rows, so, stride, count, mask;
    int key, errors = 0;
    unsigned char far *src = mpl[0];

    #define RND() ((unsigned)((seed = seed * 1103515245UL + 12345UL) >> 16) & 0x7FFF)
    for (i = 0; i < WINBYTES; i++)
        src[i] = (unsigned char)((RND() & 3) ? RND() : 0);     /* un quarto di zeri */

    for (t = 0; t < 400; t++) {
        memset(a, 0xEE, ST_SIZE);
        memset(b, 0xEE, ST_SIZE);
        so = RND() % 2000;
        switch (t % 6) {
        case 0:
            n = (t & 4) ? 4 : 1 + RND() % STRIDE;
            rows = 1 + RND() % 19;
            c_copy(a + 8, src + so, n, rows);
            vxa_copy(b + 8, src + so, n, rows);
            break;
        case 1:
            stride = 32 + RND() % 300;
            count = 1 + RND() % 20;
            rows = 1 + RND() % 16;
            key = (t & 4) ? (int)(RND() & 255) : ((t & 8) ? 0 : -1);
            c_blit(a + 8, src + so, stride, count, rows, key);
            vxa_blit(b + 8, src + so, stride, count, rows, key);
            break;
        case 2:
            stride = 32 + RND() % 300;
            count = 1 + RND() % 20;
            rows = 1 + RND() % 16;
            key = (int)(RND() & 255);
            c_blit_rev(a + 8, src + so + 80, stride, count, rows, key);
            vxa_blit_rev(b + 8, src + so + 80, stride, count, rows, key);
            break;
        case 4:
            stride = 1 + RND() % 30;
            n = 1 + RND() % stride;
            rows = 1 + RND() % 19;
            c_plane(a + 8, src + so, stride, n, rows);
            vxa_plane(b + 8, src + so, stride, n, rows);
            break;
        case 3:
            c_cell(a + 8, src + so);
            vxa_cell(b + 8, src + so);
            break;
        default:
            mask = (t & 4) ? 0xFFFFu : RND() * 2u + (RND() & 1);
            if (t & 8) {
                c_cell_zero(a + 8);
                vxa_cell_zero(b + 8);
            }
            c_cell_key(a + 8, src + so, mask);
            vxa_cell_key(b + 8, src + so, mask);
            break;
        }
        if (memcmp(a, b, ST_SIZE) != 0)
            errors++;
    }
    m_valid = 0;
    return errors;
#endif
}
