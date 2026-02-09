"""Tilemap editor for level design with collision attributes"""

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

    # Tile attributes (original)
    TILE_SOLID = 0x01
    TILE_PLATFORM = 0x02
    TILE_DAMAGE = 0x04
    TILE_LADDER = 0x08
    # New attributes
    TILE_BACKGROUND = 0x10
    TILE_FOREGROUND = 0x20
    TILE_OBJECT = 0x40

    ATTRIBUTES = [
        ("Solid", TILE_SOLID),
        ("Platform", TILE_PLATFORM),
        ("Damage", TILE_DAMAGE),
        ("Ladder", TILE_LADDER),
        ("Background", TILE_BACKGROUND),
        ("Foreground", TILE_FOREGROUND),
        ("Object", TILE_OBJECT),
    ]

    # Editing modes
    MODE_PAINT = 0
    MODE_ATTRIBUTES = 1

    # Layout - Tile picker (16x16 grid, all 256 tiles)
    TILE_PICKER_X = 20
    TILE_PICKER_Y = 130
    TILE_PICKER_SWATCH = 18
    TILE_PICKER_SPACING = 1
    TILE_PICKER_COLS = 16
    TILE_PICKER_ROWS = 16

    # Attributes panel (below picker)
    ATTRS_X = 20
    ATTRS_Y = 450

    # Map viewport (right of picker)
    MAP_VIEW_X = 340
    MAP_VIEW_Y = 130
    MAP_VIEW_WIDTH = 900
    MAP_VIEW_HEIGHT = 280

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_TILE_BG = (20, 20, 20)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TEXT = (200, 200, 200)
    ATTR_COLORS = {
        TILE_SOLID: (150, 150, 150),
        TILE_PLATFORM: (0, 200, 0),
        TILE_DAMAGE: (220, 0, 0),
        TILE_LADDER: (200, 200, 0),
        TILE_BACKGROUND: (80, 80, 200),
        TILE_FOREGROUND: (200, 120, 0),
        TILE_OBJECT: (200, 0, 200),
    }

    def __init__(self, palette: VGAPalette, width: int = 1280, height: int = 720):
        """Initialize tilemap editor"""
        self.palette = palette
        self.width = width
        self.height = height

        # Tileset
        self.tileset_data = np.zeros((256, 256), dtype=np.uint8)
        self.selected_tile = 1

        # Tilemap data
        self.map_width = self.DEFAULT_WIDTH
        self.map_height = self.DEFAULT_HEIGHT
        self.tile_ids = np.zeros((self.map_height, self.map_width), dtype=np.uint8)
        self.attributes = np.zeros((self.map_height, self.map_width), dtype=np.uint8)

        # View
        self.camera_x = 0
        self.camera_y = 0
        self.zoom_level = 1.0
        self.ZOOM_MIN = 0.5
        self.ZOOM_MAX = 3.0
        self.ZOOM_STEP = 0.25

        # Editing mode
        self.edit_mode = self.MODE_PAINT
        self.selected_attribute = self.TILE_SOLID
        self.show_attributes = False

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

        # Font
        self.font_small = pygame.font.Font(None, 16)
        self.font_label = pygame.font.Font(None, 14)
        self.font_btn = pygame.font.Font(None, 18)

        # Dirty flag (unsaved changes)
        self.dirty = False

    def _invalidate_tile_cache(self):
        """Clear all cached tile surfaces"""
        self._tile_cache.clear()

    def _get_cached_tile(self, tile_id: int, zoom_level: float, palette_colors: list) -> Optional[pygame.Surface]:
        """Get a cached rendered tile at given zoom level."""
        zoomed_tile = int(self.TILE_SIZE * zoom_level)
        key = (tile_id, zoomed_tile)
        if key in self._tile_cache:
            return self._tile_cache[key]

        tile = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
        if tile is None:
            return None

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
        """Load tilemap from file"""
        data = TilemapFormat.load(filepath)
        if data is not None:
            self.map_width = data['width']
            self.map_height = data['height']
            self.tile_ids = data['layers'][0]['tile_ids'].copy()
            self.attributes = data['layers'][0]['attributes'].copy()
            self.current_map_file = filepath
            self.resize_w_text = str(self.map_width)
            self.resize_h_text = str(self.map_height)
            self._refresh_map_list()
            return True
        return False

    def save_map(self, filepath: str) -> bool:
        """Save tilemap to file"""
        layers = [{
            'tile_ids': self.tile_ids.copy(),
            'attributes': self.attributes.copy()
        }]
        result = TilemapFormat.save(filepath, self.map_width, self.map_height, layers)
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
        self.camera_x = 0
        self.camera_y = 0
        self.resize_w_text = str(width)
        self.resize_h_text = str(height)
        self.dirty = True

    def resize_map(self, new_width: int, new_height: int) -> None:
        """Resize map preserving existing data"""
        if new_width < 1 or new_height < 1 or new_width > 999 or new_height > 999:
            return

        new_tiles = np.zeros((new_height, new_width), dtype=np.uint8)
        new_attrs = np.zeros((new_height, new_width), dtype=np.uint8)

        # Copy existing data
        copy_h = min(self.map_height, new_height)
        copy_w = min(self.map_width, new_width)
        new_tiles[:copy_h, :copy_w] = self.tile_ids[:copy_h, :copy_w]
        new_attrs[:copy_h, :copy_w] = self.attributes[:copy_h, :copy_w]

        self.tile_ids = new_tiles
        self.attributes = new_attrs
        self.map_width = new_width
        self.map_height = new_height
        self.camera_x = min(self.camera_x, max(0, new_width - 1))
        self.camera_y = min(self.camera_y, max(0, new_height - 1))
        self.dirty = True
        print(f"✓ Mappa ridimensionata: {new_width}x{new_height}")

    def _refresh_map_list(self):
        """Refresh list of .map files in project directory"""
        if self.current_map_file:
            map_dir = Path(self.current_map_file).parent
            self.map_files = sorted([f.name for f in map_dir.glob('*.map')])

    def paint_tile(self, tile_x: int, tile_y: int, tile_id: int) -> bool:
        """Paint a tile on the map"""
        if not (0 <= tile_x < self.map_width and 0 <= tile_y < self.map_height):
            return False
        self.tile_ids[tile_y, tile_x] = tile_id
        self.dirty = True
        return True

    def toggle_attribute(self, tile_x: int, tile_y: int, attr: int) -> bool:
        """Toggle tile attribute"""
        if not (0 <= tile_x < self.map_width and 0 <= tile_y < self.map_height):
            return False
        self.attributes[tile_y, tile_x] ^= attr
        self.dirty = True
        return True

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tilemap editor"""
        # Check palette changes
        pal_id = id(palette_colors)
        if pal_id != self._cache_palette_id:
            self._invalidate_tile_cache()
            self._cache_palette_id = pal_id

        # Draw tile picker (all 256 tiles)
        self._render_tile_picker(surface, palette_colors)

        # Draw attributes panel (below picker)
        self._render_attributes_panel(surface)

        # Draw map viewport
        self._render_map_view(surface, palette_colors)

        # Draw bottom controls (mode, resize, map list)
        self._render_controls(surface)

    def _render_tile_picker(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tileset tile picker - all 256 tiles in 16x16 grid"""
        title = self.font_small.render("Tile Picker (256)", True, self.COLOR_TEXT)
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

        for tile_id in range(256):
            row = tile_id // cols
            col = tile_id % cols
            x = self.TILE_PICKER_X + col * (sw + sp)
            y = self.TILE_PICKER_Y + row * (sw + sp)

            cached = self._get_picker_tile(tile_id, palette_colors)
            if cached is not None:
                surface.blit(cached, (x, y))

            if tile_id == self.selected_tile:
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

            # Highlight selected attribute
            if attr == self.selected_attribute:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, checkbox_rect.inflate(2, 2), 1)

    def _render_map_view(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tilemap viewport with zoom support and tile cache"""
        zoomed_tile = int(self.TILE_SIZE * self.zoom_level)

        # Title with info
        mode_str = "Tile" if self.edit_mode == self.MODE_PAINT else "Attributi"
        title = self.font_small.render(
            f"Mappa: {self.map_width}x{self.map_height} | Zoom: {self.zoom_level:.1f}x | Modo: {mode_str} | Frecce: scroll | Rotella: zoom",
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

        # Calculate visible tiles
        tiles_x = int(self.MAP_VIEW_WIDTH / zoomed_tile) + 2
        tiles_y = int(self.MAP_VIEW_HEIGHT / zoomed_tile) + 2

        for screen_y in range(tiles_y):
            for screen_x in range(tiles_x):
                map_x = self.camera_x + screen_x
                map_y = self.camera_y + screen_y

                if not (0 <= map_x < self.map_width and 0 <= map_y < self.map_height):
                    continue

                tile_id = self.tile_ids[map_y, map_x]

                # Use cached tile surface
                tile_surface = self._get_cached_tile(tile_id, self.zoom_level, palette_colors)
                if tile_surface is not None:
                    screen_px = self.MAP_VIEW_X + screen_x * zoomed_tile
                    screen_py = self.MAP_VIEW_Y + screen_y * zoomed_tile
                    surface.blit(tile_surface, (screen_px, screen_py))

                    # Draw attribute overlay
                    if self.show_attributes and self.attributes[map_y, map_x] > 0:
                        attr_val = self.attributes[map_y, map_x]
                        # Draw colored border for each active attribute
                        for attr, color in self.ATTR_COLORS.items():
                            if attr_val & attr:
                                attr_surface = pygame.Surface((zoomed_tile, zoomed_tile), pygame.SRCALPHA)
                                pygame.draw.rect(attr_surface, (*color, 80), attr_surface.get_rect())
                                pygame.draw.rect(attr_surface, (*color, 180), attr_surface.get_rect(), 1)
                                surface.blit(attr_surface, (screen_px, screen_py))
                                break  # Show only the highest priority attribute overlay

        # Restore clip
        surface.set_clip(old_clip)

    def _render_controls(self, surface: pygame.Surface) -> None:
        """Render bottom control area: mode toggle, show attrs, resize, map list"""
        ctrl_y = self.MAP_VIEW_Y + self.MAP_VIEW_HEIGHT + 15

        # Mode toggle buttons
        mode_label = self.font_label.render("Modo:", True, self.COLOR_TEXT)
        surface.blit(mode_label, (self.MAP_VIEW_X, ctrl_y + 4))

        self.btn_mode_paint = pygame.Rect(self.MAP_VIEW_X + 45, ctrl_y, 70, 24)
        self.btn_mode_attrs = pygame.Rect(self.MAP_VIEW_X + 120, ctrl_y, 80, 24)

        for btn, label, mode in [
            (self.btn_mode_paint, "Tile", self.MODE_PAINT),
            (self.btn_mode_attrs, "Attributi", self.MODE_ATTRIBUTES),
        ]:
            active = self.edit_mode == mode
            bg = (100, 150, 255) if active else (60, 60, 60)
            pygame.draw.rect(surface, bg, btn)
            pygame.draw.rect(surface, (150, 150, 150), btn, 1)
            t = self.font_label.render(label, True, (255, 255, 255))
            surface.blit(t, t.get_rect(center=btn.center))

        # Show Attributes toggle
        self.btn_show_attrs = pygame.Rect(self.MAP_VIEW_X + 220, ctrl_y, 110, 24)
        bg = (150, 120, 60) if self.show_attributes else (70, 60, 50)
        pygame.draw.rect(surface, bg, self.btn_show_attrs)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_show_attrs, 1)
        label = "Mostra Attr" if not self.show_attributes else "Nascondi Attr"
        t = self.font_label.render(label, True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_show_attrs.center))

        # Resize section
        resize_x = self.MAP_VIEW_X + 370
        resize_label = self.font_label.render("Dimensioni:", True, self.COLOR_TEXT)
        surface.blit(resize_label, (resize_x, ctrl_y + 4))

        # Width field
        self.resize_w_rect = pygame.Rect(resize_x + 80, ctrl_y, 50, 24)
        w_bg = (60, 60, 80) if self.resize_editing == 0 else (50, 50, 50)
        pygame.draw.rect(surface, w_bg, self.resize_w_rect)
        border_c = (100, 150, 255) if self.resize_editing == 0 else (100, 100, 100)
        pygame.draw.rect(surface, border_c, self.resize_w_rect, 1)
        w_display = self.resize_w_text
        if self.resize_editing == 0:
            w_display += "|"
        t = self.font_label.render(w_display, True, (220, 220, 220))
        surface.blit(t, (self.resize_w_rect.x + 4, self.resize_w_rect.y + 6))

        x_label = self.font_label.render("x", True, self.COLOR_TEXT)
        surface.blit(x_label, (resize_x + 134, ctrl_y + 6))

        # Height field
        self.resize_h_rect = pygame.Rect(resize_x + 145, ctrl_y, 50, 24)
        h_bg = (60, 60, 80) if self.resize_editing == 1 else (50, 50, 50)
        pygame.draw.rect(surface, h_bg, self.resize_h_rect)
        border_c = (100, 150, 255) if self.resize_editing == 1 else (100, 100, 100)
        pygame.draw.rect(surface, border_c, self.resize_h_rect, 1)
        h_display = self.resize_h_text
        if self.resize_editing == 1:
            h_display += "|"
        t = self.font_label.render(h_display, True, (220, 220, 220))
        surface.blit(t, (self.resize_h_rect.x + 4, self.resize_h_rect.y + 6))

        # Resize button
        self.btn_resize = pygame.Rect(resize_x + 205, ctrl_y, 60, 24)
        pygame.draw.rect(surface, (80, 120, 80), self.btn_resize)
        pygame.draw.rect(surface, (150, 150, 150), self.btn_resize, 1)
        t = self.font_label.render("Resize", True, (255, 255, 255))
        surface.blit(t, t.get_rect(center=self.btn_resize.center))

        # Map selector
        map_y = ctrl_y + 32
        map_label = self.font_label.render("Mappe:", True, self.COLOR_TEXT)
        surface.blit(map_label, (self.MAP_VIEW_X, map_y + 4))

        self._map_btn_rects = []
        for i, mf in enumerate(self.map_files[:10]):
            bx = self.MAP_VIEW_X + 50 + i * 95
            btn = pygame.Rect(bx, map_y, 90, 22)
            self._map_btn_rects.append((btn, mf))

            is_current = (self.current_map_file and Path(self.current_map_file).name == mf)
            bg = (80, 100, 140) if is_current else (55, 55, 60)
            pygame.draw.rect(surface, bg, btn)
            pygame.draw.rect(surface, (120, 120, 120), btn, 1)
            t = self.font_label.render(mf, True, (220, 220, 220))
            surface.blit(t, t.get_rect(center=btn.center))

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse clicks"""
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
        """Handle tile picker clicks (16x16 grid, all 256 tiles)"""
        sw = self.TILE_PICKER_SWATCH
        sp = self.TILE_PICKER_SPACING
        cols = self.TILE_PICKER_COLS

        for tile_id in range(256):
            row = tile_id // cols
            col = tile_id % cols
            x = self.TILE_PICKER_X + col * (sw + sp)
            y = self.TILE_PICKER_Y + row * (sw + sp)
            rect = pygame.Rect(x, y, sw, sw)

            if rect.collidepoint(mouse_x, mouse_y):
                self.selected_tile = tile_id
                return

    def _handle_map_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle map viewport clicks (zoom-aware)"""
        rel_x = mouse_x - self.MAP_VIEW_X
        rel_y = mouse_y - self.MAP_VIEW_Y

        if not (0 <= rel_x < self.MAP_VIEW_WIDTH and 0 <= rel_y < self.MAP_VIEW_HEIGHT):
            return

        zoomed_tile = int(self.TILE_SIZE * self.zoom_level)
        screen_tile_x = rel_x // zoomed_tile
        screen_tile_y = rel_y // zoomed_tile

        map_tile_x = self.camera_x + screen_tile_x
        map_tile_y = self.camera_y + screen_tile_y

        if 0 <= map_tile_x < self.map_width and 0 <= map_tile_y < self.map_height:
            if self.edit_mode == self.MODE_PAINT:
                self.paint_tile(map_tile_x, map_tile_y, self.selected_tile)
            else:
                self.toggle_attribute(map_tile_x, map_tile_y, self.selected_attribute)

    def _handle_attribute_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle attribute panel clicks"""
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
            self.edit_mode = self.MODE_PAINT
            return
        if hasattr(self, 'btn_mode_attrs') and self.btn_mode_attrs.collidepoint(mouse_x, mouse_y):
            self.edit_mode = self.MODE_ATTRIBUTES
            self.show_attributes = True
            return

        # Show attrs toggle
        if hasattr(self, 'btn_show_attrs') and self.btn_show_attrs.collidepoint(mouse_x, mouse_y):
            self.show_attributes = not self.show_attributes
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
        """Handle mouse drag (painting)"""
        self._handle_map_click(mouse_x, mouse_y)

    def handle_scroll(self, direction: int) -> None:
        """Handle mouse wheel zoom"""
        if direction > 0:
            self.zoom_level = min(self.ZOOM_MAX, self.zoom_level + self.ZOOM_STEP)
        else:
            self.zoom_level = max(self.ZOOM_MIN, self.zoom_level - self.ZOOM_STEP)

    def handle_key(self, key: int) -> None:
        """Handle keyboard input"""
        # If editing resize fields
        if self.resize_editing >= 0:
            return  # handled by handle_key_event

        if key == pygame.K_LEFT:
            self.camera_x = max(0, self.camera_x - 1)
        elif key == pygame.K_RIGHT:
            self.camera_x = min(self.map_width - 1, self.camera_x + 1)
        elif key == pygame.K_UP:
            self.camera_y = max(0, self.camera_y - 1)
        elif key == pygame.K_DOWN:
            self.camera_y = min(self.map_height - 1, self.camera_y + 1)

    def handle_key_event(self, event) -> bool:
        """Handle full key event for text fields. Returns True if consumed."""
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
