"""Sprite editor for 32x32 multi-sprite, multi-frame sprites with animation preview"""

import pygame
import sys
import numpy as np
from typing import Optional, Tuple, List, Dict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, SpriteFormat, VGAPalette
from core.image_import import open_file_dialog, import_image


class SpriteEditor:
    """Multi-sprite editor with variable frame count and animation preview"""

    # Sprite constants
    SPRITE_SIZE = 32

    # Layout constants  (1920x1080 window, tabs at y~160)
    SPRITE_LIST_X = 30
    SPRITE_LIST_Y = 160
    SPRITE_LIST_W = 180
    SPRITE_LIST_ROW_H = 28
    SPRITE_LIST_VISIBLE = 16

    # Frame strip (vertical, left of canvas)
    FRAME_STRIP_X = 218
    FRAME_STRIP_Y = 180       # below "Frames" label
    FRAME_SIZE = 64            # 2x pixel-perfect for 32x32
    FRAME_SPACING = 6
    FRAME_MAX_VISIBLE = 8

    # Canvas (3x = 768px target)
    CANVAS_X = 296
    CANVAS_Y = 160
    CANVAS_TARGET = 768

    # Mini palette (right of canvas)
    MINI_PAL_SWATCH = 16
    MINI_PAL_SPACING = 1
    MINI_PAL_COLS = 16
    MINI_PAL_ROWS = 16
    MINI_PAL_X = 1080
    MINI_PAL_Y = 160

    # Animation preview (right of palette, doubled size)
    ANIM_X = 1372
    ANIM_Y = 160
    ANIM_PREVIEW_TARGET = 256  # doubled from 128

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TEXT = (200, 200, 200)
    COLOR_PANEL_BG = (30, 30, 35)

    # Drawing tools (same as tile editor minus Text)
    TOOL_PENCIL = 0
    TOOL_FILL = 1
    TOOL_EYEDROPPER = 2
    TOOL_ERASER = 3
    TOOL_LINE = 4
    TOOL_RECT = 5
    TOOL_BOX = 6
    TOOL_LIGHTEN = 7
    TOOL_DARKEN = 8
    TOOL_GRAD_LIN = 9
    TOOL_GRAD_RAD = 10
    TOOL_DITHER = 11

    TOOLS = ['Pencil', 'Fill', 'Eyedrop', 'Eraser', 'Line', 'Rect', 'Box',
             'Light', 'Dark', 'GradL', 'GradR', 'Dither']

    # Transparent color index for sprites
    TRANSPARENT = 0xFF

    def __init__(self, palette: VGAPalette, width: int = 1280, height: int = 720):
        self.palette = palette
        self.width = width
        self.height = height

        # Multi-sprite data
        self.sprites: List[Dict] = []
        self.current_sprite = 0
        self.current_frame = 0
        self.sprite_scroll = 0

        # Canvas
        self.canvas = DrawingCanvas(self.SPRITE_SIZE, self.SPRITE_SIZE, zoom=24)

        # Drawing state
        self.current_tool = self.TOOL_PENCIL
        self.current_color = 1
        self.alt_color = 0
        self.tool_size = 1
        self._prev_tool = self.TOOL_PENCIL
        self._drag_mode = 'none'
        self._right_drag_mode = 'none'

        # Shape/gradient drag state
        self._shape_start = None
        self._shape_snapshot = None

        # Pixel selection (right-click on canvas)
        self._psel_active = False          # True while dragging to create selection
        self._psel_start = (-1, -1)        # pixel coords of drag start
        self._psel_end = (-1, -1)          # pixel coords of drag end
        self._psel_rect = None             # (x, y, w, h) finalized selection
        self._psel_moving = False          # True while dragging to move selection
        self._psel_move_offset = (0, 0)
        self._psel_snapshot = None         # canvas snapshot before move
        self._psel_data = None             # extracted pixel data (numpy)
        self._psel_clipboard = None        # copied pixel data

        # Symmetry modes
        self.sym_h = False
        self.sym_v = False

        # Shade LUTs
        self._shade_lut_light = None
        self._shade_lut_dark = None
        self._shade_palette_id = None
        self._grad_palette = None

        # Animation
        self.animation_playing = False
        self.animation_frame = 0.0
        self.animation_timer = 0.0
        self.anim_first = 0   # first frame of animation range
        self.anim_last = -1   # last frame (-1 = use all)

        # Frame strip scroll
        self.frame_scroll = 0

        # Sprite list rename
        self.renaming_sprite = -1
        self.rename_text = ""
        self.rename_cursor = 0

        # Undo/redo
        self._undo_stack = []
        self._redo_stack = []
        self.UNDO_MAX = 10

        # Font
        self.font_small = pygame.font.Font(None, 22)
        self.font_label = pygame.font.Font(None, 18)
        self.font_btn = pygame.font.Font(None, 24)

        # Button rects (set in render)
        self.tool_btn_rects = []
        self.btn_size_minus = None
        self.btn_size_plus = None
        self.btn_shift_left = None
        self.btn_shift_right = None
        self.btn_shift_up = None
        self.btn_shift_down = None
        self.btn_sym_h = None
        self.btn_sym_v = None
        self._frame_btn_rects = []
        self._frame_rects = []

        self.dirty = False

    # -- Undo/Redo ---------------------------------------------------------

    def push_undo(self):
        frame = self._current_frame_data()
        if frame is not None:
            self._undo_stack.append((self.current_sprite, self.current_frame, frame.copy()))
            if len(self._undo_stack) > self.UNDO_MAX:
                self._undo_stack.pop(0)
            self._redo_stack.clear()

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        si, fi, data = self._undo_stack.pop()
        current = self._current_frame_data()
        if current is not None:
            self._redo_stack.append((self.current_sprite, self.current_frame, current.copy()))
        if 0 <= si < len(self.sprites):
            frames = self.sprites[si]['frames']
            if 0 <= fi < len(frames):
                frames[fi] = data
                if si == self.current_sprite and fi == self.current_frame:
                    self._sync_canvas_to_frame()
        self.dirty = True
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        si, fi, data = self._redo_stack.pop()
        current = self._current_frame_data()
        if current is not None:
            self._undo_stack.append((self.current_sprite, self.current_frame, current.copy()))
        if 0 <= si < len(self.sprites):
            frames = self.sprites[si]['frames']
            if 0 <= fi < len(frames):
                frames[fi] = data
                if si == self.current_sprite and fi == self.current_frame:
                    self._sync_canvas_to_frame()
        self.dirty = True
        return True

    # -- Sprite data access ------------------------------------------------

    def _current_sprite_data(self) -> Optional[Dict]:
        if 0 <= self.current_sprite < len(self.sprites):
            return self.sprites[self.current_sprite]
        return None

    def _current_frames(self) -> List[np.ndarray]:
        s = self._current_sprite_data()
        return s['frames'] if s else []

    def _current_frame_data(self) -> Optional[np.ndarray]:
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            return frames[self.current_frame]
        return None

    def _get_sprite_size(self) -> Tuple[int, int]:
        s = self._current_sprite_data()
        if s:
            return (s.get('cols', 1) * self.SPRITE_SIZE, s.get('rows', 1) * self.SPRITE_SIZE)
        return (self.SPRITE_SIZE, self.SPRITE_SIZE)

    def _calc_zoom(self, pw: int, ph: int) -> int:
        return max(1, self.CANVAS_TARGET // max(pw, ph))

    def _sync_canvas_to_frame(self):
        pw, ph = self._get_sprite_size()
        zoom = self._calc_zoom(pw, ph)
        self.canvas = DrawingCanvas(pw, ph, zoom=zoom)
        frame = self._current_frame_data()
        if frame is not None:
            self.canvas.load_data(frame)
        else:
            self.canvas.clear(self.TRANSPARENT)

    def _sync_frame_from_canvas(self):
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            frames[self.current_frame] = self.canvas.copy_data()

    def _resize_sprite_frames(self, new_cols: int, new_rows: int):
        s = self._current_sprite_data()
        if not s:
            return
        self._sync_frame_from_canvas()
        new_w = new_cols * self.SPRITE_SIZE
        new_h = new_rows * self.SPRITE_SIZE
        new_frames = []
        for old_frame in s['frames']:
            new_frame = np.full((new_h, new_w), self.TRANSPARENT, dtype=np.uint8)
            copy_h = min(old_frame.shape[0], new_h)
            copy_w = min(old_frame.shape[1], new_w)
            new_frame[:copy_h, :copy_w] = old_frame[:copy_h, :copy_w]
            new_frames.append(new_frame)
        s['frames'] = new_frames
        s['cols'] = new_cols
        s['rows'] = new_rows
        self._sync_canvas_to_frame()
        self.dirty = True

    # -- Anim range helpers ------------------------------------------------

    def _get_anim_range(self):
        """Return (first, last) clamped to valid frame range"""
        frames = self._current_frames()
        n = len(frames)
        if n == 0:
            return (0, 0)
        first = max(0, min(self.anim_first, n - 1))
        last = self.anim_last if self.anim_last >= 0 else n - 1
        last = max(first, min(last, n - 1))
        return (first, last)

    def _reset_anim_range(self):
        self.anim_first = 0
        self.anim_last = -1

    # -- Sprite operations -------------------------------------------------

    def add_sprite(self, name: str = "sprite"):
        existing = {s['name'] for s in self.sprites}
        base_name = name
        counter = 1
        while name in existing:
            name = f"{base_name}_{counter}"
            counter += 1
        empty_frame = np.full((self.SPRITE_SIZE, self.SPRITE_SIZE), self.TRANSPARENT, dtype=np.uint8)
        self.sprites.append({
            'name': name, 'frames': [empty_frame],
            'fps': 10, 'flags': 0, 'cols': 1, 'rows': 1,
        })
        self.current_sprite = len(self.sprites) - 1
        self.current_frame = 0
        self._reset_anim_range()
        self._sync_canvas_to_frame()
        self.dirty = True

    def delete_sprite(self):
        if len(self.sprites) <= 1:
            return
        self.sprites.pop(self.current_sprite)
        if self.current_sprite >= len(self.sprites):
            self.current_sprite = len(self.sprites) - 1
        self.current_frame = 0
        self._reset_anim_range()
        self._sync_canvas_to_frame()
        self.dirty = True

    def duplicate_sprite(self):
        s = self._current_sprite_data()
        if not s:
            return
        self.sprites.append({
            'name': s['name'] + '_copy',
            'frames': [f.copy() for f in s['frames']],
            'fps': s['fps'], 'flags': s['flags'],
            'cols': s.get('cols', 1), 'rows': s.get('rows', 1),
        })
        self.current_sprite = len(self.sprites) - 1
        self.current_frame = 0
        self._reset_anim_range()
        self._sync_canvas_to_frame()
        self.dirty = True

    def select_sprite(self, idx: int):
        if not (0 <= idx < len(self.sprites)):
            return
        self._commit_and_clear_psel()
        self._sync_frame_from_canvas()
        self.current_sprite = idx
        self.current_frame = 0
        self.frame_scroll = 0
        self._reset_anim_range()
        self._sync_canvas_to_frame()
        self.animation_frame = 0.0

    def rename_sprite(self, new_name: str):
        s = self._current_sprite_data()
        if s and new_name.strip():
            s['name'] = new_name.strip()
            self.dirty = True

    # -- Frame operations --------------------------------------------------

    def select_frame(self, idx: int):
        frames = self._current_frames()
        if not (0 <= idx < len(frames)):
            return
        self._commit_and_clear_psel()
        self._sync_frame_from_canvas()
        self.current_frame = idx
        self._sync_canvas_to_frame()

    def add_frame(self):
        frames = self._current_frames()
        if not frames:
            return
        pw, ph = self._get_sprite_size()
        empty = np.full((ph, pw), self.TRANSPARENT, dtype=np.uint8)
        self._sync_frame_from_canvas()
        frames.insert(self.current_frame + 1, empty)
        self.current_frame += 1
        self._sync_canvas_to_frame()
        self.dirty = True

    def delete_frame(self):
        frames = self._current_frames()
        if len(frames) <= 1:
            return
        self._sync_frame_from_canvas()
        frames.pop(self.current_frame)
        if self.current_frame >= len(frames):
            self.current_frame = len(frames) - 1
        self._sync_canvas_to_frame()
        self.dirty = True

    def clone_frame(self):
        frames = self._current_frames()
        if not frames:
            return
        self._sync_frame_from_canvas()
        clone = frames[self.current_frame].copy()
        frames.insert(self.current_frame + 1, clone)
        self.current_frame += 1
        self._sync_canvas_to_frame()
        self.dirty = True

    def mirror_h(self):
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            self.push_undo()
            self._sync_frame_from_canvas()
            frames[self.current_frame] = np.fliplr(frames[self.current_frame])
            self._sync_canvas_to_frame()
            self.dirty = True

    def mirror_v(self):
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            self.push_undo()
            self._sync_frame_from_canvas()
            frames[self.current_frame] = np.flipud(frames[self.current_frame])
            self._sync_canvas_to_frame()
            self.dirty = True

    def rotate_cw(self):
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            self.push_undo()
            self._sync_frame_from_canvas()
            frames[self.current_frame] = np.rot90(frames[self.current_frame], k=-1)
            self._sync_canvas_to_frame()
            self.dirty = True

    def move_frame(self, delta: int):
        frames = self._current_frames()
        new_idx = self.current_frame + delta
        if not (0 <= new_idx < len(frames)):
            return
        self._sync_frame_from_canvas()
        frames[self.current_frame], frames[new_idx] = frames[new_idx], frames[self.current_frame]
        self.current_frame = new_idx
        self._sync_canvas_to_frame()
        self.dirty = True

    def clear_frame(self):
        self.push_undo()
        self.canvas.clear(self.TRANSPARENT)
        self._sync_frame_from_canvas()
        self.dirty = True

    def shift_frame(self, dx: int, dy: int) -> None:
        if self._psel_rect is not None:
            self._sel_shift(dx, dy)
            return
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            self.push_undo()
            self._sync_frame_from_canvas()
            frames[self.current_frame] = np.roll(frames[self.current_frame], dy, axis=0)
            frames[self.current_frame] = np.roll(frames[self.current_frame], dx, axis=1)
            self._sync_canvas_to_frame()
            self.dirty = True

    def outline_frame(self) -> None:
        self.push_undo()
        cw = self.canvas.width
        ch = self.canvas.height
        data = self.canvas.pixel_data
        outline_pixels = []
        for y in range(ch):
            for x in range(cw):
                if data[y, x] == self.TRANSPARENT:
                    for nx, ny in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
                        if 0 <= nx < cw and 0 <= ny < ch and data[ny, nx] != self.TRANSPARENT:
                            outline_pixels.append((x, y))
                            break
        for x, y in outline_pixels:
            self.canvas.set_pixel(x, y, self.current_color)
        self._sync_frame_from_canvas()
        self.dirty = True

    # -- Pixel selection (2-layer floating) --------------------------------
    #
    # Floating selection model:
    #   _psel_snapshot = canvas WITHOUT the floating pixels (base layer)
    #   _psel_data     = the floating pixel data (numpy array, may be larger than canvas)
    #   _psel_rect     = (x, y, w, h) current position of the floating selection
    #   _psel_floating = True when there is a floating overlay
    #
    # When floating, the canvas shows snapshot + data stamped on top.
    # Moving just changes _psel_rect and re-composites.
    # Committing merges data into snapshot → becomes the new canvas.
    # Cancelling discards data and restores snapshot.

    def _stamp_floating(self):
        """Composite floating data onto canvas (from snapshot)"""
        if self._psel_snapshot is None or self._psel_data is None or self._psel_rect is None:
            return
        self.canvas.load_data(self._psel_snapshot)
        sx, sy, sw, sh = self._psel_rect
        dh, dw = self._psel_data.shape
        for dy in range(dh):
            for dx in range(dw):
                cx, cy = sx + dx, sy + dy
                if 0 <= cx < self.canvas.width and 0 <= cy < self.canvas.height:
                    c = int(self._psel_data[dy, dx])
                    if c != self.TRANSPARENT:
                        self.canvas.set_pixel(cx, cy, c)

    def _clear_psel_state(self):
        """Reset all selection state"""
        self._psel_active = False
        self._psel_start = (-1, -1)
        self._psel_end = (-1, -1)
        self._psel_rect = None
        self._psel_moving = False
        self._psel_move_offset = (0, 0)
        self._psel_snapshot = None
        self._psel_data = None

    def _cancel_psel(self):
        """Cancel selection: if floating, restore snapshot (discard floating data)"""
        if self._psel_snapshot is not None:
            self.canvas.load_data(self._psel_snapshot)
            self._sync_frame_from_canvas()
        self._clear_psel_state()

    def _commit_psel(self):
        """Commit floating selection: merge layers, keep selection rect"""
        if self._psel_snapshot is not None and self._psel_data is not None:
            self._stamp_floating()
            self._sync_frame_from_canvas()
            self.dirty = True
        # Keep _psel_rect but clear floating state
        saved_rect = self._psel_rect
        self._psel_snapshot = None
        self._psel_data = None
        self._psel_moving = False
        self._psel_rect = saved_rect

    def _commit_and_clear_psel(self):
        """Commit floating selection and clear selection rect"""
        self._commit_psel()
        self._psel_rect = None

    def _make_floating(self, data, x, y):
        """Create a floating selection from pixel data at position (x, y).
        Saves current canvas as snapshot, stamps data on top."""
        self.push_undo()
        self._psel_snapshot = self.canvas.copy_data()
        self._psel_data = data.copy()
        dh, dw = data.shape
        self._psel_rect = (x, y, dw, dh)
        self._stamp_floating()
        self._sync_frame_from_canvas()
        self.dirty = True

    def _lift_selection(self):
        """Lift pixels from current selection rect into a floating selection,
        clearing the original area to TRANSPARENT."""
        if self._psel_rect is None:
            return
        sx, sy, sw, sh = self._psel_rect
        # Clamp to canvas
        cx1 = max(0, sx)
        cy1 = max(0, sy)
        cx2 = min(self.canvas.width, sx + sw)
        cy2 = min(self.canvas.height, sy + sh)
        if cx2 <= cx1 or cy2 <= cy1:
            return
        self.push_undo()
        # Extract the pixel data
        data = np.full((sh, sw), self.TRANSPARENT, dtype=np.uint8)
        # Copy only the part that's within canvas bounds
        for dy in range(sh):
            for dx in range(sw):
                px, py = sx + dx, sy + dy
                if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                    data[dy, dx] = self.canvas.pixel_data[py, px]
        # Save snapshot with the area cleared
        self._psel_snapshot = self.canvas.copy_data()
        for dy in range(sh):
            for dx in range(sw):
                px, py = sx + dx, sy + dy
                if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                    self._psel_snapshot[py, px] = self.TRANSPARENT
        self._psel_data = data
        # Canvas already shows the composited result (unchanged visually)

    def _start_psel(self, px, py):
        """Handle right-click on canvas: start selection, move floating, or deselect"""
        is_floating = self._psel_data is not None

        if self._psel_rect is not None:
            sx, sy, sw, sh = self._psel_rect
            if sx <= px < sx + sw and sy <= py < sy + sh:
                # Click inside selection → start moving
                if not is_floating:
                    # Lift pixels into floating layer
                    self._lift_selection()
                self._psel_moving = True
                self._psel_move_offset = (px - sx, py - sy)
                return
            else:
                # Click outside → commit and clear selection
                self._commit_and_clear_psel()

        # Start new selection rectangle
        self._psel_active = True
        self._psel_start = (px, py)
        self._psel_end = (px, py)
        self._psel_rect = None
        self._psel_moving = False
        self._psel_snapshot = None
        self._psel_data = None

    def _update_psel_drag(self, px, py):
        """Update during right-drag"""
        if self._psel_moving and self._psel_rect is not None:
            ox, oy = self._psel_move_offset
            new_x = px - ox
            new_y = py - oy
            dh, dw = self._psel_data.shape
            self._psel_rect = (new_x, new_y, dw, dh)
            self._stamp_floating()
            self._sync_frame_from_canvas()
            self.dirty = True
        elif self._psel_active:
            self._psel_end = (px, py)

    def _finish_psel_drag(self):
        """Finish right-drag: finalize selection rect or stop moving"""
        if self._psel_moving:
            # Stop moving but keep floating
            self._psel_moving = False
            return
        if self._psel_active:
            self._psel_active = False
            x1 = min(self._psel_start[0], self._psel_end[0])
            y1 = min(self._psel_start[1], self._psel_end[1])
            x2 = max(self._psel_start[0], self._psel_end[0])
            y2 = max(self._psel_start[1], self._psel_end[1])
            # Clamp to canvas
            x1 = max(0, x1)
            y1 = max(0, y1)
            x2 = min(self.canvas.width - 1, x2)
            y2 = min(self.canvas.height - 1, y2)
            w = x2 - x1 + 1
            h = y2 - y1 + 1
            if w > 1 or h > 1:
                self._psel_rect = (x1, y1, w, h)

    def sel_copy(self):
        """Copy selection to clipboard"""
        if self._psel_rect is None:
            return
        if self._psel_data is not None:
            # Floating: copy the floating data
            self._psel_clipboard = self._psel_data.copy()
        else:
            # Not floating: copy from canvas
            sx, sy, sw, sh = self._psel_rect
            data = np.full((sh, sw), self.TRANSPARENT, dtype=np.uint8)
            for dy in range(sh):
                for dx in range(sw):
                    px, py = sx + dx, sy + dy
                    if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                        data[dy, dx] = self.canvas.pixel_data[py, px]
            self._psel_clipboard = data

    def sel_paste(self):
        """Paste clipboard as a new floating selection"""
        if self._psel_clipboard is None:
            return
        # Commit any existing floating selection first
        if self._psel_data is not None:
            self._commit_psel()
        ox = self._psel_rect[0] if self._psel_rect else 0
        oy = self._psel_rect[1] if self._psel_rect else 0
        self._psel_rect = None  # clear before make_floating
        self._make_floating(self._psel_clipboard, ox, oy)

    def sel_delete(self):
        """Delete pixels in selection"""
        if self._psel_rect is None:
            return
        if self._psel_data is not None:
            # Floating: just discard the floating data, keep snapshot
            self.canvas.load_data(self._psel_snapshot)
            self._sync_frame_from_canvas()
            self._clear_psel_state()
            self.dirty = True
        else:
            self.push_undo()
            sx, sy, sw, sh = self._psel_rect
            for dy in range(sh):
                for dx in range(sw):
                    px, py = sx + dx, sy + dy
                    if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                        self.canvas.set_pixel(px, py, self.TRANSPARENT)
            self._sync_frame_from_canvas()
            self.dirty = True

    def _sel_shift(self, dx, dy):
        """Shift pixels within selection with wrapping"""
        if self._psel_rect is None:
            return
        if self._psel_data is not None:
            # Floating: roll the floating data
            self.push_undo()
            self._psel_data = np.roll(self._psel_data, dy, axis=0)
            self._psel_data = np.roll(self._psel_data, dx, axis=1)
            self._stamp_floating()
            self._sync_frame_from_canvas()
            self.dirty = True
        else:
            # Not floating: roll region in-place
            self.push_undo()
            sx, sy, sw, sh = self._psel_rect
            # Clamp
            cx1 = max(0, sx)
            cy1 = max(0, sy)
            cx2 = min(self.canvas.width, sx + sw)
            cy2 = min(self.canvas.height, sy + sh)
            if cx2 <= cx1 or cy2 <= cy1:
                return
            region = self.canvas.pixel_data[cy1:cy2, cx1:cx2].copy()
            region = np.roll(region, dy, axis=0)
            region = np.roll(region, dx, axis=1)
            self.canvas.pixel_data[cy1:cy2, cx1:cx2] = region
            self._sync_frame_from_canvas()
            self.dirty = True

    def _is_in_selection(self, px, py):
        """Check if pixel is inside active selection (for constraining tools)"""
        if self._psel_rect is None:
            return True  # No selection = everything accessible
        sx, sy, sw, sh = self._psel_rect
        return sx <= px < sx + sw and sy <= py < sy + sh

    # -- Drawing helpers ---------------------------------------------------

    def _stamp_brush(self, px, py, color):
        cw = self.canvas.width
        ch = self.canvas.height
        positions = [(px, py)]
        if self.sym_v:
            positions = positions + [(cw - 1 - x, y) for x, y in positions]
        if self.sym_h:
            positions = positions + [(x, ch - 1 - y) for x, y in positions]
        for bx, by in positions:
            if self.tool_size <= 1:
                if self._is_in_selection(bx, by):
                    self.canvas.set_pixel(bx, by, color)
            else:
                r = self.tool_size // 2
                for dy in range(-r, -r + self.tool_size):
                    for dx in range(-r, -r + self.tool_size):
                        if self._is_in_selection(bx + dx, by + dy):
                            self.canvas.set_pixel(bx + dx, by + dy, color)

    def _draw_thick_line(self, x1, y1, x2, y2, color, thickness):
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        err = dx - dy
        x, y = x1, y1
        r = thickness // 2
        while True:
            if thickness <= 1:
                self.canvas.set_pixel(x, y, color)
            else:
                self.canvas.fill_rect(x - r, y - r, thickness, thickness, color)
            if x == x2 and y == y2:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy

    def _draw_shape(self, x1, y1, x2, y2):
        cw = self.canvas.width
        ch = self.canvas.height
        pairs = [(x1, y1, x2, y2)]
        if self.sym_v:
            pairs = pairs + [(cw - 1 - ax, ay, cw - 1 - bx, by) for ax, ay, bx, by in pairs]
        if self.sym_h:
            pairs = pairs + [(ax, ch - 1 - ay, bx, ch - 1 - by) for ax, ay, bx, by in pairs]
        color = self.current_color
        t = self.tool_size
        for ax, ay, bx, by in pairs:
            if self.current_tool == self.TOOL_LINE:
                self._draw_thick_line(ax, ay, bx, by, color, t)
            elif self.current_tool == self.TOOL_RECT:
                sx, sy = min(ax, bx), min(ay, by)
                ex, ey = max(ax, bx), max(ay, by)
                self._draw_thick_line(sx, sy, ex, sy, color, t)
                self._draw_thick_line(sx, ey, ex, ey, color, t)
                self._draw_thick_line(sx, sy, sx, ey, color, t)
                self._draw_thick_line(ex, sy, ex, ey, color, t)
            elif self.current_tool == self.TOOL_BOX:
                sx, sy = min(ax, bx), min(ay, by)
                w = abs(bx - ax) + 1
                h = abs(by - ay) + 1
                self.canvas.fill_rect(sx, sy, w, h, color)

    def _build_gradient_lut(self, idx_a, idx_b, palette_colors, steps=256):
        """Pre-compute a LUT mapping t index (0..steps-1) to palette index."""
        ra, ga, ba = palette_colors[idx_a]
        rb, gb, bb = palette_colors[idx_b]
        n = min(len(palette_colors), 256)
        # Build palette arrays for fast distance calc
        pr = np.array([palette_colors[i][0] for i in range(n)], dtype=np.float32)
        pg = np.array([palette_colors[i][1] for i in range(n)], dtype=np.float32)
        pb = np.array([palette_colors[i][2] for i in range(n)], dtype=np.float32)
        lut = np.zeros(steps, dtype=np.uint8)
        for s in range(steps):
            t = s / max(1, steps - 1)
            tr = ra + (rb - ra) * t
            tg = ga + (gb - ga) * t
            tb = ba + (bb - ba) * t
            d = (pr - tr) ** 2 + (pg - tg) ** 2 + (pb - tb) ** 2
            lut[s] = int(np.argmin(d))
        return lut

    def _draw_gradient_preview(self, x1, y1, x2, y2):
        palette_colors = self._grad_palette
        if palette_colors is None:
            return
        cw = self.canvas.width
        ch = self.canvas.height
        lut = self._build_gradient_lut(self.current_color, self.alt_color, palette_colors)
        has_sel = self._psel_rect is not None
        if has_sel:
            sx, sy, sw, sh = self._psel_rect
        if self.current_tool == self.TOOL_GRAD_LIN:
            dx = x2 - x1
            dy = y2 - y1
            length_sq = dx * dx + dy * dy
            if length_sq == 0:
                length_sq = 1
            for py in range(ch):
                for px in range(cw):
                    if has_sel and not (sx <= px < sx + sw and sy <= py < sy + sh):
                        continue
                    t = ((px - x1) * dx + (py - y1) * dy) / length_sq
                    ti = max(0, min(255, int(t * 255)))
                    self.canvas.set_pixel(px, py, int(lut[ti]))
        elif self.current_tool == self.TOOL_GRAD_RAD:
            radius = max(1, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5))
            for py in range(ch):
                for px in range(cw):
                    if has_sel and not (sx <= px < sx + sw and sy <= py < sy + sh):
                        continue
                    dist = ((px - x1) ** 2 + (py - y1) ** 2) ** 0.5
                    ti = max(0, min(255, int(dist / radius * 255)))
                    self.canvas.set_pixel(px, py, int(lut[ti]))

    def _build_shade_luts(self, palette_colors):
        import colorsys
        n = min(len(palette_colors), 256)
        hsv = []
        for i in range(n):
            r, g, b = palette_colors[i]
            h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            hsv.append((h, s, v, r, g, b))
        while len(hsv) < 256:
            hsv.append((0.0, 0.0, 0.0, 0, 0, 0))
        step = 0.08
        light = list(range(256))
        dark = list(range(256))
        for i in range(n):
            h_i, s_i, v_i, r_i, g_i, b_i = hsv[i]
            v_light = min(1.0, v_i + step)
            v_dark = max(0.0, v_i - step)
            s_light = max(0.0, s_i - step * 0.5)
            tr_l, tg_l, tb_l = [x * 255.0 for x in colorsys.hsv_to_rgb(h_i, s_light, v_light)]
            tr_d, tg_d, tb_d = [x * 255.0 for x in colorsys.hsv_to_rgb(h_i, s_i, v_dark)]
            best_l_dist = 1e9
            best_d_dist = 1e9
            best_l = i
            best_d = i
            # Perceptual luminance of source
            lum_i = 0.299 * r_i + 0.587 * g_i + 0.114 * b_i
            lum_tl = 0.299 * tr_l + 0.587 * tg_l + 0.114 * tb_l
            for j in range(n):
                if j == i:
                    continue
                h_j, s_j, v_j, r_j, g_j, b_j = hsv[j]
                lum_j = 0.299 * r_j + 0.587 * g_j + 0.114 * b_j
                # Lighten: candidate must be perceptually brighter
                if lum_j > lum_i + 1:
                    d = (r_j - tr_l) ** 2 + (g_j - tg_l) ** 2 + (b_j - tb_l) ** 2
                    if d < best_l_dist:
                        best_l_dist = d
                        best_l = j
                # Darken: candidate must be perceptually darker
                if lum_j < lum_i - 1:
                    d = (r_j - tr_d) ** 2 + (g_j - tg_d) ** 2 + (b_j - tb_d) ** 2
                    if d < best_d_dist:
                        best_d_dist = d
                        best_d = j
            light[i] = best_l
            dark[i] = best_d
        self._shade_lut_light = light
        self._shade_lut_dark = dark
        self._shade_palette_id = id(palette_colors)

    def _ensure_shade_luts(self, palette_colors):
        if self._shade_palette_id != id(palette_colors):
            self._build_shade_luts(palette_colors)

    def _shade_brush(self, px, py, lut):
        cw = self.canvas.width
        ch = self.canvas.height
        positions = [(px, py)]
        if self.sym_v:
            positions = positions + [(cw - 1 - x, y) for x, y in positions]
        if self.sym_h:
            positions = positions + [(x, ch - 1 - y) for x, y in positions]
        for bx, by in positions:
            if self.tool_size <= 1:
                if not self._is_in_selection(bx, by):
                    continue
                c = self.canvas.get_pixel(bx, by)
                if c >= 0:
                    self.canvas.set_pixel(bx, by, lut[c])
            else:
                r = self.tool_size // 2
                for dy in range(-r, -r + self.tool_size):
                    for dx in range(-r, -r + self.tool_size):
                        if not self._is_in_selection(bx + dx, by + dy):
                            continue
                        c = self.canvas.get_pixel(bx + dx, by + dy)
                        if c >= 0:
                            self.canvas.set_pixel(bx + dx, by + dy, lut[c])

    def _dither_brush(self, px, py, color_a, color_b):
        cw = self.canvas.width
        ch = self.canvas.height
        positions = [(px, py)]
        if self.sym_v:
            positions = positions + [(cw - 1 - x, y) for x, y in positions]
        if self.sym_h:
            positions = positions + [(x, ch - 1 - y) for x, y in positions]
        for bx, by in positions:
            r = self.tool_size // 2
            for dy in range(-r, -r + self.tool_size):
                for dx in range(-r, -r + self.tool_size):
                    ax, ay = bx + dx, by + dy
                    if 0 <= ax < cw and 0 <= ay < ch and self._is_in_selection(ax, ay):
                        c = color_a if (ax + ay) % 2 == 0 else color_b
                        self.canvas.set_pixel(ax, ay, c)

    # -- Load / Save -------------------------------------------------------

    def load_sprites(self, assets_path: Path):
        self.sprites.clear()
        spr_files = sorted(assets_path.glob('*.spr'))
        for spr_file in spr_files:
            data = SpriteFormat.load(str(spr_file))
            if data:
                w = data.get('width', self.SPRITE_SIZE)
                h = data.get('height', self.SPRITE_SIZE)
                self.sprites.append({
                    'name': spr_file.stem,
                    'frames': data['frames'],
                    'fps': data['fps'],
                    'flags': data['flags'],
                    'cols': max(1, w // self.SPRITE_SIZE),
                    'rows': max(1, h // self.SPRITE_SIZE),
                })
        if self.sprites:
            self.current_sprite = 0
            self.current_frame = 0
            self._reset_anim_range()
            self._sync_canvas_to_frame()

    def migrate_old_frames(self, assets_path: Path):
        from core import RawSpriteFormat
        spr_files = list(assets_path.glob('*.spr'))
        if spr_files:
            return False
        frames = []
        for i in range(4):
            raw_file = assets_path / f'spr{i+1}.raw'
            if raw_file.exists():
                data = RawSpriteFormat.load(str(raw_file))
                if data is not None:
                    frames.append(data)
        if not frames:
            return False
        self.sprites.append({
            'name': 'player', 'frames': frames,
            'fps': 10, 'flags': 0, 'cols': 1, 'rows': 1,
        })
        self.current_sprite = 0
        self.current_frame = 0
        self._reset_anim_range()
        self._sync_canvas_to_frame()
        out_path = str(assets_path / 'player.spr')
        SpriteFormat.save(out_path, frames, fps=10)
        return True

    def save_all(self, assets_path: Path) -> bool:
        self._sync_frame_from_canvas()
        ok = True
        for sprite in self.sprites:
            filepath = str(assets_path / f"{sprite['name']}.spr")
            if not SpriteFormat.save(filepath, sprite['frames'], sprite['fps'], sprite['flags']):
                ok = False
        if ok:
            self.dirty = False
        return ok

    def save_current(self, assets_path: Path) -> bool:
        self._sync_frame_from_canvas()
        s = self._current_sprite_data()
        if not s:
            return False
        filepath = str(assets_path / f"{s['name']}.spr")
        result = SpriteFormat.save(filepath, s['frames'], s['fps'], s['flags'])
        if result:
            self.dirty = False
        return result

    # -- Animation ---------------------------------------------------------

    def update_animation(self, dt: float):
        if not self.animation_playing:
            return
        s = self._current_sprite_data()
        if not s or len(s['frames']) < 2:
            return
        first, last = self._get_anim_range()
        count = last - first + 1
        if count < 2:
            return
        fps = max(1, s['fps'])
        self.animation_timer += dt
        frame_dur = 1.0 / fps
        if self.animation_timer >= frame_dur:
            self.animation_timer -= frame_dur
            self.animation_frame += 1.0

    # -- Rendering ---------------------------------------------------------

    def render(self, surface: pygame.Surface, palette_colors: list) -> None:
        self._ensure_shade_luts(palette_colors)
        self._grad_palette = palette_colors
        self._render_sprite_list(surface)
        self._render_frame_strip(surface, palette_colors)
        self._render_canvas(surface, palette_colors)
        self._render_mini_palette(surface, palette_colors)
        self._render_tools_panel(surface)
        self._render_animation_preview(surface, palette_colors)

    def _render_sprite_list(self, surface: pygame.Surface):
        panel_h = self.SPRITE_LIST_VISIBLE * self.SPRITE_LIST_ROW_H + 60
        panel_rect = pygame.Rect(self.SPRITE_LIST_X - 5, self.SPRITE_LIST_Y - 25,
                                 self.SPRITE_LIST_W + 10, panel_h)
        pygame.draw.rect(surface, self.COLOR_PANEL_BG, panel_rect)
        pygame.draw.rect(surface, (80, 80, 80), panel_rect, 1)

        title = self.font_small.render("Sprites", True, self.COLOR_TEXT)
        surface.blit(title, (self.SPRITE_LIST_X, self.SPRITE_LIST_Y - 20))

        self._sprite_list_rects = []
        for i in range(self.SPRITE_LIST_VISIBLE):
            idx = self.sprite_scroll + i
            if idx >= len(self.sprites):
                break
            y = self.SPRITE_LIST_Y + i * self.SPRITE_LIST_ROW_H
            rect = pygame.Rect(self.SPRITE_LIST_X, y, self.SPRITE_LIST_W, self.SPRITE_LIST_ROW_H - 2)
            self._sprite_list_rects.append((rect, idx))
            bg = (60, 80, 120) if idx == self.current_sprite else ((45, 45, 50) if i % 2 == 0 else (40, 40, 45))
            pygame.draw.rect(surface, bg, rect)
            if idx == self.current_sprite:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, rect.inflate(2, 2), 1)
            if idx == self.renaming_sprite:
                display = self.rename_text[:self.rename_cursor] + "|" + self.rename_text[self.rename_cursor:]
                text = self.font_label.render(display, True, (255, 255, 100))
            else:
                s = self.sprites[idx]
                bc = s.get('cols', 1)
                br = s.get('rows', 1)
                blk = f" {bc}x{br}" if bc > 1 or br > 1 else ""
                label = f"{s['name']} ({len(s['frames'])}f{blk})"
                text = self.font_label.render(label, True, (220, 220, 220))
            surface.blit(text, (rect.x + 5, rect.y + 5))

        # Buttons: [+] [x] [Dup]
        btn_y = self.SPRITE_LIST_Y + self.SPRITE_LIST_VISIBLE * self.SPRITE_LIST_ROW_H + 5
        btn_w = 45
        self.btn_spr_add = pygame.Rect(self.SPRITE_LIST_X, btn_y, btn_w, 22)
        self.btn_spr_del = pygame.Rect(self.SPRITE_LIST_X + btn_w + 5, btn_y, btn_w, 22)
        self.btn_spr_dup = pygame.Rect(self.SPRITE_LIST_X + (btn_w + 5) * 2, btn_y, btn_w, 22)
        for btn, label, color in [
            (self.btn_spr_add, "+", (60, 120, 60)),
            (self.btn_spr_del, "x", (120, 60, 60)),
            (self.btn_spr_dup, "Dup", (60, 80, 120)),
        ]:
            pygame.draw.rect(surface, color, btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        # Block size + Import below
        bsy = btn_y + 30
        s = self._current_sprite_data()
        cur_cols = s.get('cols', 1) if s else 1
        cur_rows = s.get('rows', 1) if s else 1
        mx = self.SPRITE_LIST_X
        btn_sz = 20

        label = self.font_label.render("Blocchi:", True, self.COLOR_TEXT)
        surface.blit(label, (mx, bsy))

        cl = self.font_label.render("C:", True, self.COLOR_TEXT)
        surface.blit(cl, (mx, bsy + 18))
        self.btn_bc_minus = pygame.Rect(mx + 18, bsy + 16, btn_sz, btn_sz)
        self.btn_bc_plus = pygame.Rect(mx + 58, bsy + 16, btn_sz, btn_sz)
        for btn, lbl in [(self.btn_bc_minus, "-"), (self.btn_bc_plus, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        cv = self.font_btn.render(str(cur_cols), True, (255, 255, 255))
        surface.blit(cv, cv.get_rect(center=(mx + 46, bsy + 26)))

        rl = self.font_label.render("R:", True, self.COLOR_TEXT)
        surface.blit(rl, (mx + 90, bsy + 18))
        self.btn_br_minus = pygame.Rect(mx + 108, bsy + 16, btn_sz, btn_sz)
        self.btn_br_plus = pygame.Rect(mx + 148, bsy + 16, btn_sz, btn_sz)
        for btn, lbl in [(self.btn_br_minus, "-"), (self.btn_br_plus, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        rv = self.font_btn.render(str(cur_rows), True, (255, 255, 255))
        surface.blit(rv, rv.get_rect(center=(mx + 136, bsy + 26)))

        self.btn_import_img = pygame.Rect(mx, bsy + 44, 120, 24)
        pygame.draw.rect(surface, (80, 100, 60), self.btn_import_img)
        pygame.draw.rect(surface, (120, 120, 120), self.btn_import_img, 1)
        t = self.font_btn.render("Importa IMG", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_import_img.center))

    def _render_frame_strip(self, surface: pygame.Surface, palette_colors: list):
        """Render vertical frame strip to the left of the canvas"""
        frames = self._current_frames()
        fx = self.FRAME_STRIP_X

        # Title
        title = self.font_label.render(f"Frames ({len(frames)})", True, self.COLOR_TEXT)
        surface.blit(title, (fx, self.FRAME_STRIP_Y - 18))

        # Thumbnails (vertical)
        self._frame_rects = []
        for i in range(self.FRAME_MAX_VISIBLE):
            idx = self.frame_scroll + i
            if idx >= len(frames):
                break

            y = self.FRAME_STRIP_Y + i * (self.FRAME_SIZE + self.FRAME_SPACING)

            # Render thumbnail
            fh, fw = frames[idx].shape
            fc = DrawingCanvas(fw, fh, zoom=1)
            fc.load_data(frames[idx])
            fs = fc.render(palette_colors)

            max_dim = max(fw, fh)
            izoom = max(1, self.FRAME_SIZE // max_dim)
            thumb_w = fw * izoom
            thumb_h = fh * izoom
            scaled = pygame.transform.scale(fs, (thumb_w, thumb_h))

            # Center in box
            ox = fx + (self.FRAME_SIZE - thumb_w) // 2
            oy = y + (self.FRAME_SIZE - thumb_h) // 2
            pygame.draw.rect(surface, (25, 25, 30), (fx, y, self.FRAME_SIZE, self.FRAME_SIZE))
            surface.blit(scaled, (ox, oy))

            rect = pygame.Rect(fx, y, self.FRAME_SIZE, self.FRAME_SIZE)
            self._frame_rects.append((rect, idx))

            if idx == self.current_frame:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, rect.inflate(2, 2), 2)

            # Frame number overlay
            num = self.font_label.render(str(idx + 1), True, (255, 255, 255))
            num_bg = pygame.Surface((num.get_width() + 4, num.get_height() + 2), pygame.SRCALPHA)
            num_bg.fill((0, 0, 0, 160))
            surface.blit(num_bg, (fx + 1, y + 1))
            surface.blit(num, (fx + 3, y + 2))

        # Scroll hint
        if len(frames) > self.FRAME_MAX_VISIBLE:
            hy = self.FRAME_STRIP_Y + self.FRAME_MAX_VISIBLE * (self.FRAME_SIZE + self.FRAME_SPACING) + 2
            hint = self.font_label.render(
                f"{self.frame_scroll + 1}-{min(self.frame_scroll + self.FRAME_MAX_VISIBLE, len(frames))}/{len(frames)}",
                True, (100, 100, 100))
            surface.blit(hint, (fx, hy))

        # Frame action buttons (2-column grid below thumbnails)
        btn_base_y = self.FRAME_STRIP_Y + self.FRAME_MAX_VISIBLE * (self.FRAME_SIZE + self.FRAME_SPACING) + 18
        btn_w = 30
        btn_h = 20
        gap = 2

        buttons = [
            ("+",   (60, 120, 60)),     ("x",   (120, 60, 60)),
            ("Dup", (60, 80, 120)),     ("Rot", (80, 80, 120)),
            ("<>",  (100, 100, 60)),    ("UD",  (100, 60, 100)),
            ("<",   (80, 80, 80)),      (">",   (80, 80, 80)),
            ("Out", (80, 100, 100)),    ("Clr", (120, 60, 60)),
        ]

        self._frame_btn_rects = []
        for i, (label, color) in enumerate(buttons):
            col = i % 2
            row = i // 2
            bx = fx + col * (btn_w + gap)
            by = btn_base_y + row * (btn_h + gap)
            rect = pygame.Rect(bx, by, btn_w, btn_h)
            self._frame_btn_rects.append(rect)
            pygame.draw.rect(surface, color, rect)
            pygame.draw.rect(surface, (120, 120, 120), rect, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))

    def _render_canvas(self, surface: pygame.Surface, palette_colors: list):
        s = self._current_sprite_data()
        name = s['name'] if s else '---'
        fc = len(s['frames']) if s else 0
        cols = s.get('cols', 1) if s else 1
        rows = s.get('rows', 1) if s else 1

        if cols > 1 or rows > 1:
            title_str = f"{name} - Frame {self.current_frame + 1}/{fc} [{cols}x{rows} blocchi]"
        else:
            title_str = f"{name} - Frame {self.current_frame + 1}/{fc}"
        title = self.font_small.render(title_str, True, self.COLOR_TEXT)
        surface.blit(title, (self.CANVAS_X, self.CANVAS_Y - 25))

        zoom = self.canvas.zoom
        canvas_surface = self.canvas.render(palette_colors)
        if canvas_surface:
            canvas_rect = canvas_surface.get_rect(topleft=(self.CANVAS_X, self.CANVAS_Y))
            surface.blit(canvas_surface, canvas_rect)
            grid_canvas = self.canvas.render_grid(canvas_surface, zoom, (100, 100, 100), 100)
            surface.blit(grid_canvas, canvas_rect)

            if cols > 1 or rows > 1:
                sep_surface = pygame.Surface(canvas_surface.get_size(), pygame.SRCALPHA)
                block_px = self.SPRITE_SIZE * zoom
                for c in range(1, cols):
                    x = c * block_px
                    pygame.draw.line(sep_surface, (255, 255, 0, 200), (x, 0), (x, canvas_surface.get_height()), 2)
                for r in range(1, rows):
                    y = r * block_px
                    pygame.draw.line(sep_surface, (255, 255, 0, 200), (0, y), (canvas_surface.get_width(), y), 2)
                surface.blit(sep_surface, canvas_rect)

            if self.sym_v:
                cx = self.CANVAS_X + (self.canvas.width * zoom) // 2
                pygame.draw.line(surface, (255, 80, 80),
                                 (cx, self.CANVAS_Y), (cx, self.CANVAS_Y + self.canvas.height * zoom), 1)
            if self.sym_h:
                cy = self.CANVAS_Y + (self.canvas.height * zoom) // 2
                pygame.draw.line(surface, (80, 80, 255),
                                 (self.CANVAS_X, cy), (self.CANVAS_X + self.canvas.width * zoom, cy), 1)

            # Brush cursor
            if self.current_tool in (self.TOOL_PENCIL, self.TOOL_ERASER,
                                     self.TOOL_LIGHTEN, self.TOOL_DARKEN,
                                     self.TOOL_LINE, self.TOOL_RECT, self.TOOL_BOX,
                                     self.TOOL_DITHER):
                mx_cur, my_cur = pygame.mouse.get_pos()
                px, py = self.canvas.screen_to_pixel(mx_cur, my_cur, self.CANVAS_X, self.CANVAS_Y)
                if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                    r = self.tool_size // 2
                    bx = self.CANVAS_X + (px - r) * zoom
                    by = self.CANVAS_Y + (py - r) * zoom
                    bw = max(zoom, self.tool_size * zoom)
                    bh = max(zoom, self.tool_size * zoom)
                    pygame.draw.rect(surface, (255, 255, 255), pygame.Rect(bx, by, bw, bh), 1)

            # Pixel selection rect overlay
            psel_rect = None
            if self._psel_active and self._psel_start[0] >= 0:
                x1 = min(self._psel_start[0], self._psel_end[0])
                y1 = min(self._psel_start[1], self._psel_end[1])
                x2 = max(self._psel_start[0], self._psel_end[0])
                y2 = max(self._psel_start[1], self._psel_end[1])
                psel_rect = (x1, y1, x2 - x1 + 1, y2 - y1 + 1)
            elif self._psel_rect is not None:
                psel_rect = self._psel_rect
            if psel_rect is not None:
                sx, sy, sw, sh = psel_rect
                rx = self.CANVAS_X + sx * zoom
                ry = self.CANVAS_Y + sy * zoom
                rw = sw * zoom
                rh = sh * zoom
                phase = (pygame.time.get_ticks() // 300) % 2
                border_color = (255, 255, 0) if phase == 0 else (200, 100, 0)
                pygame.draw.rect(surface, border_color, pygame.Rect(rx, ry, rw, rh), 2)

        # Selection buttons below canvas
        canvas_bottom = self.CANVAS_Y + self.canvas.height * self.canvas.zoom + 8
        sel_btn_w = 62
        sel_btn_h = 22
        sel_gap = 4
        sel_x0 = self.CANVAS_X
        sel_buttons = [
            ("Copia", (60, 80, 120)),
            ("Incolla", (80, 120, 60)),
            ("Cancella", (120, 60, 60)),
        ]
        self._sel_btn_rects = []
        for i, (label, color) in enumerate(sel_buttons):
            rect = pygame.Rect(sel_x0 + i * (sel_btn_w + sel_gap), canvas_bottom, sel_btn_w, sel_btn_h)
            self._sel_btn_rects.append(rect)
            bg = color if (i != 0 or self._psel_rect is not None) else (50, 50, 50)
            if i == 1 and self._psel_clipboard is None:
                bg = (50, 50, 50)
            if i == 2 and self._psel_rect is None:
                bg = (50, 50, 50)
            pygame.draw.rect(surface, bg, rect)
            pygame.draw.rect(surface, (120, 120, 120), rect, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))

        # Selection info
        if self._psel_rect is not None:
            sx, sy, sw, sh = self._psel_rect
            info = self.font_label.render(f"Sel: {sw}x{sh} @ ({sx},{sy})", True, (200, 200, 100))
            surface.blit(info, (sel_x0 + 3 * (sel_btn_w + sel_gap) + 8, canvas_bottom + 4))

    def _render_mini_palette(self, surface: pygame.Surface, palette_colors: list):
        pal_x = self.MINI_PAL_X
        title = self.font_label.render(f"Color: {self.current_color}  Alt: {self.alt_color}", True, self.COLOR_TEXT)
        surface.blit(title, (pal_x, self.MINI_PAL_Y - 15))

        grid_w = self.MINI_PAL_COLS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        grid_h = self.MINI_PAL_ROWS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        bg_rect = pygame.Rect(pal_x - 3, self.MINI_PAL_Y - 3, grid_w + 6, grid_h + 6)
        pygame.draw.rect(surface, (20, 20, 20), bg_rect)
        pygame.draw.rect(surface, (80, 80, 80), bg_rect, 1)

        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = pal_x + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            if i < len(palette_colors):
                pygame.draw.rect(surface, palette_colors[i], (x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH))
            if i == self.alt_color:
                pygame.draw.rect(surface, (255, 150, 0),
                                 pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH).inflate(2, 2), 1)
            if i == self.current_color:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color,
                                 pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH).inflate(2, 2), 1)

    def _render_tools_panel(self, surface: pygame.Surface):
        pal_x = self.MINI_PAL_X
        grid_h = self.MINI_PAL_ROWS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        base_y = self.MINI_PAL_Y + grid_h + 10

        # Color swatches
        if self.current_color < len(self.palette.colors):
            color = self.palette.get_pygame_color(self.current_color)
            if color:
                pygame.draw.rect(surface, color, (pal_x, base_y, 24, 24))
                pygame.draw.rect(surface, (200, 200, 200), (pal_x, base_y, 24, 24), 1)
        if self.alt_color < len(self.palette.colors):
            acolor = self.palette.get_pygame_color(self.alt_color)
            if acolor:
                pygame.draw.rect(surface, acolor, (pal_x + 28, base_y, 24, 24))
                pygame.draw.rect(surface, (255, 150, 0), (pal_x + 28, base_y, 24, 24), 1)
        clbl = self.font_label.render("LR click palette", True, (120, 120, 120))
        surface.blit(clbl, (pal_x + 58, base_y + 5))

        # Tools grid
        tools_y = base_y + 32
        label = self.font_label.render("Tools:", True, self.COLOR_TEXT)
        surface.blit(label, (pal_x, tools_y))

        btn_w = 62
        btn_h = 22
        gap_x = 4
        gap_y = 3
        start_y = tools_y + 16

        tool_layout = [
            (0, 0, 'Pencil', self.TOOL_PENCIL),  (0, 1, 'Fill', self.TOOL_FILL),
            (1, 0, 'Eraser', self.TOOL_ERASER),   (1, 1, 'Eyedrop', self.TOOL_EYEDROPPER),
            (2, 0, 'Line', self.TOOL_LINE),        (2, 1, 'Rect', self.TOOL_RECT),
            (3, 0, 'Box', self.TOOL_BOX),          (3, 1, 'Light', self.TOOL_LIGHTEN),
            (4, 0, 'Dark', self.TOOL_DARKEN),      (4, 1, 'GradL', self.TOOL_GRAD_LIN),
            (5, 0, 'GradR', self.TOOL_GRAD_RAD),   (5, 1, 'Dither', self.TOOL_DITHER),
        ]

        self.tool_btn_rects = []
        for row, col, name, tool_id in tool_layout:
            x = pal_x + col * (btn_w + gap_x)
            y = start_y + row * (btn_h + gap_y)
            rect = pygame.Rect(x, y, btn_w, btn_h)
            self.tool_btn_rects.append((rect, tool_id))
            if tool_id == self.current_tool:
                pygame.draw.rect(surface, (100, 150, 255), rect)
                pygame.draw.rect(surface, (200, 200, 200), rect, 2)
            else:
                pygame.draw.rect(surface, (60, 60, 60), rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)
            t = self.font_label.render(name, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))

        # Size selector
        size_y = start_y + 6 * (btn_h + gap_y) + 6
        self.font_label.render("Dim:", True, self.COLOR_TEXT)
        surface.blit(self.font_label.render("Dim:", True, self.COLOR_TEXT), (pal_x, size_y + 3))
        self.btn_size_minus = pygame.Rect(pal_x + 35, size_y, 22, 20)
        self.btn_size_plus = pygame.Rect(pal_x + 87, size_y, 22, 20)
        for btn, text in [(self.btn_size_minus, "-"), (self.btn_size_plus, "+")]:
            pygame.draw.rect(surface, (70, 70, 70), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(text, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        size_text = self.font_small.render(str(self.tool_size), True, (255, 255, 255))
        surface.blit(size_text, size_text.get_rect(center=(pal_x + 70, size_y + 10)))

        # Shift buttons
        shift_y = size_y + 26
        surface.blit(self.font_label.render("Shift:", True, self.COLOR_TEXT), (pal_x, shift_y + 3))
        sbw = 30
        sx0 = pal_x + 44
        self.btn_shift_left = pygame.Rect(sx0, shift_y, sbw, btn_h)
        self.btn_shift_up = pygame.Rect(sx0 + sbw + 2, shift_y, sbw, btn_h)
        self.btn_shift_down = pygame.Rect(sx0 + (sbw + 2) * 2, shift_y, sbw, btn_h)
        self.btn_shift_right = pygame.Rect(sx0 + (sbw + 2) * 3, shift_y, sbw, btn_h)
        for btn, lbl in [
            (self.btn_shift_left, "<"), (self.btn_shift_up, "^"),
            (self.btn_shift_down, "v"), (self.btn_shift_right, ">"),
        ]:
            pygame.draw.rect(surface, (70, 70, 90), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (220, 220, 220))
            surface.blit(t, t.get_rect(center=btn.center))

        # Symmetry
        sym_y = shift_y + btn_h + gap_y
        surface.blit(self.font_label.render("Sim:", True, self.COLOR_TEXT), (pal_x, sym_y + 3))
        symw = 52
        self.btn_sym_v = pygame.Rect(pal_x + 40, sym_y, symw, btn_h)
        self.btn_sym_h = pygame.Rect(pal_x + 40 + symw + 4, sym_y, symw, btn_h)
        for btn, lbl, active in [
            (self.btn_sym_v, "Sim-V", self.sym_v),
            (self.btn_sym_h, "Sim-H", self.sym_h),
        ]:
            bg = (100, 150, 255) if active else (70, 70, 90)
            pygame.draw.rect(surface, bg, btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

    def _render_animation_preview(self, surface: pygame.Surface, palette_colors: list):
        s = self._current_sprite_data()
        if not s:
            return

        ax = self.ANIM_X
        ay = self.ANIM_Y

        title = self.font_small.render("Animation", True, self.COLOR_TEXT)
        surface.blit(title, (ax, ay - 15))

        frames = s['frames']
        first, last = self._get_anim_range()
        count = last - first + 1

        # Preview (doubled size)
        target = self.ANIM_PREVIEW_TARGET
        if frames and count > 0:
            frame_idx = first + (int(self.animation_frame) % count)
            frame_idx = min(frame_idx, len(frames) - 1)
            fh, fw = frames[frame_idx].shape
            fc = DrawingCanvas(fw, fh, zoom=1)
            fc.load_data(frames[frame_idx])
            fs = fc.render(palette_colors)
            scale = max(1, target // max(fw, fh))
            pw = fw * scale
            ph = fh * scale
            scaled = pygame.transform.scale(fs, (pw, ph))
            # Center in target box
            preview_rect = pygame.Rect(ax, ay, target, target)
            pygame.draw.rect(surface, (20, 20, 25), preview_rect)
            surface.blit(scaled, (ax + (target - pw) // 2, ay + (target - ph) // 2))
            pygame.draw.rect(surface, (60, 60, 60), preview_rect, 1)

        # Controls below preview
        ctrl_y = ay + target + 10

        # FPS
        fps_text = self.font_label.render(f"FPS: {s['fps']}", True, self.COLOR_TEXT)
        surface.blit(fps_text, (ax, ctrl_y))
        status = "Playing" if self.animation_playing else "Stopped"
        sc = (0, 255, 0) if self.animation_playing else (200, 100, 100)
        surface.blit(self.font_label.render(status, True, sc), (ax + 60, ctrl_y))

        # Play / Stop
        btn_y1 = ctrl_y + 18
        self.btn_play = pygame.Rect(ax, btn_y1, 50, 22)
        self.btn_stop = pygame.Rect(ax + 55, btn_y1, 50, 22)
        for btn, label, color in [
            (self.btn_play, "Play", (60, 120, 60)),
            (self.btn_stop, "Stop", (120, 60, 60)),
        ]:
            pygame.draw.rect(surface, color, btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        # FPS +/-
        btn_y2 = btn_y1 + 28
        surface.blit(self.font_label.render("FPS:", True, self.COLOR_TEXT), (ax, btn_y2 + 3))
        self.btn_fps_down = pygame.Rect(ax + 35, btn_y2, 26, 20)
        self.btn_fps_up = pygame.Rect(ax + 85, btn_y2, 26, 20)
        for btn, text in [(self.btn_fps_down, "-"), (self.btn_fps_up, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(text, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        fps_val = self.font_small.render(str(s['fps']), True, (255, 255, 255))
        surface.blit(fps_val, fps_val.get_rect(center=(ax + 70, btn_y2 + 10)))

        # First frame
        btn_y3 = btn_y2 + 28
        surface.blit(self.font_label.render("First:", True, self.COLOR_TEXT), (ax, btn_y3 + 3))
        self.btn_afirst_down = pygame.Rect(ax + 35, btn_y3, 26, 20)
        self.btn_afirst_up = pygame.Rect(ax + 85, btn_y3, 26, 20)
        for btn, text in [(self.btn_afirst_down, "-"), (self.btn_afirst_up, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(text, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        first_val = self.font_small.render(str(first + 1), True, (255, 255, 255))
        surface.blit(first_val, first_val.get_rect(center=(ax + 70, btn_y3 + 10)))

        # Last frame
        btn_y4 = btn_y3 + 28
        surface.blit(self.font_label.render("Last:", True, self.COLOR_TEXT), (ax, btn_y4 + 3))
        self.btn_alast_down = pygame.Rect(ax + 35, btn_y4, 26, 20)
        self.btn_alast_up = pygame.Rect(ax + 85, btn_y4, 26, 20)
        for btn, text in [(self.btn_alast_down, "-"), (self.btn_alast_up, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(text, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        last_val = self.font_small.render(str(last + 1), True, (255, 255, 255))
        surface.blit(last_val, last_val.get_rect(center=(ax + 70, btn_y4 + 10)))

        # Range indicator
        btn_y5 = btn_y4 + 26
        range_text = self.font_label.render(f"Range: {first+1}-{last+1} ({count}f)", True, (150, 150, 150))
        surface.blit(range_text, (ax, btn_y5))

    # -- Click handling ----------------------------------------------------

    def _import_image(self):
        filepath = open_file_dialog("Importa immagine per sprite")
        if not filepath:
            return
        s = self._current_sprite_data()
        if not s:
            return
        try:
            img_surface = pygame.image.load(filepath)
            iw, ih = img_surface.get_size()
        except Exception as e:
            print(f"Errore caricamento: {e}")
            return
        new_cols = min(4, max(1, (iw + self.SPRITE_SIZE - 1) // self.SPRITE_SIZE))
        new_rows = min(4, max(1, (ih + self.SPRITE_SIZE - 1) // self.SPRITE_SIZE))
        cur_cols = s.get('cols', 1)
        cur_rows = s.get('rows', 1)
        if new_cols != cur_cols or new_rows != cur_rows:
            self._resize_sprite_frames(new_cols, new_rows)
        tw = new_cols * self.SPRITE_SIZE
        th = new_rows * self.SPRITE_SIZE
        indexed = import_image(filepath, self.palette, target_w=tw, target_h=th,
                               use_alpha=True, transparent_idx=self.TRANSPARENT)
        if indexed is None:
            return
        frames = self._current_frames()
        if 0 <= self.current_frame < len(frames):
            self.push_undo()
            frames[self.current_frame] = indexed
            self._sync_canvas_to_frame()
            self.dirty = True

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        if self.renaming_sprite >= 0:
            self._finish_rename()

        if self._handle_button_clicks(mouse_x, mouse_y):
            self._drag_mode = 'none'
            return

        if self._handle_mini_palette_click(mouse_x, mouse_y):
            self._drag_mode = 'none'
            return

        self._handle_sprite_list_click(mouse_x, mouse_y)
        self._handle_frame_strip_click(mouse_x, mouse_y)
        self._handle_frame_buttons_click(mouse_x, mouse_y)
        self._handle_anim_buttons_click(mouse_x, mouse_y)

        # Canvas
        px, py = self.canvas.screen_to_pixel(mouse_x, mouse_y, self.CANVAS_X, self.CANVAS_Y)
        if px >= 0 and py >= 0:
            # Commit floating selection before drawing
            if self._psel_data is not None:
                self._commit_psel()
            self._drag_mode = 'canvas'
            self.push_undo()
            self._do_canvas_draw(px, py)
            return

        self._drag_mode = 'none'

    def _handle_button_clicks(self, mx, my) -> bool:
        for rect, tool_id in self.tool_btn_rects:
            if rect.collidepoint(mx, my):
                if tool_id == self.TOOL_EYEDROPPER and self.current_tool != self.TOOL_EYEDROPPER:
                    self._prev_tool = self.current_tool
                self.current_tool = tool_id
                return True

        if self.btn_size_minus and self.btn_size_minus.collidepoint(mx, my):
            self.tool_size = max(1, self.tool_size - 1)
            return True
        if self.btn_size_plus and self.btn_size_plus.collidepoint(mx, my):
            self.tool_size = min(8, self.tool_size + 1)
            return True

        if self.btn_shift_left and self.btn_shift_left.collidepoint(mx, my):
            self.shift_frame(-1, 0)
            return True
        if self.btn_shift_right and self.btn_shift_right.collidepoint(mx, my):
            self.shift_frame(1, 0)
            return True
        if self.btn_shift_up and self.btn_shift_up.collidepoint(mx, my):
            self.shift_frame(0, -1)
            return True
        if self.btn_shift_down and self.btn_shift_down.collidepoint(mx, my):
            self.shift_frame(0, 1)
            return True

        if self.btn_sym_v and self.btn_sym_v.collidepoint(mx, my):
            self.sym_v = not self.sym_v
            return True
        if self.btn_sym_h and self.btn_sym_h.collidepoint(mx, my):
            self.sym_h = not self.sym_h
            return True

        if hasattr(self, 'btn_bc_minus') and self._handle_block_size_click(mx, my):
            return True

        if hasattr(self, 'btn_import_img') and self.btn_import_img.collidepoint(mx, my):
            self._import_image()
            return True

        # Selection buttons
        if hasattr(self, '_sel_btn_rects'):
            for i, rect in enumerate(self._sel_btn_rects):
                if rect.collidepoint(mx, my):
                    if i == 0:    # Copia
                        self.sel_copy()
                    elif i == 1:  # Incolla
                        self.sel_paste()
                    elif i == 2:  # Cancella
                        self.sel_delete()
                    return True

        return False

    def _handle_block_size_click(self, mx, my) -> bool:
        s = self._current_sprite_data()
        if not s:
            return False
        cur_cols = s.get('cols', 1)
        cur_rows = s.get('rows', 1)
        if self.btn_bc_minus.collidepoint(mx, my) and cur_cols > 1:
            self._resize_sprite_frames(cur_cols - 1, cur_rows)
            return True
        if self.btn_bc_plus.collidepoint(mx, my) and cur_cols < 4:
            self._resize_sprite_frames(cur_cols + 1, cur_rows)
            return True
        if self.btn_br_minus.collidepoint(mx, my) and cur_rows > 1:
            self._resize_sprite_frames(cur_cols, cur_rows - 1)
            return True
        if self.btn_br_plus.collidepoint(mx, my) and cur_rows < 4:
            self._resize_sprite_frames(cur_cols, cur_rows + 1)
            return True
        return False

    def _handle_mini_palette_click(self, mx, my) -> bool:
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = self.MINI_PAL_X + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
            if rect.collidepoint(mx, my):
                self.current_color = i
                return True
        return False

    def _handle_sprite_list_click(self, mx, my):
        if hasattr(self, 'btn_spr_add') and self.btn_spr_add.collidepoint(mx, my):
            self.add_sprite("sprite")
            return
        if hasattr(self, 'btn_spr_del') and self.btn_spr_del.collidepoint(mx, my):
            self.delete_sprite()
            return
        if hasattr(self, 'btn_spr_dup') and self.btn_spr_dup.collidepoint(mx, my):
            self.duplicate_sprite()
            return
        if not hasattr(self, '_sprite_list_rects'):
            return
        for rect, idx in self._sprite_list_rects:
            if rect.collidepoint(mx, my):
                if idx == self.current_sprite:
                    self.renaming_sprite = idx
                    self.rename_text = self.sprites[idx]['name']
                    self.rename_cursor = len(self.rename_text)
                else:
                    self.select_sprite(idx)
                return

    def _handle_frame_strip_click(self, mx, my):
        if not hasattr(self, '_frame_rects'):
            return
        for rect, idx in self._frame_rects:
            if rect.collidepoint(mx, my):
                self.select_frame(idx)
                return

    def _handle_frame_buttons_click(self, mx, my):
        if not hasattr(self, '_frame_btn_rects') or len(self._frame_btn_rects) < 10:
            return
        # [+] [x] [Dup] [Rot] [<>] [UD] [<] [>] [Out] [Clr]
        actions = [
            self.add_frame,
            self.delete_frame,
            self.clone_frame,
            self.rotate_cw,
            self.mirror_h,
            self.mirror_v,
            lambda: self.move_frame(-1),
            lambda: self.move_frame(1),
            self.outline_frame,
            self.clear_frame,
        ]
        for i, rect in enumerate(self._frame_btn_rects):
            if i < len(actions) and rect.collidepoint(mx, my):
                actions[i]()
                return

    def _handle_anim_buttons_click(self, mx, my):
        s = self._current_sprite_data()
        if not s:
            return
        n = len(s['frames'])

        if hasattr(self, 'btn_play') and self.btn_play.collidepoint(mx, my):
            self.animation_playing = True
            self.animation_frame = 0.0
            self.animation_timer = 0.0
        elif hasattr(self, 'btn_stop') and self.btn_stop.collidepoint(mx, my):
            self.animation_playing = False
        elif hasattr(self, 'btn_fps_down') and self.btn_fps_down.collidepoint(mx, my):
            s['fps'] = max(1, s['fps'] - 1)
            self.dirty = True
        elif hasattr(self, 'btn_fps_up') and self.btn_fps_up.collidepoint(mx, my):
            s['fps'] = min(30, s['fps'] + 1)
            self.dirty = True
        elif hasattr(self, 'btn_afirst_down') and self.btn_afirst_down.collidepoint(mx, my):
            self.anim_first = max(0, self.anim_first - 1)
        elif hasattr(self, 'btn_afirst_up') and self.btn_afirst_up.collidepoint(mx, my):
            last = self.anim_last if self.anim_last >= 0 else n - 1
            self.anim_first = min(last, self.anim_first + 1)
        elif hasattr(self, 'btn_alast_down') and self.btn_alast_down.collidepoint(mx, my):
            cur_last = self.anim_last if self.anim_last >= 0 else n - 1
            new_last = max(self.anim_first, cur_last - 1)
            self.anim_last = new_last
        elif hasattr(self, 'btn_alast_up') and self.btn_alast_up.collidepoint(mx, my):
            cur_last = self.anim_last if self.anim_last >= 0 else n - 1
            new_last = min(n - 1, cur_last + 1)
            self.anim_last = new_last

    def _do_canvas_draw(self, pixel_x, pixel_y):
        if not self._is_in_selection(pixel_x, pixel_y):
            return
        if self.current_tool == self.TOOL_PENCIL:
            self._stamp_brush(pixel_x, pixel_y, self.current_color)
        elif self.current_tool == self.TOOL_FILL:
            cw = self.canvas.width
            ch = self.canvas.height
            fill_positions = [(pixel_x, pixel_y)]
            if self.sym_v:
                fill_positions = fill_positions + [(cw - 1 - x, y) for x, y in fill_positions]
            if self.sym_h:
                fill_positions = fill_positions + [(x, ch - 1 - y) for x, y in fill_positions]
            for fx, fy in fill_positions:
                if self._is_in_selection(fx, fy):
                    self.canvas.fill(fx, fy, self.current_color)
        elif self.current_tool == self.TOOL_EYEDROPPER:
            color = self.canvas.get_pixel(pixel_x, pixel_y)
            if color >= 0:
                self.current_color = color
            self.current_tool = self._prev_tool
            return
        elif self.current_tool == self.TOOL_ERASER:
            self._stamp_brush(pixel_x, pixel_y, self.TRANSPARENT)
        elif self.current_tool in (self.TOOL_LINE, self.TOOL_RECT, self.TOOL_BOX):
            self._shape_start = (pixel_x, pixel_y)
            self._shape_snapshot = self.canvas.copy_data()
            return
        elif self.current_tool in (self.TOOL_LIGHTEN, self.TOOL_DARKEN):
            lut = self._shade_lut_light if self.current_tool == self.TOOL_LIGHTEN else self._shade_lut_dark
            if lut is not None:
                self._shade_brush(pixel_x, pixel_y, lut)
        elif self.current_tool in (self.TOOL_GRAD_LIN, self.TOOL_GRAD_RAD):
            self._shape_start = (pixel_x, pixel_y)
            self._shape_snapshot = self.canvas.copy_data()
            return
        elif self.current_tool == self.TOOL_DITHER:
            self._dither_brush(pixel_x, pixel_y, self.current_color, self.alt_color)

        self._sync_frame_from_canvas()
        self.dirty = True

    # -- Drag handling -----------------------------------------------------

    def handle_drag(self, mx, my):
        if self._drag_mode != 'canvas':
            return

        pixel_x, pixel_y = self.canvas.screen_to_pixel(mx, my, self.CANVAS_X, self.CANVAS_Y)
        if not (0 <= pixel_x < self.canvas.width and 0 <= pixel_y < self.canvas.height):
            return

        if self.current_tool in (self.TOOL_PENCIL, self.TOOL_ERASER):
            color = self.current_color if self.current_tool == self.TOOL_PENCIL else self.TRANSPARENT
            self._stamp_brush(pixel_x, pixel_y, color)
            self._sync_frame_from_canvas()
            self.dirty = True
        elif self.current_tool in (self.TOOL_LIGHTEN, self.TOOL_DARKEN):
            lut = self._shade_lut_light if self.current_tool == self.TOOL_LIGHTEN else self._shade_lut_dark
            if lut is not None:
                self._shade_brush(pixel_x, pixel_y, lut)
                self._sync_frame_from_canvas()
                self.dirty = True
        elif self.current_tool == self.TOOL_DITHER:
            self._dither_brush(pixel_x, pixel_y, self.current_color, self.alt_color)
            self._sync_frame_from_canvas()
            self.dirty = True
        elif self.current_tool in (self.TOOL_LINE, self.TOOL_RECT, self.TOOL_BOX):
            if self._shape_start is not None and self._shape_snapshot is not None:
                self.canvas.load_data(self._shape_snapshot)
                self._draw_shape(self._shape_start[0], self._shape_start[1], pixel_x, pixel_y)
        elif self.current_tool in (self.TOOL_GRAD_LIN, self.TOOL_GRAD_RAD):
            if self._shape_start is not None and self._shape_snapshot is not None:
                self.canvas.load_data(self._shape_snapshot)
                self._draw_gradient_preview(self._shape_start[0], self._shape_start[1], pixel_x, pixel_y)

    def handle_drag_end(self):
        if self._drag_mode == 'canvas':
            if self._shape_start is not None:
                self._sync_frame_from_canvas()
                self.dirty = True
                self._shape_start = None
                self._shape_snapshot = None
        self._drag_mode = 'none'

    # -- Right click (alt color) -------------------------------------------

    def handle_right_click(self, mouse_x, mouse_y):
        # Palette: set alt color
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = self.MINI_PAL_X + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
            if rect.collidepoint(mouse_x, mouse_y):
                self.alt_color = i
                self._right_drag_mode = 'none'
                return

        # Canvas: pixel selection
        px, py = self.canvas.screen_to_pixel(mouse_x, mouse_y, self.CANVAS_X, self.CANVAS_Y)
        if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
            self._right_drag_mode = 'canvas_psel'
            self._start_psel(px, py)
            return

        self._right_drag_mode = 'none'

    def handle_right_drag(self, mouse_x, mouse_y):
        if self._right_drag_mode != 'canvas_psel':
            return
        px, py = self.canvas.screen_to_pixel(mouse_x, mouse_y, self.CANVAS_X, self.CANVAS_Y)
        # Clamp to canvas bounds
        px = max(0, min(self.canvas.width - 1, px))
        py = max(0, min(self.canvas.height - 1, py))
        self._update_psel_drag(px, py)

    def handle_right_drag_end(self):
        if self._right_drag_mode == 'canvas_psel':
            self._finish_psel_drag()
        self._right_drag_mode = 'none'

    def handle_scroll(self, direction: int, mx: int = 0, my: int = 0):
        # Over sprite list: scroll sprite list
        if (self.SPRITE_LIST_X <= mx < self.SPRITE_LIST_X + self.SPRITE_LIST_W + 10
                and my >= self.SPRITE_LIST_Y):
            max_scroll = max(0, len(self.sprites) - self.SPRITE_LIST_VISIBLE)
            if direction > 0:
                self.sprite_scroll = max(0, self.sprite_scroll - 1)
            else:
                self.sprite_scroll = min(max_scroll, self.sprite_scroll + 1)
        else:
            # Scroll frame strip
            frames = self._current_frames()
            max_scroll = max(0, len(frames) - self.FRAME_MAX_VISIBLE)
            if direction > 0:
                self.frame_scroll = max(0, self.frame_scroll - 1)
            else:
                self.frame_scroll = min(max_scroll, self.frame_scroll + 1)

    # -- Keyboard ----------------------------------------------------------

    def handle_key(self, event) -> bool:
        if self.renaming_sprite >= 0:
            self._handle_rename_key(event)
            return True
        # Selection shortcuts
        if event.key == pygame.K_ESCAPE and self._psel_rect is not None:
            self._commit_and_clear_psel()
            return True
        mods = pygame.key.get_mods()
        if mods & pygame.KMOD_CTRL:
            if event.key == pygame.K_c:
                self.sel_copy()
                return True
            if event.key == pygame.K_v:
                self.sel_paste()
                return True
        if event.key == pygame.K_DELETE and self._psel_rect is not None:
            self.sel_delete()
            return True
        return False

    def _handle_rename_key(self, event):
        if event.key == pygame.K_RETURN:
            self._finish_rename()
        elif event.key == pygame.K_ESCAPE:
            self.renaming_sprite = -1
        elif event.key == pygame.K_BACKSPACE:
            if self.rename_cursor > 0:
                self.rename_text = self.rename_text[:self.rename_cursor - 1] + self.rename_text[self.rename_cursor:]
                self.rename_cursor -= 1
        elif event.key == pygame.K_LEFT:
            self.rename_cursor = max(0, self.rename_cursor - 1)
        elif event.key == pygame.K_RIGHT:
            self.rename_cursor = min(len(self.rename_text), self.rename_cursor + 1)
        elif event.unicode and event.unicode.isprintable() and event.unicode not in ' /\\':
            self.rename_text = self.rename_text[:self.rename_cursor] + event.unicode + self.rename_text[self.rename_cursor:]
            self.rename_cursor += 1

    def _finish_rename(self):
        if self.renaming_sprite >= 0 and self.rename_text.strip():
            self.sprites[self.renaming_sprite]['name'] = self.rename_text.strip()
            self.dirty = True
        self.renaming_sprite = -1

    def increment_color(self, delta: int):
        self.current_color = (self.current_color + delta) % 256
