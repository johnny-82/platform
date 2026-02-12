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
    PICKER_X = 20
    PICKER_Y = 130
    PICKER_SWATCH_SIZE = 24
    PICKER_SPACING = 2
    PICKER_PADDING = 5

    CANVAS_X = 460
    CANVAS_Y = 130
    CANVAS_TARGET = 416  # target canvas size in pixels (matches picker)

    # Mini palette (color picker)
    MINI_PAL_SWATCH = 15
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

    TOOLS = ['Pencil', 'Fill', 'Eyedropper', 'Eraser']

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

        # Picker drag selection
        self.picker_drag_start = -1
        self.picker_drag_end = -1
        self._drag_mode = 'none'  # 'picker', 'canvas', 'none'

        # Clipboard for tile operations
        self.clipboard_tile = None  # numpy array or None
        self.clipboard_source_id = -1

        # Tile thumbnail cache
        self._tile_cache = [None] * self.TOTAL_TILES
        self._cache_palette_id = None

        # Dynamic layout positions (set in render)
        self._mini_pal_x = self.CANVAS_X + self.CANVAS_TARGET + 20
        self._tools_x = self._mini_pal_x + 257 + 10

        # Font
        self.font_small = pygame.font.Font(None, 16)
        self.font_label = pygame.font.Font(None, 14)
        self.font_btn = pygame.font.Font(None, 18)

        # Button rects (set in render)
        self.tool_btn_rects = []
        self.btn_copy = None
        self.btn_paste = None
        self.btn_swap = None
        self.btn_move = None
        self.btn_clear = None
        self.btn_import_img = None
        self.btn_tiling = None

        # Dirty flag
        self.dirty = False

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
        tile_data = RawTilesetFormat.get_tile(self.tileset_data, self.selected_tile_id)
        if tile_data is not None:
            self.clipboard_tile = tile_data.copy()
            self.clipboard_source_id = self.selected_tile_id
            print(f"✓ Tile #{self.selected_tile_id} copiata")

    def paste_tile(self):
        if self.clipboard_tile is None:
            return
        RawTilesetFormat.set_tile(self.tileset_data, self.selected_tile_id, self.clipboard_tile.copy())
        self._invalidate_tile_cache(self.selected_tile_id)
        self.select_tile(self.selected_tile_id)
        self.dirty = True
        print(f"✓ Tile incollata in #{self.selected_tile_id}")

    def swap_tiles(self):
        if self.clipboard_tile is None or self.clipboard_source_id < 0:
            return
        if self.clipboard_source_id == self.selected_tile_id:
            return
        current = RawTilesetFormat.get_tile(self.tileset_data, self.selected_tile_id)
        if current is None:
            return
        RawTilesetFormat.set_tile(self.tileset_data, self.selected_tile_id, self.clipboard_tile.copy())
        RawTilesetFormat.set_tile(self.tileset_data, self.clipboard_source_id, current.copy())
        self._invalidate_tile_cache(self.selected_tile_id)
        self._invalidate_tile_cache(self.clipboard_source_id)
        self.clipboard_tile = current.copy()
        src = self.clipboard_source_id
        self.clipboard_source_id = self.selected_tile_id
        self.select_tile(self.selected_tile_id)
        self.dirty = True
        print(f"✓ Tile #{self.selected_tile_id} scambiata con #{src}")

    def move_tile(self):
        if self.clipboard_tile is None or self.clipboard_source_id < 0:
            return
        if self.clipboard_source_id == self.selected_tile_id:
            return
        RawTilesetFormat.set_tile(self.tileset_data, self.selected_tile_id, self.clipboard_tile.copy())
        empty = np.zeros((self.TILE_SIZE, self.TILE_SIZE), dtype=np.uint8)
        RawTilesetFormat.set_tile(self.tileset_data, self.clipboard_source_id, empty)
        self._invalidate_tile_cache(self.selected_tile_id)
        self._invalidate_tile_cache(self.clipboard_source_id)
        src = self.clipboard_source_id
        self.clipboard_tile = None
        self.clipboard_source_id = -1
        self.select_tile(self.selected_tile_id)
        self.dirty = True
        print(f"✓ Tile #{src} spostata in #{self.selected_tile_id}")

    def clear_tile(self) -> None:
        self.canvas.clear(0)
        self.update_selected_tile()
        self.dirty = True

    # ── Rendering ──────────────────────────────────────────────

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        pal_id = id(palette_colors)
        if pal_id != self._cache_palette_id:
            self._invalidate_tile_cache()
            self._cache_palette_id = pal_id

        self._render_tile_picker(surface, palette_colors)
        self._render_canvas(surface, palette_colors)
        self._render_mini_palette(surface, palette_colors)
        self._render_toolbar(surface)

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

        self._tools_x = pal_x + grid_w + 10

        # Title
        title = self.font_small.render(f"Color: {self.current_color}", True, self.COLOR_TEXT)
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

            if i == self.current_color:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

    def _render_toolbar(self, surface: pygame.Surface) -> None:
        """Render tools column to the right of the palette"""
        tx = self._tools_x
        btn_w = 100
        btn_h = 25
        gap = 5

        # ── Drawing tools ──
        label = self.font_label.render("Tools:", True, self.COLOR_TEXT)
        surface.blit(label, (tx, self.CANVAS_Y))

        self.tool_btn_rects = []
        for i, tool_name in enumerate(self.TOOLS):
            y = self.CANVAS_Y + 18 + i * (btn_h + gap)
            rect = pygame.Rect(tx, y, btn_w, btn_h)
            self.tool_btn_rects.append(rect)

            if i == self.current_tool:
                pygame.draw.rect(surface, (100, 150, 255), rect)
                pygame.draw.rect(surface, (200, 200, 200), rect, 2)
            else:
                pygame.draw.rect(surface, (60, 60, 60), rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)

            text = self.font_label.render(tool_name, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=rect.center))

        # ── Current color ──
        color_y = self.CANVAS_Y + 18 + len(self.TOOLS) * (btn_h + gap) + 12
        color_text = self.font_label.render(f"Color: {self.current_color}", True, self.COLOR_TEXT)
        surface.blit(color_text, (tx, color_y))

        if self.current_color < len(self.palette.colors):
            pc = self.palette.get_pygame_color(self.current_color)
            if pc:
                cr = pygame.Rect(tx + 60, color_y, 20, 16)
                pygame.draw.rect(surface, pc, cr)
                pygame.draw.rect(surface, (200, 200, 200), cr, 1)

        # ── Tile operations ──
        ops_y = color_y + 30
        ops_label = self.font_label.render("Tile:", True, self.COLOR_TEXT)
        surface.blit(ops_label, (tx, ops_y))

        # Clipboard status
        if self.clipboard_tile is not None:
            clip_text = self.font_label.render(f"Clip: #{self.clipboard_source_id}", True, (200, 200, 100))
        else:
            clip_text = self.font_label.render("Clip: ---", True, (100, 100, 100))
        surface.blit(clip_text, (tx + 35, ops_y))

        op_buttons = [
            ("Copia", (60, 100, 60)),
            ("Incolla", (60, 80, 120)),
            ("Scambia", (120, 100, 60)),
            ("Sposta", (100, 80, 60)),
        ]
        op_rects = []
        for i, (op_label, color) in enumerate(op_buttons):
            y = ops_y + 18 + i * (btn_h + gap)
            rect = pygame.Rect(tx, y, btn_w, btn_h)
            op_rects.append(rect)

            # Dim buttons that need clipboard
            has_clip = self.clipboard_tile is not None
            if i > 0 and not has_clip:
                pygame.draw.rect(surface, (45, 45, 45), rect)
                pygame.draw.rect(surface, (70, 70, 70), rect, 1)
                t = self.font_label.render(op_label, True, (90, 90, 90))
            else:
                pygame.draw.rect(surface, color, rect)
                pygame.draw.rect(surface, (120, 120, 120), rect, 1)
                t = self.font_label.render(op_label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=rect.center))

        self.btn_copy, self.btn_paste, self.btn_swap, self.btn_move = op_rects

        # ── Clear and Import ──
        extra_y = ops_y + 18 + len(op_buttons) * (btn_h + gap) + 10

        self.btn_clear = pygame.Rect(tx, extra_y, btn_w, btn_h)
        pygame.draw.rect(surface, (120, 60, 60), self.btn_clear)
        pygame.draw.rect(surface, (120, 120, 120), self.btn_clear, 1)
        t = self.font_label.render("Cancella", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_clear.center))

        self.btn_import_img = pygame.Rect(tx, extra_y + btn_h + gap + 5, btn_w, btn_h + 3)
        pygame.draw.rect(surface, (80, 100, 60), self.btn_import_img)
        pygame.draw.rect(surface, (120, 120, 120), self.btn_import_img, 1)
        t = self.font_btn.render("Importa IMG", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_import_img.center))

        # Tiling preview toggle
        tiling_y = extra_y + (btn_h + gap) * 2 + 10
        self.btn_tiling = pygame.Rect(tx, tiling_y, btn_w, btn_h)
        bg = (60, 140, 140) if self.tiling_preview else (60, 60, 60)
        pygame.draw.rect(surface, bg, self.btn_tiling)
        pygame.draw.rect(surface, (120, 120, 120), self.btn_tiling, 1)
        t = self.font_label.render("Tiling", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_tiling.center))

    # ── Image import ───────────────────────────────────────────

    def _import_image(self):
        filepath = open_file_dialog("Importa immagine per tile")
        if not filepath:
            return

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
            self._drag_mode = 'canvas'
            self._do_canvas_draw(px, py)
            return

        self._drag_mode = 'none'

    def _handle_button_clicks(self, mx: int, my: int) -> bool:
        """Check all toolbar buttons. Returns True if a button was clicked."""
        # Tool buttons
        for i, rect in enumerate(self.tool_btn_rects):
            if rect.collidepoint(mx, my):
                self.current_tool = i
                return True

        # Tile operations
        if self.btn_copy and self.btn_copy.collidepoint(mx, my):
            self.copy_tile()
            return True
        if self.btn_paste and self.btn_paste.collidepoint(mx, my):
            self.paste_tile()
            return True
        if self.btn_swap and self.btn_swap.collidepoint(mx, my):
            self.swap_tiles()
            return True
        if self.btn_move and self.btn_move.collidepoint(mx, my):
            self.move_tile()
            return True
        if self.btn_clear and self.btn_clear.collidepoint(mx, my):
            self.clear_tile()
            return True
        if self.btn_import_img and self.btn_import_img.collidepoint(mx, my):
            self._import_image()
            return True
        if self.btn_tiling and self.btn_tiling.collidepoint(mx, my):
            self.tiling_preview = not self.tiling_preview
            self.select_tile(self.selected_tile_id)  # rebuild canvas with new zoom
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
        if self.current_tool == self.TOOL_PENCIL:
            self.canvas.set_pixel(pixel_x, pixel_y, self.current_color)
        elif self.current_tool == self.TOOL_FILL:
            self.canvas.fill(pixel_x, pixel_y, self.current_color)
        elif self.current_tool == self.TOOL_EYEDROPPER:
            color = self.canvas.get_pixel(pixel_x, pixel_y)
            if color >= 0:
                self.current_color = color
        elif self.current_tool == self.TOOL_ERASER:
            self.canvas.set_pixel(pixel_x, pixel_y, 0)

        self.update_selected_tile()
        self.dirty = True

    # ── Drag handling ──────────────────────────────────────────

    def handle_drag(self, mouse_x: int, mouse_y: int) -> None:
        if self._drag_mode == 'picker':
            tile_id = self._picker_tile_at(mouse_x, mouse_y)
            if tile_id >= 0:
                self.picker_drag_end = tile_id
        elif self._drag_mode == 'canvas':
            if self.current_tool in [self.TOOL_PENCIL, self.TOOL_ERASER]:
                pixel_x, pixel_y = self.canvas.screen_to_pixel(mouse_x, mouse_y, self._canvas_draw_x, self._canvas_draw_y)
                if 0 <= pixel_x < self.canvas.width and 0 <= pixel_y < self.canvas.height:
                    color = self.current_color if self.current_tool == self.TOOL_PENCIL else 0
                    self.canvas.set_pixel(pixel_x, pixel_y, color)
                    self.update_selected_tile()
                    self.dirty = True

    def handle_drag_end(self) -> None:
        if self._drag_mode == 'picker':
            self._finalize_picker_selection()
        self._drag_mode = 'none'

    # ── Other ──────────────────────────────────────────────────

    def increment_color(self, delta: int) -> None:
        self.current_color = (self.current_color + delta) % 256
