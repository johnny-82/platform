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
    CANVAS_ZOOM = 16

    # Mini palette (color picker)
    MINI_PAL_SWATCH = 10
    MINI_PAL_SPACING = 1
    MINI_PAL_COLS = 16
    MINI_PAL_ROWS = 16
    MINI_PAL_X = CANVAS_X + TILE_SIZE * CANVAS_ZOOM + 30  # right of canvas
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

        # Current tile and canvas
        self.selected_tile_id = 0
        self.canvas = DrawingCanvas(self.TILE_SIZE, self.TILE_SIZE, zoom=self.CANVAS_ZOOM)
        self.current_tool = self.TOOL_PENCIL
        self.current_color = 1  # Default to color 1

        # Multi-tile editing
        self.multi_w = 1  # columns (1-4)
        self.multi_h = 1  # rows (1-4)

        # Tile thumbnail cache: list of 256 scaled pygame.Surface (or None)
        self._tile_cache = [None] * self.TOTAL_TILES
        self._cache_palette_id = None  # track palette changes

        # Font
        self.font_small = pygame.font.Font(None, 16)
        self.font_label = pygame.font.Font(None, 14)
        self.font_btn = pygame.font.Font(None, 18)

        # Dirty flag (unsaved changes)
        self.dirty = False

    def _invalidate_tile_cache(self, tile_id: int = -1):
        """Invalidate tile cache. If tile_id=-1, invalidate all."""
        if tile_id < 0:
            self._tile_cache = [None] * self.TOTAL_TILES
        elif 0 <= tile_id < self.TOTAL_TILES:
            self._tile_cache[tile_id] = None

    def _get_cached_tile(self, tile_id: int, palette_colors: list) -> Optional[pygame.Surface]:
        """Get cached tile thumbnail, rendering it if needed."""
        if self._tile_cache[tile_id] is not None:
            return self._tile_cache[tile_id]

        tile = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
        if tile is None:
            return None

        # Render tile to 16x16 surface using numpy for speed
        mini_surface = pygame.Surface((self.TILE_SIZE, self.TILE_SIZE))
        for ty in range(self.TILE_SIZE):
            for tx in range(self.TILE_SIZE):
                color_idx = tile[ty, tx]
                if color_idx < len(palette_colors):
                    mini_surface.set_at((tx, ty), palette_colors[color_idx])

        # Scale to swatch size and cache
        scaled = pygame.transform.scale(mini_surface, (self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE))
        self._tile_cache[tile_id] = scaled
        return scaled

    def _get_multi_tile_ids(self) -> list:
        """Return 2D grid of tile IDs for current multi-tile selection"""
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

    def _calc_multi_zoom(self) -> int:
        """Calculate zoom for multi-tile canvas"""
        canvas_pw = self.TILE_SIZE * self.multi_w
        canvas_ph = self.TILE_SIZE * self.multi_h
        return max(1, 256 // max(canvas_pw, canvas_ph))

    def _load_multi_canvas(self):
        """Create and load composite canvas for multi-tile editing"""
        pw = self.TILE_SIZE * self.multi_w
        ph = self.TILE_SIZE * self.multi_h
        zoom = self._calc_multi_zoom()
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
        """Extract sub-blocks from composite canvas and save to tileset"""
        tile_ids = self._get_multi_tile_ids()
        for r, row in enumerate(tile_ids):
            for c, tid in enumerate(row):
                sub = self.canvas.pixel_data[
                    r * self.TILE_SIZE:(r + 1) * self.TILE_SIZE,
                    c * self.TILE_SIZE:(c + 1) * self.TILE_SIZE
                ].copy()
                RawTilesetFormat.set_tile(self.tileset_data, tid, sub)
                self._invalidate_tile_cache(tid)

    def load_tileset(self, filepath: str) -> bool:
        """Load tileset from file"""
        data = RawTilesetFormat.load(filepath)
        if data is not None:
            self.tileset_data = data.copy()
            self._invalidate_tile_cache()
            self.select_tile(0)
            return True
        return False

    def save_tileset(self, filepath: str) -> bool:
        """Save tileset to file"""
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
            self.canvas = DrawingCanvas(self.TILE_SIZE, self.TILE_SIZE, zoom=self.CANVAS_ZOOM)
            tile_data = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
            if tile_data is not None:
                self.canvas.load_data(tile_data)
        return True

    def update_selected_tile(self):
        """Save current canvas back to tileset"""
        if self.multi_w > 1 or self.multi_h > 1:
            self._save_multi_canvas()
        else:
            tile_data = self.canvas.copy_data()
            RawTilesetFormat.set_tile(self.tileset_data, self.selected_tile_id, tile_data)
            self._invalidate_tile_cache(self.selected_tile_id)

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        # Check if palette changed — invalidate all cache
        pal_id = id(palette_colors)
        if pal_id != self._cache_palette_id:
            self._invalidate_tile_cache()
            self._cache_palette_id = pal_id

        # Draw tile picker
        self._render_tile_picker(surface, palette_colors)

        # Draw canvas
        self._render_canvas(surface, palette_colors)

        # Draw toolbar
        self._render_toolbar(surface)

        # Draw mini palette
        self._render_mini_palette(surface, palette_colors)

    def _render_tile_picker(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tileset picker grid with cached thumbnails"""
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

        # Title
        title = self.font_small.render("Tileset Picker (16x16 = 256 tiles)", True, self.COLOR_TEXT)
        surface.blit(title, (self.PICKER_X, self.PICKER_Y - 25))

        # Compute multi-tile IDs once for highlighting
        multi_ids = set()
        for row_ids in self._get_multi_tile_ids():
            multi_ids.update(row_ids)

        # Draw tile swatches from cache
        for tile_id in range(self.TOTAL_TILES):
            row = tile_id // self.TILES_PER_ROW
            col = tile_id % self.TILES_PER_ROW

            x = self.PICKER_X + col * (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING)
            y = self.PICKER_Y + row * (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING)

            cached = self._get_cached_tile(tile_id, palette_colors)
            if cached is not None:
                surface.blit(cached, (x, y))

            # Highlight selected tile(s) in multi-tile block
            if tile_id in multi_ids:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

    def _render_canvas(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tile editing canvas"""
        # Title
        if self.multi_w > 1 or self.multi_h > 1:
            title_str = f"Tile Editor - {self.multi_w}x{self.multi_h} da #{self.selected_tile_id}"
        else:
            title_str = f"Tile Editor - Tile #{self.selected_tile_id:3d}"
        title = self.font_small.render(title_str, True, self.COLOR_TEXT)
        surface.blit(title, (self.CANVAS_X, self.CANVAS_Y - 25))

        # Render canvas
        zoom = self.canvas.zoom
        canvas_surface = self.canvas.render(palette_colors)
        if canvas_surface:
            canvas_rect = canvas_surface.get_rect(topleft=(self.CANVAS_X, self.CANVAS_Y))
            surface.blit(canvas_surface, canvas_rect)

            # Draw pixel grid
            grid_canvas = self.canvas.render_grid(canvas_surface, zoom, (100, 100, 100), 100)
            surface.blit(grid_canvas, canvas_rect)

            # Draw tile separation lines for multi-tile
            if self.multi_w > 1 or self.multi_h > 1:
                sep_surface = pygame.Surface(canvas_surface.get_size(), pygame.SRCALPHA)
                tile_px = self.TILE_SIZE * zoom
                for c in range(1, self.multi_w):
                    x = c * tile_px
                    pygame.draw.line(sep_surface, (255, 255, 0, 200), (x, 0), (x, canvas_surface.get_height()), 2)
                for r in range(1, self.multi_h):
                    y = r * tile_px
                    pygame.draw.line(sep_surface, (255, 255, 0, 200), (0, y), (canvas_surface.get_width(), y), 2)
                surface.blit(sep_surface, canvas_rect)

    def _render_mini_palette(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render mini color palette for color selection"""
        # Position right of canvas (dynamic based on multi-tile size)
        canvas_screen_w = self.canvas.width * self.canvas.zoom
        pal_x = self.CANVAS_X + canvas_screen_w + 30
        self._mini_pal_x = pal_x  # store for click handling

        # Title
        title = self.font_small.render(f"Color: {self.current_color}", True, self.COLOR_TEXT)
        surface.blit(title, (pal_x, self.MINI_PAL_Y - 25))

        # Background
        grid_w = self.MINI_PAL_COLS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        grid_h = self.MINI_PAL_ROWS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        bg_rect = pygame.Rect(pal_x - 3, self.MINI_PAL_Y - 3, grid_w + 6, grid_h + 6)
        pygame.draw.rect(surface, (20, 20, 20), bg_rect)
        pygame.draw.rect(surface, (80, 80, 80), bg_rect, 1)

        # Draw swatches
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = pal_x + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)

            if i < len(palette_colors):
                pygame.draw.rect(surface, palette_colors[i], (x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH))

            # Highlight selected
            if i == self.current_color:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

    def _render_toolbar(self, surface: pygame.Surface) -> None:
        """Render tool buttons and multi-tile controls"""
        toolbar_y = self.CANVAS_Y + 290

        # Multi-tile size controls
        mx = self.CANVAS_X
        my = toolbar_y + 10
        label = self.font_label.render("Multi-tile:", True, self.COLOR_TEXT)
        surface.blit(label, (mx, my))

        btn_sz = 20
        # W controls: [W: -] N [+]
        wl = self.font_label.render("W:", True, self.COLOR_TEXT)
        surface.blit(wl, (mx, my + 18))
        self.btn_w_minus = pygame.Rect(mx + 20, my + 16, btn_sz, btn_sz)
        self.btn_w_plus = pygame.Rect(mx + 65, my + 16, btn_sz, btn_sz)
        for btn, lbl in [(self.btn_w_minus, "-"), (self.btn_w_plus, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        wv = self.font_btn.render(str(self.multi_w), True, (255, 255, 255))
        surface.blit(wv, wv.get_rect(center=(mx + 52, my + 26)))

        # H controls: [H: -] N [+]
        hl = self.font_label.render("H:", True, self.COLOR_TEXT)
        surface.blit(hl, (mx + 100, my + 18))
        self.btn_h_minus = pygame.Rect(mx + 120, my + 16, btn_sz, btn_sz)
        self.btn_h_plus = pygame.Rect(mx + 165, my + 16, btn_sz, btn_sz)
        for btn, lbl in [(self.btn_h_minus, "-"), (self.btn_h_plus, "+")]:
            pygame.draw.rect(surface, (80, 80, 80), btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_btn.render(lbl, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))
        hv = self.font_btn.render(str(self.multi_h), True, (255, 255, 255))
        surface.blit(hv, hv.get_rect(center=(mx + 152, my + 26)))

        # Tool buttons
        tools_text = self.font_label.render("Tools:", True, self.COLOR_TEXT)
        surface.blit(tools_text, (self.CANVAS_X, toolbar_y + 50))

        for i, tool_name in enumerate(self.TOOLS):
            x = self.CANVAS_X + i * 100
            y = toolbar_y + 70
            rect = pygame.Rect(x, y, 90, 25)

            if i == self.current_tool:
                pygame.draw.rect(surface, (100, 150, 255), rect)
                pygame.draw.rect(surface, (200, 200, 200), rect, 2)
            else:
                pygame.draw.rect(surface, (60, 60, 60), rect)
                pygame.draw.rect(surface, (100, 100, 100), rect, 1)

            text = self.font_label.render(tool_name, True, (255, 255, 255))
            text_rect = text.get_rect(center=rect.center)
            surface.blit(text, text_rect)

        # Import image button
        self.btn_import_img = pygame.Rect(self.CANVAS_X, toolbar_y + 110, 120, 28)
        pygame.draw.rect(surface, (80, 100, 60), self.btn_import_img)
        pygame.draw.rect(surface, (120, 120, 120), self.btn_import_img, 1)
        t = self.font_btn.render("Importa IMG", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_import_img.center))

    def _import_image(self):
        """Import an image into the current tile(s)"""
        filepath = open_file_dialog("Importa immagine per tile")
        if not filepath:
            return

        # Get image dimensions to auto-size multi-tile grid
        try:
            surface = pygame.image.load(filepath)
            iw, ih = surface.get_size()
        except Exception as e:
            print(f"Errore caricamento: {e}")
            return

        new_w = min(4, max(1, (iw + self.TILE_SIZE - 1) // self.TILE_SIZE))
        new_h = min(4, max(1, (ih + self.TILE_SIZE - 1) // self.TILE_SIZE))

        # Auto-expand multi-tile grid if needed
        if new_w != self.multi_w or new_h != self.multi_h:
            self.multi_w = new_w
            self.multi_h = new_h
            self.select_tile(self.selected_tile_id)

        # Import at target size and quantize to palette
        tw = self.TILE_SIZE * self.multi_w
        th = self.TILE_SIZE * self.multi_h
        indexed = import_image(filepath, self.palette, target_w=tw, target_h=th)
        if indexed is None:
            return

        self.canvas.load_data(indexed)
        self.update_selected_tile()
        self.dirty = True
        print(f"Immagine importata ({self.multi_w}x{self.multi_h} tile)")

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse clicks"""
        # Check import button
        if hasattr(self, 'btn_import_img') and self.btn_import_img.collidepoint(mouse_x, mouse_y):
            self._import_image()
            return

        # Check multi-tile size buttons
        self._handle_multi_size_click(mouse_x, mouse_y)

        # Check mini palette clicks
        self._handle_mini_palette_click(mouse_x, mouse_y)

        # Check tile picker clicks
        self._handle_picker_click(mouse_x, mouse_y)

        # Check tool button clicks
        self._handle_tool_click(mouse_x, mouse_y)

        # Check canvas clicks
        self._handle_canvas_click(mouse_x, mouse_y)

    def _handle_multi_size_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle clicks on multi-tile W/H buttons"""
        if not hasattr(self, 'btn_w_minus'):
            return
        changed = False
        if self.btn_w_minus.collidepoint(mouse_x, mouse_y):
            self.multi_w = max(1, self.multi_w - 1)
            changed = True
        elif self.btn_w_plus.collidepoint(mouse_x, mouse_y):
            self.multi_w = min(4, self.multi_w + 1)
            changed = True
        elif self.btn_h_minus.collidepoint(mouse_x, mouse_y):
            self.multi_h = max(1, self.multi_h - 1)
            changed = True
        elif self.btn_h_plus.collidepoint(mouse_x, mouse_y):
            self.multi_h = min(4, self.multi_h + 1)
            changed = True
        if changed:
            self.select_tile(self.selected_tile_id)

    def _handle_mini_palette_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mini palette clicks"""
        pal_x = getattr(self, '_mini_pal_x', self.MINI_PAL_X)
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = pal_x + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)

            if rect.collidepoint(mouse_x, mouse_y):
                self.current_color = i
                return

    def _handle_picker_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle tileset picker clicks"""
        for tile_id in range(self.TOTAL_TILES):
            row = tile_id // self.TILES_PER_ROW
            col = tile_id % self.TILES_PER_ROW

            x = self.PICKER_X + col * (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING)
            y = self.PICKER_Y + row * (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING)
            rect = pygame.Rect(x, y, self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE)

            if rect.collidepoint(mouse_x, mouse_y):
                self.select_tile(tile_id)
                return

    def _handle_tool_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle tool button clicks"""
        toolbar_y = self.CANVAS_Y + 290 + 70

        for i in range(len(self.TOOLS)):
            x = self.CANVAS_X + i * 100
            rect = pygame.Rect(x, toolbar_y, 90, 25)

            if rect.collidepoint(mouse_x, mouse_y):
                self.current_tool = i
                return

    def _handle_canvas_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle canvas drawing clicks"""
        pixel_x, pixel_y = self.canvas.screen_to_pixel(mouse_x, mouse_y, self.CANVAS_X, self.CANVAS_Y)

        if pixel_x < 0 or pixel_y < 0:
            return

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

    def handle_drag(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse drag (for pencil/eraser)"""
        if self.current_tool in [self.TOOL_PENCIL, self.TOOL_ERASER]:
            pixel_x, pixel_y = self.canvas.screen_to_pixel(mouse_x, mouse_y, self.CANVAS_X, self.CANVAS_Y)

            if 0 <= pixel_x < self.canvas.width and 0 <= pixel_y < self.canvas.height:
                color = self.current_color if self.current_tool == self.TOOL_PENCIL else 0
                self.canvas.set_pixel(pixel_x, pixel_y, color)
                self.update_selected_tile()
                self.dirty = True

    def increment_color(self, delta: int) -> None:
        """Increment/decrement current color"""
        self.current_color = (self.current_color + delta) % 256

    def clear_tile(self) -> None:
        """Clear current tile(s)"""
        self.canvas.clear(0)
        self.update_selected_tile()
        self.dirty = True
