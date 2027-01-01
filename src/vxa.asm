; VXA - cicli interni di vx.c in assembly (80286, modello large).
; Convenzione __cdecl di Open Watcom: chiamata far, argomenti sullo
; stack da [bp+6], puntatori far come offset:segmento.
; Ogni routine ha il suo gemello in C dentro vx.c (c_copy, c_blit...):
; "game -t" li confronta su dati casuali prima di misurare.

        cpu 286
        bits 16

segment VXA_TEXT public class=CODE align=2

global _vxa_copy, _vxa_blit, _vxa_blit_rev, _vxa_plane, _vxa_cell4, _vxa_cell, _vxa_cell_key, _vxa_cell_zero

%macro ENTER_ 0
        push    bp
        mov     bp, sp
        push    bx
        push    si
        push    di
        push    ds
        push    es
        cld
%endmacro

%macro LEAVE_ 0
        pop     es
        pop     ds
        pop     di
        pop     si
        pop     bx
        pop     bp
        retf
%endmacro

%macro KPX 2                            ; pixel %1, sorgente a %2
        mov     al, [si+(%2)]
        cmp     al, ah
        je      %%skip
        mov     [es:di+%1], al
%%skip:
%endmacro

; void vxa_copy(u8 far *dst, const u8 far *src, unsigned n, unsigned rows)
; Copia "rows" righe di n byte; le righe distano 84 byte in entrambi.
_vxa_copy:
        ENTER_
        les     di, [bp+6]
        lds     si, [bp+10]
        mov     ax, [bp+14]
        mov     dx, [bp+16]
        cmp     ax, 4
        je      .four
        mov     bx, 84
        sub     bx, ax
.row:   mov     cx, ax
        shr     cx, 1
        rep     movsw
        adc     cx, cx
        rep     movsb
        add     si, bx
        add     di, bx
        dec     dx
        jnz     .row
        jmp     short .done
.four:  movsw                           ; colonna di un tile: caso più frequente
        movsw
        add     si, 80
        add     di, 80
        dec     dx
        jnz     .four
.done:  LEAVE_

; void vxa_blit(u8 far *dst, const u8 far *src, unsigned sstride,
;               unsigned count, unsigned rows, int key)
; Per ogni riga prende "count" pixel dalla sorgente, uno ogni 4 byte, e
; li scrive di seguito. Passo della destinazione 84. key < 0: opaco.
_vxa_blit:
        ENTER_
        les     di, [bp+6]
        lds     si, [bp+10]
        mov     bx, [bp+14]
        mov     ax, [bp+16]
        shl     ax, 2
        sub     bx, ax                  ; avanzamento sorgente a fine riga
        mov     dx, 84
        sub     dx, [bp+16]             ; avanzamento destinazione
        mov     ax, [bp+20]
        or      ax, ax
        js      .orow
        mov     ah, al
.krow:  mov     cx, [bp+16]
        shr     cx, 2
        jz      .krem
.kpx4:  KPX     0, 0                    ; quattro pixel per giro
        KPX     1, 4
        KPX     2, 8
        KPX     3, 12
        add     si, 16
        add     di, 4
        dec     cx
        jnz     .kpx4
.krem:  mov     cx, [bp+16]
        and     cx, 3
        jz      .kend
.kpx:   KPX     0, 0
        add     si, 4
        inc     di
        dec     cx
        jnz     .kpx
.kend:  add     si, bx
        add     di, dx
        dec     word [bp+18]
        jnz     .krow
        jmp     short .done
.orow:  mov     cx, [bp+16]
.opx:   mov     al, [si]
        add     si, 4
        stosb
        loop    .opx
        add     si, bx
        add     di, dx
        dec     word [bp+18]
        jnz     .orow
.done:  LEAVE_

; void vxa_blit_rev(u8 far *dst, const u8 far *src, unsigned sstride,
;                   unsigned count, unsigned rows, int key)
; Come vxa_blit ma legge la sorgente all'indietro: src è il pixel che
; finisce più a sinistra. Sempre con colore trasparente.
_vxa_blit_rev:
        ENTER_
        les     di, [bp+6]
        lds     si, [bp+10]
        mov     bx, [bp+16]
        shl     bx, 2
        add     bx, [bp+14]             ; dalla fine di una riga all'inizio della successiva
        mov     dx, 84
        sub     dx, [bp+16]
        mov     ah, [bp+20]
.row:   mov     cx, [bp+16]
        shr     cx, 2
        jz      .rem
.px4:   KPX     0, 0
        KPX     1, -4
        KPX     2, -8
        KPX     3, -12
        sub     si, 16
        add     di, 4
        dec     cx
        jnz     .px4
.rem:   mov     cx, [bp+16]
        and     cx, 3
        jz      .end
.px:    KPX     0, 0
        sub     si, 4
        inc     di
        dec     cx
        jnz     .px
.end:   add     si, bx
        add     di, dx
        dec     word [bp+18]
        jnz     .row
        LEAVE_

; void vxa_plane(u8 far *dst, const u8 far *src, unsigned sstride,
;                unsigned n, unsigned rows)
; Copia righe di n byte già pronte per un piano. Passo della sorgente
; sstride, della destinazione 84.
_vxa_plane:
        ENTER_
        les     di, [bp+6]
        lds     si, [bp+10]
        mov     ax, [bp+16]
        mov     bx, [bp+14]
        sub     bx, ax
        mov     dx, 84
        sub     dx, ax
.row:   mov     cx, ax
        shr     cx, 1
        rep     movsw
        adc     cx, cx
        rep     movsb
        add     si, bx
        add     di, dx
        dec     word [bp+18]
        jnz     .row
        LEAVE_

; void vxa_cell4(u8 far * far *planes, unsigned off, const u8 far *src)
; Un tile già diviso in piani (4 x 64 byte) nei quattro piani dello
; sfondo in RAM, a "off" byte dall'inizio di ognuno. Passo 84.
_vxa_cell4:
        ENTER_
        lds     si, [bp+12]
        mov     cx, 4
.plane: les     di, [bp+6]
        les     di, [es:di]
        add     di, [bp+10]
        add     word [bp+6], 4
%rep 16
        movsw
        movsw
        add     di, 80
%endrep
        dec     cx
        jnz     .plane
        LEAVE_

; void vxa_cell(u8 far *dst, const u8 far *src)
; Un piano di un tile 16x16 opaco: 4 byte per 16 righe.
; Sorgente: tileset (riga successiva a +256). Destinazione: passo 84.
_vxa_cell:
        ENTER_
        les     di, [bp+6]
        lds     si, [bp+10]
        mov     dx, 16
.row:   mov     al, [si]
        mov     ah, [si+4]
        stosw
        mov     al, [si+8]
        mov     ah, [si+12]
        stosw
        add     si, 256
        add     di, 80
        dec     dx
        jnz     .row
        LEAVE_

; void vxa_cell_key(u8 far *dst, const u8 far *src, unsigned mask)
; Come sopra ma il colore 0 è trasparente; il bit N di mask dice se la
; riga N contiene qualcosa.
_vxa_cell_key:
        ENTER_
        les     di, [bp+6]
        lds     si, [bp+10]
        mov     bx, [bp+14]
        mov     dx, 16
.row:   shr     bx, 1
        jnc     .next
        mov     al, [si]
        or      al, al
        jz      .a
        mov     [es:di], al
.a:     mov     al, [si+4]
        or      al, al
        jz      .b
        mov     [es:di+1], al
.b:     mov     al, [si+8]
        or      al, al
        jz      .c
        mov     [es:di+2], al
.c:     mov     al, [si+12]
        or      al, al
        jz      .next
        mov     [es:di+3], al
.next:  add     si, 256
        add     di, 84
        dec     dx
        jnz     .row
        LEAVE_

; void vxa_cell_zero(u8 far *dst)
_vxa_cell_zero:
        ENTER_
        les     di, [bp+6]
        xor     ax, ax
        mov     dx, 16
.row:   stosw
        stosw
        add     di, 80
        dec     dx
        jnz     .row
        LEAVE_
