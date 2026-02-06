"""Sprite editor for 32x32 multi-frame sprites with animation preview"""

import pygame
import sys
import numpy as np
from typing import Optional, Tuple, List
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from core import DrawingCanvas, RawSpriteFormat, VGAPalette


class SpriteEditor:
    """32x32 sprite editor with animation frame management"""

    # Sprite constants
    SPRITE_SIZE = 32
    MAX_FRAMES = 4

    # Layout constants
    CANVAS_X = 50
    CANVAS_Y = 120
    CANVAS_ZOOM = 8

    FRAME_STRIP_X = CANVAS_X
    FRAME_STRIP_Y = CANVAS_Y + 300

    FRAME_SIZE = 48  # Frame preview size
    FRAME_SPACING = 10

    ANIM_PREVIEW_X = FRAME_STRIP_X + (FRAME_SIZE + FRAME_SPACING) * MAX_FRAMES + 20
    ANIM_PREVIEW_Y = FRAME_STRIP_Y

    # Colors
    COLOR_BG = (40, 40, 40)
    COLOR_SELECTED = (0, 200, 0)
    COLOR_TEXT = (200, 200, 200)

    # Drawing tools
    TOOL_PENCIL = 0
    TOOL_FILL = 1
    TOOL_EYEDROPPER = 2
    TOOL_ERASER = 3

    TOOLS = ['Pencil', 'Fill', 'Eyedropper', 'Eraser']

    def __init__(self, palette: VGAPalette, width: int = 1280, height: int = 720):
        """
        Initialize sprite editor

        Args:
            palette: VGAPalette instance
            width: Editor width
            height: Editor height
        """
        self.palette = palette
        self.width = width
        self.height = height

        # Sprite frames (4 frames of 32x32)
        self.frames: List[np.ndarray] = [
            np.zeros((self.SPRITE_SIZE, self.SPRITE_SIZE), dtype=np.uint8)
            for _ in range(self.MAX_FRAMES)
        ]
        self.current_frame = 0
        self.canvas = DrawingCanvas(self.SPRITE_SIZE, self.SPRITE_SIZE, zoom=self.CANVAS_ZOOM)

        # Drawing
        self.current_tool = self.TOOL_PENCIL
        self.current_color = 1

        # Animation
        self.animation_playing = False
        self.animation_frame = 0
        self.animation_timer = 0.0
        self.animation_fps = 10.0

        # Font
        self.font_small = pygame.font.Font(None, 16)
        self.font_label = pygame.font.Font(None, 14)

        # Buttons
        self.button_load = pygame.Rect(self.ANIM_PREVIEW_X, self.ANIM_PREVIEW_Y + 100, 80, 30)
        self.button_save = pygame.Rect(self.ANIM_PREVIEW_X + 90, self.ANIM_PREVIEW_Y + 100, 80, 30)
        self.button_play = pygame.Rect(self.ANIM_PREVIEW_X, self.ANIM_PREVIEW_Y + 140, 80, 30)
        self.button_stop = pygame.Rect(self.ANIM_PREVIEW_X + 90, self.ANIM_PREVIEW_Y + 140, 80, 30)

    def load_frame(self, filepath: str, frame_id: int = 0) -> bool:
        """Load a single frame from file"""
        if not (0 <= frame_id < self.MAX_FRAMES):
            return False

        data = RawSpriteFormat.load(filepath)
        if data is not None:
            self.frames[frame_id] = data.copy()
            if frame_id == self.current_frame:
                self.canvas.load_data(data)
            return True
        return False

    def save_frame(self, filepath: str, frame_id: int = 0) -> bool:
        """Save a single frame to file"""
        if not (0 <= frame_id < self.MAX_FRAMES):
            return False

        return RawSpriteFormat.save(filepath, self.frames[frame_id])

    def select_frame(self, frame_id: int) -> bool:
        """Select a frame for editing"""
        if not (0 <= frame_id < self.MAX_FRAMES):
            return False

        # Save current frame
        self.frames[self.current_frame] = self.canvas.copy_data()

        # Load new frame
        self.current_frame = frame_id
        self.canvas.load_data(self.frames[frame_id])
        return True

    def update_frame(self):
        """Save current canvas to frame"""
        self.frames[self.current_frame] = self.canvas.copy_data()

    def render(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render sprite editor"""
        # Draw canvas
        self._render_canvas(surface, palette_colors)

        # Draw frame strip
        self._render_frame_strip(surface, palette_colors)

        # Draw animation preview
        self._render_animation_preview(surface, palette_colors)

        # Draw toolbar
        self._render_toolbar(surface)

        # Draw buttons
        self._render_buttons(surface)

    def _render_canvas(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render sprite editing canvas"""
        # Title
        title = self.font_small.render(f"Sprite Editor - Frame {self.current_frame + 1}/{self.MAX_FRAMES}", True, self.COLOR_TEXT)
        surface.blit(title, (self.CANVAS_X, self.CANVAS_Y - 25))

        # Render canvas
        canvas_surface = self.canvas.render(palette_colors)
        if canvas_surface:
            canvas_rect = canvas_surface.get_rect(topleft=(self.CANVAS_X, self.CANVAS_Y))
            surface.blit(canvas_surface, canvas_rect)

            # Draw grid on canvas
            grid_canvas = self.canvas.render_grid(canvas_surface, self.CANVAS_ZOOM, (100, 100, 100), 100)
            surface.blit(grid_canvas, canvas_rect)

    def _render_frame_strip(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render frame selection strip"""
        title = self.font_small.render("Frames", True, self.COLOR_TEXT)
        surface.blit(title, (self.FRAME_STRIP_X, self.FRAME_STRIP_Y - 25))

        for frame_id in range(self.MAX_FRAMES):
            x = self.FRAME_STRIP_X + frame_id * (self.FRAME_SIZE + self.FRAME_SPACING)
            y = self.FRAME_STRIP_Y

            # Create frame preview surface
            frame_canvas = DrawingCanvas(self.SPRITE_SIZE, self.SPRITE_SIZE, zoom=1)
            frame_canvas.load_data(self.frames[frame_id])
            frame_surface = frame_canvas.render(palette_colors)

            # Scale to frame size
            scaled = pygame.transform.scale(frame_surface, (self.FRAME_SIZE, self.FRAME_SIZE))
            surface.blit(scaled, (x, y))

            # Highlight current frame
            if frame_id == self.current_frame:
                rect = pygame.Rect(x, y, self.FRAME_SIZE, self.FRAME_SIZE)
                pygame.draw.rect(surface, self.COLOR_SELECTED, rect, 3)

            # Frame number
            num_text = self.font_label.render(str(frame_id + 1), True, self.COLOR_TEXT)
            num_rect = num_text.get_rect(center=(x + self.FRAME_SIZE // 2, y + self.FRAME_SIZE + 5))
            surface.blit(num_text, num_rect)

    def _render_animation_preview(self, surface: pygame.Surface, palette_colors: list[Tuple[int, int, int]]) -> None:
        """Render animation preview"""
        title = self.font_small.render("Animation", True, self.COLOR_TEXT)
        surface.blit(title, (self.ANIM_PREVIEW_X, self.ANIM_PREVIEW_Y - 25))

        # Get current animation frame
        frame_id = int(self.animation_frame) % self.MAX_FRAMES
        frame_canvas = DrawingCanvas(self.SPRITE_SIZE, self.SPRITE_SIZE, zoom=1)
        frame_canvas.load_data(self.frames[frame_id])
        frame_surface = frame_canvas.render(palette_colors)

        # Scale to preview size (3x zoom)
        preview_size = self.SPRITE_SIZE * 3
        scaled = pygame.transform.scale(frame_surface, (preview_size, preview_size))
        surface.blit(scaled, (self.ANIM_PREVIEW_X, self.ANIM_PREVIEW_Y))

        # FPS info
        fps_text = self.font_label.render(f"FPS: {self.animation_fps:.1f}", True, self.COLOR_TEXT)
        surface.blit(fps_text, (self.ANIM_PREVIEW_X, self.ANIM_PREVIEW_Y + 110))

        # Status
        status = "Playing" if self.animation_playing else "Stopped"
        status_text = self.font_label.render(status, True, (0, 255, 0) if self.animation_playing else (200, 100, 100))
        surface.blit(status_text, (self.ANIM_PREVIEW_X + 100, self.ANIM_PREVIEW_Y + 110))

    def _render_toolbar(self, surface: pygame.Surface) -> None:
        """Render tool buttons"""
        toolbar_y = self.CANVAS_Y + 290

        # Tool buttons
        tools_text = self.font_label.render("Tools:", True, self.COLOR_TEXT)
        surface.blit(tools_text, (self.CANVAS_X, toolbar_y))

        for i, tool_name in enumerate(self.TOOLS):
            x = self.CANVAS_X + i * 100
            y = toolbar_y + 20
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

        # Current color
        color_text = self.font_label.render(f"Color: {self.current_color}", True, self.COLOR_TEXT)
        surface.blit(color_text, (self.CANVAS_X + 420, toolbar_y + 20))

        if self.current_color < len(self.palette.colors):
            color = self.palette.get_pygame_color(self.current_color)
            if color:
                color_rect = pygame.Rect(self.CANVAS_X + 480, toolbar_y + 20, 20, 20)
                pygame.draw.rect(surface, color, color_rect)
                pygame.draw.rect(surface, (200, 200, 200), color_rect, 1)

    def _render_buttons(self, surface: pygame.Surface) -> None:
        """Render Load/Save/Play/Stop buttons"""
        buttons = [
            (self.button_load, "Load", (60, 100, 150)),
            (self.button_save, "Save", (100, 150, 60)),
            (self.button_play, "Play", (150, 100, 60)),
            (self.button_stop, "Stop", (150, 60, 60)),
        ]

        for btn, label, color in buttons:
            pygame.draw.rect(surface, color, btn)
            pygame.draw.rect(surface, (150, 150, 150), btn, 2)

            text = self.font_label.render(label, True, (255, 255, 255))
            text_rect = text.get_rect(center=btn.center)
            surface.blit(text, text_rect)

    def handle_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse clicks"""
        # Check frame strip clicks
        self._handle_frame_strip_click(mouse_x, mouse_y)

        # Check tool button clicks
        self._handle_tool_click(mouse_x, mouse_y)

        # Check canvas clicks
        self._handle_canvas_click(mouse_x, mouse_y)

        # Check button clicks
        if self.button_load.collidepoint(mouse_x, mouse_y):
            print("Load button clicked")
        elif self.button_save.collidepoint(mouse_x, mouse_y):
            print("Save button clicked")
        elif self.button_play.collidepoint(mouse_x, mouse_y):
            self.animation_playing = True
            print("Animation playing")
        elif self.button_stop.collidepoint(mouse_x, mouse_y):
            self.animation_playing = False
            print("Animation stopped")

    def _handle_frame_strip_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle frame strip clicks"""
        for frame_id in range(self.MAX_FRAMES):
            x = self.FRAME_STRIP_X + frame_id * (self.FRAME_SIZE + self.FRAME_SPACING)
            y = self.FRAME_STRIP_Y
            rect = pygame.Rect(x, y, self.FRAME_SIZE, self.FRAME_SIZE)

            if rect.collidepoint(mouse_x, mouse_y):
                self.select_frame(frame_id)
                print(f"✓ Selected frame {frame_id}")
                return

    def _handle_tool_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle tool button clicks"""
        toolbar_y = self.CANVAS_Y + 290 + 20

        for i in range(len(self.TOOLS)):
            x = self.CANVAS_X + i * 100
            rect = pygame.Rect(x, toolbar_y, 90, 25)

            if rect.collidepoint(mouse_x, mouse_y):
                self.current_tool = i
                print(f"✓ Selected tool: {self.TOOLS[i]}")
                return

    def _handle_canvas_click(self, mouse_x: int, mouse_y: int) -> None:
        """Handle canvas clicks"""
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
                print(f"✓ Picked color {color}")
        elif self.current_tool == self.TOOL_ERASER:
            self.canvas.set_pixel(pixel_x, pixel_y, 0xFF)  # Transparent

        self.update_frame()

    def handle_drag(self, mouse_x: int, mouse_y: int) -> None:
        """Handle mouse drag"""
        if self.current_tool in [self.TOOL_PENCIL, self.TOOL_ERASER]:
            pixel_x, pixel_y = self.canvas.screen_to_pixel(mouse_x, mouse_y, self.CANVAS_X, self.CANVAS_Y)

            if 0 <= pixel_x < self.SPRITE_SIZE and 0 <= pixel_y < self.SPRITE_SIZE:
                color = self.current_color if self.current_tool == self.TOOL_PENCIL else 0xFF
                self.canvas.set_pixel(pixel_x, pixel_y, color)
                self.update_frame()

    def update_animation(self, dt: float) -> None:
        """Update animation (call once per frame with delta time)"""
        if self.animation_playing:
            self.animation_timer += dt
            frame_duration = 1.0 / self.animation_fps
            if self.animation_timer >= frame_duration:
                self.animation_timer -= frame_duration
                self.animation_frame += 1.0

    def increment_color(self, delta: int) -> None:
        """Increment/decrement current color"""
        self.current_color = (self.current_color + delta) % 256

    def clear_frame(self) -> None:
        """Clear current frame"""
        self.canvas.clear(0xFF)  # Transparent
        self.update_frame()
