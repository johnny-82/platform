#include <dos.h>
#include "keyboard.h"

/* Key state array: tracks which keys are currently pressed */
static unsigned char key_state[128];

/* Pointer to the original INT 9 handler */
static void (interrupt far *old_keyboard_handler)(void);

/* FAST INT 9 keyboard interrupt handler */
/* Does ONLY what's necessary: read scancode, update state, send EOI */
/* CRITICAL: NO chaining to BIOS handler - BIOS handler is slow! */
void interrupt far new_keyboard_handler(void) {
    unsigned char scancode;

    /* Read scancode from keyboard controller */
    scancode = inp(0x60);

    /* Update key state based on bit 7 (0=press, 1=release) */
    if (scancode & 0x80) {
        /* Key released */
        key_state[scancode & 0x7F] = 0;
    } else {
        /* Key pressed */
        key_state[scancode] = 1;
    }

    /* Send End-Of-Interrupt signal to PIC */
    outp(0x20, 0x20);

    /* IMPORTANT: Do NOT chain to BIOS handler (_chain_intr) */
    /* The BIOS handler is SLOW and causes rendering lag during key repeat */
    /* We handle all we need, so skip it entirely */
}

/* Initialize the keyboard interrupt handler */
void init_keyboard(void) {
    int i;

    /* Clear key state array */
    for (i = 0; i < 128; i++) {
        key_state[i] = 0;
    }

    /* Save the old INT 9 handler */
    old_keyboard_handler = _dos_getvect(0x09);

    /* Install the new INT 9 handler */
    _dos_setvect(0x09, new_keyboard_handler);
}

/* Cleanup and restore the original keyboard interrupt handler */
void cleanup_keyboard(void) {
    int i;

    /* Restore the original INT 9 handler */
    _dos_setvect(0x09, old_keyboard_handler);

    /* Clear key state */
    for (i = 0; i < 128; i++) {
        key_state[i] = 0;
    }
}

/* Check if a key is currently pressed */
int is_key_pressed(int scancode) {
    if (scancode < 0 || scancode >= 128) {
        return 0;
    }
    return key_state[scancode];
}
