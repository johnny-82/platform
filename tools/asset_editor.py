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
    from core import VGAPalette, DrawingCanvas, RawSpriteFormat, RawTilesetFormat, TilemapFormat, SpriteFormat, BitmapFontFormat
    from editors.palette_editor import PaletteEditor
    from editors.tile_editor import TileEditor
    from editors.sprite_editor import SpriteEditor
    from editors.tilemap_editor import TilemapEditor
    from editors.font_editor import FontEditor
except ImportError as e:
    print(f"Error importing modules: {e}")
    print(f"TOOLS_DIR: {TOOLS_DIR}")
    print(f"sys.path: {sys.path[:3]}")
    sys.exit(1)


class AssetEditor:
    """Main application window"""

    WINDOW_WIDTH = 1920
    WINDOW_HEIGHT = 1080
    BACKGROUND_COLOR = (40, 40, 40)
    TAB_HEIGHT = 50
    TAB_WIDTH = 160

    TABS = [
        ('Palette', 0),
        ('Sprites', 1),
        ('Tiles', 2),
        ('Tilemap', 3),
        ('Font', 4),
    ]

    # Default filenames per tab
    DEFAULT_FILENAMES = [
        'bg_pal.raw',
        'spr1.raw',
        'tileset.raw',
        'level01.map',
        'default.fnt',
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
        self.font_small = pygame.font.Font(None, 30)
        self.font_title = pygame.font.Font(None, 40)
        self.font_toolbar = pygame.font.Font(None, 26)

        # Project selector state
        self.project_selector_rect = pygame.Rect(10, 10, 400, 36)

        # File toolbar state
        self.filenames = list(self.DEFAULT_FILENAMES)
        self.filename_editing = False
        self.filename_cursor = 0

        # Toolbar button rects
        file_x = 700
        self.toolbar_filename_rect = pygame.Rect(file_x, 10, 350, 36)
        self.toolbar_new_rect = pygame.Rect(file_x + 365, 10, 80, 36)
        self.toolbar_load_rect = pygame.Rect(file_x + 455, 10, 80, 36)
        self.toolbar_save_rect = pygame.Rect(file_x + 545, 10, 80, 36)

        # Confirmation dialog state
        self.show_confirm_dialog = False
        self.pending_action = None  # callable to execute after confirm
        self._quit_pending = False  # True when quit dialog is showing

        # Folder browser state
        self.show_folder_browser = False
        self.folder_browse_path = self.project_path.parent
        self.folder_entries = []
        self.folder_scroll = 0

        # Try to load existing palette
        self._load_default_palette()

        # Editor instances
        self.palette_editor = PaletteEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.tile_editor = TileEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.sprite_editor = SpriteEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.tilemap_editor = TilemapEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self.font_editor = FontEditor(self.palette, self.WINDOW_WIDTH, self.WINDOW_HEIGHT)

        # Wire up tile remap: swap/move in tile editor auto-updates the tilemap
        self.tile_editor.on_tile_remap = self.tilemap_editor.remap_tiles

        # Cached pygame palette (avoid rebuilding shade LUTs every frame)
        self._cached_pygame_palette = None
        self._cached_palette_hash = None

        # Try to load existing assets
        tileset_file = self.assets_path / 'tileset.raw'
        if tileset_file.exists():
            self.tile_editor.load_tileset(str(tileset_file))
            self.tilemap_editor.load_tileset(str(tileset_file))

        # Load sprites (.spr files, or migrate old spr1-4.raw)
        self.sprite_editor.load_sprites(self.assets_path)
        if not self.sprite_editor.sprites:
            self.sprite_editor.migrate_old_frames(self.assets_path)

        # Load tilemap
        map_file = self.project_path / 'level01.map'
        if map_file.exists():
            self.tilemap_editor.load_map(str(map_file))

        # Load fonts
        self.font_editor.load_fonts(self.assets_path)

        # Mouse state for dragging
        self.mouse_dragging = False
        self.mouse_right_dragging = False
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

    def _get_current_editor(self):
        """Get the editor instance for the current tab"""
        editors = [self.palette_editor, self.sprite_editor, self.tile_editor, self.tilemap_editor, self.font_editor]
        return editors[self.current_tab]

    def _get_current_filename(self):
        """Get the filename for the current tab"""
        return self.filenames[self.current_tab]

    def _update_sprite_filename(self):
        """Update sprite filename to match current sprite name"""
        s = self.sprite_editor._current_sprite_data()
        if s:
            self.filenames[1] = f"{s['name']}.spr"

    def _get_filepath(self, filename=None):
        """Get full filepath for current tab"""
        if filename is None:
            filename = self._get_current_filename()
        if self.current_tab == 3:
            return str(self.project_path / filename)
        return str(self.assets_path / filename)

    def _save_current(self):
        """Save current tab's data"""
        filename = self._get_current_filename()
        filepath = self._get_filepath(filename)

        if self.current_tab == 0:
            if self.palette_editor.save_palette(filepath):
                print(f"✓ Palette saved: {filepath}")
                return True
        elif self.current_tab == 1:
            if self.sprite_editor.save_all(self.assets_path):
                print(f"✓ All sprites saved")
                return True
        elif self.current_tab == 2:
            if self.tile_editor.save_tileset(filepath):
                print(f"✓ Tileset saved: {filepath}")
                return True
        elif self.current_tab == 3:
            if self.tilemap_editor.save_map(filepath):
                print(f"✓ Tilemap saved: {filepath}")
                return True
        elif self.current_tab == 4:
            if self.font_editor.save_all(self.assets_path):
                print(f"✓ All fonts saved")
                return True
        return False

    def _save_all(self):
        """Save all editors that have unsaved changes"""
        saved_tab = self.current_tab
        for tab_idx in range(len(self.TABS)):
            editors = [self.palette_editor, self.sprite_editor, self.tile_editor, self.tilemap_editor, self.font_editor]
            if editors[tab_idx].dirty:
                self.current_tab = tab_idx
                self._save_current()
        self.current_tab = saved_tab

    def _load_current(self):
        """Load current tab's data"""
        filename = self._get_current_filename()
        filepath = self._get_filepath(filename)

        if self.current_tab == 0:
            if self.palette_editor.load_palette(filepath):
                print(f"✓ Palette loaded: {filepath}")
                return True
        elif self.current_tab == 1:
            self.sprite_editor.load_sprites(self.assets_path)
            if self.sprite_editor.sprites:
                print(f"✓ Sprites reloaded ({len(self.sprite_editor.sprites)} sprites)")
                return True
        elif self.current_tab == 2:
            if self.tile_editor.load_tileset(filepath):
                print(f"✓ Tileset loaded: {filepath}")
                return True
        elif self.current_tab == 3:
            if self.tilemap_editor.load_map(filepath):
                print(f"✓ Tilemap loaded: {filepath}")
                return True
        elif self.current_tab == 4:
            self.font_editor.load_fonts(self.assets_path)
            if self.font_editor.fonts:
                print(f"✓ Fonts reloaded ({len(self.font_editor.fonts)} fonts)")
                return True

        print(f"⚠ Failed to load: {filepath}")
        return False

    def _new_map(self):
        """Create new tilemap"""
        self.tilemap_editor.new_map()
        print("✓ New map created")

    def _is_dirty(self):
        """Check if the current editor has unsaved changes"""
        return self._get_current_editor().dirty

    def _any_dirty(self):
        """Check if any editor has unsaved changes"""
        editors = [self.palette_editor, self.sprite_editor, self.tile_editor, self.tilemap_editor, self.font_editor]
        return any(e.dirty for e in editors)

    def _try_quit(self):
        """Quit with unsaved changes protection"""
        if self._any_dirty():
            self._quit_pending = True
            self.pending_action = lambda: setattr(self, 'running', False)
            self.show_confirm_dialog = True
        else:
            self.running = False

    def _try_action_with_confirm(self, action):
        """Execute action, showing confirm dialog if there are unsaved changes"""
        if self._is_dirty():
            self.pending_action = action
            self.show_confirm_dialog = True
        else:
            action()

    def _render_tab_bar(self):
        """Render tab selection bar"""
        tab_y = 70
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

            # Dirty indicator
            editors = [self.palette_editor, self.sprite_editor, self.tile_editor, self.tilemap_editor, self.font_editor]
            label = name
            if editors[i].dirty:
                label = f"* {name}"

            # Tab text
            text = self.font_small.render(label, True, (255, 255, 255))
            text_rect = text.get_rect(center=rect.center)
            self.screen.blit(text, text_rect)

    def _render_project_selector(self):
        """Render project/folder selector in title bar"""
        # Background
        pygame.draw.rect(self.screen, (50, 50, 60), self.project_selector_rect)
        pygame.draw.rect(self.screen, (100, 100, 120), self.project_selector_rect, 2)

        # Folder icon + project name
        project_name = self.project_path.name
        icon_text = self.font_toolbar.render(">> ", True, (120, 150, 200))
        self.screen.blit(icon_text, (self.project_selector_rect.x + 6, self.project_selector_rect.y + 6))

        name_text = self.font_title.render(project_name, True, (200, 220, 255))
        name_rect = name_text.get_rect(midleft=(self.project_selector_rect.x + 30, self.project_selector_rect.centery))
        self.screen.blit(name_text, name_rect)

        # Truncated path below (or to the right)
        short_path = str(self.project_path)
        if len(short_path) > 40:
            short_path = "..." + short_path[-37:]
        path_text = self.font_toolbar.render(short_path, True, (100, 100, 100))
        self.screen.blit(path_text, (self.project_selector_rect.x, self.project_selector_rect.bottom + 2))

    def _render_file_toolbar(self):
        """Render centralized file toolbar in title bar area"""
        filename = self._get_current_filename()

        # Label
        label = self.font_toolbar.render("File:", True, (150, 150, 150))
        self.screen.blit(label, (self.toolbar_filename_rect.x - 40, self.toolbar_filename_rect.y + 6))

        # Filename field
        field_color = (60, 60, 80) if self.filename_editing else (50, 50, 50)
        pygame.draw.rect(self.screen, field_color, self.toolbar_filename_rect)
        border_color = (100, 150, 255) if self.filename_editing else (100, 100, 100)
        pygame.draw.rect(self.screen, border_color, self.toolbar_filename_rect, 2)

        # Filename text
        display_text = filename
        if self.filename_editing:
            display_text = filename[:self.filename_cursor] + "|" + filename[self.filename_cursor:]
        text_surface = self.font_toolbar.render(display_text, True, (220, 220, 220))
        text_rect = text_surface.get_rect(midleft=(self.toolbar_filename_rect.x + 8, self.toolbar_filename_rect.centery))
        self.screen.blit(text_surface, text_rect)

        # New button (only for tilemap tab)
        if self.current_tab == 3:
            pygame.draw.rect(self.screen, (100, 100, 100), self.toolbar_new_rect)
            pygame.draw.rect(self.screen, (150, 150, 150), self.toolbar_new_rect, 1)
            new_text = self.font_toolbar.render("New", True, (255, 255, 255))
            new_rect = new_text.get_rect(center=self.toolbar_new_rect.center)
            self.screen.blit(new_text, new_rect)

        # Load button
        pygame.draw.rect(self.screen, (60, 100, 150), self.toolbar_load_rect)
        pygame.draw.rect(self.screen, (150, 150, 150), self.toolbar_load_rect, 1)
        load_text = self.font_toolbar.render("Load", True, (255, 255, 255))
        load_rect = load_text.get_rect(center=self.toolbar_load_rect.center)
        self.screen.blit(load_text, load_rect)

        # Save button
        save_color = (100, 150, 60) if not self._is_dirty() else (180, 180, 30)
        pygame.draw.rect(self.screen, save_color, self.toolbar_save_rect)
        pygame.draw.rect(self.screen, (150, 150, 150), self.toolbar_save_rect, 1)
        save_text = self.font_toolbar.render("Save", True, (255, 255, 255))
        save_rect = save_text.get_rect(center=self.toolbar_save_rect.center)
        self.screen.blit(save_text, save_rect)

    def _render_confirm_dialog(self):
        """Render unsaved changes confirmation dialog"""
        # Dark overlay
        overlay = pygame.Surface((self.WINDOW_WIDTH, self.WINDOW_HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(overlay, (0, 0, 0, 150), overlay.get_rect())
        self.screen.blit(overlay, (0, 0))

        # Dialog box
        dialog_w, dialog_h = 400, 160
        dialog_x = (self.WINDOW_WIDTH - dialog_w) // 2
        dialog_y = (self.WINDOW_HEIGHT - dialog_h) // 2
        dialog_rect = pygame.Rect(dialog_x, dialog_y, dialog_w, dialog_h)

        pygame.draw.rect(self.screen, (50, 50, 50), dialog_rect)
        pygame.draw.rect(self.screen, (200, 200, 200), dialog_rect, 2)

        # Message
        msg = self.font_title.render("Modifiche non salvate!", True, (255, 200, 50))
        msg_rect = msg.get_rect(center=(dialog_x + dialog_w // 2, dialog_y + 40))
        self.screen.blit(msg, msg_rect)

        sub_msg = self.font_small.render("Vuoi salvare prima di procedere?", True, (200, 200, 200))
        sub_rect = sub_msg.get_rect(center=(dialog_x + dialog_w // 2, dialog_y + 75))
        self.screen.blit(sub_msg, sub_rect)

        # Buttons
        btn_w, btn_h = 110, 35
        btn_y = dialog_y + dialog_h - 55

        self.dialog_save_rect = pygame.Rect(dialog_x + 20, btn_y, btn_w, btn_h)
        self.dialog_discard_rect = pygame.Rect(dialog_x + 145, btn_y, btn_w, btn_h)
        self.dialog_cancel_rect = pygame.Rect(dialog_x + 270, btn_y, btn_w, btn_h)

        # Save button
        pygame.draw.rect(self.screen, (100, 150, 60), self.dialog_save_rect)
        pygame.draw.rect(self.screen, (150, 150, 150), self.dialog_save_rect, 2)
        text = self.font_small.render("Salva", True, (255, 255, 255))
        self.screen.blit(text, text.get_rect(center=self.dialog_save_rect.center))

        # Discard button
        pygame.draw.rect(self.screen, (150, 80, 60), self.dialog_discard_rect)
        pygame.draw.rect(self.screen, (150, 150, 150), self.dialog_discard_rect, 2)
        text = self.font_small.render("Non salvare", True, (255, 255, 255))
        self.screen.blit(text, text.get_rect(center=self.dialog_discard_rect.center))

        # Cancel button
        pygame.draw.rect(self.screen, (80, 80, 80), self.dialog_cancel_rect)
        pygame.draw.rect(self.screen, (150, 150, 150), self.dialog_cancel_rect, 2)
        text = self.font_small.render("Annulla", True, (255, 255, 255))
        self.screen.blit(text, text.get_rect(center=self.dialog_cancel_rect.center))

    def _handle_confirm_click(self, mouse_x, mouse_y):
        """Handle clicks on the confirmation dialog"""
        if self.dialog_save_rect.collidepoint(mouse_x, mouse_y):
            if self._quit_pending:
                self._save_all()
            else:
                self._save_current()
            self.show_confirm_dialog = False
            self._quit_pending = False
            if self.pending_action:
                self.pending_action()
                self.pending_action = None
        elif self.dialog_discard_rect.collidepoint(mouse_x, mouse_y):
            # Discard changes - clear dirty flags and proceed
            if self._quit_pending:
                for e in [self.palette_editor, self.sprite_editor, self.tile_editor, self.tilemap_editor, self.font_editor]:
                    e.dirty = False
            else:
                self._get_current_editor().dirty = False
            self.show_confirm_dialog = False
            self._quit_pending = False
            if self.pending_action:
                self.pending_action()
                self.pending_action = None
        elif self.dialog_cancel_rect.collidepoint(mouse_x, mouse_y):
            self.show_confirm_dialog = False
            self._quit_pending = False
            self.pending_action = None

    def _render_folder_browser(self):
        """Render folder browser dialog"""
        # Dark overlay
        overlay = pygame.Surface((self.WINDOW_WIDTH, self.WINDOW_HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(overlay, (0, 0, 0, 150), overlay.get_rect())
        self.screen.blit(overlay, (0, 0))

        # Dialog box
        dw, dh = 500, 450
        dx = (self.WINDOW_WIDTH - dw) // 2
        dy = (self.WINDOW_HEIGHT - dh) // 2
        dialog_rect = pygame.Rect(dx, dy, dw, dh)
        pygame.draw.rect(self.screen, (45, 45, 50), dialog_rect)
        pygame.draw.rect(self.screen, (200, 200, 200), dialog_rect, 2)

        # Title
        title = self.font_title.render("Seleziona cartella progetto", True, (220, 220, 220))
        self.screen.blit(title, title.get_rect(center=(dx + dw // 2, dy + 22)))

        # Current path + validity check
        has_assets = (self.folder_browse_path / 'assets').is_dir()
        path_str = str(self.folder_browse_path)
        if len(path_str) > 55:
            path_str = "..." + path_str[-52:]
        path_text = self.font_toolbar.render(path_str, True, (150, 180, 220))
        self.screen.blit(path_text, (dx + 15, dy + 45))

        # Status line: is this a valid project?
        if has_assets:
            status = self.font_toolbar.render(
                "Questa cartella contiene assets/ - puoi selezionarla come progetto",
                True, (100, 200, 100))
        else:
            status = self.font_toolbar.render(
                "Naviga fino alla cartella del progetto (quella con assets/)",
                True, (180, 150, 100))
        self.screen.blit(status, (dx + 15, dy + 60))

        # Folder list area
        list_x = dx + 10
        list_y = dy + 80
        list_w = dw - 20
        list_h = dh - 145
        pygame.draw.rect(self.screen, (30, 30, 35), (list_x, list_y, list_w, list_h))
        pygame.draw.rect(self.screen, (80, 80, 80), (list_x, list_y, list_w, list_h), 1)

        # ".." entry (go up)
        row_h = 26
        self.fb_up_rect = pygame.Rect(list_x, list_y, list_w, row_h)
        up_color = (60, 60, 70)
        pygame.draw.rect(self.screen, up_color, self.fb_up_rect)
        pygame.draw.rect(self.screen, (70, 70, 80), self.fb_up_rect, 1)
        up_text = self.font_small.render(".. (su)", True, (180, 180, 220))
        self.screen.blit(up_text, (list_x + 10, list_y + 3))

        # Folder entries (scrollable)
        visible_rows = (list_h - row_h) // row_h
        self.fb_entry_rects = []
        for i in range(visible_rows):
            idx = self.folder_scroll + i
            if idx >= len(self.folder_entries):
                break
            entry = self.folder_entries[idx]
            ey = list_y + row_h + i * row_h
            entry_rect = pygame.Rect(list_x, ey, list_w, row_h)
            self.fb_entry_rects.append((entry_rect, entry))

            # Highlight if it's the current project
            if entry == self.project_path:
                bg = (50, 80, 50)
            else:
                bg = (40, 40, 45) if i % 2 == 0 else (35, 35, 40)
            pygame.draw.rect(self.screen, bg, entry_rect)

            # Has assets/ subfolder? Mark it
            has_assets = (entry / 'assets').is_dir()
            name_color = (200, 220, 200) if has_assets else (180, 180, 180)
            marker = " [assets]" if has_assets else ""
            name_text = self.font_toolbar.render(entry.name + marker, True, name_color)
            self.screen.blit(name_text, (list_x + 10, ey + 4))

        # Scrollbar hint
        if len(self.folder_entries) > visible_rows:
            hint = self.font_toolbar.render(
                f"{self.folder_scroll + 1}-{min(self.folder_scroll + visible_rows, len(self.folder_entries))}"
                f" / {len(self.folder_entries)}  (scroll: rotella)",
                True, (100, 100, 100)
            )
            self.screen.blit(hint, (list_x + 5, list_y + list_h + 2))

        # Buttons: [Apri] [Annulla]
        btn_w, btn_h = 100, 32
        btn_y = dy + dh - 50
        self.fb_open_rect = pygame.Rect(dx + dw // 2 - btn_w - 20, btn_y, btn_w, btn_h)
        self.fb_cancel_rect = pygame.Rect(dx + dw // 2 + 20, btn_y, btn_w, btn_h)

        # Apri button: enabled only if folder has assets/
        if has_assets:
            pygame.draw.rect(self.screen, (60, 120, 60), self.fb_open_rect)
            pygame.draw.rect(self.screen, (150, 200, 150), self.fb_open_rect, 2)
            text = self.font_small.render("Apri", True, (255, 255, 255))
        else:
            pygame.draw.rect(self.screen, (50, 50, 50), self.fb_open_rect)
            pygame.draw.rect(self.screen, (80, 80, 80), self.fb_open_rect, 2)
            text = self.font_small.render("Apri", True, (100, 100, 100))
        self.screen.blit(text, text.get_rect(center=self.fb_open_rect.center))

        pygame.draw.rect(self.screen, (80, 80, 80), self.fb_cancel_rect)
        pygame.draw.rect(self.screen, (150, 150, 150), self.fb_cancel_rect, 2)
        text = self.font_small.render("Annulla", True, (255, 255, 255))
        self.screen.blit(text, text.get_rect(center=self.fb_cancel_rect.center))

    def _handle_folder_browser_event(self, event):
        """Handle events for the folder browser dialog"""
        if event.type == pygame.MOUSEBUTTONDOWN:
            if event.button in (4, 5):
                # Scroll
                row_h = 26
                dh = 450
                list_h = dh - 145
                visible_rows = (list_h - row_h) // row_h
                max_scroll = max(0, len(self.folder_entries) - visible_rows)
                if event.button == 4:
                    self.folder_scroll = max(0, self.folder_scroll - 3)
                else:
                    self.folder_scroll = min(max_scroll, self.folder_scroll + 3)
                return

            if event.button != 1:
                return
            mx, my = event.pos

            # Cancel
            if self.fb_cancel_rect.collidepoint(mx, my):
                self.show_folder_browser = False
                return

            # Open current folder as project (only if it has assets/)
            if self.fb_open_rect.collidepoint(mx, my):
                if (self.folder_browse_path / 'assets').is_dir():
                    self.show_folder_browser = False
                    self._change_project(self.folder_browse_path)
                return

            # Go up
            if self.fb_up_rect.collidepoint(mx, my):
                parent = self.folder_browse_path.parent
                if parent != self.folder_browse_path:
                    self.folder_browse_path = parent
                    self._refresh_folder_list()
                    self.folder_scroll = 0
                return

            # Click on folder entry - double duty: single click enters folder
            for rect, entry in self.fb_entry_rects:
                if rect.collidepoint(mx, my):
                    self.folder_browse_path = entry
                    self._refresh_folder_list()
                    self.folder_scroll = 0
                    return

        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                self.show_folder_browser = False

    def _select_project_folder(self):
        """Open the in-app folder browser"""
        self.show_folder_browser = True
        self.folder_browse_path = self.project_path.parent
        self._refresh_folder_list()
        self.folder_scroll = 0

    def _refresh_folder_list(self):
        """Refresh the list of folders in the current browse path"""
        try:
            entries = sorted(self.folder_browse_path.iterdir())
            self.folder_entries = [e for e in entries if e.is_dir() and not e.name.startswith('.')]
        except PermissionError:
            self.folder_entries = []

    def _change_project(self, new_path: Path):
        """Change project directory and reload assets"""
        self.project_path = new_path
        self.assets_path = new_path / 'assets'

        # Reload palette
        palette_file = self.assets_path / 'bg_pal.raw'
        if palette_file.exists():
            self.palette.load_raw(str(palette_file))
            print(f"✓ Palette loaded from {palette_file}")

        # Reload tileset
        tileset_file = self.assets_path / 'tileset.raw'
        if tileset_file.exists():
            self.tile_editor.load_tileset(str(tileset_file))
            self.tilemap_editor.load_tileset(str(tileset_file))
            print(f"✓ Tileset loaded from {tileset_file}")

        # Reload sprites
        self.sprite_editor.load_sprites(self.assets_path)
        if not self.sprite_editor.sprites:
            self.sprite_editor.migrate_old_frames(self.assets_path)

        # Reload tilemap
        map_file = self.project_path / 'level01.map'
        if map_file.exists():
            self.tilemap_editor.load_map(str(map_file))
            print(f"✓ Tilemap loaded from {map_file}")

        # Reload fonts
        self.font_editor.load_fonts(self.assets_path)

        # Reset dirty flags
        self.palette_editor.dirty = False
        self.tile_editor.dirty = False
        self.sprite_editor.dirty = False
        self.tilemap_editor.dirty = False
        self.font_editor.dirty = False

        # Reset filenames
        self.filenames = list(self.DEFAULT_FILENAMES)
        self.filename_editing = False

        print(f"✓ Project changed to: {new_path}")

    def _handle_toolbar_click(self, mouse_x, mouse_y):
        """Handle clicks on the file toolbar. Returns True if click was consumed."""
        # Project selector
        if self.project_selector_rect.collidepoint(mouse_x, mouse_y):
            self._select_project_folder()
            return True

        # Filename field
        if self.toolbar_filename_rect.collidepoint(mouse_x, mouse_y):
            self.filename_editing = True
            self.filename_cursor = len(self._get_current_filename())
            return True

        # Stop editing if clicking elsewhere
        if self.filename_editing:
            self.filename_editing = False

        # New button (tilemap only)
        if self.current_tab == 3 and self.toolbar_new_rect.collidepoint(mouse_x, mouse_y):
            self._try_action_with_confirm(self._new_map)
            return True

        # Load button
        if self.toolbar_load_rect.collidepoint(mouse_x, mouse_y):
            self._try_action_with_confirm(self._load_current)
            return True

        # Save button
        if self.toolbar_save_rect.collidepoint(mouse_x, mouse_y):
            self._save_current()
            return True

        return False

    def _handle_filename_key(self, event):
        """Handle keyboard input for filename editing"""
        filename = self._get_current_filename()

        if event.key == pygame.K_RETURN:
            self.filename_editing = False
            return
        elif event.key == pygame.K_ESCAPE:
            self.filename_editing = False
            return
        elif event.key == pygame.K_BACKSPACE:
            if self.filename_cursor > 0:
                filename = filename[:self.filename_cursor - 1] + filename[self.filename_cursor:]
                self.filename_cursor -= 1
        elif event.key == pygame.K_DELETE:
            if self.filename_cursor < len(filename):
                filename = filename[:self.filename_cursor] + filename[self.filename_cursor + 1:]
        elif event.key == pygame.K_LEFT:
            self.filename_cursor = max(0, self.filename_cursor - 1)
            return
        elif event.key == pygame.K_RIGHT:
            self.filename_cursor = min(len(filename), self.filename_cursor + 1)
            return
        elif event.key == pygame.K_HOME:
            self.filename_cursor = 0
            return
        elif event.key == pygame.K_END:
            self.filename_cursor = len(filename)
            return
        elif event.unicode and event.unicode.isprintable():
            filename = filename[:self.filename_cursor] + event.unicode + filename[self.filename_cursor:]
            self.filename_cursor += 1

        # Update stored filename
        if self.current_tab == 1:
            # For sprites, we don't store - it's dynamic from frame id
            # but allow override
            self.filenames[1] = filename
        else:
            self.filenames[self.current_tab] = filename

    def _render_empty_editor(self, title: str):
        """Render placeholder for empty editor"""
        msg = self.font_title.render(f"{title} Editor", True, (150, 150, 150))
        rect = msg.get_rect(center=(self.WINDOW_WIDTH // 2, self.WINDOW_HEIGHT // 2 - 50))
        self.screen.blit(msg, rect)

        submsg = self.font_small.render("Coming soon...", True, (100, 100, 100))
        subrect = submsg.get_rect(center=(self.WINDOW_WIDTH // 2, self.WINDOW_HEIGHT // 2 + 50))
        self.screen.blit(submsg, subrect)

    def _get_pygame_palette(self):
        """Return cached pygame palette, rebuild only when palette data changes"""
        h = hash(tuple(self.palette.colors))
        if h != self._cached_palette_hash:
            self._cached_pygame_palette = self.palette.to_pygame_palette()
            self._cached_palette_hash = h
        return self._cached_pygame_palette

    def _render_palette_editor(self):
        """Render palette editor tab"""
        self.palette_editor.render(self.screen, self._get_pygame_palette())

    def _render_tiles_editor(self):
        """Render tile editor tab"""
        self.tile_editor.render(self.screen, self._get_pygame_palette())

    def _render_sprites_editor(self):
        """Render sprite editor tab"""
        self._update_sprite_filename()
        self.sprite_editor.render(self.screen, self._get_pygame_palette())

    def _render_tilemap_editor(self):
        """Render tilemap editor tab"""
        self.tilemap_editor.render(self.screen, self._get_pygame_palette())

    def _render_font_editor(self):
        """Render font editor tab"""
        self.font_editor.render(self.screen, self._get_pygame_palette())

    def _handle_tab_click(self, mouse_x: int, mouse_y: int):
        """Handle tab bar clicks"""
        tab_y = 70
        for i, (name, _) in enumerate(self.TABS):
            x = 20 + i * (self.TAB_WIDTH + 10)
            rect = pygame.Rect(x, tab_y, self.TAB_WIDTH, self.TAB_HEIGHT)
            if rect.collidepoint(mouse_x, mouse_y):
                if i != self.current_tab:
                    target_tab = i
                    def switch_tab(t=target_tab):
                        self.current_tab = t
                        self.filename_editing = False
                        if t == 3:
                            # Sync tileset data from tile editor to tilemap editor
                            self.tilemap_editor.tileset_data = self.tile_editor.tileset_data.copy()
                            self.tilemap_editor._invalidate_tile_cache()
                        print(f"✓ Switched to {self.TABS[t][0]} editor")
                    self._try_action_with_confirm(switch_tab)
                return

    def _handle_events(self):
        """Handle input events"""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self._try_quit()

            # If folder browser is showing, handle its events
            elif self.show_folder_browser:
                self._handle_folder_browser_event(event)
                continue

            # If confirm dialog is showing, only handle dialog clicks
            elif self.show_confirm_dialog:
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    self._handle_confirm_click(event.pos[0], event.pos[1])
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    self.show_confirm_dialog = False
                    self.pending_action = None
                continue

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 3:  # Right click
                    if event.pos[1] >= self.TAB_HEIGHT + 70:
                        if self.current_tab == 1:
                            self.sprite_editor.handle_right_click(event.pos[0], event.pos[1])
                            self.mouse_right_dragging = True
                        elif self.current_tab == 2:
                            self.tile_editor.handle_right_click(event.pos[0], event.pos[1])
                            self.mouse_right_dragging = True
                        elif self.current_tab == 3:
                            self.tilemap_editor.handle_right_click(event.pos[0], event.pos[1])
                            self.mouse_right_dragging = True
                elif event.button in (4, 5):  # Mouse wheel
                    direction = 1 if event.button == 4 else -1
                    if self.current_tab == 1:
                        self.sprite_editor.handle_scroll(direction, event.pos[0], event.pos[1])
                    elif self.current_tab == 4:
                        self.font_editor.handle_scroll(direction)
                    elif self.current_tab == 3:
                        mods = pygame.key.get_mods()
                        if mods & pygame.KMOD_SHIFT:
                            self.tilemap_editor.handle_scroll_h(direction)
                        elif mods & pygame.KMOD_CTRL:
                            self.tilemap_editor.handle_scroll_v(direction)
                        else:
                            self.tilemap_editor.handle_scroll(direction, event.pos[0], event.pos[1])
                elif event.button == 1:  # Left click
                    # Check toolbar first (title bar area y < 50)
                    if event.pos[1] < 60:
                        if self._handle_toolbar_click(event.pos[0], event.pos[1]):
                            continue
                    # Check if clicking on tab bar
                    elif event.pos[1] < self.TAB_HEIGHT + 70:
                        # Stop filename editing on any click outside toolbar
                        self.filename_editing = False
                        self._handle_tab_click(event.pos[0], event.pos[1])
                    else:
                        # Stop filename editing on any click outside toolbar
                        self.filename_editing = False
                        # Forward to current editor
                        if self.current_tab == 0:
                            self.palette_editor.handle_drag_start(event.pos[0], event.pos[1])
                            if not self.palette_editor.is_dragging():
                                self.palette_editor.handle_click(event.pos[0], event.pos[1], assets_path=str(self.assets_path))
                        elif self.current_tab == 1:
                            self.sprite_editor.handle_click(event.pos[0], event.pos[1])
                        elif self.current_tab == 2:
                            self.tile_editor.handle_click(event.pos[0], event.pos[1])
                        elif self.current_tab == 3:
                            self.tilemap_editor.handle_click(event.pos[0], event.pos[1])
                        elif self.current_tab == 4:
                            self.font_editor.handle_click(event.pos[0], event.pos[1])
                        self.mouse_dragging = True

            elif event.type == pygame.MOUSEBUTTONUP:
                if event.button == 3:
                    self.mouse_right_dragging = False
                    if self.current_tab == 1:
                        self.sprite_editor.handle_right_drag_end()
                    elif self.current_tab == 2:
                        self.tile_editor.handle_right_drag_end()
                    elif self.current_tab == 3:
                        self.tilemap_editor.handle_right_drag_end()
                elif event.button == 1:
                    self.mouse_dragging = False
                    if self.current_tab == 0:
                        self.palette_editor.handle_drag_end()
                    elif self.current_tab == 1:
                        self.sprite_editor.handle_drag_end()
                    elif self.current_tab == 2:
                        self.tile_editor.handle_drag_end()
                    elif self.current_tab == 3:
                        self.tilemap_editor.handle_drag_end()
                    elif self.current_tab == 4:
                        self.font_editor.handle_drag_end()

            elif event.type == pygame.MOUSEMOTION:
                # Always track hover for tilemap tab (attribute display)
                if self.current_tab == 3:
                    self.tilemap_editor.handle_mouse_move(event.pos[0], event.pos[1])

                if self.mouse_right_dragging:
                    if self.current_tab == 1:
                        self.sprite_editor.handle_right_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 2:
                        self.tile_editor.handle_right_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 3:
                        self.tilemap_editor.handle_right_drag(event.pos[0], event.pos[1])

                if self.mouse_dragging:
                    if self.current_tab == 0:
                        self.palette_editor.handle_slider_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 1:
                        self.sprite_editor.handle_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 2:
                        self.tile_editor.handle_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 3:
                        self.tilemap_editor.handle_drag(event.pos[0], event.pos[1])
                    elif self.current_tab == 4:
                        self.font_editor.handle_drag(event.pos[0], event.pos[1])

            elif event.type == pygame.KEYDOWN:
                # If editing filename, handle text input
                if self.filename_editing:
                    self._handle_filename_key(event)
                    continue

                # Forward to sprite editor for rename mode
                if self.current_tab == 1 and self.sprite_editor.handle_key(event):
                    continue

                # Forward to tile editor for text tool input
                if self.current_tab == 2 and self.tile_editor.handle_key_event(event):
                    continue

                # Forward to font editor for rename/preview/dialog input
                if self.current_tab == 4 and self.font_editor.handle_key(event):
                    continue

                # Forward to tilemap editor for resize text fields
                if self.current_tab == 3 and self.tilemap_editor.handle_key_event(event):
                    continue

                # Tilemap shortcuts (Ctrl+Z/Y/C/X/V, ESC)
                if event.key == pygame.K_ESCAPE:
                    if self.current_tab == 2 and self.tile_editor.handle_key(event):
                        continue
                    if self.current_tab == 3 and self.tilemap_editor.cancel_selection():
                        continue
                    self._try_quit()
                    continue

                if self.current_tab == 1 and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    if event.key == pygame.K_z:
                        self.sprite_editor.undo()
                        continue
                    elif event.key == pygame.K_y:
                        self.sprite_editor.redo()
                        continue

                if self.current_tab == 2 and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    if event.key == pygame.K_z:
                        self.tile_editor.undo()
                        continue
                    elif event.key == pygame.K_y:
                        self.tile_editor.redo()
                        continue
                    elif event.key in (pygame.K_c, pygame.K_v):
                        if self.tile_editor.handle_key(event):
                            continue

                if self.current_tab == 3 and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    if event.key == pygame.K_z:
                        self.tilemap_editor.undo()
                        continue
                    elif event.key == pygame.K_y:
                        self.tilemap_editor.redo()
                        continue
                    elif event.key == pygame.K_c:
                        self.tilemap_editor.copy_selection()
                        continue
                    elif event.key == pygame.K_x:
                        self.tilemap_editor.cut_selection()
                        continue
                    elif event.key == pygame.K_v:
                        self.tilemap_editor.start_paste()
                        continue

                if event.key == pygame.K_s and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    self._save_current()
                elif event.key == pygame.K_o and pygame.key.get_mods() & pygame.KMOD_CTRL:
                    self._try_action_with_confirm(self._load_current)
                elif event.key == pygame.K_DELETE:
                    if self.current_tab == 1:
                        if not self.sprite_editor.handle_key(event):
                            self.sprite_editor.clear_frame()
                    elif self.current_tab == 2:
                        if not self.tile_editor.handle_key(event):
                            self.tile_editor.clear_tile()
                    elif self.current_tab == 3:
                        self.tilemap_editor.handle_key(event.key)
                elif event.key == pygame.K_r:
                    if self.current_tab == 1:
                        self.sprite_editor.rotate_cw()
                    elif self.current_tab == 2:
                        self.tile_editor.handle_key(event)
                elif event.key in (pygame.K_m, pygame.K_f, pygame.K_l):
                    if self.current_tab == 3:
                        self.tilemap_editor.handle_key(event.key)
                elif event.key in (pygame.K_UP, pygame.K_DOWN, pygame.K_LEFT, pygame.K_RIGHT):
                    if self.current_tab == 3:
                        self.tilemap_editor.handle_key(event.key)
                    elif event.key == pygame.K_UP:
                        if self.current_tab == 1:
                            self.sprite_editor.increment_color(1)
                        elif self.current_tab == 2:
                            self.tile_editor.increment_color(1)
                        elif self.current_tab == 4:
                            self.font_editor.increment_color(1)
                    elif event.key == pygame.K_DOWN:
                        if self.current_tab == 1:
                            self.sprite_editor.increment_color(-1)
                        elif self.current_tab == 2:
                            self.tile_editor.increment_color(-1)
                        elif self.current_tab == 4:
                            self.font_editor.increment_color(-1)

    def _render(self):
        """Render one frame"""
        self.screen.fill(self.BACKGROUND_COLOR)

        # Draw project selector and file toolbar
        self._render_project_selector()
        self._render_file_toolbar()

        # Draw tab bar
        self._render_tab_bar()

        # Draw current editor
        if self.current_tab == 0:
            self._render_palette_editor()
        elif self.current_tab == 1:
            self._render_sprites_editor()
        elif self.current_tab == 2:
            self._render_tiles_editor()
        elif self.current_tab == 3:
            self._render_tilemap_editor()
        elif self.current_tab == 4:
            self._render_font_editor()

        # Draw status bar
        dirty_str = " [modified]" if self._is_dirty() else ""
        status_text = self.font_small.render(
            f"FPS: {self.clock.get_fps():.1f} | Tab: {self.TABS[self.current_tab][0]}{dirty_str}",
            True, (150, 150, 150)
        )
        self.screen.blit(status_text, (20, self.WINDOW_HEIGHT - 30))

        # Draw modal dialogs on top
        if self.show_folder_browser:
            self._render_folder_browser()
        elif self.show_confirm_dialog:
            self._render_confirm_dialog()

        pygame.display.flip()

    def update(self, dt: float):
        """Update game state (animations, etc.)"""
        if self.current_tab == 1:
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
