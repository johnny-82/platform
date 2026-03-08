"""Tile editor for 16x16 tiles organized in 256x256 tileset"""

import pygame
import sys
import numpy as np
from typing import Optional, Tuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, RawTilesetFormat, VGAPalette
from core.image_import import open_file_dialog, import_image


class TileEditor:
    """16x16 tile editor with tileset management"""

    # Tile grid constants
    TILE_SIZE = 16
    TILES_PER_ROW = 16
    TOTAL_TILES = 256

    # Layout constants
    PICKER_X = 30
    PICKER_Y = 160
    PICKER_SWATCH_SIZE = 48
    PICKER_SPACING = 1
    PICKER_PADDING = 5

    CANVAS_X = 830
    CANVAS_Y = 160
    CANVAS_TARGET = 624  # target canvas size in pixels

    # Mini palette (color picker)
    MINI_PAL_SWATCH = 22
    MINI_PAL_SPACING = 1
    MINI_PAL_COLS = 16
    MINI_PAL_ROWS = 16
    MINI_PAL_Y = CANVAS_Y

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_PICKER_BG = (20, 20, 20)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TEXT = (200, 200, 200)

    # Drawing tools
    TOOL_PENCIL = 0
    TOOL_FILL = 1
    TOOL_EYEDROPPER = 2
    TOOL_ERASER = 3
    TOOL_LINE = 4
    TOOL_RECT = 5
    TOOL_BOX = 6
    TOOL_TEXT = 7
    TOOL_LIGHTEN = 8
    TOOL_DARKEN = 9
    TOOL_GRAD_LIN = 10
    TOOL_GRAD_RAD = 11
    TOOL_DITHER = 12

    TOOLS = ['Pencil', 'Fill', 'Eyedrop', 'Eraser', 'Line', 'Rect', 'Box', 'Text', 'Light', 'Dark', 'GradL', 'GradR', 'Dither']

    # Font size range for text tool (controlled by Dim selector)
    _FONT_SIZE_MAP = {1: 8, 2: 10, 3: 12, 4: 14, 5: 16, 6: 18, 7: 20, 8: 24}

    # Available fonts for text tool
    _TEXT_FONTS = [
        ('Default', None),
        ('PerfectDOS', 'perfectdosvga437'),
        ('Retro', 'retrogaming'),
        ('Minecraftia', 'minecraftia'),
        ('ComputerFont', 'computerfont'),
        ('Digital7', 'digital7'),
        ('DejaVu Sans', 'dejavusans'),
        ('DejaVu Mono', 'dejavusansmono'),
        ('DejaVu Serif', 'dejavuserif'),
        ('Liberation Mono', 'liberationmono'),
        ('Liberation Sans', 'liberationsans'),
        ('Ubuntu Mono', 'ubuntumono'),
        ('Noto Sans', 'notosans'),
        ('Noto Mono', 'notomono'),
    ]

    def __init__(self, palette: VGAPalette, width: int = 1280, height: int = 720):
        self.palette = palette
        self.width = width
        self.height = height

        # Tileset data (256x256)
        self.tileset_data = np.zeros((256, 256), dtype=np.uint8)

        # Multi-tile editing (must be set before canvas creation)
        self.multi_w = 1
        self.multi_h = 1

        # Tiling preview mode (must be set before canvas creation)
        self.tiling_preview = False
        self._canvas_draw_x = self.CANVAS_X
        self._canvas_draw_y = self.CANVAS_Y

        # Current tile and canvas
        self.selected_tile_id = 0
        self.canvas = DrawingCanvas(self.TILE_SIZE, self.TILE_SIZE, zoom=self._calc_canvas_zoom())
        self.current_tool = self.TOOL_PENCIL
        self.current_color = 1
        self.alt_color = 0  # secondary color (for gradients), set via right-click on palette
        self.tool_size = 1  # brush size / line thickness / border width
        self._prev_tool = self.TOOL_PENCIL
        self._shape_start = None
        self._shape_snapshot = None

        # Text tool state
        self._text_active = False
        self._text_pos = None  # (px, py) on canvas
        self._text_input = ""
        self._text_snapshot = None
        self._text_font_idx = 0  # index into _TEXT_FONTS

        # Picker drag selection
        self.picker_drag_start = -1
        self.picker_drag_end = -1
        self._drag_mode = 'none'  # 'picker', 'canvas', 'none'

        # Right-click picker drag (tile reorder without touching clipboard)
        self._right_drag_mode = 'none'   # 'none' | 'picker_remap' | 'picker_block_move'
        self._remap_src = -1
        self._remap_dst = -1
        self._block_drag_offset_row = 0  # click offset within block (block_move only)
        self._block_drag_offset_col = 0
        self._right_drag_shift = False  # shift held = copy instead of swap

        # Clipboard for tile operations (single or multi-tile block)
        self.clipboard_tile = None  # numpy array or None (single tile)
        self.clipboard_tiles = None  # list of lists of numpy arrays (multi-tile block)
        self.clipboard_w = 1  # block width in tiles
        self.clipboard_h = 1  # block height in tiles
        self.clipboard_source_id = -1

        # Tile thumbnail cache
        self._tile_cache = [None] * self.TOTAL_TILES
        self._cache_palette_id = None

        # Dynamic layout positions (set in render)
        self._mini_pal_x = self.CANVAS_X + self.CANVAS_TARGET + 20

        # Font
        self.font_small = pygame.font.Font(None, 22)
        self.font_label = pygame.font.Font(None, 18)
        self.font_btn = pygame.font.Font(None, 24)

        # Button rects (set in render)
        self.tool_btn_rects = []
        self._tile_op_rects = []
        self.btn_size_minus = None
        self.btn_font_prev = None
        self.btn_font_next = None
        self.btn_size_plus = None

        # Dirty flag
        self.dirty = False

        # Undo/redo (snapshot-based, stores full tileset)
        self._undo_stack = []
        self._redo_stack = []
        self.UNDO_MAX = 10

        # Tile remap callback: called with [(old_idx, new_idx), ...] after swap/move
        self.on_tile_remap = None
        self.no_remap = False  # when True, swap/move skip on_tile_remap callback

        # Shade LUTs for lighten/darken tools
        self._shade_lut_light = None  # numpy array [256] -> lighter palette index
        self._shade_lut_dark = None   # numpy array [256] -> darker palette index
        self._shade_palette_id = None  # cache invalidation

        # Gradient palette reference (set during render for drag preview)
        self._grad_palette = None

        # Symmetry modes
        self.sym_h = False  # mirror across horizontal center (top ↔ bottom)
        self.sym_v = False  # mirror across vertical center (left ↔ right)

        # Pixel selection (right-click drag on canvas) — floating 2-layer model
        self._psel_active = False          # True while dragging to create selection
        self._psel_start = (-1, -1)        # pixel coords of drag start
        self._psel_end = (-1, -1)          # pixel coords of drag end
        self._psel_rect = None             # (x, y, w, h) finalized selection
        self._psel_moving = False          # True while dragging to move selection
        self._psel_move_offset = (0, 0)
        self._psel_snapshot = None         # canvas snapshot (base layer, without floating)
        self._psel_data = None             # floating pixel data (numpy)
        self._psel_clipboard = None        # copied pixel data

        # Shift / symmetry button rects (set in render)
        self.btn_shift_left = None
        self.btn_shift_right = None
        self.btn_shift_up = None
        self.btn_shift_down = None
        self.btn_sym_h = None
        self.btn_sym_v = None

    # ── Undo/Redo ─────────────────────────────────────────────

    def push_undo(self):
        """Save current tileset state to undo stack"""
        self._undo_stack.append(self.tileset_data.copy())
        if len(self._undo_stack) > self.UNDO_MAX:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self) -> bool:
        """Undo last action. Returns True if successful."""
        if not self._undo_stack:
            return False
        self._redo_stack.append(self.tileset_data.copy())
        self.tileset_data = self._undo_stack.pop()
        self._invalidate_tile_cache()
        self.select_tile(self.selected_tile_id)
        self.dirty = True
        return True

    def redo(self) -> bool:
        """Redo last undone action. Returns True if successful."""
        if not self._redo_stack:
            return False
        self._undo_stack.append(self.tileset_data.copy())
        self.tileset_data = self._redo_stack.pop()
        self._invalidate_tile_cache()
        self.select_tile(self.selected_tile_id)
        self.dirty = True
        return True

    # ── Cache ──────────────────────────────────────────────────

    def _invalidate_tile_cache(self, tile_id: int = -1):
        if tile_id < 0:
            self._tile_cache = [None] * self.TOTAL_TILES
        elif 0 <= tile_id < self.TOTAL_TILES:
            self._tile_cache[tile_id] = None

    def _get_cached_tile(self, tile_id: int, palette_colors: list) -> Optional[pygame.Surface]:
        if self._tile_cache[tile_id] is not None:
            return self._tile_cache[tile_id]

        tile = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
        if tile is None:
            return None

        mini_surface = pygame.Surface((self.TILE_SIZE, self.TILE_SIZE))
        for ty in range(self.TILE_SIZE):
            for tx in range(self.TILE_SIZE):
                color_idx = tile[ty, tx]
                if color_idx < len(palette_colors):
                    mini_surface.set_at((tx, ty), palette_colors[color_idx])

        scaled = pygame.transform.scale(mini_surface, (self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE))
        self._tile_cache[tile_id] = scaled
        return scaled

    # ── Multi-tile helpers ─────────────────────────────────────

    def _calc_canvas_zoom(self) -> int:
        max_dim = max(self.multi_w, self.multi_h) * self.TILE_SIZE
        target = self.CANVAS_TARGET
        if self.tiling_preview:
            target = target // 2  # leave room for half-tile on each side
        return max(1, target // max_dim)

    def _get_multi_tile_ids(self) -> list:
        base_row = self.selected_tile_id // self.TILES_PER_ROW
        base_col = self.selected_tile_id % self.TILES_PER_ROW
        result = []
        for r in range(self.multi_h):
            row_ids = []
            for c in range(self.multi_w):
                tr = min(base_row + r, self.TILES_PER_ROW - 1)
                tc = min(base_col + c, self.TILES_PER_ROW - 1)
                row_ids.append(tr * self.TILES_PER_ROW + tc)
            result.append(row_ids)
        return result

    def _load_multi_canvas(self):
        pw = self.TILE_SIZE * self.multi_w
        ph = self.TILE_SIZE * self.multi_h
        zoom = self._calc_canvas_zoom()
        self.canvas = DrawingCanvas(pw, ph, zoom=zoom)
        tile_ids = self._get_multi_tile_ids()
        for r, row in enumerate(tile_ids):
            for c, tid in enumerate(row):
                tile_data = RawTilesetFormat.get_tile(self.tileset_data, tid)
                if tile_data is not None:
                    self.canvas.pixel_data[
                        r * self.TILE_SIZE:(r + 1) * self.TILE_SIZE,
                        c * self.TILE_SIZE:(c + 1) * self.TILE_SIZE
                    ] = tile_data

    def _save_multi_canvas(self):
        tile_ids = self._get_multi_tile_ids()
        for r, row in enumerate(tile_ids):
            for c, tid in enumerate(row):
                sub = self.canvas.pixel_data[
                    r * self.TILE_SIZE:(r + 1) * self.TILE_SIZE,
                    c * self.TILE_SIZE:(c + 1) * self.TILE_SIZE
                ].copy()
                RawTilesetFormat.set_tile(self.tileset_data, tid, sub)
                self._invalidate_tile_cache(tid)

    # ── Picker drag helpers ────────────────────────────────────

    def _picker_tile_at(self, mx: int, my: int) -> int:
        step = self.PICKER_SWATCH_SIZE + self.PICKER_SPACING
        col = (mx - self.PICKER_X) // step
        row = (my - self.PICKER_Y) // step
        if 0 <= col < 16 and 0 <= row < 16:
            # Verify click is within swatch (not in spacing)
            rx = (mx - self.PICKER_X) % step
            ry = (my - self.PICKER_Y) % step
            if rx < self.PICKER_SWATCH_SIZE and ry < self.PICKER_SWATCH_SIZE:
                return row * 16 + col
        return -1

    def _get_drag_rect(self) -> Tuple[int, int, int, int]:
        """Return (min_col, min_row, max_col, max_row) from drag start/end"""
        if self.picker_drag_start < 0:
            return (0, 0, 0, 0)
        sr = self.picker_drag_start // 16
        sc = self.picker_drag_start % 16
        er = self.picker_drag_end // 16
        ec = self.picker_drag_end % 16
        return (min(sc, ec), min(sr, er), max(sc, ec), max(sr, er))

    def _get_drag_tile_ids(self) -> set:
        min_c, min_r, max_c, max_r = self._get_drag_rect()
        ids = set()
        for r in range(min_r, max_r + 1):
            for c in range(min_c, max_c + 1):
                ids.add(r * 16 + c)
        return ids

    def _get_block_ids_at(self, top_left: int) -> set:
        """Return set of tile IDs for the multi_w x multi_h block starting at top_left."""
        row = top_left // 16
        col = top_left % 16
        ids = set()
        for r in range(self.multi_h):
            for c in range(self.multi_w):
                tr = min(row + r, 15)
                tc = min(col + c, 15)
                ids.add(tr * 16 + tc)
        return ids

    def _finalize_picker_selection(self):
        if self.picker_drag_start < 0:
            return
        min_c, min_r, max_c, max_r = self._get_drag_rect()
        self.multi_w = max_c - min_c + 1
        self.multi_h = max_r - min_r + 1
        top_left = min_r * 16 + min_c
        self.select_tile(top_left)
        self.picker_drag_start = -1
        self.picker_drag_end = -1

    # ── Load / Save ────────────────────────────────────────────

    def load_tileset(self, filepath: str) -> bool:
        data = RawTilesetFormat.load(filepath)
        if data is not None:
            self.tileset_data = data.copy()
            self._invalidate_tile_cache()
            self.select_tile(0)
            return True
        return False

    def save_tileset(self, filepath: str) -> bool:
        result = RawTilesetFormat.save(filepath, self.tileset_data)
        if result:
            self.dirty = False
        return result

    def select_tile(self, tile_id: int) -> bool:
        if not (0 <= tile_id < self.TOTAL_TILES):
            return False
        self.selected_tile_id = tile_id
        if self.multi_w > 1 or self.multi_h > 1:
            self._load_multi_canvas()
        else:
            zoom = self._calc_canvas_zoom()
            self.canvas = DrawingCanvas(self.TILE_SIZE, self.TILE_SIZE, zoom=zoom)
            tile_data = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
            if tile_data is not None:
                self.canvas.load_data(tile_data)
        return True

    def update_selected_tile(self):
        if self.multi_w > 1 or self.multi_h > 1:
            self._save_multi_canvas()
        else:
            tile_data = self.canvas.copy_data()
            RawTilesetFormat.set_tile(self.tileset_data, self.selected_tile_id, tile_data)
            self._invalidate_tile_cache(self.selected_tile_id)

    # ── Tile operations ────────────────────────────────────────

    def copy_tile(self):
        tile_ids = self._get_multi_tile_ids()
        self.clipboard_tiles = []
        for row in tile_ids:
            row_data = []
            for tid in row:
                td = RawTilesetFormat.get_tile(self.tileset_data, tid)
                row_data.append(td.copy() if td is not None else None)
            self.clipboard_tiles.append(row_data)
        self.clipboard_w = self.multi_w
        self.clipboard_h = self.multi_h
        self.clipboard_source_id = self.selected_tile_id
        # Keep single-tile clipboard for swap/move compatibility
        self.clipboard_tile = self.clipboard_tiles[0][0]
        if self.multi_w > 1 or self.multi_h > 1:
            print(f"✓ Blocco {self.multi_w}x{self.multi_h} copiato da #{self.selected_tile_id}")
        else:
            print(f"✓ Tile #{self.selected_tile_id} copiata")

    def paste_tile(self):
        if self.clipboard_tiles is None:
            return
        self.push_undo()
        dst_row = self.selected_tile_id // 16
        dst_col = self.selected_tile_id % 16
        for r, row_data in enumerate(self.clipboard_tiles):
            for c, td in enumerate(row_data):
                tr = dst_row + r
                tc = dst_col + c
                if tr < 16 and tc < 16 and td is not None:
                    tid = tr * 16 + tc
                    RawTilesetFormat.set_tile(self.tileset_data, tid, td.copy())
                    self._invalidate_tile_cache(tid)
        self.multi_w = self.clipboard_w
        self.multi_h = self.clipboard_h
        self.select_tile(self.selected_tile_id)
        self.dirty = True
        if self.clipboard_w > 1 or self.clipboard_h > 1:
            print(f"✓ Blocco {self.clipboard_w}x{self.clipboard_h} incollato in #{self.selected_tile_id}")
        else:
            print(f"✓ Tile incollata in #{self.selected_tile_id}")

    def overlay_tile(self):
        """Overlay clipboard onto destination: non-zero pixels overwrite, zero pixels keep destination."""
        if self.clipboard_tiles is None:
            return
        self.push_undo()
        dst_row = self.selected_tile_id // 16
        dst_col = self.selected_tile_id % 16
        for r, row_data in enumerate(self.clipboard_tiles):
            for c, td in enumerate(row_data):
                tr = dst_row + r
                tc = dst_col + c
                if tr < 16 and tc < 16 and td is not None:
                    tid = tr * 16 + tc
                    existing = RawTilesetFormat.get_tile(self.tileset_data, tid)
                    if existing is not None:
                        mask = td != 0
                        existing[mask] = td[mask]
                        RawTilesetFormat.set_tile(self.tileset_data, tid, existing)
                        self._invalidate_tile_cache(tid)
        self.multi_w = self.clipboard_w
        self.multi_h = self.clipboard_h
        self.select_tile(self.selected_tile_id)
        self.dirty = True
        if self.clipboard_w > 1 or self.clipboard_h > 1:
            print(f"✓ Blocco {self.clipboard_w}x{self.clipboard_h} sovrapposto in #{self.selected_tile_id}")
        else:
            print(f"✓ Tile sovrapposta in #{self.selected_tile_id}")

    def swap_tiles(self):
        if self.clipboard_tile is None or self.clipboard_source_id < 0:
            return
        if self.clipboard_source_id == self.selected_tile_id:
            return
        self.push_undo()
        src = self.clipboard_source_id
        dst = self.selected_tile_id
        current = RawTilesetFormat.get_tile(self.tileset_data, dst)
        if current is None:
            return
        RawTilesetFormat.set_tile(self.tileset_data, dst, self.clipboard_tile.copy())
        RawTilesetFormat.set_tile(self.tileset_data, src, current.copy())
        self._invalidate_tile_cache(dst)
        self._invalidate_tile_cache(src)
        self.clipboard_tile = current.copy()
        self.clipboard_source_id = dst
        self.select_tile(dst)
        self.dirty = True
        if self.on_tile_remap and not self.no_remap:
            self.on_tile_remap([(src, dst), (dst, src)])
        print(f"✓ Tile #{dst} scambiata con #{src}")

    def move_tile(self):
        if self.clipboard_tile is None or self.clipboard_source_id < 0:
            return
        if self.clipboard_source_id == self.selected_tile_id:
            return
        self.push_undo()
        src = self.clipboard_source_id
        dst = self.selected_tile_id
        RawTilesetFormat.set_tile(self.tileset_data, dst, self.clipboard_tile.copy())
        empty = np.zeros((self.TILE_SIZE, self.TILE_SIZE), dtype=np.uint8)
        RawTilesetFormat.set_tile(self.tileset_data, src, empty)
        self._invalidate_tile_cache(dst)
        self._invalidate_tile_cache(src)
        self.clipboard_tile = None
        self.clipboard_source_id = -1
        self.select_tile(dst)
        self.dirty = True
        if self.on_tile_remap and not self.no_remap:
            self.on_tile_remap([(src, dst)])
        print(f"✓ Tile #{src} spostata in #{dst}")

    def clear_tile(self) -> None:
        self.push_undo()
        self.canvas.clear(0)
        self.update_selected_tile()
        self.dirty = True

    def flip_horizontal(self) -> None:
        """Flip canvas left↔right (treats multi-tile as single image), then save"""
        self.push_undo()
        self.canvas.pixel_data = np.fliplr(self.canvas.pixel_data)
        self.update_selected_tile()
        self.dirty = True

    def flip_vertical(self) -> None:
        """Flip canvas top↔bottom (treats multi-tile as single image), then save"""
        self.push_undo()
        self.canvas.pixel_data = np.flipud(self.canvas.pixel_data)
        self.update_selected_tile()
        self.dirty = True

    def rotate_cw(self) -> None:
        """Rotate canvas 90 degrees clockwise, then save"""
        self.push_undo()
        self.canvas.pixel_data = np.rot90(self.canvas.pixel_data, k=-1)
        self.update_selected_tile()
        self.dirty = True

    def _build_gradient_lut(self, idx_a, idx_b, palette_colors, steps=256):
        """Pre-compute a LUT mapping t index (0..steps-1) to palette index."""
        ra, ga, ba = palette_colors[idx_a]
        rb, gb, bb = palette_colors[idx_b]
        n = min(len(palette_colors), 256)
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

    def gradient_linear(self, x1, y1, x2, y2, color_start, color_end, palette_colors):
        """Draw a linear gradient between two points using palette color matching"""
        self.push_undo()
        cw = self.canvas.width
        ch = self.canvas.height
        dx = x2 - x1
        dy = y2 - y1
        length_sq = dx * dx + dy * dy
        if length_sq == 0:
            length_sq = 1
        lut = self._build_gradient_lut(color_start, color_end, palette_colors)
        for py in range(ch):
            for px in range(cw):
                t = ((px - x1) * dx + (py - y1) * dy) / length_sq
                ti = max(0, min(255, int(t * 255)))
                self.canvas.set_pixel(px, py, int(lut[ti]))
        self.update_selected_tile()
        self.dirty = True

    def gradient_radial(self, cx, cy, radius, color_start, color_end, palette_colors):
        """Draw a radial gradient from center outward using palette color matching"""
        self.push_undo()
        cw = self.canvas.width
        ch = self.canvas.height
        if radius <= 0:
            radius = max(cw, ch)
        lut = self._build_gradient_lut(color_start, color_end, palette_colors)
        for py in range(ch):
            for px in range(cw):
                dist = ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5
                ti = max(0, min(255, int(dist / radius * 255)))
                self.canvas.set_pixel(px, py, int(lut[ti]))
        self.update_selected_tile()
        self.dirty = True

    def shift_canvas(self, dx: int, dy: int) -> None:
        """Shift canvas pixels (or selection region) by (dx, dy) with wrap-around"""
        if self._psel_rect is not None:
            self._psel_shift(dx, dy)
            return
        self.push_undo()
        self.canvas.pixel_data = np.roll(self.canvas.pixel_data, dy, axis=0)
        self.canvas.pixel_data = np.roll(self.canvas.pixel_data, dx, axis=1)
        self.update_selected_tile()
        self.dirty = True

    def _psel_shift(self, dx, dy):
        """Shift pixels within selection with wrapping"""
        if self._psel_rect is None:
            return
        if self._psel_data is not None:
            self.push_undo()
            self._psel_data = np.roll(self._psel_data, dy, axis=0)
            self._psel_data = np.roll(self._psel_data, dx, axis=1)
            self._stamp_floating()
            self.update_selected_tile()
            self.dirty = True
        else:
            self.push_undo()
            sx, sy, sw, sh = self._psel_rect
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
            self.update_selected_tile()
            self.dirty = True

    def outline_tile(self) -> None:
        """Generate outline: paint current_color on empty pixels adjacent to non-empty pixels"""
        self.push_undo()
        cw = self.canvas.width
        ch = self.canvas.height
        data = self.canvas.pixel_data
        outline_pixels = []
        for y in range(ch):
            for x in range(cw):
                if data[y, x] == 0:
                    # Check 4 neighbors for non-zero
                    for nx, ny in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
                        if 0 <= nx < cw and 0 <= ny < ch and data[ny, nx] != 0:
                            outline_pixels.append((x, y))
                            break
        for x, y in outline_pixels:
            self.canvas.set_pixel(x, y, self.current_color)
        self.update_selected_tile()
        self.dirty = True

    # ── Pixel selection move ──────────────────────────────────

    # -- Pixel selection (2-layer floating) --------------------------------
    #
    # Same model as sprite editor:
    #   _psel_snapshot = canvas WITHOUT floating pixels (base layer)
    #   _psel_data     = floating pixel data (numpy array)
    #   _psel_rect     = (x, y, w, h) current position
    # Tile editor uses 0 as empty/transparent.

    TILE_TRANSPARENT = 0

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
                    if c != self.TILE_TRANSPARENT:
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
            self.update_selected_tile()
        self._clear_psel_state()

    def _commit_psel(self):
        """Commit floating selection: merge layers, keep selection rect"""
        if self._psel_snapshot is not None and self._psel_data is not None:
            self._stamp_floating()
            self.update_selected_tile()
            self.dirty = True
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
        """Create a floating selection from pixel data at position (x, y)."""
        self.push_undo()
        self._psel_snapshot = self.canvas.copy_data()
        self._psel_data = data.copy()
        dh, dw = data.shape
        self._psel_rect = (x, y, dw, dh)
        self._stamp_floating()
        self.update_selected_tile()
        self.dirty = True

    def _lift_selection(self):
        """Lift pixels from current selection rect into floating layer."""
        if self._psel_rect is None:
            return
        sx, sy, sw, sh = self._psel_rect
        self.push_undo()
        data = np.full((sh, sw), self.TILE_TRANSPARENT, dtype=np.uint8)
        for dy in range(sh):
            for dx in range(sw):
                px, py = sx + dx, sy + dy
                if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                    data[dy, dx] = self.canvas.pixel_data[py, px]
        self._psel_snapshot = self.canvas.copy_data()
        for dy in range(sh):
            for dx in range(sw):
                px, py = sx + dx, sy + dy
                if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                    self._psel_snapshot[py, px] = self.TILE_TRANSPARENT
        self._psel_data = data

    def _start_psel(self, px, py):
        """Handle right-click on canvas: start selection, move floating, or deselect"""
        is_floating = self._psel_data is not None

        if self._psel_rect is not None:
            sx, sy, sw, sh = self._psel_rect
            if sx <= px < sx + sw and sy <= py < sy + sh:
                if not is_floating:
                    self._lift_selection()
                self._psel_moving = True
                self._psel_move_offset = (px - sx, py - sy)
                return
            else:
                self._commit_and_clear_psel()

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
            self.update_selected_tile()
            self.dirty = True
        elif self._psel_active:
            self._psel_end = (px, py)

    def _finish_psel_drag(self):
        """Finish right-drag: finalize selection rect or stop moving"""
        if self._psel_moving:
            self._psel_moving = False
            return
        if self._psel_active:
            self._psel_active = False
            x1 = min(self._psel_start[0], self._psel_end[0])
            y1 = min(self._psel_start[1], self._psel_end[1])
            x2 = max(self._psel_start[0], self._psel_end[0])
            y2 = max(self._psel_start[1], self._psel_end[1])
            x1 = max(0, x1)
            y1 = max(0, y1)
            x2 = min(self.canvas.width - 1, x2)
            y2 = min(self.canvas.height - 1, y2)
            w = x2 - x1 + 1
            h = y2 - y1 + 1
            if w > 1 or h > 1:
                self._psel_rect = (x1, y1, w, h)

    def psel_copy(self):
        """Copy selection to clipboard"""
        if self._psel_rect is None:
            return
        if self._psel_data is not None:
            self._psel_clipboard = self._psel_data.copy()
        else:
            sx, sy, sw, sh = self._psel_rect
            data = np.full((sh, sw), self.TILE_TRANSPARENT, dtype=np.uint8)
            for dy in range(sh):
                for dx in range(sw):
                    px, py = sx + dx, sy + dy
                    if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                        data[dy, dx] = self.canvas.pixel_data[py, px]
            self._psel_clipboard = data

    def psel_paste(self):
        """Paste clipboard as a new floating selection"""
        if self._psel_clipboard is None:
            return
        if self._psel_data is not None:
            self._commit_psel()
        ox = self._psel_rect[0] if self._psel_rect else 0
        oy = self._psel_rect[1] if self._psel_rect else 0
        self._psel_rect = None
        self._make_floating(self._psel_clipboard, ox, oy)

    def psel_delete(self):
        """Delete pixels in selection"""
        if self._psel_rect is None:
            return
        if self._psel_data is not None:
            self.canvas.load_data(self._psel_snapshot)
            self.update_selected_tile()
            self._clear_psel_state()
            self.dirty = True
        else:
            self.push_undo()
            sx, sy, sw, sh = self._psel_rect
            for dy in range(sh):
                for dx in range(sw):
                    px, py = sx + dx, sy + dy
                    if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                        self.canvas.set_pixel(px, py, self.TILE_TRANSPARENT)
            self.update_selected_tile()
            self.dirty = True

    def _is_in_selection(self, px, py):
        """Check if pixel is inside active selection (for constraining tools)"""
        if self._psel_rect is None:
            return True
        sx, sy, sw, sh = self._psel_rect
        return sx <= px < sx + sw and sy <= py < sy + sh

    # ── Rendering ──────────────────────────────────────────────

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        pal_id = id(palette_colors)
        if pal_id != self._cache_palette_id:
            self._invalidate_tile_cache()
            self._cache_palette_id = pal_id
        self._ensure_shade_luts(palette_colors)
        self._grad_palette = palette_colors

        self._render_tile_picker(surface, palette_colors)
        self._render_tile_ops(surface)
        self._render_canvas(surface, palette_colors)
        self._render_mini_palette(surface, palette_colors)
        self._render_tools(surface)

    def _render_tile_picker(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        picker_width = (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING) * self.TILES_PER_ROW + self.PICKER_SPACING
        picker_height = (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING) * self.TILES_PER_ROW + self.PICKER_SPACING
        picker_rect = pygame.Rect(
            self.PICKER_X - self.PICKER_PADDING,
            self.PICKER_Y - self.PICKER_PADDING,
            picker_width + self.PICKER_PADDING * 2,
            picker_height + self.PICKER_PADDING * 2
        )

        pygame.draw.rect(surface, self.COLOR_PICKER_BG, picker_rect)
        pygame.draw.rect(surface, (80, 80, 80), picker_rect, 2)

        title = self.font_small.render("Tileset Picker (16x16 = 256 tiles)", True, self.COLOR_TEXT)
        surface.blit(title, (self.PICKER_X, self.PICKER_Y - 25))

        # Determine highlighted tiles: drag preview or current selection
        if self._drag_mode == 'picker' and self.picker_drag_start >= 0:
            highlight_ids = self._get_drag_tile_ids()
        else:
            highlight_ids = set()
            for row_ids in self._get_multi_tile_ids():
                highlight_ids.update(row_ids)

        # Pre-compute block highlights for right-drag block_move mode
        _rdrag_src_ids: set = set()
        _rdrag_dst_ids: set = set()
        if self._right_drag_mode == 'picker_block_move':
            _rdrag_src_ids = self._get_block_ids_at(self._remap_src)
            _rdrag_dst_ids = self._get_block_ids_at(self._remap_dst)

        # Draw tile swatches
        for tile_id in range(self.TOTAL_TILES):
            row = tile_id // self.TILES_PER_ROW
            col = tile_id % self.TILES_PER_ROW

            x = self.PICKER_X + col * (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING)
            y = self.PICKER_Y + row * (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING)

            cached = self._get_cached_tile(tile_id, palette_colors)
            if cached is not None:
                surface.blit(cached, (x, y))

            if tile_id in highlight_ids:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

            # Mark clipboard source tile
            if tile_id == self.clipboard_source_id and self.clipboard_tile is not None:
                mark_rect = pygame.Rect(x, y, self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE)
                pygame.draw.rect(surface, (255, 200, 0), mark_rect.inflate(2, 2), 1)

            # Right-drag feedback: source = orange, destination = yellow
            if self._right_drag_mode == 'picker_remap':
                hi_rect = pygame.Rect(x, y, self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE)
                if tile_id == self._remap_src:
                    pygame.draw.rect(surface, (255, 140, 0), hi_rect.inflate(4, 4), 2)
                elif tile_id == self._remap_dst:
                    pygame.draw.rect(surface, (255, 255, 0), hi_rect.inflate(4, 4), 2)
            elif self._right_drag_mode == 'picker_block_move':
                hi_rect = pygame.Rect(x, y, self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE)
                if tile_id in _rdrag_src_ids:
                    pygame.draw.rect(surface, (255, 140, 0), hi_rect.inflate(4, 4), 2)
                if tile_id in _rdrag_dst_ids:
                    pygame.draw.rect(surface, (255, 255, 0), hi_rect.inflate(4, 4), 2)

    def _render_canvas(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        if self.multi_w > 1 or self.multi_h > 1:
            title_str = f"Tile Editor - {self.multi_w}x{self.multi_h} da #{self.selected_tile_id}"
        else:
            title_str = f"Tile Editor - Tile #{self.selected_tile_id:3d}"
        if self.tiling_preview:
            title_str += "  [Tiling]"
        title = self.font_small.render(title_str, True, self.COLOR_TEXT)
        surface.blit(title, (self.CANVAS_X, self.CANVAS_Y - 25))

        zoom = self.canvas.zoom
        canvas_surface = self.canvas.render(palette_colors)
        if canvas_surface:
            cw = canvas_surface.get_width()
            ch = canvas_surface.get_height()
            half_w = cw // 2
            half_h = ch // 2

            # When tiling, offset canvas to leave room for left/top preview
            if self.tiling_preview:
                draw_x = self.CANVAS_X + half_w
                draw_y = self.CANVAS_Y + half_h
            else:
                draw_x = self.CANVAS_X
                draw_y = self.CANVAS_Y

            # Store actual canvas draw position for click handling
            self._canvas_draw_x = draw_x
            self._canvas_draw_y = draw_y

            # Tiling preview: draw wrapped copies around the canvas
            if self.tiling_preview:
                self._render_tiling_preview(surface, canvas_surface, draw_x, draw_y)

            canvas_rect = canvas_surface.get_rect(topleft=(draw_x, draw_y))
            surface.blit(canvas_surface, canvas_rect)

            grid_canvas = self.canvas.render_grid(canvas_surface, zoom, (100, 100, 100), 100)
            surface.blit(grid_canvas, canvas_rect)

            if self.multi_w > 1 or self.multi_h > 1:
                sep_surface = pygame.Surface(canvas_surface.get_size(), pygame.SRCALPHA)
                tile_px = self.TILE_SIZE * zoom
                for c in range(1, self.multi_w):
                    x = c * tile_px
                    pygame.draw.line(sep_surface, (255, 255, 0, 200), (x, 0), (x, ch), 2)
                for r in range(1, self.multi_h):
                    y = r * tile_px
                    pygame.draw.line(sep_surface, (255, 255, 0, 200), (0, y), (cw, y), 2)
                surface.blit(sep_surface, canvas_rect)

            # Border around main canvas to distinguish from preview
            if self.tiling_preview:
                pygame.draw.rect(surface, (200, 200, 0), canvas_rect, 1)

            # Symmetry guide lines
            if self.sym_v:
                cx = draw_x + (self.canvas.width * zoom) // 2
                pygame.draw.line(surface, (255, 80, 80), (cx, draw_y), (cx, draw_y + self.canvas.height * zoom), 1)
            if self.sym_h:
                cy = draw_y + (self.canvas.height * zoom) // 2
                pygame.draw.line(surface, (80, 80, 255), (draw_x, cy), (draw_x + self.canvas.width * zoom, cy), 1)

            # Brush/eraser cursor: white rectangle showing tool footprint
            if self.current_tool in (self.TOOL_PENCIL, self.TOOL_ERASER,
                                     self.TOOL_LIGHTEN, self.TOOL_DARKEN,
                                     self.TOOL_LINE, self.TOOL_RECT, self.TOOL_BOX,
                                     self.TOOL_DITHER):
                mx_cur, my_cur = pygame.mouse.get_pos()
                px, py = self.canvas.screen_to_pixel(mx_cur, my_cur, draw_x, draw_y)
                if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                    r = self.tool_size // 2
                    bx = draw_x + (px - r) * zoom
                    by = draw_y + (py - r) * zoom
                    bw = max(zoom, self.tool_size * zoom)
                    bh = max(zoom, self.tool_size * zoom)
                    pygame.draw.rect(surface, (255, 255, 255), pygame.Rect(bx, by, bw, bh), 1)

            # Text tool preview: render text at mouse position
            if self._text_active and self._text_input:
                mx, my = pygame.mouse.get_pos()
                px, py = self.canvas.screen_to_pixel(mx, my, draw_x, draw_y)
                if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
                    font_size = self._FONT_SIZE_MAP.get(self.tool_size, 8)
                    font = self._get_text_font(font_size)
                    preview_color = palette_colors[self.current_color] if self.current_color < len(palette_colors) else (255, 255, 255)
                    preview_surf = font.render(self._text_input, False, preview_color)
                    preview_surf = pygame.transform.scale(
                        preview_surf,
                        (preview_surf.get_width() * zoom, preview_surf.get_height() * zoom))
                    preview_surf.set_alpha(180)
                    surface.blit(preview_surf, (draw_x + px * zoom, draw_y + py * zoom))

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
                rx = draw_x + sx * zoom
                ry = draw_y + sy * zoom
                rw = sw * zoom
                rh = sh * zoom
                phase = (pygame.time.get_ticks() // 300) % 2
                border_color = (255, 255, 0) if phase == 0 else (200, 100, 0)
                pygame.draw.rect(surface, border_color, pygame.Rect(rx, ry, rw, rh), 2)

        # Pixel selection buttons below canvas
        canvas_bottom_y = (draw_y if canvas_surface else self.CANVAS_Y) + self.canvas.height * self.canvas.zoom + 8
        sel_btn_w = 62
        sel_btn_h = 22
        sel_gap = 4
        sel_x0 = draw_x if canvas_surface else self.CANVAS_X
        sel_buttons = [
            ("Copia", (60, 80, 120)),
            ("Incolla", (80, 120, 60)),
            ("Cancella", (120, 60, 60)),
        ]
        self._psel_btn_rects = []
        for i, (label, color) in enumerate(sel_buttons):
            rect = pygame.Rect(sel_x0 + i * (sel_btn_w + sel_gap), canvas_bottom_y, sel_btn_w, sel_btn_h)
            self._psel_btn_rects.append(rect)
            bg = color if (i != 0 or self._psel_rect is not None) else (50, 50, 50)
            if i == 1 and self._psel_clipboard is None:
                bg = (50, 50, 50)
            if i == 2 and self._psel_rect is None:
                bg = (50, 50, 50)
            pygame.draw.rect(surface, bg, rect)
            pygame.draw.rect(surface, (120, 120, 120), rect, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))
        if self._psel_rect is not None:
            sx, sy, sw, sh = self._psel_rect
            info = self.font_label.render(f"Sel: {sw}x{sh} @ ({sx},{sy})", True, (200, 200, 100))
            surface.blit(info, (sel_x0 + 3 * (sel_btn_w + sel_gap) + 8, canvas_bottom_y + 4))

    def _render_tiling_preview(self, surface: pygame.Surface,
                                canvas_surface: pygame.Surface,
                                cx: int, cy: int) -> None:
        """Render wrapped tile copies around the canvas for seamless tiling check."""
        cw = canvas_surface.get_width()
        ch = canvas_surface.get_height()
        half_w = cw // 2
        half_h = ch // 2

        # Create dimmed copy for preview tiles
        dimmed = canvas_surface.copy()
        dark = pygame.Surface((cw, ch), pygame.SRCALPHA)
        dark.fill((0, 0, 0, 100))
        dimmed.blit(dark, (0, 0))

        # Top: bottom half of canvas
        surface.blit(dimmed, (cx, cy - half_h), pygame.Rect(0, ch - half_h, cw, half_h))
        # Bottom: top half of canvas
        surface.blit(dimmed, (cx, cy + ch), pygame.Rect(0, 0, cw, half_h))
        # Left: right half of canvas
        surface.blit(dimmed, (cx - half_w, cy), pygame.Rect(cw - half_w, 0, half_w, ch))
        # Right: left half of canvas
        surface.blit(dimmed, (cx + cw, cy), pygame.Rect(0, 0, half_w, ch))

        # Corners
        surface.blit(dimmed, (cx - half_w, cy - half_h), pygame.Rect(cw - half_w, ch - half_h, half_w, half_h))
        surface.blit(dimmed, (cx + cw, cy - half_h), pygame.Rect(0, ch - half_h, half_w, half_h))
        surface.blit(dimmed, (cx - half_w, cy + ch), pygame.Rect(cw - half_w, 0, half_w, half_h))
        surface.blit(dimmed, (cx + cw, cy + ch), pygame.Rect(0, 0, half_w, half_h))

    def _render_mini_palette(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        # Fixed position: always relative to CANVAS_TARGET, not current canvas zoom
        pal_x = self.CANVAS_X + self.CANVAS_TARGET + 20
        self._mini_pal_x = pal_x

        grid_w = self.MINI_PAL_COLS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        grid_h = self.MINI_PAL_ROWS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING

        # Title
        title = self.font_small.render(f"Color: {self.current_color}  Alt: {self.alt_color}", True, self.COLOR_TEXT)
        surface.blit(title, (pal_x, self.MINI_PAL_Y - 25))

        # Background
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
                alt_rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
                pygame.draw.rect(surface, (255, 150, 0), alt_rect.inflate(2, 2), 1)

            if i == self.current_color:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

    def _render_tile_ops(self, surface: pygame.Surface) -> None:
        """Render tile operation buttons in a row below the picker"""
        picker_h = (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING) * self.TILES_PER_ROW + self.PICKER_SPACING
        ops_y = self.PICKER_Y + picker_h + 8

        # Clipboard status
        if self.clipboard_tile is not None:
            clip_text = self.font_label.render(f"Clip:#{self.clipboard_source_id}", True, (200, 200, 100))
        else:
            clip_text = self.font_label.render("Clip:---", True, (100, 100, 100))
        surface.blit(clip_text, (self.PICKER_X, ops_y + 3))

        btn_w = 50
        btn_h = 22
        gap = 2
        start_x = self.PICKER_X + 60
        has_clip = self.clipboard_tile is not None

        op_buttons = [
            ("Copia", (60, 100, 60), True),
            ("Incolla", (60, 80, 120), has_clip),
            ("Sovrap", (60, 100, 120), has_clip),
            ("Scambia", (120, 100, 60), has_clip),
            ("Sposta", (100, 80, 60), has_clip),
            ("Cancella", (120, 60, 60), True),
            ("FlipH", (80, 80, 120), True),
            ("FlipV", (80, 80, 120), True),
            ("Rot90", (80, 80, 120), True),
            ("Outline", (80, 100, 100), True),
            ("Import", (80, 100, 60), True),
            ("Tiling", (60, 140, 140) if self.tiling_preview else (60, 60, 60), True),
        ]

        self._tile_op_rects = []
        for i, (label, color, enabled) in enumerate(op_buttons):
            x = start_x + i * (btn_w + gap)
            rect = pygame.Rect(x, ops_y, btn_w, btn_h)
            self._tile_op_rects.append(rect)

            if not enabled:
                pygame.draw.rect(surface, (45, 45, 45), rect)
                pygame.draw.rect(surface, (70, 70, 70), rect, 1)
                t = self.font_label.render(label, True, (90, 90, 90))
            else:
                pygame.draw.rect(surface, color, rect)
                pygame.draw.rect(surface, (120, 120, 120), rect, 1)
                t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))

        # "No remap" checkbox after buttons
        cb_x = start_x + len(op_buttons) * (btn_w + gap) + 6
        cb_size = 14
        cb_y = ops_y + (btn_h - cb_size) // 2
        self._no_remap_rect = pygame.Rect(cb_x, cb_y, cb_size, cb_size)
        border_color = (140, 140, 60) if self.no_remap else (80, 80, 80)
        pygame.draw.rect(surface, (30, 30, 30), self._no_remap_rect)
        pygame.draw.rect(surface, border_color, self._no_remap_rect, 1)
        if self.no_remap:
            pygame.draw.line(surface, (220, 200, 60), (cb_x + 2, cb_y + 7), (cb_x + 5, cb_y + 11), 2)
            pygame.draw.line(surface, (220, 200, 60), (cb_x + 5, cb_y + 11), (cb_x + 11, cb_y + 3), 2)
        lbl = self.font_label.render("No remap", True, (200, 200, 100) if self.no_remap else (120, 120, 120))
        surface.blit(lbl, (cb_x + cb_size + 4, ops_y + 4))


    def _render_tools(self, surface: pygame.Surface) -> None:
        """Render tools grid and size selector below the color palette"""
        pal_x = self._mini_pal_x
        grid_h = self.MINI_PAL_ROWS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        base_y = self.MINI_PAL_Y + grid_h + 12

        label = self.font_label.render("Tools:", True, self.COLOR_TEXT)
        surface.blit(label, (pal_x, base_y))

        btn_w = 62
        btn_h = 24
        gap_x = 4
        gap_y = 4
        start_y = base_y + 16

        # Tool grid: 2 columns
        tool_layout = [
            (0, 0, 'Pencil', self.TOOL_PENCIL),
            (0, 1, 'Fill', self.TOOL_FILL),
            (1, 0, 'Eraser', self.TOOL_ERASER),
            (1, 1, 'Eyedrop', self.TOOL_EYEDROPPER),
            (2, 0, 'Line', self.TOOL_LINE),
            (2, 1, 'Rect', self.TOOL_RECT),
            (3, 0, 'Box', self.TOOL_BOX),
            (3, 1, 'Text', self.TOOL_TEXT),
            (4, 0, 'Light', self.TOOL_LIGHTEN),
            (4, 1, 'Dark', self.TOOL_DARKEN),
            (5, 0, 'GradL', self.TOOL_GRAD_LIN),
            (5, 1, 'GradR', self.TOOL_GRAD_RAD),
            (6, 0, 'Dither', self.TOOL_DITHER),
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

        # Shift buttons
        shift_y = start_y + 7 * (btn_h + gap_y) + 8
        shift_lbl = self.font_label.render("Shift:", True, self.COLOR_TEXT)
        surface.blit(shift_lbl, (pal_x, shift_y + 3))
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

        # Symmetry toggles
        sym_y = shift_y + btn_h + gap_y
        sym_lbl = self.font_label.render("Sim:", True, self.COLOR_TEXT)
        surface.blit(sym_lbl, (pal_x, sym_y + 3))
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

        # Size selector (unified brush/line/border size)
        size_y = sym_y + btn_h + gap_y + 4
        size_label = self.font_label.render("Dim:", True, self.COLOR_TEXT)
        surface.blit(size_label, (pal_x, size_y + 3))

        self.btn_size_minus = pygame.Rect(pal_x + 35, size_y, 22, 20)
        self.btn_size_plus = pygame.Rect(pal_x + 87, size_y, 22, 20)

        for btn, text in [(self.btn_size_minus, "-"), (self.btn_size_plus, "+")]:
            pygame.draw.rect(surface, (70, 70, 70), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(text, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        size_text = self.font_small.render(str(self.tool_size), True, (255, 255, 255))
        surface.blit(size_text, size_text.get_rect(center=(pal_x + 70, size_y + 10)))

        # Font selector (below size selector)
        font_y = size_y + 26
        font_label = self.font_label.render("Font:", True, self.COLOR_TEXT)
        surface.blit(font_label, (pal_x, font_y + 3))

        self.btn_font_prev = pygame.Rect(pal_x + 35, font_y, 22, 20)
        self.btn_font_next = pygame.Rect(pal_x + 127, font_y, 22, 20)

        for btn, text in [(self.btn_font_prev, "<"), (self.btn_font_next, ">")]:
            pygame.draw.rect(surface, (70, 70, 70), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(text, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        font_name = self._TEXT_FONTS[self._text_font_idx][0]
        font_text = self.font_label.render(font_name, True, (255, 255, 255))
        font_text_rect = font_text.get_rect(center=(pal_x + 92, font_y + 10))
        surface.blit(font_text, font_text_rect)

        # Text input indicator
        if self._text_active:
            ty = font_y + 26
            txt = self.font_label.render(f'Testo: "{self._text_input}_"', True, (200, 200, 100))
            surface.blit(txt, (pal_x, ty))

    # ── Image import ───────────────────────────────────────────

    def _import_image(self):
        filepath = open_file_dialog("Importa immagine per tile")
        if not filepath:
            return
        self.push_undo()

        try:
            img_surface = pygame.image.load(filepath)
            iw, ih = img_surface.get_size()
        except Exception as e:
            print(f"Errore caricamento: {e}")
            return

        new_w = min(4, max(1, (iw + self.TILE_SIZE - 1) // self.TILE_SIZE))
        new_h = min(4, max(1, (ih + self.TILE_SIZE - 1) // self.TILE_SIZE))

        if new_w != self.multi_w or new_h != self.multi_h:
            self.multi_w = new_w
            self.multi_h = new_h
            self.select_tile(self.selected_tile_id)

        tw = self.TILE_SIZE * self.multi_w
        th = self.TILE_SIZE * self.multi_h
        indexed = import_image(filepath, self.palette, target_w=tw, target_h=th)
        if indexed is None:
            return

        self.canvas.load_data(indexed)
        self.update_selected_tile()
        self.dirty = True
        print(f"Immagine importata ({self.multi_w}x{self.multi_h} tile)")

    # ── Drawing helpers ────────────────────────────────────────

    def _build_shade_luts(self, palette_colors):
        """Build lighten/darken lookup tables from current palette.
        For each palette index, find the closest color that is lighter/darker."""
        import colorsys
        n = min(len(palette_colors), 256)
        # Precompute HSV for all palette entries
        hsv = []
        for i in range(n):
            r, g, b = palette_colors[i]
            h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
            hsv.append((h, s, v, r, g, b))
        # Pad to 256 if needed
        while len(hsv) < 256:
            hsv.append((0.0, 0.0, 0.0, 0, 0, 0))

        step = 0.08
        light = list(range(256))
        dark = list(range(256))

        for i in range(n):
            h_i, s_i, v_i, r_i, g_i, b_i = hsv[i]

            # Compute target colors for lighten/darken
            v_light = min(1.0, v_i + step)
            v_dark = max(0.0, v_i - step)
            s_light = max(0.0, s_i - step * 0.5)

            # Convert targets back to RGB for distance calculation
            tr_l, tg_l, tb_l = [x * 255.0 for x in colorsys.hsv_to_rgb(h_i, s_light, v_light)]
            tr_d, tg_d, tb_d = [x * 255.0 for x in colorsys.hsv_to_rgb(h_i, s_i, v_dark)]

            best_l_dist = 1e9
            best_d_dist = 1e9
            best_l = i
            best_d = i

            # Perceptual luminance of source
            lum_i = 0.299 * r_i + 0.587 * g_i + 0.114 * b_i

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
        """Rebuild shade LUTs if palette changed."""
        if self._shade_palette_id != id(palette_colors):
            self._build_shade_luts(palette_colors)

    def _shade_brush(self, px, py, lut):
        """Apply lighten/darken brush at (px, py) using given LUT, honoring symmetry."""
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

    def _dither_brush(self, px: int, py: int, color_a: int, color_b: int) -> None:
        """Paint a checkerboard dither pattern of two colors, honoring symmetry."""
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

    def _stamp_brush(self, px: int, py: int, color: int) -> None:
        """Draw a square brush stamp of tool_size at (px, py), honoring symmetry modes"""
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

    def _draw_thick_line(self, x1: int, y1: int, x2: int, y2: int, color: int, thickness: int) -> None:
        """Draw a line with given thickness using Bresenham + stamp"""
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

    def _draw_shape(self, x1: int, y1: int, x2: int, y2: int) -> None:
        """Draw the current shape tool from (x1,y1) to (x2,y2), honoring symmetry modes"""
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
                self._draw_thick_line(sx, sy, ex, sy, color, t)  # top
                self._draw_thick_line(sx, ey, ex, ey, color, t)  # bottom
                self._draw_thick_line(sx, sy, sx, ey, color, t)  # left
                self._draw_thick_line(ex, sy, ex, ey, color, t)  # right
            elif self.current_tool == self.TOOL_BOX:
                sx, sy = min(ax, bx), min(ay, by)
                w = abs(bx - ax) + 1
                h = abs(by - ay) + 1
                self.canvas.fill_rect(sx, sy, w, h, color)

    def _draw_gradient_preview(self, x1: int, y1: int, x2: int, y2: int) -> None:
        """Draw gradient on canvas during drag (uses _palette_colors cache)"""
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

    # ── Text tool ──────────────────────────────────────────────

    def _get_text_font(self, size: int) -> pygame.font.Font:
        """Get the pygame font for the current text tool settings"""
        _, font_name = self._TEXT_FONTS[self._text_font_idx]
        if font_name is None:
            return pygame.font.Font(None, size)
        return pygame.font.SysFont(font_name, size)

    def _render_text_on_canvas(self, text: str, start_x: int, start_y: int, color: int) -> None:
        """Render text on the canvas using pygame.font (no antialias)"""
        if not text:
            return
        font_size = self._FONT_SIZE_MAP.get(self.tool_size, 8)
        font = self._get_text_font(font_size)
        surf = font.render(text, False, (255, 255, 255), (0, 0, 0)).convert(24)
        pixels = pygame.surfarray.pixels3d(surf)
        w, h = surf.get_size()
        for x in range(w):
            for y in range(h):
                if pixels[x, y, 0] > 128:
                    self.canvas.set_pixel(start_x + x, start_y + y, color)

    def _finalize_text(self) -> None:
        """End text mode without placing"""
        self._text_active = False
        self._text_pos = None
        self._text_input = ""
        self._text_snapshot = None

    def handle_key_event(self, event) -> bool:
        """Handle keyboard input for text tool. Returns True if consumed."""
        if not self._text_active:
            return False

        if event.key == pygame.K_ESCAPE:
            self._finalize_text()
            return True
        elif event.key == pygame.K_BACKSPACE:
            if self._text_input:
                self._text_input = self._text_input[:-1]
            return True
        elif event.unicode and event.unicode.isprintable():
            self._text_input += event.unicode
            return True

        return True  # consume all keys while text active

    # ── Click handling ─────────────────────────────────────────

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        # Check button clicks first (no drag)
        if self._handle_button_clicks(mouse_x, mouse_y):
            self._drag_mode = 'none'
            return

        # Check palette clicks (no drag)
        if self._handle_mini_palette_click(mouse_x, mouse_y):
            self._drag_mode = 'none'
            return

        # Check picker (starts picker drag)
        tile_id = self._picker_tile_at(mouse_x, mouse_y)
        if tile_id >= 0:
            self._drag_mode = 'picker'
            self.picker_drag_start = tile_id
            self.picker_drag_end = tile_id
            return

        # Check canvas (starts canvas drag)
        px, py = self.canvas.screen_to_pixel(mouse_x, mouse_y, self._canvas_draw_x, self._canvas_draw_y)
        if px >= 0 and py >= 0:
            if self._psel_data is not None:
                self._commit_psel()
            self._drag_mode = 'canvas'
            self.push_undo()
            self._do_canvas_draw(px, py)
            return

        self._drag_mode = 'none'

    def _handle_button_clicks(self, mx: int, my: int) -> bool:
        """Check all toolbar buttons. Returns True if a button was clicked."""
        # Tool buttons (list of (rect, tool_id) tuples)
        for rect, tool_id in self.tool_btn_rects:
            if rect.collidepoint(mx, my):
                if self._text_active:
                    self._finalize_text()
                if tool_id == self.TOOL_EYEDROPPER and self.current_tool != self.TOOL_EYEDROPPER:
                    self._prev_tool = self.current_tool
                self.current_tool = tool_id
                # Activate text input immediately when Text tool is selected
                if tool_id == self.TOOL_TEXT:
                    self._text_active = True
                    self._text_input = ""
                    self._text_pos = None
                    self._text_snapshot = None
                return True

        # Size +/-
        if self.btn_size_minus and self.btn_size_minus.collidepoint(mx, my):
            self.tool_size = max(1, self.tool_size - 1)
            return True
        if self.btn_size_plus and self.btn_size_plus.collidepoint(mx, my):
            self.tool_size = min(8, self.tool_size + 1)
            return True

        # Font prev/next
        if self.btn_font_prev and self.btn_font_prev.collidepoint(mx, my):
            self._text_font_idx = (self._text_font_idx - 1) % len(self._TEXT_FONTS)
            return True
        if self.btn_font_next and self.btn_font_next.collidepoint(mx, my):
            self._text_font_idx = (self._text_font_idx + 1) % len(self._TEXT_FONTS)
            return True

        # Shift buttons
        if self.btn_shift_left and self.btn_shift_left.collidepoint(mx, my):
            self.shift_canvas(-1, 0)
            return True
        if self.btn_shift_right and self.btn_shift_right.collidepoint(mx, my):
            self.shift_canvas(1, 0)
            return True
        if self.btn_shift_up and self.btn_shift_up.collidepoint(mx, my):
            self.shift_canvas(0, -1)
            return True
        if self.btn_shift_down and self.btn_shift_down.collidepoint(mx, my):
            self.shift_canvas(0, 1)
            return True

        # Symmetry toggle buttons
        if self.btn_sym_v and self.btn_sym_v.collidepoint(mx, my):
            self.sym_v = not self.sym_v
            return True
        if self.btn_sym_h and self.btn_sym_h.collidepoint(mx, my):
            self.sym_h = not self.sym_h
            return True

        # Pixel selection buttons (below canvas)
        if hasattr(self, '_psel_btn_rects'):
            for i, rect in enumerate(self._psel_btn_rects):
                if rect.collidepoint(mx, my):
                    if i == 0:    # Copia
                        self.psel_copy()
                    elif i == 1:  # Incolla
                        self.psel_paste()
                    elif i == 2:  # Cancella
                        self.psel_delete()
                    return True

        # Tile operation buttons (below picker)
        tile_ops = [
            self.copy_tile,
            self.paste_tile,
            self.overlay_tile,
            self.swap_tiles,
            self.move_tile,
            self.clear_tile,
            self.flip_horizontal,
            self.flip_vertical,
            self.rotate_cw,
            self.outline_tile,
            self._import_image,
            lambda: (setattr(self, 'tiling_preview', not self.tiling_preview),
                     self.select_tile(self.selected_tile_id)),
        ]
        for i, rect in enumerate(self._tile_op_rects):
            if rect.collidepoint(mx, my):
                tile_ops[i]()
                return True

        # No remap checkbox
        if hasattr(self, '_no_remap_rect') and self._no_remap_rect.collidepoint(mx, my):
            self.no_remap = not self.no_remap
            return True

        return False

    def _handle_mini_palette_click(self, mouse_x: int, mouse_y: int) -> bool:
        pal_x = self._mini_pal_x
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = pal_x + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)

            if rect.collidepoint(mouse_x, mouse_y):
                self.current_color = i
                return True
        return False

    def _do_canvas_draw(self, pixel_x: int, pixel_y: int) -> None:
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
            self._stamp_brush(pixel_x, pixel_y, 0)
        elif self.current_tool in (self.TOOL_LINE, self.TOOL_RECT, self.TOOL_BOX):
            self._shape_start = (pixel_x, pixel_y)
            self._shape_snapshot = self.canvas.copy_data()
            return  # don't update tile yet
        elif self.current_tool == self.TOOL_TEXT:
            if self._text_active and self._text_input:
                # Place text definitively at mouse position
                self._render_text_on_canvas(
                    self._text_input, pixel_x, pixel_y, self.current_color)
                self.update_selected_tile()
                self.dirty = True
                # Reset for next text placement
                self._text_input = ""
            return
        elif self.current_tool in (self.TOOL_LIGHTEN, self.TOOL_DARKEN):
            lut = self._shade_lut_light if self.current_tool == self.TOOL_LIGHTEN else self._shade_lut_dark
            if lut is not None:
                self._shade_brush(pixel_x, pixel_y, lut)
        elif self.current_tool in (self.TOOL_GRAD_LIN, self.TOOL_GRAD_RAD):
            self._shape_start = (pixel_x, pixel_y)
            self._shape_snapshot = self.canvas.copy_data()
            return  # don't update tile yet
        elif self.current_tool == self.TOOL_DITHER:
            self._dither_brush(pixel_x, pixel_y, self.current_color, self.alt_color)

        self.update_selected_tile()
        self.dirty = True

    # ── Drag handling ──────────────────────────────────────────

    def handle_drag(self, mouse_x: int, mouse_y: int) -> None:
        if self._drag_mode == 'picker':
            tile_id = self._picker_tile_at(mouse_x, mouse_y)
            if tile_id >= 0:
                self.picker_drag_end = tile_id
        elif self._drag_mode == 'canvas':
            pixel_x, pixel_y = self.canvas.screen_to_pixel(mouse_x, mouse_y, self._canvas_draw_x, self._canvas_draw_y)
            if 0 <= pixel_x < self.canvas.width and 0 <= pixel_y < self.canvas.height:
                if self.current_tool in (self.TOOL_PENCIL, self.TOOL_ERASER):
                    color = self.current_color if self.current_tool == self.TOOL_PENCIL else 0
                    self._stamp_brush(pixel_x, pixel_y, color)
                    self.update_selected_tile()
                    self.dirty = True
                elif self.current_tool in (self.TOOL_LIGHTEN, self.TOOL_DARKEN):
                    lut = self._shade_lut_light if self.current_tool == self.TOOL_LIGHTEN else self._shade_lut_dark
                    if lut is not None:
                        self._shade_brush(pixel_x, pixel_y, lut)
                        self.update_selected_tile()
                        self.dirty = True
                elif self.current_tool == self.TOOL_DITHER:
                    self._dither_brush(pixel_x, pixel_y, self.current_color, self.alt_color)
                    self.update_selected_tile()
                    self.dirty = True
                elif self.current_tool in (self.TOOL_LINE, self.TOOL_RECT, self.TOOL_BOX):
                    if self._shape_start is not None and self._shape_snapshot is not None:
                        self.canvas.load_data(self._shape_snapshot)
                        self._draw_shape(self._shape_start[0], self._shape_start[1], pixel_x, pixel_y)
                elif self.current_tool in (self.TOOL_GRAD_LIN, self.TOOL_GRAD_RAD):
                    if self._shape_start is not None and self._shape_snapshot is not None:
                        self.canvas.load_data(self._shape_snapshot)
                        self._draw_gradient_preview(self._shape_start[0], self._shape_start[1], pixel_x, pixel_y)

    def handle_drag_end(self) -> None:
        if self._drag_mode == 'picker':
            self._finalize_picker_selection()
        elif self._drag_mode == 'canvas':
            if self._shape_start is not None:
                self.update_selected_tile()
                self.dirty = True
                self._shape_start = None
                self._shape_snapshot = None
        self._drag_mode = 'none'

    # ── Other ──────────────────────────────────────────────────

    # ── Right-click picker drag (tile reorder) ─────────────────

    def handle_right_click(self, mouse_x: int, mouse_y: int) -> None:
        """Start tile-reorder drag from picker (right mouse button).
        Shift held = copy block (no swap). Without shift = swap.
        Right-click on palette sets alt_color.
        Right-click on canvas starts pixel selection."""
        # Check palette first (alt color for gradients)
        if self.handle_right_palette_click(mouse_x, mouse_y):
            return
        # Check canvas: pixel selection
        px, py = self.canvas.screen_to_pixel(mouse_x, mouse_y, self._canvas_draw_x, self._canvas_draw_y)
        if 0 <= px < self.canvas.width and 0 <= py < self.canvas.height:
            self._right_drag_mode = 'canvas_psel'
            self._start_psel(px, py)
            return
        tile_id = self._picker_tile_at(mouse_x, mouse_y)
        if tile_id < 0:
            return
        self._right_drag_shift = bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)
        if self.multi_w > 1 or self.multi_h > 1:
            sel_ids = self._get_block_ids_at(self.selected_tile_id)
            if tile_id in sel_ids:
                # Block move mode: drag the whole multi-tile selection
                sel_top_row = self.selected_tile_id // 16
                sel_top_col = self.selected_tile_id % 16
                click_row = tile_id // 16
                click_col = tile_id % 16
                self._block_drag_offset_row = click_row - sel_top_row
                self._block_drag_offset_col = click_col - sel_top_col
                self._right_drag_mode = 'picker_block_move'
                self._remap_src = self.selected_tile_id
                self._remap_dst = self.selected_tile_id
                return
        # Single tile remap
        self._right_drag_mode = 'picker_remap'
        self._remap_src = tile_id
        self._remap_dst = tile_id

    def handle_right_drag(self, mouse_x: int, mouse_y: int) -> None:
        """Update remap destination during right-drag."""
        if self._right_drag_mode == 'canvas_psel':
            px, py = self.canvas.screen_to_pixel(mouse_x, mouse_y, self._canvas_draw_x, self._canvas_draw_y)
            px = max(0, min(self.canvas.width - 1, px))
            py = max(0, min(self.canvas.height - 1, py))
            self._update_psel_drag(px, py)
            return
        if self._right_drag_mode == 'picker_remap':
            tile_id = self._picker_tile_at(mouse_x, mouse_y)
            if tile_id >= 0:
                self._remap_dst = tile_id
        elif self._right_drag_mode == 'picker_block_move':
            tile_id = self._picker_tile_at(mouse_x, mouse_y)
            if tile_id >= 0:
                hover_row = tile_id // 16
                hover_col = tile_id % 16
                new_top_row = hover_row - self._block_drag_offset_row
                new_top_col = hover_col - self._block_drag_offset_col
                # Clamp so block stays within 16×16 picker
                new_top_row = max(0, min(16 - self.multi_h, new_top_row))
                new_top_col = max(0, min(16 - self.multi_w, new_top_col))
                self._remap_dst = new_top_row * 16 + new_top_col

    def handle_right_drag_end(self) -> None:
        """Commit tile swap/copy on right mouse button release.
        If shift was held at drag start, copy instead of swap."""
        if self._right_drag_mode == 'canvas_psel':
            self._finish_psel_drag()
            self._right_drag_mode = 'none'
            return

        shift = getattr(self, '_right_drag_shift', False)

        if self._right_drag_mode == 'picker_remap' and self._remap_src >= 0:
            src = self._remap_src
            dst = self._remap_dst
            if src != dst:
                self.push_undo()
                tile_a = RawTilesetFormat.get_tile(self.tileset_data, src)
                tile_b = RawTilesetFormat.get_tile(self.tileset_data, dst)
                if tile_a is not None and tile_b is not None:
                    RawTilesetFormat.set_tile(self.tileset_data, dst, tile_a.copy())
                    if not shift:
                        RawTilesetFormat.set_tile(self.tileset_data, src, tile_b.copy())
                    self._invalidate_tile_cache(src)
                    self._invalidate_tile_cache(dst)
                    if not shift:
                        if self.selected_tile_id == src:
                            self.selected_tile_id = dst
                        elif self.selected_tile_id == dst:
                            self.selected_tile_id = src
                    self.select_tile(self.selected_tile_id)
                    self.dirty = True
                    if not shift and self.on_tile_remap and not self.no_remap:
                        self.on_tile_remap([(src, dst), (dst, src)])
                    if shift:
                        print(f"✓ Tile #{src} copiata in #{dst}")
                    else:
                        print(f"✓ Tile #{src} ↔ #{dst} (drag)")

        elif self._right_drag_mode == 'picker_block_move':
            src_top = self._remap_src
            dst_top = self._remap_dst
            if src_top != dst_top:
                self.push_undo()
                src_row = src_top // 16
                src_col = src_top % 16
                dst_row = dst_top // 16
                dst_col = dst_top % 16
                # Read all tiles atomically before writing
                src_tiles = {}
                dst_tiles = {}
                for r in range(self.multi_h):
                    for c in range(self.multi_w):
                        si = (src_row + r) * 16 + (src_col + c)
                        di = (dst_row + r) * 16 + (dst_col + c)
                        if 0 <= si < 256 and 0 <= di < 256:
                            src_tiles[(r, c)] = RawTilesetFormat.get_tile(self.tileset_data, si)
                            if not shift:
                                dst_tiles[(r, c)] = RawTilesetFormat.get_tile(self.tileset_data, di)
                # Write tiles
                pairs = []
                for r in range(self.multi_h):
                    for c in range(self.multi_w):
                        si = (src_row + r) * 16 + (src_col + c)
                        di = (dst_row + r) * 16 + (dst_col + c)
                        if 0 <= si < 256 and 0 <= di < 256:
                            ts = src_tiles.get((r, c))
                            if ts is not None:
                                RawTilesetFormat.set_tile(self.tileset_data, di, ts.copy())
                            if not shift:
                                td = dst_tiles.get((r, c))
                                if td is not None:
                                    RawTilesetFormat.set_tile(self.tileset_data, si, td.copy())
                            self._invalidate_tile_cache(si)
                            self._invalidate_tile_cache(di)
                            if si != di and not shift:
                                pairs.append((si, di))
                                pairs.append((di, si))
                # Move selection to new position
                self.selected_tile_id = dst_top
                self.select_tile(dst_top)
                self.dirty = True
                if not shift and self.on_tile_remap and pairs and not self.no_remap:
                    self.on_tile_remap(pairs)
                if shift:
                    print(f"✓ Blocco {self.multi_w}x{self.multi_h} #{src_top} copiato in #{dst_top}")
                else:
                    print(f"✓ Blocco {self.multi_w}x{self.multi_h} #{src_top} ↔ #{dst_top} (drag)")

        self._right_drag_mode = 'none'
        self._remap_src = -1
        self._remap_dst = -1
        self._right_drag_shift = False

    def increment_color(self, delta: int) -> None:
        self.current_color = (self.current_color + delta) % 256

    def handle_key(self, event) -> bool:
        """Handle keyboard shortcuts. Returns True if consumed."""
        if event.key == pygame.K_r:
            self.rotate_cw()
            return True
        if event.key == pygame.K_ESCAPE and self._psel_rect is not None:
            self._commit_and_clear_psel()
            return True
        if event.key == pygame.K_DELETE and self._psel_rect is not None:
            self.psel_delete()
            return True
        mods = pygame.key.get_mods()
        if mods & pygame.KMOD_CTRL:
            if event.key == pygame.K_c and self._psel_rect is not None:
                self.psel_copy()
                return True
            if event.key == pygame.K_v and self._psel_clipboard is not None:
                self.psel_paste()
                return True
        return False

    def handle_right_palette_click(self, mouse_x: int, mouse_y: int) -> bool:
        """Right-click on palette sets alt_color (gradient end color). Returns True if consumed."""
        pal_x = self._mini_pal_x
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = pal_x + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
            if rect.collidepoint(mouse_x, mouse_y):
                self.alt_color = i
                return True
        return False
