"""Base drawing canvas for all editors"""

import numpy as np
import pygame
from typing import Optional, Tuple
from collections import deque


class DrawingCanvas:
    """Base class for drawing canvases with pixel manipulation"""

    def __init__(self, width: int, height: int, zoom: int = 1):
        """
        Initialize drawing canvas

        Args:
            width: Canvas width in pixels
            height: Canvas height in pixels
            zoom: Pixel zoom level (e.g., 8 = each pixel displays as 8x8)
        """
        self.width = width
        self.height = height
        self.zoom = zoom
        self.pixel_data = np.zeros((height, width), dtype=np.uint8)
        self.surface: Optional[pygame.Surface] = None
        self.display_surface: Optional[pygame.Surface] = None

    def set_pixel(self, x: int, y: int, color_index: int) -> bool:
        """
        Set a single pixel

        Args:
            x: X coordinate
            y: Y coordinate
            color_index: Palette index (0-255)

        Returns:
            True if successful
        """
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False

        self.pixel_data[y, x] = color_index & 0xFF
        return True

    def get_pixel(self, x: int, y: int) -> int:
        """
        Get a single pixel

        Args:
            x: X coordinate
            y: Y coordinate

        Returns:
            Palette index or -1 if out of bounds
        """
        if not (0 <= x < self.width and 0 <= y < self.height):
            return -1

        return int(self.pixel_data[y, x])

    def fill_rect(self, x: int, y: int, w: int, h: int, color_index: int) -> None:
        """
        Fill a rectangle with color

        Args:
            x, y: Top-left corner
            w, h: Width and height
            color_index: Palette index
        """
        x1 = max(0, x)
        y1 = max(0, y)
        x2 = min(self.width, x + w)
        y2 = min(self.height, y + h)

        if x2 > x1 and y2 > y1:
            self.pixel_data[y1:y2, x1:x2] = color_index & 0xFF

    def clear(self, color_index: int = 0) -> None:
        """
        Clear canvas to a color

        Args:
            color_index: Palette index (default black)
        """
        self.pixel_data.fill(color_index & 0xFF)

    def fill(self, x: int, y: int, color_index: int) -> None:
        """
        Flood fill from point (replaces connected pixels of same color)

        Args:
            x, y: Starting point
            color_index: New palette index
        """
        if not (0 <= x < self.width and 0 <= y < self.height):
            return

        original_color = self.pixel_data[y, x]
        if original_color == color_index:
            return  # No need to fill

        # BFS flood fill
        queue = deque([(x, y)])
        visited = set()
        visited.add((x, y))

        while queue:
            cx, cy = queue.popleft()

            # Set pixel
            self.pixel_data[cy, cx] = color_index & 0xFF

            # Check neighbors (4-connectivity)
            for dx, dy in [(0, 1), (0, -1), (1, 0), (-1, 0)]:
                nx, ny = cx + dx, cy + dy

                if (0 <= nx < self.width and 0 <= ny < self.height and
                    (nx, ny) not in visited and
                    self.pixel_data[ny, nx] == original_color):

                    visited.add((nx, ny))
                    queue.append((nx, ny))

    def draw_line(self, x1: int, y1: int, x2: int, y2: int, color_index: int) -> None:
        """
        Draw a line using Bresenham's algorithm

        Args:
            x1, y1: Start point
            x2, y2: End point
            color_index: Palette index
        """
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        err = dx - dy

        x, y = x1, y1

        while True:
            self.set_pixel(x, y, color_index)

            if x == x2 and y == y2:
                break

            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy

    def render(self, palette_colors: list[Tuple[int, int, int]]) -> pygame.Surface:
        """
        Render canvas to pygame surface using palette

        Args:
            palette_colors: List of 256 RGB tuples (0-255 each)

        Returns:
            pygame.Surface scaled by zoom level
        """
        # Create unzoomed surface
        self.surface = pygame.Surface((self.width, self.height))

        # Draw pixels
        for y in range(self.height):
            for x in range(self.width):
                color_index = self.pixel_data[y, x]
                if color_index < len(palette_colors):
                    color = palette_colors[color_index]
                    self.surface.set_at((x, y), color)

        # Create zoomed display surface
        if self.zoom > 1:
            zoomed_size = (self.width * self.zoom, self.height * self.zoom)
            self.display_surface = pygame.transform.scale(self.surface, zoomed_size)
        else:
            self.display_surface = self.surface.copy()

        return self.display_surface

    def render_grid(self, surface: pygame.Surface, cell_size: int,
                   grid_color: Tuple[int, int, int] = (128, 128, 128),
                   alpha: int = 128) -> pygame.Surface:
        """
        Overlay grid on surface

        Args:
            surface: Base surface
            cell_size: Grid cell size in pixels (display size)
            grid_color: RGB color for grid lines
            alpha: Transparency (0-255)

        Returns:
            Surface with grid overlay
        """
        result = surface.copy()
        grid_surface = pygame.Surface(result.get_size(), pygame.SRCALPHA)

        # Draw vertical lines
        for x in range(0, result.get_width(), cell_size):
            pygame.draw.line(grid_surface, (*grid_color, alpha), (x, 0), (x, result.get_height()), 1)

        # Draw horizontal lines
        for y in range(0, result.get_height(), cell_size):
            pygame.draw.line(grid_surface, (*grid_color, alpha), (0, y), (result.get_width(), y), 1)

        result.blit(grid_surface, (0, 0))
        return result

    def screen_to_pixel(self, screen_x: int, screen_y: int, offset_x: int = 0, offset_y: int = 0) -> Tuple[int, int]:
        """
        Convert screen coordinates to canvas pixel coordinates

        Args:
            screen_x, screen_y: Screen coordinates
            offset_x, offset_y: Canvas offset on screen

        Returns:
            Tuple of (pixel_x, pixel_y) or (-1, -1) if out of bounds
        """
        canvas_x = (screen_x - offset_x) // self.zoom
        canvas_y = (screen_y - offset_y) // self.zoom

        if 0 <= canvas_x < self.width and 0 <= canvas_y < self.height:
            return (canvas_x, canvas_y)

        return (-1, -1)

    def pixel_to_screen(self, pixel_x: int, pixel_y: int, offset_x: int = 0, offset_y: int = 0) -> Tuple[int, int]:
        """
        Convert canvas pixel coordinates to screen coordinates

        Args:
            pixel_x, pixel_y: Pixel coordinates
            offset_x, offset_y: Canvas offset on screen

        Returns:
            Tuple of (screen_x, screen_y)
        """
        screen_x = pixel_x * self.zoom + offset_x
        screen_y = pixel_y * self.zoom + offset_y
        return (screen_x, screen_y)

    def copy_data(self) -> np.ndarray:
        """Return a copy of pixel data"""
        return self.pixel_data.copy()

    def load_data(self, data: np.ndarray) -> bool:
        """
        Load pixel data from array

        Args:
            data: numpy array matching canvas dimensions

        Returns:
            True if successful
        """
        if data.shape != (self.height, self.width):
            return False

        self.pixel_data = data.astype(np.uint8).copy()
        return True

    def __repr__(self) -> str:
        return f"DrawingCanvas({self.width}x{self.height}, zoom={self.zoom})"
