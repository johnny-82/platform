"""Tile editor for 16x16 tiles organized in 256x256 tileset"""

import pygame
import sys
import numpy as np
from typing import Optional, Tuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, RawTilesetFormat, VGAPalette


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

        # Tile thumbnail cache: list of 256 scaled pygame.Surface (or None)
        self._tile_cache = [None] * self.TOTAL_TILES
        self._cache_palette_id = None  # track palette changes

        # Font
        self.font_small = pygame.font.Font(None, 16)
        self.font_label = pygame.font.Font(None, 14)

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
        tile_data = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
        if tile_data is not None:
            self.canvas.load_data(tile_data)
        return True

    def update_selected_tile(self):
        """Save current canvas back to tileset"""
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

        # Draw tile swatches from cache
        for tile_id in range(self.TOTAL_TILES):
            row = tile_id // self.TILES_PER_ROW
            col = tile_id % self.TILES_PER_ROW

            x = self.PICKER_X + col * (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING)
            y = self.PICKER_Y + row * (self.PICKER_SWATCH_SIZE + self.PICKER_SPACING)

            cached = self._get_cached_tile(tile_id, palette_colors)
            if cached is not None:
                surface.blit(cached, (x, y))

            # Highlight selected tile
            if tile_id == self.selected_tile_id:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.PICKER_SWATCH_SIZE, self.PICKER_SWATCH_SIZE)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

    def _render_canvas(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tile editing canvas"""
        # Title
        title = self.font_small.render(f"Tile Editor - Tile #{self.selected_tile_id:3d}", True, self.COLOR_TEXT)
        surface.blit(title, (self.CANVAS_X, self.CANVAS_Y - 25))

        # Render canvas
        canvas_surface = self.canvas.render(palette_colors)
        if canvas_surface:
            canvas_rect = canvas_surface.get_rect(topleft=(self.CANVAS_X, self.CANVAS_Y))
            surface.blit(canvas_surface, canvas_rect)

            # Draw grid on canvas
            grid_canvas = self.canvas.render_grid(canvas_surface, self.CANVAS_ZOOM, (100, 100, 100), 100)
            surface.blit(grid_canvas, canvas_rect)

    def _render_mini_palette(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render mini color palette for color selection"""
        # Title
        title = self.font_small.render(f"Color: {self.current_color}", True, self.COLOR_TEXT)
        surface.blit(title, (self.MINI_PAL_X, self.MINI_PAL_Y - 25))

        # Background
        grid_w = self.MINI_PAL_COLS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        grid_h = self.MINI_PAL_ROWS * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING) + self.MINI_PAL_SPACING
        bg_rect = pygame.Rect(self.MINI_PAL_X - 3, self.MINI_PAL_Y - 3, grid_w + 6, grid_h + 6)
        pygame.draw.rect(surface, (20, 20, 20), bg_rect)
        pygame.draw.rect(surface, (80, 80, 80), bg_rect, 1)

        # Draw swatches
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = self.MINI_PAL_X + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
            y = self.MINI_PAL_Y + row * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)

            if i < len(palette_colors):
                pygame.draw.rect(surface, palette_colors[i], (x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH))

            # Highlight selected
            if i == self.current_color:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.MINI_PAL_SWATCH, self.MINI_PAL_SWATCH)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(2, 2), 1)

    def _render_toolbar(self, surface: pygame.Surface) -> None:
        """Render tool buttons"""
        toolbar_y = self.CANVAS_Y + 290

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

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse clicks"""
        # Check mini palette clicks
        self._handle_mini_palette_click(mouse_x, mouse_y)

        # Check tile picker clicks
        self._handle_picker_click(mouse_x, mouse_y)

        # Check tool button clicks
        self._handle_tool_click(mouse_x, mouse_y)

        # Check canvas clicks
        self._handle_canvas_click(mouse_x, mouse_y)

    def _handle_mini_palette_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mini palette clicks"""
        for i in range(256):
            row = i // self.MINI_PAL_COLS
            col = i % self.MINI_PAL_COLS
            x = self.MINI_PAL_X + col * (self.MINI_PAL_SWATCH + self.MINI_PAL_SPACING)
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

            if 0 <= pixel_x < self.TILE_SIZE and 0 <= pixel_y < self.TILE_SIZE:
                color = self.current_color if self.current_tool == self.TOOL_PENCIL else 0
                self.canvas.set_pixel(pixel_x, pixel_y, color)
                self.update_selected_tile()
                self.dirty = True

    def increment_color(self, delta: int) -> None:
        """Increment/decrement current color"""
        self.current_color = (self.current_color + delta) % 256

    def clear_tile(self) -> None:
        """Clear current tile"""
        self.canvas.clear(0)
        self.update_selected_tile()
        self.dirty = True
