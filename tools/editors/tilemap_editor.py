"""Tilemap editor for level design with collision attributes"""

import pygame
import sys
import numpy as np
from typing import Optional, Tuple, Dict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, RawTilesetFormat, TilemapFormat, VGAPalette


class TilemapEditor:
    """Tilemap editor with tile painting and attribute editing"""

    # Tilemap constants
    TILE_SIZE = 16
    DEFAULT_WIDTH = 64
    DEFAULT_HEIGHT = 12

    # Tile attributes
    TILE_SOLID = 0x01
    TILE_PLATFORM = 0x02
    TILE_DAMAGE = 0x04
    TILE_LADDER = 0x08

    ATTRIBUTES = [
        ("Solid", TILE_SOLID),
        ("Platform", TILE_PLATFORM),
        ("Damage", TILE_DAMAGE),
        ("Ladder", TILE_LADDER),
    ]

    # Layout
    TILE_PICKER_X = 20
    TILE_PICKER_Y = 130
    TILE_PICKER_SWATCH = 20
    TILE_PICKER_SPACING = 1

    MAP_VIEW_X = 210
    MAP_VIEW_Y = 130
    MAP_VIEW_WIDTH = 40 * 16  # 40 tiles wide
    MAP_VIEW_HEIGHT = 14 * 16  # 14 tiles tall

    ATTRS_X = 860
    ATTRS_Y = 130

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_TILE_BG = (20, 20, 20)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TEXT = (200, 200, 200)
    ATTR_COLORS = {
        TILE_SOLID: (100, 100, 100),
        TILE_PLATFORM: (0, 200, 0),
        TILE_DAMAGE: (200, 0, 0),
        TILE_LADDER: (200, 200, 0),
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
        self.selected_attribute = self.TILE_SOLID
        self.show_attributes = False

        # Font
        self.font_small = pygame.font.Font(None, 16)
        self.font_label = pygame.font.Font(None, 14)

        # Dirty flag (unsaved changes)
        self.dirty = False

        # Buttons (Toggle Attrs only)
        btn_y = self.MAP_VIEW_Y + self.MAP_VIEW_HEIGHT + 20
        self.button_toggle_attrs = pygame.Rect(20, btn_y, 120, 30)

    def load_tileset(self, filepath: str) -> bool:
        """Load tileset from file"""
        data = RawTilesetFormat.load(filepath)
        if data is not None:
            self.tileset_data = data.copy()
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
        return result

    def new_map(self, width: int = DEFAULT_WIDTH, height: int = DEFAULT_HEIGHT) -> None:
        """Create new map"""
        self.map_width = width
        self.map_height = height
        self.tile_ids = np.zeros((height, width), dtype=np.uint8)
        self.attributes = np.zeros((height, width), dtype=np.uint8)
        self.camera_x = 0
        self.camera_y = 0
        self.dirty = True

    def paint_tile(self, tile_x: int, tile_y: int, tile_id: int) -> bool:
        """Paint a tile on the map"""
        if not (0 <= tile_x < self.map_width and 0 <= tile_y < self.map_height):
            return False

        self.tile_ids[tile_y, tile_x] = tile_id
        self.dirty = True
        return True

    def set_attribute(self, tile_x: int, tile_y: int, attr: int, enabled: bool) -> bool:
        """Set/clear tile attribute"""
        if not (0 <= tile_x < self.map_width and 0 <= tile_y < self.map_height):
            return False

        if enabled:
            self.attributes[tile_y, tile_x] |= attr
        else:
            self.attributes[tile_y, tile_x] &= ~attr

        self.dirty = True
        return True

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tilemap editor"""
        # Draw tile picker
        self._render_tile_picker(surface, palette_colors)

        # Draw map viewport
        self._render_map_view(surface, palette_colors)

        # Draw attributes panel
        self._render_attributes_panel(surface)

        # Draw buttons
        self._render_buttons(surface)

    def _render_tile_picker(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tileset tile picker"""
        title = self.font_small.render("Tile Picker", True, self.COLOR_TEXT)
        surface.blit(title, (self.TILE_PICKER_X, self.TILE_PICKER_Y - 25))

        picker_width = (self.TILE_PICKER_SWATCH + self.TILE_PICKER_SPACING) * 8 + self.TILE_PICKER_SPACING
        picker_height = (self.TILE_PICKER_SWATCH + self.TILE_PICKER_SPACING) * 8 + self.TILE_PICKER_SPACING
        picker_rect = pygame.Rect(
            self.TILE_PICKER_X - 5,
            self.TILE_PICKER_Y - 5,
            picker_width + 10,
            picker_height + 10
        )
        pygame.draw.rect(surface, self.COLOR_TILE_BG, picker_rect)
        pygame.draw.rect(surface, (80, 80, 80), picker_rect, 2)

        # Draw first 64 tiles (8x8 grid)
        for tile_id in range(64):
            row = tile_id // 8
            col = tile_id % 8

            x = self.TILE_PICKER_X + col * (self.TILE_PICKER_SWATCH + self.TILE_PICKER_SPACING)
            y = self.TILE_PICKER_Y + row * (self.TILE_PICKER_SWATCH + self.TILE_PICKER_SPACING)

            # Get tile from tileset
            tile = RawTilesetFormat.get_tile(self.tileset_data, tile_id)
            if tile is not None:
                mini_surface = pygame.Surface((self.TILE_SIZE, self.TILE_SIZE))
                for ty in range(self.TILE_SIZE):
                    for tx in range(self.TILE_SIZE):
                        color_idx = tile[ty, tx]
                        if color_idx < len(palette_colors):
                            color = palette_colors[color_idx]
                            mini_surface.set_at((tx, ty), color)

                scaled = pygame.transform.scale(
                    mini_surface,
                    (self.TILE_PICKER_SWATCH, self.TILE_PICKER_SWATCH)
                )
                surface.blit(scaled, (x, y))

            # Highlight selected tile (outside, blinking)
            if tile_id == self.selected_tile:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                sel_rect = pygame.Rect(x, y, self.TILE_PICKER_SWATCH, self.TILE_PICKER_SWATCH)
                pygame.draw.rect(surface, sel_color, sel_rect.inflate(4, 4), 2)

    def _render_map_view(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render tilemap viewport with zoom support"""
        zoomed_tile = int(self.TILE_SIZE * self.zoom_level)

        # Title with zoom info
        title = self.font_small.render(
            f"Map: {self.map_width}x{self.map_height} tiles | Zoom: {self.zoom_level:.1f}x | Arrows: scroll | Wheel: zoom",
            True, self.COLOR_TEXT
        )
        surface.blit(title, (self.MAP_VIEW_X, self.MAP_VIEW_Y - 25))

        # Map background (clip area)
        map_rect = pygame.Rect(self.MAP_VIEW_X - 2, self.MAP_VIEW_Y - 2, self.MAP_VIEW_WIDTH + 4, self.MAP_VIEW_HEIGHT + 4)
        pygame.draw.rect(surface, self.COLOR_TILE_BG, map_rect)
        pygame.draw.rect(surface, (80, 80, 80), map_rect, 2)

        # Clip rendering to viewport
        clip_rect = pygame.Rect(self.MAP_VIEW_X, self.MAP_VIEW_Y, self.MAP_VIEW_WIDTH, self.MAP_VIEW_HEIGHT)
        old_clip = surface.get_clip()
        surface.set_clip(clip_rect)

        # Calculate visible tiles based on zoom
        tiles_x = int(self.MAP_VIEW_WIDTH / zoomed_tile) + 1
        tiles_y = int(self.MAP_VIEW_HEIGHT / zoomed_tile) + 1

        for screen_y in range(tiles_y):
            for screen_x in range(tiles_x):
                map_x = self.camera_x + screen_x
                map_y = self.camera_y + screen_y

                if not (0 <= map_x < self.map_width and 0 <= map_y < self.map_height):
                    continue

                tile_id = self.tile_ids[map_y, map_x]
                tile = RawTilesetFormat.get_tile(self.tileset_data, tile_id)

                if tile is not None:
                    tile_surface = pygame.Surface((self.TILE_SIZE, self.TILE_SIZE))
                    for ty in range(self.TILE_SIZE):
                        for tx in range(self.TILE_SIZE):
                            color_idx = tile[ty, tx]
                            if color_idx < len(palette_colors):
                                color = palette_colors[color_idx]
                                tile_surface.set_at((tx, ty), color)

                    # Scale tile to zoom level
                    if zoomed_tile != self.TILE_SIZE:
                        tile_surface = pygame.transform.scale(tile_surface, (zoomed_tile, zoomed_tile))

                    screen_px = self.MAP_VIEW_X + screen_x * zoomed_tile
                    screen_py = self.MAP_VIEW_Y + screen_y * zoomed_tile
                    surface.blit(tile_surface, (screen_px, screen_py))

                    # Draw attribute overlay
                    if self.show_attributes and self.attributes[map_y, map_x] > 0:
                        for attr, color in self.ATTR_COLORS.items():
                            if self.attributes[map_y, map_x] & attr:
                                attr_surface = pygame.Surface((zoomed_tile, zoomed_tile), pygame.SRCALPHA)
                                pygame.draw.rect(attr_surface, (*color, 100), attr_surface.get_rect(), 1)
                                surface.blit(attr_surface, (screen_px, screen_py))

        # Restore clip
        surface.set_clip(old_clip)

    def _render_attributes_panel(self, surface: pygame.Surface) -> None:
        """Render tile attributes editing panel"""
        title = self.font_small.render("Attributes", True, self.COLOR_TEXT)
        surface.blit(title, (self.ATTRS_X, self.ATTRS_Y - 25))

        for i, (name, attr) in enumerate(self.ATTRIBUTES):
            y = self.ATTRS_Y + i * 30

            # Checkbox rect
            checkbox_rect = pygame.Rect(self.ATTRS_X, y, 20, 20)
            pygame.draw.rect(surface, (60, 60, 60), checkbox_rect)
            pygame.draw.rect(surface, (100, 100, 100), checkbox_rect, 1)

            # Label
            label_text = self.font_label.render(name, True, self.COLOR_TEXT)
            surface.blit(label_text, (self.ATTRS_X + 30, y + 3))

            # Highlight selected attribute (outside, blinking)
            if attr == self.selected_attribute:
                sel_color = (255, 255, 255) if (pygame.time.get_ticks() // 300) % 2 == 0 else (0, 0, 0)
                pygame.draw.rect(surface, sel_color, checkbox_rect.inflate(4, 4), 2)

    def _render_buttons(self, surface: pygame.Surface) -> None:
        """Render control buttons"""
        buttons = [
            (self.button_toggle_attrs, "Show Attrs", (150, 100, 60)),
        ]

        for btn, label, color in buttons:
            pygame.draw.rect(surface, color, btn)
            pygame.draw.rect(surface, (150, 150, 150), btn, 2)

            text = self.font_label.render(label, True, (255, 255, 255))
            text_rect = text.get_rect(center=btn.center)
            surface.blit(text, text_rect)

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse clicks"""
        # Check tile picker
        self._handle_picker_click(mouse_x, mouse_y)

        # Check map view
        self._handle_map_click(mouse_x, mouse_y)

        # Check attribute buttons
        self._handle_attribute_click(mouse_x, mouse_y)

        # Check control buttons
        if self.button_toggle_attrs.collidepoint(mouse_x, mouse_y):
            self.show_attributes = not self.show_attributes
            print(f"Attributes: {'shown' if self.show_attributes else 'hidden'}")

    def _handle_picker_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle tile picker clicks"""
        for tile_id in range(64):
            row = tile_id // 8
            col = tile_id % 8

            x = self.TILE_PICKER_X + col * (self.TILE_PICKER_SWATCH + self.TILE_PICKER_SPACING)
            y = self.TILE_PICKER_Y + row * (self.TILE_PICKER_SWATCH + self.TILE_PICKER_SPACING)
            rect = pygame.Rect(x, y, self.TILE_PICKER_SWATCH, self.TILE_PICKER_SWATCH)

            if rect.collidepoint(mouse_x, mouse_y):
                self.selected_tile = tile_id
                print(f"✓ Selected tile {tile_id}")
                return

    def _handle_map_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle map viewport clicks (zoom-aware)"""
        rel_x = mouse_x - self.MAP_VIEW_X
        rel_y = mouse_y - self.MAP_VIEW_Y

        if not (0 <= rel_x < self.MAP_VIEW_WIDTH and 0 <= rel_y < self.MAP_VIEW_HEIGHT):
            return

        # Convert to tile coordinates using zoom
        zoomed_tile = int(self.TILE_SIZE * self.zoom_level)
        screen_tile_x = rel_x // zoomed_tile
        screen_tile_y = rel_y // zoomed_tile

        map_tile_x = self.camera_x + screen_tile_x
        map_tile_y = self.camera_y + screen_tile_y

        if 0 <= map_tile_x < self.map_width and 0 <= map_tile_y < self.map_height:
            self.paint_tile(map_tile_x, map_tile_y, self.selected_tile)

    def _handle_attribute_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle attribute panel clicks"""
        for i, (name, attr) in enumerate(self.ATTRIBUTES):
            y = self.ATTRS_Y + i * 30
            checkbox_rect = pygame.Rect(self.ATTRS_X, y, 20, 20)

            if checkbox_rect.collidepoint(mouse_x, mouse_y):
                self.selected_attribute = attr
                print(f"✓ Selected attribute: {name}")
                return

    def handle_drag(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse drag (painting)"""
        self._handle_map_click(mouse_x, mouse_y)

    def handle_scroll(self, direction: int) -> None:
        """Handle mouse wheel zoom (direction: 1=up/zoom in, -1=down/zoom out)"""
        if direction > 0:
            self.zoom_level = min(self.ZOOM_MAX, self.zoom_level + self.ZOOM_STEP)
        else:
            self.zoom_level = max(self.ZOOM_MIN, self.zoom_level - self.ZOOM_STEP)

    def handle_key(self, key: int) -> None:
        """Handle keyboard input for camera scrolling"""
        if key == pygame.K_LEFT:
            self.camera_x = max(0, self.camera_x - 1)
        elif key == pygame.K_RIGHT:
            self.camera_x = min(self.map_width - 1, self.camera_x + 1)
        elif key == pygame.K_UP:
            self.camera_y = max(0, self.camera_y - 1)
        elif key == pygame.K_DOWN:
            self.camera_y = min(self.map_height - 1, self.camera_y + 1)
