#include <dos.h>
#include <conio.h>
#include <stdio.h>
#include "keyboard.h"

/* Key state array: tracks which keys are currently pressed */
static unsigned char key_state[128];

/* 1 = l'ultimo byte ricevuto era il prefisso 0xE0 (può arrivare in un
   interrupt diverso da quello del tasto) */
static unsigned char ext_prefix = 0;

/* Pointer to the original INT 9 handler */
static void (interrupt far *old_keyboard_handler)(void);

/* Debug: log buffer for scancodes */
#define DEBUG_LOG_SIZE 2048
static struct {
    unsigned char scancode;
    unsigned char type;  /* 0=press, 1=release */
} debug_log[DEBUG_LOG_SIZE];
static unsigned int debug_log_index = 0;

/* Key repeat timeout - auto-release if no events during BIOS repeat pause */
static unsigned int key_timeout[128];
#define KEY_REPEAT_TIMEOUT 1  /* 1 frame (20ms) - aggressively release if no press events */

/* FAST INT 9 keyboard interrupt handler - NO BIOS CHAINING */
/* Read ALL scancodes from buffer and update key state */
/* Send EOI ourselves to avoid BIOS overhead */
/* PS/2 keyboards send extended keys as [0xE0, scancode] pairs */
void interrupt far new_keyboard_handler(void) {
    unsigned char scancode;
    unsigned char actual_scancode;
    int max_reads = 64;  /* Safety limit - allow more scancodes for PS/2 repeat */

    /* Drain ALL scancodes from keyboard buffer */
    /* Port 0x64 bit 0 = 1 means data is available in port 0x60 */
    while ((inp(0x64) & 0x01) && max_reads > 0) {
        max_reads--;
        scancode = inp(0x60);

        /* Filter PS/2 control bytes that are not scancodes */
        /* 0xE0 = extended key prefix, 0xFA = ACK, 0xFE = resend */
        /* 0xAA non si scarta: e' anche il rilascio dello Shift sinistro */
        if (scancode == 0xE0) {
            ext_prefix = 1;
            continue;
        }
        if (scancode == 0xFA || scancode == 0xFE) {
            continue;  /* Skip these, they're not actual key events */
        }

        /* Extract actual scancode (remove release bit) */
        actual_scancode = scancode & 0x7F;

        /* Con Shift premuto la tastiera circonda le frecce di falsi Shift
           (E0 AA, E0 2A, E0 B6, E0 36): lo Shift vero non ha il prefisso */
        if (ext_prefix) {
            ext_prefix = 0;
            if (actual_scancode == KEY_LSHIFT || actual_scancode == KEY_RSHIFT)
                continue;
        }

        /* Log scancode for debugging (non-blocking) */
        if (debug_log_index < DEBUG_LOG_SIZE) {
            debug_log[debug_log_index].scancode = scancode;
            debug_log[debug_log_index].type = (scancode & 0x80) ? 1 : 0;
            debug_log_index++;
        }

        /* Update key state based on bit 7 (0=press, 1=release) */
        if (scancode & 0x80) {
            /* Key released */
            key_state[actual_scancode] = 0;
        } else {
            /* Key pressed - set it every time (even if repeat) */
            key_state[actual_scancode] = 1;
            /* Reset timeout counter on every PRESS (including repeat) */
            key_timeout[actual_scancode] = 0;
        }
    }

    /* Send EOI (End Of Interrupt) to PIC controller */
    /* This acknowledges the interrupt so it can receive more keyboard interrupts */
    /* Port 0x20 = PIC master, 0x20 = EOI command */
    outp(0x20, 0x20);

    /* NO BIOS chaining - we handle everything ourselves */
    /* This eliminates the BIOS overhead that caused 10-second lag */
}

/* Disable keyboard repeat by modifying BIOS keyboard control byte */
/* BIOS data area at 0x40:0x97, bit 3 = "inhibit keyboard repeat" */
void disable_keyboard_repeat(void) {
    unsigned char far *bios_kbd_flags;

    /* Create far pointer to BIOS keyboard control byte at 0x40:0x97 */
    bios_kbd_flags = (unsigned char far *)MK_FP(0x40, 0x97);

    /* Set bit 3 (0x08) to inhibit keyboard repeat */
    *bios_kbd_flags |= 0x08;
}

void enable_keyboard_repeat(void) {
    unsigned char far *bios_kbd_flags;

    /* Create far pointer to BIOS keyboard control byte at 0x40:0x97 */
    bios_kbd_flags = (unsigned char far *)MK_FP(0x40, 0x97);

    /* Clear bit 3 (0x08) to enable keyboard repeat */
    *bios_kbd_flags &= ~0x08;
}

/* Initialize the keyboard interrupt handler */
void init_keyboard(void) {
    int i;

    /* Clear key state array */
    for (i = 0; i < 128; i++) {
        key_state[i] = 0;
    }

    /* Disable keyboard repeat to avoid stuck key issues */
    disable_keyboard_repeat();

    /* Save the old INT 9 handler and install our fast handler */
    old_keyboard_handler = _dos_getvect(0x09);
    _dos_setvect(0x09, new_keyboard_handler);

    printf("[DEBUG] INT 9 handler installed - FAST handler WITHOUT BIOS chaining\n");
}

/* Exposed for debugging */
int last_timeout_release = -1;
int timeout_call_count = 0;  /* Count how many times this function is called */

/* Update keyboard timeouts - auto-release stuck keys during repeat pause */
/* Call this once per game frame to detect blocked release events */
void update_keyboard_timeouts(void) {
    int i;

    timeout_call_count++;  /* Increment counter each time we're called */

    for (i = 0; i < 128; i++) {
        if (key_state[i]) {
            /* Key is currently pressed - increment timeout */
            key_timeout[i]++;

            /* If no PRESS events arrive for ~100ms, key is stuck in repeat pause */
            /* During repeat, PRESS arrives every ~50ms so timeout never reaches this */
            if (key_timeout[i] > KEY_REPEAT_TIMEOUT) {
                last_timeout_release = i;  /* Log which key was released by timeout */
                key_state[i] = 0;
                key_timeout[i] = 0;
            }
        } else {
            /* Key is not pressed - reset timeout */
            key_timeout[i] = 0;
        }
    }
}

/* Print debug log of all scancodes received to file */
void print_keyboard_debug_log(void) {
    unsigned int i;
    FILE *fp;

    /* Open log file */
    fp = fopen("KEYLOG.TXT", "w");
    if (fp == NULL) {
        printf("ERROR: Could not open KEYLOG.TXT for writing\n");
        return;
    }

    fprintf(fp, "=== KEYBOARD DEBUG LOG ===\n");
    fprintf(fp, "Total INT9 events: %u, Timeout calls: %d\n\n", debug_log_index, timeout_call_count);

    for (i = 0; i < debug_log_index; i++) {
        unsigned char sc = debug_log[i].scancode;
        if (debug_log[i].type == 1) {
            /* Release */
            fprintf(fp, "  #%3u: RELEASE 0x%02X (key 0x%02X)\n", i + 1, sc, sc & 0x7F);
        } else {
            /* Press */
            fprintf(fp, "  #%3u: PRESS   0x%02X\n", i + 1, sc);
        }
    }
    fprintf(fp, "===========================\n");

    fclose(fp);
    printf("Keyboard log saved to KEYLOG.TXT\n");
}

/* Cleanup and restore the original keyboard interrupt handler */
void cleanup_keyboard(void) {
    int i;

    /* Restore the original INT 9 handler */
    _dos_setvect(0x09, old_keyboard_handler);

    /* Restore keyboard repeat (was disabled in init_keyboard) */
    enable_keyboard_repeat();

    /* Clear key state */
    for (i = 0; i < 128; i++) {
        key_state[i] = 0;
    }

    /* DISABLED: Skip debug log on read-only media (floppy) */
    /* print_keyboard_debug_log(); */
}

/* Poll keyboard using DIRECT HARDWARE PORT READING (NO BIOS INT 16h) */
/* Read from keyboard controller port 0x64 (status) and 0x60 (data) */
/* Much more stable than INT 16h after extended use */
void poll_keyboard_hardware(void) {
    unsigned char status;
    unsigned char scancode;
    unsigned char actual_scancode;
    int max_reads = 16;
    int i;

    /* Drain ALL available scancodes from keyboard buffer */
    /* Port 0x64 bit 0 = 1 means data is available in port 0x60 */
    while ((inp(0x64) & 0x01) && max_reads > 0) {
        max_reads--;
        scancode = inp(0x60);

        /* Filter out PS/2 control bytes */
        if (scancode == 0xE0 || scancode == 0xFA || scancode == 0xFE || scancode == 0xAA) {
            continue;
        }

        /* Extract actual scancode (remove release bit 7) */
        actual_scancode = scancode & 0x7F;

        /* Update key state */
        if (scancode & 0x80) {
            /* Key released (bit 7 set) */
            key_state[actual_scancode] = 0;
        } else {
            /* Key pressed (bit 7 clear) */
            key_state[actual_scancode] = 1;
        }
    }

    /* Keep unpressed keys at 0 */
    /* (Already done above, but for clarity) */
}

/* Check if a key is currently pressed */
int is_key_pressed(int scancode) {
    if (scancode < 0 || scancode >= 128) {
        return 0;
    }
    return key_state[scancode];
}
