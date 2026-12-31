#ifndef KEYBOARD_H
#define KEYBOARD_H

/* Keyboard scancode definitions */
#define KEY_ESC   0x01
#define KEY_1     0x02
#define KEY_CTRL  0x1D  /* Left Control — fire weapon */
#define KEY_ALT   0x38  /* Left Alt — use item / interact */
#define KEY_ENTER 0x1C
#define KEY_F2    0x3C  /* Fotogrammi liberi / bloccati a 35 al secondo */
#define KEY_SPACE 0x39
#define KEY_LSHIFT 0x2A /* Shift: corsa */
#define KEY_RSHIFT 0x36
#define KEY_UP    0x48
#define KEY_DOWN  0x50
#define KEY_LEFT  0x4B
#define KEY_RIGHT 0x4D

/* Public keyboard interface */
void init_keyboard(void);
void cleanup_keyboard(void);
int is_key_pressed(int scancode);
void update_keyboard_timeouts(void);  /* Call once per frame to auto-release stuck keys */
void poll_keyboard_hardware(void);    /* Poll keyboard via direct hardware port reading */

/* Debug: last scancode released by timeout */
extern int last_timeout_release;
extern int timeout_call_count;

#endif
