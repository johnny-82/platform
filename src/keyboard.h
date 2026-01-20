#ifndef KEYBOARD_H
#define KEYBOARD_H

/* Keyboard scancode definitions */
#define KEY_ESC   0x01
#define KEY_UP    0x48
#define KEY_DOWN  0x50
#define KEY_LEFT  0x4B
#define KEY_RIGHT 0x4D

/* Public keyboard interface */
void init_keyboard(void);
void cleanup_keyboard(void);
int is_key_pressed(int scancode);

#endif
