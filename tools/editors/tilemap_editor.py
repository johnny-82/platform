"""Tilemap editor for level design with collision attributes"""

import copy
import colorsys
import pygame
import sys
import numpy as np
from typing import Optional, Tuple, Dict, List
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, RawTilesetFormat, TilemapFormat, VGAPalette


class TilemapEditor:
    """Tilemap editor with tile painting and attribute editing"""

    # Tilemap constants
    TILE_SIZE = 16
    DEFAULT_WIDTH = 64
    DEFAULT_HEIGHT = 12

    # Tile attributes (bitflags, must match src/tilemap.h)
    TILE_NONE = 0x00
    TILE_SOLID = 0x01
    TILE_PLATFORM = 0x02
    TILE_DAMAGE = 0x04
    TILE_LADDER = 0x08
    TILE_BREAKABLE = 0x10
    TILE_ANIMATED = 0x20
    TILE_FOREGROUND = 0x40

    ATTRIBUTES = [
        ("Nessuno", TILE_NONE),
        ("Solid", TILE_SOLID),
        ("Platform", TILE_PLATFORM),
        ("Damage", TILE_DAMAGE),
        ("Ladder", TILE_LADDER),
        ("Breakable", TILE_BREAKABLE),
        ("Animated", TILE_ANIMATED),
        ("Foreground", TILE_FOREGROUND),
    ]

    # Entity types (must match src/entity.h)
    ENT_NONE = 0
    ENT_PLAYER = 1
    ENT_ENEMY = 2
    ENT_ITEM = 3
    ENT_ELEVATOR = 4
    ENT_PUSHABLE = 5
    ENT_DOOR = 6
    ENT_SWITCH = 7

    ENTITY_NAMES = {
        ENT_PLAYER: "Player",
        ENT_ENEMY: "Enemy",
        ENT_ITEM: "Item",
        ENT_ELEVATOR: "Elevator",
        ENT_PUSHABLE: "Pushable",
        ENT_DOOR: "Door",
        ENT_SWITCH: "Switch",
    }

    ENTITY_COLORS = {
        ENT_PLAYER: (0, 255, 0),
        ENT_ENEMY: (255, 0, 0),
        ENT_ITEM: (255, 255, 0),
        ENT_ELEVATOR: (0, 200, 255),
        ENT_PUSHABLE: (200, 120, 0),
        ENT_DOOR: (200, 0, 200),
        ENT_SWITCH: (255, 150, 0),
    }

    # Editing modes (can be combined)
    MODE_PAINT = 0
    MODE_ATTRIBUTES = 1

    # Layout - Tile picker (16x16 grid, all 256 tiles)
    TILE_PICKER_X = 30
    TILE_PICKER_Y = 160
    TILE_PICKER_SWATCH = 32
    TILE_PICKER_SPACING = 1
    TILE_PICKER_COLS = 16
    TILE_PICKER_ROWS = 16

    # Attributes panel (below picker) - computed from picker dimensions
    ATTRS_X = 30
    ATTRS_Y = TILE_PICKER_Y + (TILE_PICKER_SWATCH + TILE_PICKER_SPACING) * TILE_PICKER_ROWS + TILE_PICKER_SPACING + 30

    # Map viewport (right of picker)
    MAP_VIEW_X = TILE_PICKER_X + (TILE_PICKER_SWATCH + TILE_PICKER_SPACING) * TILE_PICKER_COLS + TILE_PICKER_SPACING + 20
    MAP_VIEW_Y = 160
    MAP_VIEW_WIDTH = 1920 - MAP_VIEW_X - 20
    MAP_VIEW_HEIGHT = 650

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_TILE_BG = (20, 20, 20)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TEXT = (200, 200, 200)
    ATTR_COLORS = {
        TILE_NONE: (60, 60, 60),
        TILE_SOLID: (150, 150, 150),
        TILE_PLATFORM: (0, 200, 0),
        TILE_DAMAGE: (220, 0, 0),
        TILE_LADDER: (200, 200, 0),
        TILE_BREAKABLE: (200, 120, 0),
        TILE_ANIMATED: (0, 180, 200),
        TILE_FOREGROUND: (200, 0, 200),
    }

    # 32 distinct colors for group IDs 1-32
    GROUP_COLORS = [
        (0, 0, 0),         # 0 = unused (no group)
        (255, 80, 80),     # 1 red
        (80, 255, 80),     # 2 green
        (80, 80, 255),     # 3 blue
        (255, 255, 80),    # 4 yellow
        (255, 80, 255),    # 5 magenta
        (80, 255, 255),    # 6 cyan
        (255, 160, 80),    # 7 orange
        (160, 80, 255),    # 8 purple
        (80, 200, 160),    # 9 teal
        (200, 200, 80),    # 10 lime
        (255, 120, 160),   # 11 pink
        (120, 160, 255),   # 12 sky blue
        (200, 120, 80),    # 13 brown
        (160, 255, 120),   # 14 light green
        (200, 160, 255),   # 15 lavender
    ] + [  # 16-32: generated via HSV with varying hue/saturation
        tuple(int(c * 255) for c in colorsys.hsv_to_rgb((i - 16) / 17.0, 0.7 + 0.3 * ((i - 16) % 2), 0.9))
        for i in range(16, 33)
    ]

    def __init__(self, palette: VGAPalette, width: int = 1280, height: int = 720):
        """Initialize tilemap editor"""
        self.palette = palette
        self.width = width
        self.height = height

        # Tileset
        self.tileset_data = np.zeros((256, 256), dtype=np.uint8)
        self.selected_tile = 1

        # Multi-tile brush selection
        self.brush_w = 1  # columns
        self.brush_h = 1  # rows
        self.picker_drag_start = -1
        self.picker_drag_end = -1
        self._picker_dragging = False
        self._last_brush_pos = (-1, -1)  # last painted brush position for drag stepping

        # Tilemap data (2 layers: BG + FG)
        self.map_width = self.DEFAULT_WIDTH
        self.map_height = self.DEFAULT_HEIGHT
        self.tile_ids = np.zeros((self.map_height, self.map_width), dtype=np.uint8)
        self.attributes = np.zeros((self.map_height, self.map_width), dtype=np.uint8)
        self.fg_tile_ids = np.zeros((self.map_height, self.map_width), dtype=np.uint8)
        self.group_ids = np.zeros((self.map_height, self.map_width), dtype=np.uint8)

        # Layer editing
        self.LAYER_BG = 0
        self.LAYER_FG = 1
        self.LAYER_BOTH = 2
        self.active_layer = self.LAYER_BG
        # FG visibility: 0=Off, 1=On (with dim/transparency), 2=Full (no effects)
        self.FG_OFF = 0
        self.FG_ON = 1
        self.FG_FULL = 2
        self.show_fg = self.FG_ON

        # View (float camera for sub-tile precision)
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.zoom_level = 1.0
        self.ZOOM_MIN = 0.5
        self.ZOOM_MAX = 5.0
        self.ZOOM_STEP = 0.25
        self.SCROLL_SPEED = 3

        # Editing mode (both can be active)
        self.paint_tiles = True
        self.paint_attributes = False
        self.selected_attribute = self.TILE_SOLID

        # Group painting mode
        self.paint_groups = False
        self.selected_group_id = 1  # 1-32

        # Group drag state (right-click drag to move group_ids)
        self._grp_dragging = False
        self._grp_drag_gid = 0
        self._grp_drag_tiles = []  # list of (rel_x, rel_y) relative to bbox top-left
        self._grp_drag_origin = (0, 0)  # bbox top-left in tile coords
        self._grp_drag_offset = (0, 0)  # click offset inside bbox
        self._grp_drag_current = (0, 0)  # current drag position (tile coords)

        # Hover state for attribute display
        self.hover_attribute = 0
        self.hover_map_pos = (-1, -1)  # (map_x, map_y) under cursor

        # Tile cache for rendering
        self._tile_cache = {}  # (tile_id, zoom) -> pygame.Surface
        self._cache_palette_id = None

        # Map list (files)
        self.map_files: List[str] = []
        self.current_map_file = ""

        # Resize fields
        self.resize_w_text = ""
        self.resize_h_text = ""
        self.resize_editing = -1  # -1=none, 0=width, 1=height

        # Door animation preview state
        self._door_preview_frame = 0
        self._door_preview_timer = 0
        self.DOOR_PREVIEW_SPEED = 30  # pygame frames between animation steps
        self.DOOR_ANIM_FRAMES = 3  # chiusa, metà, aperta

        # Font
        self.font_small = pygame.font.Font(None, 22)
        self.font_label = pygame.font.Font(None, 18)
        self.font_btn = pygame.font.Font(None, 24)

        # Dirty flag (unsaved changes)
        self.dirty = False

        # Undo/redo (snapshot-based)
        self._undo_stack = []
        self._redo_stack = []
        self.UNDO_MAX = 10

        # Objects (map entities for v2)
        self.objects = []  # list of dicts: {type, subtype, x, y, param1, param2, param3, flags}
        self.object_mode = False
        self.selected_object = -1  # index into self.objects, -1 = none
        self.dragging_object = False
        self._obj_drag_button = 1  # 1=left, 3=right
        self.object_drag_offset = (0, 0)
        self.object_place_type = self.ENT_PLAYER  # type to place on click

        # Object field editing (click-to-edit for subtype, param1, param2)
        self.obj_editing_field = -1  # -1=none, 0=subtype, 1=param1, 2=param2
        self.obj_field_text = ""
        self._obj_field_rects = []  # [(pygame.Rect, field_index), ...]
        self._wardrobe_cb_rect = None  # Wardrobe checkbox rect for door entities

        # Dropdown state for object fields
        self._dropdown_open = -1  # field index with open dropdown, -1=closed
        self._dropdown_options = []  # [(value, label), ...]
        self._dropdown_rects = []  # [pygame.Rect, ...] one per option
        self._dropdown_field_rect = None  # Rect of the field that opened the dropdown
        self._dropdown_scroll = 0  # scroll offset (number of items skipped)

        # Selection mode
        self.select_mode = False
        self.selecting = False
        self.selection_start = (-1, -1)
        self.selection_end = (-1, -1)
        self.selection_rect = None  # (x, y, w, h)
        self.paste_mode = False
        self.clipboard = None  # {width, height, bg, fg, attrs}

        # Selection move mode (right-click drag or Ctrl+drag)
        self._sel_moving = False
        self._sel_move_button = 0        # 1 = Ctrl+left, 3 = right
        self._sel_move_offset = (0, 0)   # click offset inside selection rect
        self._sel_move_current_pos = (0, 0)  # current top-left of moving selection
        self._sel_move_original_rect = None
        self._sel_move_clipboard = None

        # Measure tool
        self.measure_active = False
        self.measure_start = (-1, -1)  # tile coords (map_x, map_y)

        # Flood fill mode
        self.fill_mode = False

        # Tile locking (session-only, set of tile IDs)
        self.locked_tiles = set()

        # Shape drawing (right-click drag: line, Shift+right-click: filled rect)
        self._shape_drawing = False
        self._shape_start = (-1, -1)  # tile coords
        self._shape_end = (-1, -1)
        self._shape_type = 0  # 0=line, 1=filled rect

        # Object navigation by type (arrows in object panel)
        self._obj_nav_index = {}  # type -> current index
        self._obj_nav_btns = []  # [(rect, etype, delta), ...]

        # Confirmation popup state
        self._confirm_active = False
        self._confirm_title = ""
        self._confirm_message = ""
        self._confirm_action = None  # callable
        self._confirm_btn_yes = None
        self._confirm_btn_no = None

    def _invalidate_tile_cache(self):
        """Clear all cached tile surfaces"""
        self._tile_cache.clear()

    def _clamp_camera(self):
        """Clamp camera to valid range based on current zoom"""
        zoomed_tile = self.TILE_SIZE * self.zoom_level
        visible_x = self.MAP_VIEW_WIDTH / zoomed_tile
        visible_y = self.MAP_VIEW_HEIGHT / zoomed_tile
        max_x = max(0.0, self.map_width - visible_x)
        max_y = max(0.0, self.map_height - visible_y)
        self.camera_x = max(0.0, min(self.camera_x, max_x))
        self.camera_y = max(0.0, min(self.camera_y, max_y))

    def _center_camera_on(self, world_x, world_y):
        """Center camera on a world position (in pixels)"""
        zoomed_tile = self.TILE_SIZE * self.zoom_level
        visible_x = self.MAP_VIEW_WIDTH / zoomed_tile
        visible_y = self.MAP_VIEW_HEIGHT / zoomed_tile
        self.camera_x = world_x / self.TILE_SIZE - visible_x / 2
        self.camera_y = world_y / self.TILE_SIZE - visible_y / 2
        self._clamp_camera()

    def _navigate_to_object(self, etype, delta):
        """Navigate to the next/prev object of the given type"""
        typed_objs = [(i, o) for i, o in enumerate(self.objects) if o['type'] == etype]
        if not typed_objs:
            return
        cur = self._obj_nav_index.get(etype, -1)
        cur = (cur + delta) % len(typed_objs)
        self._obj_nav_index[etype] = cur
        idx, obj = typed_objs[cur]
        self.selected_object = idx
        self._center_camera_on(obj['x'] + self.TILE_SIZE // 2, obj['y'] + self.TILE_SIZE // 2)

    # ── Undo/Redo ─────────────────────────────────────────────

    def push_undo(self):
        """Save current map state to undo stack"""
        import copy
        snapshot = (
            self.tile_ids.copy(),
            self.fg_tile_ids.copy(),
            self.attributes.copy(),
            self.map_width,
            self.map_height,
            copy.deepcopy(self.objects),
            self.group_ids.copy(),
        )
        self._undo_stack.append(snapshot)
        if len(self._undo_stack) > self.UNDO_MAX:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def _restore_snapshot(self, snapshot):
        """Restore map state from a snapshot tuple"""
        import copy
        if len(snapshot) >= 7:
            tiles, fg, attrs, w, h, objs, grp = snapshot
            self.objects = copy.deepcopy(objs)
            self.group_ids = grp.copy()
        elif len(snapshot) == 6:
            tiles, fg, attrs, w, h, objs = snapshot
            self.objects = copy.deepcopy(objs)
            self.group_ids = np.zeros((h, w), dtype=np.uint8)
        else:
            tiles, fg, attrs, w, h = snapshot
            self.group_ids = np.zeros((h, w), dtype=np.uint8)
        self.tile_ids = tiles.copy()
        self.fg_tile_ids = fg.copy()
        self.attributes = attrs.copy()
        self.map_width = w
        self.map_height = h
        self.resize_w_text = str(w)
        self.resize_h_text = str(h)
        self._clamp_camera()
        self.dirty = True

    def undo(self) -> bool:
        """Undo last action. Returns True if successful."""
        import copy
        if not self._undo_stack:
            return False
        current = (
            self.tile_ids.copy(),
            self.fg_tile_ids.copy(),
            self.attributes.copy(),
            self.map_width,
            self.map_height,
            copy.deepcopy(self.objects),
            self.group_ids.copy(),
        )
        self._redo_stack.append(current)
        self._restore_snapshot(self._undo_stack.pop())
        return True

    def redo(self) -> bool:
        """Redo last undone action. Returns True if successful."""
        import copy
        if not self._redo_stack:
            return False
        current = (
            self.tile_ids.copy(),
            self.fg_tile_ids.copy(),
            self.attributes.copy(),
            self.map_width,
            self.map_height,
            copy.deepcopy(self.objects),
            self.group_ids.copy(),
        )
        self._undo_stack.append(current)
        self._restore_snapshot(self._redo_stack.pop())
        return True

    # ── Selection / Clipboard ────────────────────────────────

    def _cancel_selection(self):
        """Reset all selection state"""
        self.selecting = False
        self.selection_start = (-1, -1)
        self.selection_end = (-1, -1)
        self.selection_rect = None
        self.paste_mode = False
        if self.active_layer == self.LAYER_BOTH:
            self.active_layer = self.LAYER_BG

    def cancel_selection(self) -> bool:
        """Cancel selection or paste mode. Returns True if something was cancelled."""
        had = self.selecting or self.selection_rect is not None or self.paste_mode
        self._cancel_selection()
        return had

    def _objects_in_rect(self, sx, sy, sw, sh):
        """Return list of objects whose tile position falls inside the rect (sx,sy,sw,sh)."""
        result = []
        px0 = sx * self.TILE_SIZE
        py0 = sy * self.TILE_SIZE
        px1 = (sx + sw) * self.TILE_SIZE
        py1 = (sy + sh) * self.TILE_SIZE
        for obj in self.objects:
            if px0 <= obj['x'] < px1 and py0 <= obj['y'] < py1:
                result.append(copy.deepcopy(obj))
        return result

    def copy_selection(self) -> bool:
        """Copy selected area (active layer only) to clipboard. Returns True if successful."""
        if self.selection_rect is None:
            return False
        sx, sy, sw, sh = self.selection_rect
        # Collect objects inside the selection (stored relative to selection origin)
        sel_objects = self._objects_in_rect(sx, sy, sw, sh)
        for obj in sel_objects:
            obj['x'] -= sx * self.TILE_SIZE
            obj['y'] -= sy * self.TILE_SIZE
        if self.active_layer == self.LAYER_BOTH:
            self.clipboard = {
                'layer': self.LAYER_BOTH,
                'width': sw,
                'height': sh,
                'bg_tiles': self.tile_ids[sy:sy+sh, sx:sx+sw].copy(),
                'fg_tiles': self.fg_tile_ids[sy:sy+sh, sx:sx+sw].copy(),
                'attrs': self.attributes[sy:sy+sh, sx:sx+sw].copy(),
                'group_ids': self.group_ids[sy:sy+sh, sx:sx+sw].copy(),
                'objects': sel_objects,
            }
        elif self.active_layer == self.LAYER_FG:
            self.clipboard = {
                'layer': self.LAYER_FG,
                'width': sw,
                'height': sh,
                'tiles': self.fg_tile_ids[sy:sy+sh, sx:sx+sw].copy(),
                'objects': sel_objects,
            }
        else:
            self.clipboard = {
                'layer': self.LAYER_BG,
                'width': sw,
                'height': sh,
                'tiles': self.tile_ids[sy:sy+sh, sx:sx+sw].copy(),
                'attrs': self.attributes[sy:sy+sh, sx:sx+sw].copy(),
                'group_ids': self.group_ids[sy:sy+sh, sx:sx+sw].copy(),
                'objects': sel_objects,
            }
        return True

    def cut_selection(self) -> bool:
        """Cut selected area: copy + clear. Returns True if successful."""
        if not self.copy_selection():
            return False
        self.push_undo()
        sx, sy, sw, sh = self.selection_rect
        for dy in range(sh):
            for dx in range(sw):
                tx, ty = sx + dx, sy + dy
                if self.is_tile_locked(tx, ty):
                    continue
                if self.active_layer == self.LAYER_BOTH:
                    self.tile_ids[ty, tx] = 0
                    self.fg_tile_ids[ty, tx] = 0
                    self.attributes[ty, tx] = 0
                    self.group_ids[ty, tx] = 0
                elif self.active_layer == self.LAYER_FG:
                    self.fg_tile_ids[ty, tx] = 0
                else:
                    self.tile_ids[ty, tx] = 0
                    self.attributes[ty, tx] = 0
                    self.group_ids[ty, tx] = 0
        # Remove objects that were inside the selection
        self._remove_objects_in_rect(sx, sy, sw, sh)
        self.dirty = True
        return True

    def _remove_objects_in_rect(self, sx, sy, sw, sh):
        """Remove all objects whose tile position falls inside the rect."""
        px0 = sx * self.TILE_SIZE
        py0 = sy * self.TILE_SIZE
        px1 = (sx + sw) * self.TILE_SIZE
        py1 = (sy + sh) * self.TILE_SIZE
        self.objects = [obj for obj in self.objects
                        if not (px0 <= obj['x'] < px1 and py0 <= obj['y'] < py1)]
        self.selected_object = -1

    def start_paste(self):
        """Enter paste mode if clipboard has data"""
        if self.clipboard is not None:
            self.paste_mode = True
            self.selection_rect = None
            self.selecting = False

    def _paste_clipboard(self, map_x: int, map_y: int):
        """Write clipboard data at (map_x, map_y), respecting the layer stored in clipboard"""
        if self.clipboard is None:
            return
        self.push_undo()
        cw = self.clipboard['width']
        ch = self.clipboard['height']
        clip_layer = self.clipboard.get('layer', self.LAYER_BG)
        both = clip_layer == self.LAYER_BOTH
        for dy in range(ch):
            for dx in range(cw):
                tx = map_x + dx
                ty = map_y + dy
                if 0 <= tx < self.map_width and 0 <= ty < self.map_height:
                    if self.is_tile_locked(tx, ty):
                        continue
                    if both:
                        self.tile_ids[ty, tx] = self.clipboard['bg_tiles'][dy, dx]
                        self.fg_tile_ids[ty, tx] = self.clipboard['fg_tiles'][dy, dx]
                        self.attributes[ty, tx] = self.clipboard['attrs'][dy, dx]
                        self.group_ids[ty, tx] = self.clipboard['group_ids'][dy, dx]
                    elif clip_layer == self.LAYER_FG:
                        self.fg_tile_ids[ty, tx] = self.clipboard['tiles'][dy, dx]
                    else:
                        self.tile_ids[ty, tx] = self.clipboard['tiles'][dy, dx]
                        if 'attrs' in self.clipboard:
                            self.attributes[ty, tx] = self.clipboard['attrs'][dy, dx]
                        if 'group_ids' in self.clipboard:
                            self.group_ids[ty, tx] = self.clipboard['group_ids'][dy, dx]
        # Paste objects (positions are relative to selection origin)
        if 'objects' in self.clipboard:
            dest_px = map_x * self.TILE_SIZE
            dest_py = map_y * self.TILE_SIZE
            for obj in self.clipboard['objects']:
                new_obj = copy.deepcopy(obj)
                new_obj['x'] = obj['x'] + dest_px
                new_obj['y'] = obj['y'] + dest_py
                if 0 <= new_obj['x'] < self.map_width * self.TILE_SIZE and \
                   0 <= new_obj['y'] < self.map_height * self.TILE_SIZE:
                    self.objects.append(new_obj)
        self.selected_object = -1
        self.dirty = True

    # ── Selection move (right-drag / Ctrl+drag) ──────────────

    def _start_sel_move(self, mouse_x: int, mouse_y: int, button: int = 3) -> bool:
        """Enter selection-move mode. Returns True if started successfully."""
        if self.selection_rect is None or self._sel_moving:
            return False
        map_pos = self._map_coords_at(mouse_x, mouse_y)
        if map_pos[0] < 0:
            return False
        sx, sy, sw, sh = self.selection_rect
        if not (sx <= map_pos[0] < sx + sw and sy <= map_pos[1] < sy + sh):
            return False
        self.copy_selection()
        self._sel_moving = True
        self._sel_move_button = button
        self._sel_move_original_rect = self.selection_rect
        self._sel_move_clipboard = self.clipboard
        # Offset: where inside the rect the user clicked
        self._sel_move_offset = (map_pos[0] - sx, map_pos[1] - sy)
        self._sel_move_current_pos = (sx, sy)
        return True

    def _commit_sel_move(self) -> None:
        """Commit the selection move: cut original area, paste at new position (including objects)."""
        if not self._sel_moving:
            return
        self._sel_moving = False
        ox, oy, ow, oh = self._sel_move_original_rect
        new_x, new_y = self._sel_move_current_pos
        clip = self._sel_move_clipboard
        self._sel_move_original_rect = None
        self._sel_move_clipboard = None
        if (new_x == ox and new_y == oy) or clip is None:
            return
        self.push_undo()
        # Clear original area
        ch = min(oh, self.map_height - oy)
        cw = min(ow, self.map_width - ox)
        clip_layer = clip.get('layer', self.LAYER_BG)
        both = clip_layer == self.LAYER_BOTH
        for dy in range(ch):
            for dx in range(cw):
                tx, ty = ox + dx, oy + dy
                if self.is_tile_locked(tx, ty):
                    continue
                if both:
                    self.tile_ids[ty, tx] = 0
                    self.fg_tile_ids[ty, tx] = 0
                    self.attributes[ty, tx] = 0
                    self.group_ids[ty, tx] = 0
                elif clip_layer == self.LAYER_FG:
                    self.fg_tile_ids[ty, tx] = 0
                else:
                    self.tile_ids[ty, tx] = 0
                    self.attributes[ty, tx] = 0
                    self.group_ids[ty, tx] = 0
        # Remove objects from original area
        self._remove_objects_in_rect(ox, oy, ow, oh)
        # Paste tiles at new position
        for dy in range(clip['height']):
            for dx in range(clip['width']):
                tx, ty = new_x + dx, new_y + dy
                if 0 <= tx < self.map_width and 0 <= ty < self.map_height:
                    if self.is_tile_locked(tx, ty):
                        continue
                    if both:
                        self.tile_ids[ty, tx] = clip['bg_tiles'][dy, dx]
                        self.fg_tile_ids[ty, tx] = clip['fg_tiles'][dy, dx]
                        self.attributes[ty, tx] = clip['attrs'][dy, dx]
                        self.group_ids[ty, tx] = clip['group_ids'][dy, dx]
                    elif clip_layer == self.LAYER_FG:
                        self.fg_tile_ids[ty, tx] = clip['tiles'][dy, dx]
                    else:
                        self.tile_ids[ty, tx] = clip['tiles'][dy, dx]
                        if 'attrs' in clip:
                            self.attributes[ty, tx] = clip['attrs'][dy, dx]
                        if 'group_ids' in clip:
                            self.group_ids[ty, tx] = clip['group_ids'][dy, dx]
        # Paste objects at new position
        if 'objects' in clip:
            dest_px = new_x * self.TILE_SIZE
            dest_py = new_y * self.TILE_SIZE
            for obj in clip['objects']:
                new_obj = copy.deepcopy(obj)
                new_obj['x'] = obj['x'] + dest_px
                new_obj['y'] = obj['y'] + dest_py
                if 0 <= new_obj['x'] < self.map_width * self.TILE_SIZE and \
                   0 <= new_obj['y'] < self.map_height * self.TILE_SIZE:
                    self.objects.append(new_obj)
        self.selected_object = -1
        self.selection_rect = (new_x, new_y, ow, oh)
        self.dirty = True

    def handle_right_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle right mouse button: group drag, object drag, or selection move."""
        # Group mode: right-click drag to move group_ids
        if self.paint_groups:
            mx, my = self._map_coords_at(mouse_x, mouse_y)
            if mx >= 0:
                gid = int(self.group_ids[my, mx])
                if gid > 0:
                    # Find all tiles with this group_id and compute bounding box
                    ys, xs = np.where(self.group_ids == gid)
                    min_x, max_x = int(xs.min()), int(xs.max())
                    min_y, max_y = int(ys.min()), int(ys.max())
                    tiles = [(int(x) - min_x, int(y) - min_y) for x, y in zip(xs, ys)]
                    self._grp_dragging = True
                    self._grp_drag_gid = gid
                    self._grp_drag_tiles = tiles
                    self._grp_drag_origin = (min_x, min_y)
                    self._grp_drag_offset = (mx - min_x, my - min_y)
                    self._grp_drag_current = (min_x, min_y)
                    self.push_undo()
                    return
            return
        # Object mode: right-click drag to move entities
        if self.object_mode:
            clicked_obj = self._object_at_screen(mouse_x, mouse_y)
            if clicked_obj >= 0:
                self.selected_object = clicked_obj
                self.dragging_object = True
                self._obj_drag_button = 3
                wx, wy = self._world_coords_at(mouse_x, mouse_y)
                obj = self.objects[clicked_obj]
                self.object_drag_offset = (obj['x'] - wx, obj['y'] - wy)
                self.push_undo()
                return
        # Shape drawing (line / filled rect) in paint mode
        if self.paint_tiles and not self.select_mode:
            mx, my = self._map_coords_at(mouse_x, mouse_y)
            if mx >= 0:
                self._shape_drawing = True
                self._shape_start = (mx, my)
                self._shape_end = (mx, my)
                mods = pygame.key.get_mods()
                self._shape_type = 1 if (mods & pygame.KMOD_SHIFT) else 0
                return
        self._start_sel_move(mouse_x, mouse_y, button=3)

    def handle_right_drag(self, mouse_x: int, mouse_y: int) -> None:
        """Update selection move target position during drag, or object drag."""
        # Shape drawing drag
        if self._shape_drawing:
            mx, my = self._map_coords_at(mouse_x, mouse_y)
            if mx >= 0:
                self._shape_end = (mx, my)
            return
        # Group drag
        if self._grp_dragging:
            mx, my = self._map_coords_at(mouse_x, mouse_y)
            if mx >= 0:
                new_x = mx - self._grp_drag_offset[0]
                new_y = my - self._grp_drag_offset[1]
                self._grp_drag_current = (new_x, new_y)
            return
        # Object drag via right button
        if self.dragging_object and self._obj_drag_button == 3:
            mx_tile, my_tile = self._map_coords_at(mouse_x, mouse_y)
            if mx_tile >= 0 and 0 <= self.selected_object < len(self.objects):
                obj = self.objects[self.selected_object]
                obj['x'] = mx_tile * self.TILE_SIZE
                obj['y'] = my_tile * self.TILE_SIZE
                self.dirty = True
            return
        if not self._sel_moving:
            return
        map_pos = self._map_coords_at(mouse_x, mouse_y)
        if map_pos[0] < 0:
            return
        ox, oy, ow, oh = self._sel_move_original_rect
        off_x, off_y = self._sel_move_offset
        new_x = max(0, min(self.map_width - ow, map_pos[0] - off_x))
        new_y = max(0, min(self.map_height - oh, map_pos[1] - off_y))
        self._sel_move_current_pos = (new_x, new_y)

    def handle_right_drag_end(self) -> None:
        """Commit selection move, group drag, shape draw, or object drag on right mouse button release."""
        if self._shape_drawing:
            self._commit_shape()
            self._shape_drawing = False
            return
        if self._grp_dragging:
            gid = self._grp_drag_gid
            ox, oy = self._grp_drag_origin
            nx, ny = self._grp_drag_current
            # Clear old positions
            self.group_ids[self.group_ids == gid] = 0
            # Write new positions (only within map bounds)
            for rx, ry in self._grp_drag_tiles:
                tx = nx + rx
                ty = ny + ry
                if 0 <= tx < self.map_width and 0 <= ty < self.map_height:
                    self.group_ids[ty, tx] = gid
            self.dirty = True
            self._grp_dragging = False
            self._grp_drag_gid = 0
            self._grp_drag_tiles = []
            return
        if self.dragging_object and self._obj_drag_button == 3:
            self.dragging_object = False
            self._obj_drag_button = 1
            return
        if self._sel_moving and self._sel_move_button == 3:
            self._commit_sel_move()

    # ── Picker multi-tile helpers ─────────────────────────────

    def _picker_tile_at(self, mx: int, my: int) -> int:
        """Return tile id under mouse in picker, or -1."""
        sw = self.TILE_PICKER_SWATCH
        sp = self.TILE_PICKER_SPACING
        col = (mx - self.TILE_PICKER_X) // (sw + sp)
        row = (my - self.TILE_PICKER_Y) // (sw + sp)
        if 0 <= col < self.TILE_PICKER_COLS and 0 <= row < self.TILE_PICKER_ROWS:
            rx = (mx - self.TILE_PICKER_X) % (sw + sp)
            ry = (my - self.TILE_PICKER_Y) % (sw + sp)
            if rx < sw and ry < sw:
                return row * self.TILE_PICKER_COLS + col
        return -1

    def _get_picker_drag_rect(self) -> Tuple[int, int, int, int]:
        """Return (min_col, min_row, max_col, max_row) from drag."""
        if self.picker_drag_start < 0:
            return (0, 0, 0, 0)
        sr = self.picker_drag_start // self.TILE_PICKER_COLS
        sc = self.picker_drag_start % self.TILE_PICKER_COLS
        er = self.picker_drag_end // self.TILE_PICKER_COLS
        ec = self.picker_drag_end % self.TILE_PICKER_COLS
        return (min(sc, ec), min(sr, er), max(sc, ec), max(sr, er))

    def _get_picker_drag_ids(self) -> set:
        min_c, min_r, max_c, max_r = self._get_picker_drag_rect()
        ids = set()
        for r in range(min_r, max_r + 1):
            for c in range(min_c, max_c + 1):
                ids.add(r * self.TILE_PICKER_COLS + c)
        return ids

    def _finalize_picker_drag(self):
        if self.picker_drag_start < 0:
            return
        min_c, min_r, max_c, max_r = self._get_picker_drag_rect()
        self.brush_w = max_c - min_c + 1
        self.brush_h = max_r - min_r + 1
        self.selected_tile = min_r * self.TILE_PICKER_COLS + min_c
        self.picker_drag_start = -1
        self.picker_drag_end = -1

    def _get_brush_tile_ids(self) -> list:
        """Return 2D list of tile IDs for current brush selection."""
        base_row = self.selected_tile // self.TILE_PICKER_COLS
        base_col = self.selected_tile % self.TILE_PICKER_COLS
        result = []
        for r in range(self.brush_h):
            row_ids = []
            for c in range(self.brush_w):
                tr = base_row + r
                tc = base_col + c
                if tr < self.TILE_PICKER_ROWS and tc < self.TILE_PICKER_COLS:
                    row_ids.append(tr * self.TILE_PICKER_COLS + tc)
                else:
                    row_ids.append(0)
            result.append(row_ids)
        return result

    def _get_brush_highlight_ids(self) -> set:
        """Set of all tile IDs in the current brush selection."""
        ids = set()
        for row in self._get_brush_tile_ids():
            ids.update(row)
        return ids

    def _get_cached_tile(self, tile_id: int, zoom_level: float, palette_colors: list,
                         alpha: bool = False) -> Optional[pygame.Surface]:
        """Get a cached rendered tile at given zoom level.
        If alpha=True, color index 0 is transparent (for FG layer)."""
        zoomed_tile = int(self.TILE_SIZE * zoom_level)
        key = (tile_id, zoomed_tile, alpha)
        if key in self._tile_cache:
            return self._tile_cache[key]

        tile = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
        if tile is None:
            return None

        if alpha:
            tile_surface = pygame.Surface((self.TILE_SIZE, self.TILE_SIZE), pygame.SRCALPHA)
            for ty in range(self.TILE_SIZE):
                for tx in range(self.TILE_SIZE):
                    color_idx = tile[ty, tx]
                    if color_idx == 0:
                        continue  # transparent
                    if color_idx < len(palette_colors):
                        tile_surface.set_at((tx, ty), palette_colors[color_idx])
        else:
            tile_surface = pygame.Surface((self.TILE_SIZE, self.TILE_SIZE))
            for ty in range(self.TILE_SIZE):
                for tx in range(self.TILE_SIZE):
                    color_idx = tile[ty, tx]
                    if color_idx < len(palette_colors):
                        tile_surface.set_at((tx, ty), palette_colors[color_idx])

        if zoomed_tile != self.TILE_SIZE:
            tile_surface = pygame.transform.scale(tile_surface, (zoomed_tile, zoomed_tile))

        self._tile_cache[key] = tile_surface
        return tile_surface

    def _get_picker_tile(self, tile_id: int, palette_colors: list) -> Optional[pygame.Surface]:
        """Get cached tile for picker (fixed swatch size)."""
        key = (tile_id, self.TILE_PICKER_SWATCH)
        if key in self._tile_cache:
            return self._tile_cache[key]

        tile = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
        if tile is None:
            return None

        mini = pygame.Surface((self.TILE_SIZE, self.TILE_SIZE))
        for ty in range(self.TILE_SIZE):
            for tx in range(self.TILE_SIZE):
                color_idx = tile[ty, tx]
                if color_idx < len(palette_colors):
                    mini.set_at((tx, ty), palette_colors[color_idx])

        scaled = pygame.transform.scale(mini, (self.TILE_PICKER_SWATCH, self.TILE_PICKER_SWATCH))
        self._tile_cache[key] = scaled
        return scaled

    def load_tileset(self, filepath: str) -> bool:
        """Load tileset from file"""
        data = RawTilesetFormat.load(filepath)
        if data is not None:
            self.tileset_data = data.copy()
            self._invalidate_tile_cache()
            return True
        return False

    def load_map(self, filepath: str) -> bool:
        """Load tilemap from file (supports v1, v2, v3)"""
        data = TilemapFormat.load(filepath)
        if data is not None:
            self.map_width = data['width']
            self.map_height = data['height']
            self.tile_ids = data['layers'][0]['tile_ids'].copy()
            self.attributes = data['layers'][0]['attributes'].copy()
            self.group_ids = data['layers'][0].get('group_ids', np.zeros((self.map_height, self.map_width), dtype=np.uint8)).copy()
            if data['layer_count'] >= 2:
                self.fg_tile_ids = data['layers'][1]['tile_ids'].copy()
            else:
                self.fg_tile_ids = np.zeros((self.map_height, self.map_width), dtype=np.uint8)
            self.objects = data.get('objects', [])
            self.selected_object = -1
            self.current_map_file = filepath
            self.resize_w_text = str(self.map_width)
            self.resize_h_text = str(self.map_height)
            self._refresh_map_list()
            self._undo_stack.clear()
            self._redo_stack.clear()
            self._cancel_selection()
            return True
        return False

    def save_map(self, filepath: str) -> bool:
        """Save tilemap to file (v3: 2 layers + group_ids + objects)"""
        layers = [
            {'tile_ids': self.tile_ids.copy(), 'attributes': self.attributes.copy(),
             'group_ids': self.group_ids.copy()},
            {'tile_ids': self.fg_tile_ids.copy(),
             'attributes': np.zeros_like(self.fg_tile_ids)},
        ]
        result = TilemapFormat.save(filepath, self.map_width, self.map_height, layers,
                                    objects=self.objects)
        if result:
            self.dirty = False
            self.current_map_file = filepath
        return result

    def new_map(self, width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT) -> None:
        """Create new map"""
        self.map_width = width
        self.map_height = height
        self.tile_ids = np.zeros((height, width), dtype=np.uint8)
        self.attributes = np.zeros((height, width), dtype=np.uint8)
        self.fg_tile_ids = np.zeros((height, width), dtype=np.uint8)
        self.group_ids = np.zeros((height, width), dtype=np.uint8)
        self.objects = []
        self.selected_object = -1
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.resize_w_text = str(width)
        self.resize_h_text = str(height)
        self.dirty = True

    def remap_tiles(self, pairs: list) -> None:
        """Atomically remap tile indices in the map (BG + FG layers).
        pairs = [(old_idx, new_idx), ...] — applied simultaneously to avoid conflicts."""
        if not pairs:
            return
        new_bg = self.tile_ids.copy()
        new_fg = self.fg_tile_ids.copy()
        for old_idx, new_idx in pairs:
            new_bg[self.tile_ids == old_idx] = new_idx
            new_fg[self.fg_tile_ids == old_idx] = new_idx
        self.tile_ids = new_bg
        self.fg_tile_ids = new_fg
        self.dirty = True

    def shift_map(self, dx: int, dy: int) -> None:
        """Shift all map tiles by (dx, dy) tiles, wrapping around edges"""
        self.push_undo()
        self.tile_ids = np.roll(self.tile_ids, dy, axis=0)
        self.tile_ids = np.roll(self.tile_ids, dx, axis=1)
        self.attributes = np.roll(self.attributes, dy, axis=0)
        self.attributes = np.roll(self.attributes, dx, axis=1)
        self.fg_tile_ids = np.roll(self.fg_tile_ids, dy, axis=0)
        self.fg_tile_ids = np.roll(self.fg_tile_ids, dx, axis=1)
        self.group_ids = np.roll(self.group_ids, dy, axis=0)
        self.group_ids = np.roll(self.group_ids, dx, axis=1)
        # Also shift object positions
        for obj in self.objects:
            obj['x'] += dx * self.TILE_SIZE
            obj['y'] += dy * self.TILE_SIZE
        self.dirty = True

    def shift_selection(self, dx: int, dy: int) -> None:
        """Shift tiles within the current selection by (dx, dy), wrapping inside selection bounds.
        Respects active layer (BG, FG, Both). Also shifts entities and group_ids."""
        if self.selection_rect is None:
            return
        self.push_undo()
        sx, sy, sw, sh = self.selection_rect
        # Extract selection slices
        if self.active_layer == self.LAYER_BOTH or self.active_layer == self.LAYER_BG:
            bg_sel = self.tile_ids[sy:sy+sh, sx:sx+sw].copy()
            attr_sel = self.attributes[sy:sy+sh, sx:sx+sw].copy()
        if self.active_layer == self.LAYER_BOTH or self.active_layer == self.LAYER_FG:
            fg_sel = self.fg_tile_ids[sy:sy+sh, sx:sx+sw].copy()
        grp_sel = self.group_ids[sy:sy+sh, sx:sx+sw].copy()
        # Roll within selection
        if self.active_layer == self.LAYER_BOTH or self.active_layer == self.LAYER_BG:
            bg_sel = np.roll(bg_sel, dy, axis=0)
            bg_sel = np.roll(bg_sel, dx, axis=1)
            attr_sel = np.roll(attr_sel, dy, axis=0)
            attr_sel = np.roll(attr_sel, dx, axis=1)
            self.tile_ids[sy:sy+sh, sx:sx+sw] = bg_sel
            self.attributes[sy:sy+sh, sx:sx+sw] = attr_sel
        if self.active_layer == self.LAYER_BOTH or self.active_layer == self.LAYER_FG:
            fg_sel = np.roll(fg_sel, dy, axis=0)
            fg_sel = np.roll(fg_sel, dx, axis=1)
            self.fg_tile_ids[sy:sy+sh, sx:sx+sw] = fg_sel
        # Always roll group_ids within selection
        grp_sel = np.roll(grp_sel, dy, axis=0)
        grp_sel = np.roll(grp_sel, dx, axis=1)
        self.group_ids[sy:sy+sh, sx:sx+sw] = grp_sel
        # Shift entities within the selection area
        px0 = sx * self.TILE_SIZE
        py0 = sy * self.TILE_SIZE
        px1 = (sx + sw) * self.TILE_SIZE
        py1 = (sy + sh) * self.TILE_SIZE
        dpx = dx * self.TILE_SIZE
        dpy = dy * self.TILE_SIZE
        for obj in self.objects:
            if px0 <= obj['x'] < px1 and py0 <= obj['y'] < py1:
                new_x = obj['x'] + dpx
                new_y = obj['y'] + dpy
                # Wrap within selection bounds
                new_x = px0 + (new_x - px0) % (sw * self.TILE_SIZE)
                new_y = py0 + (new_y - py0) % (sh * self.TILE_SIZE)
                obj['x'] = new_x
                obj['y'] = new_y
        self.dirty = True

    def resize_map(self, new_width: int, new_height: int) -> None:
        """Resize map preserving existing data"""
        if new_width < 1 or new_height < 1 or new_width > 999 or new_height > 999:
            return

        self.push_undo()
        new_tiles = np.zeros((new_height, new_width), dtype=np.uint8)
        new_attrs = np.zeros((new_height, new_width), dtype=np.uint8)
        new_fg = np.zeros((new_height, new_width), dtype=np.uint8)
        new_grp = np.zeros((new_height, new_width), dtype=np.uint8)

        copy_h = min(self.map_height, new_height)
        copy_w = min(self.map_width, new_width)
        new_tiles[:copy_h, :copy_w] = self.tile_ids[:copy_h, :copy_w]
        new_attrs[:copy_h, :copy_w] = self.attributes[:copy_h, :copy_w]
        new_fg[:copy_h, :copy_w] = self.fg_tile_ids[:copy_h, :copy_w]
        new_grp[:copy_h, :copy_w] = self.group_ids[:copy_h, :copy_w]

        self.tile_ids = new_tiles
        self.attributes = new_attrs
        self.fg_tile_ids = new_fg
        self.group_ids = new_grp
        self.map_width = new_width
        self.map_height = new_height
        self._clamp_camera()
        self.dirty = True
        print(f"✓ Mappa ridimensionata: {new_width}x{new_height}")

    def _refresh_map_list(self):
        """Refresh list of .map files in project directory"""
        if self.current_map_file:
            map_dir = Path(self.current_map_file).parent
            self.map_files = sorted([f.name for f in map_dir.glob('*.map')])

    def paint_tile(self, tile_x: int, tile_y: int, tile_id: int) -> bool:
        """Paint a single tile on the active layer"""
        if not (0 <= tile_x < self.map_width and 0 <= tile_y < self.map_height):
            return False
        if self.is_tile_locked(tile_x, tile_y):
            return False
        if self.active_layer == self.LAYER_FG:
            self.fg_tile_ids[tile_y, tile_x] = tile_id
        else:
            self.tile_ids[tile_y, tile_x] = tile_id
        self.dirty = True
        return True

    def paint_brush(self, tile_x: int, tile_y: int) -> None:
        """Paint the full multi-tile brush at map position (snapped to brush grid)."""
        brush = self._get_brush_tile_ids()
        for r, row in enumerate(brush):
            for c, tid in enumerate(row):
                mx = tile_x + c
                my = tile_y + r
                if 0 <= mx < self.map_width and 0 <= my < self.map_height:
                    self.paint_tile(mx, my, tid)

    def toggle_attribute(self, tile_x: int, tile_y: int, attr: int) -> bool:
        """Toggle tile attribute - single click: set if different, clear if same"""
        if not (0 <= tile_x < self.map_width and 0 <= tile_y < self.map_height):
            return False
        if self.is_tile_locked(tile_x, tile_y):
            return False
        if self.attributes[tile_y, tile_x] == attr:
            self.attributes[tile_y, tile_x] = self.TILE_NONE
        else:
            self.attributes[tile_y, tile_x] = attr
        self.dirty = True
        return True

    def set_attribute(self, tile_x: int, tile_y: int, attr: int) -> bool:
        """Set tile attribute (unconditional) - used for drag painting"""
        if not (0 <= tile_x < self.map_width and 0 <= tile_y < self.map_height):
            return False
        if self.is_tile_locked(tile_x, tile_y):
            return False
        self.attributes[tile_y, tile_x] = attr
        self.dirty = True
        return True

    def is_tile_locked(self, tile_x: int, tile_y: int) -> bool:
        """Check if the tile at (tile_x, tile_y) on the active layer is locked"""
        if not self.locked_tiles:
            return False
        if not (0 <= tile_x < self.map_width and 0 <= tile_y < self.map_height):
            return False
        if self.active_layer == self.LAYER_FG:
            tid = self.fg_tile_ids[tile_y, tile_x]
        else:
            tid = self.tile_ids[tile_y, tile_x]
        return tid in self.locked_tiles

    def flood_fill_tiles(self, start_x: int, start_y: int) -> None:
        """Flood fill tiles from (start_x, start_y) on the active layer using BFS"""
        from collections import deque
        if not (0 <= start_x < self.map_width and 0 <= start_y < self.map_height):
            return
        if self.active_layer == self.LAYER_FG:
            layer = self.fg_tile_ids
        else:
            layer = self.tile_ids
        target_id = layer[start_y, start_x]
        fill_id = self.selected_tile
        if target_id == fill_id:
            return
        self.push_undo()
        visited = set()
        queue = deque()
        queue.append((start_x, start_y))
        visited.add((start_x, start_y))
        while queue:
            cx, cy = queue.popleft()
            if layer[cy, cx] != target_id:
                continue
            if not self.is_tile_locked(cx, cy):
                layer[cy, cx] = fill_id
            for nx, ny in ((cx-1, cy), (cx+1, cy), (cx, cy-1), (cx, cy+1)):
                if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                    if (nx, ny) not in visited and layer[ny, nx] == target_id:
                        visited.add((nx, ny))
                        queue.append((nx, ny))
        self.dirty = True

    def flood_fill_attributes(self, start_x: int, start_y: int) -> None:
        """Flood fill attributes from (start_x, start_y) using BFS"""
        from collections import deque
        if not (0 <= start_x < self.map_width and 0 <= start_y < self.map_height):
            return
        target_attr = self.attributes[start_y, start_x]
        fill_attr = self.selected_attribute
        if target_attr == fill_attr:
            return
        self.push_undo()
        visited = set()
        queue = deque()
        queue.append((start_x, start_y))
        visited.add((start_x, start_y))
        while queue:
            cx, cy = queue.popleft()
            if self.attributes[cy, cx] != target_attr:
                continue
            if not self.is_tile_locked(cx, cy):
                self.attributes[cy, cx] = fill_attr
            for nx, ny in ((cx-1, cy), (cx+1, cy), (cx, cy-1), (cx, cy+1)):
                if 0 <= nx < self.map_width and 0 <= ny < self.map_height:
                    if (nx, ny) not in visited and self.attributes[ny, nx] == target_attr:
                        visited.add((nx, ny))
                        queue.append((nx, ny))
        self.dirty = True

    def _line_tiles(self, x0, y0, x1, y1):
        """Return list of (x, y) tile coords along a Bresenham line."""
        tiles = []
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            tiles.append((x0, y0))
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy
        return tiles

    def _rect_tiles(self, x0, y0, x1, y1):
        """Return list of (x, y) tile coords filling a rectangle."""
        lx = min(x0, x1)
        ly = min(y0, y1)
        hx = max(x0, x1)
        hy = max(y0, y1)
        tiles = []
        for ty in range(ly, hy + 1):
            for tx in range(lx, hx + 1):
                tiles.append((tx, ty))
        return tiles

    def _shape_tiles(self):
        """Return list of tile coords for the current shape being drawn."""
        if not self._shape_drawing:
            return []
        x0, y0 = self._shape_start
        x1, y1 = self._shape_end
        if self._shape_type == 1:
            return self._rect_tiles(x0, y0, x1, y1)
        return self._line_tiles(x0, y0, x1, y1)

    def _commit_shape(self):
        """Paint the current shape onto the map."""
        if not self._shape_drawing:
            return
        tiles = self._shape_tiles()
        if not tiles:
            return
        self.push_undo()
        brush = self._get_brush_tile_ids()
        bh = len(brush)
        bw = len(brush[0]) if bh > 0 else 1
        for tx, ty in tiles:
            if 0 <= tx < self.map_width and 0 <= ty < self.map_height:
                # For multi-tile brush, compute which sub-tile to use
                x0, y0 = self._shape_start
                br = (ty - y0) % bh
                bc = (tx - x0) % bw
                tid = brush[br][bc]
                self.paint_tile(tx, ty, tid)
        self.dirty = True

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tilemap editor"""
        # Check palette changes
        pal_id = id(palette_colors)
        if pal_id != self._cache_palette_id:
            self._invalidate_tile_cache()
            self._cache_palette_id = pal_id

        # Draw tile picker (all 256 tiles)
        self._render_tile_picker(surface, palette_colors)

        # Update door preview timer
        self._door_preview_timer += 1
        if self._door_preview_timer >= self.DOOR_PREVIEW_SPEED:
            self._door_preview_timer = 0
            self._door_preview_frame = (self._door_preview_frame + 1) % self.DOOR_ANIM_FRAMES

        # Draw attributes panel (below picker) OR object panel OR group panel
        if self.object_mode:
            self._render_object_panel(surface, palette_colors)
        elif self.paint_groups:
            self._render_group_panel(surface)
        else:
            self._render_attributes_panel(surface)

        # Draw map viewport
        self._render_map_view(surface, palette_colors)

        # Draw bottom controls (mode, resize, map list)
        self._render_controls(surface)

        # Confirmation popup (on top of everything)
        self._render_confirm_popup(surface)

    def _render_tile_picker(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tileset tile picker - all 256 tiles in 16x16 grid"""
        if self.brush_w > 1 or self.brush_h > 1:
            picker_title = f"Tile Picker - Brush {self.brush_w}x{self.brush_h} da #{self.selected_tile}"
        else:
            picker_title = f"Tile Picker - #{self.selected_tile}"
        title = self.font_small.render(picker_title, True, self.COLOR_TEXT)
        surface.blit(title, (self.TILE_PICKER_X, self.TILE_PICKER_Y - 20))

        sw = self.TILE_PICKER_SWATCH
        sp = self.TILE_PICKER_SPACING
        cols = self.TILE_PICKER_COLS

        picker_width = (sw + sp) * cols + sp
        picker_height = (sw + sp) * self.TILE_PICKER_ROWS + sp
        picker_rect = pygame.Rect(
            self.TILE_PICKER_X - 3, self.TILE_PICKER_Y - 3,
            picker_width + 6, picker_height + 6
        )
        pygame.draw.rect(surface, self.COLOR_TILE_BG, picker_rect)
        pygame.draw.rect(surface, (80, 80, 80), picker_rect, 1)

        # Determine highlighted tiles: drag preview or current brush
        if self._picker_dragging and self.picker_drag_start >= 0:
            highlight_ids = self._get_picker_drag_ids()
        else:
            highlight_ids = self._get_brush_highlight_ids()

        for tile_id in range(256):
            row = tile_id // cols
            col = tile_id % cols
            x = self.TILE_PICKER_X + col * (sw + sp)
            y = self.TILE_PICKER_Y + row * (sw + sp)

            cached = self._get_picker_tile(tile_id, palette_colors)
            if cached is not None:
                surface.blit(cached, (x, y))

            # Locked tile indicator (red border + diagonal cross)
            if tile_id in self.locked_tiles:
                lock_rect = pygame.Rect(x, y, sw, sw)
                pygame.draw.rect(surface, (255, 50, 50), lock_rect, 2)
                pygame.draw.line(surface, (255, 50, 50), (x + 1, y + 1), (x + sw - 2, y + sw - 2), 1)
                pygame.draw.line(surface, (255, 50, 50), (x + sw - 2, y + 1), (x + 1, y + sw - 2), 1)

            if tile_id in highlight_ids:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, sw, sw)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

    def _render_attributes_panel(self, surface: pygame.Surface) -> None:
        """Render tile attributes editing panel (below picker)"""
        title = self.font_small.render("Attributi", True, self.COLOR_TEXT)
        surface.blit(title, (self.ATTRS_X, self.ATTRS_Y - 18))

        # Attribute checkboxes
        for i, (name, attr) in enumerate(self.ATTRIBUTES):
            row = i % 4
            col = i // 4
            x = self.ATTRS_X + col * 140
            y = self.ATTRS_Y + row * 25

            # Checkbox rect
            checkbox_rect = pygame.Rect(x, y, 16, 16)

            # Color indicator
            attr_color = self.ATTR_COLORS.get(attr, (150, 150, 150))
            pygame.draw.rect(surface, attr_color, checkbox_rect)
            pygame.draw.rect(surface, (100, 100, 100), checkbox_rect, 1)

            # Label
            label_text = self.font_label.render(name, True, self.COLOR_TEXT)
            surface.blit(label_text, (x + 22, y + 2))

            # Underline if hovered tile has this attribute
            if self.hover_attribute == attr:
                label_w = label_text.get_width()
                pygame.draw.line(surface, attr_color, (x + 22, y + 14), (x + 22 + label_w, y + 14), 2)

            # Highlight selected attribute
            if attr == self.selected_attribute:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, checkbox_rect.inflate(2, 2), 1)

    def _render_group_panel(self, surface: pygame.Surface) -> None:
        """Render break group editing panel (replaces attributes panel when in group mode)"""
        panel_x = self.ATTRS_X
        panel_y = self.ATTRS_Y - 18

        title = self.font_small.render("Gruppi", True, self.COLOR_TEXT)
        surface.blit(title, (panel_x, panel_y))

        # Pre-compute which group_ids are in use
        groups_in_use = set()
        for gid in range(1, 33):
            if np.any(self.group_ids == gid):
                groups_in_use.add(gid)

        # Group ID selector buttons (1-32, in 4 rows of 8)
        self._group_btns = []
        y = panel_y + 22
        for gid in range(1, 33):
            row = (gid - 1) // 8
            col = (gid - 1) % 8
            bx = panel_x + col * 34
            by = y + row * 22
            btn = pygame.Rect(bx, by, 30, 20)
            self._group_btns.append((btn, gid))

            color = self.GROUP_COLORS[gid]
            is_selected = gid == self.selected_group_id
            bg = (40, 40, 60) if is_selected else (30, 30, 30)
            pygame.draw.rect(surface, bg, btn)
            border_w = 2 if is_selected else 1
            pygame.draw.rect(surface, color, btn, border_w)
            label = self.font_label.render(str(gid), True, color)
            surface.blit(label, label.get_rect(center=btn.center))

            # "In use" indicator: small filled circle in top-right corner
            if gid in groups_in_use:
                dot_x = bx + btn.width - 5
                dot_y = by + 4
                pygame.draw.circle(surface, color, (dot_x, dot_y), 3)

        # "Cancella gruppo" button (clear selected group)
        clear_y = y + 4 * 22 + 8
        self._btn_clear_group = pygame.Rect(panel_x, clear_y, 160, 24)
        sel_in_use = self.selected_group_id in groups_in_use
        bg_c = (80, 60, 40) if sel_in_use else (50, 50, 50)
        fg_c = (255, 200, 150) if sel_in_use else (100, 100, 100)
        pygame.draw.rect(surface, bg_c, self._btn_clear_group)
        pygame.draw.rect(surface, fg_c, self._btn_clear_group, 1)
        t = self.font_label.render(f"Cancella gruppo {self.selected_group_id}", True, fg_c)
        surface.blit(t, t.get_rect(center=self._btn_clear_group.center))

        # "Cancella tutti" button (clear all group_ids)
        clear_y += 28
        self._btn_clear_groups = pygame.Rect(panel_x, clear_y, 160, 24)
        pygame.draw.rect(surface, (80, 40, 40), self._btn_clear_groups)
        pygame.draw.rect(surface, (150, 80, 80), self._btn_clear_groups, 1)
        t = self.font_label.render("Cancella tutti", True, (255, 180, 180))
        surface.blit(t, t.get_rect(center=self._btn_clear_groups.center))

        # Info about hovered cell's group
        hx, hy = self.hover_map_pos
        if hx >= 0:
            gid = int(self.group_ids[hy, hx])
            if gid > 0:
                info = self.font_label.render(f"Cella: gruppo {gid}", True, self.GROUP_COLORS[gid])
            else:
                info = self.font_label.render("Cella: nessun gruppo", True, (120, 120, 120))
            surface.blit(info, (panel_x, clear_y + 32))

    def _get_indicator_info(self, obj):
        """Return compact info string for map indicator, or None"""
        t = obj['type']
        if t == self.ENT_ITEM:
            st = obj.get('subtype', 0)
            if st == 1:
                return f"k{obj['param1']}"
            elif st == 3:
                return "med"
            elif st == 4:
                return "life"
            elif obj.get('param2', 0) > 0:
                return f"t{obj['param2']}"
        elif t == self.ENT_ELEVATOR:
            is_horiz = obj['flags'] & 0x01
            is_invert = (obj['flags'] & 0x02) != 0
            if is_horiz:
                d = "l" if is_invert else "r"
            else:
                d = "u" if is_invert else "d"
            return f"g{obj['param1']} {d}{obj['param2']}"
        elif t == self.ENT_PUSHABLE:
            return f"g{obj['param1']}"
        elif t == self.ENT_DOOR:
            return f"id{obj['param1']} g{obj['param2']}"
        elif t == self.ENT_SWITCH:
            acts = {0: "porta", 1: "elev", 2: "pass"}
            act = acts.get(obj['flags'] & 0x07, "?")
            return f">{obj['param1']} {act}"
        return None

    def _get_field_hint(self, obj, fkey):
        """Return contextual hint string for a numeric field, or None"""
        # Gruppo tile field (elevator/pushable param1, door param2)
        if fkey == 'param1' and obj['type'] in (self.ENT_ELEVATOR, self.ENT_PUSHABLE):
            used = sorted(set(int(g) for g in np.unique(self.group_ids) if g > 0))
            if used:
                return "Gruppi: " + ",".join(str(g) for g in used[:8])
        elif fkey == 'param2' and obj['type'] == self.ENT_DOOR:
            used = sorted(set(int(g) for g in np.unique(self.group_ids) if g > 0))
            if used:
                return "Gruppi: " + ",".join(str(g) for g in used[:8])
        # ID porta field (door param1)
        elif fkey == 'param1' and obj['type'] == self.ENT_DOOR:
            ids = sorted(set(o['param1'] for o in self.objects if o['type'] == self.ENT_DOOR and o['param1'] > 0))
            if ids:
                return "ID: " + ",".join(str(i) for i in ids[:8])
        # Switch target ID
        elif fkey == 'param1' and obj['type'] == self.ENT_SWITCH:
            sw_act = obj['flags'] & 0x07
            if sw_act == 0:  # door
                ids = sorted(set(o['param1'] for o in self.objects if o['type'] == self.ENT_DOOR and o['param1'] > 0))
            elif sw_act == 1:  # elevator
                ids = sorted(set(o['param1'] for o in self.objects if o['type'] == self.ENT_ELEVATOR and o['param1'] > 0))
            else:  # passage - group IDs
                ids = sorted(set(int(g) for g in np.unique(self.group_ids) if g > 0))
            if ids:
                return "Target: " + ",".join(str(i) for i in ids[:8])
        return None

    def _render_object_panel(self, surface: pygame.Surface, palette_colors: list = None) -> None:
        """Render object editing panel (replaces attributes panel area when in object mode)"""
        panel_x = self.ATTRS_X
        panel_y = self.ATTRS_Y - 18
        fields_x = panel_x + 160

        title = self.font_small.render("Oggetti", True, self.COLOR_TEXT)
        surface.blit(title, (panel_x, panel_y))

        # Entity type selector buttons (left column) with count + nav arrows
        y = panel_y + 20
        self._obj_type_btns = []
        self._obj_nav_btns = []
        for etype, ename in self.ENTITY_NAMES.items():
            btn = pygame.Rect(panel_x, y, 100, 18)
            self._obj_type_btns.append((btn, etype))
            color = self.ENTITY_COLORS.get(etype, (150, 150, 150))
            bg = (60, 60, 60)
            if etype == self.object_place_type:
                bg = (40, 40, 80)
                pygame.draw.rect(surface, bg, btn)
                pygame.draw.rect(surface, color, btn, 2)
            else:
                pygame.draw.rect(surface, bg, btn)
                pygame.draw.rect(surface, (80, 80, 80), btn, 1)
            label = self.font_label.render(ename, True, color)
            surface.blit(label, (btn.x + 4, btn.y + 3))
            # Count + nav arrows
            count = sum(1 for o in self.objects if o['type'] == etype)
            if count > 0:
                cnt_t = self.font_label.render(f"({count})", True, (150, 150, 150))
                surface.blit(cnt_t, (btn.right + 2, y + 3))
                ax = btn.right + cnt_t.get_width() + 4
                btn_l = pygame.Rect(ax, y, 14, 18)
                btn_r = pygame.Rect(ax + 16, y, 14, 18)
                self._obj_nav_btns.append((btn_l, etype, -1))
                self._obj_nav_btns.append((btn_r, etype, 1))
                for nb in (btn_l, btn_r):
                    pygame.draw.rect(surface, (50, 50, 50), nb)
                    pygame.draw.rect(surface, (90, 90, 90), nb, 1)
                tl = self.font_label.render("<", True, (180, 180, 180))
                tr = self.font_label.render(">", True, (180, 180, 180))
                surface.blit(tl, tl.get_rect(center=btn_l.center))
                surface.blit(tr, tr.get_rect(center=btn_r.center))
            y += 22

        # Selected object properties (right column, starting at same Y as first button)
        fy = panel_y + 20
        self._obj_field_rects = []
        if 0 <= self.selected_object < len(self.objects):
            obj = self.objects[self.selected_object]
            ename = self.ENTITY_NAMES.get(obj['type'], f"Type {obj['type']}")
            ecolor = self.ENTITY_COLORS.get(obj['type'], (180, 180, 180))

            # Header + position (read-only)
            t = self.font_label.render(f"#{self.selected_object}: {ename}", True, ecolor)
            surface.blit(t, (fields_x, fy)); fy += 14
            t = self.font_label.render(f"Pos: {obj['x']}, {obj['y']}", True, self.COLOR_TEXT)
            surface.blit(t, (fields_x, fy)); fy += 16

            # --- Build field descriptors per entity type ---
            # Each field: (label, key, mode, options) where mode is 'numeric', 'dropdown', or 'hidden'
            typed_fields = []
            if obj['type'] == self.ENT_ITEM:
                typed_fields = [
                    ("Tipo:", 'subtype', 'dropdown',
                     [(0, "Sconosciuto"), (1, "Chiave"), (2, "Generico"),
                      (3, "Medicina"), (4, "Vita")]),
                    ("Apre porta:", 'param1', 'numeric' if obj['subtype'] == 1 else 'hidden', None),
                    ("Tile ID:", 'param2', 'numeric', None),
                    ("Posizione:", 'param3', 'dropdown', self._build_location_options()),
                ]
            elif obj['type'] == self.ENT_ELEVATOR:
                typed_fields = [
                    ("Velocita':", 'subtype', 'numeric', None),
                    ("Gruppo tile:", 'param1', 'numeric', None),
                    ("Distanza:", 'param2', 'numeric', None),
                    ("Pausa:", 'param3', 'numeric', None),
                    ("Direzione:", '_elev_dir', 'dropdown',
                     [(0, "Verticale"), (1, "Orizzontale")]),
                    ("Fermo:", '_elev_frozen', 'dropdown',
                     [(0, "No"), (1, "Si")]),
                ]
            elif obj['type'] == self.ENT_ENEMY:
                typed_fields = [
                    ("Velocita':", 'subtype', 'numeric', None),
                    ("Vita:", 'param1', 'numeric', None),
                    ("Pausa:", 'param3', 'numeric', None),
                ]
            elif obj['type'] == self.ENT_PUSHABLE:
                typed_fields = [
                    ("Gruppo tile:", 'param1', 'numeric', None),
                ]
            elif obj['type'] == self.ENT_SWITCH:
                typed_fields = [
                    ("Tipo:", 'subtype', 'dropdown',
                     [(0, "Pressione"), (1, "Leva")]),
                    ("Azione:", '_sw_action', 'dropdown',
                     [(0, "Porta"), (1, "Ascensore"), (2, "Passaggio")]),
                    ("Target ID:", 'param1', 'numeric', None),
                    ("Tile OFF:", 'param2', 'numeric', None),
                    ("Tile ON:", 'param3', 'numeric', None),
                ]
            elif obj['type'] == self.ENT_DOOR:
                typed_fields = [
                    ("Larghezza:", 'subtype', 'numeric', None),
                    ("ID porta:", 'param1', 'numeric', None),
                    ("Gruppo tile:", 'param2', 'numeric', None),
                ]
            else:
                typed_fields = [
                    ("Subtype:", 'subtype', 'numeric', None),
                    ("Param1:", 'param1', 'numeric', None),
                    ("Param2:", 'param2', 'numeric', None),
                ]

            # --- Render fields using unified descriptor system ---
            fi = 0
            for flabel, fkey, fmode, foptions in typed_fields:
                if fmode == 'hidden':
                    fi += 1
                    continue
                # Virtual field for elevator direction (maps to flags bit 0)
                if fkey == '_elev_dir':
                    val = obj['flags'] & 0x01
                elif fkey == '_elev_frozen':
                    val = (obj['flags'] >> 2) & 0x01
                elif fkey == '_sw_action':
                    val = obj['flags'] & 0x07
                else:
                    val = obj[fkey]
                t = self.font_label.render(flabel, True, self.COLOR_TEXT)
                surface.blit(t, (fields_x, fy + 3))
                fw = 90 if fmode == 'dropdown' else 50
                frect = pygame.Rect(fields_x + 80, fy, fw, 18)
                self._obj_field_rects.append((frect, fi))
                # Draw field box
                is_active = (self.obj_editing_field == fi and fmode == 'numeric')
                is_dd_open = (self._dropdown_open == fi)
                fbg = (60, 60, 80) if (is_active or is_dd_open) else (50, 50, 50)
                pygame.draw.rect(surface, fbg, frect)
                bc = (100, 150, 255) if (is_active or is_dd_open) else (100, 100, 100)
                pygame.draw.rect(surface, bc, frect, 1)
                # Display text
                if fmode == 'dropdown' and foptions:
                    dd_label = str(val)
                    for ov, ol in foptions:
                        if ov == val:
                            dd_label = ol
                            break
                    ft = self.font_label.render(dd_label, True, (220, 220, 220))
                    surface.blit(ft, (frect.x + 4, frect.y + 3))
                    # Draw dropdown arrow
                    ax = frect.right - 12
                    ay = frect.y + 7
                    pygame.draw.polygon(surface, (180, 180, 180),
                        [(ax, ay), (ax + 8, ay), (ax + 4, ay + 5)])
                else:
                    if is_active:
                        ftxt = self.obj_field_text + "|"
                    else:
                        ftxt = str(val)
                    ft = self.font_label.render(ftxt, True, (220, 220, 220))
                    surface.blit(ft, (frect.x + 4, frect.y + 3))
                fy += 22
                # Contextual hint for numeric fields
                if fmode == 'numeric':
                    hint = self._get_field_hint(obj, fkey)
                    if hint:
                        ht = self.font_label.render(hint, True, (120, 120, 120))
                        surface.blit(ht, (fields_x + 80, fy - 4))
                        fy += 12
                fi += 1

            fy += 4
            # --- Checkboxes section ---
            self._extra_cb_rects = []
            if obj['type'] == self.ENT_DOOR:
                is_wardrobe = (obj['flags'] & 0x02) != 0
                # Wardrobe toggle checkbox
                cb_rect = pygame.Rect(fields_x, fy, 12, 12)
                pygame.draw.rect(surface, (50, 50, 50), cb_rect)
                pygame.draw.rect(surface, (100, 100, 100), cb_rect, 1)
                if is_wardrobe:
                    pygame.draw.line(surface, (100, 255, 100), (cb_rect.x+2, cb_rect.y+6), (cb_rect.x+5, cb_rect.y+9), 2)
                    pygame.draw.line(surface, (100, 255, 100), (cb_rect.x+5, cb_rect.y+9), (cb_rect.x+10, cb_rect.y+2), 2)
                t = self.font_label.render("Armadio", True, self.COLOR_TEXT)
                surface.blit(t, (fields_x + 16, fy))
                self._wardrobe_cb_rect = cb_rect
                fy += 16
            elif obj['type'] == self.ENT_ELEVATOR:
                self._wardrobe_cb_rect = None
                # Invert checkbox (flag bit 1)
                is_invert = (obj['flags'] & 0x02) != 0
                cb_rect = pygame.Rect(fields_x, fy, 12, 12)
                pygame.draw.rect(surface, (50, 50, 50), cb_rect)
                pygame.draw.rect(surface, (100, 100, 100), cb_rect, 1)
                if is_invert:
                    pygame.draw.line(surface, (100, 255, 100), (cb_rect.x+2, cb_rect.y+6), (cb_rect.x+5, cb_rect.y+9), 2)
                    pygame.draw.line(surface, (100, 255, 100), (cb_rect.x+5, cb_rect.y+9), (cb_rect.x+10, cb_rect.y+2), 2)
                t = self.font_label.render("Inverti", True, self.COLOR_TEXT)
                surface.blit(t, (fields_x + 16, fy))
                self._extra_cb_rects.append((cb_rect, 'elev_invert'))
                fy += 16
            elif obj['type'] == self.ENT_PUSHABLE:
                self._wardrobe_cb_rect = None
                # Pullable checkbox (flag bit 0)
                is_pull = (obj['flags'] & 0x01) != 0
                cb_rect = pygame.Rect(fields_x, fy, 12, 12)
                pygame.draw.rect(surface, (50, 50, 50), cb_rect)
                pygame.draw.rect(surface, (100, 100, 100), cb_rect, 1)
                if is_pull:
                    pygame.draw.line(surface, (100, 255, 100), (cb_rect.x+2, cb_rect.y+6), (cb_rect.x+5, cb_rect.y+9), 2)
                    pygame.draw.line(surface, (100, 255, 100), (cb_rect.x+5, cb_rect.y+9), (cb_rect.x+10, cb_rect.y+2), 2)
                t = self.font_label.render("Tirabile", True, self.COLOR_TEXT)
                surface.blit(t, (fields_x + 16, fy))
                self._extra_cb_rects.append((cb_rect, 'push_pullable'))
                fy += 16
            elif obj['type'] == self.ENT_ITEM:
                self._wardrobe_cb_rect = None
                # Animated checkbox (flag bit 2 = ITEM_ANIMATED)
                is_anim = (obj['flags'] & 0x04) != 0
                cb_rect = pygame.Rect(fields_x, fy, 12, 12)
                pygame.draw.rect(surface, (50, 50, 50), cb_rect)
                pygame.draw.rect(surface, (100, 100, 100), cb_rect, 1)
                if is_anim:
                    pygame.draw.line(surface, (100, 255, 100), (cb_rect.x+2, cb_rect.y+6), (cb_rect.x+5, cb_rect.y+9), 2)
                    pygame.draw.line(surface, (100, 255, 100), (cb_rect.x+5, cb_rect.y+9), (cb_rect.x+10, cb_rect.y+2), 2)
                t = self.font_label.render("Animato (4 tile)", True, self.COLOR_TEXT)
                surface.blit(t, (fields_x + 16, fy))
                self._extra_cb_rects.append((cb_rect, 'item_animated'))
                fy += 16
            elif obj['type'] != self.ENT_ITEM:
                self._wardrobe_cb_rect = None
                t = self.font_label.render(f"Flags: {obj['flags']}", True, self.COLOR_TEXT)
                surface.blit(t, (fields_x, fy)); fy += 14
            else:
                self._wardrobe_cb_rect = None
            t = self.font_label.render("DEL = elimina", True, self.COLOR_TEXT)
            surface.blit(t, (fields_x, fy)); fy += 16
        else:
            t = self.font_label.render("Click mappa = piazza", True, (150, 150, 150))
            surface.blit(t, (fields_x, fy))
            fy += 14
            t = self.font_label.render(f"Totale: {len(self.objects)}", True, (150, 150, 150))
            surface.blit(t, (fields_x, fy))

        # Door animation preview (right column, below fields)
        if (0 <= self.selected_object < len(self.objects) and
                self.objects[self.selected_object]['type'] == self.ENT_DOOR and
                palette_colors is not None):
            self._render_door_preview(surface, palette_colors, fields_x, fy + 8)

        # Tile preview for item/pushable/switch (right column, below fields)
        if (0 <= self.selected_object < len(self.objects) and
                palette_colors is not None and self.tileset_data is not None):
            sel_obj = self.objects[self.selected_object]
            preview_tiles = []
            if sel_obj['type'] == self.ENT_ITEM:
                tid = sel_obj.get('param2', 0)
                if tid > 0:
                    preview_tiles = [("Tile preview:", tid)]
            elif sel_obj['type'] == self.ENT_SWITCH:
                tid_off = sel_obj.get('param2', 0)
                tid_on = sel_obj.get('param3', 0)
                if tid_off > 0:
                    preview_tiles.append(("OFF:", tid_off))
                if tid_on > 0:
                    preview_tiles.append(("ON:", tid_on))
            for plabel, ptid in preview_tiles:
                t = self.font_label.render(plabel, True, self.COLOR_TEXT)
                surface.blit(t, (fields_x, fy + 8))
                ts = self.TILE_SIZE
                scale = 2
                sx = (ptid % 16) * ts
                sy = (ptid // 16) * ts
                for row in range(ts):
                    for col in range(ts):
                        ci = int(self.tileset_data[sy + row, sx + col])
                        if ci < len(palette_colors):
                            color = palette_colors[ci]
                            pygame.draw.rect(surface, color,
                                (fields_x + col * scale, fy + 22 + row * scale,
                                 scale, scale))
                fy += 22 + ts * scale + 4

        # --- Dropdown overlay (drawn last so it appears on top) ---
        if self._dropdown_open >= 0 and self._dropdown_options and self._dropdown_field_rect:
            self._render_dropdown_overlay(surface)

    def _build_location_options(self):
        """Build (value, label) list for item Posizione dropdown.
        Only shows 'Visibile' and groups actually present on the map."""
        options = [(0, "Visibile")]
        used_gids = sorted(set(int(g) for g in np.unique(self.group_ids) if g > 0))
        for gid in used_gids:
            has_door = any(
                o['type'] == self.ENT_DOOR and o['param2'] == gid
                for o in self.objects
            )
            if has_door:
                suffix = " (armadio)"
            else:
                suffix = " (breakable)"
            options.append((gid, f"Gruppo {gid}{suffix}"))
        return options

    def _apply_item_location(self, obj, group_id):
        """Set param3 and flags for an item based on group selection."""
        obj['param3'] = group_id
        if group_id == 0:
            obj['flags'] &= ~0x03  # Clear HIDDEN and IN_BREAKABLE
        else:
            # Auto-detect: is there a door using this group?
            has_door = any(
                o['type'] == self.ENT_DOOR and o['param2'] == group_id
                for o in self.objects
            )
            if has_door:
                obj['flags'] &= ~0x02  # Not in breakable (wardrobe)
            else:
                obj['flags'] |= 0x02  # In breakable

    def _render_dropdown_overlay(self, surface):
        """Render the open dropdown list overlay with scroll support."""
        fr = self._dropdown_field_rect
        self._dropdown_rects = []
        mouse_pos = pygame.mouse.get_pos()
        dd_x = fr.x
        dd_y = fr.bottom
        dd_w = fr.width
        opt_h = 18
        n = len(self._dropdown_options)
        # Limit visible items so dropdown stays within window
        screen_h = surface.get_height()
        max_visible = max(3, (screen_h - dd_y - 4) // opt_h)
        visible = min(n, max_visible)
        # Clamp scroll
        max_scroll = max(0, n - visible)
        self._dropdown_scroll = max(0, min(self._dropdown_scroll, max_scroll))
        scroll = self._dropdown_scroll
        total_h = visible * opt_h
        # Background
        bg_rect = pygame.Rect(dd_x, dd_y, dd_w, total_h)
        pygame.draw.rect(surface, (40, 40, 50), bg_rect)
        pygame.draw.rect(surface, (100, 150, 255), bg_rect, 1)
        for vi in range(visible):
            i = scroll + vi
            val, label = self._dropdown_options[i]
            orect = pygame.Rect(dd_x, dd_y + vi * opt_h, dd_w, opt_h)
            self._dropdown_rects.append(orect)
            if orect.collidepoint(mouse_pos):
                pygame.draw.rect(surface, (60, 80, 120), orect)
            t = self.font_label.render(label, True, (220, 220, 220))
            surface.blit(t, (orect.x + 4, orect.y + 3))
        # Scroll indicators
        if scroll > 0:
            t = self.font_label.render("...", True, (150, 150, 150))
            surface.blit(t, (dd_x + dd_w - 16, dd_y + 2))
        if scroll < max_scroll:
            t = self.font_label.render("...", True, (150, 150, 150))
            surface.blit(t, (dd_x + dd_w - 16, dd_y + total_h - opt_h + 2))

    def _show_confirm(self, title, message, action):
        """Show a confirmation popup."""
        self._confirm_active = True
        self._confirm_title = title
        self._confirm_message = message
        self._confirm_action = action

    def _do_clear_group(self, gid):
        """Clear a single group from the map."""
        self.push_undo()
        self.group_ids[self.group_ids == gid] = 0
        self.dirty = True

    def _do_clear_all_groups(self):
        """Clear all groups from the map."""
        self.push_undo()
        self.group_ids[:] = 0
        self.dirty = True

    def _render_confirm_popup(self, surface):
        """Render confirmation popup overlay."""
        if not self._confirm_active:
            return
        sw, sh = surface.get_size()
        overlay = pygame.Surface((sw, sh), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        surface.blit(overlay, (0, 0))
        # Dialog box
        dw, dh = 420, 160
        dx = (sw - dw) // 2
        dy = (sh - dh) // 2
        pygame.draw.rect(surface, (50, 50, 55), (dx, dy, dw, dh))
        pygame.draw.rect(surface, (200, 200, 200), (dx, dy, dw, dh), 2)
        # Title
        t = self.font_btn.render(self._confirm_title, True, (255, 200, 50))
        surface.blit(t, t.get_rect(center=(dx + dw // 2, dy + 30)))
        # Message (multi-line support)
        lines = self._confirm_message.split("\n")
        for li, line in enumerate(lines):
            t = self.font_label.render(line, True, (200, 200, 200))
            surface.blit(t, t.get_rect(center=(dx + dw // 2, dy + 60 + li * 18)))
        # Buttons
        btn_w, btn_h = 120, 32
        btn_y = dy + dh - 48
        self._confirm_btn_yes = pygame.Rect(dx + dw // 2 - btn_w - 10, btn_y, btn_w, btn_h)
        self._confirm_btn_no = pygame.Rect(dx + dw // 2 + 10, btn_y, btn_w, btn_h)
        pygame.draw.rect(surface, (150, 60, 60), self._confirm_btn_yes)
        pygame.draw.rect(surface, (150, 150, 150), self._confirm_btn_yes, 1)
        t = self.font_small.render("Conferma", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self._confirm_btn_yes.center))
        pygame.draw.rect(surface, (80, 80, 80), self._confirm_btn_no)
        pygame.draw.rect(surface, (150, 150, 150), self._confirm_btn_no, 1)
        t = self.font_small.render("Annulla", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self._confirm_btn_no.center))

    def handle_confirm_click(self, mouse_x, mouse_y):
        """Handle click on confirmation popup. Returns True if popup was active."""
        if not self._confirm_active:
            return False
        if self._confirm_btn_yes and self._confirm_btn_yes.collidepoint(mouse_x, mouse_y):
            if self._confirm_action:
                self._confirm_action()
            self._confirm_active = False
            return True
        if self._confirm_btn_no and self._confirm_btn_no.collidepoint(mouse_x, mouse_y):
            self._confirm_active = False
            return True
        return True  # Block clicks outside buttons while popup active

    def _render_door_preview(self, surface: pygame.Surface, palette_colors: list,
                             px: int = None, py: int = None) -> None:
        """Render animated door preview in the object panel."""
        obj = self.objects[self.selected_object]
        step = obj['subtype']  # tile ID advance per frame
        group_id = obj['param2']  # tile group_id
        is_wardrobe = (obj.get('flags', 0) & 0x02) != 0

        if step <= 0 or group_id <= 0:
            return

        # Find all tiles belonging to this door's group (group_ids always on layer 0)
        positions = np.argwhere(self.group_ids == group_id)
        if len(positions) == 0:
            return

        # Use FG tile_ids for wardrobes, BG for normal doors
        tile_source = self.fg_tile_ids  # All doors use FG layer

        min_row = positions[:, 0].min()
        max_row = positions[:, 0].max()
        min_col = positions[:, 1].min()
        max_col = positions[:, 1].max()
        door_h = max_row - min_row + 1
        door_w = max_col - min_col + 1

        # Calculate preview scale to fit ~120x120 area
        preview_max = 120
        tile_px = min(preview_max // max(door_w, door_h), self.TILE_SIZE * 4)
        preview_w = door_w * tile_px
        preview_h = door_h * tile_px

        # Default position fallback
        if px is None:
            px = self.ATTRS_X + 140
        if py is None:
            py = self.ATTRS_Y + 200

        # Frame labels
        frame_labels = ["Chiusa", "Metà", "Aperta"]
        frame = self._door_preview_frame

        # Draw background
        bg_rect = pygame.Rect(px - 2, py - 2, preview_w + 4, preview_h + 20)
        pygame.draw.rect(surface, (30, 30, 30), bg_rect)
        pygame.draw.rect(surface, (100, 0, 100), bg_rect, 1)

        # Draw each tile of the door with current animation frame offset
        for row in range(door_h):
            for col in range(door_w):
                map_r = min_row + row
                map_c = min_col + col
                base_tile_id = int(tile_source[map_r, map_c])
                anim_tile_id = base_tile_id + frame * step
                # Clamp to valid tile range
                if anim_tile_id > 255:
                    anim_tile_id = 255

                # Get tile at the preview zoom level
                tile_surf = self._get_cached_tile(anim_tile_id, tile_px / self.TILE_SIZE, palette_colors)
                if tile_surf:
                    surface.blit(tile_surf, (px + col * tile_px, py + row * tile_px))

        # Frame label
        label_prefix = "Armadio: " if is_wardrobe else ""
        label = frame_labels[frame] if frame < len(frame_labels) else f"Frame {frame}"
        t = self.font_label.render(f"{label_prefix}{label}", True, (200, 0, 200))
        surface.blit(t, (px, py + preview_h + 4))

    def _render_map_view(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tilemap viewport with zoom support and tile cache"""
        zoomed_tile = int(self.TILE_SIZE * self.zoom_level)

        # Title with info
        modes = []
        if self.paint_tiles:
            modes.append("Tile")
        if self.paint_attributes:
            modes.append("Attr")
        if self.select_mode:
            modes.append("Selez")
        if self.object_mode:
            modes.append("Obj")
        if self.paint_groups:
            modes.append("Gruppi")
        if self.measure_active:
            modes.append("Misura")
        if self.fill_mode:
            modes.append("Fill")
        mode_str = "+".join(modes) if modes else "---"
        layer_str = "Both" if self.active_layer == self.LAYER_BOTH else ("FG" if self.active_layer == self.LAYER_FG else "BG")
        title = self.font_small.render(
            f"Mappa: {self.map_width}x{self.map_height} | Zoom: {self.zoom_level:.1f}x | Layer: {layer_str} | Modo: {mode_str}",
            True, self.COLOR_TEXT
        )
        surface.blit(title, (self.MAP_VIEW_X, self.MAP_VIEW_Y - 20))

        # Map background
        map_rect = pygame.Rect(self.MAP_VIEW_X - 2, self.MAP_VIEW_Y - 2,
                               self.MAP_VIEW_WIDTH + 4, self.MAP_VIEW_HEIGHT + 4)
        pygame.draw.rect(surface, self.COLOR_TILE_BG, map_rect)
        pygame.draw.rect(surface, (80, 80, 80), map_rect, 2)

        # Clip rendering to viewport
        clip_rect = pygame.Rect(self.MAP_VIEW_X, self.MAP_VIEW_Y,
                                self.MAP_VIEW_WIDTH, self.MAP_VIEW_HEIGHT)
        old_clip = surface.get_clip()
        surface.set_clip(clip_rect)

        # Float camera: integer tile + pixel offset
        cam_tile_x = int(self.camera_x)
        cam_tile_y = int(self.camera_y)
        offset_px_x = -int((self.camera_x - cam_tile_x) * zoomed_tile)
        offset_px_y = -int((self.camera_y - cam_tile_y) * zoomed_tile)

        # Calculate visible tiles (+2 for partial tiles at edges)
        tiles_x = int(self.MAP_VIEW_WIDTH / zoomed_tile) + 3
        tiles_y = int(self.MAP_VIEW_HEIGHT / zoomed_tile) + 3

        for screen_y in range(tiles_y):
            for screen_x in range(tiles_x):
                map_x = cam_tile_x + screen_x
                map_y = cam_tile_y + screen_y

                if not (0 <= map_x < self.map_width and 0 <= map_y < self.map_height):
                    continue

                screen_px = self.MAP_VIEW_X + screen_x * zoomed_tile + offset_px_x
                screen_py = self.MAP_VIEW_Y + screen_y * zoomed_tile + offset_px_y

                # BG layer
                bg_id = self.tile_ids[map_y, map_x]
                bg_surf = self._get_cached_tile(bg_id, self.zoom_level, palette_colors)
                if bg_surf is not None:
                    surface.blit(bg_surf, (screen_px, screen_py))

                # Dim BG when editing FG (only in FG_ON mode)
                if self.active_layer == self.LAYER_FG and self.show_fg == self.FG_ON and bg_surf is not None:
                    dim = pygame.Surface((zoomed_tile, zoomed_tile), pygame.SRCALPHA)
                    dim.fill((0, 0, 0, 40))
                    surface.blit(dim, (screen_px, screen_py))

                # FG layer (tile 0 = empty, rendered with alpha)
                if self.show_fg != self.FG_OFF:
                    fg_id = self.fg_tile_ids[map_y, map_x]
                    if fg_id > 0:
                        fg_surf = self._get_cached_tile(fg_id, self.zoom_level, palette_colors, alpha=True)
                        if fg_surf is not None:
                            # FG_ON + editing BG: 50% transparency; FG_FULL or editing FG: 100%
                            if self.show_fg == self.FG_ON and self.active_layer == self.LAYER_BG:
                                fg_surf = fg_surf.copy()
                                fg_surf.set_alpha(128)
                            surface.blit(fg_surf, (screen_px, screen_py))

                # Group overlay (when in group mode) - drawn after FG so it's always visible
                if self.paint_groups:
                    gid = int(self.group_ids[map_y, map_x])
                    if gid > 0:
                        grp_color = self.GROUP_COLORS[gid]
                        grp_surf = pygame.Surface((zoomed_tile, zoomed_tile), pygame.SRCALPHA)
                        grp_surf.fill((*grp_color, 90))
                        pygame.draw.rect(grp_surf, (*grp_color, 200), grp_surf.get_rect(), 1)
                        surface.blit(grp_surf, (screen_px, screen_py))
                        # Draw group number
                        num_text = self.font_label.render(str(gid), True, (255, 255, 255))
                        nx = screen_px + (zoomed_tile - num_text.get_width()) // 2
                        ny = screen_py + (zoomed_tile - num_text.get_height()) // 2
                        surface.blit(num_text, (nx, ny))

        # Group drag preview overlay
        if self._grp_dragging:
            nx, ny = self._grp_drag_current
            grp_color = self.GROUP_COLORS[self._grp_drag_gid]
            for rx, ry in self._grp_drag_tiles:
                tx = nx + rx
                ty = ny + ry
                sx = self.MAP_VIEW_X + int((tx - self.camera_x) * zoomed_tile)
                sy = self.MAP_VIEW_Y + int((ty - self.camera_y) * zoomed_tile)
                drag_surf = pygame.Surface((zoomed_tile, zoomed_tile), pygame.SRCALPHA)
                drag_surf.fill((*grp_color, 140))
                pygame.draw.rect(drag_surf, (*grp_color, 230), drag_surf.get_rect(), 2)
                surface.blit(drag_surf, (sx, sy))
                num_text = self.font_label.render(str(self._grp_drag_gid), True, (255, 255, 255))
                surface.blit(num_text, (sx + (zoomed_tile - num_text.get_width()) // 2,
                                        sy + (zoomed_tile - num_text.get_height()) // 2))

        # Shape drawing preview (line or filled rect)
        if self._shape_drawing:
            shape_cells = self._shape_tiles()
            brush = self._get_brush_tile_ids()
            bh = len(brush)
            bw = len(brush[0]) if bh > 0 else 1
            x0, y0 = self._shape_start
            for tx, ty in shape_cells:
                if not (0 <= tx < self.map_width and 0 <= ty < self.map_height):
                    continue
                sx = self.MAP_VIEW_X + int((tx - self.camera_x) * zoomed_tile)
                sy = self.MAP_VIEW_Y + int((ty - self.camera_y) * zoomed_tile)
                br = (ty - y0) % bh
                bc = (tx - x0) % bw
                tid = brush[br][bc]
                use_alpha = self.active_layer == self.LAYER_FG
                tile_surf = self._get_cached_tile(tid, self.zoom_level, palette_colors, alpha=use_alpha)
                if tile_surf is not None:
                    preview = tile_surf.copy()
                    preview.set_alpha(160)
                    surface.blit(preview, (sx, sy))
                pygame.draw.rect(surface, (255, 200, 0),
                                 pygame.Rect(sx, sy, zoomed_tile, zoomed_tile), 1)

        # Hover preview
        hx, hy = self.hover_map_pos
        if hx >= 0:
            if self.paste_mode and self.clipboard is not None:
                # Paste preview: show clipboard tiles at hover position
                cw = self.clipboard['width']
                ch = self.clipboard['height']
                for dy in range(ch):
                    for dx in range(cw):
                        px = hx + dx
                        py = hy + dy
                        if not (0 <= px < self.map_width and 0 <= py < self.map_height):
                            continue
                        sx = self.MAP_VIEW_X + int((px - self.camera_x) * zoomed_tile)
                        sy = self.MAP_VIEW_Y + int((py - self.camera_y) * zoomed_tile)
                        tid = int(self.clipboard['tiles'][dy, dx])
                        tile_surf = self._get_cached_tile(tid, self.zoom_level, palette_colors)
                        if tile_surf is not None:
                            preview = tile_surf.copy()
                            preview.set_alpha(150)
                            surface.blit(preview, (sx, sy))
                # Paste outline
                sx0 = self.MAP_VIEW_X + int((hx - self.camera_x) * zoomed_tile)
                sy0 = self.MAP_VIEW_Y + int((hy - self.camera_y) * zoomed_tile)
                paste_rect = pygame.Rect(sx0, sy0, cw * zoomed_tile, ch * zoomed_tile)
                pygame.draw.rect(surface, (255, 200, 0), paste_rect, 2)
            elif self.paint_tiles and not self.select_mode:
                # Brush preview (existing behavior)
                brush = self._get_brush_tile_ids()
                for r, row in enumerate(brush):
                    for c, tid in enumerate(row):
                        px = hx + c
                        py = hy + r
                        if not (0 <= px < self.map_width and 0 <= py < self.map_height):
                            continue
                        sx = self.MAP_VIEW_X + int((px - self.camera_x) * zoomed_tile)
                        sy = self.MAP_VIEW_Y + int((py - self.camera_y) * zoomed_tile)
                        use_alpha = self.active_layer == self.LAYER_FG
                        tile_surf = self._get_cached_tile(tid, self.zoom_level, palette_colors, alpha=use_alpha)
                        if tile_surf is not None:
                            preview = tile_surf.copy()
                            preview.set_alpha(150)
                            surface.blit(preview, (sx, sy))
                        pygame.draw.rect(surface, (255, 255, 255),
                                         pygame.Rect(sx, sy, zoomed_tile, zoomed_tile), 1)
            else:
                # Single-cell hover outline
                sx = self.MAP_VIEW_X + int((hx - self.camera_x) * zoomed_tile)
                sy = self.MAP_VIEW_Y + int((hy - self.camera_y) * zoomed_tile)
                pygame.draw.rect(surface, (255, 255, 255),
                                 pygame.Rect(sx, sy, zoomed_tile, zoomed_tile), 1)
            # Attribute overlay on hovered cell
            attr_val = self.attributes[hy, hx]
            if attr_val > 0:
                sx = self.MAP_VIEW_X + int((hx - self.camera_x) * zoomed_tile)
                sy = self.MAP_VIEW_Y + int((hy - self.camera_y) * zoomed_tile)
                color = self.ATTR_COLORS.get(attr_val, (150, 150, 150))
                attr_surface = pygame.Surface((zoomed_tile, zoomed_tile), pygame.SRCALPHA)
                pygame.draw.rect(attr_surface, (*color, 80), attr_surface.get_rect())
                pygame.draw.rect(attr_surface, (*color, 180), attr_surface.get_rect(), 1)
                surface.blit(attr_surface, (sx, sy))

        # Selection rectangle overlay
        sel_rect_to_draw = None
        if self._sel_moving and self._sel_move_original_rect is not None:
            # Show original area dimmed while dragging
            ox, oy, ow, oh = self._sel_move_original_rect
            orig_sx = self.MAP_VIEW_X + int((ox - self.camera_x) * zoomed_tile)
            orig_sy = self.MAP_VIEW_Y + int((oy - self.camera_y) * zoomed_tile)
            orig_sw = int(ow * zoomed_tile)
            orig_sh = int(oh * zoomed_tile)
            if orig_sw > 0 and orig_sh > 0:
                dim = pygame.Surface((orig_sw, orig_sh), pygame.SRCALPHA)
                dim.fill((0, 0, 0, 120))
                surface.blit(dim, (orig_sx, orig_sy))
            sel_rect_to_draw = (*self._sel_move_current_pos, ow, oh)
        elif self.selecting:
            # Live drag selection
            x1 = min(self.selection_start[0], self.selection_end[0])
            y1 = min(self.selection_start[1], self.selection_end[1])
            x2 = max(self.selection_start[0], self.selection_end[0])
            y2 = max(self.selection_start[1], self.selection_end[1])
            sel_rect_to_draw = (x1, y1, x2 - x1 + 1, y2 - y1 + 1)
        elif self.selection_rect is not None:
            sel_rect_to_draw = self.selection_rect

        if sel_rect_to_draw is not None:
            rx, ry, rw, rh = sel_rect_to_draw
            sx = self.MAP_VIEW_X + int((rx - self.camera_x) * zoomed_tile)
            sy = self.MAP_VIEW_Y + int((ry - self.camera_y) * zoomed_tile)
            sw = int(rw * zoomed_tile)
            sh = int(rh * zoomed_tile)
            # Semitransparent blue fill
            sel_surf = pygame.Surface((sw, sh), pygame.SRCALPHA)
            sel_surf.fill((80, 150, 255, 40))
            surface.blit(sel_surf, (sx, sy))
            # Blinking border (marching ants simplified)
            phase = (pygame.time.get_ticks() // 300) % 2
            border_color = (255, 255, 255) if phase == 0 else (80, 180, 255)
            pygame.draw.rect(surface, border_color, pygame.Rect(sx, sy, sw, sh), 2)

        # Draw map objects as colored markers (semi-transparent)
        for idx, obj in enumerate(self.objects):
            # Object position is in pixels; convert to screen coords
            obj_map_x = obj['x'] / self.TILE_SIZE
            obj_map_y = obj['y'] / self.TILE_SIZE
            ox = self.MAP_VIEW_X + int((obj_map_x - self.camera_x) * zoomed_tile)
            oy = self.MAP_VIEW_Y + int((obj_map_y - self.camera_y) * zoomed_tile)
            color = self.ENTITY_COLORS.get(obj['type'], (180, 180, 180))
            name = self.ENTITY_NAMES.get(obj['type'], "?")

            # Semi-transparent filled rect + solid border (tile-sized)
            marker_rect = pygame.Rect(ox, oy, zoomed_tile, zoomed_tile)
            marker_surf = pygame.Surface((zoomed_tile, zoomed_tile), pygame.SRCALPHA)
            marker_surf.fill((*color, 60))
            surface.blit(marker_surf, (ox, oy))
            border_w = 3 if idx == self.selected_object else 2
            border_color = (255, 255, 255) if idx == self.selected_object else color
            pygame.draw.rect(surface, border_color, marker_rect, border_w)

            # Label + info inside marker (only in obj/group modes)
            if self.object_mode or self.paint_groups:
                font_size = max(10, min(18, int(10 * self.zoom_level)))
                if not hasattr(self, '_indicator_font_cache') or self._indicator_font_cache[0] != font_size:
                    self._indicator_font_cache = (font_size, pygame.font.Font(None, font_size))
                ifont = self._indicator_font_cache[1]
                cx = ox + zoomed_tile // 2
                info_str = self._get_indicator_info(obj)
                label = ifont.render(name, True, (255, 255, 255))
                lw, lh = label.get_size()
                line2 = None
                if info_str:
                    line2 = ifont.render(info_str, True, (255, 255, 255))
                total_h = lh + (line2.get_height() if line2 else 0)
                ty = oy + max(0, (int(zoomed_tile) - total_h) // 2)
                bg_w = max(lw, line2.get_width() if line2 else 0) + 4
                bg_h = total_h + 2
                bg_surf = pygame.Surface((bg_w, bg_h), pygame.SRCALPHA)
                bg_surf.fill((0, 0, 0, 160))
                surface.blit(bg_surf, (cx - bg_w // 2, ty))
                surface.blit(label, (cx - lw // 2, ty + 1))
                if line2:
                    surface.blit(line2, (cx - line2.get_width() // 2, ty + lh))

        # Measure tool overlay
        if self.measure_active and self.measure_start[0] >= 0:
            sx, sy = self.measure_start
            # Draw start marker (green square)
            start_px = self.MAP_VIEW_X + int((sx + 0.5 - self.camera_x) * zoomed_tile)
            start_py = self.MAP_VIEW_Y + int((sy + 0.5 - self.camera_y) * zoomed_tile)
            marker_sz = max(6, zoomed_tile // 3)
            pygame.draw.rect(surface, (0, 255, 0),
                             pygame.Rect(start_px - marker_sz // 2, start_py - marker_sz // 2,
                                         marker_sz, marker_sz))

            hx, hy = self.hover_map_pos
            if hx >= 0:
                end_px = self.MAP_VIEW_X + int((hx + 0.5 - self.camera_x) * zoomed_tile)
                end_py = self.MAP_VIEW_Y + int((hy + 0.5 - self.camera_y) * zoomed_tile)

                # Dashed line from start to hover
                dx_total = end_px - start_px
                dy_total = end_py - start_py
                length = max(1, int((dx_total ** 2 + dy_total ** 2) ** 0.5))
                dash_len = 8
                for i in range(0, length, dash_len * 2):
                    t0 = i / length
                    t1 = min((i + dash_len) / length, 1.0)
                    x0 = int(start_px + dx_total * t0)
                    y0 = int(start_py + dy_total * t0)
                    x1 = int(start_px + dx_total * t1)
                    y1 = int(start_py + dy_total * t1)
                    pygame.draw.line(surface, (0, 255, 0), (x0, y0), (x1, y1), 2)

                # Distance label near cursor
                tile_dx = abs(hx - sx)
                tile_dy = abs(hy - sy)
                dist_label = f"\u0394{tile_dx}x{tile_dy} ({max(tile_dx, tile_dy)}t)"
                dt = self.font_small.render(dist_label, True, (0, 255, 0))
                surface.blit(dt, (end_px + 10, end_py - 10))

        # Restore clip
        surface.set_clip(old_clip)

    def _render_controls(self, surface: pygame.Surface) -> None:
        """Render bottom control area: mode toggle, show attrs, resize, shift, map list"""
        ctrl_y = self.MAP_VIEW_Y + self.MAP_VIEW_HEIGHT + 15
        btn_h = 30

        # Mode toggle buttons
        mode_label = self.font_label.render("Modo:", True, self.COLOR_TEXT)
        surface.blit(mode_label, (self.MAP_VIEW_X, ctrl_y + 6))

        bx = self.MAP_VIEW_X + 55
        self.btn_mode_paint = pygame.Rect(bx, ctrl_y, 65, btn_h)
        self.btn_mode_attrs = pygame.Rect(bx + 70, ctrl_y, 65, btn_h)
        self.btn_mode_select = pygame.Rect(bx + 140, ctrl_y, 70, btn_h)
        self.btn_mode_objects = pygame.Rect(bx + 215, ctrl_y, 55, btn_h)
        self.btn_mode_groups = pygame.Rect(bx + 275, ctrl_y, 70, btn_h)

        for btn, label, active in [
            (self.btn_mode_paint, "Tile", self.paint_tiles and not self.select_mode and not self.object_mode and not self.paint_groups),
            (self.btn_mode_attrs, "Attr", self.paint_attributes and not self.select_mode and not self.object_mode and not self.paint_groups),
            (self.btn_mode_select, "Selez", self.select_mode),
            (self.btn_mode_objects, "Obj", self.object_mode),
            (self.btn_mode_groups, "Gruppi", self.paint_groups),
        ]:
            bg = (100, 150, 255) if active else (60, 60, 60)
            pygame.draw.rect(surface, bg, btn)
            pygame.draw.rect(surface, (150, 150, 150), btn, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        # Layer selector
        layer_x = self.MAP_VIEW_X + 420
        layer_label = self.font_label.render("Layer:", True, self.COLOR_TEXT)
        surface.blit(layer_label, (layer_x, ctrl_y + 6))

        self.btn_layer_bg = pygame.Rect(layer_x + 55, ctrl_y, 50, btn_h)
        self.btn_layer_fg = pygame.Rect(layer_x + 110, ctrl_y, 50, btn_h)
        self.btn_layer_both = pygame.Rect(layer_x + 165, ctrl_y, 55, btn_h)
        self.btn_show_fg = pygame.Rect(layer_x + 230, ctrl_y, 75, btn_h)

        layer_buttons = [
            (self.btn_layer_bg, "BG", self.active_layer == self.LAYER_BG),
            (self.btn_layer_fg, "FG", self.active_layer == self.LAYER_FG),
        ]
        if self.select_mode:
            layer_buttons.append(
                (self.btn_layer_both, "Both", self.active_layer == self.LAYER_BOTH)
            )
        for btn, label, active in layer_buttons:
            bg = (100, 150, 255) if active else (60, 60, 60)
            pygame.draw.rect(surface, bg, btn)
            pygame.draw.rect(surface, (150, 150, 150), btn, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        # FG visibility toggle (3 states)
        fg_labels = {self.FG_OFF: "FG Off", self.FG_ON: "FG On", self.FG_FULL: "FG Full"}
        fg_colors = {self.FG_OFF: (60, 50, 40), self.FG_ON: (150, 120, 60), self.FG_FULL: (60, 150, 60)}
        pygame.draw.rect(surface, fg_colors[self.show_fg], self.btn_show_fg)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_show_fg, 1)
        t = self.font_label.render(fg_labels[self.show_fg], True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_show_fg.center))

        # Shift map buttons (directional arrows)
        shift_x = layer_x + 330
        shift_label = self.font_label.render("Shift:", True, self.COLOR_TEXT)
        surface.blit(shift_label, (shift_x, ctrl_y + 6))
        sbtn = btn_h
        sx = shift_x + 50
        self.btn_shift_left = pygame.Rect(sx, ctrl_y, sbtn, sbtn)
        self.btn_shift_up = pygame.Rect(sx + sbtn + 2, ctrl_y, sbtn, sbtn)
        self.btn_shift_down = pygame.Rect(sx + (sbtn + 2) * 2, ctrl_y, sbtn, sbtn)
        self.btn_shift_right = pygame.Rect(sx + (sbtn + 2) * 3, ctrl_y, sbtn, sbtn)
        for btn, arrow in [
            (self.btn_shift_left, "<"),
            (self.btn_shift_up, "^"),
            (self.btn_shift_down, "v"),
            (self.btn_shift_right, ">"),
        ]:
            pygame.draw.rect(surface, (70, 70, 90), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(arrow, True, (220, 220, 220))
            surface.blit(t, t.get_rect(center=btn.center))

        # Resize section
        resize_x = shift_x + 190
        resize_label = self.font_label.render("Dim:", True, self.COLOR_TEXT)
        surface.blit(resize_label, (resize_x, ctrl_y + 6))

        # Width field
        self.resize_w_rect = pygame.Rect(resize_x + 40, ctrl_y, 55, btn_h)
        w_bg = (60, 60, 80) if self.resize_editing == 0 else (50, 50, 50)
        pygame.draw.rect(surface, w_bg, self.resize_w_rect)
        border_c = (100, 150, 255) if self.resize_editing == 0 else (100, 100, 100)
        pygame.draw.rect(surface, border_c, self.resize_w_rect, 1)
        w_display = self.resize_w_text
        if self.resize_editing == 0:
            w_display += "|"
        t = self.font_label.render(w_display, True, (220, 220, 220))
        surface.blit(t, (self.resize_w_rect.x + 4, self.resize_w_rect.y + 7))

        x_label = self.font_label.render("x", True, self.COLOR_TEXT)
        surface.blit(x_label, (resize_x + 99, ctrl_y + 7))

        # Height field
        self.resize_h_rect = pygame.Rect(resize_x + 110, ctrl_y, 55, btn_h)
        h_bg = (60, 60, 80) if self.resize_editing == 1 else (50, 50, 50)
        pygame.draw.rect(surface, h_bg, self.resize_h_rect)
        border_c = (100, 150, 255) if self.resize_editing == 1 else (100, 100, 100)
        pygame.draw.rect(surface, border_c, self.resize_h_rect, 1)
        h_display = self.resize_h_text
        if self.resize_editing == 1:
            h_display += "|"
        t = self.font_label.render(h_display, True, (220, 220, 220))
        surface.blit(t, (self.resize_h_rect.x + 4, self.resize_h_rect.y + 7))

        # Resize button
        self.btn_resize = pygame.Rect(resize_x + 175, ctrl_y, 70, btn_h)
        pygame.draw.rect(surface, (80, 120, 80), self.btn_resize)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_resize, 1)
        t = self.font_label.render("Resize", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_resize.center))

        # Map selector
        map_y = ctrl_y + 40
        map_label = self.font_label.render("Mappe:", True, self.COLOR_TEXT)
        surface.blit(map_label, (self.MAP_VIEW_X, map_y + 4))

        self._map_btn_rects = []
        for i, mf in enumerate(self.map_files[:12]):
            mbx = self.MAP_VIEW_X + 60 + i * 110
            btn = pygame.Rect(mbx, map_y, 105, 28)
            self._map_btn_rects.append((btn, mf))

            is_current = (self.current_map_file and Path(self.current_map_file).name == mf)
            bg = (80, 100, 140) if is_current else (55, 55, 60)
            pygame.draw.rect(surface, bg, btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(mf, True, (220, 220, 220))
            surface.blit(t, t.get_rect(center=btn.center))

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse clicks"""
        # Confirmation popup intercepts all clicks
        if self._confirm_active:
            self.handle_confirm_click(mouse_x, mouse_y)
            return
        # Stop resize editing if clicking outside fields
        if self.resize_editing >= 0:
            if not (hasattr(self, 'resize_w_rect') and self.resize_w_rect.collidepoint(mouse_x, mouse_y)) and \
               not (hasattr(self, 'resize_h_rect') and self.resize_h_rect.collidepoint(mouse_x, mouse_y)):
                self.resize_editing = -1

        # Check tile picker
        self._handle_picker_click(mouse_x, mouse_y)

        # Check map view
        self._handle_map_click(mouse_x, mouse_y)

        # Check attribute clicks
        self._handle_attribute_click(mouse_x, mouse_y)

        # Check control buttons
        self._handle_controls_click(mouse_x, mouse_y)

    def _handle_picker_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle tile picker clicks - start drag selection, or set tile ID field"""
        tile_id = self._picker_tile_at(mouse_x, mouse_y)
        if tile_id >= 0:
            # If editing a tile ID field in object mode, set the value directly
            if (self.object_mode and self.obj_editing_field >= 0 and
                    0 <= self.selected_object < len(self.objects)):
                obj = self.objects[self.selected_object]
                field_keys = self._get_obj_field_keys()
                if self.obj_editing_field < len(field_keys):
                    fkey = field_keys[self.obj_editing_field]
                    # Only apply to known tile ID fields (not group IDs)
                    if ((obj['type'] == self.ENT_ITEM and fkey == 'param2') or
                            (obj['type'] == self.ENT_SWITCH and fkey in ('param2', 'param3'))):
                        obj[fkey] = tile_id
                        self.obj_editing_field = -1
                        self.obj_field_text = ""
                        self.dirty = True
                        return
            self._picker_dragging = True
            self.picker_drag_start = tile_id
            self.picker_drag_end = tile_id

    def _map_coords_at(self, mouse_x: int, mouse_y: int) -> Tuple[int, int]:
        """Convert screen coords to map tile coords. Returns (-1,-1) if outside."""
        rel_x = mouse_x - self.MAP_VIEW_X
        rel_y = mouse_y - self.MAP_VIEW_Y
        if not (0 <= rel_x < self.MAP_VIEW_WIDTH and 0 <= rel_y < self.MAP_VIEW_HEIGHT):
            return (-1, -1)
        zoomed_tile = self.TILE_SIZE * self.zoom_level
        mx = int(self.camera_x + rel_x / zoomed_tile)
        my = int(self.camera_y + rel_y / zoomed_tile)
        if 0 <= mx < self.map_width and 0 <= my < self.map_height:
            return (mx, my)
        return (-1, -1)

    def _world_coords_at(self, mouse_x: int, mouse_y: int) -> Tuple[int, int]:
        """Convert screen coords to world pixel coords. Returns (-1,-1) if outside."""
        rel_x = mouse_x - self.MAP_VIEW_X
        rel_y = mouse_y - self.MAP_VIEW_Y
        if not (0 <= rel_x < self.MAP_VIEW_WIDTH and 0 <= rel_y < self.MAP_VIEW_HEIGHT):
            return (-1, -1)
        zoomed_tile = self.TILE_SIZE * self.zoom_level
        wx = int((self.camera_x + rel_x / zoomed_tile) * self.TILE_SIZE)
        wy = int((self.camera_y + rel_y / zoomed_tile) * self.TILE_SIZE)
        return (wx, wy)

    def _object_at_screen(self, mouse_x: int, mouse_y: int, radius: int = 12) -> int:
        """Find object near screen position. Returns index or -1."""
        zoomed_tile = self.TILE_SIZE * self.zoom_level
        for idx, obj in enumerate(self.objects):
            ox = self.MAP_VIEW_X + int((obj['x'] / self.TILE_SIZE - self.camera_x) * zoomed_tile)
            oy = self.MAP_VIEW_Y + int((obj['y'] / self.TILE_SIZE - self.camera_y) * zoomed_tile)
            obj_size = max(8, int(zoomed_tile * 0.8))
            cx = ox + obj_size // 2
            cy = oy + obj_size // 2
            if abs(mouse_x - cx) < radius and abs(mouse_y - cy) < radius:
                return idx
        return -1

    def _handle_map_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle single click on map: paint brush + toggle attribute + selection + objects"""
        mx, my = self._map_coords_at(mouse_x, mouse_y)
        if mx < 0:
            return

        # Ctrl+click on active selection: start move mode (same as right-drag)
        if pygame.key.get_mods() & pygame.KMOD_CTRL and self.selection_rect is not None:
            if self._start_sel_move(mouse_x, mouse_y, button=1):
                return

        # Object mode
        if self.object_mode:
            # Commit any in-progress field edit
            self._commit_obj_field()
            # Check if clicking on an existing object
            clicked_obj = self._object_at_screen(mouse_x, mouse_y)
            if clicked_obj >= 0:
                self.selected_object = clicked_obj
                self.dragging_object = True
                self._obj_drag_button = 1
                wx, wy = self._world_coords_at(mouse_x, mouse_y)
                obj = self.objects[clicked_obj]
                self.object_drag_offset = (obj['x'] - wx, obj['y'] - wy)
            else:
                # Place new object (snapped to grid, one per tile)
                mx_tile, my_tile = self._map_coords_at(mouse_x, mouse_y)
                if mx_tile >= 0:
                    wx = mx_tile * self.TILE_SIZE
                    wy = my_tile * self.TILE_SIZE
                    # Check if an entity already exists at this tile
                    existing = -1
                    for ei, eo in enumerate(self.objects):
                        if eo['x'] == wx and eo['y'] == wy:
                            existing = ei
                            break
                    if existing >= 0:
                        # Select the existing object instead of placing a new one
                        self.selected_object = existing
                    else:
                        self.push_undo()
                        new_obj = {
                            'type': self.object_place_type,
                            'subtype': 0,
                            'x': wx, 'y': wy,
                            'param1': 0, 'param2': 0, 'param3': 0,
                            'flags': 0,
                        }
                        self.objects.append(new_obj)
                        self.selected_object = len(self.objects) - 1
                        self.dirty = True
            return

        # Select mode: paste or start new selection
        if self.select_mode:
            if self.paste_mode:
                self._paste_clipboard(mx, my)
                self.paste_mode = False
                return
            # Start new selection drag
            self.selecting = True
            self.selection_start = (mx, my)
            self.selection_end = (mx, my)
            self.selection_rect = None
            return

        # Group painting mode
        if self.paint_groups:
            self.push_undo()
            # Toggle: if cell already has this group_id, clear it; otherwise set it
            if self.group_ids[my, mx] == self.selected_group_id:
                self.group_ids[my, mx] = 0
            else:
                self.group_ids[my, mx] = self.selected_group_id
            self.dirty = True
            return

        # Flood fill mode
        if self.fill_mode:
            if self.paint_tiles:
                self.flood_fill_tiles(mx, my)
            if self.paint_attributes:
                self.flood_fill_attributes(mx, my)
            return

        # Normal modes: push undo once before modifying
        if self.paint_tiles or self.paint_attributes:
            self.push_undo()
        if self.paint_tiles:
            self.paint_brush(mx, my)
            self._last_brush_pos = (mx, my)
        if self.paint_attributes:
            self.toggle_attribute(mx, my, self.selected_attribute)

    def _handle_map_drag(self, mouse_x: int, mouse_y: int) -> None:
        """Handle drag on map: step brush by its size, SET attribute (no toggle), group paint, or selection"""
        mx, my = self._map_coords_at(mouse_x, mouse_y)
        if mx < 0:
            return
        # Selection drag
        if self.select_mode and self.selecting:
            self.selection_end = (mx, my)
            return
        # Group drag painting (set, not toggle)
        if self.paint_groups:
            if 0 <= mx < self.map_width and 0 <= my < self.map_height:
                self.group_ids[my, mx] = self.selected_group_id
                self.dirty = True
            return
        if self.paint_tiles:
            lx, ly = self._last_brush_pos
            if lx < 0 or self.brush_w <= 1 and self.brush_h <= 1:
                # Single tile or first drag: paint at cursor
                self.paint_brush(mx, my)
                self._last_brush_pos = (mx, my)
            else:
                # Multi-tile: step when cursor crosses brush boundary
                dx = mx - lx
                dy = my - ly
                if abs(dx) >= self.brush_w or abs(dy) >= self.brush_h:
                    step_x = lx + (dx // self.brush_w) * self.brush_w if abs(dx) >= self.brush_w else lx
                    step_y = ly + (dy // self.brush_h) * self.brush_h if abs(dy) >= self.brush_h else ly
                    self.paint_brush(step_x, step_y)
                    self._last_brush_pos = (step_x, step_y)
        if self.paint_attributes:
            self.set_attribute(mx, my, self.selected_attribute)

    def _handle_attribute_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle attribute panel and group panel clicks"""
        if self.object_mode:
            return
        # Group panel clicks
        if self.paint_groups:
            if hasattr(self, '_group_btns'):
                for btn, gid in self._group_btns:
                    if btn.collidepoint(mouse_x, mouse_y):
                        self.selected_group_id = gid
                        # Center camera on group if in use
                        if np.any(self.group_ids == gid):
                            ys, xs = np.where(self.group_ids == gid)
                            cx = (int(xs.min()) + int(xs.max()) + 1) * self.TILE_SIZE // 2
                            cy = (int(ys.min()) + int(ys.max()) + 1) * self.TILE_SIZE // 2
                            self._center_camera_on(cx, cy)
                        return
            if hasattr(self, '_btn_clear_group') and self._btn_clear_group.collidepoint(mouse_x, mouse_y):
                gid = self.selected_group_id
                if np.any(self.group_ids == gid):
                    self._show_confirm(
                        f"Cancella gruppo {gid}",
                        f"Rimuovere il gruppo {gid} dalla mappa?",
                        lambda g=gid: self._do_clear_group(g))
                return
            if hasattr(self, '_btn_clear_groups') and self._btn_clear_groups.collidepoint(mouse_x, mouse_y):
                self._show_confirm(
                    "Cancella tutti i gruppi",
                    "Questa azione rimuovera' tutti i gruppi dalla mappa.\n"
                    "Porte, elevator e pushable potrebbero smettere\n"
                    "di funzionare correttamente!",
                    self._do_clear_all_groups)
                return
            return
        for i, (name, attr) in enumerate(self.ATTRIBUTES):
            row = i % 4
            col = i // 4
            x = self.ATTRS_X + col * 140
            y = self.ATTRS_Y + row * 25
            checkbox_rect = pygame.Rect(x, y, 100, 16)

            if checkbox_rect.collidepoint(mouse_x, mouse_y):
                self.selected_attribute = attr
                return

    def _handle_controls_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle control button clicks"""
        # Mode buttons
        if hasattr(self, 'btn_mode_paint') and self.btn_mode_paint.collidepoint(mouse_x, mouse_y):
            self.paint_tiles = not self.paint_tiles
            self.select_mode = False
            self.object_mode = False
            self.paint_groups = False
            self._cancel_selection()
            return
        if hasattr(self, 'btn_mode_attrs') and self.btn_mode_attrs.collidepoint(mouse_x, mouse_y):
            self.paint_attributes = not self.paint_attributes
            self.select_mode = False
            self.object_mode = False
            self.paint_groups = False
            self._cancel_selection()
            return
        if hasattr(self, 'btn_mode_select') and self.btn_mode_select.collidepoint(mouse_x, mouse_y):
            self.select_mode = not self.select_mode
            if self.select_mode:
                self.paint_tiles = False
                self.paint_attributes = False
                self.object_mode = False
                self.paint_groups = False
            else:
                self._cancel_selection()
            return
        if hasattr(self, 'btn_mode_objects') and self.btn_mode_objects.collidepoint(mouse_x, mouse_y):
            self.object_mode = not self.object_mode
            if self.object_mode:
                self.paint_tiles = False
                self.paint_attributes = False
                self.select_mode = False
                self.paint_groups = False
                self._cancel_selection()
            else:
                self._commit_obj_field()
                self.selected_object = -1
            return
        if hasattr(self, 'btn_mode_groups') and self.btn_mode_groups.collidepoint(mouse_x, mouse_y):
            self.paint_groups = not self.paint_groups
            if self.paint_groups:
                self.paint_tiles = False
                self.paint_attributes = False
                self.select_mode = False
                self.object_mode = False
                self._cancel_selection()
            return

        # Object type selector (in object panel)
        if self.object_mode and hasattr(self, '_obj_type_btns'):
            for btn, etype in self._obj_type_btns:
                if btn.collidepoint(mouse_x, mouse_y):
                    self.object_place_type = etype
                    return
            # Object navigation arrows
            for btn, etype, delta in self._obj_nav_btns:
                if btn.collidepoint(mouse_x, mouse_y):
                    self._navigate_to_object(etype, delta)
                    return

        # Wardrobe checkbox toggle
        if (self.object_mode and hasattr(self, '_wardrobe_cb_rect') and
                self._wardrobe_cb_rect is not None and
                self._wardrobe_cb_rect.collidepoint(mouse_x, mouse_y)):
            if 0 <= self.selected_object < len(self.objects):
                obj = self.objects[self.selected_object]
                if obj['type'] == self.ENT_DOOR:
                    obj['flags'] ^= 0x02  # Toggle DOOR_WARDROBE
                    self.dirty = True
            return

        # Extra checkboxes (elevator invert, pushable pullable)
        if self.object_mode and hasattr(self, '_extra_cb_rects'):
            for cb_rect, cb_id in self._extra_cb_rects:
                if cb_rect.collidepoint(mouse_x, mouse_y):
                    if 0 <= self.selected_object < len(self.objects):
                        obj = self.objects[self.selected_object]
                        if cb_id == 'elev_invert':
                            obj['flags'] ^= 0x02  # Toggle ELEV_INVERT
                        elif cb_id == 'push_pullable':
                            obj['flags'] ^= 0x01  # Toggle PUSH_PULLABLE
                        elif cb_id == 'item_animated':
                            obj['flags'] ^= 0x04  # Toggle ITEM_ANIMATED
                        self.dirty = True
                    return

        # Dropdown option click (if dropdown is open)
        if self.object_mode and self._dropdown_open >= 0 and self._dropdown_rects:
            for vi, orect in enumerate(self._dropdown_rects):
                if orect.collidepoint(mouse_x, mouse_y):
                    i = self._dropdown_scroll + vi
                    if 0 <= self.selected_object < len(self.objects):
                        obj = self.objects[self.selected_object]
                        val, label = self._dropdown_options[i]
                        field_keys = self._get_obj_field_keys()
                        fi = self._dropdown_open
                        if fi < len(field_keys):
                            fkey = field_keys[fi]
                            if obj['type'] == self.ENT_ITEM and fkey == 'param3':
                                self._apply_item_location(obj, val)
                            elif fkey == '_elev_dir':
                                obj['flags'] = (obj['flags'] & ~0x01) | (val & 0x01)
                            elif fkey == '_elev_frozen':
                                obj['flags'] = (obj['flags'] & ~0x04) | ((val & 0x01) << 2)
                            elif fkey == '_sw_action':
                                obj['flags'] = (obj['flags'] & ~0x07) | (val & 0x07)
                            else:
                                obj[fkey] = val
                            self.dirty = True
                    self._close_dropdown()
                    return
            # Clicked outside dropdown — close it
            self._close_dropdown()
            return

        # Object field editing (click on subtype/param1/param2/param3 fields)
        if self.object_mode and self._obj_field_rects:
            for frect, fi in self._obj_field_rects:
                if frect.collidepoint(mouse_x, mouse_y):
                    if 0 <= self.selected_object < len(self.objects):
                        obj = self.objects[self.selected_object]
                        item_dd_fields = self._get_item_dropdown_fields(obj)
                        if fi in item_dd_fields:
                            # Open dropdown
                            self._dropdown_open = fi
                            self._dropdown_options = item_dd_fields[fi]
                            self._dropdown_field_rect = frect
                            self._dropdown_rects = []
                            self._dropdown_scroll = 0
                            self.obj_editing_field = -1
                        else:
                            field_keys = self._get_obj_field_keys()
                            if fi < len(field_keys):
                                fkey = field_keys[fi]
                                self._close_dropdown()
                                self.obj_editing_field = fi
                                if fkey == '_elev_dir':
                                    self.obj_field_text = str(obj['flags'] & 0x01)
                                elif fkey == '_elev_frozen':
                                    self.obj_field_text = str((obj['flags'] >> 2) & 0x01)
                                elif fkey == '_sw_action':
                                    self.obj_field_text = str(obj['flags'] & 0x07)
                                else:
                                    self.obj_field_text = str(obj[fkey])
                    return
            # Clicking outside fields while editing: commit
            if self.obj_editing_field >= 0:
                self._commit_obj_field()
            if self._dropdown_open >= 0:
                self._close_dropdown()

        # Shift buttons (selection-aware: shift only selected area if active)
        if hasattr(self, 'btn_shift_left') and self.btn_shift_left.collidepoint(mouse_x, mouse_y):
            if self.select_mode and self.selection_rect is not None:
                self.shift_selection(-1, 0)
            else:
                self.shift_map(-1, 0)
            return
        if hasattr(self, 'btn_shift_up') and self.btn_shift_up.collidepoint(mouse_x, mouse_y):
            if self.select_mode and self.selection_rect is not None:
                self.shift_selection(0, -1)
            else:
                self.shift_map(0, -1)
            return
        if hasattr(self, 'btn_shift_down') and self.btn_shift_down.collidepoint(mouse_x, mouse_y):
            if self.select_mode and self.selection_rect is not None:
                self.shift_selection(0, 1)
            else:
                self.shift_map(0, 1)
            return
        if hasattr(self, 'btn_shift_right') and self.btn_shift_right.collidepoint(mouse_x, mouse_y):
            if self.select_mode and self.selection_rect is not None:
                self.shift_selection(1, 0)
            else:
                self.shift_map(1, 0)
            return

        # Layer buttons
        if hasattr(self, 'btn_layer_bg') and self.btn_layer_bg.collidepoint(mouse_x, mouse_y):
            self.active_layer = self.LAYER_BG
            return
        if hasattr(self, 'btn_layer_fg') and self.btn_layer_fg.collidepoint(mouse_x, mouse_y):
            self.active_layer = self.LAYER_FG
            return
        if self.select_mode and hasattr(self, 'btn_layer_both') and self.btn_layer_both.collidepoint(mouse_x, mouse_y):
            self.active_layer = self.LAYER_BOTH
            return
        if hasattr(self, 'btn_show_fg') and self.btn_show_fg.collidepoint(mouse_x, mouse_y):
            self.show_fg = (self.show_fg + 1) % 3  # Off → On → Full → Off
            return

        # Resize fields
        if hasattr(self, 'resize_w_rect') and self.resize_w_rect.collidepoint(mouse_x, mouse_y):
            self.resize_editing = 0
            return
        if hasattr(self, 'resize_h_rect') and self.resize_h_rect.collidepoint(mouse_x, mouse_y):
            self.resize_editing = 1
            return

        # Resize button
        if hasattr(self, 'btn_resize') and self.btn_resize.collidepoint(mouse_x, mouse_y):
            try:
                new_w = int(self.resize_w_text) if self.resize_w_text else self.map_width
                new_h = int(self.resize_h_text) if self.resize_h_text else self.map_height
                if new_w > 0 and new_h > 0:
                    self.resize_map(new_w, new_h)
            except ValueError:
                pass
            self.resize_editing = -1
            return

        # Map selector buttons
        if hasattr(self, '_map_btn_rects'):
            for btn, mf in self._map_btn_rects:
                if btn.collidepoint(mouse_x, mouse_y):
                    if self.current_map_file:
                        map_dir = Path(self.current_map_file).parent
                        filepath = str(map_dir / mf)
                        if self.load_map(filepath):
                            self.dirty = False
                            print(f"✓ Mappa caricata: {mf}")
                    return

    def handle_drag(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse drag (painting, picker selection, or object dragging)"""
        if self._sel_moving and self._sel_move_button == 1:
            self.handle_right_drag(mouse_x, mouse_y)
            return
        if self._picker_dragging:
            tile_id = self._picker_tile_at(mouse_x, mouse_y)
            if tile_id >= 0:
                self.picker_drag_end = tile_id
        elif self.dragging_object and 0 <= self.selected_object < len(self.objects):
            mx_tile, my_tile = self._map_coords_at(mouse_x, mouse_y)
            if mx_tile >= 0:
                obj = self.objects[self.selected_object]
                obj['x'] = mx_tile * self.TILE_SIZE
                obj['y'] = my_tile * self.TILE_SIZE
                self.dirty = True
        else:
            self._handle_map_drag(mouse_x, mouse_y)

    def handle_drag_end(self) -> None:
        """Finalize picker drag selection, map selection, or object drag"""
        if self._sel_moving and self._sel_move_button == 1:
            self._commit_sel_move()
            return
        if self.dragging_object:
            self.dragging_object = False
        if self._picker_dragging:
            self._finalize_picker_drag()
            self._picker_dragging = False
        if self.selecting:
            x1 = min(self.selection_start[0], self.selection_end[0])
            y1 = min(self.selection_start[1], self.selection_end[1])
            x2 = max(self.selection_start[0], self.selection_end[0])
            y2 = max(self.selection_start[1], self.selection_end[1])
            self.selection_rect = (x1, y1, x2 - x1 + 1, y2 - y1 + 1)
            self.selecting = False
        self._last_brush_pos = (-1, -1)

    def handle_scroll(self, direction: int, mouse_x: int = -1, mouse_y: int = -1) -> None:
        """Handle mouse wheel zoom, anchored to mouse position"""
        if self._confirm_active:
            return
        # Scroll dropdown if open
        if self._dropdown_open >= 0 and self._dropdown_options:
            self._dropdown_scroll -= direction
            self._dropdown_scroll = max(0, self._dropdown_scroll)
            return
        old_zoom = self.zoom_level
        if direction > 0:
            self.zoom_level = min(self.ZOOM_MAX, self.zoom_level + self.ZOOM_STEP)
        else:
            self.zoom_level = max(self.ZOOM_MIN, self.zoom_level - self.ZOOM_STEP)

        if self.zoom_level == old_zoom:
            return

        # Anchor zoom to mouse position so tile under cursor stays put
        rel_x = mouse_x - self.MAP_VIEW_X
        rel_y = mouse_y - self.MAP_VIEW_Y
        if 0 <= rel_x < self.MAP_VIEW_WIDTH and 0 <= rel_y < self.MAP_VIEW_HEIGHT:
            old_zoomed = self.TILE_SIZE * old_zoom
            map_x = self.camera_x + rel_x / old_zoomed
            map_y = self.camera_y + rel_y / old_zoomed

            new_zoomed = self.TILE_SIZE * self.zoom_level
            self.camera_x = map_x - rel_x / new_zoomed
            self.camera_y = map_y - rel_y / new_zoomed

        self._clamp_camera()

    def handle_scroll_h(self, direction: int) -> None:
        """Handle horizontal scrolling (Shift+wheel)"""
        self.camera_x -= direction * self.SCROLL_SPEED
        self._clamp_camera()

    def handle_scroll_v(self, direction: int) -> None:
        """Handle vertical scrolling (Ctrl+wheel)"""
        self.camera_y -= direction * self.SCROLL_SPEED
        self._clamp_camera()

    def handle_mouse_move(self, mouse_x: int, mouse_y: int) -> None:
        """Update hover state based on mouse position over the map"""
        rel_x = mouse_x - self.MAP_VIEW_X
        rel_y = mouse_y - self.MAP_VIEW_Y

        if not (0 <= rel_x < self.MAP_VIEW_WIDTH and 0 <= rel_y < self.MAP_VIEW_HEIGHT):
            self.hover_attribute = 0
            self.hover_map_pos = (-1, -1)
            return

        zoomed_tile = self.TILE_SIZE * self.zoom_level
        map_x = int(self.camera_x + rel_x / zoomed_tile)
        map_y = int(self.camera_y + rel_y / zoomed_tile)

        if 0 <= map_x < self.map_width and 0 <= map_y < self.map_height:
            self.hover_attribute = int(self.attributes[map_y, map_x])
            self.hover_map_pos = (map_x, map_y)
        else:
            self.hover_attribute = 0
            self.hover_map_pos = (-1, -1)

    def handle_key(self, key: int) -> None:
        """Handle keyboard input"""
        # If editing resize fields
        if self.resize_editing >= 0:
            return  # handled by handle_key_event

        # Delete selected object
        if self.object_mode and key == pygame.K_DELETE:
            if 0 <= self.selected_object < len(self.objects):
                self.push_undo()
                self.objects.pop(self.selected_object)
                self.selected_object = -1
                self.dirty = True
            return

        # Measure tool toggle
        if key == pygame.K_m:
            if not self.measure_active:
                self.measure_active = True
                self.measure_start = self.hover_map_pos
            else:
                self.measure_active = False
                self.measure_start = (-1, -1)
            return

        # Flood fill toggle
        if key == pygame.K_f:
            self.fill_mode = not self.fill_mode
            return

        # Tile lock toggle (L key)
        if key == pygame.K_l:
            tid = self.selected_tile
            if tid in self.locked_tiles:
                self.locked_tiles.discard(tid)
            else:
                self.locked_tiles.add(tid)
            return

        if key == pygame.K_LEFT:
            self.camera_x -= 1
        elif key == pygame.K_RIGHT:
            self.camera_x += 1
        elif key == pygame.K_UP:
            self.camera_y -= 1
        elif key == pygame.K_DOWN:
            self.camera_y += 1
        else:
            return
        self._clamp_camera()

    def _get_obj_field_keys(self):
        """Return field keys for the currently selected object type."""
        if 0 <= self.selected_object < len(self.objects):
            otype = self.objects[self.selected_object]['type']
            if otype == self.ENT_ITEM:
                return ['subtype', 'param1', 'param2', 'param3']
            if otype == self.ENT_ENEMY:
                return ['subtype', 'param1', 'param3']
            if otype == self.ENT_ELEVATOR:
                return ['subtype', 'param1', 'param2', 'param3', '_elev_dir', '_elev_frozen']
            if otype == self.ENT_PUSHABLE:
                return ['param1']
            if otype == self.ENT_SWITCH:
                return ['subtype', '_sw_action', 'param1', 'param2', 'param3']
        return ['subtype', 'param1', 'param2']

    def _get_item_dropdown_fields(self, obj):
        """Return dict of {field_index: [(value, label), ...]} for dropdown fields."""
        if obj['type'] == self.ENT_ITEM:
            return {
                0: [(0, "Sconosciuto"), (1, "Chiave"), (2, "Generico"),
                    (3, "Medicina"), (4, "Vita")],
                3: self._build_location_options(),
            }
        if obj['type'] == self.ENT_ELEVATOR:
            return {
                4: [(0, "Verticale"), (1, "Orizzontale")],  # _elev_dir
                5: [(0, "No"), (1, "Si")],  # _elev_frozen
            }
        if obj['type'] == self.ENT_SWITCH:
            return {
                0: [(0, "Pressione"), (1, "Leva")],
                1: [(0, "Porta"), (1, "Ascensore"), (2, "Passaggio")],  # _sw_action
            }
        return {}

    def _commit_obj_field(self):
        """Commit the currently edited object field value."""
        if self.obj_editing_field < 0:
            return
        if 0 <= self.selected_object < len(self.objects):
            field_keys = self._get_obj_field_keys()
            if self.obj_editing_field >= len(field_keys):
                self.obj_editing_field = -1
                self.obj_field_text = ""
                return
            fkey = field_keys[self.obj_editing_field]
            try:
                val = int(self.obj_field_text) if self.obj_field_text else 0
                # Clamp to signed short range (matches MapObject format)
                if val < -32768:
                    val = -32768
                if val > 32767:
                    val = 32767
                if fkey == '_elev_dir':
                    obj = self.objects[self.selected_object]
                    obj['flags'] = (obj['flags'] & ~0x01) | (val & 0x01)
                elif fkey == '_elev_frozen':
                    obj = self.objects[self.selected_object]
                    obj['flags'] = (obj['flags'] & ~0x04) | ((val & 0x01) << 2)
                elif fkey == '_sw_action':
                    obj = self.objects[self.selected_object]
                    obj['flags'] = (obj['flags'] & ~0x07) | (val & 0x07)
                else:
                    self.objects[self.selected_object][fkey] = val
                self.dirty = True
            except ValueError:
                pass
        self.obj_editing_field = -1
        self.obj_field_text = ""

    def _close_dropdown(self):
        """Close any open dropdown."""
        self._dropdown_open = -1
        self._dropdown_options = []
        self._dropdown_rects = []
        self._dropdown_field_rect = None
        self._dropdown_scroll = 0

    def handle_key_event(self, event) -> bool:
        """Handle full key event for text fields. Returns True if consumed."""
        # Close dropdown on Escape
        if self._dropdown_open >= 0 and event.key == pygame.K_ESCAPE:
            self._close_dropdown()
            return True
        # Object field editing
        if self.obj_editing_field >= 0:
            if event.key == pygame.K_RETURN:
                self._commit_obj_field()
                return True
            elif event.key == pygame.K_ESCAPE:
                self.obj_editing_field = -1
                self.obj_field_text = ""
                return True
            elif event.key == pygame.K_TAB:
                self._commit_obj_field()
                # Cycle to next field
                field_keys = self._get_obj_field_keys()
                self.obj_editing_field = (self.obj_editing_field + 1) % len(field_keys)
                if 0 <= self.selected_object < len(self.objects):
                    fkey = field_keys[self.obj_editing_field]
                    if fkey == '_elev_dir':
                        self.obj_field_text = str(self.objects[self.selected_object]['flags'] & 0x01)
                    elif fkey == '_elev_frozen':
                        self.obj_field_text = str((self.objects[self.selected_object]['flags'] >> 2) & 0x01)
                    elif fkey == '_sw_action':
                        self.obj_field_text = str(self.objects[self.selected_object]['flags'] & 0x07)
                    else:
                        self.obj_field_text = str(self.objects[self.selected_object][fkey])
                return True
            elif event.key == pygame.K_BACKSPACE:
                self.obj_field_text = self.obj_field_text[:-1]
                return True
            elif event.unicode and (event.unicode.isdigit() or event.unicode == '-'):
                if len(self.obj_field_text) < 5:
                    self.obj_field_text += event.unicode
                return True
            return True  # Consume all keys when editing

        if self.resize_editing < 0:
            return False

        if event.key == pygame.K_RETURN:
            self.resize_editing = -1
            return True
        elif event.key == pygame.K_ESCAPE:
            self.resize_editing = -1
            self.resize_w_text = str(self.map_width)
            self.resize_h_text = str(self.map_height)
            return True
        elif event.key == pygame.K_TAB:
            self.resize_editing = 1 - self.resize_editing
            return True
        elif event.key == pygame.K_BACKSPACE:
            if self.resize_editing == 0:
                self.resize_w_text = self.resize_w_text[:-1]
            else:
                self.resize_h_text = self.resize_h_text[:-1]
            return True
        elif event.unicode and event.unicode.isdigit():
            if self.resize_editing == 0 and len(self.resize_w_text) < 3:
                self.resize_w_text += event.unicode
            elif self.resize_editing == 1 and len(self.resize_h_text) < 3:
                self.resize_h_text += event.unicode
            return True

        return True  # Consume all keys when editing
