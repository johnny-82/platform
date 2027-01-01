#ifndef VX_H
#define VX_H

/* VX - grafica in Mode X con scorrimento hardware.
 *
 * Memoria video (64 KB per piano, 4 pixel per byte):
 *   0     .. 1343   barra di stato (16 righe), mostrata con lo schermo
 *                   diviso (line compare): non scorre e non costa nulla
 *   1536  .. 33535  pagina 0
 *   33536 .. 65535  pagina 1
 * Le righe sono lunghe 84 byte (336 pixel): 320 visibili + una colonna
 * di tile di margine. Ogni pagina contiene una "finestra" di 21x13 tile
 * allineata ai tile; lo schermo ne mostra una parte scelta con
 * l'indirizzo di partenza del CRTC e il registro di spostamento fine.
 * Scorrendo, la finestra si sposta dentro la sua zona di memoria: quando
 * arriva al bordo viene riportata indietro con una copia (raro).
 * Nessuna pagina attraversa mai il limite dei 64 KB: non tutte le schede
 * SVGA riavvolgono l'indirizzo come la VGA originale.
 *
 * Lo sfondo "pulito" (tile dei due livelli già composti, senza sprite)
 * sta in RAM, in formato planare e organizzato a toro: da lì si
 * ripristina ciò che gli sprite hanno coperto e si copiano le colonne e
 * le righe di tile che entrano nella finestra.
 *
 * Tutte le coordinate sono in pixel del mondo.
 */

#include "tilemap.h"

#define VX_VIEW_W   320
#define VX_VIEW_H   184     /* area di gioco; sotto c'è la barra di stato */

int  vx_init(Tilemap *map);     /* 0 = memoria insufficiente */
void vx_shutdown(void);

/* I tile della mappa sono cambiati (porte, tile rotti, animazioni...):
   al prossimo fotogramma vengono ridisegnati solo quelli diversi. */
void vx_tiles_changed(void);

/* Come sopra, ma il controllo può slittare di qualche fotogramma (al più
   3) per non cadere in uno già pesante. Da chiamare a ogni passo. */
void vx_tiles_check(void);

/* Inizio del fotogramma: prepara la pagina nascosta per la camera data
   (sfondo aggiornato, sprite del fotogramma precedente cancellati). */
void vx_begin(int cam_x, int cam_y);

/* Immagine lineare (stride byte per riga) con colore trasparente "key"
   (key < 0: opaca). Ritagliata sull'area visibile. flip = 1 la
   specchia in orizzontale (richiede key >= 0): costa come il disegno
   normale e non serve tenere in memoria i frame per la sinistra. */
void vx_sprite(const unsigned char far *src, int stride, int w, int h,
               int wx, int wy, int key, int flip);

/* Immagine senza parti trasparenti, già divisa nei quattro piani (w / 4
   byte per riga, un piano dopo l'altro; w multiplo di 4): il disegno più
   veloce, per casse e ascensori. vx_solid_make la prepara da una lineare. */
void vx_solid(const unsigned char far *planes, int w, int h, int wx, int wy);
void vx_solid_make(unsigned char far *planes, const unsigned char far *src,
                   int w, int h);

/* Tile del tileset, colore 0 trasparente (oggetti, ascensori, casse). */
void vx_tile(int tile_id, int wx, int wy);

/* Ridisegna i tile di primo piano (TILE_FOREGROUND) sopra un rettangolo. */
void vx_fg_over(int wx, int wy, int w, int h);

/* Singolo pixel; chi lo usa dichiara poi la zona toccata con vx_note. */
void vx_pixel(int wx, int wy, unsigned char color);
void vx_note(int wx, int wy, int w, int h);

/* Riquadro preso da un buffer lineare 320 x N, in coordinate di schermo. */
void vx_overlay(const unsigned char far *src, int sx, int sy, int w, int h,
                int key);

/* Fine del fotogramma: mostra la pagina (vsync != 0: al ritorno verticale). */
void vx_end(int vsync);

/* Barra di stato: immagine lineare 320x16. */
void vx_statusbar(const unsigned char *bar);
/* Solo le colonne da x a x+w (multipli di 4) della stessa immagine. */
void vx_statusbar_part(const unsigned char *bar, int x, int w);

/* Autoverifica assembly contro C (0 = tutto uguale). Solo prima del
   primo fotogramma. */
int vx_selftest(void);

#endif
