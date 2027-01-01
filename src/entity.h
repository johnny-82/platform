#ifndef ENTITY_H
#define ENTITY_H

#include "sprite.h"
#include "tilemap.h"

#define MAX_ENTITIES 32

/* Entity types */
#define ENT_NONE      0
#define ENT_PLAYER    1
#define ENT_ENEMY     2
#define ENT_ITEM      3
#define ENT_ELEVATOR  4
#define ENT_PUSHABLE  5
#define ENT_DOOR      6
#define ENT_SWITCH    7

/* Item subtypes */
#define ITEM_KEY      1   /* Collectible key (param1 = door ID it opens) */
#define ITEM_GENERIC  2   /* Generic item inside wardrobe */
#define ITEM_MEDICINE 3   /* Restores 1 HP (param2 = tile ID) */
#define ITEM_LIFE     4   /* Extra life (param2 = tile ID) */

/* Item flags */
#define ITEM_HIDDEN       0x01 /* Not visible/collectible (inside closed wardrobe/breakable) */
#define ITEM_IN_BREAKABLE 0x02 /* Item hidden inside a breakable group */
#define ITEM_ANIMATED     0x04 /* Tile cycles 4 frames (param2 = base tile) */

/* Door states */
#define DOOR_CLOSED   0
#define DOOR_OPENING  1
#define DOOR_OPEN     2
#define DOOR_CLOSING  3

/* Door flags */
#define DOOR_UNLOCKED    0x01 /* Door unlocked by teleport (no key needed) */
#define DOOR_WARDROBE    0x02 /* Wardrobe: animates FG, no teleport */

/* Elevator states */
#define ELEV_MOVING_FWD  0  /* Moving toward destination */
#define ELEV_PAUSE_FWD   1  /* Paused at destination */
#define ELEV_MOVING_BACK 2  /* Moving back to origin */
#define ELEV_PAUSE_BACK  3  /* Paused at origin */

/* Elevator flags */
#define ELEV_HORIZONTAL  0x01  /* 0=vertical, 1=horizontal */
#define ELEV_INVERT      0x02  /* Start moving in reverse direction */
#define ELEV_FROZEN      0x04  /* Frozen until activated by switch */

/* Pushable flags */
#define PUSH_PULLABLE    0x01  /* Player can also pull (ALT + direction away) */

/* Pushable states */
#define PUSH_IDLE        0  /* Stationary, grid-aligned */
#define PUSH_SLIDING     1  /* Smoothly moving toward next grid position */

/* Pushable tile group: stores tiles extracted from tilemap for rendering */
#define MAX_PUSH_TILES  16
typedef struct {
    int count;
    signed char rel_tx[MAX_PUSH_TILES]; /* Relative tile X from entity top-left */
    signed char rel_ty[MAX_PUSH_TILES]; /* Relative tile Y from entity top-left */
    unsigned char tile_ids[MAX_PUSH_TILES];
} PushableGroup;

extern PushableGroup push_groups[MAX_ENTITIES];

/* Switch subtypes */
#define SWITCH_PRESSURE  0  /* Activates when player/pushable stands on it */
#define SWITCH_LEVER     1  /* Toggle with ALT key */

/* Switch action types (stored in flags bits 0-2) */
#define SWACT_DOOR       0  /* Toggle DOOR_UNLOCKED on doors (default) */
#define SWACT_ELEVATOR   1  /* Freeze/unfreeze elevators by group_id */
#define SWACT_PASSAGE    2  /* Clear/restore tile group by group_id */
#define SWACT_MASK       0x07

/* Switch states */
#define SWITCH_OFF       0
#define SWITCH_ON        1

/* Saved passage tiles for reversible switch actions */
#define MAX_PASSAGE_TILES 32
#define MAX_PASSAGES       4

typedef struct {
    unsigned char group_id;
    unsigned char layer[MAX_PASSAGE_TILES];
    int count;
    short tx[MAX_PASSAGE_TILES];
    short ty[MAX_PASSAGE_TILES];
    unsigned char tile_ids[MAX_PASSAGE_TILES];
    unsigned char attrs[MAX_PASSAGE_TILES];
} PassageSave;

/* Player animation frames */
/* Solo frame rivolti a destra: verso sinistra li specchia il disegno.
   Stesso ordine di PLAYER_LAYOUT in tools/skeleton_editor.py, che crea
   player.spr con il pulsante "Esporta player.spr". */
#define PFRAME_STAND     0
#define PFRAME_WALK      1
#define PFRAME_WALK_N    12
#define PFRAME_CROUCH    13
#define PFRAME_INTERACT  14
#define PFRAME_CLIMB     15
#define PFRAME_CLIMB_N   4
#define CLIMB_ANIM_DELAY 4   /* passi per frame sulla scala: gli fps di player.spr
                                valgono per la camminata */
#define PFRAME_RUN       19  /* se player.spr non li ha, si usa la camminata */
#define PFRAME_RUN_N     12
#define RUN_ANIM_DELAY   1   /* passi per frame nella corsa */
#define PFRAME_WAIT      31  /* attesa: tutti i frame da qui alla fine del file */
#define WAIT_ANIM_DELAY  2   /* passi per frame: 9 fps */
#define WAIT_START       90  /* passi da fermo prima che parta: circa 5 secondi */

/* Door animation */
#define DOOR_ANIM_FRAMES 2   /* Consecutive tiles in tileset */
#define DOOR_ANIM_SPEED  4   /* Game ticks per animation step */
#define DOOR_OPEN_PAUSE  18  /* Ticks to show fully-open frame before teleport */

typedef struct {
    int type;              /* ENT_NONE = slot is free */
    int subtype;           /* Variant (enemy type, item type, etc.) */
    int x, y;              /* World position */
    int vx, vy;            /* Velocity */
    int w, h;              /* Bounding box (from sprite header) */
    SpriteSheet *sprite;   /* Pointer to loaded sprite */
    int current_frame;     /* Current animation frame */
    int anim_counter;      /* Counter for animation delay */
    int anim_delay;        /* Frames between animation steps */
    int on_ground;         /* 1 = on ground, 0 = in air */
    int on_ladder;         /* 1 = climbing ladder */
    int running;           /* 1 = corre (solo giocatore) */
    int facing;            /* 0 = right, 1 = left */
    int active;            /* 1 = active, 0 = deactivated */
    int state;             /* Generic state (IDLE, PATROL, DEAD...) */
    int health;            /* Hit points */
    int timer;             /* Generic countdown for states */
    int param1, param2, param3; /* Entity-specific parameters */
    unsigned char flags;   /* Bitflags specific to type */
} Entity;

/* Global entity array */
extern Entity entities[MAX_ENTITIES];

/* Initialize all entity slots to empty */
void init_entities(void);

/* Spawn entity in first free slot, returns pointer or NULL if full */
Entity* spawn_entity(int type, int x, int y, SpriteSheet *spr);

/* Advance animation frame if entity is moving */
void update_entity_animation(Entity *e);

/* Nemico: subtype = velocità (px/tick, 0 = 1), param1 = vita (0 = 1),
   param3 = pausa in tick quando si gira. */

/* Appoggia l'entità sul pavimento: la alza se è dentro un muro,
   la abbassa se è sospesa. */
void place_on_floor(Entity *e, Tilemap *map);

/* Pattuglia: cammina e si gira davanti a muri e bordi */
void update_enemy(Entity *e, Tilemap *map);

/* Update player animation based on state (facing, crouching, interacting) */
void update_player_animation(Entity *p);

#endif /* ENTITY_H */
