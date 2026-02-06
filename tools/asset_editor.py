#!/usr/bin/env python3
"""
DOS Platformer Asset Editor - Main application
Unified tool for creating sprites, tiles, tilemaps, and palettes
"""

import sys
import os
import pygame
from pathlib import Path

# Add tools directory to path
TOOLS_DIR = Path(__file__).parent
sys.path.insert(0, str(TOOLS_DIR))

try:
    from core import VGAPalette, DrawingCanvas, RawSpriteFormat, RawTilesetFormat, TilemapFormat
    from editors.palette_editor import PaletteEditor
    from editors.tile_editor import TileEditor
    from editors.sprite_editor import SpriteEditor
    from editors.tilemap_editor import TilemapEditor
except ImportError as e:
    print(f"Error importing modules: {e}")
    print(f"TOOLS_DIR: {TOOLS_DIR}")
    print(f"sys.path: {sys.path[:3]}")
    sys.exit(1)


class AssetEditor:
    """Main application window"""

    WINDOW_WIDTH = 1280
    WINDOW_HEIGHT = 720
    BACKGROUND_COLOR = (40, 40, 40)
    TAB_HEIGHT = 40
    TAB_WIDTH = 120

    TABS = [
        ('Palette', 0),
        ('Tiles', 1),
        ('Sprites', 2),
        ('Tilemap', 3),
    ]

    def __init__(self):
        """Initialize the application"""
        pygame.init()
        self.screen = pygame.display.set_mode((self.WINDOW_WIDTH, self.WINDOW_HEIGHT))
        pygame.display.set_caption("DOS Platformer Asset Editor")
        self.clock = pygame.time.Clock()
        self.running = True

        # Load game project path
        self.project_path = Path(__file__).parent.parent
        self.assets_path = self.project_path / 'assets'

        # Core resources
        self.palette = VGAPalette()
        self.current_tab = 0
        self.font_small = pygame.font.Font(None, 24)
        self.font_title = pygame.font.Font(None, 32)

        # Try to load existing palette
        self._load_default_palette()

        # Editor instances
        self.palette_editor = PaletteEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.tile_editor = TileEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.sprite_editor = SpriteEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.tilemap_editor = TilemapEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)

        # Try to load existing assets
        tileset_file = self.assets_path / 'tileset.raw'
        if tileset_file.exists():
            self.tile_editor.load_tileset(str(tileset_file))
            self.tilemap_editor.load_tileset(str(tileset_file))

        # Load sprite frames
        for i in range(4):
            sprite_file = self.assets_path / f'spr{i+1}.raw'
            if sprite_file.exists():
                self.sprite_editor.load_frame(str(sprite_file), i)

        # Load tilemap
        map_file = self.project_path / 'level01.map'
        if map_file.exists():
            self.tilemap_editor.load_map(str(map_file))

        # Mouse state for dragging
        self.mouse_dragging = False
        self.last_dt = 0.0

        print(f"✓ Asset Editor initialized")
        print(f"  Project path: {self.project_path}")
        print(f"  Assets path: {self.assets_path}")

    def _load_default_palette(self):
        """Load palette from assets if available"""
        palette_file = self.assets_path / 'bg_pal.raw'
        if palette_file.exists():
            self.palette.load_raw(str(palette_file))
        else:
            print(f"⚠ Palette file not found: {palette_file}")
            print(f"  Using default palette")

    def _render_tab_bar(self):
        """Render tab selection bar"""
        tab_y = 60
        for i, (name, _) in enumerate(self.TABS):
            x = 20 + i * (self.TAB_WIDTH + 10)
            rect = pygame.Rect(x, tab_y, self.TAB_WIDTH, self.TAB_HEIGHT)

            # Highlight current tab
            if i == self.current_tab:
                pygame.draw.rect(self.screen, (100, 150, 255), rect)
                pygame.draw.rect(self.screen, (200, 200, 200), rect, 2)
            else:
                pygame.draw.rect(self.screen, (60, 60, 60), rect)
                pygame.draw.rect(self.screen, (100, 100, 100), rect, 1)

            # Tab text
            text = self.font_small.render(name, True, (255, 255, 255))
            text_rect = text.get_rect(center=rect.center)
            self.screen.blit(text, text_rect)

    def _render_empty_editor(self, title: str):
        """Render placeholder for empty editor"""
        msg = self.font_title.render(f"{title} Editor", True, (150, 150, 150))
        rect = msg.get_rect(center=(self.WINDOW_WIDTH // 2, self.WINDOW_HEIGHT // 2 - 50))
        self.screen.blit(msg, rect)

        submsg = self.font_small.render("Coming soon...", True, (100, 100, 100))
        subrect = submsg.get_rect(center=(self.WINDOW_WIDTH // 2, self.WINDOW_HEIGHT // 2 + 50))
        self.screen.blit(submsg, subrect)

    def _render_palette_editor(self):
        """Render palette editor tab"""
        self.palette_editor.render(self.screen, self.palette.to_pygame_palette())

    def _render_tiles_editor(self):
        """Render tile editor tab"""
        self.tile_editor.render(self.screen, self.palette.to_pygame_palette())

    def _render_sprites_editor(self):
        """Render sprite editor tab"""
        self.sprite_editor.render(self.screen, self.palette.to_pygame_palette())

    def _render_tilemap_editor(self):
        """Render tilemap editor tab"""
        self.tilemap_editor.render(self.screen, self.palette.to_pygame_palette())

    def _handle_tab_click(self, mouse_x: int, mouse_y: int):
        """Handle tab bar clicks"""
        tab_y = 60
        for i, (name, _) in enumerate(self.TABS):
            x = 20 + i * (self.TAB_WIDTH + 10)
            rect = pygame.Rect(x, tab_y, self.TAB_WIDTH, self.TAB_HEIGHT)
            if rect.collidepoint(mouse_x, mouse_y):
                self.current_tab = i
                print(f"✓ Switched to {name} editor")

    def _handle_events(self):
        """Handle input events"""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:  # Left click
                    # Check if clicking on tab bar
                    if event.pos[1] < self.TAB_HEIGHT + 60:
                        self._handle_tab_click(event.pos[0], event.pos[1])
                    else:
                        # Forward to current editor
                        if self.current_tab == 0:
                            self.palette_editor.handle_drag_start(event.pos[0], event.pos[1])
                            if not self.palette_editor.is_dragging():
                                self.palette_editor.handle_click(event.pos[0], event.pos[1])
                        elif self.current_tab == 1:
                            self.tile_editor.handle_click(event.pos[0], event.pos[1])
                        elif self.current_tab == 2:
                            self.sprite_editor.handle_click(event.pos[0], event.pos[1])
                        elif self.current_tab == 3:
                            self.tilemap_editor.handle_click(event.pos[0], event.pos[1])
                        self.mouse_dragging = True

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 1:
                    self.mouse_dragging = False
                    if self.current_tab == 0:
                        self.palette_editor.handle_drag_end()

            elif event.type == pygame.MOUSEMOTION:
                if self.mouse_dragging:
                    if self.current_tab == 0:
                        self.palette_editor.handle_slider_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 1:
                        self.tile_editor.handle_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 2:
                        self.sprite_editor.handle_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 3:
                        self.tilemap_editor.handle_drag(event.pos[0], event.pos[1])

            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.key == pygame.K_s and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    if self.current_tab == 0:
                        filepath = str(self.assets_path / 'bg_pal.raw')
                        if self.palette_editor.save_palette(filepath):
                            print(f"✓ Palette saved: {filepath}")
                    elif self.current_tab == 1:
                        filepath = str(self.assets_path / 'tileset.raw')
                        if self.tile_editor.save_tileset(filepath):
                            print(f"✓ Tileset saved: {filepath}")
                    elif self.current_tab == 2:
                        frame_id = self.sprite_editor.current_frame
                        filepath = str(self.assets_path / f'spr{frame_id+1}.raw')
                        if self.sprite_editor.save_frame(filepath, frame_id):
                            print(f"✓ Sprite frame {frame_id} saved: {filepath}")
                    elif self.current_tab == 3:
                        filepath = str(self.project_path / 'level01.map')
                        if self.tilemap_editor.save_map(filepath):
                            print(f"✓ Tilemap saved: {filepath}")
                elif event.key == pygame.K_o and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    if self.current_tab == 0:
                        filepath = str(self.assets_path / 'bg_pal.raw')
                        if self.palette_editor.load_palette(filepath):
                            print(f"✓ Palette loaded: {filepath}")
                    elif self.current_tab == 1:
                        filepath = str(self.assets_path / 'tileset.raw')
                        if self.tile_editor.load_tileset(filepath):
                            print(f"✓ Tileset loaded: {filepath}")
                    elif self.current_tab == 2:
                        frame_id = self.sprite_editor.current_frame
                        filepath = str(self.assets_path / f'spr{frame_id+1}.raw')
                        if self.sprite_editor.load_frame(filepath, frame_id):
                            print(f"✓ Sprite frame {frame_id} loaded: {filepath}")
                    elif self.current_tab == 3:
                        filepath = str(self.project_path / 'level01.map')
                        if self.tilemap_editor.load_map(filepath):
                            print(f"✓ Tilemap loaded: {filepath}")
                elif event.key == pygame.K_UP:
                    if self.current_tab == 1:
                        self.tile_editor.increment_color(1)
                    elif self.current_tab == 2:
                        self.sprite_editor.increment_color(1)
                elif event.key == pygame.K_DOWN:
                    if self.current_tab == 1:
                        self.tile_editor.increment_color(-1)
                    elif self.current_tab == 2:
                        self.sprite_editor.increment_color(-1)
                elif event.key == pygame.K_DELETE:
                    if self.current_tab == 1:
                        self.tile_editor.clear_tile()
                    elif self.current_tab == 2:
                        self.sprite_editor.clear_frame()

    def _render(self):
        """Render one frame"""
        self.screen.fill(self.BACKGROUND_COLOR)

        # Draw title bar
        title_text = self.font_title.render("DOS Platformer Asset Editor", True, (200, 200, 200))
        self.screen.blit(title_text, (20, 15))

        # Draw tab bar
        self._render_tab_bar()

        # Draw current editor
        if self.current_tab == 0:
            self._render_palette_editor()
        elif self.current_tab == 1:
            self._render_tiles_editor()
        elif self.current_tab == 2:
            self._render_sprites_editor()
        elif self.current_tab == 3:
            self._render_tilemap_editor()

        # Draw status bar
        status_text = self.font_small.render(
            f"FPS: {self.clock.get_fps():.1f} | Tab: {self.TABS[self.current_tab][0]}",
            True, (150, 150, 150)
        )
        self.screen.blit(status_text, (20, self.WINDOW_HEIGHT - 30))

        pygame.display.flip()

    def update(self, dt: float):
        """Update game state (animations, etc.)"""
        if self.current_tab == 2:
            self.sprite_editor.update_animation(dt)

    def run(self):
        """Main event loop"""
        print("✓ Starting main event loop...")
        while self.running:
            dt = self.clock.tick(60) / 1000.0  # Delta time in seconds
            self._handle_events()
            self.update(dt)
            self._render()

        print("✓ Application closed")
        pygame.quit()


def main():
    """Entry point"""
    try:
        app = AssetEditor()
        app.run()
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == '__main__':
    sys.exit(main())
