"""Palette editor for 256-color VGA palettes"""

import pygame
import sys
from typing import Optional, Tuple
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))
from core import VGAPalette


class PaletteEditor:
    """256-color VGA palette editor with color picker"""

    # Layout constants
    GRID_COLS = 16
    GRID_ROWS = 16
    SWATCH_SIZE = 24
    GRID_PADDING = 10
    SPACING = 2

    # RGB Slider constants
    SLIDER_WIDTH = 200
    SLIDER_HEIGHT = 20
    SLIDER_Y_SPACING = 30

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_GRID_BG = (20, 20, 20)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TRANSPARENT = (255, 0, 255)
    COLOR_TEXT = (200, 200, 200)

    def __init__(self, palette: VGAPalette, width: int = 1280, height: int = 720):
        """
        Initialize palette editor

        Args:
            palette: VGAPalette instance to edit
            width: Editor width
            height: Editor height
        """
        self.palette = palette
        self.width = width
        self.height = height
        self.selected_index = 0
        self.dragging_slider = -1  # -1=none, 0=R, 1=G, 2=B

        # Layout
        self.grid_x = self.GRID_PADDING
        self.grid_y = self.GRID_PADDING

        # Color picker sliders (RGB)
        self.slider_x = self.grid_x + (self.SWATCH_SIZE + self.SPACING) * self.GRID_COLS + 30
        self.slider_y = self.grid_y + 20

        # Preview and buttons
        self.preview_x = self.slider_x
        self.preview_y = self.slider_y + 150
        self.preview_size = 80

        # Font
        self.font_small = pygame.font.Font(None, 16)
        self.font_label = pygame.font.Font(None, 14)

        # Load/Save buttons
        self.button_load = pygame.Rect(self.slider_x, self.preview_y + 120, 90, 30)
        self.button_save = pygame.Rect(self.slider_x + 100, self.preview_y + 120, 90, 30)

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """
        Render palette editor

        Args:
            surface: pygame.Surface to render to
            palette_colors: List of 256 RGB tuples (0-255)
        """
        # Draw grid background
        grid_width = (self.SWATCH_SIZE + self.SPACING) * self.GRID_COLS + self.SPACING
        grid_height = (self.SWATCH_SIZE + self.SPACING) * self.GRID_ROWS + self.SPACING
        grid_rect = pygame.Rect(self.grid_x - 5, self.grid_y - 5, grid_width + 10, grid_height + 10)
        pygame.draw.rect(surface, self.COLOR_GRID_BG, grid_rect)
        pygame.draw.rect(surface, (80, 80, 80), grid_rect, 2)

        # Draw color swatches
        for i in range(self.palette.PALETTE_SIZE):
            row = i // self.GRID_COLS
            col = i % self.GRID_COLS

            x = self.grid_x + col * (self.SWATCH_SIZE + self.SPACING)
            y = self.grid_y + row * (self.SWATCH_SIZE + self.SPACING)

            rect = pygame.Rect(x, y, self.SWATCH_SIZE, self.SWATCH_SIZE)

            # Draw color swatch
            if i < len(palette_colors):
                color = palette_colors[i]
                pygame.draw.rect(surface, color, rect)
            else:
                pygame.draw.rect(surface, (0, 0, 0), rect)

            # Highlight selected color
            if i == self.selected_index:
                pygame.draw.rect(surface, self.COLOR_SELECTED, rect, 3)

            # Mark transparency index
            if i == self.palette.transparency_index:
                pygame.draw.line(surface, self.COLOR_TRANSPARENT, rect.topleft, rect.bottomright, 2)
                pygame.draw.line(surface, self.COLOR_TRANSPARENT, rect.topright, rect.bottomleft, 2)

        # Draw color picker section
        self._render_color_picker(surface, palette_colors)

        # Draw preview
        self._render_preview(surface, palette_colors)

        # Draw buttons
        self._render_buttons(surface)

    def _render_color_picker(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render RGB color picker sliders"""
        if self.selected_index >= len(palette_colors):
            return

        r, g, b = self.palette.get_color(self.selected_index)

        # Title
        title = self.font_small.render(f"Color #{self.selected_index:3d} (0xFF: transparent)", True, self.COLOR_TEXT)
        surface.blit(title, (self.slider_x, self.slider_y - 25))

        # RGB Sliders
        colors_rgb = [
            ("Red", r, (255, 100, 100)),
            ("Green", g, (100, 255, 100)),
            ("Blue", b, (100, 100, 255)),
        ]

        for i, (label, value, color) in enumerate(colors_rgb):
            y = self.slider_y + i * self.SLIDER_Y_SPACING

            # Label
            label_text = self.font_label.render(f"{label}: {value:2d}", True, self.COLOR_TEXT)
            surface.blit(label_text, (self.slider_x, y))

            # Slider background
            slider_rect = pygame.Rect(self.slider_x + 70, y + 2, self.SLIDER_WIDTH, self.SLIDER_HEIGHT - 5)
            pygame.draw.rect(surface, (30, 30, 30), slider_rect)
            pygame.draw.rect(surface, (100, 100, 100), slider_rect, 1)

            # Slider fill (based on value 0-63)
            fill_width = (value / self.palette.MAX_VALUE) * self.SLIDER_WIDTH
            fill_rect = pygame.Rect(slider_rect.x, slider_rect.y, fill_width, slider_rect.height)
            pygame.draw.rect(surface, color, fill_rect)

            # Slider knob
            knob_x = slider_rect.x + fill_width
            knob_rect = pygame.Rect(knob_x - 5, y - 2, 10, self.SLIDER_HEIGHT)
            pygame.draw.rect(surface, color, knob_rect)
            pygame.draw.rect(surface, (255, 255, 255), knob_rect, 1)

    def _render_preview(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render color preview box"""
        if self.selected_index >= len(palette_colors):
            return

        # Preview label
        label = self.font_small.render("Preview:", True, self.COLOR_TEXT)
        surface.blit(label, (self.preview_x, self.preview_y - 25))

        # Preview box
        color = palette_colors[self.selected_index]
        preview_rect = pygame.Rect(self.preview_x, self.preview_y, self.preview_size, self.preview_size)
        pygame.draw.rect(surface, color, preview_rect)
        pygame.draw.rect(surface, (100, 100, 100), preview_rect, 2)

    def _render_buttons(self, surface: pygame.Surface) -> None:
        """Render Load/Save buttons"""
        # Load button
        pygame.draw.rect(surface, (60, 100, 150), self.button_load)
        pygame.draw.rect(surface, (150, 150, 150), self.button_load, 2)
        load_text = self.font_label.render("Load", True, (255, 255, 255))
        load_rect = load_text.get_rect(center=self.button_load.center)
        surface.blit(load_text, load_rect)

        # Save button
        pygame.draw.rect(surface, (100, 150, 60), self.button_save)
        pygame.draw.rect(surface, (150, 150, 150), self.button_save, 2)
        save_text = self.font_label.render("Save", True, (255, 255, 255))
        save_rect = save_text.get_rect(center=self.button_save.center)
        surface.blit(save_text, save_rect)

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        """
        Handle mouse click events

        Args:
            mouse_x, mouse_y: Mouse coordinates
        """
        # Check color grid clicks
        for i in range(self.palette.PALETTE_SIZE):
            row = i // self.GRID_COLS
            col = i % self.GRID_COLS

            x = self.grid_x + col * (self.SWATCH_SIZE + self.SPACING)
            y = self.grid_y + row * (self.SWATCH_SIZE + self.SPACING)
            rect = pygame.Rect(x, y, self.SWATCH_SIZE, self.SWATCH_SIZE)

            if rect.collidepoint(mouse_x, mouse_y):
                self.selected_index = i
                print(f"✓ Selected color {i}")
                return

        # Check button clicks
        if self.button_load.collidepoint(mouse_x, mouse_y):
            print("Load button clicked")
            return

        if self.button_save.collidepoint(mouse_x, mouse_y):
            print("Save button clicked")
            return

    def handle_slider_drag(self, mouse_x: int, mouse_y: int) -> None:
        """Handle color slider dragging"""
        if self.dragging_slider < 0:
            return

        # Calculate new value (0-63)
        slider_rect_x = self.slider_x + 70
        relative_x = max(0, min(mouse_x - slider_rect_x, self.SLIDER_WIDTH))
        new_value = int((relative_x / self.SLIDER_WIDTH) * self.palette.MAX_VALUE)

        # Update color
        r, g, b = self.palette.get_color(self.selected_index)
        if self.dragging_slider == 0:
            r = new_value
        elif self.dragging_slider == 1:
            g = new_value
        elif self.dragging_slider == 2:
            b = new_value

        self.palette.set_color(self.selected_index, r, g, b)

    def handle_drag_start(self, mouse_x: int, mouse_y: int) -> None:
        """Handle start of slider drag"""
        for i in range(3):
            y = self.slider_y + i * self.SLIDER_Y_SPACING
            slider_rect = pygame.Rect(self.slider_x + 70, y + 2, self.SLIDER_WIDTH, self.SLIDER_HEIGHT - 5)

            if slider_rect.collidepoint(mouse_x, mouse_y):
                self.dragging_slider = i
                self.handle_slider_drag(mouse_x, mouse_y)
                return

    def handle_drag_end(self) -> None:
        """Handle end of slider drag"""
        self.dragging_slider = -1

    def is_dragging(self) -> bool:
        """Check if currently dragging"""
        return self.dragging_slider >= 0

    def save_palette(self, filepath: str) -> bool:
        """Save palette to file"""
        return self.palette.save_raw(filepath)

    def load_palette(self, filepath: str) -> bool:
        """Load palette from file"""
        return self.palette.load_raw(filepath)
